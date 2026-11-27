# Exercice — Tâches (ASP.NET Core)

Technologie : .NET 10 (ASP.NET Core, langage C#)

Cette application est écrite en **C#**, un langage **compilé** : le code source doit d'abord être restauré (téléchargement des dépendances NuGet) puis compilé et « publié » dans un dossier contenant tout ce qu'il faut pour l'exécuter (étape de *build*). C'est ensuite la DLL publiée qui est lancée.

Restauration des dépendances : `dotnet restore`

Commande de compilation (*build*) : `dotnet publish -c Release -o publish`

Commande d'exécution : `dotnet publish/Taches.dll`

Port :

- dans un conteneur basé sur les images officielles Microsoft (`mcr.microsoft.com/dotnet/...`) : **8080**, fixé par la variable d'environnement `ASPNETCORE_HTTP_PORTS` déjà définie dans ces images ;
- en local, hors conteneur : 5000.

Variables d'environnement (facultatives) :

| Variable                 | Rôle                                      | Valeur par défaut (images Microsoft) |
|--------------------------|-------------------------------------------|--------------------------------------|
| `ASPNETCORE_HTTP_PORTS`  | Port(s) d'écoute HTTP                     | `8080`                               |
| `ASPNETCORE_ENVIRONMENT` | Environnement (`Development`, `Production`…) | `Production`                      |

Points d'accès :

| Méthode | URL                        | Rôle                                   |
|---------|----------------------------|----------------------------------------|
| GET     | `/`                        | Page web                               |
| GET     | `/api/todos`               | Toutes les tâches (JSON)               |
| GET     | `/api/todos/{id}`          | Une tâche par son identifiant          |
| POST    | `/api/todos`               | Ajoute une tâche (`{"title": "..."}`)  |
| PUT     | `/api/todos/{id}/toggle`   | Marque la tâche terminée / à faire     |
| DELETE  | `/api/todos/{id}`          | Supprime une tâche                     |
| GET     | `/api/info`                | Version, nom d'hôte, version de .NET   |
| GET     | `/health`                  | Contrôle de santé                      |

## Travail demandé

> Images utiles : `mcr.microsoft.com/dotnet/sdk:10.0` (SDK : compilateur et outils de build) et `mcr.microsoft.com/dotnet/aspnet:10.0` (*runtime* ASP.NET Core seul, sans compilateur).

1. Écrivez un `Dockerfile` qui **restaure, compile et publie** l'application pendant la construction de l'image, puis lance la DLL publiée au démarrage du conteneur. Quelle image de base devez-vous choisir pour pouvoir compiler ?
2. Construisez l'image `taches:1.0`.
3. Lancez un conteneur nommé `taches` accessible sur le port 8095 de votre machine, puis testez la page web et l'API :

   ```bash
   curl http://localhost:8095/api/todos
   curl -X POST http://localhost:8095/api/todos -H 'Content-Type: application/json' \
        -d '{"title": "Publier mon image"}'
   ```

4. Lancez un second conteneur qui écoute sur le port 5000 **à l'intérieur** du conteneur et publiez-le sur le port 8096 de votre machine.

Bonus :

- Ajoutez un fichier `.dockerignore` (pensez à `bin/` et `obj/`).
- Lancez un conteneur en environnement `Development` et vérifiez-le avec `/api/info`.
- Comparez la taille de votre image (`docker images taches`) avec celle de `mcr.microsoft.com/dotnet/aspnet:10.0`. Que contient votre image qui n'est pas nécessaire pour **exécuter** l'application ?
