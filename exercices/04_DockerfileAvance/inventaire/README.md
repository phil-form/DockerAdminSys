# Exercice — Inventaire (Python / FastAPI) : scanner et corriger les vulnérabilités

Outils : **Trivy** (principal, libre, sans compte), **Docker Scout** (bonus, nécessite un compte Docker)

Notions travaillées : lecture d'un rapport de vulnérabilités, gravité et **statut** (`fixed`, `affected`, `will_not_fix`…), `--ignore-unfixed`, origine d'une vulnérabilité (image de base, paquet ajouté, binaire téléchargé, bibliothèque applicative, dépendance **transitive**), détection de **secrets**, analyse du Dockerfile (`trivy config`), correction, exceptions justifiées (`.trivyignore`), porte de qualité en CI (`--exit-code`), Trivy dans Compose.

> ⚠️ Les bases de vulnérabilités évoluent **chaque jour** : vos chiffres seront différents de ceux de votre voisin la semaine prochaine. Ce qui compte, ce sont les **ordres de grandeur** et votre **analyse**.

## Lancer Trivy

Trivy s'utilise en conteneur. Le volume `~/.cache/trivy` conserve la base de vulnérabilités entre deux scans (premier scan : téléchargement de la base, quelques dizaines de secondes).

```bash
mkdir -p ~/.cache/trivy
alias trivy='docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v $HOME/.cache/trivy:/root/.cache/ -v $PWD:/src -w /src aquasec/trivy:0.76.0'
trivy --version
```

Options utiles :

| Option | Rôle |
|--------|------|
| `image IMAGE` / `config FICHIER` / `fs DOSSIER` | Scanner une image / un Dockerfile / un dossier |
| `-q` | Masque les journaux de Trivy |
| `--severity HIGH,CRITICAL` | Filtre par gravité |
| `--ignore-unfixed` | Masque les vulnérabilités **sans correctif disponible** |
| `--scanners vuln,secret,misconfig` | Types d'analyse (par défaut pour une image : `vuln,secret`) |
| `--pkg-types os,library` | Paquets du système / bibliothèques applicatives |
| `--format table\|json\|cyclonedx` | Format de sortie (`json` + `jq` pour compter) |
| `--exit-code 1` | Code de sortie 1 si une vulnérabilité est trouvée (CI) |
| `--skip-db-update` | Utilise la base locale sans la mettre à jour |

---

## Partie 1 — Scanner des images publiques

Scannez les images suivantes (téléchargez-les si besoin) :

| Image | Remarque |
|-------|----------|
| `nginx:1.27-alpine` | Branche 1.27 d'nginx |
| `debian:bookworm-slim` | Debian 12 |
| `httpd:2.4` | Apache, Debian 13 |
| `postgres:17` | PostgreSQL, Debian 13 |
| `registry:2` | Registry Docker « v2 » |
| `registry:3` | Registry Docker « v3 » |

Pour chacune, relevez dans un tableau :

| Image | Cibles analysées (type) | Total | dont CRITICAL | Total avec `--ignore-unfixed` |
|-------|-------------------------|-------|---------------|-------------------------------|
| | | | | |

Puis répondez :

1. (Q) Quelles **cibles** Trivy analyse-t-il dans `postgres:17` et `registry:2` (lisez les titres des tableaux) ? Qu'est-ce qu'un `gobinary` ?
2. (Q) Pour les images **Debian**, `--ignore-unfixed` fait fondre le total. Pour les images **Alpine**, il ne change rien. Comptez les vulnérabilités par **statut** (`--format json` puis `jq`, voir ci-dessous) et expliquez la différence.

   ```bash
   trivy image -q --format json debian:bookworm-slim > debian.json
   jq -r '[.Results[].Vulnerabilities[]?.Status] | group_by(.) | map("\(.[0]) = \(length)")[]' debian.json
   ```

3. (Q) `nginx:1.27-alpine` : toutes ses vulnérabilités ont un correctif… alors pourquoi ne sont-elles pas corrigées dans l'image ? (Regardez sa date de création : `docker image inspect -f '{{.Created}}' nginx:1.27-alpine`.)
4. (Q) `registry:2` contre `registry:3` : d'où viennent les vulnérabilités de `registry:2`, et comment les corrige-t-on ?
5. (Q) Que signifient `affected`, `fixed`, `will_not_fix`, `fix_deferred` ? Une vulnérabilité `affected` est-elle sans danger ?

