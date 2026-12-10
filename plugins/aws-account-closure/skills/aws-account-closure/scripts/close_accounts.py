#!/usr/bin/env python3
"""Verify, then retire unused AWS accounts of a Landing Zone Accelerator organization.

Read-only and dry-run by default. Each change needs an explicit flag and a
human approval reference:

  verify (default)  check IDs against names, show OUs, report spend and resources
  --open-mr         remove the account entries from the LZA config on a new branch
                    and open a GitLab merge request (never merges, never pushes
                    to the default branch)
  --move            move the accounts to the suspended OU
  --close           close the accounts (needs --mr-url, accounts already suspended)

Example (verify only):
  close_accounts.py --profile mgmt-admin \\
      --account 111111111111=SandboxOne --account 222222222222=SandboxTwo

Requires: boto3 (pip install boto3). --open-mr also needs git and glab.
Credentials come from the AWS profile. Nothing is hard-coded.
"""
import argparse
import datetime
import json
import re
import subprocess
import sys

ACCOUNT_ID_RE = re.compile(r"^\d{12}$")


class Abort(Exception):
    """A check failed. Stop and report; do not work around it."""


# ---------------------------------------------------------------- pure helpers

def parse_accounts(pairs):
    """['123456789012=Name', ...] -> {'123456789012': 'Name'}."""
    accounts = {}
    for pair in pairs:
        account_id, sep, name = pair.partition("=")
        account_id, name = account_id.strip(), name.strip()
        if not sep or not name or not ACCOUNT_ID_RE.match(account_id):
            raise Abort(f"--account must look like 123456789012=AccountName, got {pair!r}")
        if account_id in accounts:
            raise Abort(f"duplicate account ID {account_id}")
        accounts[account_id] = name
    if not accounts:
        raise Abort("at least one --account ID=Name is required")
    return accounts


def remove_account_entries(text, names):
    """Remove `  - name: <name>` list entries (with their indented body) from LZA YAML.

    Returns (new_text, removed_names). Raises Abort unless each name matches exactly once.
    """
    removed = []
    for name in names:
        pattern = re.compile(r"^  - name: %s[ \t]*\n(?:    .*\n)*" % re.escape(name), re.M)
        matches = pattern.findall(text)
        if len(matches) != 1:
            raise Abort(f"expected exactly one config entry named {name!r}, found {len(matches)}")
        text = pattern.sub("", text, count=1)
        removed.append(name)
    return text, removed


def check_names(expected, actual):
    """Return a list of mismatch messages between expected {id: name} and actual {id: dict}."""
    problems = []
    for account_id, name in expected.items():
        found = actual.get(account_id)
        if found is None:
            problems.append(f"{account_id}: not found in the organization")
        elif found["Name"] != name:
            problems.append(f"{account_id}: name is {found['Name']!r}, expected {name!r}")
        elif found["Status"] != "ACTIVE":
            problems.append(f"{account_id}: status is {found['Status']}, expected ACTIVE")
    return problems


def check_change_flags(args):
    """Validate flag combinations. Every change needs a human approval reference."""
    changing = args.open_mr or args.move or args.close
    if changing and not args.go_reference:
        raise Abort("--go-reference is required for --open-mr, --move and --close "
                    "(link or ID of the explicit human approval)")
    if args.open_mr and not args.config_repo:
        raise Abort("--open-mr needs --config-repo <path to the LZA config checkout>")
    if args.close and not args.mr_url:
        raise Abort("--close needs --mr-url (the config merge request must exist first)")


# ------------------------------------------------------------------ AWS access

def make_clients(profile):
    try:
        import boto3
    except ImportError:
        raise Abort("boto3 is missing: python3 -m venv .venv && .venv/bin/pip install boto3")
    session = boto3.Session(profile_name=profile)
    return session, {
        "org": session.client("organizations", region_name="us-east-1"),
        "ce": session.client("ce", region_name="us-east-1"),
        "sts": session.client("sts", region_name="us-east-1"),
    }


def list_accounts(org):
    accounts = {}
    for page in org.get_paginator("list_accounts").paginate():
        for account in page["Accounts"]:
            accounts[account["Id"]] = account
    return accounts


def require_management_account(clients):
    caller = clients["sts"].get_caller_identity()["Account"]
    management = clients["org"].describe_organization()["Organization"]["MasterAccountId"]
    if caller != management:
        raise Abort(f"the profile is in account {caller}, not the management account {management}")
    return management


def find_ou_id(org, ou_name):
    root_id = org.list_roots()["Roots"][0]["Id"]
    matches = []
    for page in org.get_paginator("list_organizational_units_for_parent").paginate(ParentId=root_id):
        matches += [ou for ou in page["OrganizationalUnits"] if ou["Name"] == ou_name]
    if len(matches) != 1:
        raise Abort(f"expected exactly one top-level OU named {ou_name!r}, found {len(matches)}")
    return matches[0]["Id"]


def parent_of(org, account_id):
    return org.list_parents(ChildId=account_id)["Parents"][0]["Id"]


