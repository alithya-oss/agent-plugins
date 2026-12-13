---
"agent-plugins": minor
---

Add the `aws-cloud-operator` plugin with the `AWS cloud operator` agent (Multica, KiroCrew, Kiro) for Landing Zone Accelerator operations, bundling 11 AWS skills from the Agent Toolkit for AWS. A weekly `Sync AWS Toolkit Skills` workflow (Mondays 06:00 UTC, also `workflow_dispatch`) refreshes them with `aws agent-toolkit add-skill` and opens a pull request when they change.
