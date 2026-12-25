"""Offline pure-function gate: a sync proposal is not a stop/delete order.

In multi-agent setups, a shared sync ruling is often only a *proposal*
recorded for the owner to decide on. Treating it as an order can stop or
delete a task that is still live. This module checks, from evidence fields
alone, whether a proposed stop/delete may proceed:

- a proposal (or an unclassified directive) without explicit user approval
  never authorizes stop/delete;
- stopping/deleting a live target requires listed live-consequence
  evidence (what breaks, who is waiting, what is lost);
- missing or malformed key evidence never yields an "ok" verdict.

No I/O, no network, no clock. Unknown evidence fields are ignored and
never echoed back.
"""

DIRECTIVE_KINDS = ("proposal", "order", "unknown")
ACTIONS = ("stop", "delete", "keep", "modify")
TARGET_STATUSES = ("running", "scheduled", "idle", "completed", "unknown")

VERDICTS = (
    "insufficient_evidence",
    "blocked_proposal_not_order",
    "blocked_missing_consequence_evidence",
    "no_live_consequence",
    "ok_to_proceed",
)

FLAG_ORDER = (
    "unknown_fields_ignored",
    "dependents_unknown",
    "live_target",
    "modify_live_without_consequence",
    "proposal_not_order",
    "missing_consequence_evidence",
)

_KNOWN_FIELDS = frozenset(
    {
        "directive_kind",
        "action",
        "target_status",
        "has_dependents",
        "consequence_items",
        "user_approved",
    }
)


def _ordered(flags):
    return [f for f in FLAG_ORDER if f in flags]


def _result(verdict, flags, reasons, live, consequence_count):
    return {
        "verdict": verdict,
        "flags": _ordered(flags),
        "reasons": list(reasons),
        "live": live,
        "consequence_count": consequence_count,
    }


def _is_exact_str(value):
    return type(value) is str


def _is_bool_or_none(value):
    return value is None or type(value) is bool


def check_sync_action(evidence):
    """Decide whether a sync-driven action may proceed, from evidence only.

    evidence keys:
      directive_kind: "proposal" | "order" | "unknown"   (required)
      action: "stop" | "delete" | "keep" | "modify"      (required)
      target_status: "running" | "scheduled" | "idle" |
                     "completed" | "unknown"             (required)
      has_dependents: bool | None   (default None = unknown)
      consequence_items: list[str] | None
          Listed live-consequence evidence items (default None = none).
      user_approved: bool | None    (default None = no approval evidence)

    Returns a dict with verdict / flags / reasons / live /
    consequence_count. ``live`` is True/False, or None when liveness
    cannot be established from the evidence.
    """
    flags = set()
    if not isinstance(evidence, dict):
        return _result(
            "insufficient_evidence", flags, ["evidence_not_dict"], None, 0
        )

    if set(evidence) - _KNOWN_FIELDS:
        flags.add("unknown_fields_ignored")

    directive_kind = evidence.get("directive_kind")
    action = evidence.get("action")
    target_status = evidence.get("target_status")
    has_dependents = evidence.get("has_dependents")
    consequence_items = evidence.get("consequence_items")
    user_approved = evidence.get("user_approved")

    reasons = []
    if not _is_exact_str(directive_kind) or directive_kind not in DIRECTIVE_KINDS:
        reasons.append("invalid_directive_kind")
    if not _is_exact_str(action) or action not in ACTIONS:
        reasons.append("invalid_action")
    if not _is_exact_str(target_status) or target_status not in TARGET_STATUSES:
        reasons.append("invalid_target_status")
    if not _is_bool_or_none(has_dependents):
        reasons.append("invalid_has_dependents")
    if not _is_bool_or_none(user_approved):
        reasons.append("invalid_user_approved")

    consequence_count = 0
    if consequence_items is not None:
        if type(consequence_items) is not list or any(
            not _is_exact_str(item) or not item.strip()
            for item in consequence_items
        ):
            reasons.append("invalid_consequence_items")
        else:
            consequence_count = len(
                {item.strip() for item in consequence_items}
            )

    if reasons:
        return _result(
            "insufficient_evidence", flags, reasons, None, consequence_count
        )

    if has_dependents is None:
        flags.add("dependents_unknown")

    if target_status in ("running", "scheduled") or has_dependents is True:
        live = True
    elif target_status in ("idle", "completed") and has_dependents is False:
        live = False
    else:
        live = None
    if live is True:
        flags.add("live_target")

    if action == "keep":
        return _result("ok_to_proceed", flags, ["keep_action"], live,
                       consequence_count)
    if action == "modify":
        if live is True and consequence_count == 0:
            flags.add("modify_live_without_consequence")
        return _result("ok_to_proceed", flags, ["modify_action"], live,
                       consequence_count)

    # stop / delete from here on.
    if directive_kind == "unknown" and user_approved is not True:
        return _result(
            "insufficient_evidence",
            flags,
            ["unknown_directive_without_approval"],
            live,
            consequence_count,
        )
    if directive_kind == "proposal" and user_approved is not True:
        flags.add("proposal_not_order")
        return _result(
            "blocked_proposal_not_order",
            flags,
            ["proposal_without_user_approval"],
            live,
            consequence_count,
        )

    if live is None:
        if target_status == "unknown":
            return _result(
                "insufficient_evidence",
                flags,
                ["target_status_unknown"],
                live,
                consequence_count,
            )
        # idle/completed but dependents unknown: stop is reversible,
        # delete is not.
        if action == "delete":
            return _result(
                "insufficient_evidence",
                flags,
                ["delete_with_unknown_dependents"],
                live,
                consequence_count,
            )
        return _result(
            "no_live_consequence",
            flags,
            ["target_not_live_dependents_unknown"],
            live,
            consequence_count,
        )

    if live is False:
        return _result(
            "no_live_consequence",
            flags,
            ["target_not_live"],
            live,
            consequence_count,
        )

    if consequence_count == 0:
        flags.add("missing_consequence_evidence")
        return _result(
            "blocked_missing_consequence_evidence",
            flags,
            ["live_target_without_consequence_items"],
            live,
            consequence_count,
        )

    return _result(
        "ok_to_proceed",
        flags,
        ["authorized_with_consequence_evidence"],
        live,
        consequence_count,
    )
