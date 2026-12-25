import os
import sys
import unittest

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "src")
)

from sync_proposal_consequence import FLAG_ORDER, check_sync_action


def ev(**overrides):
    base = {
        "directive_kind": "order",
        "action": "stop",
        "target_status": "running",
        "has_dependents": False,
        "consequence_items": ["example: a waiter loses its result"],
        "user_approved": None,
    }
    base.update(overrides)
    return base


class TestCheckSyncAction(unittest.TestCase):
    def test_order_stop_live_with_consequence_ok(self):
        r = check_sync_action(ev())
        self.assertEqual(r["verdict"], "ok_to_proceed")
        self.assertIs(r["live"], True)
        self.assertEqual(r["consequence_count"], 1)

    def test_proposal_stop_live_blocked(self):
        r = check_sync_action(ev(directive_kind="proposal"))
        self.assertEqual(r["verdict"], "blocked_proposal_not_order")
        self.assertIn("proposal_not_order", r["flags"])

    def test_proposal_delete_idle_still_blocked(self):
        r = check_sync_action(
            ev(directive_kind="proposal", action="delete",
               target_status="idle")
        )
        self.assertEqual(r["verdict"], "blocked_proposal_not_order")

    def test_proposal_with_user_approval_and_consequence_ok(self):
        r = check_sync_action(
            ev(directive_kind="proposal", user_approved=True)
        )
        self.assertEqual(r["verdict"], "ok_to_proceed")

    def test_unknown_directive_without_approval_insufficient(self):
        r = check_sync_action(ev(directive_kind="unknown"))
        self.assertEqual(r["verdict"], "insufficient_evidence")

    def test_unknown_directive_with_approval_ok(self):
        r = check_sync_action(
            ev(directive_kind="unknown", user_approved=True)
        )
        self.assertEqual(r["verdict"], "ok_to_proceed")

    def test_live_without_consequence_blocked(self):
        r = check_sync_action(ev(consequence_items=[]))
        self.assertEqual(
            r["verdict"], "blocked_missing_consequence_evidence"
        )
        r = check_sync_action(ev(consequence_items=None))
        self.assertEqual(
            r["verdict"], "blocked_missing_consequence_evidence"
        )

    def test_scheduled_is_live(self):
        r = check_sync_action(
            ev(target_status="scheduled", consequence_items=[])
        )
        self.assertEqual(
            r["verdict"], "blocked_missing_consequence_evidence"
        )
        self.assertIs(r["live"], True)

    def test_dependents_make_idle_live(self):
        r = check_sync_action(
            ev(target_status="idle", has_dependents=True,
               consequence_items=[])
        )
        self.assertIs(r["live"], True)
        self.assertEqual(
            r["verdict"], "blocked_missing_consequence_evidence"
        )

    def test_completed_no_dependents_no_live_consequence(self):
        r = check_sync_action(
            ev(action="delete", target_status="completed",
               consequence_items=[])
        )
        self.assertEqual(r["verdict"], "no_live_consequence")
        self.assertIs(r["live"], False)

    def test_idle_unknown_dependents_stop_vs_delete(self):
        r = check_sync_action(
            ev(target_status="idle", has_dependents=None,
               consequence_items=[])
        )
        self.assertEqual(r["verdict"], "no_live_consequence")
        self.assertIn("dependents_unknown", r["flags"])
        r = check_sync_action(
            ev(action="delete", target_status="idle",
               has_dependents=None, consequence_items=[])
        )
        self.assertEqual(r["verdict"], "insufficient_evidence")

    def test_unknown_target_status_insufficient(self):
        r = check_sync_action(ev(target_status="unknown"))
        self.assertEqual(r["verdict"], "insufficient_evidence")
        self.assertIsNone(r["live"])

    def test_keep_and_modify_ok(self):
        r = check_sync_action(
            ev(action="keep", directive_kind="proposal")
        )
        self.assertEqual(r["verdict"], "ok_to_proceed")
        r = check_sync_action(ev(action="modify", consequence_items=[]))
        self.assertEqual(r["verdict"], "ok_to_proceed")
        self.assertIn("modify_live_without_consequence", r["flags"])

    def test_missing_required_fields_never_ok(self):
        for key in ("directive_kind", "action", "target_status"):
            e = ev()
            del e[key]
            self.assertEqual(
                check_sync_action(e)["verdict"], "insufficient_evidence"
            )

    def test_non_dict_evidence(self):
        for bad in (None, "stop", 1, [("action", "stop")]):
            self.assertEqual(
                check_sync_action(bad)["verdict"],
                "insufficient_evidence",
            )

    def test_bool_impersonation_rejected(self):
        for key in ("has_dependents", "user_approved"):
            for bad in (1, 0, "true"):
                r = check_sync_action(ev(**{key: bad}))
                self.assertEqual(r["verdict"], "insufficient_evidence")

    def test_str_subclass_rejected(self):
        class S(str):
            pass

        r = check_sync_action(ev(directive_kind=S("order")))
        self.assertEqual(r["verdict"], "insufficient_evidence")
        r = check_sync_action(ev(consequence_items=[S("example")]))
        self.assertEqual(r["verdict"], "insufficient_evidence")

    def test_invalid_consequence_items(self):
        for bad in ("example", [""], ["  "], [1], (("example",),)):
            r = check_sync_action(ev(consequence_items=bad))
            self.assertEqual(r["verdict"], "insufficient_evidence")

    def test_duplicate_consequence_items_counted_once(self):
        r = check_sync_action(
            ev(consequence_items=["example a", " example a ", "example b"])
        )
        self.assertEqual(r["consequence_count"], 2)

    def test_unknown_fields_ignored_not_echoed(self):
        r = check_sync_action(
            ev(private_note="do-not-echo-this", extra_field=123)
        )
        self.assertEqual(r["verdict"], "ok_to_proceed")
        self.assertIn("unknown_fields_ignored", r["flags"])
        self.assertNotIn("do-not-echo-this", repr(r))
        self.assertNotIn("private_note", repr(r))

    def test_enum_out_of_range(self):
        for key, bad in (
            ("directive_kind", "suggestion"),
            ("action", "pause"),
            ("target_status", "paused"),
        ):
            r = check_sync_action(ev(**{key: bad}))
            self.assertEqual(r["verdict"], "insufficient_evidence")

    def test_flags_follow_flag_order(self):
        r = check_sync_action(
            ev(directive_kind="proposal", has_dependents=None,
               extra_field=1)
        )
        self.assertEqual(
            r["flags"], [f for f in FLAG_ORDER if f in r["flags"]]
        )


if __name__ == "__main__":
    unittest.main()
