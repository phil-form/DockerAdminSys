# Exercice 1 — PostgreSQL et pgAdmin 4

Objectif : décrire dans un fichier `compose.yaml` une base de données **PostgreSQL** et son outil d'administration web **pgAdmin 4**. La base ne doit être joignable **que par pgAdmin** : seul pgAdmin est exposé sur votre machine, sur le port **8081**.

## Architecture attendue

```text
        Votre navigateur
               │  http://<hôte>:8081
               ▼
┌─────────────────────────────────────────────────────────┐
│ Projet Compose « pgadmin-tp »                           │
│                                                         │
│   réseau admin-net (bridge normal)                      │
│   ┌──────────────────┐                                  │
│   │     pgadmin      │  port 80 publié sur 8081         │
│   └────────┬─────────┘                                  │
│            │                                            │
│   réseau db-net (internal : pas d'accès extérieur)      │
│   ┌────────┴─────────┐                                  │
│   │        db        │  port 5432 NON publié            │
│   └──────────────────┘                                  │
│     volume db-data          volume pgadmin-data         │
└─────────────────────────────────────────────────────────┘
```

## Informations utiles

| Image | Rôle | Port interne | Dossier de données | Variables obligatoires |
|-------|------|--------------|--------------------|------------------------|
| `postgres:17` | Base de données | 5432 | `/var/lib/postgresql/data` | `POSTGRES_PASSWORD` (facultatives : `POSTGRES_USER`, `POSTGRES_DB`) |
| `dpage/pgadmin4:9` | Administration web | 80 | `/var/lib/pgadmin` | `PGADMIN_DEFAULT_EMAIL`, `PGADMIN_DEFAULT_PASSWORD` |

> ⚠️ `PGADMIN_DEFAULT_EMAIL` doit être une adresse au format valide (par exemple `admin@example.com`), sinon le conteneur pgAdmin s'arrête au démarrage.

## Travail demandé

1. Dans ce dossier, écrivez un fichier `compose.yaml` (nom de projet : `pgadmin-tp`) contenant :
   - un service `db` (PostgreSQL), utilisateur `app`, base `appdb`, mot de passe de votre choix, données dans un **volume nommé** `db-data` ;
   - un service `pgadmin` (pgAdmin 4), données dans un volume nommé `pgadmin-data`, avec une **redirection de port** (*port forwarding*) du port **8081** de l'hôte vers le port 80 du conteneur ;
   - un réseau `db-net` **interne** (`internal: true`) auquel sont reliés `db` et `pgadmin` ;
   - un réseau `admin-net` (normal) auquel seul `pgadmin` est relié.
2. Lancez le projet en arrière-plan, puis vérifiez l'état des services et les ports publiés.
3. Ouvrez `http://<hôte>:8081`, connectez-vous à pgAdmin, puis enregistrez le serveur PostgreSQL (*Register > Server*).
   - (Q) Quel **nom d'hôte** (*Host name/address*) faut-il indiquer ? Pourquoi `localhost` ne fonctionne-t-il pas ?
4. Dans pgAdmin, créez une table `contacts` dans la base `appdb` et insérez une ligne (*Query Tool*).
5. Prouvez que PostgreSQL **n'est pas joignable** depuis l'extérieur :
   - (Q) Le port 5432 est-il publié ? Montrez-le avec une commande `docker compose`.
   - (Q) Depuis le conteneur `db`, essayez de résoudre ou de joindre une adresse Internet. Que se passe-t-il ?
6. (Q) Pourquoi `pgadmin` doit-il être relié **aussi** à `admin-net` ? Que se passerait-il s'il n'était relié qu'à `db-net` ?
7. Persistance :
   - Supprimez le projet avec `docker compose down`, relancez-le : la table `contacts` existe-t-elle encore ? Et le serveur enregistré dans pgAdmin ?
   - Recommencez avec `docker compose down -v`. (Q) Que s'est-il passé ?

## Bonus

- Ajoutez un **contrôle de santé** (`healthcheck`) à `db` avec la commande `pg_isready`, puis faites démarrer `pgadmin` **seulement** quand la base est prête (`depends_on` + `condition`).
- Sortez les identifiants du fichier `compose.yaml` : placez-les dans un fichier `.env` et utilisez l'interpolation `${VARIABLE}`.
- Évitez de ressaisir le serveur à chaque nouveau volume : au premier démarrage, pgAdmin lit un fichier `/pgadmin4/servers.json` qui décrit les serveurs à préenregistrer. Écrivez ce fichier et montez-le dans le conteneur (documentation : *pgAdmin 4 > Container Deployment*).
