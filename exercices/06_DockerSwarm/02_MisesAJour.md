# Exercice 2 — Sondage : déployer sans interruption

Notions travaillées : **contrôle de santé** d'un service, **mises à jour progressives** (`update_config` : `order`, `parallelism`, `delay`, `monitor`, `failure_action`), **mesure** de la disponibilité, **retour arrière automatique** (`rollback_config`), **script de déploiement** qui échoue proprement, **rotation** d'une configuration et d'un secret.

> Prérequis : l'exercice 1 terminé (cluster, service `registry`, stack `sondage` en `1.0.0` avec 3 répliques, config `sondage_config_v2`).

## Le scénario

Le sondage est en production. Chaque mise à jour doit désormais se faire **sans aucune requête en erreur**, et une mise à jour ratée doit **revenir seule** à la version précédente, en faisant échouer la chaîne de déploiement.

Mesurez toujours depuis **un second terminal** (sur `worker2`, par exemple) avec l'outil fourni :

```bash
~/sondage/outils/charge.sh http://192.168.56.111:8000 60     # URL, durée en secondes
```

```text
10:02:11 v1.0.0×5
10:02:12 v1.0.0×3 v1.1.0×2
10:02:13 v1.1.0×4 ERREUR×1
```

---

## Partie 1 — Une première mise à jour, avec les réglages par défaut

1. Préparez la version **`1.1.0`** : changez le titre de la page (`<title>` de `app/static/index.html`), construisez l'image avec `APP_VERSION=1.1.0` et poussez-la dans le registry.
2. Lancez la mesure, puis mettez à jour la stack vers `1.1.0` (en modifiant `stack.yaml`). Relevez la durée de la mise à jour et le nombre d'erreurs.

   ```bash
   docker service inspect sondage_app --format '{{json .Spec.UpdateConfig}}' | jq
   docker service ps sondage_app
   ```

   (Q) Quels sont les réglages par défaut (`Parallelism`, `Delay`, `Order`, `FailureAction`, `Monitor`) ? Dans quel ordre les tâches sont-elles remplacées ? D'où viennent les erreurs ?

---

## Partie 2 — Le contrôle de santé

L'image ne déclare pas de `HEALTHCHECK` : Swarm considère qu'une tâche est prête **dès que son processus a démarré**, avant même qu'uvicorn écoute.

1. Ajoutez au service `app` de `stack.yaml` un **`healthcheck`** qui interroge `/health` (toutes les 5 s, délai 2 s, 3 essais, période de démarrage 10 s, vérifiée chaque seconde).

   > 💡 L'image ne contient ni `curl` ni `wget` : utilisez Python (`urllib.request`).

2. Redéployez, puis observez une tâche qui démarre :

   ```bash
   docker service ps sondage_app
   docker ps --filter label=com.docker.swarm.service.name=sondage_app     # sur un nœud
   ```

   (Q) Par quels états passe un conteneur ? Pendant combien de temps une nouvelle tâche reste-t-elle à `starting` ? Pourquoi le redéploiement a-t-il remplacé toutes les tâches alors que l'image n'a pas changé ?

---

## Partie 3 — Une politique de mise à jour

1. Ajoutez au service `app` une politique de mise à jour et de retour arrière :

   | Réglage | `update_config` | `rollback_config` |
   |---------|-----------------|-------------------|
   | Tâches à la fois | 1 | 0 (toutes) |
   | Pause entre deux lots | 5 s | — |
   | Ordre | démarrer la nouvelle avant d'arrêter l'ancienne | idem |
   | Surveillance après chaque lot | 15 s | — |
   | En cas d'échec | **retour arrière** | — |

2. Publiez une **`1.1.1`** (même code), lancez la mesure, puis déployez-la. (Q) Combien d'erreurs ? Combien de temps ? Calculez la durée théorique et comparez.
3. (Q) Pourquoi `parallelism: 0` pour le retour arrière ? Pourquoi `start-first` serait-il une mauvaise idée pour le service `redis` ?