def spend_report(ce, account_ids, today=None):
    """60-day monthly spend and 7-day daily spend per account, in USD."""
    today = today or datetime.date.today()
    flt = {"Dimensions": {"Key": "LINKED_ACCOUNT", "Values": list(account_ids)}}
    group = [{"Type": "DIMENSION", "Key": "LINKED_ACCOUNT"}]
    cost = ["UnblendedCost"]

    def run(start, end, granularity, group_by):
        result = ce.get_cost_and_usage(
            TimePeriod={"Start": start.isoformat(), "End": end.isoformat()},
            Granularity=granularity, Metrics=cost, Filter=flt, GroupBy=group_by)
        return result["ResultsByTime"]

    total, recent, services = {}, {}, {}
    for period in run(today - datetime.timedelta(days=60), today, "MONTHLY", group):
        for g in period["Groups"]:
            total[g["Keys"][0]] = total.get(g["Keys"][0], 0.0) + float(g["Metrics"]["UnblendedCost"]["Amount"])
    for period in run(today - datetime.timedelta(days=7), today, "DAILY", group):
        for g in period["Groups"]:
            recent[g["Keys"][0]] = recent.get(g["Keys"][0], 0.0) + float(g["Metrics"]["UnblendedCost"]["Amount"])
    for account_id in account_ids:
        by_service = {}
        one = {"Dimensions": {"Key": "LINKED_ACCOUNT", "Values": [account_id]}}
        result = ce.get_cost_and_usage(
            TimePeriod={"Start": (today - datetime.timedelta(days=30)).isoformat(), "End": today.isoformat()},
            Granularity="MONTHLY", Metrics=cost, Filter=one,
            GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}])
        for period in result["ResultsByTime"]:
            for g in period["Groups"]:
                by_service[g["Keys"][0]] = by_service.get(g["Keys"][0], 0.0) + float(g["Metrics"]["UnblendedCost"]["Amount"])
        services[account_id] = {k: round(v, 2) for k, v in sorted(by_service.items(), key=lambda x: -x[1]) if v >= 0.5}
    return {a: {"usd_60d": round(total.get(a, 0.0), 2), "usd_7d": round(recent.get(a, 0.0), 2),
                "top_services_30d": services[a]} for a in account_ids}


def resource_report(session, account_id, role_name, regions):
    """Tagged-resource inventory through an assumed role. Reports the gap if access is denied."""
    if not role_name:
        return {"status": "not-checked", "detail": "no --resource-role given"}
    try:
        creds = session.client("sts", region_name="us-east-1").assume_role(
            RoleArn=f"arn:aws:iam::{account_id}:role/{role_name}",
            RoleSessionName="account-closure-verify")["Credentials"]
    except Exception as error:  # access denied is an expected, reportable outcome
        return {"status": "no-access", "detail": str(error)[:200]}
    import boto3
    count = {}
    for region in regions:
        client = boto3.client("resourcegroupstaggingapi", region_name=region,
                              aws_access_key_id=creds["AccessKeyId"],
                              aws_secret_access_key=creds["SecretAccessKey"],
                              aws_session_token=creds["SessionToken"])
        count[region] = sum(len(p["ResourceTagMappingList"])
                            for p in client.get_paginator("get_resources").paginate())
    return {"status": "checked", "tagged_resources_by_region": count,
            "detail": "tagged resources only: untagged resources are not listed"}


# ---------------------------------------------------------------- config MR

