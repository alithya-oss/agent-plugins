import argparse
import datetime
import unittest
from unittest import mock

import close_accounts as ca

CONFIG = """workloadAccounts:
  - name: Keep
    email: keep@example.com
    organizationalUnit: A
  - name: Drop
    description: |
      multi line
    email: drop@example.com
    organizationalUnit: B
  - name: AlsoKeep
    email: also@example.com
    organizationalUnit: A
"""


def args(**kw):
    base = dict(open_mr=False, move=False, close=False, go_reference=None, config_repo=None, mr_url=None)
    base.update(kw)
    return argparse.Namespace(**base)


class ParseTests(unittest.TestCase):
    def test_parse_ok(self):
        self.assertEqual(ca.parse_accounts(["123456789012=Name"]), {"123456789012": "Name"})

    def test_parse_rejects_bad_id_missing_name_and_duplicates(self):
        for bad in (["12345=Name"], ["123456789012"], ["123456789012="], []):
            with self.assertRaises(ca.Abort):
                ca.parse_accounts(bad)
        with self.assertRaises(ca.Abort):
            ca.parse_accounts(["123456789012=A", "123456789012=B"])


class ConfigTests(unittest.TestCase):
    def test_remove_entry_only_removes_target(self):
        text, removed = ca.remove_account_entries(CONFIG, ["Drop"])
        self.assertEqual(removed, ["Drop"])
        self.assertNotIn("Drop", text)
        self.assertNotIn("multi line", text)
        self.assertIn("name: Keep", text)
        self.assertIn("name: AlsoKeep", text)

    def test_unknown_or_prefix_name_aborts(self):
        with self.assertRaises(ca.Abort):
            ca.remove_account_entries(CONFIG, ["Missing"])
        with self.assertRaises(ca.Abort):
            ca.remove_account_entries(CONFIG, ["Also"])  # must not match AlsoKeep


class NameCheckTests(unittest.TestCase):
    def test_mismatch_missing_and_inactive(self):
        actual = {"1": {"Name": "A", "Status": "ACTIVE"}, "2": {"Name": "Other", "Status": "ACTIVE"},
                  "3": {"Name": "C", "Status": "SUSPENDED"}}
        problems = ca.check_names({"1": "A", "2": "B", "3": "C", "4": "D"}, actual)
        self.assertEqual(len(problems), 3)
        self.assertEqual(ca.check_names({"1": "A"}, actual), [])


class FlagTests(unittest.TestCase):
    def test_default_is_read_only(self):
        ca.check_change_flags(args())

    def test_changes_need_go_reference(self):
        for flag in ("open_mr", "move", "close"):
            with self.assertRaises(ca.Abort):
                ca.check_change_flags(args(**{flag: True, "config_repo": "x", "mr_url": "u"}))

    def test_close_needs_mr_url_and_mr_needs_repo(self):
        with self.assertRaises(ca.Abort):
            ca.check_change_flags(args(close=True, go_reference="ref"))
        with self.assertRaises(ca.Abort):
            ca.check_change_flags(args(open_mr=True, go_reference="ref"))
        ca.check_change_flags(args(close=True, go_reference="ref", mr_url="u"))


class FakeOrg:
    def __init__(self, parent="ou-old"):
        self.calls = []
        self.parent = parent

    def describe_account(self, AccountId):
        return {"Account": {"Id": AccountId, "Status": "SUSPENDED", "State": "CLOSED"}}

    def describe_organization(self):
        return {"Organization": {"MasterAccountId": "999999999999"}}

    def get_paginator(self, name):
        outer = self
        class P:
            def paginate(self, **kw):
                if name == "list_accounts":
                    return [{"Accounts": [{"Id": "111111111111", "Name": "One", "Status": "ACTIVE"}]}]
                return [{"OrganizationalUnits": [{"Id": "ou-susp", "Name": "Suspended"}]}]
        return P()

    def list_roots(self):
        return {"Roots": [{"Id": "r-1"}]}

    def list_parents(self, ChildId):
        return {"Parents": [{"Id": self.parent}]}

    def move_account(self, **kw):
        self.calls.append(("move", kw))

    def close_account(self, **kw):
        self.calls.append(("close", kw))


class FakeCE:
    def get_cost_and_usage(self, **kw):
        groups = [{"Keys": ["111111111111"], "Metrics": {"UnblendedCost": {"Amount": "5.0"}}}]
        return {"ResultsByTime": [{"Groups": groups}]}


class MainFlowTests(unittest.TestCase):
    def run_main(self, argv, org):
        sts = mock.Mock()
        sts.get_caller_identity.return_value = {"Account": "999999999999"}
        clients = {"org": org, "ce": FakeCE(), "sts": sts}
        with mock.patch.object(ca, "make_clients", return_value=(mock.Mock(), clients)):
            return ca.main(["--profile", "p", "--account", "111111111111=One"] + argv)

    def test_default_run_changes_nothing(self):
        org = FakeOrg()
        self.assertEqual(self.run_main([], org), 0)
        self.assertEqual(org.calls, [])

    def test_name_mismatch_stops(self):
        org = FakeOrg()
        with mock.patch.object(ca, "make_clients") as m:
            m.return_value = (mock.Mock(), {"org": org, "ce": FakeCE(), "sts": mock.Mock(
                get_caller_identity=lambda: {"Account": "999999999999"})})
            rc = ca.main(["--profile", "p", "--account", "111111111111=Wrong"])
        self.assertEqual(rc, 1)

    def test_move_without_go_is_refused(self):
        org = FakeOrg()
        self.assertEqual(self.run_main(["--move"], org), 1)
        self.assertEqual(org.calls, [])

    def test_move_with_go_moves(self):
        org = FakeOrg()
        self.assertEqual(self.run_main(["--move", "--go-reference", "ref"], org), 0)
        self.assertEqual([c[0] for c in org.calls], ["move"])

    def test_close_refused_when_not_suspended_or_spend_not_accepted(self):
        org = FakeOrg()
        self.assertEqual(self.run_main(["--close", "--go-reference", "r", "--mr-url", "u"], org), 1)
        self.assertEqual(org.calls, [])

    def test_close_needs_spend_acceptance_then_closes(self):
        org = FakeOrg(parent="ou-susp")
        self.assertEqual(self.run_main(["--close", "--go-reference", "r", "--mr-url", "u"], org), 1)
        self.assertEqual(org.calls, [])
        self.assertEqual(self.run_main(["--close", "--go-reference", "r", "--mr-url", "u",
                                        "--accept-spend-risk"], org), 0)
        self.assertEqual([c[0] for c in org.calls], ["close"])

    def test_wrong_account_profile_stops(self):
        org = FakeOrg()
        sts = mock.Mock()
        sts.get_caller_identity.return_value = {"Account": "000000000000"}
        with mock.patch.object(ca, "make_clients", return_value=(mock.Mock(), {"org": org, "ce": FakeCE(), "sts": sts})):
            self.assertEqual(ca.main(["--profile", "p", "--account", "111111111111=One"]), 1)


if __name__ == "__main__":
    unittest.main()