---

## Partie 2 — Scanner l'image de l'application

Le dossier contient l'application **inventaire** (API FastAPI, base SQLite) et un `Dockerfile` **fourni** : l'application fonctionne, mais personne n'a jamais scanné l'image.

1. Lisez le `Dockerfile` et le script `docker-entrypoint.sh` (rôle de `gosu`). Construisez l'image `inventaire:v1`, lancez-la (port 8000) et vérifiez `curl localhost:8000/info`.
2. Scannez-la : `trivy image -q inventaire:v1`. Relevez le total **par cible** (titres des tableaux).
3. Pour **chaque** problème ci-dessous, retrouvez dans le rapport (ou dans le JSON) d'où il vient, et à quelle ligne du Dockerfile il est dû :

   | Origine | Ce qu'il faut trouver |
   |---------|-----------------------|
   | **L'image de base** | Combien de vulnérabilités dans les paquets Debian ? Combien sont corrigeables ? Pourquoi autant ? |
   | **Des paquets installés « à la main »** avec `apt-get` | Lesquels ? Combien de vulnérabilités, et quel est leur statut ? Que se passe-t-il pour eux avec `--ignore-unfixed` ? |
   | **Un binaire téléchargé** (`ADD https://...`) | Lequel ? Avec quelle version de Go a-t-il été compilé ? |
   | **Des bibliothèques Python** | Lesquelles ? Lesquelles sont des dépendances **directes** (`requirements*.txt`), **transitives** (installées par une autre), de **test**, ou **embarquées par un outil** (indice : celles qui n'ont pas de chemin de fichier) ? |
   | **Des secrets** | Lesquels, dans quel fichier, et comment sont-ils arrivés dans l'image ? |

   Aides :

   ```bash
   trivy image -q --pkg-types os inventaire:v1                  # Paquets du système seulement
   trivy image -q --pkg-types library inventaire:v1             # Bibliothèques (Python, Go…)
   trivy image -q --scanners secret inventaire:v1               # Secrets seulement
   trivy image -q --format json inventaire:v1 > v1.json
   # Vulnérabilités des paquets vim et sqlite3 :
   jq -r '.Results[] | select(.Class=="os-pkgs") | .Vulnerabilities[] | select(.PkgName|test("^(vim|sqlite3)")) | [.PkgName,.VulnerabilityID,.Severity,.Status] | @tsv' v1.json
   docker run --rm --entrypoint pip inventaire:v1 show starlette # Qui a installé starlette ? (Required-by)
   ```

4. (Q) Le secret a été supprimé de votre machine demain : est-il pour autant sorti de l'image publiée hier ? Que faut-il faire en plus de corriger l'image ?

---

## Partie 3 — Analyser avant de construire

1. Analysez le **Dockerfile** : `trivy config -q Dockerfile`. Quelles règles échouent ? Que recommandent-elles ?
2. Analysez le **dossier du projet** : `trivy fs -q .`
   - (Q) Le secret est-il détecté ?
   - (Q) Les vulnérabilités de `starlette` sont-elles détectées à partir de `requirements.txt` ? Pourquoi ? Que faudrait-il fournir à Trivy pour qu'il les voie avant le build (pensez à `pip freeze` / fichier de verrouillage) ?

---

## Partie 4 — Corriger

Corrigez l'image **étape par étape**, et **rescannez après chaque étape** pour mesurer l'effet :

| Étape | Correction |
|-------|-----------|
| 1 | Image de base **slim** au lieu de l'image complète |
| 2 | Supprimer les outils de diagnostic installés avec `apt-get` (on débogue autrement : `docker exec`, conteneur d'outils) |
| 3 | `gosu` : passer à la **dernière** version publiée (https://github.com/tianon/gosu/releases)… puis rescanner. (Q) Que constatez-vous ? Quelle autre solution supprime totalement le problème ? |
| 4 | `.dockerignore` : plus de `.env` dans l'image |
| 5 | Mettre à jour les dépendances Python (versions actuelles de `fastapi`, `uvicorn`, `pytest`, `httpx` : `pip index versions fastapi`) ; vérifier que la version de `starlette` installée est corrigée |
| 6 | **Multi-stage** : pytest et httpx uniquement dans une étape de tests (bloquante), image finale avec les seules dépendances d'exécution, utilisateur non privilégié (`USER`), `HEALTHCHECK` |
| 7 | (Q) Il reste des vulnérabilités « Python » sans chemin de fichier : d'où viennent-elles ? L'application en a-t-elle besoin à l'exécution ? Corrigez. |

Remplissez le tableau :

| Étape | Taille de l'image | OS (total / corrigeables) | Python | Binaires Go | Secrets |
|-------|-------------------|---------------------------|--------|-------------|---------|
| v1 | | | | | |
| 1 + 2 | | | | | |
| 3 | | | | | |
| … | | | | | |
| final | | | | | |

**Attendu** : une image `inventaire:1.0.0` qui fonctionne (7 tests passés pendant le build, `healthy`, `/info` affiche l'UID 10001), sans secret, sans binaire Go, sans vulnérabilité Python, et dont les seules vulnérabilités restantes viennent des paquets Debian de l'image de base.

---

## Partie 5 — Accepter, documenter, automatiser

1. Il reste des vulnérabilités `fixed` dans les paquets Debian (correctif publié, pas encore intégré à `python:3.13-slim`). Testez une image dérivée avec `apt-get upgrade` : combien en reste-t-il avec `--ignore-unfixed` ? (Q) Pourquoi est-ce un **pansement**, et quelle est la vraie solution ?
2. Listez les vulnérabilités **HIGH** restantes (non corrigées). Pour chacune, décidez : le paquet est-il utilisé par l'application ? Le risque est-il réel dans ce contexte (utilisateur non-root, pas de shell interactif, données non fournies par un tiers) ?
   - Attention à `libsqlite3-0` : l'application **utilise** SQLite. Lisez les titres des CVE : les fonctions concernées sont-elles utilisées ?
3. Écrivez un fichier **`.trivyignore`** : une ligne par CVE acceptée, avec un **commentaire justificatif** et une **date d'expiration** (`CVE-2026-XXXXX exp:2027-03-31`). Vérifiez avec `--show-suppressed`.
4. **Porte de qualité** : la commande suivante doit renvoyer le code `0` sur votre image finale (et `1` sur `inventaire:v1`) :

   ```bash
   trivy image -q --severity HIGH,CRITICAL --exit-code 1 inventaire:1.0.0; echo "code de sortie : $?"
   ```

5. **Compose** : écrivez un `compose.yaml` avec :
   - le service `api` (construction de l'image, port 8000, volume nommé sur `/data`) ;
   - un service `trivy` (image `aquasec/trivy:0.76.0`) dans un **profil** `scan`, avec le socket Docker en lecture seule, le cache `~/.cache/trivy`, et le projet monté sur `/src` (dossier de travail), pour que `.trivyignore` soit pris en compte.

   ```bash
   docker compose up -d --build
   docker compose run --rm trivy image -q --severity HIGH,CRITICAL --exit-code 1 inventaire:1.0.0
   docker compose run --rm trivy config -q Dockerfile
   ```

---

## Bonus

- **Docker Scout** (plugin inclus dans Docker Desktop, à installer sur Docker Engine, compte Docker Hub requis) : `docker scout quickview inventaire:v1`, `docker scout cves --only-fixed inventaire:v1`, `docker scout recommendations inventaire:v1`, `docker scout compare inventaire:1.0.0 --to inventaire:v1`. Comparez avec Trivy (mêmes chiffres ? même présentation ?).
- **SBOM** : générez l'inventaire logiciel de l'image (`trivy image --format cyclonedx -o sbom.json inventaire:1.0.0`), puis scannez le SBOM seul (`trivy sbom sbom.json`). Quel intérêt en entreprise ?
- Remplacez `python:3.13-slim` par une image **distroless** Python (`gcr.io/distroless/python3-debian12`) ou par `python:3.13-alpine` : effet sur le scan ? Quelles contraintes (shell, script d'entrée, version de Python) ?

## Nettoyage

```bash
docker compose down -v
docker rm -f inventaire
docker rmi inventaire:v1 inventaire:1.0.0
docker rmi nginx:1.27-alpine debian:bookworm-slim httpd:2.4 postgres:17 registry:2 registry:3   # Si téléchargées pour l'exercice
```
