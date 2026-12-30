# The expired-session store (MN-REQ-06.27)

Every MemNet deployment has **exactly one** expired-session store. Every node's expire-save and evict-save land in it, and any service node can recall an expired session from it. Declaring the store is a required deploy step: a cluster node that declares none refuses to start (`expire_store_undeclared`, the message names the setting and prints no path).

## How it works

- The **store node**'s serve is the only process that reads or writes the store directory. Other nodes reach it through that serve over the tailnet, on the serve's TCP wire, with a shared token. There is no mount, and no network filesystem.
- **Recall.** `session load --session <id>` on any node takes the copy out of the store, loads it, and removes the store copy. The loading node is the session's one owner. Behind the gateway, send the recall pinned to the loading backend (`"backend": "<id>"`); the gateway's owner registry then records that backend as the owner.
- **Store down.** An expire-save, evict-save or recall that needs the store fails loudly (`expire_store_unreachable`). There is no per-node fallback and no dual write. An expire-save that cannot reach the store keeps the session in RAM (`serve_status` counts it in `expire_snapshot_failed`).
- Unchanged: `@SNAP` v2 with the ACL line, fail-closed on a missing or malformed ACL line (a refused recall leaves the store copy in place); files are mode 0600; the round trip is lossless; a load restores the same ACL.

## Settings

| Setting | Where | Meaning |
|---|---|---|
| `MEMNET_EXPIRE_SNAPSHOT_DIR` | single node, or the store node | The store directory (`MEMNET_SNAPSHOT_DIR` is its alias). |
| `MEMNET_EXPIRE_STORE_NODE=1` | the store node | This serve holds the store and answers for it. Needs the directory and the token. |
| `MEMNET_EXPIRE_STORE_REMOTE=host:port` | every other cluster node | The store node's serve (tailnet address). Needs the token. Setting it together with a local directory or `MEMNET_EXPIRE_STORE_NODE` is refused (`config_conflict`: a second, different store). |
| `MEMNET_EXPIRE_STORE_TOKEN` | the store node and every node that sets `MEMNET_EXPIRE_STORE_REMOTE` | Shared token for the store requests. Same value on every node; keep it in the unit's environment file, mode 0600, never in a repo. |
| `MEMNET_EXPIRE_STORE_CLUSTER=1` | every cluster node | Marks a cluster node: the single-node default below does not count as a store, so a node that forgot to declare one refuses to start. |

## Setup steps (required)

1. **Single node.** Nothing to add: with `MEMNET_SAVE_ON_EXPIRE=1` the default `<MEMNET_STATE_DIR>/expire-snapshots` is the node's declared store, or set `MEMNET_EXPIRE_SNAPSHOT_DIR` to your own directory.
2. **Cluster: create the store directory** on the store node, owned by the serve user, mode 0700. SysteMirage: `/srv/labraid/memnet-expired` on pi-labour's RAID (mounted at `/srv/labraid`). The path is configuration, not code.
3. **Cluster: point the store node's serve at it** (`MEMNET_EXPIRE_STORE_NODE=1`, `MEMNET_EXPIRE_SNAPSHOT_DIR=<dir>`, `MEMNET_EXPIRE_STORE_TOKEN`, `MEMNET_EXPIRE_STORE_CLUSTER=1`), and **point every other node at the store node's serve over the tailnet** (`MEMNET_EXPIRE_STORE_REMOTE=<store node tailnet address>:<serve port>`, the same token, `MEMNET_EXPIRE_STORE_CLUSTER=1`). Not a mount.
4. **Start each node** and check that it did not refuse for a missing store: an `expire_store_undeclared` or `config_conflict` error at start names the setting to fix.

## Limits

- Old per-node expire files are not moved into the store. Move them by hand into the store directory (as `{id}.snap`, mode 0600) if you want them recalled from other nodes.
- The folder bound (`MEMNET_EXPIRE_SNAPSHOT_MAX_FILES`, `MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES`, #322) applies at the store node only: set it there.
- A snapshot travels in one wire frame, so a session whose snapshot exceeds `MEMNET_SERVE_MAX_FRAME_BYTES` cannot be saved to a remote store (the save fails loudly and the session stays in RAM).
- A recall takes the store copy as `{id}.snap.claim` until the load ends. If the loading node dies in that window, rename the file back to `{id}.snap`.
