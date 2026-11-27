# Chapitre 7 — Réseau Docker

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - expliquer comment Docker construit le réseau des conteneurs (namespaces, interfaces virtuelles, ponts, NAT) ;
> - choisir le bon driver réseau : `bridge`, `host`, `none`, et connaître les autres (`overlay`, `macvlan`, `ipvlan`) ;
> - créer, inspecter, connecter et supprimer des réseaux ;
> - expliquer les différences entre le réseau `bridge` par défaut et un réseau bridge personnalisé ;
> - isoler des groupes de conteneurs et contrôler ce qui est exposé à l'extérieur ;
> - utiliser la résolution DNS intégrée et les alias réseau.

---

## Sommaire

- [7.1. Principe du réseau Docker](#71-principe-du-réseau-docker)
  - [7.1.1. Drivers réseau](#711-drivers-réseau)
  - [7.1.2. `docker network ls`, `create`, `inspect`, `rm`](#712-docker-network-ls-create-inspect-rm)
- [7.2. Bridge / host / none](#72-bridge--host--none)
  - [7.2.1. Bridge par défaut vs bridge personnalisé](#721-bridge-par-défaut-vs-bridge-personnalisé)
  - [7.2.2. Réseau host](#722-réseau-host)
  - [7.2.3. Réseau none](#723-réseau-none)
- [7.3. Communication entre conteneurs](#73-communication-entre-conteneurs)
  - [7.3.1. Connecter un conteneur à un réseau (`docker network connect`)](#731-connecter-un-conteneur-à-un-réseau-docker-network-connect)
  - [7.3.2. Isolation entre réseaux](#732-isolation-entre-réseaux)
  - [7.3.3. Publication de ports vers l'extérieur](#733-publication-de-ports-vers-lextérieur)
- [7.4. DNS entre conteneurs](#74-dns-entre-conteneurs)
  - [7.4.1. Résolution par nom de conteneur](#741-résolution-par-nom-de-conteneur)
  - [7.4.2. Alias réseau](#742-alias-réseau)
  - [7.4.3. Limites du réseau bridge par défaut](#743-limites-du-réseau-bridge-par-défaut)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 7.1. Principe du réseau Docker

### Les briques de base

Le réseau des conteneurs repose sur des mécanismes du noyau Linux, déjà évoqués dans les chapitres précédents :

| Mécanisme | Rôle |
|---|---|
| **Namespace réseau** (chapitre 1) | Chaque conteneur dispose de **sa propre pile réseau** : ses interfaces, ses adresses IP, sa table de routage, ses ports, ses règles de pare-feu. |
| **Paire veth** (*virtual ethernet*) | Un « câble virtuel » à deux extrémités : l'une est placée dans le namespace du conteneur (où elle s'appelle `eth0`), l'autre reste sur l'hôte (`vethXXXX`). |
| **Pont** (*bridge*) Linux | Un **commutateur virtuel** sur l'hôte, auquel sont branchées les extrémités `veth` des conteneurs. Le pont par défaut s'appelle `docker0`. |
| **iptables / nftables** | Règles de pare-feu créées par Docker : **NAT** pour la sortie vers Internet (*masquerading*), **redirection** des ports publiés (DNAT), **isolation** entre réseaux. |
| **Serveur DNS intégré** | Sur les réseaux personnalisés, Docker répond aux requêtes DNS des conteneurs (adresse `127.0.0.11`) pour résoudre leurs noms. |

```
                                     Hôte Docker
  ┌────────────────────────────────────────────────────────────────────────────┐
  │                                                                            │
  │   Conteneur A (namespace réseau)          Conteneur B (namespace réseau)   │
  │   ┌────────────────────────────┐          ┌────────────────────────────┐   │
  │   │ eth0 : 172.17.0.2/16       │          │ eth0 : 172.17.0.3/16       │   │
  │   │ lo   : 127.0.0.1           │          │ lo   : 127.0.0.1           │   │
  │   └─────────────┬──────────────┘          └─────────────┬──────────────┘   │
  │                 │ paire veth                            │ paire veth       │
  │           vethcfcf222                             vethc729b65              │
  │                 │                                       │                  │
  │   ┌─────────────┴───────────────────────────────────────┴──────────────┐   │
  │   │              Pont docker0 : 172.17.0.1/16 (passerelle)             │   │
  │   └──────────────────────────────────┬─────────────────────────────────┘   │
  │                                      │ routage + règles iptables/nftables  │
  │                                      │ (NAT sortant, ports publiés)        │
  │                              ┌───────┴───────┐                             │
  │                              │     eth0      │ 192.168.1.50                │
  └──────────────────────────────┴───────┬───────┴─────────────────────────────┘
                                         │
                                Réseau local / Internet
```

Le trajet d'un paquet :

| Sens | Ce qui se passe |
|---|---|
| **Conteneur → conteneur** (même réseau) | Le paquet passe par la paire veth, puis le pont le commute directement vers l'autre conteneur. |
| **Conteneur → Internet** | Le paquet est routé par l'hôte ; la règle de **NAT** (*masquerading*) remplace l'adresse source du conteneur par celle de l'hôte. |
| **Extérieur → conteneur** | Uniquement si un port est **publié** (`-p`) : une règle de **DNAT** redirige le port de l'hôte vers l'adresse et le port du conteneur. |

#### Le modèle CNM

Docker organise son réseau selon le **CNM** (*Container Network Model*), mis en œuvre par la bibliothèque **libnetwork** :

| Concept CNM | Signification | Exemple concret |
|---|---|---|
| **Sandbox** | La pile réseau isolée d'un conteneur | Le namespace réseau du conteneur |
| **Endpoint** | Le raccordement d'un conteneur à un réseau | Une paire veth, avec une adresse IP |
| **Network** | Un ensemble d'endpoints qui peuvent communiquer directement | Un pont Linux (`docker0`, `br-…`) |

Un conteneur a **un endpoint par réseau** auquel il est connecté : connecté à deux réseaux, il possède deux interfaces (`eth0`, `eth1`) et deux adresses IP.

#### Plages d'adresses

Par défaut, Docker attribue :

- au réseau `bridge` par défaut : le sous-réseau **`172.17.0.0/16`** (passerelle `172.17.0.1`) ;
- aux réseaux que vous créez : des sous-réseaux pris successivement dans les plages **`172.18.0.0/16`** à **`172.31.0.0/16`**, puis dans **`192.168.0.0/16`** (par tranches de `/20`).

> ⚠️ Ces plages privées peuvent **entrer en conflit** avec celles de votre réseau d'entreprise ou d'un VPN : les machines concernées deviennent injoignables depuis l'hôte. On choisit alors d'autres plages avec les options `bip` et `default-address-pools` du daemon (chapitre 3), ou `--subnet` à la création d'un réseau.

#### Le pare-feu : iptables ou nftables

Docker crée lui-même ses règles de pare-feu. `docker info` indique le mécanisme utilisé :

```bash
docker info --format '{{json .FirewallBackend}}'
# {"Driver":"iptables","Info":[["EnableUserlandProxy","true"],["UserlandProxyPath","/usr/bin/docker-proxy"]]}
```

Par défaut, Docker utilise **iptables** (qui s'appuie lui-même sur nftables dans les distributions récentes, via `iptables-nft`). Les versions récentes de Docker Engine proposent aussi un mode **nftables natif** (option `"firewall-backend": "nftables"` de `daemon.json`), encore récent : vérifiez son statut dans les notes de version avant de l'utiliser en production.

---

### 7.1.1. Drivers réseau

Le **driver** d'un réseau détermine comment ses conteneurs sont raccordés et communiquent.

| Driver | Portée | Description | Usage typique |
|---|---|---|---|
| **`bridge`** | Hôte | Réseau privé interne à l'hôte, derrière un pont Linux ; NAT vers l'extérieur. **Driver par défaut.** | Cas général sur un hôte unique |
| **`host`** | Hôte | **Aucune isolation réseau** : le conteneur utilise directement la pile réseau de l'hôte. | Performances maximales, outils réseau, très nombreux ports |
| **`none`** (driver `null`) | Hôte | Aucune connectivité : seulement l'interface de boucle locale `lo`. | Traitements isolés, sécurité |
| **`overlay`** | Cluster | Réseau virtuel **étendu sur plusieurs hôtes** (tunnels VXLAN). | Docker Swarm (chapitre 10, formation avancée) |
| **`macvlan`** | Hôte | Chaque conteneur reçoit sa propre **adresse MAC** et apparaît comme une machine physique sur le réseau local. | Applications qui doivent être directement sur le LAN, migration d'applications historiques |
| **`ipvlan`** | Hôte | Comme `macvlan`, mais les conteneurs partagent l'adresse MAC de l'hôte (mode L2) ou sont routés (mode L3). | Réseaux limitant le nombre d'adresses MAC par port |
| **Plugins** | Variable | Drivers tiers (Calico, Weave…) | Besoins spécifiques |

> 💡 Il existe aussi le mode **`container:<nom>`** : le conteneur **partage le namespace réseau** d'un autre conteneur (mêmes interfaces, même adresse IP, même `localhost`). Il est utilisé pour les conteneurs « *sidecar* » et pour le diagnostic (formation avancée) :
> ```bash
> docker run --rm --network container:web nicolaka/netshoot ss -tlnp   # Outils réseau dans le réseau de "web"
> ```

Ce chapitre traite en détail des drivers **`bridge`**, **`host`** et **`none`**, qui couvrent l'immense majorité des usages sur un hôte unique. `overlay`, `macvlan` et `ipvlan` sont abordés dans la formation avancée (configuration réseau avancée).

---

### 7.1.2. `docker network ls`, `create`, `inspect`, `rm`

#### Lister les réseaux

```bash
docker network ls
```

```
NETWORK ID     NAME      DRIVER    SCOPE
95b279261200   bridge    bridge    local
584bd327cb7e   host      host      local
e1b379a6146d   none      null      local
```

Ces trois réseaux sont créés par Docker à l'installation et **ne peuvent pas être supprimés**.

| Colonne | Contenu |
|---|---|
| `NETWORK ID` | Identifiant du réseau |
| `NAME` | Nom |
| `DRIVER` | Driver utilisé |
| `SCOPE` | `local` (un seul hôte) ou `swarm` (cluster) |

```bash
docker network ls --filter driver=bridge          # Réseaux d'un driver
docker network ls --filter name=app               # Par nom
docker network ls --filter type=custom            # Uniquement les réseaux créés par l'utilisateur
docker network ls --format '{{.Name}} {{.Driver}}'
```

#### Créer un réseau

```bash
docker network create monreseau                   # Bridge, sous-réseau choisi automatiquement
```

Options principales :

| Option | Rôle | Exemple |
|---|---|---|
| `-d`, `--driver` | Driver (`bridge` par défaut) | `--driver bridge` |
| `--subnet` | Sous-réseau | `--subnet 10.10.0.0/24` |
| `--gateway` | Adresse de la passerelle (le pont sur l'hôte) | `--gateway 10.10.0.1` |
| `--ip-range` | Plage dans laquelle Docker attribue les adresses des conteneurs | `--ip-range 10.10.0.128/25` |
| `--internal` | Réseau **sans accès vers l'extérieur** | `--internal` |
| `--ipv6` | Active l'IPv6 | `--ipv6 --subnet fd00:10::/64` |
| `--label` | Métadonnée | `--label projet=formation` |
| `-o`, `--opt` | Option spécifique au driver | `-o com.docker.network.bridge.name=br-app` |
| `--attachable` | (overlay) Autoriser les conteneurs autonomes | — |

```bash
docker network create \
  --driver bridge \
  --subnet 10.10.0.0/24 \
  --gateway 10.10.0.1 \
  --label projet=formation \
  reseau-app
```

Options du driver `bridge` utiles (`-o`) :

| Option | Effet |
|---|---|
| `com.docker.network.bridge.name=br-app` | Nom du pont sur l'hôte (sinon `br-<12 premiers caractères de l'ID>`) |
| `com.docker.network.bridge.enable_icc=false` | Interdit la communication **entre** conteneurs de ce réseau |
| `com.docker.network.bridge.enable_ip_masquerade=false` | Désactive le NAT sortant |
| `com.docker.network.driver.mtu=1400` | MTU des interfaces (utile derrière un VPN ou un tunnel) |

#### Inspecter un réseau

```bash
docker network inspect reseau-app
```

Extrait :

```json
[
  {
    "Name": "reseau-app",
    "Id": "462123b3d78b…",
    "Scope": "local",
    "Driver": "bridge",
    "IPAM": {
      "Driver": "default",
      "Config": [ { "Subnet": "10.10.0.0/24", "Gateway": "10.10.0.1" } ]
    },
    "Internal": false,
    "Containers": {
      "02f6c856d116…": {
        "Name": "api",
        "MacAddress": "02:42:0a:0a:00:02",
        "IPv4Address": "10.10.0.2/24",
        "IPv6Address": ""
      }
    },
    "Options": {},
    "Labels": { "projet": "formation" }
  }
]
```

| Clé | Contenu |
|---|---|
| `IPAM` | Gestion des adresses (*IP Address Management*) : sous-réseau, passerelle, plage |
| `Internal` | Réseau sans accès extérieur |
| `Containers` | Conteneurs connectés, avec leur adresse IP et MAC |
| `Options` | Options du driver |

```bash
# Sous-réseau et passerelle
docker network inspect reseau-app --format '{{range .IPAM.Config}}{{.Subnet}} via {{.Gateway}}{{end}}'

# Conteneurs connectés
docker network inspect reseau-app --format '{{range .Containers}}{{.Name}} {{.IPv4Address}}{{"\n"}}{{end}}'
```

Et, du point de vue d'un **conteneur** :

```bash
# Adresse IP sur chaque réseau
docker inspect --format '{{range $nom, $res := .NetworkSettings.Networks}}{{$nom}} : {{$res.IPAddress}}{{"\n"}}{{end}}' api
```

> 📌 **Ce qui a changé avec Docker 29** : jusqu'à Docker 28, `docker inspect` exposait aussi des champs « raccourcis » au premier niveau de `NetworkSettings` (`.NetworkSettings.IPAddress`, `.NetworkSettings.Gateway`, `.NetworkSettings.MacAddress`), remplis uniquement pour le réseau `bridge` par défaut et dépréciés depuis longtemps. Ils ont **disparu** dans Docker 29 : `docker inspect --format '{{.NetworkSettings.IPAddress}}'` produit l'erreur `map has no entry for key "IPAddress"`. Utilisez toujours `.NetworkSettings.Networks`, qui fonctionne avec toutes les versions.

#### Supprimer un réseau

```bash
docker network rm reseau-app              # Supprime un réseau
docker network prune                      # Supprime tous les réseaux personnalisés inutilisés
docker network prune --filter until=24h   # … créés il y a plus de 24 heures
```

Un réseau auquel des conteneurs sont **connectés** (même arrêtés) ne peut pas être supprimé :

```
Error response from daemon: error while removing network: network reseau-app has active endpoints (name:"api" id:"02f6c856d116")
```

Il faut d'abord déconnecter (`docker network disconnect`) ou supprimer ces conteneurs.

#### Récapitulatif des commandes

| Commande | Rôle |
|---|---|
| `docker network ls` | Lister |
| `docker network create` | Créer |
| `docker network inspect` | Afficher la configuration et les conteneurs connectés |
| `docker network connect` | Connecter un conteneur existant à un réseau (7.3.1) |
| `docker network disconnect` | Déconnecter un conteneur d'un réseau |
| `docker network rm` | Supprimer |
| `docker network prune` | Supprimer les réseaux inutilisés |

---

## 7.2. Bridge / host / none

### 7.2.1. Bridge par défaut vs bridge personnalisé

#### Le réseau `bridge` par défaut

Un conteneur lancé **sans option `--network`** est connecté au réseau **`bridge`** par défaut, associé au pont **`docker0`** de l'hôte.

```bash
docker network inspect bridge --format '{{json .IPAM.Config}} {{json .Options}}'
```

```
[{"Subnet":"172.17.0.0/16","Gateway":"172.17.0.1"}]
{"com.docker.network.bridge.default_bridge":"true",
 "com.docker.network.bridge.enable_icc":"true",
 "com.docker.network.bridge.enable_ip_masquerade":"true",
 "com.docker.network.bridge.host_binding_ipv4":"0.0.0.0",
 "com.docker.network.bridge.name":"docker0",
 "com.docker.network.driver.mtu":"1500"}
```

```bash
ip -4 addr show docker0
# inet 172.17.0.1/16 brd 172.17.255.255 scope global docker0
```

Deux conteneurs sur le réseau `bridge` par défaut **peuvent communiquer par adresse IP**, mais **pas par nom** :

```bash
docker run -d --name ct-a alpine sleep 300
docker run -d --name ct-b alpine sleep 300

docker exec ct-a ping -c 1 172.17.0.3      # ✅ fonctionne (adresse de ct-b)
docker exec ct-a ping -c 1 ct-b            # ❌ ping: bad address 'ct-b'
```

> 📌 **Ce qui a changé avec Docker 29** : un nom de conteneur doit comporter **au moins 2 caractères** (`docker run --name a …` est refusé : `invalid container name (a): name must be at least 2 characters`). Jusqu'à Docker 28, un nom d'un seul caractère était accepté.

```bash
# (suite de l'exemple)
```

#### Un réseau bridge personnalisé

Un réseau créé avec `docker network create` (driver `bridge` par défaut) est un **bridge personnalisé** (*user-defined bridge*). Docker crée pour lui un nouveau pont sur l'hôte, nommé `br-<identifiant>` :

```bash
docker network create monreseau
ip -o link show type bridge
# … docker0 …
# … br-462123b3d78b …
```

Les conteneurs de ce réseau **se résolvent par leur nom**, grâce au serveur DNS intégré de Docker :

```bash
docker run -d --name ct-c --network monreseau alpine sleep 300
docker run --rm --network monreseau alpine ping -c 1 ct-c
# PING ct-c (172.25.0.2): 56 data bytes
# 64 bytes from 172.25.0.2: seq=0 ttl=64 time=0.072 ms
```

#### Comparaison

| Fonctionnalité | `bridge` par défaut | Bridge personnalisé |
|---|---|---|
| **Résolution DNS** par nom de conteneur | ❌ Non | ✅ Oui (serveur DNS intégré `127.0.0.11`) |
| **Alias réseau** | ❌ Non | ✅ Oui |
| **Isolation** | Tous les conteneurs lancés sans `--network` sont sur le même réseau | Seuls les conteneurs explicitement connectés communiquent |
| **Connexion / déconnexion à chaud** | Possible | ✅ Possible (`docker network connect/disconnect`) |
| **Configuration** (sous-réseau, MTU, ICC…) | Globale, dans `daemon.json` (`bip`…), avec redémarrage du daemon | Par réseau, à la création |
| **Adresse IP fixe** (`--ip`) | ❌ Refusée | ✅ Possible |
| **`--link`** (mécanisme historique) | Fonctionne, mais **déprécié** | Inutile (DNS) |
| **Fichier `/etc/resolv.conf` du conteneur** | Copie des serveurs DNS de l'hôte | `nameserver 127.0.0.11` |

> 📌 **À retenir** : **utilisez toujours un réseau bridge personnalisé** pour faire communiquer des conteneurs. Le réseau `bridge` par défaut existe pour la compatibilité et pour les conteneurs isolés, lancés rapidement. C'est d'ailleurs ce que fait Docker Compose : il crée automatiquement un réseau personnalisé pour chaque projet (chapitre 8).

---

### 7.2.2. Réseau host

Avec `--network host`, le conteneur **n'a pas de namespace réseau propre** : il utilise **directement** la pile réseau de l'hôte (mêmes interfaces, mêmes adresses IP, mêmes ports, même nom d'hôte).

```
   Mode bridge                                   Mode host

   ┌───────────────────────┐                     ┌───────────────────────────────┐
   │ Conteneur             │                     │ Hôte                          │
   │ eth0 172.17.0.2:80    │                     │                               │
   └──────────┬────────────┘                     │  ┌─────────────────────────┐  │
         docker0 + NAT                           │  │ Conteneur (nginx)       │  │
              │  -p 8080:80                      │  │ écoute directement      │  │
   ┌──────────┴────────────┐                     │  │ sur 0.0.0.0:80 de l'hôte│  │
   │ Hôte 192.168.1.50:8080│                     │  └─────────────────────────┘  │
   └───────────────────────┘                     │  eth0 192.168.1.50            │
                                                 └───────────────────────────────┘
```

```bash
docker run --rm --network host alpine ip -o link | wc -l   # Toutes les interfaces de l'hôte
docker run --rm --network host alpine hostname             # Le nom d'hôte de l'hôte

docker run -d --name web-host --network host nginx         # nginx écoute sur le port 80 de l'HÔTE
curl http://localhost:80
```

| Avantages | Inconvénients |
|---|---|
| **Performances** réseau maximales : ni pont, ni NAT, ni proxy | **Aucune isolation réseau** : le conteneur voit et peut utiliser toutes les interfaces de l'hôte |
| Utile pour une application qui ouvre **de très nombreux ports** ou des ports dynamiques | **Conflits de ports** avec les services de l'hôte et entre conteneurs (un seul conteneur peut écouter sur un port donné) |
| Indispensable pour certains outils (supervision réseau, découverte multicast…) | **`-p` n'a aucun effet** |
| | Pas de résolution DNS entre conteneurs, pas d'alias |

```bash
docker run --rm --network host -p 9999:80 nginx
# WARNING: Published ports are discarded when using host network mode
```

> ⚠️ Le mode `host` est un choix de **performance** ou de **nécessité**, au détriment de la sécurité : un conteneur compromis en mode `host` a accès au réseau de l'hôte, y compris aux services qui n'écoutent que sur `127.0.0.1`.

> 💡 Sous **Docker Desktop** (Windows, macOS), « l'hôte » est la machine virtuelle Linux de Docker Desktop, et non votre poste : le mode `host` n'expose donc pas directement les ports sur votre machine, sauf dans les versions récentes où une option (désactivée par défaut) le permet.

---

### 7.2.3. Réseau none

Avec `--network none`, le conteneur a un namespace réseau **vide** : seule l'interface de boucle locale `lo` existe.

```bash
docker run --rm --network none alpine ip -o addr
```

```
1: lo    inet 127.0.0.1/8 scope host lo
1: lo    inet6 ::1/128 scope host
```

```bash
docker run --rm --network none alpine ping -c 1 1.1.1.1
# ping: sendto: Network unreachable
```

Usages :

| Usage | Exemple |
|---|---|
| **Traitement de données sensibles** sans aucune possibilité d'exfiltration réseau | Conversion de fichiers, calculs sur des données confidentielles |
| **Exécution de code non fiable** | Correction automatique d'exercices, analyse d'un fichier suspect |
| **Tâches qui n'ont pas besoin du réseau** | Génération de fichiers dans un volume, tests unitaires purs |

> 💡 Un réseau personnalisé créé avec **`--internal`** offre un compromis : les conteneurs de ce réseau **communiquent entre eux**, mais n'ont **aucun accès vers l'extérieur** (voir [7.3.2](#732-isolation-entre-réseaux)).

---

## 7.3. Communication entre conteneurs

### 7.3.1. Connecter un conteneur à un réseau (`docker network connect`)

#### À la création

```bash
docker run -d --name api --network reseau-app monimage                 # Un réseau
docker run -d --name api --network reseau-app --ip 10.10.0.50 monimage # Avec une adresse fixe
```

> 💡 Depuis Docker 25, l'option `--network` peut être **répétée** dans `docker run` pour connecter le conteneur à plusieurs réseaux dès sa création. Avec une version plus ancienne, on connecte les réseaux supplémentaires avec `docker network connect`.

#### À chaud

Un conteneur **existant** (en cours d'exécution ou arrêté) peut être connecté à d'autres réseaux, ou déconnecté, sans être recréé :

```bash
docker network connect reseau-back api                    # Ajoute un réseau
docker network connect --alias base reseau-back db        # Avec un alias DNS (7.4.2)
docker network connect --ip 10.20.0.10 reseau-back cache  # Avec une adresse fixe
docker network disconnect reseau-back api                 # Retire un réseau
```

Un conteneur connecté à plusieurs réseaux possède **une interface et une adresse IP par réseau** :

```bash
docker inspect --format '{{range $nom, $res := .NetworkSettings.Networks}}{{$nom}} = {{$res.IPAddress}}{{"\n"}}{{end}}' api
# reseau-app = 10.10.0.2
# reseau-back = 10.20.0.3

docker exec api ip -o -4 addr
# 1: lo    inet 127.0.0.1/8 …
# 2: eth0  inet 10.10.0.2/24 …
# 3: eth1  inet 10.20.0.3/24 …
```

```
                 reseau-app (10.10.0.0/24)            reseau-back (10.20.0.0/24)
              ┌───────────────────────────┐        ┌───────────────────────────┐
              │                           │        │                           │
   ┌──────────┴──┐                 ┌──────┴────────┴──────┐             ┌──────┴──────┐
   │   proxy     │                 │         api          │             │     db      │
   │ 10.10.0.10  │                 │ eth0 10.10.0.2       │             │ 10.20.0.2   │
   └─────────────┘                 │ eth1 10.20.0.3       │             └─────────────┘
                                   └──────────────────────┘
   proxy ↔ api : ✅      api ↔ db : ✅      proxy ↔ db : ❌ (pas de réseau commun)
```

#### Comment les conteneurs communiquent-ils ?

| Situation | Communication |
|---|---|
| Même réseau personnalisé | ✅ Par **nom** et par IP, sur **tous les ports** (aucune publication nécessaire) |
| Même réseau `bridge` par défaut | ✅ Par IP uniquement |
| Réseaux différents | ❌ Bloquée par Docker |
| Un conteneur et l'hôte | ✅ Le conteneur joint l'hôte via la **passerelle** du réseau (ou `host.docker.internal`, voir ci-dessous) ; l'hôte joint le conteneur par son IP |
| L'extérieur et un conteneur | Uniquement via un **port publié** (7.3.3) |

> 📌 **À retenir** : entre conteneurs d'un même réseau, **on ne publie pas de port** : on utilise directement le **nom** du conteneur et le **port interne** du service. Par exemple, une application se connecte à `db:5432`, et non à `localhost:5432` ni au port publié sur l'hôte.

> ⚠️ **`localhost` dans un conteneur désigne le conteneur lui-même**, pas l'hôte ni les autres conteneurs. C'est l'une des erreurs les plus fréquentes : une application configurée avec `DB_HOST=localhost` ne trouve pas la base de données qui tourne dans un autre conteneur (chapitre 9).

#### Joindre un service de l'hôte depuis un conteneur

Pour qu'un conteneur accède à un service qui tourne **sur l'hôte** (une base de données installée sur la machine, par exemple), on utilise le nom spécial **`host-gateway`** :

```bash
docker run --rm --add-host host.docker.internal:host-gateway alpine \
  sh -c 'grep host.docker /etc/hosts'
# 172.17.0.1      host.docker.internal
```

Docker remplace `host-gateway` par l'adresse de la passerelle (l'hôte, vu du conteneur). Le conteneur peut ensuite joindre `host.docker.internal:<port>`. Le service de l'hôte doit écouter sur une adresse accessible depuis le pont (pas seulement `127.0.0.1`), et le pare-feu de l'hôte doit l'autoriser.

> 💡 Sous Docker Desktop, le nom `host.docker.internal` est disponible **automatiquement** et désigne votre poste.

---

### 7.3.2. Isolation entre réseaux

#### Des réseaux isolés par défaut

Docker crée des règles de pare-feu qui **bloquent tout trafic entre deux réseaux bridge différents**. C'est la base de la segmentation d'une application :

```bash
docker network create net1
docker network create net2
docker run -d --name ct-x --network net1 alpine sleep 300
docker run -d --name ct-y --network net2 alpine sleep 300

docker exec ct-x ping -c 1 -W 2 $(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' ct-y)
# 1 packets transmitted, 0 packets received, 100% packet loss
```

Même en connaissant l'adresse IP, `ct-x` ne peut pas joindre `ct-y`.

#### Architecture typique : séparer front-end et back-end

```
                        Internet
                           │ ports 80/443 publiés
                  ┌────────┴────────┐
                  │  reverse proxy  │
                  └────────┬────────┘
   ┌───────────────────────┼─────── réseau "front" ───────────────────┐
   │                ┌──────┴──────┐                                   │
   │                │     api     │                                   │
   └────────────────┤             ├───────────────────────────────────┘
   ┌────────────────┤             ├─────── réseau "back" (--internal) ┐
   │                └──────┬──────┘                                   │
   │                ┌──────┴──────┐        ┌─────────────┐            │
   │                │  postgres   │        │    redis    │            │
   │                └─────────────┘        └─────────────┘            │
   └──────────────────────────────────────────────────────────────────┘
```

- Le **reverse proxy** est sur le réseau `front`, et seul à publier des ports.
- L'**API** est sur les deux réseaux : elle reçoit les requêtes du proxy et interroge les bases.
- Les **bases de données** ne sont que sur le réseau `back` : elles sont **inaccessibles** depuis le proxy et depuis l'extérieur.
- Le réseau `back` est **`--internal`** : les bases ne peuvent pas non plus initier de connexion vers Internet.

C'est l'application du **principe du moindre privilège** au réseau : chaque conteneur n'accède qu'à ce dont il a besoin.

#### Réseau interne (`--internal`)

```bash
docker network create --internal back
docker run --rm --network back alpine ping -c 1 -W 2 1.1.1.1
# ping: sendto: Network unreachable
```

Les conteneurs d'un réseau `--internal` communiquent **entre eux** (avec la résolution DNS), mais n'ont **pas de route vers l'extérieur**, et leurs ports **ne peuvent pas être publiés** sur l'hôte.

#### Isolation à l'intérieur d'un réseau (ICC)

L'option `enable_icc=false` (*Inter-Container Communication*) interdit la communication **entre** conteneurs d'un **même** réseau, tout en leur laissant l'accès à l'extérieur :

```bash
docker network create -o com.docker.network.bridge.enable_icc=false isole
docker run -d --name i1 --network isole alpine sleep 300
docker run --rm --network isole alpine ping -c 1 -W 2 i1
# 1 packets transmitted, 0 packets received, 100% packet loss
```

Cas d'usage : des conteneurs de clients différents, qui ont besoin d'Internet mais ne doivent jamais se voir.

#### Récapitulatif des niveaux d'isolation

| Configuration | Entre conteneurs du réseau | Vers l'extérieur | Depuis l'extérieur |
|---|---|---|---|
| Bridge personnalisé | ✅ | ✅ | Ports publiés uniquement |
| Bridge avec `enable_icc=false` | ❌ | ✅ | Ports publiés uniquement |
| Bridge `--internal` | ✅ | ❌ | ❌ |
| `none` | — | ❌ | ❌ |
| `host` | Aucune isolation | ✅ | Tous les ports ouverts par le conteneur |

---

### 7.3.3. Publication de ports vers l'extérieur

La syntaxe de `-p` a été présentée au chapitre 4. Voici ce qui se passe **réellement** sur l'hôte.

#### Le mécanisme

Pour `docker run -d -p 8080:80 nginx`, Docker met en place :

1. une règle de **DNAT** (iptables, table `nat`, chaîne `DOCKER`) : tout paquet arrivant sur le port 8080 de l'hôte est redirigé vers `<IP du conteneur>:80` ;
2. une règle d'**autorisation** de ce trafic dans la chaîne `FORWARD` ;
3. un processus **`docker-proxy`** (*userland proxy*), qui écoute sur le port de l'hôte et relaie les connexions dans les cas que les règles NAT ne couvrent pas (connexions locales via `localhost`, notamment).

```bash
docker run -d --name web -p 127.0.0.1:8080:80 nginx

ss -tln | grep 8080
# LISTEN 0  4096  127.0.0.1:8080  0.0.0.0:*

pgrep -a docker-proxy
# 36569 /usr/bin/docker-proxy -proto tcp -host-ip 127.0.0.1 -host-port 8080 -container-ip 172.17.0.4 -container-port 80 …

sudo iptables -t nat -L DOCKER -n
# DNAT  tcp  --  0.0.0.0/0  127.0.0.1  tcp dpt:8080 to:172.17.0.4:80
```

```
   Client ──▶ hôte:8080 ──▶ règle DNAT ──▶ 172.17.0.4:80 (conteneur)
                      └──▶ docker-proxy (connexions locales) ──┘
```

> 💡 Le *userland proxy* peut être désactivé (`"userland-proxy": false` dans `daemon.json`) : tout passe alors par les règles du noyau, ce qui économise un processus par port publié.

#### Sur quelle adresse publier ?

| Publication | Accessible depuis | Usage |
|---|---|---|
| `-p 8080:80` | **Toutes les interfaces** (`0.0.0.0` et `::`) | Service public (site web, API) |
| `-p 127.0.0.1:8080:80` | L'hôte uniquement | Outil d'administration, base de données accédée localement ou par tunnel SSH |
| `-p 192.168.1.50:8080:80` | Une interface précise | Réseau d'administration, interface interne |
| *(aucune publication)* | Uniquement les conteneurs du même réseau | Bases de données, services internes |

> 📌 **À retenir** : ne publiez **que** les ports qui doivent être accessibles depuis l'**extérieur** de l'hôte. Les communications entre conteneurs passent par les réseaux Docker, sans publication.

#### Docker et le pare-feu de l'hôte

> ⚠️ Comme vu au chapitre 3, les règles de Docker sont évaluées **avant** celles d'outils comme **UFW** ou **firewalld** : un port publié sur `0.0.0.0` est accessible depuis le réseau **même si UFW semble le bloquer**.

Pour filtrer le trafic vers les conteneurs, Docker réserve une chaîne iptables, **`DOCKER-USER`**, évaluée avant ses propres règles, et qu'il ne modifie jamais :

```bash
# N'autoriser l'accès aux conteneurs publiés qu'au réseau local 192.168.1.0/24 (interface eth0)
sudo iptables -I DOCKER-USER -i eth0 ! -s 192.168.1.0/24 -j DROP

sudo iptables -L DOCKER-USER -n -v
```

> ⚠️ Les règles ajoutées avec `iptables` ne survivent pas à un redémarrage : il faut les rendre persistantes (paquet `iptables-persistent`, service systemd…). Testez-les toujours avec un accès console de secours, pour ne pas vous couper l'accès à un serveur distant.

#### Accéder à un conteneur sans publier de port

Depuis l'**hôte** Linux, un conteneur est joignable **directement par son adresse IP**, sans publication :

```bash
IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' web)
curl http://$IP:80
```

Pratique pour un test, mais l'adresse change à chaque recréation du conteneur : ce n'est pas une méthode d'accès durable. (Sous Docker Desktop, les adresses des conteneurs ne sont pas joignables depuis le poste.)

---

## 7.4. DNS entre conteneurs

### 7.4.1. Résolution par nom de conteneur

#### Le serveur DNS intégré

Sur un réseau **personnalisé**, Docker fournit à chaque conteneur un **serveur DNS intégré** (*embedded DNS server*), accessible à l'adresse **`127.0.0.11`** :

```bash
docker run --rm --network monreseau alpine cat /etc/resolv.conf
```

```
nameserver 127.0.0.11
search internal
options ndots:0
```

Ce serveur :

1. **résout les noms des conteneurs** connectés aux **mêmes réseaux** que le conteneur qui interroge ;
2. **transmet** toutes les autres requêtes (noms Internet) aux serveurs DNS configurés sur l'hôte (ou à ceux définis par `--dns` et l'option `dns` du daemon).

```
   Conteneur ──▶ 127.0.0.11 (DNS intégré de Docker)
                      │
                      ├── "db" est un conteneur de mon réseau ? ──▶ 172.25.0.2
                      │
                      └── sinon ──▶ serveurs DNS de l'hôte ──▶ "example.com" = 93.184.…
```

> 💡 La ligne `search` reprend le domaine de recherche de l'hôte (ici `internal`). Elle varie d'une machine à l'autre.

#### Quels noms sont résolus ?

| Nom | Exemple | Résolu ? |
|---|---|---|
| **Nom du conteneur** | `db` | ✅ |
| **ID court du conteneur** (12 caractères) | `4bd5600f28bd` | ✅ |
| **Alias réseau** | `base` (7.4.2) | ✅ |
| **Nom de service Compose** | `db` (chapitre 8) | ✅ (c'est un alias) |
| Nom d'un conteneur d'un **autre** réseau | — | ❌ |
| Nom d'un conteneur du réseau `bridge` par défaut | — | ❌ |

Les noms résolubles d'un conteneur sur chaque réseau sont visibles dans `docker inspect` (champ `DNSNames`) :

```bash
docker inspect --format '{{range $nom, $res := .NetworkSettings.Networks}}{{$nom}} : {{$res.DNSNames}}{{"\n"}}{{end}}' db
# monreseau : [db 5f834b4bdf80]
```

#### Tester la résolution

```bash
docker run --rm --network monreseau alpine nslookup db.        # Le point final évite les domaines de recherche
docker run --rm --network monreseau alpine getent hosts db
docker run --rm --network monreseau alpine ping -c 1 db
```

> 💡 Avec `nslookup` (version BusyBox d'Alpine), un nom sans point final est d'abord essayé avec le domaine de recherche (`db.internal`), ce qui ajoute des messages `NXDOMAIN` sans gravité. Ajoutez un point final (`db.`) pour une sortie plus lisible.

#### Options DNS d'un conteneur

| Option | Rôle | Exemple |
|---|---|---|
| `--dns` | Serveur DNS à utiliser pour les noms externes | `--dns 192.168.1.1` |
| `--dns-search` | Domaine de recherche | `--dns-search entreprise.local` |
| `--dns-option` | Option du résolveur | `--dns-option ndots:2` |
| `--add-host` | Entrée statique dans `/etc/hosts` du conteneur | `--add-host legacy:10.0.0.5` |
| `--hostname` | Nom d'hôte du conteneur (vu par le conteneur lui-même) | `--hostname api01` |

> ⚠️ `--hostname` change le nom que le conteneur se donne, mais **pas** son nom DNS pour les autres conteneurs : c'est le **nom du conteneur** (`--name`) et ses **alias** qui sont résolus.

#### Pourquoi la résolution par nom est essentielle

Les adresses IP des conteneurs sont **attribuées dynamiquement** et **changent** à chaque recréation. Une application configurée avec une adresse IP cesserait de fonctionner à la première mise à jour d'un conteneur. Le **nom**, lui, reste stable : c'est lui qu'on utilise dans la configuration (`DB_HOST=db`).

---

### 7.4.2. Alias réseau

#### Principe

Un **alias réseau** est un **nom DNS supplémentaire** donné à un conteneur **sur un réseau précis**.

```bash
# À la création
docker run -d --name postgres-17 --network monreseau --network-alias db postgres:17

# Sur un conteneur existant, en le connectant à un réseau
docker network connect --alias base monreseau postgres-17
```

Le conteneur `postgres-17` répond alors aux noms `postgres-17`, `db` et `base` sur `monreseau`.

Usages :

| Usage | Exemple |
|---|---|
| **Nom fonctionnel** stable, indépendant du nom du conteneur | L'application se connecte à `db`, que le conteneur s'appelle `postgres-17` ou `postgres-18` |
| **Remplacement transparent** | Un nouveau conteneur reçoit l'alias `db`, l'ancien est arrêté : l'application suit, sans modification de sa configuration |
| **Noms différents selon le réseau** | Un même conteneur s'appelle `api` sur le réseau `front` et `backend` sur le réseau `back` |
| **Répartition de charge simple** | Plusieurs conteneurs partagent le même alias (ci-dessous) |

#### Plusieurs conteneurs, un même alias : DNS *round-robin*

Si plusieurs conteneurs portent le **même alias**, le serveur DNS renvoie **toutes leurs adresses** :

```bash
docker run -d --name web1 --network monreseau --network-alias web nginx
docker run -d --name web2 --network monreseau --network-alias web nginx

docker run --rm --network monreseau alpine nslookup web.
```

```
Server:     127.0.0.11
Address:    127.0.0.11:53

Non-authoritative answer:
Name:   web
Address: 172.25.0.3
Name:   web
Address: 172.25.0.4
```

L'ordre des adresses varie d'une requête à l'autre : les clients qui utilisent la première adresse se répartissent ainsi entre les conteneurs. C'est une **répartition de charge rudimentaire** (*DNS round-robin*).

> ⚠️ Limites du DNS round-robin :
> - **pas de vérification de santé** : un conteneur en panne reste dans la réponse tant qu'il est connecté ;
> - de nombreuses applications **gardent en cache** l'adresse résolue au démarrage (nginx, Java…) et n'en changent plus ;
> - la répartition n'est **pas garantie** équitable.
>
> Pour une vraie répartition de charge, on utilise un **reverse proxy** (nginx, Traefik, HAProxy) ou un orchestrateur (Docker Swarm, formation avancée).

#### Vérifier les alias

```bash
docker inspect --format '{{range $nom, $res := .NetworkSettings.Networks}}{{$nom}} : alias={{$res.Aliases}} dns={{$res.DNSNames}}{{"\n"}}{{end}}' postgres-17
# monreseau : alias=[db base] dns=[postgres-17 db base 5f834b4bdf80]
```

---

### 7.4.3. Limites du réseau bridge par défaut

Le réseau `bridge` par défaut est le **plus ancien** mode réseau de Docker. Il a été conservé pour la compatibilité, avec ses limites :

| Limite | Conséquence |
|---|---|
| **Pas de résolution DNS** entre conteneurs | Les conteneurs ne peuvent se joindre que **par adresse IP**, qui change à chaque recréation |
| **Pas d'alias réseau** | Pas de nom fonctionnel, pas de remplacement transparent |
| **Aucune isolation entre applications** | **Tous** les conteneurs lancés sans `--network` partagent ce réseau, quelle que soit l'application à laquelle ils appartiennent : une application compromise peut atteindre toutes les autres |
| **Configuration globale** | Sous-réseau, MTU, ICC… se règlent dans `daemon.json` (`bip`, `icc`…) et s'appliquent à tous ; leur modification nécessite un redémarrage du daemon |
| **Pas d'adresse IP fixe** | `--ip` est refusé : `user specified IP address is supported on user-defined networks only` |
| **`/etc/resolv.conf` copié de l'hôte** | Si l'hôte utilise un résolveur local (`127.0.0.53` de systemd-resolved), Docker doit le remplacer par d'autres serveurs, ce qui peut produire des comportements différents de ceux de l'hôte |

#### Le mécanisme historique `--link`

Avant l'apparition des réseaux personnalisés, l'option `--link` permettait à un conteneur du réseau par défaut de joindre un autre conteneur par son nom, en ajoutant une entrée dans son fichier `/etc/hosts` :

```bash
docker run --rm --link ct-b:base alpine ping -c 1 base
# WARNING: Links on the default bridge network are deprecated and will be removed in a future release. Use a custom network instead.
# PING base (172.17.0.3): 56 data bytes
```

| | `--link` | Réseau personnalisé |
|---|---|---|
| Mécanisme | Entrée statique dans `/etc/hosts` | Serveur DNS dynamique |
| Si le conteneur cible est recréé (nouvelle IP) | ❌ L'entrée devient fausse | ✅ Le nom pointe vers la nouvelle IP |
| Sens | Unidirectionnel | Tous les conteneurs du réseau |
| Statut | **Déprécié**, sera supprimé | Recommandé |

> 📌 **À retenir** : `--link` est **obsolète**. Vous le rencontrerez dans d'anciens tutoriels ou scripts : remplacez-le systématiquement par un **réseau personnalisé**.

#### En résumé : quand utiliser le réseau par défaut ?

Uniquement pour des conteneurs **isolés** qui n'ont besoin de communiquer avec **aucun autre conteneur** : une commande ponctuelle, un outil, un service unique dont seul un port publié est utilisé. Dès que deux conteneurs doivent dialoguer, créez un **réseau personnalisé** (ou laissez Docker Compose le faire, chapitre 8).

---

## Résumé

- Chaque conteneur a son **namespace réseau** ; il est raccordé à un **pont** de l'hôte par une **paire veth**. Docker gère le **NAT** sortant, la **redirection** des ports publiés et l'**isolation** avec iptables (ou nftables).
- **Drivers** : `bridge` (par défaut, réseau privé de l'hôte), `host` (pile réseau de l'hôte, aucune isolation, `-p` ignoré), `none` (aucun réseau), `overlay` (multi-hôtes, Swarm), `macvlan`/`ipvlan` (présence directe sur le LAN).
- Commandes : `docker network ls`, `create` (`--subnet`, `--gateway`, `--internal`, `-o`…), `inspect`, `connect`, `disconnect`, `rm`, `prune`.
- Le réseau **`bridge` par défaut** n'offre ni DNS, ni alias, ni isolation entre applications, ni IP fixe. Un **bridge personnalisé** offre tout cela : utilisez-le systématiquement. `--link` est **déprécié**.
- Les conteneurs d'un même réseau communiquent par **nom** sur leurs **ports internes**, sans publication. Des réseaux différents sont **isolés** ; `--internal` coupe l'accès à l'extérieur, `enable_icc=false` isole les conteneurs d'un même réseau.
- Un conteneur peut être connecté à **plusieurs réseaux** (une interface par réseau) : c'est la base d'une architecture front-end / back-end.
- `-p` crée une règle de **DNAT** et un processus **`docker-proxy`**. Publier sur `127.0.0.1` limite l'accès à l'hôte. Les ports publiés **contournent UFW/firewalld** : filtrer dans la chaîne **`DOCKER-USER`**.
- Le **DNS intégré** (`127.0.0.11`) résout les noms de conteneurs, leurs ID courts et leurs **alias** ; plusieurs conteneurs avec le même alias donnent un **DNS round-robin**.
- **Ce qui a changé avec Docker 29** : les champs `.NetworkSettings.IPAddress` (et voisins) ont disparu de `docker inspect` : utiliser `.NetworkSettings.Networks`.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Alias réseau** | Nom DNS supplémentaire d'un conteneur sur un réseau donné. |
| **Bridge (pont)** | Commutateur virtuel Linux auquel sont raccordés les conteneurs d'un réseau (`docker0`, `br-…`). |
| **Bridge personnalisé** (*user-defined bridge*) | Réseau bridge créé avec `docker network create`, avec DNS intégré et isolation. |
| **CNM** | *Container Network Model* : modèle réseau de Docker (sandbox, endpoint, network). |
| **DNAT** | *Destination NAT* : réécriture de l'adresse de destination d'un paquet, utilisée pour rediriger un port de l'hôte vers un conteneur. |
| **DNS intégré** | Serveur DNS de Docker (`127.0.0.11`) qui résout les noms des conteneurs sur les réseaux personnalisés. |
| **DNS round-robin** | Répartition de charge simple : un nom renvoie plusieurs adresses, dans un ordre variable. |
| **`docker-proxy`** | Processus relais (*userland proxy*) qui écoute sur un port publié de l'hôte. |
| **`DOCKER-USER`** | Chaîne iptables réservée aux règles de l'administrateur, évaluée avant celles de Docker. |
| **Endpoint** | Raccordement d'un conteneur à un réseau (interface, adresse IP). |
| **ICC** | *Inter-Container Communication* : autorisation de la communication entre conteneurs d'un même réseau bridge. |
| **IPAM** | *IP Address Management* : gestion des sous-réseaux et de l'attribution des adresses. |
| **Masquerading** | NAT source : les paquets sortant des conteneurs prennent l'adresse de l'hôte. |
| **Namespace réseau** | Pile réseau isolée (interfaces, routes, ports, pare-feu) propre à un conteneur. |
| **Overlay** | Driver de réseau étendu sur plusieurs hôtes, utilisé par Docker Swarm. |
| **Paire veth** | Interface virtuelle à deux extrémités reliant le namespace d'un conteneur à l'hôte. |
| **Réseau interne** (`--internal`) | Réseau sans accès vers l'extérieur ni ports publiables. |

---

## Travaux pratiques

> Prérequis : Docker utilisable sans `sudo`, un accès `sudo` pour les questions qui l'indiquent, les outils `curl` et `iproute2` (`ip`, `ss`, `bridge`). Une seconde machine du réseau (ou votre poste) est utile pour le TP 6.
>
> Solutions : [Exercices/07_ReseauDocker.md](Exercices/07_ReseauDocker.md)

### TP 1 — Explorer le réseau d'un hôte Docker

1. Listez les réseaux Docker. Relevez le sous-réseau, la passerelle et le nom du pont du réseau `bridge`.
2. Sur l'hôte, affichez l'interface du pont `docker0` et son adresse. Relevez la liste des interfaces `veth` présentes.
3. Lancez deux conteneurs `alpine` (`tp1-a` et `tp1-b`, commande `sleep 600`). Combien d'interfaces `veth` y a-t-il maintenant ? À quel pont sont-elles rattachées ?
4. Dans `tp1-a`, affichez les interfaces, l'adresse IP, la table de routage et le fichier `/etc/resolv.conf`. Quelle est la passerelle par défaut ?
5. Retrouvez, sur l'hôte, l'extrémité `veth` qui correspond à l'interface `eth0` de `tp1-a`.
6. Nettoyez.

### TP 2 — Bridge par défaut et bridge personnalisé

1. Lancez `tp2-a` et `tp2-b` (`alpine`, `sleep 600`) sur le réseau par défaut. `tp2-a` peut-il joindre `tp2-b` par son adresse IP ? Par son nom ?
2. Créez un réseau `tp2-net`. Lancez `tp2-c` et `tp2-d` sur ce réseau. Testez la communication par nom. Comparez le fichier `/etc/resolv.conf` de `tp2-c` à celui de `tp2-a`.
3. Depuis `tp2-c`, pouvez-vous joindre `tp2-a` par son adresse IP ? Expliquez.
4. Créez un réseau `tp2-fixe` avec le sous-réseau `10.30.0.0/24` et lancez-y un conteneur avec l'adresse fixe `10.30.0.100`. Essayez de faire de même sur le réseau par défaut.
5. Résolvez `tp2-d` par son ID court depuis `tp2-c`. Relevez les noms DNS de `tp2-d` dans `docker inspect`.
6. Lancez un conteneur avec `--link tp2-b:ancien` sur le réseau par défaut et vérifiez ce qu'il ajoute dans `/etc/hosts`. Quel message Docker affiche-t-il ?
7. Nettoyez.

### TP 3 — Réseaux host et none

1. Comparez la sortie de `ip -o -4 addr` et de `hostname` sur l'hôte et dans un conteneur `--network host`.
2. Lancez en mode `host` un conteneur `alpine` qui écoute sur le port TCP 8099 (`nc -lk -p 8099 -e echo bonjour`). Vérifiez avec `ss` sur l'hôte, puis connectez-vous au service depuis l'hôte. Que donne `docker port` ?
3. Tentez de lancer le même conteneur avec `-p 9000:8099`. Que se passe-t-il ?
4. Lancez un conteneur `--network none` : quelles interfaces possède-t-il ? Peut-il résoudre un nom ou joindre Internet ?
5. Nettoyez.

### TP 4 — Une application segmentée

Construisez l'architecture suivante, avec l'image `alpine` (`sleep 600`) pour `db` et `client`, et `nginx:alpine` pour `api` :

```
   réseau tp4-front                réseau tp4-back (--internal)
   ┌──────────┐   ┌──────────┐   ┌──────────┐
   │  client  │───│   api    │───│    db    │
   └──────────┘   └──────────┘   └──────────┘
```

1. Créez les réseaux `tp4-front` et `tp4-back` (ce dernier en `--internal`).
2. Lancez `tp4-db` sur `tp4-back`, `tp4-client` sur `tp4-front`, et `tp4-api` sur `tp4-front` puis connectez-le à `tp4-back`.
3. Vérifiez : `client` → `api` (HTTP) ; `api` → `db` (ping) ; `client` → `db` ; `db` → Internet ; `client` → Internet.
4. Relevez les interfaces et adresses de `tp4-api`.
5. Déconnectez `tp4-api` de `tp4-back` : que se passe-t-il pour la communication `api` → `db` ? Reconnectez-le avec l'alias `backend` et vérifiez que `db` peut joindre `api` par ce nom.
6. Créez un réseau `tp4-isole` avec `enable_icc=false`, lancez-y deux conteneurs et vérifiez qu'ils ne se voient pas mais accèdent à Internet.
7. Nettoyez.

### TP 5 — DNS et alias

1. Créez un réseau `tp5-net`. Lancez deux conteneurs `nginx:alpine`, `tp5-web1` et `tp5-web2`, avec le même alias `web`, et personnalisez leur page d'accueil (`web1` / `web2`).
2. Depuis un conteneur client, résolvez `web` avec `nslookup`. Combien d'adresses obtenez-vous ?
3. Interrogez `http://web` dix fois de suite depuis le client. Les deux serveurs répondent-ils ? Arrêtez `tp5-web1` puis recommencez.
4. Démarrez `tp5-web1`. Lancez un conteneur `tp5-base` (`alpine`, `sleep 600`) sur le réseau par défaut, déconnectez-le de ce réseau, puis connectez-le à `tp5-net` avec l'alias `db`. Résolvez `db` et `tp5-base`. Aurait-on pu partir d'un conteneur lancé avec `--network none` ?
5. Lancez un client avec `--dns 9.9.9.9` et comparez son `/etc/resolv.conf` à celui d'un client sans cette option. La résolution de `web` fonctionne-t-elle toujours ? Pourquoi ?
6. Ajoutez une entrée statique `legacy` → `10.99.0.5` à un conteneur et vérifiez-la.
7. Nettoyez.

### TP 6 — Ports et pare-feu

1. Lancez `tp6-public` (`nginx:alpine`) publié sur `8081`, et `tp6-local` publié sur `127.0.0.1:8082`. Testez-les depuis l'hôte, puis depuis une autre machine du réseau.
2. Affichez les ports en écoute sur l'hôte et les processus `docker-proxy` correspondants.
3. (`sudo`) Affichez les règles de NAT créées par Docker pour ces deux conteneurs.
4. Accédez à `tp6-local` depuis l'hôte **par l'adresse IP du conteneur**, sans passer par le port publié.
5. (`sudo`, facultatif) Si UFW est installé, activez-le en refusant les connexions entrantes (sauf SSH) : `tp6-public` est-il toujours accessible depuis une autre machine ? Ajoutez une règle dans `DOCKER-USER` pour n'autoriser que votre poste, testez, puis supprimez la règle.
6. Depuis un conteneur, accédez à un service qui tourne sur l'hôte (par exemple `python3 -m http.server 8000 --bind 0.0.0.0` lancé sur l'hôte) en utilisant `host.docker.internal`.
7. Nettoyez.

---

➡️ **Chapitre suivant** : [8. Docker Compose](08_DockerCompose.md)
