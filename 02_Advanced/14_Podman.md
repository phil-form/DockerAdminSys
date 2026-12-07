# Chapitre 14 — Podman

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - expliquer l'architecture **sans démon** de Podman (`conmon`, modèle *fork/exec*) et ce qu'elle change par rapport à Docker ;
> - comprendre le mode **rootless par défaut** (espaces de noms d'utilisateur, `subuid`/`subgid`) et ses limites ;
> - utiliser Podman comme un **équivalent de Docker** (même CLI, mêmes images OCI, API compatible) ;
> - créer et manipuler des **pods**, lancer un `compose.yaml` et un **manifeste Kubernetes** (`podman kube play`) ;
> - exécuter des conteneurs comme **services systemd** avec **Quadlet** ;
> - **choisir** entre Docker et Podman selon le contexte.

> 💡 Prérequis : toute la partie 1 (CLI, images, réseau, volumes) ; partie 2, chapitres 4 (pods, partage de réseau), 8 (rootless, sécurité), 15 (Kubernetes, annoncé). Les démonstrations se font sur **`worker2`**, où le provisionnement installe Podman (en plus de Docker). Fichiers dans `~/demos/avance/14/`.

---

## Sommaire

- [Podman, une autre façon d'exécuter des conteneurs](#podman-une-autre-façon-dexécuter-des-conteneurs)
- [14.1. Présentation](#141-présentation)
  - [14.1.1. Architecture sans daemon (`conmon`, fork/exec)](#1411-architecture-sans-daemon-conmon-forkexec)
  - [14.1.2. Mode rootless par défaut](#1412-mode-rootless-par-défaut)
  - [14.1.3. Compatibilité avec Docker (CLI, images OCI, API)](#1413-compatibilité-avec-docker-cli-images-oci-api)
- [14.2. Utilisation](#142-utilisation)
  - [14.2.1. Installation et commandes de base](#1421-installation-et-commandes-de-base)
  - [14.2.2. Pods](#1422-pods)
  - [14.2.3. `podman compose` et `podman kube play`](#1423-podman-compose-et-podman-kube-play)
  - [14.2.4. Intégration avec systemd (Quadlet)](#1424-intégration-avec-systemd-quadlet)
- [14.3. Docker ou Podman ?](#143-docker-ou-podman-)
  - [14.3.1. Différences de comportement à connaître](#1431-différences-de-comportement-à-connaître)
  - [14.3.2. Critères de choix](#1432-critères-de-choix)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Podman, une autre façon d'exécuter des conteneurs

**Podman** (*Pod Manager*) est un moteur de conteneurs développé par Red Hat, **conforme OCI** ([partie 1, chapitre 2](../01_Base/02_ArchitectureDocker.md)) : il exécute **les mêmes images** que Docker, se pilote avec **presque la même ligne de commande**, mais repose sur une architecture différente — **sans démon** et **rootless par défaut**. C'est le moteur par défaut de Fedora, RHEL et de leurs dérivés.

Podman fait partie d'une famille d'outils indépendants, chacun avec une seule responsabilité (on retrouve l'esprit « un outil, une tâche ») :

| Outil | Rôle | Équivalent Docker |
|---|---|---|
| **Podman** | Exécuter des conteneurs et des pods | `docker run`, `docker ps`… |
| **Buildah** | Construire des images | `docker build` |
| **Skopeo** | Inspecter et copier des images entre registres | `docker pull`/`push`, `skopeo` |

> 💡 `podman build` sait lire un `Dockerfile` (il s'appuie sur Buildah) : vos images et vos `Dockerfile` existants fonctionnent sans modification.

---

## 14.1. Présentation

### 14.1.1. Architecture sans daemon (`conmon`, fork/exec)

C'est **la** différence fondamentale. Docker repose sur un **démon** (*daemon*) : `dockerd`, un processus **permanent**, tournant en **root**, qui reçoit les ordres du client `docker` et possède **tous** les conteneurs ([partie 1, chapitre 2](../01_Base/02_ArchitectureDocker.md)).

Podman n'a **pas** de démon. La commande `podman run` **crée elle-même** le conteneur (*fork/exec* vers un moteur OCI, `runc` ou `crun`), puis **rend la main**. Un petit processus **`conmon`** (*container monitor*) reste auprès de chaque conteneur pour surveiller sa sortie standard, mémoriser son code de sortie et permettre le rattachement (`attach`).

```
  DOCKER (avec démon)                     PODMAN (sans démon)

  docker  ──socket──►  dockerd (root)     podman run ─┐ (fork/exec, puis se termine)
                          │                           ▼
                      containerd                    conmon  ◄── surveille 1 conteneur
                          │                           │
                        runc                       runc / crun
                          │                           │
                     conteneurs                   conteneur (enfant de conmon,
                   (enfants du démon)               rattaché à PID 1 / systemd)
```

Sur `worker2`, on le voit directement. Un conteneur lancé, puis la liste des processus de l'hôte :

```bash
podman run --rm alpine:3.22 sleep 30 &
ps -o user,pid,ppid,comm -C conmon,sleep
```

```
USER         PID    PPID COMMAND
vagrant    30470       1 conmon          # conmon appartient à vagrant, rattaché à PID 1
vagrant    30485   30470 sleep           # le conteneur est enfant de conmon, pas d'un démon
```

Il n'y a **aucun** `dockerd`, et aucun service Podman permanent :

```bash
systemctl is-active podman
```

```
inactive                                 # pas de démon
```

| Conséquence du modèle sans démon | Détail |
|---|---|
| **Pas de point unique de défaillance** | Redémarrer/planter « le démon » n'existe pas ; un conteneur qui tombe n'emporte pas les autres |
| **Moins de privilèges permanents** | Pas de processus root permanent qui écoute ; chaque conteneur appartient à l'utilisateur qui l'a lancé |
| **Audit plus simple** | Chaque conteneur est un processus rattaché à son utilisateur, visible dans l'arbre des processus |
| **Pas de redémarrage automatique au boot** | Sans démon pour les relancer, les conteneurs de longue durée passent par **systemd** (Quadlet, [14.2.4](#1424-intégration-avec-systemd-quadlet)) |

> 📌 **À retenir** : Docker = **un démon** permanent qui possède tout. Podman = **une commande** qui crée le conteneur et s'efface, laissant un `conmon` par conteneur. C'est de là que découlent le rootless, l'intégration systemd et l'absence de point unique de défaillance.

---

### 14.1.2. Mode rootless par défaut

Chez Docker, le démon tourne en **root** : être dans le groupe `docker` équivaut à être root sur l'hôte (partie 2, [chapitre 8](08_Securite.md)). Podman, lui, s'exécute **par défaut sans privilège**, sous votre propre compte, grâce aux **espaces de noms d'utilisateur** (*user namespaces*).

Le principe : à l'intérieur du conteneur, les processus se croient `root` (UID 0), mais cet UID est **projeté** vers une plage d'UID **non privilégiés** de l'hôte, allouée à votre utilisateur dans `/etc/subuid` et `/etc/subgid`.

```bash
cat /etc/subuid                         # plage d'UID délégués à vagrant
podman run --rm alpine:3.22 id          # qui suis-je DANS le conteneur ?
```

```
vagrant:100000:65536                    # vagrant dispose de 65536 UID à partir de 100000
uid=0(root) gid=0(root) groups=0(root),...
```

Dans le conteneur, `id` affiche `uid=0(root)`. Mais sur l'hôte, le même processus appartient à `vagrant` (c'est ce qu'on a vu en [14.1.1](#1411-architecture-sans-daemon-conmon-forkexec) : `conmon` et le processus conteneur appartiennent à `vagrant`). Le « root » du conteneur n'a **aucun pouvoir** sur l'hôte.

| Avantage du rootless | |
|---|---|
| **Sécurité** | Une évasion de conteneur donne les droits de `vagrant`, **pas** de root sur l'hôte |
| **Multi-utilisateur** | Chaque utilisateur a ses propres conteneurs, images et réseaux, isolés dans son `$HOME` |
| **Pas de groupe privilégié** | Pas d'équivalent du groupe `docker` qui équivaut à root |

Le stockage est dans votre répertoire personnel, pas dans `/var/lib/docker` :

```bash
podman info --format 'rootless={{.Host.Security.Rootless}} store={{.Store.GraphRoot}}'
```

```
rootless=true store=/home/vagrant/.local/share/containers/storage
```

Mais le rootless a des **limites** :

> ⚠️ **Ports privilégiés (< 1024).** Un utilisateur non root ne peut pas lier un port inférieur à 1024 : `podman run -p 80:80` échoue.
>
> ```
> Failed to bind port 80 (Permission denied)
> ```
>
> Solutions : publier un **port haut** (`-p 8080:80`), abaisser le seuil (`sysctl net.ipv4.ip_unprivileged_port_start=80`), ou lancer Podman en **rootful** (`sudo podman`) quand c'est indispensable.

> 💡 Autres spécificités rootless : le stockage utilise `fuse-overlayfs` (un peu plus lent que l'`overlay` du noyau) ; le réseau passe par `pasta` ou `slirp4netns` (espace utilisateur) au lieu d'un pont du noyau. Podman peut aussi tourner en **rootful** (`sudo podman`), plus proche de Docker, pour les cas qui l'exigent.

---

### 14.1.3. Compatibilité avec Docker (CLI, images OCI, API)

Podman est conçu comme un **remplaçant** de Docker. La compatibilité joue à trois niveaux.

| Niveau | Compatibilité |
|---|---|
| **Ligne de commande** | Les commandes et options sont (presque) identiques : `podman run`, `ps`, `build`, `logs`, `exec`, `inspect`… Un simple `alias docker=podman` suffit souvent |
| **Images** | Format **OCI** : les mêmes images, les mêmes registres (Docker Hub, GHCR, registre privé du chapitre 3), les mêmes `Dockerfile` |
| **API** | Podman expose un **socket compatible avec l'API Docker** (`podman system service`), que `docker compose`, Testcontainers ou un client Docker peuvent utiliser |

```bash
# Ligne de commande identique à Docker, image tirée de Docker Hub
podman run --rm docker.io/library/alpine:3.22 echo "podman exécute la même commande que docker"
podman image inspect alpine:3.22 --format '{{.Os}}/{{.Architecture}}'
```

```
podman exécute la même commande que docker
linux/amd64
```

> ⚠️ **Noms d'images pleinement qualifiés.** Docker suppose `docker.io/library/` quand on écrit `alpine`. Podman, lui, peut **demander** à partir de quel registre tirer une image dont le nom n'est pas qualifié (selon `registries.conf` et sa liste `unqualified-search-registries`). Pour éviter toute ambiguïté — et tout risque de confusion de dépôt — écrivez le nom **complet** : `docker.io/library/alpine:3.22`.

> 💡 Pour qu'un outil qui parle l'**API Docker** (comme `docker compose` ou Testcontainers) utilise Podman, on active son socket : `systemctl --user enable --now podman.socket` expose `unix:///run/user/<uid>/podman/podman.sock`, puis on pointe `DOCKER_HOST` dessus.

---

## 14.2. Utilisation

### 14.2.1. Installation et commandes de base

Podman est dans les dépôts des distributions. Sur Debian/Ubuntu :

```bash
sudo apt-get install -y podman
podman --version
```

```
podman version 5.4.2
```

Les commandes de base sont **celles de Docker** :

| Tâche | Commande (identique à Docker) |
|---|---|
| Tirer une image | `podman pull docker.io/library/nginx:1.28-alpine` |
| Lancer un conteneur | `podman run -d -p 8080:80 nginx:1.28-alpine` |
| Lister | `podman ps`, `podman images` |
| Journaux, exécution, inspection | `podman logs`, `podman exec`, `podman inspect` |
| Construire | `podman build -t monimage .` |
| Nettoyer | `podman rm`, `podman rmi`, `podman system prune` |

```bash
# Un nginx rootless sur un port haut
podman run -d --name web -p 8080:80 docker.io/library/nginx:1.28-alpine
curl -s -o /dev/null -w "%{http_code}\n" localhost:8080
podman ps --format '{{.Names}} {{.Image}} {{.Ports}}'
```

```
200
web docker.io/library/nginx:1.28-alpine 0.0.0.0:8080->80/tcp
```

---

### 14.2.2. Pods

Podman tient son nom de sa fonction la plus distinctive : les **pods**. Un **pod** est un groupe de conteneurs qui **partagent le même espace réseau** (et, en option, IPC et PID) — exactement la notion de **pod** de Kubernetes ([chapitre 15](15_Kubernetes.md)), que Docker n'a pas (on l'y émule à la main avec `--network container:`, [chapitre 4](04_PatternsDArchitecture.md)).

Chaque pod a un **conteneur d'infrastructure** (*infra container*) invisible, qui **détient l'espace réseau** : c'est l'équivalent du conteneur *pause* de Kubernetes. Les ports se publient **sur le pod**.

```bash
podman pod create --name demo -p 8081:80           # crée le pod (et son conteneur d'infra)
podman run -d --pod demo --name srv docker.io/library/nginx:1.28-alpine
# un autre conteneur du pod joint srv par localhost (réseau partagé)
podman run --rm --pod demo docker.io/library/alpine:3.22 wget -qO- http://localhost:80 | head -1
podman pod ps --format '{{.Name}} {{.Status}} {{.NumberOfContainers}} conteneurs'
```

```
<!DOCTYPE html>                                    # srv joint par localhost
demo Running 2 conteneurs                           # nginx + conteneur d'infra
```

```bash
podman ps -a --pod --format '{{.Names}} {{.Pod}} {{.Status}}'
```

```
c527...-infra  c527...  Up 2 seconds               # le conteneur d'infra (pause)
srv            c527...  Up 2 seconds
```

> 📌 **À retenir** : le pod est le **pont conceptuel** entre Docker et Kubernetes. Si vous avez compris le sidecar du [chapitre 4](04_PatternsDArchitecture.md) (partage de l'espace réseau), vous avez compris le pod — Podman en fait une notion de première classe, avec un conteneur d'infra qui joue le rôle du *pause* de Kubernetes.

---

### 14.2.3. `podman compose` et `podman kube play`

Podman sait exécuter **deux** formats de description : le `compose.yaml` de Docker, et le **manifeste Kubernetes**.

#### `compose.yaml`

`podman compose` exécute un fichier Compose en déléguant à un fournisseur (**`podman-compose`**, outil Python, ou le greffon `docker compose` pointé sur le socket Podman).

```bash
cat compose.yaml
# services:
#   site:
#     image: docker.io/library/nginx:1.28-alpine
#     ports: ["8084:80"]
podman-compose up -d
curl -s -o /dev/null -w "%{http_code}\n" localhost:8084
podman-compose down
```

```
200
```

> ⚠️ Sur une machine où **Docker est aussi installé** (comme le laboratoire), `podman compose` peut choisir le greffon `docker compose`, qui réclame alors le **socket Podman** (`systemctl --user enable --now podman.socket`). L'outil **`podman-compose`** évite cette dépendance. Sur une machine sans Docker, `podman compose` fonctionne directement.

#### `podman kube play` : le pont vers Kubernetes

C'est la fonction la plus intéressante pour qui vise Kubernetes : Podman **exécute un manifeste Kubernetes** localement (`Pod`, `Deployment`…), et sait **exporter** des conteneurs existants en YAML Kubernetes.

```bash
cat web.yaml
# apiVersion: v1
# kind: Pod
# metadata: { name: web }
# spec:
#   containers:
#     - name: nginx
#       image: docker.io/library/nginx:1.28-alpine
#       ports: [ { containerPort: 80, hostPort: 8082 } ]
podman kube play web.yaml
curl -s -o /dev/null -w "%{http_code}\n" localhost:8082
podman kube down web.yaml                 # arrête et supprime ce que le manifeste a créé
```

```
200
```

Et l'inverse, `podman kube generate`, produit un manifeste prêt pour `kubectl` à partir d'un pod existant :

```bash
podman kube generate web | head -6
```

```
# Save the output of this file and use kubectl create -f to import
# it into Kubernetes.
#
# Created with podman-5.4.2
apiVersion: v1
kind: Pod
```

> 📌 **À retenir** : `podman kube play` / `generate` fait de Podman un **banc d'essai Kubernetes** sur un poste : on développe et teste un manifeste **localement**, sans cluster, puis on le déploie tel quel avec `kubectl` ([chapitre 15](15_Kubernetes.md)). C'est un atout que Docker n'a pas en standard.

---

### 14.2.4. Intégration avec systemd (Quadlet)

Sans démon, qui **relance** les conteneurs au démarrage de la machine ? La réponse de Podman est **systemd**, le gestionnaire de services de Linux. Depuis Podman 4.4, **Quadlet** permet de décrire un conteneur dans un simple fichier `.container`, que systemd transforme en **service**.

On place le fichier dans `~/.config/containers/systemd/` (rootless) ou `/etc/containers/systemd/` (rootful) :

```ini
# ~/.config/containers/systemd/web.container
[Unit]
Description=Serveur web de démonstration (Quadlet)

[Container]
Image=docker.io/library/nginx:1.28-alpine
PublishPort=8085:80

[Service]
Restart=always

[Install]
WantedBy=default.target
```

À chaque `daemon-reload`, Quadlet **génère** l'unité `web.service` correspondante (vue par `quadlet -dryrun`) :

```
---web.service---
[Service]
...
ExecStart=/usr/bin/podman run --name systemd-%N --cidfile=%t/%N.cid --replace --rm \
          --cgroups=split --sdnotify=conmon -d --publish 8085:80 docker.io/library/nginx:1.28-alpine
ExecStop=/usr/bin/podman rm -v -f -i --cidfile=%t/%N.cid
Type=notify
```

On la pilote alors comme n'importe quel service :

```bash
systemctl --user daemon-reload
systemctl --user start web.service
curl -s -o /dev/null -w "%{http_code}\n" localhost:8085
systemctl --user status web.service --no-pager | head -3
```

```
200
● web.service - Serveur web de démonstration (Quadlet)
     Loaded: loaded (/home/vagrant/.config/containers/systemd/web.container; generated)
     Active: active (running)
```

| Avantage de Quadlet | |
|---|---|
| **Redémarrage au boot** | systemd relance le conteneur — l'équivalent du `restart: always` de Docker, mais sans démon |
| **Supervision unifiée** | `systemctl status/start/stop/restart`, journaux dans `journalctl`, dépendances entre services |
| **Déclaratif et versionnable** | Un fichier texte, dans Git, comme le reste de l'infrastructure |

> 💡 Pour qu'un service **rootless** démarre au **boot** (sans session ouverte), activez la **persistance de session** : `loginctl enable-linger <utilisateur>`. Quadlet remplace l'ancienne commande `podman generate systemd`, aujourd'hui **dépréciée**. Il existe aussi des unités `.pod`, `.kube`, `.volume`, `.network`, `.image` et `.build`.

---

## 14.3. Docker ou Podman ?

### 14.3.1. Différences de comportement à connaître

Images et `Dockerfile` sont portables de l'un à l'autre (OCI), mais quelques comportements diffèrent et surprennent.

| Sujet | Docker | Podman |
|---|---|---|
| **Architecture** | Démon permanent (root) | Sans démon, `conmon` par conteneur |
| **Privilèges** | Root (groupe `docker` = root) | **Rootless** par défaut |
| **Démarrage au boot** | Géré par le démon (`restart: always`) | Par **systemd / Quadlet** (+ `linger` en rootless) |
| **Pods** | Pas de notion native | **Native** (`podman pod`, conteneur d'infra) |
| **Manifestes Kubernetes** | Non | **`podman kube play` / `generate`** |
| **Orchestration intégrée** | **Swarm** (chapitres 5-7) | **Aucune** (on vise Kubernetes directement) |
| **Compose** | `docker compose` natif | `podman-compose` ou greffon via socket |
| **Réseau** | Pont du noyau (`bridge`) | `netavark`/`aardvark-dns` ; `pasta`/`slirp4netns` en rootless |
| **Ports < 1024 (rootless)** | — (démon root) | Interdits sans réglage (`sysctl`) |
| **Noms d'images** | `docker.io` implicite | Qualification complète recommandée |

> ⚠️ Le piège le plus courant : un conteneur Docker avec `restart: always` **revient au reboot** parce que le démon le relance. L'équivalent Podman **rootless** ne revient **pas** tout seul : il faut une unité **Quadlet** et `loginctl enable-linger`. « Pas de démon » signifie « c'est systemd qui prend le relais ».

> 💡 **Swarm n'existe pas dans Podman.** Là où Docker propose Swarm pour l'orchestration multi-nœuds (chapitres 5-7), Podman renvoie **directement à Kubernetes** (`podman kube play` pour développer, un vrai cluster pour produire, [chapitre 15](15_Kubernetes.md)).

---

### 14.3.2. Critères de choix

Les deux sont des moteurs OCI matures ; le choix dépend du contexte, pas d'une supériorité absolue.

| Choisissez **Podman** si… | Choisissez **Docker** si… |
|---|---|
| La **sécurité** rootless et l'absence de démon root sont prioritaires | Vous utilisez **Swarm** pour l'orchestration (chapitres 5-7) |
| Vous êtes sur **RHEL/Fedora** (Podman y est natif, supporté) | Votre équipe et vos outils sont déjà **tout Docker** (Compose, Desktop) |
| Vous voulez une **intégration systemd** propre (Quadlet) | Vous dépendez de **Docker Desktop** ou d'un écosystème spécifique |
| Vous préparez une migration vers **Kubernetes** (`kube play`) | Vous voulez le **chemin le plus balisé** pour débuter |
| Vous évitez les **questions de licence** de Docker Desktop en entreprise | |

> 📌 **À retenir** : images et `Dockerfile` étant **OCI**, le choix n'enferme pas : on migre de l'un à l'autre, et les deux **coexistent** sur une même machine (comme dans ce laboratoire). Docker a d'ailleurs **réduit l'écart** — il propose un **mode rootless** (chapitre 8) et, depuis Docker 29, le **magasin d'images containerd** ([chapitre 2](02_GestionAvanceeDesImages.md)). Podman reste devant sur l'absence de démon, le rootless par défaut, les pods et l'intégration Kubernetes ; Docker reste devant sur Swarm, Docker Desktop et la familiarité des équipes.

---

## Résumé

- **Podman** est un moteur de conteneurs **OCI** compatible Docker (CLI, images, `Dockerfile`, API), mais **sans démon** et **rootless par défaut**. Il s'accompagne de **Buildah** (construction) et **Skopeo** (transfert d'images).
- **Sans démon** : `podman run` crée le conteneur par *fork/exec* et rend la main ; un **`conmon`** surveille chaque conteneur (rattaché à PID 1/systemd, appartenant à l'utilisateur). Pas de point unique de défaillance, mais **pas de redémarrage au boot** sans systemd.
- **Rootless** : via les espaces de noms d'utilisateur et `subuid`/`subgid`, « root » dans le conteneur = votre UID non privilégié sur l'hôte. Plus sûr ; limites : ports < 1024 interdits, `fuse-overlayfs`, réseau en espace utilisateur.
- **Pods** : groupe de conteneurs partageant le réseau, avec un **conteneur d'infra** (comme le *pause* de Kubernetes). **`podman kube play`/`generate`** exécute et produit des **manifestes Kubernetes** — un banc d'essai K8s local. `podman-compose` lit un `compose.yaml`.
- **Quadlet** : décrire un conteneur en fichier `.container`, que systemd transforme en **service** (`systemctl`, `journalctl`, redémarrage au boot avec `linger`). Remplace `podman generate systemd` (déprécié).
- **Choix** : Podman pour le rootless/sans démon, RHEL, systemd, la route vers Kubernetes et les questions de licence ; Docker pour Swarm, Docker Desktop et la familiarité. Les deux sont **OCI** et **coexistent** ; Docker a réduit l'écart (rootless, magasin containerd en Docker 29).

---

## Glossaire

| Terme | Définition |
|---|---|
| **Buildah** | Outil de construction d'images OCI (ce que fait `podman build`) |
| **conmon** (*container monitor*) | Petit processus qui surveille un conteneur Podman (sortie, code de sortie, rattachement) |
| **crun / runc** | Moteurs d'exécution OCI bas niveau qui créent réellement le conteneur |
| **Infra container** | Conteneur invisible d'un pod qui détient l'espace réseau (équivalent du *pause* Kubernetes) |
| **netavark / aardvark-dns** | Pile réseau et DNS de Podman |
| **OCI** (*Open Container Initiative*) | Standards d'images et d'exécution communs à Docker et Podman |
| **pasta / slirp4netns** | Réseau rootless en espace utilisateur |
| **Pod** | Groupe de conteneurs partageant réseau (et IPC/PID) |
| **Podman** | Moteur de conteneurs sans démon, rootless par défaut |
| **Quadlet** | Génération d'unités systemd à partir de fichiers `.container`, `.pod`, `.kube`… |
| **Rootless** | Exécution de conteneurs sans privilège root, via les espaces de noms d'utilisateur |
| **Skopeo** | Outil d'inspection et de copie d'images entre registres |
| **`subuid` / `subgid`** | Plages d'UID/GID déléguées à un utilisateur pour le rootless |
| **User namespace** | Espace de noms qui projette les UID du conteneur vers des UID de l'hôte |

---

## Travaux pratiques

> Prérequis : **`worker2`**, où Podman et `podman-compose` sont installés par le provisionnement (en plus de Docker). Fichiers dans `~/demos/avance/14/` ; images `alpine:3.22` et `nginx:1.28-alpine` pré-tirées dans le magasin rootless de `vagrant`.
>
> Solutions : [Exercices/14_Podman.md](Exercices/14_Podman.md)

### TP 1 — Sans démon et rootless

1. Sur `worker2`, affichez la version de Podman et `podman info` (rootless, magasin). Où est stocké le magasin d'images ?
2. Lancez `podman run --rm alpine:3.22 sleep 60 &`, puis listez les processus `conmon` et `sleep` de l'hôte. Qui en est le propriétaire ? Y a-t-il un démon ?
3. Dans un conteneur, affichez `id`. Comparez avec `/etc/subuid`. Expliquez le mappage.
4. Essayez de publier le port 80 (`-p 80:80`). Que se passe-t-il ? Pourquoi ? Donnez deux solutions.

### TP 2 — Pods

1. Créez un pod `tp2` publiant le port 8081 vers 80. Lancez-y un `nginx`.
2. Lancez un second conteneur **dans le même pod** et joignez le nginx par `localhost`. Pourquoi est-ce possible ?
3. Listez les conteneurs du pod. Quel est ce conteneur supplémentaire ? À quoi sert-il ? Quel objet Kubernetes rappelle-t-il ?
4. Supprimez le pod en une commande.

### TP 3 — Manifeste Kubernetes et Compose

1. Écrivez (ou utilisez `~/demos/avance/14/web.yaml`) un manifeste `Pod` Kubernetes avec un nginx exposé sur 8082. Lancez-le avec `podman kube play`. Vérifiez avec `curl`.
2. Exportez un pod existant en YAML Kubernetes avec `podman kube generate`. En quoi est-ce utile pour préparer le chapitre 15 ?
3. Lancez le `compose.yaml` fourni avec `podman-compose`. Vérifiez, puis arrêtez.

### TP 4 — Quadlet (systemd)

1. Créez `~/.config/containers/systemd/tp4.container` décrivant un nginx publié sur 8085. Rechargez systemd et démarrez le service.
2. Vérifiez avec `curl` et `systemctl --user status`. Où est l'unité « générée » ?
3. Que faut-il pour qu'un service **rootless** démarre au **boot**, sans session ouverte ?
4. Arrêtez le service et supprimez le fichier Quadlet.

### TP 5 — Docker ou Podman ?

1. Dressez un tableau des différences entre un conteneur Docker (sur `manager1`) et un conteneur Podman rootless (sur `worker2`) : propriétaire des processus, démon, redémarrage au boot, port < 1024.
2. Un conteneur avec `restart: always` : revient-il au reboot sous Docker ? Sous Podman rootless ? Que faut-il dans ce dernier cas ?
3. Pour l'application « boutique » du [chapitre 4](04_PatternsDArchitecture.md), citez un argument en faveur de Podman et un en faveur de Docker.

---

➡️ **Chapitre suivant** : [15. Kubernetes](15_Kubernetes.md)
