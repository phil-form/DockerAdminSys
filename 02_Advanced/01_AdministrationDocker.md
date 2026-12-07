# Chapitre 1 — Administration Docker

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - déployer **Portainer** sur un hôte isolé et sur un **cluster Swarm**, avec son agent ;
> - organiser l'accès à Portainer : **utilisateurs**, **équipes**, droits sur les **environnements** et propriété des **ressources** ;
> - gérer **plusieurs environnements** (socket local, agent, API TCP+TLS, Edge Agent), les regrouper et automatiser leur gestion par l'API ;
> - **limiter et prioriser** les ressources d'un conteneur (mémoire, swap, CPU, processus, entrées-sorties) et lire ces limites dans les **cgroups v2** ;
> - choisir et vérifier une **politique de redémarrage**, y compris au redémarrage du daemon, avec `live-restore`, dans Compose et dans Swarm ;
> - choisir un **driver de logs** (`json-file`, `local`, `journald`, `syslog`, `fluentd`…) et en maîtriser les options ;
> - administrer des daemons **à distance** par SSH ou par TCP+TLS, avec les **contextes Docker**.

> 💡 Ce chapitre approfondit des notions vues dans la partie 1 : Portainer (chapitre 5), cgroups (chapitre 1), politiques de redémarrage (chapitre 4), `daemon.json` et logs (chapitre 3), modes de communication avec le daemon (chapitre 2), Swarm (chapitre 10). Les rappels sont brefs ; l'accent est mis sur ce qui sert **en exploitation**.

---

## Sommaire

