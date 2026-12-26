#!/usr/bin/env python3
"""Zero Bill Cloud dashboard: a lunch rush on Floci, with a crash button.

Standard library only. Orders go to SQS. Workers save them in DynamoDB and S3.
The page and the AWS-style calls stay on this laptop.
"""
import datetime
import hashlib
import hmac
import http.client
import json
import math
import os
import re
import signal
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from handler import handle

HERE = os.path.dirname(os.path.abspath(__file__))
UI_PORT = int(os.environ.get("UI_PORT", "8088"))
FLOCI_PORT = 4566
IMAGE = "floci/floci:" + os.environ.get("FLOCI_VERSION", "2.5.0")
STORAGE = os.environ.get("FLOCI_STORAGE_MODE", "wal")
NAME, VOLUME = "zbc-dashboard", "zbc-dashboard-data"
REGION, ACCOUNT = "ap-south-1", "000000000000"
WORDS = ("title", "tagline", "place", "first", "one", "many", "coming", "stuck", "button")
LIMITS = {"rush": (1, 5000), "double_every": (0, 5000), "send_gap": (0, 5), "work_seconds": (0, 5), "per_worker": (1, 1000), "max_workers": (1, 32)}


def load_template(path):
    """Read a template file and explain any mistake in plain words."""
    try:
        with open(path, encoding="utf-8") as source:
            data = json.load(source)
    except OSError:
        sys.exit("FAIL  template not found: %s" % path)
    except ValueError as err:
        sys.exit("FAIL  %s is not valid JSON: %s" % (path, err))
    if not isinstance(data, dict):
        sys.exit("FAIL  %s must contain one JSON object" % path)
    bad = []
    for key in WORDS:
        if not isinstance(data.get(key), str) or not data[key].strip():
            bad.append('"%s" must be text' % key)
    for key, (low, high) in LIMITS.items():
        value = data.get(key)
        whole = key not in ("send_gap", "work_seconds")
        if isinstance(value, bool) or not isinstance(value, int if whole else (int, float)) or not low <= value <= high:
            bad.append('"%s" must be a %snumber from %s to %s' % (key, "whole " if whole else "", low, high))
    for key in ("queue", "table", "bucket"):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}[a-z0-9]", str(data.get(key))):
            bad.append('"%s" must be 3 to 42 lowercase letters, digits or hyphens' % key)
    items = data.get("items")
    if not isinstance(items, list) or not items or not all(isinstance(i, str) and i for i in items):
        bad.append('"items" must be a list of names')
    if bad:
        sys.exit("FAIL  %s\n      " % path + "\n      ".join(bad))
    return data


T = load_template(os.environ.get("TEMPLATE") or os.path.join(HERE, "..", "templates", "lunch.json"))
QUEUE, TABLE, BUCKET = T["queue"], T["table"], T["bucket"]
RUSH, SEND_GAP, COOK = T["rush"], T["send_gap"], T["work_seconds"]
TARGET, MAX_WORKERS = T["per_worker"], T["max_workers"]
QUEUE_URL = "http://localhost:%d/%s/%s" % (FLOCI_PORT, ACCOUNT, QUEUE)


class AwsError(Exception):
    pass


