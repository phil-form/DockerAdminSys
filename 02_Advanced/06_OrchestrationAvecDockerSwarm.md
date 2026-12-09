# Chapitre 6 — Orchestration avec Docker Swarm

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - créer, inspecter et modifier des **services**, et décrire une application entière dans une **stack** (`docker stack deploy`) avec sa section `deploy` ;
> - choisir entre mode **répliqué** et mode **global**, et mettre à l'échelle ;
> - régler une **mise à jour progressive** (parallélisme, délai, ordre, surveillance) et mesurer son effet sur la disponibilité ;
> - réagir aux **échecs** de mise à jour : pause, poursuite, **retour arrière** manuel ou automatique ;
> - définir des **contrôles de santé** et comprendre leur rôle dans le déploiement ;
> - maîtriser le **placement** des tâches : contraintes, préférences, nombre maximal par nœud, **réservations** et **limites** de ressources.

> 💡 Prérequis : partie 1, chapitre 10 (premiers services, routing mesh, `update`, `rollback`) ; partie 2, chapitres 1 (limites de ressources, `restart_policy`), 2 (`HEALTHCHECK`) et 5 (cluster, labels de nœud). Le laboratoire est un cluster de trois nœuds : `manager1` manager, `worker1` et `worker2` workers. Les fichiers sont dans `~/demos/avance/06/` sur chaque VM.

---

## Sommaire

