# Chapitre 13 — Tests de montée en charge

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - définir les **indicateurs** d'un test de montée en charge (latence et ses **centiles**, débit, taux d'erreurs, saturation) ;
> - distinguer les **types de tests** (charge, stress, endurance, pic) et choisir le bon selon la question posée ;
> - écrire et lancer un test avec **k6** dans un conteneur, et situer **JMeter** et **Locust** ;
> - lire les résultats pour **identifier le goulot d'étranglement** (CPU, mémoire, E/S, base, verrous) ;
> - **ajuster** l'application par les **ressources** (vertical) et par la **mise à l'échelle** (horizontal), et comprendre pourquoi les deux ne se valent pas.

> 💡 Prérequis : partie 2, chapitres 4 (stateless, répliques derrière un répartiteur), 6 (mise à l'échelle Swarm), 9 (observabilité : métriques), 11 (limites de ressources). Les démonstrations se font sur `manager1`. Fichiers dans `~/demos/avance/13/`.

---

## Sommaire

- [Pourquoi tester la montée en charge ?](#pourquoi-tester-la-montée-en-charge-)
- [13.1. Méthodologie](#131-méthodologie)
  - [13.1.1. Objectifs et indicateurs (latence, débit, erreurs)](#1311-objectifs-et-indicateurs-latence-débit-erreurs)
  - [13.1.2. Types de tests (charge, stress, endurance)](#1312-types-de-tests-charge-stress-endurance)
- [13.2. Outils](#132-outils)
  - [13.2.1. k6, JMeter, Locust](#1321-k6-jmeter-locust)
- [13.3. Analyse et ajustements](#133-analyse-et-ajustements)
  - [13.3.1. Identification des goulots d'étranglement](#1331-identification-des-goulots-détranglement)
  - [13.3.2. Ajustement du scaling et des ressources](#1332-ajustement-du-scaling-et-des-ressources)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Pourquoi tester la montée en charge ?

Une application peut être parfaitement correcte **à une requête** et s'effondrer **à mille**. Le **test de montée en charge** (*load testing*) consiste à envoyer un trafic contrôlé et croissant vers un système pour répondre à des questions qu'aucune relecture de code ne tranche :

- **Tient-il la charge attendue** (le trafic d'un jour normal, d'un pic de soldes) sans dépasser les temps de réponse promis ?
- **À partir de quand casse-t-il**, et **comment** casse-t-il (lenteur, erreurs, plantage) ?
- **Quel composant** cède en premier — l'application, la base, le réseau, le disque ?
- **Que faut-il ajuster** — plus de ressources, plus de répliques — et dans quel ordre ?

Les conteneurs rendent ces tests faciles : on reproduit l'environnement de production dans le laboratoire, on **mesure**, on **ajuste une variable** (limite CPU, nombre de répliques), et on **re-mesure**. C'est la boucle de ce chapitre.

> 📌 **À retenir** : on ne teste pas la charge pour obtenir un « bon » chiffre, mais pour **trouver la limite** et **le goulot**, avant que les utilisateurs ne les trouvent à votre place.

---

## 13.1. Méthodologie

### 13.1.1. Objectifs et indicateurs (latence, débit, erreurs)

Un test de charge n'a de sens que rapporté à un **objectif de niveau de service** (*SLO*, *Service Level Objective*) : par exemple « 95 % des requêtes en moins de 300 ms, moins de 1 % d'erreurs, à 500 requêtes par seconde ». On mesure alors quelques indicateurs.

| Indicateur | Ce qu'il mesure | Unité |
|---|---|---|
| **Latence** (*latency*) | Temps de réponse d'une requête | ms |
| **Débit** (*throughput*) | Requêtes traitées par seconde | req/s (*RPS*) |
| **Taux d'erreurs** | Part de requêtes en échec (5xx, délais dépassés) | % |
| **Concurrence** | Clients simultanés | utilisateurs virtuels (*VU*) |
| **Saturation** | Occupation des ressources (CPU, mémoire, E/S) | % |

#### La latence se lit en centiles, pas en moyenne

La **moyenne** d'une latence ment : quelques requêtes très lentes se noient dans la masse. On raisonne en **centiles** (*percentiles*) : le **p95** est la valeur sous laquelle tombent 95 % des requêtes ; le **p99**, 99 %. Dire « p95 = 300 ms » signifie « 1 requête sur 20 est plus lente que 300 ms ».

```
  latence  │
           │                                        ╭─ p99  (1 % des requêtes, les pires)
   800 ms ─┤                                  ╭─────╯
           │                           ╭──────╯  p95
   300 ms ─┤            ╭──────────────╯
           │     ╭──────╯  médiane (p50)
    30 ms ─┤─────╯  avg (trompeuse : écrasée par la masse)
           └──────────────────────────────────────────────►  requêtes triées
```

> 📌 **À retenir** : un SLO se formule en **centile** (p95, p99), jamais en moyenne. La « latence de queue » (*tail latency*) — les quelques requêtes les plus lentes — est ce que ressentent vos utilisateurs les plus importants (gros panier, gros compte).

#### Les quatre signaux d'or

Le livre *Site Reliability Engineering* (Google) résume ce qu'il faut surveiller sous charge par **quatre signaux d'or** (*golden signals*) :

| Signal | Question |
|---|---|
| **Latence** | Combien de temps pour répondre ? (et **séparer** la latence des requêtes réussies de celle des erreurs) |
| **Trafic** (débit) | Combien de demandes reçoit le système ? |
| **Erreurs** | Quelle proportion échoue ? |
| **Saturation** | À quel point les ressources sont-elles pleines ? (le signal **avant-coureur** de l'effondrement) |

Ces signaux se mesurent **des deux côtés** : l'outil de charge donne latence, débit et erreurs vus du **client** ; l'observabilité (chapitre 9) et `docker stats` donnent la **saturation** vue du **serveur**. Les croiser est tout l'intérêt (voir [13.3.1](#1331-identification-des-goulots-détranglement)).

---

### 13.1.2. Types de tests (charge, stress, endurance)

On ne pousse pas le système de la même façon selon la question posée. Chaque type de test a un **profil de charge** (comment le trafic évolue dans le temps) différent.

| Type | But | Profil de charge |
|---|---|---|
| **Test de charge** (*load*) | Vérifier que le système tient la charge **attendue** (nominale et pic) en respectant le SLO | Montée jusqu'au niveau visé, palier, descente |
| **Test de stress** (*stress*) | Trouver le **point de rupture** et observer **comment** le système casse | Montée **au-delà** du niveau attendu, jusqu'à l'échec |
| **Test d'endurance** (*soak*) | Détecter les dégradations **dans la durée** (fuites mémoire, saturation du disque, journaux) | Charge **constante**, pendant des heures |
| **Test de pic** (*spike*) | Vérifier la réaction à une **hausse brutale** (soldes, pic d'actualité) | Bond soudain, puis retour |
| **Test de capacité** | Déterminer **jusqu'où** le système monte avec les ressources actuelles | Montée par paliers |

```
  charge │  charge          stress              endurance             pic
         │   ___              ___/‾              ‾‾‾‾‾‾‾‾‾‾           │‾|
         │  /   \            /                                       │ |
         │ /     \          /                  (constante, longue)   │ |
         └───────────    ───────────►      ─────────────────►    ───┘ └───►
```

> ⚠️ Un **test de stress** peut **casser** l'environnement (OOM, saturation disque, plantage). Faites-le sur un environnement **isolé** (ici, le laboratoire), jamais en production, et nettoyez après.

> 💡 Un **test d'endurance** révèle ce qu'un test court masque : une **fuite mémoire** fait grossir la consommation heure après heure jusqu'à l'OOM (code 137, [chapitre 11](11_Optimisation.md)) ; des journaux non tournés remplissent le disque (chapitre 11). Ces défauts n'apparaissent **pas** en cinq minutes.

---

## 13.2. Outils

### 13.2.1. k6, JMeter, Locust

Un outil de test de charge simule des **utilisateurs virtuels** (*VU*) qui envoient des requêtes selon un scénario, puis agrège les mesures (centiles, débit, erreurs). Trois outils dominent.

| Outil | Scénario écrit en | Forces | Limites |
|---|---|---|---|
| **k6** (Grafana) | **JavaScript** | Léger (écrit en Go), en ligne de commande, **conteneurisable**, seuils intégrés, idéal en CI | Pas d'interface graphique native (résultats dans Grafana) |
| **JMeter** (Apache) | **XML** (via une interface graphique) | Très mature, nombreux protocoles (HTTP, JDBC, JMS…), écosystème de greffons | Lourd (JVM), plans XML verbeux, gourmand en VU |
| **Locust** | **Python** | Scénarios en vrai code Python, **distribué**, interface web temps réel | Débit par processus limité par le GIL Python (compensé par le mode distribué) |

> 💡 Autres outils utiles : **Gatling** (Scala/Java, rapports détaillés), **wrk** / **vegeta** (très légers, en ligne de commande, pour un débit brut), **ab** (*ApacheBench*, basique mais universel). Le choix dépend du protocole, de l'intégration CI et des compétences de l'équipe.

#### k6 : le test est du code

Avec k6, le scénario est un fichier **JavaScript**. On y décrit le profil de charge (`stages`), les **seuils** (`thresholds`, qui font **échouer** le test si le SLO n'est pas tenu — précieux en CI, chapitre 10) et ce que fait chaque utilisateur virtuel.

```javascript
// charge.js
import http from 'k6/http';
import { check } from 'k6';

const CIBLE = __ENV.CIBLE || 'http://cible:8000';
const N = __ENV.N || '20000';

export const options = {
  stages: [
    { duration: '10s', target: 20 },   // montée à 20 utilisateurs virtuels
    { duration: '20s', target: 20 },   // palier
    { duration: '5s',  target: 0 },    // descente
  ],
  thresholds: {
    http_req_failed:   ['rate<0.01'],   // moins de 1 % d'erreurs
    http_req_duration: ['p(95)<500'],   // 95 % des requêtes sous 500 ms
  },
};

export default function () {
  const r = http.get(`${CIBLE}/calcul?n=${N}`);
  check(r, { 'statut 200': (res) => res.status === 200 });
}
```

k6 étant distribué comme **image**, on le lance sans rien installer, **dans le réseau** de la cible pour l'atteindre par son nom :

```bash
# La cible et k6 sur le même réseau Docker ; le script est passé sur l'entrée standard
docker run --rm -i --network charge-net -e CIBLE=http://cible:8000 grafana/k6 run - < charge.js
```

k6 affiche un résumé en fin de test. Voici celui d'une cible **volontairement bridée** à 0,5 CPU ([13.3](#133-analyse-et-ajustements)) :

```
  █ THRESHOLDS
    http_req_duration
    ✗ 'p(95)<500' p(95)=811.31ms            ← seuil franchi : le SLO n'est pas tenu
    http_req_failed
    ✓ 'rate<0.01' rate=0.00%

  █ TOTAL RESULTS
    http_req_duration..: avg=538.37ms min=28.95ms med=516.15ms max=4.02s p(90)=699.66ms p(95)=811.31ms
    http_req_failed....: 0.00%  0 out of 582
    http_reqs..........: 582    16.602669/s
```

On lit tout de suite : **16,6 req/s**, **p95 = 811 ms**, **0 % d'erreurs**, et un **seuil franchi** (le `✗`). Le test « échoue » au sens du SLO, ce qui est exactement le signal attendu.

> 💡 Les `thresholds` donnent à k6 un **code de sortie** non nul quand le SLO n'est pas tenu : branché dans un *pipeline* (chapitre 10), un test de charge devient une **barrière de qualité** qui bloque une mise en production trop lente.

---

## 13.3. Analyse et ajustements

### 13.3.1. Identification des goulots d'étranglement

Un **goulot d'étranglement** (*bottleneck*) est la **ressource qui sature en premier** et limite tout le reste. Le test de charge le révèle, à condition de regarder **le serveur pendant le test**, pas seulement les chiffres du client.

Reprenons la cible bridée à 0,5 CPU. Pendant le test, `docker stats` montre :

```bash
docker stats --no-stream --format '{{.Name}} CPU={{.CPUPerc}} MEM={{.MemUsage}}' cible
```

```
cible CPU=50.18% MEM=11.85MiB / 1.927GiB
cible CPU=50.39% MEM=11.41MiB / 1.927GiB
```

Le CPU est **collé à 50 %**, c'est-à-dire **exactement la limite** `--cpus 0.5` ([chapitre 11](11_Optimisation.md) : `docker stats` affiche 100 % par cœur). La mémoire, elle, est négligeable (12 Mio). **Le goulot est le CPU** : inutile d'ajouter de la mémoire ou des répliques au hasard ; c'est le processeur qu'il faut desserrer.

| Goulot fréquent | Symptôme sous charge | Où le voir |
|---|---|---|
| **CPU** | Latence qui grimpe, CPU au plafond | `docker stats`, métriques cAdvisor (chapitre 9) |
| **Mémoire** | OOM (code 137), *swap*, pauses du ramasse-miettes (GC) | `docker stats`, `journalctl -k` (chapitre 11) |
| **Disque (E/S)** | Lenteur sur les écritures, file d'attente disque | `docker stats` (BlockIO), `iostat` |
| **Réseau** | Débit plafonné, latence réseau | `docker stats` (NetIO) |
| **Base de données** | Latence sur les requêtes, réserve de connexions pleine | Métriques de la base, journaux |
| **Verrou applicatif** (*GIL*, *mutex*) | CPU à **un seul cœur** malgré plusieurs disponibles | `docker stats` (CPU plafonné ~100 %) |
| **Une seule réplique** | Un seul processus pour tout le trafic | `docker service ps` / `compose ps` |

> 📌 **À retenir** : on ne devine pas un goulot, on le **mesure**. La règle est simple : sous charge, trouvez la ressource à **100 %** (de sa limite) — c'est elle qui bride le système. Tant qu'aucune ressource n'est saturée, le goulot est ailleurs (verrou, dépendance externe, configuration).

---

### 13.3.2. Ajustement du scaling et des ressources

Une fois le goulot identifié (ici, le CPU), deux leviers — qu'il ne faut pas confondre.

| Levier | Principe | Dans Docker |
|---|---|---|
| **Vertical** (*scale up*) | Donner **plus de ressources** à une instance | `--cpus`, `--memory` (chapitre 11) |
| **Horizontal** (*scale out*) | Ajouter **des instances** derrière un répartiteur | `--scale` (Compose), `docker service scale` (Swarm, chapitre 6) |

Mesurons les deux sur la même cible et le même test (montée à 20 VU, `n=50000`) :

| Configuration | Débit | p95 latence | CPU observé |
|---|---|---|---|
| **1 instance, 0,5 CPU** (référence) | 16,6 req/s | 811 ms | 50 % (= plafond) |
| **1 instance, 2 CPU** (vertical) | 35,7 req/s | 341 ms | ~**100 %** (1 cœur !) |
| **3 répliques, 0,5 CPU** (horizontal) | **53,3 req/s** | 500 ms | 3 × ~50 % |

Deux enseignements **concrets** :

1. **Le vertical a une limite cachée.** En passant de 0,5 à **2** CPU, on n'atteint que ~**100 %** (un seul cœur), pas 200 %. La cible est un processus **mono-thread** (le *GIL* de Python sérialise le calcul) : lui donner plus de cœurs ne sert à rien au-delà d'un cœur. Le débit double seulement (0,5 → 1 cœur utile), pas quadruple.
2. **L'horizontal parallélise vraiment.** Trois répliques, ce sont **trois processus** : ils tournent sur **plusieurs cœurs** en même temps (3 × 50 %), et le débit **triple** (16,6 → 53,3 req/s), p95 presque divisé par deux. C'est tout l'intérêt des conteneurs **stateless** ([chapitre 4](04_PatternsDArchitecture.md)) derrière un répartiteur.

> 📌 **À retenir** : ajouter des ressources (vertical) a un plafond — celui d'une seule machine, d'un seul processus, parfois d'un seul cœur (verrou, mono-thread). **Mettre à l'échelle horizontalement** (plus de répliques sans état) est ce qui encaisse vraiment la montée en charge — à condition que l'application le permette (chapitre 4) et qu'un répartiteur distribue (chapitre 7).

Le travail est **itératif** : tester → trouver le goulot → ajuster **une** variable → re-tester. On s'arrête quand le SLO est tenu à la charge visée, avec une marge.

```
   ┌──────────┐   ┌───────────────────┐   ┌──────────────┐   ┌──────────┐
   │  tester  │──►│ identifier le     │──►│ ajuster UNE  │──►│ re-tester│──┐
   │ (charge) │   │ goulot (stats)    │   │ variable     │   │          │  │
   └──────────┘   └───────────────────┘   └──────────────┘   └──────────┘  │
        ▲                                                                    │
        └────────────────────────────────────────────────────────────────┘
```

> 💡 En production, cet ajustement s'**automatise** : un **autoscaler** ajoute ou retire des répliques selon la charge (CPU, requêtes). Docker Swarm ne le fait pas nativement (on ajuste `docker service scale` à la main ou par un outil externe) ; Kubernetes le fait avec le *Horizontal Pod Autoscaler* (chapitre 15). Dans tous les cas, l'autoscaling **suppose** des services sans état et des contrôles de santé fiables.

---

## Résumé

- Le **test de montée en charge** envoie un trafic contrôlé pour trouver la **limite** et le **goulot** d'un système avant les utilisateurs. On le rapporte toujours à un **SLO**.
- On mesure la **latence** (en **centiles** p95/p99, jamais en moyenne), le **débit** (req/s), le **taux d'erreurs** et la **saturation** des ressources — les **quatre signaux d'or**. Le client donne latence/débit/erreurs ; `docker stats` et l'observabilité (chapitre 9) donnent la saturation.
- Types de tests : **charge** (tenir le trafic attendu), **stress** (point de rupture), **endurance** (fuites dans la durée), **pic** (hausse brutale). Le stress et l'endurance se font sur un environnement **isolé**.
- Outils : **k6** (scénario en JavaScript, conteneurisable, seuils, CI — utilisé ici), **JMeter** (mature, XML, JVM), **Locust** (Python, distribué). Les `thresholds` de k6 transforment un test en **barrière de qualité** (code de sortie).
- On **identifie le goulot** en cherchant la ressource à 100 % de sa limite sous charge (ici le CPU, collé à la limite `--cpus`). On **ajuste** par le **vertical** (plus de ressources, plafonné — un processus mono-thread ne dépasse pas un cœur) ou l'**horizontal** (plus de répliques sans état, qui parallélise vraiment). Mesuré au labo : 1×0,5 CPU → 16,6 req/s ; 1×2 CPU → 35,7 ; **3×0,5 CPU → 53,3**. La boucle **tester → mesurer → ajuster une variable → re-tester** est itérative.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Autoscaler** | Mécanisme qui ajuste automatiquement le nombre de répliques selon la charge |
| **Centile** (*percentile*) | Valeur sous laquelle tombe un pourcentage des mesures (p95 : 95 % des requêtes) |
| **Débit** (*throughput*) | Nombre de requêtes traitées par unité de temps (req/s, *RPS*) |
| **Goulot d'étranglement** (*bottleneck*) | Ressource qui sature en premier et limite l'ensemble |
| **Latence** (*latency*) | Temps de réponse d'une requête |
| **Latence de queue** (*tail latency*) | Les requêtes les plus lentes (p99 et au-delà) |
| **Mise à l'échelle horizontale / verticale** | Ajouter des instances / donner plus de ressources à une instance |
| **Signaux d'or** (*golden signals*) | Latence, trafic, erreurs, saturation |
| **SLO** (*Service Level Objective*) | Objectif chiffré de niveau de service (ex. p95 < 300 ms) |
| **Test de charge / stress / endurance / pic** | Tenir le trafic attendu / trouver la rupture / durer / encaisser un bond |
| **Utilisateur virtuel** (*VU*) | Client simulé par l'outil de charge |

---

## Travaux pratiques

> Prérequis : `manager1`. Fichiers dans `~/demos/avance/13/` : cible `charge-app` (construite par le provisionnement, image `charge-app:1.0`), script `charge.js`, `compose.yaml` et `nginx.conf` ; image `grafana/k6` téléchargée.
>
> Solutions : [Exercices/13_TestsDeMonteeEnCharge.md](Exercices/13_TestsDeMonteeEnCharge.md)

### TP 1 — Premier test de charge et lecture des indicateurs

1. Lancez la cible `charge-app:1.0` sur un réseau dédié, **sans limite** de ressources. Lancez `charge.js` avec k6 (dans le même réseau). Relevez débit, p95, taux d'erreurs.
2. Expliquez pourquoi on regarde le **p95** et non la moyenne. Que signifie « p95 = 811 ms » ?
3. Les seuils (`thresholds`) sont-ils tenus ? Quel est le code de sortie de k6 ? En quoi est-ce utile en CI ?

### TP 2 — Créer un goulot et l'identifier

1. Relancez la cible en la **bridant** à `--cpus 0.5`. Relancez le test **et**, en parallèle, `docker stats` sur la cible.
2. Quelle ressource sature ? À quelle valeur ? Comment le voyez-vous ?
3. Comparez débit et p95 avec le TP 1. Concluez sur le goulot.

### TP 3 — Ajuster les ressources (vertical) puis la mise à l'échelle (horizontal)

1. Rebridez la cible mais à `--cpus 2`. Relancez le test. Le débit quadruple-t-il ? Que montre `docker stats` ? Expliquez (indice : mono-thread / GIL).
2. Repartez de 0,5 CPU, mais lancez **3 répliques** derrière le répartiteur nginx (`compose.yaml`, `--scale app=3`). Relancez le test contre le répartiteur. Comparez débit et p95.
3. Dressez le tableau des trois configurations (1×0,5, 1×2, 3×0,5). Quel levier encaisse le mieux la charge ? Pourquoi ?

### TP 4 — Choisir le bon type de test

Pour l'application « boutique » du [chapitre 4](04_PatternsDArchitecture.md) :

1. Quel **type de test** (charge, stress, endurance, pic) répond à chacune de ces questions : « tiendra-t-on le trafic du Black Friday ? », « à partir de combien d'utilisateurs ça casse ? », « y a-t-il une fuite mémoire ? », « que se passe-t-il si une pub passe à la télé ? ».
2. Pour chacun, esquissez le **profil de charge** (stages k6) et l'**indicateur** clé à surveiller.

---

➡️ **Chapitre suivant** : [14. Podman](14_Podman.md)
