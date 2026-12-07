# Exercice — Catalogue (Java / Spring Boot) : maîtriser le cache de build

Technologie : Java 21, Spring Boot 3.5, Maven 3.9

Notions travaillées : cache de couches, ordre des instructions, `.dockerignore`, multi-stage (JDK → JRE), **cache mounts** BuildKit, **secrets de build**, build avec Compose.

## L'application

API REST de catalogue de produits (données en mémoire).

| Étape | Commande | Résultat |
|-------|----------|----------|
| Téléchargement des dépendances seules | `mvn dependency:go-offline` | dépôt local Maven `~/.m2` (≈ 75 Mo ici) |
| Compilation + tests + paquet | `mvn package` | `target/catalogue.jar` (JAR exécutable, ≈ 23 Mo) |
| Exécution | `java -jar target/catalogue.jar` | serveur HTTP sur le port 8080 |

Images utiles :

| Image | Contenu | Usage |
|-------|---------|-------|
| `maven:3.9-eclipse-temurin-21` | Maven + JDK 21 complet (compilateur) | **construire** |
| `eclipse-temurin:21-jre-alpine` | JRE 21 seul (pas de compilateur), Alpine | **exécuter** |

Dépôt local Maven dans l'image `maven` : **`/root/.m2`**.

Variables d'environnement (facultatives) :

| Variable | Rôle | Défaut |
|----------|------|--------|
| `PORT` | Port d'écoute | `8080` |
| `CATALOGUE_MESSAGE` | Message renvoyé par `/api/info` | `Bienvenue dans le catalogue` |

Points d'accès :

| Méthode | URL | Rôle |
|---------|-----|------|
| GET | `/api/products` | Tous les produits (`?category=goodies` pour filtrer) |
| GET | `/api/products/{id}` | Un produit |
| POST | `/api/products` | Ajoute un produit (`{"name": "...", "category": "...", "price": 9.99}`) |
| GET | `/api/info` | Message, nom d'hôte, version de Java, nombre de CPU et **taille maximale du tas** (Mo) |
| GET | `/actuator/health` | Contrôle de santé (`{"status":"UP"}`) |

Fichiers particuliers :

- **`Dockerfile`** : fourni. Il **fonctionne**, mais il est lent et dangereux. C'est le point de départ.
- **`settings.xml`** : configuration Maven « de l'entreprise » (miroir du dépôt central + **identifiants**). Le mot de passe est fictif mais doit être traité comme un vrai secret : il ne doit **jamais** se retrouver dans une image.

> 💡 Pour mesurer la durée d'une construction : `time docker build -t catalogue:v1 .`
> Pour voir le détail de chaque étape (et savoir lesquelles sortent du cache, `CACHED`) : `docker build --progress=plain ...`

---

## Partie 1 — Diagnostiquer le Dockerfile fourni

1. Construisez l'image `catalogue:v1` avec le `Dockerfile` fourni et **chronométrez** la construction. Lancez un conteneur (port 8083 de votre machine → 8080) et testez `/api/products` et `/actuator/health`.
2. Relancez exactement la même construction sans rien modifier. Durée ? Pourquoi ?
3. Ajoutez une ligne dans `README.md`, puis reconstruisez. Durée ? Quelle instruction a invalidé le cache, et pourquoi un fichier de documentation provoque-t-il le re-téléchargement de toutes les dépendances ?
4. Modifiez le message par défaut dans `src/main/resources/application.properties`, reconstruisez. Durée ?
5. Inspectez l'image :
   - sa taille (`docker images catalogue`) ;
   - ce qu'elle contient : `docker run --rm --entrypoint sh catalogue:v1 -c "du -sh /root/.m2 /app/target /app/src"` ;
   - **cherchez le mot de passe** : `docker run --rm --entrypoint grep catalogue:v1 password /app/settings.xml`.

   (Q) Qu'est-ce qui est réellement nécessaire pour **exécuter** l'application ? Quels sont les deux problèmes de sécurité de cette image ?

**Attendu** : un petit tableau « modification → durée du build » et la liste des problèmes (taille, contenu inutile, secret dans l'image, utilisateur `root`).

---

## Partie 2 — Réordonner les instructions (cache de couches)

Écrivez un nouveau Dockerfile (`v2.Dockerfile`) :

1. **`.dockerignore`** : excluez tout ce qui n'est pas nécessaire au build (`target/`, fichiers d'IDE, `.git`, les Dockerfile, `README.md`… et **`settings.xml`**).
2. **Étape `build`** (`maven:3.9-eclipse-temurin-21`) :
   - copiez **d'abord `pom.xml` seul**, puis téléchargez les dépendances (`mvn -B dependency:go-offline`) ;
   - copiez **ensuite** `src/`, puis `mvn -B package`.
