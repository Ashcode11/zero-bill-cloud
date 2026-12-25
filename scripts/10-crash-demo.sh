#!/usr/bin/env bash
# Crash demo: queue orders on Floci, kill it, restart it, count every order.
# Usage: 10-crash-demo.sh prepare | run | auto | clean
#   prepare  download the image (needs internet, do this the day before)
#   run      the live demo, waits for Enter between steps
#   auto     the same demo without waiting, for rehearsal
#   clean    remove only this demo's container and volume
# Works with the Bash 3.2 that ships with macOS.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=/dev/null
. "$ROOT/versions.env"
IMAGE="floci/floci:${FLOCI_VERSION:?}"
NAME=zbc-crash-demo
VOLUME=zbc-crash-demo-data
PORT=4566
URL="http://localhost:$PORT"
QUEUE="$URL/000000000000/orders"
ORDERS=50
MODE="${1:-help}"

mkdir -p "$ROOT/logs" || exit 1
LOG="$ROOT/logs/10-crash-demo-$MODE-$(date +%Y%m%d-%H%M%S).log"
say()  { printf '%s\n' "$*" | tee -a "$LOG"; }
die()  { say "FAIL  $*"; docker logs --tail 20 "$NAME" >> "$LOG" 2>&1; say "Log: $LOG"; exit 1; }
step() {
  say ""; say ">> $*"
  if [ "$MODE" = run ]; then printf '   [press Enter]'; read -r _; fi
}

# Dummy credentials, no real AWS profile, and always an explicit local address.
unset AWS_PROFILE AWS_SESSION_TOKEN AWS_ENDPOINT_URL
export AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=ap-south-1
export AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_PAGER=""
sqs() { aws --endpoint-url "$URL" --cli-connect-timeout 3 --cli-read-timeout 15 --output json sqs "$@"; }

wait_ready() {
  local i=0
  until sqs list-queues >/dev/null 2>&1; do
    i=$((i + 1)); [ "$i" -ge 40 ] && die "Floci did not answer on $URL"
    sleep 1
  done
}
clean() {
  docker rm -f "$NAME" >/dev/null 2>&1
  docker volume rm "$VOLUME" >/dev/null 2>&1
  return 0
}

for tool in docker aws jq; do command -v "$tool" >/dev/null 2>&1 || die "$tool is not installed"; done
docker info >/dev/null 2>&1 || die "Docker is not running"

case "$MODE" in
  prepare)
    docker pull "$IMAGE" || die "could not download $IMAGE"
    say "PASS  $IMAGE is ready for offline use"; exit 0 ;;
  clean) clean; say "PASS  demo container and volume removed"; exit 0 ;;
  run|auto) ;;
  *) echo "Usage: $0 prepare | run | auto | clean"; exit 2 ;;
esac

docker image inspect "$IMAGE" >/dev/null 2>&1 || die "run '$0 prepare' first"
clean
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then die "port $PORT is already in use"; fi

step "1. Start a small cloud on this laptop"
docker run -d --name "$NAME" -p "127.0.0.1:$PORT:4566" -e FLOCI_STORAGE_MODE="${FLOCI_STORAGE_MODE:-wal}" \
  -v "$VOLUME:/app/data" "$IMAGE" >> "$LOG" 2>&1 || die "Floci did not start"
wait_ready
say "   Floci is answering on $URL"

step "2. Create a queue and send $ORDERS lunch orders"
sqs create-queue --queue-name orders >> "$LOG" || die "could not create the queue"
SENT=0; n=1
while [ "$n" -le "$ORDERS" ]; do
  batch="$(jq -nc --argjson s "$n" --argjson m "$ORDERS" \
    '[range($s; ([$s + 10, $m + 1] | min)) | {Id: "o\(.)", MessageBody: "order-\(.): 2 kebab, 1 biryani"}]')"
  ok="$(sqs send-message-batch --queue-url "$QUEUE" --entries "$batch" | jq '.Successful | length')" || die "sending failed"
  SENT=$((SENT + ${ok:-0})); n=$((n + 10))
done
say "   Orders accepted: $SENT"
[ "$SENT" -eq "$ORDERS" ] || die "only $SENT of $ORDERS were accepted"

step "3. Kill the cloud"
docker kill "$NAME" >> "$LOG" 2>&1 || die "could not kill the container"
if sqs list-queues >/dev/null 2>&1; then die "Floci still answers after the kill"; fi
say "   The cloud is down. Nobody is answering."

step "4. Bring it back"
docker start "$NAME" >> "$LOG" 2>&1 || die "could not restart the container"
wait_ready
say "   Floci is back"

step "5. Count every order"
SEEN="$(mktemp "${TMPDIR:-/tmp}/zbc.XXXXXX")" || die "no temporary file"
empty=0
while [ "$empty" -lt 3 ]; do
  got="$(sqs receive-message --queue-url "$QUEUE" --max-number-of-messages 10 --wait-time-seconds 1)" || die "reading failed"
  if [ "$(printf '%s' "$got" | jq -s '(.[0].Messages // []) | length')" -eq 0 ]; then empty=$((empty + 1)); continue; fi
  empty=0
  printf '%s' "$got" | jq -r '.Messages[].Body' >> "$SEEN"
  sqs delete-message-batch --queue-url "$QUEUE" \
    --entries "$(printf '%s' "$got" | jq -c '[.Messages | to_entries[] | {Id: "d\(.key)", ReceiptHandle: .value.ReceiptHandle}]')" >/dev/null || die "deleting failed"
done
FOUND="$(sort -u "$SEEN" | awk 'END {print NR}')"
rm -f "$SEEN"
say "   Sent: $SENT   Found: $FOUND   Lost: $((SENT - FOUND))"
say ""
if [ "$FOUND" -eq "$SENT" ]; then say "PASS  no order was lost. Cloud bill: 0"; else say "FAIL  $((SENT - FOUND)) orders were lost"; fi
say "Log: $LOG"
[ "$FOUND" -eq "$SENT" ]
