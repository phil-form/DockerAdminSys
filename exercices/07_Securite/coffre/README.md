# Exercice 1 — Durcir un conteneur (Coffre)

Technologie : Python 3.13 (bibliothèque standard uniquement, aucune dépendance)

Commande d'exécution : `python app.py`

Port : 8000

| Variable | Rôle | Défaut |
|----------|------|--------|
| `API_TOKEN` | Jeton d'API (en clair) | — |
| `API_TOKEN_FILE` | Fichier contenant le jeton (prioritaire sur `API_TOKEN`) | — |
| `DATA_DIR` | Dossier des notes | `/data` |

| Point d'accès | Rôle |
|---------------|------|
| `GET /audit` | Ce que le processus a le droit de faire : UID, *capabilities*, `no_new_privs`, seccomp, écriture sur `/`, socket Docker, origine du jeton |
| `GET /notes` | Liste des notes |
| `POST /notes` | Ajoute une note (corps = texte), en-tête `Authorization: Bearer <jeton>` |
| `GET /health` | `ok` |

L'équipe de développement livre un `Dockerfile` et un `compose.yaml` « qui marchent ». Votre mission : les rendre **sûrs** sans casser l'application.

## Travail demandé

1. Lancez la version livrée (`docker compose up -d --build`) et notez la réponse de `curl -s localhost:8000/audit`. Puis montrez deux problèmes :

   ```bash
   docker inspect -f '{{json .Config.Env}}' coffre-coffre-1
   docker compose exec coffre apk add -q docker-cli
   docker compose exec coffre docker run --rm -v /:/hote alpine head -1 /hote/etc/shadow
   ```

   Qu'avez-vous obtenu, et quelles lignes du `compose.yaml` le permettent ?

2. Corrigez le **`Dockerfile`** : l'application doit tourner avec un utilisateur dédié, non-root, d'UID fixe, qui peut écrire dans `/data` mais pas modifier son propre code.

3. Corrigez le **`compose.yaml`** :
   - plus de `privileged` ni de socket Docker ;
   - aucune *capability* ;
   - `no-new-privileges` ;
   - système de fichiers racine en lecture seule (seul `/data` reste inscriptible) ;
   - jeton passé par un **secret Compose** (fichier `api_token.txt`, généré avec `openssl rand -hex 16`, hors Git) et non plus par une variable ;
   - port publié sur `127.0.0.1` uniquement ;
   - limites de mémoire et de nombre de processus.

4. Relancez et vérifiez :
   - le nouveau `/audit` ;
   - `docker inspect` ne montre plus le jeton ;
   - `apk add` et l'écriture dans `/app` échouent ;
   - une note s'ajoute avec le bon jeton (`401` avec l'ancien) et survit à `docker compose up -d --force-recreate` ;
   - le service n'est plus joignable depuis une autre machine.

Bonus :

- Quelle est la valeur de `seccomp` avant et après ? Pourquoi `privileged` la change-t-il ?
- Regardez les droits de `/run/secrets/api_token` dans le conteneur. Un secret Compose (`file:`) est-il chiffré ? Que changerait un secret **Swarm** ?

Nettoyage : `docker compose down -v && docker rmi coffre:1.0 coffre:1.1`
