# Chapitre 9 — Monitoring / Observabilité

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - distinguer les **trois piliers de l'observabilité** (métriques, logs, traces) et savoir lequel répond à quelle question ;
> - lire les **métriques** en direct avec `docker stats`, puis les collecter dans la durée avec **cAdvisor**, **node-exporter** et **Prometheus** ;
> - écrire des requêtes **PromQL** et construire des **tableaux de bord Grafana** ;
> - choisir un **driver de logs** et **centraliser** les journaux avec **Loki** (ou la pile **ELK**) ;
> - interroger les logs en **LogQL** ;
> - définir des **règles d'alerte** dans Prometheus et les router avec **Alertmanager**.

> 💡 Prérequis : partie 1, chapitres 4 (`docker stats`, `docker logs`) et 9 (résolution d'incidents) ; partie 2, chapitre 1 ([1.2.1 limites de ressources](01_AdministrationDocker.md), [1.2.3 drivers de logs](01_AdministrationDocker.md)) et chapitre 6 (services, stacks). Le laboratoire est `manager1` ; la pile d'observabilité est un projet Compose dans `~/demos/avance/09/observabilite/`. Les interfaces web (Prometheus, Grafana) s'ouvrent dans le navigateur du formateur.

---

## Sommaire

- [9.1. Métriques](#91-métriques)
  - [9.1.1. `docker stats`](#911-docker-stats)
  - [9.1.2. cAdvisor et Prometheus](#912-cadvisor-et-prometheus)
  - [9.1.3. Tableaux de bord Grafana](#913-tableaux-de-bord-grafana)
- [9.2. Logs](#92-logs)
  - [9.2.1. Drivers de logs](#921-drivers-de-logs)
  - [9.2.2. Centralisation des logs (Loki, ELK)](#922-centralisation-des-logs-loki-elk)
- [9.3. Alerting](#93-alerting)
  - [9.3.1. Définition des alertes](#931-définition-des-alertes)
  - [9.3.2. Alertmanager](#932-alertmanager)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 9.1. Métriques

### L'observabilité en trois piliers

Surveiller une application conteneurisée, c'est répondre à trois questions différentes, chacune servie par un type de donnée :

| Pilier | Question | Donnée | Outils |
|---|---|---|---|
| **Métriques** | *Combien ?* (CPU, mémoire, requêtes/s, erreurs/s) | Séries temporelles de nombres | cAdvisor, Prometheus, Grafana |
| **Logs** | *Que s'est-il passé ?* (messages, erreurs, accès) | Lignes de texte horodatées | drivers de logs, Loki, ELK |
| **Traces** | *Où est passé le temps ?* (parcours d'une requête entre services) | Arbres de spans | Jaeger, Tempo, OpenTelemetry |

> 💡 Ce chapitre traite les **métriques** (9.1) et les **logs** (9.2), les deux premiers piliers, puis l'**alerting** (9.3) qui les exploite. Les **traces** relèvent du *tracing distribué* (OpenTelemetry) : utiles dès qu'une requête traverse plusieurs services (microservices, chapitre 4), elles dépassent le cadre de cette formation.

Une **métrique** est une mesure numérique répétée dans le temps : « mémoire du conteneur `web` », relevée toutes les 10 secondes, forme une **série temporelle**. L'enjeu est de passer d'une photo instantanée (`docker stats`) à un historique interrogeable (Prometheus) et visualisable (Grafana).

### 9.1.1. `docker stats`

La commande intégrée `docker stats` affiche en **temps réel** la consommation de chaque conteneur, lue directement dans les **cgroups** (partie 1, chapitre 1 ; partie 2, [1.2.1](01_AdministrationDocker.md)).

```bash
# manager1 — un instantané (sans --no-stream, l'affichage se rafraîchit en continu)
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.NetIO}}'
```

```
NAME       CPU %     MEM USAGE / LIMIT     NET I/O
capteur    0.01%     20.84MiB / 1.927GiB   7.17kB / 3.18kB
cadvisor   0.21%     30.59MiB / 1.927GiB   36.5kB / 1.09MB
charge     83.97%    4.316MiB / 1.927GiB   1.36GB / 619MB
web        19.22%    3.91MiB / 1.927GiB    619MB / 1.36GB
prometheus 0.00%     40.64MiB / 1.927GiB   843kB / 36.2kB
grafana    0.26%     294MiB / 1.927GiB     23.8MB / 411kB
```

| Colonne | Signification |
|---|---|
| `CPU %` | Part de CPU consommée (100 % = **un** cœur ; peut dépasser 100 % sur plusieurs cœurs) |
| `MEM USAGE / LIMIT` | Mémoire utilisée / limite (la **limite** est celle du cgroup, ou la RAM de l'hôte sans `--memory`) |
| `NET I/O`, `BLOCK I/O` | Octets reçus/émis sur le réseau, lus/écrits sur le disque |
| `PIDS` | Nombre de processus/threads |

`docker stats` est parfait pour un **diagnostic ponctuel**, mais il a trois limites qui justifient tout le reste du chapitre :

> ⚠️ `docker stats` ne garde **aucun historique** (impossible de voir « hier à 3 h »), ne couvre **qu'un seul hôte** (pas tout un cluster), et n'émet **aucune alerte**. Pour surveiller dans la durée, il faut **collecter**, **stocker** et **visualiser** les métriques.

> 💡 La même information est disponible par l'**API** (`docker stats` sans format lit `/containers/<id>/stats`) et, en Swarm, nœud par nœud. Les orchestrateurs et les sondes de supervision s'appuient dessus, mais la solution d'échelle est un collecteur dédié.

### 9.1.2. cAdvisor et Prometheus

#### Le modèle Prometheus

**Prometheus** est la référence de la métrologie des conteneurs. Son modèle est le **pull** (tirage) : Prometheus va **lui-même** chercher (`scrape`) les métriques sur des **cibles** (*targets*) qui les exposent en HTTP, au format texte, sur un chemin `/metrics`.

```
                    ┌──────────────┐  scrape /metrics   ┌──────────────┐
                    │  cAdvisor    │ ◀───────────────── │              │
   conteneurs ────▶ │  :8080       │     toutes les     │  Prometheus  │ ──▶ PromQL
   (cgroups)        ├──────────────┤       10 s         │  (TSDB)      │     (API, UI)
   hôte ──────────▶ │ node-exporter│ ◀───────────────── │  :9090       │ ──▶ alertes (9.3)
                    │  :9100       │                    └──────┬───────┘
                    └──────────────┘                           │ datasource
                                                               ▼
                                                        ┌──────────────┐
                                                        │   Grafana    │ (9.1.3)
                                                        └──────────────┘
```

Chaque composant a un rôle précis :

| Composant | Rôle | Exporte |
|---|---|---|
| **cAdvisor** (*Container Advisor*, Google) | Mesure la consommation **par conteneur** (CPU, mémoire, réseau, disque) | `container_*` |
| **node-exporter** (Prometheus) | Mesure la consommation de l'**hôte** (CPU, RAM, disque, charge) | `node_*` |
| **Prometheus** | Scrape les cibles, **stocke** les séries, évalue PromQL et les règles d'alerte | — |

Une **métrique** Prometheus a un **nom** et des **labels** (étiquettes) :

```
container_memory_usage_bytes{image="docker.io/library/nginx:1.28-alpine", id="/system.slice/docker-…"} 4255744
└────────── nom ──────────┘ └──────────────────── labels ────────────────────┘        └ valeur ┘
```

#### Déployer la pile et vérifier les cibles

La pile est un projet Compose (`~/demos/avance/09/observabilite/`) ; `prometheus.yml` déclare les cibles :

```yaml
scrape_configs:
  - job_name: prometheus
    static_configs: [{ targets: ['localhost:9090'] }]   # Prometheus se surveille lui-même
  - job_name: node
    static_configs: [{ targets: ['node-exporter:9100'] }]
  - job_name: cadvisor
    static_configs: [{ targets: ['cadvisor:8080'] }]
```

```bash
# manager1 — dans ~/demos/avance/09/observabilite/
docker compose up -d
# état des cibles (doivent être "up")
curl -s localhost:9090/api/v1/targets | jq -r '.data.activeTargets[] | "\(.labels.job) \(.health)"'
```

```
prometheus up
node up
cadvisor up
```

#### Interroger : PromQL

**PromQL** (*Prometheus Query Language*) interroge les séries. Les requêtes se testent dans l'interface web (`http://192.168.56.111:9090`) ou par l'API :

```bash
# manager1 — mémoire des conteneurs issus de l'image nginx
curl -s --data-urlencode \
  'query=container_memory_usage_bytes{image="docker.io/library/nginx:1.28-alpine"}' \
  localhost:9090/api/v1/query | jq -r '.data.result[] | "\(.metric.image)  \(.value[1]) octets"'
```

```
docker.io/library/nginx:1.28-alpine  4255744 octets
```

```bash
# Taux d'utilisation CPU (cœurs) d'une image, calculé sur 1 min
curl -s --data-urlencode \
  'query=sum(rate(container_cpu_usage_seconds_total{image="docker.io/nicolaka/netshoot:latest"}[1m]))' \
  localhost:9090/api/v1/query | jq -r '.data.result[0].value[1]'
# Les 3 images les plus gourmandes en mémoire
curl -s --data-urlencode \
  'query=topk(3, sum by (image)(container_memory_usage_bytes{image!=""}))' \
  localhost:9090/api/v1/query | jq -r '.data.result[] | "\(.metric.image)  \(.value[1])"'
```

```
0.5767195407655955
docker.io/grafana/grafana:12.2.0  726228992
docker.io/grafana/loki:3.5.5  478871552
docker.io/grafana/promtail:3.5.5  233226240
```

| Fonction PromQL | Usage |
|---|---|
| `rate(compteur[1m])` | Taux par seconde d'un **compteur** (qui ne fait que croître), sur une fenêtre |
| `sum by (label)(…)` | Agrège en regroupant par un label |
| `topk(n, …)` | Les `n` séries aux plus grandes valeurs |
| `histogram_quantile(0.95, …)` | Un **centile** (p95) à partir d'un histogramme (latences) |
| `absent(série)` | 1 si la série **n'existe pas** (utile pour détecter une cible disparue) |

> 📌 **À retenir** : les métriques finissant par `_total` sont des **compteurs** cumulatifs : on ne les lit presque jamais directement, mais à travers `rate()` ou `increase()`, qui donnent une **vitesse** (requêtes/s, CPU/s). Les métriques de type **gauge** (`..._bytes`, `..._usage`) se lisent directement.

#### Ce qui a changé avec Docker 29

cAdvisor enrichit normalement ses métriques avec le **nom** et l'**image** du conteneur en lisant les métadonnées du **magasin d'images classique** (`/var/lib/docker/image/overlayfs/layerdb/…`). Or, **depuis Docker 29, le magasin d'images containerd est le défaut** (partie 2, chapitre 2) : ce répertoire n'existe plus, et cAdvisor échoue à identifier chaque conteneur :

```
E manager.go:1116] Failed to create existing container: /system.slice/docker-<id>.scope:
  failed to identify the read-write layer ID for container "<id>".
  - open /rootfs/var/lib/docker/image/overlayfs/layerdb/mounts/<id>/mount-id: no such file or directory
```

C'est un problème connu et non résolu de cAdvisor (*issue* [#3643](https://github.com/google/cadvisor/issues/3643)). Conséquence pratique : le label **`name="web"`** (nom convivial) **disparaît**. Deux parades, celle du laboratoire étant la première :

1. **Faire lire containerd à cAdvisor** (`--containerd=/run/containerd/containerd.sock --containerd-namespace=moby`) : les métriques par conteneur reviennent, étiquetées par leur **image** (`image="…"`) et leur **identifiant** (`id`, `name="<id>"`), mais sans le nom convivial. C'est la configuration du laboratoire : on interroge par **image**.
2. Rétablir le **magasin d'images classique** sur le daemon (`"features": { "containerd-snapshotter": false }` dans `daemon.json`) : cAdvisor retrouve `name` et `image`, au prix d'un comportement non standard pour Docker 29.

Jusqu'à Docker 28 (magasin classique), les exemples s'écrivaient `container_memory_usage_bytes{name="web"}`. Depuis Docker 29, on écrit `…{image="docker.io/library/nginx:1.28-alpine"}` ou l'on filtre sur `id`.

> 💡 Les **logs**, eux, conservent le nom convivial du conteneur : Promtail le lit par l'**API Docker** (voir [9.2.2](#922-centralisation-des-logs-loki-elk)), et non par le magasin d'images. Cette asymétrie — logs par nom, métriques par image — est propre à Docker 29.

### 9.1.3. Tableaux de bord Grafana

Prometheus stocke et interroge, mais sa page web est spartiate. **Grafana** est l'outil de **visualisation** : il se connecte à une ou plusieurs **sources de données** (*datasources*) — Prometheus, Loki… — et affiche des **tableaux de bord** (*dashboards*) composés de **panneaux** (*panels*).

On **provisionne** les sources de données par un fichier, pour que Grafana soit prêt dès le démarrage (pas de clic manuel) :

```yaml
# grafana/provisioning/datasources/sources.yml
apiVersion: 1
datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
  - name: Loki
    type: loki
    access: proxy
    url: http://loki:3100
```

```bash
# manager1 — Grafana est prêt, les deux sources sont déclarées
curl -s localhost:3000/api/health | jq -c '{database, version}'
curl -s -u admin:formation localhost:3000/api/datasources | jq -r '.[] | "\(.name) \(.type) \(.url)"'
```

```
{"database":"ok","version":"12.2.0"}
Prometheus prometheus http://prometheus:9090
Loki loki http://loki:3100
```

L'interface s'ouvre sur `http://192.168.56.111:3000` (compte `admin` / `formation`). Un panneau contient une requête PromQL (par exemple `topk(5, sum by (image)(rate(container_cpu_usage_seconds_total[1m])))`) et un mode d'affichage (courbe, jauge, tableau).

| Notion Grafana | Rôle |
|---|---|
| **Datasource** | Connexion à une base de métriques/logs (Prometheus, Loki, …) |
| **Dashboard** | Ensemble de panneaux, décrit par un **JSON** versionnable |
| **Panel** | Un graphique, alimenté par une requête (PromQL, LogQL) |
| **Variable** | Valeur choisie en haut du tableau de bord (ex. le conteneur), réutilisée dans les requêtes |

> 💡 On **n'écrit pas** les tableaux de bord à la main : on **importe** ceux de la communauté (grafana.com/dashboards) par leur numéro — par exemple **193** (Docker/cAdvisor) ou **1860** (Node Exporter Full) — puis on les adapte. Avec Docker 29 (voir [9.1.2](#912-cadvisor-et-prometheus)), les panneaux qui regroupent par `name` sont à ajuster pour regrouper par `image` ou `id`.

> 📌 **À retenir** : Prometheus est la **source de vérité** des métriques (collecte, stockage, requêtes, alertes) ; Grafana n'est que la **vitrine**. On peut remplacer Grafana sans toucher aux données. Provisionnez les sources et les tableaux de bord **par fichier** : un Grafana doit être reconstructible à l'identique.

---

## 9.2. Logs

### 9.2.1. Drivers de logs

Docker capture `stdout` et `stderr` du processus principal de chaque conteneur et les confie à un **driver de logs**. Ce mécanisme, ses drivers (`json-file`, `local`, `journald`, `syslog`, `fluentd`, `gelf`…) et leurs options ont été étudiés en détail en **partie 2, [chapitre 1.2.3](01_AdministrationDocker.md)**. On n'en rappelle ici que l'essentiel sous l'angle de la **centralisation**.

```bash
# manager1 — driver par défaut et drivers disponibles
docker info -f '{{.LoggingDriver}} | {{json .Plugins.Log}}'
```

```
json-file | ["awslogs","fluentd","gcplogs","gelf","journald","json-file","local","splunk","syslog"]
```

Deux stratégies pour sortir les logs de l'hôte :

```
 A. Driver RÉSEAU : le daemon envoie directement les logs            B. Agent COLLECTEUR : un agent lit les logs locaux
    ┌───────────┐  fluentd/gelf/syslog   ┌──────────────┐              ┌───────────┐  json-file   ┌──────────┐  push  ┌──────┐
    │ conteneur │ ─────────────────────▶ │ Fluentd/Loki │              │ conteneur │ ───────────▶ │ Promtail │ ─────▶ │ Loki │
    └───────────┘                        └──────────────┘              └───────────┘   (fichier)   └──────────┘        └──────┘
    + simple          - si la cible tombe, le conteneur              + découplé : la panne du collecteur
                        peut se bloquer (voir ch. 1.2.3)               ne bloque pas le conteneur
```

| Stratégie | Driver du conteneur | Avantage | Inconvénient |
|---|---|---|---|
| **A. Driver réseau** | `fluentd`, `gelf`, `syslog`, `awslogs`… | Pas d'agent à déployer | Un driver bloquant peut geler le conteneur si la cible est injoignable (d'où le mode `non-blocking`, chapitre 1) |
| **B. Agent collecteur** | `json-file` ou `local` (défaut) | Découplé, résilient, `docker logs` fonctionne toujours | Un agent (Promtail, Fluent Bit…) à déployer sur chaque hôte |

> 📌 **À retenir** : la stratégie **B** (garder `json-file`/`local` et ajouter un **agent**) est la plus répandue et la plus robuste : les logs restent lisibles localement (`docker logs`), et la chute du système de centralisation ne bloque jamais les applications. C'est celle du laboratoire, avec **Promtail** et **Loki**.

### 9.2.2. Centralisation des logs (Loki, ELK)

#### Loki : « Prometheus, mais pour les logs »

**Loki** (Grafana Labs) applique aux logs la philosophie de Prometheus : il n'indexe **pas** le contenu des messages (contrairement à Elasticsearch), mais seulement un petit jeu de **labels** (conteneur, flux, nœud…). Résultat : léger, peu coûteux, et interrogeable en **LogQL**, un langage proche de PromQL. Un agent, **Promtail**, lit les logs et les **pousse** (*push*) vers Loki.

Promtail découvre les conteneurs par l'**API Docker** (`docker_sd_configs`), ce qui lui donne — contrairement à cAdvisor — le **nom** du conteneur :

```yaml
# promtail-config.yml (extrait)
scrape_configs:
  - job_name: conteneurs
    docker_sd_configs:
      - host: unix:///var/run/docker.sock       # découverte via l'API Docker
    relabel_configs:
      - source_labels: ['__meta_docker_container_name']
        regex: '/(.*)'
        target_label: conteneur                 # label "conteneur" = nom convivial
      - source_labels: ['__meta_docker_container_log_stream']
        target_label: flux                       # stdout / stderr
```

```bash
# manager1 — quels conteneurs Loki connaît-il, et leurs logs ?
curl -s 'localhost:3100/loki/api/v1/label/conteneur/values' | jq -r '.data[]'
```

```
alertmanager
cadvisor
capteur
grafana
loki
prometheus
promtail
web
```

```bash
# manager1 — LogQL : les 3 derniers logs du conteneur web
END=$(date +%s)000000000; START=$(date -d '-5 min' +%s)000000000
curl -sG 'localhost:3100/loki/api/v1/query_range' \
  --data-urlencode 'query={conteneur="web"}' \
  --data-urlencode "start=$START" --data-urlencode "end=$END" --data-urlencode 'limit=3' \
  | jq -r '.data.result[].values[][1]'
```

```
172.18.0.9 - - [22/Oct/2026:10:32:22 +0000] "GET / HTTP/1.1" 200 615 "-" "Wget" "-"
172.18.0.9 - - [22/Oct/2026:10:32:22 +0000] "GET / HTTP/1.1" 200 615 "-" "Wget" "-"
172.18.0.9 - - [22/Oct/2026:10:32:22 +0000] "GET / HTTP/1.1" 200 615 "-" "Wget" "-"
```

LogQL combine une **sélection par labels** `{…}` et des **filtres** sur le texte, et sait transformer des logs en métriques :

| LogQL | Résultat |
|---|---|
| `{conteneur="web"}` | Tous les logs du conteneur `web` |
| `{conteneur="web"} |= "200"` | … contenant `200` (`!=` exclut, `|~` filtre par expression régulière) |
| `{flux="stderr"}` | Tout ce qui est écrit sur la sortie d'erreur, tous conteneurs |
| `sum(count_over_time({conteneur="web"} |= "200" [1m]))` | **Nombre** de requêtes 200 par minute (un log devient une métrique) |

L'interface se fait dans **Grafana** (source de données Loki, onglet « Explore ») : on visualise logs et métriques au même endroit.

#### ELK / Elastic Stack

L'alternative historique est la pile **ELK** : **Elasticsearch** (stockage et **indexation plein texte**), **Logstash** (collecte et transformation), **Kibana** (visualisation) — souvent avec **Beats** (agents légers, `Filebeat`) à la place de Logstash sur les hôtes.

| | **Loki** | **ELK / Elastic Stack** |
|---|---|---|
| Indexation | Labels seulement (contenu non indexé) | **Plein texte** (toute ligne indexée) |
| Ressources | Légères | **Lourdes** (Elasticsearch : RAM, disque, JVM) |
| Recherche | Rapide par labels, plus lente en plein texte | Très puissante en plein texte |
| Visualisation | Grafana | Kibana |
| Idéal pour | Logs de conteneurs corrélés aux métriques | Recherche analytique sur gros volumes |

> 💡 Le choix dépend du besoin : **Loki** si vous voulez corréler logs et métriques dans Grafana à moindre coût (le cas le plus fréquent en conteneurs) ; **ELK** si vous faites de la **recherche analytique** sur de gros volumes de texte (SIEM, audit). Les deux se nourrissent des mêmes drivers/agents vus en [9.2.1](#921-drivers-de-logs).

> ⚠️ Promtail (et la plupart des agents) ont besoin du **socket Docker** (`/var/run/docker.sock`) pour découvrir les conteneurs. Comme vu au [chapitre 8](08_Securite.md#813-éviter---privileged-et-lexposition-du-socket-docker), c'est un accès **sensible** : montez-le en lecture seule et traitez l'agent comme un composant privilégié, ou passez par un proxy de socket filtrant.

---

## 9.3. Alerting

Collecter et visualiser ne suffit pas : personne ne regarde les écrans à 3 h du matin. L'**alerting** déclenche une notification **automatique** quand une métrique franchit un seuil. Dans l'écosystème Prometheus, le travail est séparé en deux :

```
 ┌──────────────┐  règle PromQL vraie pendant « for »   ┌───────────────┐  route + groupe  ┌───────────┐
 │  Prometheus  │ ───────────────────────────────────▶ │  Alertmanager  │ ───────────────▶ │ messagerie │
 │ (évalue)     │        alerte « firing »             │ (regroupe,     │                  │ webhook,   │
 └──────────────┘                                       │  route, tait)  │                  │ e-mail…    │
     9.3.1                                                    9.3.2        └───────────┘
```

- **Prometheus** **évalue** les règles et décide qu'une alerte est active ;
- **Alertmanager** **reçoit** les alertes, les **regroupe**, les **route** vers les bons destinataires, **déduplique** et sait les **taire**.

### 9.3.1. Définition des alertes

Une **règle d'alerte** est une requête PromQL qui, lorsqu'elle renvoie un résultat **pendant une durée** (`for`), fait passer l'alerte de l'état *pending* à *firing* :

```yaml
# prometheus/alertes.yml
groups:
  - name: demo
    rules:
      - alert: CibleInjoignable
        expr: up == 0                      # "up" vaut 0 quand une cible ne répond plus
        for: 20s                           # … pendant au moins 20 s (évite les faux positifs)
        labels: { severity: critique }
        annotations:
          summary: "La cible {{ $labels.job }} ({{ $labels.instance }}) ne répond plus"

      - alert: ConteneurCpuEleve
        expr: sum by (image) (rate(container_cpu_usage_seconds_total{image!=""}[1m])) > 0.3
        for: 20s
        labels: { severity: avertissement }
        annotations:
          summary: "L'image {{ $labels.image }} consomme plus de 0,3 CPU"
```

| Champ | Rôle |
|---|---|
| `expr` | La requête PromQL ; l'alerte est **candidate** tant qu'elle renvoie des séries |
| `for` | Durée pendant laquelle `expr` doit rester vraie avant de passer en *firing* (anti-rebond) |
| `labels` | Étiquettes **ajoutées** à l'alerte (ex. `severity`), utilisées par Alertmanager pour router |
| `annotations` | Texte lisible (`summary`, `description`), avec des variables `{{ $labels.x }}` |

```bash
# manager1 — on coupe node-exporter pour déclencher l'alerte, puis on lit l'état
docker stop node-exporter
sleep 35
curl -s localhost:9090/api/v1/alerts \
  | jq -r '.data.alerts[] | "\(.labels.alertname) [\(.state)] \(.labels.severity) — \(.annotations.summary)"'
docker start node-exporter
```

```
CibleInjoignable [firing] critique — La cible node (node-exporter:9100) ne répond plus
ConteneurCpuEleve [firing] avertissement — L'image docker.io/nicolaka/netshoot:latest consomme plus de 0,3 CPU
```

**Constat** : deux alertes sont *firing* — la cible `node` coupée, et le conteneur de charge (`netshoot`) qui dépasse 0,3 CPU. Une alerte passe d'abord par l'état **pending** (la condition est vraie mais `for` n'est pas écoulé), puis **firing**.

> 💡 La durée `for` est essentielle : sans elle, le moindre pic transitoire déclenche une alerte. Un bon seuil se règle en observant l'historique dans Grafana avant de fixer la valeur.

### 9.3.2. Alertmanager

**Alertmanager** reçoit les alertes *firing* de Prometheus et décide **qui** prévenir, **comment** et **quand**. Sa configuration définit un arbre de **routage** et des **récepteurs** (*receivers*) :

```yaml
# alertmanager/alertmanager.yml
route:
  receiver: capteur          # destinataire par défaut
  group_wait: 2s             # attendre un peu pour regrouper les alertes qui arrivent ensemble
  group_interval: 5s         # délai entre deux envois d'un même groupe
  repeat_interval: 1h        # ré-émettre une alerte encore active au bout d'1 h
receivers:
  - name: capteur
    webhook_configs:
      - url: http://capteur:8080/      # un webhook (ici un petit récepteur de démonstration)
        send_resolved: true            # notifier aussi quand l'alerte se résout
```

```bash
# manager1 — les alertes reçues par Alertmanager, et leur livraison au récepteur
curl -s localhost:9093/api/v2/alerts | jq -r '.[] | "\(.labels.alertname) \(.status.state)"'
docker logs capteur 2>&1 | grep ALERTE
```

```
CibleInjoignable active
ConteneurCpuEleve active
ALERTE firing   CibleInjoignable     critique
```

**Constat** : Alertmanager a reçu les alertes (`active`) et les a **livrées** au récepteur webhook, qui les journalise. Dans la réalité, le récepteur est une messagerie d'équipe, un e-mail ou un système d'astreinte.

| Fonction d'Alertmanager | Rôle |
|---|---|
| **Routage** (`route`) | Diriger selon les labels (`severity`, équipe…) vers le bon récepteur |
| **Regroupement** (`group_by`) | Réunir des alertes liées en **une** notification (évite 100 messages pour une panne de nœud) |
| **Déduplication** | Plusieurs Prometheus envoyant la même alerte → une seule notification |
| **Inhibition** | Taire une alerte si une autre, plus grave, est déjà active (nœud mort → taire ses conteneurs) |
| **Silence** (*silence*) | Couper temporairement une alerte (maintenance planifiée), via l'interface `:9093` |
| **Récepteurs** | `webhook`, `email`, `slack`, `pagerduty`, `opsgenie`, `telegram`… |

> 📌 **À retenir** : **Prometheus décide** (la règle et son `for`), **Alertmanager distribue** (routage, regroupement, inhibition, silences). Cette séparation permet d'avoir plusieurs Prometheus et un seul point de notification, cohérent et sans doublons.

> ⚠️ Testez vos alertes **et** leur acheminement : une règle correcte dont les notifications n'arrivent jamais (mauvais récepteur, cible injoignable) donne une fausse impression de sécurité. Provoquez une panne de temps en temps pour vérifier toute la chaîne.

---

## Résumé

- **Observabilité** = **métriques** (combien), **logs** (quoi), **traces** (où passe le temps). Ce chapitre couvre les deux premières et l'alerting.
- **`docker stats`** : consommation en temps réel (cgroups), pour un diagnostic ponctuel. Mais **pas d'historique**, **un seul hôte**, **pas d'alerte**.
- **Prometheus** (modèle **pull**) scrape des cibles exposant `/metrics` : **cAdvisor** (par conteneur, `container_*`), **node-exporter** (hôte, `node_*`). Il stocke les séries et les interroge en **PromQL** (`rate()` sur les compteurs `_total`, `sum by`, `topk`, `histogram_quantile`).
- **Ce qui a changé avec Docker 29** : le magasin d'images **containerd** casse l'enrichissement de cAdvisor (*issue* #3643) ; le label **`name`** disparaît. On fait lire **containerd** à cAdvisor et on interroge par **`image`**/`id`, ou l'on rétablit le magasin classique. Les **logs**, eux, gardent le nom (Promtail lit l'API Docker).
- **Grafana** visualise (tableaux de bord, panneaux PromQL/LogQL) depuis des **sources de données** provisionnées par fichier. Prometheus reste la source de vérité ; Grafana, la vitrine. On importe les tableaux de la communauté (193, 1860).
- **Logs** : garder `json-file`/`local` + un **agent** (stratégie découplée, robuste) plutôt qu'un driver réseau bloquant (voir chapitre 1.2.3). **Loki** indexe par **labels** (léger, LogQL, intégré à Grafana, garde le nom du conteneur via le socket Docker) ; **ELK** indexe en **plein texte** (puissant mais lourd).
- **Alerting** : **Prometheus** évalue les **règles** (`expr` PromQL + `for`), **Alertmanager** route, **regroupe**, **déduplique**, **inhibe** et **tait** vers des récepteurs (webhook, e-mail, Slack…). Tester la chaîne complète, pas seulement la règle.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Alertmanager** | Composant qui reçoit les alertes de Prometheus, les regroupe, les route et les envoie aux récepteurs |
| **cAdvisor** | Agent de Google qui mesure la consommation de chaque conteneur et l'expose au format Prometheus |
| **ELK** (*Elastic Stack*) | Elasticsearch + Logstash + Kibana : centralisation de logs avec indexation plein texte |
| **Exporter** | Programme qui expose des métriques au format Prometheus (ex. `node-exporter` pour l'hôte) |
| **Gauge** | Métrique qui monte et descend (mémoire, température) ; se lit directement |
| **Grafana** | Outil de visualisation (tableaux de bord) alimenté par des sources de données (Prometheus, Loki…) |
| **Loki** | Base de logs de Grafana Labs, indexée par labels, interrogée en LogQL |
| **LogQL** | Langage de requête des logs de Loki, proche de PromQL |
| **Métrique** | Mesure numérique répétée dans le temps (série temporelle), avec un nom et des labels |
| **node-exporter** | Exporter Prometheus des métriques de l'hôte (CPU, RAM, disque, charge) |
| **Observabilité** | Capacité à comprendre l'état interne d'un système depuis ses signaux : métriques, logs, traces |
| **Prometheus** | Base de métriques en séries temporelles, qui scrape ses cibles et les interroge en PromQL |
| **PromQL** | Langage de requête de Prometheus |
| **Promtail** | Agent qui lit les logs des conteneurs (via l'API Docker) et les pousse vers Loki |
| **Pull / Push** | Prometheus **tire** les métriques (pull) ; Promtail **pousse** les logs (push) |
| **Règle d'alerte** | Requête PromQL qui, vraie pendant `for`, fait passer une alerte en *firing* |
| **Scrape** | Action de Prometheus qui va chercher les métriques d'une cible sur `/metrics` |
| **Target** (cible) | Point de collecte scruté par Prometheus |
| **Traces** | Troisième pilier de l'observabilité : parcours d'une requête à travers les services |

---

## Travaux pratiques

> Prérequis : `manager1`. Les images (`prom/prometheus`, `grafana/grafana`, `prom/node-exporter`, `prom/alertmanager`, `grafana/loki`, `grafana/promtail`, `gcr.io/cadvisor/cadvisor`, `nicolaka/netshoot`, `nginx`, `python`) sont pré-téléchargées ; la pile Compose est dans `~/demos/avance/09/observabilite/`. Les interfaces s'ouvrent dans le navigateur du formateur (`http://192.168.56.111:9090` et `:3000`).
>
> Solutions : [Exercices/09_Monitoring.md](Exercices/09_Monitoring.md)

### TP 1 — `docker stats` et ses limites

1. Lancez deux conteneurs : un nginx et un générateur de charge (`nicolaka/netshoot` qui boucle sur `wget`). Affichez un instantané de `docker stats` (format tableau : nom, CPU, mémoire, réseau).
2. Lequel consomme le plus de CPU ? De réseau ? Pourquoi la limite mémoire affichée est-elle la RAM de l'hôte ?
3. Citez trois questions auxquelles `docker stats` **ne peut pas** répondre, et dites quel outil du chapitre y répond.

### TP 2 — Prometheus et PromQL

1. Démarrez la pile (`docker compose up -d` dans `~/demos/avance/09/observabilite/`). Vérifiez que les trois cibles (`prometheus`, `node`, `cadvisor`) sont `up`.
2. Écrivez les requêtes PromQL donnant : la mémoire des conteneurs issus de l'image nginx ; le taux de CPU (sur 1 min) de l'image `nicolaka/netshoot` ; les trois images les plus gourmandes en mémoire.
3. Inspectez les labels d'une série `container_memory_usage_bytes`. Le label `name` contient-il un nom lisible ? Expliquez ce que Docker 29 a changé et comment on contourne le problème.

### TP 3 — Grafana

1. Ouvrez Grafana (`http://192.168.56.111:3000`, `admin`/`formation`). Vérifiez que les sources **Prometheus** et **Loki** sont présentes (elles sont provisionnées).
2. Dans « Explore », tracez `topk(5, sum by (image)(rate(container_cpu_usage_seconds_total{image!=""}[1m])))`.
3. Importez le tableau de bord communautaire **1860** (Node Exporter Full) et pointez-le sur la source Prometheus.

### TP 4 — Logs avec Loki

1. Quels conteneurs Loki connaît-il (`label/conteneur/values`) ? Pourquoi, cette fois, dispose-t-on du **nom** des conteneurs, contrairement aux métriques ?
2. En LogQL, affichez les derniers logs du conteneur `web`, puis seulement ceux contenant `200`.
3. Transformez ces logs en métrique : le nombre de requêtes par minute (`count_over_time`).

### TP 5 — Alertes et Alertmanager

1. Lisez le fichier `prometheus/alertes.yml`. Que signifient `expr`, `for`, `labels`, `annotations` ?
2. Provoquez l'alerte `CibleInjoignable` en arrêtant `node-exporter`. Suivez son passage *pending* → *firing* (`/api/v1/alerts`).
3. Vérifiez que l'alerte parvient à Alertmanager (`/api/v2/alerts`) puis au récepteur webhook (`docker logs capteur`). Redémarrez `node-exporter` et vérifiez la résolution.
4. Décrivez la différence de rôle entre Prometheus et Alertmanager, et citez trois fonctions propres à Alertmanager.

### Nettoyage

```bash
# manager1 — dans ~/demos/avance/09/observabilite/
docker compose down -v
```

`vagrant provision --provision-with demo` remet le laboratoire en état.

---

➡️ **Chapitre suivant** : [10. Intégration CI/CD](10_IntegrationContinue.md)
