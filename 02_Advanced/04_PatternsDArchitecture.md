# Chapitre 4 — Patterns d'architecture pour applications conteneurisées

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - reconnaître l'**état** caché d'une application (mémoire, fichiers locaux, sessions) et expliquer pourquoi il empêche de la répliquer ;
> - **externaliser** cet état (base de données, cache, stockage de fichiers) pour obtenir des conteneurs **stateless**, jetables et réplicables ;
> - adjoindre à une application des conteneurs **sidecars** (journaux, proxy, débogage) qui partagent ses volumes ou son espace réseau ;
> - placer un **ambassadeur** entre l'application et un service externe pour gérer à sa place l'adresse, la bascule, les délais et les secrets ;
> - exécuter des **conteneurs d'initialisation** (permissions, migrations, attente des dépendances) avec Docker et Compose ;
> - assembler plusieurs **microservices**, éventuellement écrits dans des langages différents (Java, C#, Node…), derrière une **passerelle d'API**, avec une **base de données par service** ;
> - savoir ce qu'il reste de ces patterns dans **Swarm** et ce qu'apporte Kubernetes.

> 💡 Prérequis : partie 1, chapitres 7 (réseau) et 8 (Compose : `depends_on`, contrôles de santé) ; partie 2, chapitre 2 (signaux, `HEALTHCHECK`). Les démonstrations se font sur `manager1` ; `worker1` et `worker2` hébergent les services « externes » de la section 4.3. Les fichiers sont dans `~/demos/avance/04/`.

---

## Sommaire

- [Pourquoi des patterns ?](#pourquoi-des-patterns-)
- [4.1. Stateless](#41-stateless)
  - [4.1.1. Principe et avantages](#411-principe-et-avantages)
  - [4.1.2. Externaliser l'état (bases de données, cache, stockage)](#412-externaliser-létat-bases-de-données-cache-stockage)
- [4.2. Sidecar](#42-sidecar)
  - [4.2.1. Principe](#421-principe)
  - [4.2.2. Exemples : collecte de logs, proxy](#422-exemples--collecte-de-logs-proxy)
- [4.3. Ambassador](#43-ambassador)
  - [4.3.1. Principe](#431-principe)
  - [4.3.2. Exemple : proxy vers un service externe](#432-exemple--proxy-vers-un-service-externe)
- [4.4. Init Container](#44-init-container)
  - [4.4.1. Principe](#441-principe)
  - [4.4.2. Exemples : migrations, attente de dépendances](#442-exemples--migrations-attente-de-dépendances)
  - [4.4.3. Mise en œuvre avec Docker et Compose](#443-mise-en-œuvre-avec-docker-et-compose)
- [4.5. Microservices](#45-microservices)
  - [4.5.1. Principe](#451-principe)
  - [4.5.2. Exemple polyglotte : Java, C# et Node](#452-exemple-polyglotte--java-c-et-node)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Pourquoi des patterns ?

Un **pattern** (*design pattern*, patron de conception) est une solution éprouvée à un problème récurrent, assez connue pour porter un nom. Les patterns de ce chapitre ont été formalisés en 2016 par Brendan Burns et David Oppenheimer (Google), dans l'article *Design patterns for container-based distributed systems*. Ils ont ensuite structuré Kubernetes (le *pod*, les *init containers*, les *sidecars*), mais ils s'appliquent à tout système de conteneurs, Docker et Compose compris.

L'idée commune : **un conteneur, une responsabilité**. Plutôt qu'une image qui fait tout (l'application, la rotation des journaux, le TLS, la connexion à la base de secours, les migrations…), on **compose** plusieurs conteneurs simples, chacun avec son image, son cycle de mise à jour et ses droits.

| Pattern | Problème résolu | Idée |
|---|---|---|
| **Stateless** | L'application ne peut tourner qu'en un seul exemplaire, et perd ses données au redémarrage | Sortir l'état du conteneur : celui-ci devient jetable et réplicable |
| **Sidecar** | Une fonction annexe (journaux, TLS, surveillance) alourdit l'application | Un conteneur auxiliaire, collé à l'application, qui partage ses volumes ou son réseau |
| **Ambassador** | L'application doit connaître l'adresse, la bascule, les secrets d'un service externe | Un proxy local qui représente le service externe |
| **Init container** | Une tâche doit être faite **avant** le démarrage (schéma, permissions, attente) | Un conteneur qui s'exécute jusqu'au bout, puis laisse la place |

```
                ┌─────────────────────── un « pod » logique ───────────────────────┐
                │                                                                   │
  init ──► ┌────┴─────┐  (1) s'exécute, se termine, puis l'application démarre      │
           │  init    │                                                             │
           └────┬─────┘                                                             │
                │      ┌──────────────┐  volume / réseau  ┌──────────────┐          │
  client ──────────────►  application  ◄─────────────────►    sidecar    │  (2)     │
                │      │  (stateless) │     partagés      │ logs, proxy  │          │
                │      └──────┬───────┘                   └──────────────┘          │
                │             │ localhost / nom local                               │
                │      ┌──────▼───────┐                                             │
                │      │ ambassadeur  │──────────────► service externe (3)          │
                │      └──────────────┘                (Redis, API, base…)          │
                └───────────────────────────────────────────────────────────────────┘
                           état : base, cache, stockage objet, hors du conteneur (4)
```

### L'application de démonstration

Toutes les démonstrations utilisent la même petite application Python, `patterns-app:1.0`, construite par le provisionnement à partir de `~/demos/avance/04/app/` (Flask servi par Waitress, utilisateur non privilégié `10001`, `HEALTHCHECK`). Son comportement se règle par des variables d'environnement :

| Route | Rôle | Variable |
|---|---|---|
| `GET /` | Incrémente un compteur de visites et affiche le conteneur qui répond | `STOCKAGE=memoire` (défaut) ou `redis`, `REDIS_HOST` |
| `GET /connexion/<nom>` | Ouvre une session, renvoie son identifiant | (même stockage) |
| `GET /moi` | Lit la session indiquée par l'en-tête `X-Session` | (même stockage) |
| `PUT /fichiers/<nom>`, `GET /fichiers` | Enregistre et liste des fichiers déposés | `FICHIERS_DIR` (défaut `/tmp/fichiers`) |
| `GET`, `POST /messages` | Lit et ajoute des messages dans PostgreSQL | `DATABASE_URL` |
| `GET /meteo` | Appelle une API externe | `API_URL` |
| `GET /health` | Contrôle de santé | |

Elle écoute sur `ECOUTE:8000` (défaut `0.0.0.0`) et écrit un journal des accès sur la sortie standard, ou dans `LOG_FILE` si la variable est définie.

---

## 4.1. Stateless

### 4.1.1. Principe et avantages

#### Qu'est-ce que l'état ?

L'**état** (*state*) d'une application, c'est toute information qui **survit à une requête** et dont une requête suivante a besoin :

| État | Exemple | Où il se cache souvent |
|---|---|---|
| Données métier | Commandes, utilisateurs, messages | Fichier SQLite dans le conteneur |
| Sessions | « Alice est connectée » | Dictionnaire en mémoire, fichiers de session PHP dans `/tmp` |
| Compteurs, files d'attente | Visites, tâches à traiter | Variable globale, liste en mémoire |
| Fichiers déposés | Avatars, factures PDF | Répertoire `uploads/` de l'application |
| Cache | Résultats de calcul | Mémoire du processus, disque local |

Une application **stateless** (sans état) ne garde **rien** de tout cela entre deux requêtes : chaque requête apporte ce dont elle a besoin (un identifiant de session, un jeton) et l'application va chercher le reste dans des **services d'état** externes. Une application **stateful** (avec état) conserve des données dans son processus ou son système de fichiers.

> 📌 **À retenir** : « stateless » ne veut pas dire « sans données ». L'application a des données, mais **elles ne vivent pas dans le conteneur**. Le conteneur devient interchangeable.

#### Ce que l'état local coûte : la démonstration

Lançons trois répliques de l'application derrière un répartiteur nginx, l'état restant **en mémoire** :

```
                          ┌──── app-1 (visites : 2, sessions : alice) ────┐
  curl ──► lb (nginx :8080) ┼──── app-2 (visites : 2, sessions : ∅)     ───┤ Chaque réplique a
                          └──── app-3 (visites : 2, sessions : ∅)     ────┘ SON état
```

```bash
cd ~/demos/avance/04/stateless
docker compose up -d --wait                       # 3 répliques de app (deploy.replicas), redis, lb

# Six visites : le répartiteur alterne entre les répliques
for i in 1 2 3 4 5 6; do curl -s localhost:8080/; done
```

```
[3bbc73264ce5] visite n° 1 (stockage : memoire)
[93950fc0734c] visite n° 1 (stockage : memoire)
[79071cf03279] visite n° 1 (stockage : memoire)
[3bbc73264ce5] visite n° 2 (stockage : memoire)
[93950fc0734c] visite n° 2 (stockage : memoire)
[79071cf03279] visite n° 2 (stockage : memoire)
```

Trois compteurs indépendants : le site affiche « 2 visites » alors qu'il en a reçu six. Avec une session, c'est plus visible encore :

```bash
S=$(curl -s localhost:8080/connexion/alice | awk '{print $NF}')   # Ouvre une session, garde son identifiant
for i in 1 2 3 4; do curl -s -H "X-Session: $S" localhost:8080/moi; done
```

```
[93950fc0734c] session inconnue : veuillez vous reconnecter
[79071cf03279] session inconnue : veuillez vous reconnecter
[3bbc73264ce5] bonjour alice
[93950fc0734c] session inconnue : veuillez vous reconnecter
```

L'utilisateur est « déconnecté » deux fois sur trois. De même, un fichier déposé n'est visible que de la réplique qui l'a reçu :

```bash
for i in 1 2 3; do curl -s -X PUT --data-binary "contenu" localhost:8080/fichiers/f$i.txt; done
for i in 1 2 3; do curl -s localhost:8080/fichiers; done
```

```
[79071cf03279] fichiers : f1.txt
[3bbc73264ce5] fichiers : f2.txt
[93950fc0734c] fichiers : f3.txt
```

Et un simple redémarrage efface tout ce qui est en mémoire :

```bash
docker compose restart app
sleep 2                                           # Le temps que l'application écoute à nouveau
curl -s localhost:8080/
```

```
[79071cf03279] visite n° 1 (stockage : memoire)
```

> 💡 Les fichiers, eux, ont survécu à ce `restart` : ils sont dans la **couche en écriture** du conteneur ([partie 1, chapitre 6](../01_Base/06_ImagesDocker.md)), qui existe tant que le conteneur n'est pas **recréé**. Mais une nouvelle version de l'image, un `docker compose up` après modification, un `down`, une tâche Swarm replanifiée sur un autre nœud recréent le conteneur : la couche en écriture disparaît.

#### Les avantages d'un conteneur stateless

| Avantage | Pourquoi l'absence d'état le permet |
|---|---|
| **Mise à l'échelle horizontale** | Ajouter une réplique ne crée pas de nouvelle « île » de données : `--scale app=10` suffit |
| **Répartition de charge simple** | N'importe quelle réplique peut traiter n'importe quelle requête : pas de sessions « collantes » |
| **Remplacement à volonté** | Un conteneur malade est tué et recréé sans perte (auto-réparation de Swarm, voir chapitre 6) |
| **Mises à jour progressives** | Les répliques sont remplacées une à une (*rolling update*, chapitre 6) sans déconnecter les utilisateurs |
| **Déplacement entre nœuds** | Une tâche peut être replanifiée sur un autre nœud : rien ne la lie au disque de l'ancien |
| **Reproductibilité** | Le conteneur est entièrement décrit par l'image et la configuration : pas de dérive |

C'est la logique « **bétail plutôt qu'animaux de compagnie** » (*cattle, not pets*) : on ne soigne pas un conteneur, on le remplace.

#### Les principes « Twelve-Factor App »

La méthode *The Twelve-Factor App* (Heroku, 2011) formalise ce qu'on attend d'une application conçue pour ces plateformes. Quatre de ses douze facteurs concernent directement l'état :

| Facteur | Règle | Traduction Docker |
|---|---|---|
| **III. Configuration** | Stockée dans l'environnement | Variables `-e`, `environment:`, *configs* et *secrets* (chapitre 8) ; une même image pour tous les environnements |
| **VI. Processus** | Processus sans état, rien de partagé | L'état va dans des **services externes** (facteur IV : *backing services*) |
| **IX. Jetable** (*disposability*) | Démarrage rapide, arrêt propre | Gestion de `SIGTERM` (chapitre 2), pas de longue initialisation |
| **XI. Journaux** | Flux d'événements sur la sortie standard | `docker logs`, *logging drivers* ; pas de fichier de log dans le conteneur (sinon : sidecar, [4.2.2](#422-exemples--collecte-de-logs-proxy)) |

#### Détecter l'état caché

| Indice | Vérification |
|---|---|
| L'application écrit dans son système de fichiers | `docker diff <conteneur>` liste les fichiers créés ou modifiés (`A`, `C`) |
| Elle ne supporte pas plusieurs répliques | Testez avec `--scale` et un répartiteur, comme ci-dessus |
| Les utilisateurs sont déconnectés après un déploiement | Sessions en mémoire ou dans `/tmp` |
| Elle a besoin d'un volume pour fonctionner | Ce volume **est** de l'état : il doit être géré comme tel |

Le moyen le plus sûr de prouver qu'un conteneur est sans état est de lui **interdire d'écrire** : système de fichiers racine en **lecture seule**, avec un `tmpfs` (en mémoire, vidé à chaque démarrage) pour les fichiers temporaires.

```bash
docker run --rm --read-only patterns-app:1.0 python -c "open('/tmp/x','w')"
```

```
OSError: [Errno 30] Read-only file system: '/tmp/x'
```

```bash
docker run --rm --read-only --tmpfs /tmp patterns-app:1.0 python -c "open('/tmp/x','w'); print('ok tmpfs')"
```

```
ok tmpfs
```

En Compose : `read_only: true` et `tmpfs: [/tmp]`. Toute écriture inattendue devient une **erreur visible** au lieu d'un état caché (c'est aussi une mesure de sécurité, voir chapitre 8).

> ⚠️ Les **sessions collantes** (*sticky sessions* : le répartiteur renvoie toujours un client vers la même réplique, par exemple `ip_hash` dans nginx) masquent le problème sans le résoudre : la session est perdue quand la réplique redémarre ou est remplacée, et la charge est mal répartie (avec `ip_hash`, tous les clients d'un même réseau `/24` ou derrière un même NAT arrivent sur la même réplique). C'est une béquille, pas une architecture.

---

### 4.1.2. Externaliser l'état (bases de données, cache, stockage)

#### Où mettre chaque type d'état

| Type d'état | Service externe | Exemples |
|---|---|---|
| Données métier, transactions | **Base de données** | PostgreSQL, MySQL/MariaDB, MongoDB ; service géré (RDS, Cloud SQL…) |
| Sessions, compteurs, cache, verrous | **Stockage clé-valeur en mémoire** | Redis, Valkey (fork open source de Redis), Memcached |
| Fichiers déposés, médias, sauvegardes | **Stockage objet** (API S3) | Amazon S3, Garage, SeaweedFS, Ceph RGW, MinIO |
| Fichiers partagés en mode fichier | **Système de fichiers réseau** | NFS, CephFS, EFS (volume Docker avec pilote `local` en NFS : chapitre 12) |
| Tâches à traiter | **File de messages** | RabbitMQ, Redis Streams, NATS, Kafka |
| Configuration et secrets | **Environnement, configs, secrets** | Variables, `docker config`, `docker secret` (chapitre 8), Vault |
| Journaux | **Système de collecte** | Sortie standard + *logging driver*, Loki, Elasticsearch (chapitre 9) |

> 💡 **Redis et Valkey** : Redis a quitté la licence BSD en 2024 (RSAL et SSPL), puis ajouté l'AGPL avec Redis 8 (2025). La Linux Foundation maintient **Valkey**, un fork sous licence BSD, compatible au niveau du protocole. Les démonstrations utilisent `redis:8-alpine` ; `valkey/valkey:8-alpine` le remplace sans modifier l'application.

> 💡 **Stockage objet** : l'application n'écrit plus de fichiers, elle envoie des **objets** par HTTP (`PUT`, `GET`) à un service compatible S3, qui gère la réplication et la durabilité. C'est la solution standard pour les fichiers déposés. MinIO, longtemps la référence auto-hébergée, a cessé fin 2025 de publier des images Docker de son édition communautaire : Garage ou SeaweedFS sont des alternatives.

#### L'application, avec l'état dans Redis

L'application de démonstration sait stocker son compteur et ses sessions dans Redis (`STOCKAGE=redis`). Le fichier `~/demos/avance/04/stateless/compose.yaml` :

```yaml
name: stateless

services:
  app:
    build: ../app
    image: patterns-app:1.0
    environment:
      STOCKAGE: ${STOCKAGE:-memoire}        # memoire | redis
      REDIS_HOST: redis
    deploy:
      replicas: 3

  redis:
    image: redis:8-alpine
    command: ["redis-server", "--appendonly", "yes"]   # Persistance sur disque (AOF)
    volumes:
      - redis-data:/data

  lb:
    image: nginx:1.28-alpine
    ports:
      - "8080:80"
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro
    depends_on:
      - app

volumes:
  redis-data:
```

```bash
STOCKAGE=redis docker compose up -d --wait     # Recrée les répliques avec STOCKAGE=redis
sleep 6                                        # Le répartiteur relit le DNS (voir plus bas)
for i in 1 2 3 4 5 6; do curl -s localhost:8080/; done
S=$(curl -s localhost:8080/connexion/alice | awk '{print $NF}')
for i in 1 2 3; do curl -s -H "X-Session: $S" localhost:8080/moi; done
```

```
[754b33ddc76e] visite n° 1 (stockage : redis)
[30131c2d5a62] visite n° 2 (stockage : redis)
[e9b9adf23af0] visite n° 3 (stockage : redis)
[754b33ddc76e] visite n° 4 (stockage : redis)
[30131c2d5a62] visite n° 5 (stockage : redis)
[e9b9adf23af0] visite n° 6 (stockage : redis)
[30131c2d5a62] bonjour alice
[e9b9adf23af0] bonjour alice
[754b33ddc76e] bonjour alice
```

Un seul compteur, une session reconnue par toutes les répliques. On peut maintenant **mettre à l'échelle**, **tuer** et **recréer** les conteneurs :

```bash
STOCKAGE=redis docker compose up -d --scale app=5     # Cinq répliques
sleep 6                                                # Le répartiteur les découvre (DNS, voir ci-dessous)
for i in $(seq 10); do curl -s localhost:8080/; done | cut -c1-15 | sort | uniq -c
```

```
      2 [30131c2d5a62]
      2 [754b33ddc76e]
      2 [b8ebe2ebfe86]
      2 [c4bacfaefd64]
      2 [e9b9adf23af0]
```

```bash
docker kill stateless-app-1                           # Une réplique « tombe »
curl -s -H "X-Session: $S" localhost:8080/moi         # La session est toujours là

STOCKAGE=redis docker compose down                    # Tout est supprimé… sauf le volume de Redis
STOCKAGE=redis docker compose up -d --wait
sleep 6
curl -s localhost:8080/
curl -s -H "X-Session: $S" localhost:8080/moi
```

```
[c4bacfaefd64] bonjour alice
[5755bbb4fa52] visite n° 22 (stockage : redis)
[b4f01e3b2834] bonjour alice
```

Les conteneurs de l'application ont tous été recréés : le compteur et la session sont intacts, car ils étaient dans Redis, et Redis les a écrits dans son volume.

> 📌 **À retenir** : l'état n'a pas disparu, il a **déménagé** dans un service spécialisé. Les conteneurs de l'application deviennent jetables ; le service d'état, lui, reste précieux.

#### Le répartiteur et la découverte des répliques

Le DNS intégré de Docker répond au nom d'un service Compose par **l'adresse de chacune de ses répliques**. Le répartiteur doit relire ce nom régulièrement, sinon il ne voit ni les nouvelles répliques ni la disparition des anciennes. Depuis nginx 1.27.3 (donc dans la branche stable 1.28), le paramètre `resolve` d'un `upstream` le fait sans nginx Plus :

```nginx
# ~/demos/avance/04/stateless/nginx.conf
resolver 127.0.0.11 valid=5s;      # DNS intégré de Docker, relu toutes les 5 secondes

upstream app {
    zone app 64k;                  # Zone partagée : nécessaire pour « resolve »
    server app:8000 resolve;       # Suit les ajouts et retraits de répliques
}

server {
    listen 80;
    location / {
        proxy_pass http://app;
    }
}
```

> ⚠️ On ne peut pas publier un **port fixe** sur un service répliqué sur un même hôte : la deuxième réplique ne peut pas réserver le même port.
>
> ```
> Error response from daemon: failed to set up container networking: driver failed programming
> external connectivity on endpoint pp-app-2 (8e34d5…): Bind for 0.0.0.0:8090 failed: port is already allocated
> ```
>
> D'où le répartiteur, seul à publier un port. Dans Swarm, le *routing mesh* joue ce rôle (chapitres 6 et 7).

> ⚠️ Le répartiteur ne relit le DNS que toutes les 5 secondes (`valid=5s`). Juste après une recréation des répliques, il connaît encore les **anciennes** adresses et répond `502 Bad Gateway`, même si `docker compose up --wait` a rendu la main : d'où les `sleep 6` ci-dessus. De même, après le `docker kill`, une requête peut recevoir une erreur `502` : nginx ne détecte la réplique morte qu'en tentant de s'y connecter. Un orchestrateur réduit cette fenêtre en retirant la tâche du DNS dès son arrêt ; un arrêt **propre** (`SIGTERM`, chapitre 2) l'évite presque complètement.

#### Le reste de l'état : fichiers et services d'état

Dans l'exemple, les **fichiers** déposés sont toujours écrits dans le conteneur (`/tmp/fichiers`). Deux solutions :

| Solution | Portée | Limite |
|---|---|---|
| **Volume nommé partagé** monté par toutes les répliques | Un seul hôte | Un volume `local` n'existe que sur son nœud ; écritures concurrentes à gérer |
| **Volume réseau** (NFS, CephFS) | Plusieurs nœuds | Performances, verrouillage, disponibilité du serveur de fichiers |
| **Stockage objet** (API S3) | Partout | Modifier l'application pour utiliser l'API S3 au lieu du système de fichiers |

Les **services d'état** eux-mêmes (PostgreSQL, Redis) restent des conteneurs **avec état** : ils ne se répliquent pas avec `--scale`. Deux conteneurs PostgreSQL sur le même volume corrompent la base ; deux conteneurs sur deux volumes sont deux bases différentes. Pour eux :

- **un seul exemplaire**, avec un **volume** et des **sauvegardes** (chapitre 12) ;
- un **placement fixe** sur le nœud qui porte le volume (contraintes de placement, chapitre 6) ;
- la **haute disponibilité** passe par les mécanismes du logiciel (réplication PostgreSQL, Redis Sentinel), pas par Docker ;
- en production, souvent un **service géré** par le fournisseur de cloud.

> 📌 **À retenir** : on conçoit un système conteneurisé en séparant clairement les **services sans état** (nombreux, jetables, mis à l'échelle par l'orchestrateur) et les **services d'état** (peu nombreux, protégés, sauvegardés).

---

## 4.2. Sidecar

### 4.2.1. Principe

Un **sidecar** (side-car : le panier attaché au côté d'une moto) est un conteneur **auxiliaire** qui accompagne le conteneur principal pour lui ajouter une fonction, **sans modifier son image**. Il partage avec lui une partie de son environnement : un **volume**, l'**espace de noms réseau** (*network namespace*), parfois l'espace des **processus** (*PID namespace*).

```
  ┌──────────────── espace réseau partagé (même IP, même localhost) ─────────────────┐
  │   ┌──────────────────────┐      127.0.0.1:8000      ┌──────────────────────┐     │
  │   │  application         │◄─────────────────────────│  sidecar proxy       │◄─── :80 (clients)
  │   │  écrit acces.log ────┼──┐                       └──────────────────────┘     │
  │   └──────────────────────┘  │  volume « journaux »  ┌──────────────────────┐     │
  │                             └──────────────────────►│  sidecar journaux    │──► stdout / collecte
  │                                                     └──────────────────────┘     │
  └──────────────────────────────────────────────────────────────────────────────────┘
```

> 📌 **À retenir** — Le sidecar est l'une des **bonnes pratiques majeures** de l'architecture conteneurisée. Il prolonge la règle « **un conteneur, une responsabilité** » ([Pourquoi des patterns ?](#pourquoi-des-patterns-)) : plutôt que d'alourdir l'image de l'application avec des fonctions transversales (journaux, TLS, surveillance, chiffrement réseau), on les déporte dans un conteneur annexe, **réutilisable** et **mis à jour indépendamment**. C'est si fondamental que Kubernetes en a fait une primitive de première classe (sidecars « natifs », [tableau ci-dessous](#les-limites-des-sidecars-avec-docker)) ; les maillages de services (*service meshes* comme Istio/Linkerd) reposent entièrement dessus. Retenez cependant la hiérarchie : **mieux vaut une fonction native** (les journaux sur la sortie standard, facteur XI) **qu'un sidecar**, et un **sidecar** qu'une fonction codée en dur dans l'application.

#### Pourquoi un conteneur séparé ?

| Intérêt | Exemple |
|---|---|
| **Séparation des responsabilités** | L'équipe de l'application ne gère pas la configuration TLS |
| **Réutilisation** | Le même sidecar de journaux sert pour toutes les applications, quel que soit leur langage |
| **Cycles de mise à jour indépendants** | Mettre à jour nginx (faille TLS) sans reconstruire ni retester l'application |
| **Isolation des ressources et des droits** | Le sidecar peut avoir ses propres limites CPU/mémoire et un autre utilisateur |
| **Image de l'application minimale** | Pas d'outils de collecte ni de proxy dans l'image (chapitre 2) |

#### Les mécanismes de partage dans Docker

Docker n'a pas de notion de *pod* (groupe de conteneurs partageant leurs espaces de noms, l'unité de base de Kubernetes). On assemble le sidecar à la main, avec les mécanismes suivants :

| Partage | `docker run` | Compose | Effet |
|---|---|---|---|
| **Volume** | `-v journaux:/var/log/app` dans les deux conteneurs | même volume nommé dans les deux services | Les deux voient les mêmes fichiers |
| Tous les volumes d'un autre conteneur | `--volumes-from app` | `volumes_from: [app]` | Reprend tous les montages (rarement souhaitable) |
| **Réseau** | `--network container:app` | `network_mode: "service:app"` | Même interface, même IP, même `localhost`, mêmes ports |
| **Processus** | `--pid container:app` | `pid: "service:app"` | Le sidecar voit (et peut signaler) les processus de l'application |
| Mémoire partagée (IPC) | `--ipc container:app` | `ipc: "service:app"` | Segments de mémoire partagée communs |

> 💡 Le partage de l'espace réseau, c'est exactement ce que fait un *pod* Kubernetes : tous ses conteneurs partagent un espace réseau, créé par un conteneur minimal invisible (le conteneur *pause*). Dans Docker, c'est l'**application** qui crée l'espace réseau, et le sidecar s'y greffe.

#### Les limites des sidecars avec Docker

Sans *pod*, les cycles de vie ne sont pas liés : Docker ne sait pas que le sidecar « appartient » à l'application.

1. **Les ports se publient sur le conteneur qui possède l'espace réseau** : dans `network_mode: "service:app"`, `ports:` est interdit sur le sidecar ; on publie le port du proxy… sur le service `app`.
2. **Redémarrer l'application casse le sidecar réseau** : un conteneur qui redémarre reçoit un **nouvel** espace réseau ; le sidecar reste attaché à l'ancien, vide. Compose sait redémarrer le sidecar avec l'application si on le lui demande (`depends_on` avec `restart: true`), mais seulement pour les opérations faites **par Compose** : un `docker restart` ou un redémarrage automatique (`restart: always`) ne le fait pas (démonstration en [4.2.2](#422-exemples--collecte-de-logs-proxy)).
3. **Swarm ignore `network_mode`** : un `docker stack deploy` affiche `Ignoring unsupported options: network_mode`, et le « sidecar » devient un service indépendant, placé sur n'importe quel nœud. Swarm ne garantit pas non plus que deux services soient placés **ensemble** (pas de co-localisation).

| Besoin | Docker / Compose | Swarm | Kubernetes |
|---|---|---|---|
| Partager un volume | Volume nommé | Volume `local` : seulement si même nœud (non garanti) | `emptyDir` dans le pod |
| Partager le réseau | `network_mode: service:` | Non (ignoré) | Natif (pod) |
| Cycle de vie commun | Partiel (`depends_on.restart`) | Non | Natif ; sidecars « natifs » depuis la 1.29 (GA en 1.33) |

> 💡 Dans Swarm, on remplace le sidecar par un **agent global** (un conteneur par nœud : collecteur de journaux, agent de Portainer du chapitre 1, exportateur de métriques), par un **proxy sur le réseau overlay** devant le service, par un **service apparié par numéro de tâche** (`{{.Task.Slot}}`, exemple de l'exportateur de métriques en [4.2.2](#422-exemples--collecte-de-logs-proxy)), ou en intégrant la fonction à l'image. Le chapitre 15 montre les pods de Kubernetes.

---

### 4.2.2. Exemples : collecte de logs, proxy

Le fichier `~/demos/avance/04/sidecar/compose.yaml` associe à l'application **deux sidecars** :

```yaml
name: sidecar

services:
  app:
    image: patterns-app:1.0
    environment:
      ECOUTE: 127.0.0.1                     # Joignable seulement depuis son espace réseau
      LOG_FILE: /var/log/app/acces.log      # Journal écrit dans un fichier, pas sur stdout
    volumes:
      - journaux:/var/log/app
    ports:
      - "8080:80"                           # Port du proxy : l'espace réseau est celui de app

  journaux:                                 # Sidecar 1 : renvoie le fichier sur sa sortie standard
    image: alpine:3.22
    command: ["tail", "-n", "+1", "-F", "/var/log/app/acces.log"]
    volumes:
      - journaux:/var/log/app:ro
    depends_on:
      app:
        condition: service_healthy          # Le fichier existe quand l'application est prête

  proxy:                                    # Sidecar 2 : proxy dans l'espace réseau de app
    image: nginx:1.28-alpine
    network_mode: "service:app"
    volumes:
      - ./proxy.conf:/etc/nginx/conf.d/default.conf:ro
    depends_on:
      app:
        condition: service_started
        restart: true                       # Redémarré avec app : il doit rejoindre son nouvel espace réseau

volumes:
  journaux:
```

#### Sidecar de collecte de journaux

Beaucoup d'applications (anciennes, ou mal conteneurisées) écrivent leurs journaux dans un **fichier**. `docker logs` ne montre alors rien :

```bash
cd ~/demos/avance/04/sidecar
docker compose up -d --wait
curl -s localhost:8080/ ; curl -s localhost:8080/fichiers
sleep 2                                    # tail -F relit le fichier chaque seconde
docker compose logs app
```

```
app-1  | Écoute sur 127.0.0.1:8000, stockage : memoire
```

Le sidecar `journaux` lit le fichier dans le volume partagé et le recopie sur **sa** sortie standard, où Docker le récupère :

```bash
docker compose logs journaux
```

```
journaux-1  | dfd0b915654a 127.0.0.1 GET /health -> 200
journaux-1  | dfd0b915654a 127.0.0.1 GET / -> 200
journaux-1  | dfd0b915654a 127.0.0.1 GET /fichiers -> 200
```

> 💡 `tail -F` (et non `-f`) suit le fichier **par son nom** : il continue après une rotation, et attend qu'il apparaisse. Ici, `condition: service_healthy` garantit que l'application a déjà créé le fichier ; `-n +1` le lit depuis le début. Le sidecar monte le volume en lecture seule (`:ro`).

En production, le sidecar n'est pas `tail` mais un **collecteur** qui analyse les lignes et les envoie à un système central (chapitre 9) :

| Outil | Rôle |
|---|---|
| **Fluent Bit** | Collecteur léger (CNCF) : lit des fichiers, analyse, envoie vers Loki, Elasticsearch, S3… |
| **Vector** | Collecteur et transformateur de journaux et de métriques |
| **Promtail / Grafana Alloy** | Agents d'envoi vers Loki |

> ⚠️ Le sidecar de journaux est une **solution de rattrapage**. Une application conteneurisée doit écrire sur sa **sortie standard** (facteur XI) : Docker collecte alors les journaux sans sidecar, avec ses *logging drivers*, et il n'y a pas de fichier qui grossit dans un volume. Pensez aussi à la **rotation** du fichier (sinon il remplit le volume) : c'est l'application, ou un autre sidecar, qui doit la faire.

#### Sidecar proxy

L'application écoute **seulement sur `127.0.0.1:8000`** : elle est injoignable depuis le réseau, même depuis un autre conteneur. Le sidecar nginx partage son espace réseau (`network_mode: "service:app"`) et la joint par `127.0.0.1`. Il ajoute ce que l'application ne fait pas :

```nginx
# ~/demos/avance/04/sidecar/proxy.conf
server {
    listen 80;

    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;
    add_header X-Servi-Par "proxy sidecar" always;

    location = /health {
        return 403;                  # Réservé à l'orchestrateur, pas exposé à l'extérieur
    }
    location / {
        limit_except GET { deny all; }       # Lecture seule depuis l'extérieur
        proxy_pass http://127.0.0.1:8000;
    }
}
```

```bash
curl -si localhost:8080/ | head -12
```

```
HTTP/1.1 200 OK
Server: nginx/1.28.3
Date: Tue, 20 Oct 2026 07:41:59 GMT
Content-Type: text/html; charset=utf-8
Content-Length: 49
Connection: keep-alive
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
X-Servi-Par: proxy sidecar

[dfd0b915654a] visite n° 2 (stockage : memoire)
```

```bash
curl -s -o /dev/null -w "health: %{http_code}\n" localhost:8080/health
curl -s -o /dev/null -w "PUT: %{http_code}\n" -X PUT --data x localhost:8080/fichiers/a
```

```
health: 403
PUT: 403
```

Les deux conteneurs partagent bien le même espace réseau : même nom d'hôte, mêmes ports en écoute.

```bash
docker compose exec proxy sh -c 'hostname; netstat -tln'
docker compose exec app hostname
```

```
dfd0b915654a
Active Internet connections (only servers)
Proto Recv-Q Send-Q Local Address           Foreign Address         State
tcp        0      0 127.0.0.11:36331        0.0.0.0:*               LISTEN
tcp        0      0 0.0.0.0:80              0.0.0.0:*               LISTEN
tcp        0      0 127.0.0.1:8000          0.0.0.0:*               LISTEN
dfd0b915654a
```

Le port `80` est celui de nginx, `127.0.0.1:8000` celui de l'application, `127.0.0.11` le DNS intégré de Docker. Depuis l'hôte, l'adresse IP du conteneur répond sur le port 80 (nginx) mais pas sur le port 8000.

| Usage d'un sidecar proxy | Exemple |
|---|---|
| **Terminaison TLS** | L'application parle HTTP ; le sidecar présente le certificat |
| **En-têtes de sécurité, filtrage** | Comme ci-dessus ; limitation de débit (`limit_req`) |
| **Authentification** | `oauth2-proxy` devant une application sans authentification |
| **Maillage de services** (*service mesh*) | Envoy injecté à côté de chaque service (Istio, Linkerd sur Kubernetes) : TLS mutuel, métriques, nouvelles tentatives |

#### Le piège du redémarrage

```bash
docker compose restart app       # Compose redémarre aussi proxy (depends_on … restart: true)
sleep 2
curl -s -m 3 localhost:8080/
```

```
 Container sidecar-app-1 Restarting
 Container sidecar-app-1 Started
 Container sidecar-proxy-1 Restarting
 Container sidecar-proxy-1 Started
[dfd0b915654a] visite n° 1 (stockage : memoire)
```

```bash
docker restart sidecar-app-1     # Redémarrage hors de Compose
sleep 2
curl -s -m 3 localhost:8080/ || echo "échec après docker restart"
```

```
échec après docker restart
```

Le conteneur `app` a un nouvel espace réseau ; `proxy` est resté dans l'ancien. Seul un redémarrage du sidecar le répare (`docker compose restart proxy`). C'est la principale fragilité des sidecars réseau sans *pod*.

#### Sidecar exportateur de métriques : une application répliquée

Prometheus (chapitre 9) **interroge** des cibles qui exposent leurs métriques au format texte sur `/metrics`. nginx ne parle pas ce format : il fournit seulement une page d'état (`stub_status`, compteurs de connexions et de requêtes). Un **exportateur** (*exporter*), ici `nginx/nginx-prometheus-exporter`, lit cette page et la traduit. Placé dans l'espace réseau de nginx, c'est un sidecar (plus précisément un **adaptateur**, voir [plus bas](#sidecar-ambassadeur-adaptateur)) : la page d'état reste réservée à `127.0.0.1`, et seul le port de l'exportateur (`9113`) est joignable.

```
  ┌────────── réplique web-1 (un espace réseau) ──────────┐
  │  nginx :80  ──  stub_status 127.0.0.1:8080            │
  │                      ▲                                │
  │  exportateur :9113 ──┘  (sidecar)                     │◄──┐
  └───────────────────────────────────────────────────────┘   │
  ┌────────── réplique web-2 ─────────────────────────────┐   │  scrape :9113
  │  nginx :80  +  exportateur :9113                      │◄──┤  de chaque adresse
  └───────────────────────────────────────────────────────┘   │  de « web »
  ┌────────── réplique web-3 ─────────────────────────────┐   │
  │  nginx :80  +  exportateur :9113                      │◄──┤
  └───────────────────────────────────────────────────────┘   │
         ▲  alias DNS commun « web »                     ┌────┴───────┐
  lb :8080 (répartiteur)                                 │ Prometheus │
                                                         └────────────┘
```

Les métriques utiles sont celles **de chaque réplique** : une instance saturée ou en panne doit se voir. Un exportateur unique, placé derrière le répartiteur, interrogerait une réplique au hasard à chaque passage et mélangerait leurs compteurs.

##### Le piège : `deploy.replicas` sur l'application et sur le sidecar

L'idée naturelle est de répliquer les deux services (`~/demos/avance/04/metriques/piege/compose.yaml`) :

```yaml
services:
  web:
    image: nginx:1.28-alpine
    deploy:
      replicas: 3
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro

  exporter:
    image: nginx/nginx-prometheus-exporter:1.5.4
    network_mode: "service:web"      # Quel conteneur « web », parmi les trois ?
    command: ["--nginx.scrape-uri=http://127.0.0.1:8080/stub_status"]
    deploy:
      replicas: 3
```

```bash
docker compose up -d; sleep 3
docker compose ps -a --format "{{.Name}}\t{{.Status}}"
for n in 1 2 3; do printf "web-%s %s\n" $n $(docker inspect -f "{{.Id}}" piege-web-$n | cut -c1-12); done
for n in 1 2 3; do printf "exporter-%s -> %s\n" $n $(docker inspect -f "{{.HostConfig.NetworkMode}}" piege-exporter-$n | cut -c1-22); done
docker compose logs exporter | grep ERROR
```

```
piege-exporter-1	Up 3 seconds
piege-exporter-2	Exited (1) 3 seconds ago
piege-exporter-3	Exited (1) 3 seconds ago
piege-web-1	Up 3 seconds
piege-web-2	Up 3 seconds
piege-web-3	Up 3 seconds
web-1 b2982f40f43d
web-2 b031ef496277
web-3 109f78d1364e
exporter-1 -> container:b2982f40f43d
exporter-2 -> container:b2982f40f43d
exporter-3 -> container:b2982f40f43d
exporter-2  | time=2026-12-07T14:20:36.950Z level=ERROR source=exporter.go:214 msg="HTTP server failed" error="listen tcp :9113: bind: address already in use"
exporter-3  | time=2026-12-07T14:20:37.016Z level=ERROR source=exporter.go:214 msg="HTTP server failed" error="listen tcp :9113: bind: address already in use"
```

`network_mode: "service:web"` désigne **un** conteneur du service, choisi par Compose, et non « le conteneur de même numéro ». Ici, les trois exportateurs ont rejoint `web-1` : le premier écoute sur 9113, les deux autres s'arrêtent (port déjà pris dans cet espace réseau), et `web-2`, `web-3` ne sont pas surveillés. Le choix n'est **pas déterministe** : lors d'un autre essai, deux exportateurs ont rejoint `web-3`, et c'est `web-2` qui est resté sans sidecar.

> ⚠️ Docker n'a pas de *pod* : il n'existe aucun moyen de répliquer **ensemble** une application et son sidecar. Kubernetes réplique le *pod* entier (nginx + exportateur), et le problème disparaît (chapitre 15).

##### La solution : un couple par réplique

On déclare les répliques **une par une**, chacune avec son sidecar. Les **ancres YAML** évitent de répéter la configuration (`&web` nomme un bloc, `<<: *web` le recopie et permet d'y ajouter des clés ; Compose ignore les clés de premier niveau qui commencent par `x-`, ce qui en fait des modèles), et un **alias réseau** commun (`web`) permet au répartiteur comme à Prometheus de les trouver toutes (`~/demos/avance/04/metriques/compose.yaml`) :

```yaml
name: metriques

# Modèles réutilisés (ancres YAML) : une réplique = un couple nginx + exportateur
x-web: &web
  image: nginx:1.28-alpine
  volumes:
    - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro
  networks:
    default:
      aliases: [web]                 # Même nom DNS pour les trois répliques

x-exporter: &exporter
  image: nginx/nginx-prometheus-exporter:1.5.4
  command: ["--nginx.scrape-uri=http://127.0.0.1:8080/stub_status"]

services:
  web-1:
    <<: *web
    hostname: web-1
  exporter-1:
    <<: *exporter
    network_mode: "service:web-1"    # Sidecar : espace réseau de SA réplique
    depends_on:
      web-1: { condition: service_started, restart: true }

  web-2:
    <<: *web
    hostname: web-2
  exporter-2:
    <<: *exporter
    network_mode: "service:web-2"
    depends_on:
      web-2: { condition: service_started, restart: true }

  web-3:
    <<: *web
    hostname: web-3
  exporter-3:
    <<: *exporter
    network_mode: "service:web-3"
    depends_on:
      web-3: { condition: service_started, restart: true }

  lb:                                # Répartiteur : upstream « web:80 resolve » (voir 4.1)
    image: nginx:1.28-alpine
    volumes:
      - ./lb.conf:/etc/nginx/conf.d/default.conf:ro
    ports:
      - "8080:80"
    depends_on: [web-1, web-2, web-3]

  prometheus:
    image: prom/prometheus:v3.6.0
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml:ro
    ports:
      - "9090:9090"
```

La configuration de nginx sépare le site public de la page d'état :

```nginx
# nginx.conf : site public (port 80) + page d'état réservée au sidecar (port 8080)
server {
    listen 80;
    default_type text/plain;
    location / {
        return 200 "réponse de $hostname\n";
    }
}
server {
    listen 8080;
    location = /stub_status {
        stub_status;
        allow 127.0.0.1;             # Seul un conteneur du même espace réseau (le sidecar) y accède
        deny all;
    }
}
```

Prometheus découvre les cibles par le **DNS** : chaque adresse de l'alias `web` devient une cible, sur le port de l'exportateur.

```yaml
# prometheus.yml
global:
  scrape_interval: 5s

scrape_configs:
  - job_name: nginx
    dns_sd_configs:                  # Découverte par DNS : une cible par adresse de l'alias « web »
      - names: ["web"]
        type: A
        port: 9113                   # Port de l'exportateur, dans l'espace réseau de chaque réplique
        refresh_interval: 10s
```

```bash
cd ~/demos/avance/04/metriques
docker compose up -d --wait
for i in $(seq 1 30); do curl -s localhost:8080; done | sort | uniq -c
docker compose exec lb wget -qO- -T2 http://web-1:8080/stub_status          # Depuis un autre conteneur
```

```
     10 réponse de web-1
     10 réponse de web-2
     10 réponse de web-3
wget: server returned error: HTTP/1.1 403 Forbidden
```

```bash
for i in $(seq 1 300); do curl -s -o /dev/null localhost:8080; done; sleep 6
curl -s localhost:9090/api/v1/targets | jq -r '.data.activeTargets[] | [.labels.instance, .health] | @tsv'
curl -s localhost:9090/api/v1/query \
  --data-urlencode 'query=sum by (instance) (increase(nginx_http_requests_total[1m]))' \
  | jq -r '.data.result[] | [.metric.instance, (.value[1]|tonumber|floor)] | @tsv'
docker run --rm --network container:metriques-web-3-1 nicolaka/netshoot \
  curl -s localhost:9113/metrics | grep -E "^nginx_(up|http_requests_total|connections_active)"
```

```
172.18.0.4:9113	up
172.18.0.5:9113	up
172.18.0.3:9113	up
172.18.0.3:9113	129
172.18.0.5:9113	130
172.18.0.4:9113	123
nginx_connections_active 1
nginx_http_requests_total 130
nginx_up 1
```

Trois cibles, une par réplique, et la charge répartie se lit **réplique par réplique** (les compteurs incluent aussi les lectures de `stub_status` par l'exportateur).

> 💡 Les cibles sont désignées par leur adresse IP. Pour des noms lisibles, on peut lister les cibles à la main (`static_configs` avec `web-1:9113`, `web-2:9113`…) : chaque exportateur répond sous le nom de **sa** réplique, puisqu'il partage son espace réseau. On perd alors la découverte automatique.

##### Le même piège de redémarrage

```bash
docker stop metriques-web-2-1; sleep 16       # La réplique disparaît du DNS : sa cible aussi
docker compose up -d; sleep 16                 # web-2 revient… pas son sidecar
curl -s localhost:9090/api/v1/targets | jq -r '.data.activeTargets[] | [.labels.instance, .health] | @tsv'
docker compose restart exporter-2              # Le sidecar rejoint le nouvel espace réseau
```

```
 Container metriques-exporter-2-1 Running
 Container metriques-web-2-1 Starting
 Container metriques-web-2-1 Started
172.18.0.5:9113	up
172.18.0.3:9113	down
172.18.0.4:9113	up
```

`web-2` a un **nouvel** espace réseau ; `exporter-2` tourne toujours (`Running`) dans l'ancien, et Prometheus marque la cible `down`. `depends_on … restart: true` ne s'applique qu'à `docker compose restart` ; après `docker compose restart exporter-2`, les trois cibles sont de nouveau `up`.

##### Dans Swarm : apparier par le numéro de tâche

Swarm ignore `network_mode` ([4.2.1](#421-principe)) : le sidecar réseau est impossible. Le pattern courant en production consiste à **remplacer le partage d'espace réseau par une convention de nommage**. Chaque tâche d'un service a un **numéro** (*slot*) : `1`, `2`, `3`… Swarm le **conserve** quand il remplace une tâche (panne, mise à jour). Les modèles (*templates*) de Swarm permettent de l'utiliser dans `hostname` et dans les variables d'environnement :

- la réplique N de nginx s'appelle `web-N` (`hostname: "web-{{.Task.Slot}}"`), nom que le DNS de Swarm résout sur les réseaux de la stack (relevé sur Docker 29) ;
- la tâche N de l'exportateur lit `http://web-N:8080/stub_status`.

```
  réseau « public »                 réseau « supervision » (10.20.0.0/24)
  ─────────────────                 ───────────────────────────────────────────────
  :8080 (ingress) ──► web-1 ──────── :8080 stub_status ◄── exporter.1 (slot 1) ◄──┐
                  ──► web-2 ──────── :8080 stub_status ◄── exporter.2 (slot 2) ◄──┤ Prometheus
                  ──► web-3 ──────── :8080 stub_status ◄── exporter.3 (slot 3) ◄──┘ tasks.exporter
```

Version simplifiée (`~/demos/avance/04/metriques/swarm/stack.yaml`) :

```yaml
# docker stack deploy -c stack.yaml metriques
configs:
  nginx_conf:
    file: ./nginx.conf
  prometheus_conf:
    file: ./prometheus.yml

services:
  web:
    image: nginx:1.28-alpine
    hostname: "web-{{.Task.Slot}}"   # Nom stable par réplique : web-1, web-2, web-3 (résolu par le DNS)
    configs:
      - source: nginx_conf
        target: /etc/nginx/conf.d/default.conf
    networks: [public, supervision]
    ports:
      - "8080:80"
    deploy:
      replicas: &replicas 3

  exporter:
    image: nginx/nginx-prometheus-exporter:1.5.4
    environment:                     # Modèles Swarm : la tâche N lit la réplique web-N
      SCRAPE_URI: "http://web-{{.Task.Slot}}:8080/stub_status"
      CONST_LABELS: "replique=web-{{.Task.Slot}}"   # Étiquette ajoutée à chaque métrique
    networks: [supervision]
    deploy:
      replicas: *replicas            # Même nombre de répliques que web (ancre YAML)
      resources:
        limits: { cpus: "0.1", memory: 32M }

  prometheus:
    image: prom/prometheus:v3.6.0
    configs:
      - source: prometheus_conf
        target: /etc/prometheus/prometheus.yml
    networks: [supervision]
    ports:
      - "9090:9090"

networks:
  public:
    driver: overlay
    attachable: true                 # Pour les tests avec netshoot
  supervision:
    driver: overlay
    attachable: true
    ipam:
      config:
        - subnet: 10.20.0.0/24       # Sous-réseau fixe : autorisé par nginx.conf
```

La page d'état n'est plus sur `127.0.0.1` : elle est lue **par le réseau**. On la réserve au réseau de supervision, dont on fixe le sous-réseau :

```nginx
server {
    listen 8080;
    location = /stub_status {
        stub_status;
        allow 10.20.0.0/24;          # Réseau « supervision » seulement
        deny all;
    }
}
```

Prometheus interroge `tasks.exporter` (une adresse par tâche, voir chapitre 7) ; l'étiquette `replique` vient de l'exportateur lui-même.

```bash
docker run --rm --network metriques_public nicolaka/netshoot \
  curl -s -o /dev/null -w "depuis public : %{http_code}\n" web-1:8080/stub_status
docker run --rm --network metriques_supervision nicolaka/netshoot \
  curl -s -o /dev/null -w "depuis supervision : %{http_code}\n" web-1:8080/stub_status
for i in $(seq 1 300); do curl -s -o /dev/null localhost:8080; done; sleep 8
curl -s localhost:9090/api/v1/query \
  --data-urlencode 'query=sum by (replique) (increase(nginx_http_requests_total[1m]))' \
  | jq -r '.data.result[] | [.metric.replique, (.value[1]|tonumber|floor)] | @tsv' | sort
```

```
depuis public : 403
depuis supervision : 200
web-1	124
web-2	120
web-3	133
```

Robustesse : une tâche tuée est remplacée **avec le même numéro**, donc le même nom ; l'exportateur la retrouve sans intervention. En revanche, changer le nombre de répliques d'**un seul** des deux services casse l'appariement :

```bash
docker rm -f $(docker ps -q --filter name=metriques_web.2); sleep 15
curl -s localhost:9090/api/v1/query --data-urlencode 'query=nginx_up' \
  | jq -r '.data.result[] | [.metric.replique, .value[1]] | @tsv' | sort
docker service scale -d metriques_web=2; sleep 15
curl -s localhost:9090/api/v1/query --data-urlencode 'query=nginx_up' \
  | jq -r '.data.result[] | [.metric.replique, .value[1]] | @tsv' | sort
```

```
web-1	1
web-2	1
web-3	1
web-1	1
web-2	1
web-3	0
```

L'exportateur 3 interroge une réplique qui n'existe plus (`nginx_up 0`, erreurs `error getting stats` dans ses journaux). Un `docker stack deploy` rétablit les deux services à 3.

##### Ce pattern est-il propre ?

Oui, **à condition** de respecter quelques règles ; il est alors robuste et répandu. Mais l'appariement repose sur une **convention**, que rien dans Swarm ne vérifie. Les erreurs ci-dessous ont été relevées dans des stacks réelles :

| Règle | Pourquoi | Erreur fréquente |
|---|---|---|
| **Une seule source** pour le nombre de répliques des deux services | Slot N de l'exportateur ⇔ slot N de l'application | Deux variables différentes (`FRONTEND_REPLICAS` / `BACKEND_REPLICAS`) pour deux services appariés ; `docker service scale` sur un seul service |
| L'exportateur mesure **directement** la réplique visée | Sinon, on retombe sur « un exportateur derrière un répartiteur » : métriques mélangées | Exportateur PHP-FPM qui lit `/status` **à travers** nginx (`frontend-N`), qui relaie vers `backend:9000`, c'est-à-dire l'IP virtuelle du service (VIP, chapitre 7) : chaque lecture tombe sur un PHP-FPM au hasard. Il faut donner aussi un `hostname` par slot au backend et le lire directement (FastCGI, même réseau) |
| L'exportateur est sur le **même réseau** que la cible, et rien d'autre n'y voit la page d'état | `stub_status` (et `pm.status_path` de PHP-FPM) dévoilent l'activité | Page d'état ouverte sur le réseau partagé du proxy (Traefik), où sont branchées d'autres stacks |
| Noms **uniques** sur les réseaux partagés | Le DNS résout `hostname` sur tous les réseaux de la tâche | Deux environnements (`test`, `prod`) sur le même réseau externe avec `web-1` : préfixer (`web-${ENV}-{{.Task.Slot}}`) |
| **Identifier** la réplique dans les métriques | L'IP de l'exportateur ne dit pas quelle réplique il mesure | Pas d'étiquette : utiliser `CONST_LABELS` (si l'exportateur le permet) ou `dockerswarm_sd_configs` de Prometheus (`__meta_dockerswarm_task_slot`) |
| Images **épinglées**, ressources **limitées** | Reproductibilité (chapitre 2), un exportateur ne doit pas affamer l'application | `nginx-prometheus-exporter:latest` dans une stack qui, par ailleurs, trace soigneusement ses versions |
| Pas d'options sans effet | Un fichier qui ment induit en erreur | `depends_on` (ignoré par Swarm), `extra_hosts: host-gateway` sur un exportateur qui ne joint jamais l'hôte |

Limites qui restent, même bien fait :

- **Pas de co-localisation** : l'exportateur N peut tourner sur un autre nœud que `web-N` (le trafic passe par l'overlay). Si le nœud de l'exportateur tombe, la réplique n'est plus mesurée le temps que Swarm replanifie la tâche.
- **Pendant un remplacement**, l'exportateur signale brièvement une erreur (`nginx_up 0`) : c'est fidèle à la réalité.
- La convention ne supporte que des services de **même taille**. Pour mesurer `N` répliques d'un côté et `M` de l'autre, il faut deux paires distinctes.

> 📌 **À retenir** — Sans *pod*, on choisit entre deux appariements : par l'**espace réseau** (Compose, `network_mode`, fragile au redémarrage) ou par le **numéro de tâche** (Swarm, `{{.Task.Slot}}`, robuste au remplacement mais fondé sur une convention). Dans les deux cas, la règle d'or est la même : **un exportateur mesure une réplique, directement, et rien d'autre**.

Récapitulatif :

| Approche | Une métrique par réplique | Ajout d'une réplique | Limites |
|---|---|---|---|
| `deploy.replicas` sur l'application **et** le sidecar | Non (appariement au hasard) | `--scale` | À proscrire |
| Un exportateur unique derrière le répartiteur | Non (réplique au hasard) | Automatique | Métriques fausses |
| **Un couple par réplique** (ancres + alias + `dns_sd_configs`) | Oui | Déclarer un couple de plus | Cycle de vie non lié (redémarrage) |
| **Swarm : appariement par numéro de tâche** (`{{.Task.Slot}}`) | Oui | Changer les deux nombres de répliques ensemble | Convention non vérifiée ; pas de co-localisation |
| Métriques exposées par l'application elle-même, ou image nginx + exportateur | Oui | `--scale` | Image modifiée |
| *Pod* Kubernetes (chapitre 15) | Oui | `replicas:` | — |

#### Sidecar de débogage

Le partage d'espaces de noms sert aussi à **déboguer** un conteneur dont l'image ne contient aucun outil (distroless, chapitre 2) : on lui adjoint, le temps du diagnostic, un conteneur outillé comme `nicolaka/netshoot`.

```bash
docker run -d --name cible nginx:1.28-alpine
docker run --rm --network container:cible --pid container:cible nicolaka/netshoot \
  sh -c 'ss -tlnp | head -3; ps -o pid,user,args | head -4; curl -sI 127.0.0.1 | head -1'
docker rm -f cible
```

```
State  Recv-Q Send-Q Local Address:Port Peer Address:PortProcess
LISTEN 0      511          0.0.0.0:80        0.0.0.0:*    users:(("nginx",pid=1,fd=6))
LISTEN 0      511             [::]:80           [::]:*    users:(("nginx",pid=1,fd=7))
PID   USER     COMMAND
    1 root     nginx: master process nginx -g daemon off;
   30 bird     nginx: worker process
   31 bird     nginx: worker process
HTTP/1.1 200 OK
```

Le sidecar voit les sockets, les processus (avec leurs PID dans le conteneur cible) et joint `127.0.0.1` de la cible. (`bird` est l'utilisateur dont l'UID correspond, dans l'image netshoot, à l'utilisateur `nginx` de la cible : seuls les **numéros** sont partagés, pas les noms.) C'est l'équivalent Docker de `kubectl debug`.

---

## 4.3. Ambassador

### 4.3.1. Principe

Un **ambassadeur** (*ambassador*) est un conteneur proxy qui **représente un service externe** auprès de l'application. L'application se connecte à un nom **local et simple** (`redis:6379`, `localhost:6379`, `http://api`) ; l'ambassadeur sait où se trouve réellement le service et comment lui parler.

```
  ┌──────────── manager1 ─────────────┐
  │ ┌───────┐ redis:6379 ┌──────────┐ │       ┌── worker1 ──┐
  │ │  app  ├───────────►│ambassad. ├─┼──────►│ Redis       │ principal
  │ │       │            │  (nginx  │ │       └─────────────┘
  │ │       │ http://api │  stream) ├─┼ ─ ─ ─►┌── worker2 ──┐
  │ │       ├───────────►│ambassad. │ │ bascule│ Redis       │ secours
  │ └───────┘            │  (HTTP)  ├─┼──────►│ API météo   │ + clé d'API
  │                      └──────────┘ │       └─────────────┘
  └───────────────────────────────────┘
```

| Ce que gère l'ambassadeur | L'application, elle… |
|---|---|
| **Adresse** du service (et son changement) | utilise toujours `redis:6379` |
| **Bascule** vers un serveur de secours, répartition, *sharding* | ne voit qu'un seul serveur |
| **Chiffrement** TLS, certificats clients | parle en clair à un voisin de confiance |
| **Secrets** (clé d'API, jeton) ajoutés aux requêtes | ne détient pas le secret |
| **Délais, nouvelles tentatives**, coupe-circuit (*circuit breaker*) | n'a pas à les implémenter |
| **Journaux et métriques** des appels sortants | — |

#### Sidecar, ambassadeur, adaptateur

L'ambassadeur est un **cas particulier de sidecar**, spécialisé dans les **connexions sortantes**. L'article de 2016 décrit un troisième cas, l'**adaptateur** (*adapter*), spécialisé dans ce que l'application **expose** :

| Pattern | Sens du trafic | Rôle | Exemple |
|---|---|---|---|
| **Sidecar** (général) | Indifférent | Ajouter une fonction | Collecteur de journaux, proxy TLS entrant |
| **Ambassadeur** | Application → extérieur | Simplifier l'accès à un service externe | Proxy Redis, proxy d'API avec clé |
| **Adaptateur** | Extérieur → application | Présenter l'application sous une forme standard | Exportateur Prometheus qui traduit les statistiques d'une application (chapitre 9) |

#### L'ambassadeur avec Docker

Deux façons de placer l'ambassadeur :

| Placement | Nom utilisé par l'application | Propriétés |
|---|---|---|
| **Conteneur séparé** sur le réseau de l'application, dont le nom de service est celui du service externe | `redis`, `api` | Simple, partageable entre plusieurs conteneurs ; c'est la forme utilisée ici |
| **Dans l'espace réseau de l'application** (`network_mode: "service:app"`) | `localhost:6379` | Forme « pure » du pattern (un ambassadeur par application), avec les limites des sidecars réseau ([4.2.1](#421-principe)) |

> 💡 Historiquement (2014-2015), la documentation de Docker décrivait le pattern ambassadeur avec les **liens** (`--link`). Les liens sont dépréciés depuis longtemps et limités au réseau `bridge` par défaut : on utilise aujourd'hui les **réseaux définis par l'utilisateur** et leur DNS ([partie 1, chapitre 7](../01_Base/07_ReseauDocker.md)).

> 💡 Si le seul besoin est de **nommer** un service externe, sans bascule ni secret, un ambassadeur est superflu : `extra_hosts: ["redis:192.168.56.112"]` (ou `--add-host`) suffit.

---

### 4.3.2. Exemple : proxy vers un service externe

Le laboratoire simule deux services **externes** : un Redis sur `worker1` (principal) et un autre sur `worker2` (secours), ainsi qu'une **API météo** sur `worker2` qui exige une clé dans l'en-tête `X-Api-Key`.

```bash
# Sur worker1 : le Redis principal
docker run -d --name redis-externe -p 6379:6379 redis:8-alpine
docker exec redis-externe redis-cli set source worker1

# Sur worker2 : le Redis de secours et l'API (configuration dans ~/demos/avance/04/api/)
docker run -d --name redis-secours -p 6379:6379 redis:8-alpine
docker exec redis-secours redis-cli set source worker2
docker run -d --name api-meteo -p 8081:8081 \
  -v ~/demos/avance/04/api/default.conf:/etc/nginx/conf.d/default.conf:ro nginx:1.28-alpine
```

> ⚠️ Ces Redis acceptent les connexions de tout le réseau sans mot de passe (Redis le signale au démarrage : `WARNING: Redis does not require authentication…`). C'est acceptable dans le laboratoire, jamais en production : `--requirepass`, ACL Redis, TLS et pare-feu.

Sur `manager1`, `~/demos/avance/04/ambassadeur/compose.yaml` :

```yaml
name: ambassadeur

services:
  app:
    image: patterns-app:1.0
    environment:
      STOCKAGE: redis
      REDIS_HOST: redis                     # L'application ne connaît que l'ambassadeur
      API_URL: http://api/meteo/bruxelles   # Sans clé : l'ambassadeur l'ajoute
    ports:
      - "8080:8000"

  redis:                                    # Ambassadeur TCP vers le Redis « externe »
    image: nginx:1.28-alpine
    volumes:
      - ./redis-ambassadeur.conf:/etc/nginx/nginx.conf:ro

  api:                                      # Ambassadeur HTTP vers l'API « externe »
    image: nginx:1.28-alpine
    environment:
      API_KEY: ${API_KEY:?définir API_KEY dans .env}
    volumes:
      - ./api-ambassadeur.conf.template:/etc/nginx/templates/default.conf.template:ro
```

#### Ambassadeur TCP avec bascule

nginx relaie aussi du **TCP brut** avec son module `stream` (compilé dans les images officielles) : il ne comprend pas le protocole Redis, il transmet les octets.

```nginx
# ~/demos/avance/04/ambassadeur/redis-ambassadeur.conf (remplace nginx.conf)
events {}

stream {
    upstream redis {
        server 192.168.56.112:6379 max_fails=1 fail_timeout=10s;   # Principal : worker1
        server 192.168.56.113:6379 backup;                         # Secours : worker2
    }
    server {
        listen 6379;
        proxy_connect_timeout 1s;
        proxy_pass redis;
    }
}
```

```bash
cd ~/demos/avance/04/ambassadeur
docker compose up -d --wait
for i in 1 2 3; do curl -s localhost:8080/; done
docker compose exec app python -c "import redis; print('source =', redis.Redis(host='redis').get('source'))"
```

```
[bdeb0f805959] visite n° 1 (stockage : redis)
[bdeb0f805959] visite n° 2 (stockage : redis)
[bdeb0f805959] visite n° 3 (stockage : redis)
source = b'worker1'
```

Arrêtons le Redis principal (sur `worker1` : `docker stop redis-externe`) :

```bash
for i in 1 2 3; do curl -s localhost:8080/; done
docker compose exec app python -c "import redis; print('source =', redis.Redis(host='redis').get('source'))"
docker compose logs redis | tail -1
```

```
[bdeb0f805959] visite n° 1 (stockage : redis)
[bdeb0f805959] visite n° 2 (stockage : redis)
[bdeb0f805959] visite n° 3 (stockage : redis)
source = b'worker2'
redis-1  | 2026/10/20 07:26:45 [error] 29#29: *5 connect() failed (111: Connection refused) while connecting to upstream, client: 172.18.0.4, server: 0.0.0.0:6379, upstream: "192.168.56.112:6379", bytes from/to client:0/0, bytes from/to upstream:0/0
```

L'application n'a rien vu : ni erreur, ni changement de configuration. L'ambassadeur a basculé sur `worker2`.

> ⚠️ Le compteur est **revenu à 1** : le Redis de secours est un **autre** Redis, sans les données du premier. L'ambassadeur bascule les **connexions**, il ne **réplique** pas les données. Pire : quand le principal revient, les **nouvelles** connexions y retournent (après `fail_timeout`), mais les connexions **déjà ouvertes** (le client Redis de l'application les garde) restent sur le secours. Deux Redis sont alors utilisés en même temps, avec des données divergentes (*split-brain*, voir TP 5). Une vraie haute disponibilité demande une réplication côté Redis (Sentinel, Valkey/Redis Cluster), et un ambassadeur qui sait quel serveur est le maître (HAProxy avec un contrôle de santé `INFO replication`, par exemple).

#### Ambassadeur HTTP : clé d'API, délais, nouvelles tentatives

L'API exige une clé. Appelée directement, sans clé :

```bash
docker compose exec app python -c "
import urllib.request
try: urllib.request.urlopen('http://192.168.56.113:8081/meteo/bruxelles', timeout=3)
except Exception as e: print('direct :', e)"
```

```
direct : HTTP Error 401: Unauthorized
```

L'ambassadeur `api` ajoute la clé, fixe des délais et réessaie à la place de l'application. La clé vient du fichier `.env` (`API_KEY=…`), injectée par le mécanisme de **modèles** de l'image nginx : au démarrage, les fichiers `/etc/nginx/templates/*.template` sont copiés dans `/etc/nginx/conf.d/` en remplaçant les `${VARIABLE}`.

```nginx
# ~/demos/avance/04/ambassadeur/api-ambassadeur.conf.template
server {
    listen 80;
    location / {
        proxy_pass http://192.168.56.113:8081;
        proxy_set_header X-Api-Key "${API_KEY}";
        proxy_connect_timeout 2s;
        proxy_read_timeout 5s;
        proxy_next_upstream error timeout http_502 http_503;
        proxy_next_upstream_tries 3;
    }
}
```

```bash
curl -s localhost:8080/meteo
docker compose exec app env | grep -E "REDIS|API"
```

```
[d53f3828295e] réponse de l'API : {'ville': 'bruxelles', 'temperature': 14, 'servi_par': 'c7d59f644f04'}
API_URL=http://api/meteo/bruxelles
REDIS_HOST=redis
```

Le conteneur de l'application ne contient **pas** la clé. Si l'API devient indisponible, l'ambassadeur répond par une erreur propre, dans le délai qu'il impose : `502` immédiatement si l'API refuse la connexion (sur `worker2` : `docker stop api-meteo`), `504` au bout de 2 secondes (`proxy_connect_timeout`) si elle ne répond pas du tout (paquets perdus, TP 6).

```
[d53f3828295e] échec de l'appel à http://api/meteo/bruxelles : HTTP Error 502: Bad Gateway
[d53f3828295e] échec de l'appel à http://api/meteo/bruxelles : HTTP Error 504: Gateway Time-out
```

> 💡 Pour une API en **HTTPS**, l'ambassadeur ajoute `proxy_ssl_server_name on;`, `proxy_ssl_verify on;` et `proxy_ssl_trusted_certificate` (CA de l'API) ; avec un certificat client, `proxy_ssl_certificate` et `proxy_ssl_certificate_key`. L'application continue à parler HTTP à son voisin : c'est l'ambassadeur qui gère le TLS et les certificats.

#### Changer de cible sans toucher à l'application

Pour pointer vers un autre Redis, on modifie la configuration de l'ambassadeur et on le **redémarre** ; l'application ne change pas.

> ⚠️ **Le piège du fichier monté** : un *bind mount* d'un **fichier** (et non d'un répertoire) est lié à son **inode** (son numéro de fichier sur le disque). La plupart des éditeurs, et `sed -i`, écrivent un **nouveau** fichier puis le renomment : le conteneur continue de voir l'**ancien**. Un `nginx -s reload` relit donc l'ancienne configuration.
>
> ```bash
> sed -i 's/192.168.56.112:6379 max_fails=1 fail_timeout=10s;/192.168.56.113:6379;/' redis-ambassadeur.conf
> grep -c 56.112 redis-ambassadeur.conf                          # 0 : modifié sur l'hôte
> docker compose exec redis grep -c 56.112 /etc/nginx/nginx.conf  # 1 : le conteneur voit l'ancien
> docker compose restart redis                                   # Le redémarrage remonte le fichier
> docker compose exec redis grep -c 56.112 /etc/nginx/nginx.conf  # 0
> ```
>
> Montez plutôt un **répertoire** de configuration, ou redémarrez le conteneur après chaque modification. Dans Swarm, les *configs* (chapitre 8) sont immuables : on en crée une nouvelle version.

| Outil d'ambassadeur | Points forts |
|---|---|
| **nginx** (`stream`, `http`) | Déjà connu, léger, modèles par variables d'environnement |
| **HAProxy** | Contrôles de santé actifs, y compris applicatifs (Redis, PostgreSQL), statistiques |
| **Envoy** | Nouvelles tentatives, coupe-circuit, TLS mutuel, configuration dynamique ; base des *service mesh* |
| **PgBouncer**, **ProxySQL** | Ambassadeurs spécialisés bases de données : réserve de connexions, routage lecture/écriture |
| **cloud-sql-proxy** et équivalents | Accès authentifié et chiffré à une base gérée du fournisseur de cloud |

> ⚠️ L'ambassadeur est un **intermédiaire de plus** : s'il tombe, l'application perd le service. Donnez-lui une politique de redémarrage, un contrôle de santé, des ressources ; surveillez ses journaux. Et comme il détient des secrets, protégez son image et sa configuration.

---

## 4.4. Init Container

### 4.4.1. Principe

Un **conteneur d'initialisation** (*init container*) s'exécute **jusqu'à son terme** (il se termine avec un code de sortie) **avant** que le conteneur principal démarre. Si l'initialisation échoue (code de sortie différent de 0), l'application ne démarre pas.

```
  temps ──────────────────────────────────────────────────────────────────────────►

  db          ████████████████████████████████████████████████████████  (service, sain)
  permissions ███▏ exit 0
  migration          █████▏ exit 0          (attend que db soit sain)
  app                       ███████████████████████████████████████████  (démarre après)
```

Le terme vient de Kubernetes, où les `initContainers` d'un *pod* s'exécutent **un par un, dans l'ordre**, avant les conteneurs de l'application. Docker n'a pas d'objet équivalent, mais Compose permet de reproduire le comportement ([4.4.3](#443-mise-en-œuvre-avec-docker-et-compose)).

#### Pourquoi un conteneur séparé plutôt qu'un script dans l'image ?

| Intérêt | Exemple |
|---|---|
| **Outils absents de l'image de l'application** | `psql`, un outil de migration, `chown` : l'image de l'application reste minimale (distroless) |
| **Privilèges séparés** | Le conteneur d'initialisation tourne en `root` pour corriger des permissions ; l'application, jamais |
| **Séquencement explicite** | « D'abord le schéma, ensuite l'application » est visible dans la configuration, pas caché dans un script |
| **Échec clair** | Une migration ratée arrête le déploiement au lieu de lancer une application sur un schéma incohérent |
| **Exécution unique** | La migration tourne une fois, même si l'application a dix répliques |

#### Usages courants

| Usage | Exemple |
|---|---|
| **Migrations de schéma** | `psql`, Flyway, Liquibase, Alembic, `golang-migrate`, `prisma migrate deploy` |
| **Attente d'une dépendance** | Attendre que la base, le cache, une API répondent |
| **Permissions d'un volume** | `chown` d'un volume vide créé par `root` |
| **Préparation de fichiers** | Télécharger une configuration, des certificats, un modèle ; générer un fichier à partir de variables |
| **Données initiales** | Créer un compte administrateur, charger des données de référence |

---

### 4.4.2. Exemples : migrations, attente de dépendances

Le fichier `~/demos/avance/04/init/compose.yaml` enchaîne **deux** conteneurs d'initialisation avant l'application :

```yaml
name: init

services:
  db:
    image: postgres:17
    environment:
      POSTGRES_USER: app
      POSTGRES_PASSWORD: ChangeMoi_2026!
      POSTGRES_DB: appdb
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      # -h 127.0.0.1 : en TCP, pour ne pas répondre « prêt » pendant l'initialisation
      test: ["CMD-SHELL", "pg_isready -h 127.0.0.1 -U app -d appdb"]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 30s
      start_interval: 1s

  permissions:                              # Init 1 : donne le volume à l'utilisateur de l'application
    image: alpine:3.22
    command: ["chown", "-R", "10001:10001", "/donnees"]
    volumes:
      - fichiers:/donnees

  migration:                                # Init 2 : crée ou met à jour le schéma
    image: postgres:17
    command: ["sh", "-c", "for f in /migrations/*.sql; do echo \"-- $$f\"; psql -v ON_ERROR_STOP=1 -f \"$$f\" || exit 1; done"]
    environment:
      PGHOST: db
      PGUSER: app
      PGPASSWORD: ChangeMoi_2026!
      PGDATABASE: appdb
    volumes:
      - ${MIGRATIONS:-./migrations}:/migrations:ro
    depends_on:
      db:
        condition: service_healthy          # Attendre que PostgreSQL accepte les connexions

  app:
    image: patterns-app:1.0
    environment:
      DATABASE_URL: postgresql://app:ChangeMoi_2026!@db/appdb
      FICHIERS_DIR: /donnees
    volumes:
      - fichiers:/donnees
    ports:
      - "8080:8000"
    depends_on:
      permissions:
        condition: service_completed_successfully
      migration:
        condition: service_completed_successfully

volumes:
  pgdata:
  fichiers:
```

> 💡 Les mots de passe sont en clair pour la lisibilité. Le chapitre 8 les remplace par des *secrets*. `$$f` est un `$` échappé : Compose ne doit pas interpréter `$f`, c'est le shell du conteneur qui le fera.

#### Permissions d'un volume

L'application tourne sous l'UID `10001` et écrit ses fichiers dans `/donnees`. Ce répertoire n'existe pas dans l'image : Docker crée le volume vide, **propriété de `root`**. Sans initialisation :

```bash
docker run -d --name sansinit -v test-donnees:/donnees -e FICHIERS_DIR=/donnees patterns-app:1.0
docker exec sansinit python -c "
import urllib.request
r=urllib.request.Request('http://127.0.0.1:8000/fichiers/a.txt', data=b'x', method='PUT')
try: urllib.request.urlopen(r)
except Exception as e: print(e)"
docker logs sansinit 2>&1 | grep PermissionError
docker run --rm -v test-donnees:/donnees alpine:3.22 ls -ld /donnees
docker rm -f sansinit && docker volume rm test-donnees
```

```
HTTP Error 500: INTERNAL SERVER ERROR
PermissionError: [Errno 13] Permission denied: '/donnees/a.txt'
drwxr-xr-x    2 root     root          4096 Oct 20 07:29 /donnees
```

Le service `permissions` (en `root`, image `alpine`) fait le `chown` avant le démarrage de l'application, qui n'a jamais besoin d'être `root`.

> 💡 Quand le répertoire **existe dans l'image** avec le bon propriétaire, Docker copie ce propriétaire (et le contenu) dans un volume **nommé** vide à sa première utilisation : c'est ce que fait le `Dockerfile` de l'application pour `/var/log/app` (`install -d -o app -g app /var/log/app`), utilisé par le sidecar de journaux. Cette copie n'a pas lieu pour un *bind mount* ni pour un volume déjà rempli : le conteneur d'initialisation reste alors la solution.

#### Migrations

Le service `migration` applique, dans l'ordre, les fichiers `migrations/*.sql` :

```sql
-- 001_messages.sql
CREATE TABLE IF NOT EXISTS messages (
    id    SERIAL PRIMARY KEY,
    texte TEXT NOT NULL,
    date  TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- 002_auteur.sql
ALTER TABLE messages ADD COLUMN IF NOT EXISTS auteur TEXT NOT NULL DEFAULT 'anonyme';
```

```bash
cd ~/demos/avance/04/init
docker compose up -d --wait
docker compose ps -a --format 'table {{.Service}}\t{{.Status}}'
docker compose logs migration
curl -s -X POST --data "Bonjour" localhost:8080/messages
curl -s -X PUT --data x localhost:8080/fichiers/a.txt
```

```
SERVICE       STATUS
app           Up 1 second (healthy)
db            Up 4 seconds (healthy)
migration     Exited (0) 2 seconds ago
permissions   Exited (0) 4 seconds ago
migration-1  | -- /migrations/001_messages.sql
migration-1  | CREATE TABLE
migration-1  | -- /migrations/002_auteur.sql
migration-1  | ALTER TABLE
1. Bonjour
[a3f4400418d2] a.txt enregistré dans /donnees
```

Trois règles pour des migrations sûres :

| Règle | Pourquoi | Dans l'exemple |
|---|---|---|
| **Idempotence** | La migration est rejouée à chaque `up` (et à chaque déploiement) : elle ne doit pas échouer si elle est déjà appliquée | `IF NOT EXISTS` ; les vrais outils tiennent une **table des versions appliquées** |
| **Arrêt à la première erreur** | Ne pas laisser un schéma à moitié migré | `ON_ERROR_STOP=1`, `\|\| exit 1` ; idéalement une **transaction** par migration (`psql -1`) |
| **Une seule exécution à la fois** | Dix répliques qui migrent en même temps se marchent dessus | Un **service séparé** (et non un script de démarrage de chaque réplique) ; les outils posent un **verrou** dans la base |

Rejouer la migration sur une base à jour ne fait que des avertissements :

```bash
docker compose run --rm migration
```

```
-- /migrations/001_messages.sql
psql:/migrations/001_messages.sql:5: NOTICE:  relation "messages" already exists, skipping
CREATE TABLE
-- /migrations/002_auteur.sql
psql:/migrations/002_auteur.sql:1: NOTICE:  column "auteur" of relation "messages" already exists, skipping
ALTER TABLE
```

> ⚠️ Une migration doit rester **compatible avec la version précédente de l'application** tant que des répliques de l'ancienne version tournent (pendant une mise à jour progressive, chapitre 6) : on ajoute une colonne avec une valeur par défaut, on ne renomme ni ne supprime dans la même version (stratégie *expand / contract*).

#### Attente des dépendances

Lancer la migration dès que le conteneur `db` est **démarré** ne suffit pas : PostgreSQL met quelques secondes à accepter les connexions. Le fichier `sans-attente.yaml` remplace la condition par `service_started` :

```bash
docker compose -f compose.yaml -f sans-attente.yaml up -d
docker compose ps -a --format 'table {{.Service}}\t{{.Status}}'
docker compose logs migration
docker compose down -v
```

```
service "migration" didn't complete successfully: exit 1
SERVICE       STATUS
app           Created
db            Up Less than a second (health: starting)
migration     Exited (1) Less than a second ago
permissions   Exited (0) Less than a second ago
migration-1  | -- /migrations/001_messages.sql
migration-1  | psql: error: connection to server at "db" (172.19.0.2), port 5432 failed: Connection refused
migration-1  | 	Is the server running on that host and accepting TCP/IP connections?
```

« Démarré » n'est pas « prêt ». Les solutions, de la plus fragile à la plus robuste :

| Méthode | Principe | Limite |
|---|---|---|
| `sleep 10` | Attendre « assez longtemps » | Trop court sur une machine lente, trop long sinon |
| **Boucle d'attente** dans un script (`until pg_isready -h db; do sleep 1; done`, `wait-for-it.sh`, `nc -z`) | L'init ou le point d'entrée teste la dépendance | Logique à maintenir dans chaque image |
| **Contrôle de santé + `depends_on: condition: service_healthy`** | Compose attend que la dépendance soit **saine** | Seulement au démarrage, seulement avec Compose |
| **Nouvelles tentatives dans l'application** | L'application réessaie ses connexions avec un délai croissant | Rien : c'est indispensable de toute façon |

> 📌 **À retenir** : attendre au démarrage ne suffit jamais. Une dépendance peut disparaître **après** (redémarrage de la base, bascule, panne réseau). L'application doit **réessayer** ses connexions ; l'attente au démarrage sert seulement à éviter une rafale d'erreurs inutiles.

> ⚠️ **Le piège de `pg_isready` sans `-h`** : sans hôte, `pg_isready` teste la **socket Unix**. Au premier démarrage, l'image `postgres` lance un serveur **temporaire**, joignable seulement par la socket, pour exécuter ses scripts d'initialisation, puis l'arrête et lance le vrai serveur. Mesuré sur le laboratoire (trois essais), la socket répond « prêt » 75 à 260 ms **avant** le TCP : un contrôle de santé sans `-h` peut déclarer la base saine pendant l'initialisation. Avec `-h 127.0.0.1`, le test passe par TCP, que seul le vrai serveur écoute.

---

### 4.4.3. Mise en œuvre avec Docker et Compose

#### Avec `docker run`

Sans Compose, l'enchaînement s'écrit dans un script : `docker run` sans `-d` attend la fin du conteneur et renvoie son code de sortie.

```bash
#!/usr/bin/env bash
set -euo pipefail                         # S'arrêter à la première commande en échec
docker network create init-net
docker volume create fichiers
docker run -d --name db --network init-net -e POSTGRES_PASSWORD=… postgres:17
until docker exec db pg_isready -q -h 127.0.0.1; do sleep 1; done      # Attente
docker run --rm -v fichiers:/donnees alpine:3.22 chown -R 10001:10001 /donnees
docker run --rm --network init-net -e PGHOST=db … postgres:17 psql -v ON_ERROR_STOP=1 -f …
docker run -d --name app --network init-net -v fichiers:/donnees … patterns-app:1.0
```

#### Avec Compose : les conditions de `depends_on`

| Condition | Compose attend que la dépendance soit… | Usage |
|---|---|---|
| `service_started` (forme courte `depends_on: [db]`) | **démarrée** | Ordre de démarrage seulement |
| `service_healthy` | **saine** (contrôle de santé réussi) | Attendre une base, un cache |
| `service_completed_successfully` | **terminée avec le code 0** | **Conteneurs d'initialisation** |

Options complémentaires :

| Option | Effet |
|---|---|
| `restart: true` | Redémarre le service quand Compose redémarre ou met à jour sa dépendance ([4.2.2](#422-exemples--collecte-de-logs-proxy)) |
| `required: false` | Dépendance facultative : Compose ne s'arrête pas si elle n'est pas définie ou pas lancée |
| `docker compose up --wait` | Rend la main seulement quand les services sont **démarrés et sains** (code de sortie 1 sinon) : utile dans un script ou une CI |

> ⚠️ Sans `--wait`, `docker compose up -d` rend la main dès que l'application est **démarrée**, avant qu'elle écoute : un `curl` lancé juste après échoue (`Connection refused`). Dans les scripts, utilisez `--wait`.

#### Un échec d'initialisation bloque l'application

Le répertoire `migrations-ko/` contient une migration erronée (`ALTER TABLE message …`, au lieu de `messages`) :

```bash
MIGRATIONS=./migrations-ko docker compose up -d --wait; echo "code de sortie : $?"
docker compose logs migration | tail -1
docker compose ps -a --format 'table {{.Service}}\t{{.Status}}'
docker compose down -v
```

```
 Container init-migration-1 Error service "migration" didn't complete successfully: exit 1
service "migration" didn't complete successfully: exit 1
code de sortie : 1
migration-1  | psql:/migrations/002_auteur.sql:2: ERROR:  relation "message" does not exist
SERVICE       STATUS
app           Created
db            Up 2 seconds (healthy)
migration     Exited (1) Less than a second ago
permissions   Exited (0) 2 seconds ago
```

L'application est **créée mais pas démarrée**, et la commande échoue (code 1) : une chaîne de déploiement s'arrêterait là. Notez que `001_messages.sql` a été appliquée avant l'échec : la base est dans un état **intermédiaire**, que la migration suivante (corrigée) doit savoir reprendre. C'est pourquoi les outils de migration enregistrent chaque version appliquée.

> 💡 Un conteneur d'initialisation **terminé** reste visible (`docker compose ps -a`, état `Exited (0)`) : c'est normal. Ne lui donnez **pas** de politique `restart: always` ou `unless-stopped` : Docker le relancerait sans fin.

#### Alternative : les *hooks* de cycle de vie de Compose

Compose (depuis la version 2.30) sait exécuter une commande **dans** le conteneur juste après son démarrage (`post_start`) ou avant son arrêt (`pre_stop`), éventuellement sous un autre utilisateur :

```yaml
services:
  app:
    image: patterns-app:1.0
    environment:
      FICHIERS_DIR: /donnees
    volumes:
      - donnees:/donnees
    post_start:
      - command: ["chown", "-R", "10001:10001", "/donnees"]
        user: root
```

C'est pratique pour une correction de permissions, mais ce n'est **pas** un conteneur d'initialisation : la commande s'exécute **en parallèle** du démarrage de l'application (qui peut déjà recevoir des requêtes), avec les outils de **son** image.

#### Alternative : le script de point d'entrée

Beaucoup d'images officielles (`postgres`, `mysql`, `nginx`) font leur initialisation dans un **script de point d'entrée** (`docker-entrypoint.sh`) avant de lancer le processus principal par `exec`. Le script de `postgres` démarre en `root`, corrige les permissions du répertoire de données, puis **abandonne ses privilèges** (`gosu postgres`) : c'est un « init container » intégré à l'image. Avantage : autonome, sans Compose. Inconvénient : l'image contient les outils, et chaque réplique exécute l'initialisation.

#### Et dans Swarm ?

`docker stack deploy` lit les mêmes fichiers Compose, mais **n'ordonne pas** le démarrage des services :

- `depends_on` en **forme courte** est **ignoré sans avertissement** ;
- `depends_on` en **forme longue** (avec `condition`) est **refusé** : `services.app.depends_on: must be a list` ;
- `network_mode` (sidecar réseau) est ignoré : `Ignoring unsupported options: network_mode`.

Pour une tâche ponctuelle, Swarm propose depuis Docker 20.10 les **jobs** : un service en mode `replicated-job` (ou `global-job`, une exécution par nœud) exécute ses tâches **jusqu'à leur terme**, au lieu de les relancer.

```bash
docker service create --name job-demo --mode replicated-job \
  --restart-condition on-failure alpine:3.22 sh -c 'echo migration; sleep 2'
docker service ls --format 'table {{.Name}}\t{{.Mode}}\t{{.Replicas}}'
```

```
job complete
NAME       MODE             REPLICAS
job-demo   replicated job   0/1 (1/1 completed)
```

En stack : `deploy: mode: replicated-job`. Mais le job démarre **en même temps** que les autres services : l'application doit donc **attendre ou réessayer** elle-même tant que le schéma n'est pas prêt. Chaque `docker stack deploy` **relance** le job (une nouvelle tâche apparaît) : la migration doit être idempotente.

| | Compose | Swarm | Kubernetes |
|---|---|---|---|
| Init avant l'application | `depends_on` + `service_completed_successfully` | Non : job en parallèle, l'application réessaie | `initContainers` (natif, dans l'ordre) |
| Attente d'une dépendance saine | `service_healthy` | Non : l'application réessaie | `initContainers`, sondes `readinessProbe` |
| Tâche ponctuelle | `docker compose run --rm` | `replicated-job`, `global-job` | `Job`, `CronJob` |

> 📌 **À retenir** : avec un orchestrateur, on ne peut pas compter sur l'ordre de démarrage. Une application robuste **réessaie** ses connexions et **refuse de servir** (contrôle de santé en échec) tant que ses dépendances ne sont pas prêtes.

---

## 4.5. Microservices

### 4.5.1. Principe

Les patterns précédents décrivent comment **un** service se comporte (sans état) et s'entoure (sidecar, ambassadeur, init). Les **microservices** (*microservices*) sont le pattern du cran au-dessus : ils décrivent comment **découper une application entière** en plusieurs services, chacun responsable d'une **capacité métier**, développé, déployé et mis à l'échelle **indépendamment**, et communiquant avec les autres **par le réseau**.

C'est la généralisation, à l'échelle d'une application, de la règle « **un conteneur, une responsabilité** » ([Pourquoi des patterns ?](#pourquoi-des-patterns-)) : ici, « **un service, une responsabilité** ».

#### Monolithe et microservices

| | **Monolithe** | **Microservices** |
|---|---|---|
| Unité de déploiement | Une seule (un `.jar`, une image) | Une par service |
| Base de code | Une, partagée par toute l'équipe | Une par service, équipes autonomes |
| Mise à l'échelle | Le tout, en bloc | Chaque service séparément (on réplique le service chargé) |
| Base de données | Une base partagée | **Une base par service** |
| Technologie | Une pile imposée à tout le code | **Polyglotte** : chaque service choisit la sienne |
| Panne d'un composant | Risque d'emporter tout le processus | **Isolée** au service (si l'architecture le prévoit) |
| Mise à jour | Tout redéployer, tout retester | Déployer un service sans toucher aux autres |
| Communication interne | Appel de fonction (en mémoire) | Appel **réseau** (HTTP, gRPC, messages) |
| Complexité | Dans le **code** | Dans l'**exploitation** (réseau, données, observabilité) |

Un monolithe n'est pas un défaut : c'est souvent le **bon** choix au départ. Les microservices répondent à un problème d'**échelle d'organisation** (beaucoup d'équipes, de déploiements, de montée en charge ciblée), au prix d'une complexité d'exploitation que Docker et les orchestrateurs servent précisément à absorber.

#### Les principes d'une architecture microservices

| Principe | Ce qu'il impose | Lien avec ce chapitre |
|---|---|---|
| **Découpage par domaine métier** (*bounded context*) | Un service = une capacité (catalogue, commandes, facturation), pas une couche technique | « un service, une responsabilité » |
| **Base de données par service** | Chaque service possède ses données ; les autres y accèdent **par son API**, jamais par sa base | Chaque base est un **service d'état** ([4.1.2](#412-externaliser-létat-bases-de-données-cache-stockage)) |
| **Services sans état** | Les services métier se répliquent et se remplacent librement | **Stateless** ([4.1](#41-stateless)) |
| **Déploiement indépendant** | On livre un service sans redéployer les autres (contrats d'API compatibles) | Mises à jour progressives (chapitre 6) |
| **Communication par le réseau** | Un contrat explicite (API REST, gRPC, messages), pas d'accès direct à la mémoire ou aux tables d'un autre | DNS Docker ([partie 1, chapitre 7](../01_Base/07_ReseauDocker.md)) |
| **Polyglotte** | Chaque service peut être écrit dans le langage le mieux adapté | Une **image** par service, un cycle de vie par image |
| **Résilience** | Un service doit survivre à la panne d'un autre (délais, nouvelles tentatives, dégradation) | **Ambassadeur** ([4.3](#43-ambassador)), contrôles de santé |

#### Comment les services se parlent

| Style | Technologies | Quand |
|---|---|---|
| **Synchrone** (requête/réponse) | HTTP/REST (JSON), **gRPC** (HTTP/2, binaire, contrats `.proto`) | L'appelant a besoin de la réponse tout de suite (lire un prix, valider) |
| **Asynchrone** (messages) | File ou bus : **RabbitMQ**, **Kafka**, **NATS**, Redis Streams | Découpler, encaisser les pics, déclencher des traitements (« commande passée » → facturation, stock, e-mail) |

Pour **se trouver**, les services n'ont pas besoin d'adresses IP : le **DNS intégré de Docker** résout le **nom du service** (`catalogue`, `commandes`) sur un réseau défini par l'utilisateur. C'est la **découverte de services** (*service discovery*) de base ; dans Swarm, elle fonctionne à travers le réseau *overlay* (chapitres 6 et 7), avec une adresse virtuelle par service.

#### Les briques transversales

Découper en services fait apparaître des besoins que le monolithe réglait « gratuitement » :

| Brique | Rôle | Outils |
|---|---|---|
| **Passerelle d'API** (*API gateway*) | Point d'entrée **unique** : routage vers le bon service, terminaison TLS, authentification, limitation de débit | nginx, **Traefik** (chapitre 7), Kong, HAProxy |
| **Découverte de services** | Trouver où est un service | DNS Docker / Swarm, Consul |
| **Configuration et secrets** | Paramétrer chaque service sans reconstruire son image | Variables, `docker config`, `docker secret` (chapitre 8) |
| **Observabilité** | Suivre une requête **à travers** les services (journaux, métriques, traçage distribué) | Prometheus, Loki, OpenTelemetry (chapitre 9) |

> 📌 **À retenir** : les patterns de ce chapitre sont les **briques** d'une architecture microservices. Chaque service est **stateless** et possède sa **base** (service d'état) ; un **sidecar** lui ajoute TLS ou métriques ; un **ambassadeur** gère ses appels sortants ; un **conteneur d'initialisation** migre son schéma. Une **passerelle d'API** les réunit derrière une seule porte.

```
                              ┌───────────────── passerelle d'API (nginx) ─────────────────┐
   client ───► :8080 ────────►│  /api/catalogue → catalogue   /api/commandes → commandes   │
                              │  /api/facturation → facturation                            │
                              └──────┬────────────────┬───────────────────┬────────────────┘
                                     │ DNS Docker      │                   │
                          ┌──────────▼───┐   ┌─────────▼────────┐   ┌──────▼─────────┐
                          │  catalogue    │   │   commandes      │   │  facturation   │
                          │  Node.js      │◄──┤   Java (Spring)  │◄──┤  C# (ASP.NET)  │
                          │  (sans état)  │   │                  │   │  (sans état)   │
                          └───────────────┘   └────────┬─────────┘   └────────────────┘
                                                        │ base par service
                                                ┌───────▼────────┐
                                                │  commandes-db   │  (PostgreSQL, service d'état)
                                                └────────────────┘
```

#### Le coût des microservices

> ⚠️ Les microservices **déplacent** la complexité, ils ne la suppriment pas. Avant de découper, pesez :
> - **la latence et les pannes réseau** : un appel de fonction devient un appel réseau, qui peut être lent ou échouer (d'où délais, nouvelles tentatives, coupe-circuit) ;
> - **la cohérence des données** : pas de transaction qui traverse plusieurs bases ; on gère la cohérence par des **sagas** et des événements, bien plus difficiles qu'un `COMMIT` ;
> - **l'exploitation** : beaucoup plus d'unités à déployer, surveiller, sécuriser et tracer ; l'observabilité (chapitre 9) n'est plus optionnelle ;
> - **les tests** : vérifier l'ensemble suppose de lancer plusieurs services (ici, Compose aide).
>
> La règle courante est « **monolithe d'abord** » (*monolith first*) : on ne découpe un service que lorsqu'un besoin réel le justifie (équipe, charge, cycle de livraison). Un découpage prématuré donne un « **monolithe distribué** » : les inconvénients des deux mondes.

---

### 4.5.2. Exemple polyglotte : Java, C# et Node

Le laboratoire assemble une petite boutique en **trois microservices écrits dans trois langages**, plus une passerelle et une base de données dédiée. Tout est dans `~/demos/avance/04/microservices/` sur `manager1`.

| Service | Langage | Cadriciel | Rôle | Image de base finale | Taille |
|---|---|---|---|---|---|
| `catalogue` | **Node.js** | Express | Liste les produits et leurs prix (sans état) | `node:22-alpine` | 244 Mo |
| `commandes` | **Java** | Spring Boot | Passe une commande : interroge le catalogue, calcule le total, **persiste** | `eclipse-temurin:21-jre-alpine` | 328 Mo |
| `facturation` | **C#** | ASP.NET (API minimale) | Établit la facture d'une commande (TVA 21 %), sans état | `aspnet:8.0-alpine` | 158 Mo |
| `passerelle` | — | nginx | Point d'entrée unique, routage par préfixe d'URL | `nginx:1.28-alpine` | — |
| `commandes-db` | — | PostgreSQL | Base **propre** au service `commandes` | `postgres:17-alpine` | — |

> 💡 Les tailles montrent le poids de chaque écosystème, même en image minimale (*alpine*, multi-étapes) : la JVM reste la plus lourde, le runtime ASP.NET est étonnamment compact. Les techniques du [chapitre 2](02_GestionAvanceeDesImages.md) (construction multi-étapes, images de base minimales, `distroless`) s'appliquent **à chaque service**.

#### Service 1 — `catalogue` (Node.js)

Un service **sans état** : la liste des produits est en mémoire (en vrai, elle viendrait d'une base). Extrait de `catalogue/server.js` :

```javascript
const produits = [
  { id: 1, nom: 'Clavier mécanique', prix: 89.90 },
  { id: 2, nom: 'Souris sans fil',   prix: 29.90 },
  { id: 3, nom: 'Écran 27 pouces',   prix: 229.00 },
];
app.get('/health', (_req, res) => res.json({ statut: 'ok', service: 'catalogue' }));
app.get('/produits', (_req, res) => res.json(produits));
app.get('/produits/:id', (req, res) => {
  const p = produits.find((p) => p.id === Number(req.params.id));
  if (!p) return res.status(404).json({ erreur: 'produit inconnu' });
  res.json(p);
});
```

Son `Dockerfile` est en **deux étapes** : on installe les dépendances dans une première étape, et l'image finale ne contient que le code et `node_modules`, sous l'utilisateur non privilégié `node` fourni par l'image.

```dockerfile
# syntax=docker/dockerfile:1
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json ./
RUN npm install --omit=dev --no-audit --no-fund

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY --from=deps /app/node_modules ./node_modules
COPY server.js package.json ./
USER node
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD wget -qO- http://127.0.0.1:3000/health || exit 1
CMD ["node", "server.js"]
```

#### Service 2 — `commandes` (Java / Spring Boot)

Ce service a un **état** (les commandes), qu'il range dans **sa** base PostgreSQL ([4.1.2](#412-externaliser-létat-bases-de-données-cache-stockage)). Pour calculer un total, il **appelle le catalogue** : c'est une communication inter-services synchrone. Extrait de `commandes/src/main/java/boutique/CommandesApplication.java` :

```java
// L'URL du catalogue vient d'une variable d'environnement, jamais codée en dur
public CommandesApplication(JdbcTemplate jdbc, @Value("${catalogue.url}") String catalogueUrl) {
    this.jdbc = jdbc;
    this.catalogue = RestClient.create(catalogueUrl);
}

@PostMapping("/commandes")
Map<String, Object> creer(@RequestBody Map<String, Object> corps) {
    int produitId = (int) corps.get("produit_id");
    int quantite  = (int) corps.get("quantite");

    // Appel inter-service : commandes → catalogue (par le DNS Docker)
    Map<?, ?> produit = catalogue.get().uri("/produits/{id}", produitId)
            .retrieve().body(Map.class);

    BigDecimal prix  = new BigDecimal(produit.get("prix").toString());
    BigDecimal total = prix.multiply(BigDecimal.valueOf(quantite));

    Integer id = jdbc.queryForObject(
            "INSERT INTO commandes(produit, quantite, total) VALUES (?,?,?) RETURNING id",
            Integer.class, produit.get("nom"), quantite, total);
    return Map.of("id", id, "produit", produit.get("nom"), "quantite", quantite, "total", total);
}
```

Son `Dockerfile` **compile** avec Maven et le JDK dans une première étape (lourde, jetée), et ne garde que le `.jar` sur un **JRE** :

```dockerfile
# syntax=docker/dockerfile:1
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /src
COPY pom.xml .
RUN mvn -q -B dependency:go-offline          # Dépendances : couche mise en cache
COPY src ./src
RUN mvn -q -B clean package -DskipTests       # Produit target/commandes-1.0.0.jar

FROM eclipse-temurin:21-jre-alpine
WORKDIR /app
COPY --from=build /src/target/commandes-1.0.0.jar app.jar
ENV JAVA_OPTS="-XX:MaxRAMPercentage=75"       # La JVM respecte la mémoire du conteneur
RUN addgroup -S app && adduser -S -G app app
USER app
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=10 --start-period=40s \
  CMD wget -qO- http://127.0.0.1:8080/health || exit 1
ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -jar app.jar"]
```

> 💡 Depuis Java 10, la JVM lit les **limites cgroups** du conteneur : `-XX:MaxRAMPercentage=75` borne le tas à 75 % de la mémoire **allouée au conteneur** (`--memory`, chapitre 11), au lieu de la mémoire de l'hôte. Le `start-period=40s` du contrôle de santé laisse à la JVM le temps de démarrer (voir le temps de démarrage au [chapitre 11](11_Optimisation.md)).

#### Service 3 — `facturation` (C# / ASP.NET)

Un service **sans état** qui, à partir d'un numéro de commande, **appelle `commandes`** et ajoute la TVA. Extrait de `facturation/Program.cs` (API minimale) :

```csharp
var commandesUrl = Environment.GetEnvironmentVariable("COMMANDES_URL") ?? "http://commandes:8080";
const decimal tauxTva = 0.21m;

app.MapGet("/health", () => new { statut = "ok", service = "facturation" });

app.MapGet("/facture/{id:int}", async (int id) =>
{
    var reponse = await http.GetAsync($"{commandesUrl}/commandes/{id}");   // facturation → commandes
    if (!reponse.IsSuccessStatusCode)
        return Results.NotFound(new { erreur = "commande inconnue" });

    var commande = await reponse.Content.ReadFromJsonAsync<JsonElement>();
    var ht  = commande.GetProperty("total").GetDecimal();
    var tva = Math.Round(ht * tauxTva, 2);
    return Results.Ok(new { commande = id, montant_ht = ht, tva, montant_ttc = ht + tva });
});
```

Son `Dockerfile` **publie** avec le SDK (lourd) puis ne garde que le **runtime ASP.NET**. L'image `aspnet` fournit déjà un utilisateur non privilégié `app` : on l'utilise directement.

```dockerfile
# syntax=docker/dockerfile:1
FROM mcr.microsoft.com/dotnet/sdk:8.0-alpine AS build
WORKDIR /src
COPY facturation.csproj .
RUN dotnet restore                            # Couche mise en cache tant que le .csproj ne change pas
COPY Program.cs .
RUN dotnet publish -c Release -o /app

FROM mcr.microsoft.com/dotnet/aspnet:8.0-alpine
WORKDIR /app
COPY --from=build /app .
USER app                                      # Utilisateur non root fourni par l'image (UID 1654)
EXPOSE 5000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD wget -qO- http://127.0.0.1:5000/health || exit 1
ENTRYPOINT ["dotnet", "facturation.dll"]
```

> 📌 **À retenir** : les trois services suivent **le même contrat d'exploitation** (un `/health`, une configuration par variables d'environnement, un utilisateur non privilégié, une construction multi-étapes), quel que soit leur langage. C'est ce qui rend l'architecture **homogène à exploiter** tout en restant **polyglotte à développer** : pour Docker, Swarm ou Kubernetes, ce ne sont que des conteneurs qui exposent un port et un contrôle de santé.

#### L'assemblage : `compose.yaml`

```yaml
name: boutique

services:
  catalogue:                               # Node.js, sans état
    build: ./catalogue
    image: boutique/catalogue:1.0

  commandes:                               # Java / Spring Boot + sa base dédiée
    build: ./commandes
    image: boutique/commandes:1.0
    environment:
      CATALOGUE_URL: http://catalogue:3000
      DATABASE_URL: jdbc:postgresql://commandes-db:5432/commandes
    depends_on:
      catalogue: { condition: service_healthy }
      commandes-db: { condition: service_healthy }

  commandes-db:                            # Base « par service »
    image: postgres:17-alpine
    environment:
      POSTGRES_USER: commandes
      POSTGRES_PASSWORD: commandes
      POSTGRES_DB: commandes
    volumes:
      - commandes-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -h 127.0.0.1 -U commandes -d commandes"]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 20s

  facturation:                             # C# / ASP.NET, sans état
    build: ./facturation
    image: boutique/facturation:1.0
    environment:
      COMMANDES_URL: http://commandes:8080
    depends_on:
      commandes: { condition: service_healthy }

  passerelle:                              # nginx : seul service exposé à l'extérieur
    image: nginx:1.28-alpine
    ports:
      - "8080:80"
    volumes:
      - ./passerelle/default.conf:/etc/nginx/conf.d/default.conf:ro
    depends_on: [catalogue, commandes, facturation]

volumes:
  commandes-data:
```

La passerelle route par **préfixe d'URL** vers chaque service (fichier `passerelle/default.conf`) :

```nginx
server {
    listen 80;
    resolver 127.0.0.11 valid=10s;              # DNS Docker : services joints par leur nom
    location = /health { return 200 "passerelle ok\n"; }
    location /api/catalogue/   { proxy_pass http://catalogue:3000/; }
    location /api/commandes/   { proxy_pass http://commandes:8080/; }
    location /api/facturation/ { proxy_pass http://facturation:5000/; }
}
```

#### Le flux de bout en bout

```bash
cd ~/demos/avance/04/microservices
docker compose up -d --wait             # Construit (la 1re fois) et démarre les 5 conteneurs

# 1. Le catalogue (Node), à travers la passerelle
curl -s localhost:8080/api/catalogue/produits
```

```json
[{"id":1,"nom":"Clavier mécanique","prix":89.9},{"id":2,"nom":"Souris sans fil","prix":29.9},{"id":3,"nom":"Écran 27 pouces","prix":229}]
```

```bash
# 2. Passer deux commandes (Java) : commandes appelle catalogue, calcule, persiste
curl -s -X POST -H 'Content-Type: application/json' \
     -d '{"produit_id":3,"quantite":2}' localhost:8080/api/commandes/commandes
curl -s -X POST -H 'Content-Type: application/json' \
     -d '{"produit_id":1,"quantite":1}' localhost:8080/api/commandes/commandes
```

```json
{"total":458,"id":1,"produit":"Écran 27 pouces","quantite":2}
{"total":89.9,"id":2,"produit":"Clavier mécanique","quantite":1}
```

```bash
# 3. La facture (C#) de la commande 1 : facturation appelle commandes, ajoute 21 % de TVA
curl -s localhost:8080/api/facturation/facture/1
```

```json
{"commande":1,"produit":"Écran 27 pouces","montant_ht":458,"tva":96.18,"montant_ttc":554.18}
```

Trois langages, un seul flux : la passerelle a reçu la requête, `commandes` (Java) a appelé `catalogue` (Node) puis écrit dans PostgreSQL, et `facturation` (C#) a rappelé `commandes`. **Aucun service ne connaît l'adresse d'un autre** : seulement son **nom** (`catalogue`, `commandes`), résolu par le DNS de Docker.

#### Une base par service

La base `commandes-db` n'appartient qu'au service `commandes`. Les autres services ne la touchent **jamais** directement : ils passent par l'API de `commandes`. On y retrouve la seule table du service :

```bash
docker compose exec commandes-db psql -U commandes -d commandes -c '\dt'
```

```
           List of relations
 Schema |   Name    | Type  |   Owner
--------+-----------+-------+-----------
 public | commandes | table | commandes
```

> 📌 **À retenir** : « une base par service » est ce qui rend les services vraiment **indépendants**. Si deux services partageaient une base, un changement de schéma de l'un casserait l'autre : on retrouverait un monolithe, avec les inconvénients du réseau en plus.

#### Isolation réseau et défaillance partielle

Seule la **passerelle** publie un port sur l'hôte ; les services ne sont joignables qu'**entre eux**, sur le réseau Compose :

```bash
docker compose ps --format '{{.Service}}\t{{.Ports}}'
```

```
catalogue      3000/tcp
commandes      8080/tcp
commandes-db   5432/tcp
facturation    5000/tcp
passerelle     0.0.0.0:8080->80/tcp, [::]:8080->80/tcp
```

Que se passe-t-il si un service tombe ? Arrêtons le `catalogue` :

```bash
docker compose stop catalogue
curl -s -o /dev/null -w "POST /commandes -> %{http_code}\n" -X POST \
     -H 'Content-Type: application/json' -d '{"produit_id":2,"quantite":1}' \
     localhost:8080/api/commandes/commandes
curl -s -o /dev/null -w "GET  /commandes -> %{http_code}\n" localhost:8080/api/commandes/commandes
curl -s localhost:8080/api/facturation/facture/2
docker compose start catalogue
```

```
POST /commandes -> 500
GET  /commandes -> 200
{"commande":2,"produit":"Clavier mécanique","montant_ht":89.9,"tva":18.88,"montant_ttc":108.78}
```

**Passer** une commande échoue (elle a besoin du catalogue), mais **lire** les commandes existantes et **facturer** continuent de fonctionner : la panne est **partielle**, pas totale. C'est à la fois la promesse et le piège des microservices : l'isolation n'est acquise que si chaque service **tolère** la panne de ses dépendances (ici, `commandes` pourrait renvoyer une erreur plus propre, mettre la demande en file, ou servir un catalogue en cache). D'où les délais, nouvelles tentatives et coupe-circuits de l'**ambassadeur** ([4.3](#43-ambassador)).

#### Et dans Swarm ou Kubernetes ?

Le même découpage se déploie à plus grande échelle :

| | Compose (ici) | Swarm (chapitre 6) | Kubernetes (chapitre 15) |
|---|---|---|---|
| Un service | `service` | `service` répliqué sur le *overlay* | `Deployment` + `Service` |
| Découverte | DNS Docker (nom du service) | DNS Swarm, adresse virtuelle (VIP) | DNS du cluster, `Service` |
| Passerelle d'API | nginx/Traefik en conteneur | Traefik, *routing mesh* (chapitre 7) | `Ingress`, `Gateway API` |
| Base par service | un conteneur + volume | service avec contrainte de placement | `StatefulSet`, volume persistant, ou base gérée |
| Mise à l'échelle ciblée | `--scale commandes=3` | `docker service scale` | `kubectl scale`, autoscaling |

> 💡 En production, les services d'état (ici `commandes-db`) sont souvent des **bases gérées** par le fournisseur de cloud, hors du cluster ; les services métier, eux, sont les conteneurs sans état que l'orchestrateur réplique et remplace à volonté.

---

## Résumé

- **Stateless** : l'état (données, sessions, compteurs, fichiers, cache) ne vit pas dans le conteneur. Une réplique de plus, un conteneur tué ou recréé ne perd rien. Les **services d'état** (base, Redis, stockage objet) sont peu nombreux, avec volumes, sauvegardes et placement fixe. `read_only: true` + `tmpfs` révèle l'état caché ; les sessions collantes ne sont qu'une béquille.
- Un répartiteur devant les répliques doit **relire le DNS** de Docker (`resolve` de nginx 1.28) ; on ne publie pas de port fixe sur un service répliqué.
- **Sidecar** : conteneur auxiliaire qui partage un **volume** (journaux) ou l'**espace réseau** (`network_mode: "service:app"`, `--network container:`) de l'application. Sans *pod*, les cycles de vie ne sont pas liés : un redémarrage de l'application hors de Compose casse le sidecar réseau ; Swarm ignore `network_mode`. `deploy.replicas` n'apparie pas une application et son sidecar : avec plusieurs répliques, on déclare **un couple par réplique** (ancres YAML, alias réseau commun ; Prometheus les découvre avec `dns_sd_configs`). Dans Swarm, on apparie par le **numéro de tâche** (`hostname: "web-{{.Task.Slot}}"` et `SCRAPE_URI` templaté) : même nombre de répliques, mesure directe, page d'état réservée à un réseau de supervision.
- **Ambassadeur** : proxy local qui représente un service externe : adresse, bascule, TLS, secrets, délais, nouvelles tentatives. Il bascule les connexions, pas les données. Un *bind mount* de fichier suit l'inode : redémarrez après modification.
- **Init container** : s'exécute jusqu'au bout avant l'application (permissions, migrations, attente). Compose : `depends_on` avec `service_completed_successfully` et `service_healthy`, `up --wait`. Migrations idempotentes, arrêtées à la première erreur, exécutées une seule fois. `pg_isready` en TCP (`-h`).
- **Microservices** : découper l'application en services autonomes (un par domaine métier), **une base par service**, communication **par le réseau** (REST, gRPC, messages), déploiement indépendant, pile **polyglotte**. Une **passerelle d'API** donne un point d'entrée unique ; le DNS de Docker assure la découverte par le nom du service. Les patterns du chapitre en sont les briques (stateless, sidecar, ambassadeur, init). Le coût est l'**exploitation** (réseau, cohérence des données, observabilité) : « monolithe d'abord ».
- **Swarm** n'ordonne pas les services (`depends_on` ignoré ou refusé) : jobs (`replicated-job`) et applications qui réessaient. Kubernetes rend ces patterns natifs (pods, `initContainers`, sidecars).

---

## Glossaire

| Terme | Définition |
|---|---|
| **Adaptateur** (*adapter*) | Sidecar qui présente l'application sous une forme standard (format de métriques, de journaux) |
| **Ambassadeur** (*ambassador*) | Conteneur proxy qui représente un service externe auprès de l'application |
| **Conteneur d'initialisation** (*init container*) | Conteneur qui s'exécute jusqu'à son terme avant l'application |
| **Découverte de services** (*service discovery*) | Trouver l'adresse d'un service par son nom ; dans Docker, par le DNS intégré du réseau |
| **Espace de noms réseau** (*network namespace*) | Pile réseau isolée (interfaces, adresses, ports, `localhost`) que plusieurs conteneurs peuvent partager |
| **État** (*state*) | Information qui survit à une requête et dont les suivantes ont besoin |
| **gRPC** | Protocole d'appel de procédure à distance (HTTP/2, binaire, contrats `.proto`), fréquent entre microservices |
| **Idempotent** | Qui produit le même résultat qu'on l'exécute une ou plusieurs fois |
| **Job** | Service Swarm (`replicated-job`, `global-job`) dont les tâches s'exécutent jusqu'à leur terme |
| **Microservice** | Service autonome responsable d'une capacité métier, déployé et mis à l'échelle indépendamment |
| **Migration** | Script versionné qui fait évoluer le schéma d'une base de données |
| **Monolithe** | Application livrée en une seule unité de déploiement, avec une base de code et une base de données |
| **Passerelle d'API** (*API gateway*) | Point d'entrée unique qui route vers les services et porte TLS, authentification, limitation de débit |
| **Pod** | Groupe de conteneurs Kubernetes partageant réseau et volumes, planifiés et gérés ensemble |
| **Polyglotte** | Se dit d'une architecture où chaque service peut être écrit dans un langage différent |
| **Service d'état** (*backing service*) | Service externe qui porte l'état : base, cache, stockage objet, file de messages |
| **Session collante** (*sticky session*) | Répartition qui renvoie un client toujours vers la même réplique |
| **Sidecar** | Conteneur auxiliaire qui ajoute une fonction à l'application en partageant ses ressources |
| **Stateless / stateful** | Sans état / avec état dans le conteneur |
| **Stockage objet** | Stockage de fichiers par une API HTTP (S3), répliqué et indépendant des conteneurs |
| **Twelve-Factor App** | Méthode de conception d'applications pour les plateformes cloud (12 principes) |

---

## Travaux pratiques

> Prérequis : les trois VM ; tout se fait sur `manager1`, sauf les services « externes » des TP 5 et 6 (`worker1`, `worker2`). Fichiers dans `~/demos/avance/04/` ; image `patterns-app:1.0` construite et images `redis:8-alpine`, `postgres:17`, `nginx:1.28-alpine`, `alpine:3.22`, `nicolaka/netshoot` préparées par le provisionnement. Les images microservices `boutique/catalogue:1.0`, `boutique/commandes:1.0` et `boutique/facturation:1.0` (TP 9) sont également construites par le provisionnement.
>
> Solutions : [Exercices/04_PatternsDArchitecture.md](Exercices/04_PatternsDArchitecture.md)

### TP 1 — Une application avec état

1. Dans `~/demos/avance/04/stateless/`, lancez l'application avec trois répliques (stockage en mémoire). Faites six visites, ouvrez une session et consultez-la quatre fois. Expliquez les résultats.
2. Déposez trois fichiers puis listez-les trois fois. Redémarrez les répliques (`docker compose restart app`) : qu'est-ce qui est perdu, qu'est-ce qui survit ? Et après `docker compose up -d --force-recreate app` ?
3. Utilisez `docker diff` sur une réplique. Que voyez-vous ?
4. Activez des sessions collantes (`ip_hash` dans le bloc `upstream`) et rechargez nginx. La session fonctionne-t-elle ? Comment se répartissent maintenant les visites ? Revenez à la configuration initiale.

### TP 2 — Externaliser l'état

1. Relancez l'application avec `STOCKAGE=redis`. Refaites les visites et la session. Passez à cinq répliques, puis tuez-en une : que se passe-t-il pour la session ? Pour les requêtes ?
2. Supprimez tout sauf les volumes (`down`), relancez : le compteur a-t-il survécu ? Pourquoi ?
3. Les fichiers déposés sont-ils devenus sans état ? Modifiez le fichier Compose pour que toutes les répliques partagent un volume `fichiers` monté sur `/donnees` (`FICHIERS_DIR`). Que se passe-t-il au premier dépôt ? Corrigez avec un conteneur d'initialisation.
4. Vérifiez avec `read_only: true` (et un `tmpfs` sur `/tmp`) que l'application n'écrit plus nulle part ailleurs.

### TP 3 — Sidecars de journaux et de proxy

1. Dans `~/demos/avance/04/sidecar/`, lancez la pile. Faites quelques requêtes ; comparez `docker compose logs app` et `docker compose logs journaux`. Pourquoi monter le volume en lecture seule dans le sidecar ?
2. Testez `/`, `/health` et un `PUT` depuis `manager1`. Pouvez-vous joindre l'application directement, sans le proxy ? Expliquez avec les ports en écoute.
3. Comparez le nom d'hôte, l'adresse IP et `/etc/hosts` des conteneurs `app` et `proxy`.
4. Redémarrez l'application par `docker compose restart app`, puis par `docker restart`. Expliquez la différence et réparez.

### TP 4 — Sidecar de débogage

1. Lancez un conteneur `nginx:1.28-alpine` nommé `tp4`. Essayez d'y exécuter `ss` ou `curl` : pourquoi est-ce impossible ou limité ?
2. Adjoignez-lui un sidecar `nicolaka/netshoot` partageant son réseau et ses processus. Listez ses sockets, ses processus, et interrogez nginx sur `localhost`.
3. Depuis le sidecar, envoyez à nginx le signal `HUP` (rechargement). Vérifiez dans les journaux de `tp4`. Qu'est-ce que cela montre sur la portée de `--pid container:` ?

### TP 5 — Ambassadeur TCP

1. Sur `worker1`, lancez `redis-externe` ; sur `worker2`, `redis-secours`. Écrivez dans chacun une clé `source` différente.
2. Sur `manager1`, lancez la pile `~/demos/avance/04/ambassadeur/`. Vérifiez quel Redis est utilisé. Arrêtez celui de `worker1` : que voit l'application ? Que devient le compteur ? Pourquoi ?
3. Redémarrez le Redis de `worker1`. L'ambassadeur revient-il au principal ? Au bout de combien de temps ?
4. Modifiez la configuration de l'ambassadeur pour ne plus utiliser que `worker2`, avec `sed -i`. Appliquez-la par `nginx -s reload`, puis par un redémarrage. Expliquez.

### TP 6 — Ambassadeur HTTP

1. Sur `worker2`, lancez l'API `api-meteo`. Appelez-la avec `curl` sans clé, puis avec la clé.
2. Appelez `/meteo` de l'application au travers de l'ambassadeur. Où se trouve la clé ? Vérifiez qu'elle n'est pas dans l'environnement du conteneur `app`.
3. Arrêtez l'API : combien de temps l'application attend-elle ? Quelle erreur reçoit-elle ?
4. Quel serait l'intérêt de placer l'ambassadeur dans l'espace réseau de l'application (`network_mode`) ? Faites-le pour l'ambassadeur `api` et adaptez `API_URL`.

### TP 7 — Conteneurs d'initialisation

1. Lancez `~/demos/avance/04/init/` avec `--wait`. Dans quel ordre les conteneurs démarrent-ils ? Dans quel état sont `permissions` et `migration` ? Ajoutez un message et un fichier.
2. Relancez `docker compose up -d`. La migration est-elle rejouée ? Est-ce un problème ?
3. Lancez la variante `sans-attente.yaml` sur une base neuve. Expliquez l'erreur.
4. Ajoutez une migration `003_index.sql` qui crée un index sur `messages(date)`, appliquez-la sans redémarrer l'application.
5. Lancez la variante `MIGRATIONS=./migrations-ko`. Que devient l'application ? Quel est le code de sortie de `docker compose up --wait` ?
6. Pourquoi le contrôle de santé de `db` utilise-t-il `-h 127.0.0.1` ?

### TP 8 — Les patterns dans Swarm

1. Initialisez Swarm sur `manager1`. Créez un job `replicated-job` qui affiche la date et se termine. Observez son état.
2. Écrivez une stack avec un job `migration` (qui dure 5 secondes), un service `app` qui en dépend (`depends_on`) et un sidecar `proxy` en `network_mode: "service:app"`. Déployez-la : quels messages obtenez-vous ? Dans quel ordre les services démarrent-ils ?
3. Redéployez la même stack. Que fait le job ?
4. Quittez Swarm.

### TP 9 — Une application en microservices (Java, C#, Node)

> Dans `~/demos/avance/04/microservices/`. La première `docker compose up` construit les trois images (Maven, SDK .NET, npm) : prévoyez quelques minutes.

1. Démarrez la pile (`docker compose up -d --wait`). Combien de services, dans combien de langages ? Lesquels sont publiés sur un port de l'hôte, lesquels ne sont joignables qu'en interne ? Vérifiez avec `docker compose ps`.
2. À travers la passerelle (port 8080) : listez le catalogue (Node), passez deux commandes (Java), puis demandez la facture de la première (C#). Pour chaque appel, dites quels services sont sollicités et dans quel ordre.
3. Montrez que `commandes` possède **sa** base : listez la table dans `commandes-db`. Pourquoi les autres services ne doivent-ils pas s'y connecter directement ?
4. Arrêtez `catalogue` (`docker compose stop catalogue`). Passez une nouvelle commande, lisez les commandes existantes, facturez-en une. Qu'est-ce qui marche encore, qu'est-ce qui échoue, et pourquoi ? Comment rendre `commandes` plus résilient ?
5. Mettez `commandes` à l'échelle (`--scale commandes=2`). Qu'affiche `docker compose ps` ? Pourquoi peut-on répliquer `commandes` et `facturation`, mais pas `commandes-db` ?
6. Ouvrez un `Dockerfile` au choix : identifiez les deux étapes (construction puis exécution) et expliquez ce que l'image finale **ne** contient **pas**.

---

➡️ **Chapitre suivant** : [5. Cluster Docker](05_ClusterDocker.md)
