# Chapitre 2 — Gestion avancée des images

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - maîtriser la portée et les effets de `ARG` et `ENV`, et ne plus y faire transiter de secrets ;
> - écrire un **script d'entrée** robuste (options, configuration, abandon des privilèges, signaux) ;
> - définir un **`HEALTHCHECK`** adapté au démarrage de l'application, et utiliser `ONBUILD`, `LABEL`, `STOPSIGNAL` ;
> - construire des images **multi-stage**, cibler une étape, et choisir l'image finale (alpine, slim, distroless, scratch) ;
> - **analyser** une image (`docker history`, `dive`) et en réduire la taille ;
> - exploiter **BuildKit** : cache, *cache mounts*, secrets de build, cache externe, *builders* et images **multi-plateformes** ;
> - définir une stratégie de **tags**, éviter les pièges de `latest` et utiliser les **digests** ;
> - **scanner** une image (Trivy, Docker Scout), lire le rapport et corriger ;
> - gérer le **cycle de vie** des images : mise à jour des bases, rétention, nettoyage d'un registry, dépréciation.

> 💡 Ce chapitre prolonge le chapitre 6 de la partie 1 (couches, Dockerfile, cache, `.dockerignore`), dont les notions sont supposées connues. Les exemples utilisent une petite application **Go** (`bonjour`), compilée en un binaire unique : elle se prête bien aux constructions multi-stage. Les fichiers sont dans `~/demos/avance/02/` sur les VM du laboratoire.

---

## Sommaire