def call(service, method="POST", path="/", query="", headers=None, body=b"", timeout=6):
    """One signed AWS request (Signature Version 4) to Floci."""
    now = datetime.datetime.now(datetime.timezone.utc)
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    digest = hashlib.sha256(body).hexdigest()
    head = {"host": "localhost:%d" % FLOCI_PORT, "x-amz-date": stamp, "x-amz-content-sha256": digest}
    head.update({k.lower(): v for k, v in (headers or {}).items()})
    names = ";".join(sorted(head))
    canonical = "\n".join([method, path, query] + ["%s:%s" % (k, head[k]) for k in sorted(head)] + ["", names, digest])
    scope = "%s/%s/%s/aws4_request" % (day, REGION, service)
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = b"AWS4test"  # dummy secret, only ever sent to localhost
    for part in (day, REGION, service, "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    sig = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    head["authorization"] = "AWS4-HMAC-SHA256 Credential=test/%s, SignedHeaders=%s, Signature=%s" % (scope, names, sig)
    conn = http.client.HTTPConnection("127.0.0.1", FLOCI_PORT, timeout=timeout)
    try:
        conn.request(method, path + ("?" + query if query else ""), body, head)
        res = conn.getresponse()
        data = res.read()
    finally:
        conn.close()
    if res.status >= 300:
        raise AwsError(data.decode("utf-8", "replace")[:400])
    return data


def sqs(action, **body):
    data = call("sqs", headers={"content-type": "application/x-amz-json-1.0", "x-amz-target": "AmazonSQS." + action},
                body=json.dumps(body).encode())
    return json.loads(data or b"{}")


def ddb(action, **body):
    data = call("dynamodb", headers={"content-type": "application/x-amz-json-1.0", "x-amz-target": "DynamoDB_20120810." + action},
                body=json.dumps(body).encode())
    return json.loads(data or b"{}")


def docker(*args, check=True, timeout=60):
    res = subprocess.run(["docker"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    if check and res.returncode:
        raise RuntimeError("docker %s: %s" % (args[0], res.stdout.decode("utf-8", "replace").strip()[-300:]))
    return res.returncode


class Lab:
    def __init__(self):
        self.lock = threading.RLock()
        self.busy = threading.Lock()  # one container action at a time
        self.stop = threading.Event()
        self.epoch = 0
        self.clear()

    def clear(self):
        with self.lock:
            self.epoch += 1
            self.up, self.ready = False, False
            self.phase = "starting"
            self.pending = []       # orders not accepted by the queue yet
            self.accepted = set()   # order IDs the queue said yes to
            self.waiting = self.cooking = self.saved = 0
            self.duplicates = self.crashes = 0
            self.workers = 1
            self.count = None
            self.history, self.events = [], []

    def event(self, text, kind="info"):
        with self.lock:
            self.events = ([{"t": time.strftime("%H:%M:%S"), "text": text, "kind": kind}] + self.events)[:6]
        print(time.strftime("%H:%M:%S"), text, flush=True)

    # container
    def wait_up(self, seconds=45):
        end = time.time() + seconds
        while time.time() < end and not self.stop.is_set():
            try:
                sqs("ListQueues")
                return
            except (OSError, AwsError, http.client.HTTPException):
                time.sleep(0.3)
        raise RuntimeError("Floci did not answer on port %d" % FLOCI_PORT)

    def fresh(self):
        with self.busy:
            self.clear()
            remove()
            docker("run", "-d", "--name", NAME, "-p", "127.0.0.1:%d:4566" % FLOCI_PORT, "-e", "FLOCI_STORAGE_MODE=" + STORAGE,
                   # One log record per item. The default layout logs the whole table on every write, and
                   # two workers saving together could lose a confirmed item if Floci was killed right then.
                   "-e", "FLOCI_STORAGE_SERVICES_DYNAMODB_ITEM_LAYOUT=per-table",
                   "-v", VOLUME + ":/app/data", IMAGE)
            self.wait_up()
            sqs("CreateQueue", QueueName=QUEUE, Attributes={"VisibilityTimeout": "8"})
            ddb("CreateTable", TableName=TABLE, BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": "order_id", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": "order_id", "AttributeType": "S"}])
            call("s3", "PUT", "/" + BUCKET, body=(
                '<CreateBucketConfiguration xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><LocationConstraint>%s'
                '</LocationConstraint></CreateBucketConfiguration>' % REGION).encode())
            with self.lock:
                self.up = self.ready = True
                self.phase = "running"
            self.event("Floci is up: queue, database and storage created", "good")

    def kill(self):
        with self.busy:
            if self.phase != "running":
                raise RuntimeError("Floci is not running")
            docker("kill", NAME)
            with self.lock:
                self.phase, self.up = "down", False
                self.crashes += 1
                self.count = None
            self.event("Floci was killed", "bad")

    def restart(self):
        with self.busy:
            if self.phase != "down":
                raise RuntimeError("Floci is already running")
            with self.lock:
                self.phase = "starting"
            try:
                docker("start", NAME)
                self.wait_up()
            except Exception:
                with self.lock:
                    self.phase = "down"
                raise
            with self.lock:
                self.phase, self.up = "running", True
            self.event("Floci is back", "good")

    # orders
    def rush(self):
        with self.lock:
            if not self.ready:
                raise RuntimeError("Floci is not ready yet")
            if self.pending:
                raise RuntimeError("A rush is already running")
            self.count = None
            self.pending = []
            for i in range(RUSH):
                order = {"id": uuid.uuid4().hex, "item": T["items"][i % len(T["items"])]}
                twice = T["double_every"] and i % T["double_every"] == 0  # some people press the button twice
                self.pending += [order, order] if twice else [order]
        self.event("Rush started: %d %s" % (RUSH, T["many"]))

    def sender(self):
        while not self.stop.is_set():
            with self.lock:
                order, epoch, go = (self.pending[0] if self.pending else None), self.epoch, self.up
            if not order or not go:
                time.sleep(0.1)
                continue
            try:
                sqs("SendMessage", QueueUrl=QUEUE_URL, MessageBody=json.dumps(order))
            except (OSError, AwsError, http.client.HTTPException):
                time.sleep(0.3)  # try the same order again, with the same ID
                continue
            with self.lock:
                if epoch == self.epoch:
                    self.accepted.add(order["id"])
                    self.pending.pop(0)
            time.sleep(SEND_GAP)

    def worker(self, number):
        while not self.stop.is_set():
            with self.lock:
                on, epoch = self.up and self.ready and number < self.workers, self.epoch
            if not on:
                time.sleep(0.1)
                continue
            try:
                got = sqs("ReceiveMessage", QueueUrl=QUEUE_URL, MaxNumberOfMessages=1, WaitTimeSeconds=0).get("Messages") or []
                if not got:
                    time.sleep(0.2)
                    continue
                order = json.loads(got[0]["Body"])
                time.sleep(COOK)
                try:
                    extra = {str(k): {"S": str(v)} for k, v in (handle(dict(order)) or {}).items() if k != "order_id"}
                except Exception as err:  # a mistake in handler.py must not stop the worker
                    self.event("handler.py failed: %s" % err, "bad")
                    continue
                call("s3", "PUT", "/%s/%s.json" % (BUCKET, order["id"]), body=json.dumps(order).encode())
                try:
                    ddb("PutItem", TableName=TABLE, Item=dict(extra, order_id={"S": order["id"]}, item={"S": order["item"]}),
                        ConditionExpression="attribute_not_exists(order_id)")
                except AwsError as err:
                    if "ConditionalCheckFailed" not in str(err):
                        raise
                    with self.lock:
                        if epoch == self.epoch:
                            self.duplicates += 1
                # Save first, then delete.
                sqs("DeleteMessage", QueueUrl=QUEUE_URL, ReceiptHandle=got[0]["ReceiptHandle"])
            except (OSError, AwsError, http.client.HTTPException, ValueError, KeyError):
                time.sleep(0.3)  # the queue will deliver this order again

    def watcher(self):
        shrink = 0.0
        while not self.stop.is_set():
            time.sleep(0.4)
            with self.lock:
                ready, phase, epoch = self.ready, self.phase, self.epoch
            if not ready:
                continue
            if phase == "running":
                try:
                    attrs = sqs("GetQueueAttributes", QueueUrl=QUEUE_URL, AttributeNames=["All"])["Attributes"]
                    saved = self.scan(count=True)
                except (OSError, AwsError, http.client.HTTPException, ValueError, KeyError):
                    continue
                waiting, cooking = int(attrs["ApproximateNumberOfMessages"]), int(attrs["ApproximateNumberOfMessagesNotVisible"])
                want = max(1, min(MAX_WORKERS, math.ceil(waiting / TARGET)))
                with self.lock:
                    if epoch != self.epoch or self.phase != "running":
                        continue
                    self.waiting, self.cooking, self.saved = waiting, cooking, saved
                    if want > self.workers:
                        self.workers = want
                    elif want < self.workers and time.time() - shrink > 1:
                        self.workers, shrink = self.workers - 1, time.time()
            with self.lock:
                if epoch == self.epoch:
                    self.history = (self.history + [[self.waiting + self.cooking, self.workers if self.up else 0, self.up]])[-120:]

    def scan(self, count=False):
        total, found, start = 0, set(), None
        while True:
            args = {"TableName": TABLE}
            args.update({"Select": "COUNT"} if count else {"ProjectionExpression": "order_id"})
            if start:
                args["ExclusiveStartKey"] = start
            page = ddb("Scan", **args)
            total += page.get("Count", 0)
            found.update(i["order_id"]["S"] for i in page.get("Items") or [])
            start = page.get("LastEvaluatedKey")
            if not start:
                return total if count else found

    def receipts(self):
        found, token = set(), ""
        while True:
            query = "list-type=2" if not token else "continuation-token=%s&list-type=2" % urllib.parse.quote(token, safe="")
            xml = call("s3", "GET", "/" + BUCKET, query).decode()
            found.update(re.findall(r"<Key>([0-9a-f]+)\.json</Key>", xml))
            more = re.search(r"<NextContinuationToken>([^<]+)<", xml)
            if not more:
                return found
            token = more.group(1).replace("&amp;", "&")

    def verify(self):
        """Compare every order ID the queue accepted with what is stored."""
        with self.lock:
            accepted, left, up, epoch = set(self.accepted), len(self.pending), self.up, self.epoch
        if not up:
            raise RuntimeError("Restart Floci first")
        if not accepted:
            raise RuntimeError("Start a rush first")
        attrs = sqs("GetQueueAttributes", QueueUrl=QUEUE_URL, AttributeNames=["All"])["Attributes"]
        if left or int(attrs["ApproximateNumberOfMessages"]) or int(attrs["ApproximateNumberOfMessagesNotVisible"]):
            raise RuntimeError("The queue is not empty yet. Wait a few seconds")
        rows, files = self.scan(), self.receipts()
        result = {"accepted": len(accepted), "lost": len(accepted - rows), "no_receipt": len(accepted - files), "extra": len(rows - accepted)}
        with self.lock:
            if epoch == self.epoch:
                self.count = result
        self.event("Counted %d %s: %d lost" % (result["accepted"], T["many"], result["lost"]), "bad" if result["lost"] else "good")

    def state(self):
        with self.lock:
            return {"words": {k: T[k] for k in WORDS}, "phase": self.phase, "rush": RUSH, "sending": len(self.pending), "accepted": len(self.accepted),
                    "waiting": self.waiting, "cooking": self.cooking, "saved": self.saved, "duplicates": self.duplicates,
                    "crashes": self.crashes, "workers": self.workers if self.up else 0, "max_workers": MAX_WORKERS,
                    "target": TARGET, "count": self.count, "history": self.history, "events": self.events}


LAB = Lab()


def remove():
    docker("rm", "-f", NAME, check=False)
    docker("volume", "rm", VOLUME, check=False)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # Skip the host name lookup in http.server, which can hang when a Mac is offline.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", UI_PORT


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return self.headers.get("Host") in ("localhost:%d" % UI_PORT, "127.0.0.1:%d" % UI_PORT)

    def do_GET(self):
        if not self.local():
            return self.reply(403, {"error": "local use only"})
        if self.path == "/":
            with open(os.path.join(HERE, "index.html"), "rb") as page:
                return self.reply(200, page.read(), "text/html; charset=utf-8")
        if self.path == "/api/state":
            return self.reply(200, LAB.state())
        return self.reply(404, {"error": "not found"})

    def do_POST(self):
        # The custom header stops other web pages from pressing these buttons.
        if not self.local() or self.headers.get("X-Zero-Bill") != "1":
            return self.reply(403, {"error": "local use only"})
        action = {"/api/rush": LAB.rush, "/api/kill": LAB.kill, "/api/restart": LAB.restart,
                  "/api/count": LAB.verify, "/api/reset": LAB.fresh}.get(self.path)
        if not action:
            return self.reply(404, {"error": "not found"})
        try:
            action()
            return self.reply(200, {"ok": True})
        except (RuntimeError, OSError, AwsError, http.client.HTTPException, subprocess.SubprocessError) as err:
            return self.reply(409, {"error": str(err)})

    def log_message(self, *_):
        pass


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        server = Server(("127.0.0.1", UI_PORT), Handler)
    except OSError:
        sys.exit("FAIL  port %d is already in use" % UI_PORT)
    try:
        print("Starting Floci...", flush=True)
        LAB.fresh()
        for target, args in [(LAB.sender, ()), (LAB.watcher, ())] + [(LAB.worker, (n,)) for n in range(MAX_WORKERS)]:
            threading.Thread(target=target, args=args, daemon=True).start()
        print("PASS  dashboard ready: http://localhost:%d  (Ctrl+C to stop and clean up)" % UI_PORT, flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    except RuntimeError as err:
        sys.exit("FAIL  %s" % err)
    finally:
        LAB.stop.set()
        remove()
        print("Stopped. The dashboard container and its data were removed.", flush=True)


if __name__ == "__main__":
    main()