def run(cmd, cwd):
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise Abort(f"{' '.join(cmd)} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.strip()


def open_config_mr(repo, config_file, names, go_reference, base_branch=None):
    """Branch from the default branch, remove the entries, commit with sign-off, push, open the MR."""
    if run(["git", "status", "--porcelain"], repo):
        raise Abort("the config checkout has uncommitted changes")
    if base_branch is None:
        try:
            base_branch = run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], repo).split("/", 1)[1]
        except Abort:
            base_branch = "main"
    run(["git", "fetch", "origin", base_branch], repo)
    branch = "chore/close-accounts-" + datetime.date.today().strftime("%Y%m%d") + "-" + "-".join(
        re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-") for n in names)[:60]
    if branch == base_branch:
        raise Abort("refusing to work on the default branch")
    run(["git", "checkout", "-b", branch, f"origin/{base_branch}"], repo)
    path = f"{repo}/{config_file}"
    with open(path) as handle:
        text = handle.read()
    new_text, removed = remove_account_entries(text, names)
    with open(path, "w") as handle:
        handle.write(new_text)
    message = (f"chore(accounts): remove {', '.join(removed)} before closure\n\n"
               f"The accounts are moved to the Suspended OU and closed. Approval: {go_reference}\n")
    run(["git", "commit", "-s", "-am", message], repo)
    run(["git", "push", "-u", "origin", branch], repo)
    out = run(["glab", "mr", "create", "--source-branch", branch, "--target-branch", base_branch,
               "--title", f"chore(accounts): remove {len(removed)} unused account(s) before closure",
               "--description", f"Removes {', '.join(removed)} from `{config_file}`. "
               f"Merge after the OU moves and before the next LZA pipeline run. Approval: {go_reference}",
               "--yes"], repo)
    return out.splitlines()[-1]


# ------------------------------------------------------------------- main flow

def build_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--profile", required=True, help="AWS profile in the organization's management account")
    p.add_argument("--account", action="append", default=[], metavar="ID=Name",
                   help="account to retire; repeat for each account")
    p.add_argument("--suspended-ou", default="Suspended", help="name of the top-level OU (default: Suspended)")
    p.add_argument("--resource-role", help="role to assume in each account to inventory tagged resources")
    p.add_argument("--regions", default="ca-central-1,us-east-1", help="regions for the resource inventory")
    p.add_argument("--go-reference", help="link or ID of the explicit human approval (required for any change)")
    p.add_argument("--open-mr", action="store_true", help="open the config merge request")
    p.add_argument("--config-repo", help="path to the LZA config checkout (for --open-mr)")
    p.add_argument("--config-file", default="accounts-config.yaml")
    p.add_argument("--base-branch", help="MR target branch (default: the remote default branch)")
    p.add_argument("--move", action="store_true", help="move the accounts to the suspended OU")
    p.add_argument("--close", action="store_true", help="close the accounts (irreversible after 90 days)")
    p.add_argument("--mr-url", help="URL of the config merge request (required for --close)")
    p.add_argument("--accept-spend-risk", action="store_true",
                   help="accept that the accounts had spend in the last 7 days")
    p.add_argument("--json", action="store_true", help="print the final report as JSON")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        expected = parse_accounts(args.account)
        check_change_flags(args)
        session, clients = make_clients(args.profile)
        org = clients["org"]
        management = require_management_account(clients)
        if management in expected:
            raise Abort("the management account cannot be closed")

        everything = list_accounts(org)
        problems = check_names(expected, everything)
        if problems:
            raise Abort("verification failed:\n  " + "\n  ".join(problems))
        suspended_ou = find_ou_id(org, args.suspended_ou)

        report = {"management_account": management, "suspended_ou": suspended_ou, "accounts": {}}
        spend = spend_report(clients["ce"], list(expected))
        regions = [r for r in args.regions.split(",") if r]
        for account_id, name in expected.items():
            report["accounts"][account_id] = {
                "name": name, "status": everything[account_id]["Status"],
                "ou": parent_of(org, account_id), "spend": spend[account_id],
                "resources": resource_report(session, account_id, args.resource_role, regions)}

        active_spend = [a for a, r in report["accounts"].items() if r["spend"]["usd_7d"] > 0]
        mode = "VERIFY ONLY (dry-run)" if not (args.open_mr or args.move or args.close) else "CHANGE"
        print(f"Mode: {mode}")

        if args.open_mr:
            report["mr_url"] = open_config_mr(args.config_repo, args.config_file, list(expected.values()),
                                              args.go_reference, args.base_branch)
        if args.move:
            for account_id in expected:
                current = parent_of(org, account_id)
                if current != suspended_ou:
                    org.move_account(AccountId=account_id, SourceParentId=current,
                                     DestinationParentId=suspended_ou)
        if args.close:
            misplaced = [a for a in expected if parent_of(org, a) != suspended_ou]
            if misplaced:
                raise Abort(f"not in the {args.suspended_ou} OU yet (run --move first): {', '.join(misplaced)}")
            if active_spend and not args.accept_spend_risk:
                raise Abort("accounts with spend in the last 7 days: " + ", ".join(active_spend)
                            + ". Add --accept-spend-risk after the owner accepts it.")
            for account_id in expected:
                org.close_account(AccountId=account_id)

        if args.move or args.close:
            for account_id in expected:
                account = org.describe_account(AccountId=account_id)["Account"]
                report["accounts"][account_id].update(
                    ou_after=parent_of(org, account_id), status_after=account["Status"],
                    state_after=account.get("State"))
        report["mode"] = mode
        print(json.dumps(report, indent=2) if args.json else format_report(report))
        return 0
    except Abort as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1


def format_report(report):
    lines = [f"Management account: {report['management_account']}  Suspended OU: {report['suspended_ou']}"]
    for account_id, a in report["accounts"].items():
        lines.append(f"- {a['name']} ({account_id}): {a['status']}, OU {a.get('ou_after', a['ou'])}"
                     + (f", state {a['state_after']}" if "state_after" in a else ""))
        lines.append(f"    spend: ${a['spend']['usd_60d']} over 60 days, ${a['spend']['usd_7d']} over 7 days")
        for service, amount in a["spend"]["top_services_30d"].items():
            lines.append(f"      {service}: ${amount}")
        lines.append(f"    resources: {a['resources']['status']} {a['resources'].get('detail', '')}")
    if "mr_url" in report:
        lines.append(f"Config MR: {report['mr_url']}")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
