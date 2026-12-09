# Exercice 1 — Sondage : de Compose à Swarm

Notions travaillées : **cluster** (managers, workers, labels), **images dans un cluster** (registry), passage d'un `compose.yaml` de développement à un **`stack.yaml`** de production, **réseaux overlay**, **routing mesh**, **secrets**, **configs**, options **ignorées** par Swarm, **dépendances** entre services.

> Prérequis : voir le [README](README.md). Application : dossier `sondage/`, copié dans `~/sondage` sur `manager1`.

## Le scénario

L'équipe de développement livre le sondage avec son `compose.yaml` : il fonctionne sur un poste. Il faut maintenant le faire tourner sur le cluster de production (3 nœuds), avec 3 répliques de l'application, sans mot de passe en clair et sans dépendre d'une machine en particulier pour l'application.

---

## Partie 1 — Le cluster

1. Initialisez le cluster sur `manager1` (adresse `192.168.56.111`), puis faites rejoindre `worker1` et `worker2` comme **workers**. Vérifiez avec `docker node ls`.
2. Redis gardera ses données dans un volume **local** : il doit toujours tourner sur la même machine. Posez le label **`sondage.redis=oui`** sur `worker1` et vérifiez-le :

   ```bash
   docker node inspect worker1 --format '{{json .Spec.Labels}}'
   ```

   (Q) Pourquoi un label de **nœud** (`docker node update`) plutôt qu'un label du moteur (`daemon.json`) ?

---

## Partie 2 — Une image, trois machines

1. Construisez l'image **`sondage:1.0.0`** sur `manager1` (argument de build `APP_VERSION=1.0.0`), puis créez un service de test **avec cette image locale** :

   ```bash
   docker service create --name essai --replicas 3 sondage:1.0.0
   docker service ps essai
   ```

   (Q) Quel avertissement affiche `docker service create` ? Où les tâches tournent-elles finalement, et pourquoi ? Quelle erreur voit-on dans `docker service ps essai --no-trunc` ? Supprimez le service.

2. Un cluster a besoin d'un **registry** que tous les nœuds peuvent joindre. Déployez-le **dans le cluster** :
   - un service `registry` (image `registry:3`), publié sur le port **5000** ;
   - ses données dans un volume nommé `registry-data` ;
   - placé sur un **manager**.

   (Q) Pourquoi le contraindre à un nœud précis ?

3. Donnez à l'image le tag **`localhost:5000/sondage:1.0.0`** et poussez-la. Puis, **sur `worker2`** :

   ```bash
   docker pull localhost:5000/sondage:1.0.0
   ```

   (Q) Le registry ne tourne pas sur `worker2` : pourquoi `localhost:5000` y fonctionne-t-il ? Pourquoi Docker accepte-t-il ce registry **sans TLS** ? Quelle adresse ne fonctionnerait pas sans configuration supplémentaire ?

---

## Partie 3 — Le `stack.yaml`

1. **Essai naïf** : déployez le `compose.yaml` de développement tel quel :

   ```bash
   docker stack deploy -c compose.yaml essai
   docker stack services essai
   ```

   (Q) Quels messages affiche `docker stack deploy` ? Quelles options du fichier sont ignorées ? La stack est-elle déployée ?

   Ajoutez `image: localhost:5000/sondage:1.0.0` au service `app` et redéployez. (Q) Combien de répliques ? Le `depends_on` est-il signalé ? Où lit-on maintenant le mot de passe Redis (`docker service inspect essai_app`) ? Supprimez la stack.

2. Écrivez **`stack.yaml`** :

   | Service | Exigences |
   |---------|-----------|
   | `app` | image `localhost:5000/sondage:1.0.0` ; **3 répliques** ; port 8000 publié ; mot de passe Redis lu dans un **secret** (variable `REDIS_PASSWORD_FILE`) ; question et choix fournis par une **config** montée sur `/etc/sondage/sondage.json` ; réseau `donnees` |
   | `redis` | image `redis:8-alpine` ; **1 réplique** sur le nœud `sondage.redis=oui` ; mot de passe lu dans le **même secret** ; persistance `appendonly` dans le volume `redis-data` ; réseau `donnees` ; **aucun port publié** |

   | Objet | Exigences |
   |-------|-----------|
   | Réseau `donnees` | overlay, **interne** (pas de sortie vers Internet) |
   | Secret `redis_password` | créé **avant** le déploiement, hors du fichier : `openssl rand -hex 16 \| docker secret create sondage_redis_password_v1 -` |
   | Config `sondage` | créée **par la stack** depuis `sondage.json`, nommée **`sondage_config_v1`** |

   > 💡 Redis n'a pas de convention `_FILE` : il faut lire le secret dans la commande de démarrage (`sh -c '... --requirepass "$(cat /run/secrets/...)"'`). Attention au `$` dans un fichier Compose.

