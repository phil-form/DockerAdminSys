# Chapitre 5 — Cluster Docker

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - décrire le rôle des **managers** et des **workers**, ce que chacun stocke et la sécurité de leurs échanges (TLS mutuel, certificats) ;
> - ajouter, promouvoir, rétrograder et retirer des nœuds, et protéger les **jetons** d'adhésion ;
> - étiqueter les nœuds (**labels**) pour guider le placement, et distinguer labels de nœud et labels du moteur ;
> - expliquer l'algorithme de consensus **Raft**, l'élection du **leader** et le calcul du **quorum** ;
> - prévoir ce qui fonctionne encore, et ce qui ne fonctionne plus, quand le quorum est **perdu** ;
> - concevoir un cluster **hautement disponible** : nombre et répartition des managers, réplication des services, points de défaillance uniques ;
> - gérer un nœud défaillant : détection, disponibilité (`active`, `pause`, `drain`), remplacement d'un manager, **récupération** d'un cluster par `--force-new-cluster`.

> 💡 Prérequis : partie 1, chapitre 10 (initialiser un cluster, services, routing mesh, panne d'un worker, `drain`). Ce chapitre utilise les **trois VM** du laboratoire, qui deviennent ici **trois managers** : leurs noms d'hôte (`worker1`, `worker2`) ne changent pas, mais leur rôle, si. Le script `~/demos/avance/05/surveiller.sh` (sur chaque VM) affiche chaque seconde l'état des nœuds.

---

## Sommaire

- [5.1. Architecture d'un cluster](#51-architecture-dun-cluster)
  - [5.1.1. Nœuds managers et workers](#511-nœuds-managers-et-workers)
  - [5.1.2. Ajout et retrait de nœuds (join tokens)](#512-ajout-et-retrait-de-nœuds-join-tokens)
  - [5.1.3. Labels de nœuds](#513-labels-de-nœuds)
- [5.2. Quorum / Raft](#52-quorum--raft)
  - [5.2.1. Algorithme de consensus Raft](#521-algorithme-de-consensus-raft)
  - [5.2.2. Calcul du quorum et nombre de managers](#522-calcul-du-quorum-et-nombre-de-managers)
  - [5.2.3. Perte du quorum](#523-perte-du-quorum)
- [5.3. Haute disponibilité](#53-haute-disponibilité)
  - [5.3.1. Répartition des managers](#531-répartition-des-managers)
  - [5.3.2. Réplication des services](#532-réplication-des-services)
  - [5.3.3. Élimination des points de défaillance uniques](#533-élimination-des-points-de-défaillance-uniques)
- [5.4. Gestion d'un nœud défaillant](#54-gestion-dun-nœud-défaillant)
  - [5.4.1. Détection d'une panne](#541-détection-dune-panne)
  - [5.4.2. Disponibilité des nœuds (`active`, `pause`, `drain`)](#542-disponibilité-des-nœuds-active-pause-drain)
  - [5.4.3. Remplacement d'un manager](#543-remplacement-dun-manager)
  - [5.4.4. Récupération du cluster (`--force-new-cluster`)](#544-récupération-du-cluster---force-new-cluster)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 5.1. Architecture d'un cluster

### 5.1.1. Nœuds managers et workers

Un cluster Swarm (*swarm*, essaim) est un ensemble de **nœuds** (*nodes*), des hôtes Docker Engine qui coopèrent. Chaque nœud a un **rôle** :

```
                          ┌──────────────── plan de contrôle ─────────────────┐
  docker service …   ───► │  manager (leader) ◄──Raft──► manager ◄──► manager │
  docker node …           │  API, ordonnanceur,         journal Raft répliqué │
  docker stack …          │  orchestrateur, CA          (état du cluster)     │
                          └──────────────┬────────────────────────────────────┘
                                         │ tâches à exécuter, battements de cœur
                                         │ (TLS mutuel, port 2377)
                 ┌───────────────────────┼───────────────────────┐
                 ▼                       ▼                       ▼
           ┌──────────┐            ┌──────────┐            ┌──────────┐
           │  worker  │            │  worker  │            │  worker  │   plan de données :
           │  agent   │            │  agent   │            │  agent   │   exécutent les conteneurs
           └──────────┘            └──────────┘            └──────────┘
```

| | Manager | Worker |
|---|---|---|
| **Rôle** | Plan de contrôle (*control plane*) : décide | Plan de données (*data plane*) : exécute |
| **API du cluster** (`docker service`, `node`, `stack`, `secret`…) | Oui | Non : `This node is not a swarm manager` |
| **État du cluster** | Copie complète du **journal Raft** (chiffré sur disque) | Aucune : seulement ses propres tâches |
| **Composants** | Orchestrateur (nombre de tâches), ordonnanceur (*scheduler*, placement), répartiteur (*dispatcher*, envoi des tâches et battements de cœur), autorité de certification (CA) | Agent : reçoit les tâches, les exécute, rend compte |
| **Exécute des conteneurs** | Oui, par défaut (sauf en `drain`, [5.4.2](#542-disponibilité-des-nœuds-active-pause-drain)) | Oui |
| **Nombre conseillé** | 3, 5 (au plus 7) | Autant que nécessaire |

Parmi les managers, un seul est **leader** : c'est lui qui prend les décisions et les écrit dans le journal ; les autres (*Reachable*) répliquent ce journal et transmettent les requêtes au leader. Si le leader tombe, les autres en **élisent** un nouveau ([5.2.1](#521-algorithme-de-consensus-raft)).

#### Ce que chaque nœud stocke

L'état Swarm d'un nœud est dans `/var/lib/docker/swarm/` :

```bash
sudo ls -la /var/lib/docker/swarm /var/lib/docker/swarm/raft      # Sur un manager
```

```
/var/lib/docker/swarm:
total 28
drwx------  5 root root 4096 Oct 20 08:02 .
drwx--x--- 12 root root 4096 Oct 19 14:26 ..
drwxr-xr-x  2 root root 4096 Oct 20 08:02 certificates
-rw-------  1 root root  213 Oct 20 08:02 docker-state.json
drwx------  4 root root 4096 Oct 20 08:02 raft
-rw-------  1 root root   70 Oct 20 08:02 state.json
drwxrwxrwx  2 root root 4096 Oct 20 08:02 worker

/var/lib/docker/swarm/raft:
total 16
drwx------ 4 root root 4096 Oct 20 08:02 .
drwx------ 5 root root 4096 Oct 20 08:02 ..
drwx------ 2 root root 4096 Oct 20 08:02 snap-v3-encrypted
drwx------ 2 root root 4096 Oct 20 08:02 wal-v3-encrypted
```

| Élément | Contenu | Présent sur |
|---|---|---|
| `raft/wal-v3-encrypted` | Journal Raft (*write-ahead log*) : services, réseaux, secrets, configs, nœuds… **chiffré** | Managers |
| `raft/snap-v3-encrypted` | Instantanés (*snapshots*) du journal, pour ne pas le rejouer depuis le début | Managers |
| `certificates/` | Certificat et clé TLS du nœud, certificat de la CA du cluster | Tous |
| `worker/` | Tâches assignées à ce nœud | Tous |
| `state.json`, `docker-state.json` | Adresses, rôle local | Tous |

> 📌 **À retenir** : l'état du cluster (et donc les **secrets**, chapitre 8) n'existe que sur les **managers**. Un worker compromis ne livre que ses propres tâches. La sauvegarde de ce répertoire est traitée au chapitre 12.

#### Des échanges authentifiés et chiffrés

À la création du cluster, le premier manager crée une **autorité de certification** (CA) interne. Chaque nœud reçoit un **certificat** qui porte son identité et son rôle ; tous les échanges du plan de contrôle sont en **TLS mutuel** (chacun vérifie le certificat de l'autre).

```bash
sudo openssl x509 -in /var/lib/docker/swarm/certificates/swarm-node.crt -noout -subject -issuer -dates
```

```
subject=O=pilqi31mu48svjqs4b4edoxnw, OU=swarm-manager, CN=rvcahddb8fvjwxcn8vez9wd9n
issuer=CN=swarm-ca
notBefore=Oct 20 07:03:00 2026 GMT
notAfter=Jan 18 08:03:00 2027 GMT
```

| Champ | Signification |
|---|---|
| `O` (organisation) | Identifiant du cluster |
| `OU` (unité) | **Rôle** : `swarm-manager` ou `swarm-worker` : un worker ne peut pas se faire passer pour un manager |
| `CN` (nom) | Identifiant du nœud |
| Validité | **3 mois** par défaut (`CA Configuration: Expiry Duration`), renouvelés **automatiquement** avant l'échéance |

`docker swarm ca --rotate` remplace la CA elle-même (après une fuite de sa clé, par exemple) ; les certificats de tous les nœuds sont alors renouvelés progressivement.

#### Les paramètres du cluster

```bash
docker info 2>/dev/null | sed -n '/^ Swarm:/,/^ Runtimes/p'
```

```
 Swarm: active
  NodeID: rvcahddb8fvjwxcn8vez9wd9n
  Is Manager: true
  ClusterID: pilqi31mu48svjqs4b4edoxnw
  Managers: 1
  Nodes: 1
  Data Path Port: 4789
  Orchestration:
   Task History Retention Limit: 5
  Raft:
   Snapshot Interval: 10000
   Number of Old Snapshots to Retain: 0
   Heartbeat Tick: 1
   Election Tick: 10
  Dispatcher:
   Heartbeat Period: 5 seconds
  CA Configuration:
   Expiry Duration: 3 months
   Force Rotate: 0
  Autolock Managers: false
  Root Rotation In Progress: false
  Node Address: 192.168.56.111
  Manager Addresses:
   192.168.56.111:2377
```

| Paramètre | Rôle | Modifier |
|---|---|---|
| `Task History Retention Limit` | Nombre d'anciennes tâches conservées par emplacement (historique de `docker service ps`) | `docker swarm update --task-history-limit` |
| `Snapshot Interval` | Nombre d'entrées du journal Raft entre deux instantanés | `--snapshot-interval` |
| `Heartbeat Tick`, `Election Tick` | Rythme de Raft entre managers ([5.2.1](#521-algorithme-de-consensus-raft)) | À l'initialisation seulement |
| `Heartbeat Period` | Fréquence des battements de cœur des nœuds vers les managers ([5.4.1](#541-détection-dune-panne)) | `--dispatcher-heartbeat` |
| `Expiry Duration` | Durée de validité des certificats des nœuds | `--cert-expiry` |
| `Autolock Managers` | Verrouillage des managers au redémarrage ([5.4.3](#543-remplacement-dun-manager)) | `--autolock` |

---

### 5.1.2. Ajout et retrait de nœuds (join tokens)

#### Les jetons

```bash
docker swarm join-token -q worker
docker swarm join-token -q manager
```

```
SWMTKN-1-1z2y65xrez4ez7gg79ra781yo0hr7611o4jaqb12yayt3ofeau-35614b7wzlh8lcfbizr555i00
SWMTKN-1-1z2y65xrez4ez7gg79ra781yo0hr7611o4jaqb12yayt3ofeau-9jipc6xykasvmkgry4kxjzqca
```

Un jeton a trois parties :

```
SWMTKN-1 - 1z2y65xrez4ez7gg79ra781yo0hr7611o4jaqb12yayt3ofeau - 35614b7wzlh8lcfbizr555i00
 version     empreinte du certificat de la CA du cluster          secret (worker ou manager)
```

| Partie | Rôle |
|---|---|
| Empreinte de la CA | Le nœud qui rejoint **vérifie** qu'il parle au bon cluster (protection contre un faux manager) |
| Secret | Le manager **vérifie** que le nœud a le droit d'entrer, et avec quel rôle |

Les deux jetons partagent l'empreinte de la CA ; seul le secret diffère. Une erreur sur l'une ou l'autre partie donne un message différent :

```bash
docker swarm join --token SWMTKN-1-1z2y65…ofeau-xxxxxxxxxxxxxxxxxxxxxxxxx 192.168.56.111:2377   # Mauvais secret
docker swarm join --token SWMTKN-1-0000065…ofeau-35614b7wzlh8lcfbizr555i00 192.168.56.111:2377   # Mauvaise CA
```

```
Error response from daemon: rpc error: code = InvalidArgument desc = A valid join token is necessary to join this cluster
Error response from daemon: invalid join token
```

> ⚠️ Le jeton **manager** donne le contrôle total du cluster (secrets compris). Ne le stockez pas avec les scripts de déploiement des workers, et faites-le tourner (`docker swarm join-token --rotate manager`) dès qu'il a pu fuiter, ainsi qu'après chaque ajout de manager. La rotation n'affecte pas les nœuds déjà membres.

#### Ajouter un nœud

```bash
# Sur le nœud qui rejoint
docker swarm join --token <jeton> 192.168.56.111:2377
docker swarm join --token <jeton> --advertise-addr 192.168.56.112 192.168.56.111:2377   # Plusieurs interfaces
docker swarm join --token <jeton> --availability drain 192.168.56.111:2377               # Entrer sans recevoir de tâches
```

L'adresse donnée peut être celle de **n'importe quel manager** : en production, un nom DNS qui pointe vers plusieurs managers évite qu'un nœud ne puisse rejoindre parce qu'un manager précis est en panne.

#### Changer de rôle

Le rôle d'un nœud n'est pas figé : un worker peut devenir manager (**promotion**), et inversement (**rétrogradation**).

```bash
docker node promote worker1 worker2         # Équivaut à : docker node update --role manager …
docker node ls
```

```
Node worker1 promoted to a manager in the swarm.
Node worker2 promoted to a manager in the swarm.
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
rvcahddb8fvjwxcn8vez9wd9n *   manager1   Ready     Active         Leader           29.9.1
ntyc0hclxga13g9yy4lh7cbny     worker1    Ready     Active         Reachable        29.9.1
ub7mv7x3pq4t3ppejsvaoptz2     worker2    Ready     Active         Reachable        29.9.1
```

```bash
docker node demote worker2                  # Redevient worker
```

> 💡 Rejoindre directement avec le jeton manager ou rejoindre comme worker puis être promu donne le même résultat. La promotion a l'avantage de ne jamais exposer le jeton manager sur le nouveau nœud.

#### Retirer un nœud

Un nœud quitte le cluster en deux temps : **lui** le quitte (`docker swarm leave`), puis un **manager** l'efface de la liste (`docker node rm`).

| Situation | Commande | Résultat |
|---|---|---|
| Worker qui part proprement | Sur le nœud : `docker swarm leave` ; puis sur un manager : `docker node rm <nœud>` | Le nœud passe `Down` (quelques secondes), puis est effacé |
| `node rm` d'un nœud encore actif | `docker node rm worker1` | `node … is not down and can't be removed` (`--force` pour l'imposer) |
| Manager qui part | `docker swarm leave` sur un manager | Refusé : `You are attempting to leave the swarm on a node that is participating as a manager. Removing this node leaves 1 managers out of 2. Without a Raft quorum your swarm will be inaccessible…` |
| `node rm` d'un manager | `docker node rm worker1`, même avec `--force` | Refusé : `node … is a cluster manager and is a member of the raft cluster. It must be demoted to worker before removal` |
| Nœud définitivement perdu | `docker node rm --force <nœud>` (rétrogradé d'abord si c'est un manager) | Effacé de la liste |

> 📌 **À retenir** : un manager se **rétrograde** avant de partir. La procédure complète de remplacement est en [5.4.3](#543-remplacement-dun-manager).

---

### 5.1.3. Labels de nœuds

Un **label** est une paire `clé=valeur` attachée à un nœud. Les labels décrivent ce que l'ordonnanceur ne peut pas deviner : la **zone** ou la salle, le type de disque, la présence d'un GPU, l'environnement…

```bash
docker node update --label-add zone=a manager1
docker node update --label-add zone=b worker1
docker node update --label-add zone=c --label-add disque=ssd worker2
docker node update --label-rm disque worker2            # Retirer un label (exemple)
docker node ls -q | xargs docker node inspect --format '{{.Description.Hostname}} {{json .Spec.Labels}}'
docker node ls --filter node.label=disque=ssd
```

```
manager1 {"zone":"a"}
worker1 {"zone":"b"}
worker2 {"disque":"ssd","zone":"c"}
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
ub7mv7x3pq4t3ppejsvaoptz2     worker2    Ready     Active         Reachable        29.9.1
```

On s'en sert dans les **contraintes de placement** (détaillées au chapitre 6) :

```bash
docker service create --name ssd --constraint node.labels.disque==ssd --replicas 2 alpine:3.22 sleep infinity
docker service ps ssd --format '{{.Name}} {{.Node}} {{.CurrentState}}'
```

```
ssd.1 worker2 Running 5 seconds ago
ssd.2 worker2 Running 5 seconds ago
```

Si **aucun** nœud ne satisfait la contrainte, la tâche reste en attente, sans erreur à la création :

```bash
docker service create --detach --name nulle-part --constraint node.labels.disque==nvme alpine:3.22 sleep infinity
docker service ps nulle-part --format '{{.Name}} {{.CurrentState}} | {{.Error}}' --no-trunc
```

```
nulle-part.1 Pending about a minute ago | "no suitable node (scheduling constraints not satisfied on 3 nodes)"
```

> ⚠️ Sans `--detach`, `docker service create` attend que le service **converge** : avec une contrainte impossible, la commande ne rend jamais la main (`Ctrl+C` pour l'interrompre ; le service, lui, est créé).

#### Labels de nœud et labels du moteur

Il existe **deux** sortes de labels, qui ne s'utilisent pas de la même façon :

| | Labels de **nœud** | Labels du **moteur** (*engine labels*) |
|---|---|---|
| Définis | Par un **manager** : `docker node update --label-add` | Par le **nœud lui-même** : `"labels"` dans son `daemon.json` |
| Contrainte | `node.labels.<clé>` | `engine.labels.<clé>` |
| Où les voir | `docker node inspect` → `.Spec.Labels` | `docker node inspect` → `.Description.Engine.Labels` ; `docker info` |
| Confiance | **Sûrs** : seul un manager peut les poser | **Non sûrs** : un nœud compromis peut se déclarer `zone=securisee` |

```bash
# Sur worker2 : un label du moteur
sudo cp /etc/docker/daemon.json /tmp/daemon.json.bak
sudo jq '. + {"labels": ["datacenter=bxl"]}' /tmp/daemon.json.bak | sudo tee /etc/docker/daemon.json >/dev/null
sudo systemctl reload docker
```

```bash
# Sur un manager
docker node inspect worker2 --format 'moteur : {{json .Description.Engine.Labels}} / nœud : {{json .Spec.Labels}}'
docker service create --detach --name dc --constraint engine.labels.datacenter==bxl alpine:3.22 sleep infinity
```

```
moteur : {"datacenter":"bxl"} / nœud : {"disque":"ssd","zone":"c"}
```

> ⚠️ **Retirer** la clé `labels` de `daemon.json` puis recharger (`reload`) ne supprime **pas** les labels du moteur : `docker info` les affiche toujours. Il faut écrire `"labels": []` avant le `reload`, ou redémarrer Docker.

> 📌 **À retenir** : pour les contraintes qui touchent à la **sécurité** (placer un service sensible sur des nœuds dédiés), utilisez des labels de **nœud**. Les labels du moteur conviennent aux informations techniques déclarées par l'hôte lui-même.

---

## 5.2. Quorum / Raft

### 5.2.1. Algorithme de consensus Raft

#### Le problème du consensus

Plusieurs managers doivent avoir **exactement le même état** du cluster, même si des messages se perdent, si un manager tombe au milieu d'une écriture, ou si le réseau se coupe en deux. C'est le problème du **consensus** distribué. Swarm le résout avec **Raft** (Ongaro et Ousterhout, 2014), via l'implémentation d'etcd (la même que Kubernetes).

#### Les rôles et les mandats

Chaque manager est, à un instant donné, dans l'un de ces trois états :

```
                  pas de nouvelles du leader               majorité des votes
   ┌──────────┐   (délai d'élection écoulé)   ┌───────────┐                  ┌──────────┐
   │ follower │ ─────────────────────────────►│ candidate │ ────────────────►│  leader  │
   └──────────┘                               └───────────┘                  └──────────┘
        ▲                                        │                              │
        └──── découvre un leader ou un mandat ───┘◄─────────────────────────────┘
              plus récent                         découvre un mandat plus récent
```

- Le temps est découpé en **mandats** (*terms*), numérotés. Chaque mandat commence par une **élection** ; il y a au plus un leader par mandat.
- Le **leader** envoie régulièrement des **battements de cœur** (*heartbeats*) aux autres. Un *follower* qui n'en reçoit plus pendant le **délai d'élection** devient **candidat** : il passe au mandat suivant, vote pour lui-même et demande le vote des autres.
- Un manager vote **une seule fois** par mandat, et seulement pour un candidat dont le journal est **au moins aussi à jour** que le sien. Le candidat qui obtient la **majorité** devient leader.

Dans Swarm, une « *tick* » Raft dure une seconde : `Heartbeat Tick: 1` (un battement par seconde), `Election Tick: 10` (élection après environ 10 secondes sans battement, avec un peu de hasard pour éviter que tous les managers se présentent en même temps).

#### La réplication du journal

Toute modification (créer un service, ajouter un nœud, changer un label…) suit le même chemin :

```
   client ──► manager quelconque ──► leader
                                       │ 1. ajoute l'entrée à son journal
                                       │ 2. l'envoie aux followers
                                       │ 3. attend l'accusé de réception d'une MAJORITÉ (lui compris)
                                       │ 4. l'entrée est « validée » (committed) : elle est appliquée
                                       ▼ 5. répond au client
```

Une entrée validée est sur la majorité des managers : elle survivra à n'importe quelle panne d'une minorité. C'est pourquoi **aucune modification n'est possible sans majorité** ([5.2.3](#523-perte-du-quorum)).

#### Une élection observée

Arrêtons Docker sur le leader (`manager1`), avec trois managers et un service `web` (6 répliques, port 8080), et regardons depuis `worker1` :

```bash
# Sur worker1 : l'état des nœuds, chaque seconde
~/demos/avance/05/surveiller.sh
```

```bash
# Sur worker2 : une requête par seconde au service web
for i in $(seq 45); do echo "$(date +%T) $(curl -s -o /dev/null -w '%{http_code}' -m 2 localhost:8080)"; sleep 1; done
```

```bash
# Sur manager1 (leader)
echo "arrêt du leader : $(date +%T)"; sudo systemctl stop docker.service docker.socket
```

```
arrêt du leader : 08:34:06
```

Sortie de `surveiller.sh` (extrait) :

```
08:34:05 manager1:Ready:Leader worker1:Ready:Reachable worker2:Ready:Reachable
08:34:11 (pas de réponse en 5 s)
08:34:15 manager1:Unknown:Unreachable worker1:Unknown:Leader worker2:Ready:Reachable
08:34:17 manager1:Unknown:Unreachable worker1:Ready:Leader worker2:Ready:Reachable
...
08:34:43 manager1:Unknown:Unreachable worker1:Ready:Leader worker2:Ready:Reachable
08:34:44 manager1:Down:Unreachable worker1:Ready:Leader worker2:Ready:Reachable
```

Le journal de Docker sur `worker1` raconte l'élection :

```bash
sudo journalctl -u docker --since "08:34:00" --until "08:34:30" | grep module=raft
```

```
08:34:15.685 ed96970610c072d is starting a new election at term 2
08:34:15.685 ed96970610c072d became candidate at term 3
08:34:15.685 ed96970610c072d [logterm: 2, index: 100] sent MsgVote request to 53b824f888bb8bb5 at term 3
08:34:15.685 ed96970610c072d [logterm: 2, index: 100] sent MsgVote request to 78ea6f9cebb6f83c at term 3
08:34:15.685 raft.node: ed96970610c072d lost leader 53b824f888bb8bb5 at term 3
08:34:15.686 ed96970610c072d received MsgVoteResp from ed96970610c072d at term 3
08:34:15.686 ed96970610c072d has received 1 MsgVoteResp votes and 0 vote rejections
08:34:15.688 ed96970610c072d received MsgVoteResp from 78ea6f9cebb6f83c at term 3
08:34:15.688 ed96970610c072d has received 2 MsgVoteResp votes and 0 vote rejections
08:34:15.688 ed96970610c072d became leader at term 3
08:34:15.688 raft.node: ed96970610c072d elected leader ed96970610c072d at term 3
```

(Extrait mis en forme : heure et message seulement.)

| Constat | Explication |
|---|---|
| L'élection a lieu environ **10 secondes** après l'arrêt (13 s lors d'un autre essai) | Délai d'élection (`Election Tick: 10`) plus un peu de hasard |
| `worker1` vote pour lui-même, reçoit le vote de `worker2` : **2 votes sur 3** | Majorité atteinte : leader pour le **mandat 3** |
| `[logterm: 2, index: 100]` | Le candidat annonce l'état de son journal : on ne vote que pour un journal au moins aussi à jour |
| Pendant l'élection, `docker node ls` ne répond pas | Pas de leader, pas d'API |
| Juste après, des nœuds sont `Unknown` | Le nouveau leader ne connaît pas encore leur état : il attend leurs battements de cœur |
| `manager1` passe `Down` 38 secondes après l'arrêt | Délai de détection d'un nœud injoignable ([5.4.1](#541-détection-dune-panne)) |
| Les 45 requêtes au service `web` ont toutes répondu `200` | Le plan de données ne dépend pas du leader |

Quand `manager1` revient (`sudo systemctl start docker`), il redevient **follower** : le leadership ne lui revient pas.

```
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
5znq192ysaws0dvm9oes9r4i9 *   manager1   Ready     Active         Reachable        29.9.1
ehky9esn3pficynsp3z3zmzim     worker1    Ready     Active         Leader           29.9.1
muln2f6f532725g015b1j98tw     worker2    Ready     Active         Reachable        29.9.1
```

> 💡 Les applications n'ont rien vu : le routing mesh a continué de répondre. Le changement de leader n'interrompt que l'**administration**, quelques secondes.

---

### 5.2.2. Calcul du quorum et nombre de managers

Le **quorum** est le nombre de managers qui doivent être disponibles pour que le cluster prenne des décisions : la **majorité stricte**.

> **quorum = ⌊N / 2⌋ + 1**, et le cluster tolère **N − quorum = ⌊(N − 1) / 2⌋** pannes de managers.

| Managers (N) | Quorum | Pannes tolérées | Commentaire |
|---|---|---|---|
| 1 | 1 | **0** | Laboratoire, petit environnement : la panne du manager fige l'administration |
| 2 | 2 | **0** | **Pire qu'un seul** : deux fois plus de risques de panne, aucune tolérance |
| **3** | 2 | **1** | Minimum pour la haute disponibilité |
| 4 | 3 | 1 | Pas mieux que 3, avec un manager de plus à faire voter |
| **5** | 3 | **2** | Recommandé en production (une panne pendant une maintenance) |
| 6 | 4 | 2 | Pas mieux que 5 |
| 7 | 4 | 3 | Maximum conseillé par Docker |

> 📌 **À retenir** : un nombre **impair** de managers. Un nombre pair n'ajoute aucune tolérance et augmente le nombre de machines dont dépend le quorum.

Pourquoi pas plus de 7 ? Chaque écriture attend l'accusé de réception de la majorité : plus de managers, c'est plus de trafic Raft et des écritures plus lentes, sans gain réel (perdre 4 managers en même temps relève du sinistre, pas de la panne).

#### Le piège des deux managers

Avec `manager1` et `worker1` managers (et `worker2` simple worker), arrêtons `worker1` :

```bash
# Sur manager1, une quinzaine de secondes après l'arrêt de Docker sur worker1
docker node ls
docker service create --detach --name x alpine:3.22 true
```

```
Error response from daemon: rpc error: code = DeadlineExceeded desc = context deadline exceeded
Error response from daemon: rpc error: code = Unknown desc = The swarm does not have a leader. It's possible that too few managers are online. Make sure more than half of the managers are online.
```

Un manager sur deux, ce n'est pas une majorité : le cluster est figé. Avec **un seul** manager, il aurait été le seul à pouvoir tomber.

La chronologie, relevée en interrogeant `manager1` (le leader) chaque seconde après l'arrêt de `worker1` à 08:39:47 :

```
     15 08:39:50 ID   HOSTNAME   STATUS  …          ← le leader répond encore pendant 15 s
      3 08:40:08                                    ← plus de réponse
     22 08:40:17 Error response from daemon: rpc error: code = Unknown desc = The swarm does not have a leader…
```

Le leader ne s'aperçoit pas tout de suite qu'il a perdu la majorité : il continue de répondre aux **lectures** jusqu'à ce que, faute de nouvelles de l'autre manager pendant le délai d'élection, il **abdique**. Une écriture tentée pendant ce temps échoue avec `raft: failed to process the request: node lost leader status`.

> ⚠️ Pendant une **promotion** ou une **rétrogradation**, le nombre de managers change. Rétrograder un manager de 3 à 2 au moment où un autre est en panne fait perdre le quorum. Changez un manager à la fois, en vérifiant `docker node ls` entre chaque étape.

---

### 5.2.3. Perte du quorum

Avec trois managers, arrêtons-en **deux** (`worker1` et `worker2`). Sur le survivant, `manager1` :

```bash
docker node ls
docker service ls
docker service scale web=8
docker info --format 'Swarm={{.Swarm.LocalNodeState}} Managers={{.Swarm.Managers}} Erreur={{.Swarm.Error}}'
```

```
Error response from daemon: rpc error: code = DeadlineExceeded desc = context deadline exceeded
Error response from daemon: rpc error: code = Unknown desc = The swarm does not have a leader. It's possible that too few managers are online. Make sure more than half of the managers are online.
web: Error response from daemon: rpc error: code = Unknown desc = The swarm does not have a leader. It's possible that too few managers are online. Make sure more than half of the managers are online.
Swarm=active Managers=0 Erreur=rpc error: code = Unknown desc = The swarm does not have a leader. It's possible that too few managers are online. Make sure more than half of the managers are online.
```

Le premier appel attend 20 secondes avant d'abandonner (`DeadlineExceeded`) ; les suivants échouent aussitôt. Le journal montre `manager1` qui tente sans fin de se faire élire, sans jamais obtenir la majorité :

```
08:08:23.018 7056d684989e10a2 is starting a new election at term 5
08:08:23.018 7056d684989e10a2 became candidate at term 6
08:08:23.019 7056d684989e10a2 has received 1 MsgVoteResp votes and 0 vote rejections
```

#### Ce qui fonctionne encore, et ce qui ne fonctionne plus

Avec trois tâches `web` sur `manager1` au moment de la perte du quorum :

```bash
docker ps --format '{{.Names}} {{.Status}}'
for i in 1 2 3 4; do curl -s -o /dev/null -w "%{http_code} " -m 3 localhost:8080; done; echo
docker kill $(docker ps -q --filter name=web | head -1); sleep 5
docker ps --format '{{.Names}} {{.Status}}'
```

```
web.2.qu4agd69saegauhdk7o9x00r6 Up 57 seconds
web.5.iddzyqmdjbgkqz2lii97noo0l Up 57 seconds
web.3.j5sg8mousuz8i1min23uvdg5j Up 57 seconds
200 200 200 200
web.5.iddzyqmdjbgkqz2lii97noo0l Up About a minute
web.3.j5sg8mousuz8i1min23uvdg5j Up About a minute
```

| Fonctionne encore | Ne fonctionne plus |
|---|---|
| Les conteneurs **déjà en cours** sur les nœuds vivants | Toute **commande d'administration** : `service`, `node`, `stack`, `secret`, `config` |
| Le **routing mesh** et les réseaux overlay existants | **Auto-réparation** : une tâche qui meurt n'est **pas** remplacée (`web.2` ci-dessus) |
| `docker run`, `docker ps` **locaux** sur chaque nœud | Ajout ou retrait de nœuds |
| | Replanification des tâches d'un nœud tombé |

> 📌 **À retenir** : perdre le quorum ne coupe pas les applications, mais **fige** le cluster : plus aucune réparation, plus aucun déploiement. Toute panne supplémentaire n'est plus compensée.

#### Retrouver le quorum

| Situation | Action |
|---|---|
| Les managers en panne **vont revenir** (redémarrage, réseau rétabli) | Les redémarrer : dès que la majorité est de retour, un leader est élu et le cluster reprend seul |
| Les managers en panne sont **perdus** (disque détruit, VM supprimée) | Reconstruire le cluster à partir d'un survivant : `docker swarm init --force-new-cluster` ([5.4.4](#544-récupération-du-cluster---force-new-cluster)) |
| **Aucun** manager ne survit | Restaurer une sauvegarde de `/var/lib/docker/swarm` (chapitre 12) |

Dans le premier cas, en redémarrant Docker sur `worker1` :

```
worker1 redémarré 08:08:53
08:08:55 : docker node ls répond à nouveau
```

```
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
rvcahddb8fvjwxcn8vez9wd9n *   manager1   Ready     Active         Leader           29.9.1
ntyc0hclxga13g9yy4lh7cbny     worker1    Ready     Active         Reachable        29.9.1
ub7mv7x3pq4t3ppejsvaoptz2     worker2    Down      Active         Unreachable      29.9.1
```

Deux managers sur trois : le quorum est retrouvé dès que Docker a démarré sur `worker1` et qu'une élection a eu lieu (2 secondes ici, jusqu'à 24 secondes lors d'autres essais), et l'orchestrateur replanifie aussitôt les tâches manquantes, dont celle qui avait été tuée.

---

## 5.3. Haute disponibilité

### 5.3.1. Répartition des managers

Trois managers dans la **même** baie, derrière le **même** commutateur, sur le **même** onduleur ne tolèrent pas la panne de cette baie. Les managers doivent être répartis dans des **domaines de panne** (*failure domains*) indépendants :

| Managers | Répartition conseillée | Tolère la perte de |
|---|---|---|
| 3 | 3 zones (salles, bâtiments, zones de disponibilité cloud) : 1 + 1 + 1 | Une zone entière |
| 5 | 3 zones : 2 + 2 + 1 | Une zone entière (il reste au moins 3) |
| 5 | 2 zones : 3 + 2 | **Pas** la zone de 3 managers : à éviter |
| 7 | 3 zones : 3 + 2 + 2 | Une zone entière |

> ⚠️ **Deux sites ne suffisent pas.** Quelle que soit la répartition, l'un des deux contient la majorité des managers ; s'il tombe, le second n'a pas le quorum. La haute disponibilité entre sites demande **trois** sites (le troisième peut n'héberger qu'un manager « arbitre »).

#### Des managers dédiés

Par défaut, les managers exécutent aussi des conteneurs. Sur un cluster de production, une application qui consomme toute la mémoire ou tout le processeur d'un manager peut retarder ses battements de cœur Raft, provoquer des élections inutiles, voire la perte du quorum. On **réserve** les managers au plan de contrôle :

```bash
docker node update --availability drain manager1     # Ne reçoit plus de tâches applicatives
```

Le manager continue de voter et peut rester leader ; il ne fait simplement plus tourner d'applications ([5.4.2](#542-disponibilité-des-nœuds-active-pause-drain)). Sur un petit cluster, garder des managers actifs est acceptable, avec des **limites de ressources** sur les services (chapitre 6).

#### Le réseau entre managers

| Exigence | Pourquoi |
|---|---|
| **Adresses IP fixes** pour les managers | Les autres managers et les nœuds les joignent par leur adresse annoncée (`--advertise-addr`) ; une adresse qui change sépare le manager du cluster |
| **Faible latence** (même région, quelques ms) | Chaque écriture attend la majorité ; une forte latence ralentit tout et provoque des élections |
| Ports **2377/tcp** (plan de contrôle), **7946/tcp+udp** (découverte), **4789/udp** (overlay) | Partie 1, chapitre 10 |
| Horloges **synchronisées** (NTP) | Validité des certificats TLS, lisibilité des journaux |

---

### 5.3.2. Réplication des services

La haute disponibilité des **managers** protège l'administration du cluster ; celle des **applications** dépend de leurs **répliques** :

| Règle | Mise en œuvre |
|---|---|
| **Au moins 2 répliques** de chaque service sans état | `--replicas 2` (chapitre 6) ; une seule réplique = une interruption à chaque panne ou mise à jour |
| Répliques sur des **nœuds différents** | L'ordonnanceur répartit par défaut ; `--replicas-max-per-node 1` l'impose |
| Répliques dans des **zones différentes** | Préférence de placement `--placement-pref spread=node.labels.zone` |
| Assez de **capacité libre** pour absorber une panne | Avec N nœuds, prévoir que N − 1 (voire N − 2) portent toute la charge |
| Services **avec état** | Leur haute disponibilité passe par la réplication du logiciel (chapitre 4) |

Répartir 6 répliques sur les zones `a` (`manager1`) et `b` (`worker1`, `worker2`) :

```bash
docker service create --name zones --replicas 6 --placement-pref spread=node.labels.zone nginx:1.28-alpine
docker service ps zones --filter desired-state=running --format '{{.Node}}' | sort | uniq -c
```

```
      3 manager1
      1 worker1
      2 worker2
```

L'ordonnanceur répartit **d'abord par zone** (3 + 3), puis entre les nœuds de chaque zone. Sans la préférence, il aurait réparti par nœud (2 + 2 + 2), et la perte de la zone `b` aurait emporté 4 répliques sur 6.

Une réplique au plus par nœud :

```bash
docker service create --detach --name unparnoeud --replicas 4 --replicas-max-per-node 1 nginx:1.28-alpine
docker service ps unparnoeud --format '{{.Name}} {{.Node}} {{.CurrentState}} {{.Error}}'
docker service ls --format '{{.Name}} {{.Replicas}}'
```

```
unparnoeud.1 worker1 Running 7 seconds ago
unparnoeud.2 worker2 Running 7 seconds ago
unparnoeud.3 manager1 Running 7 seconds ago
unparnoeud.4  Pending 7 seconds ago "no suitable node (max replica…"
unparnoeud 3/4 (max 1 per node)
```

Avec trois nœuds, la quatrième réplique attend un quatrième nœud. Le chapitre 6 détaille contraintes, préférences, réservations et limites.

---

### 5.3.3. Élimination des points de défaillance uniques

Un **point de défaillance unique** (*single point of failure*, SPOF) est un composant dont la panne arrête tout le service. Trois managers ne suffisent pas si un autre composant est unique :

| Composant | SPOF typique | Solution |
|---|---|---|
| **Managers** | Un seul manager, ou tous dans la même zone | 3 ou 5 managers répartis ([5.3.1](#531-répartition-des-managers)) |
| **Point d'entrée** | Les clients ou le DNS visent l'IP d'**un** nœud | Répartiteur externe (HAProxy, répartiteur du cloud) vers **plusieurs** nœuds : le routing mesh répond sur chacun ; ou une IP virtuelle partagée (keepalived/VRRP) |
| **Adresse pour rejoindre le cluster** | Tous les nœuds rejoignent `manager1` | Nom DNS listant plusieurs managers |
| **Registry** | Le registry tombe : aucune nouvelle tâche ne peut télécharger son image | Registry répliqué ou géré, cache local (chapitre 3) |
| **Stockage** | Un volume `local` lie un service à un nœud ; un serveur NFS unique | Stockage répliqué, sauvegardes (chapitres 4 et 12) |
| **Services d'état** | Une seule base de données | Réplication du logiciel, service géré |
| **Réseau, alimentation** | Un commutateur, un onduleur, un lien Internet | Redondance physique, plusieurs zones |
| **Humains et secrets** | La clé de déverrouillage ou le jeton manager connus d'une seule personne | Gestionnaire de mots de passe d'équipe, procédures écrites |

```
                       ┌──────────────────────┐
         clients ────► │ répartiteur externe  │  (lui-même redondant : VRRP, service du cloud)
                       └───┬───────┬───────┬──┘
                           ▼       ▼       ▼          routing mesh : chaque nœud répond
         zone a ┌─────────────┐ ┌─────────────┐ ┌─────────────┐ zone c
                │ manager1    │ │ manager2    │ │ manager3    │
                │ (drain)     │ │ (drain)     │ │ (drain)     │   zone b
                └─────────────┘ └─────────────┘ └─────────────┘
                ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
                │ worker a1   │ │ worker b1   │ │ worker c1   │   répliques réparties
                └─────────────┘ └─────────────┘ └─────────────┘   par zone (spread)
```

> 📌 **À retenir** : la haute disponibilité se raisonne de **bout en bout**, du DNS du client jusqu'au disque. Pour chaque composant, posez la question : « que se passe-t-il s'il disparaît maintenant ? ».

---

## 5.4. Gestion d'un nœud défaillant

### 5.4.1. Détection d'une panne

#### Les battements de cœur des nœuds

Chaque nœud envoie au manager un **battement de cœur** (*heartbeat*) à chaque **période** (`Heartbeat Period: 5 seconds`). Sans nouvelles pendant un peu plus de deux périodes, le manager déclare le nœud `Down` (`heartbeat failure`) et l'**orchestrateur** recrée ses tâches ailleurs.

Mesure sur un worker dont on arrête Docker :

```bash
# Sur worker1
echo "arrêt : $(date +%T)"; sudo systemctl stop docker.service docker.socket
```

```bash
# Sur manager1
until docker node ls --format '{{.Hostname}} {{.Status}}' | grep -q "worker1 Down"; do sleep 1; done; echo "Down : $(date +%T)"
docker node inspect worker1 --format '{{.Status.State}} : {{.Status.Message}}'
```

```
arrêt : 08:21:32
Down : 08:21:44
down : heartbeat failure
```

Douze secondes (15 lors d'un autre essai). Avec une période plus courte, la détection est plus rapide :

```bash
docker swarm update --dispatcher-heartbeat 2s
```

```
arrêt : 08:22:13
Down : 08:22:18
```

| Période | Détection mesurée | Contrepartie |
|---|---|---|
| 5 s (défaut) | 12 à 15 s | — |
| 2 s | 5 s | Plus de trafic vers les managers ; un nœud momentanément surchargé ou un réseau lent peut être déclaré `Down` à tort, et ses tâches déplacées inutilement |

> 💡 Un **manager** leader injoignable met plus longtemps à passer `Down` (38 secondes dans l'expérience de [5.2.1](#521-algorithme-de-consensus-raft)) : il faut d'abord une élection, puis le nouveau leader attend les battements de cœur de tous les nœuds.

#### Les états d'un nœud

| `STATUS` | Signification |
|---|---|
| `Ready` | Le nœud envoie ses battements de cœur |
| `Down` | Plus de battements : nœud arrêté, Docker arrêté, réseau coupé, ou nœud parti (`swarm leave`) |
| `Unknown` | Le manager (souvent un nouveau leader) ne sait pas encore : en attente du premier battement |
| `Disconnected` | Nœud déconnecté de façon prolongée |

| `MANAGER STATUS` | Signification |
|---|---|
| `Leader` | Le leader Raft |
| `Reachable` | Manager joignable, membre du quorum |
| `Unreachable` | Manager injoignable : il **compte** dans le calcul du quorum, mais ne vote pas |
| (vide) | Worker |

> ⚠️ Un nœud `Down` n'est pas forcément **arrêté** : en cas de **coupure réseau**, ses conteneurs peuvent tourner encore, pendant que leurs remplaçants démarrent ailleurs (d'où les comptes du type `8/6`, partie 1, chapitre 10). Pour un service qui ne doit **jamais** tourner en double (un traitement par lots qui écrit dans une base), prévoyez un verrou applicatif.

#### Surveiller

| Quoi | Comment |
|---|---|
| Nœuds `Down`, managers `Unreachable` | `docker node ls`, `docker info --format '{{.Swarm.Managers}} {{.Swarm.Nodes}}'` ; métriques des managers (chapitre 9) |
| Élections fréquentes | `journalctl -u docker | grep "became leader"` : signe de managers surchargés ou d'un réseau instable |
| Tâches qui échouent en boucle | `docker service ps <service>` (colonne `ERROR`) |

---

### 5.4.2. Disponibilité des nœuds (`active`, `pause`, `drain`)

La **disponibilité** (*availability*) d'un nœud est une décision de l'administrateur, indépendante de son état (`Ready`/`Down`) :

| Disponibilité | Nouvelles tâches | Tâches existantes | Usage |
|---|---|---|---|
| `active` | Oui | Restent | Fonctionnement normal |
| `pause` | **Non** | **Restent** | Geler un nœud suspect, le temps d'enquêter, sans perturber ce qui tourne |
| `drain` | **Non** | **Déplacées** sur d'autres nœuds | Maintenance (mise à jour, redémarrage), managers dédiés, retrait d'un nœud |

```bash
docker node update --availability pause worker1
docker node update --availability drain worker1
docker node update --availability active worker1
```

Expérience avec un service `web` (6 répliques) et un service global `agent`, en observant la répartition à chaque étape :

```
départ              : 1 agent manager1, 1 agent worker1, 1 agent worker2, 2 web manager1, 2 web worker1, 2 web worker2
pause + 9 répliques : 1 agent manager1, 1 agent worker1, 1 agent worker2, 4 web manager1, 2 web worker1, 3 web worker2
drain               : 1 agent manager1, 1 agent worker2, 4 web manager1, 5 web worker2
active              : 1 agent manager1, 1 agent worker1, 1 agent worker2, 4 web manager1, 5 web worker2
```

| Étape | Constat |
|---|---|
| `pause`, puis passage à 9 répliques | Les 3 nouvelles répliques vont sur `manager1` et `worker2` ; `worker1` **garde** ses 2 répliques et son agent |
| `drain` | Les répliques **et** la tâche globale quittent `worker1` |
| Retour à `active` | Seule la tâche **globale** revient ; les répliques `web` restent où elles sont |

> 📌 **À retenir** : Swarm ne **rééquilibre** jamais de lui-même des tâches qui fonctionnent. Après une maintenance, les nœuds revenus restent vides jusqu'au prochain déploiement, ou jusqu'à un `docker service update --force <service>` (recréation progressive, partie 1, chapitre 10).

> 💡 `drain` arrête les conteneurs avec leur signal d'arrêt et leur délai de grâce (`stop_grace_period`, chapitre 2) : c'est un arrêt **propre**, contrairement à une panne.

#### Procédure de maintenance d'un nœud

```bash
docker node update --availability drain worker1      # 1. Vider le nœud
docker service ps --filter node=worker1 --filter desired-state=running -q <service>   # 2. Vérifier (vide)
# 3. Sur worker1 : mises à jour, redémarrage…
docker node ls                                        # 4. Attendre qu'il soit Ready
docker node update --availability active worker1     # 5. Le remettre en service
docker service update --force <service>               # 6. (Facultatif) rééquilibrer
```

Pour un **manager**, vérifiez d'abord que le quorum supportera son absence : avec 3 managers, ne faites jamais la maintenance de deux managers en même temps.

---

### 5.4.3. Remplacement d'un manager

Remplacer un manager (matériel à changer, système à réinstaller, migration) se fait **sans jamais passer sous le quorum** : on ajoute d'abord le nouveau, on retire ensuite l'ancien.

```
  Remplacer le manager C par la machine D, dans un cluster de 3 managers (A, B, C) :

   départ             1. promote D          2. demote C           3. drain C, leave, node rm C
   A  B  C   D(w)     A  B  C  D            A  B  D   C(w)        A  B  D
   3 managers         4 managers            3 managers            3 managers
   quorum 2           quorum 3              quorum 2              quorum 2
```

On ne descend jamais sous 3 managers ; pendant l'étape 1, le cluster en compte 4 (quorum 3) : terminez l'opération sans attendre.

Le laboratoire n'a que trois VM : on part de **deux** managers (`manager1`, `worker1`) et d'un worker (`worker2`), et on remplace le manager `worker1` par `worker2` (2 → 3 → 2 managers) :

```bash
# Sur un manager
docker node promote worker2                              # 1. Le nouveau manager d'abord
docker node demote worker1                               # 2. L'ancien redevient worker
docker node update --availability drain worker1          # 3. Ses tâches partent ailleurs
docker node ls
```

```
Node worker2 promoted to a manager in the swarm.
Manager worker1 demoted in the swarm.
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
6i9yujc9bvng1mdg91gw881mo *   manager1   Ready     Active         Leader           29.9.1
po0gl8w2794egv5c097537nip     worker1    Ready     Drain                           29.9.1
0ga4fzrdeik49dev95zfyyf02     worker2    Ready     Active         Reachable        29.9.1
```

```bash
# Sur worker1
docker swarm leave                                       # 4. Le nœud quitte le cluster
```

```bash
# Sur un manager, une fois worker1 « Down » (quelques secondes)
docker node inspect worker1 --format '{{.Status.State}} : {{.Status.Message}}'
docker node rm worker1                                   # 5. Effacé de la liste
```

```
down : heartbeat failure
worker1
```

> ⚠️ **Ordre des opérations** : rétrograder **avant** de promouvoir le remplaçant ferait descendre le nombre de managers (de 3 à 2 : plus aucune panne tolérée). Et une rétrogradation lancée alors qu'un autre manager est en panne peut faire perdre le quorum au milieu de l'opération, et laisser le cluster dans un état incohérent (un nœud rétrogradé dans la configuration, mais toujours compté comme manager injoignable). Vérifiez `docker node ls` **avant** chaque étape.

> ⚠️ **Ne réutilisez pas** le répertoire `/var/lib/docker/swarm` d'un manager retiré ou restauré sur une autre machine : chaque nœud a une identité unique. Un manager **définitivement perdu** se rétrograde puis s'efface depuis un manager vivant (`docker node demote`, puis `docker node rm --force`).

#### Les managers verrouillés (*autolock*)

Le journal Raft est chiffré sur disque, mais par défaut sa **clé** est stockée sur le même disque : qui vole le disque d'un manager peut lire les secrets du cluster. Le **verrouillage automatique** (*autolock*) retire cette clé du disque : un manager qui redémarre ne peut plus lire le journal tant qu'un administrateur ne lui a pas fourni la **clé de déverrouillage**.

```bash
docker swarm update --autolock=true
```

```
Swarm updated.
To unlock a swarm manager after it restarts, run the `docker swarm unlock`
command and provide the following key:

    SWMKEY-1-4G3ENqMoggXCZpMywWhmXgQDYE0RMyl0ZTBg5Oq6O2Y

Remember to store this key in a password manager, since without it you
will not be able to restart the manager.
```

Redémarrons Docker sur le manager `worker2` :

```bash
# Sur worker2
sudo systemctl restart docker
docker info --format 'Swarm={{.Swarm.LocalNodeState}}'
docker node ls
```

```
Swarm=locked
Error response from daemon: Swarm is encrypted and needs to be unlocked before it can be used. Please use "docker swarm unlock" to unlock it.
```

Et sur `manager1`, l'autre manager :

```
Error response from daemon: rpc error: code = DeadlineExceeded desc = context deadline exceeded
```

Le manager verrouillé ne participe pas à Raft : avec **deux** managers, le cluster a perdu son quorum. Déverrouillage :

```bash
# Sur worker2
docker swarm unlock                     # Demande la clé (ou la lit sur l'entrée standard)
```

| Commande | Rôle |
|---|---|
| `docker swarm unlock-key` | Affiche la clé actuelle (sur un manager déverrouillé) |
| `docker swarm unlock-key --rotate` | Génère une nouvelle clé (après un départ dans l'équipe) |
| `docker swarm update --autolock=false` | Désactive le verrouillage |

> ⚠️ L'autolock protège les secrets au repos, mais chaque redémarrage d'un manager (mise à jour du noyau, coupure de courant) demande une **intervention humaine**. Si tous les managers redémarrent en même temps et que la clé est perdue, le cluster est perdu. Conservez la clé dans un gestionnaire de mots de passe d'équipe, et prévoyez-la dans les procédures de reprise.

---

### 5.4.4. Récupération du cluster (`--force-new-cluster`)

Quand la majorité des managers est **définitivement** perdue, le quorum ne reviendra pas. `docker swarm init --force-new-cluster`, exécuté sur un manager **survivant**, reconstruit un cluster à **un seul manager** à partir de **son** journal Raft : services, réseaux, secrets, configs et nœuds sont conservés.

```bash
# Sur manager1 : worker1 et worker2 (managers) sont perdus
docker swarm init --force-new-cluster --advertise-addr 192.168.56.111
docker node ls
docker service ls
docker info --format 'ClusterID={{.Swarm.Cluster.ID}} Managers={{.Swarm.Managers}}'
```

```
Swarm initialized: current node (rvcahddb8fvjwxcn8vez9wd9n) is now a manager.

To add a worker to this swarm, run the following command:

    docker swarm join --token SWMTKN-1-1z2y65xrez4ez7gg79ra781yo0hr7611o4jaqb12yayt3ofeau-35614b7wzlh8lcfbizr555i00 192.168.56.111:2377

To add a manager to this swarm, run 'docker swarm join-token manager' and follow the instructions.
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
rvcahddb8fvjwxcn8vez9wd9n *   manager1   Ready     Active         Leader           29.9.1
ntyc0hclxga13g9yy4lh7cbny     worker1    Unknown   Active                          29.9.1
ub7mv7x3pq4t3ppejsvaoptz2     worker2    Down      Active                          29.9.1
ID             NAME      MODE         REPLICAS   IMAGE               PORTS
l9z0af6rbltg   web       replicated   6/6        nginx:1.28-alpine   *:8080->80/tcp
ClusterID=pilqi31mu48svjqs4b4edoxnw Managers=1
```

| Ce qui est conservé | Ce qui change |
|---|---|
| L'**identifiant** du cluster, la CA, les **jetons** (identiques à ceux d'avant) | Un seul membre Raft : le survivant |
| Services, réseaux, secrets, configs, labels | Les anciens managers n'ont plus de statut de manager dans la liste (colonne vide) |
| La liste des nœuds | L'orchestrateur replanifie les tâches des nœuds `Down` sur le survivant |

Quelques secondes plus tard, les tâches des nœuds perdus ont été recréées sur `manager1` :

```
web.1 manager1 Running less than a second ago
web.2 manager1 Running 29 seconds ago
...
web.6 manager1 Running less than a second ago
```

#### Que deviennent les anciens managers ?

**S'ils reviennent** (c'était en fait une longue panne), le résultat surprend : ils sont toujours **managers dans la configuration** du cluster (`docker node inspect worker1 --format '{{.Spec.Role}}'` → `manager`), mais plus membres de Raft. Au redémarrage, `worker1` rejoint le cluster comme **worker**, puis Swarm le **repromeut** automatiquement, au bout de 30 à 45 secondes selon les essais :

```
démarré 08:18:57
08:19:04 manager1:Ready:Leader worker1:Ready: worker2:Down:  managers=1
...
08:19:24 manager1:Ready:Leader worker1:Ready: worker2:Down:  managers=1
08:19:29 manager1:Ready:Leader worker1:Ready:Reachable worker2:Down:  managers=2
```

Son journal Docker l'explique : `manager removed from raft cluster, stopping manager`, puis `forced certificate renewal`. Il abandonne son ancien journal Raft et repart de celui du nouveau cluster.

**S'ils sont perdus**, on les efface de la liste, puis on reconstitue le quorum en promouvant d'autres nœuds :

```bash
docker node demote worker2                     # Refusé : il n'est plus membre de Raft
docker node rm --force worker2                 # Effacé directement
docker node promote <autre nœud>               # Revenir à 3 managers au plus vite
```

```
Error response from daemon: rpc error: code = NotFound desc = can't find manager in raft memberlist
worker2
```

(Sans `--force`, `node rm` d'un nœud `Down` réussit aussi ; `--force` évite d'attendre qu'il soit déclaré `Down`.)

Une machine effacée de la liste qui **revient quand même** reste isolée, persuadée d'appartenir à l'ancien cluster :

```
Swarm=pending Manager=true Err=rpc error: code = Unknown desc = The swarm does not have a leader. It's possible that too few managers are online. Make sure more than half of the managers are online.
```

On la remet à zéro (`docker swarm leave --force`), puis elle rejoint le cluster comme un nouveau nœud.

> ⚠️ **Un seul** `--force-new-cluster`, sur **un seul** survivant. L'exécuter sur deux managers isolés (chacun croyant être le seul survivant) crée **deux** clusters avec le même identifiant : c'est un *split-brain*, à démêler à la main. Avant de forcer, assurez-vous que les autres managers sont **réellement** hors service (éteints, isolés du réseau).

> 📌 **À retenir** : `--force-new-cluster` est la procédure d'urgence quand la majorité des managers est perdue mais qu'**un** manager survit. Ensuite : retirer les managers perdus, **reconstituer 3 managers**, vérifier les services. Sans aucun survivant, il reste la restauration d'une sauvegarde (chapitre 12).

---

## Résumé

- **Managers** : plan de contrôle (API, ordonnanceur, orchestrateur, CA), journal Raft **chiffré** dans `/var/lib/docker/swarm/raft`. **Workers** : exécutent les tâches. Échanges en **TLS mutuel**, certificats de 3 mois renouvelés automatiquement, rôle inscrit dans le certificat.
- **Jetons** : empreinte de la CA + secret ; le jeton manager donne le contrôle total. `join-token --rotate` après une fuite. Promotion/rétrogradation : `docker node promote`/`demote`. Retrait : `swarm leave` sur le nœud, puis `node rm` ; un manager se rétrograde d'abord.
- **Labels de nœud** (`node update --label-add`, contrainte `node.labels.*`) posés par un manager, donc sûrs ; **labels du moteur** (`daemon.json`, `engine.labels.*`) déclarés par le nœud lui-même.
- **Raft** : un leader élu par mandat ; élection après environ 10 s sans battement de cœur ; une écriture est validée quand la **majorité** l'a reçue.
- **Quorum** = ⌊N/2⌋ + 1 : 3 managers tolèrent 1 panne, 5 en tolèrent 2 ; nombre **impair**, au plus 7. Deux managers ne tolèrent **aucune** panne.
- **Perte du quorum** : les conteneurs continuent de tourner et de répondre, mais plus aucune administration ni **auto-réparation**. Redémarrer les managers, ou `--force-new-cluster` s'ils sont perdus.
- **Haute disponibilité** : managers répartis sur **trois** domaines de panne, dédiés (`drain`) ; au moins 2 répliques, réparties par zone (`--placement-pref spread=…`) ; aucun **point de défaillance unique** (point d'entrée, registry, stockage, clés).
- **Détection** : battements de cœur toutes les 5 s, nœud `Down` en 12 s environ (`--dispatcher-heartbeat`). **Disponibilité** : `active`, `pause` (garde ses tâches), `drain` (les déplace) ; pas de rééquilibrage automatique.
- **Remplacer un manager** : promouvoir le nouveau, rétrograder l'ancien, `drain`, `leave`, `node rm`. **Autolock** : clé de déverrouillage à fournir à chaque redémarrage d'un manager (un manager verrouillé ne vote pas).
- **`--force-new-cluster`** sur un seul survivant : conserve services et jetons ; les anciens managers qui reviennent sont repromus, ceux qui sont effacés doivent faire `swarm leave --force`.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Autolock** | Verrouillage des managers : la clé de chiffrement du journal Raft n'est pas stockée sur le disque et doit être fournie au redémarrage |
| **Battement de cœur** (*heartbeat*) | Message périodique qui signale qu'un nœud (ou le leader Raft) est vivant |
| **Candidat** (*candidate*) | Manager qui demande les votes des autres pour devenir leader |
| **Consensus** | Accord de plusieurs machines sur une même suite de décisions, malgré les pannes |
| **Disponibilité** (*availability*) | Choix de l'administrateur : `active`, `pause` ou `drain` |
| **Domaine de panne** (*failure domain*) | Ensemble de composants qui tombent ensemble (baie, salle, zone) |
| **Follower** | Manager qui suit le leader et réplique son journal |
| **Jeton d'adhésion** (*join token*) | Secret qui permet à une machine de rejoindre le cluster, comme worker ou comme manager |
| **Journal Raft** | Suite ordonnée des modifications de l'état du cluster, répliquée sur les managers |
| **Label de nœud** | Paire clé=valeur posée par un manager sur un nœud, utilisable dans les contraintes |
| **Label du moteur** (*engine label*) | Paire clé=valeur déclarée par le nœud dans son `daemon.json` |
| **Leader** | Manager élu qui décide et écrit dans le journal Raft |
| **Mandat** (*term*) | Période numérotée de Raft, ouverte par une élection, avec au plus un leader |
| **Point de défaillance unique** (*SPOF*) | Composant dont la panne arrête tout le service |
| **Promotion / rétrogradation** | Passage d'un nœud de worker à manager / de manager à worker |
| **Quorum** | Majorité stricte des managers, nécessaire à toute décision : ⌊N/2⌋ + 1 |
| **Raft** | Algorithme de consensus utilisé par les managers Swarm (et par etcd, Kubernetes) |
| ***Split-brain*** | Situation où deux parties d'un système se croient chacune légitimes et divergent |

---

## Travaux pratiques

> Prérequis : les trois VM, aucun cluster Swarm actif (`docker info --format '{{.Swarm.LocalNodeState}}'` affiche `inactive`). Pour arrêter et relancer Docker sur une VM : `sudo systemctl stop docker.service docker.socket` et `sudo systemctl start docker`. Le script `~/demos/avance/05/surveiller.sh` affiche l'état des nœuds chaque seconde.
>
> Solutions : [Exercices/05_ClusterDocker.md](Exercices/05_ClusterDocker.md)

### TP 1 — Un cluster à trois managers

1. Initialisez le cluster sur `manager1`. Affichez les deux jetons : qu'ont-ils en commun ? Tentez de rejoindre le cluster depuis `worker1` avec un jeton dont le secret est faux, puis avec un jeton dont l'empreinte de la CA est fausse.
2. Faites rejoindre `worker1` **directement comme manager** et `worker2` **comme worker**, puis promouvez `worker2`. Vérifiez avec `docker node ls` et `docker info`.
3. Comparez le contenu de `/var/lib/docker/swarm` sur un manager et sur un worker (avant la promotion de `worker2`). Affichez le sujet du certificat d'un manager et d'un worker.
4. Créez un service `web` (6 répliques de `nginx:1.28-alpine`, port 8080). Il servira aux TP suivants.

### TP 2 — Labels et placement

1. Posez le label `zone` (`a`, `b`, `b`) sur les trois nœuds et `disque=ssd` sur `worker2`. Listez les nœuds qui ont un disque SSD.
2. Créez un service contraint aux nœuds SSD, puis un service contraint à `disque=nvme`. Que se passe-t-il ? Pourquoi faut-il `--detach` ?
3. Créez un service de 6 répliques réparties par zone. Comparez avec une répartition sans préférence.
4. Sur `worker2`, ajoutez un label du moteur `datacenter=bxl`. Vérifiez qu'il est visible depuis un manager et utilisable dans une contrainte. Retirez-le. Pourquoi ne faut-il pas utiliser ce type de label pour une contrainte de sécurité ?

### TP 3 — Élection d'un leader

1. Lancez `surveiller.sh` sur un manager qui n'est pas le leader. Arrêtez Docker sur le leader. Combien de temps dure l'élection ? Qui est élu ? Le service `web` est-il interrompu ?
2. Retrouvez l'élection dans le journal de Docker du nouveau leader. Quel est le numéro du mandat ? Combien de votes ?
3. Relancez Docker sur l'ancien leader. Redevient-il leader ?

### TP 4 — Perte du quorum

1. Arrêtez Docker sur deux managers. Sur le troisième, essayez `docker node ls`, `docker service scale`, `docker service create`. Que dit `docker info` ?
2. Les conteneurs `web` du survivant répondent-ils ? Tuez-en un : est-il remplacé ?
3. Relancez **un** des deux managers. Combien de temps faut-il pour retrouver un cluster administrable ? Que devient le service `web` ?
4. Relancez le dernier manager.

### TP 5 — Combien de managers ?

1. Rétrogradez un manager pour n'en garder que deux. Arrêtez Docker sur l'un des deux : le cluster est-il administrable ? Concluez.
2. Complétez le tableau des pannes tolérées pour 1 à 7 managers. Pourquoi Docker déconseille-t-il plus de 7 managers ?
3. Proposez une répartition de 5 managers sur 3 salles, puis sur 2 salles. Laquelle tolère la perte d'une salle ?
4. Revenez à trois managers.

### TP 6 — Détection et disponibilité

1. Rétrogradez `worker1` (worker pour ce TP). Arrêtez Docker sur `worker1` et mesurez le temps avant qu'il soit `Down`. Quel message donne `docker node inspect` ? Relancez Docker.
2. Réglez la période des battements de cœur à 2 secondes et refaites la mesure. Quel est le risque d'une valeur trop courte ? Revenez à 5 secondes.
3. Créez un service global `agent`. Passez `worker1` en `pause`, puis passez `web` à 9 répliques ; passez-le en `drain` ; remettez-le `active`. Relevez la répartition des tâches à chaque étape et expliquez.
4. Rééquilibrez `web`.

### TP 7 — Remplacer un manager

Point de départ : `manager1` et `worker2` managers, `worker1` worker.

1. Essayez de supprimer (`docker node rm`) le manager `worker2`, puis de lui faire quitter le cluster (`docker swarm leave`). Lisez les messages.
2. Remplacez le manager `worker2` par `worker1`, dans le bon ordre, sans jamais passer sous le quorum. Faites ensuite revenir `worker2` comme worker.
3. Activez l'autolock. Redémarrez Docker sur un manager. Que se passe-t-il sur ce manager ? Et sur l'autre ? Déverrouillez, puis désactivez l'autolock.

### TP 8 — Récupérer un cluster

Point de départ : trois managers, le service `web`.

1. Arrêtez Docker sur deux managers, en considérant qu'ils sont perdus. Reconstruisez le cluster sur le survivant. Qu'est-ce qui est conservé ? Les jetons ont-ils changé ?
2. Relancez l'un des managers « perdus ». Que devient-il ? Au bout de combien de temps ?
3. Supprimez le second de la liste des nœuds, puis relancez-le. Dans quel état est-il ? Faites-le rejoindre le cluster proprement.
4. Démontez le cluster sur les trois VM.

---

➡️ **Chapitre suivant** : [6. Orchestration avec Docker Swarm](06_OrchestrationAvecDockerSwarm.md)
