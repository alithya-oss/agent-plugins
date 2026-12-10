---
title: Guide développeur - compte {{ACCOUNT_NAME}} et cluster {{CLUSTER_NAME}}
description: Installer les outils, configurer AWS CLI (SSO), générer le kubeconfig, tester l'accès au cluster {{CLUSTER_NAME}} et l'explorer avec k9s ou Freelens
date: {{DATE}}
draft: true
tags:
  - {{TEAM_TAG}}
  - awscli
  - eks
  - setup
---

Ce guide permet à un développeur de l'équipe {{TEAM_NAME}} d'accéder au compte AWS `{{ACCOUNT_NAME}}` et au cluster Kubernetes `{{CLUSTER_NAME}}`.

| Élément | Valeur |
|---|---|
| Compte AWS | `{{ACCOUNT_NAME}}` (`{{ACCOUNT_ID}}`) |
| Région | `{{REGION}}` ({{REGION_LABEL}}) |
| Cluster EKS | `{{CLUSTER_NAME}}` (Kubernetes {{K8S_VERSION}}) |
| Portail d'accès SSO | <{{SSO_START_URL}}> |

## Prérequis : vos groupes Identity Center

Vos droits dépendent des groupes Identity Center dont vous êtes membre. Chaque groupe donne un rôle (permission set) dans le compte, et chaque rôle correspond à un profil AWS CLI de ce guide.

| Groupe | Rôle (permission set) | Profil AWS CLI | Accès Kubernetes |
|---|---|---|---|
| `{{GROUP_EKS_ADMIN}}` | `{{PS_EKS_ADMIN}}` | `{{PROFILE_PREFIX}}-eks` | Administrateur du cluster |
| `{{GROUP_EKS_READONLY}}` | `{{PS_EKS_READONLY}}` | `{{PROFILE_PREFIX}}-eks-ro` | Lecture seule (sans les secrets) |
| `{{GROUP_POWER_USERS}}` | `{{PS_POWER_USERS}}` | `{{PROFILE_PREFIX}}-pow` | Aucun |
| `{{GROUP_READONLY}}` | `{{PS_READONLY}}` | `{{PROFILE_PREFIX}}-ro` | Aucun |

Pour vérifier vos accès, ouvrez le portail SSO. Le compte `{{ACCOUNT_NAME}}` doit apparaître avec au moins un de ces rôles. S'il n'apparaît pas, demandez à l'équipe {{SUPPORT_TEAM}} de vous ajouter au bon groupe.

## 1. Outils à installer

