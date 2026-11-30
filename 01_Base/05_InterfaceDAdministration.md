# Chapitre 5 — L'interface d'administration

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - citer les principales interfaces graphiques d'administration de Docker et leurs usages ;
> - installer Portainer CE, en sécuriser l'accès et le sauvegarder ;
> - gérer les conteneurs, les images, les volumes et les réseaux depuis une interface web ;
> - faire le lien entre chaque action de l'interface et la commande Docker équivalente ;
> - connaître les avantages et les limites d'une interface graphique par rapport à la ligne de commande.

---

## Sommaire

- [5.1. Présentation](#51-présentation)
  - [5.1.1. Outils disponibles (Docker Desktop, Portainer)](#511-outils-disponibles-docker-desktop-portainer)
  - [5.1.2. Installation et accès](#512-installation-et-accès)
- [5.2. Gestion via l'interface](#52-gestion-via-linterface)
  - [5.2.1. Conteneurs](#521-conteneurs)
  - [5.2.2. Images](#522-images)
  - [5.2.3. Volumes](#523-volumes)
  - [5.2.4. Réseaux](#524-réseaux)
  - [Interface graphique ou ligne de commande ?](#interface-graphique-ou-ligne-de-commande-)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 5.1. Présentation

### 5.1.1. Outils disponibles (Docker Desktop, Portainer)

#### Pourquoi une interface graphique ?

La ligne de commande (chapitre 4) permet de tout faire, mais une interface graphique apporte :

| Apport | Exemple |
|---|---|
| **Vue d'ensemble** | Voir d'un coup d'œil tous les conteneurs, leur état, leurs ports, leur consommation. |
| **Découverte** | Les options disponibles sont présentées sous forme de formulaires : utile pour apprendre. |
| **Accès facilité** | Des personnes moins à l'aise avec le terminal peuvent consulter des logs ou redémarrer un service. |
| **Gestion centralisée** | Administrer plusieurs hôtes Docker (ou un cluster) depuis une seule interface. |
| **Contrôle d'accès** | Donner à des utilisateurs des droits limités, sans leur donner accès au socket Docker. |

> 📌 **À retenir** : une interface graphique **n'ajoute aucune fonctionnalité à Docker**. Elle utilise la **même API** que le client `docker` (chapitre 2) : chaque clic se traduit par un ou plusieurs appels à l'API du daemon.

```
   ┌───────────────┐   ┌───────────────┐   ┌───────────────┐
   │ Client docker │   │   Portainer   │   │Docker Desktop │
   │     (CLI)     │   │   (web)       │   │  (dashboard)  │
   └───────┬───────┘   └───────┬───────┘   └───────┬───────┘
           │                   │                   │
           └─────────── API Docker Engine ─────────┘
                               │
                       ┌───────▼───────┐
                       │    dockerd    │
                       └───────────────┘
```

#### Panorama des outils

| Outil | Type | Plateforme | Usage principal |
|---|---|---|---|
| **Docker Desktop** | Application de bureau | Windows, macOS, Linux | Poste de développement |
| **Portainer** (CE / BE) | Application web, conteneurisée | Tout hôte Docker, Swarm, Kubernetes | Administration de serveurs et de clusters |
| **Extension Docker / Container Tools de VS Code** | Extension d'éditeur | Toutes | Développement |
| **lazydocker** | Interface en mode texte (TUI) | Terminal | Administration rapide en SSH |
| **ctop** | Interface en mode texte | Terminal | Supervision des ressources (type `top`) |
| **Dockge** | Application web | Tout hôte Docker | Gestion de projets Docker Compose |
| **Cockpit** | Application web d'administration Linux | Linux | Administration système (avec un module pour Podman) |

Ce chapitre se concentre sur **Docker Desktop** (poste de travail) et **Portainer** (serveurs).

#### Docker Desktop

Docker Desktop (installation et licence : chapitre 3) intègre un **tableau de bord** (*Dashboard*) :

| Section | Contenu |
|---|---|
| **Containers** | Liste des conteneurs, regroupés par projet Compose ; état, ports (cliquables), CPU et mémoire ; actions : démarrer, arrêter, redémarrer, supprimer ; détail : logs, inspection, terminal (`exec`), fichiers, statistiques. |
| **Images** | Images locales et images de vos dépôts Docker Hub ; téléchargement, lancement d'un conteneur, suppression ; analyse des vulnérabilités (Docker Scout). |
| **Volumes** | Liste des volumes, conteneurs qui les utilisent, exploration de leur contenu, export. |
| **Builds** | Historique des constructions d'images (`docker build`). |
| **Docker Scout** | Analyse de sécurité des images. |
| **Extensions** | Outils complémentaires installables (par exemple Portainer, outils de supervision…). |

Ses points forts : intégration au poste de travail, aucune installation supplémentaire, exploration des fichiers des conteneurs et des volumes. Sa limite : il ne gère que le Docker **local** (sa propre VM) — ce n'est pas un outil d'administration de serveurs.

#### Portainer

**Portainer** est une **application web** de gestion de conteneurs, elle-même distribuée sous forme de **conteneur**. Elle peut gérer :

- un hôte Docker **local** (via le socket Docker) ;
- des hôtes Docker **distants** (via un **agent** Portainer) ;
- des clusters **Docker Swarm** et **Kubernetes** ;
- des hôtes situés derrière un pare-feu ou un NAT (via l'**Edge Agent**, qui initie lui-même la connexion vers le serveur Portainer).

| Édition | Licence | Différences principales |
|---|---|---|
| **Community Edition (CE)** | Open source, gratuite | Toutes les fonctions de gestion de base. |
| **Business Edition (BE)** | Commerciale (avec une offre gratuite limitée à quelques nœuds) | Contrôle d'accès fin (RBAC), authentification d'entreprise avancée, journal d'audit, support… |

```
                         ┌──────────────────────────────┐
     Navigateur ────────▶│ Serveur Portainer (conteneur)│
     https://…:9443      └──┬───────────────┬───────────┘
                            │               │
              /var/run/docker.sock     TCP 9001
                            │               │
                    ┌───────▼──────┐  ┌─────▼──────────────┐
                    │ Docker local │  │ Hôte distant       │
                    └──────────────┘  │ + agent Portainer  │
                                      └────────────────────┘
```

Fonctionnalités principales de Portainer CE :

| Domaine | Fonctionnalités |
|---|---|
| Conteneurs | Liste, création par formulaire, démarrage/arrêt, logs, statistiques, console, inspection, recréation, duplication |
| Images | Liste, téléchargement, construction (Dockerfile), import/export, suppression des images inutilisées |
| Volumes | Création (y compris NFS, CIFS), suppression |
| Réseaux | Création (bridge, macvlan, ipvlan, overlay), connexion/déconnexion de conteneurs |
| Stacks | Déploiement d'applications à partir de fichiers Compose (chapitre 8), y compris depuis un dépôt Git |
| Modèles | *App Templates* : applications prêtes à déployer |
| Registries | Configuration de registries privés et de leurs identifiants |
| Utilisateurs | Comptes, équipes, droits d'accès par environnement |
| Hôte | Informations sur le système et le moteur Docker, événements |

---

### 5.1.2. Installation et accès

#### Docker Desktop

Docker Desktop s'installe comme une application (chapitre 3). Le tableau de bord s'ouvre en cliquant sur l'icône de la baleine (barre des tâches ou barre de menus), puis **Go to the Dashboard**.

#### Installer Portainer CE

Portainer s'installe en **deux commandes** : un volume pour ses données, puis le conteneur.

```bash
# 1. Volume pour la base de données de Portainer (utilisateurs, paramètres, environnements…)
docker volume create portainer_data

# 2. Conteneur Portainer
docker run -d \
  --name portainer \
  --restart always \
  -p 127.0.0.1:9443:9443 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v portainer_data:/data \
  portainer/portainer-ce:lts
```

| Option | Rôle |
|---|---|
| `--restart always` | Portainer redémarre avec le système |
| `-p 127.0.0.1:9443:9443` | Interface web en **HTTPS** |
| `-v /var/run/docker.sock:/var/run/docker.sock` | Donne à Portainer l'accès à l'**API Docker** de l'hôte : c'est ce qui lui permet de tout gérer |
| `-v portainer_data:/data` | Données persistantes de Portainer |
| `portainer/portainer-ce:lts` | Version **LTS** (*Long Term Support*) de Portainer CE. Il existe aussi `:sts` (*Short Term Support*), plus récente mais supportée moins longtemps |

D'autres ports peuvent être publiés selon les besoins :

| Port | Usage |
|---|---|
| `9443` | Interface web et API, en HTTPS (certificat autosigné par défaut) |
| `9000` | Interface web en HTTP non chiffré (ancien mode, déconseillé) |
| `8000` | Tunnel des **Edge Agents** ; inutile si l'on n'utilise pas cette fonctionnalité |

```bash
docker ps --filter name=portainer
docker logs portainer
```

#### Premier accès

1. Récupérer le **jeton d'installation** (*setup token*) dans les logs de Portainer :
   ```bash
   docker logs portainer 2>&1 | grep -o 'setup_token=[0-9a-f]*'
   # setup_token=2d9c06d1d94f4cc64dc4e419ad4867ec451a6a5fcaf888d969d13d3ce5cc30bd
   ```
2. Ouvrir `https://<adresse-du-serveur>:9443` dans un navigateur.
3. Accepter l'avertissement de sécurité : le certificat est **autosigné** (voir plus bas pour le remplacer).
4. Coller le jeton d'installation, puis créer le compte **administrateur** : nom d'utilisateur (par défaut `admin`) et mot de passe d'au moins **12 caractères**.
5. Choisir **Get Started** : Portainer configure automatiquement l'environnement **local** (l'hôte Docker accessible via le socket).
6. Cliquer sur l'environnement **local** pour accéder à sa gestion.

> 📌 **Ce qui a changé dans les versions récentes de Portainer** (2.45 LTS, utilisée dans ce support) : la création du compte administrateur exige le **jeton d'installation** affiché dans les logs au démarrage. Seul quelqu'un qui a accès au serveur (et donc aux logs) peut ainsi initialiser l'instance. Sans jeton, l'API refuse : `Invalid or missing setup token`. Les versions plus anciennes n'avaient que le délai de 5 minutes ci-dessous. L'option de démarrage `--no-setup-token` désactive ce mécanisme (déconseillé). Un nouveau jeton est généré à chaque redémarrage du conteneur, tant que l'administrateur n'est pas créé.

> ⚠️ **Délai de sécurité** : si le compte administrateur n'est pas créé dans les **5 minutes** suivant le démarrage, Portainer se verrouille (*the Portainer instance timed out for security purposes* dans les logs, et `Administrator initialization timeout` en réponse à toute tentative), pour éviter qu'un inconnu ne s'empare d'une instance fraîchement installée. Il suffit de le redémarrer : `docker restart portainer`.

#### L'interface de Portainer

```
┌────────────────────┬──────────────────────────────────────────────────────┐
│ Home               │  Dashboard — environnement "local"                   │
│                    │                                                      │
│ local          ▼   │   ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐  │
│   Dashboard        │   │  Stacks  │ │Containers│ │  Images  │ │Volumes │  │
│   App Templates    │   │    0     │ │ 3 ▶2 ■1  │ │    5     │ │   2    │  │
│   Stacks           │   └──────────┘ └──────────┘ └──────────┘ └────────┘  │
│   Containers       │   ┌──────────┐                                       │
│   Images           │   │ Networks │                                       │
│   Networks         │   │    4     │                                       │
│   Volumes          │   └──────────┘                                       │
│   Events           │                                                      │
│   Host             │                                                      │
│                    │                                                      │
│ Administration     │                                                      │
│   User-related     │                                                      │
│   Environment-rel. │                                                      │
│   Registries       │                                                      │
│   Logs             │                                                      │
│   Settings         │                                                      │
└────────────────────┴──────────────────────────────────────────────────────┘
```

| Menu | Contenu |
|---|---|
| **Home** | Liste des environnements gérés (hôtes, clusters) |
| **Dashboard** | Synthèse de l'environnement sélectionné |
| **App Templates** | Modèles d'applications |
| **Stacks** | Applications Compose (chapitre 8) |
| **Containers**, **Images**, **Networks**, **Volumes** | Gestion des objets Docker |
| **Events** | Événements du daemon (équivalent de `docker events`) |
| **Host** | Informations sur l'hôte et le moteur (équivalent de `docker info`) |
| **Administration** | Utilisateurs, équipes, environnements, registries, paramètres, sauvegarde |

> 💡 L'interface de Portainer est en **anglais**. Son organisation évolue d'une version à l'autre : les noms de menus peuvent légèrement différer de ceux de ce support.

#### Gérer un hôte distant avec l'agent Portainer

Sur l'hôte distant, on lance l'**agent** :

```bash
docker run -d \
  --name portainer_agent \
  --restart always \
  -p 9001:9001 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v /var/lib/docker/volumes:/var/lib/docker/volumes \
  -v /:/host \
  portainer/agent:lts
```

Puis, dans Portainer : **Environment-related → Environments → Add environment → Docker Standalone → Agent**, en indiquant `adresse-de-l-hôte:9001`.

> ⚠️ Le port 9001 de l'agent donne un **contrôle total** de l'hôte : il ne doit être accessible **que** depuis le serveur Portainer (pare-feu, réseau d'administration). L'agent et le serveur doivent utiliser la **même version** de Portainer.

#### Sécuriser Portainer

> ⚠️ **Portainer a accès au socket Docker, donc un accès root à l'hôte** (chapitre 3). Quiconque se connecte à Portainer en tant qu'administrateur peut, par exemple, lancer un conteneur qui monte `/` de l'hôte. **Protéger Portainer, c'est protéger le serveur.**

| Mesure | Mise en œuvre |
|---|---|
| **Ne pas exposer Portainer sur Internet** | Publier le port uniquement sur la boucle locale ou un réseau d'administration : `-p 127.0.0.1:9443:9443` |
| **Accès distant par tunnel SSH** | `ssh -L 9443:localhost:9443 utilisateur@serveur`, puis `https://localhost:9443` sur le poste |
| **Mot de passe fort** | Au moins 12 caractères ; comptes nominatifs, pas de compte partagé |
| **Utiliser HTTPS** | Port 9443 ; ne pas publier le port 9000 (HTTP) |
| **Certificat valide** | Remplacer le certificat autosigné : **Settings → SSL certificate**, ou options `--sslcert` / `--sslkey` au lancement, ou placer Portainer derrière un reverse proxy (chapitre 7) |
| **Droits limités** | Créer des utilisateurs non administrateurs, avec accès restreint aux environnements nécessaires |
| **Mises à jour** | Suivre les versions LTS ; mettre à jour régulièrement |
| **Sauvegardes** | Sauvegarder la configuration (voir ci-dessous) |

> 💡 Monter le socket en lecture seule (`-v /var/run/docker.sock:/var/run/docker.sock:ro`) **ne protège de rien** : `:ro` empêche de modifier le *fichier* socket, pas d'envoyer des requêtes à l'API à travers lui.

#### Mettre à jour Portainer

Les données étant dans le volume `portainer_data`, la mise à jour consiste à **recréer le conteneur** avec la nouvelle image (comme pour la base de données du chapitre 4) :

```bash
docker pull portainer/portainer-ce:lts
docker stop portainer
docker rm portainer
docker run -d --name portainer --restart always -p 9443:9443 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v portainer_data:/data \
  portainer/portainer-ce:lts
```

#### Sauvegarder Portainer

| Méthode | Mise en œuvre |
|---|---|
| Depuis l'interface | **Settings → Backup Portainer** : télécharge une archive de la configuration, éventuellement protégée par mot de passe. Elle se restaure lors de l'installation d'une nouvelle instance (**Restore Portainer from backup**). |
| Sauvegarde du volume | Arrêter Portainer, puis archiver le volume `portainer_data` avec un conteneur `alpine` et `tar` (chapitre 4). |

---

## 5.2. Gestion via l'interface

Pour chaque type d'objet, cette section présente les actions disponibles dans **Portainer** (et dans Docker Desktop lorsqu'elles existent), et la **commande équivalente** vue au chapitre 4.

### 5.2.1. Conteneurs

#### La liste des conteneurs

**Containers** affiche un tableau des conteneurs de l'environnement :

| Colonne | Contenu |
|---|---|
| **Name** | Nom (lien vers le détail) |
| **State** | `running`, `stopped`, `paused`, `healthy`, `unhealthy`… |
| **Quick Actions** | Icônes d'accès rapide : logs, inspection, statistiques, console, attachement |
| **Stack** | Projet Compose d'appartenance |
| **Image** | Image utilisée |
| **Created** | Date de création |
| **IP Address** | Adresse IP |
| **Published Ports** | Ports publiés, cliquables |
| **Ownership** | Visibilité (administrateurs, équipes, public) |

En cochant un ou plusieurs conteneurs, des boutons d'action apparaissent :

| Bouton | Commande équivalente |
|---|---|
| **Start** | `docker start` |
| **Stop** | `docker stop` |
| **Kill** | `docker kill` |
| **Restart** | `docker restart` |
| **Pause** / **Resume** | `docker pause` / `docker unpause` |
| **Remove** | `docker rm` (option pour forcer et supprimer les volumes anonymes) |
| **Add container** | `docker run` |

> 💡 Par défaut, Portainer peut masquer certains conteneurs (par exemple lui-même). Le filtre de la liste permet d'afficher ou non les conteneurs arrêtés.

#### Créer un conteneur

**Containers → Add container** ouvre un formulaire qui reprend les options de `docker run` :

| Champ du formulaire | Option `docker run` |
|---|---|
| **Name** | `--name` |
| **Image** (et **Registry**) | `IMAGE:TAG` |
| **Always pull the image** | `--pull always` |
| **Publish all exposed network ports to random host ports** | `-P` |
| **Manual network port publishing** (host → container, TCP/UDP) | `-p HÔTE:CONTENEUR/proto` |
| **Auto remove** | `--rm` |
| **Advanced container settings** : | |
| ─ **Command & logging** : Command, Entrypoint, Working Dir, User, Console | `COMMANDE`, `--entrypoint`, `-w`, `-u`, `-i` / `-t` |
| ─ **Volumes** : container path, volume ou bind, Writable / Read-only | `-v SOURCE:DEST[:ro]` |
| ─ **Network** : réseau, hostname, DNS… | `--network`, `--hostname`, `--dns` |
| ─ **Env** : variables (ou import d'un fichier `.env`) | `-e`, `--env-file` |
| ─ **Labels** | `-l` |
| ─ **Restart policy** | `--restart` |
| ─ **Runtime & Resources** : mémoire, CPU, mode privilégié, init… | `--memory`, `--cpus`, `--privileged`, `--init` |
| ─ **Capabilities** | `--cap-add`, `--cap-drop` |

Le bouton **Deploy the container** crée et démarre le conteneur.

#### Le détail d'un conteneur

En cliquant sur le nom d'un conteneur :

| Zone | Contenu | Équivalent |
|---|---|---|
| **Actions** | Start, Stop, Kill, Restart, Pause, Resume, Remove, **Recreate**, **Duplicate/Edit** | `docker start/stop/…` |
| **Container status** | ID, nom, IP, état, date de démarrage | `docker ps`, `docker inspect` |
| **Quick actions** | **Logs**, **Inspect**, **Stats**, **Console**, **Attach** | voir tableau suivant |
| **Container details** | Image, ports, commande, entrypoint, variables, labels, politique de redémarrage | `docker inspect` |
| **Volumes** | Montages | `docker inspect` (`Mounts`) |
| **Connected networks** | Réseaux, IP ; **Join a network**, **Leave network** | `docker network connect/disconnect` |

| Action rapide | Contenu | Équivalent |
|---|---|---|
| **Logs** | Logs avec options : suivi automatique, horodatage, nombre de lignes, recherche, téléchargement | `docker logs -f -t --tail` |
| **Inspect** | JSON complet, en arbre ou en texte | `docker inspect` |
| **Stats** | Graphiques CPU, mémoire, réseau, E/S en temps réel, et processus | `docker stats`, `docker top` |
| **Console** | Terminal dans le navigateur, avec choix de la commande (`/bin/sh`, `/bin/bash`…) et de l'utilisateur | `docker exec -it` |
| **Attach** | Rattachement au processus principal | `docker attach` |

#### Recréer et dupliquer : attention

| Action | Effet réel |
|---|---|
| **Recreate** | Supprime le conteneur et en crée un **nouveau** avec la même configuration, en option avec une version à jour de l'image (**Re-pull image**). Utile pour mettre à jour l'image. |
| **Duplicate/Edit** | Ouvre le formulaire de création prérempli. On peut modifier la configuration (ports, variables…) puis **remplacer** le conteneur existant (même nom) ou en créer un nouveau. |

> ⚠️ Ces deux actions **suppriment le conteneur** et en créent un nouveau, exactement comme on le ferait en ligne de commande (chapitre 4 : la configuration d'un conteneur ne se modifie pas). **Tout ce qui se trouve dans la couche en écriture est perdu** ; seules les données des volumes sont conservées. L'interface donne l'illusion d'une « modification », mais le conteneur change d'ID.

#### Dans Docker Desktop

La vue **Containers** propose les mêmes actions de base (démarrer, arrêter, redémarrer, supprimer), un lien direct vers les ports publiés, et pour chaque conteneur les onglets **Logs**, **Inspect**, **Bind mounts**, **Exec** (terminal), **Files** (explorateur du système de fichiers du conteneur, avec édition et téléchargement) et **Stats**. La création d'un conteneur se fait depuis la vue **Images** (bouton **Run**), avec un formulaire plus simple (nom, ports, volumes, variables).

---

### 5.2.2. Images

#### La liste des images

**Images** affiche les images locales : ID, tags, taille, date de création, et un indicateur **Unused** pour les images utilisées par aucun conteneur.

| Action | Équivalent |
|---|---|
| **Pull image** (avec choix du registry) | `docker pull` |
| **Remove** (option **Force**) | `docker rmi` (`-f`) |
| Filtre **Unused** puis **Remove** | `docker image prune -a` |
| **Build a new image** | `docker build` |
| **Import** (archive `.tar`) | `docker load` |
| **Export** (archive `.tar`) | `docker save` |

#### Le détail d'une image

| Zone | Contenu | Équivalent |
|---|---|---|
| **Image tags** | Tags de l'image ; ajout d'un tag ; **push** vers un registry | `docker tag`, `docker push` |
| **Image details** | ID, parent, taille, date, système, architecture | `docker image inspect` |
| **Dockerfile details** | Commande, entrypoint, ports exposés, variables, volumes déclarés | `docker image inspect` (`Config`) |
| **Image layers** | Couches et instructions qui les ont créées | `docker history` |

#### Construire une image

**Images → Build a new image** propose trois sources pour le Dockerfile :

| Méthode | Description |
|---|---|
| **Web editor** | Saisie du Dockerfile dans l'éditeur du navigateur |
| **Upload** | Envoi d'un Dockerfile ou d'une archive contenant le contexte de build |
| **URL** | Dépôt Git ou archive accessible par URL |

On indique le **nom** de l'image (`monapp:1.0`), puis **Build the image** : le journal de construction s'affiche. La construction d'images est le sujet du **chapitre 6**.

#### Registries

**Registries** (menu d'administration) permet d'enregistrer des registries privés (Docker Hub authentifié, GitLab, GHCR, Quay, AWS ECR, registry personnalisé…) et leurs identifiants. Ils sont ensuite proposés lors des téléchargements et des créations de conteneurs. L'identification à Docker Hub permet aussi de lever les limites de téléchargement anonymes (chapitre 2).

#### Dans Docker Desktop

La vue **Images** liste les images locales (et celles de vos dépôts Docker Hub), avec pour chacune : lancement d'un conteneur (**Run**), suppression, détail des couches, **analyse des vulnérabilités** (Docker Scout) et nettoyage des images inutilisées.

---

### 5.2.3. Volumes

#### La liste des volumes

**Volumes** affiche les volumes : nom, stack, driver, point de montage sur l'hôte, date de création, et l'indicateur **Unused**.

| Action | Équivalent |
|---|---|
| **Add volume** | `docker volume create` |
| **Remove** | `docker volume rm` |
| Filtre **Unused** puis **Remove** | `docker volume prune -a` |

> ⚠️ Supprimer un volume depuis l'interface est aussi **définitif** qu'en ligne de commande : deux clics suffisent à effacer une base de données. Vérifiez qu'aucune donnée utile ne s'y trouve.

#### Créer un volume

Le formulaire **Add volume** demande :

| Champ | Rôle |
|---|---|
| **Name** | Nom du volume |
| **Driver** | `local` par défaut |
| **Driver options** | Options du driver, par exemple pour monter un partage réseau |
| **Use NFS volume** / **Use CIFS volume** | Assistants pour créer un volume stocké sur un partage **NFS** ou **SMB/CIFS** |

Un volume NFS créé ainsi correspond à :

```bash
docker volume create --driver local \
  --opt type=nfs \
  --opt o=addr=192.168.1.20,rw,nfsvers=4 \
  --opt device=:/exports/donnees \
  donnees-nfs
```

#### Le détail d'un volume

Le détail affiche le driver, le point de montage, les options, et la liste des **conteneurs qui utilisent le volume** (avec leur chemin de montage). C'est l'équivalent de `docker volume inspect` complété par `docker ps --filter volume=<nom>`.

> 💡 Portainer peut **parcourir le contenu** d'un volume (**Browse**) lorsque l'environnement est géré via un **agent** (qui monte `/var/lib/docker/volumes`). Avec un environnement local géré par le seul socket, cette fonction n'est pas disponible. Docker Desktop, lui, permet d'explorer le contenu des volumes et de les **exporter**.

---

### 5.2.4. Réseaux

#### La liste des réseaux

**Networks** affiche les réseaux : nom, stack, driver, attribution des adresses (sous-réseau, passerelle), et l'indicateur indiquant les réseaux créés par Docker (`bridge`, `host`, `none`), qui ne peuvent pas être supprimés.

| Action | Équivalent |
|---|---|
| **Add network** | `docker network create` |
| **Remove** | `docker network rm` |

#### Créer un réseau

| Champ du formulaire | Option `docker network create` |
|---|---|
| **Name** | nom |
| **Driver** : `bridge`, `macvlan`, `ipvlan`, `overlay` | `--driver` |
| **IPV4 Network configuration** : Subnet, Gateway, IP range, Exclude IPs | `--subnet`, `--gateway`, `--ip-range`, `--aux-address` |
| **Enable IPV6** | `--ipv6` |
| **Labels** | `--label` |
| **Isolated network** | `--internal` (pas d'accès vers l'extérieur) |
| **Enable manual container attachment** | `--attachable` (réseaux overlay) |

#### Le détail d'un réseau

Le détail affiche la configuration (driver, sous-réseau, passerelle, options) et la liste des **conteneurs connectés**, avec leur adresse IP et leur adresse MAC. Un bouton permet de **déconnecter** un conteneur (`docker network disconnect`).

Pour **connecter** un conteneur à un réseau supplémentaire : détail du **conteneur** → **Connected networks** → **Join a network** (`docker network connect`).

Les réseaux sont détaillés au **chapitre 7**.

---

### Interface graphique ou ligne de commande ?

| Critère | Interface graphique | Ligne de commande / fichiers |
|---|---|---|
| **Apprentissage** | ✅ Options visibles, découverte facile | Nécessite de connaître les commandes |
| **Vue d'ensemble, supervision rapide** | ✅ Excellente | Moins lisible |
| **Accès délégué** (équipes, droits limités) | ✅ Portainer (utilisateurs, équipes) | Accès au socket = root |
| **Reproductibilité** | ❌ Une suite de clics ne se rejoue pas | ✅ Commandes, scripts, fichiers Compose versionnés |
| **Traçabilité** | Limitée | ✅ Historique Git, revue de code |
| **Automatisation** (CI/CD) | ❌ | ✅ |
| **Rapidité pour un expert** | Plus lente | ✅ |
| **Fonctions avancées** | Partielles | ✅ Complètes |
| **Disponibilité** | Dépend du conteneur Portainer et du navigateur | ✅ Toujours disponible en SSH |

> 📌 **À retenir — bonne pratique** : utilisez l'interface graphique pour **observer**, **diagnostiquer** et réaliser des **actions ponctuelles** (redémarrer un service, consulter des logs). Décrivez vos **déploiements** dans des **fichiers versionnés** (Compose, chapitre 8) appliqués en ligne de commande ou par la CI/CD. Portainer sait d'ailleurs déployer des stacks directement depuis un dépôt Git, ce qui concilie les deux approches.

---

## Résumé

- Une interface graphique utilise la **même API** que le client `docker` : elle facilite l'usage de Docker, sans lui ajouter de fonctionnalités.
- **Docker Desktop** intègre un tableau de bord pour le Docker **local** du poste de travail (conteneurs, images, volumes, builds, Scout, extensions).
- **Portainer CE** est une application web open source, distribuée en conteneur, qui gère des hôtes Docker locaux ou distants (agent), Swarm et Kubernetes.
- Installation : un volume `portainer_data` et un conteneur `portainer/portainer-ce:lts` avec le socket Docker monté ; accès en HTTPS sur le port 9443 ; compte administrateur à créer dans les 5 minutes.
- **Portainer a un accès root à l'hôte** via le socket : ne pas l'exposer sur Internet, publier son port sur `127.0.0.1` et y accéder par tunnel SSH, utiliser des mots de passe forts, le mettre à jour et le sauvegarder.
- Chaque action de l'interface correspond à une commande : **Add container** = `docker run`, **Console** = `docker exec`, **Stats** = `docker stats`, **Pull image** = `docker pull`, **Add volume** = `docker volume create`, **Join a network** = `docker network connect`…
- **Recreate** et **Duplicate/Edit** **remplacent** le conteneur : la couche en écriture est perdue.
- L'interface sert à **observer et agir ponctuellement** ; les déploiements se décrivent dans des **fichiers versionnés**.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Agent Portainer** | Conteneur installé sur un hôte distant, qui permet au serveur Portainer de le gérer (port 9001). |
| **App Templates** | Modèles d'applications prêtes à déployer proposés par Portainer. |
| **Certificat autosigné** | Certificat TLS signé par son propre émetteur et non par une autorité reconnue : la connexion est chiffrée, mais le navigateur ne peut pas vérifier l'identité du serveur. |
| **Dashboard** | Tableau de bord : vue de synthèse d'une interface d'administration. |
| **Edge Agent** | Agent Portainer qui initie lui-même la connexion vers le serveur, pour gérer des hôtes situés derrière un NAT ou un pare-feu. |
| **Environnement** (Portainer) | Hôte Docker, cluster Swarm ou cluster Kubernetes géré par Portainer. |
| **LTS / STS** | *Long Term Support* / *Short Term Support* : versions maintenues longtemps / versions plus récentes maintenues peu de temps. |
| **Portainer CE / BE** | *Community Edition* (open source, gratuite) / *Business Edition* (commerciale). |
| **RBAC** | *Role-Based Access Control* : contrôle d'accès basé sur des rôles. |
| **Stack** | Application multi-conteneurs décrite par un fichier Compose (chapitre 8). |
| **Tunnel SSH** | Redirection d'un port local vers un port distant à travers une connexion SSH chiffrée (`ssh -L`). |
| **TUI** | *Text User Interface* : interface interactive en mode texte, dans un terminal. |

---

## Travaux pratiques

> Prérequis : Docker installé (chapitre 3), un navigateur web ayant accès à la machine Docker. Si Docker tourne dans une VM sans interface graphique, l'accès se fait depuis le navigateur de votre poste, vers l'adresse IP de la VM.
>
> Solutions : [Exercices/05_InterfaceDAdministration.md](Exercices/05_InterfaceDAdministration.md)

### TP 1 — Installer Portainer CE

1. Installez Portainer CE (version LTS) avec un volume pour ses données et une politique de redémarrage.
2. Attendez plus de 5 minutes avant de vous connecter. Que se passe-t-il ? Comment y remédier ?
3. Créez le compte administrateur, connectez-vous à l'environnement local et relevez sur le tableau de bord le nombre de conteneurs, d'images, de volumes et de réseaux. Vérifiez ces chiffres en ligne de commande.
4. Consultez la page **Host** : retrouvez la version de Docker, le driver de stockage et le nombre de CPU. Quelle commande donne les mêmes informations ?

### TP 2 — Gérer des conteneurs

1. Depuis Portainer, créez un conteneur `tp2-web` à partir de `nginx:1.27`, publié sur le port 8085, avec la variable `SITE=formation` et la politique de redémarrage `Unless stopped`. Vérifiez son fonctionnement avec un navigateur ou `curl`.
2. En ligne de commande, retrouvez la configuration de `tp2-web` (ports, variable, politique de redémarrage) et vérifiez qu'elle correspond au formulaire.
3. Depuis Portainer : consultez ses logs après quelques requêtes, ses statistiques, puis ouvrez une console pour créer un fichier `/tmp/portainer.txt`.
4. Avec **Duplicate/Edit**, changez le port publié en 8086 en remplaçant le conteneur. Relevez l'ID du conteneur avant et après. Le fichier `/tmp/portainer.txt` existe-t-il toujours ? Expliquez.
5. Arrêtez puis supprimez `tp2-web` depuis Portainer. Vérifiez en ligne de commande.

### TP 3 — Gérer des images

1. Depuis Portainer, téléchargez les images `httpd:2.4` et `alpine:3.22`.
2. Consultez le détail de `httpd:2.4` : relevez sa taille, son nombre de couches, sa commande par défaut et ses ports exposés. Retrouvez ces informations en ligne de commande.
3. Ajoutez à `alpine:3.22` le tag `formation/alpine:tp3`. Combien d'images apparaissent ? Combien d'espace disque supplémentaire est utilisé ?
4. Construisez avec l'éditeur web une image `formation/bonjour:1.0` à partir de ce Dockerfile, puis lancez-la en ligne de commande :
   ```dockerfile
   FROM alpine:3.22
   CMD ["echo", "Bonjour depuis une image construite dans Portainer"]
   ```
5. Supprimez toutes les images inutilisées depuis l'interface.

### TP 4 — Gérer volumes et réseaux

1. Depuis Portainer, créez un volume `tp4-data` et un réseau bridge `tp4-net` avec le sous-réseau `10.210.0.0/24` et la passerelle `10.210.0.1`.
2. Créez depuis Portainer un conteneur `tp4-a` (`alpine:3.22`, commande `sleep infinity`) connecté à `tp4-net`, avec le volume `tp4-data` monté sur `/data`. Créez de même `tp4-b`, sur le réseau `bridge` par défaut.
3. Depuis la console de `tp4-a`, écrivez un fichier dans `/data` et essayez de joindre `tp4-b` par son nom. Que se passe-t-il ?
4. Connectez `tp4-b` au réseau `tp4-net` depuis l'interface, puis réessayez. Quelles adresses IP a `tp4-b` ?
5. Consultez le détail du volume et du réseau : quels conteneurs les utilisent ?
6. Tentez de supprimer le volume `tp4-data` depuis Portainer. Que se passe-t-il ? Nettoyez tous les objets du TP.

### TP 5 — Sécuriser Portainer

1. En tant qu'administrateur Portainer, démontrez que Portainer donne un accès root à l'hôte : créez depuis l'interface un conteneur qui lit le fichier `/etc/shadow` de l'hôte.
2. Créez un utilisateur Portainer `lecteur` non administrateur. Connectez-vous avec ce compte : que voit-il ?
3. Recréez le conteneur Portainer pour que son interface ne soit accessible que depuis l'hôte. Vos paramètres et utilisateurs sont-ils conservés ?
4. Depuis votre poste, accédez à Portainer par un tunnel SSH.
5. Réalisez une sauvegarde de la configuration de Portainer depuis l'interface.

### TP 6 — Interface et ligne de commande

1. Ouvrez la page **Events** de Portainer. En ligne de commande, lancez puis supprimez un conteneur `tp6-cli`. Que montre Portainer ?
2. Comparez avec la sortie de `docker events` pendant que vous démarrez et arrêtez un conteneur depuis Portainer.
3. (Facultatif, avec Docker Desktop) Lancez un conteneur `nginx` publié sur un port, puis, depuis le tableau de bord de Docker Desktop, ouvrez le site, consultez les logs, explorez les fichiers du conteneur et modifiez la page d'accueil.
4. Désinstallez proprement Portainer (conteneur, volume, image).

---

➡️ **Chapitre suivant** : [6. Images Docker](06_ImagesDocker.md)
