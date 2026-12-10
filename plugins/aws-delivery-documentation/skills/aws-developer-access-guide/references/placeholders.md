# Placeholders and read-only sources

Run the commands with a profile of the management or Identity Center delegated administrator account (`$MGMT`) and, for cluster data, a role inside the workload account (`$WL`). All commands are read-only.

| Placeholder | Meaning | Source |
|---|---|---|
| `{{ACCOUNT_NAME}}` | Account name | `aws organizations describe-account --account-id <id> --profile $MGMT --query Account.Name` |
| `{{ACCOUNT_ID}}` | 12-digit account ID | `aws organizations list-accounts --profile $MGMT --query "Accounts[?Name=='<name>'].Id"` |
| `{{REGION}}` | Home region of the cluster | Cluster ARN or the delivery issue |
| `{{REGION_LABEL}}` | Region name in French, for example `Canada central` | Derived from `{{REGION}}` |
| `{{CLUSTER_NAME}}` | EKS cluster name | `aws eks list-clusters --profile $WL` |
| `{{K8S_VERSION}}` | Cluster minor version, for example `1.34` | `aws eks describe-cluster --name <c> --query cluster.version` |
| `{{KUBECTL_VERSIONS}}` | Supported kubectl versions, for example `1.33, 1.34 ou 1.35` | `{{K8S_VERSION}}` plus or minus one minor |
| `{{SSO_START_URL}}` | AWS access portal URL | `aws sso-admin list-instances` then the portal URL shown in IAM Identity Center settings, or an existing `sso-session` block |
| `{{SSO_SESSION}}` | `sso-session` name used in `~/.aws/config` | Team convention, for example the portal subdomain |
| `{{PROFILE_PREFIX}}` | AWS CLI profile prefix, lowercase account name | Derived from `{{ACCOUNT_NAME}}` |
| `{{KUBE_CONTEXT}}` | Short kube context alias | Team convention, for example `<env><alias>` |
| `{{TEAM_NAME}}` / `{{TEAM_TAG}}` | Team receiving the account | Delivery issue |
| `{{SUPPORT_TEAM}}` | Team that grants access | Delivery issue |
| `{{GROUP_*}}` / `{{PS_*}}` | Identity Center groups and their permission sets on the account | See "Assignments" below |
| `{{DATE}}` | Writing date, ISO 8601 | Today |

## Assignments

List the permission sets provisioned to the account and the groups assigned to each:

```bash
I=$(aws sso-admin list-instances --profile $MGMT --query 'Instances[0].InstanceArn' --output text)
S=$(aws sso-admin list-instances --profile $MGMT --query 'Instances[0].IdentityStoreId' --output text)
for ps in $(aws sso-admin list-permission-sets-provisioned-to-account --instance-arn $I --account-id <id> --profile $MGMT --query 'PermissionSets[]' --output text); do
  n=$(aws sso-admin describe-permission-set --instance-arn $I --permission-set-arn $ps --profile $MGMT --query PermissionSet.Name --output text)
  for g in $(aws sso-admin list-account-assignments --instance-arn $I --account-id <id> --permission-set-arn $ps --profile $MGMT --query 'AccountAssignments[?PrincipalType==`GROUP`].PrincipalId' --output text); do
    echo "$n -> $(aws identitystore describe-group --identity-store-id $S --group-id $g --profile $MGMT --query DisplayName --output text)"
  done
done
```

A group named in the delivery issue but missing from this output has no access yet: say so in the guide.

## Access entries

Check which SSO roles can reach the cluster, and with which Kubernetes rights:

```bash
for a in $(aws eks list-access-entries --cluster-name <c> --profile $WL --query 'accessEntries[]' --output text); do
  echo "$a groups=$(aws eks describe-access-entry --cluster-name <c> --principal-arn $a --profile $WL --query accessEntry.kubernetesGroups --output text) policies=$(aws eks list-associated-access-policies --cluster-name <c> --principal-arn $a --profile $WL --query 'associatedAccessPolicies[].policyArn' --output text)"
done
aws eks describe-cluster --name <c> --profile $WL --query 'cluster.resourcesVpcConfig.[endpointPublicAccess,endpointPrivateAccess,publicAccessCidrs]'
```

- `AmazonEKSClusterAdminPolicy`: administrator, `auth can-i create deployments` answers `yes`.
- `AmazonEKSViewPolicy`: read-only without secrets, `auth can-i create deployments` answers `no`.
- Permission sets without an access entry get no Kubernetes access: write `Aucun` in the table.
- If the endpoint is private only, add a VPN or bastion prerequisite to the guide.
