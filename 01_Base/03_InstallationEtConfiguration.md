# Chapitre 3 — Installation et configuration

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - vérifier qu'une machine remplit les prérequis pour exécuter Docker ;
> - installer Docker Engine sur Linux depuis les dépôts officiels de Docker, et en maîtriser la version ;
> - connaître les possibilités et les conditions d'utilisation de Docker Desktop sous Windows et macOS ;
> - permettre à un utilisateur d'utiliser Docker sans `sudo`, en connaissant les risques associés ;
> - configurer le daemon avec le fichier `daemon.json` ;
> - gérer le service Docker avec systemd ;
> - vérifier le bon fonctionnement d'une installation.

---

## Sommaire

- [3.1. Installation](#31-installation)
  - [3.1.1. Prérequis système](#311-prérequis-système)
  - [3.1.2. Installation sur Linux (dépôts officiels)](#312-installation-sur-linux-dépôts-officiels)
  - [3.1.3. Docker Desktop (Windows / macOS)](#313-docker-desktop-windows--macos)
- [3.2. Configuration](#32-configuration)
  - [3.2.1. Ajout de l'utilisateur au groupe `docker`](#321-ajout-de-lutilisateur-au-groupe-docker)
  - [3.2.2. Fichier `daemon.json`](#322-fichier-daemonjson)
  - [3.2.3. Démarrage et activation du service](#323-démarrage-et-activation-du-service)
- [3.3. Vérification](#33-vérification)
  - [3.3.1. `docker version` et `docker info`](#331-docker-version-et-docker-info)
  - [3.3.2. Premier conteneur : `hello-world`](#332-premier-conteneur--hello-world)
  - [Problèmes fréquents à l'installation](#problèmes-fréquents-à-linstallation)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 3.1. Installation

### 3.1.1. Prérequis système

#### Quelle édition de Docker installer ?

| Environnement | Ce qu'on installe |
|---|---|
| **Serveur Linux** (production, préproduction, CI) | **Docker Engine** (paquet `docker-ce`), depuis les dépôts officiels de Docker |
| **Poste de travail Linux** | Docker Engine, ou Docker Desktop pour Linux |
| **Poste de travail Windows ou macOS** | **Docker Desktop** (qui embarque Docker Engine dans une VM Linux), ou une alternative |

> 📌 **À retenir** : sur un **serveur**, on installe **Docker Engine**. Docker Desktop est un outil de **poste de travail**.

#### Système d'exploitation

Docker Engine fonctionne sur **Linux 64 bits**. Docker publie des paquets pour les principales distributions, dans leurs **versions maintenues** :

| Distribution | Versions (au moment de la rédaction) | Gestionnaire de paquets |
|---|---|---|
| **Debian** | 12 (Bookworm), 13 (Trixie) | `apt` |
| **Ubuntu** | 22.04 LTS, 24.04 LTS et versions intermédiaires récentes | `apt` |
| **RHEL** / Rocky / AlmaLinux | 8, 9, 10 | `dnf` |
| **Fedora** | Les deux dernières versions | `dnf` |
| **CentOS Stream** | 9, 10 | `dnf` |
| **Raspberry Pi OS** | Version 64 bits | `apt` |

> 💡 La liste exacte évolue avec les cycles de vie des distributions : vérifiez-la dans la documentation officielle (`docs.docker.com/engine/install/`). Une distribution en fin de vie ne reçoit plus de nouvelles versions de Docker.

#### Architecture du processeur

| Architecture | Nom Docker | Exemples |
|---|---|---|
| x86 64 bits | `amd64` (`x86_64`) | Serveurs et PC classiques |
| ARM 64 bits | `arm64` (`aarch64`) | Raspberry Pi 4/5 en 64 bits, serveurs Ampere, AWS Graviton |
| ARM 32 bits | `armhf` | Anciens Raspberry Pi (support en voie d'abandon) |
| IBM Power, IBM Z | `ppc64le`, `s390x` | Serveurs IBM |

```bash
uname -m                    # x86_64, aarch64…
dpkg --print-architecture   # amd64, arm64… (Debian/Ubuntu)
```

#### Noyau et fonctionnalités du système

| Prérequis | Pourquoi | Vérification |
|---|---|---|
| **Noyau récent** | Namespaces, cgroups, OverlayFS. En pratique, le noyau fourni par une distribution maintenue convient toujours. | `uname -r` |
| **cgroups v2** (recommandé) | Limitation des ressources (voir chapitre 1). | `stat -fc %T /sys/fs/cgroup/` → `cgroup2fs` |
| **OverlayFS** | Driver de stockage `overlay2` (empilement des couches). | `grep overlay /proc/filesystems` |
| **Système de fichiers** de `/var/lib/docker` | `ext4` ou `xfs` (avec `ftype=1`) sont recommandés. | `df -T /var/lib` |
| **iptables / nftables** | Réseau des conteneurs, NAT, publication de ports. | `iptables --version` |
| **systemd** | Gestion du service. | `systemctl --version` |

#### Ressources matérielles

Docker n'impose pas de minimum strict : tout dépend des conteneurs qu'on y exécute. Ordres de grandeur :

| Ressource | Formation / test | Production |
|---|---|---|
| **CPU** | 2 vCPU | Selon la charge |
| **Mémoire** | 2 à 4 Go | Selon la charge, avec une marge pour l'OS |
| **Disque** | 20 Go libres | Partition ou disque **dédié** pour `/var/lib/docker`, surveillé |

> ⚠️ `/var/lib/docker` grossit avec les images, les conteneurs arrêtés, les volumes, les logs et le cache de build. Un disque plein est l'une des causes de panne les plus fréquentes (voir chapitre 9). En production, on place idéalement ce répertoire sur une **partition dédiée**.

#### Paquets en conflit

Les distributions proposent leurs propres paquets Docker (`docker.io` sous Debian/Ubuntu, `podman-docker` qui fournit une commande `docker` émulée par Podman…). Ils **entrent en conflit** avec les paquets officiels de Docker et doivent être désinstallés avant :

| Paquet | Origine |
|---|---|
| `docker.io` | Paquet Docker de Debian/Ubuntu |
| `docker-compose` | Compose v1 (obsolète) |
| `docker-doc` | Documentation du paquet de la distribution |
| `podman-docker` | Commande `docker` émulée par Podman |
| `containerd`, `runc` | Versions de la distribution (Docker fournit `containerd.io`, qui contient les deux) |

#### Pare-feu

> ⚠️ **Docker modifie lui-même les règles du pare-feu** (iptables/nftables) pour le réseau des conteneurs et la publication des ports. Conséquence importante : **un port publié avec `-p` est accessible depuis l'extérieur, même si UFW ou firewalld semblent le bloquer**, car les règles de Docker sont évaluées avant celles de ces outils. On y revient au chapitre 7 ; deux réflexes en attendant :
> - publier les ports internes uniquement sur la boucle locale : `-p 127.0.0.1:8080:80` ;
> - filtrer le trafic vers les conteneurs dans la chaîne iptables **`DOCKER-USER`**, prévue à cet effet.

---

### 3.1.2. Installation sur Linux (dépôts officiels)

#### Les méthodes d'installation

| Méthode | Version obtenue | Mises à jour | Usage |
|---|---|---|---|
| **Dépôt officiel de Docker** (`download.docker.com`) | Récente | Via `apt`/`dnf` | ✅ **Recommandée**, y compris en production |
| **Paquets de la distribution** (`docker.io`) | Souvent plus ancienne, correctifs de la distribution | Via `apt` | Acceptable, mais en retard et sans les plugins récents |
| **Script de commodité** (`get.docker.com`) | La plus récente | Via `apt`/`dnf` ensuite | Tests et laboratoires uniquement : pas de contrôle de la version, exécute un script téléchargé en root |
| **Binaires statiques** | Au choix | Manuelles | Cas particuliers (système sans gestionnaire de paquets) |
| **Paquets `.deb`/`.rpm` téléchargés** | Au choix | Manuelles | Machines sans accès Internet |

Les paquets du dépôt officiel :

| Paquet | Contenu |
|---|---|
| `docker-ce` | Le daemon `dockerd` (*Community Edition*) |
| `docker-ce-cli` | Le client `docker` |
| `containerd.io` | `containerd` et `runc` |
| `docker-buildx-plugin` | Le plugin `docker buildx` (BuildKit) |
| `docker-compose-plugin` | Le plugin `docker compose` (Compose v2 et versions suivantes ; l'ancienne commande `docker-compose` v1 est obsolète) |
| `docker-ce-rootless-extras` | Outils du mode rootless (formation avancée), installé comme dépendance recommandée |

#### Installation sur Debian

**1. Désinstaller les paquets en conflit**

```bash
for pkg in docker.io docker-doc docker-compose podman-docker containerd runc; do
  sudo apt-get remove -y $pkg
done
```

> 💡 `apt-get` peut indiquer qu'aucun de ces paquets n'est installé : c'est normal sur un système neuf. Les images, conteneurs et volumes éventuellement présents dans `/var/lib/docker/` ne sont **pas** supprimés par cette commande.

**2. Ajouter la clé GPG et le dépôt de Docker**

```bash
# Outils nécessaires
sudo apt-get update
sudo apt-get install -y ca-certificates curl

# Clé GPG qui signe les paquets de Docker
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

# Déclaration du dépôt (format deb822)
sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt-get update
```

| Élément | Rôle |
|---|---|
| `/etc/apt/keyrings/docker.asc` | Clé publique de Docker. `apt` vérifie avec elle la signature des paquets : un paquet altéré est refusé. |
| `Suites: $VERSION_CODENAME` | Nom de code de la version de Debian (`bookworm`, `trixie`), lu dans `/etc/os-release`. |
| `Components: stable` | Canal des versions stables. Il existe aussi `test` (préversions), à éviter. |
| `Signed-By:` | Limite la confiance accordée à cette clé à ce seul dépôt. |

> 💡 On rencontre aussi l'ancien format sur une ligne, dans `/etc/apt/sources.list.d/docker.list` :
> ```
> deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian trixie stable
> ```
> Les deux formats sont équivalents. **N'en gardez qu'un seul**, sinon `apt` signale un dépôt configuré plusieurs fois.

**3. Installer les paquets**

```bash
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Sous Debian et Ubuntu, le service est **démarré et activé automatiquement** après l'installation.

**4. Vérifier**

```bash
sudo docker run --rm hello-world
```

#### Installation sur Ubuntu

La procédure est identique, en remplaçant `debian` par `ubuntu` dans l'URL et le nom de code :

```bash
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

> 💡 Pour les dérivées d'Ubuntu (Linux Mint, Pop!_OS…), `UBUNTU_CODENAME` donne le nom de code de la version d'Ubuntu sur laquelle elles reposent.

#### Installation sur RHEL, Rocky Linux, AlmaLinux, Fedora

```bash
# Désinstaller les paquets en conflit (Podman et Buildah sont souvent présents)
sudo dnf remove -y docker docker-client docker-client-latest docker-common docker-latest \
  docker-latest-logrotate docker-logrotate docker-engine podman runc

# Ajouter le dépôt
sudo dnf -y install dnf-plugins-core
sudo dnf config-manager --add-repo https://download.docker.com/linux/rhel/docker-ce.repo
#   Fedora (dnf5) :
#   sudo dnf config-manager addrepo --from-repofile=https://download.docker.com/linux/fedora/docker-ce.repo

# Installer
sudo dnf install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# Contrairement à Debian/Ubuntu, le service n'est PAS démarré automatiquement
sudo systemctl enable --now docker
```

> 💡 À l'installation, `dnf` demande d'accepter la clé GPG de Docker : vérifiez que son empreinte correspond à celle publiée dans la documentation officielle.

#### Installer une version précise

En production, on **maîtrise la version** de Docker installée : la même sur tous les serveurs, mise à jour de façon planifiée et testée.

```bash
# Versions disponibles (Debian/Ubuntu)
apt-cache madison docker-ce | head -n 5
```

```
 docker-ce | 5:29.9.0-1~debian.13~trixie | https://download.docker.com/linux/debian trixie/stable amd64 Packages
 docker-ce | 5:29.8.1-1~debian.13~trixie | https://download.docker.com/linux/debian trixie/stable amd64 Packages
 docker-ce | 5:29.8.0-1~debian.13~trixie | https://download.docker.com/linux/debian trixie/stable amd64 Packages
...
```

```bash
VERSION_STRING=5:29.8.1-1~debian.13~trixie
sudo apt-get install -y docker-ce=$VERSION_STRING docker-ce-cli=$VERSION_STRING \
  containerd.io docker-buildx-plugin docker-compose-plugin

# Empêcher la mise à jour automatique de ces paquets par "apt upgrade"
sudo apt-mark hold docker-ce docker-ce-cli

# Lever le blocage, le jour où l'on décide de mettre à jour
sudo apt-mark unhold docker-ce docker-ce-cli
```

Sur RHEL/Fedora :

```bash
dnf list docker-ce --showduplicates | sort -r
sudo dnf install -y docker-ce-3:29.8.1-1.el9 docker-ce-cli-1:29.8.1-1.el9 containerd.io
```

> 💡 **Versions de Docker Engine** : elles sont numérotées `MAJEURE.MINEURE.CORRECTIF` (ex. `29.9.0`). Une nouvelle version majeure ou mineure sort régulièrement ; seules les versions récentes reçoivent des correctifs. Lisez les **notes de version** (*release notes*) avant chaque mise à jour : elles signalent les changements de comportement et les fonctionnalités dépréciées.

#### Mettre à jour Docker

```bash
sudo apt-get update
sudo apt-get install --only-upgrade docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

> ⚠️ La mise à jour **redémarre le daemon** : par défaut, les conteneurs en cours d'exécution sont arrêtés, puis redémarrés seulement s'ils ont une politique de redémarrage (`--restart`). L'option `live-restore` (voir [3.2.2](#322-fichier-daemonjson)) permet de les garder en fonctionnement pendant le redémarrage du daemon. Sur un cluster, on met à jour les nœuds **un par un**.

#### Le script de commodité

```bash
# Pour un laboratoire uniquement : lire le script AVANT de l'exécuter
curl -fsSL https://get.docker.com -o get-docker.sh
less get-docker.sh
sudo sh get-docker.sh --dry-run    # Affiche les étapes sans rien exécuter
sudo sh get-docker.sh
```

> ⚠️ Ne l'utilisez pas en production : il installe la dernière version sans permettre de la choisir, et l'exécution d'un script téléchargé avec les droits root est une mauvaise pratique de sécurité.

#### Désinstaller Docker

```bash
# Désinstaller les paquets
sudo apt-get purge -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin \
  docker-compose-plugin docker-ce-rootless-extras

# Les images, conteneurs, volumes et la configuration ne sont PAS supprimés.
# Pour tout effacer (irréversible) :
sudo rm -rf /var/lib/docker /var/lib/containerd /etc/docker

# Supprimer le dépôt et la clé
sudo rm /etc/apt/sources.list.d/docker.sources /etc/apt/keyrings/docker.asc
```

---

### 3.1.3. Docker Desktop (Windows / macOS)

#### Principe

Les conteneurs Linux ont besoin d'un **noyau Linux** (voir chapitre 1). Sous Windows et macOS, **Docker Desktop** fait donc tourner Docker Engine dans une **machine virtuelle Linux légère**, gérée automatiquement et invisible pour l'utilisateur.

```
   ┌─────────────────────────────────────────────────────────────┐
   │                 Windows / macOS (hôte)                      │
   │                                                             │
   │  ┌──────────────────┐   ┌────────────────────────────────┐  │
   │  │  Docker Desktop  │   │        VM Linux légère         │  │
   │  │  (interface,     │   │                                │  │
   │  │   client docker, │──▶│  dockerd · containerd · runc   │  │
   │  │   compose…)      │   │  ┌──────────┐  ┌──────────┐    │  │
   │  └──────────────────┘   │  │Conteneur │  │Conteneur │    │  │
   │                         │  └──────────┘  └──────────┘    │  │
   │                         └────────────────────────────────┘  │
   │       WSL 2 / Hyper-V (Windows) — Virtualization.framework  │
   │                         (macOS)                             │
   └─────────────────────────────────────────────────────────────┘
```

Docker Desktop fournit :

- Docker Engine, le client `docker`, **Compose**, **Buildx** ;
- une **interface graphique** (conteneurs, images, volumes, logs…) ;
- un **cluster Kubernetes** local optionnel ;
- des **extensions** ;
- le **partage de fichiers** entre l'hôte et les conteneurs, et la redirection des ports publiés vers `localhost` ;
- des outils comme **Docker Scout** (analyse de vulnérabilités).

> 💡 **Docker Desktop existe aussi pour Linux.** Il fait alors, lui aussi, tourner Docker Engine dans une VM. Il peut cohabiter avec un Docker Engine installé nativement : on passe de l'un à l'autre avec les **contextes** (`docker context use desktop-linux` / `default`).

#### Windows

**Prérequis** :

- Windows 10 ou 11, 64 bits, dans une version encore supportée par Microsoft ;
- **virtualisation matérielle activée** dans le BIOS/UEFI (Intel VT-x / AMD-V) ;
- **WSL 2** (*Windows Subsystem for Linux*) : moteur recommandé. Hyper-V est l'alternative (éditions Pro/Entreprise) ;
- au moins 4 Go de RAM (8 Go ou plus en pratique).

**Installation** :

```powershell
# Dans un PowerShell administrateur : installer ou mettre à jour WSL 2
wsl --install
wsl --update
wsl --status
```

1. Télécharger l'installeur depuis `docs.docker.com/desktop/` (ou `winget install Docker.DockerDesktop`).
2. Lancer l'installeur, cocher **Use WSL 2 instead of Hyper-V**.
3. Redémarrer la session si demandé, puis lancer Docker Desktop et accepter les conditions d'utilisation.
4. Dans un terminal (PowerShell ou distribution WSL) : `docker run --rm hello-world`.

> 💡 **Conteneurs Windows** : Docker Desktop peut aussi exécuter des conteneurs **Windows** (clic droit sur l'icône → *Switch to Windows containers*). Ils utilisent le noyau Windows et des images spécifiques (`mcr.microsoft.com/windows/…`). Cette formation ne traite que des conteneurs Linux.

> 💡 **Bonne pratique sous Windows** : stocker les projets **dans le système de fichiers de la distribution WSL** (`\\wsl$\Ubuntu\home\…`) et non sur `C:\`. Les accès disque depuis les conteneurs y sont beaucoup plus rapides.

#### macOS

**Prérequis** :

- une version de macOS récente (Docker Desktop supporte la version actuelle et les deux précédentes) ;
- processeur **Apple Silicon** (M1, M2, M3…) ou **Intel** : téléchargez l'installeur correspondant ;
- au moins 4 Go de RAM.

**Installation** :

1. Télécharger le fichier `Docker.dmg` adapté au processeur (ou `brew install --cask docker`).
2. Glisser **Docker** dans **Applications**, puis le lancer.
3. Accepter les conditions et autoriser les composants demandés.
4. Dans le Terminal : `docker run --rm hello-world`.

> ⚠️ **Mac Apple Silicon** : la VM est en architecture `arm64`. Les images `amd64` uniquement fonctionnent via une **émulation** (Rosetta 2 ou QEMU), plus lente et parfois instable. Privilégiez les images multi-architectures, et utilisez `--platform linux/amd64` seulement si nécessaire.

#### Réglages importants

Dans **Settings** (roue crantée) :

| Réglage | Rôle |
|---|---|
| **Resources** | CPU, mémoire, swap et taille de disque alloués à la VM. |
| **Resources → File sharing** | Répertoires de l'hôte montables dans les conteneurs (macOS). |
| **Resources → WSL integration** | Distributions WSL dans lesquelles la commande `docker` est disponible (Windows). |
| **Docker Engine** | Édition du `daemon.json` de la VM (voir [3.2.2](#322-fichier-daemonjson)). |
| **Kubernetes** | Activation d'un cluster Kubernetes local. |
| **Software updates** | Mises à jour de Docker Desktop. |

#### Licence

> ⚠️ **Docker Desktop n'est pas gratuit pour tout le monde.** Il est gratuit pour un usage personnel, l'enseignement, les projets open source non commerciaux et les **petites entreprises** (moins de 250 employés **et** moins de 10 millions de dollars de chiffre d'affaires annuel). Au-delà, un **abonnement payant** (Pro, Team ou Business) est obligatoire. Vérifiez les conditions en vigueur sur le site de Docker. **Docker Engine**, lui, est **open source et gratuit** dans tous les cas.

#### Alternatives à Docker Desktop

| Outil | Plateforme | Particularité |
|---|---|---|
| **Docker Engine dans WSL 2** | Windows | Installation de Docker Engine directement dans une distribution WSL (procédure Linux classique), sans interface graphique. |
| **Rancher Desktop** | Windows, macOS, Linux | Open source ; moteur `dockerd` ou `containerd`, Kubernetes intégré. |
| **Podman Desktop** | Windows, macOS, Linux | Open source ; basé sur Podman, compatible avec la ligne de commande Docker. |
| **Colima** | macOS, Linux | Open source, en ligne de commande, léger. |
| **OrbStack** | macOS | Rapide et léger, payant pour un usage professionnel. |

---

## 3.2. Configuration

### 3.2.1. Ajout de l'utilisateur au groupe `docker`

#### Le problème

Après l'installation, seul **root** peut utiliser Docker :

```bash
docker ps
# permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

> 📌 **Ce qui a changé avec Docker 29** : le message est devenu `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock`. Jusqu'à Docker 28, il se lisait `permission denied while trying to connect to the Docker daemon socket at unix:///var/run/docker.sock`. La cause et la solution sont identiques.

Le socket `/var/run/docker.sock` appartient à `root` et au groupe `docker`, avec les droits `rw-rw----` (voir chapitre 2). Trois solutions :

| Solution | Commande | Remarque |
|---|---|---|
| Utiliser `sudo` | `sudo docker ps` | Chaque commande est tracée par `sudo` ; fastidieux au quotidien. |
| **Ajouter l'utilisateur au groupe `docker`** | `sudo usermod -aG docker $USER` | Pratique, mais **équivaut à donner les droits root**. |
| Docker **rootless** | — | Le daemon tourne sans privilèges root. Le plus sûr (formation avancée). |

#### Ajout au groupe

```bash
# Le groupe "docker" est créé à l'installation ; le créer s'il n'existe pas
sudo groupadd docker 2>/dev/null

# Ajouter l'utilisateur courant au groupe (-a : ajouter, sans retirer les autres groupes)
sudo usermod -aG docker $USER
```

> ⚠️ N'oubliez pas l'option **`-a`** : `usermod -G docker` sans `-a` **remplace** tous les groupes secondaires de l'utilisateur (il perdrait par exemple le groupe `sudo`).

**L'appartenance aux groupes n'est lue qu'à l'ouverture de session.** Après l'ajout, il faut :

- **se déconnecter puis se reconnecter** (ou redémarrer la session SSH) — méthode recommandée ;
- ou, pour le terminal courant uniquement : `newgrp docker`.

```bash
id                 # Le groupe docker doit apparaître dans la liste
docker ps          # Fonctionne sans sudo
```

> 💡 Si Docker a été utilisé avec `sudo` avant l'ajout au groupe, le répertoire `~/.docker` peut appartenir à root, ce qui provoque l'erreur `WARNING: Error loading config file: /home/user/.docker/config.json: permission denied`. Correction :
> ```bash
> sudo chown -R "$USER":"$USER" ~/.docker
> ```

#### Pourquoi le groupe `docker` équivaut à root

Un membre du groupe `docker` peut demander au daemon, qui tourne en root, de lancer un conteneur montant n'importe quel répertoire de l'hôte :

```bash
# Lire un fichier réservé à root, sans sudo
docker run --rm -v /etc/shadow:/shadow:ro alpine head -n 3 /shadow

# Obtenir un shell root sur l'ensemble du système de fichiers de l'hôte
docker run --rm -it -v /:/hote alpine chroot /hote sh
```

> ⚠️ **N'ajoutez au groupe `docker` que des utilisateurs à qui vous confieriez le mot de passe root.** Sur un serveur partagé ou de production, préférez `sudo` (traçabilité) ou le mode rootless. Les actions effectuées via Docker ne laissent par ailleurs aucune trace dans les journaux de `sudo`.

---

### 3.2.2. Fichier `daemon.json`

#### Principe

Le daemon `dockerd` se configure de deux façons :

- par des **options en ligne de commande** (`dockerd --log-level debug …`), définies dans l'unité systemd ;
- par le fichier **`/etc/docker/daemon.json`** — **méthode recommandée**.

| Emplacement | Contexte |
|---|---|
| `/etc/docker/daemon.json` | Docker Engine (installation classique) |
| `~/.config/docker/daemon.json` | Docker en mode rootless |
| Settings → Docker Engine | Docker Desktop |

Le fichier **n'existe pas par défaut** : Docker utilise alors ses valeurs par défaut. On le crée au besoin.

> ⚠️ Une même option **ne doit pas être définie à la fois** dans `daemon.json` et en ligne de commande, sinon le daemon **refuse de démarrer** : `the following directives are specified both as a flag and in the configuration file: hosts: ...`. Le cas typique est `hosts` : l'unité systemd passe déjà `-H fd://`.

#### Exemple de configuration commentée

Le format JSON **n'accepte pas les commentaires** : ils sont donnés ici dans le tableau qui suit.

```json
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  },
  "data-root": "/var/lib/docker",
  "live-restore": true,
  "default-address-pools": [
    { "base": "10.200.0.0/16", "size": 24 }
  ],
  "dns": ["192.168.1.1", "1.1.1.1"],
  "registry-mirrors": ["https://mirror.gcr.io"],
  "ip": "127.0.0.1",
  "log-level": "info"
}
```

#### Options les plus utiles

**Journaux des conteneurs**

| Option | Exemple | Rôle |
|---|---|---|
| `log-driver` | `"json-file"` (défaut), `"local"`, `"journald"`, `"syslog"`… | Où sont stockés les logs des conteneurs (`stdout`/`stderr`). |
| `log-opts` | `{"max-size": "10m", "max-file": "3"}` | Options du driver : ici, **rotation** des logs, au plus 3 fichiers de 10 Mo par conteneur. |

> ⚠️ **Par défaut, les logs `json-file` ne sont jamais tournés** : un conteneur bavard peut remplir le disque. Configurer `max-size` et `max-file` (ou utiliser le driver `local`, qui tourne les logs par défaut) est l'un des premiers réglages à faire sur un serveur. Ces options ne s'appliquent qu'aux conteneurs **créés après** la modification.

**Stockage**

| Option | Exemple | Rôle |
|---|---|---|
| `data-root` | `"/srv/docker"` | Emplacement des données de Docker (par défaut `/var/lib/docker`). Utile pour les placer sur un disque dédié. |
| `storage-driver` | `"overlay2"` | Driver de stockage des couches du **stockage classique**. **Jusqu'à Docker 28**, `overlay2` était le défaut : de nombreux exemples de `daemon.json` contiennent encore cette ligne, sans effet. **Depuis Docker 29**, les nouvelles installations utilisent le *containerd image store* (chapitre 2) : ne définissez pas cette option sans raison précise. |

> 💡 Pour **déplacer `data-root`** sur une machine existante : arrêter Docker, copier les données (`sudo rsync -aHAX /var/lib/docker/ /srv/docker/`), modifier `daemon.json`, redémarrer, vérifier, puis seulement supprimer l'ancien répertoire.

**Disponibilité**

| Option | Exemple | Rôle |
|---|---|---|
| `live-restore` | `true` | Les conteneurs **continuent de tourner** quand le daemon s'arrête ou redémarre (mise à jour, changement de configuration). Incompatible avec le mode Swarm. |
| `shutdown-timeout` | `15` | Délai (en secondes) accordé aux conteneurs pour s'arrêter proprement à l'arrêt du daemon. |

**Réseau**

| Option | Exemple | Rôle |
|---|---|---|
| `bip` | `"10.199.0.1/24"` | Adresse et sous-réseau du pont `docker0` (réseau `bridge` par défaut, `172.17.0.0/16` sinon). |
| `default-address-pools` | `[{"base": "10.200.0.0/16", "size": 24}]` | Plages d'adresses dans lesquelles Docker choisit les sous-réseaux des réseaux créés (`docker network create`, Compose). |
| `dns` | `["192.168.1.1"]` | Serveurs DNS utilisés par les conteneurs. |
| `ip` | `"127.0.0.1"` | Adresse de l'hôte utilisée par défaut pour les ports publiés (`0.0.0.0` par défaut, soit toutes les interfaces). Avec `127.0.0.1`, `-p 8080:80` n'est plus exposé à l'extérieur. |
| `iptables` | `true` | Laisser Docker gérer les règles du pare-feu. À ne désactiver qu'en connaissance de cause. |
| `ipv6` | `true` | Activer l'IPv6 sur le réseau `bridge` par défaut. |

> ⚠️ **Conflits d'adresses** : les plages par défaut de Docker (`172.17.0.0/16` à `172.31.0.0/16`, puis `192.168.0.0/16`) peuvent chevaucher celles du réseau de l'entreprise ou d'un VPN. Les machines concernées deviennent alors **injoignables** depuis l'hôte. Dans ce cas, on fixe `bip` et `default-address-pools` sur des plages libres. Voir chapitre 7.

**Registries**

| Option | Exemple | Rôle |
|---|---|---|
| `registry-mirrors` | `["https://mirror.gcr.io"]` | Miroirs (caches) de Docker Hub, interrogés en priorité. |
| `insecure-registries` | `["registry.local:5000"]` | Registries autorisés **sans TLS valide**. ⚠️ À réserver aux tests. |
| `max-concurrent-downloads` | `3` | Nombre de couches téléchargées en parallèle. |

**Sécurité**

| Option | Exemple | Rôle |
|---|---|---|
| `userns-remap` | `"default"` | Active le *user namespace remapping* : root dans un conteneur correspond à un utilisateur non privilégié sur l'hôte (formation avancée). |
| `no-new-privileges` | `true` | Interdit aux processus des conteneurs d'acquérir de nouveaux privilèges (binaires setuid). |
| `icc` | `false` | Interdit la communication entre conteneurs sur le réseau `bridge` par défaut. |

**Divers**

| Option | Exemple | Rôle |
|---|---|---|
| `log-level` | `"info"` | Niveau de détail des logs **du daemon** : `debug`, `info`, `warn`, `error`, `fatal`. |
| `debug` | `true` | Mode débogage du daemon. |
| `proxies` | `{"http-proxy": "...", "https-proxy": "...", "no-proxy": "..."}` | Proxy utilisé **par le daemon** (pour télécharger les images derrière un proxy d'entreprise). |
| `features` | `{"containerd-snapshotter": true}` | Activation ou désactivation de fonctionnalités : ici, le *containerd image store* (activé par défaut sur les nouvelles installations depuis Docker 29 ; `false` pour revenir au stockage classique). ⚠️ Changer de mode de stockage rend **invisibles** les images et conteneurs créés dans l'autre mode. |
| `metrics-addr` | `"127.0.0.1:9323"` | Expose des métriques au format Prometheus (formation avancée). |

La liste complète des options est dans la documentation de référence de `dockerd` (`docs.docker.com/reference/cli/dockerd/`).

#### Appliquer une modification

```bash
# 1. Éditer le fichier
sudo nano /etc/docker/daemon.json
sudo vim /etc/docker/daemon.json
sudoedit /etc/docker/daemon.json

# 2. Valider la syntaxe et les options AVANT de redémarrer
sudo dockerd --validate --config-file /etc/docker/daemon.json
# configuration OK

# 3a. Recharger (pour les options rechargeables à chaud)
sudo systemctl reload docker

# 3b. Ou redémarrer (pour toutes les autres options)
sudo systemctl restart docker

# 4. Vérifier
docker info
```

| Méthode | Effet | Options concernées (exemples) |
|---|---|---|
| `systemctl reload docker` | Envoie `SIGHUP` au daemon, qui relit sa configuration **sans redémarrer** ; les conteneurs ne sont pas affectés. ⚠️ Une option **retirée** du fichier n'est pas réinitialisée par un rechargement : il faut l'écrire explicitement (`"debug": false`) ou redémarrer. | `debug`, `live-restore`, `registry-mirrors`, `insecure-registries`, `max-concurrent-downloads`, `shutdown-timeout`, `labels` |
| `systemctl restart docker` | Arrête et redémarre le daemon. | Toutes les autres (`data-root`, `bip`, `log-driver`, `storage-driver`…) |

> ⚠️ **Une erreur dans `daemon.json` (une virgule en trop, une option inconnue) empêche le daemon de démarrer.** Validez toujours le fichier avant de redémarrer, et consultez `journalctl -u docker` en cas d'échec. Sur un serveur distant, une erreur peut rendre tous les services conteneurisés indisponibles.

#### La configuration du client : `~/.docker/config.json`

À ne pas confondre avec `daemon.json` : le **client** a son propre fichier de configuration, **par utilisateur**.

```json
{
  "auths": {
    "https://index.docker.io/v1/": {}
  },
  "credsStore": "pass",
  "currentContext": "default",
  "psFormat": "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}",
  "proxies": {
    "default": {
      "httpProxy": "http://proxy.entreprise.local:3128",
      "httpsProxy": "http://proxy.entreprise.local:3128",
      "noProxy": "localhost,127.0.0.1,.entreprise.local"
    }
  }
}
```

| Clé | Rôle |
|---|---|
| `auths`, `credsStore` | Identifiants des registries enregistrés par `docker login`, et outil de stockage sécurisé des mots de passe. |
| `currentContext` | Contexte Docker actif (voir chapitre 2). |
| `psFormat`, `imagesFormat` | Format d'affichage par défaut de `docker ps` et `docker images`. |
| `proxies` | Variables de proxy **injectées dans les conteneurs** et les builds (à ne pas confondre avec le proxy du daemon). |

> ⚠️ Sans `credsStore`, `docker login` enregistre les identifiants **encodés en base64** (et non chiffrés) dans `config.json`. Voir la gestion de l'authentification aux registries dans la formation avancée.

---

### 3.2.3. Démarrage et activation du service

#### Les unités systemd de Docker

| Unité | Rôle |
|---|---|
| `docker.service` | Le daemon `dockerd`. |
| `docker.socket` | Le socket `/var/run/docker.sock`. Permet l'**activation par socket** : le daemon est démarré automatiquement à la première connexion. |
| `containerd.service` | Le daemon `containerd`, dont `docker.service` dépend. |

#### Commandes de gestion

```bash
sudo systemctl start docker        # Démarrer
sudo systemctl stop docker         # Arrêter (le socket peut le relancer, voir ci-dessous)
sudo systemctl restart docker      # Redémarrer
sudo systemctl reload docker       # Recharger la configuration (SIGHUP)
systemctl status docker            # État, PID, dernières lignes de log

sudo systemctl enable docker       # Démarrage automatique au boot
sudo systemctl disable docker      # Pas de démarrage au boot
sudo systemctl enable --now docker # Activer ET démarrer immédiatement

systemctl is-active docker         # active / inactive
systemctl is-enabled docker        # enabled / disabled
```

> ⚠️ systemd limite le nombre de démarrages rapprochés d'un service : pour `docker.service`, **3 démarrages par minute** (`systemctl show docker -p StartLimitBurst -p StartLimitIntervalUSec`). Au-delà (redémarrages successifs pendant des tests, ou daemon qui plante en boucle), systemd refuse : `Job for docker.service failed because start of the service was attempted too often`. Réinitialiser le compteur avec `sudo systemctl reset-failed docker`, puis `sudo systemctl start docker`.

> 💡 `systemctl stop docker` affiche parfois : `Stopping 'docker.service', but its triggering units are still active: docker.socket`. Le daemon redémarrera dès qu'une commande `docker` se connectera au socket. Pour l'arrêter réellement : `sudo systemctl stop docker.service docker.socket`.

> 💡 Sous Debian/Ubuntu, le service est activé automatiquement à l'installation. Sous RHEL/Fedora, il faut le faire avec `systemctl enable --now docker`. Pensez aussi à `containerd` : `sudo systemctl enable --now containerd`.

#### Que deviennent les conteneurs ?

| Événement | Sans `live-restore` | Avec `live-restore: true` |
|---|---|---|
| Arrêt du daemon | Les conteneurs sont **arrêtés** | Les conteneurs **continuent de tourner** |
| Redémarrage du daemon | Seuls les conteneurs avec une politique `--restart` (`always`, `unless-stopped`, `on-failure`) sont redémarrés | Le daemon **retrouve** les conteneurs en cours d'exécution |
| Redémarrage de la machine | Seuls les conteneurs avec une politique `--restart` adaptée redémarrent au boot | Idem |

Les politiques de redémarrage sont détaillées au chapitre 4.

#### Journaux du daemon

```bash
journalctl -u docker                 # Tous les logs du daemon
journalctl -u docker -f              # En continu
journalctl -u docker --since today   # Depuis aujourd'hui
journalctl -u docker -p err          # Uniquement les erreurs
journalctl -u containerd -f          # Logs de containerd
```

#### Personnaliser l'unité systemd

On ne modifie **jamais** le fichier livré par le paquet (`/usr/lib/systemd/system/docker.service`) : il serait écrasé à la prochaine mise à jour. On crée une **surcharge** (*drop-in*) :

```bash
systemctl cat docker              # Afficher l'unité et ses surcharges éventuelles
sudo systemctl edit docker        # Crée /etc/systemd/system/docker.service.d/override.conf
```

Exemple : configurer le proxy du daemon par variables d'environnement (alternative à l'option `proxies` de `daemon.json`) :

```ini
[Service]
Environment="HTTP_PROXY=http://proxy.entreprise.local:3128"
Environment="HTTPS_PROXY=http://proxy.entreprise.local:3128"
Environment="NO_PROXY=localhost,127.0.0.1,.entreprise.local"
```

```bash
sudo systemctl daemon-reload      # Prendre en compte la modification de l'unité
sudo systemctl restart docker
systemctl show docker --property=Environment
```

---

## 3.3. Vérification

### 3.3.1. `docker version` et `docker info`

Ces deux commandes, découvertes au chapitre 2, sont les premières à lancer après une installation.

#### `docker version`

```bash
docker version
```

Elle répond à deux questions :

1. **Le client est-il installé ?** La section `Client` s'affiche.
2. **Le client parvient-il à joindre le daemon ?** La section `Server` s'affiche, avec les versions de l'Engine, de containerd et de runc.

| Résultat | Diagnostic |
|---|---|
| `Client` et `Server` affichés | ✅ Installation fonctionnelle |
| `Cannot connect to the Docker daemon … Is the docker daemon running?` | Le daemon est arrêté : `sudo systemctl start docker`, puis `journalctl -u docker` si le démarrage échoue |
| `permission denied while trying to connect to the docker API` (Docker 29) / `… to the Docker daemon socket` (jusqu'à Docker 28) | L'utilisateur n'a pas accès au socket : voir [3.2.1](#321-ajout-de-lutilisateur-au-groupe-docker) |
| `docker: command not found` | Le client n'est pas installé, ou absent du `PATH` |

#### `docker info`

```bash
docker info
```

Les informations à vérifier après une installation :

| Information | Valeur attendue |
|---|---|
| `Server Version` | La version installée |
| `Storage Driver` | `overlayfs` (avec `driver-type: io.containerd.snapshotter.v1`) sur une nouvelle installation de Docker 29 ou plus ; `overlay2` jusqu'à Docker 28 ou sur une installation mise à jour |
| `Logging Driver` | Celui configuré dans `daemon.json` (`json-file` par défaut) |
| `Cgroup Driver` / `Cgroup Version` | `systemd` / `2` |
| `Docker Root Dir` | `/var/lib/docker` ou la valeur de `data-root` |
| `Live Restore Enabled` | Selon `daemon.json` |
| `Registry Mirrors`, `Insecure Registries` | Selon `daemon.json` |
| `Plugins` (Client) | `buildx` et `compose` présents |
| `WARNING: …` (en fin de sortie) | Aucun, ou des avertissements compris et acceptés |

**Avertissements fréquents en fin de `docker info` :**

| Avertissement | Signification |
|---|---|
| `WARNING: No swap limit support` | Les limites de swap des conteneurs ne sont pas appliquées (cgroups v1 sans l'option du noyau adaptée). Sans gravité pour un poste de test. |
| `WARNING: bridge-nf-call-iptables is disabled` | Le trafic des ponts réseau ne passe pas par iptables. Souvent sans conséquence avec Docker seul. |
| `WARNING: API is accessible on http://0.0.0.0:2375 without encryption` | ⚠️ **Grave** : l'API est exposée sur le réseau sans authentification ; n'importe qui peut prendre le contrôle de la machine. |

```bash
# Extraire une information précise
docker info --format '{{.ServerVersion}} — {{.Driver}} — cgroups v{{.CgroupVersion}}'
docker info --format '{{json .RegistryConfig.Mirrors}}'
```

#### Vérifier les plugins

```bash
docker compose version     # Docker Compose version v2.x.x
docker buildx version      # github.com/docker/buildx v0.x.x ...
```

---

### 3.3.2. Premier conteneur : `hello-world`

#### Lancer le conteneur

```bash
docker run hello-world
```

```
Unable to find image 'hello-world:latest' locally
latest: Pulling from library/hello-world
17eec7bbc9d7: Pull complete
Digest: sha256:54e66cc1dd1fcb1c3c58bd8017914dbed8701e2d8c74d9262e26bd9cc1642d31
Status: Downloaded newer image for hello-world:latest

Hello from Docker!
This message shows that your installation appears to be working correctly.

To generate this message, Docker took the following steps:
 1. The Docker client contacted the Docker daemon.
 2. The Docker daemon pulled the "hello-world" image from the Docker Hub.
    (amd64)
 3. The Docker daemon created a new container from that image which runs the
    executable that produces the output you are currently reading.
 4. The Docker daemon streamed that output to the Docker client, which sent it
    to your terminal.

To try something more ambitious, you can run an Ubuntu container with:
 $ docker run -it ubuntu bash

Share images, automate workflows, and more with a free Docker ID:
 https://hub.docker.com/

For more examples and ideas, visit:
 https://docs.docker.com/get-started/
```

#### Ce que valide ce test

Le message décrit lui-même les étapes vues au chapitre 2 (« le cheminement d'un `docker run` ») :

| Étape | Ce qui est validé |
|---|---|
| `Unable to find image 'hello-world:latest' locally` | Le client joint le daemon ; le nom court a été complété avec le tag `latest`. |
| `Pulling from library/hello-world` … `Pull complete` | Le daemon accède à **Internet** et au **registry** Docker Hub ; DNS, proxy et certificats fonctionnent. |
| `(amd64)` | La bonne variante de l'image a été choisie pour l'architecture de la machine. |
| `Hello from Docker!` | containerd et runc ont **créé et exécuté** le conteneur ; la sortie est remontée jusqu'au terminal. |

L'image `hello-world` est minuscule (quelques ko) : elle ne contient qu'un petit programme compilé qui affiche ce texte, puis se termine.

#### Après l'exécution

```bash
# L'image est désormais présente localement
docker image ls hello-world

# Le conteneur existe toujours, à l'état "Exited (0)" : son programme est terminé
docker ps -a --filter ancestor=hello-world

# Un second lancement n'a plus besoin de télécharger l'image
docker run hello-world

# Nettoyage
docker container prune -f            # Supprime tous les conteneurs arrêtés
docker image rm hello-world
```

> 💡 Avec `docker run --rm hello-world`, le conteneur est **supprimé automatiquement** à la fin de son exécution.

#### Aller plus loin : deux tests complémentaires

```bash
# Un conteneur interactif : un shell Ubuntu (taper "exit" pour quitter)
docker run -it --rm ubuntu bash

# Un service réseau : un serveur web accessible sur le port 8080 de l'hôte
docker run -d --name test-web -p 8080:80 nginx
curl -s http://localhost:8080 | grep title
# <title>Welcome to nginx!</title>
docker rm -f test-web
```

Ces deux tests valident respectivement le **mode interactif** (terminal) et le **réseau** (publication de port, NAT).

---

### Problèmes fréquents à l'installation

| Symptôme | Cause probable | Solution |
|---|---|---|
| `permission denied … docker.sock` | Utilisateur hors du groupe `docker`, ou session non rouverte | `sudo usermod -aG docker $USER`, puis se reconnecter |
| `Cannot connect to the Docker daemon` | Daemon arrêté, ou n'arrivant pas à démarrer | `sudo systemctl start docker` ; `journalctl -u docker -e` |
| Le daemon ne démarre pas après une modification de configuration | Erreur dans `daemon.json`, ou option définie deux fois | `sudo dockerd --validate --config-file /etc/docker/daemon.json` |
| `NO_PUBKEY` / `The following signatures couldn't be verified` | Clé GPG absente ou illisible | Retélécharger la clé, vérifier `chmod a+r` |
| `Conflicts: docker.io` / erreurs de dépendances | Paquets de la distribution encore installés | Désinstaller les paquets en conflit |
| `Target … is configured multiple times` | Dépôt déclaré dans deux fichiers (`.list` et `.sources`) | Supprimer l'un des deux |
| `Error response from daemon: Get "https://registry-1.docker.io/v2/": …timeout` | Pas d'accès Internet, DNS, ou proxy d'entreprise | Vérifier la connectivité ; configurer le proxy **du daemon** |
| `x509: certificate signed by unknown authority` | Proxy d'entreprise qui inspecte le TLS | Ajouter le certificat de l'autorité de l'entreprise aux certificats du système, puis redémarrer Docker |
| `toomanyrequests: You have reached your pull rate limit` | Limite de téléchargement de Docker Hub | `docker login`, miroir de registry |
| Docker Desktop (Windows) : `WSL 2 installation is incomplete` | WSL 2 non installé ou non à jour | `wsl --install`, `wsl --update` |
| Docker Desktop : `Virtualization support not detected` | Virtualisation désactivée dans le BIOS | Activer Intel VT-x / AMD-V |

---

## Résumé

- Sur un **serveur Linux**, on installe **Docker Engine** ; **Docker Desktop** est destiné aux postes de travail Windows, macOS ou Linux, et fait tourner Docker Engine dans une VM.
- Prérequis : Linux 64 bits d'une distribution maintenue, cgroups v2, OverlayFS, un disque suffisant pour `/var/lib/docker`.
- La méthode recommandée est le **dépôt officiel de Docker** : désinstaller les paquets en conflit, ajouter la clé GPG et le dépôt, installer `docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin`, `docker-compose-plugin`.
- En production, on **fixe la version** (`apt-cache madison`, `apt-mark hold`) et on planifie les mises à jour.
- Docker Desktop est **payant** pour les entreprises de 250 employés ou plus, ou de plus de 10 M$ de chiffre d'affaires.
- `usermod -aG docker $USER` permet d'utiliser Docker sans `sudo`, mais **le groupe `docker` équivaut à root**.
- Le daemon se configure dans **`/etc/docker/daemon.json`** : rotation des logs, `data-root`, `live-restore`, plages d'adresses, miroirs, proxy… On **valide** le fichier (`dockerd --validate`) avant de **recharger** ou **redémarrer** le service.
- Le service se gère avec **systemd** (`docker.service`, `docker.socket`, `containerd.service`) ; ses logs avec `journalctl -u docker`.
- `docker version`, `docker info` et `docker run hello-world` valident l'installation de bout en bout.
- ⚠️ Les ports publiés par Docker **contournent UFW et firewalld**.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Activation par socket** | Mécanisme systemd qui démarre un service à la première connexion sur son socket (`docker.socket`). |
| **Clé GPG** | Clé cryptographique utilisée pour vérifier que les paquets proviennent bien de Docker et n'ont pas été modifiés. |
| **`daemon.json`** | Fichier de configuration du daemon Docker (`/etc/docker/daemon.json`). |
| **`data-root`** | Répertoire où Docker stocke ses données (par défaut `/var/lib/docker`). |
| **Docker CE** | *Community Edition* : l'édition open source et gratuite de Docker Engine. |
| **Docker Desktop** | Application de poste de travail qui embarque Docker Engine dans une VM, avec une interface graphique. |
| **Drop-in** | Fichier de surcharge d'une unité systemd (`/etc/systemd/system/<unité>.d/*.conf`). |
| **`json-file`** | Driver de logs par défaut de Docker : un fichier JSON par conteneur. |
| **`live-restore`** | Option du daemon qui maintient les conteneurs en fonctionnement pendant l'arrêt ou le redémarrage du daemon. |
| **Miroir de registry** | Registry qui sert de cache à Docker Hub. |
| **Rootless** | Mode d'exécution de Docker sans privilèges root (formation avancée). |
| **Rotation des logs** | Découpage des journaux en fichiers de taille limitée, en supprimant les plus anciens. |
| **systemd** | Système d'initialisation et gestionnaire de services de la plupart des distributions Linux. |
| **Unité systemd** | Fichier décrivant un service, un socket, etc. géré par systemd. |
| **WSL 2** | *Windows Subsystem for Linux* : exécute un vrai noyau Linux dans une VM légère sous Windows ; moteur recommandé de Docker Desktop sous Windows. |

---

## Travaux pratiques

> Prérequis : une machine virtuelle Debian 13 (ou Ubuntu 24.04) **sans Docker**, avec un accès `sudo` et un accès Internet. Prenez un **snapshot** de la VM avant de commencer, pour pouvoir recommencer l'installation.
>
> Solutions : [Exercices/03_InstallationEtConfiguration.md](Exercices/03_InstallationEtConfiguration.md)

### TP 1 — Vérifier les prérequis

1. Relevez la distribution et sa version, l'architecture du processeur et la version du noyau.
2. Vérifiez que les cgroups v2 et OverlayFS sont disponibles.
3. Relevez le système de fichiers et l'espace libre de la partition qui contiendra `/var/lib/docker`.
4. Vérifiez qu'aucun paquet en conflit n'est installé.

### TP 2 — Installer Docker Engine depuis le dépôt officiel

1. Ajoutez la clé GPG et le dépôt officiel de Docker.
2. Listez les versions de `docker-ce` disponibles.
3. Installez **l'avant-dernière** version disponible de `docker-ce` et `docker-ce-cli`, avec `containerd.io` et les plugins Buildx et Compose.
4. Bloquez la mise à jour de `docker-ce` et `docker-ce-cli`, puis vérifiez que `apt upgrade` ne les met pas à jour.
5. Vérifiez que le service est démarré et activé au boot, et lancez `hello-world` avec `sudo`.
6. Débloquez les paquets et mettez Docker à jour vers la dernière version. Le conteneur `hello-world` créé à la question précédente existe-t-il toujours ?

### TP 3 — Utiliser Docker sans `sudo`

1. Sans `sudo`, lancez `docker ps`. Quel message obtenez-vous ?
2. Ajoutez votre utilisateur au groupe `docker`. Relancez immédiatement `docker ps` : que se passe-t-il ? Pourquoi ?
3. Rendez l'appartenance au groupe effective, puis vérifiez avec `id` et `docker ps`.
4. Démontrez qu'un membre du groupe `docker` peut lire le fichier `/etc/shadow` sans `sudo`. Quelle conclusion en tirez-vous ?

### TP 4 — Configurer le daemon

1. Créez un fichier `/etc/docker/daemon.json` qui :
   - limite les logs de chaque conteneur à 3 fichiers de 5 Mo ;
   - active `live-restore` ;
   - utilise la plage `10.200.0.0/16` (sous-réseaux en `/24`) pour les réseaux créés ;
   - fixe le pont `docker0` à `10.199.0.1/24`.
2. Validez le fichier, puis appliquez la configuration.
3. Vérifiez chaque paramètre avec `docker info`, `ip addr show docker0` et la création d'un réseau de test.
4. Lancez un conteneur `nginx` et vérifiez la configuration de ses logs avec `docker inspect`.
5. Redémarrez le daemon : le conteneur `nginx` a-t-il été interrompu ? Comment le prouver ?
6. Introduisez volontairement une erreur de syntaxe dans `daemon.json` et redémarrez le service. Que se passe-t-il ? Comment diagnostiquer le problème ? Corrigez-le.

### TP 5 — Gérer le service Docker

1. Affichez l'unité systemd complète de Docker. Quelles options sont passées à `dockerd` ?
2. Arrêtez uniquement `docker.service`, puis lancez `docker ps`. Que constatez-vous ? Expliquez.
3. Arrêtez réellement le daemon, vérifiez-le, puis redémarrez-le.
4. Activez le mode débogage du daemon **sans le redémarrer**, observez ses logs pendant un `docker run --rm hello-world`, puis désactivez-le.
5. Désactivez le démarrage automatique de Docker, redémarrez la machine, vérifiez l'état du service, puis réactivez-le.

### TP 6 — Valider l'installation

1. Exécutez `hello-world` et associez chaque partie de la sortie à un composant de l'architecture vue au chapitre 2.
2. Retrouvez l'image et le conteneur créés. Dans quel état est le conteneur ? Pourquoi ?
3. Lancez un serveur `nginx` publié sur le port 8080 de l'hôte et testez-le avec `curl`. Le port est-il accessible depuis une autre machine ? Relancez-le de façon à ce qu'il ne soit accessible que depuis l'hôte.
4. Vérifiez les versions de Compose et de Buildx.
5. Nettoyez tous les conteneurs et images créés pendant ce TP.

---

➡️ **Chapitre suivant** : [4. Docker en ligne de commande](04_DockerEnLigneDeCommande.md)
