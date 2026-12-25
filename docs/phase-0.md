# Phase 0: design, sizing, versions and licences

Labels: **tested** = we ran it, **documented** = the project says so, **assumed** = our estimate.

## Decision: build around Floci

[Floci](https://github.com/floci-io/floci) is an open source (MIT) emulator of the AWS API. It carries
as much of this lab as it sensibly can:

| Job | Floci service | How Floci runs it | Status |
|---|---|---|---|
| Order events | SNS | inside Floci | tested |
| Work queue and dead letters | SQS | inside Floci | tested |
| Orders | DynamoDB | inside Floci | tested |
| Receipts | S3 | inside Floci | tested |
| Credentials | Secrets Manager, IAM | inside Floci | created and read back only |
| Schedule and alarm | EventBridge, CloudWatch | inside Floci | created and read back only |
| Kubernetes | EKS | a real k3s container | documented |
| End-of-day report (optional) | Lambda | a container per function | documented |

Kept outside Floci: OpenTofu creates the account, KEDA scales the workers, and Forgejo with Flux
delivers changes. Prometheus, Grafana and Kyverno are optional.

Dropped: NATS, CloudNativePG, Cilium, Hubble and the three-node kind cluster. Floci runs one k3s
container per cluster, so there is one Kubernetes node. kind stays as the fallback if Floci EKS
fails its gate.

## Order flow test (tested)

Floci 2.6.0 native binary, Linux amd64, 2 CPUs, `wal` storage, 24 December 2026, AWS SDK for Python.

- Setting up eight services took 0.18 s.
- 1,100 messages were published for 1,000 orders, so 100 were deliberate duplicates.
- Floci was stopped with `kill -9` after 696 orders, then restarted.
- Result: 1,000 orders stored, 0 missing, 0 receipts missing, 0 left in the queue. The workers
  rejected 102 duplicates: the 100 deliberate ones and 2 redeliveries.
- Floci used 442 MiB afterwards.

### Storage mode matters

2,000 SQS messages, then `kill -9` straight after sending:

| Storage mode | Messages/s sent | Lost |
|---|---:|---:|
| `wal` | 293 | 0 |
| `persistent` | 164 | 0 |
| `hybrid` | 1,738 | queue and all messages |

Single runs: these are checks, not benchmarks. A process kill is gentler than a power cut.

### Laptop crash demo (tested)

On 25 December 2026 `scripts/10-crash-demo.sh auto` passed on an 8 GB macOS arm64 laptop with Docker
Desktop and Floci 2.5.0: 50 orders sent, `docker kill`, restart, 50 found. One run, SQS only.

**Not tested yet:** the full order flow on Floci 2.5.0 or arm64, OpenTofu against Floci, EKS, KEDA
against Floci SQS.

## Memory plan (assumed)

The demo laptop has 8 GB of RAM, so its container VM gets about 4 GB. The lab is added in layers,
and each layer must pass before the next one starts.

| Layer | Adds | Demos it allows | Layer (MB) | Running total (MB) |
|---|---|---|---:|---:|
| 1. Core | Floci, generator, workers, dashboard | Build, crash, delete | 900 | 900 |
| 2. Scaling | EKS (k3s), KEDA | Lunch rush | 1,500 | 2,400 |
| 3. Delivery | Forgejo, Flux | Git commit updates the app | 650 | 3,050 |

In layer 1 the workers run as plain containers. Prometheus, Grafana and Kyverno (about 1,100 MB)
do not fit on this laptop and stay optional for larger ones.

## Versions and licences

| Component | Version | Licence | Evidence |
|---|---|---|---|
| Floci | 2.5.0 | MIT | documented |
| OpenTofu | 1.13.13 | MPL-2.0 | documented |
| AWS provider | 6.75.0 | MPL-2.0 | documented |
| k3s | Kubernetes 1.36 | Apache-2.0 | documented |
| KEDA | 2.21.2 | Apache-2.0 | documented, tested by KEDA on Kubernetes 1.34 to 1.36 |
| Flux | 2.10.2 | Apache-2.0 | documented, needs Kubernetes 1.35 or later |
| Forgejo LTS | 15.0.14 | GPL-3.0-or-later | documented |
| Colima | 0.10.3 | MIT | documented |
| Prometheus | 3.16.0 | Apache-2.0 | documented |
| Grafana | 13.4.1 | AGPL-3.0 | documented |
| Kyverno | 1.20.0 | Apache-2.0 | documented |

Kubernetes 1.36 suits both Flux and KEDA. The version must be set explicitly, because Floci EKS
otherwise uses the unpinned `rancher/k3s:latest` image.

## Risks to say out loud

1. **The AWS API is not open source.** Floci is. The lab teaches a widely used API without an
   account or a bill, and the workers, Git server, delivery and scaling tools are open.
2. **An emulator is not AWS.** It proves nothing about AWS durability, scale, IAM security or cost.
3. **Moving to AWS is a goal, not a tested claim.** The code uses the standard SDK.
4. **Floci EKS needs the Docker socket and a privileged container.** That is close to full control of
   the container VM, so Floci listens on localhost only and must never be exposed to the venue network.
