# Phase 0: sizing, versions and licences

Labels: **tested** = we ran it, **documented** = the project says so, **assumed** = our estimate.
Only the Floci queue test below has been run, and not on the demo laptop.

## Memory budget for an 8 GB container VM (assumed)

| Part | Budget (MB) |
|---|---:|
| Kubernetes, 3 kind nodes | 1,600 |
| Cilium and Hubble | 1,200 |
| Forgejo | 350 |
| Flux (source, kustomize controllers) | 300 |
| Floci (SQS) | 350 |
| KEDA | 300 |
| CloudNativePG operator | 150 |
| PostgreSQL, 2 instances | 600 |
| Prometheus | 500 |
| Grafana | 250 |
| Kyverno, admission controller only | 350 |
| Order generator, workers, dashboard | 300 |
| **Total** | **6,250** |
| **Headroom out of 8,192** | **1,942** |

Phase 1 replaces these estimates with measurements, starting with the first two rows.

## Versions and licences

Kubernetes is pinned to 1.36 because it is the newest version that Cilium 1.20, KEDA 2.21,
CloudNativePG 1.30 and Kyverno 1.20 all list. The kind 0.33 default, 1.37, is outside the
Cilium and KEDA lists.

| Component | Version | Licence | Kubernetes range | Evidence |
|---|---|---|---|---|
| Colima | 0.10.3 | MIT | n/a | documented |
| kind | 0.33.0 | Apache-2.0 | 1.36.4 image, arm64 and amd64 | documented |
| Kubernetes | 1.36.4 | Apache-2.0 | n/a | documented |
| Cilium | 1.20.6 | Apache-2.0 | 1.33 to 1.36 | documented |
| Forgejo LTS | 15.0.14 | GPL-3.0-or-later | not listed | licence from memory, recheck |
| Flux | 2.10.2 | Apache-2.0 | 1.35 and later | documented |
| Floci | 2.5.0 | MIT | chart needs 1.25 or later | documented |
| KEDA | 2.21.2 | Apache-2.0 | 1.34 to 1.36 | documented |
| CloudNativePG | 1.30.3 | Apache-2.0 | 1.34 to 1.36 | documented |
| PostgreSQL | chosen in phase 5 | PostgreSQL Licence | n/a | licence from memory, recheck |
| Prometheus | 3.16.0 | Apache-2.0 | n/a | documented |
| Grafana | 13.4.1 | AGPL-3.0 | n/a | documented |
| Kyverno | 1.20.0 | Apache-2.0 | 1.34 to 1.37 | documented |

Skipped because they are .0 releases under 30 days old: Kubernetes 1.38.0,
CloudNativePG 1.31.0 and Prometheus 3.17.0.

**Open item:** arm64 images are documented for kind only. Every other image is
checked on the laptop before it is preloaded.

## Design corrections

1. **Flux cannot install its own source.** Scripts install Cilium, Forgejo and Flux.
   Flux manages the application from then on.
2. **Failover can lose confirmed orders.** PostgreSQL replication is asynchronous by
   default. Phase 5 uses synchronous replication: writes pause while no standby is
   available, and the queue holds the orders. The worker deletes a message only after
   the database commit.
3. **Idempotent does not mean lossless.** A unique order ID prevents duplicates. It
   cannot recover a commit that vanished with the old primary, so demo C compares IDs.
4. **Three kind nodes are three containers on one kernel.** This demonstrates
   failover behaviour, not hardware high availability.
5. **An open source stack can still sit on a closed host.** On macOS the operating
   system is proprietary. The lab components are open source; say so plainly.

## Decision: Floci SQS replaces NATS JetStream

The application uses the standard AWS SDK with a configurable endpoint, and KEDA uses its
`aws-sqs-queue` trigger with `awsEndpoint` set to Floci. The goal is that moving to AWS changes
configuration, not application code. That is not tested against AWS.

Floci runs inside the kind cluster as one pod, without the Docker socket. Only SQS is in scope.
Its EKS, RDS and Lambda features are left out: each starts more containers, and kind and
CloudNativePG already cover the cluster and the database.

### Queue test (tested)

Floci 2.6.0 native binary, Linux amd64, 2 CPUs, 24 December 2026. 2,000 messages were sent in
batches from 4 threads, Floci was stopped with `kill -9`, restarted, then the queue was drained.

| Storage mode | Messages/s sent | Lost after `kill -9` | Peak memory seen |
|---|---:|---:|---:|
| `wal` | 293 | 0 | 256 MiB |
| `persistent` | 164 | 0 | 226 MiB |
| `hybrid` | 1,738 | queue and all messages | 251 MiB |

A message that was never deleted moved to the dead-letter queue after 3 receives, in `wal` and
`persistent` modes. We use `wal`. One run per mode: this is a check, not a benchmark. A process
kill is also gentler than a power cut. Version 2.5.0, arm64 and the KEDA link still need testing
on the laptop.
