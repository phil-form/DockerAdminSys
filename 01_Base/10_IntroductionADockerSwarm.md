# Chapitre 10 — Introduction à Docker Swarm

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - expliquer pourquoi un orchestrateur est nécessaire au-delà d'un hôte unique ;
> - décrire les concepts de Docker Swarm : nœuds (managers, workers), services, tâches, état désiré ;
> - initialiser un cluster Swarm, y ajouter des nœuds et déployer un premier service ;
> - observer la mise à l'échelle, la répartition de charge (*routing mesh*) et l'autoréparation ;
> - comparer Docker Swarm et Kubernetes, et choisir l'outil adapté à un contexte.

> 💡 Ce chapitre est un **survol**. L'orchestration avec Swarm (stacks, mises à jour progressives, retour arrière, contrôles de santé, placement, haute disponibilité, quorum Raft) est approfondie dans la **formation avancée**.

---

## Sommaire

- [Pourquoi un orchestrateur ?](#pourquoi-un-orchestrateur-)
- [10.1. Survol de Docker Swarm](#101-survol-de-docker-swarm)
  - [10.1.1. Concepts : nœuds, services, tâches](#1011-concepts--nœuds-services-tâches)
  - [10.1.2. Initialiser un cluster (`docker swarm init`)](#1012-initialiser-un-cluster-docker-swarm-init)
- [10.2. Docker Swarm vs Kubernetes](#102-docker-swarm-vs-kubernetes)
  - [10.2.1. Complexité et courbe d'apprentissage](#1021-complexité-et-courbe-dapprentissage)
  - [10.2.2. Fonctionnalités](#1022-fonctionnalités)
  - [10.2.3. Cas d'usage de chacun](#1023-cas-dusage-de-chacun)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Pourquoi un orchestrateur ?

Jusqu'ici, tous les conteneurs tournaient sur **un seul hôte**, pilotés par `docker run` ou Docker Compose. Cette approche atteint vite ses limites en production :

| Limite d'un hôte unique | Conséquence |
|---|---|
| **Point de défaillance unique** | Si la machine tombe (panne, maintenance, mise à jour du noyau), **toute** l'application est indisponible. |
| **Capacité limitée** | Impossible d'absorber une charge supérieure à ce que supporte une machine. |
| **Redémarrage local seulement** | Les politiques `restart` relancent un conteneur sur **la même** machine ; si elle est hors service, rien ne se passe. |
| **Mises à jour avec interruption** | Recréer un conteneur l'interrompt quelques secondes (chapitre 8). |
| **Placement manuel** | Répartir des conteneurs sur plusieurs machines « à la main » est fastidieux et fragile. |

Un **orchestrateur** gère un **groupe de machines** (un **cluster**) comme une seule ressource : on lui décrit l'**état souhaité** (« 6 répliques de ce service, accessibles sur le port 8080 »), et il se charge de placer les conteneurs, de les surveiller, de les remplacer en cas de panne, de répartir le trafic et de mettre à jour les applications progressivement.

```
                Sans orchestrateur                               Avec orchestrateur

   ┌──────────────────────────┐                     ┌──────────────────────────────────────┐
   │ Hôte unique              │                     │        Orchestrateur (managers)      │
   │  web  web  db            │                     │   « 6 répliques de web, 1 de db »    │
   └──────────────────────────┘                     └───────┬──────────────┬───────────────┘
   Panne de l'hôte = tout s'arrête                          │              │
                                                    ┌───────▼─────┐ ┌──────▼──────┐ ┌─────────────┐
                                                    │   Nœud 1    │ │   Nœud 2    │ │   Nœud 3    │
                                                    │  web  web   │ │  web  web   │ │  web  db    │
                                                    └─────────────┘ └─────────────┘ └─────────────┘
                                                    Panne d'un nœud = ses conteneurs sont
                                                    recréés automatiquement sur les autres
```

Les deux orchestrateurs les plus connus sont **Docker Swarm**, intégré à Docker, et **Kubernetes**.

---

## 10.1. Survol de Docker Swarm

### 10.1.1. Concepts : nœuds, services, tâches

#### Le mode Swarm

**Docker Swarm** (ou « mode Swarm ») est l'orchestrateur **intégré à Docker Engine** : aucun logiciel supplémentaire à installer. Une simple commande transforme un ou plusieurs hôtes Docker en cluster.

> 📌 **Ce qui a changé avec Docker 1.12 (2016)** : il a existé un premier produit, aujourd'hui appelé **« Swarm classique »** (*classic Swarm*, 2014), installé à part, qui regroupait plusieurs daemons Docker derrière une API unique. Il est **abandonné**. Le **mode Swarm**, intégré à Docker Engine depuis la version 1.12, est l'outil actuel ; c'est de lui qu'il est question dans cette formation. Il continue d'être maintenu dans le projet Moby et Docker Engine (version 29 à la date de rédaction).

#### Les nœuds

Un **nœud** (*node*) est une machine (physique ou virtuelle) qui exécute Docker Engine et fait partie du cluster. Il a l'un de ces deux rôles :

| Rôle | Responsabilités |
|---|---|
| **Manager** | Maintient l'**état du cluster**, reçoit les commandes d'administration (`docker service …`, `docker node …`), décide du placement des conteneurs (**ordonnancement**, *scheduling*), surveille les nœuds. Un manager exécute aussi des conteneurs (par défaut). |
| **Worker** | **Exécute** les conteneurs que les managers lui confient, et rend compte de leur état. Il ne peut pas administrer le cluster. |

```
                     ┌─────────────────────────────────────────┐
                     │                MANAGERS                 │
                     │  ┌─────────┐   ┌─────────┐   ┌───────┐  │
   docker service ──▶│  │ Leader  │◀─▶│ Manager │◀─▶│Manager│  │   État du cluster répliqué
   docker node    ──▶│  └────┬────┘   └─────────┘   └───────┘  │   (algorithme Raft)
                     └───────┼─────────────────────────────────┘
                             │ ordres (tâches à exécuter)
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
        ┌──────────┐   ┌──────────┐   ┌──────────┐
        │ Worker 1 │   │ Worker 2 │   │ Worker 3 │     Exécutent les conteneurs
        └──────────┘   └──────────┘   └──────────┘
```

Les managers se répliquent l'état du cluster avec l'algorithme de consensus **Raft**. L'un d'eux est le **leader**. Pour tolérer la panne d'un manager, il en faut **3** (ou 5) : le cluster reste administrable tant qu'une **majorité** (le **quorum**) de managers est disponible. Ces notions sont détaillées dans la formation avancée.

| Nombre de managers | Pannes de managers tolérées |
|---|---|
| 1 | 0 (pour un laboratoire) |
| 3 | 1 |
| 5 | 2 |

#### Services et tâches

Dans un cluster, on ne lance plus des **conteneurs**, mais des **services**.

| Concept | Définition | Analogie |
|---|---|---|
| **Service** | La **description** d'une application à exécuter : image, nombre de répliques, ports, réseaux, volumes, variables, contraintes… C'est l'**état désiré**. | La commande passée |
| **Tâche** (*task*) | Une **unité de travail** créée par un manager pour réaliser le service : « exécuter **une** réplique de ce service sur **ce** nœud ». Chaque tâche correspond à **un conteneur**. | Une ligne de la commande, confiée à un atelier |
| **Conteneur** | Le conteneur réel, lancé par le nœud qui a reçu la tâche. | L'objet fabriqué |

```
   Service "web" : image nginx, 3 répliques, port 8080
          │
          ├── Tâche web.1 ──▶ nœud manager1 ──▶ conteneur web.1.yxcib31qk9zu…
          ├── Tâche web.2 ──▶ nœud worker1  ──▶ conteneur web.2.uc7z577swkwb…
          └── Tâche web.3 ──▶ nœud worker2  ──▶ conteneur web.3.tfh85h6rx6aq…
```

Deux **modes** de service :

| Mode | Comportement | Usage |
|---|---|---|
| **Répliqué** (*replicated*, par défaut) | Un **nombre fixé** de répliques, réparties par le manager sur les nœuds disponibles | Applications web, API, workers… |
| **Global** | **Une** réplique sur **chaque** nœud (y compris les nœuds ajoutés plus tard) | Agents de supervision, collecteurs de logs |

#### État désiré et réconciliation

Le principe fondamental d'un orchestrateur est la **boucle de réconciliation** : les managers comparent en permanence l'**état désiré** (ce que décrivent les services) et l'**état réel** (ce qui tourne effectivement), et corrigent les écarts.

```
   ┌────────────────────┐        compare         ┌────────────────────┐
   │   ÉTAT DÉSIRÉ      │ ─────────────────────▶ │    ÉTAT RÉEL       │
   │ web : 6 répliques  │                        │ web : 5 conteneurs │
   └────────────────────┘                        └─────────┬──────────┘
             ▲                                             │ écart : 1 manquant
             │                                             ▼
   docker service scale              ┌─────────────────────────────────────────┐
   docker service update             │ Le manager crée une nouvelle tâche et   │
                                     │ la place sur un nœud disponible         │
                                     └─────────────────────────────────────────┘
```

| Événement | Réaction de Swarm |
|---|---|
| Un conteneur s'arrête ou est supprimé | Une **nouvelle tâche** remplace l'ancienne (marquée `Failed` ou `Shutdown`) |
| Un nœud tombe | Ses tâches sont **recréées sur les autres nœuds** |
| On change le nombre de répliques | Des tâches sont créées ou supprimées |
| On change l'image | Les tâches sont **remplacées progressivement** (*rolling update*) |

> 📌 **À retenir** : avec Swarm, on ne gère plus des conteneurs individuels. Un conteneur supprimé « à la main » est **aussitôt remplacé** : pour arrêter une application, on modifie ou on supprime le **service**.

#### Réseau : overlay et routing mesh

| Mécanisme | Rôle |
|---|---|
| **Réseau overlay** | Réseau virtuel **étendu sur tous les nœuds** (tunnels VXLAN) : les conteneurs d'un service communiquent entre eux et avec ceux des autres services par leur **nom de service**, quel que soit le nœud où ils tournent (chapitre 7). |
| **Réseau `ingress`** | Réseau overlay spécial, créé à l'initialisation, qui transporte le trafic des ports publiés. |
| **Routing mesh** | Un port publié par un service est ouvert sur **tous les nœuds** du cluster, même ceux qui n'exécutent aucune réplique : la requête est redirigée vers une réplique, avec une **répartition de charge** entre elles. |
| **VIP** (*Virtual IP*) | Chaque service reçoit une adresse IP virtuelle unique ; les requêtes vers son nom sont réparties entre ses répliques. |

```
   Client ──▶ worker2:8080 ─┐     (worker2 n'exécute pas forcément de réplique)
   Client ──▶ worker1:8080 ─┼──▶ réseau ingress ──▶ répartition ──▶ web.1 / web.2 / web.3
   Client ──▶ manager1:8080 ┘
```

#### Les autres objets de Swarm

| Objet | Rôle | Voir |
|---|---|---|
| **Stack** | Ensemble de services, réseaux, volumes, décrits dans un fichier **Compose** et déployés ensemble (`docker stack deploy`) | 10.1.2, formation avancée |
| **Secret** | Donnée sensible (mot de passe, clé) chiffrée dans le cluster et montée comme un fichier dans les conteneurs autorisés | Formation avancée |
| **Config** | Fichier de configuration distribué aux conteneurs | Formation avancée |

---

### 10.1.2. Initialiser un cluster (`docker swarm init`)

#### Prérequis

- **Docker Engine** installé sur chaque machine (chapitre 3), de préférence dans la **même version** ;
- des **adresses IP fixes** pour les nœuds, joignables entre eux ;
- les **ports** suivants ouverts entre les nœuds :

| Port | Protocole | Usage |
|---|---|---|
| **2377** | TCP | Administration du cluster (communication avec les managers) |
| **7946** | TCP et UDP | Communication entre les nœuds (découverte, état) |
| **4789** | UDP | Trafic des réseaux overlay (VXLAN) |

> ⚠️ L'option `live-restore` du daemon (chapitre 3) est **incompatible** avec le mode Swarm : retirez-la de `daemon.json` avant d'initialiser le cluster.

> 💡 **Laboratoire** : le répertoire `lab/` de ce support contient un `Vagrantfile` qui crée trois VM Debian 13 avec Docker : `manager1` (192.168.56.111), `worker1` (.112) et `worker2` (.113). Un cluster Swarm fonctionne aussi sur **une seule machine** (un nœud à la fois manager et worker), ce qui suffit pour découvrir les commandes.

#### Initialiser le cluster sur le premier manager

```bash
docker swarm init
```

Sur une machine qui possède **plusieurs interfaces réseau** (cas fréquent : VM avec une interface NAT et une interface privée, serveur avec plusieurs réseaux), Docker ne sait pas quelle adresse annoncer aux autres nœuds :

```
Error response from daemon: could not choose an IP address to advertise since this system has multiple addresses on different interfaces (10.0.2.15 on eth0 and 192.168.56.111 on eth1) - specify one with --advertise-addr
```

> 💡 Le message varie selon la configuration : si l'interface par défaut porte **plusieurs adresses IPv6** (cas des VM VirtualBox récentes), Docker se plaint de `multiple addresses on interface eth0 (fd17:… and fd17:…)`. Le remède est le même.

On précise l'adresse **joignable par les autres nœuds** avec `--advertise-addr` :

```bash
docker swarm init --advertise-addr 192.168.56.111
```

```
Swarm initialized: current node (rbqm3uixej2jaf9rfcljmqw4z) is now a manager.

To add a worker to this swarm, run the following command:

    docker swarm join --token SWMTKN-1-3embaj6jv810ynpfzoumhuzj3seye8y3x2qjyglcyakxh9tiww-b6j5d2p4rgnk6y4xarxw80u0h 192.168.56.111:2377

To add a manager to this swarm, run 'docker swarm join-token manager' and follow the instructions.
```

Le nœud est désormais **manager** (et leader) d'un cluster d'un seul nœud. Docker a créé deux réseaux :

```bash
docker network ls
```

```
NETWORK ID     NAME              DRIVER    SCOPE
07e0ca906ed4   bridge            bridge    local
04e0943df8f1   docker_gwbridge   bridge    local
1c9dd7733c7a   host              host      local
qrshp0rwiuev   ingress           overlay   swarm
289e3ced8a96   none              null      local
```

| Réseau | Rôle |
|---|---|
| `ingress` | Réseau overlay du routing mesh (ports publiés), portée `swarm` |
| `docker_gwbridge` | Pont local qui relie les réseaux overlay à l'interface physique de chaque nœud |

> 💡 `docker_gwbridge` est créé de façon **asynchrone** : juste après `docker swarm init`, il peut manquer à la liste ; il apparaît quelques secondes plus tard. Il **subsiste** après `docker swarm leave` (`docker network rm docker_gwbridge` pour le retirer).

#### Ajouter des nœuds

Le **jeton** (*join token*) affiché par `init` permet de rejoindre le cluster. Il existe un jeton pour les **workers** et un pour les **managers** :

```bash
docker swarm join-token worker          # Réaffiche la commande pour un worker
docker swarm join-token manager         # Commande pour un manager
docker swarm join-token -q worker       # Uniquement le jeton (scripts)
docker swarm join-token --rotate worker # Invalide l'ancien jeton et en génère un nouveau
```

Après une rotation, l'ancien jeton est refusé : `A valid join token is necessary to join this cluster`. Les nœuds **déjà membres** ne sont pas affectés.

Sur chaque worker :

```bash
docker swarm join --token SWMTKN-1-3embaj6jv810…-b6j5d2p4rgnk… 192.168.56.111:2377
# This node joined a swarm as a worker.
```

> ⚠️ Le jeton est un **secret** : quiconque le possède (et peut joindre le port 2377) peut faire entrer une machine dans le cluster, et y recevoir des conteneurs, voire l'administrer avec le jeton manager. Ne le publiez pas ; changez-le (`--rotate`) s'il a fuité.

#### Les nœuds du cluster

```bash
docker node ls          # Sur un MANAGER
```

```
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
rbqm3uixej2jaf9rfcljmqw4z *   manager1   Ready     Active         Leader           29.9.1
we9td6k2y9n54zcbp7ga9y1pe     worker1    Ready     Active                          29.9.1
0h9hhdtvrnnkjeqxjpq7oy2n0     worker2    Ready     Active                          29.9.1
```

| Colonne | Valeurs |
|---|---|
| `*` | Le nœud sur lequel la commande est exécutée |
| `STATUS` | `Ready` (joignable), `Down` (injoignable) |
| `AVAILABILITY` | `Active` (reçoit des tâches), `Pause` (ne reçoit plus de nouvelles tâches), `Drain` (ses tâches sont déplacées ailleurs, pour une maintenance) |
| `MANAGER STATUS` | `Leader`, `Reachable` (autre manager), vide pour un worker |

Les commandes d'administration ne fonctionnent **que sur un manager** :

```bash
docker node ls        # Sur un worker
# Error response from daemon: This node is not a swarm manager. Worker nodes can't be used to view or modify cluster state. Please run this command on a manager node or promote the current node to a manager.
```

```bash
docker info --format 'Swarm={{.Swarm.LocalNodeState}} Manager={{.Swarm.ControlAvailable}} Nœuds={{.Swarm.Nodes}} Managers={{.Swarm.Managers}}'
# Swarm=active Manager=true Nœuds=3 Managers=1
```

#### Un premier service

```bash
docker service create --name web --replicas 3 --publish 8080:80 nginx:1.27-alpine
```

```
verify: Service bbds8e4e634e08mz6opsl6w4f converged
```

| Option | Équivalent `docker run` | Rôle |
|---|---|---|
| `--name web` | `--name` | Nom du service |
| `--replicas 3` | — | Nombre de répliques (tâches) |
| `--publish 8080:80` | `-p` | Port publié sur **tous** les nœuds (routing mesh) |
| `--mode global` | — | Une réplique par nœud |
| `--env`, `--mount`, `--network`, `--constraint`… | `-e`, `--mount`, `--network` | Configuration (formation avancée) |

```bash
docker service ls
```

```
ID             NAME      MODE         REPLICAS   IMAGE               PORTS
bbds8e4e634e   web       replicated   3/3        nginx:1.27-alpine   *:8080->80/tcp
```

```bash
docker service ps web           # Les tâches du service, et leur nœud
```

```
ID             NAME      IMAGE               NODE       DESIRED STATE   CURRENT STATE           ERROR     PORTS
uc7z577swkwb   web.1     nginx:1.27-alpine   worker1    Running         Running 5 seconds ago
tfh85h6rx6aq   web.2     nginx:1.27-alpine   worker2    Running         Running 6 seconds ago
yxcib31qk9zu   web.3     nginx:1.27-alpine   manager1   Running         Running 5 seconds ago
```

Les trois répliques ont été **réparties** sur les trois nœuds. Sur chaque nœud, ce sont des conteneurs ordinaires :

```bash
docker ps --format '{{.Names}} {{.Status}}'      # Sur worker1
# web.1.uc7z577swkwbm5yzg9j8k5uuf Up 14 seconds
```

#### Le routing mesh

Le port 8080 répond sur **chacun** des nœuds :

```bash
for ip in 192.168.56.111 192.168.56.112 192.168.56.113; do
  curl -s http://$ip:8080 | grep -o '<title>[^<]*'
done
# <title>Welcome to nginx!
# <title>Welcome to nginx!
# <title>Welcome to nginx!
```

#### Mise à l'échelle

```bash
docker service scale web=6
docker service ps web --format '{{.Name}} {{.Node}} {{.CurrentState}}'
```

```
web.1 worker1 Running 13 seconds ago
web.2 worker2 Running 14 seconds ago
web.3 manager1 Running 12 seconds ago
web.4 worker1 Running 5 seconds ago
web.5 worker2 Running 4 seconds ago
web.6 manager1 Running 5 seconds ago
```

#### Autoréparation

**Un conteneur disparaît** (supprimé à la main sur `worker1`, ou planté) :

```bash
docker service ps web --format '{{.Name}} {{.Node}} {{.DesiredState}} {{.CurrentState}} {{.Error}}'
```

```
web.4 worker1 Running Running 4 seconds ago
web.4 worker1 Shutdown Failed 9 seconds ago "task: non-zero exit (137)"
…
```

La tâche `web.4` a échoué ; le manager a créé une **nouvelle** tâche `web.4` pour revenir à 6 répliques. L'historique conserve l'ancienne, avec son erreur.

**Un nœud tombe** (`worker2` arrêté) :

```bash
docker node ls --format '{{.Hostname}} {{.Status}}'
# manager1 Ready
# worker1 Ready
# worker2 Down

docker service ps web --filter desired-state=running --format '{{.Name}} {{.Node}}'
# web.1 worker1
# web.2 worker1        ← déplacée depuis worker2
# web.3 manager1
# web.4 worker1
# web.5 manager1       ← déplacée depuis worker2
# web.6 manager1
```

Les deux répliques de `worker2` ont été **recréées sur les nœuds restants**, sans intervention. Le service est resté disponible.

> 💡 Quand `worker2` revient (`Ready`), Swarm **ne redéplace pas** les tâches existantes vers lui : il les répartira seulement lors des prochaines créations de tâches (mise à l'échelle, mise à jour). Un rééquilibrage peut être provoqué avec `docker service update --force web`, qui recrée toutes les tâches :
> ```
> avant --force : 3 manager1, 3 worker1
> après --force : 2 manager1, 2 worker1, 2 worker2
> ```

#### Mode global

```bash
docker service create --name agent --mode global alpine:3.22 sleep infinity
docker service ps agent --format '{{.Name}} {{.Node}}'
# agent.0h9hhdtvrnnkjeqxjpq7oy2n0 worker2
# agent.rbqm3uixej2jaf9rfcljmqw4z manager1
# agent.we9td6k2y9n54zcbp7ga9y1pe worker1
```

Une tâche par nœud, nommée d'après l'identifiant du nœud.

#### Autres commandes de service

```bash
docker service logs -f web                  # Logs de toutes les répliques, préfixés par tâche et nœud
docker service inspect --pretty web         # Configuration lisible
docker service update --image nginx:1.29-alpine web   # Mise à jour progressive de l'image
docker service rollback web                 # Retour à la configuration précédente
docker service rm web                       # Supprime le service et toutes ses tâches
```

```
web.3.yxcib31qk9zu@manager1    | 10.0.0.4 - - [19/Oct/2026:11:13:39 +0000] "GET / HTTP/1.1" 200 615 "-" "curl/8.14.1" "-"
```

> 💡 L'adresse source `10.0.0.4` est celle du réseau `ingress` : la requête est passée par le routing mesh.

#### Une stack : déployer un fichier Compose

Un fichier Compose (chapitre 8) peut être déployé sur le cluster avec `docker stack deploy`. La section **`deploy`**, dont `docker compose` n'utilise qu'une partie (`replicas`, `resources`, `restart_policy`), est entièrement utilisée par Swarm :

```yaml
# compose.yaml
services:
  web:
    image: nginx:1.27-alpine
    ports:
      - "8081:80"
    deploy:
      replicas: 2
```

```bash
docker stack deploy -c compose.yaml demo
```

```
Creating network demo_default
Creating service demo_web
```

```bash
docker stack ls                 # Les stacks
docker stack services demo      # Ses services
docker stack ps demo            # Ses tâches
docker stack rm demo            # Suppression
```

| `docker compose` (chapitre 8) | `docker stack` (Swarm) |
|---|---|
| Un seul hôte | Tout le cluster |
| Construit les images (`build:`) | **Ne construit pas** : les images doivent être dans un registry accessible par tous les nœuds |
| Conteneurs `<projet>-<service>-1` | Services `<stack>_<service>`, tâches `<stack>_<service>.1` |
| Réseau bridge `<projet>_default` | Réseau **overlay** `<stack>_default` |
| `deploy:` partiellement utilisé (répliques, ressources, `restart_policy`) | `deploy:` entièrement utilisé (répliques, ressources, mises à jour, placement…) ; `mem_limit`, `cpus`, `pids_limit` **refusés**, `restart` ignoré |

> ⚠️ Les nœuds téléchargent eux-mêmes les images : une image construite **localement** sur le manager n'existe pas sur les workers. Il faut la **publier dans un registry** (chapitre 6) accessible depuis tous les nœuds. Avec une section `build:`, `docker stack deploy` affiche `Ignoring unsupported options: build`, puis les tâches sont **rejetées** en boucle :
> ```
> demo_maison.1  worker2   Rejected 9 seconds ago   "pull access denied for maison, repository does not exist or may require 'docker login'"
> ```
>
> Derrière un miroir de registry (`registry-mirrors`, comme dans le laboratoire), le message devient `failed to resolve reference "docker.io/library/maison:1.0": … not found`.

> 💡 Par défaut, `docker stack deploy` rend la main immédiatement et crée les tâches en arrière-plan (un message annonce que ce comportement changera). L'option `-d=false` (`--detach=false`) attend que les services aient convergé, comme `docker service create`.

> 💡 `docker stack rm` lancé juste après un déploiement peut afficher `network … is in use by task …` : les conteneurs sont encore en cours d'arrêt. Le réseau est supprimé quelques secondes plus tard (ou relancez la commande).

#### Quitter le cluster

```bash
docker swarm leave                 # Sur un worker
docker swarm leave --force         # Sur le dernier manager : détruit le cluster
docker node rm worker1             # Sur un manager : retirer un nœud parti (ou Down) de la liste
```

> ⚠️ `docker swarm leave --force` sur un manager **supprime** les services, secrets et configs du cluster.

---

## 10.2. Docker Swarm vs Kubernetes

**Kubernetes** (souvent abrégé **K8s**) est l'orchestrateur de conteneurs le plus répandu. Conçu par Google à partir de son expérience interne, publié en open source en 2014, il est aujourd'hui géré par la **CNCF** (*Cloud Native Computing Foundation*), comme containerd.

> 📌 **Ce qui a changé avec Kubernetes 1.24 (2022)** : Kubernetes n'utilise plus Docker Engine comme moteur d'exécution (suppression du composant `dockershim`) ; il s'appuie directement sur **containerd** ou **CRI-O** (chapitre 2). Les **images** construites avec Docker restent parfaitement compatibles (standard OCI) : on continue d'utiliser Docker pour **construire** les images, et Kubernetes pour les **exécuter**.

### 10.2.1. Complexité et courbe d'apprentissage

| Critère | Docker Swarm | Kubernetes |
|---|---|---|
| **Installation** | Intégré à Docker : `docker swarm init` et `docker swarm join` | Plusieurs composants à installer et configurer (`kubeadm`, distributions comme k3s, RKE2, OpenShift…), ou service géré (EKS, AKS, GKE) |
| **Outils** | La commande `docker` habituelle | `kubectl`, et généralement Helm, Kustomize… |
| **Format de description** | Fichier **Compose** (connu depuis le chapitre 8) | Manifestes YAML spécifiques (Deployment, Service, Ingress, ConfigMap, PersistentVolumeClaim…), plus nombreux et plus verbeux |
| **Concepts à maîtriser** | Peu : nœud, service, tâche, stack, réseau overlay, secret | Nombreux : pod, ReplicaSet, Deployment, Service, Ingress, namespace, PV/PVC, StatefulSet, DaemonSet, RBAC, CRD, opérateurs… |
| **Temps de prise en main** | Quelques heures pour un utilisateur de Docker | Plusieurs semaines à plusieurs mois pour une utilisation en production |
| **Exploitation** | Simple ; peu de pièces mobiles | Exigeante : mises à jour du cluster, réseau (CNI), stockage (CSI), sécurité, supervision |

Le même service, décrit dans chaque outil :

```yaml
# Docker Swarm (fichier Compose)
services:
  web:
    image: nginx:1.27-alpine
    ports:
      - "8080:80"
    deploy:
      replicas: 3
```

```yaml
# Kubernetes : deux objets (Deployment + Service), au minimum
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 3
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: web
          image: nginx:1.27-alpine
          ports:
            - containerPort: 80
---
apiVersion: v1
kind: Service
metadata:
  name: web
spec:
  type: NodePort
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 80
      nodePort: 30080
```

### 10.2.2. Fonctionnalités

| Fonctionnalité | Docker Swarm | Kubernetes |
|---|---|---|
| Répliques, autoréparation | ✅ | ✅ |
| Mises à jour progressives, retour arrière | ✅ | ✅ (stratégies plus riches) |
| Répartition de charge interne | ✅ VIP, routing mesh | ✅ Services, kube-proxy |
| Contrôles de santé | ✅ `healthcheck` (redémarrage des tâches malades) | ✅ Sondes *liveness*, *readiness*, *startup* (plus fines) |
| Secrets et configurations | ✅ Secrets, configs | ✅ Secrets, ConfigMaps |
| Contraintes de placement | ✅ Contraintes, préférences | ✅ Sélecteurs, affinités, *taints*/*tolerations* (plus riches) |
| **Mise à l'échelle automatique** selon la charge | ❌ Non intégrée | ✅ HPA (pods), VPA, autoscaling des nœuds |
| **Routage HTTP** (noms de domaine, chemins, TLS) | ❌ Via un reverse proxy déployé soi-même (Traefik…) | ✅ Ingress / Gateway API (avec un contrôleur) |
| **Stockage** persistant dynamique | Limité (drivers de volumes) | ✅ PV, PVC, StorageClass, CSI |
| Applications avec état (bases de données répliquées) | Limité | ✅ StatefulSets, opérateurs |
| **Contrôle d'accès** fin (multi-équipes) | ❌ Accès manager = accès total | ✅ RBAC, namespaces, quotas |
| **Extensibilité** | Faible | ✅ Très forte (CRD, opérateurs) |
| **Écosystème** | Réduit | ✅ Immense (CNCF : Helm, Argo CD, Prometheus, Istio…) |
| Offres gérées dans le cloud | ❌ Rares | ✅ Chez tous les grands fournisseurs (EKS, AKS, GKE…) |
| Consommation de ressources du plan de contrôle | ✅ Faible | Plus élevée |

### 10.2.3. Cas d'usage de chacun

| Situation | Choix conseillé | Raison |
|---|---|---|
| Petite équipe, quelques services, quelques serveurs | **Swarm** | Mise en place en minutes, réutilisation des fichiers Compose, exploitation légère |
| Passage de Docker Compose à plusieurs serveurs, avec haute disponibilité simple | **Swarm** | Transition naturelle : même format, mêmes commandes |
| Environnements contraints (edge, sites distants, petites machines) | **Swarm** (ou une distribution légère de Kubernetes : k3s) | Faible consommation |
| Formation, laboratoire, découverte de l'orchestration | **Swarm** | Concepts essentiels sans la complexité |
| Grandes plateformes, nombreuses équipes, centaines de services | **Kubernetes** | Contrôle d'accès, quotas, extensibilité |
| Besoin d'autoscaling, de routage HTTP avancé, de stockage dynamique | **Kubernetes** | Fonctionnalités natives |
| Cloud public avec service géré | **Kubernetes** (EKS, AKS, GKE) | Le fournisseur gère le plan de contrôle |
| Exigence du marché, compétences recherchées, outils tiers | **Kubernetes** | Standard de fait de l'industrie |

> 📌 **À retenir** : **Swarm** privilégie la **simplicité** ; **Kubernetes**, la **puissance** et l'**écosystème**. Les compétences Docker (images, Dockerfile, registries, réseaux, volumes, Compose) servent dans les deux cas. Les concepts d'orchestration découverts avec Swarm (état désiré, réconciliation, services, répliques, mises à jour progressives) se retrouvent tels quels dans Kubernetes.

> 💡 Pour s'initier à Kubernetes sur un poste : **kind** (Kubernetes dans des conteneurs Docker), **minikube**, **k3d** / **k3s**, ou l'option Kubernetes de Docker Desktop (chapitre 3).

---

## Résumé

- Un **orchestrateur** gère un **cluster** de machines : placement, surveillance, remplacement des conteneurs défaillants, répartition de charge, mises à jour progressives. Il supprime le point de défaillance unique d'un hôte seul.
- **Docker Swarm** (mode Swarm) est intégré à Docker Engine ; l'ancien « Swarm classique » est abandonné.
- **Nœuds** : les **managers** maintiennent l'état du cluster (Raft, leader, quorum : 3 managers pour tolérer une panne) ; les **workers** exécutent les conteneurs.
- Un **service** décrit l'**état désiré** ; les managers créent des **tâches** (une par réplique, un conteneur chacune) et **réconcilient** en permanence état désiré et état réel. Modes **répliqué** et **global**.
- `docker swarm init --advertise-addr <IP>` crée le cluster (obligatoire avec plusieurs interfaces) ; `docker swarm join --token …` ajoute un nœud ; ports 2377/TCP, 7946/TCP-UDP, 4789/UDP.
- `docker service create/ls/ps/scale/logs/update/rollback/rm` gèrent les services ; le **routing mesh** publie un port sur tous les nœuds ; un conteneur ou un nœud perdu est **remplacé automatiquement**.
- `docker stack deploy -c compose.yaml` déploie un fichier Compose sur le cluster (section `deploy:`, images publiées dans un registry).
- **Kubernetes** est plus puissant (autoscaling, Ingress, stockage dynamique, RBAC, écosystème) mais beaucoup plus complexe. **Swarm** convient aux équipes et infrastructures de taille modeste ; **Kubernetes** aux grandes plateformes et au cloud.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Cluster** | Ensemble de machines gérées comme une ressource unique par un orchestrateur. |
| **Drain** | Disponibilité d'un nœud dont les tâches sont déplacées ailleurs (maintenance). |
| **État désiré** | Description de ce qui doit tourner ; l'orchestrateur fait converger l'état réel vers lui. |
| **Ingress** (Swarm) | Réseau overlay qui transporte le trafic des ports publiés (routing mesh). |
| **Jeton de jonction** (*join token*) | Secret permettant à une machine de rejoindre le cluster comme worker ou manager. |
| **Kubernetes (K8s)** | Orchestrateur de conteneurs open source, standard de l'industrie, géré par la CNCF. |
| **Leader** | Manager qui coordonne le cluster ; élu parmi les managers par l'algorithme Raft. |
| **Manager** | Nœud qui maintient l'état du cluster et ordonnance les tâches. |
| **Mode global** | Mode de service avec une réplique sur chaque nœud. |
| **Mode répliqué** | Mode de service avec un nombre fixé de répliques. |
| **Nœud** (*node*) | Machine membre d'un cluster Swarm. |
| **Orchestrateur** | Logiciel qui déploie et gère des conteneurs sur un cluster. |
| **Quorum** | Majorité des managers nécessaire pour que le cluster reste administrable. |
| **Raft** | Algorithme de consensus utilisé par les managers pour répliquer l'état du cluster. |
| **Réconciliation** | Boucle qui compare l'état désiré et l'état réel et corrige les écarts. |
| **Routing mesh** | Mécanisme qui publie un port sur tous les nœuds et répartit les requêtes entre les répliques. |
| **Service** | Description d'une application à exécuter sur le cluster (image, répliques, ports…). |
| **Stack** | Ensemble de services décrits dans un fichier Compose et déployés ensemble. |
| **Tâche** (*task*) | Unité de travail : une réplique d'un service sur un nœud, réalisée par un conteneur. |
| **VIP** | Adresse IP virtuelle d'un service, qui répartit les requêtes entre ses répliques. |
| **Worker** | Nœud qui exécute les tâches confiées par les managers. |

---

## Travaux pratiques

> Prérequis : trois machines (ou VM) Linux avec Docker, joignables entre elles, par exemple celles du laboratoire `lab/` (`cd lab && vagrant up`, puis `vagrant ssh manager1`…). À défaut, les TP 1 et 3 peuvent être réalisés sur **une seule** machine. Retirez l'option `live-restore` de `daemon.json` si elle est présente.
>
> Solutions : [Exercices/10_IntroductionADockerSwarm.md](Exercices/10_IntroductionADockerSwarm.md)

### TP 1 — Créer le cluster

1. Sur `manager1`, relevez les interfaces réseau et leurs adresses. Lancez `docker swarm init` sans option. Que se passe-t-il ? Initialisez correctement le cluster.
2. Relevez les réseaux créés par l'initialisation et expliquez leur rôle.
3. Faites rejoindre `worker1` et `worker2` en tant que workers. Affichez la liste des nœuds.
4. Sur `worker1`, essayez d'afficher la liste des nœuds. Que se passe-t-il ?
5. Vérifiez sur `manager1` quels ports Swarm sont en écoute.
6. Affichez le jeton manager, puis renouvelez le jeton worker. L'ancien jeton fonctionne-t-il encore ?

### TP 2 — Services, routing mesh et autoréparation

1. Créez un service `web` (`nginx:1.27-alpine`, 3 répliques, port 8080). Sur quels nœuds tournent les tâches ?
2. Interrogez le port 8080 de **chacun** des trois nœuds. Expliquez le résultat.
3. Passez à 6 répliques. Vérifiez la répartition.
4. Sur un worker, supprimez à la main un conteneur du service. Que se passe-t-il ? Retrouvez la trace de l'ancienne tâche.
5. Arrêtez la VM `worker2` (`vagrant halt worker2`). Observez l'état des nœuds et la répartition des tâches. Redémarrez-la : les tâches reviennent-elles sur `worker2` ?
6. Mettez `worker1` en maintenance (`drain`), observez, puis réactivez-le.
7. Créez un service `agent` en mode global. Combien de tâches ? Supprimez-le.
8. Affichez les logs du service `web` après quelques requêtes. Quelle est l'adresse source des requêtes ? Pourquoi ?

### TP 3 — Une stack

1. Écrivez un fichier `compose.yaml` décrivant un service `web` (`nginx:1.27-alpine`, 2 répliques, port 8081) et un service `outil` (`alpine:3.22`, commande `sleep infinity`, 1 réplique).
2. Déployez-le en stack `demo`. Listez les stacks, les services et les tâches. Comment sont nommés les objets ?
3. Depuis le conteneur de la tâche `outil`, résolvez le nom `web` et interrogez-le. Sur quel type de réseau sont les services ?
4. Modifiez le nombre de répliques de `web` dans le fichier et redéployez. Que se passe-t-il ?
5. Ajoutez un service avec une section `build:` et redéployez. Que se passe-t-il ? Pourquoi ?
6. Supprimez la stack.

### TP 4 — Swarm ou Kubernetes ?

Pour chacune des situations suivantes, indiquez l'orchestrateur que vous recommanderiez, en justifiant par deux arguments :

1. Une PME de 15 personnes héberge son site, son ERP et son outil de tickets sur deux serveurs, avec Docker Compose. Elle veut supprimer le point de défaillance unique.
2. Une entreprise de e-commerce dont le trafic est multiplié par 20 pendant les soldes.
3. Une plateforme interne utilisée par 30 équipes de développement, chacune avec ses propres applications, droits et quotas.
4. Un réseau de 200 magasins, chacun équipé d'un petit serveur qui exécute 3 conteneurs.
5. Une start-up hébergée chez un grand fournisseur de cloud, qui souhaite déléguer au maximum l'exploitation de l'infrastructure.

### Nettoyage

À la fin des TP, remettez les machines dans leur état initial : supprimez les services et stacks, faites quitter le cluster à tous les nœuds, et supprimez les images téléchargées.

---

➡️ **Suite** : la partie 1 (bases) est terminée. La **partie 2 — Docker avancé** approfondit l'administration, les images, la sécurité, l'orchestration avec Swarm, l'observabilité et la production : [TABLE_DES_MATIERES.md](../TABLE_DES_MATIERES.md#partie-2--docker-avancé).
