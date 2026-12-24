# Zero Bill Cloud

A production-style, real-time cloud lab built from open source components, with AWS-style
services emulated locally by [Floci](https://github.com/floci-io/floci). A fictional
Lucknow food-order stream flows through Kubernetes on one laptop, built for a
FOSS United Lucknow meetup talk.

> **Status: phase 0.** Only the laptop check exists today. The platform is not built yet.

## Try it

```bash
git clone https://github.com/Ashcode11/zero-bill-cloud.git
cd zero-bill-cloud
make preflight
```

The check is read-only apart from a log in `./logs`, which Git ignores.

## Planned design

```mermaid
flowchart LR
  G[Order generator] --> N[SQS queue on Floci]
  N --> W[Workers]
  W --> P[(PostgreSQL)]
  P --> D[Live dashboard]
  K[KEDA] -. scales on queue depth .-> W
  F[Forgejo] --> X[Flux] -. deploys .-> W
```

Also planned: Cilium and Hubble, Prometheus and Grafana, CloudNativePG and Kyverno.

| Phase | Gate | Status |
|---|---|---|
| 0 | Laptop check, budget, versions | In progress |
| 1 | Cluster and Cilium: all nodes Ready | Not started |
| 2 | A Git commit changes the cluster | Not started |
| 3 | Orders appear live | Not started |
| 4 | Workers scale up and back down | Not started |
| 5 | Database failover and policy demos | Not started |
| 6 | Everything works offline | Not started |
| 7 | Three clean rehearsals | Not started |

See [docs/phase-0.md](docs/phase-0.md) for sizing, versions, licences and design notes.

## Platforms

| Platform | Status |
|---|---|
| macOS arm64 | Not tested yet |
| Linux amd64 | Not tested yet |
| Linux arm64 | Not tested yet |
| macOS amd64 | Not tested yet |

## Limits

This is a learning lab, not a production platform. One physical machine cannot give real
high availability, and there are no availability zones, cloud IAM or cloud load balancers.
All order data is synthetic.

Floci emulates the AWS API. It does not reproduce AWS durability, scale or IAM security, and a
run here says nothing about how the same workload would perform or what it would cost on AWS.

## Licence

[Apache-2.0](LICENSE). Each component keeps its own licence.
