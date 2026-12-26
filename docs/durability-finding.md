# What the crash test found

On 26 December 2026 the crash test lost 1 item in a run of 500, then 1 order in 14 runs of 300. In the
traced case DynamoDB had confirmed the write 31 ms before Floci was killed, but the row was gone after
the restart.

**Setup:** Floci 2.6.0 native binary, Linux amd64, 8 writers using conditional `PutItem`, `kill -9` at a
random moment, restart, then compare confirmed IDs with a table scan.

| DynamoDB storage setting | Kills | Confirmed writes | Kills that lost data | Rows lost |
|---|---:|---:|---:|---:|
| `wal`, default `single-file` layout | 40 | 58,222 | 3 | 3 |
| `persistent`, default layout | 40 | 37,630 | 17 | 31 |
| `wal` with `per-table` layout | 120 | 258,842 | 0 | 0 |

**Likely cause (not confirmed by the Floci project):** with the `single-file` layout, Floci's
documentation says that every item write saves all tables. If two writers finish in the wrong order, an
older copy of the table can be the last one on disk when the process dies.

**Fix here:** `FLOCI_STORAGE_SERVICES_DYNAMODB_ITEM_LAYOUT=per-table`, which logs one record per item.

Not tested: Floci 2.5.0 with Docker under this load, 2.7.0, and power loss.
