# Chapitre 9 — Résolution des incidents courants

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - adopter une démarche méthodique face à un conteneur qui ne fonctionne pas ;
> - utiliser les outils de diagnostic : logs, `docker exec`, `docker inspect`, `docker events`, processus, consommation des ressources ;
> - diagnostiquer et corriger les incidents les plus fréquents : conteneur qui s'arrête, qui redémarre en boucle, port occupé, permissions, volumes, réseau, image introuvable, variables d'environnement ;
> - appliquer les corrections en ligne de commande **et** dans un fichier Compose ;
> - mesurer et libérer l'espace disque occupé par Docker, sans perdre de données.

---

## Sommaire

- [Méthode de diagnostic](#méthode-de-diagnostic)
- [9.1. Outils de diagnostic](#91-outils-de-diagnostic)
  - [9.1.1. Lire les logs](#911-lire-les-logs)
  - [9.1.2. Entrer dans le conteneur avec `docker exec`](#912-entrer-dans-le-conteneur-avec-docker-exec)
  - [9.1.3. Vérifier les processus](#913-vérifier-les-processus)
  - [9.1.4. Vérifier l'utilisation CPU / RAM / disque](#914-vérifier-lutilisation-cpu--ram--disque)
- [9.2. Incidents fréquents](#92-incidents-fréquents)
  - [9.2.1. Conteneur qui s'arrête immédiatement](#921-conteneur-qui-sarrête-immédiatement)
  - [9.2.2. Conteneur qui redémarre en boucle](#922-conteneur-qui-redémarre-en-boucle)
  - [9.2.3. Port déjà utilisé](#923-port-déjà-utilisé)
  - [9.2.4. Problème de permissions](#924-problème-de-permissions)
  - [9.2.5. Problème de volume](#925-problème-de-volume)
  - [9.2.6. Problème réseau](#926-problème-réseau)
  - [9.2.7. Image introuvable](#927-image-introuvable)
  - [9.2.8. Mauvaise variable d'environnement](#928-mauvaise-variable-denvironnement)
- [9.3. Nettoyage des ressources inutilisées](#93-nettoyage-des-ressources-inutilisées)
  - [9.3.1. `docker system df`](#931-docker-system-df)
  - [9.3.2. `docker system prune` et prune par type de ressource](#932-docker-system-prune-et-prune-par-type-de-ressource)
- [Aide-mémoire du diagnostic](#aide-mémoire-du-diagnostic)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Méthode de diagnostic

Face à un conteneur qui ne fonctionne pas, la tentation est grande de modifier des options au hasard, ou de tout supprimer et recommencer. Une démarche **méthodique** est plus rapide et évite de détruire les indices (et les données).

```
   ┌──────────────────────────────────────────────────────────────────────┐
   │ 1. ÉTAT        docker ps -a  /  docker compose ps -a                 │
   │                → Up ? Exited (code) ? Restarting ? Created ?         │
   │                  (unhealthy) ?                                       │
   ├──────────────────────────────────────────────────────────────────────┤
   │ 2. LOGS        docker logs --tail 50 <c>  /  docker compose logs     │
   │                → message d'erreur de l'application                   │
   ├──────────────────────────────────────────────────────────────────────┤
   │ 3. DÉTAILS     docker inspect <c>                                    │
   │                → State (ExitCode, OOMKilled, Error, Health),         │
   │                  configuration réelle (Env, Mounts, Networks, Ports) │
   ├──────────────────────────────────────────────────────────────────────┤
   │ 4. HISTORIQUE  docker events --since 30m --filter container=<c>      │
   │                → enchaînement start / die / oom / kill / restart     │
   ├──────────────────────────────────────────────────────────────────────┤
   │ 5. INTÉRIEUR   docker exec -it <c> sh                                │
   │                → fichiers, processus, réseau vus du conteneur        │
   ├──────────────────────────────────────────────────────────────────────┤
   │ 6. RESSOURCES  docker stats, docker system df, df -h                 │
   │                → mémoire, CPU, disque                                │
   └──────────────────────────────────────────────────────────────────────┘
```

Règles d'or :

| Règle | Pourquoi |
|---|---|
| **Lire le message d'erreur en entier** | Les messages de Docker sont longs, mais la cause est presque toujours écrite en clair, souvent en fin de ligne (`address already in use`, `Permission denied`, `not a directory`…). |
| **Ne pas supprimer le conteneur en panne** | Un conteneur arrêté conserve ses logs, son code de sortie, sa configuration et sa couche en écriture : ce sont les indices. `docker rm` les détruit. |
| **Distinguer Docker et l'application** | Code de sortie **125** : erreur de **Docker** (configuration, port, montage). Autres codes : c'est l'**application** qui s'est arrêtée (voir ses logs). |
| **Changer une seule chose à la fois** | Pour savoir ce qui a réellement corrigé le problème. |
| **Vérifier la configuration réelle** | `docker inspect` et `docker compose config` montrent ce qui est **réellement** appliqué, pas ce que l'on croit avoir écrit. |

#### Rappel : les codes de sortie (chapitre 4)

| Code | Signification | Piste |
|---|---|---|
| **0** | Fin normale | Le processus principal n'avait rien d'autre à faire (9.2.1) |
| **1** (ou autre petit nombre) | Erreur de l'application | Logs de l'application |
| **125** | Erreur de Docker | Message de `docker run` (port, montage, option…) |
| **126** | Commande non exécutable | Droits, mauvais fichier, mauvaise architecture |
| **127** | Commande introuvable | Faute de frappe, outil absent de l'image |
| **137** | `SIGKILL` | Manque de mémoire (`OOMKilled`), `docker kill`, délai de `docker stop` dépassé |
| **139** | `SIGSEGV` (erreur de segmentation) | Plantage de l'application, incompatibilité de bibliothèque |
| **143** | `SIGTERM` | Arrêt demandé (`docker stop`) |

---

## 9.1. Outils de diagnostic

### 9.1.1. Lire les logs

Les logs sont la **première** source d'information : la plupart des incidents s'y lisent directement.

#### Logs d'un conteneur

```bash
docker logs --tail 50 web                   # Dernières lignes
docker logs -f --tail 20 web                # En continu
docker logs -t --since 15m web              # Horodatés, depuis 15 minutes
docker logs web 2>&1 | grep -iE 'error|fatal|exception|denied|refused'   # Lignes suspectes
```

En Compose :

```bash
docker compose logs --tail 50              # Tous les services
docker compose logs -f web db              # Deux services, en continu
docker compose logs --since 10m --no-log-prefix web
```

> 💡 **Les logs survivent à l'arrêt du conteneur** : un conteneur `Exited` ou `Restarting` conserve tous ses logs, y compris ceux des exécutions précédentes. C'est pourquoi il ne faut pas le supprimer avant d'avoir lu ses logs. Avec `--rm`, en revanche, tout disparaît à l'arrêt.

#### Quand `docker logs` ne montre rien

| Cause | Solution |
|---|---|
| L'application écrit ses logs dans des **fichiers** du conteneur, pas sur `stdout`/`stderr` | Les lire avec `docker exec web tail -n 50 /var/log/app/app.log`, ou `docker cp` ; à terme, configurer l'application (ou l'image) pour écrire sur la sortie standard (chapitre 4) |
| Le conteneur n'a **jamais démarré** (erreur de Docker, code 125, état `Created`) | Le message est dans la **sortie de `docker run`** / `docker compose up`, et dans `docker inspect` (`.State.Error`) |
| La sortie de l'application est **mise en tampon** (Python…) | Désactiver le tampon : `PYTHONUNBUFFERED=1` (chapitre 6) |
| Driver de logs qui ne conserve rien localement (`none`, certains drivers distants) | Consulter le système de centralisation des logs, ou changer de driver |

#### Logs du daemon Docker

Quand le problème vient de Docker lui-même (le daemon ne démarre pas, erreurs de réseau ou de stockage), on consulte **ses** logs (chapitre 3) :

```bash
journalctl -u docker --since "30 min ago"
journalctl -u docker -p err          # Uniquement les erreurs
journalctl -u containerd -f
```

#### `docker inspect` : l'état et la configuration réels

```bash
docker inspect -f 'État={{.State.Status}} Code={{.State.ExitCode}} OOM={{.State.OOMKilled}} Erreur="{{.State.Error}}"' web
docker inspect -f 'Démarré={{.State.StartedAt}} Arrêté={{.State.FinishedAt}} Redémarrages={{.RestartCount}}' web
docker inspect -f '{{json .State.Health}}' web | jq        # Résultat des contrôles de santé
docker inspect -f '{{json .Config.Env}}' web | jq          # Variables réellement définies
docker inspect -f '{{json .Mounts}}' web | jq              # Montages réels
```

```bash
docker compose config         # Configuration Compose réellement appliquée (variables résolues)
```

#### `docker events` : l'historique

```bash
docker events --since 30m --until 0s --filter container=web
docker events --since 1h --until 0s --filter event=die --filter event=oom
```

L'historique montre l'**enchaînement** des événements : un conteneur qui alterne `start` et `die`, une série d'`oom`… C'est souvent plus parlant qu'un état instantané.

---

### 9.1.2. Entrer dans le conteneur avec `docker exec`

#### Explorer un conteneur en fonctionnement

```bash
docker exec -it web sh                    # Shell (bash s'il existe dans l'image)
docker exec -u root -it web sh            # En root, si l'image utilise un utilisateur non privilégié
docker compose exec web sh                # En Compose
```

Une fois dans le conteneur, les vérifications utiles :

| Vérification | Commande |
|---|---|
| Fichiers de configuration | `cat /etc/nginx/conf.d/default.conf` |
| Contenu d'un volume | `ls -la /data` |
| Utilisateur et droits | `id`, `ls -ln /data` |
| Variables d'environnement | `env \| sort` |
| Résolution DNS | `nslookup db.`, `getent hosts db` |
| Connectivité | `nc -zv db 5432`, `wget -qO- http://api:8000/health` |
| Ports en écoute | `netstat -tlnp` ou `ss -tlnp` (si disponibles) |
| Espace disque | `df -h` |

#### Quand `docker exec` est impossible

| Situation | Message | Solution |
|---|---|---|
| Le conteneur est **arrêté** | `Error response from daemon: container … is not running` | Voir ci-dessous |
| L'image n'a **pas de shell** (distroless, `scratch`) | `exec: "sh": executable file not found in $PATH` | Outils de l'hôte ou conteneur de débogage (ci-dessous) |
| L'outil voulu est **absent** de l'image (`ps`, `ping`, `curl`…) | `sh: ps: not found` | Conteneur de débogage ; installation temporaire (perdue à la recréation) |

**Examiner un conteneur arrêté :**

```bash
# 1. Ses logs, son code de sortie, sa configuration (toujours disponibles)
docker logs web
docker inspect web

# 2. Ses fichiers : docker cp fonctionne aussi sur un conteneur arrêté
docker cp web:/etc/nginx/nginx.conf ./nginx.conf
docker diff web

# 3. Lancer l'IMAGE avec un shell à la place de la commande qui échoue
docker run --rm -it --entrypoint sh nginx:1.27
docker compose run --rm --entrypoint sh web        # Même chose, avec la configuration du service

# 4. Figer l'état du conteneur arrêté dans une image, puis l'explorer
docker commit web web-debug
docker run --rm -it --entrypoint sh web-debug
docker image rm web-debug
```

> 💡 La méthode 3 est la plus utilisée : elle permet de tester la commande de démarrage **à la main**, de voir l'erreur exacte, d'essayer des corrections.

**Utiliser des outils extérieurs au conteneur :**

```bash
# Conteneur d'outils réseau partageant le namespace réseau de "web" (chapitre 7)
docker run --rm -it --network container:web nicolaka/netshoot

# Partager aussi l'espace des processus de "web" (voir ses processus avec les outils de l'image)
docker run --rm -it --pid container:web --network container:web nicolaka/netshoot ps aux

# Outils de l'hôte dans les namespaces du conteneur (chapitre 1)
sudo nsenter --target $(docker inspect -f '{{.State.Pid}}' web) --net ss -tlnp
```

> 💡 `nicolaka/netshoot` est une image communautaire très utilisée pour le diagnostic réseau : elle contient `curl`, `dig`, `nslookup`, `tcpdump`, `ss`, `iperf`, `nmap`… Ce type de conteneur temporaire est appelé **conteneur de débogage**.

---

### 9.1.3. Vérifier les processus

```bash
docker top web                      # Processus du conteneur, vus depuis l'hôte (avec les PID de l'hôte)
docker compose top                  # Pour tous les services d'un projet
docker exec web ps aux              # Vus depuis le conteneur (si ps existe)
ps -ef --forest | grep -A3 containerd-shim     # Arborescence complète sur l'hôte (chapitre 2)
```

Points à vérifier :

| Question | Pourquoi |
|---|---|
| **Quel est le PID 1 ?** | C'est le processus principal : s'il s'arrête, le conteneur s'arrête. Un shell en PID 1 (forme shell de `CMD`, script sans `exec`) ne transmet pas les signaux (chapitres 4 et 6). |
| **Le processus attendu tourne-t-il ?** | Un script d'entrée peut tourner indéfiniment (attente d'une dépendance) sans jamais lancer l'application. |
| **Y a-t-il des processus zombies** (`<defunct>`, état `Z`) ? | Le PID 1 ne récupère pas ses processus enfants terminés : utiliser `--init` / `init: true` (chapitre 4). |
| **Sous quel utilisateur ?** | Colonne `UID` / `USER` : un processus en root alors qu'il ne devrait pas l'être, ou l'inverse (problème de droits, 9.2.4). |
| **Combien de processus ?** | Une limite `--pids-limit` atteinte empêche toute création de processus (`fork: Resource temporarily unavailable`). |

---

### 9.1.4. Vérifier l'utilisation CPU / RAM / disque

#### CPU et mémoire : `docker stats`

```bash
docker stats                         # Tous les conteneurs, en continu (Ctrl+C pour quitter)
docker stats --no-stream             # Un instantané
docker stats --no-stream web db      # Certains conteneurs
docker compose stats                 # Conteneurs du projet
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.PIDs}}'
```

```
CONTAINER ID   NAME   CPU %    MEM USAGE / LIMIT     MEM %    NET I/O          BLOCK I/O       PIDS
3f2a1b9c8d7e   web    0.02%    9.8MiB / 15.5GiB      0.06%    12.1kB / 3.2kB   0B / 8.19kB     5
7c6b5a4d3e2f   db     0.45%    48.2MiB / 512MiB      9.41%    3.1kB / 2.8kB    12MB / 45MB     8
```

| Colonne | Lecture |
|---|---|
| `CPU %` | Peut dépasser 100 % : 100 % = un cœur entier |
| `MEM USAGE / LIMIT` | Mémoire utilisée / limite (la mémoire de l'hôte s'il n'y a pas de limite) |
| `MEM %` | Proche de 100 % : risque d'arrêt pour manque de mémoire (code 137) |
| `NET I/O`, `BLOCK I/O` | Trafic réseau et disque cumulés |
| `PIDS` | Nombre de processus |

**Le conteneur a-t-il été tué par manque de mémoire ?**

```bash
docker inspect -f 'Code={{.State.ExitCode}} OOMKilled={{.State.OOMKilled}}' web
# Code=137 OOMKilled=true

docker events --since 1h --until 0s --filter event=oom
sudo dmesg | grep -i 'killed process' | tail -n 5
```

> ⚠️ `OOMKilled` n'est **pas infaillible** : si le processus dépasse sa limite **dès son démarrage** (en quelques millisecondes), Docker peut ne pas enregistrer l'événement, et `OOMKilled` reste à `false` malgré le code 137. Un code 137 inexpliqué doit donc toujours être confronté au journal du noyau (`dmesg`), qui fait foi.

#### Disque

Les causes de saturation du disque sont presque toujours les mêmes : **images** accumulées, **cache de build**, **conteneurs arrêtés**, **volumes** orphelins et **fichiers de logs** sans rotation.

```bash
df -h /var/lib/docker                      # Espace libre de la partition de Docker (ou du data-root)
docker system df                           # Répartition par type d'objet (9.3.1)
docker system df -v                        # Détail par image, conteneur, volume
docker ps -as --format 'table {{.Names}}\t{{.Size}}'   # Taille de la couche en écriture de chaque conteneur
```

**Taille des fichiers de logs** :

```bash
# Fichier de logs d'un conteneur, et sa taille
sudo du -h $(docker inspect -f '{{.LogPath}}' web)

# Les fichiers de logs les plus volumineux
sudo sh -c 'du -h /var/lib/docker/containers/*/*-json.log | sort -h | tail -n 5'
```

> ⚠️ Un fichier de logs de plusieurs Go indique qu'**aucune rotation** n'est configurée. En urgence, on peut le vider sans arrêter le conteneur (`sudo truncate -s 0 <fichier>`), mais la vraie solution est la rotation : `log-opts` dans `daemon.json` (chapitre 3) ou `logging:` dans Compose (chapitre 8), puis **recréer** les conteneurs.

> ⚠️ **Disque plein = pannes en cascade** : impossible de créer des conteneurs, de télécharger des images, d'écrire dans les bases de données (qui peuvent se corrompre), et parfois même de démarrer le daemon. Surveillez l'espace de `/var/lib/docker`.

---

## 9.2. Incidents fréquents

Chaque incident est présenté selon le même plan : **symptômes**, **diagnostic**, **causes et solutions** (en ligne de commande et en Compose).

### 9.2.1. Conteneur qui s'arrête immédiatement

#### Symptômes

```bash
docker run -d --name app monimage
docker ps                       # Le conteneur n'apparaît pas
docker ps -a --filter name=app
# app   …   Exited (1) 2 seconds ago
```

#### Diagnostic

```bash
docker ps -a --filter name=app --format '{{.Status}}'     # Code de sortie
docker logs app                                           # Message de l'application
docker inspect -f 'Code={{.State.ExitCode}} OOM={{.State.OOMKilled}} Erreur="{{.State.Error}}"' app
```

#### Rappel : pourquoi un conteneur s'arrête

> 📌 **Un conteneur vit aussi longtemps que son processus principal** (chapitre 2). S'il s'arrête, c'est que ce processus s'est terminé : soit il a **fini son travail** (code 0), soit il a **échoué** (code ≠ 0).

#### Causes et solutions

**Code 0 — le processus n'a rien à faire, ou passe en arrière-plan**

| Cause | Exemple | Solution |
|---|---|---|
| La commande est un **shell sans terminal** | `docker run -d alpine` → `Exited (0)` | Donner une vraie commande ; ou `-it` pour un shell interactif |
| La commande est **ponctuelle** | `docker run -d alpine date` | Normal : c'est une tâche, pas un service |
| L'application **se met en arrière-plan** (*daemon*) : le PID 1 se termine après avoir lancé le service | `docker run -d nginx nginx` → `Exited (0)` (nginx se « démonise ») | Lancer l'application **au premier plan** : `nginx -g 'daemon off;'`, `apachectl -D FOREGROUND`, `php-fpm -F`… |

```bash
docker run -d --name s1 alpine                    # Exited (0) : sh n'a rien à exécuter
docker run -d --name s2 nginx:1.27-alpine nginx   # Exited (0) : nginx s'est mis en arrière-plan
docker logs s2 | tail -n 2
# … [notice] 30#30: start worker process 33     ← le service avait bien démarré… en arrière-plan
```

> ⚠️ « Garder un conteneur en vie » avec `tail -f /dev/null` ou `sleep infinity` est utile pour un conteneur d'outils, mais ce n'est **pas** une solution pour un service : si le vrai processus est en arrière-plan, Docker ne le surveille pas (pas de logs, pas de redémarrage, pas d'arrêt propre).

**Code ≠ 0 — l'application a échoué**

| Code | Cause typique | Exemple de log | Solution |
|---|---|---|---|
| 1 | Erreur de l'application : dépendance manquante, fichier de configuration invalide, variable manquante (9.2.8) | `ModuleNotFoundError: No module named 'requests'` | Corriger l'image (Dockerfile) ou la configuration |
| 1 | Dépendance indisponible au démarrage (base pas encore prête) | `Connection refused` | `depends_on` + `condition: service_healthy` (chapitre 8), et réessais dans l'application |
| 126 | Script sans droit d'exécution, mauvaise architecture | `permission denied`, `exec format error` | `COPY --chmod=755`, image de la bonne architecture (9.2.7) |
| 127 | Commande introuvable | `executable file not found in $PATH` | Corriger la commande, installer l'outil dans l'image |
| 137 | Tué par manque de mémoire | `OOMKilled=true` | Augmenter la limite, corriger la consommation (9.1.4) |
| 125 | Docker n'a pas pu démarrer le conteneur | message de `docker run` | Lire le message : port (9.2.3), montage (9.2.5)… |

**Méthode** : reproduire le démarrage **à la main** dans un shell, avec la même image et la même configuration :

```bash
docker run --rm -it --entrypoint sh monimage          # Puis lancer la commande et lire l'erreur
docker compose run --rm --entrypoint sh app           # En Compose
```

> 💡 Les caractères de fin de ligne Windows (`\r\n`) dans un script d'entrée copié depuis Windows provoquent l'erreur `exec ./entrypoint.sh: no such file or directory`, alors que le fichier existe : c'est l'interpréteur `/bin/sh\r` qui est introuvable. Convertir le fichier (`dos2unix`, configuration de Git `core.autocrlf`).

---

### 9.2.2. Conteneur qui redémarre en boucle

#### Symptômes

```bash
docker ps
# app   …   Restarting (1) 2 seconds ago
```

```bash
docker compose ps
# app   …   Restarting (1) 2 seconds ago
```

Le conteneur apparaît et disparaît ; l'application n'est jamais disponible.

#### Diagnostic

C'est un conteneur qui **s'arrête** (9.2.1)… et qu'une **politique de redémarrage** (`always`, `unless-stopped`, `on-failure`) relance aussitôt.

```bash
docker inspect -f 'Redémarrages={{.RestartCount}} Code={{.State.ExitCode}} OOM={{.State.OOMKilled}}' app
# Redémarrages=6 Code=1 OOM=false

docker logs app 2>&1 | sort | uniq -c       # Les logs de TOUTES les exécutions s'accumulent
#       6 Démarrage
#       6 ERREUR: config absente

docker events --since 10m --until 0s --filter container=app --format '{{.Action}}' | sort | uniq -c
#       6 die
#       6 start
```

**Arrêter la boucle** pour examiner tranquillement, sans supprimer le conteneur :

```bash
docker update --restart no app      # Plus de redémarrage automatique : le conteneur reste arrêté
docker stop app                     # (si besoin)
```

> 💡 Un redémarrage **déjà programmé** (le conteneur est en attente, état `Restarting`) a encore lieu une fois après `docker update` ; le conteneur reste ensuite arrêté (`Exited`). Après de nombreux échecs, le délai entre deux tentatives atteint plusieurs secondes : patientez, ou enchaînez avec `docker stop app`.

En Compose, on peut aussi arrêter le seul service concerné : `docker compose stop app`.

#### Causes et solutions

| Cause | Indice | Solution |
|---|---|---|
| **Erreur de l'application** au démarrage (configuration, variable, dépendance) | Même message répété dans les logs | Corriger la cause (9.2.1, 9.2.8) |
| **Dépendance indisponible** (base de données pas prête, mauvais nom d'hôte) | `Connection refused`, `could not translate host name` | `depends_on` + `service_healthy` ; vérifier le nom (9.2.6) |
| **Manque de mémoire** | Code 137, `OOMKilled=true`, événements `oom` | Augmenter `--memory` / `mem_limit`, réduire la consommation |
| **Commande ponctuelle** avec `restart: always` | Code **0** à chaque fois | Une tâche ne doit pas avoir de politique `always` : `restart: "no"` ou `on-failure` |
| **Fichier de configuration** monté au mauvais endroit, ou vide | Erreur de lecture de configuration | Vérifier les montages (9.2.5) |

Exemple de manque de mémoire en boucle :

```bash
docker run -d --name gourmand --memory 32m --memory-swap 32m --restart on-failure:2 alpine sh -c 'tail /dev/zero'
docker inspect -f 'Redémarrages={{.RestartCount}} Code={{.State.ExitCode}} OOM={{.State.OOMKilled}}' gourmand
# Redémarrages=2 Code=137 OOM=true
docker events --since 1m --until 0s --filter container=gourmand --format '{{.Action}}' | sort | uniq -c
#       3 die
#       3 oom
#       3 start
```

> ⚠️ **Un conteneur `unhealthy` n'est pas redémarré** par Docker (hors Swarm) : la politique de redémarrage ne réagit qu'à l'**arrêt** du processus principal. Un conteneur peut donc rester indéfiniment `Up (unhealthy)` :
> ```
> app   Up 5 minutes (unhealthy)
> ```
> Le contrôle de santé sert à **informer** (et à `depends_on` dans Compose). Le redémarrage automatique d'un service malade est assuré par un orchestrateur (Docker Swarm, formation avancée).

> 💡 Docker espace les redémarrages successifs (délai doublé à chaque tentative, chapitre 4) : un conteneur en boucle ne sature pas la machine, mais ses logs grossissent à chaque tentative.

---

### 9.2.3. Port déjà utilisé

#### Symptômes

```bash
docker run -d --name web -p 8080:80 nginx
```

**Port pris par un autre conteneur** :

```
docker: Error response from daemon: failed to set up container networking: driver failed programming external connectivity on endpoint web (…): Bind for 0.0.0.0:8080 failed: port is already allocated
```

**Port pris par un processus de l'hôte** :

```
docker: Error response from daemon: failed to set up container networking: driver failed programming external connectivity on endpoint web (…): failed to bind host port 0.0.0.0:8080/tcp: address already in use
```

Le code de sortie est **125**, et le conteneur reste à l'état **`Created`** : il faut le supprimer avant de réutiliser son nom.

#### Diagnostic : qui utilise le port ?

```bash
# Un autre conteneur ?
docker ps --filter publish=8080 --format '{{.Names}} {{.Ports}}'

# Un processus de l'hôte ?
sudo ss -tlnp 'sport = :8080'
# LISTEN 0  5  0.0.0.0:8080  0.0.0.0:*  users:(("python3",pid=67971,fd=3))

# Ou
sudo lsof -i :8080
```

#### Solutions

| Situation | Solution |
|---|---|
| Un ancien conteneur occupe le port | L'arrêter / le supprimer s'il est inutile |
| Un service de l'hôte (Apache, nginx installé sur la machine…) occupe le port | Arrêter ce service (`sudo systemctl stop apache2`), ou choisir un autre port pour le conteneur |
| Deux projets Compose publient le même port | Paramétrer le port : `"${WEB_PORT:-8080}:80"` (chapitre 8) |
| Plusieurs répliques d'un service (`--scale`) | Ne pas publier de port fixe ; placer un reverse proxy devant |

```bash
docker rm web                                  # Supprimer le conteneur resté "Created"
docker run -d --name web -p 8081:80 nginx      # Autre port de l'hôte (le port du conteneur, 80, ne change pas)
```

> 📌 **À retenir** : c'est le port de l'**hôte** (à gauche) qui doit être libre. Le port du **conteneur** (à droite) peut être le même pour tous les conteneurs : chacun a son propre namespace réseau.

> 💡 Un port **déjà libre** mais **inaccessible** est un autre problème : application qui écoute sur `127.0.0.1` dans le conteneur, pare-feu… voir 9.2.6.

---

### 9.2.4. Problème de permissions

#### Symptômes

```
touch: /data/f: Permission denied
PermissionError: [Errno 13] Permission denied: '/data/app.db'
mkdir: cannot create directory '/var/lib/app': Permission denied
chown: /tmp: Operation not permitted
touch: /x: Read-only file system
```

#### Le principe : les UID sont partagés

Sans *user namespace* (chapitre 1), les **UID et GID** du conteneur sont **ceux de l'hôte** : seuls les **noms** diffèrent (chaque `/etc/passwd` a les siens). Les droits sur un fichier monté depuis l'hôte se jugent donc sur des **numéros** :

```
   Hôte                                  Conteneur (USER 10001)
   ~/data/  propriétaire 1000 (stagiaire), droits 775
                 │  bind mount
                 └──────────────────────▶ /data   « propriétaire 1000, droits 775 »
                                          processus UID 10001 : ni propriétaire, ni membre du groupe
                                          → écriture refusée
```

#### Diagnostic

```bash
docker exec app id                     # Sous quel UID/GID tourne l'application ?
docker exec app ls -lnd /data          # Propriétaire NUMÉRIQUE du répertoire (-n)
ls -lnd ~/data                         # Même vérification côté hôte
docker inspect -f '{{.Config.User}}' app
```

#### Causes et solutions

**1. Application non root et bind mount appartenant à un autre UID**

```bash
docker run --rm -u 10001:10001 -v ~/data:/data alpine touch /data/f
# touch: /data/f: Permission denied
```

| Solution | Commande / Compose |
|---|---|
| Donner le répertoire de l'hôte à l'UID de l'application | `sudo chown -R 10001:10001 ~/data` |
| Faire tourner le conteneur avec **votre** UID (développement) | `docker run -u $(id -u):$(id -g) …` ; Compose : `user: "${UID}:${GID}"` (variables à définir) |
| Utiliser un **volume nommé** préparé dans l'image | Dans le Dockerfile : `RUN mkdir /data && chown app:app /data` avant `USER app` ; le volume vide hérite du propriétaire |

**2. Fichiers créés par le conteneur, appartenant à root sur l'hôte**

```bash
docker run --rm -v ~/data:/data alpine touch /data/root.txt
ls -l ~/data/root.txt
# -rw-r--r-- 1 root root 0 … root.txt          ← impossible à modifier sans sudo
```

Le processus du conteneur s'exécutait en root (UID 0) : les fichiers créés appartiennent à root sur l'hôte. Solution : `-u $(id -u):$(id -g)`, ou corriger après coup (`sudo chown`).

**3. Restrictions de sécurité volontaires**

| Message | Cause | Solution |
|---|---|---|
| `Read-only file system` | `--read-only` / `read_only: true`, ou montage `:ro` | Ajouter un `tmpfs` ou un volume pour les répertoires où l'application doit écrire |
| `Operation not permitted` (chown, mount, modification de l'heure, réseau…) | Capability retirée (`--cap-drop`) ou absente par défaut | Ajouter **uniquement** la capability nécessaire (`--cap-add CHOWN`, `cap_add:`) — jamais `--privileged` par facilité |
| `Permission denied` sur un port < 1024 | Utilisateur non root dans le conteneur | Faire écouter l'application sur un port ≥ 1024 (8080), et publier `-p 80:8080` |

**4. SELinux (RHEL, Rocky, Fedora)**

Sur les systèmes avec SELinux en mode `enforcing`, un bind mount peut être refusé même avec des droits corrects (`Permission denied`, message `avc: denied` dans `sudo ausearch -m avc`). Ajouter l'option **`:z`** (partagé entre conteneurs) ou **`:Z`** (privé) au montage : `-v ~/data:/data:Z`. Ne désactivez pas SELinux.

**5. Accès au socket Docker** (chapitre 3)

```
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

(Jusqu'à Docker 28 : `permission denied while trying to connect to the Docker daemon socket at unix:///var/run/docker.sock`.)

Il ne s'agit pas du conteneur mais du **client** : utilisateur hors du groupe `docker`, ou session non rouverte après l'ajout au groupe.

---

### 9.2.5. Problème de volume

#### Symptômes et causes

| Symptôme | Cause probable |
|---|---|
| **Les données disparaissent** à la recréation du conteneur | Pas de volume, ou volume monté sur le **mauvais chemin** |
| Le site affiche `403 Forbidden`, l'application ne trouve pas ses fichiers | Bind mount d'un répertoire **vide** qui **masque** le contenu de l'image |
| Erreur `not a directory: Are you trying to mount a directory onto a file (or vice-versa)?` | Montage d'un **fichier** qui n'existe pas sur l'hôte (Docker a créé un **répertoire**), ou d'un fichier sur un répertoire |
| Erreur `bind source path does not exist` | Syntaxe `--mount` / longue de Compose avec une source absente |
| `volume is in use` | Suppression d'un volume utilisé par un conteneur (même arrêté) |
| `service "x" refers to undefined volume …` | Volume non déclaré (ou faute de frappe) dans un fichier Compose |
| Changement de mot de passe de la base **sans effet** | Données déjà initialisées dans le volume (9.2.8) |
| Modification d'un fichier monté **non vue** par le conteneur | Fichier monté seul, remplacé par l'éditeur (nouvel inode, chapitre 4) |
| Disque plein | Volumes orphelins, anonymes (9.3) |

#### Diagnostic

```bash
docker inspect -f '{{range .Mounts}}{{.Type}} {{.Source}} → {{.Destination}} (rw={{.RW}}){{"\n"}}{{end}}' app
docker volume ls
docker volume ls --filter dangling=true            # Volumes utilisés par aucun conteneur
docker volume inspect <volume>
docker exec app ls -la /chemin/monte               # Ce que voit le conteneur
docker compose config --volumes                     # Volumes déclarés dans le projet
```

#### Cas 1 : volume monté sur le mauvais chemin

Les données sont écrites dans la **couche en écriture**, et perdues à la recréation. Exemple classique : PostgreSQL stocke ses données dans `/var/lib/postgresql/data` (versions ≤ 17), mais un volume monté sur `/var/lib/postgres/data` (faute de frappe) ne reçoit rien.

```bash
# Vérifier : le volume est-il vide alors que l'application fonctionne ?
docker run --rm -v pgdata:/v alpine ls -la /v

# Où l'application écrit-elle vraiment ?
docker diff db | head
docker image inspect -f '{{json .Config.Volumes}}' postgres:17      # Chemins déclarés par l'image (VOLUME)
```

> ⚠️ Le chemin des données **change parfois d'une version majeure à l'autre** : à partir de `postgres:18`, l'image attend un volume sur `/var/lib/postgresql` (chapitre 4). Relisez la documentation de l'image à chaque montée de version.

> 💡 Si l'image déclare un `VOLUME` et que vous montez votre volume au mauvais endroit, Docker crée en plus un **volume anonyme** sur le chemin déclaré : les données y sont, mais il change à chaque recréation du conteneur.

#### Cas 2 : un bind mount masque le contenu de l'image

```bash
docker run -d -p 8080:80 -v ~/vide:/usr/share/nginx/html nginx
curl -s http://localhost:8080 | grep -o '<title>[^<]*'
# <title>403 Forbidden
```

Le répertoire de l'hôte, vide, **remplace** le répertoire de l'image (chapitre 4). Solutions : y placer les fichiers attendus, ou utiliser un **volume nommé** (initialisé avec le contenu de l'image s'il est vide).

#### Cas 3 : fichier ou répertoire ?

```bash
docker run --rm -v ~/projet/nginx.conf:/etc/nginx/nginx.conf:ro nginx
```

```
docker: Error response from daemon: failed to create task for container: … error mounting "/home/stagiaire/projet/nginx.conf" to rootfs at "/etc/nginx/nginx.conf": … not a directory: Are you trying to mount a directory onto a file (or vice-versa)? Check if the specified host path exists and is the expected type
```

```bash
ls -ld ~/projet/nginx.conf
# drwxr-xr-x 2 root root 4096 … /home/stagiaire/projet/nginx.conf      ← un RÉPERTOIRE, créé par Docker !
```

**Explication** : `~/projet/nginx.conf` n'existait pas (faute de frappe, mauvais répertoire courant) : avec `-v` (et la syntaxe courte de Compose), Docker a créé un **répertoire** vide à sa place, qu'il ne peut pas monter sur un **fichier** de l'image.

**Correction** : supprimer le répertoire créé par erreur (`sudo rmdir ~/projet/nginx.conf`), créer le bon fichier, et utiliser de préférence la syntaxe qui **refuse** une source absente :

```bash
docker run --mount type=bind,source=$PWD/nginx.conf,target=/etc/nginx/nginx.conf,readonly nginx
```

```yaml
    volumes:
      - type: bind
        source: ./nginx.conf
        target: /etc/nginx/nginx.conf
        read_only: true
        bind:
          create_host_path: false
```

#### Cas 4 : volume utilisé ou non déclaré

```bash
docker volume rm donnees
# Error response from daemon: remove donnees: volume is in use - [d1e687421041…]
docker ps -a --filter volume=donnees        # Quels conteneurs l'utilisent ?
```

```bash
docker compose up -d
# service "app" refers to undefined volume donees: invalid compose project
```

Dans le second cas, le nom du volume utilisé par le service (`donees`) ne correspond à aucun volume déclaré dans la section `volumes:` (`donnees`) : une faute de frappe.

> ⚠️ Avant de « réparer » un problème de volume en supprimant des volumes, **sauvegardez** (chapitre 4 : archive `tar` via un conteneur, ou outil de sauvegarde de l'application). `docker volume rm` et `docker compose down -v` sont **irréversibles**.

---

### 9.2.6. Problème réseau

#### Symptômes

```
Connection refused
Connection reset by peer
could not translate host name "db" to address
ping: bad address 'db'
Name or service not known
Operation timed out
```

#### Diagnostic : du plus proche au plus lointain

```
   1. L'application écoute-t-elle ?        docker exec app ss -tlnp   (ou netstat)
                                           → sur 0.0.0.0, pas seulement 127.0.0.1 ?
   2. Le nom est-il résolu ?               docker exec client nslookup db.
                                           → même réseau Docker ?
   3. La connexion passe-t-elle ?          docker exec client nc -zv db 5432
   4. Depuis l'hôte ?                      curl http://127.0.0.1:8080
                                           docker port app
   5. Depuis l'extérieur ?                 curl http://<IP de l'hôte>:8080
                                           → adresse de publication, pare-feu
```

```bash
docker inspect -f '{{range $n, $r := .NetworkSettings.Networks}}{{$n}} = {{$r.IPAddress}}{{"\n"}}{{end}}' app
docker network inspect -f '{{range .Containers}}{{.Name}} {{.IPv4Address}}{{"\n"}}{{end}}' monreseau
docker run --rm -it --network container:app nicolaka/netshoot     # Boîte à outils réseau
```

#### Causes et solutions

**1. `localhost` désigne le conteneur lui-même** (chapitre 7)

```bash
docker run --rm alpine wget -qO- -T 2 http://localhost:5432
# wget: can't connect to remote host: Connection refused
```

Une application configurée avec `DB_HOST=localhost` cherche la base **dans son propre conteneur**. Utiliser le **nom du service** (`DB_HOST=db`) et le **port interne** (5432), pas le port publié sur l'hôte.

**2. Les conteneurs ne sont pas sur le même réseau**

```bash
docker exec client ping -c 1 db
# ping: bad address 'db'
```

| Cause | Solution |
|---|---|
| Conteneurs sur le réseau `bridge` **par défaut** (pas de DNS) | Les placer sur un réseau personnalisé (`--network`) ; en Compose, c'est automatique |
| Conteneurs sur des réseaux **différents** | `docker network connect monreseau client` ; en Compose, ajouter le réseau dans `networks:` du service |
| Le conteneur cible est **arrêté** (il n'est plus résolu) | Le démarrer ; vérifier pourquoi il s'est arrêté |
| Mauvais nom (nom du conteneur vs nom du service, faute de frappe) | `docker network inspect` pour voir les noms ; `DNSNames` dans `docker inspect` |
| Deux projets Compose différents | Réseau commun déclaré `external: true` dans les deux projets |

**3. L'application n'écoute que sur `127.0.0.1` dans le conteneur**

```bash
docker run -d --name api -p 127.0.0.1:8000:8000 python:3.13-alpine \
  python -m http.server 8000 --bind 127.0.0.1
curl http://127.0.0.1:8000
# curl: (56) Recv failure: Connection reset by peer
```

Le port est publié, mais l'application n'écoute que sur la boucle locale **du conteneur** : les connexions arrivant par `eth0` sont refusées. **Solution** : configurer l'application pour écouter sur **`0.0.0.0`** (`--host 0.0.0.0` pour Flask, `listen 0.0.0.0` dans la configuration…).

```bash
docker exec api netstat -tln
# tcp   0   0 127.0.0.1:8000   0.0.0.0:*   LISTEN      ← à corriger en 0.0.0.0:8000
```

**4. Accessible depuis l'hôte mais pas depuis l'extérieur**

| Cause | Vérification | Solution |
|---|---|---|
| Port publié sur `127.0.0.1` | `docker port app` | Publier sur `0.0.0.0` (ou l'IP voulue) si c'est souhaité |
| Pare-feu de l'hôte, chaîne `DOCKER-USER`, pare-feu du cloud (groupes de sécurité) | `sudo iptables -L DOCKER-USER -n`, console du fournisseur | Ouvrir le port au bon endroit |
| Mode `host` mal compris | `docker inspect -f '{{.HostConfig.NetworkMode}}' app` | En mode `host`, `-p` est ignoré : c'est le port de l'application qui compte |

**5. Pas d'accès à Internet depuis le conteneur**

| Cause | Indice | Solution |
|---|---|---|
| Réseau `--internal` / `internal: true` | `Network unreachable` | Voulu ? Sinon, connecter le conteneur à un réseau non interne |
| DNS de l'hôte injoignable depuis les conteneurs (résolveur local, DNS d'entreprise filtré) | `nslookup example.com` échoue, mais `ping 1.1.1.1` fonctionne | `--dns` / `dns:`, ou option `dns` de `daemon.json` (chapitre 3) |
| Proxy d'entreprise | Timeouts vers l'extérieur | Variables `HTTP_PROXY`… (`proxies` de `~/.docker/config.json`, chapitre 3) |
| Conflit de plage d'adresses avec un VPN / le réseau local | Certaines machines injoignables depuis l'hôte ou les conteneurs | Changer `bip` et `default-address-pools` (chapitre 3), ou le sous-réseau du réseau (`--subnet`) |
| MTU trop grande (VPN, tunnel) | Petites requêtes OK, gros transferts bloqués | `com.docker.network.driver.mtu` sur le réseau (chapitre 7) |

---

### 9.2.7. Image introuvable

#### Symptômes et causes

| Message | Cause | Solution |
|---|---|---|
| `pull access denied for ngnix, repository does not exist or may require 'docker login'` | **Faute de frappe** dans le nom (`ngnix`), dépôt **privé** sans authentification, ou image **locale** jamais publiée | Corriger le nom ; `docker login` ; construire l'image (`docker compose build`) |
| `manifest for nginx:9.99 not found: manifest unknown` (stockage classique) ou `failed to resolve reference "docker.io/library/nginx:9.99": … not found` (Docker 29) | **Tag inexistant** | Vérifier les tags disponibles sur la page du registry |
| `denied` / `unauthorized: authentication required` | Registry privé, identifiants absents ou expirés | `docker login <registry>` avec un jeton valide (chapitre 6) |
| `no matching manifest for linux/arm64 in the manifest list entries` | L'image n'existe pas pour l'**architecture** de la machine | Choisir une image multi-architecture ; `--platform` avec émulation en dernier recours |
| `exec /bin/uname: exec format error` | L'image téléchargée est d'une **autre architecture** (`--platform` forcé, image mono-architecture) | Utiliser une image de la bonne architecture |
| `toomanyrequests: You have reached your pull rate limit` (stockage classique) ou `unexpected status from HEAD request to https://registry-1.docker.io/…: 429 Too Many Requests` (Docker 29) | **Limite de téléchargement** de Docker Hub (chapitre 2) | `docker login`, miroir de registry (`registry-mirrors`), registry privé |
| `dial tcp: lookup registry-1.docker.io … no such host`, `i/o timeout` | Pas d'accès Internet, DNS ou proxy | Connectivité de l'**hôte**, proxy du **daemon** (chapitre 3) |
| `x509: certificate signed by unknown authority` | Proxy d'entreprise qui inspecte le TLS, registry privé avec certificat interne | Ajouter le certificat de l'autorité aux certificats de confiance de l'hôte |

> 💡 Derrière un **miroir de registry** (`registry-mirrors` dans `daemon.json`), une faute de frappe dans le nom produit souvent le même message que le tag inexistant : `failed to resolve reference "docker.io/library/ngnix:latest": … not found`. Le miroir répond « introuvable » au lieu de « accès refusé ».

> 📌 **Ce qui a changé avec Docker 29** : avec le *containerd image store*, les erreurs de téléchargement sont formulées par containerd (`failed to resolve reference …`, `unexpected status … 429 Too Many Requests`) ; jusqu'à Docker 28, on lisait plutôt `manifest unknown` ou `toomanyrequests`. La cause et la solution sont les mêmes.

#### Diagnostic

```bash
docker image ls | grep nginx                                  # L'image existe-t-elle localement ?
docker buildx imagetools inspect nginx:1.27                   # Existe-t-elle dans le registry, pour quelles architectures ?
docker info --format '{{.Architecture}}'                      # Architecture de la machine
docker image inspect -f '{{.Os}}/{{.Architecture}}' monimage  # Architecture d'une image locale
```

#### En Compose

```bash
docker compose pull
# Image monapp:1.0 pull access denied for monapp, repository does not exist …
```

Pour un service qui a **à la fois** `build:` et `image:`, l'image est construite localement : `docker compose pull --ignore-buildable` (chapitre 8).

---

### 9.2.8. Mauvaise variable d'environnement

#### Symptômes

- Le conteneur s'arrête au démarrage avec un message explicite :

```bash
docker run -d --name db postgres:17
docker logs db
```

```
Error: Database is uninitialized and superuser password is not specified.
       You must specify POSTGRES_PASSWORD to a non-empty value for the
       superuser. For example, "-e POSTGRES_PASSWORD=password" on "docker run".
```

- L'application démarre mais se comporte mal : mauvaise base, mauvais mode (`development` en production), erreur d'authentification…
- `KeyError: 'DB_HOST'`, `undefined variable`, `password authentication failed for user "app"`.

#### Diagnostic : quelles variables le conteneur a-t-il **réellement** ?

```bash
docker exec app env | sort                                 # Dans le conteneur en fonctionnement
docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' app    # Même pour un conteneur arrêté
docker compose config                                      # Valeurs après interpolation (Compose)
docker compose config --environment                        # Variables utilisées pour l'interpolation
```

> ⚠️ Ces commandes affichent les **mots de passe en clair** : ne publiez pas leur sortie.

#### Causes et solutions

| Cause | Exemple | Solution |
|---|---|---|
| Variable **absente** | Oubli de `-e`, fichier `.env` absent | La définir ; en Compose, rendre les variables critiques obligatoires : `${VAR:?message}` |
| **Faute de frappe** dans le nom | `POSTGRES_PASWORD` | Comparer avec la documentation de l'image |
| **Guillemets** conservés dans la valeur | `--env-file` avec `MDP="secret"` → la valeur contient les guillemets (chapitre 4) | Pas de guillemets dans un fichier pour `docker run --env-file` (Compose, lui, les interprète) |
| **Espaces** parasites | `-e "PORT= 8080"` → valeur `" 8080"` | Supprimer les espaces |
| Le fichier `.env` de Compose **n'est pas transmis** au conteneur | Variable dans `.env` mais absente du conteneur | La citer dans `environment:` (`DB_HOST: ${DB_HOST}`) ou `env_file:` (chapitre 8) |
| Variable du **shell** prioritaire sur `.env` | Une ancienne valeur exportée dans la session | `docker compose config --environment`, `unset VAR` |
| Variable modifiée mais conteneur **pas recréé** | `docker compose restart` après modification | `docker compose up -d` (recrée le conteneur) ; avec `docker run`, supprimer et recréer |
| Variable lue **seulement à l'initialisation** | Changer `POSTGRES_PASSWORD` sur un volume existant : sans effet | Changer le mot de passe **dans** la base (`ALTER USER app PASSWORD '…';`), puis mettre à jour la variable |

#### Le cas des variables d'initialisation

Les images de bases de données (`postgres`, `mysql`, `mariadb`, `mongo`…) n'utilisent `POSTGRES_PASSWORD`, `POSTGRES_USER`, `POSTGRES_DB` **qu'à la première initialisation**, quand le répertoire de données est **vide**. Ensuite, elles sont **ignorées** :

```bash
docker logs db | head -n 1
# PostgreSQL Database directory appears to contain a database; Skipping initialization
```

Conséquence classique : on change le mot de passe dans `.env`, on recrée les conteneurs, et l'application n'arrive plus à se connecter (`password authentication failed`), car la base a gardé l'**ancien** mot de passe.

```bash
# Changer le mot de passe dans la base, avec l'ancien accès
docker compose exec db psql -U app -d appdb -c "ALTER USER app PASSWORD 'NouveauMotDePasse';"
# Puis mettre à jour POSTGRES_PASSWORD dans .env et recréer l'application
docker compose up -d
```

> ⚠️ En environnement de **test** seulement, on peut repartir de zéro en supprimant le volume (`docker compose down -v`) : toutes les données sont alors perdues.

---

## 9.3. Nettoyage des ressources inutilisées

Docker ne supprime **jamais** automatiquement les images, les conteneurs arrêtés, les volumes ou le cache de build. Sans entretien, `/var/lib/docker` grossit jusqu'à remplir le disque.

### 9.3.1. `docker system df`

`docker system df` affiche l'espace occupé par chaque type d'objet, et ce qui peut être **récupéré** :

```bash
docker system df
```

```
TYPE            TOTAL     ACTIVE    SIZE      RECLAIMABLE
Images          71        14        120.1GB   40.1GB (33%)
Containers      22        0         3.493GB   3.493GB (100%)
Local Volumes   54        8         3.255GB   1.897GB (58%)
Build Cache     377       0         30.49GB   9.383GB
```

| Colonne | Signification |
|---|---|
| `TOTAL` | Nombre d'objets |
| `ACTIVE` | Objets utilisés par au moins un conteneur (en cours d'exécution ou non, selon le type) |
| `SIZE` | Espace occupé |
| `RECLAIMABLE` | Espace libérable en supprimant les objets **inutilisés** |

Cet exemple réel montre une machine de développement typique : 40 Go d'images inutilisées, 22 conteneurs tous arrêtés, une cinquantaine de volumes dont la plupart orphelins, et 30 Go de cache de construction.

```bash
docker system df -v          # Détail : chaque image, conteneur, volume et entrée de cache
```

```
Images space usage:

REPOSITORY   TAG      IMAGE ID       CREATED        SIZE      SHARED SIZE   UNIQUE SIZE   CONTAINERS
…
Local Volumes space usage:

VOLUME NAME          LINKS     SIZE
compteur_pgdata      1         47.3MB
3f2a…(anonyme)       0         112MB
…
```

| Colonne (images) | Signification |
|---|---|
| `SHARED SIZE` | Couches partagées avec d'autres images (non libérées si l'on supprime cette image seule) |
| `UNIQUE SIZE` | Espace réellement libéré par la suppression de cette image |
| `LINKS` (volumes) | Nombre de conteneurs qui utilisent le volume (0 = orphelin) |

---

### 9.3.2. `docker system prune` et prune par type de ressource

#### Les commandes `prune`

| Commande | Supprime | Risque |
|---|---|---|
| `docker container prune` | Tous les conteneurs **arrêtés** | Perte de leurs logs et de leur couche en écriture |
| `docker image prune` | Les images ***dangling*** (sans nom) | Faible |
| `docker image prune -a` | **Toutes** les images utilisées par **aucun** conteneur | Il faudra les retélécharger ou les reconstruire |
| `docker volume prune` | Les volumes **anonymes** inutilisés | Perte de leurs données |
| `docker volume prune -a` | **Tous** les volumes inutilisés, **nommés compris** | ⚠️ **Perte de données** (bases arrêtées…) |
| `docker network prune` | Les réseaux personnalisés inutilisés | Faible |
| `docker builder prune` | Le cache de build inutilisé | Constructions suivantes plus lentes |
| `docker builder prune -a` | Tout le cache de build | Idem |
| `docker system prune` | Conteneurs arrêtés + réseaux inutilisés + images *dangling* + cache de build inutilisé | Modéré |
| `docker system prune -a` | … + **toutes** les images inutilisées | Retéléchargements |
| `docker system prune --volumes` | … + les volumes **anonymes** inutilisés | Perte des données des volumes anonymes |

```bash
docker system prune
```

```
WARNING! This will remove:
  - all stopped containers
  - all networks not used by at least one container
  - all dangling images
  - unused build cache

Are you sure you want to continue? [y/N]
```

> 📌 **Ce qui a changé avec Docker 23** : jusqu'à Docker 22, `docker volume prune` (et `docker system prune --volumes`) supprimait **tous** les volumes inutilisés, nommés compris. Depuis Docker 23, ces commandes ne suppriment que les volumes **anonymes** ; il faut `-a` pour inclure les volumes nommés. Sur une machine ancienne, vérifiez la version avant de lancer un `prune` !

> ⚠️ **« Inutilisé » ne veut pas dire « inutile ».** Un volume nommé dont le conteneur a été supprimé (par `docker compose down` sans `-v`, par exemple) est **inutilisé** au sens de Docker, mais contient peut-être la base de données de production. De même, une image inutilisée peut être celle du retour arrière prévu demain. Lisez toujours la liste avant de confirmer, et **n'utilisez jamais `-f` (sans confirmation) avec `-a` ou `--volumes` sur un serveur sans savoir exactement ce qui sera supprimé.**

#### Nettoyer de façon ciblée

```bash
docker image prune -a --filter until=168h             # Images inutilisées créées il y a plus de 7 jours
docker container prune --filter until=24h             # Conteneurs arrêtés depuis plus de 24 heures
docker system prune --filter label=env=test           # Objets portant un label précis
docker builder prune --reserved-space 10GB            # Conserver 10 Go de cache, supprimer le reste
docker compose down --rmi local -v                    # Tout ce qui appartient à UN projet (⚠️ volumes)
```

> 💡 Les labels (chapitre 6, `-l`, `labels:` dans Compose) permettent de cibler précisément les nettoyages : `--filter label=projet=formation`, `--filter label!=conserver`.

#### Avant de supprimer : vérifier

```bash
docker ps -a --filter status=exited                        # Conteneurs qui seraient supprimés
docker images --filter dangling=true                       # Images dangling
docker volume ls --filter dangling=true                    # Volumes orphelins (nommés et anonymes)
docker network ls --filter dangling=true                   # Réseaux inutilisés
```

#### Automatiser le nettoyage

Sur un serveur de build ou une machine de CI, un nettoyage régulier évite la saturation du disque. Exemple de tâche planifiée raisonnable (ni volumes, ni images récentes) :

```bash
# /etc/cron.d/docker-nettoyage — tous les dimanches à 3 h
0 3 * * 0  root  docker system prune -f --filter until=168h && docker builder prune -f --filter until=168h
```

> ⚠️ N'automatisez **jamais** la suppression des volumes (`volume prune -a`, `--volumes`) sur un serveur qui héberge des données.

#### Les autres sources d'occupation du disque

| Source | Diagnostic | Solution |
|---|---|---|
| **Fichiers de logs** | `sudo du -h /var/lib/docker/containers/*/*-json.log` | Rotation (`log-opts`, `logging:`) puis recréation des conteneurs |
| **Couche en écriture** des conteneurs (fichiers temporaires, caches écrits dans le conteneur) | `docker ps -as` | Écrire les données dans des volumes ou un `tmpfs` ; recréer le conteneur |
| **Volumes** de données qui grossissent | `docker system df -v` | Purge applicative, archivage, disque plus grand |
| **Partition trop petite** pour `/var/lib/docker` | `df -h /var/lib/docker` | Déplacer `data-root` sur un disque dédié (chapitre 3) |

---

## Aide-mémoire du diagnostic

| Symptôme | Premières commandes | Section |
|---|---|---|
| Le conteneur n'apparaît pas dans `docker ps` | `docker ps -a`, `docker logs`, `docker inspect` (`ExitCode`, `OOMKilled`) | 9.2.1 |
| `Restarting` | `docker logs`, `RestartCount`, `docker events`, `docker update --restart no` | 9.2.2 |
| `Up (unhealthy)` | `docker inspect -f '{{json .State.Health}}'` | 9.2.2 |
| Code 125 / état `Created` | Message de `docker run` / `docker compose up` | 9.2.3, 9.2.5 |
| `port is already allocated` / `address already in use` | `docker ps --filter publish=PORT`, `sudo ss -tlnp` | 9.2.3 |
| `Permission denied` | `docker exec <conteneur> id`, `ls -ln` des deux côtés | 9.2.4 |
| `Read-only file system`, `Operation not permitted` | `read_only`, `cap_drop`, montage `:ro` | 9.2.4 |
| Données perdues | `docker inspect` (`Mounts`), chemin des données de l'image | 9.2.5 |
| `not a directory: Are you trying to mount a directory onto a file` | `ls -ld` de la source sur l'hôte | 9.2.5 |
| `bad address`, `could not translate host name` | Réseaux des deux conteneurs, nom utilisé | 9.2.6 |
| `Connection refused` | Service démarré ? Port interne ? `localhost` ? | 9.2.6 |
| `Connection reset by peer` sur un port publié | Écoute sur `127.0.0.1` dans le conteneur | 9.2.6 |
| `pull access denied`, `not found`, `429` | Nom, tag, `docker login`, limite de Docker Hub | 9.2.7 |
| `exec format error` | Architecture de l'image / de la machine | 9.2.7 |
| Variable manquante ou ignorée | `docker exec <conteneur> env`, `docker compose config` | 9.2.8 |
| Disque plein | `df -h`, `docker system df -v`, logs | 9.1.4, 9.3 |

---

## Résumé

- Une **démarche méthodique** : état (`ps -a`) → logs → `inspect` → `events` → intérieur (`exec`) → ressources (`stats`, `df`). Ne pas supprimer un conteneur en panne avant d'avoir lu ses logs et son état.
- Les **codes de sortie** orientent le diagnostic : 0 (rien à faire / processus en arrière-plan), 1 (application), 125 (Docker), 126/127 (commande), 137 (SIGKILL, souvent OOM).
- Un conteneur arrêté se diagnostique avec `docker logs`, `docker inspect`, `docker cp`, `docker run --entrypoint sh` et `docker compose run --rm --entrypoint sh`. Les images sans outils se diagnostiquent avec un **conteneur de débogage** (`--network container:…`) ou `nsenter`.
- **S'arrête immédiatement** : le processus principal s'est terminé (pas de commande, passage en arrière-plan, erreur de l'application).
- **Redémarre en boucle** : un conteneur qui s'arrête + une politique de redémarrage ; `docker update --restart no` pour l'examiner. Un conteneur `unhealthy` n'est **pas** redémarré hors Swarm.
- **Port déjà utilisé** : `port is already allocated` (conteneur) ou `address already in use` (hôte) ; le port de l'**hôte** doit être libre.
- **Permissions** : UID partagés entre l'hôte et le conteneur ; aligner propriétaire et utilisateur (`chown`, `-u`, `user:`), ajouter un `tmpfs` avec `read_only`, `:Z` avec SELinux.
- **Volumes** : mauvais chemin (données perdues), bind mount qui masque l'image, fichier inexistant transformé en répertoire, volume non déclaré en Compose. Sauvegarder avant toute suppression.
- **Réseau** : `localhost` ≠ autres conteneurs, même réseau nécessaire pour la résolution par nom, écoute sur `0.0.0.0` dans le conteneur, publication et pare-feu.
- **Image introuvable** : nom, tag, authentification, architecture, limite de Docker Hub (messages reformulés par containerd depuis Docker 29).
- **Variables** : vérifier les valeurs **réelles** (`exec env`, `inspect`, `compose config`) ; les variables d'initialisation des bases ne servent qu'au premier démarrage.
- **Nettoyage** : `docker system df` pour mesurer, `prune` par type pour nettoyer ; `-a` et les volumes avec la plus grande prudence. Configurer la rotation des logs.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Boucle de redémarrage** | Conteneur qui s'arrête et est relancé sans fin par sa politique de redémarrage (état `Restarting`). |
| **Conteneur de débogage** | Conteneur temporaire contenant des outils de diagnostic, lancé dans les namespaces d'un autre conteneur. |
| **Dangling** | Objet orphelin : image sans nom, volume ou réseau utilisé par aucun conteneur. |
| **`docker commit`** | Création d'une image à partir de l'état d'un conteneur, utile pour examiner un conteneur arrêté. |
| **`nicolaka/netshoot`** | Image communautaire regroupant des outils de diagnostic réseau. |
| **OOM** (*Out Of Memory*) | Manque de mémoire ; le noyau tue alors un processus (code 137, `OOMKilled=true`). |
| **Prune** | Suppression en masse des objets inutilisés d'un type donné. |
| **Rotation des logs** | Limitation de la taille des fichiers de logs, en supprimant les plus anciens. |
| **SELinux** | Contrôle d'accès obligatoire des distributions Red Hat ; exige les options `:z` / `:Z` sur les bind mounts. |
| **UID / GID** | Identifiants numériques d'utilisateur et de groupe, partagés entre l'hôte et les conteneurs sans *user namespace*. |

---

## Travaux pratiques

> Prérequis : Docker et Compose, `curl`, un accès `sudo` pour quelques questions, un répertoire `~/tp9`. Ces TP sont des **scénarios de panne** : pour chacun, **diagnostiquez avant de corriger**, en notant les commandes utilisées et l'indice qui vous a mis sur la voie.
>
> Solutions : [Exercices/09_ResolutionDesIncidents.md](Exercices/09_ResolutionDesIncidents.md)

### TP 1 — La boîte à outils

Lancez l'application « compteur » du chapitre 8 (ou un projet avec au moins deux services).

1. Affichez l'état de tous les conteneurs du projet, puis les 10 dernières lignes de logs de chaque service.
2. Pour la base de données, affichez avec `docker inspect` : état, date de démarrage, nombre de redémarrages, montages et réseaux.
3. Affichez les processus de chaque service, depuis l'hôte, sans entrer dans les conteneurs. Quel est le PID 1 de chacun ?
4. Mesurez la consommation CPU, mémoire et le nombre de processus de chaque conteneur.
5. Depuis un conteneur de débogage `nicolaka/netshoot` partageant le réseau du service web, listez les ports en écoute et résolvez le nom de la base.
6. Affichez la taille du fichier de logs de chaque conteneur et l'espace occupé par Docker.

### TP 2 — Des conteneurs qui s'arrêtent

Lancez les conteneurs suivants, constatez qu'ils s'arrêtent, trouvez la cause et corrigez :

```bash
docker run -d --name tp2-a alpine:3.22
docker run -d --name tp2-b nginx:1.27-alpine nginx
docker run -d --name tp2-c python:3.13-alpine python -c "import requests; print('ok')"
docker run -d --name tp2-d alpine:3.22 /app/demarrer.sh
```

1. Pour chacun : état, code de sortie, logs. Classez-les entre « l'application a échoué » et « l'application n'avait rien à faire ».
2. Corrigez `tp2-b` pour qu'il reste en fonctionnement.
3. Corrigez `tp2-c` sans modifier l'image `python` d'origine (deux méthodes : à la volée, puis avec un Dockerfile).
4. Pour `tp2-d`, tentez `docker exec`. Que se passe-t-il ? Examinez l'image avec un shell. Que manque-t-il ?
5. Nettoyez.

### TP 3 — Un service qui redémarre en boucle

Dans `~/tp9/tp3`, utilisez ce fichier :

```yaml
services:
  api:
    image: python:3.13-alpine
    command: ["python", "-c", "import os, sys; print('Démarrage, port =', os.environ['API_PORT']); sys.exit(0)"]
    restart: always

  gourmand:
    image: alpine:3.22
    command: ["sh", "-c", "echo 'Chargement des données…'; tail /dev/zero"]
    mem_limit: 32m
    memswap_limit: 32m
    restart: on-failure:3
```

1. Démarrez le projet et observez l'état des services pendant 20 secondes.
2. Diagnostiquez `api` : logs, nombre de redémarrages, code de sortie. Combien de problèmes y a-t-il ?
3. Diagnostiquez `gourmand` : quel est le code de sortie ? Prouvez la cause de deux façons différentes.
4. Arrêtez la boucle de `api` **sans supprimer** le conteneur, puis corrigez le fichier.
5. Ajoutez à un service un `healthcheck` qui échoue toujours, avec `restart: always`. Le conteneur est-il redémarré ? Expliquez.
6. Nettoyez.

### TP 4 — Ports et réseau

1. Lancez sur l'hôte `python3 -m http.server 18080`, puis tentez de lancer un conteneur `nginx` publié sur le port 18080. Identifiez le processus qui occupe le port et corrigez.
2. Lancez deux conteneurs publiant tous deux le port 18081. Comparez le message d'erreur avec celui de la question 1. Dans quel état est le second conteneur ?
3. Lancez `docker run -d --name tp4-api -p 127.0.0.1:18082:8000 python:3.13-alpine python -m http.server 8000 --bind 127.0.0.1`. Testez avec `curl`, diagnostiquez et corrigez.
4. Dans `~/tp9/tp4`, créez un projet Compose avec un service `db` (`postgres:17`) et un service `client` (`postgres:17`, commande `sleep infinity`) configuré avec `PGHOST=localhost`. Depuis `client`, `psql` échoue. Diagnostiquez et corrigez.
5. Placez maintenant `db` sur un réseau `back` et `client` sur un réseau `front`. Quel est le message d'erreur ? Corrigez sans fusionner les réseaux.
6. Nettoyez.

### TP 5 — Permissions et volumes

1. Créez `~/tp9/data`. Lancez un conteneur `alpine` avec `-u 10001:10001` qui écrit dans ce répertoire monté sur `/data`. Diagnostiquez l'erreur et proposez deux corrections.
2. Lancez un conteneur **root** qui crée un fichier dans `~/tp9/data`. Pouvez-vous le supprimer sans `sudo` ? Comment éviter le problème ?
3. Lancez nginx avec `-v ~/tp9/nginx.conf:/etc/nginx/nginx.conf:ro` alors que le fichier n'existe pas. Lisez l'erreur, constatez ce que Docker a créé, puis corrigez proprement avec la syntaxe qui empêche ce piège.
4. Lancez PostgreSQL avec un volume monté sur `/var/lib/postgres/data` (faute de frappe). Créez une table, recréez le conteneur : la table existe-t-elle ? Où étaient les données ? Corrigez.
5. Écrivez un fichier Compose qui utilise un volume `donees` dans un service mais déclare `donnees`. Lisez l'erreur.
6. Lancez un conteneur avec `--read-only` qui doit écrire dans `/tmp`. Corrigez en ligne de commande puis en Compose.
7. Nettoyez (attention aux fichiers appartenant à root).

### TP 6 — Images et variables

1. Lancez `docker run ngnix`, puis `docker run nginx:9.99`. Lisez les deux messages : quelle est la différence ?
2. Lancez `docker run --rm --platform linux/arm64 alpine:3.22 uname -m` (sur une machine `amd64`). Expliquez l'erreur.
3. Lancez `postgres:17` sans aucune variable. Lisez les logs et corrigez.
4. Avec Compose, déployez `db` (PostgreSQL, volume `pgdata`) et `client` qui se connecte avec `PGPASSWORD=${POSTGRES_PASSWORD}`. Vérifiez la connexion. Changez ensuite `POSTGRES_PASSWORD` dans `.env` et faites `docker compose up -d`. Que se passe-t-il ? Corrigez **sans perdre les données**.
5. Créez un fichier `app.env` contenant `MODE="production"` et `PORT= 8080`. Lancez un conteneur avec `--env-file app.env` qui affiche `[$MODE]` et `[$PORT]`. Expliquez et corrigez.
6. Nettoyez.

### TP 7 — Nettoyage

> ⚠️ Faites ce TP sur une **machine de formation**, pas sur un poste ou un serveur contenant des données utiles.

1. Relevez la sortie de `docker system df`.
2. Créez volontairement des déchets : 5 conteneurs arrêtés, 3 images construites successivement avec le même tag, un volume anonyme, un volume nommé orphelin, un réseau inutilisé, du cache de build.
3. Pour chaque type d'objet, **listez** ce qui serait supprimé, puis supprimez-le avec la commande `prune` adaptée. Le volume nommé est-il supprimé par `docker volume prune` ? Par `docker system prune --volumes` ?
4. Lancez un conteneur qui écrit beaucoup de logs pendant 30 secondes, mesurez la taille de son fichier de logs, puis recréez-le avec une rotation (`--log-opt`) et comparez.
5. Relevez à nouveau `docker system df` et comparez.

---

➡️ **Chapitre suivant** : [10. Introduction à Docker Swarm](10_IntroductionADockerSwarm.md)