---

## Partie 4 — Des mises à jour ratées

1. **Configuration invalide** : créez `sondage-v3.json` avec **un seul** choix, déclarez la config `sondage_config_v3` et déployez-la. Pendant la mise à jour :

   ```bash
   docker service ps sondage_app
   docker service inspect sondage_app --format '{{json .UpdateStatus}}' | jq
   docker service logs sondage_app --since 2m | grep -i erreur
   ```

   (Q) Que se passe-t-il ? Combien de temps avant le retour arrière ? Le sondage a-t-il été interrompu ? Que contient `UpdateStatus` à la fin ? Quelle config est utilisée maintenant, et **que dit le fichier `stack.yaml`** ?

2. **Faute de frappe** : remettez la config `v2` dans le fichier, et déployez l'image `localhost:5000/sondage:1.1.2`, **qui n'existe pas**. (Q) Que se passe-t-il ? Quelle différence avec le cas précédent ?

3. (Q) `docker stack deploy` a-t-il signalé ces échecs ? Quel est son code de sortie, avec et sans `--detach=false` ?

---

## Partie 5 — Un script de déploiement

Écrivez **`deployer.sh`** :

```text
./deployer.sh VERSION [CONFIG]       ex. : ./deployer.sh 1.1.1 sondage_config_v2
```

- la version et le nom de la config sont passés à `stack.yaml` par des **variables d'environnement** (`image: localhost:5000/sondage:${SONDAGE_VERSION:?}`…) : le fichier ne change plus à chaque déploiement. Rangez les configurations dans `configs/`, sous le nom de la config (`configs/sondage_config_v2.json`, `configs/sondage_config_v3.json`) ;
- le script vérifie d'abord que l'image **existe dans le registry** (`docker buildx imagetools inspect`), sinon il s'arrête ;
- il déploie avec `--detach=false`, **attend** que `UpdateStatus.State` du service `app` ne soit plus `updating` ni `rollback_started`, puis affiche « déployé » et renvoie **0** si l'état est `completed` (ou absent : premier déploiement), sinon il affiche l'état et le message et renvoie **1** ;
- il affiche enfin l'image qui tourne réellement.

Testez : `1.1.1` + `v2` (succès), `1.1.2` (refusé avant le déploiement), `1.1.1` + `v3` (échec, retour arrière, code 1).

(Q) Après l'échec, que vaut `SONDAGE_VERSION` dans votre chaîne de déploiement, et quelle version tourne ? Pourquoi est-ce dangereux pour le **prochain** déploiement ?

---

## Partie 6 — Rotation du mot de passe Redis

Le mot de passe Redis a fuité : il faut le changer.

1. Créez `sondage_redis_password_v2`, faites pointer le secret de la stack vers lui, lancez la mesure et redéployez. (Q) Dans quel ordre les services sont-ils mis à jour ? Y a-t-il des erreurs ? Pourquoi ?
2. (Q) Pourquoi `docker secret rm sondage_redis_password_v1` échoue-t-il avant le redéploiement, et réussit-il après ?
3. (Q) Comment faire une rotation **sans** interruption ? (Indice : Redis accepte **plusieurs mots de passe** pour un même utilisateur : `ACL SETUSER default >nouveau`.) Décrivez les étapes.

---

## Bonus

- Ajoutez au `healthcheck` de `redis` un `redis-cli ping` authentifié, et vérifiez que le service `redis` ne repasse en `running` qu'une fois Redis prêt.
- Créez la config avec un **nom calculé** à partir de son contenu (`name: sondage_config_${CONFIG_HASH}`, avec `CONFIG_HASH=$(sha256sum sondage.json | cut -c1-8)`) : plus besoin de numéroter les versions à la main. Quels anciens objets faut-il penser à supprimer ?
- Mettez à jour avec `docker service update --image ... --update-failure-action pause` : quelle commande relance une mise à jour en pause ?

> ⚠️ **Ne nettoyez pas** : l'exercice 3 part de cet état.
