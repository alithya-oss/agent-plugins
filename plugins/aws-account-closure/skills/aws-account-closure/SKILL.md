---
name: aws-account-closure
description: This skill should be used when the user asks to "close AWS accounts", "fermer des comptes AWS", "suspend an AWS account", "move accounts to the Suspended OU", "decommission a sandbox account", or needs to retire unused accounts of an AWS Organizations organization managed by Landing Zone Accelerator (LZA).
---

# AWS account closure

Retire unused accounts with `scripts/close_accounts.py`. The script is read-only and dry-run by default. Closing an account is reversible only within the 90-day post-closure window, so a human must say "go" before any change.

## Workflow

1. **Verify (read-only).** Run the script with `--profile <management-profile>` and one `--account ID=Name` per account. It checks that each ID matches its name, shows the current OU, and reports 60-day spend by account and service. Add `--resource-role <role>` to inventory resources with the Resource Groups Tagging API when that role is assumable. Without access, the report says so.
2. **Report and stop.** Post the findings on the issue. Flag anything unexpected: an ID/name mismatch, an account that is not `ACTIVE`, recent spend, or resources. Do not continue without an explicit "go" from a workspace member.
3. **Open the config merge request first.** With the "go", run with `--open-mr --config-repo <checkout> --go-reference <comment URL>`. The script removes the account entries from `accounts-config.yaml` on a new branch, commits with a sign-off, pushes, and opens a GitLab merge request with `glab`. It never edits the default branch and never merges.
4. **Move, then close.** Run with `--move --go-reference <ref>`, then with `--close --go-reference <ref> --mr-url <MR URL>`. `--close` refuses to run unless every account already sits in the suspended OU. If verification found recent spend, it also needs `--accept-spend-risk`.
5. **Merge the MR** (human or CI) before the next LZA pipeline run, then post the evidence: OU placement and account status per account. The script's final verification prints both.

## Rules

- Never hard-code credentials or account IDs. The profile and the accounts are inputs.
- Use a profile in the organization's management account. The script refuses to change anything otherwise.
- Never close the management account. The script rejects it.
- Do not widen the scope: one run covers only the listed accounts.
- Stop and report on any failure. Do not work around a denied call.

## Flags

| Flag | Effect |
|---|---|
| (none) | Verify only. |
| `--open-mr` | Open the config MR. Needs `--config-repo` and `--go-reference`. |
| `--move` | Move the accounts to the suspended OU. Needs `--go-reference`. |
| `--close` | Close the accounts. Needs `--go-reference` and `--mr-url`. |
| `--accept-spend-risk` | Accept that the accounts have recent spend. |

Install `boto3` in a virtual environment inside the working directory. `glab` and `git` are needed for `--open-mr`.
