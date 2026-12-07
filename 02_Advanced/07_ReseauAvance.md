# Chapitre 7 — Réseau avancé

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - expliquer le fonctionnement d'un **réseau overlay** (VXLAN, espaces de noms, plan de contrôle) et l'observer sur un nœud ;
> - **chiffrer** un réseau overlay, vérifier le chiffrement et en mesurer le coût ;
> - placer des conteneurs **directement sur le réseau local** avec les drivers **macvlan** et **ipvlan**, et connaître leurs contraintes ;
> - choisir les **plages d'adresses** des réseaux (Docker et Swarm) et éviter les conflits avec le réseau de l'entreprise ;
> - décrire le chemin d'une requête dans le **routing mesh**, publier un port en mode `ingress` ou `host`, et filtrer ce trafic ;
> - choisir entre **VIP** et **DNS à tourniquet** pour un service ;
> - mettre un **reverse proxy** (Traefik, nginx) devant les services d'un cluster.

> 💡 Prérequis : partie 1, chapitres 7 (bridge, DNS des conteneurs, `DOCKER-USER`) et 10 (overlay, routing mesh, VIP : la présentation) ; partie 2, chapitres 5 et 6 (cluster, services, stacks). Le laboratoire est le cluster de trois nœuds des chapitres précédents : `manager1` manager, `worker1` et `worker2` workers. Les fichiers sont dans `~/demos/avance/07/` sur chaque VM.

---

## Sommaire

