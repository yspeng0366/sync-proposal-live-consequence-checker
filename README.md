# sync-proposal-live-consequence-checker

An offline, pure-function gate for multi-agent setups: **a sync proposal
is not a stop/delete order.**

When several agents share a sync ledger, a recorded ruling is often only a
*proposal* for the owner to decide on. Treating it as an order can stop or
delete a task that is still live — a running job, a scheduled follow-up, or
work another agent is waiting on. Before anyone stops or deletes a live
target, the live consequences have to be listed as evidence.

## What it does

`check_sync_action(evidence)` takes evidence fields only (no I/O, no
network, no clock) and returns a verdict:

| Field | Values |
|---|---|
| `directive_kind` | `proposal` \| `order` \| `unknown` |
| `action` | `stop` \| `delete` \| `keep` \| `modify` |
| `target_status` | `running` \| `scheduled` \| `idle` \| `completed` \| `unknown` |
| `has_dependents` | `True` \| `False` \| `None` (unknown) |
| `consequence_items` | list of listed live-consequence evidence strings, or `None` |
| `user_approved` | `True` \| `False` \| `None` (no approval evidence) |

Verdicts, in priority order:

1. `insufficient_evidence` — key fields missing/malformed, an unclassified
   directive without approval, unknown target status, or a delete with
   unknown dependents. Missing evidence never yields "ok".
2. `blocked_proposal_not_order` — a proposal without explicit user
   approval never authorizes stop/delete, even for an idle target.
3. `blocked_missing_consequence_evidence` — the target is live
   (`running`/`scheduled`, or it has dependents) but no live-consequence
   items were listed.
4. `no_live_consequence` — the target is not live.
5. `ok_to_proceed` — authorized, with consequence evidence when live.

The result also carries ordered `flags`, machine-readable `reasons`,
`live` (`True`/`False`/`None` when liveness cannot be established), and
`consequence_count` (distinct items). Unknown evidence fields are ignored
and never echoed back. Booleans must be real booleans (`1`/`0` are
rejected) and strings must be exact `str`.

## Usage

```python
import sys
sys.path.insert(0, "src")
from sync_proposal_consequence import check_sync_action

result = check_sync_action({
    "directive_kind": "proposal",
    "action": "stop",
    "target_status": "running",
    "has_dependents": True,
    "consequence_items": [],
    "user_approved": None,
})
# result["verdict"] == "blocked_proposal_not_order"
```

See `config.example.yaml` for the evidence shape (all values are examples).

## Tests

```sh
python3 -m py_compile src/sync_proposal_consequence.py
python3 -m unittest discover -s tests -v
```

## Scope

This is a shell/template: the interface and the pure decision function.
It does not read any sync ledger, stop or delete anything, or talk to a
network — wiring it into an agent fleet is left to the adopter.

## License

MIT
