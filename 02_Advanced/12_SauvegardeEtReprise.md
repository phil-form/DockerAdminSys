# Chapitre 12 — Sauvegarde et reprise après sinistre

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - distinguer ce qui est **reproductible** (images, conteneurs) de ce qui ne l'est **pas** (données, état) et n'a donc de valeur que sauvegardé ;
> - **sauvegarder** et **restaurer** un volume Docker, à froid comme à chaud, et préférer un **dump applicatif** pour une base de données ;
> - **sauvegarder** et **restaurer** l'état d'un cluster **Swarm** (journal Raft), et reconstruire un cluster avec `--force-new-cluster` ;
> - définir un **plan de reprise après sinistre** (*DRP*) à partir d'objectifs **RPO** et **RTO**, de scénarios de sinistre et de procédures documentées ;
> - fixer une **fréquence**, une **rétention** et un **stockage externe** (règle 3-2-1) ;
> - **tester** régulièrement vos restaurations — car une sauvegarde jamais restaurée n'est pas une sauvegarde.

> 💡 Prérequis : partie 1, chapitres 6 (images) et 7 (volumes) ; partie 2, chapitres 3 (registry), 4 (services d'état), 6 (Swarm), 8 (secrets et configs). Les démonstrations utilisent les trois VM : `manager1` pour les volumes et les bases, les trois pour Swarm. Fichiers dans `~/demos/avance/12/`.

---

## Sommaire

- [Conteneurs jetables, données précieuses](#conteneurs-jetables-données-précieuses)
- [12.1. Stratégie de sauvegarde](#121-stratégie-de-sauvegarde)
  - [12.1.1. Quoi sauvegarder](#1211-quoi-sauvegarder)
  - [12.1.2. Sauvegarde des volumes](#1212-sauvegarde-des-volumes)
  - [12.1.3. Sauvegarde de l'état Swarm (Raft)](#1213-sauvegarde-de-létat-swarm-raft)
  - [12.1.4. Fréquence, rétention et stockage externe](#1214-fréquence-rétention-et-stockage-externe)
- [12.2. Plan de reprise après sinistre (DRP)](#122-plan-de-reprise-après-sinistre-drp)
  - [12.2.1. RPO et RTO](#1221-rpo-et-rto)
  - [12.2.2. Scénarios de sinistre](#1222-scénarios-de-sinistre)
  - [12.2.3. Procédures de reprise documentées](#1223-procédures-de-reprise-documentées)
- [12.3. Tests de restauration](#123-tests-de-restauration)
  - [12.3.1. Restauration d'un volume](#1231-restauration-dun-volume)
  - [12.3.2. Restauration d'un cluster Swarm](#1232-restauration-dun-cluster-swarm)
  - [12.3.3. Validation et planification des tests](#1233-validation-et-planification-des-tests)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Conteneurs jetables, données précieuses

Tout ce que ce cours a construit repose sur l'idée que les conteneurs sont **jetables** : on les tue, on les recrée, on les déplace d'un nœud à l'autre sans rien perdre ([chapitre 4](04_PatternsDArchitecture.md)). Mais « sans rien perdre » suppose que ce qui compte vit **ailleurs** que dans le conteneur : dans un **volume**, dans une **base**, dans un **registre**, dans l'**état du cluster**. C'est précisément cet « ailleurs » qu'un sinistre menace.

Un **sinistre** (*disaster*), c'est tout événement qui fait perdre des données ou rend le service indisponible : disque mort, nœud en panne, centre de données inondé, mais aussi — bien plus fréquent — une **erreur humaine** (`docker volume rm` de trop, `docker system prune -a --volumes` sur le mauvais hôte, chapitre 11) ou un **rançongiciel** (*ransomware*).

La bonne nouvelle : dans un système conteneurisé bien conçu, **la plus grande partie de l'infrastructure est reproductible**. Les images se reconstruisent depuis leur `Dockerfile` ou se retirent d'un registre ; les conteneurs se recréent depuis un fichier Compose ou une *stack*. Ce qui reste à sauvegarder est donc **réduit et identifié** : les **données** et l'**état non reproductible**. Ce chapitre apprend à les protéger, à planifier la reprise, et surtout à **vérifier** que la reprise fonctionne.

> 📌 **À retenir** : sauvegarder un système conteneurisé, ce n'est pas tout copier. C'est **identifier le petit sous-ensemble non reproductible**, le sauvegarder correctement, et tester sa restauration.

---

## 12.1. Stratégie de sauvegarde

### 12.1.1. Quoi sauvegarder

La première question n'est pas « comment sauvegarder ? » mais « **qu'est-ce qui a besoin** d'être sauvegardé ? ». On classe chaque élément selon qu'il est **reproductible** (on sait le recréer à l'identique) ou non.

| Élément | Reproductible ? | Comment le protéger |
|---|---|---|
| **Images** | Oui | Un **registre** (chapitre 3) est la source de vérité ; `docker image save` pour un transfert hors ligne |
| **Conteneurs** | Oui | On ne les sauvegarde **pas** : on les recrée depuis Compose/stack |
| **Fichiers Compose, stacks, Dockerfiles** | Oui (s'ils sont versionnés) | **Git** : traitez l'infrastructure comme du code (*Infrastructure as Code*) |
| **Volumes** (données applicatives) | **Non** | Archive `tar` (12.1.2) ou **dump applicatif** pour une base |
| **Bind mounts** | **Non** | Sauvegarde classique des fichiers de l'hôte |
| **Bases de données** | **Non** | **Dump logique** (`pg_dump`, `mysqldump`) ou outil de la base |
| **Secrets et configs Swarm** | En partie | Les **valeurs** des secrets viennent d'un coffre (Vault, chapitre 8) ; leurs **définitions** sont dans l'état Swarm (chiffrées) |
| **État du cluster Swarm** (Raft) | **Non** | Sauvegarde de `/var/lib/docker/swarm` (12.1.3) |
| **Données du registre privé** | **Non** | C'est un **volume** : même méthode que les volumes |
| **Configuration du démon** (`daemon.json`, certificats TLS) | **Non** | Sauvegarde des fichiers de l'hôte ; idéalement gérée en IaC (chapitre 1) |

> ⚠️ **N'utilisez pas `docker commit` comme sauvegarde.** Figer un conteneur en image semble commode, mais l'image obtenue n'est **pas reproductible** (pas de `Dockerfile`), grossit à chaque fois, embarque des données qui n'ont rien à y faire, et masque la vraie question : **où sont les données ?** La réponse est un volume, qui se sauvegarde comme un volume.

> 📌 **À retenir** : images et conteneurs sont **reproductibles** ; on ne les sauvegarde pas, on garantit qu'on sait les **recréer** (registre + Git). Le périmètre réel de sauvegarde, ce sont les **volumes**, les **bases**, l'**état Swarm**, les **données du registre** et la **configuration des hôtes**.

---

### 12.1.2. Sauvegarde des volumes

Un volume est un répertoire géré par Docker, hors de tout conteneur ([partie 1, chapitre 7](../01_Base/07_VolumesEtPersistance.md)). On ne le copie pas « à la main » depuis l'hôte (chemin interne, permissions, pilote de volume) : on monte le volume dans un **conteneur jetable** qui fait l'archive.

#### Le motif « conteneur jetable + tar »

```bash
# Sauvegarde : monter le volume + un répertoire de destination, archiver
docker run --rm \
  -v demo-data:/data \
  -v "$PWD":/backup \
  alpine:3.22 tar czf /backup/demo-data.tar.gz -C /data .
```

```
-rw-r--r-- 1 root root 198 Oct 23 10:19 demo-data.tar.gz
```

Trois idées dans cette commande :

| Partie | Rôle |
|---|---|
| `--rm` + image `alpine` | Un conteneur **jetable** : il ne sert qu'à exécuter `tar`, puis disparaît |
| `-v demo-data:/data` | Monte le **volume à sauvegarder** (en lecture suffit : `:ro`) |
| `-v "$PWD":/backup` | Monte un répertoire de l'**hôte** où déposer l'archive |
| `tar czf … -C /data .` | Archive le **contenu** du volume (`-C /data .` : se placer dans `/data` et prendre tout) |

La **restauration** est symétrique : on crée le volume (vide), et un conteneur jetable y **désarchive**.

```bash
docker volume create demo-data
docker run --rm \
  -v demo-data:/data \
  -v "$PWD":/backup \
  alpine:3.22 tar xzf /backup/demo-data.tar.gz -C /data
docker run --rm -v demo-data:/data alpine:3.22 cat /data/factures.txt
```

```
facture 2026-001 : 554.18 EUR
```

#### À froid ou à chaud ?

| Type | Principe | Risque |
|---|---|---|
| **À froid** (*cold backup*) | **Arrêter** le conteneur qui écrit, puis archiver | Interruption de service |
| **À chaud** (*hot backup*) | Archiver **pendant** que le conteneur tourne | **Incohérence** : fichiers à moitié écrits, archive inutilisable |

Pour des fichiers statiques (un site, des factures PDF), une sauvegarde à chaud passe la plupart du temps. Pour une **base de données**, copier les fichiers d'un volume pendant que la base écrit produit une archive **incohérente**, voire corrompue : la base peut avoir des écritures en cours, un cache non vidé, une transaction en vol.

> ⚠️ **Ne sauvegardez jamais une base de données en copiant les fichiers de son volume à chaud.** Utilisez l'outil de la base : il garantit un instantané **cohérent**.

#### Les bases de données : le dump logique

Pour PostgreSQL, `pg_dump` produit une sauvegarde **cohérente** d'une base **en fonctionnement** :

```bash
# Sauvegarde logique au format personnalisé (-Fc : compressé, restauration sélective possible)
docker exec pg pg_dump -U postgres -Fc -d postgres > factures.dump
```

```
-rw-rw-r-- 1 vagrant vagrant 3.0K Oct 23 10:19 factures.dump
```

```bash
# Restauration dans une base neuve
docker exec -i pg2 pg_restore -U postgres -d postgres < factures.dump
docker exec pg2 psql -U postgres -c "SELECT * FROM factures ORDER BY id;"
```

```
 id | client | montant
----+--------+---------
  1 | ACME   |  554.18
  2 | Globex |  108.78
(2 rows)
```

| Base | Sauvegarde logique | Sauvegarde physique / avancée |
|---|---|---|
| **PostgreSQL** | `pg_dump`, `pg_dumpall` (tout le serveur) | `pg_basebackup` + archivage des WAL (restauration à un instant précis, *PITR*) |
| **MySQL / MariaDB** | `mysqldump`, `mariadb-dump` | Percona XtraBackup, instantané LVM |
| **MongoDB** | `mongodump` | Instantané du système de fichiers (avec journal) |
| **Redis / Valkey** | — | Fichier `RDB` (`SAVE`/`BGSAVE`), `AOF` ([chapitre 4](04_PatternsDArchitecture.md)) |

> 💡 **Sauvegarde logique vs physique.** La sauvegarde **logique** (un dump) décrit *quoi* recréer (des `INSERT`, un schéma) : portable entre versions, restaurable partiellement, mais lente à produire et à restaurer sur une grosse base. La sauvegarde **physique** copie les *fichiers* de la base (souvent par instantané) : rapide, mais liée à la version et à la plateforme. Les grosses bases combinent les deux.

#### Transférer une image hors ligne : `save` / `load`

Pour déplacer une image **sans registre** (site isolé, machine sans Internet), `docker image save` l'exporte en archive, `docker image load` la réimporte :

```bash
docker image save alpine:3.22 -o alpine.tar
docker image load -i alpine.tar
```

```
Loaded image: alpine:3.22
```

> **Ce qui a changé avec Docker 29** : avec le magasin d'images **containerd** (`Storage Driver: overlayfs`), `docker image save` produit une archive **OCI** et sait exporter **plusieurs plateformes** d'une image multi-architecture (option `--platform` pour n'en garder qu'une). Jusqu'à Docker 28 (magasin classique `overlay2`), l'archive était au format *docker*, mono-plateforme. `load` lit les deux formats. Ce n'est pas une sauvegarde à proprement parler (une image vit dans un registre), mais un moyen de **transfert**.

---

### 12.1.3. Sauvegarde de l'état Swarm (Raft)

Un cluster Swarm garde tout son état — définitions des services, réseaux, **secrets**, **configs**, appartenance des nœuds — dans un journal répliqué entre les managers par l'algorithme **Raft** ([chapitre 5](05_ClusterDocker.md)). Sur chaque manager, cet état est dans `/var/lib/docker/swarm` :

```bash
sudo ls /var/lib/docker/swarm
```

```
certificates
docker-state.json
raft
state.json
worker
```

| Élément | Contenu |
|---|---|
| `raft/` | Le **journal Raft** et ses instantanés : l'état complet du cluster |
| `certificates/` | La **CA** du swarm et le certificat du nœud (identité TLS mutuelle) |
| `state.json`, `docker-state.json` | Adresse annoncée, appartenance au cluster |
| `worker/` | État des tâches exécutées localement |

#### La procédure de sauvegarde

Docker **ne fournit pas** de commande `docker swarm backup` : on sauvegarde le **répertoire**, démon **arrêté** pour qu'il soit cohérent.

```bash
# Sur un manager (de préférence un manager NON leader, s'il y en a plusieurs)
sudo systemctl stop docker docker.socket           # Figer l'état
sudo tar czf /tmp/swarm-backup-$(date +%F).tar.gz -C /var/lib/docker swarm
sudo systemctl start docker                         # Reprise
```

```
-rw-r--r-- 1 root root 96K Oct 23 10:20 /tmp/swarm-backup-2026-10-23.tar.gz
```

Après redémarrage, le cluster fonctionne normalement :

```bash
docker node ls --format '{{.Hostname}} {{.Status}} {{.ManagerStatus}}'
```

```
manager1 Ready Leader
worker1 Ready
worker2 Ready
```

> ⚠️ **Arrêter le démon sur un manager interrompt ce nœud.** Avec **plusieurs** managers, faites-le sur un manager **non leader** : le **quorum** (chapitre 5) est maintenu par les autres, et le cluster continue de se piloter. Avec un **seul** manager, le pilotage est suspendu pendant la sauvegarde (les tâches déjà lancées, elles, continuent de tourner sur les nœuds).

> 💡 L'état Raft est **répliqué** : il suffit de sauvegarder **un seul** manager. Inutile de sauvegarder les workers, qui ne détiennent pas l'état du cluster (ils le reçoivent des managers).

#### Le verrouillage automatique (*autolock*)

Si le swarm a été créé ou configuré avec le **verrouillage automatique** (`docker swarm init --autolock`, ou `docker swarm update --autolock=true`), le journal Raft est **chiffré au repos** et le démon réclame une **clé de déverrouillage** à chaque redémarrage. Sans verrouillage :

```bash
docker swarm unlock-key
```

```
no unlock key is set
```

> ⚠️ Si le verrouillage est actif, **la sauvegarde de `/var/lib/docker/swarm` est inutile sans la clé de déverrouillage.** Conservez cette clé (`docker swarm unlock-key`) **séparément** de la sauvegarde — sinon vous sauvegardez un coffre dont vous avez perdu la combinaison.

---

### 12.1.4. Fréquence, rétention et stockage externe

Une sauvegarde isolée ne suffit pas : il faut décider **à quelle fréquence** sauvegarder, **combien de temps** garder chaque copie, et **où** la mettre.

#### La fréquence : dictée par le RPO

La fréquence découle de la perte de données **acceptable** (le **RPO**, [12.2.1](#1221-rpo-et-rto)) : si vous tolérez de perdre au plus une heure de données, sauvegardez au moins toutes les heures.

| Donnée | Perte acceptable (RPO) typique | Fréquence |
|---|---|---|
| Base de données transactionnelle | Minutes | Dump fréquent **+** archivage continu des journaux (WAL) |
| Fichiers déposés, médias | Heures | Toutes les heures / une fois par jour |
| État Swarm | Rare (ne change qu'aux déploiements) | À chaque changement majeur **+** périodiquement |
| Configuration des hôtes | À chaque modification | Gérée en IaC (Git) |

#### La règle 3-2-1

> 📌 **À retenir** — La règle **3-2-1** : au moins **3** copies des données, sur **2** supports différents, dont **1 hors site**. Une sauvegarde sur le même disque, le même hôte ou le même centre de données que la production disparaît avec elle.

```
   production ──► copie 1 (même hôte)      ─┐
              ──► copie 2 (autre support :  │  3 copies
                   NAS, autre serveur)      │  2 supports
              ──► copie 3 (hors site :      │  1 hors site
                   stockage objet S3)      ─┘
```

#### La rétention

On ne garde pas toutes les sauvegardes indéfiniment (coût, espace). Un schéma courant est **GFS** (*grandfather-father-son*) : on garde beaucoup de sauvegardes récentes, puis de moins en moins d'anciennes.

| Niveau | Exemple de rétention |
|---|---|
| Quotidiennes | 7 derniers jours |
| Hebdomadaires | 4 dernières semaines |
| Mensuelles | 12 derniers mois |

#### Le stockage externe et la sécurité

- **Hors site** : un **stockage objet** compatible S3 (chapitre 4) est l'archive hors site typique ; souvent avec verrouillage d'objet (*object lock*, immuabilité) contre le rançongiciel et les suppressions.
- **Chiffrement** : chiffrez les sauvegardes **au repos** et **en transit** — elles contiennent vos données les plus sensibles.
- **Intégrité** : stockez une **somme de contrôle** (`sha256sum`) à côté de chaque archive et vérifiez-la avant restauration.
- **Automatisation** : une tâche planifiée (`cron`, minuterie `systemd`) ; et surtout une **alerte si la sauvegarde échoue** — une sauvegarde silencieusement cassée est pire que pas de sauvegarde.

> ⚠️ Le **rançongiciel** chiffre aussi les sauvegardes qu'il peut atteindre. Une copie **hors ligne** ou **immuable** (que même un administrateur compromis ne peut pas effacer) est la dernière ligne de défense.

---

## 12.2. Plan de reprise après sinistre (DRP)

### 12.2.1. RPO et RTO

Un **plan de reprise après sinistre** (*Disaster Recovery Plan*, **DRP**) répond à une question : « le sinistre a eu lieu — comment, en combien de temps, et avec quelle perte, remet-on le service debout ? ». Deux objectifs chiffrés le cadrent.

| Objectif | Définition | Question | Réduit par |
|---|---|---|---|
| **RPO** (*Recovery Point Objective*) | Perte de données **acceptable** | « Jusqu'à quand puis-je remonter ? » | Des sauvegardes **plus fréquentes** |
| **RTO** (*Recovery Time Objective*) | Durée d'indisponibilité **acceptable** | « Combien de temps pour redémarrer ? » | Des restaurations **plus rapides** / automatisées |

```
                 RPO                         sinistre                 RTO
   ◄──── perte de données acceptable ────►      │      ◄──── indisponibilité acceptable ────►
   │                                     │       ▼       │                                   │
  ─┴─────────────────────┬──────────────┴───────X───────┴───────────────────────────────────┴──►  temps
                   dernière sauvegarde                                              service rétabli
```

Le **RPO** regarde vers le **passé** (quelle est la dernière sauvegarde exploitable ?), le **RTO** vers le **futur** (dans combien de temps le service revient-il ?). Tous deux ont un **coût** : un RPO de quelques secondes exige une réplication continue ; un RTO de quelques minutes exige des procédures automatisées et testées. On les fixe **par service**, selon sa criticité.

| Service | RPO | RTO |
|---|---|---|
| Base de commandes (critique) | 5 min | 30 min |
| Catalogue (reconstructible) | 24 h | 2 h |
| Journaux, métriques | 1 h | best effort |

---

### 12.2.2. Scénarios de sinistre

Un DRP se construit **scénario par scénario** : chacun a un impact et une parade différents.

| Scénario | Impact | Parade |
|---|---|---|
| **Suppression accidentelle d'un volume** | Perte des données d'un service | Restaurer le volume depuis la dernière archive (12.3.1) |
| **Panne d'un nœud worker** | Les tâches qu'il portait tombent | Swarm **replanifie** sur les nœuds restants (chapitre 6) ; remplacer le nœud |
| **Panne d'un manager (quorum maintenu)** | Aucun, si d'autres managers tiennent le quorum | Réparer / remplacer le manager ; `docker node rm` puis rejoindre |
| **Perte du quorum des managers** | Le cluster n'est plus pilotable (les tâches tournent encore) | `docker swarm init --force-new-cluster` sur un manager survivant (12.3.2) |
| **Perte totale du cluster** | Tout est à reconstruire | Restaurer l'état Swarm depuis la sauvegarde + restaurer les volumes (12.3.2) |
| **Corruption / rançongiciel** | Données chiffrées ou altérées | Restaurer depuis une copie **hors ligne / immuable** antérieure à l'attaque |
| **Perte du registre privé** | Plus de source d'images | Restaurer le volume du registre ; les images se re-poussent depuis la CI (chapitre 10) |
| **Erreur humaine** (`prune -a --volumes`) | Perte massive d'objets et de volumes | Restaurer les volumes ; limiter les droits (chapitre 8) |

> 💡 Beaucoup de ces scénarios sont déjà **atténués par l'architecture** : un service **stateless** répliqué survit à la perte d'un nœud sans aucune restauration (chapitre 4) ; Swarm replanifie seul (chapitre 6). La sauvegarde protège ce qui **ne se reconstruit pas** : les données et l'état.

---

### 12.2.3. Procédures de reprise documentées

Au moment d'un sinistre, personne n'improvise : on **suit une procédure écrite** (un *runbook*). Chaque scénario de [12.2.2](#1222-scénarios-de-sinistre) en a une.

Une procédure de reprise contient :

| Rubrique | Contenu |
|---|---|
| **Déclencheur** | Comment reconnaître ce sinistre (symptômes, alertes) |
| **Préconditions** | Ce qu'il faut avoir sous la main (accès, dernière sauvegarde, clé de déverrouillage) |
| **Étapes** | Les commandes **exactes**, dans l'ordre, avec les points de vérification |
| **Vérification** | Comment confirmer que le service est **réellement** rétabli (pas seulement « ça tourne ») |
| **Retour arrière** | Que faire si la restauration échoue |
| **Contacts** | Qui prévenir, qui décide |

> 📌 **À retenir** : une procédure de reprise se range **avec les sauvegardes** (donc hors site), se **versionne** (Git), et se **teste** ([12.3](#123-tests-de-restauration)). Un runbook qui mentionne un serveur démantelé il y a six mois est aussi dangereux qu'une sauvegarde corrompue.

> 💡 L'**Infrastructure as Code** (fichiers Compose/stack, Vagrantfile, scripts de provisionnement — comme le `lab/` de cette formation) **est** une grande partie du plan de reprise : elle recrée l'infrastructure et les services en une commande. Il ne reste alors qu'à réinjecter les **données**.

---

## 12.3. Tests de restauration

### 12.3.1. Restauration d'un volume

On vérifie qu'une archive de volume est **réellement** restaurable, de bout en bout.

```bash
# 1. Des données à protéger
docker volume create demo-data
docker run --rm -v demo-data:/data alpine:3.22 \
  sh -c 'echo "facture 2026-001 : 554.18 EUR" > /data/factures.txt'

# 2. Sauvegarde
docker run --rm -v demo-data:/data -v "$PWD":/backup alpine:3.22 \
  tar czf /backup/demo-data.tar.gz -C /data .

# 3. SINISTRE : le volume disparaît
docker volume rm demo-data

# 4. Restauration dans un volume neuf
docker volume create demo-data
docker run --rm -v demo-data:/data -v "$PWD":/backup alpine:3.22 \
  tar xzf /backup/demo-data.tar.gz -C /data

# 5. Vérification : la donnée est revenue
docker run --rm -v demo-data:/data alpine:3.22 cat /data/factures.txt
```

```
facture 2026-001 : 554.18 EUR
```

La donnée est identique à l'originale : l'archive est valide **et** la procédure est correcte. C'est les deux qu'on teste — une archive saine restaurée par une mauvaise procédure ne sert à rien.

---

### 12.3.2. Restauration d'un cluster Swarm

On simule la **perte totale** de l'état d'un manager, puis on le **restaure** depuis la sauvegarde de [12.1.3](#1213-sauvegarde-de-létat-swarm-raft).

```bash
# SINISTRE : l'état Swarm de manager1 est perdu
sudo systemctl stop docker docker.socket
sudo rm -rf /var/lib/docker/swarm
sudo systemctl start docker
docker info --format 'swarm={{.Swarm.LocalNodeState}}'
```

```
swarm=inactive
```

Le nœud ne fait plus partie d'aucun swarm. On restaure le répertoire, puis on **force un nouveau cluster** à partir de l'état restauré :

```bash
sudo systemctl stop docker docker.socket
sudo tar xzf /tmp/swarm-backup-2026-10-23.tar.gz -C /var/lib/docker
sudo systemctl start docker
docker swarm init --force-new-cluster --advertise-addr 192.168.56.111
```

`--force-new-cluster` relance un swarm **mono-manager** à partir du journal Raft restauré, sans rien demander aux autres nœuds : ce manager redevient **leader** et **seul** manager, mais **conserve tout l'état** (services, secrets, configs, appartenance des nœuds).

```bash
docker service ls --format '{{.Name}} {{.Replicas}}'
docker secret ls --format '{{.Name}}'
docker config ls --format '{{.Name}}'
docker node ls --format '{{.Hostname}} {{.Status}} {{.ManagerStatus}}'
```

```
web 3/3
db_password
nginx_conf
manager1 Ready Leader
worker1 Ready
worker2 Ready
```

Le service `web` a retrouvé ses **3 répliques**, le secret `db_password` et la config `nginx_conf` sont là, et les workers se sont **reconnectés** (la CA du swarm, restaurée avec le reste, n'a pas changé).

> ⚠️ Après `--force-new-cluster`, il ne reste **qu'un** manager. S'il y en avait plusieurs, les anciens managers ne font plus partie du quorum : on les **retire** (`docker node rm`) et on les **repromeut** (`docker node promote`) ou on les fait **rejoindre** à neuf, pour rétablir la tolérance aux pannes. Vérifiez aussi que les workers sont bien `Ready` ; au besoin, faites-les rejoindre avec un nouveau jeton.

> 💡 Si le quorum est perdu mais qu'**un manager survit avec son `/var/lib/docker/swarm` intact**, l'étape de restauration de l'archive est inutile : `docker swarm init --force-new-cluster` **sur ce manager** suffit à repartir de l'état local.

---

### 12.3.3. Validation et planification des tests

Une sauvegarde n'a de valeur **prouvée** que le jour où on l'a restaurée. Entre-temps, elle n'est qu'une **promesse** : elle peut être vide, tronquée, chiffrée avec une clé perdue, ou restaurable par une procédure qui ne marche plus.

> 📌 **À retenir** : **une sauvegarde jamais restaurée n'est pas une sauvegarde.** Le seul test qui compte est une **restauration complète**, sur un environnement séparé, jusqu'à l'application qui fonctionne.

Un test de restauration digne de ce nom :

| Étape | Ce qu'on vérifie |
|---|---|
| **Restaurer sur un environnement isolé** | On ne teste pas en production ; on ne touche pas aux données vivantes |
| **Vérifier l'intégrité** | La somme de contrôle de l'archive correspond |
| **Vérifier la donnée** | Les enregistrements attendus sont là (pas seulement « le conteneur démarre ») |
| **Vérifier l'application** | Un parcours métier réel fonctionne (passer une commande, voir une facture) |
| **Mesurer le temps réel** | Comparer la durée **constatée** au **RTO** visé : souvent la première surprise |

On **planifie** ces tests comme on planifie les sauvegardes : un exercice périodique (certaines équipes parlent de *game day*), documenté, avec un compte rendu. Chaque test améliore le runbook ([12.2.3](#1223-procédures-de-reprise-documentées)) et affine les estimations de RPO/RTO.

> 💡 Automatisez ce qui peut l'être : une CI (chapitre 10) qui, chaque nuit, restaure la dernière sauvegarde sur un environnement jetable et lance un test de bout en bout transforme la « promesse » de sauvegarde en **certitude** quotidienne.

---

## Résumé

- Dans un système conteneurisé, **images et conteneurs sont reproductibles** : on ne les sauvegarde pas, on garantit qu'on sait les recréer (registre + Git / IaC). Le périmètre de sauvegarde est le **non reproductible** : volumes, bases, état Swarm, données du registre, configuration des hôtes. **Jamais `docker commit`** comme sauvegarde.
- Un **volume** se sauvegarde avec un **conteneur jetable** qui l'archive (`docker run --rm -v vol:/data -v $PWD:/backup alpine tar czf …`). Sauvegarde **à froid** pour la cohérence ; pour une **base**, un **dump applicatif** (`pg_dump`, `mysqldump`), jamais une copie de fichiers à chaud. `docker image save`/`load` transfère une image hors ligne (archive **OCI** multi-plateforme depuis Docker 29).
- L'**état Swarm** (Raft : services, secrets, configs, CA) vit dans `/var/lib/docker/swarm`. On le sauvegarde démon **arrêté** (de préférence sur un manager non leader), par `tar`. Avec le **verrouillage automatique**, conservez la **clé de déverrouillage** à part.
- Un **DRP** se cadre par le **RPO** (perte de données acceptable → fréquence des sauvegardes) et le **RTO** (indisponibilité acceptable → rapidité de restauration), **par service**. On traite les **scénarios** un par un, avec des **procédures documentées** (runbooks) rangées hors site et versionnées.
- **Fréquence** selon le RPO ; **rétention** GFS ; **stockage** selon la règle **3-2-1** (3 copies, 2 supports, 1 hors site), chiffré, avec une copie **hors ligne/immuable** contre le rançongiciel.
- On **teste** les restaurations : un volume se restaure dans un volume neuf ; un cluster Swarm se reconstruit par restauration de `/var/lib/docker/swarm` + `docker swarm init --force-new-cluster`. **Une sauvegarde jamais restaurée n'est pas une sauvegarde** : planifiez des exercices de restauration de bout en bout et mesurez le RTO réel.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Autolock** (verrouillage automatique) | Chiffrement au repos du journal Raft d'un swarm, déverrouillé par une clé à chaque redémarrage |
| **Clé de déverrouillage** (*unlock key*) | Clé qui déchiffre l'état d'un swarm verrouillé (`docker swarm unlock-key`) |
| **Dump** (sauvegarde logique) | Export d'une base sous forme d'instructions pour la recréer (`pg_dump`, `mysqldump`) |
| **DRP** (*Disaster Recovery Plan*) | Plan de reprise après sinistre : objectifs, scénarios, procédures |
| **`--force-new-cluster`** | Relance un swarm mono-manager à partir du journal Raft local, sans quorum |
| **Raft** | Algorithme de consensus qui réplique l'état du cluster entre les managers Swarm |
| **Quorum** | Majorité de managers nécessaire pour piloter un swarm (chapitre 5) |
| **Rançongiciel** (*ransomware*) | Logiciel malveillant qui chiffre les données pour exiger une rançon |
| **Règle 3-2-1** | 3 copies des données, sur 2 supports, dont 1 hors site |
| **Rétention** | Durée de conservation des sauvegardes (ex. schéma GFS) |
| **RPO** (*Recovery Point Objective*) | Perte de données maximale acceptable |
| **RTO** (*Recovery Time Objective*) | Durée d'indisponibilité maximale acceptable |
| **Runbook** | Procédure écrite, pas à pas, pour exécuter une opération (ici, une reprise) |
| **Sauvegarde à chaud / à froid** | Avec le service en marche / à l'arrêt |
| **Sauvegarde logique / physique** | Export des données (dump) / copie des fichiers de la base |
| **Sinistre** (*disaster*) | Événement entraînant une perte de données ou une indisponibilité |

---

## Travaux pratiques

> Prérequis : les trois VM. Les TP 1, 2 et 5 se font sur `manager1` ; le TP 3 utilise les trois VM (Swarm). Fichiers et scripts d'aide dans `~/demos/avance/12/` ; images `alpine:3.22`, `postgres:17`, `nginx:1.28-alpine` préparées par le provisionnement.
>
> Solutions : [Exercices/12_SauvegardeEtReprise.md](Exercices/12_SauvegardeEtReprise.md)

### TP 1 — Sauvegarde et restauration d'un volume

1. Créez un volume `tp1-data` et écrivez-y deux fichiers (par un conteneur jetable `alpine`). Listez-les.
2. Sauvegardez le volume dans une archive `tp1-data.tar.gz` avec un conteneur jetable et `tar`. Pourquoi monter le volume en lecture seule suffit-il ?
3. Supprimez le volume (le sinistre). Recréez-le vide et restaurez l'archive. Vérifiez que les deux fichiers sont revenus, identiques.
4. Calculez la somme de contrôle (`sha256sum`) de l'archive et expliquez à quoi elle sert dans une stratégie de sauvegarde.

### TP 2 — Sauvegarde logique d'une base de données

1. Lancez un PostgreSQL (`postgres:17`) avec un volume. Créez une table `factures` et insérez-y deux lignes.
2. Faites une sauvegarde **logique** avec `pg_dump` (format `-Fc`). Quelle taille ? Pourquoi `pg_dump` est-il préférable à une copie du volume à chaud ?
3. Détruisez la base **et son volume**. Lancez un PostgreSQL neuf et restaurez le dump avec `pg_restore`. Vérifiez les données.
4. À quel moment une sauvegarde **physique** (copie de fichiers) serait-elle malgré tout pertinente ?

### TP 3 — Sauvegarde et restauration de l'état Swarm

1. Sur `manager1`, initialisez un swarm, faites rejoindre `worker1` et `worker2`, puis créez un secret, une config et un service `web` à 3 répliques.
2. Sauvegardez l'état Swarm (`/var/lib/docker/swarm`) démon arrêté, dans une archive. Vérifiez que le cluster refonctionne après redémarrage.
3. Simulez la perte totale de l'état sur `manager1` (arrêt du démon, suppression du répertoire, redémarrage). Que renvoie `docker info` ?
4. Restaurez l'archive et relancez le cluster avec `docker swarm init --force-new-cluster`. Le service, le secret, la config et les workers sont-ils revenus ?
5. Pourquoi, avec plusieurs managers, vaut-il mieux sauvegarder sur un manager **non leader** ?

### TP 4 — Concevoir un plan de reprise (sur papier)

Pour l'application « boutique » du [chapitre 4](04_PatternsDArchitecture.md) (catalogue sans état, commandes + base, facturation sans état, passerelle) :

1. Dressez la liste de ce qui doit être sauvegardé, et de ce qui est **reproductible**.
2. Proposez un **RPO** et un **RTO** pour chaque service, justifiés par sa criticité.
3. Écrivez la **procédure de reprise** (runbook) du scénario « le volume de la base `commandes-db` est perdu ».
4. Vérifiez votre plan au regard de la règle **3-2-1**.

### TP 5 — Transfert d'image hors ligne

1. Exportez l'image `alpine:3.22` avec `docker image save`. Quelle taille ?
2. Simulez une machine « sans registre » : supprimez l'image locale, puis réimportez-la avec `docker image load`.
3. En quoi `save`/`load` diffère-t-il d'un `pull`/`push` vers un registre ? Quand chacun est-il adapté ?

---

➡️ **Chapitre suivant** : [13. Tests de montée en charge](13_TestsDeMonteeEnCharge.md)