- [2.1. Dockerfile avancé](#21-dockerfile-avancé)
  - [2.1.1. `ARG` vs `ENV` et build arguments](#211-arg-vs-env-et-build-arguments)
  - [2.1.2. `ENTRYPOINT` + `CMD` combinés et scripts d'entrée](#212-entrypoint--cmd-combinés-et-scripts-dentrée)
  - [2.1.3. `HEALTHCHECK`](#213-healthcheck)
  - [2.1.4. Instructions `ONBUILD`, `LABEL`, `STOPSIGNAL`](#214-instructions-onbuild-label-stopsignal)
- [2.2. Multi-stage builds](#22-multi-stage-builds)
  - [2.2.1. Principe et intérêt](#221-principe-et-intérêt)
  - [2.2.2. Séparer build et runtime](#222-séparer-build-et-runtime)
  - [2.2.3. Cibler une étape (`--target`)](#223-cibler-une-étape---target)
- [2.3. Optimisation de la taille des images](#23-optimisation-de-la-taille-des-images)
  - [2.3.1. Images de base minimales (alpine, slim, distroless, scratch)](#231-images-de-base-minimales-alpine-slim-distroless-scratch)
  - [2.3.2. Réduction et regroupement des couches](#232-réduction-et-regroupement-des-couches)
  - [2.3.3. Analyse d'une image (`docker history`, dive)](#233-analyse-dune-image-docker-history-dive)
- [2.4. Cache de build / BuildKit](#24-cache-de-build--buildkit)
  - [2.4.1. Fonctionnement du cache](#241-fonctionnement-du-cache)
  - [2.4.2. BuildKit et `docker buildx`](#242-buildkit-et-docker-buildx)
  - [2.4.3. Cache mounts et secrets de build](#243-cache-mounts-et-secrets-de-build)
  - [2.4.4. Cache externe et builds multi-plateformes](#244-cache-externe-et-builds-multi-plateformes)
- [2.5. Gestion des tags et versions](#25-gestion-des-tags-et-versions)
  - [2.5.1. Versionnement sémantique](#251-versionnement-sémantique)
  - [2.5.2. Problèmes du tag `latest`](#252-problèmes-du-tag-latest)
  - [2.5.3. Références par digest](#253-références-par-digest)
- [2.6. Scan de vulnérabilités](#26-scan-de-vulnérabilités)
  - [2.6.1. Outils (Docker Scout, Trivy)](#261-outils-docker-scout-trivy)
  - [2.6.2. Lecture d'un rapport de vulnérabilités](#262-lecture-dun-rapport-de-vulnérabilités)
  - [2.6.3. Corriger les vulnérabilités](#263-corriger-les-vulnérabilités)
- [2.7. Gestion du cycle de vie des images](#27-gestion-du-cycle-de-vie-des-images)
  - [2.7.1. Mises à jour des images de base](#271-mises-à-jour-des-images-de-base)
  - [2.7.2. Politiques de rétention et nettoyage](#272-politiques-de-rétention-et-nettoyage)
  - [2.7.3. Dépréciation des versions](#273-dépréciation-des-versions)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 2.1. Dockerfile avancé

### 2.1.1. `ARG` vs `ENV` et build arguments

#### Rappel

| | `ARG` | `ENV` |
|---|---|---|
| Existe pendant la construction | Oui (à partir de sa déclaration) | Oui |
| Existe dans le conteneur | **Non** | **Oui** |
| Valeur fournie par | `docker build --build-arg NOM=valeur` | Le Dockerfile ; `docker run -e` la remplace |
| Visible dans l'image | Dans `docker history` (voir plus bas) | Dans la configuration (`docker inspect`) |

#### Portée : avant `FROM`, et par étape

```dockerfile
# syntax=docker/dockerfile:1
ARG ALPINE_VERSION=3.22                 # Portée GLOBALE : utilisable dans les lignes FROM
FROM alpine:${ALPINE_VERSION}
ARG ALPINE_VERSION                      # Redéclaré (sans valeur) pour l'utiliser dans l'étape
ARG APP_VERSION=dev                     # Portée : cette étape seulement
ENV APP_VERSION=${APP_VERSION} \
    APP_ENV=production                  # Persistantes dans l'image
RUN echo "alpine ${ALPINE_VERSION}, version ${APP_VERSION}, plateforme ${TARGETPLATFORM:-inconnue}" > /info.txt
ARG TARGETPLATFORM                      # ARG prédéfini par BuildKit, à déclarer pour l'utiliser
RUN echo "plateforme : $TARGETPLATFORM" >> /info.txt
CMD ["sh", "-c", "cat /info.txt; echo \"APP_VERSION=$APP_VERSION APP_ENV=$APP_ENV ALPINE_VERSION=${ALPINE_VERSION:-absente}\""]
```

```bash
docker build -t demo-arg:1 --build-arg APP_VERSION=1.4.2 .
docker run --rm demo-arg:1
docker run --rm -e APP_ENV=test demo-arg:1
```

```
construit avec alpine 3.22, version 1.4.2, plateforme inconnue
plateforme : linux/amd64
APP_VERSION=1.4.2 APP_ENV=production ALPINE_VERSION=absente
…
APP_VERSION=1.4.2 APP_ENV=test ALPINE_VERSION=absente
```

Ce qu'il faut retenir de cet exemple :

- `TARGETPLATFORM` valait « inconnue » **avant** sa déclaration : un `ARG`, même prédéfini, n'existe qu'**à partir** de la ligne qui le déclare.
- `ALPINE_VERSION` n'existe plus dans le conteneur : un `ARG` disparaît après la construction. Pour conserver une valeur, on la recopie dans un `ENV` (comme `APP_VERSION`).
- `-e APP_ENV=test` remplace la valeur de l'`ENV` au lancement.

**Chaque étape a sa propre portée.** Un `ARG` global doit être redéclaré dans chaque étape qui l'utilise :

```dockerfile
ARG V=globale
FROM alpine:3.22 AS a
RUN echo "étape a : V=[$V]"             # V=[]       : non redéclaré
FROM alpine:3.22 AS b
ARG V
RUN echo "étape b : V=[$V]"             # V=[globale]
```

#### Les `ARG` prédéfinis

| ARG | Exemple | Usage |
|---|---|---|
| `TARGETPLATFORM`, `TARGETOS`, `TARGETARCH`, `TARGETVARIANT` | `linux/arm64`, `linux`, `arm64` | Plateforme **de l'image produite** (builds multi-plateformes, [2.4.4](#244-cache-externe-et-builds-multi-plateformes)) |
| `BUILDPLATFORM`, `BUILDOS`, `BUILDARCH` | `linux/amd64` | Plateforme **de la machine qui construit** |
| `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` (et minuscules) | `http://proxy:3128` | Proxy pour les `RUN` ; **exclus** de l'historique et du cache |

#### `ARG` et cache

Un `ARG` dont la valeur change **invalide le cache de toutes les instructions `RUN` qui suivent sa déclaration**, même celles qui ne l'utilisent pas :

```dockerfile
FROM alpine:3.22
RUN echo "étape lente indépendante" > /a
ARG APP_VERSION=dev
RUN echo "étape qui ne lit pas APP_VERSION" > /b
RUN echo "$APP_VERSION" > /c
```

```bash
docker build --progress=plain --build-arg APP_VERSION=2 -t c:2 .     # Après un premier build avec APP_VERSION=1
```

```
#5 [2/4] RUN echo "étape lente indépendante" > /a
#5 CACHED
#6 [3/4] RUN echo "étape qui ne lit pas APP_VERSION" > /b      ← reconstruite
#7 [4/4] RUN echo "2" > /c                                      ← reconstruite
```

> 📌 **À retenir** : déclarez un `ARG` **le plus tard possible**, juste avant l'instruction qui l'utilise. Un `ARG BUILD_DATE` ou `ARG GIT_COMMIT` placé en haut du Dockerfile reconstruit **tout** à chaque commit.

#### Les secrets n'ont rien à faire dans `ARG` ou `ENV`

```dockerfile
ARG TOKEN
RUN echo "jeton=${TOKEN}" > /jeton.txt
```

```bash
docker build -t demo-arg:1 --build-arg TOKEN=s3cr3t .
docker history --no-trunc --format '{{.CreatedBy}}' demo-arg:1 | grep TOKEN
```

```
 1 warning found (use docker --debug to expand):
 - SecretsUsedInArgOrEnv: Do not use ARG or ENV instructions for sensitive data (ARG "TOKEN") (line 6)
RUN |4 ALPINE_VERSION=3.22 APP_VERSION=1.4.2 TOKEN=s3cr3t TARGETPLATFORM=linux/amd64 /bin/sh -c echo "jeton=${TOKEN}" > /jeton.txt # buildkit
```

La valeur du `ARG` est enregistrée **en clair** dans l'historique de chaque `RUN` qui suit. Quiconque peut télécharger l'image peut la lire. La bonne méthode : les **secrets de build** ([2.4.3](#243-cache-mounts-et-secrets-de-build)).

> 💡 **Les vérifications de BuildKit** (*build checks*) signalent ce type de problème à chaque construction (`SecretsUsedInArgOrEnv`, `JSONArgsRecommended`, `FromAsCasing`…). `docker build --check .` les exécute **sans construire** ; la directive `# check=error=true` en tête du Dockerfile les transforme en erreurs (utile en CI).

### 2.1.2. `ENTRYPOINT` + `CMD` combinés et scripts d'entrée

#### Le modèle des images officielles

`ENTRYPOINT` désigne un **script d'entrée** qui prépare l'environnement ; `CMD` donne la **commande par défaut**, que l'utilisateur peut remplacer (partie 1, chapitre 6). Un script d'entrée complet traite quatre questions :

```
docker run image [ARGS]
        │
        ▼
┌───────────────────────────── docker-entrypoint.sh ─────────────────────────────┐
│ 1. ARGS commence par « - » ?  → ajouter la commande par défaut devant           │
│ 2. Lance-t-on l'application ? (et pas « sh », « env »…)                         │
│      ├─ générer la configuration à partir des variables d'environnement         │
│      ├─ exécuter les scripts d'extension /docker-entrypoint.d/*.sh              │
│      └─ si root : corriger les droits, puis abandonner les privilèges           │
│ 3. exec "$@"   → l'application REMPLACE le script et devient le PID 1           │
└─────────────────────────────────────────────────────────────────────────────────┘
```

```sh
#!/bin/sh
set -eu
# 1. Si le premier argument est une option (-v, --port…), on l'ajoute à la commande par défaut
if [ "${1#-}" != "$1" ]; then
  set -- app.sh "$@"
fi
# 2. Seulement si l'on lance l'application (pas « sh », « env »…)
if [ "$1" = "app.sh" ]; then
  # Génère la configuration à partir des variables d'environnement
  printf 'port=%s\nniveau=%s\n' "${APP_PORT:-8080}" "${APP_LOG_LEVEL:-info}" > /etc/app/app.conf
  # Scripts d'extension éventuels
  for f in /docker-entrypoint.d/*.sh; do
    [ -e "$f" ] && echo "[entrypoint] exécute $f" && . "$f"
  done
  # Abandonne les droits root si on est root
  if [ "$(id -u)" = "0" ]; then
    chown -R app:app /etc/app
    exec su-exec app "$@"
  fi
fi
exec "$@"
```

```dockerfile
FROM alpine:3.22
RUN apk add --no-cache su-exec \
 && adduser -D -H -u 10001 app \
 && mkdir -p /etc/app /docker-entrypoint.d
COPY --chmod=755 app.sh /usr/local/bin/app.sh
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["app.sh"]
```

```bash
docker run -d --name ep1 -e APP_PORT=9000 demo-ep:1 --verbeux      # Une option seule
docker logs ep1
docker exec ep1 ps -o pid,user,args
docker run --rm demo-ep:1 sh -c 'id -un'                            # Autre commande : pas de préparation
```

```
[app] PID=1 utilisateur=app arguments=--verbeux
[app] configuration : port=9000
niveau=info
PID   USER     COMMAND
    1 app      {app.sh} /bin/sh /usr/local/bin/app.sh --verbeux
root
```

| Technique | Effet observé |
|---|---|
| `set -- app.sh "$@"` | `docker run image --verbeux` lance `app.sh --verbeux` |
| Génération de la configuration | `APP_PORT=9000` se retrouve dans `/etc/app/app.conf` |
| `/docker-entrypoint.d/` | Point d'extension : monter un script suffit à personnaliser le démarrage (c'est le modèle de `nginx`) |
| `su-exec` (Alpine) / `gosu` (Debian) | Le script démarre en root (pour `chown`), l'application tourne en `app` (UID 10001) |
| `exec` | L'application est le **PID 1** |

#### Pourquoi `exec` change tout

Le même script, avec `su-exec app "$@"` **sans** `exec` :

```
PID   USER     COMMAND
    1 root     {docker-entrypoi} /bin/sh /usr/local/bin/docker-entrypoint.sh app.sh
    9 app      {app.sh} /bin/sh /usr/local/bin/app.sh
```

| | `exec` présent | `exec` absent | `exec` absent + `--init` | `exec` absent + `--init` + `TINI_KILL_PROCESS_GROUP=1` |
|---|---|---|---|---|
| PID 1 | L'application | Le shell du script | `docker-init` (tini) | `docker-init` |
| Durée de `docker stop` | 0,1 s | **10 s** | 0,1 s | 0,1 s |
| Code de sortie | 0 | **137** (tué) | 143 | 143 |
| L'application a reçu SIGTERM | **Oui** (arrêt propre) | Non | **Non** | **Oui** |

> ⚠️ `--init` (partie 1, chapitre 4) ne rattrape **pas** un script sans `exec` : tini transmet SIGTERM à son **enfant** (le shell), qui meurt ; l'application, petit-enfant, est tuée sans avoir pu s'arrêter proprement. `TINI_KILL_PROCESS_GROUP=1` fait envoyer le signal à tout le groupe de processus. La vraie correction reste `exec`.

### 2.1.3. `HEALTHCHECK`

#### Syntaxe et options

```dockerfile
HEALTHCHECK --interval=5s --timeout=2s --start-period=20s --start-interval=1s --retries=3 \
  CMD wget -q --spider http://127.0.0.1/ || exit 1
```

| Option | Défaut | Rôle |
|---|---|---|
| `--interval` | 30 s | Délai entre deux tests |
| `--timeout` | 30 s | Un test plus long est un échec |
| `--retries` | 3 | Nombre d'échecs **consécutifs** pour passer `unhealthy` |
| `--start-period` | 0 | Période de démarrage : les échecs **ne comptent pas**, tant que le conteneur n'a pas été `healthy` une première fois |
| `--start-interval` | 5 s | Délai entre deux tests **pendant** la période de démarrage (Docker 25 et plus) |

Code de retour de la commande : `0` = sain, `1` = malade ; `2` est réservé (ne pas l'utiliser, d'où le `|| exit 1`).

```
     starting ──── 1er test réussi ────► healthy ◄──── 1 test réussi ───┐
        │                                   │                           │
        │ start-period écoulée              │ N échecs consécutifs      │
        │ + N échecs consécutifs            ▼                           │
        └─────────────────────────────► unhealthy ──────────────────────┘
```

#### Vérification : une application lente à démarrer

L'image `demo-hc:1` lance nginx après 8 secondes de « chargement » :

```bash
docker run -d --name hc demo-hc:1
# toutes les 3 secondes :
docker inspect -f '{{.State.Health.Status}} (échecs consécutifs : {{.State.Health.FailingStreak}})' hc
docker inspect -f '{{json .State.Health.Log}}' hc | jq -r '.[] | "\(.ExitCode) \(.Output)"'
```

```
t≈1s : starting (échecs consécutifs : 0)
t≈4s : starting (échecs consécutifs : 0)
t≈7s : healthy (échecs consécutifs : 0)
…
1 wget: can't connect to remote host (127.0.0.1): Connection refused
0
0
```

- Les échecs du démarrage n'ont pas été comptés (`FailingStreak` reste à 0).
- Grâce à `--start-interval=1s`, l'état passe à `healthy` **une seconde** après que nginx répond, au lieu d'attendre l'intervalle normal.
- `.State.Health.Log` garde les **5 derniers** résultats, avec la sortie de la commande : c'est là qu'on lit **pourquoi** un conteneur est malade.

**Une panne après le démarrage** (on rend la page illisible) :

```
+8s  healthy   streak=1
+13s healthy   streak=2
+18s unhealthy streak=3
…
hc2 Up 43 seconds (unhealthy)
      1 health_status: healthy                ← docker events --filter event=health_status
      1 health_status: unhealthy
```

> ⚠️ Si l'application **ne devient jamais saine**, elle reste `starting` pendant toute la `start-period` (les échecs ne comptent pas), puis passe `unhealthy` après `retries` échecs. Une `start-period` trop longue retarde donc la détection d'une application qui ne démarre pas.

#### Surcharger au lancement

```bash
docker run -d --health-cmd 'wget -q --spider http://127.0.0.1/ || exit 1' --health-interval 2s nginx:1.27-alpine
docker run -d --no-healthcheck demo-hc:1                 # Désactive le test de l'image
docker inspect -f '{{json .Config.Healthcheck}}' <conteneur>
# {"Test":["NONE"],…}
```

Dans un Dockerfile, `HEALTHCHECK NONE` désactive le test hérité de l'image de base. En Compose : clé `healthcheck` (partie 1, chapitre 8).

#### Écrire un bon test

| Règle | Raison |
|---|---|
| Tester un **point d'accès dédié** (`/health`, `/ready`) | Léger, sans effet de bord, peut vérifier les dépendances essentielles |
| Utiliser un outil **présent dans l'image** | `curl` est absent de nombreuses images ; `wget` (BusyBox) est dans Alpine ; dans une image distroless, l'application doit fournir sa propre commande de test (`/bonjour -health`, voir [2.2.2](#222-séparer-build-et-runtime)) |
| Forme `CMD ["exe", "arg"]` quand c'est possible | Pas besoin de shell (absent des images distroless) |
| Délai court, test rapide | Le test s'exécute dans le conteneur, avec ses limites de ressources |
| Ne pas tester les dépendances **externes** de façon stricte | Une base de données indisponible rendrait tous les conteneurs `unhealthy` en même temps |

> 💡 Avec Docker seul, `unhealthy` est **informatif** : aucun redémarrage (partie 1, chapitre 9). Il sert à Compose (`depends_on: condition: service_healthy`) et surtout à **Swarm**, qui remplace les tâches malades et s'en sert pendant les mises à jour (partie 2, chapitre 6).

### 2.1.4. Instructions `ONBUILD`, `LABEL`, `STOPSIGNAL`

#### `ONBUILD` : des instructions différées

`ONBUILD` enregistre une instruction qui s'exécutera **lors de la construction d'une image dérivée**, juste après son `FROM`. Usage typique : une image de base d'entreprise qui impose une façon de construire.

```dockerfile
# base-python:1, maintenue par l'équipe plateforme
FROM python:3.13-alpine
LABEL org.opencontainers.image.vendor="Équipe plateforme" \
      com.exemple.base="python-entreprise"
WORKDIR /app
ONBUILD COPY requirements.txt .
ONBUILD RUN pip install --no-cache-dir -r requirements.txt
ONBUILD COPY . .
CMD ["python", "app.py"]
```

```dockerfile
# Dockerfile d'une application : une seule ligne
FROM base-python:1
```

```
#5 [1/1] FROM docker.io/library/base-python:1@sha256:f20e53aa3c11…
#6 [2/4] ONBUILD COPY requirements.txt .
#7 [3/4] ONBUILD RUN pip install --no-cache-dir -r requirements.txt
#8 [4/4] ONBUILD COPY . .
```

```bash
docker image inspect -f '{{json .Config.OnBuild}}' base-python:1
# ["COPY requirements.txt .","RUN pip install --no-cache-dir -r requirements.txt","COPY . ."]
docker image inspect -f '{{json .Config.OnBuild}}' mon-app:1
# null
```

| Propriété | Conséquence |
|---|---|
| Les déclencheurs ne s'exécutent qu'**une fois**, dans l'image **fille** | Ils ne sont pas transmis aux petites-filles (`OnBuild` vaut `null` dans `mon-app:1`) |
| Le Dockerfile de l'application ne montre pas ce qui se passe | Comportement **implicite**, déroutant pour qui ne connaît pas l'image de base |
| Le contexte de l'application doit contenir les fichiers attendus | Sans `requirements.txt`, la construction échoue |

> 💡 Les images officielles ont abandonné les variantes `-onbuild` (`python:3-onbuild`, `node:onbuild`…) : trop implicites. Aujourd'hui, on préfère un **Dockerfile type** documenté, ou les étapes partagées d'un multi-stage. `ONBUILD` reste utile pour des images de base internes, à condition de le **documenter**.

#### `LABEL` : héritage et surcharge

Les labels sont **hérités** de l'image de base et peuvent être surchargés, dans le Dockerfile ou à la construction :

```bash
docker build -t mon-app:2 --label com.exemple.base=surcharge --label org.opencontainers.image.version=2.0 app
docker image inspect -f '{{json .Config.Labels}}' mon-app:2
```

```json
{"com.exemple.base":"surcharge","org.opencontainers.image.vendor":"Équipe plateforme","org.opencontainers.image.version":"2.0"}
```

Clés standard de l'OCI (`org.opencontainers.image.*`) à renseigner :

| Clé | Contenu |
|---|---|
| `title`, `description` | Nom et description |
| `version` | Version de l'application |
| `revision` | Identifiant du commit |
| `created` | Date de construction (RFC 3339) |
| `source`, `url`, `documentation` | Dépôt de code, page du projet, documentation |
| `vendor`, `authors`, `licenses` | Éditeur, contacts, licence (SPDX) |
| `base.name`, `base.digest` | Image de base et son digest |

> ⚠️ Un label **hérité** peut induire en erreur : une image construite `FROM nginx` porte le label `maintainer` de nginx. Surchargez les labels qui décrivent l'image (`title`, `version`, `vendor`…).

> 💡 Ne pas confondre **labels** (dans la configuration de l'image, visibles par `docker inspect`) et **annotations** OCI (sur le manifeste ou l'index, lues par les registries) : `docker buildx build --annotation "index:org.opencontainers.image.description=…"`.

#### `STOPSIGNAL`

`STOPSIGNAL` change le signal envoyé par `docker stop` (par défaut `SIGTERM`). Exemple : une application qui ne s'arrête proprement que sur `SIGINT` :

```dockerfile
FROM alpine:3.22
STOPSIGNAL SIGINT
CMD ["sh", "-c", "trap 'echo SIGINT reçu : arrêt propre; exit 0' INT; trap 'echo SIGTERM reçu' TERM; echo prêt; while :; do sleep 1 & wait $!; done"]
```

| Lancement | Durée de `docker stop` | Sortie | Code |
|---|---|---|---|
| `docker run demo-sig:1` | 0,1 s | `SIGINT reçu : arrêt propre` | 0 |
| `docker run --stop-signal SIGTERM demo-sig:1` (puis `stop -t 3`) | 3 s | `SIGTERM reçu` (ignoré) | 137 |

Exemples réels : `nginx` utilise `SIGQUIT` (arrêt « gracieux » qui termine les requêtes en cours), `php-fpm` aussi. Vérification : `docker image inspect -f '{{.Config.StopSignal}}' nginx:1.27-alpine` → `SIGQUIT`.

---

## 2.2. Multi-stage builds

### 2.2.1. Principe et intérêt

Une image a besoin, pour être **construite**, d'outils (compilateur, gestionnaire de dépendances, en-têtes…) dont elle n'a **pas besoin pour s'exécuter**. Un Dockerfile **multi-stage** contient plusieurs `FROM` : chacun commence une **étape** (*stage*). L'image finale est la dernière étape, dans laquelle on **copie** seulement le résultat des étapes précédentes (`COPY --from=`).

```
┌──────────── étape « build » ────────────┐        ┌────────── étape finale ──────────┐
│ golang:1.26-alpine (364 Mo)             │        │ distroless/static (6 Mo)         │
│  + sources, modules, cache…             │        │                                  │
│  go build → /out/bonjour  ──────────────┼─COPY──►│ /bonjour                         │
└─────────────────────────────────────────┘ --from └──────────────────────────────────┘
       jetée après la construction                       = image publiée : 15 Mo
```

| Gain | Explication |
|---|---|
| **Taille** | Ni compilateur ni sources dans l'image finale |
| **Sécurité** | Moins de logiciels = moins de vulnérabilités et d'outils pour un attaquant (pas de shell, pas de gestionnaire de paquets) |
| **Un seul Dockerfile** | Fini les scripts « construire dans un conteneur, extraire, reconstruire » |
| **Parallélisme** | BuildKit construit en parallèle les étapes indépendantes, et **ignore** celles dont l'image finale ne dépend pas |

### 2.2.2. Séparer build et runtime

L'application `bonjour` (Go) répond sur le port 8080 ; lancée avec `-health`, elle interroge son propre point `/health` (ce qui sert de test de santé sans `curl`).

**Version naïve, en une étape :**

```dockerfile
FROM golang:1.26-alpine
WORKDIR /src
COPY . .
RUN go build -o /bonjour .
EXPOSE 8080
CMD ["/bonjour"]
```

**Version multi-stage :**

```dockerfile
# syntax=docker/dockerfile:1

# ---- Étape 1 : compilation ----
FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod ./
RUN go mod download                                   # Dépendances : couche mise en cache
COPY . .
ARG VERSION=dev
RUN CGO_ENABLED=0 go build -trimpath -ldflags "-s -w -X main.version=${VERSION}" -o /out/bonjour .

# ---- Étape 2 : tests (construite seulement si on la demande) ----
FROM build AS test
RUN go test -v ./...

# ---- Étape 3 : image finale minimale ----
FROM gcr.io/distroless/static-debian12:nonroot AS final
COPY --from=build /out/bonjour /bonjour
EXPOSE 8080
USER nonroot:nonroot
HEALTHCHECK --interval=10s --timeout=2s CMD ["/bonjour", "-health"]
ENTRYPOINT ["/bonjour"]
```

```bash
docker build -f Dockerfile.mono -t bonjour:mono .
docker build --build-arg VERSION=1.0.0 -t bonjour:1.0.0 .
docker image ls bonjour
```

```
IMAGE           ID             DISK USAGE   CONTENT SIZE   EXTRA
bonjour:1.0.0   5bb3ae132099       15.2MB         3.41MB
bonjour:mono    03a6aaffb924        490MB         97.8MB
```

**32 fois plus petite**, pour le même programme. Et :

```bash
docker run -d --name bj -p 8080:8080 bonjour:1.0.0
curl -s localhost:8080
docker ps --filter name=bj --format '{{.Status}}'
docker exec bj sh
```

```
Bonjour depuis 9b01a21ba923 (version 1.0.0)
Up 12 seconds (healthy)
OCI runtime exec failed: exec failed: unable to start container process: exec: "sh": executable file not found in $PATH
```

| Détail du Dockerfile | Pourquoi |
|---|---|
| `COPY go.mod` puis `go mod download` avant `COPY . .` | Les dépendances ne sont retéléchargées que si `go.mod` change (partie 1, chapitre 6) |
| `CGO_ENABLED=0` | Binaire **statique**, sans dépendance à la bibliothèque C : il tourne sur `scratch` ou `distroless/static` |
| `-ldflags "-s -w"` | Retire les symboles de débogage (binaire plus petit) |
| `-X main.version=${VERSION}` | Injecte la version dans le binaire |
| `-trimpath` | Retire les chemins de la machine de construction (reproductibilité) |
| `:nonroot` + `USER nonroot` | L'image distroless fournit un utilisateur non privilégié (UID 65532) |

> 💡 **Le même principe vaut pour tous les langages** : Java (`maven` → `eclipse-temurin:21-jre`), Node.js (`npm ci` + build → `node:22-slim` avec les seules dépendances de production), Python (construction des *wheels* → `python:3.13-slim`), front-end (`npm run build` → `nginx:alpine` qui sert les fichiers statiques).

#### `COPY --from` une image externe

`--from` accepte aussi une **image** quelconque, pas seulement une étape :

```dockerfile
COPY --from=nginx:1.28-alpine /etc/nginx/nginx.conf /etc/nginx/nginx.conf
COPY --from=docker.io/library/busybox:1.37 /bin/busybox /busybox      # Un outil ponctuel
```

### 2.2.3. Cibler une étape (`--target`)

```bash
docker build --target test .                    # Construit jusqu'à l'étape « test » : lance les tests
docker build --target build -t bonjour:dev .    # Image de développement, avec le compilateur
```

```
#13 13.91 --- PASS: TestVersion (0.00s)
#13 13.91 PASS
```

Sans `--target`, la cible est la **dernière** étape. BuildKit n'exécute que les étapes **nécessaires** : l'étape `test` n'apparaît pas dans un build normal.

```
#8  [build 1/6] FROM docker.io/library/golang:1.26-alpine@sha256:3082…
#11 [build 3/6] COPY go.mod ./
…
#15 [final 2/2] COPY --from=build /out/bonjour /bonjour
                                                       ← aucune ligne [test …]
```

> 💡 Avec l'ancien moteur de construction (avant BuildKit, désactivé par défaut depuis Docker 23), **toutes** les étapes étaient exécutées, dans l'ordre. Une étape de tests ne peut donc servir de « barrière » que si on la cible explicitement, ou si l'étape finale en dépend (`COPY --from=test …`).

| Usage de `--target` | Exemple |
|---|---|
| Tests en CI | `docker build --target test .` |
| Image de développement | `--target dev` : étape avec outils de débogage et rechargement à chaud |
| Plusieurs images depuis un Dockerfile | `--target api`, `--target worker` |
| En Compose | `build: { context: ., target: dev }` |

---

## 2.3. Optimisation de la taille des images

### 2.3.1. Images de base minimales (alpine, slim, distroless, scratch)

Le même binaire Go, copié sur cinq images de base différentes :

```dockerfile
FROM golang:1.26-alpine AS build
WORKDIR /src
COPY . .
RUN CGO_ENABLED=0 go build -ldflags "-s -w" -o /bonjour .
FROM <base>
COPY --from=build /bonjour /bonjour
ENTRYPOINT ["/bonjour"]
```

| Image de base | Taille sur disque | Taille téléchargée | Shell | Gestionnaire de paquets | Vulnérabilités connues ¹ |
|---|---|---|---|---|---|
| `scratch` | **9 Mo** | 2,7 Mo | Non | Non | 0 |
| `gcr.io/distroless/static-debian12:nonroot` | 15,2 Mo | 3,4 Mo | Non | Non | 1 (gravité inconnue) |
| `alpine:3.22` | 21,8 Mo | 6,5 Mo | Oui (BusyBox) | `apk` | 1 moyenne |
| `debian:bookworm-slim` | 123 Mo | 30,9 Mo | Oui | `apt` | 241 dont 4 critiques |
| `ubuntu:24.04` | 126 Mo | 32,5 Mo | Oui | `apt` | — |

¹ Scan Trivy de l'image de base, relevé sur le laboratoire ([2.6](#26-scan-de-vulnérabilités)). Ces chiffres changent chaque jour.

| Base | Contenu | À choisir quand… |
|---|---|---|
| `scratch` | **Rien** : image vide | Binaire statique qui n'a besoin de rien : ni certificats, ni fuseaux horaires, ni utilisateur |
| `distroless/static` | Certificats CA, fuseaux horaires, `/etc/passwd` (utilisateur `nonroot`), `/tmp` | Binaire statique qui fait du HTTPS ou utilise des dates : le choix par défaut pour Go, Rust |
| `distroless/base`, `cc`, `java`, `python3`, `nodejs` | Bibliothèque C, ou environnement d'exécution d'un langage | Binaire dynamique, ou langage interprété |
| `alpine` | BusyBox, `musl`, `apk` | Besoin d'un shell et de quelques outils ; attention à `musl` (différences avec `glibc` : DNS, performances, extensions compilées) |
| `-slim` (Debian) | Debian réduite (`glibc`) | Compatibilité maximale (extensions Python, Java, logiciels propriétaires) |

> ⚠️ **`scratch` n'a pas de certificats CA** : un appel HTTPS échoue (`x509: certificate signed by unknown authority`). Copiez-les (`COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/`) ou préférez `distroless/static`. Pas non plus de `/etc/passwd` : `USER 65532` fonctionne, `USER nonroot` non.

> 💡 **Déboguer une image sans shell** : distroless fournit des variantes `:debug` (avec BusyBox) ; sinon, on attache un conteneur d'outils au conteneur (`--pid container:…`, `--network container:…`, partie 1, chapitre 9), ou `docker debug` (Docker Desktop).

### 2.3.2. Réduction et regroupement des couches

Rappels de la partie 1 (chapitre 6) : la **taille** compte plus que le **nombre** de couches ; un fichier supprimé dans une couche ultérieure occupe **toujours** de la place. Techniques avancées :

| Technique | Exemple |
|---|---|
| Créer et supprimer dans le **même** `RUN` | `RUN apt-get update && apt-get install -y … && rm -rf /var/lib/apt/lists/*` |
| **Multi-stage** : ce qui est jeté ne pèse rien | Compilateur, sources, fichiers intermédiaires dans une étape de build |
| **Cache mounts** au lieu de caches dans l'image | `RUN --mount=type=cache,target=/root/.cache/pip pip install …` ([2.4.3](#243-cache-mounts-et-secrets-de-build)) |
| **Bind mount** temporaire pour un fichier volumineux utilisé une fois | `RUN --mount=type=bind,source=gros.tar.gz,target=/tmp/x.tgz tar xzf /tmp/x.tgz -C /opt` : l'archive n'entre jamais dans une couche |
| `COPY --chmod` / `--chown` | Évite un `RUN chmod` qui **dupliquerait** les fichiers dans une nouvelle couche |
| `COPY --link` | Couche indépendante des précédentes : réutilisable même si la base change (*rebase*) |
| Options des gestionnaires de paquets | `apk add --no-cache`, `apt-get install --no-install-recommends`, `pip install --no-cache-dir` |

> ⚠️ `RUN chmod -R 755 /app` après `COPY . /app` **double** la taille de `/app` : chaque fichier modifié est recopié dans la nouvelle couche. Utilisez `COPY --chmod=755`.

### 2.3.3. Analyse d'une image (`docker history`, dive)

#### `docker history`

```bash
docker history --format '{{.Size}}\t{{.CreatedBy}}' bonjour:1.0.0
```

```
0B      ENTRYPOINT ["/bonjour"]
0B      HEALTHCHECK {Test:[CMD /bonjour -health] Int…
0B      USER nonroot:nonroot
0B      EXPOSE [8080/tcp]
6.29MB  COPY /out/bonjour /bonjour # buildkit
319kB   bazel build //common:cacerts_debian12_amd64_…
…
4.24MB  bazel build @bookworm//tzdata/amd64:data_sta…
582kB   bazel build @bookworm//base-files/amd64:data…
```

On lit la contribution de chaque instruction : 6,3 Mo pour notre binaire, le reste vient de distroless (construite avec Bazel). `docker history` ne montre **pas** les étapes intermédiaires d'un multi-stage : elles ne font pas partie de l'image.

#### dive

**dive** explore le **contenu** de chaque couche et mesure le **gaspillage** (fichiers ajoutés puis supprimés ou remplacés). En mode interactif :

```bash
docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock wagoodman/dive:v0.13.1 gaspi:1
```

En mode **CI** (`CI=true`), il produit un verdict et un code de retour, utilisables dans un pipeline. Sur une image volontairement mal construite (un fichier de 50 Mo créé puis supprimé dans un autre `RUN`) :

```bash
docker run --rm -e CI=true -v /var/run/docker.sock:/var/run/docker.sock wagoodman/dive:v0.13.1 gaspi:1
```

```
  efficiency: 66.7698 %
  wastedBytes: 52795184 bytes (53 MB)
  userWastedPercent: 63.2227 %
Inefficient Files:
Count  Wasted Space  File Path
    2         52 MB  /gros
    2        168 kB  /var/lib/dpkg/status-old
…
Results:
  FAIL: highestUserWastedPercent: too many bytes wasted, relative to the user bytes added (%-user-wasted-bytes=0.6322274985035917 > threshold=0.1)
  SKIP: highestWastedBytes: rule disabled
  FAIL: lowestEfficiency: image efficiency is too low (efficiency=0.6676984296423207 < threshold=0.9)
Result:FAIL [Total:3] [Passed:2] [Failed:0] …
```

Code de retour : **1**. Sur `bonjour:1.0.0` : `efficiency: 99.9959 %`, `Result:PASS`, code 0.

| Indicateur | Signification |
|---|---|
| `efficiency` | Part des octets de l'image qui sont réellement utiles |
| `wastedBytes` | Octets présents dans les couches mais invisibles dans le système de fichiers final |
| `userWastedPercent` | Gaspillage rapporté à ce que **vous** avez ajouté (hors image de base) |

Seuils réglables par `.dive-ci` ou `--lowestEfficiency`, `--highestUserWastedPercent`.

> 💡 dive fonctionne avec le stockage containerd de Docker 29 (il lit l'image par l'API du daemon). Épinglez sa version (`v0.13.1`) : le tag `latest` n'est plus mis à jour régulièrement.

---

## 2.4. Cache de build / BuildKit

### 2.4.1. Fonctionnement du cache

Rappel (partie 1, chapitre 6) : chaque instruction produit une couche ; si l'instruction **et** tout ce dont elle dépend sont identiques à une construction précédente, la couche est réutilisée (`CACHED`). Dès qu'une instruction est reconstruite, toutes les **suivantes** le sont aussi.

| Instruction | Clé de cache |
|---|---|
| `FROM image:tag` | Le **digest** résolu de l'image (un nouveau `pull` de la base invalide tout) |
| `RUN commande` | Le **texte** de la commande (+ `ARG`/`ENV` en vigueur, + montages) ; **pas** son résultat : `RUN apt-get update` reste en cache même si les dépôts ont changé |
| `COPY` / `ADD` | Le **contenu** (somme de contrôle) et les métadonnées des fichiers copiés |
| `ARG` | Sa valeur, pour toutes les instructions qui suivent sa déclaration ([2.1.1](#211-arg-vs-env-et-build-arguments)) |

```bash
docker build --no-cache .            # Ignore tout le cache
docker build --no-cache-filter build .   # Ignore le cache d'une étape seulement
docker build --pull .                # Retélécharge l'image de base (nouvelle version éventuelle)
```

> 📌 **À retenir** : le cache rend `RUN apt-get update && apt-get install …` **figé** dans le temps. Pour intégrer les correctifs de sécurité, reconstruisez régulièrement avec `--pull --no-cache` ([2.7.1](#271-mises-à-jour-des-images-de-base)).

### 2.4.2. BuildKit et `docker buildx`

**BuildKit** est le moteur de construction de Docker depuis Docker 23 ; `docker build` est un alias de `docker buildx build`. **buildx** est le client qui gère des **builders** :

```bash
docker buildx ls
```

```
NAME/NODE     DRIVER/ENDPOINT   STATUS    BUILDKIT   PLATFORMS
default*      docker
 \_ default    \_ default       running   v0.34.0    linux/amd64 (+3)
```

| Driver | Où tourne BuildKit | Particularités |
|---|---|---|
| `docker` (défaut) | **Dans** le daemon Docker | Images directement disponibles pour `docker run` ; avec le stockage containerd (Docker 29), gère aussi le multi-plateforme et l'export du cache |
| `docker-container` | Dans un **conteneur** `moby/buildkit` | Version de BuildKit indépendante de Docker ; toutes les options ; il faut `--load` ou `--push` pour récupérer le résultat |
| `kubernetes` | Dans des pods | Constructions dans un cluster |
| `remote` | Un démon BuildKit distant | Ferme de construction partagée |

```bash
docker buildx create --name conteneur --driver docker-container --bootstrap
docker buildx ls
docker buildx build --builder conteneur -t y .
docker buildx build --builder conteneur --load -t bonjour:conteneur .
docker buildx rm conteneur
```

```
conteneur        docker-container
 \_ conteneur0    \_ unix:///var/run/docker.sock   running   v0.33.1    linux/amd64 (+3), linux/arm64, linux/386
…
WARNING: No output specified with docker-container driver. Build result will only remain in the build cache. To push result image into registry use --push or to load image into docker use --load
```

> 📌 **Ce qui a changé avec Docker 29** : avec le *containerd image store*, le builder `docker` par défaut sait construire des images **multi-plateformes** et **exporter le cache**. Jusqu'à Docker 28 (stockage classique), il fallait créer un builder `docker-container` pour cela, et `--load` d'une image multi-plateforme était impossible.

Gestion du cache de construction :

```bash
docker buildx du                         # Espace occupé par le cache
docker builder prune                     # Supprime le cache inutilisé
docker builder prune --filter until=72h --max-used-space 5GB    # Garder au plus 5 Go de cache
```

> 💡 Les options de taille de `docker builder prune` ont changé : `--keep-storage` (anciennes versions de buildx) est remplacée par `--max-used-space`, `--reserved-space` et `--min-free-space`.

### 2.4.3. Cache mounts et secrets de build

#### Cache mounts

`RUN --mount=type=cache` monte un répertoire **persistant entre les constructions**, qui n'entre **pas** dans l'image : le cache du gestionnaire de paquets survit à l'invalidation de la couche.

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt
```

Expérience : un premier build avec `flask`, puis ajout de `requests` à `requirements.txt` (la couche `pip install` est invalidée) :

| Dockerfile | Paquets téléchargés au 2ᵉ build | Pris dans le cache | Cache pip dans l'image |
|---|---|---|---|
| Sans cache mount | 24 | 0 | **2,8 Mo** (`/root/.cache/pip`) |
| Avec cache mount | 10 | **14** | Aucun |

| Langage | Cible du cache |
|---|---|
| Python (pip) | `/root/.cache/pip` |
| Node.js (npm) | `/root/.npm` |
| Go | `/root/.cache/go-build` et `/go/pkg/mod` |
| Java (Maven) | `/root/.m2` |
| Debian (apt) | `/var/cache/apt` et `/var/lib/apt` (avec `sharing=locked`, et en retirant `docker-clean`) |
| Alpine (apk) | `/var/cache/apk` (sans `--no-cache`) |

> ⚠️ Un cache mount est **local au builder** : en CI, sur une machine éphémère, il est vide à chaque construction (voir le cache externe, et le chapitre 10 de la partie 2).

#### Secrets de build

```dockerfile
# syntax=docker/dockerfile:1
FROM alpine:3.22
# Le secret est monté dans /run/secrets/<id> pendant ce RUN uniquement
RUN --mount=type=secret,id=depot_token \
    echo "longueur du jeton : $(wc -c < /run/secrets/depot_token) octets" \
 && ls -l /run/secrets/
# Variante : secret exposé comme variable d'environnement, le temps du RUN
RUN --mount=type=secret,id=depot_token,env=DEPOT_TOKEN \
    test -n "$DEPOT_TOKEN" && echo "variable présente"
RUN ls /run/secrets 2>&1 || true
```

```bash
docker build --secret id=depot_token,src=jeton.txt -t sec:1 .           # Depuis un fichier
docker build --secret id=depot_token,env=DEPOT_TOKEN -t sec:2 .         # Depuis une variable du poste
```

```
longueur du jeton : 21 octets
-r--------    1 root     root            21 Oct 19 14:51 depot_token
variable présente
ls: /run/secrets: No such file or directory          ← plus rien après le RUN
```

Le secret n'apparaît **ni** dans les couches, **ni** dans `docker history`, **ni** dans le cache ; BuildKit le masque même dans l'affichage de la construction (`test -n "****"`). Sans `--secret` à la construction, le fichier est absent et le `RUN` échoue (ou ajoutez `required=true` pour un message explicite).

| Montage | Usage |
|---|---|
| `type=secret` | Jeton, mot de passe, fichier `.npmrc`, `pip.conf` avec identifiants |
| `type=ssh` | Agent SSH du poste : `git clone git@…` d'un dépôt privé (`docker build --ssh default .`) |
| `type=cache` | Caches de dépendances |
| `type=bind` | Fichiers du contexte ou d'une autre étape, sans les copier dans une couche |
| `type=tmpfs` | Répertoire temporaire en mémoire |

> ⚠️ Un secret reste un secret **pendant** le `RUN` : si la commande l'écrit dans un fichier (`echo $TOKEN > ~/.npmrc`) sans le supprimer dans le **même** `RUN`, il se retrouve dans la couche.

### 2.4.4. Cache externe et builds multi-plateformes

#### Exporter et importer le cache

Sur une machine de CI éphémère, le cache local est perdu. BuildKit peut **exporter** le cache et le **réimporter** :

| Type | Destination | Usage |
|---|---|---|
| `inline` | Dans l'image elle-même (mode `min` seulement) | Simple ; ne met en cache que les couches de l'image finale |
| `local` | Un répertoire | Cache d'un runner de CI conservé entre deux jobs |
| `registry` | Une image dédiée dans un registry (`…:buildcache`) | Partage entre machines ; `mode=max` met aussi en cache les étapes intermédiaires |
| `gha` | Cache de GitHub Actions | CI GitHub |

```bash
docker build --cache-to type=local,dest=/tmp/cache-bonjour -t x .
docker builder prune -af                                      # Cache local vidé
docker build --progress=plain --cache-from type=local,src=/tmp/cache-bonjour -t x .
```

```
#13 [build 4/4] RUN --mount=type=cache,target=/root/.cache/go-build     CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build …
#13 CACHED
```

En CI, la forme typique :

```bash
docker build \
  --cache-from type=registry,ref=registry.exemple.fr/bonjour:buildcache \
  --cache-to   type=registry,ref=registry.exemple.fr/bonjour:buildcache,mode=max \
  -t registry.exemple.fr/bonjour:1.6.0 --push .
```

#### Construire pour plusieurs architectures

Une image **multi-plateforme** est un **index** (*manifest list*) qui pointe vers une image par plateforme (partie 1, chapitre 6). Deux façons de produire les variantes :

| Méthode | Principe | Performance |
|---|---|---|
| **Émulation** (QEMU) | Les `RUN` de la variante arm64 s'exécutent dans un émulateur | Lente (5 à 20 fois plus) |
| **Compilation croisée** | L'étape de build tourne sur la plateforme native (`--platform=$BUILDPLATFORM`) et produit un binaire pour la cible | Rapide ; possible avec Go, Rust, Java, .NET… |

```dockerfile
# syntax=docker/dockerfile:1
# L'étape de compilation tourne sur la plateforme de la machine qui construit…
FROM --platform=$BUILDPLATFORM golang:1.26-alpine AS build
ARG TARGETOS TARGETARCH
WORKDIR /src
COPY . .
# … et produit un binaire pour la plateforme cible (compilation croisée)
RUN --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 GOOS=$TARGETOS GOARCH=$TARGETARCH go build -ldflags "-s -w" -o /out/bonjour .

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/bonjour /bonjour
ENTRYPOINT ["/bonjour"]
```

```bash
docker run -d --name registry -p 5000:5000 registry:2          # Registry local de test
docker build -f Dockerfile.multi --platform linux/amd64,linux/arm64 -t localhost:5000/bonjour:multi --push .
docker buildx imagetools inspect localhost:5000/bonjour:multi
```

```
Name:      localhost:5000/bonjour:multi
MediaType: application/vnd.oci.image.index.v1+json
Digest:    sha256:796c7d14f34d7dc47d46a9699ded2717e615030242fca2d710a954b65c929057

Manifests:
  Name:        localhost:5000/bonjour:multi@sha256:db01cd573315…
  MediaType:   application/vnd.oci.image.manifest.v1+json
  Platform:    linux/amd64

  Name:        localhost:5000/bonjour:multi@sha256:7adf2e770790…
  Platform:    linux/arm64

  Name:        localhost:5000/bonjour:multi@sha256:160092128aa9…
  Platform:    unknown/unknown
  Annotations:
    vnd.docker.reference.digest: sha256:db01cd573315…
    vnd.docker.reference.type:   attestation-manifest
  …
```

Les entrées `unknown/unknown` sont des **attestations** (provenance de la construction, ajoutée par défaut ; partie 2, chapitre 8). Localement (stockage containerd) :

```bash
docker build -f Dockerfile.multi --platform linux/amd64,linux/arm64 -t bonjour:multi .
docker image ls --tree bonjour:multi
```

```
IMAGE                ID             DISK USAGE   CONTENT SIZE   EXTRA
bonjour:multi        907c444341d4       18.3MB         6.58MB
├─ linux/amd64       db01cd573315       15.2MB         3.41MB
└─ linux/arm64       7adf2e770790       3.17MB         3.17MB
```

**Exécuter** la variante arm64 sur une machine amd64 nécessite l'émulation :

```bash
docker run --rm --platform linux/arm64 bonjour:multi -health      # exec /bonjour: exec format error
docker run --privileged --rm tonistiigi/binfmt --install arm64     # Enregistre QEMU dans le noyau
docker run --rm --platform linux/arm64 alpine:3.22 uname -m        # aarch64
docker run --privileged --rm tonistiigi/binfmt --uninstall qemu-aarch64
```

> ⚠️ L'enregistrement `binfmt` est fait **dans le noyau** de l'hôte : il disparaît au redémarrage, et il vaut pour tous les conteneurs. Il nécessite `--privileged` : à réserver aux machines de construction. Pour des builds arm64 rapides et fiables, utilisez des **machines arm64 natives** (builders `docker-container` à plusieurs nœuds : `docker buildx create --append`).

---

## 2.5. Gestion des tags et versions

### 2.5.1. Versionnement sémantique

Le **versionnement sémantique** (*SemVer*) numérote `MAJEUR.MINEUR.CORRECTIF` :

| Composant | S'incrémente quand… | Exemple |
|---|---|---|
| **MAJEUR** | Changement **incompatible** (API, configuration, format de données) | 1.6.0 → **2**.0.0 |
| **MINEUR** | Nouvelle fonctionnalité **compatible** | 1.5.3 → 1.**6**.0 |
| **CORRECTIF** | Correction compatible | 1.6.0 → 1.6.**1** |
| Suffixe | Préversion : `-rc.1`, `-beta.2` | 2.0.0-rc.1 |

Stratégie de tags des images officielles, à reproduire pour vos images :

```
                    construction du 15 mars           construction du 2 avril
bonjour:1.4.2  ───► sha256:aaa…  (figé)               (inchangé)
bonjour:1.4    ───► sha256:aaa…                       (inchangé)
bonjour:1.5.0                                         sha256:bbb…
bonjour:1.5                                           sha256:bbb…
bonjour:1      ───► sha256:aaa…  ──────────────────►  sha256:bbb…   (déplacé)
bonjour:latest ───► sha256:aaa…  ──────────────────►  sha256:bbb…   (déplacé)
```

```bash
docker build --build-arg VERSION=1.4.2 -t $R:1.4.2 -t $R:1.4 -t $R:1 -t $R:latest .
for t in 1.4.2 1.4 1 latest; do docker push $R:$t; done
curl -s localhost:5000/v2/bonjour/tags/list
```

| Tag | Mobile ? | Usage |
|---|---|---|
| `1.4.2` | **Non** (par convention) | Production, retour arrière |
| `1.4`, `1` | Oui | Suivre automatiquement les correctifs (ou les versions mineures) |
| `latest` | Oui | Commodité pour essayer |
| `sha-3f2a1b9`, `20261019-1532` | Non | Traçabilité vers le commit ou la date de construction (CI) |
| `1.4.2-alpine`, `1.4.2-debian` | Non | Variantes d'une même version |

> 💡 Les images officielles **reconstruisent** aussi les tags précis (`nginx:1.28.0`) quand l'image de base reçoit des correctifs : même un tag « figé » peut changer de contenu. Seul le **digest** est immuable ([2.5.3](#253-références-par-digest)). Certains registries (Harbor, ECR, GitLab) permettent de rendre des tags **immuables** (refus d'un `push` qui les écraserait).

### 2.5.2. Problèmes du tag `latest`

`latest` n'a rien de spécial : c'est le tag **par défaut**, appliqué quand on n'en précise pas. Il ne signifie **pas** « la plus récente ».

**Démonstration** : la version 1.4.2 tourne en production avec `latest` ; on publie 1.5.0 et on déplace `latest`. Sur un serveur qui a déjà une image `latest` en local :

```bash
docker run -d --name prod -p 8081:8080 $R:latest && curl -s localhost:8081
docker run -d --name prod --pull always -p 8081:8080 $R:latest && curl -s localhost:8081
```

```
Bonjour depuis e4c839cbbbe3 (version 1.4.2)       ← l'image locale, périmée
latest: Pulling from bonjour
Digest: sha256:28815237d717627000056289be3492e74de00218d4e898234b8b18880a3efc8b
Status: Downloaded newer image for localhost:5000/bonjour:latest
Bonjour depuis ec00a460d94f (version 1.5.0)
```

| Problème de `latest` | Conséquence |
|---|---|
| `docker run` ne retélécharge **pas** une image déjà présente | Deux serveurs peuvent exécuter deux versions différentes sous le **même** nom |
| On ne sait pas **quelle version** tourne | Diagnostic difficile ; `docker ps` affiche `latest` |
| Retour arrière impossible | « Revenir à la version précédente de `latest` » n'a pas de sens |
| Mise à jour **involontaire** | Un redémarrage, un nouveau nœud Swarm, un `pull` ramènent une version majeure différente |
| Pas forcément la plus récente | Certains projets ne déplacent `latest` que pour les versions stables, d'autres jamais |

> 📌 **À retenir** : en production (Compose, stacks, Kubernetes), référencez une **version précise** (`1.4.2`) ou un **digest**. `latest` est réservé aux essais.

### 2.5.3. Références par digest

Le **digest** (`sha256:…`) est l'empreinte du **manifeste** (ou de l'index) : il identifie un contenu **exact et immuable**.

```bash
docker image inspect -f '{{json .RepoDigests}}' $R:1.4.2
docker buildx imagetools inspect $R:1.4.2 --format '{{.Manifest.Digest}}'
curl -sI -H 'Accept: application/vnd.oci.image.index.v1+json' localhost:5000/v2/bonjour/manifests/1.4.2 | grep -i digest
```

```
["localhost:5000/bonjour@sha256:d33faaac2907ef916aa39d8d1dbd01507bf53eb7764e352a54a523563340e37e"]
sha256:d33faaac2907ef916aa39d8d1dbd01507bf53eb7764e352a54a523563340e37e
Docker-Content-Digest: sha256:d33faaac2907ef916aa39d8d1dbd01507bf53eb7764e352a54a523563340e37e
```

```bash
docker run -d --name prod -p 8081:8080 $R@sha256:d33faaac…
docker run -d --name prod -p 8081:8080 $R:1.5.0@sha256:d33faaac…      # Tag + digest
```

```
Bonjour depuis 5bf1e6b347ab (version 1.4.2)
Bonjour depuis 07bb732a85ea (version 1.4.2)       ← le tag est ignoré : le digest l'emporte
```

| Forme | Exemple | Usage |
|---|---|---|
| `nom@sha256:…` | `nginx@sha256:6564…` | Contenu exact garanti |
| `nom:tag@sha256:…` | `nginx:1.28-alpine@sha256:6564…` | Contenu exact, **et** lisible par un humain. Le tag n'est qu'informatif : c'est le digest qui est utilisé |

| Digest de l'**index** | Digest d'une **plateforme** |
|---|---|
| Le même sur toutes les machines | Différent pour amd64 et arm64 |
| À utiliser dans `FROM`, Compose, stacks | Identifie une variante précise |
| `docker buildx imagetools inspect … --format '{{.Manifest.Digest}}'` | Listé sous `Manifests:` |

> ⚠️ Un digest **épingle** aussi les vulnérabilités : l'image ne reçoit plus aucun correctif. Épingler par digest suppose un outil qui **propose** les mises à jour (Renovate, Dependabot : [2.7.1](#271-mises-à-jour-des-images-de-base)).

---

## 2.6. Scan de vulnérabilités

### 2.6.1. Outils (Docker Scout, Trivy)

Un **scanner** inventorie les paquets d'une image (paquets du système, bibliothèques Python, modules Go, JAR…) et les compare à des bases de **vulnérabilités connues** (CVE, avis des distributions, GitHub Advisory…).

| Outil | Éditeur | Licence | Particularités |
|---|---|---|---|
| **Docker Scout** | Docker | Gratuit limité, payant au-delà | Plugin `docker scout` (inclus dans Docker Desktop ; à installer sur Docker Engine), intégré à Docker Hub ; **nécessite un compte Docker** ; recommandations d'images de base |
| **Trivy** | Aqua Security | Libre (Apache 2.0) | Images, systèmes de fichiers, dépôts Git, fichiers IaC, SBOM ; très utilisé en CI |
| **Grype** | Anchore | Libre (Apache 2.0) | Couplé à **Syft** (génération de SBOM) |
| Scanners des registries | Harbor (Trivy intégré), GitLab, ECR, ACR, GCR | — | Scan automatique au `push` |

```bash
# Docker Scout (après docker login)
docker scout quickview nginx:1.27-alpine
docker scout cves --only-severity critical,high nginx:1.27-alpine
docker scout recommendations nginx:1.27-alpine
```

**Trivy** s'utilise sans installation, en conteneur. Le répertoire `~/.cache/trivy` conserve la base de vulnérabilités entre deux scans (sur le laboratoire, elle y est pré-téléchargée) :

```bash
T="docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v $HOME/.cache/trivy:/root/.cache/ aquasec/trivy:0.76.0"
$T image --severity HIGH,CRITICAL python:3.13-slim
```

> 💡 Le premier scan télécharge la base de vulnérabilités (quelques dizaines de Mo, une vingtaine de secondes). Elle est mise à jour toutes les 6 heures environ ; hors ligne, `--skip-db-update` utilise la copie locale.

### 2.6.2. Lecture d'un rapport de vulnérabilités

```
python:3.13-slim (debian 13.7)
==============================
Total: 44 (HIGH: 44, CRITICAL: 0)

┌───────────────┬────────────────┬──────────┬──────────────┬────────────────────┬───────────────┬────────────────────────────────────────┐
│    Library    │ Vulnerability  │ Severity │    Status    │ Installed Version  │ Fixed Version │                 Title                  │
├───────────────┼────────────────┼──────────┼──────────────┼────────────────────┼───────────────┼────────────────────────────────────────┤
│ bsdutils      │ CVE-2026-76642 │ HIGH     │ affected     │ 1:2.41.5-0+deb13u1 │               │ util-linux: failed external mount      │
│               │                │          │              │                    │               │ helper still runs privileged X-mount…  │
```

| Colonne | Signification |
|---|---|
| **Library** | Paquet concerné (ici, paquet Debian) |
| **Vulnerability** | Identifiant (CVE, GHSA…) ; le lien mène à la description |
| **Severity** | `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `UNKNOWN` — selon la distribution ou le score CVSS |
| **Status** | `fixed` : une version corrigée existe ; `affected` : pas encore de correctif ; `will_not_fix` : la distribution ne corrigera pas |
| **Installed / Fixed Version** | Version présente, version qui corrige |

**Comparaison** (relevé du laboratoire, toutes gravités) :

| Image | Critiques | Hautes | Total |
|---|---|---|---|
| `python:3.13` | 17 | 361 | 4095 |
| `python:3.13-slim` | 0 | 48 | 172 |
| `python:3.13-alpine` | 0 | 4 | 7 |
| `debian:bookworm-slim` | 4 | 60 | 241 |
| `alpine:3.22` | 0 | 0 | 1 |
| `gcr.io/distroless/static-debian12:nonroot` | 0 | 0 | 1 |
| `bonjour:1.0.0` (multi-stage sur distroless) | 0 | 0 | 1 |
| `nginx:1.27-alpine` | 2 | 53 | 202 |

Lire un rapport, c'est **trier** :

1. **Les vulnérabilités corrigeables** d'abord : `--ignore-unfixed`. Pour `python:3.13-slim`, 172 vulnérabilités, mais **8** seulement ont un correctif disponible.
2. **La gravité dans votre contexte** : la critique de `nginx:1.27-alpine` concerne `libcrypto3` (« *Heap buffer overflow on 32-bit systems* ») : sur une machine 64 bits, le risque réel est faible. Mais un scanner ne le sait pas.
3. **L'exposition** : un paquet présent mais jamais utilisé par l'application est moins urgent qu'une bibliothèque appelée sur des données venant du réseau.
4. **La provenance** : beaucoup de vulnérabilités viennent de l'**image de base**, pas de votre code.

```bash
# Dans un pipeline : échouer s'il existe une vulnérabilité CRITIQUE corrigeable
$T image --severity CRITICAL --ignore-unfixed --exit-code 1 nginx:1.27-alpine      # code 1
$T image --severity CRITICAL --ignore-unfixed --exit-code 1 alpine:3.22            # code 0
```

> 💡 Un fichier **`.trivyignore`** (une CVE par ligne, avec un commentaire justificatif) documente les vulnérabilités **acceptées** après analyse. Revoyez-le régulièrement : une exception oubliée devient un angle mort.

### 2.6.3. Corriger les vulnérabilités

| Cause | Correction | Exemple |
|---|---|---|
| Image de base **périmée** (tag qui n'est plus maintenu) | Passer à une branche maintenue | `nginx:1.27-alpine` (dernière construction : avril 2025, Alpine 3.21.3) → version actuelle |
| Base maintenue mais **pas encore reconstruite** | Mettre à jour les paquets dans votre image | `RUN apk upgrade --no-cache` / `apt-get upgrade -y` |
| Base trop **lourde** | Changer de famille d'image | `python:3.13` → `python:3.13-slim` → distroless |
| Outils de construction dans l'image finale | **Multi-stage** | `bonjour:mono` → `bonjour:1.0.0` |
| Dépendance applicative vulnérable | Mettre à jour la dépendance | `requirements.txt`, `go.mod`, `package.json` |
| Pas de correctif (`affected`) | Évaluer, atténuer (moindre privilège, partie 2 chapitre 8), documenter dans `.trivyignore` | — |

Exemple : les vulnérabilités de `nginx:1.27-alpine` viennent de paquets Alpine non mis à jour (42 `libcrypto3`/`libssl3`, 28 `libexpat`, 24 `curl`…) :

```dockerfile
FROM nginx:1.27-alpine
RUN apk upgrade --no-cache
```

```
nginx-corrige:1 : aucune
```

> ⚠️ `apk upgrade` / `apt-get upgrade` est un **pansement** : l'image grossit (paquets en double dans les couches), et la version d'nginx elle-même n'est pas corrigée. La vraie correction est de suivre une **branche maintenue** de l'image de base et de **reconstruire** régulièrement.

---

## 2.7. Gestion du cycle de vie des images

### 2.7.1. Mises à jour des images de base

Une image construite il y a six mois contient les vulnérabilités découvertes depuis six mois. Il faut **savoir** quand la base change, puis **reconstruire**.

**Détecter une nouvelle version de la base** : comparer le digest local au digest du registry.

```bash
for img in nginx:1.28-alpine python:3.13-slim; do
  local=$(docker image inspect -f '{{index .RepoDigests 0}}' $img | cut -d@ -f2)
  distant=$(docker buildx imagetools inspect $img --format '{{.Manifest.Digest}}')
  [ "$local" = "$distant" ] && echo "$img : à jour" || echo "$img : NOUVELLE VERSION disponible"
done
```

**Retrouver les bases d'une image construite** : l'attestation de provenance (ajoutée par BuildKit au `push`) les liste.

```bash
docker buildx imagetools inspect localhost:5000/bonjour:1.6.0 --format '{{json .Provenance}}' \
  | jq -r '.SLSA.buildDefinition.resolvedDependencies[].uri'
```

```
pkg:docker/docker/dockerfile@1
pkg:docker/golang@1.26-alpine?platform=linux%2Famd64
pkg:docker/gcr.io/distroless/static-debian12@nonroot?platform=linux%2Famd64
```

**Automatiser** :

| Outil | Rôle |
|---|---|
| **Renovate**, **Dependabot** | Ouvrent une demande de fusion quand une nouvelle version (ou un nouveau digest) de l'image de base est publiée : `FROM`, Compose, Kubernetes |
| Reconstruction **planifiée** en CI | `docker build --pull --no-cache` chaque nuit ou chaque semaine, puis scan, puis publication d'un nouveau correctif (`1.6.1`) |
| Scan **continu** des images publiées | Scout, Harbor : alerte quand une nouvelle CVE touche une image **déjà** en production |

> 📌 **À retenir** : `--pull` récupère la nouvelle base, `--no-cache` réexécute les `RUN apk upgrade` / `apt-get install` figés par le cache. Sans ces options, « reconstruire » ne corrige rien.

### 2.7.2. Politiques de rétention et nettoyage

#### Sur les hôtes Docker

```bash
docker image prune                               # Images pendantes (<none>) : rares avec Docker 29
docker image prune -a --filter "until=168h"      # Images inutilisées de plus de 7 jours
docker image prune -a --filter "label=org.opencontainers.image.vendor=Équipe plateforme"
docker image prune -a --filter "label!=conserver=oui"
docker builder prune --filter until=72h --max-used-space 10GB
```

> ⚠️ `docker image prune -a` supprime **toute** image non utilisée par un conteneur, y compris celles téléchargées à l'avance pour un démarrage rapide. Sur le laboratoire, `--filter until=1h` a libéré 4,3 Go : toutes les images pré-téléchargées. Combinez les filtres (`label`, `until`) et planifiez ce nettoyage (timer systemd, cron).

#### Sur un registry

Une politique de rétention typique :

| Tags | Conservation |
|---|---|
| Versions publiées (`1.4.2`) | Toutes, ou les N dernières de chaque branche mineure |
| Tags de CI (`sha-…`, `pr-123`) | 30 jours |
| Tags mobiles (`1`, `1.4`, `latest`) | Toujours (ils pointent vers une version conservée) |
| Images sans tag (anciennes versions d'un tag déplacé) | Supprimées |

Les registries d'entreprise (Harbor, GitLab, ECR, Artifactory) appliquent ces règles automatiquement (*retention policies*, *cleanup policies*). Avec le registry minimal `registry:2` (partie 2, chapitre 3), tout est **manuel**, en deux temps :

1. **Supprimer** les manifestes par l'API (suppression désactivée par défaut : `REGISTRY_STORAGE_DELETE_ENABLED=true`) ;
2. **Libérer l'espace** avec le *garbage collector*.

```bash
curl -s -X DELETE localhost:5000/v2/bonjour/manifests/<digest>     # Sans l'option :
# {"errors":[{"code":"UNSUPPORTED","message":"The operation is unsupported."}]}
```

**Le piège des index OCI.** Docker 29 pousse les images sous forme d'**index** (manifeste par plateforme + attestations), même pour une seule plateforme. Supprimer l'index ne supprime **pas** les manifestes qu'il référence : le *garbage collector* ne libère alors presque rien.

| Méthode (registry de 9,1 Mo, trois versions) | Espace après GC | Autres images |
|---|---|---|
| Supprimer l'index seul, puis `garbage-collect` | 9,1 Mo (rien de libéré) | Intactes |
| Supprimer l'index, puis `garbage-collect --delete-untagged` | 484 Ko | ⚠️ **Corrompues** : `short read: expected 1539 bytes but got 0: unexpected EOF` au `pull` |
| Supprimer l'index **et** ses manifestes enfants, puis `garbage-collect` | 6,4 Mo (une version libérée) | Intactes |

La bonne méthode :

```bash
A='Accept: application/vnd.oci.image.index.v1+json'
supprimer() {   # $1 = tag : supprime l'index et tous ses manifestes enfants
  local idx; idx=$(curl -sI -H "$A" localhost:5000/v2/bonjour/manifests/$1 | awk -F': ' 'tolower($1)=="docker-content-digest"{print $2}' | tr -d '\r')
  for m in $(curl -s -H "$A" localhost:5000/v2/bonjour/manifests/$idx | jq -r '.manifests[].digest') $idx; do
    curl -s -o /dev/null -w "DELETE $m : %{http_code}\n" -X DELETE localhost:5000/v2/bonjour/manifests/$m
  done
}
supprimer 1.5.0
docker exec registry registry garbage-collect /etc/docker/registry/config.yml
```

> ⚠️ **N'utilisez jamais `--delete-untagged` du registry `registry:2` avec des images multi-plateformes ou des attestations** : les manifestes enfants, qui n'ont pas de tag, sont supprimés alors que les index des autres tags les utilisent encore. Lancez la GC registry **arrêté** ou en lecture seule (un `push` concurrent peut être corrompu). Pour éviter l'index sur une image mono-plateforme : `docker build --provenance=false`.

> 📌 **Ce qui a changé avec `registry:3`** : la version maintenue du registry (partie 2, chapitre 3) traite correctement les index. Vérifié sur le laboratoire : après suppression de l'index d'une version, `garbage-collect --delete-untagged` supprime ses manifestes enfants et ses couches, et les autres versions restent utilisables. Avec `registry:3`, le fichier de configuration est `/etc/distribution/config.yml` et la suppression est activée par défaut. Les manipulations ci-dessus, faites avec `registry:2`, montrent pourquoi il faut **migrer** : `registry:2` (2.8.3, 2023) n'est plus maintenu.

### 2.7.3. Dépréciation des versions

Retirer une version d'une image utilisée par d'autres équipes se **prépare** :

| Étape | Mise en œuvre |
|---|---|
| **Annoncer** une date de fin de support | Documentation, notes de version, page du registry |
| **Marquer** l'image | Labels : `com.exemple.deprecated="true"`, `com.exemple.end-of-support="2027-03-31"`, `com.exemple.replaced-by="bonjour:2"` |
| **Avertir à l'exécution** | Le script d'entrée affiche un avertissement dans les logs : `AVERTISSEMENT : bonjour:1 n'est plus maintenue après le 31/03/2027, migrez vers bonjour:2` |
| **Détecter** les utilisateurs | Journaux de `pull` du registry, inventaire des conteneurs (`docker ps --filter ancestor=…`, Portainer) |
| **Arrêter** les mises à jour | Plus de reconstruction : les vulnérabilités s'accumulent (le cas de `nginx:1.27-alpine`) |
| **Supprimer** (ou archiver) | Après la date annoncée, selon la politique de rétention |

```dockerfile
LABEL com.exemple.deprecated="true" \
      com.exemple.end-of-support="2027-03-31" \
      com.exemple.replaced-by="registry.exemple.fr/bonjour:2"
```

```bash
docker image ls --filter "label=com.exemple.deprecated=true"       # Inventaire des images dépréciées
```

> 💡 Les images officielles de Docker Hub suivent le cycle de vie des projets amont : quand une branche n'est plus maintenue (nginx 1.27, Python 3.9…), ses tags **restent** téléchargeables mais ne sont **plus reconstruits**. C'est pourquoi un scan régulier des images **en production** est indispensable : une image qui ne change pas devient chaque jour moins sûre.

---

## Résumé

- Un **`ARG`** n'existe que pendant la construction, à partir de sa déclaration et dans **son** étape ; changer sa valeur invalide le cache de **tous** les `RUN` qui suivent. Sa valeur est visible dans `docker history` : jamais de secret dans `ARG` ou `ENV`. **`ENV`** persiste dans l'image et se surcharge au lancement.
- Un **script d'entrée** gère les options, génère la configuration, offre des points d'extension, abandonne les privilèges et finit par **`exec "$@"`**, sans quoi l'application ne reçoit pas les signaux (et `--init` n'y suffit pas).
- **`HEALTHCHECK`** : `start-period` et `start-interval` pour les démarrages lents ; `.State.Health.Log` pour comprendre ; une commande présente dans l'image. **`ONBUILD`** diffère des instructions vers l'image fille (implicite, à documenter) ; les **labels** sont hérités ; **`STOPSIGNAL`** adapte l'arrêt.
- Le **multi-stage** sépare construction et exécution : 490 Mo → 15 Mo pour l'application Go. `--target` construit une étape (tests, développement) ; BuildKit ignore les étapes inutiles.
- Bases minimales : `scratch` (rien), `distroless` (certificats, utilisateur, pas de shell), `alpine` (musl, BusyBox), `-slim` (glibc). **dive** mesure le gaspillage, en mode CI avec un code de retour.
- **BuildKit** : cache par instruction (`--pull`, `--no-cache`), **cache mounts** pour les dépendances, **secrets** et **ssh** sans trace dans l'image, cache **exporté** (local, registry) pour la CI, builds **multi-plateformes** par compilation croisée ou émulation QEMU. Avec Docker 29, le builder par défaut sait tout cela.
- **Tags** : versions SemVer figées (`1.4.2`) plus tags mobiles (`1.4`, `1`, `latest`) ; `latest` ne garantit rien ; le **digest** est la seule référence immuable (et `tag@digest` utilise le digest).
- **Scanner** (Trivy, Scout) : trier par correctifs disponibles, gravité réelle et exposition ; la plupart des vulnérabilités viennent de l'**image de base** ; corriger en changeant de base, en multi-stage, en reconstruisant.
- **Cycle de vie** : détecter les nouvelles bases (digest, provenance, Renovate), reconstruire avec `--pull --no-cache`, nettoyer avec des filtres, supprimer les index **et** leurs manifestes avant la GC d'un `registry:2` (jamais `--delete-untagged`, corrigé dans `registry:3`), déprécier en l'annonçant et en marquant les images.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Attestation** | Document signé ou non, attaché à une image dans un index (provenance de la construction, SBOM) |
| **Build check** | Vérification automatique d'un Dockerfile par BuildKit (`docker build --check`) |
| **Builder** | Instance de BuildKit utilisée par buildx (`docker`, `docker-container`, `kubernetes`, `remote`) |
| **Cache mount** | Répertoire persistant monté pendant un `RUN` (`--mount=type=cache`), qui n'entre pas dans l'image |
| **Compilation croisée** (*cross-compilation*) | Production, sur une architecture, d'un binaire destiné à une autre |
| **CVE** (*Common Vulnerabilities and Exposures*) | Identifiant public d'une vulnérabilité (`CVE-2026-31789`) |
| **Digest** | Empreinte SHA-256 d'un manifeste ou d'un index : référence immuable d'une image |
| **Distroless** | Images de base sans shell ni gestionnaire de paquets, ne contenant que le nécessaire à l'exécution |
| **Étape** (*stage*) | Partie d'un Dockerfile qui commence par `FROM` ; seule la dernière (ou la cible) produit l'image |
| **Garbage collection** | Suppression, dans un registry, des blobs qui ne sont plus référencés |
| **Index** (*image index*, *manifest list*) | Manifeste qui pointe vers les images de plusieurs plateformes (et les attestations) |
| **`ONBUILD`** | Instruction différée, exécutée lors de la construction d'une image dérivée |
| **Provenance** | Description de la manière dont une image a été construite (sources, bases, paramètres) |
| **QEMU / binfmt_misc** | Émulateur de processeur et mécanisme du noyau qui l'associe aux binaires d'une autre architecture |
| **Script d'entrée** (*entrypoint script*) | Script lancé par `ENTRYPOINT`, qui prépare l'environnement puis `exec` l'application |
| **SemVer** | Versionnement sémantique `MAJEUR.MINEUR.CORRECTIF` |
| **Secret de build** | Donnée sensible montée pendant un `RUN` (`--mount=type=secret`), absente de l'image |

---

## Travaux pratiques

> Prérequis : VM `manager1` du laboratoire (`vagrant ssh manager1`) ; fichiers dans `~/demos/avance/02/`. Les images (`golang:1.26-alpine`, distroless, `aquasec/trivy:0.76.0`, `wagoodman/dive:v0.13.1`, `tonistiigi/binfmt`…) sont pré-téléchargées. Le TP 9 nécessite un accès Internet (base de vulnérabilités).
>
> Solutions : [Exercices/02_GestionAvanceeDesImages.md](Exercices/02_GestionAvanceeDesImages.md)

### TP 1 — `ARG` et `ENV`

Dans `~/demos/avance/02/arg/` :

1. Construisez `demo-arg:1` avec `--build-arg APP_VERSION=1.4.2 --build-arg TOKEN=s3cr3t`. Quel avertissement BuildKit affiche-t-il ?
2. Lancez le conteneur. Pourquoi la première ligne indique-t-elle « plateforme inconnue », et pourquoi `ALPINE_VERSION` est-elle « absente » ?
3. Retrouvez la valeur de `TOKEN` sans lancer de conteneur.
4. Avec `Dockerfile.cache`, construisez avec `APP_VERSION=1` puis `APP_VERSION=2`. Quelles étapes sont reconstruites ? Que concluez-vous sur l'emplacement des `ARG` ?
5. Avec `Dockerfile.stages`, construisez `--target a` puis `--target b`. Expliquez les valeurs de `V`.

### TP 2 — Un script d'entrée

Dans `~/demos/avance/02/entrypoint/` :

1. Construisez `demo-ep:1`. Lancez-le avec `-e APP_PORT=9000` et l'argument `--verbeux`. Qui est le PID 1, sous quel utilisateur ?
2. Lancez `docker run --rm demo-ep:1 sh -c 'id -un'`. Pourquoi le résultat diffère-t-il ?
3. Personnalisez le démarrage avec `hook.sh`, sans reconstruire l'image.
4. Mesurez la durée de `docker stop` et le code de sortie : avec le script normal, avec `sans-exec.sh` (monté à la place du script), puis avec `sans-exec.sh` et `--init`, enfin avec `--init -e TINI_KILL_PROCESS_GROUP=1`. L'application a-t-elle pu s'arrêter proprement ?

### TP 3 — `HEALTHCHECK`

Dans `~/demos/avance/02/healthcheck/` :

1. Construisez `demo-hc:1` et lisez sa configuration de santé avec `docker image inspect`.
2. Lancez-le et relevez l'état toutes les 3 secondes. Expliquez le rôle de `--start-period` et `--start-interval`.
3. Lancez un second conteneur qui démarre nginx immédiatement, attendez qu'il soit `healthy`, puis rendez la page d'accueil illisible (`chmod 000`). Après combien de temps devient-il `unhealthy` ? Où lit-on la cause ? Quels événements Docker sont émis ?
4. Ajoutez un test de santé à `nginx:1.27-alpine` au lancement, et désactivez celui de `demo-hc:1`.

### TP 4 — `ONBUILD`, `LABEL`, `STOPSIGNAL`

1. Dans `onbuild/`, construisez `base-python:1` puis l'application (`app/`, Dockerfile d'une ligne). Quelles instructions s'exécutent ? Une image construite `FROM mon-app:1` les rejoue-t-elle ?
2. Quels labels porte `mon-app:1` ? Surchargez-en un et ajoutez `org.opencontainers.image.version` à la construction.
3. Dans `stopsignal/`, comparez `docker stop` sur `demo-sig:1` lancé normalement, puis avec `--stop-signal SIGTERM`.

### TP 5 — Multi-stage

Dans `~/demos/avance/02/go/` :

1. Construisez `bonjour:mono` (`Dockerfile.mono`) et `bonjour:1.0.0` (`Dockerfile`, avec `VERSION=1.0.0`). Comparez les tailles.
2. Lancez `bonjour:1.0.0` : répond-il ? Est-il `healthy` ? Peut-on y ouvrir un shell ?
3. Lancez les tests avec `--target`. Vérifiez qu'un build normal ne les exécute pas.
4. Avec `Dockerfile.base` et l'argument `BASE`, construisez l'application sur `scratch`, distroless, `alpine:3.22` et `debian:bookworm-slim`. Comparez les tailles et ce que chaque image permet (shell, utilisateur).

### TP 6 — Analyser une image

1. Lisez `docker history` de `bonjour:1.0.0`. Quelle couche vient de votre Dockerfile ?
2. Construisez `gaspi:1` (`~/demos/avance/02/gaspi/`) et analysez-la avec dive en mode CI. Quel fichier gaspille le plus ? Quel est le code de retour ?
3. Corrigez le Dockerfile pour que dive réussisse.

### TP 7 — BuildKit

1. Dans `cache/`, construisez `Dockerfile.sans` et `Dockerfile.avec`, ajoutez `requests==2.32.4` à `requirements.txt` et reconstruisez. Comparez les téléchargements et la présence de `/root/.cache/pip` dans les images.
2. Dans `secret/`, construisez avec le secret `depot_token` lu dans `jeton.txt`, puis depuis une variable d'environnement. Vérifiez que le jeton n'est ni dans l'image ni dans l'historique. Que se passe-t-il sans `--secret` ?
3. Dans `go/`, exportez le cache dans un répertoire, videz le cache de BuildKit, et reconstruisez à partir du cache exporté.
4. Lancez un registry local, construisez et poussez `Dockerfile.multi` pour `linux/amd64` et `linux/arm64`. Inspectez l'index. Exécutez la variante arm64 (avec puis sans émulation).
5. Créez un builder `docker-container`, construisez avec et sans `--load`, puis supprimez-le.

### TP 8 — Tags et digests

Avec le registry local du TP 7 :

1. Publiez la version `1.4.2` avec les tags `1.4.2`, `1.4`, `1` et `latest`, puis la version `1.5.0` en déplaçant les tags mobiles. Listez les tags du dépôt.
2. Simulez un serveur qui a une ancienne image `latest` : quelle version démarre ? Avec `--pull always` ?
3. Trouvez le digest de `1.4.2` de trois façons. Lancez l'application par son digest, puis avec `:1.5.0@<digest de 1.4.2>`. Quelle version répond ?

### TP 9 — Scanner et corriger

1. Scannez `python:3.13-slim` (gravités `HIGH,CRITICAL`). D'où viennent les vulnérabilités ?
2. Comparez le nombre de vulnérabilités de `python:3.13`, `python:3.13-slim`, `python:3.13-alpine`, `alpine:3.22`, distroless et `bonjour:1.0.0`.
3. Combien de vulnérabilités de `python:3.13-slim` ont un correctif ?
4. Analysez les vulnérabilités critiques de `nginx:1.27-alpine`. Quand l'image a-t-elle été construite ? Corrigez-la sans changer de version de nginx, puis expliquez pourquoi ce n'est pas la solution durable.
5. Écrivez la commande qui ferait échouer un pipeline en présence de vulnérabilités critiques corrigeables.

### TP 10 — Cycle de vie

1. Vérifiez si `nginx:1.28-alpine` et `python:3.13-slim` ont une version plus récente sur Docker Hub que celle présente sur la VM.
2. Retrouvez, à partir du registry, les images de base de `localhost:5000/bonjour:<version>`.
3. Recréez le registry avec la suppression activée et un volume, publiez trois versions. Supprimez une version en ne supprimant que l'index, lancez la GC : combien d'espace est libéré ? Recommencez en supprimant l'index et ses manifestes enfants.
4. Proposez une commande `docker image prune` qui supprime les images inutilisées de plus de 7 jours, sauf celles qui portent le label `conserver=oui`.
5. Dérivez de `demo-ep:1` (TP 2) une image `demo-ep:1-deprecie` qui porte les labels de dépréciation et affiche un avertissement au démarrage, quelle que soit la commande. Listez les images dépréciées. Pourquoi l'exercice serait-il plus difficile avec `bonjour` ?

---

➡️ **Chapitre suivant** : [3. Registry privé](03_RegistryPrive.md)
