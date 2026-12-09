# Exercices — Docker Swarm

Une seule application, **`sondage`**, déployée dans un cluster de trois nœuds. Elle sert de fil rouge aux trois exercices, à faire dans l'ordre : chacun part de l'état laissé par le précédent.

| Ordre | Exercice | Thème | Notions |
|-------|----------|-------|---------|
| 1 | [`01_Deploiement.md`](01_Deploiement.md) | **De Compose à Swarm** | cluster, images et registry dans le cluster, `stack.yaml`, réseaux overlay, routing mesh, secrets, configs, options ignorées, dépendances entre services |
| 2 | [`02_MisesAJour.md`](02_MisesAJour.md) | **Déployer sans interruption** | contrôle de santé, `update_config` (`order`, `parallelism`, `delay`, `monitor`, `failure_action`), mesure de la disponibilité, retour arrière automatique, script de déploiement, rotation d'une configuration et d'un secret |
| 3 | [`03_Exploitation.md`](03_Exploitation.md) | **Exploiter le cluster** | labels, contraintes, préférences, `max_replicas_per_node`, réservations et limites, service global, maintenance (`drain`), panne d'un nœud, rééquilibrage, service avec état et volumes locaux |

## L'application

```text
                      routing mesh (port 8000 sur chaque nœud)
                                     │
              ┌──────────────────────┼──────────────────────┐
              ▼                      ▼                      ▼
        ┌───────────┐          ┌───────────┐          ┌───────────┐
        │  app (1)  │          │  app (2)  │          │  app (3)  │   FastAPI, sans état
        └─────┬─────┘          └─────┬─────┘          └─────┬─────┘
              └──────────────────────┼──────────────────────┘
                                     │  réseau overlay « donnees »
                               ┌─────┴─────┐
                               │   redis   │   les votes (volume)
                               └───────────┘
```

Dossier [`sondage/`](sondage/) : une question, des choix, des votes stockés dans Redis.

| Point d'accès | Rôle |
|---------------|------|
| `GET /` | Page de vote (navigateur) |
| `GET /api/sondage` | La question et les choix |
| `POST /api/votes` `{"choix": "..."}` | Enregistre un vote ; la réponse indique **quel conteneur** l'a traité |
| `GET /api/resultats` | Les résultats |
| `GET /api/info` | Version, nom du conteneur, état de la connexion Redis, temps depuis le démarrage |
| `GET /health` | `200` si la configuration est valide, `503` sinon (Redis n'est **volontairement pas** testé) |

| Paramètre | Rôle | Défaut |
|-----------|------|--------|
| `APP_VERSION` | Version affichée (argument de build) | `dev` |
| `SONDAGE_CONFIG` | Fichier JSON de la question et des choix, **lu une seule fois, au démarrage** | `/etc/sondage/sondage.json` (copie de `sondage.json`) |
| `REDIS_HOST` | Nom du serveur Redis | `redis` |
| `REDIS_PASSWORD` ou `REDIS_PASSWORD_FILE` | Mot de passe Redis, ou **fichier** qui le contient (convention `_FILE`) | aucun |

Fichiers fournis :

| Fichier | Contenu |
|---------|---------|
| `Dockerfile` | Image de l'application (port 8000, utilisateur non root, **sans** `HEALTHCHECK`) |
| `compose.yaml` | Environnement de **développement** sur une seule machine |
| `sondage.json` | La question et les choix |
| `outils/charge.sh` | Interroge le sondage 5 fois par seconde et affiche chaque seconde les versions servies et les erreurs |

Essai en local, avant de passer au cluster :

```bash
docker compose up -d --build
curl -s localhost:8000/api/info | jq
curl -s -X POST localhost:8000/api/votes -H 'Content-Type: application/json' -d '{"choix": "Docker Swarm"}'
docker compose down -v
```

## Prérequis

- **Trois machines** Docker Engine 29 qui se joignent par le réseau : les VM du laboratoire `manager1` (192.168.56.111), `worker1` (.112) et `worker2` (.113). Les commandes `docker service`, `docker stack`, `docker node` se lancent sur `manager1`.
- Le dossier `sondage/` copié dans `~/sondage` sur `manager1`.
- `curl` et `jq`.
- Chapitres de référence : partie 1, chapitre 10 (Swarm) ; partie 2, chapitres 5 (cluster), 6 (orchestration) et 7 (réseau).

> 💡 Avec **une seule machine**, `docker swarm init` suffit pour presque tout : seules les questions sur le placement, la maintenance et la panne d'un nœud demandent plusieurs nœuds.
