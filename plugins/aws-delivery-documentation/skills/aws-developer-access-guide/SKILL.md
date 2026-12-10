---
name: aws-developer-access-guide
description: This skill should be used when the user asks to "write a developer guide", "guide développeur", "end-user documentation", "documentation de livraison", "how do developers access the account/cluster", or needs the Alithya French guide for accessing an AWS account and its EKS cluster (AWS CLI SSO profiles, kubeconfig, access tests, k9s, Freelens with the Flux, Gateway API and CloudNativePG extensions, WSL2 tip).
---

# AWS developer access guide

Produce the French end-user guide that tells developers how to reach a delivered AWS account and its EKS cluster. The template is `references/developer-access-guide.fr.md`; `references/placeholders.md` lists every `{{PLACEHOLDER}}` and the read-only command that gives its value.

## Workflow

1. Copy `references/developer-access-guide.fr.md` to the target location, for example `docs/developers/<account>.md`, or the working directory when the guide is delivered as an attachment.
2. Collect every value with the read-only commands of `references/placeholders.md`. Use the real environment, never memory or the issue text alone.
3. Replace every `{{PLACEHOLDER}}`. Check that none is left: `grep -n '{{' <file>` must return nothing.
4. Adapt the access tables to what the cluster really grants (step "Access entries" in `references/placeholders.md`). Remove the rows of groups that have no assignment on the account, or keep them with a note that the access is pending.
5. Keep `draft: true` in the front matter until a human reviews the guide.
6. If a PDF is requested, load the `markdown-pdf-export` skill.

## Rules

- Write in French unless the requester asks for another language. Keep commands, file names, and AWS identifiers unchanged.
- Read-only only. Never create, change, or delete AWS resources to write the guide.
- Never put secrets, tokens, access keys, or personal data other than the support contact into the guide.
- Keep the section order: prerequisites (groups), 1 tools, 2 AWS CLI, 3 kubeconfig, 4 access tests (4.1 CLI, 4.2 k9s, 4.3 Freelens, 4.4 common errors), 5 WSL2 tip.
- One AWS CLI profile per permission set the developer can get. One kube context per EKS access level.
- Tool versions: kubectl may differ from the cluster by one minor version at most. Freelens extensions require Freelens 2.0 or later.
- State what you could not verify (for example commands you could not run on Windows or WSL2) in your hand-off message, not in the guide.

## Freelens extensions

| Extension | npm package | Needs in the cluster |
|---|---|---|
| Flux | `@freelensapp/fluxcd-extension` | Flux v2 controllers |
| Gateway API | `@freelensapp/gateway-api-extension` | Gateway API CRDs |
| CloudNativePG | `@freelensapp/cnpg-extension` | CloudNativePG operator |

Install them from Freelens, Extensions (`Ctrl`+`Shift`+`E`), by package name. A menu stays empty when the cluster lacks the matching CRDs; say so in the guide.
