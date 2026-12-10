---
"agent-plugins": minor
---

Add the `aws-account-closure` plugin with the `aws-account-closure-operator` agent (Multica, KiroCrew, Kiro). Its `aws-account-closure` skill drives `close_accounts.py`, which verifies account IDs against names, reports spend and resources, opens the Landing Zone Accelerator config merge request, moves accounts to the `Suspended` OU, then closes them. The script is read-only by default. Each change needs an explicit flag and a human approval reference.
