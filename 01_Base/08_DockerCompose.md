# Chapitre 8 — Docker Compose

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - expliquer l'intérêt de Docker Compose et son fonctionnement (projet, services, nommage des objets) ;
> - écrire un fichier `compose.yaml` décrivant des services, des volumes et des réseaux ;
> - gérer la configuration avec des variables d'environnement et un fichier `.env` ;
> - ordonner le démarrage des services avec `depends_on` et des contrôles de santé ;
> - construire des images depuis Compose ;
> - piloter une application avec `docker compose up`, `down`, `ps`, `logs`, `exec`, `run`, `build`, `pull` ;
> - déployer une application web avec sa base de données, de façon reproductible.

---

## Sommaire

- [Introduction : pourquoi Docker Compose ?](#introduction--pourquoi-docker-compose-)
- [8.1. Structure d'un fichier `compose.yml`](#81-structure-dun-fichier-composeyml)
  - [8.1.1. Section `services`](#811-section-services)
  - [8.1.2. Sections `volumes` et `networks`](#812-sections-volumes-et-networks)
  - [8.1.3. Variables d'environnement et fichier `.env`](#813-variables-denvironnement-et-fichier-env)
  - [8.1.4. Dépendances entre services (`depends_on`)](#814-dépendances-entre-services-depends_on)
  - [8.1.5. Build d'image depuis Compose](#815-build-dimage-depuis-compose)
- [8.2. Ligne de commande](#82-ligne-de-commande)
  - [8.2.1. `docker compose up` / `down`](#821-docker-compose-up--down)
  - [8.2.2. `docker compose ps` / `logs`](#822-docker-compose-ps--logs)
  - [8.2.3. `docker compose exec` / `run`](#823-docker-compose-exec--run)
  - [8.2.4. `docker compose build` / `pull`](#824-docker-compose-build--pull)
  - [Autres commandes et options utiles](#autres-commandes-et-options-utiles)
  - [Récapitulatif : les chapitres 1 à 7 en syntaxe Compose](#récapitulatif--les-chapitres-1-à-7-en-syntaxe-compose)
- [8.3. Application pratique](#83-application-pratique)
  - [8.3.1. Déployer une application multi-conteneurs (web + base de données)](#831-déployer-une-application-multi-conteneurs-web--base-de-données)
- [Aide-mémoire](#aide-mémoire)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Introduction : pourquoi Docker Compose ?

### Le problème

Au chapitre 4, le déploiement d'un site web et d'une base de données a nécessité plusieurs longues commandes `docker run`, à retaper à l'identique à chaque recréation :

```bash
docker network create app-net
docker volume create pgdata
docker run -d --name db --network app-net --restart unless-stopped \
  --env-file db.env -v pgdata:/var/lib/postgresql/data postgres:17
docker run -d --name web --network app-net --restart unless-stopped \
  -p 8080:8000 -e DB_HOST=db monapp:1.0
```

Avec dix services, cette approche devient ingérable : commandes oubliées, options différentes d'une machine à l'autre, ordre de démarrage à respecter, aucune trace écrite de la configuration.

### La solution

**Docker Compose** décrit une application multi-conteneurs dans **un seul fichier YAML**, versionné avec le code, puis la pilote avec **une seule commande** :

```yaml
services:
  db:
    image: postgres:17
    env_file: db.env
    volumes:
      - pgdata:/var/lib/postgresql/data
    restart: unless-stopped

  web:
    image: monapp:1.0
    ports:
      - "8080:8000"
    environment:
      DB_HOST: db
    restart: unless-stopped

volumes:
  pgdata:
```

```bash
docker compose up -d      # Crée le réseau, le volume et les conteneurs, puis les démarre
docker compose down       # Arrête et supprime les conteneurs et le réseau
```

| Avantage | Explication |
|---|---|
| **Déclaratif** | On décrit l'**état souhaité** ; Compose calcule les actions nécessaires (créer, recréer, ne rien faire). |
| **Reproductible** | Le même fichier produit le même environnement sur le poste du développeur, en test et en production. |
| **Versionné** | Le fichier vit dans Git avec le code : la configuration est relue, historisée, partagée. |
| **Simple** | Réseaux, volumes, ordre de démarrage, noms DNS… sont gérés automatiquement. |
| **Idempotent** | Relancer `docker compose up -d` sans modification ne change rien ; après une modification, seuls les services concernés sont recréés. |

> 💡 Compose cible un **hôte Docker unique**. Pour répartir une application sur plusieurs machines, avec haute disponibilité, on utilise un orchestrateur : Docker Swarm (chapitre 10 et formation avancée), qui accepte d'ailleurs le même format de fichier, ou Kubernetes.

### Compose v1, v2 et suivantes

| Version | Commande | Statut |
|---|---|---|
| **Compose v1** | `docker-compose` (avec un tiret), écrit en Python | **Obsolète**, plus maintenu depuis 2023 |
| **Compose v2 et suivantes** (v2, puis v5 actuellement) | `docker compose` (sans tiret), plugin du client Docker écrit en Go | **Actuel** |

```bash
docker compose version
# Docker Compose version v5.6.0
```

> 📌 **À retenir** : utilisez **`docker compose`** (plugin, installé avec Docker Engine, chapitre 3). Vous trouverez encore `docker-compose` dans d'anciens tutoriels : la syntaxe des fichiers et des sous-commandes est très proche.

Le format des fichiers est normalisé par la **Compose Specification**, un standard ouvert.

### Le projet Compose

Compose regroupe tous les objets d'une application dans un **projet** :

| Élément | Règle |
|---|---|
| **Nom du projet** | Clé `name:` du fichier, sinon option `-p`, sinon **nom du répertoire** qui contient le fichier |
| **Conteneurs** | `<projet>-<service>-<numéro>` : `boutique-web-1`, `boutique-db-1` |
| **Réseaux** | `<projet>_<réseau>` ; réseau créé par défaut : `<projet>_default` |
| **Volumes nommés** | `<projet>_<volume>` : `boutique_pgdata` |
| **Images construites** | Valeur de `image:` si elle est indiquée, sinon `<projet>-<service>` |

Compose retrouve ses objets grâce à des **labels** qu'il pose sur chacun d'eux :

```bash
docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}} / {{index .Config.Labels "com.docker.compose.service"}}' boutique-db-1
# boutique / db
```

> ⚠️ Deux projets portant le **même nom** partagent leurs objets et se marchent dessus. Deux copies d'un même projet dans des répertoires de même nom (par exemple `~/test/app` et `~/prod/app`) ont le même nom de projet : fixez-le explicitement avec `name:` ou `-p`.

---

## 8.1. Structure d'un fichier `compose.yml`

### Le fichier

| Nom de fichier | Statut |
|---|---|
| **`compose.yaml`** | Nom **recommandé** |
| `compose.yml` | Accepté |
| `docker-compose.yaml`, `docker-compose.yml` | Anciens noms, toujours acceptés |

Compose cherche ces fichiers dans le **répertoire courant** (puis dans les répertoires parents). L'option `-f` permet d'en désigner un autre.

### Structure générale

```yaml
name: boutique              # Nom du projet (facultatif)

services:                   # Les conteneurs de l'application (obligatoire)
  web:
    …
  db:
    …

volumes:                    # Les volumes nommés
  pgdata:

networks:                   # Les réseaux
  front:
  back:

configs:                    # Fichiers de configuration (surtout pour Swarm)
secrets:                    # Données sensibles (formation avancée)
```

> 📌 **Ce qui a changé** : les anciens fichiers commencent par une ligne `version: "3.8"` (ou `"2"`, `"3"`…). Cette clé est **obsolète** depuis Compose v2 : elle est ignorée, et Compose affiche un avertissement :
> ```
> WARN[0000] compose.yaml: the attribute `version` is obsolete, it will be ignored, please remove it to avoid potential confusion
> ```
> Supprimez-la des nouveaux fichiers.

### Rappels de syntaxe YAML

| Règle | Exemple |
|---|---|
| L'**indentation** (avec des **espaces**, jamais de tabulations) définit la structure | 2 espaces par niveau |
| Clé / valeur | `image: nginx:1.27` |
| Liste | `- "8080:80"` (un élément par ligne) ou `[front, back]` |
| Dictionnaire sur une ligne | `{ condition: service_healthy }` |
| Commentaire | `# commentaire` |
| Chaîne sur plusieurs lignes | `>` (lignes jointes) ou `\|` (retours à la ligne conservés) |

> ⚠️ Mettez les **ports** entre **guillemets** (`"8080:80"`) : certains analyseurs YAML interprètent les valeurs de la forme `nombre:nombre` comme des nombres en base 60. Les guillemets lèvent toute ambiguïté.

> 💡 `docker compose config` valide le fichier et affiche la configuration **complète**, après interpolation des variables et fusion des fichiers : c'est le premier réflexe en cas de doute.

---

### 8.1.1. Section `services`

Chaque **service** décrit un conteneur (ou plusieurs répliques identiques) : son image, sa configuration, son réseau, son stockage. Le **nom du service** est aussi son **nom DNS** sur les réseaux du projet (chapitre 7).

#### Exemple commenté

```yaml
services:
  web:
    image: nginx:1.27-alpine           # Image à utiliser
    ports:
      - "8080:80"                      # Ports publiés (HÔTE:CONTENEUR)
    volumes:
      - ./site:/usr/share/nginx/html:ro   # Bind mount (chemin relatif au fichier compose)
    environment:
      TZ: Europe/Brussels              # Variables d'environnement
    restart: unless-stopped            # Politique de redémarrage
```

#### Correspondance avec `docker run`

| Clé du service | Option `docker run` | Exemple | Voir |
|---|---|---|---|
| `image` | `IMAGE:TAG` | `image: postgres:17` | ch. 6 |
| `build` | (`docker build`) | `build: ./app` | 8.1.5 |
| `platform` | `--platform` | `platform: linux/amd64` | ch. 2, 6 |
| `container_name` | `--name` | `container_name: ma-base` | ci-dessous |
| `command` | arguments après l'image | `command: ["npm", "start"]` | ch. 4, 6 |
| `entrypoint` | `--entrypoint` | `entrypoint: ["/entrypoint.sh"]` | ch. 6 |
| `stdin_open` / `tty` | `-i` / `-t` | `stdin_open: true` | ci-dessous |
| `ports` | `-p` | `- "127.0.0.1:5432:5432"` | ci-dessous |
| `expose` | `--expose` (documentation) | `- "8000"` | ch. 6 |
| `environment` | `-e` | `DB_HOST: db` | 8.1.3 |
| `env_file` | `--env-file` | `env_file: .env` | 8.1.3 |
| `volumes` | `-v`, `--mount` | `- pgdata:/var/lib/postgresql/data` | 8.1.2 |
| `tmpfs` | `--tmpfs` | `- /tmp:size=64m` | 8.1.2 |
| `networks` | `--network` | `- back` | 8.1.2 |
| `network_mode` | `--network host`, `none`, `container:…` | `network_mode: host` | 8.1.2 |
| `dns`, `dns_search` | `--dns`, `--dns-search` | `dns: [192.168.1.1]` | 8.1.2 |
| `extra_hosts` | `--add-host` | `- "host.docker.internal:host-gateway"` | 8.1.2 |
| `hostname` | `--hostname` | `hostname: api01` | ch. 7 |
| `restart` | `--restart` | `restart: unless-stopped` | ci-dessous |
| `healthcheck` | `--health-cmd`… | voir 8.1.4 | 8.1.4 |
| `user` | `-u` | `user: "10001:10001"` | ch. 6 |
| `working_dir` | `-w` | `working_dir: /app` | ch. 6 |
| `labels` | `-l` | `com.exemple.equipe: back` | ch. 6 |
| `init` | `--init` | `init: true` | ci-dessous |
| `stop_signal` | `--stop-signal` | `stop_signal: SIGQUIT` | ci-dessous |
| `stop_grace_period` | `--stop-timeout` | `stop_grace_period: 30s` | ci-dessous |
| `mem_limit`, `cpus`, `pids_limit` | `--memory`, `--cpus`, `--pids-limit` | `mem_limit: 512m` | ci-dessous |
| `deploy.resources` | `--memory`, `--cpus`, `--pids-limit` | voir ci-dessous | ci-dessous |
| `logging` | `--log-driver`, `--log-opt` | voir ci-dessous | ch. 3, 4 |
| `read_only` | `--read-only` | `read_only: true` | ch. 1 |
| `cap_drop`, `cap_add` | `--cap-drop`, `--cap-add` | `cap_drop: [ALL]` | ch. 1 |
| `security_opt` | `--security-opt` | `- no-new-privileges:true` | ch. 3 |
| `ulimits` | `--ulimit` | `nofile: {soft: 1024, hard: 2048}` | — |

#### Formes courte et longue

Beaucoup de clés acceptent une **forme courte** (concise) et une **forme longue** (explicite, comme `--mount` au chapitre 4) :

```yaml
services:
  db:
    image: postgres:17
    ports:
      - "127.0.0.1:5432:5432"                # Forme courte
      - target: 5432                         # Forme longue équivalente
        host_ip: 127.0.0.1
        published: "5432"
        protocol: tcp
    volumes:
      - pgdata:/var/lib/postgresql/data      # Forme courte
      - type: bind                           # Forme longue
        source: ./init.sql
        target: /docker-entrypoint-initdb.d/init.sql
        read_only: true
```

`environment` accepte une **liste** ou un **dictionnaire** :

```yaml
    environment:            # Dictionnaire (recommandé, plus lisible)
      DB_HOST: db
      DB_PORT: "5432"
    environment:            # Liste
      - DB_HOST=db
      - DB_PORT=5432
```

#### Ports (chapitres 4 et 7)

Toutes les formes de `-p` vues au chapitre 4 existent en syntaxe Compose :

```yaml
services:
  dns:
    image: monserveur-dns:1.0
    ports:
      - "8080:80"                    # -p 8080:80        : toutes les interfaces de l'hôte
      - "127.0.0.1:8443:443"         # -p 127.0.0.1:…    : uniquement depuis l'hôte (chapitre 7)
      - "53:53/udp"                  # -p 53:53/udp      : protocole UDP
      - "6000-6002:6000-6002"        # plage de ports
      - "9000"                       # -p 9000           : port aléatoire de l'hôte (voir docker compose port)
```

> ⚠️ Comme avec `docker run`, un port publié sans adresse écoute sur **toutes les interfaces** et **contourne UFW/firewalld** (chapitres 3 et 7). Publiez sur `127.0.0.1` ce qui ne doit pas être exposé, et ne publiez **pas** les ports des services internes (base de données…) : les autres services du projet les joignent par le réseau.

#### Limites de ressources (chapitre 1)

Les limites de mémoire, de CPU et de nombre de processus (cgroups, chapitre 1) s'écrivent de deux façons équivalentes :

```yaml
services:
  api:
    image: monapp:1.0
    # Forme 1 : clés du service
    mem_limit: 256m           # --memory 256m
    cpus: 0.5                 # --cpus 0.5
    pids_limit: 100           # --pids-limit 100

  worker:
    image: monapp:1.0
    # Forme 2 : section deploy (aussi comprise par Docker Swarm)
    deploy:
      resources:
        limits:
          cpus: "0.25"
          memory: 128M
          pids: 50
        reservations:
          memory: 64M         # Mémoire réservée (garantie minimale)
```

Les limites sont bien appliquées dans les cgroups des conteneurs :

```bash
docker compose exec api cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/cpu.max /sys/fs/cgroup/pids.max
# 268435456
# 50000 100000
# 100
```

> 💡 N'utilisez pas les deux formes pour un même service. La forme `deploy.resources` a l'avantage d'être réutilisable telle quelle avec Docker Swarm : `docker stack deploy` **refuse** un fichier qui contient `mem_limit`, `cpus` ou `pids_limit` (chapitre 10, et partie 2, chapitre 1).

#### Politique de redémarrage (chapitre 4)

| Valeur de `restart` | Équivalent `docker run` |
|---|---|
| `"no"` (défaut) | `--restart no` |
| `on-failure` / `on-failure:3` | `--restart on-failure[:3]` |
| `always` | `--restart always` |
| `unless-stopped` | `--restart unless-stopped` |

> 💡 Écrivez `restart: "no"` **entre guillemets** : dans l'ancienne norme YAML (1.1), `no` sans guillemets est interprété comme le booléen « faux ». Compose v2 et suivantes l'acceptent sans guillemets, mais les guillemets garantissent la compatibilité avec tous les outils.

#### Arrêt, signaux et mode interactif (chapitres 4 et 6)

```yaml
services:
  app:
    image: monapp:1.0
    init: true                # --init : tini en PID 1, transmission des signaux
    stop_signal: SIGTERM      # Signal envoyé par docker compose stop/down (remplace le STOPSIGNAL de l'image)
    stop_grace_period: 20s    # Délai avant SIGKILL (10 s par défaut)

  outil:
    image: alpine:3.22
    stdin_open: true          # -i : garder l'entrée standard ouverte
    tty: true                 # -t : allouer un pseudo-terminal
```

`stdin_open` et `tty` servent à garder actif un conteneur dont la commande est un shell (sinon il s'arrête immédiatement, chapitre 4) ; on s'y rattache avec `docker attach`. Pour une session interactive ponctuelle, `docker compose exec` ou `docker compose run --rm` sont plus simples.

#### Logs (chapitres 3 et 4)

```yaml
services:
  api:
    image: monapp:1.0
    logging:
      driver: json-file
      options:
        max-size: "10m"       # Rotation des logs, si elle n'est pas configurée dans daemon.json
        max-file: "3"
```

#### Sécurité (chapitres 1 et 6)

```yaml
services:
  api:
    image: monapp:1.0
    user: "10001:10001"               # Utilisateur non root
    read_only: true                   # Système de fichiers en lecture seule
    tmpfs:
      - /tmp:size=64m                 # … avec un espace temporaire en mémoire
    cap_drop: [ALL]                   # Aucune capability
    security_opt:
      - no-new-privileges:true        # Pas d'élévation de privilèges (setuid)
```

Ces options sont détaillées dans la partie Sécurité de la formation avancée.

#### `container_name` : à éviter

Par défaut, Compose nomme les conteneurs `<projet>-<service>-<n>`. `container_name` impose un nom fixe, mais :

- le nom doit être **unique sur l'hôte** : deux projets ne peuvent pas l'utiliser ;
- le service ne peut plus avoir **plusieurs répliques** (`--scale`).

Les autres conteneurs du projet joignent un service par son **nom de service** (`db`), quel que soit le nom du conteneur : `container_name` est rarement nécessaire.

---

### 8.1.2. Sections `volumes` et `networks`

#### Volumes

Les **volumes nommés** utilisés par les services doivent être **déclarés** dans la section `volumes` de premier niveau :

```yaml
services:
  db:
    image: postgres:17
    volumes:
      - pgdata:/var/lib/postgresql/data       # Volume nommé (déclaré ci-dessous)
      - ./init:/docker-entrypoint-initdb.d:ro # Bind mount (chemin relatif)
      - /var/log/app:/logs                    # Bind mount (chemin absolu)

volumes:
  pgdata:                                     # Créé sous le nom <projet>_pgdata
```

| Source dans `volumes:` du service | Type |
|---|---|
| Nom déclaré dans `volumes:` | **Volume nommé**, préfixé par le nom du projet |
| Chemin commençant par `./` ou `../` | **Bind mount**, relatif au répertoire du fichier `compose.yaml` |
| Chemin absolu `/…` | **Bind mount** |
| Chemin seul `/data` (sans `:`) | **Volume anonyme** |

> 💡 Contrairement à `docker run -v`, Compose accepte les **chemins relatifs** (`./site`), résolus par rapport au répertoire du fichier `compose.yaml` : le projet reste portable d'une machine à l'autre.

**Syntaxe longue** (équivalent de `--mount`, chapitre 4) :

```yaml
services:
  app:
    image: monapp:1.0
    volumes:
      - type: volume                 # Volume nommé
        source: data
        target: /data
        volume:
          nocopy: true               # Ne pas copier le contenu de l'image dans le volume vide
      - type: bind                   # Bind mount
        source: ./config
        target: /etc/monapp
        read_only: true              # :ro
        bind:
          create_host_path: false    # Erreur si ./config n'existe pas (comme --mount)
      - type: tmpfs                  # tmpfs (chapitre 4)
        target: /cache
        tmpfs:
          size: 33554432             # 32 Mo, en octets

volumes:
  data:
```

> ⚠️ Comme `docker run -v` (chapitre 4), la **syntaxe courte** crée **silencieusement** un répertoire vide, appartenant à root, si la source d'un bind mount n'existe pas. Avec la syntaxe longue et `create_host_path: false`, Compose refuse de démarrer le service :
> ```
> Error response from daemon: invalid mount config for type "bind": bind source path does not exist: /home/stagiaire/projet/config
> ```

#### Utiliser un volume du projet en dehors de Compose

Les volumes portent le **préfixe du projet** : pour les manipuler avec les commandes `docker` du chapitre 4, il faut utiliser ce nom complet.

```bash
docker volume ls --filter label=com.docker.compose.project=compteur
# local     compteur_pgdata

docker volume inspect compteur_pgdata

# Sauvegarde du volume dans une archive (méthode du chapitre 4)
docker run --rm -v compteur_pgdata:/source:ro -v "$PWD":/backup alpine \
  tar czf /backup/pgdata.tar.gz -C /source .
```

Options de déclaration :

```yaml
volumes:
  pgdata:                          # Valeurs par défaut (driver local)

  donnees-existantes:
    external: true                 # Volume créé en dehors de Compose : utilisé tel quel, jamais créé ni supprimé
    name: mon-volume-existant      # Nom réel du volume (sans préfixe de projet)

  nfs-partage:
    driver: local
    driver_opts:                   # Volume sur un partage NFS (chapitre 5)
      type: nfs
      o: "addr=192.168.1.20,rw,nfsvers=4"
      device: ":/exports/partage"
```

#### Réseaux

**Sans section `networks`**, Compose crée un réseau bridge **`<projet>_default`** et y connecte **tous** les services : ils se joignent par leur nom de service (chapitre 7). C'est suffisant pour la plupart des projets.

Pour **segmenter** l'application (chapitre 7, [7.3.2](07_ReseauDocker.md#732-isolation-entre-réseaux)), on déclare des réseaux et on y affecte les services :

```yaml
services:
  proxy:
    image: nginx:1.27-alpine
    ports:
      - "80:80"
    networks:
      - front

  api:
    image: monapp:1.0
    networks:
      - front
      - back

  db:
    image: postgres:17
    networks:
      back:
        aliases:                   # Alias DNS supplémentaires sur ce réseau
          - base

networks:
  front:                           # Créé sous le nom <projet>_front
  back:
    internal: true                 # Pas d'accès vers l'extérieur
```

Options de déclaration d'un réseau :

| Option | Rôle |
|---|---|
| `driver` | Driver (`bridge` par défaut) |
| `internal: true` | Réseau sans accès extérieur |
| `ipam` | Sous-réseau, passerelle (`config: - subnet: 10.50.0.0/24`) |
| `driver_opts` | Options du driver (`com.docker.network.bridge.name`…) |
| `external: true` | Réseau créé en dehors de Compose (partagé entre plusieurs projets, par exemple avec un reverse proxy commun) |
| `name` | Nom réel du réseau, sans préfixe |

> 💡 Dès qu'un service déclare `networks:`, il n'est **plus** connecté au réseau `default` (sauf s'il le cite explicitement).

**Sous-réseau, adresse fixe et options du driver** (chapitre 7) :

```yaml
services:
  api:
    image: monapp:1.0
    networks:
      fixe:
        ipv4_address: 10.77.0.10     # --ip : adresse fixe (réseau personnalisé uniquement)
        aliases:
          - backend                  # --network-alias

networks:
  fixe:
    ipam:
      config:
        - subnet: 10.77.0.0/24       # --subnet
          gateway: 10.77.0.1         # --gateway
    driver_opts:
      com.docker.network.bridge.enable_icc: "false"   # -o … : pas de communication entre conteneurs
```

**Les modes `host`, `none` et `container`** (chapitre 7) ne sont pas des réseaux à déclarer, mais des **modes** du service, avec la clé `network_mode` :

| `network_mode` | Équivalent | Effet |
|---|---|---|
| `host` | `--network host` | Pile réseau de l'hôte ; `ports:` est ignoré |
| `none` | `--network none` | Aucun réseau (seulement `lo`) |
| `"service:db"` | `--network container:<conteneur de db>` | Partage le namespace réseau d'un **autre service** du projet (même IP, même `localhost`) |
| `"container:nom"` | `--network container:nom` | Partage le namespace réseau d'un conteneur extérieur au projet |

```yaml
services:
  supervision:
    image: monoutil:1.0
    network_mode: host

  sidecar:
    image: nicolaka/netshoot
    network_mode: "service:api"      # Outils réseau dans le réseau de "api" (chapitre 7)
```

> ⚠️ `network_mode` est **incompatible** avec `networks:` dans un même service.

**DNS et noms d'hôte** (chapitre 7) :

```yaml
services:
  api:
    image: monapp:1.0
    dns:
      - 192.168.1.1                   # --dns : serveur pour les noms externes
    dns_search:
      - entreprise.local              # --dns-search
    extra_hosts:
      - "host.docker.internal:host-gateway"   # --add-host : joindre un service de l'hôte
      - "legacy:10.99.0.5"
```

> 💡 La clé `links:` existe encore dans la spécification, comme `--link` (chapitre 7), mais elle est **inutile** : sur les réseaux d'un projet, tous les services se résolvent par leur nom.

**Connecter un conteneur extérieur au projet** : les réseaux portent le préfixe du projet.

```bash
docker run --rm --network compteur_back alpine nslookup db.     # Diagnostic depuis le réseau "back"
```

---

### 8.1.3. Variables d'environnement et fichier `.env`

Compose manipule les variables d'environnement à **deux niveaux différents**, qu'il ne faut pas confondre :

```
   1. INTERPOLATION (dans le fichier compose)          2. ENVIRONNEMENT DES CONTENEURS

   Shell de l'utilisateur ─┐                           environment:  ──┐
   Fichier .env du projet ─┼──▶ ${VAR} remplacé dans    env_file:     ──┼──▶ Variables visibles par
                           │    compose.yaml           (image : ENV) ──┘    l'application
                           │    (avant toute création)
```

#### Niveau 1 : l'interpolation `${VAR}`

Dans `compose.yaml`, `${VAR}` est **remplacé** par la valeur d'une variable, **avant** que Compose ne crée quoi que ce soit. Les valeurs viennent :

1. de l'**environnement du shell** qui lance `docker compose` (priorité la plus haute) ;
2. du fichier **`.env`** placé dans le répertoire du projet (lu automatiquement).

```yaml
services:
  web:
    image: monapp:${APP_VERSION:-latest}
    ports:
      - "${WEB_PORT:-8080}:8000"
```

```bash
# .env
APP_VERSION=1.4.2
WEB_PORT=8080
```

```bash
docker compose config | grep -E 'image|published'
#     image: monapp:1.4.2
#         published: "8080"

WEB_PORT=9090 docker compose config | grep published    # Le shell l'emporte sur .env
#         published: "9090"
```

Syntaxes disponibles :

| Syntaxe | Résultat |
|---|---|
| `${VAR}` | Valeur de `VAR` ; chaîne vide (avec un avertissement) si elle n'est pas définie |
| `${VAR:-défaut}` | `défaut` si `VAR` est vide ou non définie |
| `${VAR-défaut}` | `défaut` si `VAR` n'est pas définie |
| `${VAR:?message}` | **Erreur** avec `message` si `VAR` est vide ou non définie |
| `$$` | Un `$` littéral (pour une variable à interpréter **dans le conteneur**, par exemple dans un `healthcheck`) |

```yaml
    environment:
      DB_PASSWORD: ${DB_PASSWORD:?Définissez DB_PASSWORD dans le fichier .env}
```

```
error while interpolating services.web.environment.DB_PASSWORD: required variable DB_PASSWORD is missing a value: Définissez DB_PASSWORD dans le fichier .env
```

#### Niveau 2 : l'environnement des conteneurs

| Clé | Effet |
|---|---|
| `environment:` | Définit des variables **précises** dans le conteneur |
| `env_file:` | Charge **toutes** les variables d'un ou plusieurs fichiers dans le conteneur |

```yaml
services:
  web:
    environment:
      DB_HOST: db
      DB_NAME: ${POSTGRES_DB}           # Interpolation depuis .env, puis transmission au conteneur
  db:
    env_file:
      - db.env                          # Toutes les variables de db.env
```

Ordre de priorité dans le conteneur (de la plus forte à la plus faible) : `environment:` > `env_file:` > `ENV` de l'image.

> ⚠️ **Le fichier `.env` n'est pas transmis automatiquement aux conteneurs** : il sert à l'**interpolation** du fichier compose. Pour que ses variables arrivent dans un conteneur, il faut les citer dans `environment:` (`DB_NAME: ${POSTGRES_DB}`) ou le charger avec `env_file: .env`. Dans ce dernier cas, **toutes** ses variables sont transmises, y compris celles qui ne concernent pas ce service (un port, le mot de passe d'un autre service…) : préférez des fichiers séparés par service, ou `environment:`.

#### Le fichier `.env`

```bash
# Commentaire
POSTGRES_USER=app
POSTGRES_PASSWORD="Mot de passe avec espaces"
APP_VERSION=1.4.2
```

- une variable par ligne, `NOM=valeur` ; lignes vides et commentaires ignorés ;
- contrairement à `docker run --env-file` (chapitre 4), Compose **interprète les guillemets** : `"Mot de passe avec espaces"` donne la valeur sans les guillemets ;
- un autre fichier peut être utilisé avec `docker compose --env-file prod.env up -d`.

> ⚠️ **Sécurité** : le fichier `.env` contient souvent des **mots de passe**. Ajoutez-le au `.gitignore`, et versionnez à la place un fichier **`.env.example`** avec des valeurs fictives, qui documente les variables attendues. Protégez ses droits (`chmod 600 .env`). Les variables restent visibles avec `docker inspect` : pour des secrets plus sensibles, voir les *secrets* dans la formation avancée.

---

### 8.1.4. Dépendances entre services (`depends_on`)

#### Ordre de démarrage

`depends_on` indique qu'un service **dépend** d'un autre. Compose démarre alors les dépendances **avant** lui, et l'arrête **avant** elles.

```yaml
services:
  web:
    image: monapp:1.0
    depends_on:
      - db            # db est démarré avant web
  db:
    image: postgres:17
```

> ⚠️ **Démarré ne veut pas dire prêt.** Dans sa forme courte, `depends_on` attend seulement que le conteneur `db` soit **lancé**, pas que PostgreSQL **accepte les connexions** (ce qui prend quelques secondes, voire plus au premier démarrage). L'application `web` peut donc démarrer trop tôt et échouer à se connecter.

#### Attendre qu'un service soit prêt : `condition` et `healthcheck`

La forme longue de `depends_on` précise **la condition** à attendre :

| Condition | Compose attend que la dépendance… |
|---|---|
| `service_started` | soit démarrée (équivalent de la forme courte) |
| `service_healthy` | soit **en bonne santé** : son `healthcheck` réussit |
| `service_completed_successfully` | se soit **terminée avec succès** (code 0) : utile pour une tâche préalable (migration, initialisation) |

Un **contrôle de santé** (*healthcheck*) est une commande exécutée régulièrement **dans** le conteneur ; son code de sortie (0 = sain) détermine l'état `healthy` / `unhealthy` (détaillé dans la formation avancée).

```yaml
services:
  web:
    image: monapp:1.0
    depends_on:
      db:
        condition: service_healthy     # Attendre que PostgreSQL soit prêt
        restart: true                  # Redémarrer web si db est redémarré par Compose
      migrations:
        condition: service_completed_successfully

  migrations:
    image: monapp:1.0
    command: ["python", "manage.py", "migrate"]
    depends_on:
      db:
        condition: service_healthy

  db:
    image: postgres:17
    environment:
      POSTGRES_USER: app
      POSTGRES_PASSWORD: secret
      POSTGRES_DB: appdb
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 5s          # Fréquence des vérifications
      timeout: 3s           # Durée maximale d'une vérification
      retries: 10           # Échecs consécutifs avant l'état "unhealthy"
      start_period: 10s     # Délai de grâce au démarrage
```

> 💡 Le `$$` empêche Compose d'interpoler `${POSTGRES_USER}` dans le fichier : la variable est évaluée **dans le conteneur**, où elle est définie.

Au démarrage, Compose affiche l'attente :

```
 ✔ Container boutique-db-1          Healthy
 ✔ Container boutique-migrations-1  Exited
 ✔ Container boutique-web-1         Started
```

Commandes de santé courantes :

| Service | `test` |
|---|---|
| PostgreSQL | `["CMD-SHELL", "pg_isready -U $${POSTGRES_USER}"]` |
| MySQL / MariaDB | `["CMD", "healthcheck.sh", "--connect", "--innodb_initialized"]` (image `mariadb`) |
| Redis | `["CMD", "redis-cli", "ping"]` |
| Application web | `["CMD", "curl", "-f", "http://localhost:8000/health"]` (si `curl` est dans l'image) |

> 💡 Si l'image définit déjà une instruction `HEALTHCHECK` (chapitre 6), le service en hérite : la section `healthcheck` de Compose la **remplace**, et `healthcheck: { disable: true }` la **désactive**.

> 📌 **À retenir** : `depends_on` avec `service_healthy` règle l'ordre **au démarrage**. Mais une dépendance peut aussi tomber **plus tard** (redémarrage de la base, coupure réseau). Une application robuste doit donc **réessayer** ses connexions plutôt que de planter à la première erreur.

---

### 8.1.5. Build d'image depuis Compose

Au lieu de `image:`, un service peut indiquer comment **construire** son image avec `build:` (chapitre 6).

#### Forme courte

```yaml
services:
  web:
    build: ./app              # Contexte de build : répertoire contenant le Dockerfile
```

#### Forme longue

```yaml
services:
  web:
    build:
      context: ./app                  # Contexte de build
      dockerfile: Dockerfile.prod     # Autre Dockerfile (relatif au contexte)
      args:                           # Arguments de build (ARG)
        APP_VERSION: ${APP_VERSION:-dev}
      target: production              # Étape d'un multi-stage build (formation avancée)
      labels:                         # LABEL / --label (chapitre 6)
        org.opencontainers.image.version: ${APP_VERSION:-dev}
      tags:                           # Tags supplémentaires (docker tag)
        - "monapp:latest"
      no_cache: true                  # --no-cache
      pull: true                      # --pull : vérifier l'image de base
    image: monapp:${APP_VERSION:-dev} # Nom et tag donnés à l'image construite
```

| Clé de `build` | Option `docker build` (chapitre 6) |
|---|---|
| `context` | Contexte de build (dernier argument) ; son `.dockerignore` s'applique |
| `dockerfile` | `-f` |
| `args` | `--build-arg` |
| `target` | `--target` |
| `labels` | `--label` |
| `tags` | `-t` supplémentaires |
| `no_cache` | `--no-cache` |
| `pull` | `--pull` |

| Situation | Nom de l'image construite |
|---|---|
| `build:` **et** `image:` | La valeur de `image:` (`monapp:1.4.2`) |
| `build:` seul | `<projet>-<service>` (par exemple `boutique-web`) |

Comportement :

- `docker compose up` construit l'image **si elle n'existe pas** ; il ne la **reconstruit pas** si le code a changé ;
- `docker compose up --build` (ou `docker compose build`) force la reconstruction (avec le cache, chapitre 6) ;
- `pull_policy: build` force une construction à chaque `up`.

> 💡 Pour le développement, Compose sait aussi **surveiller** le code source et resynchroniser ou reconstruire automatiquement les conteneurs (`docker compose watch`, section `develop:` du service). Cette fonction dépasse le cadre de ce chapitre.

---

## 8.2. Ligne de commande

Toutes les commandes s'exécutent **dans le répertoire du projet** (celui qui contient `compose.yaml`), ou avec `-f` / `-p`. Elles agissent sur **tous les services**, ou sur ceux dont on donne le nom.

```bash
docker compose [OPTIONS GLOBALES] COMMANDE [OPTIONS] [SERVICE...]
```

### 8.2.1. `docker compose up` / `down`

#### `docker compose up`

`up` amène le projet dans l'état décrit par le fichier : il crée les réseaux et les volumes manquants, télécharge ou construit les images manquantes, crée et démarre les conteneurs, dans l'ordre des dépendances.

```bash
docker compose up             # Au premier plan : logs de tous les services, Ctrl+C arrête tout
docker compose up -d          # En arrière-plan (detached) : le cas courant
docker compose up -d web      # Seulement web (et ses dépendances)
```

```
 Network boutique_back Created
 Network boutique_front Created
 Volume boutique_pgdata Created
 Container boutique-db-1 Created
 Container boutique-web-1 Created
 Container boutique-db-1 Started
 Container boutique-db-1 Healthy
 Container boutique-web-1 Started
```

**`up` est idempotent.** Relancé, il compare la configuration de chaque conteneur à celle du fichier :

| Situation | Action de Compose | Message |
|---|---|---|
| Rien n'a changé | Rien | `Running` |
| La configuration du service a changé (port, variable, image…) | **Recrée** uniquement ce conteneur | `Recreate` / `Recreated` |
| Le service a été retiré du fichier | Rien (conteneur « orphelin ») ; `--remove-orphans` le supprime | avertissement |

Options utiles :

| Option | Rôle |
|---|---|
| `-d` | Arrière-plan |
| `--build` | Reconstruire les images avant de démarrer |
| `--force-recreate` | Recréer tous les conteneurs, même sans changement |
| `--no-deps` | Ne pas démarrer les dépendances |
| `--remove-orphans` | Supprimer les conteneurs de services qui n'existent plus dans le fichier |
| `--wait` | Attendre que les services soient démarrés **et en bonne santé** avant de rendre la main (utile en CI) |
| `--scale web=3` | Nombre de répliques d'un service |
| `--pull always` | Toujours vérifier les nouvelles versions des images |

> ⚠️ `--scale` ne fonctionne pas avec un port publié **fixe** (`"8080:80"`) : plusieurs répliques ne peuvent pas utiliser le même port de l'hôte. On publie alors un port aléatoire (`"80"`) ou l'on place un reverse proxy devant.

#### `docker compose down`

`down` **arrête et supprime** les conteneurs et les réseaux du projet.

```bash
docker compose down              # Conteneurs + réseaux (les volumes sont CONSERVÉS)
docker compose down -v           # + volumes nommés et anonymes du projet ⚠️ données perdues
docker compose down --rmi local  # + images construites par Compose (sans tag personnalisé)
docker compose down --rmi all    # + toutes les images utilisées par le projet
```

```
 Container boutique-web-1 Removed
 Container boutique-db-1 Removed
 Network boutique_back Removed
 Network boutique_front Removed
```

> ⚠️ **`docker compose down -v` efface les données** (base de données, fichiers téléversés…). Sans `-v`, les volumes sont conservés : un `docker compose up -d` ultérieur retrouve les données.

#### `stop`, `start`, `restart`

| Commande | Effet | Conteneurs |
|---|---|---|
| `docker compose stop [service]` | Arrête les conteneurs | **Conservés** (état `exited`) |
| `docker compose start [service]` | Redémarre des conteneurs arrêtés | Les mêmes |
| `docker compose restart [service]` | Arrête puis redémarre | Les mêmes, **sans** prise en compte des modifications du fichier |
| `docker compose up -d` | Applique le fichier | Recréés si leur configuration a changé |
| `docker compose down` | Supprime | Supprimés |

> 📌 **À retenir** : après avoir **modifié `compose.yaml`** (ou `.env`), utilisez **`docker compose up -d`**, et non `restart` : `restart` redémarre les conteneurs existants sans appliquer la nouvelle configuration.

---

### 8.2.2. `docker compose ps` / `logs`

#### `docker compose ps`

Liste les conteneurs **du projet** (alors que `docker ps` liste tous les conteneurs de l'hôte) :

```bash
docker compose ps
```

```
NAME             IMAGE          COMMAND                  SERVICE   CREATED          STATUS                    PORTS
boutique-db-1    postgres:17    "docker-entrypoint.s…"   db        17 seconds ago   Up 16 seconds (healthy)   5432/tcp
boutique-web-1   boutique-web   "python -m flask --a…"   web       16 seconds ago   Up 10 seconds             127.0.0.1:8080->8000/tcp
```

| Option | Rôle |
|---|---|
| `-a` | Inclure les conteneurs arrêtés |
| `--services` | Lister uniquement les noms de services |
| `--status running` | Filtrer par état |
| `-q` | Uniquement les ID |
| `--format` | Format personnalisé : `--format 'table {{.Service}}\t{{.State}}\t{{.Status}}'` |

```bash
docker compose ls       # Liste des projets Compose de l'hôte, avec leur état et leurs fichiers
```

#### `docker compose logs`

Affiche les logs de **tous les services** du projet, **préfixés** par le nom du conteneur :

```bash
docker compose logs                  # Tous les services
docker compose logs -f               # En continu
docker compose logs -f --tail 50 web # Les 50 dernières lignes de web, puis en continu
docker compose logs -t db            # Avec horodatage
docker compose logs --since 10m      # Depuis 10 minutes
docker compose logs --no-log-prefix web  # Sans préfixe
```

```
web-1  | 172.26.0.1 - - [19/Oct/2026 10:34:39] "GET / HTTP/1.1" 200 -
db-1   | 2026-10-19 10:34:24.136 UTC [1] LOG:  database system is ready to accept connections
```

> 💡 `docker compose logs -f` sur tous les services est très utile pour **suivre un démarrage** et voir dans quel ordre les services s'initialisent, ou lequel échoue.

---

### 8.2.3. `docker compose exec` / `run`

#### `docker compose exec`

Exécute une commande dans le conteneur **en cours d'exécution** d'un service (équivalent de `docker exec`, chapitre 4), désigné par son **nom de service** :

```bash
docker compose exec db psql -U app -d appdb          # Session interactive
docker compose exec web sh                           # Shell
docker compose exec -u root web id                   # Autre utilisateur
docker compose exec -T db pg_dump -U app appdb > sauvegarde.sql   # Sans pseudo-terminal
```

| Option | Rôle |
|---|---|
| `-T` | **Pas de pseudo-terminal** : indispensable quand la sortie est redirigée vers un fichier ou que l'entrée vient d'un fichier (scripts, CI) |
| `-u` | Utilisateur |
| `-w` | Répertoire de travail |
| `-e` | Variable d'environnement |
| `--index 2` | Réplique ciblée, quand le service en a plusieurs |

> 💡 Contrairement à `docker exec`, `docker compose exec` alloue un pseudo-terminal **par défaut** (pas besoin de `-it`). D'où l'option `-T` pour le désactiver.

#### `docker compose run`

Lance un **nouveau conteneur ponctuel** (*one-off*) pour un service, avec sa configuration (image, variables, volumes, réseaux), et y exécute une commande :

```bash
docker compose run --rm web python manage.py migrate     # Tâche ponctuelle
docker compose run --rm web sh                           # Shell dans un conteneur jetable
docker compose run --rm --no-deps web pytest             # Sans démarrer les dépendances
```

```
 Container boutique-db-1 Running
 Container boutique-db-1 Waiting
 Container boutique-db-1 Healthy
 Container boutique-web-run-64aa1f8ab062 Creating
 Container boutique-web-run-64aa1f8ab062 Created
…
```

| | `exec` | `run` |
|---|---|---|
| Conteneur | **Existant**, en cours d'exécution | **Nouveau** (`<projet>-<service>-run-<id>`) |
| Le service doit tourner | Oui | Non |
| Dépendances | — | Démarrées (sauf `--no-deps`) |
| Ports publiés | — | **Non publiés** par défaut (option `--service-ports`) |
| Après la commande | Le conteneur continue | Le conteneur s'arrête (supprimé avec `--rm`) |
| Usage | Diagnostic, administration d'un service actif | Migrations, tests, scripts d'administration, commandes ponctuelles |

> ⚠️ Sans `--rm`, chaque `docker compose run` laisse un conteneur arrêté. Prenez l'habitude de toujours ajouter `--rm`.

---

### 8.2.4. `docker compose build` / `pull`

#### `docker compose build`

Construit (ou reconstruit) les images des services qui ont une section `build:` :

```bash
docker compose build                 # Tous les services à construire
docker compose build web             # Un seul service
docker compose build --no-cache      # Sans cache
docker compose build --pull          # En vérifiant les mises à jour des images de base
docker compose up -d --build         # Reconstruire puis appliquer (raccourci courant)
```

#### `docker compose pull`

Télécharge les **dernières versions** des images des services (pour leur tag) :

```bash
docker compose pull                      # Toutes les images
docker compose pull db                   # Une seule
docker compose pull --ignore-buildable   # Ignorer les services construits localement
```

> ⚠️ Pour un service qui a **à la fois** `build:` et `image:`, `docker compose pull` tente de télécharger l'image depuis un registry. Si elle n'y a jamais été publiée, la commande échoue (`pull access denied for …, repository does not exist`). Utilisez `--ignore-buildable`, ou `--ignore-pull-failures`.

#### Mettre à jour une application

```bash
docker compose pull            # 1. Télécharger les nouvelles versions des images
docker compose up -d           # 2. Recréer les conteneurs dont l'image a changé
docker image prune -f          # 3. (Facultatif) supprimer les anciennes images inutilisées
```

Seuls les conteneurs dont l'image a effectivement changé sont recréés ; les volumes, et donc les données, sont conservés.

`docker compose push` publie dans leur registry les images des services qui ont `build:` et `image:` (chapitre 6).

---

### Autres commandes et options utiles

#### Commandes

| Commande | Rôle |
|---|---|
| `docker compose config` | Valider le fichier et afficher la configuration résolue |
| `docker compose config --services` / `--volumes` | Lister les services / volumes |
| `docker compose ls` | Lister les projets de l'hôte |
| `docker compose top` | Processus de chaque conteneur |
| `docker compose port web 8000` | Port de l'hôte associé au port 8000 de `web` |
| `docker compose images` | Images utilisées par les conteneurs du projet |
| `docker compose events` | Événements des conteneurs du projet |
| `docker compose stats` | Consommation de ressources |
| `docker compose cp` | Copier des fichiers (comme `docker cp`) |
| `docker compose kill`, `pause`, `unpause`, `rm` | Comme leurs équivalents `docker` |
| `docker compose watch` | Synchroniser automatiquement le code en développement |

#### Options globales

| Option | Rôle |
|---|---|
| `-f fichier.yaml` | Fichier à utiliser ; **répétable** pour combiner plusieurs fichiers |
| `-p nom` | Nom du projet |
| `--env-file fichier` | Fichier de variables pour l'interpolation (au lieu de `.env`) |
| `--profile nom` | Activer un profil (ci-dessous) |

#### Fichier de surcharge et combinaison de fichiers

Si un fichier **`compose.override.yaml`** existe à côté de `compose.yaml`, Compose le **fusionne automatiquement** par-dessus. Usage classique : `compose.yaml` contient la configuration commune, `compose.override.yaml` les réglages de **développement** (code monté en bind mount, mode débogage, ports supplémentaires).

```yaml
# compose.override.yaml (développement, fusionné automatiquement)
services:
  web:
    environment:
      FLASK_DEBUG: "1"
    volumes:
      - ./app:/app
```

Pour la production, on combine explicitement d'autres fichiers (le fichier de surcharge n'est alors **pas** lu) :

```bash
docker compose -f compose.yaml -f compose.prod.yaml up -d
docker compose -f compose.yaml -f compose.prod.yaml config   # Vérifier le résultat de la fusion
```

#### Profils

Un service associé à un **profil** n'est démarré que si ce profil est **activé**. Pratique pour des outils facultatifs (administration, débogage) :

```yaml
services:
  adminer:
    image: adminer
    ports:
      - "127.0.0.1:8081:8080"
    profiles: [outils]
```

```bash
docker compose up -d                      # adminer n'est PAS démarré
docker compose --profile outils up -d     # adminer est démarré
```

### Récapitulatif : les chapitres 1 à 7 en syntaxe Compose

| Notion | Chapitre | Commande `docker` | Syntaxe ou commande Compose |
|---|---|---|---|
| Limites mémoire / CPU / processus (cgroups) | 1 | `--memory`, `--cpus`, `--pids-limit` | `mem_limit`, `cpus`, `pids_limit` ou `deploy.resources.limits` |
| Choix de l'architecture | 2, 6 | `--platform` | `platform:` (service), `platforms:` (build) |
| Changer de daemon (contextes) | 2 | `docker --context serveur …`, `DOCKER_HOST` | `docker --context serveur compose up -d` |
| Rotation des logs | 3 | `--log-opt`, `daemon.json` | `logging:` |
| Options du daemon (`bip`, `default-address-pools`, `live-restore`…) | 3 | `daemon.json` | Non concernées : elles s'appliquent aussi aux projets Compose (plages d'adresses des réseaux créés, notamment) |
| Lancer en arrière-plan | 4 | `docker run -d` | `docker compose up -d` |
| Nom du conteneur | 4 | `--name` | Nom du service (`<projet>-<service>-1`), ou `container_name` |
| Conteneur jetable | 4 | `docker run --rm` | `docker compose run --rm` |
| Mode interactif | 4 | `-it` | `stdin_open`, `tty` ; `docker compose exec`, `docker compose run` |
| Signaux, arrêt propre | 4, 6 | `--init`, `--stop-signal`, `--stop-timeout` | `init`, `stop_signal`, `stop_grace_period` |
| Politique de redémarrage | 4 | `--restart` | `restart:` |
| Logs | 4 | `docker logs` | `docker compose logs` |
| Commande dans un conteneur actif | 4 | `docker exec` | `docker compose exec` (`-T` pour les scripts) |
| Inspecter | 4 | `docker inspect` | `docker inspect <projet>-<service>-1` ; `docker compose config` pour la configuration |
| Copier des fichiers | 4 | `docker cp` | `docker compose cp` |
| Événements | 4 | `docker events` | `docker compose events` |
| Publier des ports | 4, 7 | `-p` | `ports:` (forme courte ou longue) |
| Variables d'environnement | 4 | `-e`, `--env-file` | `environment:`, `env_file:` (guillemets interprétés) |
| Volume nommé | 4 | `-v nom:/chemin` | `volumes:` du service + section `volumes:` (nom préfixé) |
| Bind mount | 4 | `-v /chemin:/chemin[:ro]`, `--mount type=bind` | `- ./chemin:/chemin[:ro]` (chemin relatif accepté), syntaxe longue `type: bind` |
| tmpfs | 4 | `--tmpfs` | `tmpfs:` ou `type: tmpfs` |
| Sauvegarde d'une base | 4 | `docker exec db pg_dump …` | `docker compose exec -T db pg_dump …` |
| Interface graphique | 5 | Portainer, Docker Desktop | Portainer : menu **Stacks** (déploiement d'un fichier Compose, éventuellement depuis Git) ; Docker Desktop : conteneurs regroupés par projet |
| Image de base, Dockerfile | 6 | `docker build` | `build:` (`context`, `dockerfile`, `args`, `target`…) |
| Nom et tag de l'image | 6 | `-t`, `docker tag` | `image:`, `build.tags` |
| Publier une image | 6 | `docker push` | `docker compose push` |
| Utilisateur non root | 6 | `-u` | `user:` (ou `USER` dans le Dockerfile) |
| Contrôle de santé | 6 | `HEALTHCHECK` | `healthcheck:` (remplace ou désactive celui de l'image) |
| Réseau personnalisé | 7 | `docker network create` | Réseau `<projet>_default` automatique, ou section `networks:` |
| Réseau interne | 7 | `--internal` | `internal: true` |
| Sous-réseau, passerelle | 7 | `--subnet`, `--gateway` | `ipam: config:` |
| Adresse IP fixe | 7 | `--ip` | `ipv4_address:` |
| Alias réseau | 7 | `--network-alias` | `aliases:` (par réseau) |
| Modes `host`, `none`, `container:` | 7 | `--network host` / `none` / `container:x` | `network_mode: host` / `none` / `"service:x"` / `"container:x"` |
| Isolation dans un réseau (ICC) | 7 | `-o com.docker.network.bridge.enable_icc=false` | `driver_opts:` du réseau |
| Serveurs DNS, entrées `/etc/hosts` | 7 | `--dns`, `--dns-search`, `--add-host` | `dns`, `dns_search`, `extra_hosts` |
| `--link` (déprécié) | 7 | `--link` | `links:` (inutile : résolution par nom de service) |

---

## 8.3. Application pratique

### 8.3.1. Déployer une application multi-conteneurs (web + base de données)

**Objectif** : une application web Python (Flask) qui compte les visites dans une base PostgreSQL, avec :

- une image construite depuis le code source ;
- une base de données persistante, démarrée et **prête** avant l'application ;
- un réseau `back` **interne** pour la base, inaccessible depuis l'extérieur ;
- la configuration et les mots de passe dans un fichier `.env` non versionné ;
- un outil d'administration de la base, facultatif (profil).

```
                        Navigateur
                            │ 127.0.0.1:8080
   ┌────────────────────────┼──────────────── réseau "front" ─────────────┐
   │                 ┌──────┴──────┐                                      │
   │                 │     web     │  (image construite depuis ./app)     │
   └─────────────────┤   :8000     ├──────────────────────────────────────┘
   ┌─────────────────┤             ├──────── réseau "back" (internal) ────┐
   │                 └──────┬──────┘                                      │
   │                 ┌──────┴──────┐        ┌─────────────┐               │
   │                 │     db      │        │   adminer   │ (profil       │
   │                 │ PostgreSQL  │        │  (outils)   │  "outils")    │
   │                 └──────┬──────┘        └─────────────┘               │
   └────────────────────────┼─────────────────────────────────────────────┘
                     volume pgdata
```

#### 1. Arborescence du projet

```
compteur/
├── compose.yaml
├── .env                 # Configuration et secrets (NON versionné)
├── .env.example         # Modèle versionné
├── .gitignore
└── app/
    ├── Dockerfile
    ├── .dockerignore
    ├── requirements.txt
    └── app.py
```

#### 2. L'application

`app/app.py` :

```python
import os
import psycopg
from flask import Flask

app = Flask(__name__)

def connexion():
    return psycopg.connect(
        host=os.environ["DB_HOST"],
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )

@app.route("/")
def index():
    with connexion() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS visites (id SERIAL PRIMARY KEY, date TIMESTAMP DEFAULT now())")
        conn.execute("INSERT INTO visites DEFAULT VALUES")
        total = conn.execute("SELECT count(*) FROM visites").fetchone()[0]
    return f"Bonjour ! Cette page a été vue {total} fois.\n"

@app.route("/health")
def health():
    return "OK\n"
```

`app/requirements.txt` :

```
flask==3.1.1
psycopg[binary]==3.2.9
```

`app/Dockerfile` (chapitre 6) :

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --system --uid 10001 app
COPY . .

USER app
EXPOSE 8000
CMD ["python", "-m", "flask", "--app", "app", "run", "--host", "0.0.0.0", "--port", "8000"]
```

`app/.dockerignore` :

```gitignore
__pycache__
**/*.pyc
Dockerfile
.dockerignore
```

#### 3. La configuration

`.env` :

```bash
# Base de données
POSTGRES_USER=app
POSTGRES_PASSWORD=ChangeMoi_2026!
POSTGRES_DB=appdb

# Application
APP_VERSION=1.0.0
WEB_PORT=8080
```

`.env.example` (versionné, sans vrai mot de passe) :

```bash
POSTGRES_USER=app
POSTGRES_PASSWORD=a-definir
POSTGRES_DB=appdb
APP_VERSION=1.0.0
WEB_PORT=8080
```

`.gitignore` :

```gitignore
.env
```

#### 4. Le fichier `compose.yaml`

```yaml
name: compteur

services:
  web:
    build: ./app
    image: compteur-web:${APP_VERSION:-dev}
    ports:
      - "127.0.0.1:${WEB_PORT:-8080}:8000"
    environment:
      DB_HOST: db
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?définir POSTGRES_PASSWORD dans .env}
      POSTGRES_DB: ${POSTGRES_DB}
    depends_on:
      db:
        condition: service_healthy
    networks:
      - front
      - back
    restart: unless-stopped

  db:
    image: postgres:17
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?définir POSTGRES_PASSWORD dans .env}
      POSTGRES_DB: ${POSTGRES_DB}
    volumes:
      - pgdata:/var/lib/postgresql/data
    networks:
      - back
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 5s
      timeout: 3s
      retries: 10
    restart: unless-stopped

  adminer:
    image: adminer
    ports:
      - "127.0.0.1:8081:8080"
    environment:
      ADMINER_DEFAULT_SERVER: db
    networks:
      - front
      - back
    profiles: [outils]

volumes:
  pgdata:

networks:
  front:
  back:
    internal: true
```

Les choix effectués :

| Choix | Raison |
|---|---|
| `name: compteur` | Nom de projet fixe, indépendant du nom du répertoire |
| `build` + `image` avec `${APP_VERSION}` | L'image construite porte un tag de version explicite |
| Ports publiés sur `127.0.0.1` | Pas d'exposition directe au réseau ; un reverse proxy ou un tunnel SSH s'en charge |
| `${…:?…}` sur le mot de passe | Démarrage impossible si `.env` est absent ou incomplet |
| `environment:` plutôt qu'`env_file: .env` | Chaque service ne reçoit que les variables qui le concernent |
| `depends_on` + `service_healthy` + `healthcheck` | `web` démarre quand PostgreSQL accepte les connexions |
| Réseau `back` `internal` | La base n'est joignable que par `web` et `adminer`, et n'a pas d'accès sortant |
| Volume `pgdata` | Données persistantes |
| `restart: unless-stopped` | Redémarrage automatique, y compris après un reboot |
| Profil `outils` pour `adminer` | L'outil d'administration n'est démarré qu'à la demande |

#### 5. Déploiement

```bash
cd compteur
docker compose config --quiet && echo "Fichier valide"    # Validation
docker compose up -d --build                              # Construction et démarrage
```

```
 Image compteur-web:1.0.0 Built
 Network compteur_back Created
 Network compteur_front Created
 Volume compteur_pgdata Created
 Container compteur-db-1 Created
 Container compteur-web-1 Created
 Container compteur-db-1 Started
 Container compteur-db-1 Waiting
 Container compteur-db-1 Healthy
 Container compteur-web-1 Started
```

#### 6. Vérifications

```bash
docker compose ps
curl http://127.0.0.1:8080/
# Bonjour ! Cette page a été vue 1 fois.
curl http://127.0.0.1:8080/
# Bonjour ! Cette page a été vue 2 fois.

docker compose logs --tail 5 web
docker compose exec db psql -U app -d appdb -c "SELECT count(*) FROM visites;"
```

#### 7. Administration ponctuelle

```bash
docker compose --profile outils up -d        # Démarre adminer
# Navigateur : http://127.0.0.1:8081 (système PostgreSQL, serveur db, utilisateur app)
docker compose --profile outils stop adminer # L'arrête
```

#### 8. Cycle de vie

```bash
# Modification du code : reconstruction et recréation du seul service web
docker compose up -d --build

# Sauvegarde de la base sur l'hôte
docker compose exec -T db pg_dump -U app appdb > sauvegarde-$(date +%F).sql

# Arrêt et suppression des conteneurs ; les données sont conservées
docker compose down
docker compose up -d
curl http://127.0.0.1:8080/
# Bonjour ! Cette page a été vue 3 fois.      ← le compteur a survécu

# Suppression complète, données comprises
docker compose --profile outils down -v --rmi local
```

> 💡 L'option `--profile outils` est nécessaire à `down` pour que Compose prenne aussi en compte le service `adminer`, s'il a été démarré.

---

## Aide-mémoire

| Besoin | Commande |
|---|---|
| Valider le fichier | `docker compose config` |
| Démarrer / appliquer les modifications | `docker compose up -d` |
| Reconstruire et démarrer | `docker compose up -d --build` |
| État des services | `docker compose ps` |
| Logs | `docker compose logs -f --tail 50 [service]` |
| Shell dans un service | `docker compose exec service sh` |
| Commande ponctuelle | `docker compose run --rm service commande` |
| Arrêter sans supprimer | `docker compose stop` |
| Supprimer (données conservées) | `docker compose down` |
| Supprimer avec les données | `docker compose down -v` ⚠️ |
| Mettre à jour les images | `docker compose pull && docker compose up -d` |
| Projets de l'hôte | `docker compose ls` |

---

## Résumé

- **Docker Compose** décrit une application multi-conteneurs dans un fichier YAML (**`compose.yaml`**) et la pilote avec `docker compose`. C'est un outil **déclaratif**, **reproductible** et **versionnable**, pour un hôte unique.
- La commande actuelle est **`docker compose`** (plugin, v2 et suivantes) ; `docker-compose` (v1) est obsolète. La clé **`version:`** est obsolète et ignorée.
- Les objets d'un **projet** sont nommés `<projet>-<service>-<n>` (conteneurs), `<projet>_<nom>` (réseaux, volumes) ; un réseau `<projet>_default` relie tous les services, qui se joignent par leur **nom de service**.
- La section **`services`** reprend les options de `docker run` (`image`, `ports`, `environment`, `volumes`, `networks`, `restart`…). Les sections **`volumes`** et **`networks`** déclarent les volumes nommés et les réseaux (`internal`, `external`…).
- **Interpolation** : `${VAR}` est remplacé à partir du shell et du fichier **`.env`** (syntaxes `:-`, `:?`, `$$`). L'**environnement des conteneurs** se définit avec `environment:` et `env_file:`. Le `.env` contient des secrets : il ne doit pas être versionné.
- **`depends_on`** ordonne le démarrage ; avec `condition: service_healthy` et un **`healthcheck`**, Compose attend que la dépendance soit **prête**.
- **`build:`** construit l'image depuis un Dockerfile ; `image:` lui donne son nom.
- Commandes : `up -d` (idempotent, recrée ce qui a changé), `down` (conserve les volumes ; `-v` les supprime), `stop`/`start`/`restart`, `ps`, `logs`, `exec` (conteneur actif, `-T` pour les scripts), `run --rm` (conteneur ponctuel), `build`, `pull`, `config`.
- **`compose.override.yaml`** est fusionné automatiquement ; `-f` combine des fichiers ; les **profils** activent des services facultatifs.
- Toutes les notions des chapitres précédents ont leur **équivalent Compose** : limites de ressources (`mem_limit`, `cpus`, `pids_limit`, `deploy.resources`), signaux (`init`, `stop_signal`, `stop_grace_period`), volumes en syntaxe longue (`create_host_path`, `tmpfs`, `nocopy`), réseaux (`ipam`, `ipv4_address`, `aliases`, `internal`, `driver_opts`), modes `network_mode` (`host`, `none`, `service:`), DNS (`dns`, `extra_hosts`) — voir le tableau récapitulatif.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Compose Specification** | Standard ouvert qui définit le format des fichiers Compose. |
| **`compose.yaml`** | Fichier décrivant les services, volumes et réseaux d'une application. |
| **Conteneur ponctuel** (*one-off*) | Conteneur créé par `docker compose run` pour une tâche unique. |
| **Déclaratif** | Approche où l'on décrit l'état souhaité, l'outil calculant les actions nécessaires. |
| **`.env`** | Fichier de variables lu automatiquement par Compose pour l'interpolation. |
| **Fichier de surcharge** | `compose.override.yaml`, fusionné automatiquement avec `compose.yaml`. |
| **Healthcheck** | Commande exécutée régulièrement dans un conteneur pour déterminer s'il est en bonne santé. |
| **Idempotent** | Qui produit le même résultat quel que soit le nombre d'exécutions. |
| **Interpolation** | Remplacement des `${VAR}` du fichier compose par leur valeur. |
| **Orphelin** (conteneur) | Conteneur d'un service qui n'existe plus dans le fichier compose. |
| **Profil** | Étiquette qui conditionne le démarrage d'un service à son activation (`--profile`). |
| **Projet** | Ensemble des conteneurs, réseaux et volumes d'une application Compose, identifiés par un nom. |
| **Service** | Définition d'un conteneur (ou de plusieurs répliques identiques) dans `compose.yaml`. |
| **YAML** | Format de fichier texte structuré par l'indentation, utilisé par Compose. |

---

## Travaux pratiques

> Prérequis : Docker et le plugin Compose (`docker compose version`), `curl`. Créez un répertoire de travail `~/tp8` ; chaque TP utilise un sous-répertoire.
>
> Solutions : [Exercices/08_DockerCompose.md](Exercices/08_DockerCompose.md)

### TP 1 — De `docker run` à Compose

Le chapitre 4 (TP 8) déployait un site nginx et une base PostgreSQL avec ces commandes :

```bash
docker run -d --name tp8-web --restart unless-stopped -p 8080:80 \
  -v ~/tp8/site:/usr/share/nginx/html:ro nginx:1.27
docker run -d --name tp8-db --restart unless-stopped --env-file db.env \
  -v tp8-pgdata:/var/lib/postgresql/data -p 127.0.0.1:5432:5432 postgres:17
```

1. Dans `~/tp8/tp1`, écrivez le fichier `compose.yaml` équivalent (services `web` et `db`), avec un répertoire `site/` contenant un `index.html` et un fichier `db.env`.
2. Validez le fichier avec `docker compose config`. Ajoutez une ligne `version: "3.8"` en tête : que se passe-t-il ? Retirez-la.
3. Démarrez le projet. Quels objets Docker ont été créés, et comment sont-ils nommés ? Vérifiez avec `docker ps`, `docker network ls` et `docker volume ls`.
4. Depuis le conteneur `web`, joignez la base par son nom de service.
5. Relancez `docker compose up -d` sans rien changer, puis après avoir modifié le port publié de `web` en 8090. Qu'affiche Compose dans chaque cas ?
6. Arrêtez avec `docker compose down`, redémarrez, et vérifiez que les données de la base ont survécu. Supprimez tout, volumes compris.

### TP 2 — Variables et fichier `.env`

Dans `~/tp8/tp2`, utilisez ce fichier :

```yaml
services:
  info:
    image: alpine:3.22
    command: ["sh", "-c", "env | grep -E '^(APP_|SECRET)' | sort"]
    environment:
      APP_NAME: ${APP_NAME:-mon-app}
      APP_ENV: ${APP_ENV:?APP_ENV doit être défini}
      APP_PORT: ${APP_PORT}
```

1. Lancez `docker compose run --rm info` sans fichier `.env`. Que se passe-t-il ?
2. Créez un `.env` avec `APP_ENV=dev`. Relancez. Quelles valeurs prennent `APP_NAME` et `APP_PORT` ? Quel avertissement s'affiche ?
3. Lancez `APP_ENV=prod docker compose run --rm info`. Quelle valeur l'emporte ?
4. Ajoutez `SECRET_TOKEN=abc123` dans `.env`. Apparaît-il dans le conteneur ? Ajoutez `env_file: .env` au service : et maintenant ?
5. Créez un fichier `prod.env` et utilisez-le à la place de `.env` avec l'option `--env-file`.
6. Ajoutez `APP_TITLE="Mon application"` dans `.env` (avec `env_file: .env`). Comparez la valeur obtenue avec celle de `docker run --env-file .env alpine env`.
7. Affichez la configuration résolue avec `docker compose config`.

### TP 3 — Dépendances et contrôles de santé

Dans `~/tp8/tp3` :

1. Écrivez un projet avec un service `db` (`postgres:17`, mot de passe défini) et un service `client` (`postgres:17`, commande `psql -h db -U postgres -c 'SELECT now();'`, variable `PGPASSWORD`), avec un `depends_on` en **forme courte**. Lancez `docker compose up` (au premier plan) après avoir supprimé le volume éventuel. Le client réussit-il ?
2. Ajoutez un `healthcheck` à `db` et passez le `depends_on` en `condition: service_healthy`. Relancez depuis zéro : observez l'ordre et l'état `Healthy`.
3. Ajoutez un service `init` qui crée une table dans la base puis se termine, et faites dépendre `client` de `init` avec `service_completed_successfully`. Le client lit-il la table ?
4. Que se passe-t-il si `init` échoue (code de sortie non nul) ?
5. Nettoyez.

### TP 4 — Les commandes au quotidien

Reprenez le projet du TP 1 (ou celui de la section 8.3).

1. Affichez l'état des services, puis uniquement leurs noms, puis les projets Compose de l'hôte.
2. Suivez les logs de tous les services, générez du trafic sur `web`, puis n'affichez que les 5 dernières lignes de `web` sans préfixe.
3. Ouvrez une session `psql` dans `db` avec `exec`. Faites une sauvegarde SQL vers un fichier de l'hôte : pourquoi faut-il `-T` ?
4. Lancez un conteneur ponctuel du service `web` qui affiche la version de nginx. Combien de conteneurs existent ensuite, avec et sans `--rm` ?
5. Comparez `docker compose stop` puis `start`, `docker compose restart`, et `docker compose up -d` après avoir modifié une variable d'environnement de `web`. Lequel prend en compte la modification ?
6. Créez un fichier `compose.override.yaml` qui ajoute une variable `DEBUG=1` à `web`. Vérifiez qu'il est pris en compte automatiquement, puis ignorez-le avec `-f`.
7. Ajoutez un service `adminer` dans un profil `outils`. Démarrez le projet avec et sans le profil.
8. Nettoyez.

### TP 5 — Construire depuis Compose

Dans `~/tp8/tp5`, reprenez l'application Flask du chapitre 6 (TP 5 : `app.py`, `requirements.txt`, `Dockerfile`).

1. Écrivez un `compose.yaml` qui construit l'image depuis `./app`, en lui passant l'argument de build `APP_VERSION` à partir d'une variable de `.env`, et qui nomme l'image `tp5-app:<version>`. Publiez le port 8000 sur `127.0.0.1`.
2. Démarrez le projet. Modifiez `app.py`, puis relancez `docker compose up -d` : la modification est-elle visible ? Que faut-il faire ?
3. Retirez la clé `image:` : quel nom Compose donne-t-il à l'image construite ?
4. Changez la version dans `.env` et reconstruisez. Combien d'images `tp5-app` existent ?
5. Lancez `docker compose pull`. Que se passe-t-il ? Corrigez la commande.
6. Nettoyez, y compris les images construites.

### TP 6 — Application complète

1. Déployez l'application « compteur » de la section [8.3.1](#831-déployer-une-application-multi-conteneurs-web--base-de-données) en créant tous ses fichiers.
2. Vérifiez : compteur qui s'incrémente, isolation de la base (la base ne peut pas joindre Internet, et elle n'est pas joignable depuis un conteneur extérieur au projet), utilisateur non root dans `web`.
3. Démarrez `adminer` avec son profil et consultez la table `visites` depuis le navigateur (si vous travaillez sur une VM distante, utilisez un tunnel SSH, chapitre 5).
4. Modifiez le message de l'application, passez la version à `1.1.0` dans `.env` et déployez la nouvelle version. Quels conteneurs ont été recréés ? Le compteur a-t-il été conservé ?
5. Sauvegardez la base, supprimez tout avec `down -v`, redéployez, puis restaurez la sauvegarde.
6. Supprimez temporairement `POSTGRES_PASSWORD` du `.env` et lancez `docker compose up -d`. Que se passe-t-il ?
7. Nettoyez.

### TP 7 — Les notions des chapitres 1 à 7 en syntaxe Compose

Dans `~/tp8/tp7`, écrivez **un seul** fichier `compose.yaml` (projet `tp7`) qui reproduit les commandes suivantes, puis vérifiez chaque point.

```bash
# Chapitre 1 : limites de ressources
docker run -d --name limite --memory 256m --cpus 0.5 --pids-limit 100 alpine:3.22 sleep infinity

# Chapitre 4 : arrêt propre, redémarrage, tmpfs, bind mount en lecture seule (qui doit exister)
docker run -d --name app --init --stop-timeout 20 --restart on-failure:3 \
  --tmpfs /cache:size=32m --mount type=bind,source=$PWD/config,target=/etc/app,readonly \
  alpine:3.22 sleep infinity

# Chapitre 7 : réseau personnalisé, IP fixe, alias, ICC désactivé, DNS
docker network create --subnet 10.77.0.0/24 --gateway 10.77.0.1 \
  -o com.docker.network.bridge.enable_icc=false fixe
docker run -d --name api --network fixe --ip 10.77.0.10 --network-alias backend \
  --dns 1.1.1.1 --add-host legacy:10.99.0.5 alpine:3.22 sleep infinity

# Chapitre 7 : partage du namespace réseau, réseau de l'hôte, aucun réseau
docker run -d --name sidecar --network container:api alpine:3.22 sleep infinity
docker run -d --name hote --network host alpine:3.22 sleep infinity
docker run -d --name isole --network none alpine:3.22 sleep infinity

# Chapitres 4 et 7 : ports UDP et plage, sur la boucle locale
docker run -d --name ports -p 127.0.0.1:15353:53/udp -p 127.0.0.1:16000-16002:6000-6002 alpine:3.22 sleep infinity
```

1. Écrivez le fichier et validez-le avec `docker compose config`.
2. Démarrez le projet **sans** créer le répertoire `config` : que se passe-t-il ? Créez-le et relancez.
3. Vérifiez les limites du service `limite` dans ses cgroups.
4. Vérifiez dans `app` : le PID 1, la taille de `/cache`, la lecture seule de `/etc/app`, la politique de redémarrage.
5. Vérifiez l'adresse IP de `api` et de `sidecar`, la résolution de `backend` et de `legacy`, et le contenu de `/etc/resolv.conf` de `api`.
6. Vérifiez le nom d'hôte de `hote` et les interfaces de `isole`.
7. Affichez les ports de l'hôte associés au port 53/udp et au port 6001 du service `ports`.
8. Nettoyez.

---

➡️ **Chapitre suivant** : [9. Résolution des incidents courants](09_ResolutionDesIncidents.md)
