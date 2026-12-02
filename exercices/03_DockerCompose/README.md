# Exercices — Docker Compose

| Exercice | Contenu | Notions |
|----------|---------|---------|
| [`01_postgres-pgadmin`](01_postgres-pgadmin/README.md) | PostgreSQL + pgAdmin 4 | services, volumes nommés, réseau `internal`, publication de port, DNS des services |
| [`02_citations-fullstack`](02_citations-fullstack/README.md) | Front React + back NestJS + PostgreSQL + pgAdmin 4 | `build`, plusieurs réseaux, `.env`, *seed* SQL (`/docker-entrypoint-initdb.d`), `healthcheck`, `depends_on`, reverse proxy |

Ordre conseillé : `01` puis `02` (le second réutilise la base de données et pgAdmin du premier).

Prérequis : Docker Engine et `docker compose` (v2 ou ultérieur). Vérification :

```bash
docker compose version
```
