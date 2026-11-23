# Chapitre 1 — Introduction à la virtualisation

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - définir la virtualisation et situer son évolution historique ;
> - distinguer un hyperviseur de type 1 d'un hyperviseur de type 2 ;
> - expliquer la différence entre une machine virtuelle et un conteneur ;
> - décrire le rôle des **namespaces** et des **cgroups** du noyau Linux ;
> - comprendre pourquoi un conteneur partage le noyau de l'hôte, et ce que cela implique ;
> - identifier les limites de chaque approche pour choisir la bonne solution.

---

## Sommaire

- [1.1. Concept de virtualisation](#11-concept-de-virtualisation)
  - [1.1.1. Définition et historique](#111-définition-et-historique)
  - [1.1.2. Hyperviseurs de type 1 et type 2](#112-hyperviseurs-de-type-1-et-type-2)
  - [1.1.3. Cas d'usage](#113-cas-dusage)
- [1.2. Virtualisation vs conteneurisation](#12-virtualisation-vs-conteneurisation)
  - [1.2.1. Machine virtuelle vs conteneur](#121-machine-virtuelle-vs-conteneur)
  - [1.2.2. Isolation : namespaces et cgroups](#122-isolation--namespaces-et-cgroups)
  - [1.2.3. Partage du noyau de l'hôte](#123-partage-du-noyau-de-lhôte)
- [1.3. Limitations](#13-limitations)
  - [1.3.1. Limites de la virtualisation classique](#131-limites-de-la-virtualisation-classique)
  - [1.3.2. Limites des conteneurs](#132-limites-des-conteneurs)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 1.1. Concept de virtualisation

### 1.1.1. Définition et historique

#### Définition

La **virtualisation** consiste à créer une version **logicielle (virtuelle)** d'une ressource normalement physique : un ordinateur complet, un système d'exploitation, un espace de stockage, un réseau, etc.

Elle repose sur une **couche d'abstraction** placée entre le matériel et les logiciels. Cette couche fait croire à chaque environnement virtualisé qu'il dispose de ses propres ressources (CPU, mémoire, disque, carte réseau), alors qu'en réalité ces ressources sont **partagées** entre plusieurs environnements sur la même machine physique.

```
        Sans virtualisation                  Avec virtualisation

   ┌───────────────────────────┐      ┌─────────┐ ┌─────────┐ ┌─────────┐
   │       Application         │      │  App A  │ │  App B  │ │  App C  │
   ├───────────────────────────┤      ├─────────┤ ├─────────┤ ├─────────┤
   │  Système d'exploitation   │      │  OS A   │ │  OS B   │ │  OS C   │
   ├───────────────────────────┤      ├─────────┴─┴─────────┴─┴─────────┤
   │     Matériel physique     │      │     Couche de virtualisation    │
   └───────────────────────────┘      ├─────────────────────────────────┤
                                      │        Matériel physique        │
   1 serveur = 1 OS = 1 usage         └─────────────────────────────────┘
                                         1 serveur = N environnements
```

Vocabulaire de base :

| Terme | Signification |
|---|---|
| **Hôte** (*host*) | La machine physique (et éventuellement son OS) qui fournit les ressources. |
| **Invité** (*guest*) | L'environnement virtualisé qui s'exécute sur l'hôte. |
| **Hyperviseur** | Le logiciel qui crée, exécute et isole les machines virtuelles. Aussi appelé *VMM* (*Virtual Machine Monitor*). |
| **Machine virtuelle** (*VM*) | Un ordinateur complet émulé : CPU virtuel, mémoire, disque, réseau, et son propre système d'exploitation. |

#### Les différentes formes de virtualisation

Le terme « virtualisation » recouvre plusieurs domaines :

| Type | Ce qui est virtualisé | Exemples |
|---|---|---|
| **Virtualisation de serveurs** | Une machine complète | VMware ESXi, Proxmox VE, Hyper-V |
| **Virtualisation de postes de travail** (VDI) | Le poste utilisateur, exécuté sur un serveur | Citrix, VMware Horizon |
| **Virtualisation du stockage** | Des disques physiques regroupés en volumes logiques | LVM, SAN, Ceph |
| **Virtualisation du réseau** | Commutateurs, routeurs, réseaux logiques | VLAN, VXLAN, Open vSwitch |
| **Virtualisation d'applications** | Une application isolée de l'OS | Flatpak, App-V |
| **Virtualisation au niveau OS** (conteneurs) | L'espace utilisateur d'un OS | LXC, **Docker**, Podman |

Dans cette formation, nous nous intéressons surtout à la **virtualisation de serveurs** et à la **virtualisation au niveau du système d'exploitation**, c'est-à-dire aux **conteneurs**.

#### Les techniques de virtualisation de serveurs

| Technique | Principe | Exemple |
|---|---|---|
| **Émulation** | Le CPU invité est entièrement simulé par logiciel. Permet d'exécuter une architecture différente (ARM sur x86), mais c'est très lent. | QEMU (mode émulation) |
| **Virtualisation complète** (*full virtualization*) | L'OS invité n'est pas modifié et ignore qu'il est virtualisé. Les instructions sensibles sont interceptées (traduction binaire). | VMware Workstation (premières versions) |
| **Paravirtualisation** | L'OS invité est **modifié** pour dialoguer directement avec l'hyperviseur (*hypercalls*). Plus performant, mais l'OS doit être adapté. | Xen (mode PV), pilotes *virtio* |
| **Virtualisation assistée par le matériel** | Le processeur fournit des instructions dédiées à la virtualisation. C'est le standard actuel. | Intel VT-x, AMD-V, utilisés par KVM, Hyper-V, ESXi |

> 💡 Pour vérifier si votre processeur Linux supporte la virtualisation matérielle :
> ```bash
> grep -E -c '(vmx|svm)' /proc/cpuinfo   # > 0 : supporté (vmx = Intel, svm = AMD)
> lscpu | grep -i virtualization
> ```

#### Historique

| Période | Événement |
|---|---|
| **1960-1970** | IBM développe CP-40 puis CP-67 et **VM/370** (1972) sur ses mainframes : plusieurs utilisateurs partagent une même machine, chacun dans sa propre machine virtuelle. |
| **1974** | Popek et Goldberg formalisent les conditions qu'une architecture doit remplir pour être virtualisable efficacement. L'architecture x86 ne les remplit pas. |
| **1979** | Apparition de l'appel système **`chroot`** dans Unix V7 : il change la racine du système de fichiers vue par un processus. C'est l'ancêtre lointain des conteneurs. |
| **1999** | **VMware** rend la virtualisation x86 possible grâce à la traduction binaire (VMware Workstation). |
| **2000** | **FreeBSD Jails** : isolation des processus, du réseau et du système de fichiers. |
| **2001-2005** | Linux-VServer, **Solaris Zones** (2004), **OpenVZ** (2005) : premières solutions de conteneurs « système ». |
| **2003** | Sortie de **Xen**, hyperviseur open source basé sur la paravirtualisation. |
| **2005-2006** | Intel (**VT-x**) et AMD (**AMD-V**) ajoutent le support matériel de la virtualisation à leurs processeurs. |
| **2002-2013** | Introduction progressive des **namespaces** dans le noyau Linux (mount en 2002, user en 2013). |
| **2007** | **KVM** est intégré au noyau Linux (2.6.20). |
| **2008** | Les **cgroups** (développés par Google) sont intégrés au noyau Linux (2.6.24). Naissance de **LXC** (*Linux Containers*), qui combine namespaces et cgroups. |
| **2013** | **Docker** est présenté par la société dotCloud (Solomon Hykes, PyCon 2013). Il rend les conteneurs simples à utiliser grâce aux images, au Dockerfile et au registry. |
| **2014** | Google publie **Kubernetes** en open source. |
| **2015** | Création de l'**OCI** (*Open Container Initiative*) pour standardiser le format des images et des runtimes de conteneurs. |
| **2016-aujourd'hui** | Généralisation des conteneurs, de l'orchestration et des architectures *cloud native*. Arrivée des cgroups v2, de Podman, des conteneurs rootless, etc. |

> 📌 **À retenir** : les conteneurs ne sont pas une invention de Docker. Docker a **démocratisé** des briques du noyau Linux qui existaient déjà, en apportant un outillage simple et un format d'image portable.

---

### 1.1.2. Hyperviseurs de type 1 et type 2

L'**hyperviseur** est le composant central de la virtualisation de machines. Il en existe deux grandes catégories.

```
         Hyperviseur de type 1                     Hyperviseur de type 2
            (bare-metal)                                (hébergé)

  ┌────────┐ ┌────────┐ ┌────────┐         ┌────────┐ ┌────────┐
  │  VM 1  │ │  VM 2  │ │  VM 3  │         │  VM 1  │ │  VM 2  │ ┌──────────┐
  │App + OS│ │App + OS│ │App + OS│         │App + OS│ │App + OS│ │ Autres   │
  ├────────┴─┴────────┴─┴────────┤         ├────────┴─┴────────┤ │ applis   │
  │         Hyperviseur          │         │    Hyperviseur    │ │ de l'hôte│
  ├──────────────────────────────┤         ├───────────────────┴─┴──────────┤
  │       Matériel physique      │         │  Système d'exploitation hôte   │
  └──────────────────────────────┘         ├────────────────────────────────┤
                                           │        Matériel physique       │
                                           └────────────────────────────────┘
```

#### Type 1 : hyperviseur natif (*bare-metal*)

L'hyperviseur s'installe **directement sur le matériel**, à la place d'un système d'exploitation classique. Il gère lui-même les ressources physiques.

- **Avantages** : performances élevées, faible surcoût, sécurité renforcée (surface d'attaque réduite), adapté à la production.
- **Inconvénients** : nécessite un serveur dédié, administration plus spécialisée, compatibilité matérielle parfois restreinte.
- **Exemples** :
  - **VMware ESXi** (vSphere) ;
  - **Microsoft Hyper-V** ;
  - **Xen** / Citrix Hypervisor / XCP-ng ;
  - **KVM** (via Proxmox VE, oVirt, OpenStack…). KVM est un module du noyau Linux qui transforme Linux lui-même en hyperviseur de type 1.

#### Type 2 : hyperviseur hébergé (*hosted*)

L'hyperviseur est une **application** qui s'exécute au-dessus d'un système d'exploitation hôte classique (Windows, macOS, Linux).

- **Avantages** : installation simple, coexiste avec les applications habituelles, idéal pour le poste de travail, les tests et la formation.
- **Inconvénients** : performances moindres (une couche supplémentaire), dépend de la stabilité de l'OS hôte, peu adapté à la production.
- **Exemples** :
  - **Oracle VirtualBox** ;
  - **VMware Workstation** / **VMware Fusion** ;
  - **Parallels Desktop** ;
  - **QEMU** (sans KVM).

#### Comparatif

| Critère | Type 1 (bare-metal) | Type 2 (hébergé) |
|---|---|---|
| Installation | Directement sur le matériel | Sur un OS existant |
| Performances | Élevées | Moyennes |
| Surcoût | Faible | Plus important |
| Sécurité | Meilleure (surface d'attaque réduite) | Dépend de l'OS hôte |
| Usage typique | Datacenter, production, cloud | Poste de travail, tests, formation |
| Exemples | ESXi, Hyper-V, Xen, KVM/Proxmox | VirtualBox, VMware Workstation, Parallels |

> 💡 **Lien avec Docker** : sous Windows et macOS, **Docker Desktop** utilise une petite machine virtuelle Linux (via WSL 2/Hyper-V sous Windows, et le framework de virtualisation d'Apple sous macOS) pour faire tourner les conteneurs Linux. Les conteneurs ont besoin d'un noyau Linux (voir [1.2.3](#123-partage-du-noyau-de-lhôte)).

---

### 1.1.3. Cas d'usage

#### Pourquoi virtualiser ?

Avant la virtualisation, on appliquait souvent la règle « **un serveur = une application** », pour éviter les conflits entre logiciels. Résultat : des serveurs utilisés à 5-15 % de leurs capacités, une consommation électrique et un encombrement importants, et des délais de plusieurs semaines pour obtenir une nouvelle machine.

La virtualisation répond à ces problèmes :

| Bénéfice | Description |
|---|---|
| **Consolidation** | Regrouper plusieurs serveurs sous-utilisés sur une seule machine physique. |
| **Réduction des coûts** | Moins de matériel, d'énergie, de climatisation et d'espace en datacenter. |
| **Isolation** | Une panne ou une compromission dans une VM n'affecte pas directement les autres. |
| **Rapidité de provisionnement** | Créer un nouveau serveur en quelques minutes au lieu de plusieurs semaines. |
| **Snapshots et clonage** | Capturer l'état d'une machine avant une mise à jour risquée, puis revenir en arrière si besoin. |
| **Haute disponibilité** | Migrer une VM à chaud vers un autre hôte (vMotion, live migration) en cas de maintenance ou de panne. |
| **Plan de reprise** | Répliquer les VM vers un site de secours. |
| **Indépendance matérielle** | Une VM peut être déplacée sur un autre serveur physique sans réinstallation. |

#### Cas d'usage typiques de la virtualisation (VM)

- **Datacenters d'entreprise** : consolidation des serveurs (AD, messagerie, ERP, bases de données…).
- **Cloud computing (IaaS)** : AWS EC2, Azure VM, Google Compute Engine… Chaque instance cloud est une VM.
- **Environnements de test et de développement** : tester un logiciel sur plusieurs OS (Windows, différentes distributions Linux).
- **Formation et laboratoires** : environnements jetables, faciles à réinitialiser.
- **Applications historiques** (*legacy*) : faire tourner une application qui nécessite un ancien OS.
- **Sécurité** : analyse de logiciels malveillants dans une VM isolée (*sandbox*).
- **VDI** : postes de travail virtuels centralisés.

#### Cas d'usage typiques des conteneurs

- **Microservices** : chaque service est empaqueté et déployé indépendamment.
- **CI/CD** : builds et tests reproductibles dans des environnements identiques.
- **Environnements de développement** : « ça marche sur ma machine » devient « ça marche partout ».
- **Déploiement d'applications web** : scaling horizontal rapide.
- **Outils ponctuels** : exécuter un outil (un client SQL, un compilateur…) sans l'installer sur le système.

> 📌 **VM et conteneurs sont complémentaires.** En pratique, on exécute très souvent des conteneurs **à l'intérieur de VM** : c'est le cas de la plupart des clusters Kubernetes dans le cloud.

---

## 1.2. Virtualisation vs conteneurisation

### 1.2.1. Machine virtuelle vs conteneur

#### Architecture comparée

```
           Machines virtuelles                          Conteneurs

  ┌──────────┐ ┌──────────┐ ┌──────────┐    ┌──────────┐ ┌──────────┐ ┌──────────┐
  │  App A   │ │  App B   │ │  App C   │    │  App A   │ │  App B   │ │  App C   │
  ├──────────┤ ├──────────┤ ├──────────┤    ├──────────┤ ├──────────┤ ├──────────┤
  │Bins/Libs │ │Bins/Libs │ │Bins/Libs │    │Bins/Libs │ │Bins/Libs │ │Bins/Libs │
  ├──────────┤ ├──────────┤ ├──────────┤    └──────────┘ └──────────┘ └──────────┘
  │ OS invité│ │ OS invité│ │ OS invité│    ┌────────────────────────────────────┐
  │ (noyau + │ │ (noyau + │ │ (noyau + │    │  Moteur de conteneurs (Docker)     │
  │ système) │ │ système) │ │ système) │    ├────────────────────────────────────┤
  ├──────────┴─┴──────────┴─┴──────────┤    │  OS hôte (noyau Linux PARTAGÉ)     │
  │            Hyperviseur             │    ├────────────────────────────────────┤
  ├────────────────────────────────────┤    │         Matériel physique          │
  │         Matériel physique          │    └────────────────────────────────────┘
  └────────────────────────────────────┘
```

- Une **machine virtuelle** virtualise le **matériel**. Chaque VM embarque un système d'exploitation complet avec **son propre noyau**.
- Un **conteneur** virtualise le **système d'exploitation**. Un conteneur est simplement un **processus** (ou un groupe de processus) de l'hôte, isolé grâce à des fonctionnalités du noyau. Il embarque uniquement l'application et ses dépendances (bibliothèques, binaires, fichiers de configuration).

> 📌 **Point clé** : un conteneur **n'est pas une mini-VM**. C'est un **processus Linux isolé**. Il n'y a pas de démarrage d'OS : lancer un conteneur revient à lancer un processus.

#### Comparatif détaillé

| Critère | Machine virtuelle | Conteneur |
|---|---|---|
| **Niveau de virtualisation** | Matériel | Système d'exploitation |
| **Noyau** | Un noyau par VM | Noyau de l'hôte partagé |
| **Taille typique** | Plusieurs Go | Quelques Mo à quelques centaines de Mo |
| **Temps de démarrage** | Dizaines de secondes à minutes | Millisecondes à secondes |
| **Consommation mémoire** | Élevée (OS complet en mémoire) | Faible (seulement les processus de l'application) |
| **Densité** | Dizaines de VM par serveur | Centaines, voire milliers de conteneurs par serveur |
| **Isolation** | Forte (frontière matérielle, hyperviseur) | Plus faible (frontière logicielle, noyau partagé) |
| **OS invité** | N'importe lequel (Windows sur Linux, etc.) | Même famille de noyau que l'hôte |
| **Portabilité** | Images lourdes, formats parfois propriétaires (VMDK, VHDX, QCOW2) | Images légères et standardisées (OCI) |
| **Persistance** | Disque virtuel persistant par défaut | Éphémère par défaut (volumes nécessaires) |
| **Cycle de vie** | Long (mois, années) : on maintient la VM (« pets ») | Court : on remplace le conteneur plutôt que de le réparer (« cattle ») |
| **Gestion** | Mises à jour de l'OS, antivirus, patchs… | Reconstruction de l'image |
| **Cas d'usage** | Isolation forte, OS hétérogènes, applications legacy | Microservices, CI/CD, déploiement rapide, scalabilité |

#### Image et conteneur : l'analogie classe / objet

Deux notions fondamentales, détaillées dans les chapitres suivants :

- une **image** est un modèle **en lecture seule** contenant l'application et ses dépendances ;
- un **conteneur** est une **instance en cours d'exécution** d'une image.

Comme en programmation orientée objet : l'**image** est la **classe**, le **conteneur** est l'**objet**. On peut lancer de nombreux conteneurs à partir d'une même image.

#### Démonstration : un conteneur est un processus

```bash
# Lancer un conteneur qui exécute "sleep"
docker run -d --name demo alpine sleep 1000

# Depuis l'HÔTE, le processus est visible comme n'importe quel autre
ps aux | grep "sleep 1000"

# Docker indique son PID sur l'hôte
docker inspect --format '{{.State.Pid}}' demo

# Dans le conteneur, le même processus a le PID 1
docker exec demo ps

# Nettoyage
docker rm -f demo
```

On constate que le processus `sleep` tourne bien **sur l'hôte**, avec un PID « normal ». Pourtant, depuis l'intérieur du conteneur, il se voit comme le PID 1 et ne voit aucun autre processus de l'hôte. C'est l'effet des **namespaces**.

---

### 1.2.2. Isolation : namespaces et cgroups

Un conteneur repose sur deux mécanismes principaux du noyau Linux :

| Mécanisme | Rôle | Question à laquelle il répond |
|---|---|---|
| **Namespaces** | **Isolation** : ce que le processus **voit** | « Qu'est-ce que je peux voir ? » |
| **cgroups** (*control groups*) | **Limitation** : ce que le processus **peut consommer** | « Combien puis-je utiliser ? » |

D'autres mécanismes viennent les compléter (détaillés dans la partie Sécurité de la formation avancée) :

| Mécanisme | Rôle |
|---|---|
| **Capabilities** | Découpe les privilèges de root en droits plus fins (`CAP_NET_ADMIN`, `CAP_SYS_ADMIN`…). Un conteneur n'en reçoit qu'une partie. |
| **seccomp** | Filtre les appels système autorisés (Docker en bloque une quarantaine par défaut). |
| **AppArmor / SELinux** | Contrôle d'accès obligatoire (MAC) qui restreint l'accès aux fichiers et ressources. |
| **Union filesystem** (OverlayFS) | Système de fichiers en couches des images (voir chapitre 6). |
| **`pivot_root` / `chroot`** | Change la racine du système de fichiers vue par le processus. |

#### Les namespaces

Un **namespace** encapsule une ressource globale du système de sorte que les processus à l'intérieur aient **leur propre instance isolée** de cette ressource. Les modifications faites dans un namespace ne sont visibles que par les processus de ce namespace.

Le noyau Linux propose 8 types de namespaces :

| Namespace | Isole | Effet dans un conteneur | Noyau |
|---|---|---|---|
| **mnt** (*mount*) | Les points de montage | Le conteneur a sa propre arborescence de fichiers (`/`). | 2.4.19 (2002) |
| **uts** | Le nom d'hôte et le nom de domaine | Le conteneur a son propre `hostname`. | 2.6.19 (2006) |
| **ipc** | La communication inter-processus (mémoire partagée, files de messages) | Pas d'IPC avec les processus de l'hôte. | 2.6.19 (2006) |
| **pid** | Les identifiants de processus | Le processus principal du conteneur a le PID 1 ; les processus de l'hôte sont invisibles. | 2.6.24 (2008) |
| **net** (*network*) | Les interfaces, adresses IP, tables de routage, ports, règles de pare-feu | Le conteneur a sa propre interface `eth0`, sa propre IP, ses propres ports. | 2.6.29 (2009) |
| **user** | Les identifiants d'utilisateurs et de groupes (UID/GID) | Root (UID 0) dans le conteneur peut correspondre à un utilisateur non privilégié sur l'hôte (base du mode *rootless*). | 3.8 (2013) |
| **cgroup** | La vue de la hiérarchie des cgroups | Le conteneur ne voit que son propre cgroup. | 4.6 (2016) |
| **time** | Les horloges `CLOCK_MONOTONIC` et `CLOCK_BOOTTIME` | Le conteneur peut avoir sa propre « date de démarrage » (temps écoulé depuis le boot). | 5.6 (2020) |

> 💡 Par défaut, Docker crée pour chaque conteneur des namespaces **mnt, uts, ipc, pid, net**, **cgroup** (avec les cgroups v2) et, avec Docker 29, **time**. Dans les versions antérieures, le namespace `time` était en général partagé avec l'hôte : vérifiez sur votre version avec la démonstration ci-dessous. Le namespace **user** n'est utilisé que si le *user namespace remapping* ou le mode *rootless* est activé.

**Lister les namespaces d'un processus :**

```bash
# Namespaces du shell courant
ls -l /proc/$$/ns

# Lister tous les namespaces du système
sudo lsns

# Namespaces d'un conteneur Docker
docker run -d --name demo alpine sleep 1000
PID=$(docker inspect --format '{{.State.Pid}}' demo)
sudo ls -l /proc/$PID/ns    # Comparer les identifiants avec ceux de /proc/$$/ns
sudo lsns -p $PID
```

Deux processus dans le même namespace affichent le même identifiant (par exemple `net:[4026531840]`). Le conteneur affiche des identifiants différents de ceux de l'hôte pour chaque namespace isolé.

**Démonstration : créer un « conteneur » sans Docker avec `unshare`**

La commande `unshare` exécute un programme dans de nouveaux namespaces. Elle permet de voir que Docker n'invente rien et s'appuie sur le noyau :

```bash
# Nouveau shell avec ses propres namespaces UTS, PID et mount
sudo unshare --uts --pid --fork --mount-proc bash

# --- Dans le nouveau shell ---
hostname mon-conteneur     # Change le nom d'hôte... uniquement ici
hostname                   # → mon-conteneur
ps aux                     # Seuls bash (PID 1) et ps sont visibles
echo $$                    # → 1
exit

# --- De retour sur l'hôte ---
hostname                   # Le nom d'hôte n'a pas changé
```

**Entrer dans les namespaces d'un conteneur avec `nsenter`**

`docker exec` fonctionne en entrant dans les namespaces existants d'un conteneur. On peut faire la même chose manuellement :

```bash
PID=$(docker inspect --format '{{.State.Pid}}' demo)

# Exécuter "ip addr" dans le namespace réseau du conteneur, avec les outils de l'hôte
sudo nsenter --target $PID --net ip addr

# Exécuter "hostname" dans le namespace UTS du conteneur
sudo nsenter --target $PID --uts hostname
```

#### Les cgroups (*control groups*)

Les **cgroups** permettent de **regrouper des processus** et de **limiter, mesurer et prioriser** les ressources qu'ils consomment. Sans cgroups, un conteneur pourrait consommer toute la mémoire ou tout le CPU de l'hôte et pénaliser les autres conteneurs (problème du « voisin bruyant », *noisy neighbor*).

Fonctions des cgroups :

| Fonction | Description |
|---|---|
| **Limitation** | Fixer un plafond (ex. : 512 Mo de RAM maximum). |
| **Priorisation** | Donner plus ou moins de poids CPU ou I/O à un groupe. |
| **Comptabilité** (*accounting*) | Mesurer la consommation (c'est ce qu'affiche `docker stats`). |
| **Contrôle** | Geler (*freeze*) ou reprendre un groupe de processus (`docker pause`). |

Principaux contrôleurs (ressources gérées) :

| Contrôleur | Ressource | Option Docker correspondante |
|---|---|---|
| **memory** | Mémoire vive et swap | `--memory`, `--memory-swap` |
| **cpu** | Temps CPU (quota, poids) | `--cpus`, `--cpu-shares` |
| **cpuset** | Cœurs CPU et nœuds mémoire autorisés | `--cpuset-cpus` |
| **io** (`blkio` en v1) | Débit et opérations disque | `--device-read-bps`, `--device-write-iops`… |
| **pids** | Nombre maximum de processus | `--pids-limit` |
| **freezer** | Suspension des processus | `docker pause` / `docker unpause` |

**cgroups v1 et v2**

| | cgroups v1 | cgroups v2 |
|---|---|---|
| Hiérarchie | Une hiérarchie par contrôleur | Une **hiérarchie unifiée** |
| Emplacement | `/sys/fs/cgroup/<contrôleur>/...` | `/sys/fs/cgroup/...` |
| Statut | Ancien, en voie d'abandon | Par défaut sur les distributions récentes (Debian 11+, Ubuntu 21.10+, RHEL 9+) |

```bash
# Quelle version des cgroups est utilisée ?
stat -fc %T /sys/fs/cgroup/
# cgroup2fs → cgroups v2
# tmpfs     → cgroups v1

# Cgroup du shell courant
cat /proc/self/cgroup
```

**Démonstration : limiter la mémoire et le CPU d'un conteneur**

```bash
# Conteneur limité à 256 Mo de RAM, 0,5 CPU et 100 processus
docker run -d --name limite --memory 256m --cpus 0.5 --pids-limit 100 alpine sleep 1000

# Docker a écrit ces limites dans les fichiers du cgroup (cgroups v2)
docker exec limite cat /sys/fs/cgroup/memory.max   # → 268435456 (256 Mio)
docker exec limite cat /sys/fs/cgroup/cpu.max      # → 50000 100000 (50 ms sur 100 ms = 0,5 CPU)
docker exec limite cat /sys/fs/cgroup/pids.max     # → 100

# Consommation en temps réel (mesurée via les cgroups)
docker stats --no-stream limite

docker rm -f limite
```

**Que se passe-t-il quand la limite mémoire est dépassée ?**

```bash
# Allouer plus de mémoire que la limite autorisée
docker run --rm --memory 64m python:3-alpine \
  python -c "a = bytearray(200 * 1024 * 1024)"

echo $?   # → 137 = 128 + 9 (SIGKILL) : le processus a été tué par l'OOM killer
```

Le noyau tue le processus (*OOM kill*, *Out Of Memory*) au lieu de laisser le conteneur affecter l'hôte. On le retrouve en général dans `docker inspect` (`"OOMKilled": true`), dans les événements (`docker events`, événement `oom`) et dans le journal du noyau (`sudo dmesg | grep -i 'killed process'`).

> ⚠️ Si le dépassement survient **dès le démarrage** du conteneur (en quelques millisecondes), Docker peut ne pas avoir le temps d'enregistrer l'événement : le code est bien 137, mais `OOMKilled` reste à `false`. Le journal du noyau, lui, fait foi. Ce code de sortie 137 sera revu au chapitre 9 (Résolution des incidents).

> ⚠️ **Sans limite explicite, un conteneur peut utiliser toutes les ressources de l'hôte.** Docker ne fixe aucune limite mémoire ou CPU par défaut.

#### Synthèse : qu'est-ce qu'un conteneur ?

```
                     Un conteneur =

   ┌────────────────────────────────────────────────────┐
   │                 Processus Linux                    │
   │                                                    │
   │  + Namespaces       → isolation (ce qu'il voit)    │
   │  + cgroups          → limites (ce qu'il consomme)  │
   │  + Capabilities,    → sécurité (ce qu'il a le      │
   │    seccomp, LSM       droit de faire)              │
   │  + Système de       → son propre système de        │
   │    fichiers en        fichiers, issu d'une image   │
   │    couches (image)                                 │
   └────────────────────────────────────────────────────┘
```

---

### 1.2.3. Partage du noyau de l'hôte

#### Le principe

Tous les conteneurs d'un hôte utilisent **le même noyau** : celui de l'hôte. Une image de conteneur ne contient **pas de noyau**, seulement l'espace utilisateur (*userland*) : binaires, bibliothèques, gestionnaire de paquets, fichiers de configuration.

C'est pourquoi une image « Ubuntu » ou « Debian » pour Docker ne pèse que quelques dizaines de Mo, et une image « Alpine » environ 5 Mo : elles ne contiennent que les fichiers de la distribution, pas de noyau, pas de pilotes ni de système d'initialisation complet.

**Démonstration :**

```bash
# Version du noyau de l'hôte
uname -r

# Version du noyau vue depuis différents conteneurs : c'est toujours la même !
docker run --rm alpine uname -r
docker run --rm ubuntu uname -r
docker run --rm debian uname -r

# En revanche, la distribution (userland) est bien différente
docker run --rm alpine cat /etc/os-release
docker run --rm ubuntu cat /etc/os-release
```

Le conteneur « Ubuntu » ne fait pas tourner le noyau Ubuntu. Il utilise les fichiers d'Ubuntu (`apt`, `bash`, la `glibc`…) au-dessus du noyau de l'hôte, quel qu'il soit.

#### Conséquences

**Avantages :**

- **Légèreté** : pas de noyau ni d'OS complet à démarrer ou à stocker.
- **Rapidité** : démarrer un conteneur revient à lancer un processus.
- **Performances quasi natives** : pas d'émulation matérielle ; les appels système vont directement au noyau de l'hôte.
- **Densité** : beaucoup plus de conteneurs que de VM sur un même serveur.

**Contraintes :**

| Contrainte | Explication |
|---|---|
| **Même famille d'OS** | Un conteneur Linux a besoin d'un noyau Linux. Un conteneur Windows a besoin d'un noyau Windows. On ne peut pas exécuter nativement un conteneur Windows sur un hôte Linux. |
| **Docker sous Windows / macOS** | Docker Desktop fait tourner les conteneurs Linux dans une **VM Linux** (WSL 2 sous Windows, VM légère sous macOS). |
| **Architecture CPU** | Une image compilée pour `amd64` (x86_64) ne s'exécute pas nativement sur `arm64` (Raspberry Pi, Mac Apple Silicon, serveurs Graviton). Il faut des images **multi-architectures** ou de l'émulation (QEMU). |
| **Version du noyau** | Une application qui a besoin d'une fonctionnalité récente du noyau ne fonctionnera pas sur un hôte au noyau trop ancien, quelle que soit l'image utilisée. |
| **Modules du noyau** | Un conteneur ne peut pas charger son propre module noyau (pilote) : il dépend de ceux chargés sur l'hôte. |
| **Paramètres du noyau** (`sysctl`) | Certains paramètres sont propres au namespace (ex. `net.*`), mais beaucoup sont **globaux** et ne peuvent pas être modifiés par un conteneur sans affecter tout l'hôte. |
| **Sécurité** | Une faille dans le noyau est une faille pour **tous** les conteneurs de l'hôte (voir [1.3.2](#132-limites-des-conteneurs)). |

---

## 1.3. Limitations

Aucune technologie n'est universelle. Connaître les limites de chaque approche permet de choisir la bonne solution et d'anticiper les problèmes.

### 1.3.1. Limites de la virtualisation classique

#### Poids

- Chaque VM embarque un **système d'exploitation complet** : noyau, services système, outils… Une VM pèse typiquement **plusieurs Go à plusieurs dizaines de Go** sur disque.
- **Duplication** : 10 VM Debian, ce sont 10 copies du même OS à stocker, mettre à jour et sécuriser.
- Les **images de VM** sont volumineuses, longues à transférer et souvent liées à un format ou un hyperviseur (VMDK pour VMware, VHDX pour Hyper-V, QCOW2 pour KVM).

#### Temps de démarrage

- Démarrer une VM, c'est démarrer un ordinateur : firmware (BIOS/UEFI), chargeur d'amorçage, noyau, système d'initialisation (systemd), services… Cela prend de **quelques dizaines de secondes à plusieurs minutes**.
- Cette lenteur pénalise le **scaling** rapide (absorber un pic de charge) et les environnements **éphémères** (CI/CD, tests).

#### Ressources

- **Mémoire** : chaque OS invité consomme de la RAM pour lui-même (noyau, cache, services), avant même que l'application ne démarre. Quelques centaines de Mo à plusieurs Go par VM.
- **CPU** : l'hyperviseur et les OS invités consomment des cycles CPU.
- **Surcoût de l'hyperviseur** : faible avec l'assistance matérielle, mais réel, surtout pour les entrées/sorties (disque, réseau).
- **Densité limitée** : quelques dizaines de VM par serveur, contre des centaines de conteneurs.
- **Surallocation** (*overcommit*) : allouer plus de ressources virtuelles que de ressources physiques est possible, mais risqué (contention, *swap*, dégradation des performances).

#### Autres limites

| Limite | Description |
|---|---|
| **Maintenance** | Chaque VM est un serveur complet à maintenir : mises à jour de l'OS, correctifs de sécurité, antivirus, supervision. |
| **Dérive de configuration** | Au fil des interventions manuelles, deux VM censées être identiques finissent par diverger (*configuration drift*). |
| **Coûts de licences** | Hyperviseurs commerciaux, licences des OS invités (Windows Server), outils de gestion. |
| **Portabilité limitée** | Migrer une VM d'un hyperviseur à un autre, ou vers le cloud, nécessite souvent une conversion. |
| **Environnements différents** | L'environnement de développement (poste du développeur) diffère souvent de celui de production. |

> 📌 **Ces limites expliquent en grande partie le succès des conteneurs**, qui y apportent une réponse directe : légèreté, démarrage quasi instantané, faible consommation, images portables et reproductibles.

---

### 1.3.2. Limites des conteneurs

#### Isolation

L'isolation d'un conteneur est **logicielle** : elle repose sur le noyau partagé. Elle est donc **moins forte** que celle d'une VM, isolée par l'hyperviseur et le matériel.

| Risque | Description |
|---|---|
| **Faille du noyau** | Une vulnérabilité du noyau exploitée depuis un conteneur peut compromettre l'hôte et **tous** les autres conteneurs. |
| **Évasion de conteneur** (*container escape*) | Une faille du runtime ou une mauvaise configuration permet de sortir du conteneur vers l'hôte. Exemple : CVE-2019-5736 (faille de `runc` permettant d'écraser le binaire `runc` de l'hôte). |
| **Root par défaut** | Par défaut, les processus d'un conteneur s'exécutent en **root** (UID 0). Sans *user namespace*, c'est le même UID 0 que sur l'hôte, avec des privilèges réduits mais réels. |
| **Mode privilégié** | `--privileged` désactive la quasi-totalité des protections. Un conteneur privilégié équivaut presque à un accès root sur l'hôte. |
| **Socket Docker** | Monter `/var/run/docker.sock` dans un conteneur lui donne le contrôle total de Docker, donc de l'hôte. |
| **Ressources non isolées** | Tout n'est pas « namespacé » : certains fichiers de `/proc` et `/sys`, l'horloge système, le keyring du noyau, certains `sysctl`… |
| **Voisin bruyant** | Sans limites cgroups, un conteneur peut saturer CPU, mémoire, disque ou réseau au détriment des autres. |

**Pistes de mitigation** (détaillées dans la partie Sécurité de la formation avancée) :

- exécuter les processus avec un **utilisateur non-root** (`USER` dans le Dockerfile) ;
- utiliser **Docker rootless** ou le *user namespace remapping* ;
- supprimer les **capabilities** inutiles (`--cap-drop ALL`) ;
- conserver les profils **seccomp** et **AppArmor/SELinux** par défaut ;
- monter le système de fichiers en **lecture seule** (`--read-only`) ;
- **fixer des limites** de ressources ;
- maintenir le **noyau** et **Docker** à jour ;
- pour une isolation forte, utiliser un runtime « sandboxé » : **gVisor** (noyau en espace utilisateur) ou **Kata Containers** (micro-VM par conteneur).

> 📌 Dans un environnement **multi-tenant** (plusieurs clients qui ne se font pas confiance sur la même infrastructure), les conteneurs seuls ne suffisent généralement pas : on les combine avec des VM ou des runtimes sandboxés.

#### Dépendance au noyau

Comme vu en [1.2.3](#123-partage-du-noyau-de-lhôte) :

- **pas de mélange d'OS** : pas de conteneur Windows natif sur Linux, ni l'inverse ;
- **compatibilité de version** : l'application dépend des fonctionnalités du noyau de l'hôte ;
- **architecture CPU** : une image `amd64` ne fonctionne pas nativement sur `arm64` ;
- **pas de personnalisation du noyau** par conteneur : modules, paramètres globaux, ordonnanceur… sont communs à tous ;
- **applications bas niveau** : un pilote matériel, un pare-feu système, un outil qui modifie le noyau… ne sont pas de bons candidats à la conteneurisation.

#### Persistance

Un conteneur est **éphémère par conception** :

- les modifications sont écrites dans une **couche en écriture** propre au conteneur ;
- cette couche est **supprimée en même temps que le conteneur** (`docker rm`) ;
- recréer un conteneur à partir de la même image repart d'un **état vierge**.

**Démonstration :**

```bash
# Écrire un fichier dans un conteneur
docker run --name test alpine sh -c "echo 'données importantes' > /data.txt"

# Le fichier existe tant que le conteneur existe (même arrêté)
docker cp test:/data.txt ./data.txt && cat data.txt

# Suppression du conteneur → données perdues
docker rm test

# Un nouveau conteneur à partir de la même image ne contient pas le fichier
docker run --rm alpine cat /data.txt   # → No such file or directory
```

Conséquences et solutions :

| Problème | Solution (vue dans les chapitres suivants) |
|---|---|
| Données perdues à la suppression du conteneur | **Volumes** Docker ou **bind mounts** |
| Bases de données et applications à état (*stateful*) | Volumes, sauvegardes, éventuellement services managés hors conteneurs |
| Partage de données entre conteneurs ou entre hôtes | Volumes partagés, stockage réseau (NFS, stockage objet…) |
| Logs perdus avec le conteneur | Envoi des logs vers `stdout`/`stderr` et centralisation |
| Performances de la couche en écriture (copy-on-write) | Écrire les données intensives dans des volumes |

> 📌 **Bonne pratique** : concevoir les conteneurs comme **jetables** (*stateless*). L'état de l'application (données, sessions, fichiers téléversés) doit vivre **en dehors** du conteneur.

#### Autres limites

| Limite | Description |
|---|---|
| **Complexité opérationnelle** | À grande échelle, gérer des centaines de conteneurs nécessite de l'orchestration (Swarm, Kubernetes), de la supervision, de la gestion des logs et du réseau. |
| **Réseau** | Le réseau des conteneurs (bridge, NAT, overlay) ajoute une couche de complexité à comprendre et à déboguer. |
| **Supervision** | Les conteneurs sont nombreux et éphémères : la supervision traditionnelle (« par serveur ») ne suffit plus. |
| **Applications graphiques** | Les conteneurs sont conçus pour des services en ligne de commande ou réseau. Les applications avec interface graphique sont possibles mais peu pratiques. |
| **Applications monolithiques legacy** | Une application qui a besoin de systemd, de nombreux services ou d'une configuration système complexe se conteneurise mal. |
| **Sécurité des images** | Les images publiques peuvent contenir des vulnérabilités ou du code malveillant : il faut choisir des images de confiance et les scanner. |

---

### Synthèse : VM ou conteneur ?

| Besoin | Choix recommandé |
|---|---|
| Exécuter un OS différent de l'hôte (Windows sur Linux…) | **VM** |
| Isolation forte, environnement multi-tenant non fiable | **VM** (ou runtime sandboxé) |
| Application nécessitant un noyau spécifique ou des modules | **VM** |
| Application legacy monolithique | **VM** |
| Microservices, API, applications web | **Conteneur** |
| Environnements de développement reproductibles | **Conteneur** |
| Pipelines CI/CD, tests | **Conteneur** |
| Scaling rapide, haute densité | **Conteneur** |
| Infrastructure de production en cloud | **Conteneurs dans des VM** (le plus courant) |

---

## Résumé

- La **virtualisation** crée des versions logicielles de ressources physiques, pour partager un même matériel entre plusieurs environnements isolés.
- Un **hyperviseur de type 1** s'installe directement sur le matériel (ESXi, Hyper-V, KVM) ; un **hyperviseur de type 2** s'exécute sur un OS hôte (VirtualBox, VMware Workstation).
- Une **VM** virtualise le **matériel** et embarque un **OS complet avec son propre noyau**.
- Un **conteneur** virtualise le **système d'exploitation** : c'est un **processus Linux isolé** qui **partage le noyau de l'hôte**.
- L'isolation des conteneurs repose sur les **namespaces** (ce que le processus voit) et les **cgroups** (ce qu'il peut consommer), complétés par les capabilities, seccomp et AppArmor/SELinux.
- Les conteneurs sont **légers, rapides et portables**, mais offrent une **isolation plus faible**, **dépendent du noyau de l'hôte** et sont **éphémères** par défaut.
- VM et conteneurs sont **complémentaires** : en production, les conteneurs tournent très souvent dans des VM.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Bare-metal** | Directement sur le matériel physique, sans OS intermédiaire. |
| **cgroups** | Mécanisme du noyau Linux qui limite, mesure et priorise les ressources (CPU, mémoire, I/O…) d'un groupe de processus. |
| **Capabilities** | Découpage des privilèges de root en droits unitaires attribuables séparément. |
| **Conteneur** | Processus (ou groupe de processus) isolé par le noyau, exécuté à partir d'une image. |
| **Hôte** (*host*) | Machine (physique ou virtuelle) qui exécute les VM ou les conteneurs. |
| **Hyperviseur** | Logiciel qui crée et exécute des machines virtuelles. |
| **Image** | Modèle en lecture seule contenant une application et ses dépendances, à partir duquel on crée des conteneurs. |
| **Invité** (*guest*) | Système exécuté dans une VM. |
| **KVM** | *Kernel-based Virtual Machine*, hyperviseur intégré au noyau Linux. |
| **Namespace** | Mécanisme du noyau Linux qui donne à un groupe de processus sa propre vue isolée d'une ressource système. |
| **Noyau** (*kernel*) | Cœur du système d'exploitation : il gère le matériel, la mémoire, les processus et les appels système. |
| **OCI** | *Open Container Initiative* : standards ouverts pour le format des images et des runtimes de conteneurs. |
| **OOM killer** | Mécanisme du noyau qui tue un processus quand la mémoire disponible (ou la limite du cgroup) est épuisée. |
| **Paravirtualisation** | Technique où l'OS invité est modifié pour coopérer avec l'hyperviseur. |
| **Runtime** | Logiciel bas niveau qui crée et exécute les conteneurs (ex. : `runc`, `containerd`). |
| **seccomp** | Filtre des appels système autorisés pour un processus. |
| **Userland** | Espace utilisateur : tout ce qui s'exécute hors du noyau (binaires, bibliothèques, applications). |
| **VM** | Machine virtuelle : ordinateur complet émulé par un hyperviseur. |

---

## Travaux pratiques

> Prérequis : une machine Linux avec Docker installé (voir chapitre 3) et un accès `sudo`.
>
> Solutions : [Exercices/01_IntroductionALaVirtualisation.md](Exercices/01_IntroductionALaVirtualisation.md)

### TP 1 — Observer la virtualisation matérielle

1. Vérifiez si votre processeur supporte la virtualisation matérielle (`lscpu`, `/proc/cpuinfo`).
2. Déterminez si votre machine est elle-même une VM :
   ```bash
   systemd-detect-virt          # "none" sur une machine physique, sinon "kvm", "vmware", "oracle"…
   ```

### TP 2 — Isoler un processus sans Docker

1. Avec `unshare`, lancez un shell dans de nouveaux namespaces **UTS** et **PID**.
2. Modifiez le nom d'hôte dans ce shell et vérifiez que celui de l'hôte n'a pas changé (depuis un second terminal).
3. Listez les processus visibles dans ce shell avec `ps aux`. Que constatez-vous ?
4. Depuis le second terminal, retrouvez ce shell avec `ps` et `lsns`.

### TP 3 — Un conteneur est un processus

1. Lancez un conteneur `alpine` qui exécute `sleep 1000` en arrière-plan.
2. Retrouvez son PID sur l'hôte avec `docker inspect` et `ps`.
3. Comparez les namespaces du conteneur (`/proc/<PID>/ns`) avec ceux de votre shell (`/proc/$$/ns`). Lesquels sont différents ?
4. Avec `nsenter`, affichez l'adresse IP du conteneur en utilisant la commande `ip` de l'hôte.

### TP 4 — Limiter les ressources avec les cgroups

1. Lancez un conteneur limité à **128 Mo** de mémoire et **0,25 CPU**.
2. Vérifiez les limites dans `/sys/fs/cgroup/` depuis le conteneur.
3. Observez la consommation avec `docker stats`.
4. Provoquez un dépassement de la limite mémoire et vérifiez le code de sortie et la valeur de `OOMKilled` dans `docker inspect`.

### TP 5 — Noyau partagé et persistance

1. Comparez la sortie de `uname -r` et de `cat /etc/os-release` sur l'hôte, puis dans des conteneurs `alpine`, `debian` et `ubuntu`. Expliquez les différences.
2. Créez un fichier dans un conteneur, supprimez le conteneur, puis relancez-en un nouveau à partir de la même image. Le fichier est-il présent ? Pourquoi ?

---

➡️ **Chapitre suivant** : [2. L'architecture Docker](02_ArchitectureDocker.md)
