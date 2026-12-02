# Exercice — Citations (NestJS)

Technologie : Node.js 22 (framework NestJS, langage TypeScript)

Cette application est écrite en **TypeScript** : Node.js ne sait pas l'exécuter directement. Le code doit d'abord être **compilé** en JavaScript (étape de *build*, résultat dans le dossier `dist/`), puis c'est ce JavaScript compilé qui est lancé.

Installation des dépendances : `npm ci` (dépendances exactes de `package-lock.json`)

Commande de compilation (*build*) : `npm run build`

Commande d'exécution : `node dist/main` (ou `npm run start:prod`)

Port : 3000

Variables d'environnement (facultatives) :

| Variable | Rôle          | Valeur par défaut |
|----------|---------------|-------------------|
| `PORT`   | Port d'écoute | `3000`            |

Points d'accès :

| Méthode | URL               | Rôle                                         |
|---------|-------------------|----------------------------------------------|
| GET     | `/`               | Page web (une citation au hasard)            |
| GET     | `/quotes`         | Toutes les citations (JSON)                  |
| GET     | `/quotes/random`  | Une citation au hasard                       |
| GET     | `/quotes/{id}`    | Une citation par son identifiant             |
| POST    | `/quotes`         | Ajoute une citation (`{"text": "...", "author": "..."}`) |
| GET     | `/info`           | Version, nom d'hôte et version de Node.js    |
| GET     | `/health`         | Contrôle de santé                            |

## Travail demandé

1. Écrivez un `Dockerfile` qui **installe les dépendances et compile** l'application pendant la construction de l'image, puis lance le JavaScript compilé au démarrage du conteneur.
2. Construisez l'image `citations:1.0`.
3. Lancez un conteneur nommé `citations` accessible sur le port 8090 de votre machine, puis testez la page web et l'API :

   ```bash
   curl http://localhost:8090/quotes/random
   curl -X POST http://localhost:8090/quotes -H 'Content-Type: application/json' \
        -d '{"text": "Docker, c est magique", "author": "Moi"}'
   ```

4. Lancez un second conteneur qui écoute sur le port 4000 **à l'intérieur** du conteneur (variable `PORT`) et publiez-le sur le port 8091 de votre machine.

Bonus :

- Ajoutez un fichier `.dockerignore`. Pourquoi est-il important de ne pas envoyer `node_modules/` et `dist/` dans le contexte de build ?
- Modifiez la constante `VERSION` dans `src/app.controller.ts` (`1.1.0`), reconstruisez l'image sous le tag `citations:1.1` et faites tourner les deux versions côte à côte.
- Regardez la taille de votre image (`docker images citations`). Listez le contenu du conteneur (`docker exec citations ls /app`, `docker exec citations du -sh /app/node_modules /app/src /app/dist`). Qu'est-ce qui est réellement nécessaire pour **exécuter** l'application ?
