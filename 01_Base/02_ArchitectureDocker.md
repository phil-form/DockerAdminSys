# Chapitre 2 — L'architecture Docker

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - décrire l'architecture client-serveur de Docker ;
> - expliquer le rôle de chaque composant : client `docker`, daemon `dockerd`, `containerd`, shim et `runc` ;
> - suivre le cheminement d'une commande `docker run`, du terminal jusqu'au processus ;
> - comprendre le rôle d'un registry et décomposer le nom complet d'une image ;
> - distinguer les quatre objets Docker fondamentaux : images, conteneurs, volumes et réseaux ;
> - argumenter sur les avantages de Docker : portabilité, reproductibilité, légèreté, écosystème.

---

## Sommaire

- [2.1. Composants](#21-composants)
  - [2.1.1. Docker Engine et daemon (`dockerd`)](#211-docker-engine-et-daemon-dockerd)
  - [2.1.2. Client Docker (CLI)](#212-client-docker-cli)
  - [2.1.3. containerd et runc](#213-containerd-et-runc)
  - [2.1.4. Registry (Docker Hub, registries tiers)](#214-registry-docker-hub-registries-tiers)
  - [Synthèse : le cheminement d'un `docker run`](#synthèse--le-cheminement-dun-docker-run)
- [2.2. Objets Docker](#22-objets-docker)
  - [2.2.1. Images](#221-images)
  - [2.2.2. Conteneurs](#222-conteneurs)
  - [2.2.3. Volumes](#223-volumes)
  - [2.2.4. Réseaux](#224-réseaux)
- [2.3. Avantages de Docker](#23-avantages-de-docker)
  - [2.3.1. Portabilité](#231-portabilité)
  - [2.3.2. Reproductibilité des environnements](#232-reproductibilité-des-environnements)
  - [2.3.3. Légèreté et rapidité](#233-légèreté-et-rapidité)
  - [2.3.4. Écosystème](#234-écosystème)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 2.1. Composants

Docker n'est pas un programme unique, mais un **ensemble de composants** qui coopèrent. Il repose sur une **architecture client-serveur** :

- le **client** (`docker`) reçoit les commandes de l'utilisateur ;
- le **serveur** (le daemon `dockerd`) exécute ces commandes : il gère les images, les conteneurs, les volumes et les réseaux ;
- le **registry** stocke et distribue les images.

```
   ┌──────────────────┐            ┌─────────────────────────────────────────┐            ┌──────────────────┐
   │      CLIENT      │            │              HÔTE DOCKER                │            │     REGISTRY     │
   │                  │            │                                         │            │                  │
   │  docker build    │  API REST  │  ┌───────────────────────────────────┐  │   pull     │  Docker Hub      │
   │  docker pull     │───────────▶│  │        Daemon (dockerd)           │◀─┼───────────▶│  GHCR, Quay      │
   │  docker run      │            │  └─────────────────┬─────────────────┘  │   push     │  Registry privé  │
   │  docker ps       │            │                    │                    │            │                  │
   │  ...             │            │  ┌─────────────────▼─────────────────┐  │            │  ┌────────────┐  │
   │                  │            │  │            containerd             │  │            │  │   nginx    │  │
   └──────────────────┘            │  └─────────────────┬─────────────────┘  │            │  ├────────────┤  │
                                   │                    │                    │            │  │  postgres  │  │
                                   │  ┌──────────┐ ┌────▼─────┐ ┌──────────┐ │            │  ├────────────┤  │
                                   │  │Conteneur │ │Conteneur │ │Conteneur │ │            │  │   alpine   │  │
                                   │  └──────────┘ └──────────┘ └──────────┘ │            │  └────────────┘  │
                                   │                                         │            │                  │
                                   │  Images · Volumes · Réseaux             │            │                  │
                                   └─────────────────────────────────────────┘            └──────────────────┘
```

> 💡 Le client et le daemon peuvent tourner **sur la même machine** (cas le plus courant) ou sur **des machines différentes** : un client sur votre poste peut piloter le daemon d'un serveur distant.

---

### 2.1.1. Docker Engine et daemon (`dockerd`)

#### Docker Engine

**Docker Engine** désigne l'ensemble « serveur » de Docker, open source, installé sur une machine Linux. Il comprend :

| Élément | Rôle |
|---|---|
| **`dockerd`** | Le daemon Docker : il expose l'API et orchestre tout le reste. |
| **API REST** (*Docker Engine API*) | L'interface par laquelle les clients pilotent le daemon. |
| **`containerd`** | Le gestionnaire de cycle de vie des conteneurs (voir [2.1.3](#213-containerd-et-runc)). |
| **`runc`** | Le runtime bas niveau qui crée réellement les conteneurs. |
| **Client `docker`** | L'outil en ligne de commande, livré avec l'Engine. |
| **Plugins** | Extensions du client (`docker buildx`, `docker compose`…) et du daemon (stockage, réseau, logs). |

> 💡 **Docker Engine, Moby et Docker Desktop**
> - **Moby** est le projet open source sur lequel repose Docker Engine (depuis 2017).
> - **Docker Engine** est la distribution open source du moteur, pour Linux. C'est ce qu'on installe sur un serveur.
> - **Docker Desktop** est une application (Windows, macOS, Linux) qui embarque Docker Engine **dans une machine virtuelle Linux**, avec une interface graphique, Compose, un cluster Kubernetes optionnel et des extensions. Son utilisation est soumise à une **licence payante** pour les grandes entreprises. Il est présenté au chapitre 3.

#### Le daemon `dockerd`

Un **daemon** est un programme qui s'exécute en arrière-plan, en permanence, sans interaction directe avec l'utilisateur. `dockerd` est démarré au boot par systemd et s'exécute en tant que **root**.

Ses responsabilités :

| Responsabilité | Description |
|---|---|
| **Exposer l'API** | Écoute les requêtes des clients (socket Unix, TCP ou SSH). |
| **Gérer les images** | Téléchargement (*pull*), envoi (*push*), stockage des couches, suppression. |
| **Construire les images** | Exécution des Dockerfiles via **BuildKit** (`docker build`). |
| **Gérer les conteneurs** | Création, configuration, démarrage, arrêt (en déléguant l'exécution à containerd). |
| **Gérer les réseaux** | Création des réseaux, des interfaces virtuelles, des règles de pare-feu (NAT, publication de ports), DNS interne. |
| **Gérer les volumes** | Création et montage des volumes. |
| **Collecter les logs** | Récupération des sorties `stdout`/`stderr` des conteneurs via les *log drivers*. |
| **Orchestration** | Mode Swarm (voir chapitre 10). |

**Fichiers et emplacements importants :**

| Emplacement | Contenu |
|---|---|
| `/usr/bin/dockerd` | Binaire du daemon |
| `/etc/docker/daemon.json` | Fichier de configuration du daemon (voir chapitre 3) |
| `/var/run/docker.sock` | Socket Unix sur lequel écoute l'API |
| `/var/lib/docker/` | Données de Docker : images, conteneurs, volumes, réseaux, cache de build |
| `docker.service`, `docker.socket` | Unités systemd du daemon |

**Contenu de `/var/lib/docker/` :**

```
/var/lib/docker/
├── buildkit/      # Cache de construction BuildKit
├── containers/    # Configuration et logs de chaque conteneur
├── image/         # Métadonnées des images
├── network/       # Base de données des réseaux
├── overlay2/      # Couches des images et des conteneurs (ancien stockage "overlay2" uniquement)
├── plugins/       # Plugins du daemon
├── swarm/         # État du cluster Swarm
└── volumes/       # Données des volumes nommés
```

> ⚠️ **Ne jamais modifier manuellement le contenu de `/var/lib/docker/`.** Toutes les opérations passent par la commande `docker`. Ce répertoire doit être sur un disque avec suffisamment d'espace : c'est souvent lui qui sature un serveur.

#### Deux modes de stockage des images

> 📌 **Ce qui a changé avec Docker 29** : jusqu'à Docker 28, `dockerd` stockait **lui-même** les images, avec le driver `overlay2`, dans `/var/lib/docker/overlay2/`. Depuis Docker Engine 29, les **nouvelles** installations confient le stockage des images à **containerd** (*containerd image store*). Une installation **mise à jour** depuis une version antérieure conserve le stockage classique : les deux modes coexistent donc sur le terrain.

| | Stockage « classique » (`overlay2`) — jusqu'à Docker 28 | ***containerd image store*** — depuis Docker 29 |
|---|---|---|
| Qui stocke les images ? | `dockerd` lui-même | **containerd** |
| Emplacement des couches | `/var/lib/docker/overlay2/` | `/var/lib/containerd/` (*snapshotter* `overlayfs`) |
| `docker info` affiche | `Storage Driver: overlay2` | `Storage Driver: overlayfs` et `driver-type: io.containerd.snapshotter.v1` |
| Images multi-architectures, attestations | Non | Oui |
| Cas d'usage | Mode par défaut **jusqu'à Docker 28** ; conservé par les installations **mises à jour** vers Docker 29 | **Par défaut** sur les **nouvelles** installations depuis Docker Engine 29 ; activable en option dès Docker 24 (`features.containerd-snapshotter`) |

Le fonctionnement reste le même pour l'utilisateur, mais certains affichages diffèrent (`docker images`, `docker inspect`) : ces différences sont signalées dans les chapitres concernés.

```bash
docker info --format '{{.Driver}}'      # overlay2 ou overlayfs
```

**Observer le daemon :**

```bash
# État du service
systemctl status docker

# Logs du daemon
journalctl -u docker --since "1 hour ago"

# Le processus dockerd
ps -ef | grep [d]ockerd
```

---

### 2.1.2. Client Docker (CLI)

#### Rôle

Le **client** `docker` est l'outil en ligne de commande utilisé au quotidien. Il ne fait **presque rien par lui-même** : il traduit chaque commande en **requêtes HTTP** vers l'API du daemon, puis affiche la réponse.

| Commande | Requête envoyée à l'API |
|---|---|
| `docker ps` | `GET /containers/json` |
| `docker images` | `GET /images/json` |
| `docker pull nginx` | `POST /images/create?fromImage=nginx&tag=latest` |
| `docker run ...` | `POST /containers/create` puis `POST /containers/{id}/start` |
| `docker stop web` | `POST /containers/web/stop` |
| `docker rm web` | `DELETE /containers/web` |

> 📌 **À retenir** : le client et le daemon sont **deux programmes distincts**. `docker version` affiche deux sections, `Client` et `Server`, avec chacune sa version. Si le daemon est arrêté, le client affiche : `Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?`

#### Syntaxe des commandes

Depuis Docker 1.13, les commandes sont organisées par **type d'objet** : `docker <objet> <action>`.

| Syntaxe par objet | Ancienne syntaxe (toujours valide) |
|---|---|
| `docker container ls` | `docker ps` |
| `docker container run` | `docker run` |
| `docker container rm` | `docker rm` |
| `docker image ls` | `docker images` |
| `docker image pull` | `docker pull` |
| `docker image rm` | `docker rmi` |
| `docker volume ls` | — |
| `docker network ls` | — |
| `docker system df` | — |

```bash
docker --help                 # Liste des commandes
docker container --help       # Actions possibles sur les conteneurs
docker run --help             # Options d'une commande
```

#### Modes de communication avec le daemon

| Mode | Adresse | Usage |
|---|---|---|
| **Socket Unix** (par défaut) | `unix:///var/run/docker.sock` | Client et daemon sur la même machine. |
| **SSH** | `ssh://utilisateur@serveur` | Piloter un daemon distant de manière sécurisée, sans configuration particulière du daemon. |
| **TCP + TLS** | `tcp://serveur:2376` | Daemon distant, avec authentification par certificats. |
| **TCP sans TLS** | `tcp://serveur:2375` | ⚠️ **À proscrire** : n'importe qui sur le réseau obtient un accès root à la machine. |

On choisit le daemon cible de trois façons :

```bash
# 1. Option -H pour une seule commande
docker -H ssh://admin@serveur01 ps

# 2. Variable d'environnement pour la session
export DOCKER_HOST=ssh://admin@serveur01
docker ps
unset DOCKER_HOST

# 3. Contextes Docker (méthode recommandée)
docker context create serveur01 --docker "host=ssh://admin@serveur01"
docker context ls
docker context use serveur01
docker ps                       # S'exécute sur serveur01
docker context use default      # Retour au daemon local
```

#### Le socket Docker et les droits d'accès

```bash
ls -l /var/run/docker.sock
# srw-rw---- 1 root docker 0 oct. 19 09:00 /var/run/docker.sock
```

- Le socket appartient à `root` et au groupe **`docker`**.
- Seuls root et les membres du groupe `docker` peuvent l'utiliser. Sinon : `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock` (Docker 29 ; jusqu'à Docker 28 : `… to the Docker daemon socket …`). 

> ⚠️ **Appartenir au groupe `docker` équivaut à être root sur la machine.** Un membre de ce groupe peut lancer un conteneur qui monte la racine de l'hôte (`docker run -v /:/hote ...`) et y modifier n'importe quel fichier. Pour la même raison, **monter `/var/run/docker.sock` dans un conteneur** lui donne le contrôle total de l'hôte. Voir chapitre 3 et la partie Sécurité de la formation avancée (Docker rootless).

#### Interroger l'API sans le client

Le client n'étant qu'un client HTTP, on peut interroger l'API directement avec `curl` :

```bash
# Version du daemon
curl -s --unix-socket /var/run/docker.sock http://localhost/version

# Liste des conteneurs en cours d'exécution (équivalent de docker ps)
curl -s --unix-socket /var/run/docker.sock http://localhost/containers/json

# Avec jq pour un affichage lisible
curl -s --unix-socket /var/run/docker.sock http://localhost/containers/json | jq '.[].Names'
```

C'est cette même API qu'utilisent Docker Compose, Portainer, les outils de CI/CD, les IDE et les SDK (Go, Python…).

#### Les plugins du client

Certaines commandes sont fournies par des **plugins** du client, installés séparément :

| Plugin | Commande | Rôle |
|---|---|---|
| **Buildx** | `docker buildx` | Construction avancée avec BuildKit (multi-plateformes, cache…). |
| **Compose** | `docker compose` | Applications multi-conteneurs (voir chapitre 8). |

```bash
docker info --format '{{range .ClientInfo.Plugins}}{{.Name}} {{.Version}}{{"\n"}}{{end}}'
ls /usr/libexec/docker/cli-plugins/
```

---

### 2.1.3. containerd et runc

#### Pourquoi plusieurs composants ?

À ses débuts (2013), Docker était un **programme monolithique** : le daemon faisait tout, y compris créer les conteneurs. Cette conception posait des problèmes : redémarrer ou mettre à jour le daemon arrêtait tous les conteneurs, et le code était difficile à réutiliser par d'autres outils.

Docker a donc été **découpé en composants** standardisés et réutilisables :

| Année | Évolution |
|---|---|
| **2015** | Docker extrait son code de création de conteneurs (*libcontainer*) et en fait **`runc`**, donné à l'**OCI** (*Open Container Initiative*) comme implémentation de référence. |
| **2016** | Docker 1.11 introduit **`containerd`** entre le daemon et `runc`. |
| **2017** | containerd est donné à la **CNCF** (*Cloud Native Computing Foundation*), qui gère aussi Kubernetes. |

#### La chaîne d'exécution

```
   docker (client)
        │  API REST (HTTP sur /var/run/docker.sock)
        ▼
   dockerd ─────────────────────────────── images, réseaux, volumes, build, API, logs
        │  gRPC (/run/containerd/containerd.sock)
        ▼
   containerd ──────────────────────────── cycle de vie des conteneurs
        │
        ▼
   containerd-shim-runc-v2 ─────────────── un shim par conteneur, reste actif
        │
        ▼
   runc ────────────────────────────────── crée le conteneur, puis se termine
        │  (namespaces, cgroups, montages, capabilities, seccomp)
        ▼
   Processus du conteneur (PID 1 dans le conteneur)
```

#### containerd

**containerd** est un **runtime de haut niveau** (*high-level runtime*). Il s'exécute en tant que daemon (`containerd`) et gère le **cycle de vie des conteneurs** sur la machine :

- création, démarrage, arrêt, suppression des conteneurs ;
- téléchargement et stockage des images (avec le *containerd image store*) ;
- préparation du système de fichiers des conteneurs (*snapshotters*) ;
- supervision des conteneurs via les shims.

containerd est indépendant de Docker : c'est aussi le runtime utilisé par **Kubernetes** dans la plupart des distributions, et par d'autres outils (`nerdctl`, `ctr`).

```bash
systemctl status containerd

# Lister les conteneurs Docker du point de vue de containerd
# (Docker range ses conteneurs dans le namespace containerd "moby")
sudo ctr --namespace moby containers list
sudo ctr --namespace moby tasks list
```

> 💡 Les **namespaces de containerd** (ici `moby`) sont un mécanisme de rangement propre à containerd. Ils n'ont **rien à voir** avec les namespaces du noyau Linux vus au chapitre 1.

#### Le shim (`containerd-shim-runc-v2`)

Pour chaque conteneur, containerd lance un petit processus intermédiaire : le **shim**. Il reste actif pendant toute la vie du conteneur et devient son **processus parent**.

Son rôle :

| Rôle | Description |
|---|---|
| **Découpler le conteneur du daemon** | Le conteneur ne dépend pas directement de `dockerd` ni de `containerd`. Ces daemons peuvent être redémarrés ou mis à jour sans tuer les conteneurs (avec l'option `live-restore`, voir chapitre 3). |
| **Garder les flux d'entrée/sortie ouverts** | `stdin`, `stdout`, `stderr` du conteneur restent disponibles (pour `docker logs`, `docker attach`). |
| **Remonter le code de sortie** | Quand le processus du conteneur se termine, le shim récupère son code de sortie et le transmet à containerd. |

```bash
# Arborescence des processus : dockerd, containerd, shims et conteneurs
ps -ef --forest | grep -E -A1 "[c]ontainerd-shim"
```

#### runc

**runc** est un **runtime de bas niveau** (*low-level runtime*) : c'est lui qui **crée réellement le conteneur**, en appelant le noyau Linux. Il met en œuvre les mécanismes vus au chapitre 1 :

1. création des **namespaces** (pid, net, mnt, uts, ipc, cgroup) ;
2. création et configuration du **cgroup** (limites CPU, mémoire, PIDs…) ;
3. montage du **système de fichiers** du conteneur et changement de racine (`pivot_root`) ;
4. application des **capabilities**, du profil **seccomp** et du profil **AppArmor/SELinux** ;
5. exécution du **processus** de l'application ;
6. **fin de runc** : une fois le conteneur lancé, runc se termine. Le shim prend le relais.

runc lit un **bundle OCI** : un répertoire contenant le système de fichiers du conteneur (`rootfs`) et un fichier `config.json` qui décrit tout le reste (commande, variables, namespaces, limites…).

```bash
runc --version

# Conteneurs gérés par runc pour le compte de Docker
sudo runc --root /run/docker/runtime-runc/moby list
```

> 💡 **runc est remplaçable** : tout runtime conforme à la spécification OCI peut le remplacer.
>
> | Runtime | Particularité |
> |---|---|
> | **runc** | Runtime de référence, par défaut dans Docker. |
> | **crun** | Écrit en C, plus rapide et plus léger. Par défaut dans Podman. |
> | **gVisor** (`runsc`) | Intercepte les appels système avec un noyau applicatif en espace utilisateur : isolation renforcée. |
> | **Kata Containers** | Exécute chaque conteneur dans une micro-VM : isolation de niveau VM. |
> | **nvidia-container-runtime** | Donne aux conteneurs l'accès aux GPU NVIDIA. |

#### Les standards OCI

L'**Open Container Initiative** (2015) définit trois spécifications ouvertes qui garantissent l'interopérabilité entre outils :

| Spécification | Définit | Conséquence |
|---|---|---|
| **Image Spec** | Le format des images (couches, manifeste, configuration) | Une image construite avec Docker fonctionne avec Podman, containerd, Kubernetes… |
| **Runtime Spec** | La façon d'exécuter un conteneur à partir d'un bundle | runc, crun, gVisor, Kata sont interchangeables. |
| **Distribution Spec** | L'API des registries (push/pull) | Docker Hub, GHCR, Quay, Harbor… parlent le même protocole. |

> 📌 **À retenir** : grâce à l'OCI, **Docker n'est plus le seul outil** pour construire et exécuter des conteneurs (Podman, containerd/nerdctl, CRI-O, Buildah…), et les images restent compatibles entre eux. Kubernetes, par exemple, n'utilise plus Docker comme runtime depuis la version 1.24 (2022), mais exécute sans problème les images construites avec Docker.

---

### 2.1.4. Registry (Docker Hub, registries tiers)

#### Définition

Un **registry** est un **serveur qui stocke et distribue des images** de conteneurs. C'est l'équivalent, pour les images, de ce que GitHub est pour le code ou de ce que les dépôts APT sont pour les paquets Debian.

| Terme | Définition | Exemple |
|---|---|---|
| **Registry** | Le serveur | `docker.io`, `ghcr.io` |
| **Dépôt** (*repository*) | Un ensemble de versions d'une même image | `library/nginx` |
| **Tag** | Une étiquette désignant une version dans un dépôt | `1.27`, `alpine`, `latest` |
| **Digest** | L'empreinte cryptographique (SHA-256) du contenu de l'image, immuable | `sha256:6a1f…` |

Opérations principales :

```bash
docker pull nginx:1.27         # Télécharger une image depuis un registry
docker push monuser/monapp:1.0 # Envoyer une image vers un registry
docker login                   # S'authentifier auprès d'un registry (Docker Hub par défaut)
docker logout
docker search nginx            # Rechercher une image sur Docker Hub
```

#### Le nom complet d'une image

Le nom d'une image se décompose ainsi :

```
   [registry[:port]/][namespace/]dépôt[:tag | @digest]

   docker.io  /  library  /  nginx  :  1.27
   └───┬───┘     └──┬──┘     └─┬─┘     └┬─┘
    registry    namespace    dépôt     tag
```

Quand une partie est omise, Docker applique des **valeurs par défaut** :

| Partie omise | Valeur par défaut |
|---|---|
| Registry | `docker.io` (Docker Hub) |
| Namespace (sur Docker Hub) | `library` (les images officielles) |
| Tag | `latest` |

| Ce que vous tapez | Nom complet |
|---|---|
| `nginx` | `docker.io/library/nginx:latest` |
| `nginx:1.27-alpine` | `docker.io/library/nginx:1.27-alpine` |
| `bitnami/redis:7.4` | `docker.io/bitnami/redis:7.4` |
| `ghcr.io/owner/app:2.1` | `ghcr.io/owner/app:2.1` |
| `registry.local:5000/equipe/api:dev` | `registry.local:5000/equipe/api:dev` |
| `alpine@sha256:…` | Image désignée par son contenu exact, quel que soit le tag |

> ⚠️ **`latest` ne signifie pas « la plus récente »**. C'est simplement le tag utilisé quand aucun n'est précisé. Une image `latest` peut être ancienne, ou changer de contenu du jour au lendemain. En production, on utilise toujours un **tag de version explicite**, voire un **digest** (voir chapitre 6 et la gestion des tags dans la formation avancée).

#### Docker Hub

**Docker Hub** (`hub.docker.com`) est le registry public par défaut de Docker. On y trouve :

| Catégorie | Description | Exemple |
|---|---|---|
| **Images officielles** (*Docker Official Images*) | Images de base et logiciels populaires, maintenus et revus avec Docker. Pas de namespace dans le nom. | `nginx`, `postgres`, `python`, `alpine` |
| **Éditeurs vérifiés** (*Verified Publisher*) | Images publiées par des entreprises vérifiées. | `bitnami/…`, `grafana/…` |
| **Projets open source sponsorisés** | Images de projets open source reconnus. | — |
| **Images communautaires** | Publiées par n'importe quel utilisateur. **À utiliser avec prudence.** | `utilisateur/image` |

> ⚠️ Docker Hub applique des **limites de téléchargement** (*rate limits*), plus strictes pour les utilisateurs anonymes que pour les utilisateurs authentifiés. Sur un serveur ou dans une CI qui télécharge beaucoup d'images, il faut s'authentifier (`docker login`), utiliser un miroir ou un registry privé. En cas de dépassement : `toomanyrequests: You have reached your pull rate limit`.

#### Registries tiers et privés

| Registry | Type | Adresse |
|---|---|---|
| **GitHub Container Registry** (GHCR) | Public / privé, intégré à GitHub | `ghcr.io` |
| **GitLab Container Registry** | Intégré à GitLab | `registry.gitlab.com` |
| **Quay.io** | Public / privé (Red Hat) | `quay.io` |
| **Amazon ECR** / **ECR Public** | Cloud AWS | `<compte>.dkr.ecr.<région>.amazonaws.com`, `public.ecr.aws` |
| **Azure Container Registry** | Cloud Azure | `<nom>.azurecr.io` |
| **Google Artifact Registry** | Cloud Google | `<région>-docker.pkg.dev` |
| **Harbor** | Auto-hébergé, open source (CNCF) | Votre domaine |
| **Docker Registry** (`registry`) | Auto-hébergé, minimaliste | Votre domaine |

Raisons d'utiliser un **registry privé** :

- stocker des **images internes** qui ne doivent pas être publiques ;
- maîtriser la **disponibilité** et ne pas dépendre d'un service externe ;
- **réduire la bande passante** et les temps de téléchargement (registry proche des serveurs) ;
- contourner les **limites de téléchargement** de Docker Hub (miroir/cache) ;
- appliquer des **politiques de sécurité** : scan de vulnérabilités, signature, contrôle d'accès.

La mise en place d'un registry privé est traitée dans la formation avancée.

---

### Synthèse : le cheminement d'un `docker run`

Que se passe-t-il exactement lorsqu'on tape la commande suivante ?

```bash
docker run -d --name web -p 8080:80 nginx:1.27
```

```
  Utilisateur          Client          dockerd             Registry          containerd / shim / runc
      │                   │                │                    │                       │
      │ docker run ...    │                │                    │                       │
      │──────────────────▶│                │                    │                       │
      │                   │ POST /containers/create             │                       │
      │                   │───────────────▶│                    │                       │
      │                   │                │ Image présente ?   │                       │
      │                   │                │ Non → pull         │                       │
      │                   │                │───────────────────▶│                       │
      │                   │                │◀───────────────────│ manifeste + couches   │
      │                   │                │                    │                       │
      │                   │                │ Couche en écriture, réseau, ports, volumes │
      │                   │◀───────────────│ ID du conteneur    │                       │
      │                   │ POST /containers/{id}/start         │                       │
      │                   │───────────────▶│                    │                       │
      │                   │                │ gRPC : créer et démarrer                   │
      │                   │                │───────────────────────────────────────────▶│
      │                   │                │                    │   shim → runc         │
      │                   │                │                    │   namespaces, cgroups │
      │                   │                │                    │   exec nginx          │
      │                   │                │◀───────────────────────────────────────────│
      │ ID du conteneur   │◀───────────────│                    │                       │
      │◀──────────────────│                │                    │                       │
```

Étapes détaillées :

1. **Le client** analyse la commande et ses options, puis envoie une requête `POST /containers/create` au daemon.
2. **dockerd** vérifie si l'image `nginx:1.27` est présente localement. Si ce n'est pas le cas :
   - il résout le nom complet : `docker.io/library/nginx:1.27` ;
   - il interroge le **registry** pour obtenir le **manifeste** de l'image (la liste des couches), en choisissant la variante correspondant à l'architecture de la machine (`amd64`, `arm64`…) ;
   - il télécharge les **couches** manquantes et les décompresse.
3. **dockerd prépare le conteneur** :
   - création de la **couche en écriture** au-dessus des couches de l'image ;
   - connexion au **réseau** (par défaut, le réseau `bridge`) : interface virtuelle, adresse IP ;
   - **publication du port** 8080 de l'hôte vers le port 80 du conteneur (règles de pare-feu NAT) ;
   - préparation des **volumes** éventuels ;
   - génération de la configuration OCI.
4. Le client envoie `POST /containers/{id}/start`.
5. **dockerd** demande à **containerd** de créer et démarrer le conteneur.
6. **containerd** lance un **shim**, qui appelle **runc**.
7. **runc** crée les namespaces et le cgroup, monte le système de fichiers, applique les restrictions de sécurité et exécute le processus `nginx`. Puis runc se termine.
8. Le **shim** reste le parent du processus `nginx`, garde ses flux de sortie ouverts et surveillera sa terminaison.
9. Le client affiche l'**identifiant du conteneur** et rend la main (option `-d`, *detached*).

---

## 2.2. Objets Docker

Docker manipule plusieurs types d'objets. Les quatre fondamentaux sont les **images**, les **conteneurs**, les **volumes** et les **réseaux**.

```
              ┌───────────────────────────────────────────────┐
              │                    IMAGE                      │
              │  (modèle en lecture seule, couches empilées)  │
              └───────────────────────┬───────────────────────┘
                                      │ docker run
                     ┌────────────────┼────────────────┐
                     ▼                ▼                ▼
              ┌────────────┐   ┌────────────┐   ┌────────────┐
              │ CONTENEUR  │   │ CONTENEUR  │   │ CONTENEUR  │
              │ = image    │   │ = image    │   │ = image    │
              │ + couche en│   │ + couche en│   │ + couche en│
              │   écriture │   │   écriture │   │   écriture │
              └─────┬──────┘   └──┬──────┬──┘   └─────┬──────┘
                    │             │      │            │
                    │   ┌─────────▼──────▼────────┐   │
                    └──▶│         RÉSEAU          │◀──┘
                        └─────────────────────────┘
                    ┌─────────────┐        ┌─────────────┐
                    │   VOLUME    │        │   VOLUME    │
                    │ (données    │        │ (données    │
                    │ persistantes)        │ persistantes)
                    └─────────────┘        └─────────────┘
```

Chaque type d'objet dispose de sa propre famille de commandes, avec des actions communes :

| Action | Images | Conteneurs | Volumes | Réseaux |
|---|---|---|---|---|
| Lister | `docker image ls` | `docker container ls -a` | `docker volume ls` | `docker network ls` |
| Créer | `docker build` / `pull` | `docker create` / `run` | `docker volume create` | `docker network create` |
| Inspecter | `docker image inspect` | `docker container inspect` | `docker volume inspect` | `docker network inspect` |
| Supprimer | `docker image rm` | `docker container rm` | `docker volume rm` | `docker network rm` |
| Nettoyer | `docker image prune` | `docker container prune` | `docker volume prune` | `docker network prune` |

```bash
# Vue d'ensemble de l'espace occupé par chaque type d'objet
docker system df
```

> 💡 Il existe d'autres objets, vus plus loin dans la formation : les **services**, **secrets**, **configs** et **nœuds** (Docker Swarm), les **plugins**, les **contextes** et le **cache de build**.

---

### 2.2.1. Images

Une **image** est un **modèle en lecture seule** qui contient tout le nécessaire pour exécuter une application :

- un système de fichiers : binaires, bibliothèques, fichiers de l'application, configuration ;
- des **métadonnées** : commande à exécuter au démarrage, variables d'environnement, ports exposés, utilisateur, répertoire de travail…

Caractéristiques :

| Caractéristique | Description |
|---|---|
| **En couches** (*layers*) | Une image est un empilement de couches, chacune correspondant à une modification du système de fichiers (en général, une instruction du Dockerfile). |
| **Immuable** | Une image ne change jamais. Pour la modifier, on en construit une nouvelle. |
| **Partagée** | Les couches communes à plusieurs images ne sont stockées et téléchargées **qu'une seule fois**. |
| **Identifiée** | Par un **ID** (empreinte SHA-256 de sa configuration), un ou plusieurs **tags**, et un **digest** dans le registry. |
| **Multi-architecture** | Une même référence (`nginx:1.27`) peut pointer vers plusieurs variantes (`linux/amd64`, `linux/arm64`…) ; Docker télécharge celle qui correspond à la machine. |

```
   Image nginx:1.27

   ┌──────────────────────────────────────────┐
   │ Couche 4 : configuration de nginx        │  ← lecture seule
   ├──────────────────────────────────────────┤
   │ Couche 3 : scripts de démarrage          │  ← lecture seule
   ├──────────────────────────────────────────┤
   │ Couche 2 : installation de nginx         │  ← lecture seule
   ├──────────────────────────────────────────┤
   │ Couche 1 : système de base Debian        │  ← lecture seule, partagée avec
   └──────────────────────────────────────────┘    d'autres images basées sur Debian
```

D'où viennent les images ?

- **téléchargées** depuis un registry (`docker pull`) ;
- **construites** à partir d'un **Dockerfile** (`docker build`) ;
- plus rarement, **importées** depuis une archive (`docker load`, `docker import`).

```bash
docker image ls                       # Images présentes localement
docker image pull alpine:3.22         # Télécharger une image
docker image history nginx:1.27       # Couches de l'image et instructions qui les ont créées
docker image inspect nginx:1.27       # Métadonnées complètes (JSON)
docker image rm alpine:3.22           # Supprimer une image
```

Les images, les couches et le Dockerfile sont détaillés au **chapitre 6**.

---

### 2.2.2. Conteneurs

Un **conteneur** est une **instance exécutable d'une image**. Comme vu au chapitre 1, c'est un **processus isolé** de l'hôte.

> 📌 **Conteneur = image (lecture seule) + couche en écriture + configuration d'exécution**

```
   Conteneur "web"

   ┌──────────────────────────────────────────┐
   │ Couche en écriture (propre au conteneur) │  ← lecture/écriture, supprimée avec le conteneur
   ╞══════════════════════════════════════════╡
   │ Couche 4                                 │
   ├──────────────────────────────────────────┤
   │ Couche 3                                 │  ← couches de l'image,
   ├──────────────────────────────────────────┤    en lecture seule,
   │ Couche 2                                 │    partagées entre tous les
   ├──────────────────────────────────────────┤    conteneurs de cette image
   │ Couche 1                                 │
   └──────────────────────────────────────────┘
   + configuration : nom, réseau, ports, volumes, variables, limites, politique de redémarrage
```

- Lorsqu'un conteneur modifie un fichier de l'image, le fichier est d'abord **copié** dans la couche en écriture, puis modifié (mécanisme de **copie sur écriture**, *copy-on-write*). L'image n'est jamais altérée.
- Plusieurs conteneurs peuvent être lancés **à partir de la même image** : chacun a sa propre couche en écriture.
- Un conteneur est identifié par un **ID** (64 caractères hexadécimaux, souvent abrégé à 12) et un **nom** (choisi avec `--name`, ou généré aléatoirement, comme `quirky_turing`).

#### Le cycle de vie d'un conteneur

```
                   docker create
                         │
                         ▼
                   ┌───────────┐
                   │  created  │
                   └─────┬─────┘
                         │ docker start
                         ▼
   docker pause    ┌───────────┐    processus terminé,
  ┌───────────────│  running  │──── docker stop, docker kill
  │                └───────────┘──────────────┐
  ▼                      ▲  ▲                 ▼
┌────────┐ docker unpause│  │ docker start ┌───────────┐
│ paused │───────────────┘  └──────────────│  exited   │
└────────┘                                 └─────┬─────┘
                                                 │ docker rm
                                                 ▼
                                             (supprimé)
```

| État | Description |
|---|---|
| **created** | Le conteneur est créé (couche en écriture, configuration) mais jamais démarré. |
| **running** | Le processus principal est en cours d'exécution. |
| **paused** | Les processus sont gelés (cgroup *freezer*), sans être arrêtés. |
| **restarting** | Le conteneur est en cours de redémarrage (politique `--restart`). |
| **exited** | Le processus principal s'est terminé. Le conteneur existe toujours, avec sa couche en écriture et ses logs. |
| **removing** | Suppression en cours. |
| **dead** | Suppression échouée (état anormal, rare). |

> 📌 **À retenir** : **un conteneur vit aussi longtemps que son processus principal.** Quand ce processus se termine, le conteneur passe à l'état `exited`. C'est pourquoi `docker run alpine` se termine immédiatement : le shell par défaut n'a rien à faire et s'arrête (voir chapitre 9, « Conteneur qui s'arrête immédiatement »).

```bash
docker container run -d --name web nginx:1.27   # Créer et démarrer
docker container ls                             # Conteneurs en cours d'exécution
docker container ls -a                          # Tous les conteneurs, y compris arrêtés
docker container stop web                       # Arrêter
docker container start web                      # Redémarrer
docker container rm -f web                      # Supprimer (même s'il tourne)
```

Les commandes de gestion des conteneurs sont détaillées au **chapitre 4**.

---

### 2.2.3. Volumes

La couche en écriture d'un conteneur est **éphémère** (voir chapitre 1, [1.3.2](01_IntroductionALaVirtualisation.md#132-limites-des-conteneurs)). Pour **conserver des données** au-delà de la vie d'un conteneur, ou les **partager** entre conteneurs, on utilise un stockage **externe** à la couche en écriture.

Docker propose plusieurs types de montages :

| Type | Description | Gestion | Exemple |
|---|---|---|---|
| **Volume nommé** | Espace de stockage géré par Docker, désigné par un nom. | Docker (`/var/lib/docker/volumes/`) | `-v pgdata:/var/lib/postgresql/data` |
| **Volume anonyme** | Volume sans nom (identifiant aléatoire), souvent créé par l'instruction `VOLUME` d'une image. | Docker | `-v /data` |
| **Bind mount** | Un répertoire ou fichier **de l'hôte** monté dans le conteneur. | L'utilisateur | `-v /srv/site:/usr/share/nginx/html` |
| **tmpfs** | Stockage **en mémoire vive**, jamais écrit sur disque, perdu à l'arrêt. | Noyau | `--tmpfs /tmp` |

```
          Hôte                                                Conteneur

   /var/lib/docker/volumes/pgdata/_data  ── volume nommé ──▶  /var/lib/postgresql/data
   /srv/site                             ── bind mount ────▶  /usr/share/nginx/html
   (mémoire vive)                        ── tmpfs ─────────▶  /tmp
```

| | Volume nommé | Bind mount |
|---|---|---|
| Emplacement sur l'hôte | Géré par Docker | Choisi par l'utilisateur |
| Usage typique | Données d'application (bases de données…) en production | Développement (code source monté), fichiers de configuration |
| Portabilité | Bonne (indépendant de l'arborescence de l'hôte) | Dépend de l'arborescence de l'hôte |
| Initialisation | Pré-rempli avec le contenu de l'image si le volume est vide | Masque le contenu du répertoire de l'image |
| Sauvegarde et gestion | Commandes `docker volume` | Outils classiques du système |

Caractéristiques d'un volume :

- il **survit à la suppression** du conteneur : `docker rm` ne supprime pas les volumes nommés ;
- il peut être **monté dans plusieurs conteneurs** simultanément ;
- il contourne le mécanisme de copie sur écriture : les **performances d'écriture** sont celles du disque.

```bash
docker volume create donnees          # Créer un volume
docker volume ls                      # Lister
docker volume inspect donnees         # Emplacement sur l'hôte (Mountpoint), driver…
docker run --rm -v donnees:/data alpine sh -c "echo bonjour > /data/f.txt"
docker run --rm -v donnees:/data alpine cat /data/f.txt   # → bonjour
docker volume rm donnees              # Supprimer (les données sont perdues)
```

> 💡 Les volumes peuvent aussi être stockés sur un **stockage distant** (NFS, stockage cloud…) grâce aux *volume drivers*.

Les volumes sont détaillés au **chapitre 4** ; leurs problèmes courants au **chapitre 9**.

---

### 2.2.4. Réseaux

Docker crée et gère des **réseaux virtuels** qui permettent aux conteneurs de communiquer entre eux, avec l'hôte et avec l'extérieur. Chaque conteneur (avec son propre namespace réseau) reçoit une ou plusieurs **interfaces réseau** et **adresses IP**.

À l'installation, Docker crée trois réseaux :

```bash
docker network ls
```

```
NETWORK ID     NAME      DRIVER    SCOPE
a1b2c3d4e5f6   bridge    bridge    local
b2c3d4e5f6a7   host      host      local
c3d4e5f6a7b8   none      null      local
```

Les principaux **drivers** réseau :

| Driver | Description | Usage |
|---|---|---|
| **bridge** | Réseau privé interne à l'hôte. Les conteneurs reçoivent une IP privée et sortent vers l'extérieur via du NAT. C'est le driver **par défaut**. | Cas général sur un hôte unique |
| **host** | Pas d'isolation réseau : le conteneur utilise directement la pile réseau de l'hôte. | Performances maximales, besoins particuliers |
| **none** | Aucune connectivité réseau (seulement `lo`). | Traitements isolés |
| **overlay** | Réseau virtuel **réparti sur plusieurs hôtes**. | Docker Swarm |
| **macvlan** / **ipvlan** | Le conteneur apparaît comme une machine physique sur le réseau local, avec sa propre adresse MAC/IP. | Intégration à un réseau existant |

```
                              Hôte Docker
   ┌───────────────────────────────────────────────────────────────┐
   │                                                               │
   │   ┌────────────┐      ┌────────────┐                          │
   │   │ Conteneur A│      │ Conteneur B│                          │
   │   │ 172.17.0.2 │      │ 172.17.0.3 │                          │
   │   └─────┬──────┘      └─────┬──────┘                          │
   │         │ veth              │ veth                            │
   │   ┌─────┴───────────────────┴─────┐                           │
   │   │  Pont docker0 (172.17.0.1)    │                           │
   │   └───────────────┬───────────────┘                           │
   │                   │ NAT (iptables / nftables)                 │
   │            ┌──────┴──────┐                                    │
   │            │    eth0     │  192.168.1.10                      │
   └────────────┴──────┬──────┴────────────────────────────────────┘
                       │
                  Réseau local / Internet
```

Points clés :

- sur le réseau **`bridge` par défaut**, chaque conteneur reçoit une IP dans `172.17.0.0/16` ;
- un conteneur n'est **pas accessible de l'extérieur** de l'hôte, sauf si l'on **publie un port** (`-p 8080:80`) ;
- les **réseaux bridge personnalisés** (`docker network create`) offrent une **résolution DNS** par nom de conteneur, ce que n'offre pas le réseau `bridge` par défaut ;
- des conteneurs placés sur des réseaux différents sont **isolés** les uns des autres.

```bash
docker network create monreseau                       # Créer un réseau bridge personnalisé
docker run -d --name db --network monreseau alpine sleep 1000
docker run --rm --network monreseau alpine ping -c 2 db  # Résolution du nom "db"
docker network inspect monreseau                      # Sous-réseau, conteneurs connectés…
docker rm -f db && docker network rm monreseau
```

Le réseau Docker est détaillé au **chapitre 7**.

---

## 2.3. Avantages de Docker

### 2.3.1. Portabilité

> « *Build once, run anywhere* » — on construit une fois, on exécute partout.

Une image Docker **embarque l'application et toutes ses dépendances** : version du langage, bibliothèques système, outils, configuration par défaut. Elle s'exécute donc de la même manière sur :

- le poste du développeur (Linux, Windows ou macOS via Docker Desktop) ;
- un serveur de test, de préproduction, de production ;
- une plateforme de CI/CD ;
- n'importe quel cloud (AWS, Azure, GCP…), ou un cluster Kubernetes.

```
   ┌──────────────┐      ┌──────────────┐      ┌──────────────┐      ┌──────────────┐
   │ Développeur  │      │    CI/CD     │      │   Recette    │      │  Production  │
   │              │      │              │      │              │      │              │
   │  monapp:1.4  │ ───▶ │  monapp:1.4  │ ───▶ │  monapp:1.4  │ ───▶ │  monapp:1.4  │
   │              │      │              │      │              │      │              │
   └──────────────┘      └──────────────┘      └──────────────┘      └──────────────┘
                    La même image, identique octet pour octet, à chaque étape
```

Ce qui garantit la portabilité :

- le **format OCI standard** des images, compris par tous les outils et registries ;
- l'**indépendance vis-à-vis de la distribution** de l'hôte : une image Alpine tourne sur un hôte Debian, RHEL ou Ubuntu ;
- les **images multi-architectures** : une même référence fonctionne sur `amd64` et `arm64`.

> ⚠️ **Les limites de la portabilité** (voir chapitre 1) : une image Linux a besoin d'un noyau Linux, et doit exister pour l'architecture CPU de la machine cible.

---

### 2.3.2. Reproductibilité des environnements

Le problème classique du développement logiciel :

> « *Ça marche sur ma machine !* »

L'application fonctionne chez le développeur, mais échoue en production à cause d'une version différente d'une bibliothèque, d'une variable d'environnement oubliée, d'un paquet manquant…

Docker y répond en **décrivant l'environnement sous forme de code** :

| Élément | Rôle dans la reproductibilité |
|---|---|
| **Dockerfile** | Décrit, étape par étape, comment construire l'image. Il est versionné avec le code source (Git). |
| **Image immuable** | Une fois construite, l'image ne change plus. La version testée est exactement celle déployée. |
| **Tags et digests** | Permettent de désigner une version précise d'une image, et de revenir à une version antérieure (*rollback*). |
| **compose.yml** | Décrit une application complète (services, réseaux, volumes, variables) dans un fichier versionné (voir chapitre 8). |

Bénéfices concrets :

- **intégration d'un nouveau développeur** en quelques minutes : `git clone` puis `docker compose up` ;
- **environnements identiques** en développement, test et production ;
- **fin de la dérive de configuration** : on ne modifie pas un conteneur en production, on le remplace par une nouvelle version de l'image ;
- **cohabitation de versions** : plusieurs versions d'un même logiciel (PostgreSQL 16 et 17, Python 3.12 et 3.13…) tournent côte à côte sur la même machine, sans conflit ;
- **retour arrière** simple en relançant l'image précédente ;
- **traçabilité** : l'historique du Dockerfile dans Git documente toutes les évolutions de l'environnement.

```bash
# Deux versions de Python sur la même machine, sans rien installer sur l'hôte
docker run --rm python:3.12-alpine python --version
docker run --rm python:3.13-alpine python --version
```

---

### 2.3.3. Légèreté et rapidité

Comme vu au chapitre 1, un conteneur est un processus, pas une machine complète :

| Aspect | Conséquence |
|---|---|
| **Démarrage en quelques millisecondes à secondes** | Pas de système d'exploitation à démarrer. |
| **Faible empreinte mémoire** | Seuls les processus de l'application consomment de la RAM. |
| **Images légères** | Quelques Mo (Alpine ≈ 5 Mo) à quelques centaines de Mo. |
| **Partage des couches** | 10 images basées sur la même image Debian ne stockent qu'une fois la couche Debian ; 10 conteneurs issus de la même image ne stockent que leur couche en écriture. |
| **Téléchargements incrémentaux** | Lors d'une mise à jour, seules les couches modifiées sont téléchargées. |
| **Haute densité** | Beaucoup plus de conteneurs que de VM par serveur, donc moins de matériel. |

Ces propriétés rendent possibles :

- le **scaling horizontal** rapide : lancer de nouvelles instances en quelques secondes pour absorber un pic de charge ;
- les **environnements éphémères** : un conteneur par test, par build de CI, par branche ;
- l'exécution d'**outils ponctuels** sans installation : `docker run --rm` puis le conteneur disparaît.

```bash
# Mesurer le temps de démarrage et d'exécution d'un conteneur
time docker run --rm alpine true
```

---

### 2.3.4. Écosystème

Docker a popularisé les conteneurs et bénéficie d'un écosystème très riche :

| Domaine | Outils et services |
|---|---|
| **Images prêtes à l'emploi** | Docker Hub et ses images officielles : bases de données, serveurs web, langages, outils… |
| **Multi-conteneurs** | **Docker Compose** (chapitre 8) |
| **Orchestration** | **Docker Swarm** (chapitre 10 et formation avancée), **Kubernetes** |
| **Administration** | Docker Desktop, **Portainer** (chapitre 5) |
| **Construction** | BuildKit, `docker buildx`, builds multi-plateformes |
| **Registries** | Docker Hub, GHCR, GitLab, Quay, Harbor, registries des clouds |
| **Sécurité** | Docker Scout, Trivy, Cosign (scan et signature, formation avancée) |
| **CI/CD** | GitHub Actions, GitLab CI, Jenkins… disposent d'une intégration native de Docker |
| **Développement** | Extensions VS Code et JetBrains, *Dev Containers*, Testcontainers |
| **Supervision** | Prometheus, cAdvisor, Grafana, Loki (formation avancée) |
| **Cloud** | Services managés de conteneurs chez tous les grands fournisseurs (AWS ECS/EKS, Azure ACI/AKS, Google Cloud Run/GKE…) |

L'écosystème ne se limite pas à Docker lui-même, grâce aux standards OCI :

| Outil | Description |
|---|---|
| **Podman** | Alternative à Docker sans daemon, rootless par défaut, avec une ligne de commande compatible. |
| **containerd + nerdctl** | containerd utilisé directement, avec une ligne de commande proche de celle de Docker. |
| **Buildah** | Construction d'images OCI sans daemon. |
| **CRI-O** | Runtime de conteneurs dédié à Kubernetes. |

> 📌 **À retenir** : les compétences acquises avec Docker (images, Dockerfile, registries, réseaux, volumes) sont **directement transférables** à ces outils et à Kubernetes.

---

## Résumé

- Docker repose sur une **architecture client-serveur** : le client `docker` envoie des requêtes à l'**API REST** du daemon `dockerd`, par défaut via le socket `/var/run/docker.sock`.
- Le daemon **`dockerd`** gère les images, les réseaux, les volumes, les builds et les logs. Il délègue l'exécution des conteneurs à **containerd**.
- **containerd** gère le cycle de vie des conteneurs ; un **shim** par conteneur assure leur indépendance vis-à-vis des daemons ; **runc** crée réellement le conteneur (namespaces, cgroups) puis se termine.
- Les standards **OCI** (image, runtime, distribution) rendent images et outils interopérables.
- Un **registry** stocke et distribue les images. Le nom complet d'une image est `registry/namespace/dépôt:tag` ; par défaut, `docker.io/library/…:latest`.
- Les quatre objets fondamentaux :
  - **image** : modèle en lecture seule, en couches, immuable ;
  - **conteneur** : image + couche en écriture + configuration ; il vit tant que son processus principal tourne ;
  - **volume** : stockage persistant, indépendant du cycle de vie des conteneurs ;
  - **réseau** : connectivité entre conteneurs, avec l'hôte et l'extérieur.
- Avantages de Docker : **portabilité**, **reproductibilité**, **légèreté et rapidité**, **écosystème** riche et standardisé.
- ⚠️ Accéder au daemon Docker (groupe `docker`, socket) **équivaut à un accès root** sur la machine.

---

## Glossaire

| Terme | Définition |
|---|---|
| **API REST** (*Docker Engine API*) | Interface HTTP exposée par `dockerd`, utilisée par le client et tous les outils tiers. |
| **BuildKit** | Moteur de construction d'images utilisé par défaut par `docker build`. |
| **CNCF** | *Cloud Native Computing Foundation* : fondation qui héberge containerd, Kubernetes, Harbor, Prometheus… |
| **containerd** | Runtime de haut niveau qui gère le cycle de vie des conteneurs. |
| **Contexte Docker** | Configuration nommée indiquant au client quel daemon piloter (`docker context`). |
| **Copy-on-write** | Copie sur écriture : un fichier de l'image n'est copié dans la couche du conteneur qu'au moment où il est modifié. |
| **Couche en écriture** | Couche propre à chaque conteneur, où sont écrites ses modifications ; supprimée avec le conteneur. |
| **Daemon** | Programme qui s'exécute en arrière-plan, en permanence. |
| **Digest** | Empreinte SHA-256 identifiant de manière unique et immuable le contenu d'une image. |
| **`dockerd`** | Le daemon Docker. |
| **Docker Desktop** | Application pour Windows, macOS et Linux qui embarque Docker Engine dans une VM, avec une interface graphique. |
| **Docker Engine** | Moteur Docker open source : daemon, API, containerd, runc et client. |
| **Docker Hub** | Registry public par défaut de Docker. |
| **Driver** | Composant interchangeable qui implémente une fonction (stockage, réseau, logs, volumes). |
| **Image officielle** | Image de Docker Hub maintenue et revue avec Docker, sans namespace dans son nom (`nginx`, `postgres`…). |
| **Manifeste** | Document décrivant une image dans un registry : liste des couches, configuration, architectures disponibles. |
| **Moby** | Projet open source sur lequel repose Docker Engine. |
| **OCI** | *Open Container Initiative* : spécifications des images, des runtimes et des registries. |
| **Registry** | Serveur qui stocke et distribue des images. |
| **Dépôt** (*repository*) | Ensemble des versions (tags) d'une même image dans un registry. |
| **runc** | Runtime de bas niveau, implémentation de référence de l'OCI, qui crée les conteneurs. |
| **Shim** | Processus intermédiaire (`containerd-shim-runc-v2`), parent d'un conteneur, qui le rend indépendant des daemons. |
| **Socket Unix** | Fichier spécial permettant à deux processus d'une même machine de communiquer (`/var/run/docker.sock`). |
| **Tag** | Étiquette lisible désignant une version d'une image dans un dépôt (`1.27`, `alpine`, `latest`). |
| **Volume** | Stockage persistant géré par Docker, indépendant du cycle de vie des conteneurs. |

---

## Travaux pratiques

> Prérequis : une machine Linux avec Docker Engine installé (voir chapitre 3), un accès `sudo`, et les outils `curl` et `jq`.
>
> Solutions : [Exercices/02_ArchitectureDocker.md](Exercices/02_ArchitectureDocker.md)

### TP 1 — Explorer l'architecture client-serveur

1. Affichez les versions du client et du serveur avec `docker version`. Quels composants sont listés dans la partie `Server` ?
2. Avec `docker info`, relevez : le répertoire racine de Docker, le driver de stockage, la version et le driver des cgroups, le runtime par défaut, le registry par défaut, et les plugins du client.
3. Vérifiez l'état des services `docker` et `containerd`.
4. Affichez les droits du socket `/var/run/docker.sock`. Qui peut l'utiliser ?
5. Arrêtez le service Docker (`docker.service` **et** `docker.socket`), puis lancez `docker ps`. Quel message obtenez-vous ? Qu'affiche encore `docker version` ? Redémarrez ensuite le service.

### TP 2 — Piloter Docker directement par l'API

Sans utiliser la commande `docker` (sauf pour vérifier), à l'aide de `curl` sur le socket Unix :

1. Affichez la version de l'API et du daemon.
2. Téléchargez l'image `alpine:3.22`.
3. Créez un conteneur nommé `tp2-api` à partir de cette image, qui exécute `sleep 300`.
4. Démarrez-le, puis vérifiez avec `docker ps` qu'il est bien en cours d'exécution.
5. Listez les conteneurs en cours d'exécution via l'API, en n'affichant que leur nom et leur image.
6. Arrêtez et supprimez le conteneur via l'API.

### TP 3 — Suivre la chaîne d'exécution d'un conteneur

1. Lancez un conteneur `nginx:1.27` en arrière-plan, nommé `tp3`.
2. Affichez l'arborescence des processus et retrouvez `dockerd`, `containerd`, le shim du conteneur et les processus nginx. Quel est le processus parent de nginx ?
3. Listez le conteneur du point de vue de containerd (`ctr`) puis de runc. Quel est l'identifiant utilisé ?
4. Le processus `runc` est-il visible dans la liste des processus ? Pourquoi ?
5. Arrêtez le conteneur : que devient le shim ? Supprimez ensuite le conteneur.

### TP 4 — Manipuler les quatre objets Docker

1. Téléchargez les images `nginx:1.27` et `nginx:1.27-alpine`. Comparez leur taille et leur nombre de couches.
2. Créez un volume `tp4-data` et un réseau bridge `tp4-net`.
3. Lancez un conteneur `tp4-web` (`nginx:1.27-alpine`) connecté au réseau `tp4-net`, avec le volume `tp4-data` monté sur `/usr/share/nginx/html`.
4. Déposez une page `index.html` dans le volume à l'aide d'un conteneur `alpine` temporaire, puis interrogez `tp4-web` depuis un autre conteneur connecté à `tp4-net`, en utilisant son **nom**.
5. Retrouvez l'emplacement du volume sur l'hôte et le contenu du fichier.
6. Affichez l'espace occupé par chaque type d'objet avec `docker system df`.
7. Supprimez le conteneur, puis vérifiez que le volume et ses données existent toujours. Nettoyez tous les objets créés.

### TP 5 — Registries et noms d'images

1. Téléchargez `alpine:3.22` puis `docker.io/library/alpine:3.22`. Que constatez-vous ?
2. Téléchargez la même image depuis un autre registry : `public.ecr.aws/docker/library/alpine:3.22`. Comparez son ID avec celui de l'image précédente.
3. Affichez le digest de l'image, puis téléchargez-la **par son digest**.
4. Affichez les architectures disponibles pour `alpine:3.22`.
5. Donnez le nom complet de chacune de ces références : `redis`, `bitnami/redis:7.4`, `ghcr.io/home-assistant/home-assistant:stable`, `localhost:5000/api`.

### TP 6 — Constater les avantages de Docker

1. Exécutez successivement Python 3.12 et Python 3.13 sans installer Python sur l'hôte, et affichez leur version.
2. Mesurez le temps d'exécution d'un conteneur `alpine` qui exécute `true`.
3. Lancez 20 conteneurs `nginx:1.27-alpine`, puis comparez l'espace disque occupé par l'image et par les conteneurs (`docker system df -v` ou `docker ps -s`). Que constatez-vous ? Supprimez les conteneurs.

---

➡️ **Chapitre suivant** : [3. Installation et configuration](03_InstallationEtConfiguration.md)
