# Exercices — Patterns d'architecture

Une seule application, **`galerie`**, qui sert de fil rouge aux deux exercices, à faire dans l'ordre : le second part du résultat du premier.

| Ordre | Exercice | Pattern | Notions |
|-------|----------|---------|---------|
| 1 | [`01_Stateless.md`](01_Stateless.md) | **Stateless** | état caché (mémoire, disque du conteneur, journaux), réplication derrière un répartiteur, sessions collantes et leurs limites, externalisation (Redis, volume partagé, sortie standard), preuve par `read_only` |
| 2 | [`02_Sidecars.md`](02_Sidecars.md) | **Sidecar** (et **ambassadeur** en bonus) | proxy dans l'espace réseau de l'application, journaux par volume partagé, débogage (`--network` / `--pid container:`), piège du redémarrage, un couple par réplique (ancres YAML, alias réseau) |

## L'application

Dossier [`galerie/`](galerie/) : partage d'images entre collègues (Python 3.13, FastAPI). On se connecte avec un nom, on dépose des images, on les affiche.

| Point d'accès | Rôle |
|---------------|------|
| `GET /` | Page web (navigateur) |
| `POST /api/connexion` `{"nom": "alice"}` | Ouvre une session (cookie `galerie_session`) |
| `GET /api/moi` | Utilisateur connecté, ou `401` |
| `POST /api/deconnexion` | Ferme la session |
| `PUT /api/images/<nom>` (corps : le fichier) | Dépose une image (connexion obligatoire) |
| `GET /api/images` | Liste des images déposées |
| `GET /images/<nom>` | Le fichier de l'image |
| `GET /api/info` | Version, nom du conteneur, stockage utilisé, emplacement des fichiers et du journal |
| `GET /health` | `ok` |

Chaque réponse porte l'en-tête **`X-Servi-Par`** (nom du conteneur qui a répondu), et la plupart des réponses JSON un champ **`par`**.

| Variable | Rôle | Défaut |
|----------|------|--------|
| `STOCKAGE` | `memoire` ou `redis` : où sont gardées les sessions et la liste des images | `memoire` |
| `REDIS_URL` | Adresse de Redis | `redis://redis:6379/0` |
| `FICHIERS_DIR` | Répertoire des images déposées | `/app/fichiers` |
| `JOURNAL` | Fichier du journal d'accès, ou `-` pour la sortie standard | `/app/journaux/acces.log` |
| `HOST` | Adresse d'écoute (`127.0.0.1` : joignable uniquement depuis l'espace réseau du conteneur) | `0.0.0.0` |
| `PORT` | Port d'écoute | `8000` |

Fichiers fournis :

| Fichier | Contenu |
|---------|---------|
| `Dockerfile` | Image `galerie` (utilisateur non root `app`, sans `curl`, `ps` ni `ss`) |
| `compose.yaml` | La version livrée : un seul conteneur, port 8080 |
| `nginx/lb.conf` | Configuration d'un répartiteur nginx devant les répliques du service `app` |
| `images-test/` | Trois petites images PNG pour les tests |

## Prérequis

- Docker Engine 29 et `docker compose` v2 ou ultérieur, sur `manager1` (dossier copié dans `~/galerie`) ; `curl` et `jq`.
- Images : `python:3.13-slim`, `nginx:1.28-alpine`, `redis:8-alpine`, `alpine:3.22`, `nicolaka/netshoot`.
- Chapitre de référence : partie 2, chapitre 4 (4.1 *Stateless*, 4.2 *Sidecar*, 4.3 *Ambassador*).
