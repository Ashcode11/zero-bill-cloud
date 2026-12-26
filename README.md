# Zero Bill Cloud

A production-style, real-time cloud lab built from open source components, with AWS-style
services emulated locally by [Floci](https://github.com/floci-io/floci). A fictional
Lucknow food-order stream flows through queues, storage and Kubernetes on one laptop, built for a
FOSS United Lucknow meetup talk.

> **Status: phase 0.** The laptop check, a live dashboard and a terminal crash demo exist today. The full platform is not built yet.

## Try it

```bash
git clone https://github.com/Ashcode11/zero-bill-cloud.git
cd zero-bill-cloud
make preflight
make demo-prepare   # download Floci once
make demo           # queue 50 orders, crash, restart, count
```

The check is read-only apart from a log in `./logs`, which Git ignores.

## Why Floci

[Floci](https://github.com/floci-io/floci) answers AWS commands on one local address, port 4566. Light
services such as SQS, SNS, S3 and DynamoDB run inside it. Heavy ones such as RDS and EKS start real
software in containers. It is MIT-licensed, needs no account, and welcomes
[contributors](https://github.com/floci-io/floci/blob/main/CONTRIBUTING.md). This lab uses SQS, DynamoDB and S3 today.

## Live dashboard

![Dashboard while Floci is down](talk/dashboard.png)

```bash
bash scripts/10-crash-demo.sh prepare   # download Floci once, needs internet
bash scripts/20-dashboard.sh            # then open http://localhost:8088
```

Start a lunch rush of 300 orders, kill Floci in the middle, restart it, then count. "Lost" compares
every order ID the queue accepted with what is stored in DynamoDB. It needs Docker and Python 3.8 or
later, nothing else. Ctrl+C removes the container and its data.

The workers are threads in the dashboard, not Kubernetes pods. They follow the same rule KEDA would:
one worker for every 10 waiting orders, up to 8. The page listens on this laptop only.

Passed on 25 December 2026 on an 8 GB macOS arm64 laptop with Docker Desktop and Floci 2.5.0 (300 sent,
300 found after a kill), and on Linux amd64 with the Floci 2.6.0 native binary.

The crash test has already found a real problem: [a confirmed write could be lost](docs/durability-finding.md)
with Floci's default DynamoDB file layout. This lab now uses the `per-table` layout.

## Use it as a template

Change the story, the numbers or the logic without touching the engine:

```bash
bash scripts/20-dashboard.sh exam-form   # or lunch, tickets, or your own file
```

Copy a file in [`templates`](templates), or put your logic in [`app/handler.py`](app/handler.py).
See [how to make it yours](docs/CUSTOMISE.md).

## Crash demo

The same idea in the terminal, for the queue only.


Queue 50 orders on Floci, kill it, restart it and count every order. It needs Docker, the AWS CLI
and `jq`, but no AWS account.

```bash
bash scripts/10-crash-demo.sh prepare   # download once, needs internet
bash scripts/10-crash-demo.sh auto      # rehearse
bash scripts/10-crash-demo.sh run       # live, press Enter between steps
bash scripts/10-crash-demo.sh clean     # remove the demo
```

Passed on 25 December 2026 on an 8 GB macOS arm64 laptop with Docker Desktop and Floci 2.5.0
(50 sent, 50 found), and on Linux amd64 with the Floci 2.6.0 native binary.

## Slides and guide

- [Slides](talk/zero-bill-cloud-slides.pptx) for a 16-minute talk
- [Project guide](talk/zero-bill-cloud-guide.pdf) with the problem, the design decisions, test results and ways to contribute

## Planned design

One command builds an AWS-style account on the laptop. Another removes it.

```mermaid
flowchart LR
  T[OpenTofu] -. creates .-> FL
  G[Order generator] --> SNS
  subgraph FL [Floci on one laptop]
    SNS --> SQS
    SQS --> W[Worker pods on EKS]
    W --> DDB[(DynamoDB)]
    W --> S3[S3 receipts]
  end
  DDB --> D[Live dashboard]
  K[KEDA] -. scales on queue depth .-> W
  F[Forgejo] --> X[Flux] -. deploys .-> W
```

| Phase | Gate | Status |
|---|---|---|
| 0 | Laptop check, budget, versions | In progress |
| 1 | Floci up, OpenTofu creates the account, EKS node Ready | Not started |
| 2 | A Git commit changes the cluster | Not started |
| 3 | Orders appear live | Not started |
| 4 | Workers scale up and back down | Not started |
| 5 | Orders survive a Floci crash | Not started |
| 6 | Everything works offline | Not started |
| 7 | Three clean rehearsals | Not started |

See [docs/phase-0.md](docs/phase-0.md) for sizing, versions, licences and test results.

## Platforms

| Platform | Status |
|---|---|
| macOS arm64 | Laptop check and crash demo run |
| Linux amd64 | Not tested yet |
| Linux arm64 | Not tested yet |
| macOS amd64 | Not tested yet |

## Limits

This is a learning lab, not a production platform. One physical machine cannot give real
high availability, and there are no availability zones, cloud IAM or cloud load balancers.
All order data is synthetic.

Floci is an independent MIT-licensed project. This lab is not affiliated with Floci or AWS.
Floci emulates the AWS API. It does not reproduce AWS durability, scale or IAM security, and a
run here says nothing about how the same workload would perform or what it would cost on AWS.

## Licence

[Apache-2.0](LICENSE). Each component keeps its own licence.