- [7.1. Configuration réseau avancée](#71-configuration-réseau-avancée)
  - [7.1.1. Réseaux overlay](#711-réseaux-overlay)
  - [7.1.2. Chiffrement des réseaux overlay](#712-chiffrement-des-réseaux-overlay)
  - [7.1.3. Drivers macvlan et ipvlan](#713-drivers-macvlan-et-ipvlan)
  - [7.1.4. Plages d'adresses et sous-réseaux personnalisés](#714-plages-dadresses-et-sous-réseaux-personnalisés)
- [7.2. Load balancing](#72-load-balancing)
  - [7.2.1. Routing mesh et ingress](#721-routing-mesh-et-ingress)
  - [7.2.2. VIP vs DNS round-robin](#722-vip-vs-dns-round-robin)
  - [7.2.3. Reverse proxy (Traefik, Nginx)](#723-reverse-proxy-traefik-nginx)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 7.1. Configuration réseau avancée

### 7.1.1. Réseaux overlay

#### Le problème à résoudre

Un réseau **bridge** (partie 1, chapitre 7) relie les conteneurs d'**un seul** hôte. Dans un cluster, la tâche `web.1` tourne sur `worker1` et la base de données sur `worker2` : il faut un réseau commun aux deux hôtes, avec ses propres adresses (`10.0.1.0/24`), indépendant du réseau physique (`192.168.56.0/24`).

Un **réseau overlay** (*overlay network*, réseau superposé) est un réseau virtuel construit **par-dessus** le réseau des hôtes : chaque trame Ethernet émise par un conteneur est **encapsulée** dans un paquet UDP envoyé à l'hôte du conteneur destinataire, qui la désencapsule et la remet au conteneur.

#### VXLAN : l'encapsulation

Docker utilise **VXLAN** (*Virtual eXtensible LAN*, RFC 7348), une fonction du noyau Linux :

```
 Trame émise par le conteneur 10.0.1.10 (worker1) vers 10.0.1.7 (worker2)
 ┌──────────────┬──────────────────┬───────────────┬───────────────────┐
 │ Ethernet     │ IP               │ TCP           │ HTTP              │
 │ 02:42:0a:..  │ 10.0.1.10 → .7   │ 56764 → 80    │ GET / HTTP/1.1    │
 └──────────────┴──────────────────┴───────────────┴───────────────────┘
                              │ encapsulation (vxlan0, sur worker1)
                              ▼
 ┌──────────┬────────────────────────┬────────────┬──────────┬──────────────────────┐
 │ Ethernet │ IP                     │ UDP        │ VXLAN    │ trame d'origine      │
 │ eth1     │ 192.168.56.112 → .113  │ → 4789     │ VNI 4097 │ (ci-dessus, intacte) │
 └──────────┴────────────────────────┴────────────┴──────────┴──────────────────────┘
   en-têtes ajoutés : 14 + 20 + 8 + 8 = 50 octets
```

| Élément | Rôle |
|---|---|
| **VNI** (*VXLAN Network Identifier*) | Numéro du réseau virtuel (24 bits) : chaque réseau overlay a le sien (`4096` pour `ingress`, puis `4097`, `4098`…). Deux réseaux overlay sont isolés comme deux VLAN. |
| **Port 4789/udp** | Port VXLAN standard, à ouvrir entre les nœuds (partie 1, chapitre 10). Modifiable à l'initialisation du cluster ([7.1.4](#714-plages-dadresses-et-sous-réseaux-personnalisés)). |
| **MTU 1450** | L'encapsulation ajoute 50 octets : pour tenir dans les 1500 octets du réseau physique, les interfaces overlay ont un MTU de **1450**. |

> ⚠️ Si le réseau physique a lui-même un MTU inférieur à 1500 (tunnel VPN, certains clouds), les gros paquets overlay sont fragmentés ou perdus : symptômes typiques, les petites requêtes passent et les grosses réponses restent bloquées. Réglez alors le MTU du réseau overlay : `docker network create -d overlay --opt com.docker.network.driver.mtu=1400 …`.

#### Créer un réseau overlay

Un réseau overlay se crée sur un **manager** :

```bash
docker network create -d overlay appli                  # Pour les services seulement
docker network create -d overlay --attachable outils    # Aussi pour les conteneurs lancés par docker run
docker network inspect appli --format '{{json .IPAM.Config}} {{json .Options}} scope={{.Scope}}'
```

```
[{"Subnet":"10.0.1.0/24","Gateway":"10.0.1.1"}] {"com.docker.network.driver.overlay.vxlanid_list":"4097"} scope=swarm
```

| Option | Effet |
|---|---|
| `--attachable` | Autorise les conteneurs **autonomes** (`docker run --network`), sur n'importe quel nœud. Sans elle : `network appli not manually attachable`. |
| `--internal` | Pas d'accès vers l'extérieur : pas de connexion à `docker_gwbridge`, pas de route par défaut (même la résolution des noms externes échoue) |
| `--opt encrypted` | Chiffrement IPsec du trafic entre nœuds ([7.1.2](#712-chiffrement-des-réseaux-overlay)) |
| `--subnet`, `--gateway`, `--ip-range` | Adressage choisi ([7.1.4](#714-plages-dadresses-et-sous-réseaux-personnalisés)) |
| `--opt com.docker.network.driver.mtu=N` | MTU des interfaces du réseau |

La portée (*scope*) est `swarm` : le réseau est un objet du **cluster**, stocké dans le Raft des managers (chapitre 5), et non d'un hôte.

> 💡 Dans une stack, les réseaux du fichier Compose sont créés en overlay (`<stack>_default` si aucun n'est déclaré). On peut fixer le nom réel avec `name:` et le rendre utilisable par d'autres stacks (exemple en [7.2.3](#723-reverse-proxy-traefik-nginx)).

#### Un réseau n'apparaît sur un worker que s'il en a besoin

Juste après la création, `worker1` ne connaît pas `appli`. Créons un service de trois répliques sur ce réseau :

```bash
docker service create -d --name web --replicas 3 --network appli formation/web:1
docker network ls --filter driver=overlay          # Sur worker1
```

```
NETWORK ID     NAME      DRIVER    SCOPE
2tt90cu1sb36   appli     overlay   swarm
fevy3nih3soi   ingress   overlay   swarm
```

Le réseau est créé **à la demande** sur un worker, au placement de la première tâche qui l'utilise, et retiré quand la dernière disparaît. Pour un réseau `--attachable`, c'est le premier `docker run --network` sur le nœud qui le fait apparaître.

#### Ce qu'il y a sur un nœud

Dans le conteneur `web.1` (sur `worker1`) :

```bash
docker exec $(docker ps -q --filter name=web) ip addr | grep -E 'mtu|inet '
docker exec $(docker ps -q --filter name=web) ip route
```

```
979: eth0@if980: <BROADCAST,MULTICAST,UP,LOWER_UP,M-DOWN> mtu 1450 qdisc noqueue state UP
    inet 10.0.1.3/24 brd 10.0.1.255 scope global eth0
981: eth1@if982: <BROADCAST,MULTICAST,UP,LOWER_UP,M-DOWN> mtu 1500 qdisc noqueue state UP
    inet 172.18.0.3/16 brd 172.18.255.255 scope global eth1
default via 172.18.0.1 dev eth1
10.0.1.0/24 dev eth0 scope link  src 10.0.1.3
172.18.0.0/16 dev eth1 scope link  src 172.18.0.3
```

Le conteneur a **deux** interfaces :

- `eth0` sur l'overlay (`10.0.1.3`, MTU 1450) : le trafic **entre conteneurs** du réseau ;
- `eth1` sur **`docker_gwbridge`** (`172.18.0.0/16`), un pont **local** de chaque nœud : la **route par défaut**, pour sortir vers Internet (avec NAT, comme le bridge par défaut).

Côté hôte, chaque réseau overlay a son propre **espace de noms réseau** (`/run/docker/netns/1-<id>`), qui contient un pont `br0` et l'interface VXLAN `vxlan0` :

```bash
sudo ls /run/docker/netns/
sudo nsenter --net=/run/docker/netns/1-2tt90cu1sb ip -d link show vxlan0 | grep -o 'vxlan id [0-9]*.*dstport [0-9]*'
```

```
1-2tt90cu1sb  1-fevy3nih3s  e1fcb14fca15  ingress_sbox  lb_2tt90cu1s
vxlan id 4097 srcport 0 0 dstport 4789
```

```
 worker1                                                            worker2
 ┌───────────────────────────────────────────────┐                ┌──────────────────────────┐
 │ conteneur web.1                               │                │ conteneur web.2          │
 │  eth0 10.0.1.3 ───┐        eth1 172.18.0.3 ─┐ │                │  eth0 10.0.1.4           │
 │                   │                          │ │                │    │                     │
 │ netns 1-2tt90…    ▼                          │ │                │    ▼                     │
 │  ┌──────── br0 ──────────┐                   │ │                │  br0 ── vxlan0           │
 │  │ veth   vxlan0 (VNI 4097)                  │ │                │          ▲               │
 │  └─────────────┬─────────┘     docker_gwbridge ◀┘ (NAT, Internet)│          │               │
 │                │ UDP 4789                    │                  │          │               │
 │  eth1 192.168.56.112 ─────────────────────────────────────────────▶ eth1 192.168.56.113     │
 └───────────────────────────────────────────────┘                └──────────────────────────┘
```

> 💡 `lb_2tt90cu1s` est l'espace de noms de **répartition de charge** du réseau, qui porte l'adresse virtuelle (VIP) des services ([7.2.2](#722-vip-vs-dns-round-robin)) ; `ingress_sbox` est celui du routing mesh ([7.2.1](#721-routing-mesh-et-ingress)).

#### Le plan de contrôle : qui est où ?

Pour encapsuler une trame destinée à `10.0.1.4`, `worker1` doit savoir que ce conteneur est sur `192.168.56.113`. Pas de diffusion (*multicast*) sur le réseau physique : les nœuds s'échangent ces informations par un protocole de **commérage** (*gossip*, port **7946**), et Docker inscrit des entrées **statiques** dans la table de l'interface VXLAN :

```bash
sudo nsenter --net=/run/docker/netns/1-2tt90cu1sb bridge fdb show dev vxlan0
docker network inspect appli --format '{{json .Peers}}'      # Sur un manager
```

```
02:42:0a:00:01:08 dst 192.168.56.113 link-netnsid 0 self permanent
02:42:0a:00:01:07 dst 192.168.56.111 link-netnsid 0 self permanent
02:42:0a:00:01:05 dst 192.168.56.111 link-netnsid 0 self permanent
02:42:0a:00:01:04 dst 192.168.56.113 link-netnsid 0 self permanent
[{"Name":"ed08ab76a5dc","IP":"192.168.56.111"},{"Name":"34105fe4e318","IP":"192.168.56.112"},{"Name":"e6855d11aa7f","IP":"192.168.56.113"}]
```

L'adresse MAC d'un conteneur overlay est dérivée de son adresse IP (`02:42:0a:00:01:04` = `10.0.1.4`) ; chaque entrée indique le **nœud** à qui envoyer la trame.

| Port | Trafic | Chiffré ? |
|---|---|---|
| 2377/tcp | Plan de contrôle du cluster (Raft, ordres aux workers) | Oui (TLS mutuel, chapitre 5) |
| 7946/tcp+udp | Commérage : nœuds, emplacement des conteneurs | Oui (clé du cluster) |
| 4789/udp | **Données** des réseaux overlay (VXLAN) | **Non**, sauf `--opt encrypted` |

#### Voir le trafic

Une requête HTTP d'un conteneur de `worker1` vers un service de `worker2`, capturée sur l'interface physique de `worker1` :

```bash
sudo tcpdump -i eth1 -nn -A 'udp port 4789'
```

```
14:57:33.045128 IP 192.168.56.112.60426 > 192.168.56.113.4789: VXLAN, flags [I] (0x08), vni 4099
IP 10.0.1.10.56764 > 10.0.1.7.80: Flags [P.], seq 1:88, ack 1, win 507, length 87: HTTP: GET / HTTP/1.1
..z..GJ.GET / HTTP/1.1
Host: cible-clair
```

Le paquet externe va de nœud à nœud (`192.168.56.112 → .113`, VNI 4099) ; la requête HTTP qu'il transporte est **lisible en clair** par quiconque voit passer le trafic entre les nœuds.

#### Conteneurs autonomes sur un réseau overlay

Un réseau `--attachable` permet à deux conteneurs lancés par `docker run`, sur **deux hôtes différents**, de communiquer par leur nom :

```bash
docker network create -d overlay --attachable partage                     # manager1
docker run -d --name base --network partage nicolaka/netshoot sleep 300   # worker2
docker run --rm --network partage nicolaka/netshoot ping -c2 base         # worker1
```

Le premier `ping` met environ une seconde (`time=1024 ms`) : le réseau est créé sur `worker1` à ce moment-là, et les nœuds échangent leurs informations ; les suivants prennent quelques dixièmes de milliseconde.

C'est utile pour des outils ponctuels (diagnostic, migration de données) ou pour relier des projets Compose de plusieurs hôtes. Pour des applications, préférez des **services**.

> 📌 **À retenir** : un réseau overlay = un VNI VXLAN, un espace de noms par nœud (`br0` + `vxlan0`), des conteneurs avec deux interfaces (overlay + `docker_gwbridge`), un MTU de 1450. Le plan de contrôle est chiffré ; les **données** circulent **en clair** par défaut.

---

### 7.1.2. Chiffrement des réseaux overlay

#### Activer le chiffrement

```bash
docker network create -d overlay --attachable --opt encrypted chiffre
docker network inspect chiffre --format '{{json .Options}}'
```

```
{"com.docker.network.driver.overlay.vxlanid_list":"4100","encrypted":""}
```

Le trafic VXLAN de ce réseau, entre deux nœuds, est alors chiffré par **IPsec** en mode **transport** (protocole **ESP**). Les managers génèrent les clés, les distribuent aux nœuds et les **renouvellent toutes les 12 heures**.

La même requête qu'en [7.1.1](#711-réseaux-overlay), capturée sur `worker1` :

```bash
sudo tcpdump -i eth1 -nn 'host 192.168.56.113 and not port 7946 and not port 2377'
```

```
14:57:36.206500 IP 192.168.56.112 > 192.168.56.113: ESP(spi=0x445a49e4,seq=0x2), length 116
14:57:36.206832 IP 192.168.56.113 > 192.168.56.112: ESP(spi=0xf650b530,seq=0x1), length 116
14:57:36.206955 IP 192.168.56.112 > 192.168.56.113: ESP(spi=0x445a49e4,seq=0x3), length 108
14:57:36.207033 IP 192.168.56.112 > 192.168.56.113: ESP(spi=0x445a49e4,seq=0x4), length 200
```

Plus de VXLAN visible, plus de `GET` : seulement des paquets **ESP** (protocole IP **50**) opaques.

#### Ce que Docker met en place

```bash
sudo ip xfrm state | grep -E '^src|proto|aead'
sudo ip xfrm policy
sudo iptables-save | grep -E '4789'
```

```
src 192.168.56.112 dst 192.168.56.113
	proto esp spi 0x445a49e4 reqid 13681891 mode transport
	aead rfc4106(gcm(aes)) 0x46d30d3ee6128efcd2c084a4adfe8009445a49e4 64
…
src 192.168.56.112/32 dst 192.168.56.113/32 proto udp dport 4789
	dir out priority 0 ptype main
	mark 0xd0c4e3/0xffffffff
	tmpl src 192.168.56.112 dst 192.168.56.113
		proto esp spi 0x445a49e4 reqid 13681891 mode transport
-A OUTPUT -p udp -m owner ! --socket-exists -m udp --dport 4789 -m bpf --bytecode "… 4100 …" -j MARK --set-xmark 0xd0c4e3/0xffffffff
-A INPUT -p udp -m policy --dir in --pol none -m udp --dport 4789 -m bpf --bytecode "… 4100 …" -j DROP
```

| Élément | Rôle |
|---|---|
| États **xfrm** (*security associations*) | Une clé par sens et par paire de nœuds ; algorithme **AES-GCM** |
| Politique **xfrm** | « Le trafic UDP 4789 **marqué** vers `192.168.56.113` passe par ESP » |
| Règle `OUTPUT … MARK` | Marque les paquets VXLAN dont le **VNI** est 4100 (filtre BPF) : seul ce réseau est chiffré |
| Règle `INPUT … DROP` | Refuse le trafic VXLAN **non chiffré** reçu pour ce VNI : impossible d'injecter des trames en clair |

> 💡 Les clés ne sont installées sur un nœud que lorsqu'un conteneur de ce réseau y tourne, et retirées après le dernier (`ip xfrm state` est vide sur un nœud sans conteneur du réseau). Au tout premier échange, le laboratoire a montré un paquet refusé (`ICMP 192.168.56.113 protocol 50 unreachable`) puis une retransmission une seconde plus tard : le temps que l'autre nœud installe ses clés.

#### Le coût

Débit mesuré avec `iperf3` entre `worker1` et `worker2` (laboratoire VirtualBox, 2 processeurs par VM) :

| Chemin | Débit |
|---|---|
| Hôte à hôte (`--network host`) | 6,26 Gbit/s |
| Overlay en clair | 3,36 Gbit/s |
| Overlay **chiffré** | **1,59 Gbit/s** |

L'encapsulation VXLAN divise déjà le débit par deux sur ces VM ; le chiffrement le divise encore par deux, au prix de la **charge processeur** des nœuds. Sur des serveurs récents (instructions AES-NI), l'écart est moindre, mais il existe toujours : mesurez avec votre charge réelle.

#### Quand chiffrer ?

| Situation | Choix |
|---|---|
| Nœuds dans des centres de données ou des zones différents, réseau partagé ou non maîtrisé | `--opt encrypted` |
| Données sensibles (santé, paiement) : exigence réglementaire de chiffrement en transit | `--opt encrypted`, ou TLS dans l'application |
| Réseau privé dédié, trafic volumineux et peu sensible | En clair |
| Besoin d'authentifier **chaque service** (pas seulement chaque nœud) | TLS mutuel dans l'application ou un maillage de services (chapitre 4) |

> ⚠️ Contraintes : les pare-feux entre nœuds doivent laisser passer le protocole IP **50 (ESP)**, et pas seulement le port 4789/udp ; le chiffrement n'est pas pris en charge par les nœuds Windows. Le réseau `ingress` (routing mesh) n'est pas chiffré par défaut ; on peut le recréer chiffré ([7.2.1](#721-routing-mesh-et-ingress)).

> 📌 **À retenir** : `--opt encrypted` = IPsec ESP entre les nœuds, clés gérées et renouvelées par Swarm, trafic en clair refusé pour ce réseau. Le chiffrement protège le **transport entre nœuds** ; entre deux conteneurs du même nœud, le trafic ne sort pas de la machine.

---

### 7.1.3. Drivers macvlan et ipvlan

#### Le principe : les conteneurs sur le réseau local

Avec `bridge` et `overlay`, les conteneurs ont des adresses **privées** et sortent par **NAT** ; on les joint par des ports publiés. Certaines applications ont besoin d'être **directement** sur le réseau de l'entreprise, avec leur propre adresse : logiciel qui s'annonce par diffusion, équipement surveillé par son adresse, application héritée dont les clients sont configurés avec une IP, analyse du trafic réseau…

```
 bridge (NAT)                                 macvlan / ipvlan
 ┌─────────── hôte 192.168.56.111 ───┐        ┌──────────── hôte 192.168.56.111 ──────┐
 │ conteneur 172.17.0.2              │        │ conteneur 192.168.56.201              │
 │      │                            │        │      │  (adresse du réseau local)     │
 │   docker0 ── NAT ── eth1 ─────────┼──LAN   │   eth1 ─────────────────────────────── ┼──LAN
 └───────────────────────────────────┘        └────────────────────────────────────────┘
  Accès : hôte:port publié                     Accès : 192.168.56.201:80, sans -p
```

| | `bridge` | `macvlan` | `ipvlan` L2 | `ipvlan` L3 |
|---|---|---|---|---|
| Adresse du conteneur | Privée (NAT) | Du réseau local | Du réseau local | D'un réseau **routé** dédié |
| Adresse **MAC** | Privée | **Propre** à chaque conteneur | **Celle de l'hôte** | Celle de l'hôte |
| Mode promiscuité de la carte | Non | **Oui** | Non | Non |
| Diffusion (ARP, DHCP, mDNS) | Dans le pont | Oui, sur le LAN | Oui | **Non** |
| Les autres machines doivent… | Rien | Rien | Rien | Avoir une **route** vers le réseau |
| L'hôte joint ses conteneurs | Oui | **Non** (sans relais) | **Non** | **Non** |
| Adresse du client vue par l'application | Conservée (`-p`) | Conservée | Conservée | Conservée |

#### macvlan

Chaque conteneur reçoit une **adresse MAC propre** sur une sous-interface de la carte physique (le parent). Pour le réseau, c'est une machine de plus.

```bash
# manager1 : réseau macvlan sur eth1 (192.168.56.0/24), conteneurs dans 192.168.56.200-207
docker network create -d macvlan \
  --subnet 192.168.56.0/24 --gateway 192.168.56.1 \
  --ip-range 192.168.56.200/29 \
  -o parent=eth1 lan
docker run -d --name mv1 --network lan --ip 192.168.56.201 nginx:1.28-alpine
docker exec mv1 ip addr show eth0 | grep -E 'link/ether|inet '
```

```
    link/ether 32:f4:a6:15:cf:2f brd ff:ff:ff:ff:ff:ff
    inet 192.168.56.201/24 brd 192.168.56.255 scope global eth0
```

```bash
curl -s http://192.168.56.201/ | grep -o '<title>.*'      # Depuis worker1
```

```
<title>Welcome to nginx!</title>
```

`worker1` joint le conteneur à son adresse, sans port publié ni NAT, comme une machine du réseau.

| Option | Rôle |
|---|---|
| `-o parent=eth1` | Carte physique (obligatoire en pratique) |
| `--subnet`, `--gateway` | Ceux du **réseau réel** : la passerelle est le routeur du LAN |
| `--ip-range` | Sous-plage réservée aux conteneurs : à **exclure du DHCP** du réseau, sinon conflits d'adresses |
| `--aux-address` | Adresses du sous-réseau à ne jamais attribuer (équipements existants) |
| `-o parent=eth1.10` | Sous-interface **VLAN 802.1Q** (VLAN 10) : Docker la **crée** si elle n'existe pas, et la supprime avec le réseau |
| `-o macvlan_mode=bridge` | Mode par défaut (les conteneurs du même parent communiquent entre eux) |

> ⚠️ **Mode promiscuité.** La carte de l'hôte doit accepter des trames destinées à **d'autres** adresses MAC que la sienne. Sur un serveur physique, c'est automatique. Dans une VM, l'hyperviseur doit l'autoriser : sans cela, l'ARP fonctionne (diffusion) mais **aucune** trame unicast n'arrive au conteneur. Sur le laboratoire, il a fallu les deux réglages : `--nicpromisc2 allow-all` côté VirtualBox (`Vagrantfile`) **et** `ip link set eth1 promisc on` dans chaque VM (fait par le provisionnement). Les clouds publics (AWS, Azure, GCP) **n'autorisent pas** les adresses MAC inconnues : macvlan n'y fonctionne pas, ipvlan L2 non plus en pratique ; utilisez ipvlan L3 avec des routes du cloud, ou restez sur bridge/overlay.

#### Le piège : l'hôte ne joint pas ses propres conteneurs macvlan

```bash
curl -s -m 3 http://192.168.56.201/ || echo "échec hôte -> conteneur"   # Sur manager1
docker exec mv1 ping -c1 -W2 192.168.56.111 || echo "conteneur -> hôte KO"
```

```
échec hôte -> conteneur
conteneur -> hôte KO
```

C'est voulu par le noyau : le trafic entre l'interface parente et ses sous-interfaces macvlan n'est pas transmis. Solution : une interface **relais** macvlan sur l'hôte, avec une route vers la plage des conteneurs :

```bash
sudo ip link add mv-hote link eth1 type macvlan mode bridge   # Interface macvlan de l'hôte
sudo ip addr add 192.168.56.199/32 dev mv-hote                # Une adresse libre du LAN
sudo ip link set mv-hote up
sudo ip route add 192.168.56.200/29 dev mv-hote               # Les conteneurs, par le relais
curl -s http://192.168.56.201/ | grep -o '<title>.*'
```

```
<title>Welcome to nginx!</title>
```

> ⚠️ Cette configuration est perdue au redémarrage : en production, déclarez-la dans la configuration réseau de l'hôte (`systemd-networkd`, `/etc/network/interfaces`).

Une seule plage par parent : un deuxième réseau macvlan sur `eth1` avec le même sous-réseau est refusé (`Pool overlaps with other one on this address space`).

#### ipvlan L2 : sans adresse MAC supplémentaire

Avec **ipvlan**, les conteneurs partagent l'adresse MAC du parent ; le noyau les distingue par leur **adresse IP**. Plus besoin du mode promiscuité :

```bash
# worker1 (dont eth1 n'est PAS en mode promiscuité pour ce test)
docker network create -d ipvlan --subnet 192.168.56.0/24 --gateway 192.168.56.1 \
  --ip-range 192.168.56.208/29 -o parent=eth1 -o ipvlan_mode=l2 lan-ipvlan
docker run -d --name iv1 --network lan-ipvlan --ip 192.168.56.209 nginx:1.28-alpine
docker exec iv1 ip addr show eth0 | grep -E 'link/ether|inet '
ip link show eth1 | grep ether
```

```
    link/ether 08:00:27:2b:68:f5 brd ff:ff:ff:ff:ff:ff
    inet 192.168.56.209/24 brd 192.168.56.255 scope global eth0
    link/ether 08:00:27:2b:68:f5 brd ff:ff:ff:ff:ff:ff
```

Depuis `worker2`, la page répond, et la table ARP associe `192.168.56.209` à la MAC de `worker1` :

```
<title>Welcome to nginx!</title>
192.168.56.209 dev eth1 lladdr 08:00:27:2b:68:f5 REACHABLE
```

> ⚠️ Plusieurs adresses IP derrière une même MAC : un serveur **DHCP** qui identifie les clients par leur MAC ne peut pas leur attribuer d'adresses différentes ; certains équipements de sécurité (protection contre l'usurpation ARP) peuvent aussi s'en inquiéter. L'hôte ne joint pas non plus ses conteneurs ipvlan.

#### ipvlan L3 : un réseau routé

En mode **L3**, l'hôte se comporte comme un **routeur** pour un sous-réseau qui n'existe pas sur le LAN. Pas d'ARP ni de diffusion, pas de passerelle (route par défaut vers l'interface) :

```bash
# worker1
docker network create -d ipvlan --subnet 10.50.1.0/24 -o parent=eth1 -o ipvlan_mode=l3 routee
docker run -d --name l3 --network routee nginx:1.28-alpine
docker exec l3 ip route
```

```
default dev eth0 scope link
10.50.1.0/24 dev eth0 scope link  src 10.50.1.1
```

Les autres machines doivent savoir que `10.50.1.0/24` est derrière `worker1` (en production : une route sur le routeur du réseau, ou une annonce BGP) :

```bash
# worker2
curl -s -m 3 http://10.50.1.1/ >/dev/null || echo "sans route : KO"
sudo ip route add 10.50.1.0/24 via 192.168.56.112
curl -s http://10.50.1.1/ | grep -o '<title>.*'
```

```
sans route : KO
<title>Welcome to nginx!</title>
```

Le journal de nginx montre l'**adresse réelle** du client, sans NAT :

```
192.168.56.113 - - [20/Oct/2026:15:04:46 +0000] "GET / HTTP/1.1" 200 615 "-" "curl/8.14.1" "-"
```

> 💡 Sans routeur qui connaît `10.50.1.0/24`, le conteneur n'a **pas d'accès à Internet** (aucun NAT n'est fait) : sur le laboratoire, `wget` vers `deb.debian.org` expire.

#### macvlan et ipvlan dans Swarm

Les adresses dépendent de chaque hôte (plages distinctes, parent parfois différent) : on crée d'abord, **sur chaque nœud**, un réseau de **configuration** seule, puis, sur un manager, le réseau de portée `swarm` qui s'en sert :

```bash
# Sur chaque nœud : sa propre plage (worker1 : .216/29, worker2 : .224/29, manager1 : .232/29)
docker network create --config-only --subnet 192.168.56.0/24 --gateway 192.168.56.1 \
  --ip-range 192.168.56.216/29 -o parent=eth1 lan-conf
# Sur manager1
docker network create -d macvlan --scope swarm --config-from lan-conf lan-swarm
docker service create -d --name direct --network lan-swarm --replicas 3 --replicas-max-per-node 1 traefik/whoami:v1.12
```

Chaque tâche prend une adresse dans la plage **de son nœud** (`192.168.56.216` sur `worker1`, `.224` sur `worker2`, `.232` sur `manager1`) et répond à cette adresse depuis les autres machines. Il n'y a ni VIP ni routing mesh : les clients visent les adresses des tâches.

| Utiliser macvlan / ipvlan | Éviter |
|---|---|
| Application qui doit avoir une adresse du LAN, recevoir des diffusions, être vue comme une machine | Applications web ordinaires : un port publié ou un reverse proxy suffit |
| Équipements réseau virtualisés, sondes, supervision par adresse | Clouds publics (MAC inconnues bloquées) |
| Performance : pas de pont ni de NAT | Quand l'hôte doit joindre ses conteneurs sans configuration supplémentaire |

> 📌 **À retenir** : macvlan = une MAC par conteneur (mode promiscuité nécessaire) ; ipvlan L2 = la MAC de l'hôte ; ipvlan L3 = un sous-réseau routé (routes nécessaires sur les autres machines). Dans les trois cas, pas de NAT, l'adresse du client est conservée, et l'**hôte ne joint pas ses propres conteneurs** sans relais.

---

### 7.1.4. Plages d'adresses et sous-réseaux personnalisés

#### Choisir l'adressage d'un réseau

```bash
docker network create --subnet 172.30.0.0/24 --ip-range 172.30.0.128/25 \
  --gateway 172.30.0.254 --aux-address imprimante=172.30.0.10 plan
docker network inspect plan --format '{{json .IPAM.Config}}'
docker run --rm --network plan alpine:3.22 ip -4 -o addr show eth0          # Adresse automatique
docker run --rm --network plan --ip 172.30.0.20 alpine:3.22 ip -4 -o addr show eth0   # Adresse fixe
```

```
[{"Subnet":"172.30.0.0/24","IPRange":"172.30.0.128/25","Gateway":"172.30.0.254","AuxiliaryAddresses":{"imprimante":"172.30.0.10"}}]
2: eth0    inet 172.30.0.128/24 brd 172.30.0.255 scope global eth0
2: eth0    inet 172.30.0.20/24 brd 172.30.0.255 scope global eth0
```

| Option | Rôle |
|---|---|
| `--subnet` | Sous-réseau du réseau (plusieurs possibles, IPv4 et IPv6) |
| `--ip-range` | Sous-plage dans laquelle Docker choisit les adresses **automatiques** |
| `--gateway` | Adresse de la passerelle (par défaut, la première du sous-réseau) |
| `--aux-address nom=IP` | Adresse **réservée**, jamais attribuée |
| `docker run --ip` / `--ip6` | Adresse **fixe** d'un conteneur, dans le sous-réseau (hors `--ip-range` de préférence, pour éviter qu'un conteneur automatique la prenne) |

Les erreurs, toutes explicites :

| Commande | Message |
|---|---|
| `--ip 172.30.0.10` (adresse réservée) | `Address already in use` |
| `--ip 172.30.1.5` (hors sous-réseau) | `no configured subnet contains IP address 172.30.1.5` |
| `--ip 172.17.0.50` sur le bridge par défaut | `user-specified IP address is supported on user-defined networks only` |

> 💡 Dans un fichier Compose : `networks: plan: ipam: config: [{subnet: …, ip_range: …, gateway: …}]`, et `ipv4_address:` sous le service. Une adresse fixe ne s'applique pas à un **service** Swarm (plusieurs répliques) : on passe par le nom DNS.

#### Les plages par défaut du daemon

Sans `--subnet`, le daemon prend le prochain sous-réseau libre dans ses **plages par défaut** (`172.17.0.0/16` pour `docker0`, puis `172.18.0.0/16`, `172.19.0.0/16`… et `192.168.0.0/16` découpé en `/20`). Si elles chevauchent un réseau de l'entreprise (un VPN en `172.20.0.0/16`, par exemple), les machines de ce réseau deviennent **injoignables** depuis l'hôte. On les change dans `/etc/docker/daemon.json` :

```json
{
  "bip": "10.99.0.1/24",
  "default-address-pools": [
    { "base": "10.100.0.0/16", "size": 24 }
  ]
}
```

| Clé | Effet |
|---|---|
| `bip` | Adresse et masque du pont **`docker0`** (réseau `bridge` par défaut) |
| `default-address-pools` | Plages des réseaux créés **sans** `--subnet` : `base` découpée en sous-réseaux de taille `size` (ici 256 réseaux `/24`) |

Sur `worker1`, après `sudo systemctl restart docker` :

```
docker0          DOWN           10.99.0.1/24
a 10.100.0.0/24
b 10.100.1.0/24
```

> ⚠️ **Revenir en arrière.** Retirer `bip` de `daemon.json` et redémarrer **ne rétablit pas** `172.17.0.0/16` : Docker conserve l'adresse du pont qu'il a enregistrée (`docker network inspect bridge` affiche toujours `10.99.0.0/24`, même après suppression de `docker0`). Il faut remettre explicitement `"bip": "172.17.0.1/16"`, redémarrer, puis retirer la clé. Les réseaux **existants** gardent aussi leur adresse : les plages ne s'appliquent qu'aux **nouveaux** réseaux.

> ⚠️ Plusieurs `systemctl restart docker` en moins d'une minute déclenchent la protection de systemd : `start of the service was attempted too often`. Débloquez avec `sudo systemctl reset-failed docker.service docker.socket`.

#### Les plages d'un cluster Swarm

Les réseaux overlay sont attribués par les **managers**, dans une plage du cluster : par défaut `10.0.0.0/8`, découpée en `/24` (`ingress` reçoit `10.0.0.0/24`, puis `10.0.1.0/24`, `10.0.2.0/24`…). Elle se choisit **à l'initialisation**, et ne peut plus être changée ensuite :

```bash
docker swarm init --advertise-addr 192.168.56.111 \
  --default-addr-pool 10.20.0.0/16 --default-addr-pool-mask-length 26 \
  --data-path-port 4790
docker info --format '{{json .Swarm.Cluster.DefaultAddrPool}} {{.Swarm.Cluster.SubnetSize}} {{.Swarm.Cluster.DataPathPort}}'
docker network create -d overlay x && docker network inspect x --format '{{(index .IPAM.Config 0).Subnet}}'
```

```
["10.20.0.0/16"] 26 4790
10.20.0.64/26
```

| Option de `docker swarm init` | Effet |
|---|---|
| `--default-addr-pool` | Plage(s) des réseaux overlay (option répétable) |
| `--default-addr-pool-mask-length` | Taille de chaque réseau (`/26` = 64 adresses, dont 62 utilisables) |
| `--data-path-port` | Port UDP du VXLAN à la place de 4789 (réseau qui bloque ou utilise déjà 4789) |

> ⚠️ Chaque tâche, chaque VIP de service et chaque nœud (adresse de l'espace de noms `lb_`) consomment une adresse du réseau overlay. Un `/26` est vite plein : un service de 70 répliques ne tient pas dans un `/26`. Dimensionnez avec de la marge, ou donnez un `--subnet` plus large aux réseaux des gros services.

#### Les conflits d'adresses : un cas réel sur le laboratoire

La plage par défaut `10.0.0.0/8` est aussi celle de beaucoup de réseaux d'entreprise. Sur le laboratoire, la carte NAT de VirtualBox utilise `10.0.2.0/24` (passerelle `10.0.2.2`, DNS `10.0.2.3`) ; or le **troisième** réseau overlay reçoit justement `10.0.2.0/24` :

```bash
docker network create -d overlay --attachable n1    # 10.0.1.0/24
docker network create -d overlay --attachable n2    # 10.0.2.0/24 : celui de la carte NAT !
docker run --rm --network n1 nicolaka/netshoot dig +short +time=2 +tries=1 @10.0.2.3 debian.org A
docker run --rm --network n2 nicolaka/netshoot dig +short +time=2 +tries=1 @10.0.2.3 debian.org A
```

```
151.101.2.132
151.101.66.132
…
;; communications error to 10.0.2.3#53: timed out
;; no servers could be reached
```

Depuis `n2`, `10.0.2.3` est une adresse **du réseau overlay** : la requête ne quitte jamais le cluster. Un serveur de l'entreprise dans une plage identique serait de même injoignable pour les conteneurs de ce réseau.

Docker ne vérifie pas non plus les sous-réseaux choisis à la main : un overlay (et même un bridge) en `192.168.56.0/24` est accepté sans avertissement, et ses conteneurs ne joignent plus `worker2` (`192.168.56.113`).

> 📌 **À retenir** : avant de déployer, faites l'inventaire des réseaux de l'entreprise (y compris les VPN) et choisissez des plages Docker qui ne les chevauchent pas : `default-address-pools` dans `daemon.json` sur chaque hôte, `--default-addr-pool` à l'initialisation du cluster.

#### IPv6

```bash
docker network create --ipv6 v6                         # IPv4 + IPv6
docker network inspect v6 --format '{{json .IPAM.Config}}'
docker network create --ipv6 --ipv4=false v6seul         # IPv6 seulement
```

```
[{"Subnet":"172.19.0.0/16","Gateway":"172.19.0.1"},{"Subnet":"fd89:566d:7d0b::/64","Gateway":"fd89:566d:7d0b::1"}]
```

Sans `--subnet` IPv6, Docker attribue un sous-réseau **ULA** (`fd00::/8`, adresses privées IPv6) choisi au hasard. Pour que les conteneurs soient joignables depuis l'extérieur en IPv6, il faut un préfixe **routé** vers l'hôte (fourni par l'hébergeur) et le passer en `--subnet`.

> 💡 **Ce qui a changé avec Docker 29** : le daemon sait gérer son pare-feu avec **nftables** à la place d'iptables (`"firewall-backend": "nftables"` dans `daemon.json`, fonction encore expérimentale) ; `docker info` affiche la ligne `Firewall Backend: iptables`. Les réseaux IPv6 sans `--subnet` (sous-réseau ULA automatique) et les réseaux IPv6 seulement (`--ipv4=false`) sont arrivés dans les versions 27 et 28. Avec les versions plus anciennes, `--ipv6` exigeait un `--subnet` IPv6 et tout réseau avait une adresse IPv4.

---

## 7.2. Load balancing

### 7.2.1. Routing mesh et ingress

#### Le chemin d'une requête

Partie 1, chapitre 10 : un port publié par un service répond sur **tous** les nœuds, même ceux qui n'exécutent aucune tâche. Voyons comment. Service de deux répliques, uniquement sur les workers, publié en `8080` :

```bash
docker service create -d --name whoami --replicas 2 --constraint node.role==worker -p 8080:80 traefik/whoami:v1.12
curl -s localhost:8080 | grep -E '^Hostname|^IP: 10|^RemoteAddr'      # Sur manager1, sans tâche
```

```
Hostname: d1adad1d04e1
IP: 10.0.0.7
RemoteAddr: 10.0.0.2:59724
```

```
 Client ──▶ manager1:8080
              │ 1. iptables (nat, chaîne DOCKER) : DNAT vers 172.18.0.2:8080
              ▼
            docker_gwbridge ──▶ espace de noms « ingress_sbox » (172.18.0.2 / 10.0.0.2)
              │ 2. iptables (mangle) : marque 0x11a sur le port 8080
              │ 3. IPVS : marque 282 → tourniquet entre 10.0.0.6 et 10.0.0.7
              │ 4. SNAT : source = 10.0.0.2
              ▼
            réseau overlay « ingress » (VXLAN) ──▶ tâche sur worker1 ou worker2 (:80)
```

Chaque étape s'observe sur le nœud :

```bash
sudo iptables-save -t nat | grep 8080
sudo nsenter --net=/run/docker/netns/ingress_sbox iptables -t mangle -S | grep MARK
sudo nsenter --net=/run/docker/netns/ingress_sbox ipvsadm -ln
sudo nsenter --net=/run/docker/netns/ingress_sbox iptables -t nat -S POSTROUTING
```

```
-A DOCKER ! -i docker_gwbridge -p tcp -m tcp --dport 8080 -j DNAT --to-destination 172.18.0.2:8080
-A PREROUTING -p tcp -m tcp --dport 8080 -j MARK --set-xmark 0x11a/0xffffffff
-A INPUT -d 10.0.0.5/32 -j MARK --set-xmark 0x11a/0xffffffff
IP Virtual Server version 1.2.1 (size=4096)
Prot LocalAddress:Port Scheduler Flags
  -> RemoteAddress:Port           Forward Weight ActiveConn InActConn
FWM  282 rr
  -> 10.0.0.6:0                   Masq    1      0          2
  -> 10.0.0.7:0                   Masq    1      0          2
-A POSTROUTING -d 10.0.0.0/24 -m ipvs --ipvs -j SNAT --to-source 10.0.0.2
```

| Composant | Rôle |
|---|---|
| **Réseau `ingress`** | Overlay spécial (`10.0.0.0/24`, VNI 4096), créé à l'initialisation ; toutes les tâches d'un service qui publie un port y sont connectées |
| **`ingress_sbox`** | Espace de noms présent sur **chaque** nœud, branché sur `docker_gwbridge` (`172.18.0.2`) et sur `ingress` (`10.0.0.2`) |
| **IPVS** (*IP Virtual Server*) | Répartiteur de charge du noyau Linux (couche 4) : algorithme **rr** (tourniquet) entre les tâches **saines** |
| **Marque** (*fwmark*) `0x11a` = 282 | Identifie le service ; la même marque sert pour la VIP du service (`10.0.0.5`) |
| **SNAT** | La source devient `10.0.0.2` (ou l'adresse `ingress` du nœud d'entrée) : la réponse revient par le même chemin |

> 💡 **Ce qui a changé** : les articles plus anciens montrent ces règles dans des chaînes dédiées `DOCKER-INGRESS` (tables `nat` et `filter`). Sur Docker 29, la règle DNAT est dans la chaîne `DOCKER` ; la logique (DNAT → `ingress_sbox` → IPVS) est la même.

#### La répartition se fait par connexion

IPVS choisit une tâche à l'ouverture de la **connexion TCP**, puis toute la connexion va à cette tâche :

```bash
for i in 1 2 3 4; do curl -s localhost:8080 | grep Hostname; done          # 4 connexions
curl -s localhost:8080 localhost:8080 localhost:8080 localhost:8080 | grep Hostname   # 1 connexion réutilisée
```

```
Hostname: d1adad1d04e1
Hostname: c3d69b5100e2
Hostname: d1adad1d04e1
Hostname: c3d69b5100e2

Hostname: c3d69b5100e2
Hostname: c3d69b5100e2
Hostname: c3d69b5100e2
Hostname: c3d69b5100e2
```

> ⚠️ Un client qui garde ses connexions ouvertes (*keep-alive* HTTP, HTTP/2, gRPC, pool de connexions d'un ORM) reste sur **la même tâche**. Après une mise à l'échelle, les nouvelles tâches ne reçoivent rien tant que les clients ne rouvrent pas de connexions. Pour une répartition **par requête**, il faut un répartiteur de couche 7 : un reverse proxy ([7.2.3](#723-reverse-proxy-traefik-nginx)).

#### L'adresse du client est perdue

`RemoteAddr: 10.0.0.2` : l'application voit l'adresse du routing mesh, jamais celle du client (`192.168.56.113` dans le test depuis `worker2`). Journaux d'accès, limitation de débit, géolocalisation, listes d'adresses autorisées : tout est faussé.

#### Le mode `host` : publier sur le nœud de la tâche

```bash
docker service create -d --name direct --replicas 2 --constraint node.role==worker \
  --publish mode=host,target=80,published=8081 traefik/whoami:v1.12
for ip in 111 112 113; do echo "192.168.56.$ip:8081 -> $(curl -s -m2 http://192.168.56.$ip:8081/ | grep -E '^Hostname|^RemoteAddr' | tr '\n' ' ')"; done
```

```
192.168.56.111:8081 ->
192.168.56.112:8081 -> Hostname: 7a527d833381 RemoteAddr: 192.168.56.111:36294
192.168.56.113:8081 -> Hostname: 9919a2aa9270 RemoteAddr: 192.168.56.111:34868
```

| | `mode: ingress` (défaut) | `mode: host` |
|---|---|---|
| Nœuds qui répondent | **Tous** | Seulement ceux qui exécutent une tâche |
| Répartition | IPVS, entre toutes les tâches du cluster | Aucune : la tâche locale |
| Adresse du client | **Perdue** (SNAT) | **Conservée** |
| Tâches par nœud | Illimité | **Une** par port publié et par nœud |
| Mécanisme | `ingress_sbox` + IPVS + overlay `ingress` | Simple DNAT local vers le conteneur (comme `docker run -p`) |
| Usage | Services ordinaires | Reverse proxy en entrée du cluster, services qui ont besoin de l'adresse du client |

Une troisième réplique ne trouve pas de place (deux workers, contrainte `node.role==worker`) :

```
direct.3 Pending 19 seconds ago "no suitable node (host-mode port already in use on 2 nodes; scheduling constraints not satisfied on 1 node)"
```

> 💡 Le mode `host` se combine bien avec le mode **global** (une tâche par nœud) ou `max_replicas_per_node: 1` (chapitre 6). Dans un fichier Compose, il faut la syntaxe longue : `ports: [{target: 80, published: 8081, mode: host}]`.

#### Ajouter, retirer un port

```bash
docker service update --publish-add 8080:80 pub     # Ajouter
docker service update --publish-rm 80 pub           # Retirer : par le port CIBLE (80), pas le port publié
```

`--publish-rm 8080` ne retire rien, sans message d'erreur : l'option attend le port **cible**.

#### Filtrer l'accès au routing mesh

Le trafic publié est redirigé **avant** les règles `INPUT` de l'hôte : un pare-feu classique (`ufw`, `INPUT`) ne le filtre pas (partie 1, chapitre 7). On le filtre dans la chaîne **`DOCKER-USER`**, en testant le port **d'origine** (après le DNAT, la destination a changé) :

```bash
# Sur manager1 : refuser le port 8080 à worker2
sudo iptables -I DOCKER-USER -i eth1 -s 192.168.56.113 -p tcp -m conntrack --ctorigdstport 8080 -j DROP
```

```
worker1 -> manager1:8080 : 200
worker2 -> manager1:8080 : 000      (refusé)
worker2 -> worker1:8080 : 200       (worker1 n'a pas la règle)
```

> ⚠️ Avec le routing mesh, **chaque nœud** est une porte d'entrée : une règle de filtrage doit être posée sur **tous** les nœuds (et y être rendue persistante). Mieux : ne publier que ce qui doit l'être, et placer un pare-feu ou un répartiteur externe devant le cluster.

#### Personnaliser le réseau `ingress`

Le sous-réseau de `ingress` peut entrer en conflit avec le réseau de l'entreprise, ou on peut vouloir le chiffrer. On le **recrée**, à condition qu'**aucun service** ne publie de port :

```bash
docker network rm ingress
```

```
Error response from daemon: rpc error: code = FailedPrecondition desc = ingress network cannot be removed because service mh488widknj7aaktqzdsspext depends on it
```

```bash
docker service rm pub                         # Plus aucun service publié
docker network rm ingress                     # Confirmation demandée
docker network create -d overlay --ingress --subnet 10.255.0.0/24 --opt encrypted ingress-chiffre
```

Les services publiés ensuite passent par le nouveau réseau (`IP: 10.255.0.3`, `RemoteAddr: 10.255.0.6`). Un seul réseau `--ingress` peut exister (`ingress network (…) is already present`).

> ⚠️ Sur le laboratoire, après une suppression puis une recréation de `ingress`, `manager1` s'est retrouvé **sans** espace de noms `ingress_sbox` : le port publié ne répondait plus sur ce nœud (mais répondait sur les workers). Un `sudo systemctl restart docker` sur `manager1` l'a rétabli. Après toute recréation, testez le port publié **sur chaque nœud**. Le message d'avertissement de `docker network rm ingress` le rappelle : tous les nœuds doivent avoir la même version de Docker.

> 📌 **À retenir** : routing mesh = DNAT vers `ingress_sbox`, IPVS en tourniquet **par connexion**, SNAT (adresse du client perdue). Le mode `host` conserve l'adresse du client mais ne répond que sur les nœuds qui ont une tâche, une par nœud. Filtrage : `DOCKER-USER` + `--ctorigdstport`, sur chaque nœud.

---

### 7.2.2. VIP vs DNS round-robin

À l'intérieur du cluster, un conteneur joint un service par son **nom**. Ce que renvoie le DNS de Docker (`127.0.0.11`) dépend du **mode de point d'accès** (*endpoint mode*) du service.

```bash
docker network create -d overlay --attachable interne
docker service create -d --name api   --replicas 3 --network interne traefik/whoami:v1.12
docker service create -d --name apirr --replicas 3 --network interne --endpoint-mode dnsrr traefik/whoami:v1.12
docker run -d --name client --network interne nicolaka/netshoot sleep infinity
docker exec client sh -c 'dig +short api; echo --; dig +short tasks.api; echo --; dig +short apirr'
```

```
10.0.1.2
--
10.0.1.4
10.0.1.3
10.0.1.5
--
10.0.1.9
10.0.1.11
10.0.1.10
```

#### VIP (par défaut)

Le nom `api` renvoie **une** adresse virtuelle (`10.0.1.2`), fixe pendant toute la vie du service (`docker service inspect api --format '{{json .Endpoint.VirtualIPs}}'`). Les connexions vers cette adresse sont réparties par **IPVS**, dans l'espace de noms `lb_<réseau>` du nœud du client :

```bash
sudo nsenter --net=/run/docker/netns/lb_tz8z7hlqk ipvsadm -ln
sudo nsenter --net=/run/docker/netns/lb_tz8z7hlqk ip -br a
```

```
FWM  283 rr
  -> 10.0.1.3:0                   Masq    1      0          2
  -> 10.0.1.4:0                   Masq    1      0          2
  -> 10.0.1.5:0                   Masq    1      0          2
lo               UNKNOWN        127.0.0.1/8 ::1/128
eth0@if2825      UP             10.0.1.6/24 10.0.1.2/32
```

Six requêtes : deux par tâche, en tourniquet. Quand une tâche disparaît ou devient malade, IPVS la retire : le client n'a rien à savoir.

#### DNS à tourniquet (`dnsrr`)

Le nom `apirr` renvoie **les adresses des tâches** ; c'est le **client** qui choisit (en général la première, l'ordre variant d'une réponse à l'autre). Six requêtes avec `curl` : lors d'un essai, trois sur une tâche, trois sur une autre et aucune sur la troisième ; lors d'un autre, deux sur chacune. La répartition dépend entièrement du client et du hasard de l'ordre des réponses.

> 💡 `tasks.<service>` renvoie toujours les adresses des tâches, quel que soit le mode : c'est ce qu'utilisent les logiciels en grappe pour découvrir leurs pairs (Elasticsearch, RabbitMQ, Consul…).

Le DNS de Docker annonce une durée de validité (TTL) de **600 secondes** :

```
;; ANSWER SECTION:
apirr.			600	IN	A	10.0.1.10
apirr.			600	IN	A	10.0.1.9
apirr.			600	IN	A	10.0.1.11
```

Un client qui respecte ce TTL peut garder pendant **10 minutes** des adresses de tâches qui n'existent plus.

#### Le piège : les clients qui résolvent une seule fois

nginx résout les noms de `proxy_pass` **au démarrage**, puis ne les relit plus. Deux reverse proxy (stack `~/demos/avance/07/nginx/`) : `statique` (résolution au démarrage) vers `api` (VIP) et `apirr` (dnsrr) ; `dynamique` vers `apirr` avec une résolution à chaque requête. Puis on remplace **toutes** les tâches (`docker service update --force`), ce qui change leurs adresses :

| Chemin | Avant | Après remplacement des tâches |
|---|---|---|
| `statique` → `api` (VIP) | 2 / 2 / 2 | 6 × **200** : la VIP n'a pas changé |
| `statique` → `apirr` (dnsrr) | 2 / 2 / 2 | **Délai dépassé** : nginx vise les anciennes adresses (`upstream timed out … while connecting to upstream`) |
| `dynamique` → `apirr` (dnsrr) | 2 / 3 / 1 | 6 × **200** : nouvelle résolution toutes les 5 s |

La configuration `dynamique` :

```nginx
server {
    listen 80;
    resolver 127.0.0.11 valid=5s ipv6=off;   # DNS de Docker, réponse gardée 5 s au plus
    set $amont http://apirr;                 # Une variable : résolution à l'exécution
    location /rr/ {
        rewrite ^/rr/(.*)$ /$1 break;
        proxy_pass $amont;
    }
}
```

#### Comparaison

| | VIP (`endpoint_mode: vip`) | DNS à tourniquet (`endpoint_mode: dnsrr`) |
|---|---|---|
| Réponse DNS | Une adresse virtuelle, stable | Les adresses des tâches, changeantes |
| Qui répartit ? | IPVS (noyau), par connexion | Le client |
| Tâche disparue ou malade | Retirée aussitôt | Reste dans les caches des clients (TTL 600 s) |
| Port publié en `ingress` | Oui | **Non** : `port published with ingress mode can't be used with dnsrr mode` ; seulement `mode: host` |
| Limites | Connexions longues collées à une tâche ; une couche de NAT | Dépend du comportement DNS de chaque client |
| Usage | **Cas général** | Répartiteur propre devant le service (HAProxy, proxy qui résout lui-même), logiciels qui veulent voir chaque instance, contournement d'un problème d'IPVS |

> 📌 **À retenir** : gardez la **VIP** sauf raison précise. Avec `dnsrr`, assurez-vous que les clients **re-résolvent** souvent le nom (`resolver … valid=` pour nginx).

---

### 7.2.3. Reverse proxy (Traefik, Nginx)

#### Pourquoi un reverse proxy devant le cluster ?

Le routing mesh répartit des **connexions TCP** sur un **port**. Une plateforme web a besoin de plus :

| Besoin | Routing mesh | Reverse proxy (couche 7) |
|---|---|---|
| Plusieurs sites sur le port 80/443, choisis par **nom de domaine** ou **chemin** | ❌ Un port = un service | ✅ `Host(…)`, `PathPrefix(…)` |
| **TLS** (certificats, Let's Encrypt) en un seul endroit | ❌ | ✅ |
| Répartition **par requête**, nouvelles tentatives, affinité de session | ❌ Par connexion | ✅ |
| Adresse du client transmise à l'application | ❌ | ✅ En-têtes `X-Forwarded-For`, `X-Real-Ip` |
| Journaux d'accès centralisés, limitation de débit, authentification | ❌ | ✅ (*middlewares*) |

Architecture type : le proxy publie 80/443 en **mode host** sur des nœuds d'entrée (adresse du client conservée), et joint les services par un réseau overlay **commun** `proxy`. Seul le proxy publie des ports.

```
 Clients ──▶ manager1:80 (mode host) ──▶ Traefik ──▶ overlay « proxy » ──▶ whoami.1 / .2 / .3
                                            │                         └─▶ web.1 / web.2
                                            └── API Swarm (socket) : découvre services et labels
```

#### Traefik : configuration par labels

**Traefik** lit l'API de Swarm et se configure à partir des **labels** des services : ajouter un service avec les bons labels suffit à le publier, sans toucher au proxy. Le fichier `~/demos/avance/07/traefik/stack.yaml` :

```yaml
services:
  traefik:
    image: traefik:v3.7
    command:
      - --providers.swarm.endpoint=unix:///var/run/docker.sock
      - --providers.swarm.exposedByDefault=false   # Seuls les services avec traefik.enable=true
      - --providers.swarm.network=proxy            # Réseau utilisé pour joindre les services
      - --entrypoints.web.address=:80
      - --api.dashboard=true
      - --api.insecure=true                        # Tableau de bord sur :8080 (laboratoire seulement)
      - --accesslog=true
    ports:
      - target: 80                    # Mode host : l'adresse du client est conservée
        published: 80
        mode: host
      - target: 8080
        published: 8088
        mode: host
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
    networks: [proxy]
    deploy:
      placement:
        constraints: [node.role == manager]   # L'API Swarm n'est disponible que sur un manager

  whoami:
    image: traefik/whoami:v1.12
    networks: [proxy]
    deploy:
      replicas: 3
      labels:                         # Labels du SERVICE (deploy.labels), pas des conteneurs
        traefik.enable: "true"
        traefik.http.routers.whoami.rule: Host(`whoami.formation.lab`)
        traefik.http.routers.whoami.entrypoints: web
        traefik.http.services.whoami.loadbalancer.server.port: "80"

  web:
    image: formation/web:1
    networks: [proxy]
    deploy:
      replicas: 2
      labels:
        traefik.enable: "true"
        traefik.http.routers.web.rule: Host(`web.formation.lab`) || PathPrefix(`/web`)
        traefik.http.routers.web.entrypoints: web
        traefik.http.routers.web.middlewares: web-prefixe
        traefik.http.middlewares.web-prefixe.stripprefix.prefixes: /web
        traefik.http.services.web.loadbalancer.server.port: "80"
        traefik.http.services.web.loadbalancer.sticky.cookie.name: affinite   # Affinité de session

networks:
  proxy:
    driver: overlay
    name: proxy
```

| Notion Traefik | Rôle | Label |
|---|---|---|
| **Point d'entrée** (*entrypoint*) | Port d'écoute du proxy | `--entrypoints.web.address=:80` |
| **Routeur** (*router*) | Règle de correspondance des requêtes | `traefik.http.routers.<nom>.rule` |
| **Middleware** | Transformation de la requête (préfixe, en-têtes, authentification, limite de débit…) | `traefik.http.middlewares.<nom>.<type>…` |
| **Service** | Destination : les tâches et le port | `traefik.http.services.<nom>.loadbalancer.server.port` |

> ⚠️ En Swarm, les labels se placent sous **`deploy.labels`** (labels du service). Des `labels:` au niveau du service (labels des conteneurs) sont ignorés par le fournisseur Swarm de Traefik. Le port doit être indiqué : Traefik ne peut pas le deviner.

```bash
cd ~/demos/avance/07
docker stack deploy -c traefik/stack.yaml rp
./compter.sh 6 localhost -H 'Host: whoami.formation.lab'      # Par nom de domaine
./compter.sh 4 localhost/web/                                  # Par chemin
curl -s -i -H 'Host: autre.formation.lab' localhost | head -1  # Aucun routeur
```

```
      2 111cfb821f55
      2 c4834a1c147b
      2 ffd93bc6d1f9
      2 179adafd5a8c
      2 58896d19ed20
HTTP/1.1 404 Not Found
```

> 💡 `compter.sh N URL [options de curl]` (fourni dans `~/demos/avance/07/`) envoie N requêtes et compte les conteneurs qui ont répondu.

Traefik répartit **chaque requête** (pas chaque connexion). Il transmet l'adresse du client dans `X-Forwarded-For` : depuis `worker2`, `whoami` affiche `X-Forwarded-For: 192.168.56.113`. Depuis `manager1` lui-même, on voit `172.18.0.1` (la passerelle de `docker_gwbridge`).

**Affinité de session** : le service `web` a un cookie `affinite` ; un client qui le renvoie retombe toujours sur la même tâche (`web v1 sur 133de3409fbc` trois fois de suite). Utile pour une application qui garde des sessions en mémoire… ce qu'une application **sans état** (chapitre 4) évite.

L'API du tableau de bord (`http://192.168.56.111:8088/`) montre ce que Traefik a découvert :

```bash
curl -s localhost:8088/api/http/services | jq -r '.[] | "\(.name) \(.loadBalancer.servers // [] | map(.url) | join(" "))"'
```

```
web@swarm http://10.0.1.11:80 http://10.0.1.10:80
whoami@swarm http://10.0.1.5:80 http://10.0.1.4:80 http://10.0.1.3:80
```

#### Traefik vise les tâches… avec un temps de retard

Par défaut, Traefik envoie les requêtes **directement aux adresses des tâches** (pas à la VIP) : c'est ce qui permet la répartition par requête et l'affinité. Mais il interroge Swarm **toutes les 15 secondes** (`--providers.swarm.refreshSeconds`). Pendant une réduction de 5 à 2 répliques, sur 100 requêtes (une toutes les 0,2 s) :

| Configuration | Résultat |
|---|---|
| Adresses des tâches (défaut) | 97 à 99 OK, **1 à 3 erreurs** selon l'essai (`502 Bad Gateway` ou délai dépassé : tâche déjà supprimée, encore dans la liste de Traefik) |
| VIP du service (`traefik.swarm.lbswarm: "true"`) | **100 OK**, 0 erreur : Traefik vise `http://10.0.1.2:80`, IPVS fait le reste |

Avec `lbswarm`, on perd la répartition par requête et l'**affinité de session** (une seule adresse côté Traefik). Autres solutions : un contrôle de santé côté Traefik (`…loadbalancer.healthcheck.path`), et des tâches qui terminent proprement leurs requêtes en cours à l'arrêt (`stop_grace_period`, chapitre 2).

#### Sécurité et production

> ⚠️ **Le socket Docker.** Même monté en lecture seule (`:ro`), `/var/run/docker.sock` donne **le contrôle total** du nœud (et du cluster sur un manager) : `:ro` protège le fichier, pas l'API. Une faille de Traefik deviendrait une prise de contrôle du cluster. En production : un **proxy du socket** qui n'autorise que les lectures nécessaires (`tecnativa/docker-socket-proxy`), ou la configuration de Traefik par fichier, sans socket (voir chapitre 8).

| Point | Production |
|---|---|
| Tableau de bord | Jamais `--api.insecure` : routeur dédié, authentification, TLS |
| TLS | Point d'entrée `websecure` (`:443`), résolveur de certificats ACME (Let's Encrypt) avec `--certificatesresolvers.<nom>.acme.*` et un volume pour `acme.json` ; redirection de `web` vers `websecure` |
| Haute disponibilité | Traefik en mode **global** sur les nœuds d'entrée (ou sur les trois managers), répartiteur externe ou DNS devant ces nœuds |
| Images | Versions précises (`traefik:v3.7`), comme pour toute image (chapitre 2) |

#### nginx en reverse proxy

nginx est plus répandu et plus rapide sur des configurations statiques, mais **ne lit pas l'API de Swarm** : la configuration est un fichier, distribué par une **config** Swarm (chapitre 8, section 8.4.3) ou intégré à une image, et il faut redéployer pour ajouter un site. Le fichier `~/demos/avance/07/nginx/stack.yaml` le montre avec des `configs` :

```yaml
  statique:
    image: nginx:1.28-alpine
    ports: ["9001:80"]
    configs:
      - source: statique
        target: /etc/nginx/conf.d/default.conf
configs:
  statique:
    file: ./statique.conf
```

Règles pour nginx devant des services Swarm :

- viser le nom du service en **mode VIP** (`proxy_pass http://api/;`) : adresse stable, IPVS répartit ;
- pour viser les tâches (`tasks.api`, mode `dnsrr`), forcer la re-résolution : `resolver 127.0.0.11 valid=5s;` et une **variable** dans `proxy_pass` ([7.2.2](#722-vip-vs-dns-round-robin)) ;
- si un service n'existe pas au démarrage, nginx **refuse de démarrer** (`host not found in upstream`) : la variable résout aussi ce problème.

| | **Traefik** | **nginx** | **HAProxy** | **Caddy** |
|---|---|---|---|---|
| Découverte des services Swarm | ✅ Labels | ❌ Fichier | ❌ Fichier (résolution DNS dynamique possible) | Avec un module |
| Let's Encrypt intégré | ✅ | ❌ (certbot à côté) | ❌ | ✅ (par défaut) |
| Performance, finesse de réglage | Bonne | Excellente | Excellente (couche 4 et 7) | Bonne |
| Usage typique | Plateforme qui déploie souvent des services | Site à fort trafic, configuration stable | Répartiteur de couche 4/7 en entrée | Petits déploiements, TLS automatique |

> 📌 **À retenir** : un reverse proxy en **mode host** sur les nœuds d'entrée, un réseau overlay commun, un seul point de publication. Traefik se configure par les **labels** de service (`deploy.labels`) ; nginx par fichier, en visant la **VIP** ou en forçant la re-résolution DNS.

---

## Résumé

- **Overlay** : réseau virtuel multi-hôtes en **VXLAN** (UDP 4789, un VNI par réseau, MTU 1450). Sur chaque nœud : un espace de noms `br0` + `vxlan0` ; le conteneur a deux interfaces (overlay, `docker_gwbridge` pour sortir). Emplacement des conteneurs diffusé par commérage (7946). Créé sur un manager, présent sur un worker seulement s'il en a besoin ; `--attachable` pour `docker run`.
- **Chiffrement** : `--opt encrypted` = IPsec ESP (AES-GCM), clés renouvelées toutes les 12 h, VXLAN en clair refusé pour ce VNI ; ouvrir le protocole 50 ; coût mesuré : débit divisé par deux.
- **macvlan** (une MAC par conteneur, mode promiscuité), **ipvlan L2** (MAC de l'hôte), **ipvlan L3** (sous-réseau routé) : conteneurs sur le LAN, sans NAT, adresse du client conservée ; l'hôte ne joint pas ses conteneurs sans relais. En Swarm : `--config-only` par nœud + `--config-from`.
- **Adressage** : `--subnet`, `--ip-range`, `--gateway`, `--aux-address`, `--ip`. Daemon : `bip`, `default-address-pools` (retirer `bip` ne suffit pas à revenir en arrière). Cluster : `--default-addr-pool`, `--default-addr-pool-mask-length`, `--data-path-port`, à l'initialisation. Vérifier les **conflits** avec les réseaux de l'entreprise : Docker ne le fait pas.
- **Routing mesh** : DNAT vers `ingress_sbox`, IPVS en tourniquet **par connexion**, SNAT : adresse du client perdue. **Mode host** : adresse conservée, une tâche par nœud et par port. Filtrer dans `DOCKER-USER` avec `--ctorigdstport`, sur chaque nœud. `ingress` se recrée (sous-réseau, chiffrement) sans service publié.
- **VIP** (défaut) : une adresse stable, IPVS dans `lb_<réseau>`. **dnsrr** : les adresses des tâches, TTL 600 s, pas de publication `ingress`. `tasks.<service>` : toujours les tâches.
- **Reverse proxy** : répartition par requête, routage par nom/chemin, TLS, `X-Forwarded-For`. **Traefik** : labels `deploy.labels`, adresses des tâches rafraîchies toutes les 15 s (erreurs possibles à la réduction ; `lbswarm` pour viser la VIP). **nginx** : fichier, VIP ou `resolver` + variable. Le socket Docker monté = contrôle total.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Affinité de session** (*sticky session*) | Envoi des requêtes d'un même client à la même instance (cookie) |
| **`docker_gwbridge`** | Pont local de chaque nœud Swarm, qui donne aux conteneurs overlay l'accès à l'extérieur |
| **DNS à tourniquet** (*DNS round-robin*, `dnsrr`) | Mode où le nom d'un service renvoie les adresses de ses tâches |
| **ESP** (*Encapsulating Security Payload*) | Protocole IPsec (IP 50) qui chiffre et authentifie les paquets |
| **`ingress`** | Réseau overlay du routing mesh, qui transporte le trafic des ports publiés |
| **`ingress_sbox`** | Espace de noms de chaque nœud qui reçoit le trafic publié et le répartit (IPVS) |
| **ipvlan** | Driver qui place les conteneurs sur le réseau de l'hôte en partageant son adresse MAC (L2) ou en routant un sous-réseau (L3) |
| **IPVS** (*IP Virtual Server*) | Répartiteur de charge de couche 4 du noyau Linux |
| **macvlan** | Driver qui donne à chaque conteneur sa propre adresse MAC sur le réseau de l'hôte |
| **Mode host** (publication) | Port publié uniquement sur le nœud de la tâche, sans routing mesh |
| **Mode promiscuité** | Réglage d'une carte réseau qui accepte les trames destinées à d'autres adresses MAC |
| **MTU** (*Maximum Transmission Unit*) | Taille maximale d'un paquet sur une interface (1450 sur un overlay) |
| **Overlay** | Réseau virtuel construit par-dessus le réseau des hôtes, par encapsulation |
| **Reverse proxy** | Serveur qui reçoit les requêtes des clients et les transmet aux applications |
| **Routing mesh** | Mécanisme qui publie un port sur tous les nœuds et répartit les connexions entre les tâches |
| **SNAT / DNAT** | Traduction de l'adresse source / destination d'un paquet |
| **VIP** (*Virtual IP*) | Adresse virtuelle stable d'un service, répartie entre ses tâches par IPVS |
| **VNI** (*VXLAN Network Identifier*) | Identifiant d'un réseau VXLAN (un par réseau overlay) |
| **VXLAN** | Encapsulation de trames Ethernet dans UDP, base des réseaux overlay |

---

## Travaux pratiques

> Prérequis : les trois VM, un cluster Swarm `manager1` (manager) + `worker1`, `worker2` (workers). Les images `traefik:v3.7`, `traefik/whoami:v1.12`, `nicolaka/netshoot` et `formation/web:1` sont présentes, ainsi que `tcpdump` et `ipvsadm` ; les fichiers sont dans `~/demos/avance/07/`. La carte `eth1` des VM est en mode promiscuité (provisionnement).
>
> Solutions : [Exercices/07_ReseauAvance.md](Exercices/07_ReseauAvance.md)

### TP 1 — Anatomie d'un réseau overlay

1. Créez un réseau overlay `appli` et un service `web` de 3 répliques de `formation/web:1` sur ce réseau. Sur `worker1`, le réseau existait-il avant le service ? Quelles interfaces a le conteneur, avec quel MTU ? Pourquoi ce MTU ?
2. Retrouvez, sur `worker1`, l'espace de noms du réseau, son interface VXLAN et son VNI, et la table qui indique où sont les autres conteneurs.
3. Essayez `docker run --network appli`. Créez un réseau `partage` utilisable par des conteneurs autonomes, et faites communiquer par leur nom un conteneur de `worker1` et un conteneur de `worker2`.
4. Capturez sur `eth1` une requête HTTP qui traverse l'overlay. Que voit-on ?

### TP 2 — Chiffrer un overlay

1. Créez un réseau chiffré `chiffre` et un service cible sur `worker2`. Capturez une requête depuis `worker1`. Comparez avec le TP 1.
2. Affichez les associations et politiques IPsec sur `worker1` pendant qu'un conteneur du réseau y tourne, puis après son arrêt. Quelles règles iptables Docker a-t-il ajoutées, et à quoi servent-elles ?
3. Mesurez le débit avec `iperf3` (image `nicolaka/netshoot`) : d'hôte à hôte, en overlay clair, en overlay chiffré.

### TP 3 — macvlan et ipvlan

1. Sur `manager1`, créez un réseau macvlan sur `eth1` avec la plage `192.168.56.200/29`, et un conteneur nginx en `192.168.56.201`. Joignez-le depuis `worker1`, puis depuis `manager1`. Expliquez, puis rendez-le joignable depuis `manager1`.
2. Sur `worker1`, faites la même chose en ipvlan L2 (`192.168.56.208/29`). Comparez les adresses MAC.
3. Sur `worker1`, créez un réseau ipvlan L3 `10.50.1.0/24` et un conteneur nginx. Joignez-le depuis `worker2`. Quelle adresse de client voit nginx ? Le conteneur a-t-il accès à Internet ?

### TP 4 — Plages d'adresses

1. Créez un réseau `plan` : sous-réseau `172.30.0.0/24`, adresses automatiques dans la moitié haute, passerelle `.254`, adresse `.10` réservée. Vérifiez avec un conteneur automatique et un conteneur à adresse fixe ; provoquez les trois erreurs possibles de `--ip`.
2. Sur `worker1` (hors cluster), changez `bip` et `default-address-pools`. Vérifiez, puis revenez à la configuration d'origine. Le pont a-t-il retrouvé `172.17.0.0/16` ?
3. Initialisez le cluster avec la plage `10.20.0.0/16` découpée en `/26` et le port VXLAN `4790`. Vérifiez les sous-réseaux de `ingress` et d'un nouveau réseau, et le port utilisé.
4. Avec le cluster par défaut, créez trois réseaux overlay. Lequel pose problème sur le laboratoire, et pourquoi ?

### TP 5 — Routing mesh

1. Publiez `traefik/whoami:v1.12` (2 répliques sur les workers) en `8080`. Interrogez `manager1`. Suivez le chemin de la requête : règle NAT, espace de noms, marque, IPVS, SNAT.
2. Comparez 4 requêtes `curl` séparées et 4 requêtes dans une même connexion. Conséquence pour les applications ?
3. Publiez le même service en mode `host` sur le port `8081`. Qui répond, avec quelle adresse de client ? Passez à 3 répliques.
4. Interdisez à `worker2` l'accès au port 8080 de `manager1`. Vérifiez depuis `worker1` et `worker2`. Que faudrait-il faire pour l'interdire sur tout le cluster ?
5. Retirez le port publié du service avec `--publish-rm`.

### TP 6 — VIP, DNS à tourniquet et reverse proxy

1. Créez sur un réseau `interne` un service `api` (VIP) et un service `apirr` (`dnsrr`), 3 répliques chacun. Comparez les réponses DNS de `api`, `tasks.api`, `apirr` et leur TTL. Comparez la répartition de 6 requêtes. Essayez de publier un port pour `apirr`.
2. Déployez `~/demos/avance/07/nginx/stack.yaml`, interrogez les ports 9001 (`/vip/`, `/rr/`) et 9002 (`/rr/`), remplacez toutes les tâches avec `docker service update --force`, et recommencez. Expliquez.
3. Déployez `~/demos/avance/07/traefik/stack.yaml`. Testez le routage par nom et par chemin, l'affinité de session, l'adresse du client vue depuis `worker2`.
4. Passez `rp_whoami` de 5 à 2 répliques pendant que vous envoyez des requêtes. Recommencez avec le label `traefik.swarm.lbswarm=true`. Expliquez.

### Nettoyage

Supprimez les stacks, les services, les conteneurs et les réseaux ; retirez l'interface `mv-hote` et la route ajoutée sur `worker2` ; quittez le cluster sur chaque nœud (`docker swarm leave --force`, en commençant par les workers ; `docker network rm docker_gwbridge`). `vagrant provision --provision-with demo` remet tout en état.

---

➡️ **Chapitre suivant** : [8. Sécurité](08_Securite.md)