3. Déployez la stack **`sondage`**, puis observez :

   ```bash
   docker stack services sondage
   docker stack ps sondage
   docker network ls --filter name=sondage
   ```

   (Q) Combien de réseaux la stack a-t-elle créés ? Où tourne `redis` ? Sur quels nœuds le réseau `sondage_donnees` existe-t-il (`docker network ls` sur chaque nœud) ?

4. Testez **depuis chacune des trois adresses** :

   ```bash
   for ip in 192.168.56.111 192.168.56.112 192.168.56.113; do
     curl -s $ip:8000/api/info | jq -c '{hostname, version, redis}'
   done
   for i in $(seq 6); do
     curl -s -X POST 192.168.56.112:8000/api/votes -H 'Content-Type: application/json' -d '{"choix": "Docker Swarm"}'; echo
   done
   curl -s 192.168.56.113:8000/api/resultats | jq
   ```

   (Q) Quel conteneur répond ? Pourquoi les votes reçus par des conteneurs différents s'additionnent-ils ? Ouvrez aussi `http://192.168.56.111:8000` dans un navigateur.

---

## Partie 4 — Secrets et configs

1. Dans un conteneur `app` (sur le nœud qui l'exécute : `docker ps`, puis `docker exec`) :

   ```bash
   docker exec <conteneur> sh -c 'ls -l /run/secrets /etc/sondage; mount | grep -E "secrets|sondage"'
   ```

   (Q) Quel type de système de fichiers porte le secret ? Avec quels droits ? Et la config ?

2. Cherchez le mot de passe dans `docker secret inspect`, `docker service inspect sondage_redis` et `docker inspect` du conteneur Redis. (Q) Le trouvez-vous ? Qui peut malgré tout le lire ?
3. Sur le nœud de Redis : `ps -eo user,args | grep [r]edis-server`. (Q) Le mot de passe apparaît-il dans la ligne de commande ? **Sous quel utilisateur** Redis tourne-t-il ? Comparez avec un conteneur lancé par le `compose.yaml` de développement, lisez `/usr/local/bin/docker-entrypoint.sh` de l'image, et corrigez la commande de votre stack.
4. Changez la question dans `sondage.json` et redéployez **sans changer le nom de la config**. (Q) Quelle erreur obtenez-vous ? Pourquoi Swarm refuse-t-il de modifier une config ?
5. Faites-le correctement : nouvelle config **`sondage_config_v2`**, redéploiement, puis :

   ```bash
   docker service ps sondage_app
   curl -s 192.168.56.111:8000/api/sondage | jq
   docker config ls
   ```

   (Q) Que se passe-t-il pour les tâches `app` ? Et pour `redis` ? Peut-on supprimer `sondage_config_v1` ?

---

## Partie 5 — Les dépendances

Le `depends_on` du fichier de développement n'existe plus en Swarm.

1. Arrêtez Redis (`docker service scale sondage_redis=0`), puis :

   ```bash
   curl -s 192.168.56.111:8000/api/info | jq -c '{hostname, redis}'
   curl -s -X POST 192.168.56.111:8000/api/votes -H 'Content-Type: application/json' -d '{"choix": "Nomad"}'
   docker service ps sondage_app
   ```

   (Q) L'application répond-elle ? Ses conteneurs sont-ils remplacés ? Pourquoi le contrôle `/health` ne teste-t-il **pas** Redis ? Que se passerait-il s'il le faisait ?

2. Relancez Redis. (Q) Les votes sont-ils toujours là ? Faut-il redémarrer `app` ?
3. (Q) Pourquoi une application destinée à un orchestrateur doit-elle supporter l'absence temporaire de ses dépendances, au lieu de compter sur un ordre de démarrage ?

---

## Bonus

- Chiffrez le réseau `donnees` (`driver_opts: encrypted: "true"`). Que faut-il faire pour l'appliquer à une stack déjà déployée ?
- Remplacez la lecture du secret dans la commande Redis par un **fichier de configuration** Redis passé en secret (`requirepass ...` dans un fichier `redis.conf`) : le mot de passe disparaît de `ps`.
- Publiez le port 8000 en mode **`host`** au lieu du routing mesh. Que change-t-il pour l'accès par `192.168.56.112:8000` ?

> ⚠️ **Ne nettoyez pas** : l'exercice 2 part de la stack `sondage`, du registry et du cluster.
