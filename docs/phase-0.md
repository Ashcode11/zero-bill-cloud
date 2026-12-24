# Phase 0: sizing, versions and licences

Labels: **tested** = we ran it, **documented** = the project says so, **assumed** = our estimate.
Nothing on this page is tested yet.

## Memory budget for an 8 GB container VM (assumed)

| Part | Budget (MB) |
|---|---:|
| Kubernetes, 3 kind nodes | 1,600 |
| Cilium and Hubble | 1,200 |
| Forgejo | 350 |
| Flux (source, kustomize controllers) | 300 |
| NATS JetStream | 150 |
| KEDA | 300 |
| CloudNativePG operator | 150 |
| PostgreSQL, 2 instances | 600 |
| Prometheus | 500 |
| Grafana | 250 |
| Kyverno, admission controller only | 350 |
| Order generator, workers, dashboard | 300 |
| **Total** | **6,050** |
| **Headroom out of 8,192** | **2,142** |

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
| NATS Server | 2.15.4 | Apache-2.0 | not listed | documented |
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
   available, and NATS holds the orders. The worker acknowledges a message only after
   the database commit.
3. **Idempotent does not mean lossless.** A unique order ID prevents duplicates. It
   cannot recover a commit that vanished with the old primary, so demo C compares IDs.
4. **Three kind nodes are three containers on one kernel.** This demonstrates
   failover behaviour, not hardware high availability.
5. **An open source stack can still sit on a closed host.** On macOS the operating
   system is proprietary. The lab components are open source; say so plainly.