- [1.1. L'interface d'administration Docker](#11-linterface-dadministration-docker)
  - [1.1.1. Déploiement de Portainer (standalone et Swarm)](#111-déploiement-de-portainer-standalone-et-swarm)
  - [1.1.2. Gestion des utilisateurs et des accès](#112-gestion-des-utilisateurs-et-des-accès)
  - [1.1.3. Gestion de plusieurs environnements](#113-gestion-de-plusieurs-environnements)
- [1.2. Administration des conteneurs](#12-administration-des-conteneurs)
  - [1.2.1. Limitation des ressources (CPU, mémoire)](#121-limitation-des-ressources-cpu-mémoire)
  - [1.2.2. Politiques de redémarrage](#122-politiques-de-redémarrage)
  - [1.2.3. Drivers de logs](#123-drivers-de-logs)
  - [1.2.4. Contextes Docker et administration à distance](#124-contextes-docker-et-administration-à-distance)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 1.1. L'interface d'administration Docker

### 1.1.1. Déploiement de Portainer (standalone et Swarm)

#### Rappel : l'architecture de Portainer

Portainer se compose de deux programmes (partie 1, chapitre 5) :

| Composant | Image | Rôle |
|---|---|---|
| **Serveur** (*Portainer Server*) | `portainer/portainer-ce:lts` | Interface web, API REST, base de données (utilisateurs, environnements, droits) dans le volume `/data` |
| **Agent** (*Portainer Agent*) | `portainer/agent:lts` | Relais installé sur chaque hôte géré : il parle au daemon local par le socket et expose une API au serveur (port **9001**) |

Le serveur peut aussi parler **directement** à un daemon, sans agent : par le socket Unix (hôte local) ou par l'API TCP+TLS (hôte distant, voir [1.1.3](#113-gestion-de-plusieurs-environnements)). L'agent apporte des fonctions en plus : navigation dans les volumes, vue de tous les nœuds d'un cluster, console des conteneurs sans exposer l'API Docker.

| Édition | Licence | Contenu |
|---|---|---|
| **Community Edition** (CE) | Libre (zlib), gratuite | Toutes les fonctions de gestion ; deux rôles : administrateur et utilisateur standard |
| **Business Edition** (BE) | Commerciale (gratuite jusqu'à 3 nœuds) | En plus : rôles fins (RBAC), Active Directory, journal d'audit, registres avancés, assistance |

> 💡 Ce support utilise **Portainer CE 2.45 LTS**. Les versions **LTS** (*Long Term Support*) reçoivent des correctifs plus longtemps ; les versions **STS** (*Short Term Support*, tag `:sts`) apportent les nouveautés plus tôt. En production, préférez LTS et **épinglez** la version exacte (`portainer/portainer-ce:2.45.2`) : serveur et agents doivent avoir la **même version**.

#### Déploiement standalone

Sur un hôte isolé, le serveur se lance avec le socket Docker (partie 1, chapitre 5) :

```bash
docker volume create portainer_data
docker run -d --name portainer --restart always \
  -p 9443:9443 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v portainer_data:/data \
  portainer/portainer-ce:lts
```

Pour gérer un **autre hôte** isolé, on y lance l'agent :

```bash
# Sur l'hôte à gérer
docker run -d --name portainer_agent --restart always \
  -p 9001:9001 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v /var/lib/docker/volumes:/var/lib/docker/volumes \
  -v /:/host \
  portainer/agent:lts
```

| Montage de l'agent | Utilité |
|---|---|
| `/var/run/docker.sock` | Piloter le daemon de l'hôte |
| `/var/lib/docker/volumes` | Parcourir et télécharger le contenu des volumes (*volume browser*) |
| `/:/host` | Parcourir le système de fichiers de l'hôte (*host management*) ; facultatif, à omettre si l'on n'en a pas besoin |

#### Déploiement sur un cluster Swarm

Sur Swarm, Portainer se déploie comme une **stack** (partie 1, chapitre 10) :

- l'**agent** en mode **global** : une tâche par nœud, qui voit le daemon de son nœud ;
- le **serveur** en **une réplique** sur un **manager** (il a besoin de l'API Swarm, que seuls les managers exposent) ;
- un réseau **overlay** commun.

```yaml
# portainer-agent-stack.yml
services:
  agent:
    image: portainer/agent:lts
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - /var/lib/docker/volumes:/var/lib/docker/volumes
    networks:
      - agent_network
    deploy:
      mode: global                               # Un agent sur chaque nœud
      placement:
        constraints: [node.platform.os == linux]

  portainer:
    image: portainer/portainer-ce:lts
    command: -H tcp://tasks.agent:9001 --tlsskipverify   # Se connecter aux agents
    ports:
      - "9443:9443"                              # Interface web et API
      - "8000:8000"                              # Tunnel des Edge Agents (facultatif)
    volumes:
      - portainer_data:/data
    networks:
      - agent_network
    deploy:
      mode: replicated
      replicas: 1                                # Une seule instance (base de données locale)
      placement:
        constraints: [node.role == manager]

networks:
  agent_network:
    driver: overlay
    attachable: true

volumes:
  portainer_data:
```

```bash
docker stack deploy -c portainer-agent-stack.yml portainer
docker stack services portainer
docker stack ps portainer --format '{{.Name}} {{.Node}} {{.CurrentState}}'
```

```
ID             NAME                  MODE         REPLICAS   IMAGE                        PORTS
ouzjxrt5agqv   portainer_agent       global       3/3        portainer/agent:lts
xhuzy4ceckxq   portainer_portainer   replicated   1/1        portainer/portainer-ce:lts   *:8000->8000/tcp, *:9443->9443/tcp
portainer_agent.ay5j7oy3fr4hlq62t2zctqpps worker2 Running 25 seconds ago
portainer_agent.fmntuqa6uxhx0vjlxjinl1jtm worker1 Running 25 seconds ago
portainer_agent.m25q0ildmg5bg4jmtz1ye04tz manager1 Running 25 seconds ago
portainer_portainer.1 manager1 Running 24 seconds ago
```

Points clés de ce fichier :

| Élément | Explication |
|---|---|
| `-H tcp://tasks.agent:9001` | `tasks.agent` est le nom DNS qui renvoie l'adresse de **chaque** tâche de l'agent (partie 1, chapitre 10). Le serveur crée automatiquement l'environnement **`primary`** qui pointe vers les agents. |
| `--tlsskipverify` | Le serveur et les agents chiffrent leurs échanges, avec des certificats autosignés générés au démarrage : on désactive leur vérification. |
| Port publié en mode *ingress* | Grâce au routing mesh, l'interface répond sur **tous les nœuds** (`https://<n'importe quel nœud>:9443`). |
| `replicas: 1` | Portainer stocke sa base dans un fichier (BoltDB) : **une seule** instance peut l'ouvrir. |
| Volume `portainer_data` | Volume **local** au manager. Si la tâche est replanifiée sur un autre manager, elle repart avec un volume **vide** ! |

> ⚠️ **Le volume suit le nœud, pas le service.** Avec plusieurs managers, fixez le serveur sur un nœud précis (`node.hostname == manager1`, ou un *label* de nœud, partie 2, chapitre 5) ou placez `/data` sur un stockage partagé (NFS…). Sinon, la perte du manager fait « oublier » à Portainer tous ses utilisateurs et environnements. Et sauvegardez la configuration (partie 1, chapitre 5).

Le jeton d'installation se lit dans les logs **du service** :

```bash
docker service logs portainer_portainer 2>&1 | grep -o 'setup_token=[0-9a-f]*'
```

```
setup_token=490586bc2b548cffda8adfe9593d61e0b102dac652110f3416038b37bccd616b
```

Une fois l'administrateur créé, l'environnement `primary` regroupe **tous les nœuds** : Portainer affiche, pour chaque conteneur, le nœud qui l'héberge.

> 💡 Dans l'API, une requête sur un environnement Swarm géré par agents porte sur **tous les nœuds**. L'en-tête `X-PortainerAgent-Target: worker1` limite la requête à un nœud : c'est ainsi que l'interface sait sur quel nœud ouvrir une console ou créer un conteneur.

#### Mettre à jour Portainer sur Swarm

```bash
docker service update --image portainer/portainer-ce:2.45.2 portainer_portainer
docker service update --image portainer/agent:2.45.2 portainer_agent
```

Ou, mieux, modifier les tags dans le fichier puis relancer `docker stack deploy` : le fichier reste la référence.

### 1.1.2. Gestion des utilisateurs et des accès

#### Les acteurs

| Objet | Description |
|---|---|
| **Utilisateur** (*user*) | Compte nominatif. Rôle **administrateur** (tous les droits, y compris la gestion de Portainer) ou **utilisateur standard** |
| **Équipe** (*team*) | Groupe d'utilisateurs ; on donne les droits à l'équipe plutôt qu'à chaque personne |
| **Chef d'équipe** (*team leader*) | Utilisateur standard qui gère les **membres** de son équipe |
| **Environnement** | Hôte ou cluster géré (voir [1.1.3](#113-gestion-de-plusieurs-environnements)) |

```
                       ┌──────────────────────────────┐
                       │      Environnement "prod"    │
                       │                              │
  alice ──┐            │  ┌─────────┐  ┌──────────┐   │
          ├─► équipe ──┼─►│ web-api │  │ web-paie │   │
  bob ────┘   "dev"    │  │ (dev)   │  │ (admins) │   │
                       │  └─────────┘  └──────────┘   │
  admin ───────────────┼─► voit et gère tout          │
                       └──────────────────────────────┘
```

#### Deux niveaux de contrôle

Portainer CE contrôle l'accès à **deux niveaux** :

1. **L'environnement** : un utilisateur standard ne voit **aucun** environnement tant qu'on ne lui en a pas donné l'accès, à lui ou à l'une de ses équipes (**Environments → (environnement) → Manage access**).
2. **La ressource** (conteneur, service, volume, réseau, stack…) : chaque ressource créée par Portainer reçoit un **contrôle d'accès** (*access control*, ou propriété) :

| Propriété | Qui voit et gère la ressource |
|---|---|
| **Administrators** | Les administrateurs seulement |
| **Public** | Tous les utilisateurs ayant accès à l'environnement |
| **Restricted** | Les utilisateurs et équipes **désignés** (et les administrateurs) |

Une ressource créée par un utilisateur standard est, par défaut, **privée** : seuls lui et les administrateurs la voient.

```bash
# Ce que voient trois comptes, après qu'alice a créé le conteneur web-alice
# (requêtes à l'API de Portainer, voir 1.1.3)
admin : ["/web-alice"]
alice : ["/web-alice"]
bob : []
# bob tente de le supprimer
{"message":"access denied to resource"}
```

> 📌 **À retenir** : la propriété est enregistrée **dans la base de Portainer**, pas dans Docker : aucun label n'est ajouté au conteneur. Une ressource créée **en dehors** de Portainer (CLI, Compose) n'a pas de propriétaire : elle est visible **des administrateurs seulement**, jusqu'à ce qu'un administrateur lui en attribue un.

> ⚠️ Dans nos tests (2.45.2), seul un **administrateur** peut modifier la propriété d'une ressource : un utilisateur standard, même chef d'équipe, reçoit `Permission denied to update the resource control`. Pour partager une ressource avec une équipe, l'utilisateur standard la crée en choisissant l'équipe dans le formulaire (**Access control → Restricted → teams**), ou demande à un administrateur.

#### Ce qu'un utilisateur standard ne peut pas faire

Donner accès à Docker, c'est donner un accès root à l'hôte (partie 1, chapitre 3). Portainer limite donc les **utilisateurs standards** par des réglages **par environnement** (**Environments → (environnement) → Docker security settings**), tous **restrictifs par défaut** :

| Réglage (API) | Interdit par défaut aux utilisateurs standards |
|---|---|
| `allowBindMountsForRegularUsers` | Les **bind mounts** (`-v /:/host` donnerait accès à tout l'hôte) |
| `allowPrivilegedModeForRegularUsers` | Le mode **privilégié** |
| `allowHostNamespaceForRegularUsers` | Les namespaces de l'hôte (`--pid host`, `--network host`) |
| `allowDeviceMappingForRegularUsers` | L'accès aux périphériques (`--device`) |
| `allowContainerCapabilitiesForRegularUsers` | L'ajout de **capabilities** |
| `allowSysctlSettingForRegularUsers` | Les paramètres `sysctl` |
| `allowSecurityOptForRegularUsers` | Les options `--security-opt` |
| `allowVolumeBrowserForRegularUsers` | La navigation dans les volumes |
| `allowStackManagementForRegularUsers` | (autorisé par défaut) Le déploiement de stacks |

```
{"message":"Proxy failure","details":"Forbidden to use bind mounts"}
{"message":"Proxy failure","details":"Forbidden to use privileged mode"}
```

> ⚠️ Ces garde-fous ne valent que **dans Portainer**. Un utilisateur qui a aussi un compte sur l'hôte, dans le groupe `docker`, les contourne. Et un utilisateur standard autorisé à déployer des **stacks** peut décrire dans un fichier Compose ce que le formulaire lui interdit : vérifiez le comportement de votre version avant d'ouvrir ce droit.

#### Authentification

| Méthode | Édition | Usage |
|---|---|---|
| **Interne** | CE et BE | Comptes stockés dans Portainer (mot de passe de 12 caractères minimum par défaut) |
| **LDAP** | CE et BE | Annuaire d'entreprise (OpenLDAP…) ; synchronisation possible des **groupes** vers les équipes |
| **OAuth** | CE et BE | Fournisseur d'identité (Keycloak, Entra ID, GitLab, Google…) ; authentification unique (*SSO*) |
| **Microsoft Active Directory** | BE | Annuaire Active Directory |

Réglage : **Settings → Authentication**. Le compte administrateur interne reste utilisable en secours.

#### Les rôles de la Business Edition

En CE, un utilisateur standard a, sur les environnements qui lui sont ouverts, les **mêmes droits** que tous les autres utilisateurs standards. La BE ajoute des **rôles** par environnement :

| Rôle (BE) | Droits |
|---|---|
| *Environment administrator* | Tout, sur l'environnement |
| *Operator* | Gérer les conteneurs existants (démarrer, arrêter, console), sans en créer |
| *Helpdesk* | Lecture seule, plus la console et les logs |
| *Read-only user* | Lecture seule |
| *Standard user* | Gérer ses propres ressources |

> 💡 Dans l'API de la CE, le champ `RoleId` des droits d'accès existe déjà (il vaut `0`) : il est simplement ignoré.

### 1.1.3. Gestion de plusieurs environnements

#### Les types de connexion

Un **environnement** (*environment*, anciennement *endpoint*) est un hôte Docker, un cluster Swarm ou un cluster Kubernetes géré par Portainer.

| Connexion | Adresse | Sens de la connexion | Cas d'usage |
|---|---|---|---|
| **Socket** | `unix:///var/run/docker.sock` | — | L'hôte de Portainer lui-même |
| **Agent** | `tcp://hôte:9001` | Serveur → agent | Hôte ou cluster du même réseau ; fonctions étendues |
| **API** | `tcp://hôte:2376` (TLS) | Serveur → daemon | Daemon déjà exposé en TCP+TLS (voir [1.2.4](#124-contextes-docker-et-administration-à-distance)) ; pas d'agent à installer |
| **Edge Agent** | Le serveur publie `:9443` et `:8000` | **Agent → serveur** | Hôte derrière un NAT ou un pare-feu, sites distants, objets connectés |

```
     Agent / API : le serveur se connecte          Edge Agent : l'agent se connecte
                                                   
  ┌───────────┐   tcp:9001 / 2376   ┌───────┐    ┌───────────┐  https:9443 + tunnel:8000  ┌──────────┐
  │ Portainer │ ──────────────────► │ hôte  │    │ Portainer │ ◄───────────────────────── │ hôte     │
  │  serveur  │                     │ géré  │    │  serveur  │                            │ derrière │
  └───────────┘                     └───────┘    └───────────┘                            │ un NAT   │
                                                                                          └──────────┘
```

> 💡 L'**Edge Agent** est enregistré depuis l'interface (**Environments → Add environment → Docker Standalone → Edge Agent**) : Portainer génère la commande `docker run` à exécuter sur l'hôte, avec une clé d'identification (`EDGE_KEY`). L'agent interroge le serveur à intervalle régulier et ouvre un tunnel à la demande : aucun port entrant n'est nécessaire sur l'hôte géré.

#### Ajouter des environnements

Dans l'interface : **Environments → Add environment**, puis le type (Docker Standalone, Docker Swarm…) et la méthode (Agent, API, Socket, Edge Agent).

| Méthode | Informations à fournir |
|---|---|
| Agent | Nom, `adresse:9001` |
| API | Nom, `tcp://adresse:2376`, option **TLS** avec le certificat de la CA, le certificat et la clé du **client** |
| Socket | Nom, chemin du socket |

Le même résultat s'obtient par l'**API REST** de Portainer, ce qui permet d'automatiser l'inventaire :

```bash
P=https://localhost:9443/api
# Authentification : jeton JWT, valable 8 heures par défaut
JWT=$(curl -sk -X POST $P/auth -H 'Content-Type: application/json' \
      -d '{"username":"admin","password":"Formation2026!"}' | jq -r .jwt)
H="Authorization: Bearer $JWT"

# EndpointCreationType : 1 = API Docker (ou socket), 2 = agent, 4 = Edge Agent
curl -sk -X POST $P/endpoints -H "$H" -F Name=local   -F EndpointCreationType=1
curl -sk -X POST $P/endpoints -H "$H" -F Name=worker1 -F EndpointCreationType=2 \
     -F URL=tcp://192.168.56.112:9001 -F TLS=true -F TLSSkipVerify=true -F TLSSkipClientVerify=true
curl -sk -X POST $P/endpoints -H "$H" -F Name=worker2 -F EndpointCreationType=1 \
     -F URL=tcp://192.168.56.113:2376 -F TLS=true \
     -F TLSCACertFile=@ca.pem -F TLSCertFile=@cert.pem -F TLSKeyFile=@key.pem

curl -sk $P/endpoints -H "$H" | jq -r '.[] | "\(.Id) \(.Name) type=\(.Type) \(.URL) status=\(.Status)"'
```

```
1 local type=1 unix:///var/run/docker.sock status=1
2 worker1 type=2 tcp://192.168.56.112:9001 status=1
3 worker2 type=1 tcp://192.168.56.113:2376 status=1
```

`status=1` : l'environnement est joignable (`2` : injoignable).

#### Groupes et tags

Avec des dizaines d'environnements, on les organise :

| Outil | Usage |
|---|---|
| **Groupe** (*environment group*) | Un environnement appartient à **un** groupe. Les **droits d'accès** peuvent être donnés au niveau du groupe : tous ses environnements en héritent. Le groupe par défaut s'appelle *Unassigned*. |
| **Tag** | Étiquettes libres (plusieurs par environnement ou groupe) : `prod`, `site-lyon`, `client-x`… Servent au **filtrage** de la page d'accueil. |

```bash
curl -sk -X POST $P/tags -H "$H" -H 'Content-Type: application/json' -d '{"name":"prod"}'
curl -sk -X POST $P/endpoint_groups -H "$H" -H 'Content-Type: application/json' \
     -d '{"Name":"Production","AssociatedEndpoints":[2,3],"TagIDs":[1]}'
# Accès de l'utilisateur 2 (alice) à tout le groupe
curl -sk -X PUT $P/endpoint_groups/2 -H "$H" -H 'Content-Type: application/json' \
     -d '{"UserAccessPolicies":{"2":{"RoleId":0}}}'
```

Alice voit alors `["worker1","worker2"]`, mais pas `local`.

#### Automatiser : les jetons d'API

Un script (sauvegarde, inventaire, déploiement) ne doit pas stocker un mot de passe. Chaque utilisateur peut créer des **jetons d'API** (**My account → Access tokens**), transmis dans l'en-tête `X-API-Key` :

```bash
curl -sk -X POST $P/users/1/tokens -H "$H" -H 'Content-Type: application/json' \
     -d '{"description":"script-sauvegarde","password":"Formation2026!"}' | jq -r .rawAPIKey
# ptr_tB+XZahFpWGuJJzAI5R9o08xr6z0CzaESiTTMcGGckA=     ← affiché une seule fois
curl -sk $P/endpoints -H "X-API-Key: ptr_tB+XZahF…" | jq -c '[.[].Name]'
```

> ⚠️ Un jeton a **les droits de son utilisateur** : créez un utilisateur dédié au script, avec le minimum d'accès, plutôt qu'un jeton de l'administrateur. Il se révoque dans la même page.

> 💡 L'API sert aussi de **proxy** vers Docker : `GET $P/endpoints/2/docker/containers/json` équivaut à `docker ps` sur l'environnement 2, en respectant les droits de l'utilisateur. Documentation interactive : `https://<serveur>:9443/api/docs` (selon la version).

---

## 1.2. Administration des conteneurs

### 1.2.1. Limitation des ressources (CPU, mémoire)

#### Pourquoi limiter ?

Par défaut, un conteneur peut consommer **toute** la mémoire et **tout** le CPU de l'hôte. Un seul conteneur défaillant (fuite mémoire, boucle infinie) pénalise alors tous les autres : c'est le problème du **voisin bruyant** (*noisy neighbor*, partie 1, chapitre 1). Les limites s'appuient sur les **cgroups v2** du noyau.

Trois familles de réglages :

| Type | Principe | Exemple |
|---|---|---|
| **Limite** (*limit*) | Plafond **dur** : jamais dépassé | `--memory 512m`, `--cpus 1.5` |
| **Réservation** (*reservation*) | Plancher **souple** : protégé en cas de pénurie | `--memory-reservation 256m` |
| **Poids** (*weight*, *shares*) | **Priorité relative**, appliquée seulement en cas de **concurrence** | `--cpu-shares 512` |

#### Mémoire

| Option | Fichier cgroup v2 | Effet |
|---|---|---|
| `--memory 128m` (`-m`) | `memory.max` | Plafond de mémoire vive. Au-delà : récupération de pages, puis **OOM killer** (code 137) |
| `--memory-reservation 64m` | `memory.low` | Mémoire protégée de la récupération quand l'**hôte** manque de mémoire |
| `--memory-swap 256m` | `memory.swap.max` (= swap − memory) | **Total** mémoire + swap. `-1` : swap illimité |
| `--oom-score-adj 500` | — | Rend le conteneur plus (ou moins) susceptible d'être choisi par l'OOM killer de l'**hôte** |

```bash
docker run -d --name lim --memory 128m --memory-reservation 64m --memory-swap 256m \
  --cpus 0.5 --pids-limit 50 --ulimit nofile=1024:2048 alpine:3.22 sleep 1000
docker exec lim sh -c 'cd /sys/fs/cgroup; for f in memory.max memory.low memory.swap.max cpu.max cpu.weight pids.max; do echo "$f = $(cat $f)"; done'
```

```
memory.max = 134217728
memory.low = 67108864
memory.swap.max = 134217728
cpu.max = 50000 100000
cpu.weight = 100
pids.max = 50
```

**La règle du swap**, souvent mal comprise :

| Options | Mémoire vive | Swap utilisable | Total |
|---|---|---|---|
| `--memory 64m` seul | 64 Mo | **64 Mo** (autant que la mémoire) | 128 Mo |
| `--memory 64m --memory-swap 64m` | 64 Mo | **0** | 64 Mo |
| `--memory 64m --memory-swap 256m` | 64 Mo | 192 Mo | 256 Mo |
| `--memory 64m --memory-swap -1` | 64 Mo | Illimité | — |
| `--memory 64m --memory-swap 32m` | Refusé : `Minimum memoryswap limit should be larger than memory limit` | | |

```bash
# 100 Mo demandés, 64 Mo de mémoire : le swap absorbe le dépassement
docker run --rm --memory 64m python:3.13-alpine python -c "b=bytearray(100*1024*1024); print('100 Mo alloués')"
# 100 Mo alloués
# Sans swap : tué
docker run --rm --memory 64m --memory-swap 64m python:3.13-alpine python -c "b=bytearray(100*1024*1024); print('100 Mo alloués')"; echo "code=$?"
# code=137
```

> ⚠️ Un conteneur qui **swappe** reste vivant mais devient **très lent**. Pour un service dont la latence compte (base de données, API), mettez `--memory-swap` égal à `--memory` : mieux vaut un arrêt net (et un redémarrage) qu'un service qui rampe. Le comportement dépend aussi de la présence de swap sur l'hôte (`free -m`).

**Options obsolètes avec les cgroups v2** : Docker les accepte mais les ignore, avec un avertissement.

```
docker run --rm --memory-swappiness 10 alpine:3.22 true
WARNING: Your kernel does not support memory swappiness capabilities or the cgroup is not mounted. Memory swappiness discarded.
docker run --rm --oom-kill-disable alpine:3.22 true
WARNING: Your kernel does not support OomKillDisable. OomKillDisable discarded.
docker run --rm --kernel-memory 10m alpine:3.22 true
Flag --kernel-memory has been deprecated, and no longer supported by the kernel
```

> 💡 Avec les **cgroups v1**, `--memory-swappiness` et `--oom-kill-disable` fonctionnaient. `--oom-kill-disable` sans limite de mémoire était dangereux : le noyau tuait alors des processus de l'**hôte**.

Garde-fou : `--memory` en dessous de **6 Mo** est refusé (`Minimum memory limit allowed is 6MB`).

#### CPU

| Option | Fichier cgroup v2 | Effet |
|---|---|---|
| `--cpus 1.5` | `cpu.max` = `150000 100000` | **Quota** : au plus 150 ms de CPU par période de 100 ms, soit 1,5 cœur |
| `--cpu-shares 512` | `cpu.weight` | **Poids** relatif (1024 par défaut), effectif seulement en cas de **concurrence** |
| `--cpuset-cpus 0,1` / `0-3` | `cpuset.cpus` | **Cœurs** autorisés |
| `--cpu-period` / `--cpu-quota` | `cpu.max` | Forme détaillée de `--cpus` |

```bash
# Deux conteneurs qui veulent 100 % du MÊME cœur, avec des poids différents
docker run -d --name prio-haute --cpuset-cpus 0 --cpu-shares 1024 alpine:3.22 sh -c 'while :; do :; done'
docker run -d --name prio-basse --cpuset-cpus 0 --cpu-shares 512  alpine:3.22 sh -c 'while :; do :; done'
# Un conteneur plafonné, seul sur l'autre cœur
docker run -d --name plafond --cpuset-cpus 1 --cpus 0.5 alpine:3.22 sh -c 'while :; do :; done'
sleep 8; docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}' prio-haute prio-basse plafond
```

```
NAME         CPU %
prio-haute   62.19%
prio-basse   37.11%
plafond      49.54%
```

Puis, après l'arrêt de `prio-basse`, `prio-haute` monte à **98,86 %** : le poids ne bride **pas** un conteneur seul ; seul le quota (`--cpus`) le fait.

> 💡 **Conversion des poids.** Les cgroups v2 n'ont plus de *shares* (2 à 262144) mais un **poids** (`cpu.weight`, 1 à 10000, 100 par défaut). runc convertit : sur Docker 29 (runc 1.5), 1024 → **100** et 512 → **59**, d'où un partage **63 % / 37 %** et non 2/3 – 1/3. Les versions plus anciennes de runc utilisaient une conversion linéaire (512 → 20, 1024 → 39), qui respectait le rapport 2:1. Raisonnez en **ordre de priorité**, pas en pourcentages exacts.

Garde-fou : `--cpus` ne peut dépasser le nombre de cœurs (`range of CPUs is from 0.01 to 2.00, as there are only 2 CPUs available`).

> ⚠️ `--cpuset-cpus` **réserve** des cœurs au conteneur, mais **n'interdit pas** aux autres processus de les utiliser. Pour une vraie isolation (temps réel, calcul intensif), il faut aussi exclure ces cœurs de l'ordonnancement général de l'hôte (`isolcpus`, systemd `AllowedCPUs`).

#### Processus, fichiers, entrées-sorties

| Option | Fichier / mécanisme | Effet |
|---|---|---|
| `--pids-limit 100` | `pids.max` | Nombre maximal de processus et threads : protège des **fork bombs** |
| `--ulimit nofile=1024:2048` | `setrlimit` | Limites **par processus** (fichiers ouverts, taille des core dumps…) : `souple:dure` |
| `--device-write-bps /dev/sda:5mb` | `io.max` | Débit d'écriture maximal sur un disque |
| `--device-read-bps`, `--device-read-iops`, `--device-write-iops` | `io.max` | Débit de lecture, opérations par seconde |
| `--blkio-weight 300` | `io.weight` | Poids relatif des entrées-sorties (10 à 1000) |

```bash
docker run --rm --pids-limit 20 alpine:3.22 sh -c 'for i in $(seq 30); do sleep 30 & done; wait'
# sh: can't fork: Resource temporarily unavailable

docker run --rm --device-write-bps /dev/sda:5mb alpine:3.22 sh -c 'cat /sys/fs/cgroup/io.max; dd if=/dev/zero of=/f bs=1M count=20 oflag=direct 2>&1 | tail -1'
# 8:0 rbps=max wbps=5242880 riops=max wiops=max
# 20971520 bytes (20.0MB) copied, 3.959752 seconds, 5.1MB/s
```

Sans limite, la même écriture prend 0,007 seconde (2,5 Go/s).

> ⚠️ Les limites d'entrées-sorties s'appliquent aux écritures **directes** (`oflag=direct`, bases de données). Les écritures **bufferisées** passent par le cache de pages du noyau : leur limitation dépend du noyau et du système de fichiers. Quant à `--blkio-weight`, Docker écrit bien `io.weight`, mais le poids n'a d'effet qu'avec un ordonnanceur d'entrées-sorties qui le prend en compte (BFQ) ; avec `mq-deadline` (cas des VM du laboratoire), il est sans effet.

> 💡 **Une limite de processus existe déjà sans `--pids-limit`.** Sur une distribution systemd, chaque conteneur est une unité `docker-<id>.scope`, à laquelle systemd applique `DefaultTasksMax` (15 % du maximum du noyau) : **2300** sur les VM du laboratoire (`systemctl show -p DefaultTasksMax`). `docker inspect` affiche pourtant `PidsLimit=<nil>`. Un serveur qui lance des milliers de threads par conteneur (JVM) peut s'y heurter.

#### Modifier les limites à chaud : `docker update`

```bash
docker update --memory 256m --memory-swap 512m --cpus 1 lim
docker exec lim cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/cpu.max
# 268435456
# 100000 100000
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.PIDs}}' lim
# NAME      CPU %     MEM USAGE / LIMIT   PIDS
# lim       0.00%     340KiB / 64MiB      1
```

`docker update` modifie les cgroups **sans redémarrer** le conteneur. Il ne change pas les options qui ne sont pas des cgroups (`--ulimit`, réseau, volumes…) : il faut recréer le conteneur.

#### Dans Compose et dans Swarm

```yaml
services:
  api:
    image: nginx:1.27-alpine
    deploy:
      resources:
        limits:            # --cpus, --memory, --pids-limit
          cpus: "0.50"
          memory: 128M
          pids: 100
        reservations:      # --memory-reservation (Compose) ; critère de placement (Swarm)
          memory: 64M
```

| Syntaxe | `docker compose up` | `docker stack deploy` (Swarm) |
|---|---|---|
| `deploy.resources.limits` | Appliquée | Appliquée |
| `deploy.resources.reservations.memory` | `--memory-reservation` | **Critère de placement** : le nœud doit disposer de cette mémoire non réservée (partie 2, chapitre 6). Le conteneur n'a **pas** de `memory.low` (`MemoryReservation=0`) |
| `mem_limit`, `mem_reservation`, `cpus`, `pids_limit` (clés de service) | Appliquées | **Fichier refusé** : `additional property 'cpus' is not allowed`, ou `mem_limit: Set resource limits using deploy.resources` |

> 📌 **À retenir** : utilisez `deploy.resources` : la même syntaxe sert à Compose et à Swarm. Vérifiez toujours avec `docker inspect -f '{{.HostConfig.Memory}} {{.HostConfig.NanoCpus}}' <conteneur>`.

#### Dimensionner : une méthode

1. **Mesurer** la consommation réelle en charge (`docker stats`, puis les outils du chapitre 9 de la partie 2).
2. Fixer la **limite mémoire** au pic observé plus une marge (20 à 50 %), et `--memory-swap` égal à `--memory` pour les services sensibles à la latence.
3. Fixer une **réservation** pour les services critiques.
4. Limiter le **CPU** par quota pour les tâches de fond (traitements, sauvegardes), par **poids** pour hiérarchiser les services.
5. Surveiller les **OOM kills** (`docker events --filter event=oom`, `dmesg`, partie 1, chapitre 9) et le *throttling* CPU (`cpu.stat` : `nr_throttled`).

### 1.2.2. Politiques de redémarrage

#### Rappel

| Politique | Redémarre après un arrêt du processus | Redémarre au démarrage du daemon |
|---|---|---|
| `no` | Jamais | Non |
| `on-failure[:N]` | Si le code de sortie ≠ 0 (au plus N fois) | Non (voir ci-dessous) |
| `always` | Toujours | **Oui**, même s'il avait été arrêté à la main |
| `unless-stopped` | Toujours | Oui, **sauf** s'il avait été arrêté à la main |

#### Vérification : le redémarrage du daemon

Six conteneurs nginx : quatre en marche, deux arrêtés à la main ; puis `sudo systemctl restart docker`.

```
== avant
r-always-stop   Exited (0) 10 seconds ago      ← arrêté avec docker stop
r-always        Up 10 seconds
r-no            Up 11 seconds
r-onfail        Up 10 seconds
r-unless-stop   Exited (137) …                 ← arrêté avec docker stop
r-unless        Up 10 seconds
== après systemctl restart docker
r-always-stop   Up 3 seconds                   ← relancé malgré l'arrêt manuel
r-always        Up 3 seconds
r-no            Exited (0) 4 seconds ago
r-onfail        Exited (0) 4 seconds ago       ← arrêté proprement par le daemon : code 0, pas un échec
r-unless-stop   Exited (137) 4 seconds ago     ← respecte l'arrêt manuel
r-unless        Up 3 seconds
```

> 📌 **À retenir** : à l'arrêt, le daemon stoppe les conteneurs **proprement** ; ils sortent avec le code 0 et `on-failure` ne les relance pas. Pour un service permanent, `unless-stopped` (ou `always`) est la seule politique qui survit à un redémarrage du daemon ou de la machine.

#### Le délai entre les tentatives

Docker espace les redémarrages d'un conteneur qui échoue : le délai **double** à chaque tentative. Mesure sur un conteneur `--restart always` qui sort aussitôt (intervalles entre deux démarrages, `docker events`) :

```
0.2 s
0.3 s
0.5 s
0.9 s
1.7 s
3.3 s
6.5 s
12.9 s
```

Le délai repart de 100 ms quand le conteneur a tenu **au moins 10 secondes**. Il est plafonné (1 minute dans le code de Docker). Pendant l'attente, l'état est `restarting`.

#### `live-restore` : redémarrer le daemon sans arrêter les conteneurs

```json
{
  "live-restore": true
}
```

```bash
sudo systemctl reload docker                          # Option prise en compte à chaud
docker info -f 'LiveRestoreEnabled={{.LiveRestoreEnabled}}'
docker run -d --name survivant nginx:1.27-alpine
sudo systemctl stop docker docker.socket              # Daemon complètement arrêté…
curl -s -o /dev/null -w 'HTTP %{http_code}\n' <adresse du conteneur>
sudo systemctl start docker
```

```
LiveRestoreEnabled=true
HTTP 200                                              ← nginx répond toujours
PID inchangé : 615778 = 615778                        ← même processus, jamais redémarré
```

Les conteneurs continuent de tourner (les *shims* de containerd les maintiennent, partie 1, chapitre 2) ; au redémarrage, le daemon les « reprend ».

| | Sans `live-restore` | Avec `live-restore` |
|---|---|---|
| Redémarrage du daemon (mise à jour mineure, configuration) | Conteneurs arrêtés puis relancés selon leur politique | Conteneurs **intacts** |
| Redémarrage de la machine | Selon la politique | Selon la politique |
| Mode Swarm | — | **Incompatible** |
| Mise à jour **majeure** de Docker | — | Non garanti : prévoir l'arrêt des conteneurs |

> ⚠️ Pendant que le daemon est arrêté, les conteneurs tournent **sans supervision** : pas de redémarrage automatique, pas de nouveaux ports publiés, et leurs logs s'accumulent dans un tampon (au-delà, l'écriture peut bloquer l'application). Gardez l'arrêt du daemon court.

#### Compose et Swarm

```yaml
services:
  job:
    image: alpine:3.22
    command: ["sh", "-c", "echo travail; exit 1"]
    deploy:
      restart_policy:
        condition: on-failure     # none | on-failure | any
        delay: 2s                 # Attente avant chaque nouvelle tentative
        max_attempts: 3           # Nombre de tentatives
        window: 10s               # Durée pendant laquelle une tâche doit tenir pour être jugée « réussie »
```

| Clé | `docker compose up` | `docker stack deploy` |
|---|---|---|
| `restart: unless-stopped` | Politique Docker | **Ignorée** (`Ignoring unsupported options: restart`) |
| `deploy.restart_policy` | Traduite en politique Docker (`on-failure:3`) ; `delay` et `window` ignorés | Politique **de Swarm** : nouvelles **tâches** |

```bash
# Compose
docker inspect -f 'RestartPolicy={{.HostConfig.RestartPolicy.Name}}:{{.HostConfig.RestartPolicy.MaximumRetryCount}} RestartCount={{.RestartCount}}' rp-job-1
# RestartPolicy=on-failure:3 RestartCount=3

# Swarm : 1 essai + 3 nouvelles tâches, puis abandon
docker service ps rp_job --format '{{.Name}} {{.DesiredState}} {{.CurrentState}} {{.Error}}'
# rp_job.1 Shutdown Failed 12 seconds ago "task: non-zero exit (1)"     (× 4)
docker service ls --format '{{.Name}} {{.Replicas}}'
# rp_job 0/1
```

> 💡 Dans Swarm, un conteneur n'est jamais « redémarré » : Swarm crée une **nouvelle tâche**, éventuellement sur un autre nœud. Les conteneurs de Swarm ont la politique Docker `no`.

#### systemd ou Docker ?

On voit parfois des unités systemd qui lancent `docker run` (`Restart=always`). C'est **déconseillé** : deux superviseurs (systemd et le daemon) gèrent le même conteneur et peuvent se contredire. Utilisez les politiques de Docker, ou un orchestrateur. Exception : les conteneurs **Podman**, dont c'est le mode de fonctionnement normal (Quadlet).

### 1.2.3. Drivers de logs

#### Principe

Docker capture `stdout` et `stderr` du processus principal et les confie à un **driver de logs** (*logging driver*).

```bash
docker info -f '{{.LoggingDriver}} | {{json .Plugins.Log}}'
# json-file | ["awslogs","fluentd","gcplogs","gelf","journald","json-file","local","splunk","syslog"]
```

| Driver | Destination | `docker logs` | Usage |
|---|---|---|---|
| `json-file` | Fichier JSON par conteneur (**défaut**) | Oui | Simple, lisible ; **sans rotation par défaut** |
| `local` | Fichier binaire compressé par conteneur | Oui | Recommandé pour un hôte isolé : rotation **par défaut** (5 × 20 Mo), plus compact |
| `journald` | Journal systemd | Oui | Intégration avec `journalctl`, centralisation par les outils du système |
| `syslog` | Serveur syslog (local ou distant) | Oui ¹ | Infrastructure syslog existante |
| `fluentd` | Fluentd / Fluent Bit | Oui ¹ | Centralisation (vers Elasticsearch, Loki…) |
| `gelf` | Graylog, Logstash | Oui ¹ | Centralisation Graylog |
| `awslogs`, `gcplogs`, `splunk` | Services cloud, Splunk | Oui ¹ | Plateformes correspondantes |
| `none` | Nulle part | **Non** | Conteneurs très bavards dont les logs sont inutiles |

¹ Grâce à la **double journalisation** (voir plus bas).

#### Choisir le driver

```bash
# Pour un conteneur
docker run --log-driver local --log-opt max-size=1m …

# Pour tous les nouveaux conteneurs : /etc/docker/daemon.json
{
  "log-driver": "local",
  "log-opts": { "max-size": "20m", "max-file": "5" }
}
```

```bash
docker inspect -f '{{json .HostConfig.LogConfig}}' <conteneur>
# {"Type":"json-file","Config":{"max-buffer-size":"4m","max-file":"3","max-size":"10m","mode":"non-blocking"}}
```

> ⚠️ Changer le driver dans `daemon.json` ne touche **pas** les conteneurs existants : ils gardent leur configuration jusqu'à leur **recréation**. Les options de `daemon.json` s'ajoutent à celles du conteneur (ci-dessus, `max-size` et `max-file` viennent du daemon).

#### `local`

```bash
docker run -d --name log-local --log-driver local --log-opt max-size=1m alpine:3.22 sh -c 'for i in $(seq 3); do echo "ligne $i"; done; sleep 600'
docker logs log-local
sudo ls -l /var/lib/docker/containers/<id>/local-logs/
```

```
ligne 1
ligne 2
ligne 3
-rw-r----- 1 root root 105 Oct 19 14:22 container.log
```

Le fichier est **binaire** (format *protobuf*) : on ne le lit qu'avec `docker logs`. Les fichiers tournés sont compressés.

#### `journald`

```bash
docker run -d --name log-journal --log-driver journald --log-opt tag='{{.Name}}/{{.ImageName}}' \
  alpine:3.22 sh -c 'echo "bonjour journald"; echo "erreur !" >&2; sleep 600'
sudo journalctl CONTAINER_NAME=log-journal --no-pager
sudo journalctl CONTAINER_NAME=log-journal -o verbose -n 1
```

```
Oct 19 14:22:56 manager1 log-journal/alpine:3.22[616108]: bonjour journald
Oct 19 14:22:56 manager1 log-journal/alpine:3.22[616108]: erreur !
    PRIORITY=3                          ← 3 (err) pour stderr, 6 (info) pour stdout
    CONTAINER_NAME=log-journal
    CONTAINER_TAG=log-journal/alpine:3.22
    CONTAINER_ID=f43faa8054b8
    SYSLOG_IDENTIFIER=log-journal/alpine:3.22
    CONTAINER_ID_FULL=f43faa8054b8f9b16de19ee02784c63e729bf22e196b50307b4377803e404a10
    MESSAGE=erreur !
```

Les champs `CONTAINER_*` permettent de filtrer (`journalctl CONTAINER_NAME=…`, `-f`, `--since`). La rotation est celle du journal (`/etc/systemd/journald.conf`). Les messages **restent** dans le journal après `docker rm` : un nouveau conteneur du même nom « hérite » des anciens messages dans `journalctl CONTAINER_NAME=…` ; `CONTAINER_ID` est univoque.

#### `syslog`

```bash
docker run -d --name log-syslog --log-driver syslog \
  --log-opt syslog-address=udp://127.0.0.1:5514 \
  --log-opt syslog-format=rfc5424 --log-opt tag=web \
  alpine:3.22 sh -c 'echo "message vers syslog"; sleep 600'
```

Message reçu par le serveur (ici un simple `nc -ul 127.0.0.1 5514`) :

```
<30>1 2026-10-19T14:23:12Z manager1 web 616108 web - message vers syslog
```

`<30>` = *facility* `daemon` (3) × 8 + sévérité `info` (6). Options utiles : `syslog-address` (`udp://`, `tcp://`, `tcp+tls://`, `unix://`), `syslog-facility`, `syslog-format` (`rfc3164`, `rfc5424`, `rfc5424micro`).

#### Les drivers réseau et la disponibilité

Un driver distant (`fluentd`, `gelf`…) doit **joindre** sa destination :

```bash
docker run -d --name log-fluent --log-driver fluentd --log-opt fluentd-address=127.0.0.1:24224 alpine:3.22 sleep 600
```

```
docker: Error response from daemon: failed to create task for container: failed to initialize logging driver: dial tcp 127.0.0.1:24224: connect: connection refused
```

Le conteneur reste **`Created`** : si le collecteur de logs tombe, **plus aucun conteneur ne démarre**. Parades :

| Option | Effet |
|---|---|
| `fluentd-async=true` | Connexion en arrière-plan : le conteneur démarre, les messages sont mis en tampon puis réémis |
| `mode=non-blocking` + `max-buffer-size=4m` | Tous drivers : l'application n'est jamais bloquée par un driver lent ; au-delà du tampon, les messages sont **perdus** |

> ⚠️ Par défaut (`mode=blocking`), si le driver n'arrive plus à écrire (disque plein, collecteur saturé), l'application **se bloque** sur ses écritures dans `stdout`. `non-blocking` privilégie la disponibilité de l'application ; `blocking`, la complétude des logs. C'est un choix à faire service par service.

#### La double journalisation (*dual logging*)

Depuis Docker 20.10, avec un driver qui ne sait pas relire ses logs (`syslog`, `fluentd`, `gelf`…), Docker en garde **une copie locale** pour que `docker logs` fonctionne :

```bash
docker logs log-fluent2           # driver fluentd en mode asynchrone, collecteur absent
# perdu?                          ← lu dans le cache local
sudo ls /var/lib/docker/containers/<id>/
# … container-cached.log …        ← cache au format "local"
```

| Option | Effet |
|---|---|
| `cache-disabled=true` | Pas de cache : `docker logs` répond `configured logging driver does not support reading` |
| `cache-max-size`, `cache-max-file`, `cache-compress` | Rotation du cache (20 Mo × 5 par défaut) |

Le driver `none` n'a pas de cache : `docker logs` échoue toujours.

#### Enrichir les logs : `tag`, `labels`, `env`

```bash
docker run -d --name log-attrs --label equipe=paiement -e ENV=prod \
  --log-opt labels=equipe --log-opt env=ENV alpine:3.22 sh -c 'echo "avec attributs"; sleep 600'
docker logs --details log-attrs
sudo cat $(docker inspect -f '{{.LogPath}}' log-attrs)
```

```
ENV=prod,equipe=paiement avec attributs
{"log":"avec attributs\n","stream":"stdout","attrs":{"ENV":"prod","equipe":"paiement"},"time":"2026-10-19T14:23:16.460017184Z"}
```

L'option `tag` accepte un modèle : `{{.Name}}`, `{{.ID}}` (12 caractères), `{{.FullID}}`, `{{.ImageName}}`, `{{.DaemonName}}`… Ces attributs permettent au système de centralisation de **classer** les logs (chapitre 9 de la partie 2).

#### Quel driver choisir ?

| Situation | Recommandation |
|---|---|
| Hôte isolé, pas de centralisation | `local` (ou `json-file` **avec** `max-size` / `max-file`) |
| Serveurs déjà intégrés à journald / rsyslog | `journald` |
| Centralisation (Loki, ELK, Graylog) | Un **agent de collecte** (Promtail, Fluent Bit, Vector) qui lit les fichiers `json-file` ou le journal, plutôt qu'un driver réseau : un collecteur en panne ne bloque pas les conteneurs |
| Conteneur extrêmement bavard, logs inutiles | `none` |

### 1.2.4. Contextes Docker et administration à distance

#### Rappel : trois façons de viser un daemon

| Méthode | Portée | Exemple |
|---|---|---|
| `-H` / `--host` | Une commande | `docker -H ssh://vagrant@worker1 ps` |
| `DOCKER_HOST` | La session du shell | `export DOCKER_HOST=ssh://vagrant@worker1` |
| **Contexte** | Configuration **nommée** et persistante | `docker context use worker1` |

#### Administration par SSH

C'est la méthode **la plus simple et la plus sûre** : aucun port Docker à ouvrir, l'authentification et le chiffrement sont ceux de SSH.

Prérequis :

1. Une **clé SSH** sans saisie de mot de passe (agent SSH ou clé dédiée) : `ssh-keygen`, `ssh-copy-id utilisateur@hôte`.
2. Sur l'hôte distant, l'utilisateur doit pouvoir utiliser Docker (groupe `docker`) et le client `docker` doit être installé (Docker lance `docker system dial-stdio` sur l'hôte distant).
3. Une première connexion `ssh` pour accepter l'empreinte de l'hôte.

```bash
docker -H ssh://vagrant@worker1 info -f '{{.Name}} {{.ServerVersion}}'
# worker1 29.9.1
```

> 💡 Chaque commande ouvre une connexion SSH : environ **0,2 s** de plus qu'en local. Pour enchaîner les commandes, activez le multiplexage dans `~/.ssh/config` (`ControlMaster auto`, `ControlPath ~/.ssh/cm-%r@%h:%p`, `ControlPersist 10m`).

#### Administration par TCP + TLS

Pour qu'un outil se connecte **sans SSH** (Portainer en mode API, CI/CD, supervision), on expose l'API en TCP, **toujours** avec TLS **mutuel** : le client vérifie le certificat du serveur, et le serveur exige un certificat client signé par **sa** CA.

```
┌─────────────── poste d'administration ───────────────┐           ┌──────────── worker2 ─────────────┐
│ ca.pem    : vérifier le serveur                      │  TLS 1.3  │ ca.pem     : vérifier les clients│
│ cert.pem  : mon identité  (CN=admin-formation)       │ ────────► │ server-cert.pem (CN=worker2,     │
│ key.pem   : ma clé privée                            │   :2376   │   SAN=worker2,192.168.56.113)    │
└──────────────────────────────────────────────────────┘           │ server-key.pem                   │
                                                                   └──────────────────────────────────┘
```

**1. Créer les certificats** (sur un poste sûr ; ici, sur `worker2`) :

```bash
mkdir -p ~/tls && cd ~/tls
# Autorité de certification
openssl genrsa -out ca-key.pem 4096
openssl req -new -x509 -days 365 -key ca-key.pem -sha256 -subj "/CN=Formation Docker CA" -out ca.pem
# Certificat du serveur : TOUS les noms et adresses par lesquels on le joindra
openssl genrsa -out server-key.pem 4096
openssl req -new -key server-key.pem -subj "/CN=worker2" -out server.csr
printf 'subjectAltName = DNS:worker2,IP:192.168.56.113,IP:127.0.0.1\nextendedKeyUsage = serverAuth\n' > server-ext.cnf
openssl x509 -req -days 365 -sha256 -in server.csr -CA ca.pem -CAkey ca-key.pem \
  -CAcreateserial -out server-cert.pem -extfile server-ext.cnf
# Certificat du client
openssl genrsa -out key.pem 4096
openssl req -new -key key.pem -subj "/CN=admin-formation" -out client.csr
echo 'extendedKeyUsage = clientAuth' > client-ext.cnf
openssl x509 -req -days 365 -sha256 -in client.csr -CA ca.pem -CAkey ca-key.pem \
  -CAcreateserial -out cert.pem -extfile client-ext.cnf
# Protéger les clés privées
rm -f *.csr *.cnf
chmod 0400 ca-key.pem server-key.pem key.pem
chmod 0444 ca.pem server-cert.pem cert.pem
```

> ⚠️ `ca-key.pem` permet de **fabriquer** des certificats clients valides, donc d'obtenir un accès root à tous les daemons qui font confiance à cette CA. Conservez-la **hors** des serveurs (coffre, poste hors ligne). En entreprise, utilisez la PKI existante.

**2. Configurer le daemon.** Les options TLS vont dans `daemon.json` :

```json
{
  "tls": true,
  "tlsverify": true,
  "tlscacert": "/etc/docker/tls/ca.pem",
  "tlscert": "/etc/docker/tls/server-cert.pem",
  "tlskey": "/etc/docker/tls/server-key.pem"
}
```

L'**adresse d'écoute** ne peut **pas** y figurer sur Debian/Ubuntu : l'unité systemd passe déjà `-H fd://` en option, et le daemon refuse la même directive à deux endroits :

```
unable to configure the Docker daemon with file /etc/docker/daemon.json: the following directives are specified both as a flag and in the configuration file: hosts: (from flag: [fd://], from file: [unix:///var/run/docker.sock tcp://0.0.0.0:2376])
```

On ajoute donc l'écoute TCP par une **surcharge systemd** (partie 1, chapitre 3), en conservant `-H fd://` :

```bash
sudo mkdir -p /etc/docker/tls && sudo cp ca.pem server-cert.pem server-key.pem /etc/docker/tls/
sudo mkdir -p /etc/systemd/system/docker.service.d
sudo tee /etc/systemd/system/docker.service.d/override.conf <<'EOF'
[Service]
ExecStart=
ExecStart=/usr/bin/dockerd -H fd:// -H tcp://0.0.0.0:2376 --containerd=/run/containerd/containerd.sock
EOF
sudo systemctl daemon-reload && sudo systemctl restart docker
sudo ss -lntp 'sport = :2376'
```

> ⚠️ **Piège : garder `-H fd://`.** Si l'on remplace `-H fd://` par `"hosts": ["unix:///var/run/docker.sock", "tcp://…"]` dans `daemon.json`, cela fonctionne… jusqu'au **retour arrière** : le dockerd qui gérait lui-même le socket le **supprime** en s'arrêtant, et le dockerd suivant, lancé avec `-H fd://`, attend un socket que `docker.socket` ne recrée pas. Résultat : `dial unix /var/run/docker.sock: connect: no such file or directory`, alors que `systemctl is-active docker` répond `active`. Correction : `sudo systemctl restart docker.socket docker`.

> 💡 Après trois redémarrages en une minute, systemd refuse de relancer Docker (`start of the service was attempted too often`) : `sudo systemctl reset-failed docker`, puis `start` (partie 1, chapitre 3).

**3. Vérifier côté client** (sur `manager1`, après avoir copié `ca.pem`, `cert.pem`, `key.pem` dans `~/.docker/certs/worker2/`) :

```bash
curl -sS https://worker2:2376/version                                 # CA inconnue
curl -sS --cacert ca.pem https://worker2:2376/version                 # Pas de certificat client
curl -s --cacert ca.pem --cert cert.pem --key key.pem https://worker2:2376/version | jq -c '{Version,ApiVersion}'
docker -H tcp://worker2:2376 info                                     # Client sans TLS
```

```
curl: (60) SSL certificate problem: unable to get local issuer certificate
curl: (56) OpenSSL SSL_read: OpenSSL/3.5.1: error:0A00045C:SSL routines::tlsv13 alert certificate required, errno 0
{"Version":"29.9.1","ApiVersion":"1.56"}
Error response from daemon: Client sent an HTTP request to an HTTPS server.
```

```bash
# Options en ligne de commande
docker --tlsverify --tlscacert ~/.docker/certs/worker2/ca.pem \
  --tlscert ~/.docker/certs/worker2/cert.pem --tlskey ~/.docker/certs/worker2/key.pem \
  -H tcp://worker2:2376 info -f '{{.Name}}'
# Ou variables d'environnement (DOCKER_CERT_PATH contient ca.pem, cert.pem, key.pem)
DOCKER_HOST=tcp://192.168.56.113:2376 DOCKER_TLS_VERIFY=1 DOCKER_CERT_PATH=~/.docker/certs/worker2 docker info -f '{{.Name}}'
# worker2
```

> ⚠️ **Ne jamais exposer le port 2375** (TCP sans TLS) : n'importe qui sur le réseau obtient un accès root. Même avec TLS, limitez le port 2376 aux adresses d'administration (pare-feu). Le **CN** du certificat client n'est pas utilisé pour des droits : tout certificat signé par la CA donne **tous** les droits. Pour des droits fins, il faut un plugin d'autorisation (*authorization plugin*) ou un intermédiaire comme Portainer.

#### Les contextes

Un **contexte** enregistre sous un nom l'adresse d'un daemon et ses paramètres de connexion :

```bash
docker context create worker1 --description "worker1 via SSH" --docker "host=ssh://vagrant@worker1"
docker context create worker2-tls --description "worker2 via TCP+TLS" \
  --docker "host=tcp://worker2:2376,ca=$HOME/.docker/certs/worker2/ca.pem,cert=$HOME/.docker/certs/worker2/cert.pem,key=$HOME/.docker/certs/worker2/key.pem"
docker context ls
```

```
NAME          DESCRIPTION                               DOCKER ENDPOINT               ERROR
default *     Current DOCKER_HOST based configuration   unix:///var/run/docker.sock
worker1       worker1 via SSH                           ssh://vagrant@worker1
worker2-tls   worker2 via TCP+TLS                       tcp://worker2:2376
```

| Commande | Rôle |
|---|---|
| `docker context use worker1` | Contexte **par défaut** (écrit dans `~/.docker/config.json` : `"currentContext"`) |
| `docker --context worker1 ps` | Contexte pour **une** commande |
| `docker context inspect worker1` | Détail |
| `docker context export worker2-tls f.dockercontext` / `import` | Transférer un contexte (avec ses certificats) |
| `docker context rm worker1` | Supprimer |

Où sont-ils stockés ?

| Emplacement | Contenu |
|---|---|
| `~/.docker/contexts/meta/<empreinte>/meta.json` | Nom, description, adresse |
| `~/.docker/contexts/tls/<empreinte>/docker/` | **Copie** de `ca.pem`, `cert.pem`, `key.pem` |

> ⚠️ Le contexte **copie** la clé privée du client, et l'archive d'`export` la contient aussi (`tar tf` : `meta.json`, `tls/docker/ca.pem`, `cert.pem`, `key.pem`). Protégez ces fichiers comme la clé elle-même.

#### L'ordre de priorité

Plusieurs mécanismes peuvent désigner le daemon ; le plus **prioritaire** l'emporte :

| Priorité | Mécanisme |
|---|---|
| 1 | `--host` (`-H`) ou `--context` (**incompatibles** : `conflicting options: cannot specify both --host and --context`) |
| 2 | `DOCKER_HOST` |
| 3 | `DOCKER_CONTEXT` |
| 4 | `currentContext` de `~/.docker/config.json` (`docker context use`) |
| 5 | Socket local par défaut |

Vérifié sur `manager1`, avec `docker context use worker1` actif :

```bash
docker info -f '{{.Name}}'                                                  # worker1   (contexte courant)
DOCKER_CONTEXT=worker2 docker info -f '{{.Name}}'                           # worker2
DOCKER_HOST=unix:///var/run/docker.sock docker info -f '{{.Name}}'          # manager1
DOCKER_HOST=ssh://vagrant@worker1 docker --context worker2 info -f '{{.Name}}'   # worker2
DOCKER_HOST=ssh://vagrant@worker1 DOCKER_CONTEXT=worker2 docker info -f '{{.Name}}'  # worker1
```

> ⚠️ **Le contexte courant est un piège.** Après `docker context use prod`, **toutes** les commandes suivantes, dans **tous** les terminaux, visent la production, jusqu'à `docker context use default`. Préférez `--context` (ou `DOCKER_CONTEXT`, limité au shell) et affichez le contexte dans l'invite du shell.

#### Compose à distance

`docker --context worker1 compose up -d` déploie le projet sur le daemon distant. Deux comportements à connaître :

| Élément du fichier | Résolu où ? | Conséquence |
|---|---|---|
| `build: .` | Contexte de construction **envoyé depuis le poste local** | Fonctionne : l'image est construite sur le daemon distant |
| `volumes: ["./site:/…"]` (bind mount) | Chemin **sur l'hôte distant** | Si le répertoire n'y existe pas, Docker le **crée vide** (propriétaire root) : le site renvoie `403 Forbidden` |

```bash
docker --context worker1 compose up -d --build
curl -s -o /dev/null -w '%{http_code}\n' worker1:8091     # 403 : répertoire vide sur worker1
ssh vagrant@worker1 'ls -la ~/demos/…/site'                # Créé par Docker, vide, root
```

> 📌 **À retenir** : pour déployer à distance, **intégrez les fichiers à l'image** (`COPY`) ou utilisez des **volumes nommés** ; réservez les bind mounts aux fichiers présents sur l'hôte cible.

#### Bonnes pratiques de l'administration à distance

| Pratique | Raison |
|---|---|
| **SSH** par défaut ; TCP+TLS seulement pour les outils qui l'exigent | Pas de port Docker exposé ; comptes et clés déjà gérés |
| Clés SSH dédiées, protégées par une phrase de passe et un agent | Une clé volée donne un accès root |
| Une CA **par environnement** (test, production) | Un certificat de test ne doit pas ouvrir la production |
| Certificats à durée limitée, renouvelés | Révocation difficile avec Docker (pas de CRL) : la durée de vie est la protection |
| Contextes nommés explicitement (`prod-web01`) et `--context` plutôt que `context use` | Éviter de viser la mauvaise machine |
| Journaliser les accès (SSH, pare-feu) | Docker ne journalise pas *qui* a envoyé une commande |

---

## Résumé

- **Portainer** se déploie seul (socket) ou en **stack Swarm** : agent en mode **global**, serveur en **une** réplique sur un manager, réseau overlay. Le volume de données est **local** au nœud : fixez le serveur sur un manager ou utilisez un stockage partagé.
- Les accès se gèrent à deux niveaux : **environnements** (utilisateurs et équipes, éventuellement par **groupe**) et **ressources** (Administrators, Public, Restricted). Les utilisateurs standards sont bridés par défaut (pas de bind mounts, de mode privilégié, de namespaces de l'hôte…). Les rôles fins sont réservés à la Business Edition.
- Un environnement se connecte par **socket**, **agent** (9001), **API** TCP+TLS (2376) ou **Edge Agent** (connexion sortante). L'API REST de Portainer et ses **jetons** permettent d'automatiser.
- Les **limites** (`--memory`, `--cpus`, `--pids-limit`, `--device-*-bps`) sont des plafonds ; les **réservations** et **poids** (`--memory-reservation`, `--cpu-shares`) ne jouent qu'en cas de pénurie. `--memory` seul autorise autant de swap que de mémoire. Certaines options des cgroups v1 sont ignorées en v2. `docker update` modifie à chaud ; `deploy.resources` vaut pour Compose et Swarm.
- Seules `always` et `unless-stopped` relancent un conteneur après un redémarrage du **daemon** ; le délai entre tentatives **double** ; `live-restore` garde les conteneurs en vie pendant l'arrêt du daemon (hors Swarm). Dans Swarm, `deploy.restart_policy` crée de nouvelles tâches.
- Le **driver de logs** se choisit par conteneur ou dans `daemon.json` (nouveaux conteneurs seulement). `local` tourne ses fichiers par défaut ; `journald` s'intègre au système ; les drivers réseau peuvent **empêcher un conteneur de démarrer** et bloquer l'application (`mode=non-blocking`). La **double journalisation** garde `docker logs` utilisable.
- L'administration à distance passe par **SSH** (le plus simple) ou **TCP + TLS mutuel** (port 2376, jamais 2375). Les **contextes** nomment les daemons ; attention à l'ordre de priorité et au contexte courant. Avec Compose à distance, les bind mounts sont résolus **sur l'hôte distant**.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Agent Portainer** | Programme installé sur chaque hôte géré, qui relaie les requêtes du serveur Portainer vers le daemon local (port 9001) |
| **Contexte Docker** | Configuration nommée qui associe un nom à l'adresse d'un daemon et à ses paramètres de connexion |
| **Contrôle d'accès** (*access control*, *resource control*) | Propriété d'une ressource dans Portainer : administrateurs, public ou utilisateurs et équipes désignés |
| **Double journalisation** (*dual logging*) | Copie locale des logs conservée par Docker quand le driver ne permet pas de les relire |
| **Driver de logs** (*logging driver*) | Composant du daemon qui reçoit `stdout` et `stderr` d'un conteneur et les stocke ou les transmet |
| **Edge Agent** | Agent Portainer qui se connecte lui-même au serveur, pour gérer des hôtes inaccessibles depuis l'extérieur |
| **Environnement** (*environment*) | Hôte Docker, cluster Swarm ou Kubernetes géré par Portainer |
| **Groupe d'environnements** | Regroupement d'environnements dans Portainer, auquel on peut attribuer des droits |
| **`live-restore`** | Option du daemon qui laisse les conteneurs tourner pendant l'arrêt ou le redémarrage du daemon |
| **Poids CPU** (*CPU shares*, `cpu.weight`) | Priorité relative d'un conteneur dans l'accès au processeur, appliquée seulement en cas de concurrence |
| **Quota CPU** | Temps processeur maximal par période (`--cpus`, `cpu.max`) |
| **Réservation** (*reservation*) | Quantité de ressource protégée (mémoire) ou exigée pour le placement (Swarm) |
| **TLS mutuel** (*mTLS*) | Authentification TLS dans les deux sens : le client vérifie le serveur et le serveur vérifie le certificat du client |
| **Voisin bruyant** (*noisy neighbor*) | Conteneur qui consomme tant de ressources qu'il pénalise les autres |

---

## Travaux pratiques

> Prérequis : les trois VM du laboratoire (`cd lab && vagrant up`) ; les fichiers d'exemple sont dans `~/demos/avance/01/` sur chaque VM.
>
> Solutions : [Exercices/01_AdministrationDocker.md](Exercices/01_AdministrationDocker.md)

### TP 1 — Portainer sur un cluster Swarm

1. Créez un cluster Swarm de trois nœuds (`manager1` manager, `worker1` et `worker2` workers).
2. Déployez la stack `~/demos/avance/01/portainer/portainer-agent-stack.yml` sous le nom `portainer`. Combien de tâches l'agent compte-t-il ? Sur quels nœuds ?
3. Récupérez le jeton d'installation et créez l'administrateur, depuis le navigateur (`https://192.168.56.111:9443`) ou par l'API.
4. Vérifiez que l'interface répond aussi par `https://192.168.56.113:9443`. Pourquoi ?
5. Listez, par l'API ou l'interface, les nœuds et les conteneurs vus par l'environnement `primary`. Que se passerait-il pour les données de Portainer si la tâche du serveur était replanifiée sur un autre manager ?

### TP 2 — Utilisateurs, équipes et accès

Sur l'instance du TP 1 :

1. Créez deux utilisateurs standards, `alice` et `bob`, et une équipe `dev` dont `alice` est membre.
2. Connecté en `alice`, quels environnements voyez-vous ? Donnez l'accès à `primary` à l'équipe `dev`, puis à l'utilisateur `bob`.
3. En `alice`, créez un conteneur `web-alice` (`nginx:1.27-alpine`) sur `manager1`. Qui le voit ? `bob` peut-il le supprimer ?
4. Faites en sorte que `bob` voie `web-alice`.
5. En `alice`, tentez de créer un conteneur qui monte `/` de l'hôte, puis un conteneur privilégié. Où ce comportement se règle-t-il ?
6. Nettoyez : supprimez la stack, le volume, et quittez le cluster.

### TP 3 — Plusieurs environnements

1. Lancez Portainer en mode standalone sur `manager1`, et l'agent sur `worker1`.
2. Ajoutez les environnements `local` (socket) et `worker1` (agent).
3. Créez un tag `prod` et un groupe `Production` contenant `worker1`. Donnez à un utilisateur `alice` l'accès au groupe : quels environnements voit-elle ?
4. Créez un jeton d'API pour l'administrateur et listez les environnements avec ce jeton, sans mot de passe.
5. (Après le TP 7) Ajoutez `worker2` en tant qu'environnement **API** avec TLS.

### TP 4 — Limiter les ressources

Sur `manager1` :

1. Lancez un conteneur avec 128 Mo de mémoire, 64 Mo réservés, 256 Mo de mémoire + swap, un demi-cœur et 50 processus au plus. Retrouvez chaque limite dans `/sys/fs/cgroup` du conteneur.
2. Avec `python:3.13-alpine`, allouez 100 Mo dans un conteneur limité à 64 Mo, avec puis sans swap. Expliquez les deux résultats.
3. Faites tourner deux boucles infinies sur le **même cœur**, avec des poids 1024 et 512, et une troisième plafonnée à 0,5 cœur sur l'autre cœur. Relevez les pourcentages ; arrêtez le conteneur de poids 512 et observez l'autre.
4. Vérifiez l'effet de `--pids-limit 20` et de `--device-write-bps /dev/sda:5mb`.
5. Augmentez à chaud la mémoire du conteneur de la question 1 à 256 Mo. Quelles options ne peuvent pas être modifiées ainsi ?
6. Démarrez `~/demos/avance/01/ressources/compose.yaml` et vérifiez les limites appliquées.

### TP 5 — Politiques de redémarrage

1. Lancez six conteneurs nginx : `no`, `always`, `unless-stopped`, `on-failure`, puis un `always` et un `unless-stopped` que vous arrêtez avec `docker stop`. Redémarrez le daemon : quel est l'état de chacun ? Expliquez celui du conteneur `on-failure`.
2. Mesurez les intervalles entre les redémarrages d'un conteneur `--restart always` qui sort immédiatement.
3. Activez `live-restore`, arrêtez complètement le daemon et vérifiez qu'un conteneur nginx répond toujours. Revenez ensuite à la configuration initiale.
4. Déployez `~/demos/avance/01/redemarrage/compose.yaml` avec Compose, puis comme stack sur un Swarm d'un nœud. Comparez.

### TP 6 — Drivers de logs

1. Quel est le driver par défaut ? Quels drivers sont disponibles ?
2. Lancez un conteneur avec le driver `local` ; où sont ses logs ? Peut-on les lire avec `cat` ?
3. Lancez un conteneur avec le driver `journald` et un tag `{{.Name}}/{{.ImageName}}`. Retrouvez ses messages avec `journalctl`, et distinguez `stdout` de `stderr`.
4. Envoyez les logs d'un conteneur vers un serveur syslog factice (`nc -ul 127.0.0.1 5514`). Décodez la priorité du message reçu.
5. Lancez un conteneur avec le driver `fluentd` vers une adresse sans collecteur : que se passe-t-il ? Corrigez sans installer de collecteur. `docker logs` fonctionne-t-il ? Pourquoi ?
6. Ajoutez au fichier de logs `json-file` un label et une variable d'environnement du conteneur.

### TP 7 — Administration à distance

1. Depuis `manager1`, créez une clé SSH et autorisez-la sur `worker1`. Lancez un conteneur sur `worker1` sans contexte, puis créez un contexte `worker1`.
2. Avec le script `~/demos/avance/01/tls/generer-certificats.sh`, créez les certificats sur `worker2`, puis exposez son daemon sur le port 2376 en TLS mutuel.
3. Depuis `manager1`, testez l'accès avec `curl` (sans CA, sans certificat client, avec), puis avec `docker` sans TLS, avec les options `--tls*`, avec les variables d'environnement, et enfin avec un contexte `worker2-tls`.
4. Exportez puis réimportez le contexte `worker2-tls`. Que contient l'archive ?
5. Vérifiez l'ordre de priorité entre `--context`, `DOCKER_HOST`, `DOCKER_CONTEXT` et le contexte courant.
6. Déployez `~/demos/avance/01/distant/compose.yaml` sur `worker1` à travers le contexte. Les deux services affichent-ils la page attendue ? Expliquez.
7. Remettez `worker2` dans sa configuration d'origine et vérifiez que le socket local fonctionne.

---

➡️ **Chapitre suivant** : [2. Gestion avancée des images](02_GestionAvanceeDesImages.md)
