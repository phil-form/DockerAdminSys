# Chapitre 10 — Intégration CI/CD

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - décrire un **pipeline CI/CD** et le rôle de Docker à chaque étape ;
> - écrire un **pipeline de build** (GitLab CI, et l'équivalent GitHub Actions) qui construit et publie une image ;
> - accélérer les builds en CI grâce au **cache** (cache de registre, cache de la plateforme) ;
> - exécuter les **tests** dans des conteneurs et **bloquer** le pipeline en cas d'échec ;
> - intégrer un **scan de vulnérabilités** qui arrête la chaîne sur les failles graves ;
> - **taguer** automatiquement (version sémantique, *digest*, SHA Git) et **pousser** vers un registre ;
> - **déployer** automatiquement sur un cluster Swarm, en mise à jour progressive.

> 💡 Prérequis : partie 2, chapitres 2 (BuildKit, `--target`, cache, scan Trivy), 3 (registre privé), 6 (services, mises à jour progressives, *rollback*) et 8 (signature, secrets). Le laboratoire démontre la chaîne par un **pipeline local** exécutable (`~/demos/avance/10/`) ; les fichiers GitLab CI (et GitHub Actions) sont donnés comme **référence** (ils s'exécutent sur la plateforme CI, pas dans les VM). L'exemple de référence de ce chapitre est **GitLab CI**, la plateforme la plus répandue en entreprise autohébergée ; GitHub Actions est présenté en regard, car la logique est identique.

---

## Sommaire

- [10.1. Build automatisé](#101-build-automatisé)
  - [10.1.1. Pipeline de build (GitLab CI, GitHub Actions)](#1011-pipeline-de-build-gitlab-ci-github-actions)
  - [10.1.2. Cache de build en CI](#1012-cache-de-build-en-ci)
- [10.2. Tests et qualité](#102-tests-et-qualité)
  - [10.2.1. Tests dans des conteneurs](#1021-tests-dans-des-conteneurs)
  - [10.2.2. Scan de vulnérabilités dans le pipeline](#1022-scan-de-vulnérabilités-dans-le-pipeline)
- [10.3. Publication et déploiement](#103-publication-et-déploiement)
  - [10.3.1. Tagging automatique et push vers le registry](#1031-tagging-automatique-et-push-vers-le-registry)
  - [10.3.2. Déploiement automatisé sur Swarm](#1032-déploiement-automatisé-sur-swarm)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 10.1. Build automatisé

### Qu'est-ce qu'un pipeline CI/CD ?

L'**intégration continue** (*Continuous Integration*, CI) consiste à **construire** et **tester** automatiquement le code à chaque modification. La **livraison / le déploiement continus** (*Continuous Delivery/Deployment*, CD) poussent le résultat jusqu'à la **publication** de l'image et son **déploiement**. Docker est au cœur de la CI/CD moderne : l'**image** est l'artefact qui traverse tout le pipeline, identique du poste du développeur à la production.

```
 git push ──▶ ┌─────────────────────────────────────────────────────────────┐
              │  PIPELINE (déclenché par l'événement git)                     │
              │  ┌──────┐  ┌───────┐  ┌──────┐  ┌──────────┐  ┌────────────┐  │
              │  │ test │─▶│ build │─▶│ scan │─▶│ tag+push │─▶│ déploiement │  │
              │  └──────┘  └───────┘  └──────┘  └──────────┘  └────────────┘  │
              │   10.2.1    10.1      10.2.2     10.3.1         10.3.2         │
              └─────────────────────────────────────────────────────────────┘
                 chaque étape qui échoue ARRÊTE le pipeline (fail fast)
```

Le pipeline s'exécute sur un **runner** (*runner*), une machine (souvent éphémère) fournie par la plateforme CI. Dans ce chapitre, les commandes Docker de chaque étape sont démontrées par un **pipeline local** (`pipeline.sh`) dans le laboratoire ; les fichiers GitLab CI et GitHub Actions montrent la **forme déclarative** des mêmes étapes.

### 10.1.1. Pipeline de build (GitLab CI, GitHub Actions)

#### L'application d'exemple

Une petite application Python (bibliothèque standard uniquement) et son test, avec un **Dockerfile multi-étapes** (*multi-stage*, chapitre 2) qui sépare le **test**, le **build** et le **runtime** :

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.13-alpine AS base
WORKDIR /app
COPY app/ .

FROM base AS test                        # étape de test
RUN python -m unittest -v test_calc.py   # échoue le build si un test échoue

FROM python:3.13-alpine AS runtime       # image finale, sans les tests
RUN python -m pip uninstall -y pip setuptools 2>/dev/null; \
    rm -rf /usr/local/lib/python3.13/site-packages/pip* \
           /usr/local/lib/python3.13/site-packages/setuptools* \
           /usr/local/lib/python3.13/ensurepip
WORKDIR /app
RUN adduser -D -u 10001 app
COPY app/calc.py app/serveur.py ./
USER 10001                               # non-root (chapitre 8)
EXPOSE 8080
CMD ["python", "serveur.py"]
```

#### GitLab CI

Le pipeline GitLab est décrit par un fichier **`.gitlab-ci.yml`** à la racine du dépôt. Les **jobs** sont rangés en **stages** exécutés en séquence (`test` → `build` → `scan` → `deploy`) : si un stage échoue, les suivants ne démarrent pas (*fail fast*). Chaque job tourne dans une image Docker ; ici on utilise `docker:29-cli` avec le service **Docker-in-Docker** (`docker:dind`) qui fournit un daemon Docker au job, et le **registre intégré** à GitLab (`$CI_REGISTRY_IMAGE`).

```yaml
# .gitlab-ci.yml — pipeline GitLab CI complet (test → build → scan → deploy)
stages: [test, build, scan, deploy]

variables:
  IMAGE: $CI_REGISTRY_IMAGE                            # registre intégré à GitLab

default:                                               # commun à tous les jobs
  image: docker:29-cli
  services: [docker:29-dind]                           # daemon Docker du job
  before_script:
    - echo "$CI_REGISTRY_PASSWORD" | docker login -u "$CI_REGISTRY_USER" --password-stdin "$CI_REGISTRY"

test:                                                  # 10.2.1 — les tests bloquent le pipeline
  stage: test
  script:
    - docker buildx build --target test .              # échoue si un test échoue

build:                                                 # 10.1 — build + cache de registre + push
  stage: build
  script:
    - docker buildx build --target runtime
        --tag "$IMAGE:$CI_COMMIT_SHORT_SHA" --tag "$IMAGE:latest"
        --cache-from "$IMAGE:cache" --cache-to "$IMAGE:cache,mode=max" --push .

scan:                                                  # 10.2.2 — gate de vulnérabilités
  stage: scan
  script:
    - docker run --rm aquasec/trivy:0.76.0 image
        --exit-code 1 --severity HIGH,CRITICAL "$IMAGE:$CI_COMMIT_SHORT_SHA"

deploy:                                                # 10.3.2 — mise à jour progressive Swarm
  stage: deploy
  script:
    - docker --context prod service update --with-registry-auth
        --image "$IMAGE:$CI_COMMIT_SHORT_SHA" --detach=false calc
  rules:
    - if: '$CI_COMMIT_BRANCH == "main"'                # ne déployer que depuis main
```

Les **variables prédéfinies** (`$CI_REGISTRY`, `$CI_REGISTRY_IMAGE`, `$CI_COMMIT_SHORT_SHA`, `$CI_COMMIT_TAG`, `$CI_COMMIT_BRANCH`…) sont fournies par GitLab : pas besoin de calculer soi-même le SHA du commit ni l'adresse du registre. Les **secrets** (identifiants, clé SSH de déploiement) sont des *variables de CI/CD* masquées et protégées (chapitre 8). Le contexte `prod` du job `deploy` cible le manager Swarm par SSH (voir [10.3.2](#1032-déploiement-automatisé-sur-swarm)).

#### GitHub Actions (équivalent)

La même logique s'écrit pour GitHub Actions dans un fichier `.github/workflows/ci.yml`. Il réagit à des **événements** (`on:`), contient des **jobs** faits d'**étapes** (`steps`), et utilise des **actions** réutilisables (`uses:`) :

```yaml
# .github/workflows/ci.yml
name: ci
on:
  push:
    branches: [main]
    tags: ['v*']
jobs:
  build:
    runs-on: ubuntu-latest
    permissions: { contents: read, packages: write }
    steps:
      - uses: actions/checkout@v5
      - uses: docker/setup-buildx-action@v3          # active buildx (BuildKit)
      - uses: docker/login-action@v3
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}       # secret fourni par la plateforme
      - uses: docker/metadata-action@v5               # calcule les tags (voir 10.3.1)
        id: meta
        with:
          images: ghcr.io/${{ github.repository }}
      - uses: docker/build-push-action@v6
        with:
          context: .
          target: runtime
          push: true
          tags: ${{ steps.meta.outputs.tags }}
          cache-from: type=gha                        # cache GitHub Actions (voir 10.1.2)
          cache-to: type=gha,mode=max
```

| Notion | GitLab CI | GitHub Actions |
|---|---|---|
| Fichier | `.gitlab-ci.yml` (racine) | `.github/workflows/*.yml` |
| Déclencheur | `rules:` / `workflow:` / `only:` | `on: [push, pull_request, …]` |
| Unité | *job* dans un *stage* (`script`) | *job* → *steps* (`uses`/`run`) |
| Briques réutilisables | *templates*, `include:`, images | **Actions** (`uses: …`) |
| Secrets | *variables* masquées/protégées (chapitre 8) | `secrets.*` |
| Registre intégré | GitLab Registry (`$CI_REGISTRY`) | GHCR (`ghcr.io`) |
| Daemon Docker du job | service `docker:dind` | `setup-buildx-action` |

> 📌 **À retenir** : la logique est la **même** partout — un événement déclenche des jobs qui exécutent, au fond, des **commandes `docker`**. C'est pourquoi on peut valider toute la chaîne **localement** (le `pipeline.sh` du laboratoire) avant de l'inscrire dans un `.gitlab-ci.yml`.

### 10.1.2. Cache de build en CI

Un runner de CI est souvent **neuf** à chaque exécution : sans cache, chaque build repart de zéro (re-téléchargement des bases, réinstallation des dépendances), ce qui est lent. Le **cache de build** BuildKit (chapitre 2) résout cela, mais il faut le **stocker hors du runner**, puisque le runner disparaît.

```bash
# manager1 — un second build identique réutilise tout : étapes CACHED
docker buildx build --target runtime --cache-from manager1:5000/calc:1.0.0 -t calc:local --load .
```

```
#8 [runtime 2/5] RUN python -m pip uninstall -y pip setuptools …
#8 CACHED
#9 [runtime 3/5] WORKDIR /app
#9 CACHED
#10 [runtime 4/5] RUN adduser -D -u 10001 app
#10 CACHED
#11 [runtime 5/5] COPY app/calc.py app/serveur.py ./
#11 CACHED
```

| Type de cache | Exportateur | Où | Pour |
|---|---|---|---|
| **inline** | `--cache-to type=inline` | **dans l'image** poussée (`--cache-from image:tag`) | Simple, un seul tag ; cache de la dernière couche |
| **registre** | `--cache-to type=registry,ref=…:cache,mode=max` | un tag **séparé** dans le registre | `mode=max` garde **toutes** les étapes (dont les intermédiaires), idéal CI ; **c'est le cache utilisé avec GitLab CI** (`$IMAGE:cache`) |
| **GitHub Actions** | `--cache-to type=gha` | le cache géré de GitHub Actions | Workflows GitHub uniquement |
| **local** | `--cache-to type=local,dest=…` | un répertoire | Cache monté par le runner |

> 💡 `mode=max` (cache **registre**) conserve les couches des étapes **intermédiaires** (ex. l'étape `base`), pas seulement celles de l'image finale : un changement de code profite quand même du cache des dépendances. Le cache **inline**, lui, ne garde que les couches de l'image publiée. Le cache **registre** et `type=gha` exigent un *builder* **conteneurisé** (`docker buildx create --driver docker-container`), car le driver Docker par défaut ne les gère pas.

> ⚠️ Le cache accélère, mais peut **masquer** une mise à jour : une base `python:3.13-alpine` mise à jour côté amont ne sera pas reprise si l'étape `FROM` est servie par le cache. En CI, reconstruisez périodiquement **sans cache** (`--no-cache`, build nocturne) pour intégrer les correctifs des images de base (chapitre 2, cycle de vie).

---

## 10.2. Tests et qualité

### 10.2.1. Tests dans des conteneurs

Exécuter les tests **dans un conteneur** garantit qu'ils tournent dans le **même environnement** que l'application — mêmes versions, mêmes dépendances — sur le poste du développeur comme sur le runner. Deux approches complémentaires.

#### Tests unitaires : une étape du Dockerfile

L'étape `test` du Dockerfile lance les tests pendant le **build**. Si un test échoue, la commande `RUN` renvoie un code non nul et **le build échoue** — donc le pipeline s'arrête.

```bash
# manager1 — l'étape test, tests au vert
docker buildx build --target test --progress=plain .
```

```
#10 [test 1/1] RUN python -m unittest -v test_calc.py
#10 0.465 test_defaut (test_calc.T.test_defaut) ... ok
#10 0.465 test_negatif (test_calc.T.test_negatif) ... ok
#10 0.465 test_taux (test_calc.T.test_taux) ... ok
#10 0.465 Ran 3 tests in 0.000s
#10 0.465 OK
```

```bash
# manager1 — si un test échoue, le build s'arrête avec un code d'erreur
docker buildx build --target test --no-cache .
```

```
#10 0.443 AssertionError: 120.0 != 999.0
#10 0.443 FAILED (failures=1)
#10 ERROR: process "/bin/sh -c python -m unittest …" did not complete successfully: exit code: 1
```

**Le code de sortie `1` arrête le pipeline** : c'est le principe du *fail fast*. Aucune image n'est publiée tant que les tests ne passent pas.

#### Tests d'intégration : Docker Compose

Pour tester l'application **avec ses dépendances** (base de données, cache…), on utilise un fichier Compose dédié aux tests (chapitre 1 partie base). Le code de retour du service de test pilote le pipeline :

```bash
# Démarrer la pile de test, attendre le service "tests", récupérer SON code de sortie
docker compose -f compose.test.yml up --build --abort-on-container-exit --exit-code-from tests
echo "code de sortie du pipeline : $?"   # 0 si les tests passent, non nul sinon
docker compose -f compose.test.yml down -v
```

| Option | Rôle |
|---|---|
| `--abort-on-container-exit` | Arrêter toute la pile dès qu'un conteneur s'arrête |
| `--exit-code-from tests` | Renvoyer le **code de sortie** du service `tests` comme code de la commande |
| `down -v` | Tout nettoyer, **volumes compris**, pour que le test suivant reparte propre |

> 📌 **À retenir** : un test en CI n'a de valeur que s'il **bloque** le pipeline quand il échoue. Vérifiez toujours la **propagation du code de sortie** : une suite de tests qui affiche « FAIL » mais renvoie `0` laisse passer les régressions.

### 10.2.2. Scan de vulnérabilités dans le pipeline

Le scan d'images (chapitre 2) prend tout son sens en CI : automatisé à chaque build, il **empêche** de publier une image vulnérable. On utilise `--exit-code 1` pour transformer une découverte en **échec** du pipeline :

```bash
# manager1 — scan Trivy qui ÉCHOUE sur les vulnérabilités HIGH/CRITICAL corrigeables
T="docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v $HOME/.cache/trivy:/root/.cache/ aquasec/trivy:0.76.0"
$T image --exit-code 1 --severity HIGH,CRITICAL --ignore-unfixed manager1:5000/calc:1.0.0
```

```
Python (python-pkg)
Total: 6 (… HIGH: 4, CRITICAL: 0)
┌────────────┬─────────────────────┬──────────┬───────────────────┬───────────────┐
│  Library   │    Vulnerability    │ Severity │ Installed Version │ Fixed Version │
├────────────┼─────────────────────┼──────────┼───────────────────┼───────────────┤
│ setuptools │ CVE-2025-47273      │ HIGH     │ 65.5.1            │ 78.1.1        │
│ urllib3    │ CVE-2026-97687      │ HIGH     │ …                 │ 2.8.0         │
└────────────┴─────────────────────┴──────────┴───────────────────┴───────────────┘
```

Ici le scan trouve **4 vulnérabilités HIGH** — non pas dans le code, mais dans **`pip` et `setuptools`**, livrés par l'image de base et **inutiles au runtime** d'une application qui n'utilise que la bibliothèque standard. La bonne réponse n'est pas de masquer l'alerte, mais de **retirer** ces paquets de l'image finale (ce que fait l'étape `runtime` du Dockerfile ci-dessus). Après correction, le scan passe :

```bash
# manager1 — après retrait de pip/setuptools dans l'étape runtime
$T image --quiet --exit-code 1 --severity HIGH,CRITICAL manager1:5000/calc:1.0.0 && echo "OK : aucune vulnérabilité HIGH/CRITICAL"
```

```
OK : aucune vulnérabilité HIGH/CRITICAL
```

| Option Trivy utile en CI | Rôle |
|---|---|
| `--exit-code 1` | Renvoyer `1` (échec) si des vulnérabilités correspondent |
| `--severity HIGH,CRITICAL` | Ne bloquer que sur le grave (ne pas noyer sous les `LOW`) |
| `--ignore-unfixed` | Ignorer les vulnérabilités **sans correctif** (rien à faire dans l'immédiat) |
| `.trivyignore` | Accepter explicitement des CVE, **avec justification** (chapitre 2) |
| `--format sarif` | Produire un rapport **SARIF** intégrable à l'interface de la plateforme (GitHub Security) |

> 💡 On combine souvent les deux niveaux : un scan **bloquant** sur `HIGH,CRITICAL` corrigeables (porte du pipeline), et un scan **informatif** (toutes sévérités, rapport SARIF) qui alimente un tableau de bord sans bloquer. Pour signer l'image et attacher une **SBOM** après le scan, voir le [chapitre 8](08_Securite.md#853-sbom-et-attestations-de-provenance).

---

## 10.3. Publication et déploiement

### 10.3.1. Tagging automatique et push vers le registry

Une image doit porter des **tags** qui disent **ce qu'elle est** et **d'où elle vient**. En CI, on les calcule à partir du dépôt Git.

```bash
# manager1 — taguer avec le SHA Git (traçabilité) ET la version (lisibilité), puis pousser
SHA=$(git rev-parse --short HEAD)        # ex. 25cb8dd
docker buildx build --target runtime -t manager1:5000/calc:$SHA -t manager1:5000/calc:1.0.0 --push .
curl -s manager1:5000/v2/calc/tags/list
```

```
{"name":"calc","tags":["1.0.0","25cb8dd"]}
```

| Stratégie de tag | Exemple | Usage |
|---|---|---|
| **SHA Git** | `25cb8dd` | **Traçabilité** : relie sans ambiguïté une image à un commit |
| **Version sémantique** | `1.4.2`, `1.4`, `1` | Lisible, pour les releases (issue d'un tag Git `v1.4.2`) |
| **Branche / `latest`** | `main`, `latest` | Pratique mais **mouvant** : à éviter en production (chapitre 2) |
| **Digest** | `calc@sha256:…` | **Immuable** : la référence la plus sûre pour déployer |

En **GitLab CI**, ces valeurs sont des **variables prédéfinies** : `$CI_COMMIT_SHORT_SHA` (le SHA court), `$CI_COMMIT_TAG` (le tag Git `v1.4.2` quand le pipeline est déclenché par un tag), `$CI_COMMIT_REF_SLUG` (le nom de branche assaini). On tague directement `--tag "$IMAGE:$CI_COMMIT_SHORT_SHA"`. En **GitHub Actions**, l'action `docker/metadata-action` automatise le même calcul : un *push* sur `main` donne `main` + `sha-25cb8dd` ; un tag Git `v1.4.2` donne `1.4.2`, `1.4`, `1` et `latest`.

> 📌 **À retenir** : publiez **au moins deux tags** — un **immuable** (SHA ou digest) pour la traçabilité et le déploiement, et un **lisible** (version) pour les humains. Déployez en production par **digest** : un tag peut être réécrit, un digest jamais (chapitre 2, références par digest ; chapitre 8, signature).

### 10.3.2. Déploiement automatisé sur Swarm

Dernière étape : déployer l'image publiée sur le cluster. En Swarm, c'est `docker service update` (ou `docker stack deploy`), qui réalise une **mise à jour progressive** (chapitre 6) — les tâches sont remplacées une à une, sans coupure.

```bash
# manager1 — première mise en service : 3 répliques réparties sur le cluster
docker service create -d --name calc --replicas 3 --publish 8099:8080 \
  --update-parallelism 1 --update-delay 3s manager1:5000/calc:1.0.0
docker service ps calc --format '{{.Name}} {{.Node}} {{.CurrentState}}'
curl -s localhost:8099
```

```
calc.1 worker1 Running 10 seconds ago
calc.2 worker2 Running 10 seconds ago
calc.3 manager1 Running 11 seconds ago
calc vdev — 100 HT = 120.0 TTC
```

```bash
# manager1 — nouvelle version : mise à jour progressive (une tâche à la fois)
docker service update --image manager1:5000/calc:1.1.0 --detach=false calc
docker service ps calc --format '{{.Name}} {{.CurrentState}} {{.Image}}' | grep Running
curl -s localhost:8099
```

```
verify: Service calc converged
calc.1 Running 8 seconds ago   manager1:5000/calc:1.1.0
calc.2 Running 24 seconds ago  manager1:5000/calc:1.1.0
calc.3 Running 41 seconds ago  manager1:5000/calc:1.1.0
calc v1.1.0 — 100 HT = 120.0 TTC
```

**Constat** : les trois tâches passent en `1.1.0` à des instants décalés (`--update-parallelism 1 --update-delay 3s`) : la mise à jour est bien **progressive**. En cas d'échec, `--update-failure-action rollback` ramène la version précédente (chapitre 6).

Comment la CI lance-t-elle ces commandes sur le cluster ? Trois moyens, du plus simple au plus robuste :

| Moyen | Principe | Remarque |
|---|---|---|
| **Contexte Docker / SSH** | Le runner cible le manager par un **contexte** (`docker --context prod service update …`) via SSH (chapitre 1) | Simple ; la clé SSH est un **secret** du pipeline |
| **API TCP+TLS** | Le daemon du manager expose l'API en TLS, le runner s'y connecte | Certificats à gérer (chapitre 1) |
| **Agent tiers (GitOps)** | Un agent dans le cluster **tire** l'état désiré d'un dépôt Git | Le cluster n'expose rien vers l'extérieur |

> ⚠️ Quand les nœuds doivent tirer l'image d'un **registre privé**, passez `--with-registry-auth` à `docker service create/update` : le manager transmet les identifiants d'authentification aux nœuds. Sans cela, les workers échouent à récupérer l'image (`No such image` / `Rejected`).

> 💡 Le laboratoire exécute toute cette chaîne en local, dans le `pipeline.sh` : **test → build → scan → push → déploiement**. C'est exactement ce qu'un fichier GitLab CI (ou GitHub Actions) orchestre, à ceci près que la plateforme fournit le runner, les secrets et les déclencheurs.

---

## Résumé

- **CI/CD** : construire, tester, scanner, publier et déployer **automatiquement** à chaque changement. L'**image** Docker est l'artefact qui traverse tout le pipeline. Chaque étape qui échoue **arrête** la chaîne (*fail fast*).
- **GitLab CI** (`.gitlab-ci.yml`, *stages*/*jobs*, variables prédéfinies `$CI_*`, service `docker:dind`) et **GitHub Actions** (`.github/workflows/*.yml`, *jobs*/*steps*/*actions*) décrivent les mêmes étapes, qui se résument à des commandes `docker` — d'où la validation **locale** possible (`pipeline.sh`).
- **Cache de build** : indispensable sur un runner neuf. **inline** (dans l'image), **registre** (`mode=max`, garde les étapes intermédiaires, exige un builder conteneurisé), **`type=gha`** (GitHub). Reconstruire périodiquement **sans cache** pour les correctifs des bases.
- **Tests en conteneurs** : étape `test` du Dockerfile (le build échoue si un test échoue) ou **Compose** (`--exit-code-from`, `--abort-on-container-exit`). Vérifier la **propagation du code de sortie**.
- **Scan** dans le pipeline : `trivy --exit-code 1 --severity HIGH,CRITICAL [--ignore-unfixed]` bloque sur le grave. Beaucoup de vulnérabilités viennent de l'**image de base** / d'outils inutiles au runtime (ici `pip`/`setuptools`) : les **retirer** plutôt que les masquer.
- **Tagging** : au moins un tag **immuable** (SHA Git, digest) et un **lisible** (version sémantique) ; `docker/metadata-action` les calcule. Déployer par **digest**.
- **Déploiement Swarm** : `docker service update` en **mise à jour progressive** (`--update-parallelism`, `--update-delay`, `rollback`). La CI cible le cluster par **contexte SSH**, **API TLS** ou **agent GitOps** ; `--with-registry-auth` pour un registre privé.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Action** (GitHub) | Brique réutilisable d'un workflow (`uses: docker/build-push-action@v6`) |
| **Artefact** | Résultat d'un build conservé/transmis entre étapes ; ici, l'**image** Docker |
| **CI / CD** | Intégration continue / livraison (ou déploiement) continue |
| **Cache de build** | Réutilisation des couches BuildKit entre builds (inline, registre, gha, local) |
| **`$CI_*`** (GitLab) | Variables prédéfinies par GitLab : `$CI_REGISTRY`, `$CI_REGISTRY_IMAGE`, `$CI_COMMIT_SHORT_SHA`, `$CI_COMMIT_TAG`, `$CI_COMMIT_BRANCH`… |
| **Digest** | Empreinte `sha256:` immuable d'une image, référence la plus sûre pour déployer |
| **Docker-in-Docker** (`docker:dind`) | Service GitLab CI qui fournit un **daemon Docker** au job pour y lancer `docker build`/`push` |
| **`docker/metadata-action`** | Action GitHub qui calcule les tags et labels à partir du contexte Git |
| **Fail fast** | Arrêter le pipeline dès la première étape en échec |
| **GitOps** | Modèle où un agent du cluster tire l'état désiré depuis un dépôt Git |
| **Job** | Unité d'exécution d'un pipeline (suite d'étapes sur un runner) |
| **Pipeline** | Enchaînement automatisé des étapes test → build → scan → push → déploiement |
| **Registre GitLab** (`$CI_REGISTRY`) | Registre de conteneurs intégré à chaque projet GitLab |
| **Runner** | Machine (souvent éphémère) qui exécute un job de CI |
| **SARIF** | Format de rapport de sécurité intégrable aux interfaces des plateformes |
| **Stage** | Groupe de jobs d'un pipeline GitLab, exécutés en séquence |
| **Workflow** | Fichier décrivant un pipeline GitHub Actions |

---

## Travaux pratiques

> Prérequis : `manager1` (et le cluster Swarm pour le TP 4). L'application d'exemple, son Dockerfile multi-étapes, le `pipeline.sh` et les fichiers CI de référence sont dans `~/demos/avance/10/calc/`. Les images (`python:3.13-alpine`, `aquasec/trivy:0.76.0`, `registry:3`) sont présentes. Le registre du laboratoire (`manager1:5000`) est déclaré en `insecure-registries` sur les trois nœuds par la préparation du chapitre (`prep-ci.sh`).
>
> Solutions : [Exercices/10_IntegrationContinue.md](Exercices/10_IntegrationContinue.md)

### TP 1 — Tests et étape de build

1. Lisez le `Dockerfile`. Quelles sont ses étapes (`--target`), et pourquoi les tests sont-ils une **étape séparée** ?
2. Construisez l'étape `test` (`--target test`). Les tests passent-ils ?
3. Cassez un test (changez une valeur attendue dans `test_calc.py`) et relancez le build de l'étape `test`. Que renvoie la commande (code de sortie) ? Réparez.

### TP 2 — Build, cache et scan

1. Lancez `prep-ci.sh` (registre + `insecure-registries`). Construisez l'image `runtime` et poussez-la vers `manager1:5000/calc`.
2. Relancez le même build avec `--cache-from`. Combien d'étapes sont `CACHED` ?
3. Scannez l'image avec Trivy (`--exit-code 1 --severity HIGH,CRITICAL`). Que trouve-t-elle, et dans quels paquets ? Pourquoi l'étape `runtime` du Dockerfile retire-t-elle `pip`/`setuptools` ? Re-scannez après : le gate passe-t-il ?

### TP 3 — Le pipeline complet

1. Exécutez `./pipeline.sh 1.0.0`. Décrivez les 5 étapes et ce qui se passerait si l'une échouait.
2. Vérifiez les tags publiés dans le registre (`/v2/calc/tags/list`). Quels deux tags sont poussés et pourquoi deux ?
3. Comparez le fichier `.gitlab-ci.yml` (ou `.github/workflows/ci.yml`) au `pipeline.sh` : à quoi correspond chaque *stage* / étape ?

### TP 4 — Déploiement et mise à jour progressive

1. Déployez `calc` en service Swarm de 3 répliques, publié sur le port 8099. Vérifiez la répartition sur les nœuds et la réponse HTTP.
2. Produisez une version `1.1.0` (modifiez la réponse de l'application), poussez-la, puis faites un `docker service update --image …` en observant la mise à jour **progressive**.
3. Pourquoi `--with-registry-auth` est-il nécessaire quand les nœuds tirent d'un registre privé authentifié ? Citez deux façons pour un pipeline de CI de lancer ce déploiement sur le cluster.

### Nettoyage

```bash
# manager1
docker service rm calc 2>/dev/null
docker rm -f registre 2>/dev/null
docker buildx rm ci 2>/dev/null
```

`vagrant provision --provision-with demo` remet le laboratoire en état (y compris la configuration `insecure-registries`).

---

➡️ **Chapitre suivant** : [11. Optimisation](11_Optimisation.md)
