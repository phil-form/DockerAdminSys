# Chapitre 11 — Optimisation

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - **limiter** la mémoire et le CPU d'un conteneur (cgroups v2) et comprendre l'**OOM killer** ;
> - choisir entre `--cpus`, `--cpu-shares` et `--cpuset-cpus`, et ajuster les limites **à chaud** ;
> - **maîtriser l'espace disque** : pilote de stockage, couche inscriptible, volumes, `tmpfs`, `docker system df` et `prune` ;
> - éviter que les **journaux** remplissent le disque (rotation `json-file`) ;
> - réduire le **temps de démarrage** des conteneurs (taille d'image, `create`/`start`, `healthcheck`, `--init`) ;
> - comprendre le coût **réseau** (NAT, *userland proxy*, overlay, DNS embarqué) et limiter les **E/S bloc** (`--device-read-bps`).

> 💡 Prérequis : partie 1, chapitres 1 (namespaces, **cgroups**, capabilities), 3 (réseau *bridge*, NAT, publication de ports), 5 (volumes, `tmpfs`, *bind mounts*) et 6 (images, couches, multi-stage) ; partie 2, chapitres 1 (limites en Compose, pilotes de journaux), 2 (BuildKit, cache, images minimales), 6-7 (services, overlay, DNS, *routing mesh*). Le laboratoire est le cluster de trois nœuds ; les mesures sont relevées sur `manager1` (Docker 29.9.1, **cgroups v2**, pilote **systemd**, 2 vCPU, ~2 Gio de RAM). Les fichiers sont dans `~/demos/avance/11/`.

> 📌 **Les valeurs chiffrées de ce chapitre (débits, durées, pourcentages) sont des mesures relevées sur les VM du laboratoire** : elles dépendent du matériel et varient d'une exécution à l'autre. Ce qui compte est l'**ordre de grandeur** et le **rapport** entre deux approches, pas le nombre exact.

---

## Sommaire

- [11.1. Optimisation des ressources](#111-optimisation-des-ressources)
  - [11.1.1. Limites CPU et mémoire](#1111-limites-cpu-et-mémoire)
  - [11.1.2. Gestion du stockage et des drivers](#1112-gestion-du-stockage-et-des-drivers)
- [11.2. Optimisation des performances](#112-optimisation-des-performances)
  - [11.2.1. Temps de démarrage des conteneurs](#1121-temps-de-démarrage-des-conteneurs)
  - [11.2.2. Performances réseau et I/O](#1122-performances-réseau-et-io)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 11.1. Optimisation des ressources

Par défaut, un conteneur n'a **aucune limite** : il peut consommer toute la mémoire et tout le CPU de l'hôte. Un conteneur qui fuit (mémoire) ou s'emballe (CPU) devient alors un **voisin bruyant** (*noisy neighbor*) qui étrangle les autres conteneurs et l'hôte lui-même. Limiter les ressources, c'est :

- **protéger l'hôte et les voisins** : un conteneur ne peut pas en affamer un autre ;
- **rendre le comportement prévisible** : on dimensionne, on capacité-planifie, on facture ;
- **révéler les fuites tôt** : un conteneur limité qui atteint sa borne est tué (OOM) au lieu de faire tomber la machine.

Tout repose sur les **cgroups** (*control groups*, chapitre 1). Docker 29 utilise **cgroups v2** avec le pilote **systemd** : chaque conteneur reçoit un sous-groupe, et les options `docker run` se traduisent en fichiers `cpu.max`, `memory.max`, `io.max`…

### 11.1.1. Limites CPU et mémoire

#### Mémoire

| Option | Effet | Fichier cgroups v2 |
|---|---|---|
| `--memory 256m` (`-m`) | **Limite dure** : au-delà, le conteneur est tué (OOM) | `memory.max` |
| `--memory-reservation 128m` | **Limite souple** : cible en cas de pression mémoire, non bloquante | `memory.low` |
| `--memory-swap 256m` | Limite **mémoire + swap** (égale à `--memory` ⇒ swap interdit) | `memory.swap.max` |
| `--oom-kill-disable` | Ne pas tuer en cas de dépassement (gèle le conteneur — dangereux) | — |

On **voit** la limite depuis l'intérieur du conteneur (cgroups v2 expose les fichiers) :

```bash
# manager1 — la limite de 256 Mio est visible dans memory.max
docker run --rm --memory 256m --memory-reservation 128m alpine:3.22 \
  sh -c 'echo max=$(cat /sys/fs/cgroup/memory.max); echo low=$(cat /sys/fs/cgroup/memory.low)'
```

```
max=268435456          # 256 Mio
low=134217728          # 128 Mio (réservation)
```

Quand un processus dépasse la limite dure, le **noyau** (OOM killer) le **tue**. Docker le signale par le code de sortie **137** (128 + signal 9) et le champ `OOMKilled` :

```bash
# manager1 — un conteneur qui sature volontairement 32 Mio de mémoire
docker run --name oom --memory 32m --memory-swap 32m alpine:3.22 \
  sh -c 'a=x; while true; do a="$a$a"; done'
echo "code de sortie : $?"
docker inspect oom --format 'OOMKilled={{.State.OOMKilled}} ExitCode={{.State.ExitCode}}'
docker rm -f oom
```

```
code de sortie : 137
OOMKilled=false ExitCode=137
```

> ⚠️ **Ce qui a changé avec Docker 29** : le signal **fiable** d'un *kill* mémoire est le **code de sortie 137** (128 + SIGKILL). Le drapeau `State.OOMKilled` de `docker inspect`, lui, affiche souvent **`false`** avec cgroups v2 et le magasin d'images **containerd**, même quand le noyau a bien tué le conteneur pour dépassement mémoire (il dépendait d'un événement cgroup qui n'est plus remonté de la même façon). Jusqu'à Docker 28 (cgroups v1), `OOMKilled` valait `true`. **Ne vous fiez pas à `OOMKilled` seul** : surveillez le **code 137** (et les journaux du noyau, `dmesg`/`journalctl -k`, ligne `Memory cgroup out of memory: Killed process …`).

> ⚠️ Beaucoup d'exécutions (JVM, Node.js) lisaient historiquement `/proc/meminfo` (la mémoire de **l'hôte**) et ignoraient la limite du cgroup, provoquant des OOM surprise. Les runtimes récents sont *cgroup-aware* ; vérifiez-le (ex. JVM : `-XX:+UseContainerSupport`, actif par défaut depuis Java 10). Dimensionnez la limite **au-dessus** du pic réel observé.

#### CPU

Trois leviers, à ne pas confondre :

| Option | Type | Effet | Fichier cgroups v2 |
|---|---|---|---|
| `--cpus 1.5` | **Quota dur** | Au plus 1,5 cœur, quelle que soit la charge | `cpu.max` (ex. `150000 100000`) |
| `--cpu-shares 512` | **Poids relatif** | Partage proportionnel **uniquement en cas de contention** (défaut 1024) | `cpu.weight` |
| `--cpuset-cpus 0-1` | **Épinglage** | Restreint le conteneur à des cœurs précis | `cpuset.cpus` |

```bash
# manager1 — quota dur de 1,5 cœur : cpu.max = quota 150000 / période 100000
docker run --rm --cpus 1.5 alpine:3.22 cat /sys/fs/cgroup/cpu.max        # → 150000 100000
# poids relatif : --cpu-shares est converti en cpu.weight (1024 ≈ 100 par défaut)
docker run --rm alpine:3.22            cat /sys/fs/cgroup/cpu.weight      # → 100
docker run --rm --cpu-shares 512 alpine:3.22 cat /sys/fs/cgroup/cpu.weight # → 59
# épinglage sur le seul cœur 0
docker run --rm --cpuset-cpus 0 alpine:3.22 cat /sys/fs/cgroup/cpuset.cpus.effective # → 0
```

> 💡 `--cpus` est une **borne absolue** (le conteneur ne dépasse jamais, même si l'hôte est inactif). `--cpu-shares` n'agit **qu'en cas de concurrence** : deux conteneurs 1024 vs 512 se partageront le CPU en 2/3 – 1/3 **seulement si** le CPU est saturé ; sinon chacun prend ce qu'il veut. Pour garantir une capacité, utilisez `--cpus`.

#### Autres garde-fous

```bash
# manager1 — limiter le nombre de processus (anti fork-bomb)
docker run --rm --pids-limit 20 alpine:3.22 cat /sys/fs/cgroup/pids.max   # → 20
# limiter les descripteurs de fichiers ouverts
docker run --rm --ulimit nofile=1024:2048 alpine:3.22 sh -c 'ulimit -n'    # → 1024
```

#### Observer et ajuster

`docker stats` montre la consommation **en regard des limites** :

```bash
# manager1 — deux conteneurs avec des limites mémoire différentes
docker run -d --name w1 --memory 128m --cpus 0.5 nginx:1.28-alpine
docker run -d --name w2 --memory 256m           nginx:1.28-alpine
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}'
docker rm -f w1 w2
```

```
NAME      CPU %     MEM USAGE / LIMIT   MEM %
w2        0.00%     3.184MiB / 256MiB   1.24%
w1        0.00%     3.172MiB / 128MiB   2.48%
```

Les limites se changent **à chaud**, sans recréer le conteneur, avec `docker update` :

```bash
# manager1 — passer la limite mémoire de 128 à 256 Mio sur un conteneur vivant
docker run -d --name upd --memory 128m alpine:3.22 sleep 120
docker update --memory 256m --memory-swap 256m upd
docker exec upd cat /sys/fs/cgroup/memory.max     # → 268435456 (256 Mio), pris en compte immédiatement
docker rm -f upd
```

> 📌 **À retenir** : en production, on ne lance **jamais** un conteneur sans limites. En Compose, c'est la section `deploy.resources` (`limits`/`reservations`, chapitre 1 partie 2) ; en Swarm, `--limit-cpu`, `--limit-memory`, `--reserve-memory` (chapitre 6). La **réservation** sert au placement (le planificateur garantit la place) ; la **limite** protège l'hôte.

### 11.1.2. Gestion du stockage et des drivers

#### Le pilote de stockage

Le **pilote de stockage** (*storage driver*) assemble les couches en lecture seule d'une image et ajoute une **couche inscriptible** (*writable layer*) par conteneur, en **copie sur écriture** (*copy-on-write*, CoW) : modifier un fichier le copie d'abord dans la couche inscriptible.

```bash
# manager1
docker info --format 'StorageDriver={{.Driver}}'
```

```
StorageDriver=overlayfs
```

> **Ce qui a changé avec Docker 29** : avec le **magasin d'images containerd** (activé par défaut), le pilote s'appelle **`overlayfs`** (et non plus `overlay2`). Jusqu'à Docker 28, le magasin classique affichait `Storage Driver: overlay2` avec un `GraphDriver` dans `docker inspect`. Le principe (OverlayFS, *lowerdir* en lecture seule + *upperdir* inscriptible) est le même ; le magasin containerd apporte en plus le support natif du multi-plateforme et des attestations (chapitre 2).

#### Où écrire : couche inscriptible, volume ou tmpfs

La couche inscriptible (CoW) est **parfaite pour des écritures rares** mais **mauvaise pour les écritures intensives** (base de données, gros fichiers) : chaque modification recopie, et tout est **perdu** à la suppression du conteneur. Pour les données qui changent, utilisez un **volume** (chapitre 5) ; pour du temporaire, un **tmpfs** (en RAM).

```bash
# manager1 — écrire 256 Mio : couche inscriptible vs volume vs tmpfs
docker volume create perfvol
docker run --rm             alpine:3.22 sh -c 'dd if=/dev/zero of=/f  bs=1M count=256 conv=fsync 2>&1 | tail -1'
docker run --rm -v perfvol:/v alpine:3.22 sh -c 'dd if=/dev/zero of=/v/f bs=1M count=256 conv=fsync 2>&1 | tail -1'
docker run --rm --tmpfs /t:size=300m alpine:3.22 sh -c 'dd if=/dev/zero of=/t/f bs=1M count=256 2>&1 | tail -1'
docker volume rm perfvol
```

```
268435456 bytes (256.0MB) copied, 0.202 s, 1.2GB/s      # couche inscriptible (overlayfs, CoW)
268435456 bytes (256.0MB) copied, 0.169 s, 1.5GB/s      # volume (écrit directement sur le disque de l'hôte)
268435456 bytes (256.0MB) copied, 0.107 s, 2.3GB/s      # tmpfs (RAM : le plus rapide, volatil)
```

**Constat** : le **volume** évite la surcouche CoW (écriture plus directe) ; le **tmpfs** est le plus rapide car il reste en **mémoire** — idéal pour des fichiers temporaires, mais volatil et comptabilisé dans la RAM.

> 📌 **À retenir** : données persistantes et écritures fréquentes ⇒ **volume**. Scratch/tampon jetable ⇒ **tmpfs**. La **couche inscriptible** du conteneur doit rester **petite** (idéalement, conteneur en lecture seule, chapitre 8).

#### Mesurer et récupérer l'espace

`docker system df` dresse le bilan ; `-v` détaille par objet :

```bash
# manager1
docker system df
```

```
TYPE            TOTAL     ACTIVE    SIZE      RECLAIMABLE
Images          49        0         10.42GB   9.962GB (95%)
Containers      0         0         0B        0B
Local Volumes   0         0         0B        0B
Build Cache     37        0         488.9MB   43.18MB
```

**Constat** : 95 % des images sont **récupérables** (aucune n'est utilisée par un conteneur ici) et le **cache de build** occupe 489 Mo. D'où l'importance du **nettoyage** :

| Commande | Supprime |
|---|---|
| `docker image prune` | Images *dangling* (sans tag) |
| `docker image prune -a` | **Toutes** les images non utilisées par un conteneur |
| `docker builder prune` | Le **cache de build** BuildKit |
| `docker volume prune` | Les volumes **non référencés** |
| `docker system prune` | Conteneurs arrêtés, réseaux inutilisés, images *dangling*, cache de build |
| `docker system prune -a --volumes` | **Tout** ce qui n'est pas utilisé (⚠️ volumes compris) |

> ⚠️ `prune` est **destructif** et ne demande confirmation qu'une fois. `-a --volumes` peut effacer des **données** (volumes) et des images que vous deviez garder. En production, préférez des `prune` **ciblés** (avec `--filter until=…`) et planifiés, jamais un `-a --volumes` à l'aveugle.

#### Les journaux, piège classique de saturation

Avec le pilote par défaut **`json-file`**, les journaux d'un conteneur bavard grossissent **sans limite** jusqu'à remplir le disque :

```bash
# manager1 — 20 000 lignes de log, sans limite vs avec rotation
docker run -d --name loghog alpine:3.22 sh -c 'i=0; while [ $i -lt 20000 ]; do echo "ligne $i ..."; i=$((i+1)); done; sleep 30'
# → le fichier *-json.log atteint ~2,1 Mio et continuerait de croître

docker run -d --name logrot --log-opt max-size=10k --log-opt max-file=3 alpine:3.22 \
  sh -c 'i=0; while [ $i -lt 20000 ]; do echo "ligne $i ..."; i=$((i+1)); done; sleep 30'
# → plafonné à 3 fichiers de 10 Kio (rotation), le reste est supprimé
docker rm -f loghog logrot
```

On fixe la rotation **globalement** dans `/etc/docker/daemon.json` (`"log-opts": {"max-size": "10m", "max-file": "3"}`) ou par conteneur. Pour centraliser plutôt que stocker localement, voir les pilotes `syslog`/`gelf`/`fluentd` (chapitre 1 partie 2) et l'observabilité (chapitre 9).

> 💡 `--storage-opt size=10G` plafonne la taille de la couche inscriptible d'un conteneur, mais **seulement** avec certains pilotes (pas avec `overlayfs`/`overlay2` sur un *backing filesystem* classique). La vraie parade reste : conteneur en lecture seule, données dans des volumes, journaux en rotation.

---

## 11.2. Optimisation des performances

### 11.2.1. Temps de démarrage des conteneurs

Le temps entre `docker run` et « application prête » se décompose en :

```
  docker run
     │  (1) téléchargement de l'image (si absente)      ← réseau + taille d'image
     │  (2) create : préparation (couche, config)       ← rapide
     │  (3) start  : namespaces, cgroups, montages       ← rapide
     │  (4) démarrage de l'application + healthcheck     ← dépend de l'appli
     ▼
  prêt à servir
```

#### La taille de l'image compte (étapes 1 et 3)

Moins il y a à télécharger et à monter, plus le démarrage (et surtout le **premier** démarrage sur un nœud) est rapide. D'où l'intérêt des **images minimales** (chapitre 2, multi-stage, Alpine, *distroless*) :

```bash
# manager1
docker image ls --format '{{.Repository}}:{{.Tag}}\t{{.Size}}' | grep -E 'distroless|alpine:3.22|python:3.13-alpine|nginx:1.28|debian:bookworm-slim'
```

```
gcr.io/distroless/static-debian12   6.18MB
alpine:3.22                         12.9MB
python:3.13-alpine                  70.5MB
nginx:1.28-alpine                   93.4MB
debian:bookworm-slim                116MB
```

#### Le coût de lancement lui-même (étapes 2 et 3)

Image déjà présente, le lancement d'un conteneur trivial est de l'ordre de la **fraction de seconde** ; on peut isoler `create` (préparation) de `start` (lancement réel) :

```bash
# manager1 — démarrage d'alpine (image présente), 5 fois
for i in $(seq 5); do s=$(date +%s%3N); docker run --rm alpine:3.22 true; e=$(date +%s%3N); echo "$((e-s)) ms"; done
# → ~250 ms (≈220 à 275 ms)

# create (préparation) vs start (lancement) séparés
docker create --name c1 alpine:3.22 true        # create ≈ 44 ms
docker start -a c1                               # start  ≈ 204 ms
docker rm -f c1
```

```
251 ms   222 ms   257 ms   268 ms   273 ms
create: 44 ms
start : 204 ms
```

**Constat** : l'essentiel du temps est dans `start` (mise en place des namespaces/cgroups et lancement du processus), `create` est quasi gratuit. Pour un conteneur applicatif réel, c'est **l'initialisation de l'application** (étape 4) qui domine, pas Docker.

#### Agir sur l'application et l'orchestration

| Levier | Effet |
|---|---|
| **Image minimale** (chapitre 2) | Moins à télécharger/monter ; premier démarrage plus rapide |
| **Pré-tirage** (`docker pull` au provisionnement) | Supprime l'étape (1) au moment critique ; en Swarm, l'image doit être sur le nœud |
| **`--init`** | PID 1 = `docker-init`, qui **récolte les zombies** et relaie les signaux (arrêt propre) |
| **`healthcheck` + `start_period`** | Ne marque pas le conteneur *unhealthy* pendant son échauffement |
| **`depends_on: condition: service_healthy`** | Démarre un service **quand sa dépendance est prête**, pas avant (Compose) |

```bash
# manager1 — --init : le PID 1 est docker-init (récolte les zombies)
docker run --rm --init alpine:3.22 ps -o pid,comm | head -2
```

```
PID   COMMAND
    1 docker-init
```

```bash
# manager1 — healthcheck avec start_period : "starting" pendant l'échauffement, puis "healthy"
docker run -d --name hc --health-cmd='wget -qO- http://localhost/ >/dev/null 2>&1 || exit 1' \
  --health-interval=2s --health-start-period=10s nginx:1.28-alpine
docker inspect hc --format '{{.State.Health.Status}}'     # juste après : starting
sleep 6; docker inspect hc --format '{{.State.Health.Status}}'   # plus tard : healthy
docker rm -f hc
```

> 💡 Un `healthcheck` **sans** `start_period` marque le conteneur *unhealthy* le temps que l'application démarre, ce qui peut déclencher un redémarrage en boucle (ou un *rollback* Swarm). Fixez `start_period` au-dessus du temps d'échauffement observé. Le `healthcheck` sert l'ordonnancement (`depends_on`), le *routing mesh* (Swarm ne route que vers les tâches saines) et les mises à jour progressives (chapitre 6).

> 📌 **Ce qui a changé avec Docker 29** : le magasin d'images **containerd** ouvre la voie aux *snapshotters* à **tirage paresseux** (*lazy pulling*, eStargz/SOCI), qui démarrent un conteneur **avant** d'avoir téléchargé toute l'image (les blocs sont lus à la demande). C'est encore avancé et optionnel, mais c'est la direction prise pour réduire le temps de démarrage des grosses images.

### 11.2.2. Performances réseau et I/O

#### Réseau : le coût des couches

Le réseau **bridge** par défaut fait passer le trafic par un **pont** et de la **traduction d'adresses** (NAT). La publication d'un port ajoute un *userland proxy* : un processus **`docker-proxy`** par port publié (un pour IPv4, un pour IPv6).

```bash
# manager1 — un port publié => des processus docker-proxy
docker run -d --name np -p 8085:80 nginx:1.28-alpine
ps -ef | grep -c '[d]ocker-proxy'      # → 2 (IPv4 + IPv6)
docker rm -f np
```

| Mode réseau | Coût | Quand l'utiliser |
|---|---|---|
| **bridge** (défaut) | Pont + NAT + *userland proxy* par port | Cas général, bonne isolation |
| **host** (`--network host`) | **Aucun** NAT ni proxy : la pile réseau de l'hôte | Débit/latence maximaux, au prix de l'isolation (ports partagés avec l'hôte) |
| **overlay** (Swarm) | **VXLAN** (encapsulation) entre nœuds ; **chiffrement** optionnel (coûteux) | Multi-nœuds ; n'activez `--opt encrypted` que si nécessaire |
| **macvlan/ipvlan** | Le conteneur a une IP **sur le réseau physique**, sans NAT | Performance proche du natif, intégration L2 (chapitre 7) |

> 💡 On peut **désactiver** le *userland proxy* (`"userland-proxy": false` dans `daemon.json`) pour laisser le pare-feu du noyau (nftables/iptables) router seul : moins de processus, un chemin plus court. Par ailleurs, la **résolution DNS** par nom de service passe par le **DNS embarqué** `127.0.0.11` (réseaux utilisateur, chapitre 7) : un saut de plus, négligeable mais réel sous très forte charge.

```bash
# manager1 — le resolver embarqué des réseaux utilisateur
docker network create appnet
docker run --rm --network appnet alpine:3.22 grep nameserver /etc/resolv.conf   # → nameserver 127.0.0.11
docker network rm appnet
```

#### E/S bloc : limiter le débit disque

Comme pour le CPU et la mémoire, les cgroups v2 permettent de **plafonner les E/S disque** d'un conteneur (`io.max`), pour qu'un conteneur gourmand ne sature pas le disque partagé :

| Option | Effet |
|---|---|
| `--device-read-bps <dev>:<débit>` | Débit **lecture** maximal sur un périphérique |
| `--device-write-bps <dev>:<débit>` | Débit **écriture** maximal |
| `--device-read-iops` / `--device-write-iops` | Nombre d'**opérations** par seconde |
| `--blkio-weight 10..1000` | Poids **relatif** d'E/S (en cas de contention) |

```bash
# manager1 — plafonner la LECTURE à 1 Mo/s sur /dev/sda
docker run --rm --device-read-bps /dev/sda:1mb alpine:3.22 cat /sys/fs/cgroup/io.max
# → 8:0 rbps=1048576 wbps=max riops=max wiops=max

# sans limite (lecture directe, cache contourné) :
docker run --rm --privileged alpine:3.22 sh -c 'dd if=/dev/sda of=/dev/null bs=1M count=50 iflag=direct 2>&1 | tail -1'
# → 50 Mio en 0,011 s  ≈ 4,4 GB/s

# avec --device-read-bps 1mb : la même lecture est bridée
docker run --rm --device-read-bps /dev/sda:1mb --privileged alpine:3.22 \
  sh -c 'dd if=/dev/sda of=/dev/null bs=1M count=6 iflag=direct 2>&1 | tail -1'
# → 6 Mio en ~6 s  ≈ 1,0 MB/s
```

```
8:0 rbps=1048576 wbps=max riops=max wiops=max
52428800 bytes (50.0MB) copied, 0.011 s, 4.4GB/s          # sans limite
6291456 bytes (6.0MB) copied, 5.98 s, 1.0MB/s             # plafonné à 1 Mo/s
```

**Constat** : la lecture tombe de ~4,4 GB/s à exactement **1,0 Mo/s** — la limite `io.max` est appliquée par le noyau.

> 💡 Côté **système de fichiers** : préférez un **volume** (ou un *bind* sur un disque rapide) aux écritures dans la couche CoW pour les charges I/O (voir 11.1.2) ; augmentez `--ulimit nofile` pour les serveurs à nombreuses connexions ; et sur un *bind mount* macOS/Windows (Docker Desktop), les E/S sont plus lentes qu'un volume natif — sous Linux, pas de différence notable.

---

## Résumé

- **Jamais de conteneur sans limites en production.** Tout passe par les **cgroups v2** (Docker 29, pilote systemd).
- **Mémoire** : `--memory` (limite **dure**, OOM + code **137** au dépassement), `--memory-reservation` (**souple**), `--memory-swap`. Dimensionner au-dessus du pic ; attention aux runtimes non *cgroup-aware*.
- **CPU** : `--cpus` (**quota dur**, borne absolue), `--cpu-shares` (**poids relatif**, n'agit qu'en contention, défaut 1024 ≈ `cpu.weight` 100), `--cpuset-cpus` (**épinglage**). Plus `--pids-limit`, `--ulimit`.
- **Observer/ajuster** : `docker stats` (usage vs limite), `docker update` (à chaud). En Compose : `deploy.resources` ; en Swarm : `--limit-*`/`--reserve-*`.
- **Stockage** : pilote **`overlayfs`** (magasin containerd, Docker 29 ; était `overlay2`), **CoW**. Écritures fréquentes ⇒ **volume** ; temporaire ⇒ **tmpfs** ; couche inscriptible petite. Mesurer avec `docker system df`, récupérer avec des `prune` **ciblés** (⚠️ `-a --volumes` est destructif).
- **Journaux** : `json-file` grossit sans limite ⇒ **rotation** (`max-size`, `max-file`) ou pilote centralisé.
- **Démarrage** : dominé par la **taille d'image** (premier tirage) et l'**init applicatif** ; `create` est gratuit, `start` fait le gros. Leviers : images **minimales**, **pré-tirage**, `--init` (zombies), `healthcheck` + **`start_period`**. Docker 29 ouvre la voie au **tirage paresseux**.
- **Réseau** : `bridge` = pont + NAT + **`docker-proxy`** (2 par port) ; `host` = pas de NAT (rapide, moins isolé) ; `overlay` = VXLAN (chiffrement coûteux) ; `macvlan` = quasi natif. DNS embarqué `127.0.0.11`.
- **E/S bloc** : `--device-read-bps`/`write-bps`/`iops` (cgroups v2 `io.max`), `--blkio-weight`. Mesuré : 4,4 GB/s → **1,0 Mo/s** sous plafond.

---

## Glossaire

| Terme | Définition |
|---|---|
| **cgroups** (*control groups*) | Mécanisme du noyau qui limite et comptabilise les ressources (CPU, mémoire, E/S) d'un groupe de processus |
| **Copy-on-write** (CoW) | Écriture différée : un fichier d'une couche en lecture seule n'est copié qu'à sa première modification |
| **`cpu.max` / `cpu.weight`** | Fichiers cgroups v2 pour le **quota** CPU (`--cpus`) et le **poids** relatif (`--cpu-shares`) |
| **`docker-proxy`** | Processus *userland* qui relaie un port publié (un par port, IPv4 et IPv6) |
| **io.max** | Fichier cgroups v2 qui plafonne le débit/IOPS d'E/S bloc (`--device-*-bps/iops`) |
| **OOM killer** (*Out Of Memory*) | Tueur du noyau qui termine un processus dépassant sa limite mémoire (code de sortie 137) |
| **overlayfs** | Pilote de stockage du magasin containerd (Docker 29) ; *lowerdir* en lecture seule + *upperdir* inscriptible. Anciennement `overlay2` |
| **Pré-tirage** (*pre-pull*) | Télécharger les images à l'avance (provisionnement) pour supprimer le téléchargement au démarrage |
| **`prune`** | Commandes de nettoyage des objets Docker inutilisés (images, cache, volumes, réseaux) |
| **Réservation** | Ressource **garantie** utilisée pour le placement (vs **limite**, plafond protégeant l'hôte) |
| **Tirage paresseux** (*lazy pulling*) | Démarrage d'un conteneur avant le téléchargement complet de l'image (eStargz/SOCI) |
| **tmpfs** | Système de fichiers en **mémoire** : rapide et volatil, non persistant |
| **Userland proxy** | Relais des ports publiés en espace utilisateur (`docker-proxy`), désactivable |
| **Voisin bruyant** (*noisy neighbor*) | Conteneur qui monopolise une ressource au détriment des autres |
| **Writable layer** | Couche inscriptible propre à chaque conteneur, perdue à sa suppression |

---

## Travaux pratiques

> Prérequis : `manager1` suffit (le TP 4 évoque le réseau et les E/S). Images `alpine:3.22`, `nginx:1.28-alpine`, `python:3.13-alpine`, `debian:bookworm-slim`, `gcr.io/distroless/static-debian12` pré-téléchargées. Les sorties ont été relevées sur le laboratoire (Docker 29.9.1, cgroups v2, 2 vCPU, ~2 Gio) : **les valeurs chiffrées varient**.
>
> Solutions : [Exercices/11_Optimisation.md](Exercices/11_Optimisation.md)

### TP 1 — Limites mémoire et OOM

1. Lancez `alpine` avec `--memory 256m` et affichez `memory.max` **depuis le conteneur**. À quoi correspond la valeur ?
2. Faites saturer la mémoire d'un conteneur limité à 32 Mio (`--memory 32m --memory-swap 32m`). Quel code de sortie obtenez-vous ? Que vaut `OOMKilled` dans `docker inspect` ?
3. Différence entre `--memory` et `--memory-reservation` ? Laquelle protège l'hôte, laquelle sert au placement ?

### TP 2 — Limites CPU

1. Montrez la différence entre `--cpus 1.5` et `--cpu-shares 512` en lisant `cpu.max` et `cpu.weight` dans le conteneur. Laquelle est une **borne absolue** ?
2. Épinglez un conteneur sur le seul cœur 0 (`--cpuset-cpus 0`) et vérifiez `cpuset.cpus.effective`.
3. Changez la limite mémoire d'un conteneur **en cours d'exécution** avec `docker update`, et vérifiez la prise en compte immédiate.

### TP 3 — Stockage, journaux et nettoyage

1. Comparez le débit d'écriture de 256 Mio dans la **couche inscriptible**, un **volume** et un **tmpfs**. Classez-les et expliquez.
2. Faites grossir le journal d'un conteneur bavard, puis relancez-le avec `--log-opt max-size=10k --log-opt max-file=3`. Que change la rotation ?
3. Affichez `docker system df`. Quelle proportion est récupérable, et pourquoi ? Quelle commande de `prune` est **dangereuse** et pourquoi ?

### TP 4 — Démarrage, réseau et E/S

1. Comparez les tailles de `distroless/static`, `alpine:3.22`, `python:3.13-alpine` et `debian:bookworm-slim`. En quoi la taille influe-t-elle sur le **premier** démarrage sur un nœud ?
2. Mesurez le temps de démarrage d'`alpine` (image présente) sur 5 lancements, puis séparez `create` et `start`. Lequel coûte le plus ?
3. Publiez un port avec `-p` et comptez les processus `docker-proxy`. Que supprime `--network host` ?
4. Plafonnez la lecture disque d'un conteneur à 1 Mo/s (`--device-read-bps /dev/sda:1mb`) et mesurez une lecture `dd ... iflag=direct` avec et sans la limite.

### Nettoyage

```bash
# manager1
docker rm -f $(docker ps -aq) 2>/dev/null
docker volume rm perfvol 2>/dev/null
```

`vagrant provision --provision-with demo` remet le laboratoire en état.

---

➡️ **Chapitre suivant** : [12. Sauvegarde et reprise après sinistre](12_SauvegardeEtReprise.md)
