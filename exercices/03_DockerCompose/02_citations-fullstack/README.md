# Exercice 2 — Citations : front, back, base de données et pgAdmin

Objectif : conteneuriser une application complète en **quatre services** décrits dans un seul fichier `compose.yaml` :

| Service | Contenu | Fourni |
|---------|---------|--------|
| `front` | Interface web **React** (Vite), servie par **nginx** | code dans `front/`, configuration nginx `front/nginx.conf` |
| `back` | API REST **NestJS** (reprise de l'exercice « Citations »), qui lit les citations dans PostgreSQL | code dans `back/` |
| `db` | **PostgreSQL 17**, initialisé avec des citations (*seed*) | scripts SQL dans `db/seed/` |
| `pgadmin` | **pgAdmin 4**, pour administrer la base | — |

À vous d'écrire : `back/Dockerfile`, `front/Dockerfile`, les `.dockerignore`, `compose.yaml` et `.env`.

## Architecture attendue

```text
                 Votre navigateur
          │ :8080                    │ :8081
          ▼                          ▼
┌────────────────────────────────────────────────────────────────┐
│ Projet Compose « citations »                                   │
│                                                                │
│  front-net                          admin-net                  │
│  ┌──────────────┐                   ┌──────────────┐           │
│  │    front     │ nginx             │   pgadmin    │           │
│  │ /      → SPA │                   └──────┬───────┘           │
│  │ /api/* → back│                          │                   │
│  └──────┬───────┘                          │                   │
│         │ http://back:3000                 │                   │
│  ┌──────┴───────┐                          │                   │
│  │     back     │ NestJS (port 3000, non publié)               │
│  └──────┬───────┘                          │                   │
│         │ db:5432                          │                   │
│  back-net (internal) ──────────────────────┘                   │
│  ┌──────────────┐                                              │
│  │      db      │ PostgreSQL (port 5432, non publié)           │
│  └──────────────┘                                              │
│   volumes : db-data, pgadmin-data                              │
└────────────────────────────────────────────────────────────────┘
```

Seuls `front` (port **8080**) et `pgadmin` (port **8081**) sont publiés. Le `back` et la `db` ne sont **pas** joignables depuis l'extérieur.

## L'application

### `back/` — API NestJS

Installation : `npm ci` · Compilation : `npm run build` · Exécution : `node dist/main` · Port : 3000

| Variable | Rôle | Valeur par défaut |
|----------|------|-------------------|
| `PORT` | Port d'écoute | `3000` |
| `DB_HOST` | Hôte PostgreSQL | `db` |
| `DB_PORT` | Port PostgreSQL | `5432` |
| `DB_USER` | Utilisateur | `citations` |
| `DB_PASSWORD` | Mot de passe | `citations` |
| `DB_NAME` | Base de données | `citations` |

| Méthode | URL | Rôle |
|---------|-----|------|
| GET | `/quotes` | Toutes les citations |
| GET | `/quotes/random` | Une citation au hasard |
| GET | `/quotes/{id}` | Une citation par son identifiant |
| POST | `/quotes` | Ajoute une citation (`{"text": "...", "author": "..."}`) |
| GET | `/info` | Version, nom d'hôte du conteneur, base utilisée, nombre de citations |
| GET | `/health` | Santé de l'API **et** de la base (`200` ou `503`) |

Au démarrage, l'API vérifie la connexion à PostgreSQL : si la base est injoignable, elle **s'arrête** avec le message `impossible de joindre PostgreSQL`.

### `front/` — React + nginx

Installation : `npm ci` · Compilation : `npm run build` (résultat : fichiers **statiques** dans `dist/`).

Une fois compilé, le front n'a plus besoin de Node.js : un simple serveur web suffit. Le fichier `front/nginx.conf` fourni :

- sert les fichiers de `dist/` (à copier dans `/usr/share/nginx/html`) ;
- relaie (*reverse proxy*) toutes les URL `/api/...` vers `http://back:3000/...`.

Il doit remplacer la configuration par défaut de l'image nginx : `/etc/nginx/conf.d/default.conf`.

### `db/seed/` — schéma et données initiales

| Fichier | Contenu |
|---------|---------|
| `01-schema.sql` | Création de la table `quotes` |
| `02-quotes.sql` | Insertion de 10 citations |

L'image `postgres` exécute automatiquement les fichiers `*.sql` et `*.sh` placés dans **`/docker-entrypoint-initdb.d/`**, par ordre alphabétique, **au premier démarrage uniquement** (quand le dossier de données est vide).

## Travail demandé

1. **Dockerfile du back** : installe les dépendances, compile et lance `node dist/main` (repartez de votre corrigé de l'exercice « Citations »).
2. **Dockerfile du front**, en **deux étapes** (*multi-stage build*) :
   - étape 1, à partir de `node:22-slim` : `npm ci` puis `npm run build` ;
   - étape 2, à partir de `nginx:1.28-alpine` : copie de `nginx.conf` et du dossier `dist/` produit par l'étape 1 (`COPY --from=...`).
3. **`.dockerignore`** pour chacun des deux dossiers.
4. **`.env`** : utilisateur, mot de passe et nom de la base, identifiants pgAdmin, ports publiés.
5. **`compose.yaml`** (nom de projet : `citations`) :
   - `db` : `postgres:17`, identifiants issus du `.env`, volume nommé `db-data`, dossier `db/seed` monté **en lecture seule** sur `/docker-entrypoint-initdb.d`, `healthcheck` avec `pg_isready` ;
   - `back` : construit depuis `back/`, image nommée `citations-back:2.0`, variables `DB_*`, démarre **quand la base est prête** ;
   - `front` : construit depuis `front/`, image nommée `citations-front:2.0`, publié sur `8080`, démarre après le `back` ;
   - `pgadmin` : comme dans l'exercice 1, publié sur `8081` ;
   - trois réseaux : `front-net` (front, back), `back-net` **interne** (back, db, pgadmin), `admin-net` (pgadmin).
6. Construisez et lancez le tout en une seule commande. Vérifiez l'état des services.
7. Testez :

   ```bash
   curl http://localhost:8080/                     # Page React (HTML)
   curl http://localhost:8080/api/quotes/random    # API, à travers nginx
   curl http://localhost:8080/api/info
   curl -X POST http://localhost:8080/api/quotes -H 'Content-Type: application/json' \
        -d '{"text": "Docker Compose, c est magique", "author": "Moi"}'
   ```

   Ouvrez aussi `http://<hôte>:8080` dans un navigateur, puis pgAdmin sur `:8081` : retrouvez la table `quotes` et votre citation.

## Questions

1. (Q) Le code React appelle `/api/quotes/random`, et non `http://back:3000/quotes/random`. Pourquoi l'adresse `http://back:3000` ne fonctionnerait-elle **pas** depuis le navigateur ?
2. (Q) Consultez les journaux de `db` au premier lancement : où voit-on l'exécution des scripts de *seed* ?
3. (Q) Faites `docker compose down` puis `docker compose up -d` : combien de citations ? Les scripts de *seed* ont-ils été rejoués ? Que faut-il faire pour repartir de la base initiale ?
4. (Q) Depuis le conteneur `front`, pouvez-vous joindre `db` ? Et `back` ? Expliquez avec les réseaux.
5. (Q) Le `back` peut-il accéder à Internet ? Et la `db` ? Pourquoi cette différence alors que les deux sont sur `back-net` ?
6. (Q) Retirez la condition de `depends_on` du `back` (forme courte) et supprimez tout (`down -v`) avant de relancer. Que se passe-t-il au premier démarrage ?

## Bonus

- Ajoutez au `back` un `HEALTHCHECK` qui interroge `/health` (attention : l'image `node:22-slim` ne contient ni `curl` ni `wget`), puis faites attendre le `front` jusqu'à ce que le `back` soit `healthy`.
- Ajoutez une politique de redémarrage (`restart`) aux quatre services. Arrêtez la base (`docker compose stop db`), observez `/api/health` et l'état du `back`, puis redémarrez-la.
- Rendez l'image du `back` plus légère et plus sûre : *build* multi-étapes, dépendances de production uniquement, utilisateur non `root`.