| Outil | Usage | Version |
|---|---|---|
| AWS CLI | Authentification SSO et commandes AWS | **version 2** (la version 1 ne gère pas SSO) |
| kubectl | Client Kubernetes | {{KUBECTL_VERSIONS}} (écart d'une version au plus avec le cluster) |
| k9s (facultatif) | Interface terminal pour Kubernetes | dernière version |
| Freelens (facultatif) | Interface graphique pour Kubernetes, avec les extensions Flux, Gateway API et CloudNativePG | **2.0 ou plus** (exigé par les extensions) |

Sous WSL2, installez AWS CLI, kubectl et k9s **dans la distribution Linux** (onglet « Linux »), pas seulement sous Windows. Freelens est une application de bureau : installez-la **sous Windows** (onglet « Windows »), avec AWS CLI pour Windows (voir la section 4.3).

=== "Windows (winget)"

    Ouvrir PowerShell, puis exécuter :

    ```powershell
    winget install -e --id Amazon.AWSCLI
    winget install -e --id Kubernetes.kubectl
    winget install -e --id Derailed.k9s
    winget install -e --id Freelensapp.Freelens
    ```

    Fermer puis rouvrir le terminal pour recharger le `PATH`.

=== "Linux / WSL2 (Ubuntu)"

    AWS CLI v2 :

    ```bash
    sudo apt-get update && sudo apt-get install -y unzip curl
    curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o awscliv2.zip
    unzip -q awscliv2.zip && sudo ./aws/install && rm -rf aws awscliv2.zip
    ```

    kubectl (version {{K8S_VERSION}}) :

    ```bash
    curl -LO "https://dl.k8s.io/release/v{{K8S_VERSION}}.0/bin/linux/amd64/kubectl"
    sudo install -m 0755 kubectl /usr/local/bin/kubectl && rm kubectl
    ```

    Freelens (poste Linux avec bureau, pas WSL2) :

    ```bash
    sudo snap install freelens --classic
    ```

=== "macOS (Homebrew)"

    ```bash
    brew install awscli kubernetes-cli k9s
    brew install --cask freelens
    ```

Vérifier les installations :

```bash
aws --version              # doit afficher aws-cli/2.x
kubectl version --client
```

## 2. Configuration d'AWS CLI

### 2.1 Créer le fichier de configuration

=== "Linux / WSL2 / macOS"

    ```bash
    mkdir -p ~/.aws && touch ~/.aws/config
    ```

=== "Windows (PowerShell)"

    ```powershell
    New-Item -ItemType Directory -Force "$env:USERPROFILE\.aws" | Out-Null
    New-Item -ItemType File -Force "$env:USERPROFILE\.aws\config" | Out-Null
    ```

Sous WSL2, lisez d'abord l'[astuce de la section 5](#5-astuce-wsl2-partager-le-dossier-aws-de-windows) : elle évite de maintenir deux fichiers.

### 2.2 Ajouter la session SSO et les profils

Ajoutez dans `.aws/config` le bloc de session SSO, puis **seulement les profils qui correspondent à vos groupes** (voir les prérequis) :

```ini
[sso-session {{SSO_SESSION}}]
sso_region = {{REGION}}
sso_start_url = {{SSO_START_URL}}
sso_registration_scopes = sso:account:access

# {{ACCOUNT_NAME}} - administrateurs EKS
[profile {{PROFILE_PREFIX}}-eks]
sso_session = {{SSO_SESSION}}
sso_account_id = {{ACCOUNT_ID}}
sso_role_name = {{PS_EKS_ADMIN}}
region = {{REGION}}

# {{ACCOUNT_NAME}} - lecture seule EKS
[profile {{PROFILE_PREFIX}}-eks-ro]
sso_session = {{SSO_SESSION}}
sso_account_id = {{ACCOUNT_ID}}
sso_role_name = {{PS_EKS_READONLY}}
region = {{REGION}}

# {{ACCOUNT_NAME}} - power user AWS
[profile {{PROFILE_PREFIX}}-pow]
sso_session = {{SSO_SESSION}}
sso_account_id = {{ACCOUNT_ID}}
sso_role_name = {{PS_POWER_USERS}}
region = {{REGION}}

# {{ACCOUNT_NAME}} - lecture seule AWS
[profile {{PROFILE_PREFIX}}-ro]
sso_session = {{SSO_SESSION}}
sso_account_id = {{ACCOUNT_ID}}
sso_role_name = {{PS_READONLY}}
region = {{REGION}}
```

> Si une section `[sso-session {{SSO_SESSION}}]` existe déjà dans votre fichier, ne la dupliquez pas.

### 2.3 Se connecter

```bash
aws sso login --sso-session {{SSO_SESSION}}
```

Le navigateur s'ouvre. Confirmez le code affiché, puis autorisez l'accès. La session est valable plusieurs heures. Relancez la commande quand une commande AWS renvoie une erreur de jeton expiré.

Vérifier l'identité obtenue :

```bash
aws sts get-caller-identity --profile {{PROFILE_PREFIX}}-eks
```

Le champ `Account` doit valoir `{{ACCOUNT_ID}}`, et le champ `Arn` doit contenir le nom du rôle (par exemple `AWSReservedSSO_{{PS_EKS_ADMIN}}_...`).

## 3. Génération du kubeconfig

La commande suivante ajoute le cluster `{{CLUSTER_NAME}}` à `~/.kube/config`, sous un nom de contexte court. Utilisez le profil qui correspond à votre groupe EKS.

=== "Administrateurs EKS"

    ```bash
    aws eks update-kubeconfig --profile {{PROFILE_PREFIX}}-eks --region {{REGION}} \
      --name {{CLUSTER_NAME}} --alias {{KUBE_CONTEXT}}
    ```

=== "Lecture seule EKS"

    ```bash
    aws eks update-kubeconfig --profile {{PROFILE_PREFIX}}-eks-ro --region {{REGION}} \
      --name {{CLUSTER_NAME}} --alias {{KUBE_CONTEXT}}-ro
    ```

Le profil AWS est enregistré dans le kubeconfig. kubectl obtient ensuite un jeton à chaque appel avec `aws eks get-token`, sans mot de passe stocké. Votre session SSO doit donc être active (section 2.3).

Lister et choisir le contexte :

```bash
kubectl config get-contexts
kubectl config use-context {{KUBE_CONTEXT}}      # ou {{KUBE_CONTEXT}}-ro
```

## 4. Tester l'accès au cluster

### 4.1 Tests en ligne de commande

1. Vérifier l'identité vue par Kubernetes :

    ```bash
    kubectl --context {{KUBE_CONTEXT}} auth whoami
    ```

    Le nom d'utilisateur doit contenir `AWSReservedSSO_{{PS_EKS_ADMIN}}` (ou `{{PS_EKS_READONLY}}`).

2. Lister les nœuds et les espaces de noms :

    ```bash
    kubectl --context {{KUBE_CONTEXT}} get nodes
    kubectl --context {{KUBE_CONTEXT}} get namespaces
    ```

3. Vérifier les droits :

    ```bash
    kubectl --context {{KUBE_CONTEXT}} auth can-i create deployments -n default
    ```

    | Profil | Réponse attendue |
    |---|---|
    | `{{PROFILE_PREFIX}}-eks` (administrateur) | `yes` |
    | `{{PROFILE_PREFIX}}-eks-ro` (lecture seule) | `no` |

    Le profil lecture seule peut lire la plupart des ressources, mais pas les `Secret`.

### 4.2 Explorer le cluster avec k9s

```bash
k9s --context {{KUBE_CONTEXT}}        # ou {{KUBE_CONTEXT}}-ro
```

Touches utiles : `:` puis un type de ressource (`pods`, `deploy`, `ns`), `/` pour filtrer, `l` pour les journaux d'un pod, `?` pour l'aide, `:q` pour quitter.

### 4.3 Explorer le cluster avec Freelens

Freelens lit le fichier `~/.kube/config` de son système, et lance `aws eks get-token` à chaque connexion au cluster.

- **Windows et WSL2** : Freelens tourne sous Windows. Il lui faut AWS CLI pour Windows, la session SSO (section 2.3, faite dans PowerShell, ou dans WSL2 avec l'astuce de la section 5) et un kubeconfig Windows. Générez-le **dans PowerShell** :

    ```powershell
    aws eks update-kubeconfig --profile {{PROFILE_PREFIX}}-eks --region {{REGION}} --name {{CLUSTER_NAME}} --alias {{KUBE_CONTEXT}}
    ```

- **macOS et Linux** : le kubeconfig de la section 3 suffit.

Ensuite :

1. Ouvrir Freelens. Dans **Catalog**, puis **Clusters**, choisir `{{KUBE_CONTEXT}}` (ou `{{KUBE_CONTEXT}}-ro`) et l'épingler.
2. Ouvrir **Extensions** (`Ctrl`+`Maj`+`E`, ou `Cmd`+`Maj`+`E` sous macOS). Saisir chaque nom de paquet ci-dessous dans le champ du haut, puis cliquer sur **Install** :

    | Extension | Paquet | Menu ajouté dans le cluster |
    |---|---|---|
    | Flux | `@freelensapp/fluxcd-extension` | **FluxCD** : Kustomizations, HelmReleases et sources, avec les actions Reconcile, Suspend et Resume |
    | Gateway API | `@freelensapp/gateway-api-extension` | **Gateway API** : Gateways, HTTPRoutes et autres routes, avec leur état |
    | CloudNativePG | `@freelensapp/cnpg-extension` | **CloudNativePG** : clusters PostgreSQL, bases, sauvegardes, pooling |

3. Vérifier dans la liste des extensions que les trois sont **activées**.

À savoir :

- Une extension n'affiche des données que si le cluster contient les ressources correspondantes (CRD). Par exemple, le menu CloudNativePG reste vide tant qu'aucun opérateur CloudNativePG n'est déployé.
- Avec le profil lecture seule, les actions qui modifient le cluster (Reconcile, Suspend, Resume de Flux) sont refusées. Les secrets ne s'affichent pas.

### 4.4 Erreurs fréquentes

| Message | Cause probable | Correction |
|---|---|---|
| `Token has expired and refresh failed` / `The SSO session ... has expired` | Session SSO expirée | `aws sso login --sso-session {{SSO_SESSION}}` |
| `error: You must be logged in to the server (Unauthorized)` | Profil sans accès au cluster (`{{PROFILE_PREFIX}}-pow` ou `{{PROFILE_PREFIX}}-ro`), ou mauvais contexte | Régénérer le kubeconfig avec `{{PROFILE_PREFIX}}-eks` ou `{{PROFILE_PREFIX}}-eks-ro` |
| `ForbiddenException` / rôle absent à la connexion | Vous n'êtes pas membre du groupe Identity Center | Demander l'ajout au groupe à l'équipe {{SUPPORT_TEAM}} |
| `exec plugin: invalid apiVersion` | AWS CLI v1 ou trop ancienne | Installer AWS CLI v2 à jour |
| `aws: command not found` dans WSL2 | AWS CLI installé seulement sous Windows | Installer AWS CLI dans la distribution Linux (section 1) |
| `exec: executable aws not found` dans Freelens | AWS CLI absent du système où tourne Freelens | Installer AWS CLI pour Windows (ou macOS), puis relancer Freelens |

## 5. Astuce WSL2 : partager le dossier .aws de Windows

Sous WSL2, un lien symbolique vers le dossier `.aws` de votre profil Windows permet de garder **un seul** fichier de configuration et un seul cache SSO. Une connexion faite dans PowerShell sert alors aussi dans Linux, et l'inverse.

1. Trouver le nom de votre profil Windows :

    ```bash
    WINUSER=$(cmd.exe /c "echo %USERNAME%" 2>/dev/null | tr -d '\r')
    ls "/mnt/c/Users/$WINUSER/.aws"
    ```

2. Sauvegarder un éventuel dossier `~/.aws` existant, puis créer le lien (sans `sudo`, le lien doit vous appartenir) :

    ```bash
    [ -e ~/.aws ] && [ ! -L ~/.aws ] && mv ~/.aws ~/.aws.bak
    ln -s "/mnt/c/Users/$WINUSER/.aws" ~/.aws
    ```

3. Vérifier :

    ```bash
    ls -l ~/.aws                     # doit pointer vers /mnt/c/Users/<profil>/.aws
    aws sts get-caller-identity --profile {{PROFILE_PREFIX}}-eks
    ```

À savoir :

- Ne liez que `~/.aws`. Gardez `~/.kube/config` propre à chaque environnement : le kubeconfig généré dans WSL2 appelle le binaire `aws` de Linux, et celui de Windows (utilisé par Freelens) appelle `aws.exe`.
- Avec ce lien, une connexion `aws sso login` faite dans WSL2 sert aussi à Freelens sous Windows, puisque le cache SSO est partagé.
- Si vous éditez `config` depuis Windows, les fins de ligne Windows (CRLF) sont acceptées par AWS CLI.
- Si `ls /mnt/c/Users/...` échoue, vérifiez que le disque Windows est bien monté sous `/mnt/c` (réglage `automount` de `/etc/wsl.conf`).