3. **Étape finale** (`eclipse-temurin:21-jre-alpine`) : uniquement le JAR (`COPY --from=build`), un **utilisateur non privilégié**, `EXPOSE 8080`, et un `ENTRYPOINT` qui lance le JAR.
4. Construisez (`docker build -f v2.Dockerfile -t catalogue:v2 .`) et refaites les mesures : **README modifié**, **source modifiée**, puis **`pom.xml` modifié** — pour ce dernier cas, ajoutez cette dépendance dans `<dependencies>` :

   ```xml
   <dependency>
       <groupId>org.apache.commons</groupId>
       <artifactId>commons-lang3</artifactId>
   </dependency>
   ```

   (Q) Quel est le gain quand seul le code change ? Que se passe-t-il quand on ajoute **une seule** dépendance au `pom.xml` ? Pourquoi ?
5. (Q) Comparez la taille de `catalogue:v2` à celle de `catalogue:v1`. D'où vient la différence ?
6. (Q) Regardez les journaux d'un build après modification du code (`--progress=plain`) : Maven télécharge-t-il encore quelque chose pendant `mvn package` malgré `dependency:go-offline` ?

Remettez ensuite `pom.xml` dans son état d'origine (ou gardez la dépendance : elle sert à la partie 3).

---

## Partie 3 — BuildKit : cache mount et secret de build

Écrivez le Dockerfile final (`Dockerfile`), en partant de la v2 :

1. Ajoutez en première ligne `# syntax=docker/dockerfile:1`.
2. Remplacez la couche `dependency:go-offline` par un **cache mount** sur le dépôt Maven :

   ```dockerfile
   RUN --mount=type=cache,target=/root/.m2 mvn -B package
   ```

   Le répertoire `/root/.m2` est conservé **d'une construction à l'autre**, mais n'est **pas** stocké dans l'image.
3. Utilisez `settings.xml` comme **secret de build** : il doit être lisible par Maven pendant le `RUN`, et absent de l'image et de son historique.
   - Dans le Dockerfile : `--mount=type=secret,id=maven-settings` (le fichier est monté dans `/run/secrets/maven-settings`) et l'option Maven `-s /run/secrets/maven-settings` ;
   - À la construction : `docker build --secret id=maven-settings,src=settings.xml -t catalogue:1.0.0 .`
4. Ajoutez un `HEALTHCHECK` sur `/actuator/health` (l'image Alpine contient `wget`, pas `curl`).
5. Refaites les mesures, en partant d'un cache vide (`docker builder prune -af`) : **initial**, **README**, **source**, **`pom.xml` modifié**.

   (Q) Qu'est-ce qui change par rapport à la v2 quand le `pom.xml` est modifié ? Pourquoi ?
6. Prouvez que le secret n'est **pas** dans l'image : contenu du conteneur (`find / -name settings.xml`) et `docker history`.
7. (Q) Lancez `docker buildx du` : où le cache Maven est-il stocké ? Comment le vider ? Un `docker build --no-cache` réutilise-t-il le cache mount ?

**Attendu** : le tableau complet des durées v1 / v2 / v3 et une explication de chaque différence.

| Modification | v1 | v2 | v3 |
|--------------|----|----|----|
| Premier build (cache vide) | | | |
| Rien | | | |
| `README.md` | | | |
| Code source | | | |
| `pom.xml` (+1 dépendance) | | | |
| Taille de l'image | | | |

---

## Partie 4 — Construire avec Compose

Écrivez un `compose.yaml` qui :

- construit l'image `catalogue:1.0.0` à partir du `Dockerfile` final, **en lui passant le secret de build** `maven-settings` (clé `secrets:` de la section `build:` + section `secrets:` de premier niveau pointant vers `./settings.xml`) ;
- publie le port 8083 ;
- définit `CATALOGUE_MESSAGE` ;
- limite la mémoire du conteneur à 512 Mo (`mem_limit`).

Lancez avec `docker compose up -d --build`, puis :

- vérifiez l'état `healthy` (`docker compose ps`) ;
- (Q) Que vaut `maxHeapMb` dans `/api/info` ? Relancez sans limite mémoire et comparez. Comment la JVM choisit-elle la taille de son tas ?

---

## Bonus

- **Cache externe** : exportez le cache de build dans un dossier (`--cache-to type=local,dest=/tmp/cache-catalogue,mode=max`), videz le cache local (`docker builder prune -af`), puis reconstruisez avec `--cache-from type=local,src=/tmp/cache-catalogue`. Les étapes sortent-elles du cache ? Et le contenu du cache mount `/root/.m2`, est-il exporté ? (C'est ce mécanisme qu'utilise une CI dont les machines sont éphémères.)
- Ajoutez `ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=75"` dans l'image finale et observez l'effet sur `maxHeapMb`.
- Séparez les tests dans une étape `test` (`mvn test`) et construisez l'image finale avec `-DskipTests` : que faut-il faire pour que les tests soient malgré tout exécutés avant l'image finale ? (indice : BuildKit ne construit que les étapes **nécessaires** à la cible.)

## Nettoyage

```bash
docker compose down
docker rm -f catalogue
docker rmi catalogue:v1 catalogue:v2 catalogue:1.0.0
docker builder prune -af
```
