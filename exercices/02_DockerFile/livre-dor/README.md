# Exercice — Livre d'or (Python)

Technologie : Python 3.13 (framework Flask)

Installation des dépendances : `pip install -r requirements.txt`

Commande d'exécution : `python app.py`

Port : 5000

Variables d'environnement (facultatives) :

| Variable    | Rôle                      | Valeur par défaut |
|-------------|---------------------------|-------------------|
| `APP_TITLE` | Titre affiché sur la page | `Livre d'or`      |
| `APP_PORT`  | Port d'écoute             | `5000`            |

Contrôle de santé : `GET /health`

## Travail demandé

1. Écrivez un `Dockerfile` qui permet de lancer cette application dans un conteneur.
2. Construisez l'image `livre-dor:1.0`.
3. Lancez un conteneur et accédez à l'application depuis votre navigateur sur le port 8081 de votre machine.
4. Relancez un second conteneur avec un autre titre (`APP_TITLE`) sur le port 8082.

Bonus :

- Ajoutez un fichier `.dockerignore`.
- Que se passe-t-il pour les messages quand vous supprimez puis recréez le conteneur ? Pourquoi ?
- Modifiez une ligne de `templates/index.html` et reconstruisez l'image : quelles étapes sont reprises du cache ? Comment ordonner le `Dockerfile` pour que `pip install` ne soit pas relancé ?