- [L'application de démonstration](#lapplication-de-démonstration)
- [6.1. Services et stacks](#61-services-et-stacks)
  - [6.1.1. `docker service create`, `ls`, `ps`, `inspect`](#611-docker-service-create-ls-ps-inspect)
  - [6.1.2. Déployer une stack (`docker stack deploy`)](#612-déployer-une-stack-docker-stack-deploy)
  - [6.1.3. Section `deploy` du `compose.yml`](#613-section-deploy-du-composeyml)
- [6.2. Scaling](#62-scaling)
  - [6.2.1. Mode répliqué vs mode global](#621-mode-répliqué-vs-mode-global)
  - [6.2.2. `docker service scale`](#622-docker-service-scale)
- [6.3. Rolling updates](#63-rolling-updates)
  - [6.3.1. Configuration (`update_config` : parallelism, delay, order)](#631-configuration-update_config--parallelism-delay-order)
  - [6.3.2. Gestion des échecs de mise à jour](#632-gestion-des-échecs-de-mise-à-jour)
- [6.4. Rollback](#64-rollback)
  - [6.4.1. Rollback manuel](#641-rollback-manuel)
  - [6.4.2. Rollback automatique (`rollback_config`)](#642-rollback-automatique-rollback_config)
- [6.5. Health checks](#65-health-checks)
  - [6.5.1. Définition d'un health check](#651-définition-dun-health-check)
  - [6.5.2. Impact sur le déploiement et les mises à jour](#652-impact-sur-le-déploiement-et-les-mises-à-jour)
- [6.6. Répartition des services](#66-répartition-des-services)
  - [6.6.1. Contraintes de placement](#661-contraintes-de-placement)
  - [6.6.2. Préférences de placement](#662-préférences-de-placement)
  - [6.6.3. Réservations et limites de ressources](#663-réservations-et-limites-de-ressources)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## L'application de démonstration

Pour observer des mises à jour, il faut **plusieurs versions** d'une application, dont certaines défectueuses. Le provisionnement construit sur **chaque nœud** (script `~/demos/avance/06/construire.sh`) quatre versions de l'image `formation/web`, un nginx qui répond `web v<N> sur <conteneur>` et expose `/health` :

| Image | Comportement | Sert à montrer |
|---|---|---|
| `formation/web:1` | Version saine, démarre aussitôt | Point de départ |
| `formation/web:2` | Saine, mais met **5 secondes** à démarrer | Ordre des mises à jour, rôle du contrôle de santé |
| `formation/web:3` | Démarre, mais `/health` renvoie **500** : conteneur `unhealthy` | Échec détecté par le contrôle de santé |
| `formation/web:4` | S'arrête aussitôt (**code 1**) | Échec au démarrage |

L'image définit un contrôle de santé (`HEALTHCHECK` : `wget` sur `/health` toutes les 5 secondes, 2 essais, période de démarrage de 10 secondes, vérifiée chaque seconde).

Le script `~/demos/avance/06/charge.sh [durée]` interroge le service 5 fois par seconde et résume chaque seconde les versions servies et les erreurs :

```
09:22:31 v2×5
09:22:32 v1×2 v2×2
09:22:33 v1×4 v2×1
```

> ⚠️ **Images locales et registry.** Ces images n'existent que dans le stockage local de chaque nœud. Swarm le signale à chaque création ou mise à jour :
>
> ```
> image formation/web:1 could not be accessed on a registry to record
> its digest. Each node will access formation/web:1 independently,
> possibly leading to different nodes running different
> versions of the image.
> ```
>
> Cela fonctionne ici parce que chaque nœud a construit la même image. En production, les images viennent d'un **registry** (chapitre 3) : Swarm enregistre leur **empreinte** (`@sha256:…`) et tous les nœuds exécutent exactement la même image.

---

## 6.1. Services et stacks

### 6.1.1. `docker service create`, `ls`, `ps`, `inspect`

Un **service** est la description d'un état désiré : une image, un nombre de répliques, des ports, des réseaux, une politique de mise à jour… L'orchestrateur crée des **tâches** (une tâche = un conteneur sur un nœud) pour atteindre cet état, et le maintient (partie 1, chapitre 10).

```bash
docker service create --name web --replicas 3 -p 8080:80 formation/web:1
```

```
jb594map1xinld70au7y9yg43
overall progress: 0 out of 3 tasks
1/3:
2/3:
3/3:
overall progress: 0 out of 3 tasks
...
overall progress: 3 out of 3 tasks
verify: Waiting 5 seconds to verify that tasks are stable...
...
verify: Service jb594map1xinld70au7y9yg43 converged
```

Par défaut, la commande **attend** que le service converge : toutes les tâches en cours, puis 5 secondes de stabilité. `--detach` (`-d`) rend la main aussitôt.

> 💡 La progression reste à `0 out of 3` pendant 2 à 3 secondes alors que les conteneurs tournent déjà : une tâche dont l'image a un contrôle de santé n'est comptée comme **en cours** (`running`) qu'une fois **saine** ([6.5.2](#652-impact-sur-le-déploiement-et-les-mises-à-jour)).

#### Les commandes de consultation

```bash
docker service ls
docker service ps web
```

```
ID             NAME      MODE         REPLICAS   IMAGE             PORTS
jb594map1xin   web       replicated   3/3        formation/web:1   *:8080->80/tcp
ID             NAME      IMAGE             NODE       DESIRED STATE   CURRENT STATE           ERROR     PORTS
ju6317ksllka   web.1     formation/web:1   worker2    Running         Running 5 seconds ago
8e95tobetoc4   web.2     formation/web:1   manager1   Running         Running 5 seconds ago
wh1gh4n5h9j8   web.3     formation/web:1   worker1    Running         Running 5 seconds ago
```

| Commande | Rôle | Options utiles |
|---|---|---|
| `docker service ls` | Services, mode, répliques (en cours / désirées) | `--filter name=…`, `--format` |
| `docker service ps <svc>` | Tâches : nœud, état désiré, état courant, **erreur** ; historique des anciennes tâches | `--filter desired-state=running`, `--no-trunc` (erreur complète), `--format` |
| `docker service inspect <svc>` | Spécification complète (JSON) ; `--pretty` pour un résumé | `--format '{{…}}'` |
| `docker service logs <svc>` | Journaux de toutes les tâches, préfixés par tâche et nœud | `-f`, `--since`, `--tail` |
| `docker service update` | Modifier la spécification (déclenche une mise à jour progressive) | `--image`, `--env-add`, `--force`… |
| `docker service rollback` | Revenir à la spécification précédente | |
| `docker service rm` | Supprimer le service et ses tâches | |

```bash
docker service inspect --pretty web
```

```
ID:		jb594map1xinld70au7y9yg43
Name:		web
Service Mode:	Replicated
 Replicas:	3
Placement:
UpdateConfig:
 Parallelism:	1
 On failure:	pause
 Monitoring Period: 5s
 Max failure ratio: 0
 Update order:      stop-first
RollbackConfig:
 Parallelism:	1
 On failure:	pause
 Monitoring Period: 5s
 Max failure ratio: 0
 Rollback order:    stop-first
ContainerSpec:
 Image:		formation/web:1
 Init:		false
Resources:
Endpoint Mode:	vip
Ports:
 PublishedPort = 8080
  Protocol = tcp
  TargetPort = 80
  PublishMode = ingress
```

Ce résumé montre les **valeurs par défaut** d'une mise à jour : une tâche à la fois, sans délai, arrêt de l'ancienne avant le démarrage de la nouvelle, pause au premier échec ([6.3](#63-rolling-updates)).

#### Les principales options de `docker service create` et `update`

| Domaine | Options (`create` ; à `update`, les listes se modifient avec `-add`/`-rm`) |
|---|---|
| Conteneur | `--env`, `--env-file`, `--workdir`, `--user`, `--entrypoint`, `--args` (update), `--init`, `--read-only`, `--cap-add`/`--cap-drop` |
| Réseau | `-p`/`--publish`, `--network`, `--endpoint-mode vip\|dnsrr`, `--dns` |
| Stockage | `--mount type=volume\|bind\|tmpfs,…` |
| Nombre | `--mode replicated\|global\|replicated-job\|global-job`, `--replicas`, `--replicas-max-per-node` |
| Mise à jour | `--update-parallelism`, `--update-delay`, `--update-order`, `--update-failure-action`, `--update-monitor`, `--update-max-failure-ratio` |
| Retour arrière | Les mêmes avec `--rollback-…` |
| Redémarrage | `--restart-condition none\|on-failure\|any`, `--restart-delay`, `--restart-max-attempts`, `--restart-window` (chapitre 1) |
| Santé | `--health-cmd`, `--health-interval`, `--health-timeout`, `--health-retries`, `--health-start-period`, `--health-start-interval`, `--no-healthcheck` |
| Placement | `--constraint`, `--placement-pref` |
| Ressources | `--limit-cpu`, `--limit-memory`, `--limit-pids`, `--reserve-cpu`, `--reserve-memory` |
| Secrets, configs | `--secret`, `--config` (chapitre 8) |
| Divers | `--with-registry-auth` (chapitre 3), `--label`, `--container-label`, `--stop-grace-period`, `--stop-signal` |

> 📌 **À retenir** : `docker service update` modifie la **spécification** ; Swarm en déduit les tâches à remplacer. Toute modification de la partie « tâche » (image, variables, ressources, contraintes…) déclenche une **mise à jour progressive**. `--force` en déclenche une sans rien changer (pour rééquilibrer, ou relire une image au même tag).

---

### 6.1.2. Déployer une stack (`docker stack deploy`)

Une **stack** est un ensemble de services, réseaux, volumes, secrets et configs décrits dans **un fichier Compose** et déployés ensemble. C'est la façon normale d'exploiter Swarm : le fichier est versionné, relu, et redéployé à chaque changement.

```bash
cd ~/demos/avance/06
docker stack deploy -c stack.yaml demo
```

```
Since --detach=false was not specified, tasks will be created in the background.
In a future release, --detach=false will become the default.
Creating network demo_default
Creating service demo_web
Creating service demo_agent
```

```bash
docker stack ls
docker stack services demo
docker stack ps demo --format '{{.Name}} {{.Node}} {{.CurrentState}}'
```

```
NAME      SERVICES
demo      2
ID             NAME         MODE         REPLICAS               IMAGE             PORTS
rghvqjsbq22h   demo_agent   global       3/3                    alpine:3.22
o3a5gbymz0o4   demo_web     replicated   4/4 (max 2 per node)   formation/web:1   *:8080->80/tcp
demo_agent.dkjsxhfhtnj5ixk129bmcpax7 worker1 Running 24 seconds ago
demo_agent.k8td1budjqxye0s2fh0n5iju5 manager1 Running 24 seconds ago
demo_agent.or8kjea4qba11cn91orocboh3 worker2 Running 24 seconds ago
demo_web.1 manager1 Running 23 seconds ago
demo_web.2 manager1 Running 23 seconds ago
demo_web.3 worker1 Running 23 seconds ago
demo_web.4 worker2 Running 23 seconds ago
```

| Commande | Rôle |
|---|---|
| `docker stack deploy -c fichier.yaml <nom>` | Crée **ou met à jour** la stack (les objets sont préfixés par `<nom>_`) |
| `docker stack deploy --detach=false …` | Attend la convergence de chaque service (sinon la commande rend la main aussitôt) |
| `docker stack deploy --prune …` | Supprime les services qui ne sont plus dans le fichier |
| `docker stack deploy --with-registry-auth …` | Transmet les identifiants du registry aux nœuds (chapitre 3) |
| `docker stack ls`, `services`, `ps` | Consulter les stacks, leurs services, leurs tâches |
| `docker stack rm <nom>` | Supprime services, réseaux, secrets et configs de la stack (**pas** les volumes) |

#### Mettre à jour une stack

On modifie le **fichier**, puis on relance la **même** commande. Swarm compare chaque service à sa spécification actuelle et ne met à jour que ce qui a changé (`Updating service …`), selon la politique de mise à jour de chaque service.

```bash
sed -i 's|formation/web:1|formation/web:2|' stack.yaml
docker stack deploy -c stack.yaml demo
```

```
Updating service demo_agent (id: rghvqjsbq22h32g4if24ywguc)
Updating service demo_web (id: o3a5gbymz0o47ynl1awqjds6n)
```

Un service retiré du fichier **reste** en place, sauf avec `--prune` :

```bash
# Après avoir retiré le service « agent » du fichier
docker stack deploy -c stack.yaml demo            # demo_agent toujours là
docker stack deploy --prune -c stack.yaml demo
```

```
Updating service demo_web (id: o3a5gbymz0o47ynl1awqjds6n)
Removing service demo_agent
Updating service demo_web (id: o3a5gbymz0o47ynl1awqjds6n)
```

> ⚠️ **Le fichier et le cluster peuvent diverger.** Après un retour arrière automatique ([6.4.2](#642-rollback-automatique-rollback_config)), le service tourne avec l'**ancienne** image alors que le fichier annonce la nouvelle. De même, une modification faite à la main (`docker service update`, `scale`, Portainer) est **écrasée** au prochain `stack deploy`. Le fichier versionné doit rester la seule source de vérité.

#### Compose et Swarm : ce qui n'est pas repris

`docker stack deploy` lit le format Compose, mais ignore ce qui n'a pas de sens dans un cluster :

```
Ignoring unsupported options: build, privileged, restart
Ignoring deprecated options:
container_name: Setting the container name is not supported.
```

| Clé Compose | Avec `docker stack deploy` |
|---|---|
| `build` | Ignorée : l'image doit exister (registry) |
| `container_name` | Ignorée : les noms de conteneurs sont générés (`<stack>_<service>.<n>.<id>`) |
| `restart` | Ignorée : c'est `deploy.restart_policy` qui compte (défaut : `any`, délai 5 s, essais illimités) |
| `privileged`, `devices` | Ignorées |
| `depends_on` | Ignorée sans avertissement (forme courte) ou **refusée** (forme longue) : chapitre 4 |
| `network_mode` | Ignorée (chapitre 4) |
| `mem_limit`, `cpus`, `pids_limit` | Fichier **refusé** : utiliser `deploy.resources` (chapitre 1) |
| `cap_add`, `cap_drop`, `sysctls`, `ulimits`, `init` | Prises en compte |

---

### 6.1.3. Section `deploy` du `compose.yml`

La section `deploy` décrit **comment** déployer un service : nombre, mise à jour, retour arrière, redémarrage, placement, ressources. Le fichier `~/demos/avance/06/stack.yaml` en utilise toutes les rubriques :

```yaml
services:
  web:
    image: formation/web:1
    ports:
      - "8080:80"
    deploy:
      mode: replicated
      replicas: 4
      update_config:                  # Mise à jour progressive
        parallelism: 1                # Une tâche à la fois
        delay: 5s                     # Pause entre deux lots
        order: start-first            # La nouvelle tâche démarre avant l'arrêt de l'ancienne
        monitor: 10s                  # Surveillance de chaque nouvelle tâche
        failure_action: rollback      # En cas d'échec : retour automatique
        max_failure_ratio: 0          # Aucun échec toléré
      rollback_config:                # Retour arrière
        parallelism: 2
        delay: 0s
        order: stop-first
      restart_policy:
        condition: on-failure
        delay: 5s
        max_attempts: 3
        window: 30s
      placement:
        max_replicas_per_node: 2
        preferences:
          - spread: node.labels.zone
      resources:
        limits:
          cpus: "0.50"
          memory: 64M
        reservations:
          cpus: "0.10"
          memory: 32M
      labels:
        formation.chapitre: "6"

  agent:                              # Une tâche par nœud
    image: alpine:3.22
    command: ["sleep", "infinity"]
    deploy:
      mode: global
      resources:
        limits:
          memory: 16M
```

| Rubrique | Contenu | Section |
|---|---|---|
| `mode` | `replicated` (défaut), `global`, `replicated-job`, `global-job` | [6.2.1](#621-mode-répliqué-vs-mode-global), chapitre 4 |
| `replicas` | Nombre de tâches (mode répliqué) | [6.2.2](#622-docker-service-scale) |
| `update_config` | `parallelism`, `delay`, `order`, `monitor`, `failure_action`, `max_failure_ratio` | [6.3](#63-rolling-updates) |
| `rollback_config` | Mêmes clés, appliquées au retour arrière | [6.4](#64-rollback) |
| `restart_policy` | `condition`, `delay`, `max_attempts`, `window` | Chapitre 1 |
| `placement` | `constraints`, `preferences`, `max_replicas_per_node` | [6.6](#66-répartition-des-services) |
| `resources` | `limits` et `reservations` (`cpus`, `memory`, `pids`) | [6.6.3](#663-réservations-et-limites-de-ressources) |
| `endpoint_mode` | `vip` (adresse virtuelle, défaut) ou `dnsrr` (DNS à tourniquet) | Chapitre 7 |
| `labels` | Labels du **service** (les `labels` hors de `deploy` vont sur les **conteneurs**) | |

Vérification de ce que Swarm a enregistré :

```bash
docker service inspect demo_web --format 'order={{.Spec.UpdateConfig.Order}} action={{.Spec.UpdateConfig.FailureAction}} monitor={{.Spec.UpdateConfig.Monitor}} labels={{json .Spec.Labels}} maxrep={{.Spec.TaskTemplate.Placement.MaxReplicas}}'
docker service inspect demo_web --format '{{json .Spec.TaskTemplate.Resources}}'
```

```
order=start-first action=rollback monitor=10s labels={"com.docker.stack.image":"formation/web:1","com.docker.stack.namespace":"demo","formation.chapitre":"6"} maxrep=2
{"Limits":{"NanoCPUs":500000000,"MemoryBytes":67108864},"Reservations":{"NanoCPUs":100000000,"MemoryBytes":33554432}}
```

> 💡 Avec `docker compose up` (sans Swarm), seules quelques clés de `deploy` sont appliquées : `replicas`, `resources`, `restart_policy` en partie (chapitre 1). `update_config`, `rollback_config` et `placement` n'ont de sens que dans Swarm.

---

## 6.2. Scaling

### 6.2.1. Mode répliqué vs mode global

| | Répliqué (`replicated`) | Global (`global`) |
|---|---|---|
| Nombre de tâches | Celui que vous fixez (`--replicas`) | **Une par nœud** disponible (qui satisfait les contraintes) |
| Nouveau nœud | Rien ne change (pas de rééquilibrage) | Reçoit aussitôt sa tâche |
| Nœud en `drain` | Ses tâches sont déplacées | Sa tâche est supprimée |
| `docker service scale` | Oui | **Non** |
| Usages | Applications, API, sites web | Agents : collecte de journaux, supervision (chapitre 9), agent Portainer (chapitre 1), proxy par nœud |

```bash
docker service create --name agent --mode global alpine:3.22 sleep infinity
docker service create --name agent-workers --mode global --constraint node.role==worker alpine:3.22 sleep infinity
docker service ls --format 'table {{.Name}}\t{{.Mode}}\t{{.Replicas}}'
docker service ps agent agent-workers --format '{{.Name}} {{.Node}}'
```

```
NAME            MODE         REPLICAS
agent           global       3/3
agent-workers   global       2/2
web             replicated   1/1
agent-workers.dkjsxhfhtnj5ixk129bmcpax7 worker1
agent-workers.or8kjea4qba11cn91orocboh3 worker2
agent.dkjsxhfhtnj5ixk129bmcpax7 worker1
agent.k8td1budjqxye0s2fh0n5iju5 manager1
agent.or8kjea4qba11cn91orocboh3 worker2
```

Un service global **contraint** ne tourne que sur les nœuds qui satisfont la contrainte. Ses tâches portent l'identifiant du **nœud** au lieu d'un numéro.

> 💡 Les modes `replicated-job` et `global-job` exécutent des tâches **jusqu'à leur terme** (migrations, préparation des nœuds) : voir le chapitre 4.

---

### 6.2.2. `docker service scale`

```bash
docker service scale web=6 agent-workers=2          # Plusieurs services d'un coup
docker service scale agent=3
```

```
web scaled to 6
verify: Service web converged
agent-workers: scale can only be used with replicated or replicated-job mode
agent: scale can only be used with replicated or replicated-job mode
```

`docker service scale web=6` équivaut à `docker service update --replicas 6 web`. À zéro, le service existe toujours (configuration, port publié) mais ne répond plus :

```bash
docker service scale web=0
docker service ls --format '{{.Name}} {{.Replicas}}'
curl -s -m 2 localhost:8080 || echo "aucune réplique : code $?"
```

```
web 0/0
aucune réplique : code 7
```

| Question | Réponse |
|---|---|
| Combien de répliques ? | Au moins **2** pour la disponibilité (chapitre 5) ; assez pour la charge de pointe, avec une marge pour la perte d'un nœud (chapitre 13) |
| Mise à l'échelle **automatique** ? | Swarm n'en a pas : un script ou un outil externe lit les métriques (chapitre 9) et appelle `docker service scale`. Kubernetes a l'*Horizontal Pod Autoscaler* (chapitre 15) |
| Et les services avec état ? | On ne met pas à l'échelle une base de données avec `scale` (chapitre 4) |
| Rééquilibrage après un ajout de nœuds ? | Aucun : `docker service update --force` (chapitre 5) |

> ⚠️ Une mise à l'échelle **manuelle** est annulée par le prochain `docker stack deploy`, qui réapplique `replicas` du fichier. Pour une stack, changez le fichier.

---

## 6.3. Rolling updates

### 6.3.1. Configuration (`update_config` : parallelism, delay, order)

Une **mise à jour progressive** (*rolling update*) remplace les tâches **par lots**, en vérifiant chaque lot avant de passer au suivant :

```
   lot 1                       lot 2                       lot 3                        lot 4
   ┌─────────────────┐ delay   ┌─────────────────┐ delay   ┌─────────────────┐ delay    ┌──────────…
   │ arrêter t1 (v1) │ ──────► │ arrêter t2 (v1) │ ──────► │ arrêter t3 (v1) │ ───────► │ …
   │ démarrer t1 (v2)│         │ démarrer t2 (v2)│         │ démarrer t3 (v2)│
   │ attendre « sain »│        │ …               │         │ …               │
   │ surveiller      │         │                 │         │                 │
   │ (en parallèle)  │         │                 │         │                 │
   └─────────────────┘         └─────────────────┘         └─────────────────┘
```

| Paramètre | Option | Défaut | Rôle |
|---|---|---|---|
| `parallelism` | `--update-parallelism` | 1 | Tâches remplacées en même temps (0 : toutes) |
| `delay` | `--update-delay` | 0s | Pause entre deux lots |
| `order` | `--update-order` | `stop-first` | `stop-first` : arrêter l'ancienne, puis démarrer la nouvelle ; `start-first` : l'inverse |
| `monitor` | `--update-monitor` | 5s | Durée de surveillance d'une nouvelle tâche après son démarrage ([6.3.2](#632-gestion-des-échecs-de-mise-à-jour)) |
| `failure_action` | `--update-failure-action` | `pause` | `pause`, `continue` ou `rollback` |
| `max_failure_ratio` | `--update-max-failure-ratio` | 0 | Part des tâches mises à jour autorisées à échouer |

Swarm passe au lot suivant dès que le précédent est **sain** et que le `delay` est écoulé : la surveillance (`monitor`) des tâches déjà remplacées se poursuit **en parallèle**, et seule celle du **dernier** lot s'ajoute à la durée (la commande l'attend avant d'afficher `converged`). Durée approximative d'une mise à jour : `lots × (démarrage + passage à « sain ») + (lots − 1) × delay + monitor`. Avec 4 tâches, une à la fois, un démarrage de 5 secondes, `monitor: 10s` et `delay: 5s` : 4 × 6 + 3 × 5 + 10 ≈ 50 secondes (la démonstration en mesure 57).

> 💡 Vérification : 3 tâches `alpine` (arrêt en 10 s, car `sleep` ignore `SIGTERM`), `delay: 0s`, `monitor: 30s`. La mise à jour dure **64 s** : les tâches sont remplacées à 11 s d'intervalle, puis 30 s de surveillance après la dernière. Une surveillance par lot aurait donné au moins 3 × 30 = 90 s.

#### `stop-first` ou `start-first` : la mesure

Avec **4 répliques**, en `stop-first`, passage de `v1` à `v2` en mesurant avec `charge.sh` (extrait) :

```
09:20:58 v1×4
09:21:10 v1×3 v2×1
09:21:21 v1×1 v2×4
09:21:30 v2×5
```

Aucune erreur en 45 secondes : pendant qu'une tâche est remplacée, les trois autres servent. Le routing mesh n'envoie de requêtes qu'aux tâches **en cours** et **saines**.

Avec **une seule** réplique, la différence est nette :

```bash
docker service update --image formation/web:2 web                              # stop-first
docker service update --update-order start-first --image formation/web:1 web   # start-first
```

```
== stop-first, v1 -> v2                 == start-first, v2 -> v1
09:22:05 v1×5                           09:22:31 v2×5
09:22:06 ERREUR×1 v1×3                  09:22:32 v1×2 v2×2
09:22:07 ERREUR×5                       09:22:33 v1×4 v2×1
09:22:08 ERREUR×3                       09:22:34 v1×5
...                                     09:22:35 v1×5
09:22:13 ERREUR×5
09:22:14 ERREUR×2 v2×3
09:22:15 v2×4
```

| Ordre | Effet mesuré | Contrepartie |
|---|---|---|
| `stop-first` | 8 secondes d'**interruption** (le temps que `v2` démarre et soit saine) | Capacité réduite d'une tâche pendant chaque lot ; aucune ressource en plus |
| `start-first` | **Aucune** erreur ; pendant une seconde, `v1` et `v2` répondent ensemble | Une tâche de **plus** pendant chaque lot : il faut des ressources (et des places, [6.6](#66-répartition-des-services)) libres ; les deux versions doivent être **compatibles** (base de données, sessions : chapitre 4) |

> 📌 **À retenir** : `start-first` évite toute interruption, à condition que le contrôle de santé dise **vraiment** quand l'application est prête ([6.5.2](#652-impact-sur-le-déploiement-et-les-mises-à-jour)). `stop-first` convient quand deux versions ne peuvent pas coexister (accès exclusif à un fichier, port d'hôte en mode `host`) ou quand les ressources manquent.

#### Choisir `parallelism` et `delay`

| Situation | Réglage |
|---|---|
| Peu de répliques, mise à jour prudente | `parallelism: 1`, `delay` de quelques secondes, `monitor` de 10 à 30 s |
| Beaucoup de répliques | `parallelism` = 10 à 25 % des répliques (plus rapide, capacité réduite d'autant en `stop-first`) |
| Déploiement « canari » | `parallelism: 1` et `delay` long (plusieurs minutes) : observer la première tâche avant de continuer, interrompre au besoin (`docker service rollback`) |

---

### 6.3.2. Gestion des échecs de mise à jour

#### Qu'est-ce qu'un échec ?

Une nouvelle tâche est en **échec** si, avant la fin de sa période de surveillance (`monitor`) :

- elle **s'arrête** (code de sortie, quel qu'il soit, ou erreur de démarrage : image introuvable, ressources insuffisantes) ;
- son contrôle de santé la déclare **malade** (`unhealthy`) : elle n'atteint jamais l'état `running`.

#### L'action en cas d'échec

| `failure_action` | Comportement |
|---|---|
| `pause` (défaut) | La mise à jour s'**arrête** ; les tâches déjà mises à jour restent, les autres gardent l'ancienne version ; intervention humaine |
| `continue` | L'échec est ignoré, la mise à jour se poursuit |
| `rollback` | Retour **automatique** à la spécification précédente ([6.4.2](#642-rollback-automatique-rollback_config)) |

`max_failure_ratio` fixe la part d'échecs tolérée (0,2 : jusqu'à 20 % des tâches mises à jour) avant de déclencher l'action. Avec la valeur par défaut (0), le premier échec suffit.

#### Échec par le contrôle de santé, avec `pause`

Passage de 4 répliques à `formation/web:3` (contrôle de santé en échec), réglages par défaut :

```bash
docker service update --image formation/web:3 web; echo "code $?"
docker service inspect web --format '{{json .UpdateStatus}}'
docker service ls --format '{{.Name}} {{.Replicas}} {{.Image}}'
docker service ps web --format '{{.Name}} {{.Image}} {{.Node}} {{.DesiredState}} {{.CurrentState}}' | head -8
```

```
service update paused: update paused due to failure or early termination of task kie1qfanq60w6y6m4uyw8bc7w
code 1
{"State":"paused","StartedAt":"2026-10-20T09:23:13.149995408Z","Message":"update paused due to failure or early termination of task kie1qfanq60w6y6m4uyw8bc7w"}
web 3/4 formation/web:3
web.1 formation/web:3 worker1 Ready Ready 3 seconds ago
web.1 formation/web:3 worker1 Shutdown Complete 4 seconds ago
web.1 formation/web:3 worker1 Shutdown Complete 27 seconds ago
web.1 formation/web:1 worker1 Shutdown Shutdown 44 seconds ago
web.2 formation/web:1 manager1 Running Running 55 seconds ago
web.3 formation/web:1 worker2 Running Running 55 seconds ago
web.4 formation/web:1 manager1 Running Running 55 seconds ago
```

| Constat | Explication |
|---|---|
| Pause dès la **première** tâche (`web.1`), code de sortie **1** | `max_failure_ratio: 0`, `failure_action: pause` |
| `web 3/4` ; trois tâches `v1` servent toujours ; `charge.sh` : **aucune erreur** | La tâche malade n'est jamais entrée dans le routing mesh |
| La **spécification** annonce déjà `formation/web:3` | Le service est dans un état intermédiaire : à corriger (retour arrière ou nouvelle image) |
| `web.1` est recréée en boucle (`Complete`, puis `Ready`…) | La politique de redémarrage remplace la tâche arrêtée pour cause de mauvaise santé |

Pour sortir de la pause : `docker service rollback web` ([6.4.1](#641-rollback-manuel)), ou une nouvelle mise à jour avec une image corrigée.

#### Le rôle de `monitor`

Un service `alpine` (2 répliques, `--update-failure-action rollback`) est mis à jour vers une commande qui **plante au bout de 8 secondes** (`sh -c 'sleep 8; exit 1'`) :

| `monitor` | Résultat de `docker service update` | État final |
|---|---|---|
| 5 s (défaut) | `verify: Service mon converged`, code 0 | `completed` : la mise à jour est déclarée **réussie**, puis les tâches plantent en boucle |
| 20 s | `rolling back update`, puis `converged`, code 0 | `rollback_completed` : retour à `sleep infinity` |

> ⚠️ Un problème qui apparaît **après** la période de surveillance (fuite de mémoire, plantage au bout de quelques minutes, erreur à la première vraie requête) n'est pas détecté par la mise à jour. Réglez `monitor` sur la durée pendant laquelle un défaut a des chances de se manifester, et surveillez le service après le déploiement (chapitre 9).

---

## 6.4. Rollback

### 6.4.1. Rollback manuel

Swarm conserve, pour chaque service, la **spécification précédente** (`PreviousSpec`). `docker service rollback` y revient, en appliquant la politique `rollback_config` :

```bash
docker service rollback web
docker service inspect web --format '{{json .UpdateStatus}}'
docker service inspect web --format 'Spec={{.Spec.TaskTemplate.ContainerSpec.Image}} Précédente={{.PreviousSpec.TaskTemplate.ContainerSpec.Image}}'
```

```
overall progress: rolling back update: 4 out of 4 tasks
verify: Service web converged
{"State":"rollback_completed","StartedAt":"2026-10-20T09:24:13.103983192Z","CompletedAt":"2026-10-20T09:24:22.97131992Z","Message":"rollback completed"}
Spec=formation/web:1 Précédente=formation/web:3
```

> ⚠️ **Un seul niveau d'historique.** Après le retour arrière, la spécification « précédente » est… celle qu'on vient d'abandonner (`formation/web:3`). Un second `docker service rollback` **réapplique** la version défectueuse (`"Message":"manually requested rollback"`, `Spec=formation/web:3`) ; comme celle-ci est malade, ce « retour arrière » échoue à son tour et s'arrête à l'état `rollback_paused`. Pour revenir plus loin, on fait une mise à jour explicite vers la version voulue (`--image formation/web:1`), ou on redéploie la stack depuis un fichier versionné.

| Méthode | Quand |
|---|---|
| `docker service rollback <svc>` | Retour immédiat à la version d'avant, après une mise à jour en pause ou un défaut constaté après coup |
| `docker service update --image <version connue>` | Revenir à une version précise |
| Revenir au commit précédent du fichier, puis `docker stack deploy` | Stack : le fichier reste la référence |

---

### 6.4.2. Rollback automatique (`rollback_config`)

Avec `failure_action: rollback`, Swarm revient **seul** en arrière au premier échec (ou au-delà de `max_failure_ratio`). Le retour arrière suit sa propre politique, `rollback_config`, avec les mêmes clés : on le veut souvent **plus rapide** que la mise à jour (`parallelism` plus grand, `delay: 0s`), puisqu'on revient à une version connue.

Passage à `formation/web:4` (plante au démarrage) avec `--update-failure-action rollback` :

```bash
docker service update --update-failure-action rollback --image formation/web:4 web; echo "code $?"
docker service inspect web --format '{{json .UpdateStatus}}'
docker service ps web --format '{{.Name}} {{.Image}} {{.Node}} {{.CurrentState}} {{.Error}}' | grep web:4
docker service logs web 2>&1 | grep "erreur fatale"
```

```
overall progress: rolling back update: 4 out of 4 tasks
verify: Service web converged
rollback: rollback completed
code 0
{"State":"rollback_completed","StartedAt":"2026-10-20T09:25:05.086496548Z","CompletedAt":"2026-10-20T09:25:08.874322515Z","Message":"rollback completed"}
web.1 formation/web:4 worker1 Failed 35 seconds ago "task: non-zero exit (1)"
web.1.v4ebpzyoy7ru@worker1    | web v4 : erreur fatale au démarrage
```

De 4 à 13 secondes, selon les essais, entre le début de la mise à jour et la fin du retour arrière ; `charge.sh` n'a relevé que des réponses `v1`, sans erreur.

> ⚠️ **Code de sortie 0.** Après un retour arrière automatique, `docker service update` (comme `docker stack deploy --detach=false`) se termine avec le code **0** : pour un script ou une chaîne CI/CD (chapitre 10), le déploiement « a réussi ». Vérifiez toujours l'état de la mise à jour :
>
> ```bash
> etat=$(docker service inspect web --format '{{.UpdateStatus.State}}')
> [ "$etat" = completed ] || { echo "Déploiement en échec : $etat"; exit 1; }
> ```

Avec une stack, le fichier indique `formation/web:4` alors que le service est revenu à l'ancienne image (`docker stack services` affiche la vraie image) : corrigez le fichier.

#### Les états d'une mise à jour

`docker service inspect --format '{{json .UpdateStatus}}'` :

| `State` | Signification |
|---|---|
| `updating` | Mise à jour en cours |
| `completed` | Terminée avec succès |
| `paused` | En pause après un échec (`failure_action: pause`) |
| `rollback_started` | Retour arrière en cours (automatique ou manuel) |
| `rollback_completed` | Retour arrière terminé |
| `rollback_paused` | Le retour arrière lui-même a échoué : intervention nécessaire |

---

## 6.5. Health checks

### 6.5.1. Définition d'un health check

Un **contrôle de santé** est une commande exécutée régulièrement **dans** le conteneur : code 0, sain ; code 1, malade. Il se définit à trois endroits (le dernier l'emporte) :

| Endroit | Syntaxe |
|---|---|
| Dans l'**image** (chapitre 2) | `HEALTHCHECK --interval=5s --timeout=2s --start-period=10s --start-interval=1s --retries=2 CMD wget -q -O /dev/null http://127.0.0.1/health \|\| exit 1` |
| Dans le **service** | `--health-cmd`, `--health-interval`, `--health-timeout`, `--health-retries`, `--health-start-period`, `--health-start-interval` ; `--no-healthcheck` pour désactiver celui de l'image |
| Dans la **stack** | `healthcheck:` du service (`test`, `interval`, `timeout`, `retries`, `start_period`, `start_interval`, `disable: true`) |

| Paramètre | Rôle |
|---|---|
| `interval` | Délai entre deux contrôles |
| `timeout` | Au-delà, le contrôle compte comme un échec |
| `retries` | Échecs **consécutifs** avant de déclarer le conteneur `unhealthy` |
| `start_period` | Période de démarrage : les échecs ne comptent pas (un succès y met fin) |
| `start_interval` | Intervalle des contrôles pendant la période de démarrage (Docker 25 et plus) : détecter vite qu'une application est prête |

> 💡 Un bon contrôle de santé vérifie que l'application **peut servir** (une route légère comme `/health`), rapidement et sans dépendre de tout le système : un contrôle qui interroge la base de données rend tous les conteneurs malades dès que la base ralentit, et Swarm les remplace tous en même temps.

### 6.5.2. Impact sur le déploiement et les mises à jour

Dans Swarm, le contrôle de santé n'est pas qu'une information : il **pilote** l'orchestrateur.

| Moment | Effet du contrôle de santé |
|---|---|
| **Démarrage** d'une tâche | Elle reste `starting` (pas `running`) tant qu'elle n'est pas saine : `overall progress: 0 out of 3` |
| **Routing mesh** | Une tâche n'entre dans la répartition de charge qu'une fois **saine** |
| **Mise à jour** | Le lot suivant attend que la nouvelle tâche soit saine ; une tâche qui ne le devient pas est un **échec** ([6.3.2](#632-gestion-des-échecs-de-mise-à-jour)) |
| **En fonctionnement** | Une tâche qui devient `unhealthy` est **arrêtée et remplacée** |

#### Sans contrôle de santé, `start-first` ne protège plus

Même mise à jour `start-first` d'une seule réplique vers `formation/web:2` (5 secondes de démarrage), avec puis sans contrôle de santé (`--no-healthcheck`) :

```
avec contrôle de santé :  10 réponses v1, 12 réponses v2, 0 erreur
sans contrôle de santé :
09:28:20 v2×5
09:28:21 ERREUR×3 v2×2
09:28:22 ERREUR×3 v2×1
09:28:23 ERREUR×5
09:28:24 ERREUR×5
09:28:25 ERREUR×5
09:28:26 v2×5
```

Sans contrôle de santé, Swarm considère la nouvelle tâche prête dès que son conteneur **démarre** : il lui envoie des requêtes (alors qu'elle n'écoute pas encore), puis arrête l'ancienne. Résultat : 5 secondes d'erreurs, malgré `start-first`.

#### Une tâche qui tombe malade

```bash
docker service create --name sante --constraint node.hostname==manager1 \
  --health-cmd 'test ! -f /tmp/ko && wget -q -O /dev/null http://127.0.0.1/health' \
  --health-interval 3s --health-retries 2 --health-timeout 2s --health-start-period 5s formation/web:1
C=$(docker ps -q --filter name=sante)
docker exec $C touch /tmp/ko                          # Le contrôle va échouer
```

```
09:28:59 touch /tmp/ko
09:29:00 running healthy
09:29:03 exited unhealthy
sante.1 Running Running 10 seconds ago
sante.1 Shutdown Complete 16 seconds ago
```

En 4 secondes (2 échecs à 3 secondes d'intervalle), le conteneur est déclaré malade, arrêté et remplacé par une nouvelle tâche.

> 📌 **À retenir** : sans contrôle de santé, Swarm ne connaît que « le processus tourne ». Avec, il sait « l'application répond ». Toute image déployée dans Swarm devrait avoir un contrôle de santé **représentatif** et **rapide**.

---

## 6.6. Répartition des services

L'**ordonnanceur** (*scheduler*) choisit un nœud pour chaque nouvelle tâche, en trois temps :

```
  tous les nœuds ──► 1. filtres : disponibilité active, contraintes, plateforme, ressources réservables,
                        max par nœud                       → nœuds possibles (sinon : Pending)
                 ──► 2. préférences : spread par label     → groupes équilibrés
                 ──► 3. dans le groupe : le nœud qui a le moins de tâches de ce service
```

### 6.6.1. Contraintes de placement

Une **contrainte** est une condition **obligatoire** : `<attribut> == <valeur>` ou `!=`. Plusieurs contraintes se cumulent (**ET**).

| Attribut | Exemple |
|---|---|
| `node.id`, `node.hostname` | `node.hostname==manager1` |
| `node.role` | `node.role==worker` |
| `node.platform.os`, `node.platform.arch` | `node.platform.os==linux`, `node.platform.arch==x86_64` |
| `node.labels.<clé>` | `node.labels.zone==a` (labels posés par un manager : chapitre 5) |
| `engine.labels.<clé>` | `engine.labels.datacenter==bxl` (déclarés par le nœud, moins sûrs) |

```bash
docker service create --name p2 --replicas 6 --constraint 'node.role!=manager' --constraint 'node.platform.os==linux' alpine:3.22 sleep infinity
docker service ps p2 --filter desired-state=running --format '{{.Node}}' | sort | uniq -c
```

```
      3 worker1
      3 worker2
```

En stack :

```yaml
    deploy:
      placement:
        constraints:
          - node.role == worker
          - node.labels.disque == ssd
```

**Changer** une contrainte déclenche une mise à jour progressive : les tâches qui ne la respectent plus sont recréées ailleurs.

```bash
docker service update --constraint-add node.role==worker web
docker service ps web --filter desired-state=running --format '{{.Name}} {{.Node}}'
```

```
web.1 worker2
web.2 worker1
web.3 worker1
web.4 worker2
```

> 💡 Swarm ajoute de lui-même une contrainte de **plateforme** quand l'image vient d'un registry avec un index multi-architecture (`Platforms` dans `docker service inspect`) : une tâche n'est placée que sur un nœud dont l'architecture est fournie par l'image.

#### `max_replicas_per_node`

`--replicas-max-per-node` (`placement.max_replicas_per_node`) limite le nombre de tâches du service par nœud : utile pour la disponibilité (chapitre 5) ou pour un service qui réserve une ressource unique du nœud.

```bash
docker service create --detach --name unparnoeud --replicas 4 --replicas-max-per-node 1 nginx:1.28-alpine
docker service ls --format '{{.Name}} {{.Replicas}}'
```

```
unparnoeud 3/4 (max 1 per node)
```

> ⚠️ Deux pièges mesurés sur le laboratoire :
> - **Modifier** `max_replicas_per_node` sur un service existant ne déplace **pas** les tâches en place : après `--replicas-max-per-node 1`, `web` gardait 2 tâches sur `manager1` (`4/4 (max 1 per node)`). La règle ne s'applique qu'aux **nouveaux** placements.
> - Avec `order: start-first`, la nouvelle tâche doit trouver une place **avant** que l'ancienne libère la sienne. Si tous les nœuds sont au maximum (ou n'ont plus de ressources réservables), elle reste `Pending` et la mise à jour reste **bloquée** à l'état `updating`, sans erreur ni délai d'expiration.

---

### 6.6.2. Préférences de placement

Une **préférence** ne filtre pas : elle **répartit** les tâches équitablement entre les valeurs d'un label (`spread`). Le seul type disponible est `spread`.

```bash
docker service create --name zones --replicas 6 --placement-pref spread=node.labels.zone nginx:1.28-alpine
```

Avec `manager1` en zone `a`, `worker1` et `worker2` en zone `b` :

```
      3 manager1
      2 worker1
      1 worker2
```

3 répliques par zone, puis répartition dans chaque zone. Les nœuds **sans** le label forment un groupe à part : avec seulement `worker1` étiqueté `zone=b`, on obtient 3 tâches sur `worker1` et 3 réparties entre `manager1` et `worker2` (2 + 1).

Plusieurs préférences s'appliquent **dans l'ordre**, de façon hiérarchique : d'abord par zone, puis, dans chaque zone, par baie.

```bash
docker service create --name p3 --replicas 8 --placement-pref spread=node.labels.zone --placement-pref spread=node.labels.rack alpine:3.22 sleep infinity
```

```
      4 manager1        # zone a (une seule baie)
      2 worker1         # zone b, baie r2
      2 worker2         # zone b, baie r3
```

| | Contrainte | Préférence |
|---|---|---|
| Nature | Obligatoire | Souhait |
| Si impossible | Tâche `Pending` | Placement quand même, au mieux |
| Usage | « Seulement sur les nœuds SSD » | « Réparti sur les zones » |

---

### 6.6.3. Réservations et limites de ressources

| | Réservation (`reservations`, `--reserve-*`) | Limite (`limits`, `--limit-*`) |
|---|---|---|
| Rôle dans Swarm | **Placement** : le nœud doit disposer de cette quantité **non encore réservée** | **Plafond** appliqué au conteneur (cgroups, chapitre 1) |
| CPU | `cpus: "0.10"` : 10 % d'un cœur réservé | `cpus: "0.50"` : au plus un demi-cœur |
| Mémoire | `memory: 32M` réservés | `memory: 64M` : au-delà, le noyau tue un processus (OOM) |
| Processus | — | `pids: 50` (`--limit-pids`) |
| Effet sur le conteneur | **Aucun** (`MemoryReservation=0`) | `Memory`, `NanoCpus`, `PidsLimit` |

```bash
docker service create --name limites --constraint node.hostname==manager1 --limit-cpu 0.5 --limit-memory 32M --limit-pids 50 --reserve-memory 16M alpine:3.22 sleep infinity
docker inspect $(docker ps -q --filter name=limites) --format 'Memory={{.HostConfig.Memory}} NanoCpus={{.HostConfig.NanoCpus}} PidsLimit={{.HostConfig.PidsLimit}} MemoryReservation={{.HostConfig.MemoryReservation}}'
```

```
Memory=33554432 NanoCpus=500000000 PidsLimit=50 MemoryReservation=0
```

#### Les réservations : une comptabilité, pas une mesure

Chaque nœud du laboratoire a 2 processeurs et 1,9 Gio de mémoire (`docker node inspect --format '{{.Description.Resources}}'`). Quatre tâches qui réservent 1 Gio chacune :

```bash
docker service create --detach --name gros --replicas 4 --reserve-memory 1G alpine:3.22 sleep infinity
docker service ps gros --format '{{.Name}} {{.Node}} {{.CurrentState}} {{.Error}}' --no-trunc
```

```
gros.1 worker2 Running 4 seconds ago
gros.2 worker1 Running 4 seconds ago
gros.3  Pending 4 seconds ago "no suitable node (insufficient resources on 3 nodes)"
gros.4 manager1 Running 4 seconds ago
```

Une tâche par nœud, la quatrième attend : Swarm additionne les **réservations**, sans regarder la mémoire **réellement** utilisée (un `sleep` consomme quelques centaines de Kio). Une réservation de 3 processeurs est impossible sur des nœuds qui en ont 2 : `Pending` avec le même message.

> 📌 **À retenir** : sans réservations, Swarm place les tâches sans tenir compte des ressources, et peut surcharger un nœud. Avec des réservations réalistes (la consommation habituelle du service), il refuse de placer une tâche là où elle manquerait de ressources. Prévoyez aussi la **marge** pour la perte d'un nœud et pour `start-first`.

#### Les limites : le noyau tranche

Une tâche limitée à 32 Mio qui en consomme 100 :

```bash
docker service create --detach --name oom --constraint node.hostname==manager1 --limit-memory 32M alpine:3.22 sh -c 'head -c 100000000 /dev/zero | tail'
docker service ps oom --format '{{.Name}} {{.DesiredState}} {{.CurrentState}} {{.Error}}' | head -3
sudo journalctl -k --since "-20s" | grep oom-kill
```

```
oom.1 Running Running less than a second ago
oom.1 Shutdown Failed 5 seconds ago "task: non-zero exit (137)"
oom.1 Shutdown Failed 11 seconds ago "task: non-zero exit (137)"
Oct 20 09:39:02 manager1 kernel: oom-kill:constraint=CONSTRAINT_MEMCG,nodemask=(null),cpuset=docker-f60e96536a…
```

Code **137** (128 + 9 : `SIGKILL`), `CONSTRAINT_MEMCG` dans le journal du noyau : le processus a dépassé la limite de son cgroup. Swarm crée une nouvelle tâche, qui sera tuée à son tour : une limite trop basse se traduit par des **redémarrages en boucle**.

> 💡 `docker inspect` d'un conteneur tué affiche `OOMKilled=true`… pas toujours : sur le laboratoire, un des deux conteneurs tués affichait `OOMKilled=false` (le processus tué, `tail`, n'était pas le processus principal). Le code 137 et le journal du noyau sont plus fiables.

| Règle | Pourquoi |
|---|---|
| Réservation ≈ consommation **habituelle** | Placement réaliste |
| Limite mémoire ≈ consommation **maximale** + marge | Protège le nœud sans tuer l'application en pointe |
| Limite CPU plutôt généreuse | Un dépassement de CPU **ralentit** (bridage) ; un dépassement de mémoire **tue** |
| Toujours une limite mémoire en production | Une fuite de mémoire d'un service ne doit pas faire tomber le nœud et tous ses autres services |

---

## Résumé

- Un **service** décrit un état désiré ; `create`/`update`/`rollback`/`scale`/`ps`/`inspect`/`logs`. Une **stack** (`docker stack deploy -c fichier nom`) déploie un fichier Compose entier ; on modifie le fichier et on redéploie ; `--prune` retire les services disparus. `build`, `container_name`, `restart`, `privileged`, `depends_on`, `network_mode` sont ignorés.
- **Images** : depuis un registry en production (empreinte enregistrée) ; une image locale fonctionne si chaque nœud l'a, avec un avertissement.
- **Mode répliqué** (N tâches, `scale`) ou **global** (une par nœud éligible, pas de `scale`). Une mise à l'échelle manuelle est écrasée par le prochain `stack deploy`.
- **Mise à jour progressive** : `parallelism` (1), `delay` (0s), `order` (`stop-first`), `monitor` (5s), `failure_action` (`pause`), `max_failure_ratio` (0). Mesuré : `stop-first` sur une réplique = 8 s d'interruption ; `start-first` = aucune, si un contrôle de santé dit quand l'application est prête et si une place est libre.
- **Échec** = tâche arrêtée ou malade pendant `monitor`. `pause` (code 1), `continue`, `rollback`. Un défaut qui apparaît après `monitor` n'est pas vu.
- **Rollback** manuel : `docker service rollback`, **un seul** niveau d'historique. Automatique : `failure_action: rollback`, politique `rollback_config` ; la commande sort avec le code **0** : vérifier `UpdateStatus.State`. Le fichier de la stack peut alors diverger du cluster.
- **Contrôle de santé** : une tâche n'est `running`, n'entre dans le routing mesh et ne valide un lot de mise à jour qu'une fois **saine** ; malade, elle est remplacée.
- **Placement** : contraintes (obligatoires, `==`/`!=`, cumulées), préférences `spread` (hiérarchiques), `max_replicas_per_node` (nouveaux placements seulement). **Réservations** = comptabilité pour le placement (`insufficient resources`) ; **limites** = plafonds cgroups (OOM : code 137).

---

## Glossaire

| Terme | Définition |
|---|---|
| **Contrainte de placement** | Condition obligatoire sur un nœud pour qu'il reçoive une tâche |
| **Contrôle de santé** (*health check*) | Commande exécutée régulièrement dans le conteneur pour vérifier qu'il peut servir |
| **Échec de mise à jour** | Nouvelle tâche arrêtée ou malade pendant la période de surveillance |
| **Mode global** | Une tâche par nœud éligible |
| **Mode répliqué** | Un nombre fixé de tâches, réparties par l'ordonnanceur |
| **Mise à jour progressive** (*rolling update*) | Remplacement des tâches par lots, avec vérification entre les lots |
| **Monitor** | Durée de surveillance d'une nouvelle tâche pendant une mise à jour |
| **Ordonnanceur** (*scheduler*) | Composant des managers qui choisit le nœud de chaque tâche |
| **Préférence de placement** | Répartition équitable des tâches entre les valeurs d'un label (`spread`) |
| **Réservation** | Ressource comptée comme indisponible sur le nœud qui accueille la tâche |
| **Limite** | Plafond de ressources appliqué au conteneur par les cgroups |
| **Retour arrière** (*rollback*) | Retour à la spécification précédente d'un service |
| **Service** | État désiré d'un ensemble de tâches identiques |
| **Stack** | Ensemble de services, réseaux, volumes, secrets et configs décrits dans un fichier Compose |
| **Tâche** (*task*) | Unité de placement : un conteneur sur un nœud, avec son état |
| **`start-first` / `stop-first`** | Ordre de remplacement d'une tâche : démarrer la nouvelle avant ou après l'arrêt de l'ancienne |

---

## Travaux pratiques

> Prérequis : les trois VM, un cluster Swarm `manager1` (manager) + `worker1`, `worker2` (workers). Les images `formation/web:1` à `4` sont construites sur chaque nœud (sinon : `~/demos/avance/06/construire.sh` sur chacun). Les commandes `docker service` et `docker stack` s'exécutent sur `manager1`.
>
> Solutions : [Exercices/06_OrchestrationAvecDockerSwarm.md](Exercices/06_OrchestrationAvecDockerSwarm.md)

### TP 1 — Services : créer, consulter, modifier

1. Créez le service `web` (3 répliques de `formation/web:1`, port 8080). Pourquoi la progression reste-t-elle quelques secondes à `0 out of 3` ? Quel avertissement s'affiche, et pourquoi ?
2. Affichez les tâches, la spécification résumée, les journaux du service. Quelles sont les valeurs par défaut de la mise à jour ?
3. Ajoutez une variable d'environnement au service. Que se passe-t-il pour les tâches ? Et avec `docker service update --force` sans rien changer ?

### TP 2 — Modes et mise à l'échelle

1. Créez un service global `agent` et un service global `agent-workers` limité aux workers. Combien de tâches chacun ?
2. Passez `web` à 6 répliques et `agent` à 3 en une commande. Que se passe-t-il ?
3. Passez `web` à 0 réplique. Le service existe-t-il encore ? Le port répond-il ? Revenez à 4 répliques.
4. Passez `worker1` en `drain`, puis en `active`. Comparez le sort des tâches `web` et `agent`.

### TP 3 — Mise à jour progressive : mesurer

1. Lancez `~/demos/avance/06/charge.sh 45` dans un second terminal, puis mettez `web` (4 répliques) à jour vers `formation/web:2`. Y a-t-il des erreurs ? Combien de temps dure la mise à jour ?
2. Ramenez `web` à une réplique de `formation/web:1`. Refaites la mise à jour vers `v2` en `stop-first`, puis revenez à `v1` en `start-first`. Comparez.
3. Recommencez le `start-first` vers `v2` avec `--no-healthcheck`. Expliquez.
4. Calculez la durée d'une mise à jour de 12 répliques, `parallelism: 3`, `delay: 10s`, démarrage de 5 s, `monitor: 10s`.

### TP 4 — Échecs et retour arrière

1. Avec 4 répliques et les réglages par défaut, mettez `web` à jour vers `formation/web:3`. Que se passe-t-il ? Le service est-il interrompu ? Quel est le code de sortie de la commande ? Que contient `UpdateStatus` ?
2. Revenez en arrière manuellement. Relancez `docker service rollback` une seconde fois : que se passe-t-il ? Revenez à `v1`.
3. Mettez `web` à jour vers `formation/web:4` avec `--update-failure-action rollback`. Combien de temps faut-il ? Quel est le code de sortie ? Écrivez un test qui ferait échouer un script de déploiement.
4. Créez un service `mon` (`alpine:3.22`, `sleep infinity`, 2 répliques, `--update-failure-action rollback`). Mettez-le à jour vers `sh -c 'sleep 8; exit 1'` avec le `monitor` par défaut, puis avec `--update-monitor 20s`. Expliquez.

### TP 5 — Contrôles de santé

1. Créez un service `sante` sur `manager1` dont le contrôle de santé échoue si le fichier `/tmp/ko` existe. Créez ce fichier dans le conteneur et chronométrez le remplacement de la tâche.
2. Pourquoi un contrôle de santé qui interroge la base de données est-il dangereux ?
3. Quelles sont les quatre façons dont le contrôle de santé influence Swarm ?

### TP 6 — La stack complète

1. Lisez `~/demos/avance/06/stack.yaml`. Posez les labels `zone=a` sur `manager1` et `zone=b` sur les workers, puis déployez la stack `demo`. Vérifiez la répartition, les ressources et la politique de mise à jour enregistrées.
2. Passez l'image à `formation/web:2` dans le fichier et redéployez en mesurant la disponibilité.
3. Passez l'image à `formation/web:4` et redéployez avec `--detach=false`. Quel est le code de sortie ? Quelle image tourne ? Que dit le fichier ?
4. Retirez le service `agent` du fichier, redéployez, puis redéployez avec `--prune`.
5. Ajoutez au fichier `build: .`, `container_name` et `restart: always`. Que dit `docker stack deploy` ?

### TP 7 — Placement et ressources

1. Créez un service de 6 répliques interdit aux managers et limité à Linux. Ajoutez une contrainte `node.role==worker` au service `web` existant : que deviennent ses tâches ?
2. Posez des labels `rack` (`r1`, `r2`, `r3`) et créez un service de 8 répliques réparti par zone puis par baie. Expliquez la répartition.
3. Créez un service de 4 répliques qui réservent chacune 1 Gio de mémoire. Expliquez. Même question avec une réservation de 3 processeurs.
4. Créez un service limité à 32 Mio de mémoire qui en consomme 100 (`sh -c 'head -c 100000000 /dev/zero | tail'`). Que se passe-t-il ? Comment le prouver ?
5. Passez `web` (4 répliques, `start-first`) à `--replicas-max-per-node 1`. Que constatez-vous ? Puis forcez une mise à jour (avec `timeout 60`). Expliquez.

### Nettoyage

Supprimez la stack et les services, puis démontez le cluster (`docker swarm leave --force` sur chaque nœud, en commençant par les workers ; `docker network rm docker_gwbridge`).

---

➡️ **Chapitre suivant** : [7. Réseau avancé](07_ReseauAvance.md)
