# Chapitre 4 — Docker en ligne de commande

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - lancer des conteneurs en arrière-plan, en mode interactif ou de façon éphémère ;
> - lister, démarrer, arrêter, redémarrer et supprimer des conteneurs ;
> - comprendre ce qui se passe lors de l'arrêt d'un conteneur (signaux, délais, codes de sortie) ;
> - consulter les logs d'un conteneur, y exécuter des commandes, l'inspecter et copier des fichiers ;
> - publier des ports, passer des variables d'environnement et monter des volumes ;
> - suivre le cycle de vie d'un conteneur et choisir une politique de redémarrage ;
> - déployer un serveur web et une base de données avec des données persistantes.

---

## Sommaire

- [4.1. Gestion des conteneurs](#41-gestion-des-conteneurs)
  - [4.1.1. `docker run` et ses options principales](#411-docker-run-et-ses-options-principales)
  - [4.1.2. `docker ps`, `docker start`, `docker stop`, `docker restart`](#412-docker-ps-docker-start-docker-stop-docker-restart)
  - [4.1.3. `docker rm` et `docker kill`](#413-docker-rm-et-docker-kill)
- [4.2. Interaction avec les conteneurs](#42-interaction-avec-les-conteneurs)
  - [4.2.1. `docker logs`](#421-docker-logs)
  - [4.2.2. `docker exec`](#422-docker-exec)
  - [4.2.3. `docker inspect`](#423-docker-inspect)
  - [4.2.4. `docker cp`](#424-docker-cp)
- [4.3. Ports, variables et volumes](#43-ports-variables-et-volumes)
  - [4.3.1. Publication de ports (`-p`)](#431-publication-de-ports--p)
  - [4.3.2. Variables d'environnement (`-e`, `--env-file`)](#432-variables-denvironnement--e---env-file)
  - [4.3.3. Volumes et bind mounts (`-v`, `--mount`)](#433-volumes-et-bind-mounts--v---mount)
- [4.4. Cycle de vie d'un conteneur](#44-cycle-de-vie-dun-conteneur)
  - [4.4.1. États d'un conteneur](#441-états-dun-conteneur)
  - [4.4.2. Politiques de redémarrage (`--restart`)](#442-politiques-de-redémarrage---restart)
- [4.5. Application pratique](#45-application-pratique)
  - [4.5.1. Déployer un serveur web](#451-déployer-un-serveur-web)
  - [4.5.2. Déployer une base de données avec persistance](#452-déployer-une-base-de-données-avec-persistance)
- [Aide-mémoire](#aide-mémoire)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 4.1. Gestion des conteneurs

### 4.1.1. `docker run` et ses options principales

#### Syntaxe

```
docker run [OPTIONS] IMAGE[:TAG] [COMMANDE] [ARGUMENTS...]
```

`docker run` enchaîne trois opérations :

1. **télécharger** l'image si elle n'est pas présente localement (`docker pull`) ;
2. **créer** le conteneur (`docker create`) ;
3. **démarrer** le conteneur (`docker start`).

> ⚠️ **L'ordre des éléments compte.** Tout ce qui se trouve **avant** le nom de l'image est une option de Docker ; tout ce qui se trouve **après** est la commande exécutée **dans** le conteneur.
>
> ```bash
> docker run --name test alpine echo bonjour   # ✅ --name est une option de Docker
> docker run alpine echo bonjour --name test   # ❌ affiche "bonjour --name test"
> ```

#### Remplacer la commande par défaut

Chaque image définit une **commande par défaut** (instruction `CMD` du Dockerfile, voir chapitre 6). Les éléments placés après le nom de l'image la **remplacent** :

```bash
docker run alpine                        # Commande par défaut d'alpine : /bin/sh (se termine aussitôt)
docker run alpine echo "Bonjour"         # Exécute echo à la place
docker run alpine cat /etc/os-release    # Affiche la distribution du conteneur
docker run nginx nginx -v                # Affiche la version de nginx au lieu de lancer le serveur
```

```bash
# Commande par défaut d'une image
docker image inspect --format '{{json .Config.Entrypoint}} {{json .Config.Cmd}}' nginx
# ["/docker-entrypoint.sh"] ["nginx","-g","daemon off;"]
```

#### `-d` : mode détaché (arrière-plan)

Sans `-d`, le conteneur s'exécute au **premier plan** : le terminal affiche sa sortie et reste bloqué jusqu'à la fin du conteneur.

Avec `-d` (*detached*), le conteneur s'exécute en **arrière-plan** : Docker affiche son identifiant et rend la main.

```bash
docker run nginx              # Premier plan : logs à l'écran, Ctrl+C arrête nginx
docker run -d nginx           # Arrière-plan : affiche l'ID du conteneur
# 7f3c9a1b2d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8
```

On utilise `-d` pour tous les **services** (serveur web, base de données…).

#### `-i` et `-t` : mode interactif

| Option | Rôle |
|---|---|
| `-i` (`--interactive`) | Garde l'**entrée standard** (`stdin`) ouverte : on peut envoyer du texte au conteneur. |
| `-t` (`--tty`) | Alloue un **pseudo-terminal** : invite de commande, couleurs, édition de ligne, `Ctrl+C`… |
| `-it` | Les deux combinés : **shell interactif**. |

```bash
docker run -it alpine sh          # Shell dans un conteneur Alpine
docker run -it ubuntu bash        # Shell bash dans un conteneur Ubuntu
docker run -it python:3.13        # Interpréteur Python interactif
```

Dans le conteneur :

- `exit` (ou `Ctrl+D`) termine le shell, donc le **processus principal**, donc **le conteneur s'arrête** ;
- **`Ctrl+P` puis `Ctrl+Q`** détache le terminal **sans arrêter** le conteneur. On s'y rattache avec `docker attach <conteneur>`.

| Combinaison | Usage |
|---|---|
| `-d` | Service en arrière-plan |
| `-it` | Session interactive |
| `-dit` | Conteneur interactif lancé en arrière-plan, auquel on se rattachera plus tard |
| `-i` seul | Envoyer des données sur l'entrée standard : `echo "SELECT 1;" \| docker run -i …` |
| aucune | Commande ponctuelle dont on veut voir la sortie : `docker run alpine date` |

> 💡 **Pourquoi `docker run alpine` s'arrête-t-il immédiatement ?** Sa commande par défaut est un shell. Sans `-it`, le shell n'a pas de terminal ni d'entrée : il n'a rien à faire et se termine. Le conteneur s'arrête avec lui (voir chapitre 9).

#### `--name` : nommer le conteneur

```bash
docker run -d --name web nginx
```

- Sans `--name`, Docker génère un nom aléatoire de la forme `adjectif_scientifique` (`quirky_turing`, `eager_newton`).
- Le nom doit être **unique** sur l'hôte. Sinon : `Conflict. The container name "/web" is already in use by container "7f3c…"`.
- Le nom permet de désigner le conteneur dans toutes les commandes (`docker stop web`, `docker logs web`) et sert de **nom DNS** sur les réseaux personnalisés (chapitre 7).

On peut aussi désigner un conteneur par son **ID**, ou par un **préfixe** non ambigu de son ID :

```bash
docker stop 7f3c9a1b2d4e     # ID court (12 caractères)
docker stop 7f3                # Préfixe, s'il est unique
```

```bash
docker rename web web-old      # Renommer un conteneur existant
```

#### `--rm` : conteneur éphémère

Avec `--rm`, le conteneur est **supprimé automatiquement** dès qu'il s'arrête, ainsi que ses volumes **anonymes**.

```bash
docker run --rm alpine date                 # Aucun conteneur arrêté ne reste après exécution
docker run --rm -it ubuntu bash             # Shell jetable
docker run --rm -v "$PWD":/data alpine ls /data
```

À utiliser pour les **commandes ponctuelles**, les tests, les outils. À éviter pour les services, dont on veut pouvoir consulter les logs après un arrêt.

> ⚠️ `--rm` est incompatible avec une politique de redémarrage (`--restart`).

#### Autres options courantes

| Option | Rôle | Voir |
|---|---|---|
| `-p 8080:80` | Publier un port | [4.3.1](#431-publication-de-ports--p) |
| `-e VAR=valeur`, `--env-file` | Variables d'environnement | [4.3.2](#432-variables-denvironnement--e---env-file) |
| `-v`, `--mount` | Volumes et bind mounts | [4.3.3](#433-volumes-et-bind-mounts--v---mount) |
| `--restart unless-stopped` | Politique de redémarrage | [4.4.2](#442-politiques-de-redémarrage---restart) |
| `--network monreseau` | Réseau auquel connecter le conteneur | Chapitre 7 |
| `-w /app` (`--workdir`) | Répertoire de travail dans le conteneur | |
| `-u 1000:1000` (`--user`) | Utilisateur (UID:GID) qui exécute le processus | Chapitre 9 |
| `-h monhote` (`--hostname`) | Nom d'hôte du conteneur | |
| `--entrypoint sh` | Remplacer le point d'entrée de l'image | Chapitre 6 |
| `--memory 512m`, `--cpus 1.5` | Limites de ressources | Chapitre 1 |
| `--init` | Utiliser un mini-processus init comme PID 1 (transmission des signaux) | [4.1.2](#412-docker-ps-docker-start-docker-stop-docker-restart) |
| `--pull always` | Toujours vérifier si une version plus récente de l'image existe | |
| `--platform linux/amd64` | Choisir l'architecture de l'image | Chapitre 2 |
| `-l clé=valeur` (`--label`) | Ajouter une étiquette (métadonnée) au conteneur | |
| `--read-only` | Système de fichiers du conteneur en lecture seule | Formation avancée |

```bash
docker run --help          # Liste complète des options
```

#### `docker create` : créer sans démarrer

```bash
docker create --name web nginx    # Crée le conteneur (état "created")
docker start web                  # Le démarre
```

`docker run -d` = `docker create` + `docker start`.

---

### 4.1.2. `docker ps`, `docker start`, `docker stop`, `docker restart`

#### `docker ps` : lister les conteneurs

```bash
docker ps          # Conteneurs en cours d'exécution
docker ps -a       # Tous les conteneurs, y compris arrêtés (--all)
```

```
CONTAINER ID   IMAGE          COMMAND                  CREATED          STATUS                      PORTS                  NAMES
7f3c9a1b2d4e   nginx          "/docker-entrypoint.…"   5 minutes ago    Up 5 minutes                0.0.0.0:8080->80/tcp   web
b2e4d6f8a0c1   alpine         "date"                   10 minutes ago   Exited (0) 10 minutes ago                          eager_newton
```

| Colonne | Contenu |
|---|---|
| `CONTAINER ID` | Identifiant court (12 premiers caractères) |
| `IMAGE` | Image utilisée |
| `COMMAND` | Commande exécutée (tronquée) |
| `CREATED` | Date de création |
| `STATUS` | État : `Up …`, `Exited (code) …`, `Created`, `Restarting`, `Paused`, `(healthy)`… |
| `PORTS` | Ports publiés (`hôte->conteneur`) |
| `NAMES` | Nom du conteneur |

**Options utiles :**

| Option | Rôle |
|---|---|
| `-a` | Tous les conteneurs |
| `-q` | Uniquement les ID (pour les scripts) |
| `-l` | Le dernier conteneur créé |
| `-n 3` | Les 3 derniers conteneurs créés |
| `-s` | Taille de la couche en écriture (et taille virtuelle) |
| `--no-trunc` | Ne pas tronquer les colonnes |
| `-f` / `--filter` | Filtrer |
| `--format` | Choisir les colonnes affichées |

**Filtres :**

```bash
docker ps -a --filter status=exited          # Conteneurs arrêtés
docker ps --filter name=web                  # Nom contenant "web"
docker ps --filter ancestor=nginx            # Conteneurs créés à partir de l'image nginx
docker ps --filter label=projet=demo         # Conteneurs portant ce label
docker ps --filter publish=8080              # Conteneurs publiant le port 8080
docker ps -a --filter exited=137             # Conteneurs terminés avec le code 137
```

Valeurs possibles de `status` : `created`, `running`, `paused`, `restarting`, `exited`, `removing`, `dead`.

**Format personnalisé :**

```bash
docker ps --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"
docker ps --format '{{.Names}} → {{.Status}}'
docker ps --format json | jq .
```

Champs disponibles : `.ID`, `.Names`, `.Image`, `.Command`, `.CreatedAt`, `.RunningFor`, `.Status`, `.State`, `.Ports`, `.Size`, `.Labels`, `.Mounts`, `.Networks`.

> 💡 Un format par défaut peut être défini dans `~/.docker/config.json` avec la clé `psFormat` (voir chapitre 3).

#### `docker start` : démarrer un conteneur existant

```bash
docker start web              # Démarre un conteneur arrêté ou créé
docker start web db cache     # Plusieurs conteneurs à la fois
docker start -a web           # Démarre et attache la sortie (--attach)
docker start -ai monshell     # Démarre un conteneur interactif et s'y rattache
```

> 📌 **À retenir** : `docker start` redémarre le conteneur **avec sa configuration d'origine** et sa **couche en écriture** (les fichiers modifiés sont conservés). On ne peut **pas modifier** les ports, volumes ou variables d'un conteneur existant : il faut le **supprimer et le recréer** avec `docker run`.

> 💡 `docker update` permet toutefois de modifier à chaud quelques paramètres : limites de ressources et politique de redémarrage (`docker update --restart unless-stopped web`).

#### `docker stop` : arrêter proprement

```bash
docker stop web               # Arrêt propre
docker stop -t 30 web         # Délai de grâce de 30 secondes (--time)
docker stop $(docker ps -q)   # Arrêter tous les conteneurs en cours d'exécution
```

Déroulement d'un `docker stop` :

```
   docker stop web
         │
         ▼
   Envoi du signal SIGTERM au processus principal (PID 1)
         │
         ├── Le processus se termine proprement ──────────▶ Exited (0 ou 143)
         │   (ferme ses connexions, écrit ses données)
         │
         └── Toujours actif après 10 secondes ────────────▶ SIGKILL → Exited (137)
             (délai modifiable avec -t)
```

- Le signal **`SIGTERM`** demande poliment au processus de s'arrêter : une application bien écrite termine ses traitements en cours, ferme ses fichiers et connexions, puis s'arrête.
- Passé le **délai de grâce** (10 secondes par défaut), Docker envoie **`SIGKILL`**, qui tue le processus immédiatement, sans lui laisser la possibilité de réagir.
- Une image peut définir un autre signal d'arrêt (`STOPSIGNAL` dans le Dockerfile). Par exemple, l'image `nginx` utilise `SIGQUIT`, qui déclenche un arrêt « gracieux » de nginx.

> ⚠️ **Le problème du PID 1.** Dans un conteneur, le processus principal est le **PID 1**. Or le noyau traite le PID 1 de façon particulière : il **ignore les signaux** pour lesquels il n'a pas explicitement prévu de traitement. Un script shell ou un programme qui ne gère pas `SIGTERM` ne s'arrête donc pas : Docker attend 10 secondes, puis le tue avec `SIGKILL`. Conséquences : arrêts lents, et risque de perte de données.
>
> Solutions :
> - l'option **`--init`** : Docker place un mini-processus init (`tini`) en PID 1, qui transmet les signaux à l'application et récupère les processus zombies ;
> - écrire l'application ou son script de démarrage pour qu'elle gère `SIGTERM` (`exec` dans les scripts, voir chapitre 6).

```bash
# Sans --init : "sleep" en PID 1 ignore SIGTERM → arrêt au bout de 10 s
docker run -d --name s1 alpine sleep 1000
time docker stop s1           # ≈ 10 s

# Avec --init : tini transmet SIGTERM à sleep → arrêt immédiat
docker run -d --name s2 --init alpine sleep 1000
time docker stop s2           # < 1 s

docker rm s1 s2
```

#### `docker restart`

```bash
docker restart web            # Équivaut à docker stop + docker start
docker restart -t 5 web       # Délai de grâce de 5 secondes
```

Le conteneur conserve sa configuration et sa couche en écriture ; son processus principal est relancé.

#### `docker pause` / `docker unpause`

```bash
docker pause web              # Gèle tous les processus du conteneur (cgroup freezer)
docker unpause web            # Les reprend
```

Les processus ne reçoivent aucun signal : ils sont simplement suspendus (plus aucun temps CPU), en gardant leur mémoire.

#### `docker attach` et `docker wait`

```bash
docker attach web             # Se rattacher à l'entrée/sortie du processus principal
docker wait job               # Attendre la fin d'un conteneur et afficher son code de sortie
```

> ⚠️ Avec `docker attach`, un `Ctrl+C` est transmis au processus principal et peut **arrêter le conteneur**. Pour consulter la sortie d'un conteneur, préférez `docker logs -f` ; pour obtenir un shell, `docker exec`.

---

### 4.1.3. `docker rm` et `docker kill`

#### `docker rm` : supprimer un conteneur

```bash
docker rm web                   # Supprime un conteneur arrêté
docker rm web db cache          # Plusieurs conteneurs
docker rm -f web                # Force : tue (SIGKILL) puis supprime un conteneur en cours d'exécution
docker rm -v web                # Supprime aussi les volumes anonymes du conteneur
```

La suppression efface :

- la **couche en écriture** du conteneur (les fichiers modifiés ou créés) ;
- sa **configuration** ;
- ses **logs**.

Elle ne supprime **pas** l'image, ni les **volumes nommés**, ni les bind mounts.

```bash
docker rm web
# Error response from daemon: cannot remove container "/web": container is running: stop the container before removing or force remove
```

**Suppressions en masse :**

```bash
docker container prune                         # Tous les conteneurs arrêtés (demande confirmation)
docker container prune -f                      # Sans confirmation
docker container prune --filter until=24h      # Arrêtés depuis plus de 24 heures
docker rm $(docker ps -aq --filter status=exited)
docker rm -f $(docker ps -aq)                  # ⚠️ TOUS les conteneurs, y compris en cours d'exécution
```

> ⚠️ Ces commandes agissent sur **tous** les conteneurs de la machine, y compris ceux des autres utilisateurs ou projets. Sur un serveur partagé, ciblez par nom ou par label.

#### `docker kill` : envoyer un signal

```bash
docker kill web                 # Envoie SIGKILL : arrêt immédiat et brutal
docker kill -s SIGHUP web       # Envoie un autre signal (--signal)
docker kill -s HUP web          # Le préfixe SIG est facultatif
```

| | `docker stop` | `docker kill` |
|---|---|---|
| Signal par défaut | `SIGTERM` (ou `STOPSIGNAL` de l'image) | `SIGKILL` |
| Délai de grâce | Oui (10 s), puis `SIGKILL` | Non |
| Arrêt propre de l'application | ✅ Oui | ❌ Non : risque de perte ou de corruption de données |
| Usage | Arrêt normal | Conteneur bloqué qui ne répond pas à `stop` ; envoi d'un signal particulier |

`docker kill -s` sert aussi à envoyer un signal **sans arrêter** le conteneur, par exemple pour recharger une configuration :

```bash
docker kill -s HUP web          # nginx relit sa configuration sans s'arrêter
```

#### Les codes de sortie

Le code de sortie du processus principal est affiché dans `docker ps -a` (`Exited (137)`) et dans `docker inspect` (`.State.ExitCode`). Il renseigne sur la cause de l'arrêt :

| Code | Signification |
|---|---|
| **0** | Fin normale |
| **1** | Erreur générique de l'application |
| **125** | Erreur de **Docker lui-même** (option invalide, conflit de nom…) : le conteneur n'a pas pu être créé ou démarré |
| **126** | La commande existe mais **ne peut pas être exécutée** (permissions, ce n'est pas un exécutable) |
| **127** | La commande est **introuvable** dans le conteneur |
| **128 + n** | Processus tué par le **signal n** |
| **130** | 128 + 2 : `SIGINT` (`Ctrl+C`) |
| **137** | 128 + 9 : **`SIGKILL`** — `docker kill`, délai de `docker stop` dépassé, ou **manque de mémoire** (OOM, voir chapitre 1) |
| **143** | 128 + 15 : **`SIGTERM`** — arrêt par `docker stop`, l'application n'a pas intercepté le signal mais ne l'a pas ignoré non plus |

```bash
docker run alpine sh -c "exit 3"; echo $?       # 3
docker run alpine commande-inexistante; echo $? # 127
docker run --option-inconnue alpine; echo $?    # 125
```

Ces codes sont la première piste de diagnostic d'un conteneur qui s'arrête (chapitre 9).

---

## 4.2. Interaction avec les conteneurs

### 4.2.1. `docker logs`

#### Principe

Docker capture tout ce que le **processus principal** du conteneur écrit sur sa **sortie standard** (`stdout`) et sa **sortie d'erreur** (`stderr`). `docker logs` affiche ces messages.

```bash
docker logs web                            # Tous les logs
docker logs -f web                         # Suivre en continu (--follow), Ctrl+C pour quitter
docker logs --tail 50 web                  # Les 50 dernières lignes
docker logs -f --tail 20 web               # Les 20 dernières lignes, puis en continu
docker logs -t web                         # Avec horodatage (--timestamps)
docker logs --since 10m web                # Depuis 10 minutes (s, m, h)
docker logs --since 2026-10-19T09:00:00 web
docker logs --since 1h --until 30m web     # Entre il y a 1 h et il y a 30 min
```

> 💡 `docker logs` restitue `stdout` et `stderr` sur les sorties correspondantes du terminal. Pour filtrer **tous** les messages avec `grep`, il faut regrouper les deux flux :
> ```bash
> docker logs web 2>&1 | grep -i error
> ```

#### Bonnes pratiques

- Une application conteneurisée doit écrire ses logs sur **`stdout`/`stderr`**, et non dans des fichiers à l'intérieur du conteneur. C'est la convention de Docker (et des applications « *twelve-factor* »).
- Les images officielles respectent cette convention. Par exemple, l'image `nginx` redirige ses fichiers de logs vers les sorties standard :

```bash
docker run --rm nginx ls -l /var/log/nginx/
# access.log -> /dev/stdout
# error.log -> /dev/stderr
```

- Les logs sont conservés **tant que le conteneur existe**, même arrêté : on peut consulter les logs d'un conteneur qui a planté. Ils disparaissent avec `docker rm`.
- Ils sont stockés par le **driver de logs** (`json-file` par défaut) dans `/var/lib/docker/containers/<id>/<id>-json.log`. Pensez à la **rotation** (`max-size`, `max-file`, voir chapitre 3).

```bash
docker run -d --name log-test --log-opt max-size=1m --log-opt max-file=2 nginx   # Rotation pour ce conteneur
docker inspect --format '{{.LogPath}}' log-test
```

> 💡 Les messages des processus lancés avec `docker exec` n'apparaissent **pas** dans `docker logs` : seuls ceux du processus principal sont capturés.

---

### 4.2.2. `docker exec`

#### Principe

`docker exec` exécute une **commande supplémentaire** dans un conteneur **en cours d'exécution**. Le nouveau processus rejoint les namespaces du conteneur (voir `nsenter` au chapitre 1) : il voit le même système de fichiers, le même réseau, les mêmes processus.

```bash
docker exec web ls /usr/share/nginx/html     # Exécuter une commande
docker exec -it web bash                     # Ouvrir un shell interactif
docker exec -it web sh                       # Pour les images sans bash (Alpine, BusyBox…)
```

```
   Conteneur "web"
   ┌──────────────────────────────────────────────┐
   │  PID 1 : nginx (processus principal)         │  ← son arrêt arrête le conteneur
   │     ├── nginx worker                         │
   │     └── nginx worker                         │
   │                                              │
   │  PID 29 : bash   ← lancé par docker exec     │  ← son arrêt n'a pas d'effet
   │     └── PID 35 : ps                          │     sur le conteneur
   └──────────────────────────────────────────────┘
```

> 📌 **À retenir** : quitter un shell ouvert avec `docker exec` (`exit`) **n'arrête pas** le conteneur, contrairement à un shell lancé avec `docker run -it`, qui est le processus principal.

#### Options

| Option | Rôle | Exemple |
|---|---|---|
| `-it` | Session interactive | `docker exec -it web sh` |
| `-u` (`--user`) | Exécuter en tant qu'un autre utilisateur | `docker exec -u root web id` |
| `-w` (`--workdir`) | Répertoire de travail | `docker exec -w /etc/nginx web ls` |
| `-e` (`--env`) | Ajouter une variable d'environnement | `docker exec -e DEBUG=1 web env` |
| `-d` (`--detach`) | Exécuter en arrière-plan | `docker exec -d web touch /tmp/marqueur` |

#### Usages typiques

```bash
# Diagnostic
docker exec web ps aux                               # Processus du conteneur (si ps existe dans l'image)
docker exec web cat /etc/nginx/conf.d/default.conf   # Lire un fichier de configuration
docker exec web env                                  # Variables d'environnement
docker exec web nginx -t                             # Tester la configuration de nginx

# Administration d'une base de données
docker exec -it db psql -U postgres
docker exec db pg_dump -U postgres mabase > sauvegarde.sql

# Commande complexe : passer par un shell
docker exec web sh -c 'ls /var/log/nginx | wc -l'
```

> ⚠️ **Les images minimales ne contiennent pas tous les outils** : pas de `bash` dans Alpine, souvent pas de `ps`, `curl`, `ping`, `vi`… et parfois **aucun shell** (images *distroless*). Le message d'erreur est alors du type `exec: "bash": executable file not found in $PATH`. Solutions : utiliser `sh`, installer temporairement l'outil (perdu à la recréation du conteneur), ou utiliser les outils de l'hôte avec `nsenter` (chapitre 1). Voir chapitre 9.

> ⚠️ **Ne modifiez pas un conteneur « à la main » en production** avec `docker exec` (installation de paquets, modification de fichiers) : ces changements sont perdus à la recréation du conteneur et rendent l'environnement non reproductible. Toute modification durable passe par l'image (Dockerfile) ou par un volume.

---

### 4.2.3. `docker inspect`

#### Principe

`docker inspect` affiche **toute la configuration et l'état** d'un objet Docker au format **JSON**.

```bash
docker inspect web                   # Conteneur
docker inspect nginx                 # Image
docker inspect --type image nginx    # Lever l'ambiguïté si un conteneur et une image ont le même nom
docker volume inspect mesdonnees     # Volume
docker network inspect bridge        # Réseau
docker inspect -s web                # Ajoute la taille du conteneur
```

#### Principales sections pour un conteneur

| Clé | Contenu |
|---|---|
| `Id`, `Name`, `Created` | Identifiant complet, nom, date de création |
| `Path`, `Args` | Commande exécutée |
| `State` | État : `Status`, `Running`, `Pid`, `ExitCode`, `OOMKilled`, `StartedAt`, `FinishedAt`, `Health`… |
| `Image` | ID de l'image utilisée |
| `LogPath` | Fichier de logs sur l'hôte |
| `RestartCount` | Nombre de redémarrages automatiques |
| `HostConfig` | Configuration côté hôte : ports publiés, montages, politique de redémarrage, limites de ressources, driver de logs… |
| `Mounts` | Volumes et bind mounts montés |
| `Config` | Configuration du conteneur : image, variables d'environnement, commande, utilisateur, répertoire de travail, labels… |
| `NetworkSettings` | Réseaux, adresses IP, ports |

#### Extraire une information avec `--format`

L'option `--format` (ou `-f`) utilise les **modèles Go** (*Go templates*) :

```bash
# Une valeur simple
docker inspect --format '{{.State.Status}}' web                 # running
docker inspect --format '{{.State.ExitCode}}' web
docker inspect --format '{{.State.Pid}}' web
docker inspect --format '{{.HostConfig.RestartPolicy.Name}}' web

# Une structure complète, au format JSON
docker inspect --format '{{json .Config.Env}}' web
docker inspect --format '{{json .HostConfig.PortBindings}}' web

# Parcourir une liste ou une table avec range
docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' web
docker inspect --format '{{range .Mounts}}{{.Type}}: {{.Source}} → {{.Destination}}{{"\n"}}{{end}}' web

# Accéder à une clé contenant des caractères spéciaux avec index
docker inspect --format '{{(index (index .NetworkSettings.Ports "80/tcp") 0).HostPort}}' web

# Plusieurs conteneurs à la fois
docker inspect --format '{{.Name}} {{.State.Status}}' $(docker ps -aq)
```

#### Avec `jq`

`jq` est souvent plus lisible pour explorer ou filtrer du JSON :

```bash
docker inspect web | jq '.[0].State'
docker inspect web | jq '.[0].Config.Env'
docker inspect web | jq -r '.[0].NetworkSettings.Networks | to_entries[] | "\(.key): \(.value.IPAddress)"'
```

> 💡 `docker inspect` renvoie toujours un **tableau** JSON (on peut inspecter plusieurs objets à la fois), d'où le `.[0]` avec `jq`.

> ⚠️ `docker inspect` affiche **les variables d'environnement en clair**, y compris les mots de passe passés avec `-e`. Toute personne ayant accès à Docker peut les lire (voir les secrets dans la formation avancée).

---

### 4.2.4. `docker cp`

#### Principe

`docker cp` copie des fichiers ou des répertoires **entre l'hôte et un conteneur**, dans les deux sens. Le conteneur peut être **en cours d'exécution ou arrêté**.

```bash
# Du conteneur vers l'hôte
docker cp web:/etc/nginx/nginx.conf ./nginx.conf
docker cp web:/var/log/nginx ./logs-nginx          # Un répertoire complet

# De l'hôte vers le conteneur
docker cp ./index.html web:/usr/share/nginx/html/index.html
docker cp ./site/. web:/usr/share/nginx/html/      # Le CONTENU du répertoire site
```

| Source | Effet |
|---|---|
| `rep` | Copie le répertoire `rep` **lui-même** dans la destination |
| `rep/.` | Copie le **contenu** de `rep` dans la destination |

> 💡 Les fichiers copiés vers un conteneur appartiennent par défaut à **root** (UID 0). L'option `-a` (`--archive`) conserve les UID/GID d'origine. Un fichier lisible uniquement par root peut ne pas être lisible par l'application, si celle-ci tourne sous un autre utilisateur.

#### Usages et limites

| Usage | Pertinent ? |
|---|---|
| Récupérer un fichier de configuration par défaut d'une image, pour le modifier | ✅ |
| Récupérer des logs, un fichier de vidage (*dump*), un fichier généré pour analyse | ✅ |
| Injecter un fichier dans un conteneur pour un test ou un dépannage | ✅ ponctuellement |
| Déployer le code ou la configuration d'une application en production | ❌ perdu à la recréation : utiliser l'image ou un volume |
| Sauvegarder des données | ❌ utiliser les volumes et les outils de sauvegarde de l'application |

```bash
# Récupérer la configuration par défaut d'une image sans lancer le service
docker create --name tmp nginx
docker cp tmp:/etc/nginx/conf.d/default.conf ./default.conf
docker rm tmp
```

#### Voir les fichiers modifiés : `docker diff`

```bash
docker diff web
# C /etc
# C /etc/nginx/conf.d
# C /etc/nginx/conf.d/default.conf
# A /run/nginx.pid
```

| Lettre | Signification |
|---|---|
| `A` | Ajouté (*Added*) |
| `C` | Modifié (*Changed*) |
| `D` | Supprimé (*Deleted*) |

`docker diff` liste le contenu de la **couche en écriture** du conteneur par rapport à son image.

---

## 4.3. Ports, variables et volumes

### 4.3.1. Publication de ports (`-p`)

#### Principe

Un conteneur connecté au réseau `bridge` a une IP **privée**, accessible uniquement depuis l'hôte. Pour rendre un service accessible **depuis l'extérieur**, on **publie** un port : Docker redirige un port de l'hôte vers un port du conteneur.

```
   Client externe ──▶ 192.168.1.10:8080 (hôte) ──── NAT ────▶ 172.17.0.2:80 (conteneur nginx)
```

#### Syntaxe

```
-p [IP_HÔTE:]PORT_HÔTE:PORT_CONTENEUR[/PROTOCOLE]
```

| Exemple | Effet |
|---|---|
| `-p 8080:80` | Port 8080 de l'hôte, sur **toutes les interfaces**, vers le port 80 du conteneur |
| `-p 127.0.0.1:8080:80` | Uniquement depuis l'hôte lui-même (boucle locale) |
| `-p 192.168.1.10:8080:80` | Uniquement sur cette adresse de l'hôte |
| `-p 80` | Port 80 du conteneur vers un port **aléatoire** de l'hôte |
| `-p 53:53/udp` | Protocole UDP (TCP par défaut) |
| `-p 53:53/tcp -p 53:53/udp` | TCP et UDP |
| `-p 8000-8010:8000-8010` | Une plage de ports |
| `-p 8080:80 -p 8443:443` | Plusieurs ports |
| `-P` | Publie **tous les ports déclarés** par l'image (`EXPOSE`) vers des ports aléatoires de l'hôte |

```bash
docker run -d --name web -p 8080:80 nginx
curl http://localhost:8080

docker port web
# 80/tcp -> 0.0.0.0:8080
# 80/tcp -> [::]:8080

docker run -d --name web2 -P nginx
docker port web2
# 80/tcp -> 0.0.0.0:32768
```

#### Points importants

- **Le port de l'hôte doit être libre.** Deux conteneurs ne peuvent pas publier le même port de l'hôte : `Bind for 0.0.0.0:8080 failed: port is already allocated` (voir chapitre 9). En revanche, plusieurs conteneurs peuvent utiliser le **même port interne** (80) : chacun a son propre namespace réseau.
- **Ports privilégiés** : publier un port inférieur à 1024 de l'hôte (80, 443) ne pose pas de problème, car le daemon tourne en root (sauf en mode rootless).
- **`EXPOSE` ne publie rien.** L'instruction `EXPOSE` d'un Dockerfile **documente** les ports utilisés par l'image ; seule l'option `-p` (ou `-P`) les publie réellement.
- **On ne peut pas ajouter un port à un conteneur existant** : il faut le recréer.
- **Communication entre conteneurs** : des conteneurs d'un même réseau communiquent directement sur leurs ports internes, **sans publication** (chapitre 7). On ne publie que ce qui doit être accessible depuis l'extérieur.

> ⚠️ **Sécurité** : par défaut, un port publié écoute sur **toutes les interfaces** (`0.0.0.0`) et **contourne les règles UFW/firewalld** (voir chapitre 3). Une base de données publiée avec `-p 5432:5432` est donc exposée au réseau, voire à Internet. Publiez les services internes sur `127.0.0.1`, ou ne les publiez pas du tout.

---

### 4.3.2. Variables d'environnement (`-e`, `--env-file`)

#### Principe

Les **variables d'environnement** sont le moyen standard de **configurer** une application conteneurisée **sans modifier son image** : la même image est utilisée en développement et en production, avec des variables différentes.

```bash
# Définir une variable
docker run --rm -e MESSAGE="Bonjour" alpine sh -c 'echo $MESSAGE'
# Bonjour

# Plusieurs variables
docker run --rm -e APP_ENV=production -e APP_DEBUG=false alpine env

# Transmettre la valeur d'une variable de l'hôte (même nom, sans "=")
export TZ=Europe/Brussels
docker run --rm -e TZ alpine sh -c 'echo $TZ'
# Europe/Brussels
```

> 💡 Dans `sh -c 'echo $MESSAGE'`, les **apostrophes** empêchent le shell de l'**hôte** de remplacer `$MESSAGE` : c'est le shell **du conteneur** qui l'interprète. Avec des guillemets doubles, la variable de l'hôte (probablement vide) serait utilisée.

#### Fichier de variables : `--env-file`

Quand les variables sont nombreuses, on les regroupe dans un fichier :

```bash
cat > app.env <<'EOF'
# Configuration de l'application
APP_ENV=production
APP_PORT=8000
DB_HOST=db
DB_NAME=appdb
EOF

docker run --rm --env-file app.env alpine env
```

Règles du format :

- une variable par ligne : `NOM=valeur` ;
- les lignes commençant par `#` et les lignes vides sont ignorées ;
- **pas de guillemets** : ils feraient partie de la valeur (`A="x"` donne la valeur `"x"`, guillemets compris) ;
- **pas d'interprétation** : `$HOME` ou `$(cmd)` restent tels quels ;
- une ligne `NOM` sans `=` transmet la valeur de la variable de l'hôte.

> ⚠️ Un fichier `.env` contenant des mots de passe ne doit **jamais** être ajouté à Git. Ajoutez-le au `.gitignore` et protégez ses droits (`chmod 600`).

#### Variables définies par l'image

Les images définissent souvent des variables par défaut (instruction `ENV`), et les images officielles documentent celles qu'elles acceptent :

```bash
docker image inspect --format '{{json .Config.Env}}' postgres:17 | jq
```

| Image | Variables importantes |
|---|---|
| `postgres` | `POSTGRES_PASSWORD` (obligatoire), `POSTGRES_USER`, `POSTGRES_DB` |
| `mysql` / `mariadb` | `MYSQL_ROOT_PASSWORD` / `MARIADB_ROOT_PASSWORD`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD` |
| `wordpress` | `WORDPRESS_DB_HOST`, `WORDPRESS_DB_USER`, `WORDPRESS_DB_PASSWORD`, `WORDPRESS_DB_NAME` |
| Images basées sur Debian/Alpine avec `tzdata` | `TZ` (fuseau horaire) |

Une variable passée avec `-e` **remplace** celle définie par l'image.

#### Points importants

- Les variables sont fixées à la **création** du conteneur. Pour en changer une, il faut **recréer** le conteneur.
- Elles sont **visibles** avec `docker inspect` et `docker exec <conteneur> env` : ce n'est pas un moyen sûr de transmettre des secrets (voir la formation avancée).
- Certaines images n'utilisent ces variables qu'au **premier démarrage**. Par exemple, `POSTGRES_PASSWORD` n'est pris en compte que si le répertoire de données est **vide** : changer la variable sur un volume existant ne change pas le mot de passe (voir chapitre 9).

---

### 4.3.3. Volumes et bind mounts (`-v`, `--mount`)

Les types de montages ont été présentés au chapitre 2 : **volumes nommés**, **volumes anonymes**, **bind mounts** et **tmpfs**. Voici comment les utiliser.

#### La syntaxe `-v` (`--volume`)

```
-v SOURCE:DESTINATION[:OPTIONS]
```

La **nature** de la source détermine le type de montage :

| Exemple | Type | Explication |
|---|---|---|
| `-v donnees:/var/lib/mysql` | Volume nommé | La source est un **nom** |
| `-v /srv/site:/usr/share/nginx/html` | Bind mount | La source est un **chemin absolu** de l'hôte |
| `-v "$PWD"/site:/usr/share/nginx/html` | Bind mount | Chemin construit à partir du répertoire courant |
| `-v /var/lib/mysql` | Volume anonyme | Pas de source : Docker crée un volume au nom aléatoire |
| `-v /srv/conf/nginx.conf:/etc/nginx/nginx.conf:ro` | Bind mount d'un fichier, en lecture seule | Option `ro` (*read-only*) |

Options de montage : `ro` (lecture seule), `rw` (lecture-écriture, par défaut), `z` / `Z` (étiquetage SELinux sur RHEL/Fedora).

> ⚠️ Avec `-v`, si le chemin source d'un bind mount **n'existe pas** sur l'hôte, Docker **crée un répertoire vide** à cet emplacement (appartenant à root). Une faute de frappe dans le chemin passe donc inaperçue, et l'application voit un répertoire vide. Si l'on voulait monter un **fichier**, c'est un **répertoire** qui est créé.

> 💡 Utilisez des chemins **absolus** (ou `"$PWD"/…`) pour les bind mounts. Un nom sans `/` (comme `site`) est interprété comme un **nom de volume**.

#### La syntaxe `--mount`

Plus verbeuse, mais plus **explicite** : chaque paramètre est nommé. C'est la syntaxe recommandée dans les scripts.

```
--mount type=TYPE,source=SOURCE,target=DESTINATION[,readonly][,...]
```

```bash
# Volume nommé
docker run -d --mount type=volume,source=donnees,target=/data alpine sleep 1000

# Bind mount en lecture seule
docker run -d --mount type=bind,source=/srv/site,target=/usr/share/nginx/html,readonly nginx

# tmpfs de 64 Mo
docker run -d --mount type=tmpfs,target=/tmp,tmpfs-size=64m alpine sleep 1000
```

Abréviations acceptées : `src` pour `source`, `dst` ou `destination` pour `target`, `ro` pour `readonly`.

| | `-v` | `--mount` |
|---|---|---|
| Lisibilité | Concise | Explicite |
| Source de bind mount inexistante | **Crée** un répertoire vide | **Erreur** : `bind source path does not exist` |
| tmpfs | Option séparée `--tmpfs /tmp` | `type=tmpfs` |
| Options avancées (driver de volume…) | Limitées | Complètes |

#### Gérer les volumes

```bash
docker volume create donnees            # Créer (sinon, docker run le crée automatiquement)
docker volume ls                        # Lister
docker volume ls --filter dangling=true # Volumes utilisés par aucun conteneur
docker volume inspect donnees           # Détails, dont le point de montage sur l'hôte
docker volume rm donnees                # Supprimer (impossible s'il est utilisé par un conteneur)
docker volume prune                     # Supprimer les volumes anonymes inutilisés
docker volume prune -a                  # Supprimer TOUS les volumes inutilisés, nommés compris
```

> ⚠️ `docker volume rm` et `docker volume prune -a` **effacent définitivement les données**. Il n'y a ni corbeille, ni confirmation pour `rm`.

#### Comportements à connaître

| Situation | Volume nommé | Bind mount |
|---|---|---|
| Le répertoire de destination contient déjà des fichiers dans l'image | Si le volume est **vide**, Docker y **copie** le contenu de l'image | Le contenu de l'image est **masqué** par celui du répertoire de l'hôte |
| Le conteneur est supprimé (`docker rm`) | Le volume et ses données **sont conservés** | Les fichiers de l'hôte sont **conservés** |
| Droits d'accès | Gérés par Docker, initialisés depuis l'image | Ceux du système de fichiers de l'hôte : risque de conflits d'UID (chapitre 9) |

#### Partager et sauvegarder un volume

```bash
# Deux conteneurs partagent le même volume
docker run -d --name ecrivain -v partage:/data alpine sh -c 'while true; do date >> /data/log; sleep 1; done'
docker run --rm -v partage:/data:ro alpine tail -n 3 /data/log

# Sauvegarder un volume dans une archive sur l'hôte
docker run --rm -v partage:/source:ro -v "$PWD":/backup alpine \
  tar czf /backup/partage.tar.gz -C /source .

# Restaurer l'archive dans un nouveau volume
docker run --rm -v partage-restaure:/cible -v "$PWD":/backup alpine \
  tar xzf /backup/partage.tar.gz -C /cible
```

> 💡 Pour une **base de données**, une copie des fichiers d'un volume pendant que la base tourne peut être incohérente. On utilise plutôt l'outil de sauvegarde de la base (`pg_dump`, `mysqldump`…) ou l'on arrête le conteneur avant la copie. Les stratégies de sauvegarde sont traitées dans la formation avancée.

---

## 4.4. Cycle de vie d'un conteneur

### 4.4.1. États d'un conteneur

Le cycle de vie a été présenté au chapitre 2. Voici les commandes qui font passer d'un état à l'autre :

```
                            docker create
                                 │
                                 ▼
                           ┌───────────┐
                           │  created  │
                           └─────┬─────┘
                                 │ docker start
         docker pause            ▼                 docker stop / kill
   ┌───────────┐ ◀─────── ┌───────────┐ ───────────────────────────┐
   │  paused   │          │  running  │   ou fin du processus      │
   └───────────┘ ───────▶ └───────────┘ ◀─── docker start ───┐     │
         docker unpause      │     ▲         docker restart  │     ▼
                             │     │                       ┌─┴─────────┐
           fin du processus  │     │ redémarrage           │  exited   │
           + politique de    ▼     │ automatique           └─────┬─────┘
           redémarrage    ┌────────┴───┐                         │ docker rm
                          │ restarting │                         ▼
                          └────────────┘                     (supprimé)

   docker run = docker create + docker start
   docker rm -f = docker kill + docker rm (depuis n'importe quel état)
```

#### Lire l'état dans `docker ps`

| Colonne `STATUS` | État |
|---|---|
| `Created` | Créé, jamais démarré |
| `Up 5 minutes` | En cours d'exécution depuis 5 minutes |
| `Up 5 minutes (healthy)` / `(unhealthy)` / `(health: starting)` | En cours d'exécution, avec le résultat de son contrôle de santé (formation avancée) |
| `Up 5 minutes (Paused)` | En pause |
| `Restarting (1) 3 seconds ago` | En cours de redémarrage ; le dernier arrêt avait le code 1 |
| `Exited (0) 2 hours ago` | Arrêté, code de sortie 0 |
| `Dead` | Suppression échouée |

#### Lire l'état dans `docker inspect`

```bash
docker inspect --format '{{json .State}}' web | jq
```

```json
{
  "Status": "running",
  "Running": true,
  "Paused": false,
  "Restarting": false,
  "OOMKilled": false,
  "Dead": false,
  "Pid": 4321,
  "ExitCode": 0,
  "Error": "",
  "StartedAt": "2026-10-19T09:12:04.532Z",
  "FinishedAt": "0001-01-01T00:00:00Z"
}
```

| Champ | Utilité |
|---|---|
| `Status` | État courant |
| `Pid` | PID du processus principal sur l'hôte (0 s'il est arrêté) |
| `ExitCode` | Code de sortie du dernier arrêt |
| `OOMKilled` | `true` si le conteneur a été tué par manque de mémoire |
| `Error` | Message d'erreur si le conteneur n'a pas pu démarrer |
| `StartedAt`, `FinishedAt` | Dates du dernier démarrage et du dernier arrêt |

#### Suivre les événements : `docker events`

`docker events` affiche **en temps réel** les événements du daemon : création, démarrage, arrêt, mort, suppression des conteneurs, téléchargement d'images, etc.

```bash
docker events                                        # Tous les événements (Ctrl+C pour quitter)
docker events --filter container=web                 # Un seul conteneur
docker events --filter event=die --filter event=start
docker events --since 30m --until 0s                 # Les événements des 30 dernières minutes
```

```
2026-10-19T09:30:01.000000000+02:00 container kill 7f3c… (image=nginx, name=web, signal=3)
2026-10-19T09:30:01.200000000+02:00 container die 7f3c… (exitCode=0, image=nginx, name=web)
2026-10-19T09:30:01.300000000+02:00 container stop 7f3c… (image=nginx, name=web)
2026-10-19T09:30:02.000000000+02:00 container start 7f3c… (image=nginx, name=web)
```

C'est un outil précieux pour comprendre ce qui arrive à un conteneur qui redémarre en boucle (chapitre 9).

---

### 4.4.2. Politiques de redémarrage (`--restart`)

#### Les quatre politiques

Une **politique de redémarrage** indique à Docker s'il doit **relancer automatiquement** un conteneur lorsqu'il s'arrête, ou lorsque le daemon (ou la machine) redémarre.

| Politique | Comportement |
|---|---|
| `no` | **Par défaut.** Jamais de redémarrage automatique. |
| `on-failure[:N]` | Redémarre si le conteneur s'arrête avec un **code de sortie différent de 0**. `N` limite le nombre de tentatives. |
| `always` | Redémarre **toujours**, quel que soit le code de sortie. S'il a été arrêté manuellement, il redémarre au prochain démarrage du daemon. |
| `unless-stopped` | Comme `always`, **sauf** s'il a été arrêté manuellement : il reste alors arrêté, même après un redémarrage du daemon ou de la machine. |

```bash
docker run -d --name web --restart unless-stopped nginx
docker run -d --name job --restart on-failure:5 mon-traitement

# Modifier la politique d'un conteneur existant
docker update --restart always web

# Vérifier
docker inspect --format '{{.HostConfig.RestartPolicy.Name}} (max {{.HostConfig.RestartPolicy.MaximumRetryCount}})' job
docker inspect --format 'Redémarrages : {{.RestartCount}}' job
```

#### Comparaison détaillée

| Situation | `no` | `on-failure` | `always` | `unless-stopped` |
|---|---|---|---|---|
| Le processus se termine avec le code **0** | Reste arrêté | Reste arrêté | **Redémarre** | **Redémarre** |
| Le processus se termine avec un code **≠ 0** (plantage) | Reste arrêté | **Redémarre** | **Redémarre** | **Redémarre** |
| Arrêt manuel (`docker stop`) | Reste arrêté | Reste arrêté | Reste arrêté | Reste arrêté |
| Redémarrage du daemon / de la machine, conteneur **en cours d'exécution** avant | Reste arrêté | Selon le cas ¹ | **Redémarre** | **Redémarre** |
| Redémarrage du daemon / de la machine, conteneur **arrêté manuellement** avant | Reste arrêté | Reste arrêté | **Redémarre** | Reste arrêté |

¹ `on-failure` ne redémarre que les conteneurs dont l'arrêt est considéré comme un échec : ne comptez pas sur cette politique pour relancer un service permanent après un reboot.

> 📌 **À retenir** : un `docker stop` manuel n'est **jamais** contrecarré immédiatement par la politique de redémarrage. La différence entre `always` et `unless-stopped` n'apparaît qu'au **redémarrage du daemon ou de la machine**.

> 💡 Avec l'option `live-restore` du daemon (chapitre 3), les conteneurs en cours d'exécution ne sont pas arrêtés lors d'un redémarrage du **daemon** : les politiques de redémarrage n'entrent alors pas en jeu. Elles restent déterminantes au redémarrage de la **machine**.

#### Délai entre les tentatives

Pour éviter de saturer la machine, Docker **espace les redémarrages** d'un conteneur qui plante en boucle : le délai commence à 100 ms et **double** à chaque tentative (100 ms, 200 ms, 400 ms…), jusqu'à un plafond. Le délai est réinitialisé une fois que le conteneur est resté en fonctionnement pendant au moins 10 secondes.

Pendant ce temps, le conteneur est à l'état `Restarting` : c'est le symptôme du « conteneur qui redémarre en boucle » (chapitre 9). Les logs (`docker logs`) et le code de sortie permettent d'en trouver la cause.

#### Quelle politique choisir ?

| Type de conteneur | Politique recommandée |
|---|---|
| Service permanent (serveur web, base de données, API) | `unless-stopped` (ou `always`) |
| Traitement ponctuel qui peut échouer de façon passagère | `on-failure:3` (par exemple) |
| Commande ponctuelle, test, outil | `no` (et souvent `--rm`) |
| Conteneur géré par un orchestrateur (Swarm, Kubernetes) ou par systemd | `no` : c'est l'orchestrateur qui gère les redémarrages |

> ⚠️ Une politique de redémarrage **ne corrige pas** un problème : un conteneur mal configuré redémarrera indéfiniment. Elle protège contre les **pannes passagères** et assure le **redémarrage après un reboot**.

> 💡 Rappel (chapitre 3) : au démarrage de la machine, les conteneurs ne redémarrent que si le service Docker est **activé** (`systemctl enable docker`).

---

## 4.5. Application pratique

### 4.5.1. Déployer un serveur web

**Objectif** : servir un site statique avec nginx, dont le contenu est modifiable sur l'hôte sans recréer le conteneur, accessible sur le port 8080, et qui redémarre automatiquement.

#### 1. Préparer le contenu du site

```bash
mkdir -p ~/demo-web/site
cat > ~/demo-web/site/index.html <<'EOF'
<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8"><title>Mon site</title></head>
<body><h1>Bienvenue sur mon site conteneurisé</h1></body>
</html>
EOF
```

#### 2. Lancer le conteneur

```bash
docker run -d \
  --name site \
  --restart unless-stopped \
  -p 8080:80 \
  -v ~/demo-web/site:/usr/share/nginx/html:ro \
  nginx:1.27
```

| Option | Rôle |
|---|---|
| `-d` | Service en arrière-plan |
| `--name site` | Nom explicite |
| `--restart unless-stopped` | Redémarrage automatique, y compris après un reboot |
| `-p 8080:80` | Port 8080 de l'hôte vers le port 80 de nginx |
| `-v ~/demo-web/site:/usr/share/nginx/html:ro` | Bind mount du site, **en lecture seule** : nginx n'a pas besoin d'y écrire |
| `nginx:1.27` | Version explicite de l'image (pas `latest`) |

#### 3. Vérifier

```bash
docker ps --filter name=site
curl http://localhost:8080
docker logs site                 # La requête de curl apparaît dans le journal d'accès
```

#### 4. Modifier le site à chaud

```bash
echo '<p>Page modifiée sur l hôte</p>' >> ~/demo-web/site/index.html
curl http://localhost:8080       # La modification est visible immédiatement
```

Le bind mount relie directement le répertoire de l'hôte au conteneur : aucune copie, aucun redémarrage.

#### 5. Personnaliser la configuration de nginx

```bash
# Récupérer la configuration par défaut
docker cp site:/etc/nginx/conf.d/default.conf ~/demo-web/default.conf

# Ajouter un en-tête HTTP personnalisé dans le bloc "location /"
sed -i 's|index  index.html index.htm;|index  index.html index.htm;\n        add_header X-Formation "Docker";|' ~/demo-web/default.conf

# Recréer le conteneur avec la configuration montée
docker rm -f site
docker run -d \
  --name site \
  --restart unless-stopped \
  -p 8080:80 \
  -v ~/demo-web/site:/usr/share/nginx/html:ro \
  -v ~/demo-web/default.conf:/etc/nginx/conf.d/default.conf:ro \
  nginx:1.27

# Vérifier la syntaxe de la configuration, puis l'en-tête
docker exec site nginx -t
curl -I http://localhost:8080 | grep X-Formation
# X-Formation: Docker
```

Pour une modification ultérieure de `default.conf`, inutile de recréer le conteneur : on vérifie la configuration, puis on demande à nginx de la recharger.

```bash
docker exec site nginx -t && docker kill -s HUP site
```

> ⚠️ Certains éditeurs (`vim`, `sed -i`) remplacent un fichier par un **nouveau fichier** au lieu de le modifier. Le bind mount d'un **fichier** unique pointe alors toujours vers l'ancien fichier, et le conteneur ne voit pas la modification. Monter le **répertoire** parent évite ce piège.

---

### 4.5.2. Déployer une base de données avec persistance

**Objectif** : exécuter PostgreSQL, avec des données qui survivent à la suppression et à la mise à jour du conteneur.

#### 1. Préparer la configuration

```bash
mkdir -p ~/demo-db && cd ~/demo-db

cat > db.env <<'EOF'
POSTGRES_USER=app
POSTGRES_PASSWORD=ChangeMoi_2026
POSTGRES_DB=appdb
EOF
chmod 600 db.env
```

#### 2. Lancer PostgreSQL avec un volume nommé

```bash
docker volume create pgdata

docker run -d \
  --name db \
  --restart unless-stopped \
  --env-file db.env \
  -v pgdata:/var/lib/postgresql/data \
  -p 127.0.0.1:5432:5432 \
  postgres:17
```

| Option | Rôle |
|---|---|
| `--env-file db.env` | Utilisateur, mot de passe et base créés au **premier démarrage** |
| `-v pgdata:/var/lib/postgresql/data` | Les données de PostgreSQL sont stockées dans le **volume** `pgdata`, et non dans la couche en écriture |
| `-p 127.0.0.1:5432:5432` | Port accessible **uniquement depuis l'hôte** (outils d'administration locaux) ; pas d'exposition au réseau |
| `postgres:17` | Version majeure explicite |

> ⚠️ **Le chemin des données dépend de l'image et de sa version.** Pour `postgres:17` et les versions antérieures, c'est `/var/lib/postgresql/data`. À partir de `postgres:18`, l'image stocke ses données dans un sous-répertoire par version et attend un volume monté sur `/var/lib/postgresql`. Vérifiez toujours la documentation de l'image (page Docker Hub) : un volume monté au mauvais endroit ne protège **aucune** donnée.

#### 3. Vérifier le démarrage

```bash
docker logs -f db
# ... database system is ready to accept connections
# (Ctrl+C pour quitter le suivi des logs)
```

#### 4. Créer des données

```bash
docker exec -it db psql -U app -d appdb
```

```sql
CREATE TABLE stagiaires (id SERIAL PRIMARY KEY, nom TEXT NOT NULL);
INSERT INTO stagiaires (nom) VALUES ('Alice'), ('Bob');
SELECT * FROM stagiaires;
\q
```

Ou sans session interactive :

```bash
docker exec db psql -U app -d appdb -c "SELECT * FROM stagiaires;"
```

#### 5. Supprimer le conteneur… et retrouver les données

```bash
docker rm -f db

docker volume ls --filter name=pgdata    # Le volume existe toujours

docker run -d \
  --name db \
  --restart unless-stopped \
  --env-file db.env \
  -v pgdata:/var/lib/postgresql/data \
  -p 127.0.0.1:5432:5432 \
  postgres:17

sleep 5
docker exec db psql -U app -d appdb -c "SELECT * FROM stagiaires;"
#  id |  nom
# ----+-------
#   1 | Alice
#   2 | Bob
```

**Les données ont survécu** à la suppression du conteneur : elles sont dans le volume. C'est ainsi que l'on **met à jour** une base de données conteneurisée vers une version **mineure** plus récente (`17.5` → `17.6`) : on supprime le conteneur et on le recrée avec la nouvelle image, en réutilisant le même volume.

> ⚠️ Une mise à jour **majeure** (PostgreSQL 17 → 18) nécessite une **migration** des données (`pg_dump`/restauration ou `pg_upgrade`) : la nouvelle version ne sait pas lire directement les fichiers de l'ancienne.

#### 6. Sauvegarder la base

```bash
# Sauvegarde logique, écrite sur l'hôte
docker exec db pg_dump -U app appdb > ~/demo-db/appdb.sql

# Restauration dans une base (ici, la même)
docker exec -i db psql -U app -d appdb < ~/demo-db/appdb.sql
```

L'option `-i` (sans `-t`) permet d'envoyer le fichier sur l'entrée standard du conteneur.

#### 7. Nettoyage

```bash
docker rm -f site db
docker volume rm pgdata            # ⚠️ Supprime définitivement les données
rm -rf ~/demo-web ~/demo-db
```

---

## Aide-mémoire

| Besoin | Commande |
|---|---|
| Lancer un service | `docker run -d --name NOM --restart unless-stopped -p HÔTE:CONT IMAGE:TAG` |
| Lancer un shell jetable | `docker run --rm -it IMAGE sh` |
| Lister les conteneurs | `docker ps` / `docker ps -a` |
| Arrêter / démarrer / redémarrer | `docker stop NOM` / `docker start NOM` / `docker restart NOM` |
| Supprimer | `docker rm NOM` / `docker rm -f NOM` |
| Logs | `docker logs -f --tail 100 NOM` |
| Shell dans un conteneur actif | `docker exec -it NOM sh` |
| Configuration et état | `docker inspect NOM` / `docker inspect --format '{{.State.Status}}' NOM` |
| Copier un fichier | `docker cp NOM:/chemin ./local` / `docker cp ./local NOM:/chemin` |
| Fichiers modifiés | `docker diff NOM` |
| Ports publiés | `docker port NOM` |
| Événements | `docker events --filter container=NOM` |
| Modifier la politique de redémarrage | `docker update --restart unless-stopped NOM` |
| Volumes | `docker volume create/ls/inspect/rm/prune` |
| Nettoyer les conteneurs arrêtés | `docker container prune` |

---

## Résumé

- `docker run [OPTIONS] IMAGE [COMMANDE]` = téléchargement + création + démarrage. Les options se placent **avant** l'image ; ce qui suit l'image remplace la commande par défaut.
- `-d` lance en arrière-plan, `-it` en interactif, `--name` nomme le conteneur, `--rm` le supprime à l'arrêt.
- `docker ps -a` liste tous les conteneurs ; `--filter` et `--format` affinent l'affichage.
- `docker stop` envoie `SIGTERM` puis `SIGKILL` après 10 secondes ; `docker kill` envoie `SIGKILL` (ou un autre signal avec `-s`). Le PID 1 ignore les signaux non gérés : `--init` résout le problème.
- Les **codes de sortie** orientent le diagnostic : 0, 1, 125, 126, 127, 137 (SIGKILL/OOM), 143 (SIGTERM).
- `docker logs` affiche `stdout`/`stderr` du processus principal ; `docker exec` exécute une commande supplémentaire dans un conteneur actif ; `docker inspect` donne la configuration et l'état en JSON ; `docker cp` copie des fichiers dans les deux sens.
- `-p [IP:]HÔTE:CONTENEUR` publie un port, sur toutes les interfaces par défaut. `-e` et `--env-file` configurent l'application. `-v` et `--mount` montent volumes, bind mounts et tmpfs.
- La configuration d'un conteneur (ports, variables, volumes) est **figée** : pour la changer, on le **recrée**. Les données à conserver doivent être dans un **volume**.
- Les politiques de redémarrage `no`, `on-failure`, `always` et `unless-stopped` gèrent la relance automatique ; `unless-stopped` convient à la plupart des services.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Bind mount** | Montage d'un fichier ou d'un répertoire de l'hôte dans un conteneur. |
| **Code de sortie** (*exit code*) | Nombre renvoyé par un processus qui se termine : 0 en cas de succès, une autre valeur en cas d'erreur ou de signal. |
| **Délai de grâce** | Temps laissé à un conteneur pour s'arrêter proprement après `SIGTERM`, avant `SIGKILL` (10 s par défaut). |
| **Détaché** (*detached*) | Mode d'exécution en arrière-plan (`-d`). |
| **Go template** | Langage de modèles utilisé par l'option `--format` des commandes Docker. |
| **`init`** (`--init`) | Mini-processus (`tini`) placé en PID 1 du conteneur pour transmettre les signaux et récupérer les processus zombies. |
| **Label** | Métadonnée clé=valeur attachée à un objet Docker, utilisable dans les filtres. |
| **Politique de redémarrage** | Règle indiquant à Docker quand relancer automatiquement un conteneur. |
| **Publication de port** | Redirection d'un port de l'hôte vers un port d'un conteneur (`-p`). |
| **Pseudo-terminal** (TTY) | Terminal virtuel alloué au conteneur (`-t`), nécessaire aux sessions interactives. |
| **Signal** | Notification envoyée à un processus par le noyau : `SIGTERM` (demande d'arrêt), `SIGKILL` (arrêt forcé), `SIGHUP` (souvent : recharger la configuration)… |
| **`stdout` / `stderr`** | Sortie standard et sortie d'erreur d'un processus, capturées par Docker comme logs. |
| **tmpfs** | Système de fichiers en mémoire vive, non persistant. |
| **Variable d'environnement** | Paire nom=valeur transmise à un processus, utilisée pour configurer les applications. |
| **Volume anonyme** | Volume sans nom explicite, créé par `-v /chemin` ou par l'instruction `VOLUME` d'une image. |

---

## Travaux pratiques

> Prérequis : Docker installé et utilisable sans `sudo` (chapitre 3), `curl` et `jq`.
>
> Solutions : [Exercices/04_DockerEnLigneDeCommande.md](Exercices/04_DockerEnLigneDeCommande.md)

### TP 1 — Les modes d'exécution

1. Lancez un conteneur `alpine` sans option. Que se passe-t-il ? Dans quel état est-il ?
2. Lancez un conteneur `alpine` qui affiche la date du jour, en vous assurant qu'il soit supprimé après exécution.
3. Ouvrez un shell interactif dans un conteneur `ubuntu` nommé `tp1-shell`. Créez un fichier `/root/test.txt`, puis détachez-vous **sans arrêter** le conteneur. Vérifiez qu'il tourne toujours.
4. Rattachez-vous au conteneur, vérifiez que le fichier existe, puis quittez avec `exit`. Dans quel état est le conteneur ? Redémarrez-le et rattachez-vous : le fichier existe-t-il toujours ?
5. Lancez un conteneur `nginx` en arrière-plan nommé `tp1-web`. Tentez d'en lancer un second avec le même nom. Quel est le message et le code de sortie de la commande ?
6. Affichez la liste de tous les conteneurs sous la forme `nom — image — état`, puis uniquement ceux qui sont arrêtés.
7. Supprimez tous les conteneurs créés pendant ce TP en une seule commande.

### TP 2 — Arrêt, signaux et codes de sortie

1. Lancez un conteneur `alpine` nommé `tp2-sleep` qui exécute `sleep 1000`. Mesurez le temps de `docker stop`. Quel est le code de sortie ? Expliquez.
2. Recommencez avec l'option `--init` (conteneur `tp2-init`). Mesurez le temps d'arrêt et relevez le code de sortie. Expliquez la différence.
3. Lancez un conteneur `nginx` nommé `tp2-nginx` et mesurez le temps de `docker stop`. Quel signal a été envoyé ? Quel est le code de sortie ?
4. Relancez `tp2-nginx` et arrêtez-le avec `docker kill`. Quel est le code de sortie ?
5. Provoquez les codes de sortie 3, 125, 126 et 127, et expliquez chacun.
6. Nettoyez.

### TP 3 — Logs et exec

1. Lancez un conteneur `alpine` nommé `tp3-log` qui affiche la date toutes les secondes, et une ligne `ERREUR simulée` sur la sortie d'erreur toutes les 5 secondes.
2. Affichez : les 5 dernières lignes ; les logs des 10 dernières secondes avec horodatage ; les logs en continu.
3. N'affichez que les lignes contenant `ERREUR`.
4. Ouvrez un shell dans `tp3-log` avec `docker exec`. Listez les processus. Quel est le PID 1 ? Quittez le shell : le conteneur s'est-il arrêté ?
5. Avec `docker exec`, écrivez un message dans un fichier du conteneur, puis un message sur la sortie standard. Apparaissent-ils dans `docker logs` ?
6. Lancez un conteneur `nginx` nommé `tp3-web` et exécutez-y `bash`, puis `ps`. Que se passe-t-il ? Comment lister ses processus malgré tout ?
7. Nettoyez.

### TP 4 — Inspecter et copier

1. Lancez un conteneur `nginx:1.27` nommé `tp4-web`, publié sur le port 8081, avec une variable `ENV_TP=formation` et la politique `unless-stopped`.
2. Avec `docker inspect --format`, affichez : son état, son PID, son adresse IP, sa politique de redémarrage, ses variables d'environnement, le port de l'hôte associé au port 80.
3. Faites de même pour l'adresse IP et les variables avec `jq`.
4. Copiez la page d'accueil de nginx sur l'hôte, modifiez son titre, puis recopiez-la dans le conteneur. Vérifiez avec `curl`.
5. Affichez les fichiers modifiés dans le conteneur depuis sa création.
6. Supprimez le conteneur et recréez-le. Votre page modifiée est-elle toujours là ? Pourquoi ?
7. Nettoyez.

### TP 5 — Ports et variables d'environnement

1. Lancez trois conteneurs `nginx` : `tp5-a` publié sur le port 8081, `tp5-b` publié sur un port aléatoire, `tp5-c` publié sur le port 8083 de la boucle locale uniquement. Affichez les ports de chacun et testez-les.
2. Tentez de lancer un quatrième conteneur publié sur le port 8081. Que se passe-t-il ? Le conteneur a-t-il été créé ?
3. Créez un fichier `tp5.env` contenant `APP_NAME`, `APP_ENV` et une ligne de commentaire. Lancez un conteneur `alpine` qui affiche ces variables, en ajoutant `APP_VERSION=1.0` avec `-e`.
4. Ajoutez dans le fichier une ligne `APP_QUOTE="test"`. Que contient la variable dans le conteneur ?
5. Lancez un conteneur `tp5-c` qui doit maintenant être accessible depuis le réseau : peut-on modifier sa publication de port ? Que faut-il faire ?
6. Nettoyez.

### TP 6 — Volumes, bind mounts et tmpfs

1. Créez un volume `tp6-data`. Lancez un conteneur `alpine` qui écrit la date dans `/data/dates.txt` sur ce volume, puis se termine (`--rm`). Faites-le trois fois, puis affichez le contenu du fichier depuis un quatrième conteneur.
2. Lancez un conteneur `nginx` avec un **volume nommé vide** `tp6-html` monté sur `/usr/share/nginx/html`. Que contient le volume ? Faites de même avec un **bind mount** d'un répertoire vide de l'hôte. Que constatez-vous ?
3. Montez un fichier de l'hôte en lecture seule dans un conteneur et tentez de le modifier depuis le conteneur.
4. Tentez un bind mount d'un chemin inexistant avec `-v`, puis avec `--mount`. Comparez.
5. Montez un `tmpfs` sur `/cache` et vérifiez son type et sa taille dans le conteneur. Que devient son contenu après un redémarrage du conteneur ?
6. Sauvegardez le volume `tp6-data` dans une archive sur l'hôte, supprimez le volume, puis restaurez-le dans un nouveau volume et vérifiez son contenu.
7. Nettoyez.

### TP 7 — Cycle de vie et politiques de redémarrage

1. Dans un second terminal, lancez `docker events` filtré sur les conteneurs dont le nom commence par `tp7`. Créez, démarrez, mettez en pause, reprenez, arrêtez et supprimez un conteneur `tp7-cycle`. Observez les événements.
2. Lancez un conteneur `tp7-fail` qui affiche un message puis se termine avec le code 1, avec la politique `on-failure:3`. Observez son état et son nombre de redémarrages.
3. Lancez un conteneur `tp7-ok` qui se termine avec le code 0, avec la politique `on-failure`. Redémarre-t-il ? Et avec la politique `always` ?
4. Lancez deux conteneurs `nginx`, `tp7-always` (`always`) et `tp7-unless` (`unless-stopped`). Arrêtez-les manuellement, puis redémarrez le daemon Docker. Quel est leur état ? Expliquez.
5. Changez la politique de `tp7-unless` en `no` sans recréer le conteneur.
6. Nettoyez.

### TP 8 — Application pratique : site web et base de données

1. Déployez un serveur web `nginx:1.27` nommé `tp8-web`, qui sert le contenu d'un répertoire `~/tp8/site` de l'hôte en lecture seule, sur le port 8080, avec redémarrage automatique. Vérifiez que la modification d'un fichier du site est visible sans redémarrage.
2. Déployez une base PostgreSQL (image `postgres:17.5`) nommée `tp8-db` : utilisateur `formation`, base `tp8`, mot de passe dans un fichier d'environnement protégé, données dans un volume `tp8-pgdata`, port accessible uniquement depuis l'hôte, redémarrage automatique.
3. Créez une table `produits` et insérez-y trois lignes.
4. Mettez PostgreSQL à jour vers la version corrective suivante : supprimez le conteneur et recréez-le avec l'image `postgres:17.6`. Les données sont-elles toujours présentes ?
5. Réalisez une sauvegarde SQL de la base sur l'hôte. Supprimez la table, puis restaurez la sauvegarde.
6. Redémarrez la machine (ou le daemon) : les deux services sont-ils revenus automatiquement ?
7. Nettoyez tout, y compris les volumes.

---

➡️ **Chapitre suivant** : [5. L'interface d'administration](05_InterfaceDAdministration.md)
