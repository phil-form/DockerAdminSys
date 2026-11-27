# Chapitre 6 — Images Docker

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - expliquer le fonctionnement en couches d'une image et de la couche en écriture d'un conteneur ;
> - analyser une image avec `docker history` et `docker image inspect` ;
> - évaluer une image de Docker Hub et choisir une image de base adaptée (alpine, slim, distroless…) ;
> - télécharger, lister et supprimer des images ;
> - écrire un Dockerfile avec les instructions principales, et choisir entre `CMD` et `ENTRYPOINT` ;
> - construire une image avec `docker build`, en maîtrisant le contexte de build et le fichier `.dockerignore` ;
> - optimiser un Dockerfile : cache, nombre et taille des couches ;
> - nommer, taguer et publier une image dans un registry.

---

## Sommaire

- [6.1. Layers / couches](#61-layers--couches)
  - [6.1.1. Système de fichiers en couches (union filesystem)](#611-système-de-fichiers-en-couches-union-filesystem)
  - [6.1.2. Couche en écriture du conteneur](#612-couche-en-écriture-du-conteneur)
  - [6.1.3. `docker history`](#613-docker-history)
- [6.2. Images officielles](#62-images-officielles)
  - [6.2.1. Docker Hub et images officielles / vérifiées](#621-docker-hub-et-images-officielles--vérifiées)
  - [6.2.2. Choisir une image de base (alpine, slim, distroless)](#622-choisir-une-image-de-base-alpine-slim-distroless)
  - [6.2.3. `docker pull`, `docker images`, `docker rmi`](#623-docker-pull-docker-images-docker-rmi)
- [6.3. Le Dockerfile](#63-le-dockerfile)
  - [6.3.1. Syntaxe et structure](#631-syntaxe-et-structure)
  - [6.3.2. Instructions principales : `FROM`, `RUN`, `COPY`, `ADD`, `WORKDIR`](#632-instructions-principales--from-run-copy-add-workdir)
  - [6.3.3. `ENV`, `ARG`, `EXPOSE`, `USER`](#633-env-arg-expose-user)
  - [6.3.4. `CMD` vs `ENTRYPOINT`](#634-cmd-vs-entrypoint)
- [6.4. Construire une image avec `docker build`](#64-construire-une-image-avec-docker-build)
  - [6.4.1. Contexte de build](#641-contexte-de-build)
  - [6.4.2. Fichier `.dockerignore`](#642-fichier-dockerignore)
  - [6.4.3. Options de build (`-t`, `-f`, `--no-cache`)](#643-options-de-build--t--f---no-cache)
- [6.5. Optimisation simple d'un Dockerfile](#65-optimisation-simple-dun-dockerfile)
  - [6.5.1. Ordre des instructions et cache](#651-ordre-des-instructions-et-cache)
  - [6.5.2. Réduction du nombre de couches](#652-réduction-du-nombre-de-couches)
  - [6.5.3. Nettoyage des fichiers temporaires](#653-nettoyage-des-fichiers-temporaires)
  - [Récapitulatif des bonnes pratiques](#récapitulatif-des-bonnes-pratiques)
- [6.6. Taguer et publier une image](#66-taguer-et-publier-une-image)
  - [6.6.1. Convention de nommage et tags](#661-convention-de-nommage-et-tags)
  - [6.6.2. `docker tag`](#662-docker-tag)
  - [6.6.3. `docker login` et `docker push`](#663-docker-login-et-docker-push)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 6.1. Layers / couches

### 6.1.1. Système de fichiers en couches (union filesystem)

#### Principe

Une image Docker n'est pas un bloc unique : c'est un **empilement de couches** (*layers*) en **lecture seule**. Chaque couche contient uniquement les **différences** (fichiers ajoutés, modifiés ou supprimés) par rapport à la couche précédente.

Un **système de fichiers d'union** (*union filesystem*) **superpose** ces couches et présente au conteneur une **vue unique et fusionnée**, comme s'il s'agissait d'un seul système de fichiers.

```
   Dockerfile                          Couches de l'image                      Vue du conteneur
                                                                                 (fusionnée)
   FROM debian:bookworm-slim   ──▶  ┌───────────────────────────────┐
                                    │ Couche 1 : Debian (≈ 75 Mo)   │        /
   RUN apt-get install python3 ──▶  ├───────────────────────────────┤        ├── bin/
                                    │ Couche 2 : + python3 (≈ 50 Mo)│        ├── etc/
   COPY app.py /app/           ──▶  ├───────────────────────────────┤        ├── usr/
                                    │ Couche 3 : + /app/app.py (2ko)│        │   └── bin/python3
   CMD ["python3","/app/app.py"]    └───────────────────────────────┘        └── app/
     (métadonnée : pas de couche)                                                └── app.py
```

#### OverlayFS : `overlay2` et `overlayfs`

Sous Linux, Docker empile les couches avec **OverlayFS**, un système de fichiers d'union intégré au noyau :

- **jusqu'à Docker 28**, c'est le driver de stockage **`overlay2`** de `dockerd` qui l'utilise ;
- **depuis Docker 29** (nouvelles installations), c'est le *snapshotter* **`overlayfs`** de **containerd** (*containerd image store*, chapitre 2).

Le principe est identique dans les deux cas. OverlayFS combine plusieurs répertoires :

| Répertoire | Rôle |
|---|---|
| **`lowerdir`** | Les couches de l'**image**, en lecture seule (il peut y en avoir plusieurs, empilées) |
| **`upperdir`** | La **couche en écriture** du conteneur |
| **`workdir`** | Répertoire de travail interne d'OverlayFS |
| **`merged`** | Le **point de montage** : la vue fusionnée, utilisée comme racine (`/`) du conteneur |

```
   merged   (vue du conteneur)   /etc/nginx/nginx.conf   /app/data.txt   /usr/bin/nginx
                                         ▲                     ▲                ▲
   ──────────────────────────────────────┼─────────────────────┼────────────────┼────────
   upperdir (écriture)                   │               data.txt (créé)        │
   ──────────────────────────────────────┼─────────────────────────────────────┼────────
   lowerdir (couches de l'image)    nginx.conf                               nginx
```

Lorsqu'un fichier est lu, OverlayFS le cherche de **haut en bas** : d'abord dans `upperdir`, puis dans chaque couche de `lowerdir`. La première version trouvée est celle que voit le conteneur.

On peut observer ces répertoires pour un conteneur, en lisant le montage de sa racine (`/`) dans la table des montages de son processus principal :

```bash
docker run -d --name demo nginx:1.27
PID=$(docker inspect --format '{{.State.Pid}}' demo)

# Ligne de montage de la racine du conteneur, options découpées une par ligne
grep -m1 ' / / ' /proc/$PID/mountinfo | tr ',' '\n' | grep -E '^(lowerdir|upperdir|workdir)='
```

Depuis Docker 29 (*containerd image store*, chapitre 2) :

```
lowerdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/6299/fs:/var/lib/containerd/…/snapshots/6287/fs:…
upperdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/6300/fs
workdir=/var/lib/containerd/io.containerd.snapshotter.v1.overlayfs/snapshots/6300/work
```

Jusqu'à Docker 28 (stockage classique `overlay2`) :

```
lowerdir=/var/lib/docker/overlay2/l/ABCD…:/var/lib/docker/overlay2/l/EFGH…:…
upperdir=/var/lib/docker/overlay2/4f1c…/diff
workdir=/var/lib/docker/overlay2/4f1c…/work
```

Chaque élément de `lowerdir` (séparés par `:`) est une couche de l'image ; `upperdir` est la couche en écriture du conteneur.

**Jusqu'à Docker 28**, avec le stockage `overlay2`, ces répertoires étaient aussi directement donnés par `docker inspect` :

```bash
docker inspect --format '{{json .GraphDriver.Data}}' demo | jq
```

```json
{
  "LowerDir": "/var/lib/docker/overlay2/4f1c…-init/diff:/var/lib/docker/overlay2/8a2b…/diff:…",
  "MergedDir": "/var/lib/docker/overlay2/4f1c…/merged",
  "UpperDir": "/var/lib/docker/overlay2/4f1c…/diff",
  "WorkDir": "/var/lib/docker/overlay2/4f1c…/work"
}
```

> ⚠️ **Depuis Docker 29**, avec le *containerd image store*, `GraphDriver` vaut **`null`** : cette commande ne renvoie plus rien. La lecture de `/proc/<PID>/mountinfo` présentée ci-dessus fonctionne dans les deux cas.

#### Couches et identifiants

Chaque couche est identifiée par l'**empreinte SHA-256** de son contenu : on dit que le stockage est **adressé par le contenu** (*content-addressable*). Deux couches identiques ont donc la même empreinte, où qu'elles aient été produites.

```bash
docker image inspect --format '{{range .RootFS.Layers}}{{println .}}{{end}}' nginx
```

```
sha256:7914c8f600f532b7adbd0b003888e3aa921687d62dbe2d1a829c0d77d4d6ab6d
sha256:9574fd0ae014f5a1ee69f2b8b5a3fa8cca0e0a7b2e4df3c6e1b5a1c8e93c1c2f
…
```

#### Avantages du système en couches

| Avantage | Explication |
|---|---|
| **Partage du stockage** | Une couche commune à plusieurs images (par exemple la couche Debian) n'est stockée **qu'une seule fois** sur le disque. |
| **Téléchargements incrémentaux** | Lors d'un `docker pull`, seules les couches **absentes** de la machine sont téléchargées (`Already exists` pour les autres). |
| **Cache de construction** | Lors d'un `docker build`, les couches inchangées sont **réutilisées** (voir [6.5.1](#651-ordre-des-instructions-et-cache)). |
| **Démarrage instantané** | Créer un conteneur n'exige aucune copie de l'image : il suffit d'ajouter une couche en écriture vide par-dessus. |

#### Quelles instructions créent une couche ?

| Instructions | Effet |
|---|---|
| `RUN`, `COPY`, `ADD` | Créent une **couche** de système de fichiers (éventuellement vide) |
| `FROM` | Reprend les couches de l'image de base |
| `CMD`, `ENTRYPOINT`, `ENV`, `ARG`, `EXPOSE`, `USER`, `WORKDIR`, `LABEL`, `VOLUME`… | Modifient uniquement les **métadonnées** de l'image (taille nulle dans `docker history`) |

#### Les suppressions : fichiers *whiteout*

Une couche est **immuable** : une couche supérieure ne peut pas réellement effacer un fichier d'une couche inférieure. Pour « supprimer » un fichier, OverlayFS place dans la couche supérieure un **marqueur de suppression** (*whiteout*), qui masque le fichier. Le fichier existe toujours dans la couche inférieure, et **continue d'occuper de la place** dans l'image.

> ⚠️ **Conséquence importante** : supprimer un fichier dans une instruction `RUN` **séparée** de celle qui l'a créé **ne réduit pas** la taille de l'image. On y revient en [6.5.3](#653-nettoyage-des-fichiers-temporaires).

---

### 6.1.2. Couche en écriture du conteneur

#### Principe

Lorsqu'un conteneur est créé, Docker ajoute au-dessus des couches de l'image une **couche en écriture** (*container layer*), propre à ce conteneur (le répertoire `upperdir` d'OverlayFS).

```
         Conteneur A                    Conteneur B
   ┌──────────────────────┐      ┌──────────────────────┐
   │ Couche en écriture A │      │ Couche en écriture B │   ← propres à chaque conteneur
   └──────────┬───────────┘      └──────────┬───────────┘
              └──────────────┬──────────────┘
                 ┌───────────┴───────────┐
                 │ Couches de l'image    │                 ← partagées, lecture seule
                 │ (une seule copie)     │
                 └───────────────────────┘
```

#### La copie sur écriture (*copy-on-write*)

| Opération du conteneur | Ce qui se passe |
|---|---|
| **Lire** un fichier de l'image | Lecture directe dans la couche de l'image, sans copie |
| **Créer** un fichier | Le fichier est écrit dans la couche en écriture |
| **Modifier** un fichier de l'image | Le fichier est d'abord **copié entièrement** dans la couche en écriture (*copy-up*), puis modifié. L'image n'est pas touchée. |
| **Supprimer** un fichier de l'image | Un marqueur *whiteout* est créé dans la couche en écriture |

> ⚠️ Le *copy-up* copie le **fichier entier**, même pour modifier un seul octet. Modifier un fichier de 1 Go issu de l'image provoque la copie de 1 Go. Les données volumineuses ou très sollicitées en écriture (bases de données, fichiers de logs, caches) doivent donc être placées dans des **volumes**, qui ne passent pas par OverlayFS (chapitre 4).

#### Observer la couche en écriture

```bash
docker exec demo sh -c 'echo test > /tmp/nouveau.txt; rm /etc/nginx/conf.d/default.conf'

# Différences par rapport à l'image (A = ajouté, C = modifié, D = supprimé)
docker diff demo
# C /tmp
# A /tmp/nouveau.txt
# C /etc/nginx/conf.d
# D /etc/nginx/conf.d/default.conf
# …

# Taille de la couche en écriture
docker ps -s --filter name=demo --format '{{.Names}} {{.Size}}'
# demo 32.8kB (virtual 282MB)          ← Docker 29, containerd image store
# demo 1.12kB (virtual 192MB)          ← jusqu'à Docker 28 (overlay2) : tailles calculées différemment

# Contenu brut de la couche en écriture sur l'hôte (répertoire "upperdir")
UPPER=$(grep -m1 ' / / ' /proc/$PID/mountinfo | tr ',' '\n' | sed -n 's/^upperdir=//p')
sudo ls -l $UPPER/etc/nginx/conf.d/
# c--------- 2 root root 0, 0 oct. 19 11:02 default.conf     ← marqueur whiteout (périphérique 0,0)
```

#### Cycle de vie de la couche en écriture

- Elle est **conservée** quand le conteneur est arrêté puis redémarré.
- Elle est **détruite** avec le conteneur (`docker rm`).
- Elle n'est **jamais** reportée dans l'image.

> 💡 La commande `docker commit <conteneur> <image>` transforme la couche en écriture d'un conteneur en nouvelle couche d'image. Elle est **déconseillée** pour produire des images : le résultat n'est ni documenté, ni reproductible. On écrit un **Dockerfile**.

```bash
docker rm -f demo
```

---

### 6.1.3. `docker history`

`docker history` affiche les couches d'une image et les **instructions** qui les ont produites, de la plus récente (en haut) à la plus ancienne (en bas).

```bash
docker history nginx:1.27
```

```
IMAGE          CREATED        CREATED BY                                      SIZE      COMMENT
1e5f3c5b981a   5 months ago   CMD ["nginx" "-g" "daemon off;"]                0B        buildkit.dockerfile.v0
<missing>      5 months ago   STOPSIGNAL SIGQUIT                              0B        buildkit.dockerfile.v0
<missing>      5 months ago   EXPOSE map[80/tcp:{}]                           0B        buildkit.dockerfile.v0
<missing>      5 months ago   ENTRYPOINT ["/docker-entrypoint.sh"]            0B        buildkit.dockerfile.v0
<missing>      5 months ago   COPY 30-tune-worker-processes.sh /docker-ent…   4.62kB    buildkit.dockerfile.v0
<missing>      5 months ago   COPY 20-envsubst-on-templates.sh /docker-ent…   3.02kB    buildkit.dockerfile.v0
<missing>      5 months ago   COPY 15-local-resolvers.envsh /docker-entryp…   389B      buildkit.dockerfile.v0
<missing>      5 months ago   COPY 10-listen-on-ipv6-by-default.sh /docker…   2.12kB    buildkit.dockerfile.v0
<missing>      5 months ago   COPY docker-entrypoint.sh / # buildkit          1.62kB    buildkit.dockerfile.v0
<missing>      5 months ago   RUN /bin/sh -c set -x     && groupadd --syst…   117MB     buildkit.dockerfile.v0
<missing>      5 months ago   ENV DYNPKG_RELEASE=1~bookworm                   0B        buildkit.dockerfile.v0
…
<missing>      5 months ago   # debian.sh --arch 'amd64' out/ 'bookworm' '…   74.8MB    debuerreotype 0.15
```

| Colonne | Contenu |
|---|---|
| `IMAGE` | ID de l'image intermédiaire, ou `<missing>` |
| `CREATED` | Date de création de la couche |
| `CREATED BY` | Instruction du Dockerfile |
| `SIZE` | Taille ajoutée par cette couche (`0B` pour les instructions de métadonnées) |
| `COMMENT` | Outil de construction (`buildkit.dockerfile.v0` pour BuildKit) |

> 💡 **`<missing>` n'est pas une erreur.** Les images téléchargées depuis un registry ne contiennent pas les images intermédiaires de leur construction, seulement les couches : Docker n'a donc pas d'ID à afficher. Pour une image construite localement, les ID intermédiaires peuvent apparaître.

**Options utiles :**

```bash
docker history --no-trunc nginx:1.27                     # Instructions complètes
docker history --format '{{.Size}}\t{{.CreatedBy}}' nginx:1.27
docker history -H=false nginx:1.27                       # Tailles en octets
```

**Usages :**

- comprendre **comment** une image a été construite, quand on n'a pas son Dockerfile ;
- identifier les **couches les plus lourdes**, pour optimiser une image ;
- vérifier qu'aucun **secret** n'a été laissé dans une instruction (`ARG`, `ENV`, `RUN` avec un mot de passe…).

> ⚠️ `docker history` montre les commandes, les valeurs de `ENV` et les arguments de build utilisés par `RUN`. **Tout secret passé ainsi lors de la construction est lisible par quiconque possède l'image.** Les secrets de build sont traités dans la formation avancée.

> 💡 Pour explorer le **contenu** de chaque couche (fichiers ajoutés, espace gaspillé), l'outil open source **dive** est très pratique : `docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock wagoodman/dive nginx:1.27`.

---

## 6.2. Images officielles

### 6.2.1. Docker Hub et images officielles / vérifiées

Les catégories d'images de Docker Hub ont été présentées au chapitre 2. Voici comment s'en servir concrètement.

#### Les catégories et leurs badges

| Badge | Catégorie | Qui publie ? | Nom |
|---|---|---|---|
| **Docker Official Image** | Images officielles | Docker, en collaboration avec les éditeurs et la communauté ; Dockerfiles publics et revus | Sans namespace : `nginx`, `postgres`, `python` |
| **Verified Publisher** | Éditeurs vérifiés | Entreprises dont l'identité a été vérifiée par Docker | `namespace/image` : `grafana/grafana`, `bitnami/…` |
| **Sponsored OSS** | Projets open source sponsorisés | Projets open source soutenus par Docker | `namespace/image` |
| (aucun) | Images de la communauté | N'importe quel utilisateur | `utilisateur/image` |

Les **images officielles** sont un point de départ sûr :

- leurs Dockerfiles sont **publics** (dépôt GitHub `docker-library`) et **revus** ;
- elles sont **reconstruites régulièrement** pour intégrer les correctifs de sécurité ;
- elles suivent des **bonnes pratiques** communes et sont bien **documentées** (variables d'environnement, volumes, ports…) ;
- elles sont disponibles pour **plusieurs architectures**.

> 💡 Il existe aussi des catalogues d'**images durcies** (*hardened images*), réduites au strict nécessaire et maintenues avec un minimum de vulnérabilités connues, par exemple les *Docker Hardened Images* ou les images Chainguard. Elles sont abordées dans la partie Sécurité de la formation avancée.

#### Évaluer une image avant de l'utiliser

Avant d'utiliser une image dans un projet, surtout si elle n'est pas officielle :

| Critère | Où le vérifier |
|---|---|
| **Éditeur** : officiel, vérifié, inconnu ? | Badge sur la page Docker Hub |
| **Source disponible** : le Dockerfile est-il public ? | Lien vers le dépôt (GitHub…) dans la description |
| **Maintenance** : date de la dernière mise à jour des tags | Onglet **Tags** |
| **Popularité** | Nombre de téléchargements et d'étoiles (indicatif seulement) |
| **Vulnérabilités** | Analyse affichée sur Docker Hub, ou `docker scout cves <image>` |
| **Documentation** | Variables, volumes, ports, utilisateur, exemples d'utilisation |
| **Architectures** | Onglet **Tags** (amd64, arm64…) |

> ⚠️ Une image inconnue peut contenir **n'importe quoi** : logiciel obsolète, porte dérobée, mineur de cryptomonnaie… Des campagnes de publication d'images malveillantes sur Docker Hub sont régulièrement découvertes. Préférez les images **officielles** ou **vérifiées**, ou construisez la vôtre à partir d'une image officielle.

#### Les tags d'une image officielle

Une image officielle propose de nombreux tags. Par exemple, pour `python` :

| Tag | Signification |
|---|---|
| `3.13.7` | Version **exacte** |
| `3.13` | **Dernière version corrective** de la branche 3.13 (évolue avec les correctifs) |
| `3` | **Dernière version** de Python 3 (évolue fortement) |
| `latest` | Dernière version stable (évolue fortement) |
| `3.13-bookworm`, `3.13-trixie` | Basée sur Debian Bookworm / Trixie |
| `3.13-slim`, `3.13-slim-bookworm` | Variante **allégée** de Debian |
| `3.13-alpine`, `3.13-alpine3.22` | Basée sur **Alpine Linux** |

Plusieurs tags désignent souvent **la même image** à un instant donné : `3.13.7`, `3.13`, `3` et `latest` peuvent pointer vers le même contenu, puis diverger lors de la sortie d'une nouvelle version.

> 📌 **À retenir** : choisissez un tag **aussi précis que nécessaire**. `python:3.13-slim` est un bon compromis : vous recevez les correctifs de sécurité de la branche 3.13 à chaque reconstruction, sans changement de version majeure inattendu. Pour une reproductibilité totale, épinglez un **digest** (`python:3.13-slim@sha256:…`).

---

### 6.2.2. Choisir une image de base (alpine, slim, distroless)

L'**image de base** est celle indiquée dans l'instruction `FROM` du Dockerfile. Son choix influence la **taille** de l'image finale, sa **sécurité**, sa **compatibilité** et la facilité de **diagnostic**.

#### Les principales familles

| Image de base | Taille (≈) | Contenu | Gestionnaire de paquets | Shell |
|---|---|---|---|---|
| `scratch` | 0 | **Rien** (image vide) | Non | Non |
| `gcr.io/distroless/static-debian12` | 2 Mo | Certificats TLS, fuseaux horaires, `/etc/passwd` | Non | Non |
| `gcr.io/distroless/base-debian12` | 20 Mo | + glibc, OpenSSL | Non | Non |
| `alpine:3.22` | 8 Mo | BusyBox, musl libc | `apk` | `sh` (BusyBox) |
| `debian:bookworm-slim` | 75 Mo | Debian minimale | `apt` | `bash` |
| `ubuntu:24.04` | 80 Mo | Ubuntu minimale | `apt` | `bash` |
| `debian:bookworm` | 120 Mo | Debian standard | `apt` | `bash` |

Et pour les images de langages (exemple de Python) :

| Image | Taille (≈) | Remarque |
|---|---|---|
| `python:3.13` | 1 Go | Debian complète + outils de compilation (gcc, en-têtes…) |
| `python:3.13-slim` | 120 Mo | Debian slim + Python |
| `python:3.13-alpine` | 45 Mo | Alpine + Python |
| `gcr.io/distroless/python3-debian12` | 55 Mo | Python seul, sans shell ni gestionnaire de paquets |

#### Alpine

**Alpine Linux** est une distribution minimaliste, conçue pour la sécurité et la légèreté.

- ✅ Très petite (8 Mo), surface d'attaque réduite, gestionnaire de paquets `apk` rapide.
- ⚠️ Utilise **musl libc** au lieu de **glibc** : certains logiciels compilés pour glibc ne fonctionnent pas, ou se comportent différemment (résolution DNS, performances, gestion des paramètres régionaux).
- ⚠️ Pour Python, Node.js, Ruby… les **paquets binaires précompilés** (*wheels* Python, modules natifs Node) sont parfois indisponibles pour musl : ils sont alors **compilés** lors de l'installation, ce qui allonge la construction et peut **annuler le gain de taille**.
- ⚠️ Les outils sont ceux de **BusyBox** : options parfois différentes des outils GNU (`grep`, `sed`, `ps`…).

```bash
docker run --rm alpine:3.22 sh -c 'apk add --no-cache curl >/dev/null && curl --version | head -n1'
```

#### Debian / Ubuntu et les variantes *slim*

- ✅ **glibc** : compatibilité maximale avec les logiciels et les binaires précompilés.
- ✅ Outils et environnement familiers (`apt`, `bash`).
- Les variantes **`-slim`** retirent la documentation, les pages de manuel, certains paramètres régionaux et des paquets peu utiles : elles sont **nettement plus légères** que les images complètes.

#### Distroless

Les images **distroless** (projet de Google) ne contiennent **que l'application et ses dépendances d'exécution** : ni shell, ni gestionnaire de paquets, ni utilitaires.

- ✅ Surface d'attaque **minimale** : un attaquant qui compromet l'application ne trouve aucun outil (`sh`, `curl`, `apt`…).
- ✅ Peu de vulnérabilités signalées, puisqu'il y a peu de paquets.
- ✅ Variantes `:nonroot` qui s'exécutent par défaut avec un utilisateur non privilégié.
- ⚠️ **Pas de shell** : `docker exec -it … sh` est impossible ; le diagnostic se fait autrement (variantes `:debug` qui ajoutent BusyBox, conteneur de débogage, outils de l'hôte).
- ⚠️ On ne peut pas y exécuter `RUN apt-get install …` : on les utilise comme **étape finale** d'un **multi-stage build**, après avoir compilé ou installé l'application dans une image complète (formation avancée).

#### `scratch`

`scratch` est une image **totalement vide**. Elle sert de base aux programmes **compilés statiquement** (Go, Rust…), qui n'ont besoin d'aucune bibliothèque :

```dockerfile
FROM scratch
COPY monprogramme /monprogramme
ENTRYPOINT ["/monprogramme"]
```

L'image `hello-world` (chapitre 3) est construite ainsi.

#### Comment choisir ?

| Situation | Choix recommandé |
|---|---|
| Cas général, besoin de compatibilité et de confort | Variante **`-slim`** de l'image officielle du langage |
| Taille critique, logiciel compatible musl, peu de dépendances natives | **`-alpine`** |
| Production, sécurité renforcée, application compilée ou installée dans une étape précédente | **distroless** (multi-stage, formation avancée) |
| Binaire statique (Go, Rust) | **`scratch`** ou `distroless/static` |
| Besoin d'outils de compilation pendant la construction | Image **complète** (pour l'étape de construction seulement) |

> 📌 **À retenir** : une image plus petite se télécharge et démarre plus vite, consomme moins de disque et contient moins de vulnérabilités potentielles. Mais la **compatibilité** et la **maintenabilité** passent avant quelques Mo gagnés.

---

### 6.2.3. `docker pull`, `docker images`, `docker rmi`

#### `docker pull` : télécharger une image

```bash
docker pull nginx                       # Tag latest
docker pull nginx:1.27-alpine           # Tag précis
docker pull nginx@sha256:…              # Par digest : contenu exact garanti
docker pull --platform linux/arm64 nginx:1.27   # Variante d'une autre architecture
docker pull -q nginx:1.27               # Mode silencieux : affiche seulement le nom
docker pull ghcr.io/owner/app:1.0       # Depuis un autre registry
```

```
1.27-alpine: Pulling from library/nginx
6e771e15690e: Already exists          ← couche déjà présente (partagée avec alpine)
c7a9b3e1f2d4: Pull complete
…
Digest: sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10
Status: Downloaded newer image for nginx:1.27-alpine
docker.io/library/nginx:1.27-alpine
```

> 💡 `docker pull` sur un tag déjà présent vérifie si le registry propose une **version plus récente** de ce tag : c'est la façon de récupérer les correctifs d'un tag mobile (`nginx:1.27`). Un `docker run` n'effectue **pas** cette vérification si l'image existe localement (sauf avec `--pull always`).

#### `docker images` : lister les images

```bash
docker images                         # = docker image ls
docker images nginx                   # Uniquement le dépôt nginx
docker images --digests               # Avec les digests
docker images -q                      # Uniquement les ID
docker images --filter dangling=true  # Images sans tag (<none>)
docker images --filter reference='formation/*'
docker images --filter before=nginx:1.27   # Créées avant cette image
docker images --format 'table {{.Repository}}\t{{.Tag}}\t{{.ID}}\t{{.Size}}'
```

L'affichage par défaut dépend du mode de stockage des images (chapitre 2, [2.1.1](02_ArchitectureDocker.md#211-docker-engine-et-daemon-dockerd)).

> 📌 **Ce qui a changé avec Docker 29** : l'affichage par défaut de `docker images` a changé avec le *containerd image store*. Les deux formats sont présentés ci-dessous, car vous rencontrerez les deux.

**Depuis Docker 29** (*containerd image store*, nouvelles installations) :

```
IMAGE               ID             DISK USAGE   CONTENT SIZE   EXTRA
alpine:3.22         5291449c3df7       12.8MB         3.8MB
nginx:1.27          6784fb0834aa        282MB         75.5MB    U
nginx:1.27-alpine   65645c7bb6a0       52.7MB         21.4MB
```

| Colonne | Contenu |
|---|---|
| `IMAGE` | Nom complet `dépôt:tag` |
| `ID` | Identifiant court de l'image |
| `DISK USAGE` | Espace occupé sur le disque par l'image **décompressée** (ses couches prêtes à l'emploi) |
| `CONTENT SIZE` | Taille du contenu **compressé**, tel qu'il est téléchargé depuis le registry |
| `EXTRA` | Indicateurs : `U` (*in use*) si l'image est utilisée par un conteneur |

**Jusqu'à Docker 28** (ou installation mise à jour qui a conservé le stockage classique `overlay2`) :

```
REPOSITORY   TAG           IMAGE ID       CREATED         SIZE
nginx        1.27-alpine   6769dc3a703c   18 months ago   48.2MB
nginx        1.27          1e5f3c5b981a   18 months ago   192MB
alpine       3.22          9234e8fb04c4   12 months ago   8.31MB
<none>       <none>        b1c2d3e4f5a6   2 days ago      125MB
```

| Colonne | Contenu |
|---|---|
| `REPOSITORY`, `TAG` | Nom de l'image (`<none>` si l'image n'a plus de nom) |
| `IMAGE ID` | Identifiant court de l'image |
| `CREATED` | Date de **construction** de l'image (et non de son téléchargement) |
| `SIZE` | Taille de l'image décompressée, couches partagées comprises |

Pour obtenir un affichage **identique** quel que soit le mode de stockage (dans un script, une documentation), on précise le format :

```bash
docker images --format 'table {{.Repository}}\t{{.Tag}}\t{{.ID}}\t{{.Size}}\t{{.CreatedSince}}'
```

> 💡 **La somme des tailles affichées n'est pas l'espace disque réel** : les couches partagées entre images sont comptées dans chacune. `docker system df` donne l'espace réellement occupé.

**Les images *dangling* (`<none>:<none>`)** : jusqu'à Docker 28 (stockage classique `overlay2`), lorsqu'on reconstruit une image avec **le même tag**, le tag est déplacé vers la nouvelle image, et l'ancienne se retrouve **sans nom**. Ces images orphelines s'accumulent et occupent de l'espace. Depuis Docker 29, avec le *containerd image store*, l'ancienne image n'apparaît en général plus dans la liste ; `docker image prune` reste la commande de nettoyage dans les deux cas :

```bash
docker image prune            # Supprime les images dangling
```

#### `docker rmi` : supprimer une image

```bash
docker rmi nginx:1.27-alpine          # = docker image rm ; par nom
docker rmi 6769dc3a703c               # Par ID
docker rmi nginx:1.27 alpine:3.22     # Plusieurs images
docker rmi -f 6769dc3a703c            # Forcer (image avec plusieurs tags, ou utilisée par un conteneur arrêté)
```

```
Untagged: nginx:1.27-alpine
Untagged: nginx@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10
Deleted: sha256:6769dc3a703c…
Deleted: sha256:…
```

| Message | Signification |
|---|---|
| `Untagged:` | Le **nom** a été retiré de l'image |
| `Deleted:` | L'image ou une couche a été **supprimée** du disque (plus aucun nom ni aucune autre image ne l'utilise) |

**Règles :**

- Si l'image porte **plusieurs tags**, `docker rmi <tag>` retire seulement ce tag (`Untagged`) ; l'image est supprimée quand son dernier tag disparaît.
- Une image utilisée par un conteneur, **même arrêté**, ne peut pas être supprimée : `conflict: unable to remove repository reference "nginx:1.27" (must force) - container 3f2a… is using its referenced image`. Il faut d'abord supprimer le conteneur.
- Les couches **partagées** avec d'autres images ne sont pas supprimées.

**Nettoyage en masse :**

```bash
docker image prune                       # Images dangling
docker image prune -a                    # Toutes les images utilisées par aucun conteneur
docker image prune -a --filter until=168h  # … créées il y a plus de 7 jours
```

#### Transférer une image sans registry

```bash
docker save -o nginx.tar nginx:1.27      # Exporter une image (couches + métadonnées) dans une archive
scp nginx.tar serveur:                   # La copier sur une machine sans accès Internet
docker load -i nginx.tar                 # L'importer sur la machine cible
```

---

## 6.3. Le Dockerfile

### 6.3.1. Syntaxe et structure

#### Qu'est-ce qu'un Dockerfile ?

Un **Dockerfile** est un **fichier texte** qui décrit, étape par étape, comment construire une image. Chaque ligne est une **instruction**. C'est la **recette** de l'image : versionnée avec le code, relue, reproductible.

Par convention, le fichier s'appelle `Dockerfile` (sans extension) et se trouve à la racine du projet.

#### Un premier exemple commenté

```dockerfile
# syntax=docker/dockerfile:1

# Image de base : Python 3.13 sur Debian slim
FROM python:3.13-slim

# Métadonnées
LABEL org.opencontainers.image.title="Mon API" \
      org.opencontainers.image.authors="equipe@example.com"

# Variables d'environnement
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Répertoire de travail
WORKDIR /app

# Dépendances, puis code de l'application
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Utilisateur non privilégié
RUN useradd --system --uid 10001 app
USER app

# Port utilisé par l'application (documentation)
EXPOSE 8000

# Commande de démarrage
CMD ["python", "-m", "flask", "--app", "app", "run", "--host", "0.0.0.0", "--port", "8000"]
```

#### Règles de syntaxe

| Règle | Exemple |
|---|---|
| Une instruction par ligne : `INSTRUCTION arguments` | `WORKDIR /app` |
| Les instructions s'écrivent en **MAJUSCULES** par convention (elles ne sont pas sensibles à la casse) | `RUN`, `COPY` |
| La **première instruction** est `FROM` (seuls des `ARG` et des directives peuvent la précéder) | `FROM alpine:3.22` |
| Les **commentaires** commencent par `#` en début de ligne | `# Installation des dépendances` |
| Une ligne longue se poursuit avec `\` en fin de ligne | voir `LABEL` et `ENV` ci-dessus |
| Les instructions sont exécutées **dans l'ordre** | |

**Les directives** (*parser directives*) sont des commentaires spéciaux placés tout en haut du fichier :

```dockerfile
# syntax=docker/dockerfile:1
```

Elle indique à BuildKit d'utiliser la **dernière version stable** de la syntaxe des Dockerfiles (y compris les fonctionnalités récentes), indépendamment de la version de Docker installée. Elle est recommandée.

#### Forme *exec* et forme *shell*

Les instructions `RUN`, `CMD` et `ENTRYPOINT` acceptent deux formes :

| | Forme **exec** | Forme **shell** |
|---|---|---|
| Syntaxe | Tableau JSON : `["exécutable", "arg1", "arg2"]` | Chaîne : `exécutable arg1 arg2` |
| Exécution | Le programme est lancé **directement** | Le programme est lancé **par un shell** : `/bin/sh -c "…"` |
| Variables (`$VAR`), redirections, `&&`, jokers | ❌ Non interprétés | ✅ Interprétés par le shell |
| Nécessite un shell dans l'image | Non | Oui |
| Signaux (`docker stop`) | Reçus directement par le programme | Peuvent être reçus par le shell, qui ne les transmet pas toujours |
| Usage recommandé | **`CMD`, `ENTRYPOINT`** | **`RUN`** |

```dockerfile
RUN apt-get update && apt-get install -y curl     # Forme shell : && est interprété
CMD ["nginx", "-g", "daemon off;"]                # Forme exec
```

> ⚠️ En forme exec, utilisez des **guillemets doubles** : `CMD ['nginx']` (guillemets simples) n'est pas du JSON valide, et Docker l'interprète silencieusement en forme **shell**.

#### Les instructions du Dockerfile

| Instruction | Rôle | Section |
|---|---|---|
| `FROM` | Image de base | [6.3.2](#632-instructions-principales--from-run-copy-add-workdir) |
| `RUN` | Exécuter une commande pendant la construction | 6.3.2 |
| `COPY` | Copier des fichiers du contexte de build dans l'image | 6.3.2 |
| `ADD` | Comme `COPY`, avec téléchargement d'URL et extraction d'archives | 6.3.2 |
| `WORKDIR` | Répertoire de travail | 6.3.2 |
| `ENV` | Variable d'environnement (construction et exécution) | [6.3.3](#633-env-arg-expose-user) |
| `ARG` | Argument de construction (construction uniquement) | 6.3.3 |
| `EXPOSE` | Documenter les ports utilisés | 6.3.3 |
| `USER` | Utilisateur d'exécution | 6.3.3 |
| `CMD` | Commande par défaut au démarrage du conteneur | [6.3.4](#634-cmd-vs-entrypoint) |
| `ENTRYPOINT` | Programme principal du conteneur | 6.3.4 |
| `LABEL` | Métadonnées | 6.3.3 |
| `VOLUME` | Déclarer un point de montage de volume | 6.3.3 |
| `HEALTHCHECK` | Commande de vérification de l'état de santé | 6.3.3 (formation avancée) |
| `STOPSIGNAL` | Signal envoyé par `docker stop` | 6.3.3 |
| `SHELL` | Shell utilisé par la forme shell | — |
| `ONBUILD` | Instruction différée, exécutée lors de la construction d'une image dérivée | — |

---

### 6.3.2. Instructions principales : `FROM`, `RUN`, `COPY`, `ADD`, `WORKDIR`

#### `FROM`

Définit l'**image de base** : toutes les instructions suivantes s'appliquent par-dessus.

```dockerfile
FROM python:3.13-slim                         # Image et tag
FROM python:3.13-slim@sha256:4b7ce07…         # Épinglée par digest
FROM --platform=linux/amd64 python:3.13-slim  # Architecture imposée
FROM python:3.13 AS build                     # Étape nommée (multi-stage, formation avancée)
FROM scratch                                  # Image vide
```

> ⚠️ N'utilisez pas `latest` (ou pas de tag) dans `FROM` : la même construction pourrait produire, d'un mois à l'autre, une image basée sur une version très différente.

#### `RUN`

Exécute une commande **pendant la construction**, dans un conteneur temporaire, et enregistre le résultat comme une **nouvelle couche**.

```dockerfile
# Debian / Ubuntu
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Alpine
RUN apk add --no-cache curl ca-certificates

# Création d'un répertoire et d'un utilisateur
RUN mkdir -p /app/data && useradd --system app
```

Bonnes pratiques :

| Pratique | Raison |
|---|---|
| **`apt-get update` et `apt-get install` dans le même `RUN`** | Sinon, la couche de `apt-get update` est mise en **cache** et réutilisée lors des constructions suivantes : on installerait des paquets à partir d'une liste périmée, voire introuvables. |
| **`-y`** | Pas de question interactive pendant la construction (il n'y a personne pour répondre). |
| **`--no-install-recommends`** | N'installe pas les paquets « recommandés », souvent inutiles. |
| **`rm -rf /var/lib/apt/lists/*`** dans le **même** `RUN` | Supprime les listes de paquets téléchargées (plusieurs dizaines de Mo). |
| **`set -eux`** au début d'un `RUN` complexe | `-e` : arrêt à la première erreur ; `-u` : erreur si une variable n'est pas définie ; `-x` : affiche chaque commande dans le journal de construction. |
| **Une commande par ligne**, triées par ordre alphabétique pour les listes de paquets | Lisibilité, et différences (*diffs*) Git claires. |

> 💡 Une commande `RUN` qui renvoie un code d'erreur **interrompt la construction**. Dans un enchaînement `cmd1 | cmd2`, seul le code de `cmd2` compte : ajoutez `set -o pipefail` (avec `bash`) pour qu'une erreur de `cmd1` soit détectée.

**Les *here-documents*** (syntaxe `dockerfile:1`) permettent d'écrire des scripts sur plusieurs lignes, plus lisibles :

```dockerfile
RUN <<EOF
set -eux
apt-get update
apt-get install -y --no-install-recommends curl
rm -rf /var/lib/apt/lists/*
EOF
```

#### `COPY`

Copie des fichiers ou des répertoires **depuis le contexte de build** (voir [6.4.1](#641-contexte-de-build)) **vers l'image**.

```dockerfile
COPY app.py /app/app.py              # Un fichier
COPY requirements.txt .              # Vers le WORKDIR courant
COPY src/ /app/src/                  # Le CONTENU du répertoire src dans /app/src
COPY *.conf /etc/monapp/             # Jokers ; la destination doit se terminer par /
COPY a.txt b.txt /dest/              # Plusieurs sources ; la destination doit se terminer par /
COPY --chown=app:app . /app          # Propriétaire des fichiers copiés
COPY --chmod=755 entrypoint.sh /usr/local/bin/
```

Règles importantes :

- les **chemins sources** sont **relatifs au contexte de build**, et ne peuvent pas en sortir (`COPY ../secret .` est impossible) ;
- si la source est un **répertoire**, c'est son **contenu** qui est copié (pas le répertoire lui-même) ;
- si la destination n'existe pas, elle est **créée** ;
- les fichiers copiés appartiennent à **root** (UID 0) sauf avec `--chown`, même si une instruction `USER` précède.

#### `ADD`

`ADD` fait tout ce que fait `COPY`, plus deux fonctions :

| Fonction | Exemple |
|---|---|
| **Extraction automatique** d'une archive **locale** (`.tar`, `.tar.gz`, `.tar.xz`…) | `ADD app.tar.gz /opt/app/` |
| **Téléchargement** depuis une **URL** (ou un dépôt Git) | `ADD --checksum=sha256:… https://exemple.org/outil.tar.gz /tmp/` |

> 📌 **À retenir** : utilisez **`COPY`** par défaut : son comportement est simple et prévisible. Réservez `ADD` à l'extraction d'une archive locale, ou au téléchargement d'un fichier dont vous **vérifiez l'empreinte** (`--checksum`). Pour télécharger, `RUN curl …` permet aussi de vérifier puis supprimer le fichier dans la même couche.

#### `WORKDIR`

Définit le **répertoire de travail** pour les instructions suivantes (`RUN`, `COPY`, `ADD`, `CMD`, `ENTRYPOINT`), et pour les processus du conteneur. Le répertoire est **créé** s'il n'existe pas.

```dockerfile
WORKDIR /app
COPY . .                  # Copie dans /app
RUN pip install -r requirements.txt

WORKDIR src               # Chemin relatif : /app/src
RUN pwd                   # /app/src
```

> ⚠️ N'utilisez pas `RUN cd /app` : chaque `RUN` s'exécute dans un **nouveau shell**, le changement de répertoire est perdu à l'instruction suivante. Utilisez `WORKDIR`, avec des chemins **absolus** de préférence.

---

### 6.3.3. `ENV`, `ARG`, `EXPOSE`, `USER`

#### `ENV`

Définit une **variable d'environnement**, disponible **pendant la construction** (instructions suivantes) **et dans les conteneurs** créés à partir de l'image.

```dockerfile
ENV APP_HOME=/app
ENV PYTHONUNBUFFERED=1 \
    TZ=Europe/Brussels

WORKDIR $APP_HOME           # Les variables sont utilisables dans les instructions
```

- La valeur est **enregistrée dans l'image** : visible avec `docker image inspect` et `docker history`.
- Elle peut être **remplacée** au lancement : `docker run -e TZ=UTC …` (chapitre 4).

> ⚠️ N'utilisez jamais `ENV` pour un **mot de passe** ou une **clé** : ils seraient lisibles par toute personne ayant accès à l'image.

#### `ARG`

Définit un **argument de construction** : une variable disponible **uniquement pendant la construction**, dont la valeur est fournie par `docker build --build-arg`.

```dockerfile
ARG PYTHON_VERSION=3.13          # Avant FROM : utilisable dans FROM
FROM python:${PYTHON_VERSION}-slim

ARG APP_VERSION=dev              # Après FROM : utilisable dans les instructions suivantes
LABEL org.opencontainers.image.version=$APP_VERSION
ENV APP_VERSION=$APP_VERSION     # Pour la conserver dans le conteneur, la copier dans une ENV
```

```bash
docker build --build-arg APP_VERSION=1.4.2 --build-arg PYTHON_VERSION=3.12 -t monapp:1.4.2 .
```

| | `ARG` | `ENV` |
|---|---|---|
| Disponible pendant la construction | ✅ | ✅ |
| Disponible dans le conteneur | ❌ | ✅ |
| Valeur modifiable sans changer le Dockerfile | Oui : `--build-arg` | Oui : `docker run -e` (au lancement) |
| Valeur visible dans l'image | Dans `docker history`, si elle est utilisée par un `RUN` | ✅ dans la configuration |

> 💡 Un `ARG` déclaré **avant** `FROM` n'est utilisable que dans les lignes `FROM`. Pour l'utiliser ensuite, il faut le **redéclarer** (sans valeur) après `FROM` : `ARG PYTHON_VERSION`.

> ⚠️ `ARG` **n'est pas** un moyen sûr de transmettre un secret (jeton d'accès à un dépôt privé…) : sa valeur peut apparaître dans `docker history`. BuildKit propose des **secrets de build** (`RUN --mount=type=secret`), vus dans la formation avancée.

#### `EXPOSE`

**Documente** le ou les ports sur lesquels l'application écoute.

```dockerfile
EXPOSE 8000
EXPOSE 53/udp
EXPOSE 80 443
```

> 📌 **À retenir** : `EXPOSE` **ne publie aucun port** (chapitre 4). C'est une information pour les utilisateurs de l'image et pour les outils : `docker run -P` publie les ports exposés vers des ports aléatoires, et `docker ps` les affiche.

#### `USER`

Définit l'**utilisateur** (et éventuellement le groupe) sous lequel s'exécutent les instructions `RUN`, `CMD` et `ENTRYPOINT` **suivantes**, et donc les processus du conteneur.

```dockerfile
# Debian / Ubuntu
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home app

# Alpine
RUN addgroup -S -g 10001 app && adduser -S -u 10001 -G app app

COPY --chown=app:app . /app
USER app                   # Ou, mieux pour certains outils : USER 10001:10001
```

Pourquoi ne pas rester **root** ?

- par défaut, un conteneur s'exécute en **root**, et ce root est le **même UID 0** que celui de l'hôte (chapitre 1) ;
- si l'application est compromise, l'attaquant dispose des privilèges root **dans le conteneur**, ce qui facilite une éventuelle évasion vers l'hôte ;
- c'est l'application du **principe du moindre privilège** (formation avancée).

Points d'attention :

- l'utilisateur doit **exister** dans l'image (ou être indiqué par un UID numérique) ;
- les fichiers dont l'application a besoin en **écriture** doivent lui **appartenir** (`COPY --chown`, `RUN chown`) ;
- un utilisateur non root ne peut pas écouter sur un port **inférieur à 1024** dans le conteneur : faites écouter l'application sur un port élevé (8000, 8080) ;
- `docker run -u` permet de remplacer l'utilisateur au lancement.

```bash
docker run --rm monapp:1.0 id
# uid=10001(app) gid=10001(app) groups=10001(app)
```

#### Autres instructions utiles

**`LABEL`** — ajoute des **métadonnées** clé=valeur. Les clés standard de l'OCI sont recommandées :

```dockerfile
LABEL org.opencontainers.image.title="Mon API" \
      org.opencontainers.image.version="1.4.2" \
      org.opencontainers.image.source="https://github.com/exemple/mon-api" \
      org.opencontainers.image.licenses="MIT"
```

```bash
docker image inspect --format '{{json .Config.Labels}}' monapp:1.4.2 | jq
docker images --filter label=org.opencontainers.image.title="Mon API"
```

**`VOLUME`** — déclare qu'un répertoire contient des **données** à stocker dans un volume :

```dockerfile
VOLUME /var/lib/monapp
```

Si l'utilisateur ne monte pas de volume à cet emplacement, Docker crée un **volume anonyme** à chaque nouveau conteneur. Ces volumes anonymes s'accumulent et sont difficiles à retrouver : on préfère **documenter** l'emplacement des données et laisser l'utilisateur monter un volume nommé (`-v`).

> ⚠️ Après une instruction `VOLUME`, les modifications apportées à ce répertoire par les instructions suivantes du Dockerfile sont **ignorées** (selon la version de l'outil de construction). Placez `VOLUME` après la préparation du répertoire.

**`STOPSIGNAL`** — signal envoyé par `docker stop` (chapitre 4) : `STOPSIGNAL SIGQUIT`.

**`HEALTHCHECK`** — commande exécutée régulièrement pour vérifier que l'application fonctionne ; le résultat apparaît dans `docker ps` (`healthy` / `unhealthy`). Détaillé dans la formation avancée :

```dockerfile
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD curl -fs http://localhost:8000/health || exit 1
```

---

### 6.3.4. `CMD` vs `ENTRYPOINT`

Ces deux instructions définissent **ce qui s'exécute au démarrage** du conteneur.

#### Rôles

| | `CMD` | `ENTRYPOINT` |
|---|---|---|
| Rôle | **Commande par défaut**, ou **arguments par défaut** de l'`ENTRYPOINT` | **Programme principal**, toujours exécuté |
| Remplacé par… | Les arguments placés après l'image : `docker run IMAGE autre commande` | L'option `--entrypoint` de `docker run` |
| Plusieurs occurrences | Seule la **dernière** compte | Seule la **dernière** compte |

#### Combinaisons

| Dockerfile | `docker run image` exécute | `docker run image a b` exécute |
|---|---|---|
| `CMD ["nginx", "-g", "daemon off;"]` | `nginx -g "daemon off;"` | `a b` |
| `ENTRYPOINT ["ping"]` | `ping` | `ping a b` |
| `ENTRYPOINT ["ping", "-c", "3"]`<br>`CMD ["localhost"]` | `ping -c 3 localhost` | `ping -c 3 a b` |
| `ENTRYPOINT ping -c 3` (forme shell) | `/bin/sh -c "ping -c 3"` | `/bin/sh -c "ping -c 3"` (arguments **ignorés**) |
| `CMD ping localhost` (forme shell) | `/bin/sh -c "ping localhost"` | `a b` |

> 📌 **À retenir** :
> - **`CMD` seul** : l'image a une commande par défaut, facile à remplacer. C'est le cas le plus courant (`nginx`, `python`, `postgres`…).
> - **`ENTRYPOINT` + `CMD`** : l'image se comporte comme un **exécutable** ; `CMD` fournit ses **arguments par défaut**, que l'utilisateur peut remplacer.
> - Utilisez toujours la **forme exec** pour `ENTRYPOINT` (en forme shell, `CMD` et les arguments de `docker run` sont ignorés).

#### Exemple : une image utilisée comme un outil

```dockerfile
FROM alpine:3.22
RUN apk add --no-cache curl
ENTRYPOINT ["curl", "-s"]
CMD ["--help"]
```

```bash
docker build -t moncurl .
docker run --rm moncurl                         # curl -s --help
docker run --rm moncurl https://example.com     # curl -s https://example.com
docker run --rm --entrypoint sh -it moncurl     # Remplace l'ENTRYPOINT : shell dans l'image
```

#### Exemple : un script d'entrée (*entrypoint script*)

Beaucoup d'images officielles (`postgres`, `nginx`, `mysql`…) utilisent un **script d'entrée** qui prépare l'environnement (lecture des variables, initialisation, création de fichiers de configuration…) avant de lancer l'application :

```bash
#!/bin/sh
# docker-entrypoint.sh
set -e

# Préparation : génération de la configuration à partir des variables d'environnement
echo "Démarrage en mode ${APP_ENV:-production}"

# Remplace le shell par la commande reçue (CMD ou arguments de docker run)
exec "$@"
```

```dockerfile
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["python", "app.py"]
```

> ⚠️ **Le `exec "$@"` est essentiel** : il **remplace** le processus du script par celui de l'application, qui devient le **PID 1** et reçoit directement les signaux de `docker stop`. Sans `exec`, le script reste PID 1, ne transmet pas `SIGTERM` à l'application, et le conteneur met 10 secondes à s'arrêter avant d'être tué (chapitre 4).

#### Forme shell et signaux

```dockerfile
CMD python app.py            # ⚠️ Le PID 1 peut être /bin/sh, qui ne transmet pas SIGTERM
CMD ["python", "app.py"]     # ✅ python est le PID 1 et reçoit SIGTERM
```

Selon le shell de l'image, `/bin/sh -c` peut lancer la commande comme processus enfant au lieu de se remplacer par elle : l'application ne reçoit alors pas le signal d'arrêt. La forme **exec** évite toute ambiguïté.

---

## 6.4. Construire une image avec `docker build`

```bash
docker build -t monapp:1.0 .
#            └──┬───────┘ └┬┘
#            nom et tag   contexte de build
```

Depuis Docker 23, `docker build` utilise **BuildKit** (via `docker buildx build`), le moteur de construction moderne : étapes exécutées en parallèle quand c'est possible, cache plus efficace, secrets de build, constructions multi-architectures…

```
[+] Building 6.2s (10/10) FINISHED                                  docker:default
 => [internal] load build definition from Dockerfile                          0.0s
 => => transferring dockerfile: 389B                                          0.0s
 => [internal] load metadata for docker.io/library/python:3.13-slim           0.8s
 => [internal] load .dockerignore                                             0.0s
 => => transferring context: 87B                                              0.0s
 => [1/5] FROM docker.io/library/python:3.13-slim@sha256:…                    0.0s
 => [internal] load build context                                             0.0s
 => => transferring context: 1.53kB                                           0.0s
 => CACHED [2/5] WORKDIR /app                                                 0.0s
 => CACHED [3/5] COPY requirements.txt .                                      0.0s
 => CACHED [4/5] RUN pip install --no-cache-dir -r requirements.txt           0.0s
 => [5/5] COPY . .                                                            0.1s
 => exporting to image                                                        0.1s
 => => exporting layers                                                       0.0s
 => => writing image sha256:7c1d…                                             0.0s
 => => naming to docker.io/library/monapp:1.0                                 0.0s
```

| Élément | Signification |
|---|---|
| `[internal] load build definition` | Lecture du Dockerfile |
| `load metadata for …` | Résolution de l'image de base auprès du registry |
| `load .dockerignore` | Lecture du fichier `.dockerignore` |
| `load build context` / `transferring context` | Envoi des fichiers nécessaires du contexte au moteur de construction |
| `[n/5] INSTRUCTION` | Exécution de l'étape *n* |
| `CACHED` | Étape **réutilisée depuis le cache** : non réexécutée |
| `exporting to image` / `naming to` | Création de l'image et attribution du tag |

---

### 6.4.1. Contexte de build

#### Définition

Le **contexte de build** est l'ensemble des fichiers **accessibles** pendant la construction. C'est le **dernier argument** de `docker build`, le plus souvent `.` (le répertoire courant).

```
   mon-projet/                  ← contexte de build (".")
   ├── Dockerfile
   ├── .dockerignore
   ├── requirements.txt
   ├── app.py
   └── static/
       └── style.css
```

- Seuls les fichiers du contexte peuvent être copiés par `COPY` et `ADD`.
- Les chemins des instructions `COPY` sont **relatifs à la racine du contexte**, et non à l'emplacement du Dockerfile.
- Le moteur de construction (le daemon) **ne voit pas** le reste du système de fichiers du client : le contexte lui est **transmis**. Avec un daemon distant (chapitre 2), il est envoyé par le réseau.

#### Les différents contextes

```bash
docker build -t app .                                   # Répertoire courant
docker build -t app ~/projets/app                       # Autre répertoire
docker build -t app https://github.com/exemple/app.git#main   # Dépôt Git (branche main)
docker build -t app - < Dockerfile                      # Dockerfile sur l'entrée standard, SANS contexte
```

> ⚠️ **Ne lancez jamais `docker build` depuis votre répertoire personnel ou la racine `/`** : le contexte serait gigantesque, la construction très lente, et des fichiers sensibles (clés SSH, documents…) pourraient se retrouver dans l'image via un `COPY . .`.

#### Contexte et cache

Avec `COPY . .`, **tout le contexte** est copié dans l'image. Le moindre fichier modifié dans le contexte (un fichier de log, le répertoire `.git`…) **invalide le cache** de cette instruction et des suivantes. D'où l'importance du fichier `.dockerignore`.

---

### 6.4.2. Fichier `.dockerignore`

#### Rôle

Le fichier **`.dockerignore`**, placé à la **racine du contexte**, liste les fichiers et répertoires à **exclure** du contexte de build. Il fonctionne comme un `.gitignore`.

| Bénéfice | Explication |
|---|---|
| **Rapidité** | Moins de fichiers à transférer au moteur de construction |
| **Cache plus efficace** | Les fichiers sans rapport avec l'image (logs, `.git`…) n'invalident plus le cache de `COPY . .` |
| **Images plus légères** | Les fichiers inutiles ne sont pas copiés |
| **Sécurité** | Les secrets (`.env`, clés, identifiants) ne peuvent pas se retrouver dans l'image |

#### Syntaxe

| Motif | Effet |
|---|---|
| `# commentaire` | Ligne ignorée |
| `fichier.txt` | Exclut ce fichier à la racine du contexte |
| `*.log` | Exclut les fichiers `.log` **à la racine** |
| `**/*.log` | Exclut les fichiers `.log` **dans tous les sous-répertoires** |
| `tmp/` ou `tmp` | Exclut le répertoire `tmp` |
| `!README.md` | **Exception** : réinclut un fichier exclu par une règle précédente |

Les règles s'appliquent **dans l'ordre** : la dernière règle qui correspond à un fichier l'emporte.

#### Exemple

```gitignore
# Gestion de version
.git
.gitignore

# Fichiers de construction Docker (inutiles dans l'image)
Dockerfile*
.dockerignore
compose*.yaml

# Secrets et configuration locale
.env
*.pem
*.key

# Dépendances et caches (réinstallés dans l'image)
node_modules
__pycache__
**/*.pyc
.venv

# Fichiers temporaires et éditeurs
*.log
tmp/
.idea
.vscode

# Documentation, sauf le README
docs/
*.md
!README.md
```

> 💡 Si le Dockerfile s'appelle autrement (par exemple `Dockerfile.prod`), un fichier **`Dockerfile.prod.dockerignore`** placé à côté de lui est utilisé en priorité.

> ⚠️ Exclure `node_modules` ou `.venv` est important : ces répertoires sont volumineux, et ils contiennent des dépendances installées pour **votre machine** (système, architecture), pas forcément compatibles avec l'image. Les dépendances doivent être installées **dans** l'image, par `RUN`.

---

### 6.4.3. Options de build (`-t`, `-f`, `--no-cache`)

| Option | Rôle | Exemple |
|---|---|---|
| `-t` / `--tag` | Nom et tag de l'image ; **répétable** | `-t monapp:1.4.2 -t monapp:latest` |
| `-f` / `--file` | Chemin du **Dockerfile**, s'il ne s'appelle pas `Dockerfile` ou n'est pas à la racine du contexte | `-f docker/Dockerfile.prod` |
| `--no-cache` | Reconstruire **sans utiliser le cache** | `--no-cache` |
| `--pull` | Toujours vérifier si l'image de base (`FROM`) a une version plus récente | `--pull` |
| `--build-arg` | Valeur d'un `ARG` | `--build-arg APP_VERSION=1.4.2` |
| `--label` | Ajouter un label | `--label projet=formation` |
| `--target` | Construire jusqu'à une étape nommée (multi-stage, formation avancée) | `--target build` |
| `--platform` | Architecture cible | `--platform linux/arm64` |
| `--progress=plain` | Journal **complet** et non compacté (sortie des commandes `RUN`) | `--progress=plain` |
| `-q` / `--quiet` | Affiche uniquement l'ID de l'image | `-q` |

```bash
# Dockerfile dans un sous-répertoire, contexte = racine du projet
docker build -f docker/Dockerfile.prod -t monapp:1.4.2 .

# Reconstruction complète, avec une image de base à jour (ex. : correctifs de sécurité)
docker build --pull --no-cache -t monapp:1.4.2 .

# Voir la sortie complète des commandes RUN (utile pour déboguer)
docker build --progress=plain --no-cache -t monapp:dev .
```

> 💡 **`--no-cache` et `--pull` sont complémentaires** : `--no-cache` réexécute toutes les instructions, mais avec l'image de base **présente localement** ; `--pull` récupère la dernière version de l'image de base. Une reconstruction régulière avec les deux options permet d'intégrer les correctifs de sécurité de l'image de base **et** des paquets installés.

**Gérer le cache de construction :**

```bash
docker builder du            # Espace occupé par le cache de construction
docker builder prune         # Supprimer le cache inutilisé
docker system df             # Ligne "Build Cache"
```

---

## 6.5. Optimisation simple d'un Dockerfile

Un Dockerfile optimisé produit une image **plus petite**, se **construit plus vite** (grâce au cache) et est **plus sûr**.

### 6.5.1. Ordre des instructions et cache

#### Fonctionnement du cache

Pour chaque instruction, le moteur de construction vérifie s'il possède déjà en cache une couche produite par **la même instruction, à partir de la même couche parente**. Si oui, il la **réutilise** (`CACHED`) au lieu de réexécuter l'instruction.

| Instruction | Le cache est invalidé si… |
|---|---|
| `RUN` | Le **texte** de la commande change (le résultat n'est pas vérifié) |
| `COPY`, `ADD` | Le **contenu** (empreinte) ou les métadonnées d'un fichier copié change |
| Toutes | Une **instruction précédente** a été invalidée |

> 📌 **À retenir** : **dès qu'une instruction est invalidée, toutes les instructions suivantes sont réexécutées.** Il faut donc placer les instructions qui changent **rarement** en **haut** du Dockerfile, et celles qui changent **souvent** en **bas**.

```
   Fréquence de modification

   rare     FROM python:3.13-slim                     ← image de base
            RUN apt-get install … (outils système)    ← dépendances système
            COPY requirements.txt .                   ← liste des dépendances
            RUN pip install -r requirements.txt       ← installation (lente)
   fréquente COPY . .                                 ← code source
```

#### Exemple : une application Python

**❌ Mauvais ordre :**

```dockerfile
FROM python:3.13-slim
WORKDIR /app
COPY . .                                          # Copie tout, y compris le code
RUN pip install --no-cache-dir -r requirements.txt
CMD ["python", "app.py"]
```

À chaque modification d'une seule ligne de `app.py`, `COPY . .` est invalidé, donc **`pip install` est réexécuté** : toutes les dépendances sont retéléchargées et réinstallées (de quelques secondes à plusieurs minutes).

**✅ Bon ordre :**

```dockerfile
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .                           # Seulement la liste des dépendances
RUN pip install --no-cache-dir -r requirements.txt
COPY . .                                          # Le code, en dernier
CMD ["python", "app.py"]
```

Une modification de `app.py` n'invalide que la dernière instruction `COPY` : l'installation des dépendances reste **en cache**. Elle n'est réexécutée que si `requirements.txt` change.

Le même principe s'applique à tous les langages :

| Langage | Copier d'abord | Puis installer | Enfin copier le code |
|---|---|---|---|
| Python | `requirements.txt` (ou `pyproject.toml`) | `pip install` | `COPY . .` |
| Node.js | `package.json`, `package-lock.json` | `npm ci` | `COPY . .` |
| PHP | `composer.json`, `composer.lock` | `composer install` | `COPY . .` |
| Java (Maven) | `pom.xml` | `mvn dependency:go-offline` | `COPY src ./src` |
| Go | `go.mod`, `go.sum` | `go mod download` | `COPY . .` |

#### Pièges du cache

- **Commande `RUN` identique, résultat différent** : `RUN apt-get update` ou `RUN git clone …` restent en cache tant que leur **texte** ne change pas, même si les dépôts distants ont évolué. Pour forcer leur réexécution : `--no-cache`, ou modifier l'instruction.
- **Fichiers volatils dans le contexte** : sans `.dockerignore`, un fichier de log ou le répertoire `.git` qui change invalide `COPY . .`.

---

### 6.5.2. Réduction du nombre de couches

#### Regrouper les commandes

Chaque instruction `RUN`, `COPY` ou `ADD` crée une couche. Regrouper des commandes liées dans un **même `RUN`** :

- réduit le nombre de couches ;
- et surtout permet de **nettoyer** les fichiers temporaires **dans la même couche** (voir 6.5.3).

**❌ Une couche par commande :**

```dockerfile
RUN apt-get update
RUN apt-get install -y curl
RUN apt-get install -y git
RUN rm -rf /var/lib/apt/lists/*
```

**✅ Une seule couche :**

```dockerfile
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      curl \
      git \
 && rm -rf /var/lib/apt/lists/*
```

#### La taille compte plus que le nombre

Le nombre de couches a un impact limité sur les performances. Ce qui compte réellement, c'est la **taille** des couches et le **cache**. Il ne s'agit donc pas de tout fusionner dans un seul `RUN` géant :

| Regrouper | Séparer |
|---|---|
| Les commandes **liées**, en particulier une installation et le nettoyage associé | Des étapes qui changent à des **fréquences différentes** (dépendances / code), pour profiter du cache |

#### Démonstration : un fichier supprimé occupe toujours de la place

```dockerfile
FROM debian:bookworm-slim
RUN dd if=/dev/zero of=/gros-fichier bs=1M count=100    # Couche de 100 Mo
RUN rm /gros-fichier                                    # Couche "whiteout" de 0 o
```

```bash
docker build -t demo-couches .
docker images demo-couches
# demo-couches   latest   …   179MB      ← 75 Mo (Debian) + 100 Mo, alors que le fichier a été supprimé !

docker history demo-couches
# … RUN /bin/sh -c rm /gros-fichier                          0B
# … RUN /bin/sh -c dd if=/dev/zero of=/gros-fichier bs=1M…   105MB
```

Avec une **seule** instruction, le fichier n'apparaît dans **aucune** couche :

```dockerfile
FROM debian:bookworm-slim
RUN dd if=/dev/zero of=/gros-fichier bs=1M count=100 && rm /gros-fichier
```

```bash
docker images demo-couches
# demo-couches   latest   …   74.8MB
```

> 💡 Pour aller plus loin, les **multi-stage builds** (formation avancée) permettent de construire l'application dans une image complète, puis de ne copier que le résultat dans une image finale minimale : les outils de compilation et les fichiers intermédiaires n'apparaissent dans aucune couche de l'image finale.

---

### 6.5.3. Nettoyage des fichiers temporaires

Les gestionnaires de paquets laissent des **caches** et des fichiers téléchargés. Ils doivent être supprimés **dans la même instruction `RUN`** que l'installation (voir 6.5.2).

| Outil | Installation optimisée |
|---|---|
| **apt** (Debian/Ubuntu) | `apt-get update && apt-get install -y --no-install-recommends PAQUETS && rm -rf /var/lib/apt/lists/*` |
| **apk** (Alpine) | `apk add --no-cache PAQUETS` (ne crée pas de cache) |
| **dnf** (RHEL/Fedora) | `dnf install -y PAQUETS && dnf clean all` |
| **pip** (Python) | `pip install --no-cache-dir -r requirements.txt` |
| **npm** (Node.js) | `npm ci --omit=dev && npm cache clean --force` |
| **Téléchargement** | `curl -fsSLO URL && tar xzf archive.tar.gz && rm archive.tar.gz` |

#### Supprimer les outils de compilation après usage

Certaines dépendances doivent être **compilées** à l'installation : il faut alors un compilateur, inutile une fois l'installation terminée.

**Debian :**

```dockerfile
RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc libpq-dev \
 && pip install --no-cache-dir -r requirements.txt \
 && apt-get purge -y --auto-remove gcc \
 && rm -rf /var/lib/apt/lists/*
```

**Alpine** (paquets virtuels) :

```dockerfile
RUN apk add --no-cache --virtual .build-deps gcc musl-dev postgresql-dev \
 && pip install --no-cache-dir -r requirements.txt \
 && apk del .build-deps
```

`--virtual .build-deps` regroupe les paquets installés sous un nom unique, pour les désinstaller en une commande.

#### Ne pas copier l'inutile

- Utiliser un **`.dockerignore`** complet (6.4.2).
- Copier précisément ce qui est nécessaire (`COPY src/ ./src/`) plutôt que `COPY . .` quand c'est possible.

---

### Récapitulatif des bonnes pratiques

| Bonne pratique | Pourquoi |
|---|---|
| Partir d'une **image officielle**, de préférence `-slim` ou `-alpine` | Sécurité, maintenance, taille |
| **Épingler les versions** : tag précis dans `FROM`, versions des dépendances | Reproductibilité |
| Ordonner les instructions de la **moins** à la **plus** fréquemment modifiée | Cache |
| Copier les **fichiers de dépendances** avant le code | Cache |
| Regrouper installation et **nettoyage** dans un même `RUN` | Taille |
| `--no-install-recommends`, `--no-cache`, `--no-cache-dir` | Taille |
| Un **`.dockerignore`** complet | Rapidité, cache, sécurité |
| **`COPY`** plutôt que `ADD` | Prévisibilité |
| `WORKDIR` plutôt que `RUN cd` | Lisibilité, fiabilité |
| Un **utilisateur non root** (`USER`) | Sécurité |
| **Forme exec** pour `CMD` et `ENTRYPOINT`, `exec "$@"` dans les scripts d'entrée | Signaux, arrêt propre |
| **Aucun secret** dans `ENV`, `ARG` ou les fichiers copiés | Sécurité |
| **Un processus principal** par conteneur, logs sur `stdout`/`stderr` | Gestion par Docker, logs (chapitre 4) |
| Des **labels** OCI (`version`, `source`…) | Traçabilité |

> 💡 L'outil **hadolint** analyse un Dockerfile et signale les écarts aux bonnes pratiques :
> ```bash
> docker run --rm -i hadolint/hadolint < Dockerfile
> ```
> Docker intègre aussi des vérifications : `docker build --check .` analyse le Dockerfile sans construire l'image.

---

## 6.6. Taguer et publier une image

### 6.6.1. Convention de nommage et tags

#### Rappel : le nom complet d'une image

```
   [registry[:port]/][namespace/]dépôt[:tag]

   docker.io/formation/monapp:1.4.2
   ghcr.io/mon-organisation/monapp:1.4.2
   registry.entreprise.local:5000/equipe/monapp:1.4.2
```

Pour **publier** une image, son nom doit correspondre à l'emplacement visé :

| Registry | Nom attendu |
|---|---|
| Docker Hub | `<votre-identifiant>/<dépôt>:<tag>` (ou `<organisation>/…`) |
| GitHub Container Registry | `ghcr.io/<utilisateur-ou-organisation>/<dépôt>:<tag>` |
| Registry privé | `<adresse>[:port]/<chemin>/<dépôt>:<tag>` |

#### Règles de syntaxe

| Élément | Règles |
|---|---|
| Dépôt et namespace | **Minuscules**, chiffres, séparateurs `.`, `_`, `-` ; les `/` séparent les niveaux |
| Tag | Lettres (majuscules acceptées), chiffres, `_`, `.`, `-` ; 128 caractères au maximum ; ne commence pas par `.` ou `-` |

```bash
docker build -t MonApp:1.0 .
# ERROR: invalid tag "MonApp:1.0": repository name must be lowercase
```

#### Stratégies de tags

| Type de tag | Exemple | Mobile ? | Usage |
|---|---|---|---|
| **Version complète** (*semver*) | `1.4.2` | Non (par convention) | Déploiement en production, retour arrière |
| **Version mineure** | `1.4` | Oui | Suivre automatiquement les correctifs |
| **Version majeure** | `1` | Oui | Suivre les évolutions compatibles |
| **`latest`** | `latest` | Oui | Commodité, à éviter en production |
| **Commit Git** | `sha-3f2a1b9` | Non | Traçabilité exacte entre code et image (CI/CD) |
| **Date / numéro de build** | `2026.10.19`, `build-512` | Non | Traçabilité |
| **Branche / environnement** | `main`, `dev` | Oui | Environnements de test |

Le **versionnement sémantique** (*Semantic Versioning*) `MAJEURE.MINEURE.CORRECTIF` :

- **MAJEURE** : changements **incompatibles** ;
- **MINEURE** : nouvelles fonctionnalités **compatibles** ;
- **CORRECTIF** : corrections de bugs **compatibles**.

Une même image reçoit généralement **plusieurs tags** lors de sa publication :

```
   monapp:1.4.2  ──┐
   monapp:1.4    ──┼──▶  image sha256:7c1d…
   monapp:1      ──┤
   monapp:latest ──┘
```

> 📌 **À retenir** : en production, déployez un **tag immuable** (`1.4.2`, `sha-3f2a1b9`), jamais `latest` : vous savez exactement ce qui tourne, et le retour arrière consiste à redéployer le tag précédent. Ne republiez jamais un tag de version complète avec un contenu différent. La gestion avancée des tags et versions est traitée dans la formation avancée.

---

### 6.6.2. `docker tag`

`docker tag` ajoute un **nouveau nom** à une image existante. Il ne copie rien : c'est une **étiquette** supplémentaire qui pointe vers la même image (même ID).

```bash
docker tag SOURCE[:TAG] CIBLE[:TAG]
```

```bash
# Image construite localement
docker build -t monapp:1.4.2 .

# Tags de version supplémentaires
docker tag monapp:1.4.2 monapp:1.4
docker tag monapp:1.4.2 monapp:latest

# Nom destiné à Docker Hub (identifiant "formation")
docker tag monapp:1.4.2 formation/monapp:1.4.2

# Nom destiné à un registry privé
docker tag monapp:1.4.2 registry.entreprise.local:5000/equipe/monapp:1.4.2

docker images --filter reference='*monapp*' --filter reference='*/*/monapp'
```

Depuis Docker 29 :

```
IMAGE                                                ID             DISK USAGE   CONTENT SIZE   EXTRA
formation/monapp:1.4.2                               7c1d2e3f4a5b        201MB         45.2MB
monapp:1.4                                           7c1d2e3f4a5b        201MB         45.2MB
monapp:1.4.2                                         7c1d2e3f4a5b        201MB         45.2MB
monapp:latest                                        7c1d2e3f4a5b        201MB         45.2MB
registry.entreprise.local:5000/equipe/monapp:1.4.2   7c1d2e3f4a5b        201MB         45.2MB
```

Jusqu'à Docker 28 (stockage `overlay2`) :

```
REPOSITORY                                   TAG      IMAGE ID       CREATED          SIZE
monapp                                       1.4.2    7c1d2e3f4a5b   10 minutes ago   135MB
monapp                                       1.4      7c1d2e3f4a5b   10 minutes ago   135MB
monapp                                       latest   7c1d2e3f4a5b   10 minutes ago   135MB
formation/monapp                             1.4.2    7c1d2e3f4a5b   10 minutes ago   135MB
registry.entreprise.local:5000/equipe/monapp 1.4.2    7c1d2e3f4a5b   10 minutes ago   135MB
```

Toutes ces lignes désignent **la même image** (même ID), stockée **une seule fois**.

- **Retirer un tag** : `docker rmi monapp:latest` (`Untagged`, l'image reste tant qu'elle a d'autres tags).
- **Déplacer un tag** : `docker tag` vers un tag existant le fait pointer vers la nouvelle image ; l'ancienne image peut devenir *dangling* si elle n'a plus de tag (voir [6.2.3](#623-docker-pull-docker-images-docker-rmi)).

---

### 6.6.3. `docker login` et `docker push`

#### `docker login`

Avant de publier, il faut s'**authentifier** auprès du registry :

```bash
docker login                               # Docker Hub
docker login ghcr.io                       # GitHub Container Registry
docker login registry.entreprise.local:5000
```

```
Username: formation
Password:
Login Succeeded
```

> ⚠️ **N'utilisez pas votre mot de passe**, mais un **jeton d'accès** (*access token*) :
> - **Docker Hub** : *Account settings → Personal access tokens*, avec les droits *Read & Write* (ou *Read-only* pour un serveur qui ne fait que télécharger) ;
> - **GitHub** : un *Personal access token* avec la permission `write:packages`.
>
> Un jeton peut être limité en droits et en durée, et **révoqué** sans changer le mot de passe du compte.

En script ou en CI, on évite que le jeton apparaisse dans l'historique du shell ou la liste des processus :

```bash
echo "$DOCKERHUB_TOKEN" | docker login -u formation --password-stdin
```

> ⚠️ Sans *credential helper* configuré, `docker login` affiche : `WARNING! Your credentials are stored unencrypted in '/home/stagiaire/.docker/config.json'`. Les identifiants sont enregistrés **encodés en base64**, et non chiffrés, dans `~/.docker/config.json` (chapitre 3). Sur un poste ou un serveur partagé, configurez un *credential helper* (`pass`, `secretservice`…), et déconnectez-vous après usage. L'authentification aux registries est approfondie dans la formation avancée.

```bash
docker logout                               # Supprime les identifiants enregistrés pour Docker Hub
```

#### `docker push`

```bash
docker push formation/monapp:1.4.2
```

```
The push refers to repository [docker.io/formation/monapp]
5f70bf18a086: Pushed
c3d4e5f6a7b8: Pushed
a1b2c3d4e5f6: Mounted from library/python
…
1.4.2: digest: sha256:9e8d7c6b5a4f… size: 1784
```

| Message | Signification |
|---|---|
| `Pushed` | Couche envoyée au registry |
| `Layer already exists` | Le registry possède déjà cette couche (envoi précédent) : elle n'est pas renvoyée |
| `Mounted from library/python` | La couche existe dans un autre dépôt du registry : elle est **liée**, sans transfert |
| `digest: sha256:…` | **Digest** de l'image publiée : référence immuable à noter |

- Sur Docker Hub, le dépôt est **créé automatiquement** au premier `push` dans votre namespace (public par défaut ; le nombre de dépôts privés dépend de l'abonnement).
- Pour publier plusieurs tags : `docker push formation/monapp:1.4.2`, puis `docker push formation/monapp:1.4`… ou tous les tags d'un dépôt : `docker push --all-tags formation/monapp`.

#### Erreurs fréquentes

| Erreur | Cause |
|---|---|
| `denied: requested access to the resource is denied` | Non authentifié, jeton sans droit d'écriture, ou namespace qui ne vous appartient pas (le nom de l'image ne commence pas par votre identifiant) |
| `An image does not exist locally with the tag: …` | Le tag n'existe pas : `docker tag` d'abord |
| `http: server gave HTTP response to HTTPS client` | Registry privé sans HTTPS : le configurer en HTTPS, ou (tests uniquement) l'ajouter à `insecure-registries` (chapitre 3) |
| `unauthorized: authentication required` | Authentification expirée ou absente : `docker login` |

#### Publier dans un registry local (pour tester)

Le registry officiel s'exécute lui-même dans un conteneur. `localhost` est considéré par Docker comme un registry de confiance : HTTPS n'est pas exigé.

```bash
# Lancer un registry local
docker run -d --name registry -p 5000:5000 -v registry-data:/var/lib/registry registry:3

# Taguer et publier
docker tag monapp:1.4.2 localhost:5000/monapp:1.4.2
docker push localhost:5000/monapp:1.4.2

# Interroger l'API du registry (OCI Distribution, chapitre 2)
curl -s http://localhost:5000/v2/_catalog
# {"repositories":["monapp"]}
curl -s http://localhost:5000/v2/monapp/tags/list
# {"name":"monapp","tags":["1.4.2"]}

# Supprimer l'image locale et la retélécharger depuis le registry
docker rmi monapp:1.4.2 localhost:5000/monapp:1.4.2
docker pull localhost:5000/monapp:1.4.2
```

> 💡 `registry:3` est la version maintenue du registry officiel. De nombreux exemples utilisent encore `registry:2` (version 2.8.3, de 2023, plus mise à jour) : la commande est identique. Mise en place complète (TLS, authentification) : formation avancée, chapitre 3.

La mise en place d'un registry privé sécurisé (TLS, authentification) est traitée dans la formation avancée.

#### Le cycle complet

```
   ┌────────────┐  docker build   ┌────────────┐  docker tag   ┌──────────────────────┐
   │ Dockerfile │ ──────────────▶ │ monapp:1.0 │ ────────────▶ │ formation/monapp:1.0 │
   │ + code     │                 └────────────┘               └──────────┬───────────┘
   └────────────┘                                                         │ docker login
                                                                          │ docker push
                                                                          ▼
   ┌────────────────────┐   docker pull / docker run              ┌──────────────┐
   │ Serveur de         │ ◀────────────────────────────────────── │  Registry    │
   │ production         │                                         │ (Docker Hub) │
   └────────────────────┘                                         └──────────────┘
```

---

## Résumé

- Une image est un **empilement de couches en lecture seule**, superposées par un système de fichiers d'union (**OverlayFS** : driver `overlay2` jusqu'à Docker 28, *snapshotter* `overlayfs` de containerd depuis Docker 29). Seules `RUN`, `COPY` et `ADD` créent des couches.
- Chaque conteneur ajoute une **couche en écriture** (*copy-on-write*), détruite avec lui. Supprimer un fichier dans une couche supérieure ne libère pas d'espace (*whiteout*).
- `docker history` montre les couches, leur taille et les instructions qui les ont produites — y compris les secrets qui y auraient été laissés.
- Préférez les **images officielles** ou **vérifiées**, avec un tag précis. Choisissez l'image de base selon le compromis taille / compatibilité / sécurité : **slim** (cas général), **alpine** (musl), **distroless** (production, multi-stage), **scratch** (binaires statiques).
- `docker pull`, `docker images` et `docker rmi` gèrent les images locales ; `docker image prune` supprime les images *dangling* ou inutilisées.
- Le **Dockerfile** décrit la construction : `FROM`, `RUN`, `COPY` (plutôt que `ADD`), `WORKDIR`, `ENV` (construction + exécution), `ARG` (construction seulement), `EXPOSE` (documentation), `USER` (non root).
- **`CMD`** définit la commande par défaut (remplaçable) ; **`ENTRYPOINT`** le programme principal, dont `CMD` fournit les arguments par défaut. Forme **exec** et `exec "$@"` pour des arrêts propres.
- `docker build -t nom:tag .` construit l'image à partir du **contexte de build**, filtré par **`.dockerignore`**. Options utiles : `-f`, `--no-cache`, `--pull`, `--build-arg`, `--progress=plain`.
- **Optimiser** : ordonner les instructions pour le **cache** (dépendances avant le code), regrouper installation et **nettoyage** dans un même `RUN`, utiliser les options `--no-cache`/`--no-install-recommends`.
- **Publier** : nommer l'image selon le registry (`identifiant/dépôt:tag`), `docker tag`, `docker login` (avec un **jeton**), `docker push`. En production, déployer des **tags immuables**.

---

## Glossaire

| Terme | Définition |
|---|---|
| **BuildKit** | Moteur de construction d'images utilisé par `docker build`. |
| **Cache de construction** | Couches produites lors de constructions précédentes, réutilisées quand l'instruction et sa couche parente sont identiques. |
| **Contexte de build** | Ensemble des fichiers transmis au moteur de construction et accessibles par `COPY`/`ADD`. |
| **Copy-up** | Copie d'un fichier de l'image dans la couche en écriture au moment de sa première modification. |
| **Dangling** (image) | Image sans nom ni tag (`<none>:<none>`), généralement remplacée par une nouvelle construction. |
| **Distroless** | Image ne contenant que l'application et ses dépendances d'exécution, sans shell ni gestionnaire de paquets. |
| **Dockerfile** | Fichier texte décrivant les étapes de construction d'une image. |
| **`.dockerignore`** | Fichier listant les éléments à exclure du contexte de build. |
| **Forme exec / shell** | Écriture d'une commande en tableau JSON (exécutée directement) ou en chaîne (exécutée par `/bin/sh -c`). |
| **Image de base** | Image indiquée dans `FROM`, sur laquelle une nouvelle image est construite. |
| **Jeton d'accès** (*access token*) | Identifiant secret, révocable et limité en droits, utilisé à la place d'un mot de passe. |
| **Layer** (couche) | Ensemble de modifications du système de fichiers, en lecture seule, identifié par une empreinte SHA-256. |
| **musl / glibc** | Deux implémentations de la bibliothèque C standard : musl (Alpine), glibc (Debian, Ubuntu, RHEL). |
| **OverlayFS** | Système de fichiers d'union du noyau Linux, utilisé par le driver `overlay2` (jusqu'à Docker 28) et par le *snapshotter* `overlayfs` de containerd (depuis Docker 29). |
| **`scratch`** | Image de base vide. |
| **Script d'entrée** (*entrypoint script*) | Script lancé par `ENTRYPOINT` qui prépare l'environnement puis exécute la commande principale (`exec "$@"`). |
| **Semver** | Versionnement sémantique `MAJEURE.MINEURE.CORRECTIF`. |
| **Union filesystem** | Système de fichiers qui superpose plusieurs répertoires en une vue unique. |
| **Whiteout** | Marqueur placé dans une couche supérieure pour masquer un fichier supprimé d'une couche inférieure. |

---

## Travaux pratiques

> Prérequis : Docker utilisable sans `sudo` (chapitre 3), `curl` et `jq`. Pour le TP 7 (facultatif), un compte Docker Hub. Créez un répertoire de travail `~/tp6` ; chaque TP utilise un sous-répertoire.
>
> Solutions : [Exercices/06_ImagesDocker.md](Exercices/06_ImagesDocker.md)

### TP 1 — Explorer les couches

1. Téléchargez `nginx:1.27` et `nginx:1.27-alpine`. Pour chacune, affichez le nombre de couches et l'historique. Quelles instructions ont une taille nulle ? Quelle est la couche la plus lourde ?
2. Téléchargez ensuite `httpd:2.4`. Certaines couches sont-elles déjà présentes ? Pourquoi ?
3. Lancez un conteneur `tp1-web` à partir de `nginx:1.27`. Affichez les répertoires OverlayFS (`lowerdir`, `upperdir`) de ce conteneur. Combien de couches comporte `lowerdir` ?
4. Dans le conteneur : créez un fichier, modifiez `/etc/nginx/nginx.conf` et supprimez `/usr/share/nginx/html/50x.html`. Observez le résultat avec `docker diff`, puis directement dans le répertoire `upperdir` sur l'hôte. Comment la suppression est-elle représentée ?
5. Le fichier `50x.html` est-il toujours présent dans l'image ? Vérifiez-le en lançant un nouveau conteneur.
6. Nettoyez.

### TP 2 — Choisir une image de base

1. Téléchargez `debian:bookworm`, `debian:bookworm-slim`, `ubuntu:24.04`, `alpine:3.22`, `python:3.13`, `python:3.13-slim`, `python:3.13-alpine` et `gcr.io/distroless/static-debian12`. Classez-les par taille.
2. Pour `debian:bookworm-slim` et `alpine:3.22` : quelle bibliothèque C est utilisée ? Quel shell ? Quel gestionnaire de paquets ? La commande `ps` est-elle disponible ?
3. Tentez d'ouvrir un shell dans un conteneur `gcr.io/distroless/static-debian12`. Que se passe-t-il ? Que contient cette image ?
4. Installez le paquet Python `numpy` avec `pip` dans un conteneur `python:3.13-slim`, puis dans un conteneur `python:3.13-alpine`. Observez le nom du fichier téléchargé (*wheel*) dans chaque cas. Que constatez-vous ? Que se passerait-il pour un paquet qui ne fournit pas de *wheel* pour musl ?
5. Nettoyez les images de ce TP.

### TP 3 — Premier Dockerfile : un site statique

1. Dans `~/tp6/tp3`, créez un site contenant `site/index.html` et `site/style.css`.
2. Écrivez un Dockerfile basé sur `nginx:1.27-alpine` qui copie le site dans `/usr/share/nginx/html/` et ajoute les labels OCI `title`, `version` (`1.0`) et `authors`.
3. Construisez l'image `tp3-site:1.0`, lancez un conteneur publié sur le port 8080 et testez-le.
4. Affichez l'historique de votre image : quelles couches avez-vous ajoutées ? Retrouvez vos labels avec `docker image inspect`.
5. Modifiez `index.html`, reconstruisez l'image en `1.1`. Quelles étapes sont en cache ? Le conteneur lancé à la question 3 affiche-t-il la nouvelle version ?
6. Reconstruisez l'image `1.1` après une nouvelle modification, avec le **même** tag. Que devient l'image précédente ? Nettoyez.

### TP 4 — `CMD` et `ENTRYPOINT`

1. Créez une image `tp4-ping` basée sur `alpine:3.22` dont le comportement est : `docker run tp4-ping` exécute `ping -c 3 localhost`, et `docker run tp4-ping 1.1.1.1` exécute `ping -c 3 1.1.1.1`.
2. Comment ouvrir un shell dans cette image ?
3. Créez une image `tp4-shell` identique mais avec `ENTRYPOINT` en **forme shell**. Que se passe-t-il avec `docker run tp4-shell 1.1.1.1` ?
4. Créez deux images basées sur `nginx:1.27` qui ne diffèrent que par leur `CMD` : `tp4-nginx-shell` avec `CMD nginx -g "daemon off;"; echo fin` (forme **shell**) et `tp4-nginx-exec` avec `CMD ["nginx", "-g", "daemon off;"]` (forme **exec**). Pour chacune, identifiez le PID 1 du conteneur, mesurez le temps de `docker stop` et relevez le code de sortie. Expliquez.
5. Créez une image `tp4-entry` utilisant un script d'entrée qui affiche `Bonjour, ${PRENOM}` puis exécute la commande reçue avec `exec "$@"`. Vérifiez que `docker run --rm -e PRENOM=Alice tp4-entry env` affiche le message puis les variables. Avec `docker run --rm tp4-entry ps`, identifiez le PID 1. Recommencez sans `exec` (image `tp4-entry-noexec`) : quelle différence ? Quelle conséquence pour un service ?
6. Nettoyez.

### TP 5 — Une application Python complète

Dans `~/tp6/tp5`, créez les fichiers suivants :

`app.py` :

```python
import os
from flask import Flask

app = Flask(__name__)

@app.route("/")
def index():
    nom = os.environ.get("APP_NAME", "application")
    version = os.environ.get("APP_VERSION", "inconnue")
    return f"Bonjour depuis {nom} (version {version}), utilisateur UID {os.getuid()}\n"
```

`requirements.txt` :

```
flask==3.1.1
```

Un fichier `.env` contenant `SECRET_KEY=ne-doit-pas-etre-dans-l-image`, et un répertoire `.git` factice (`mkdir .git && echo test > .git/HEAD`).

1. Écrivez un Dockerfile basé sur `python:3.13-slim` qui : définit le répertoire de travail `/app` ; installe les dépendances en profitant du cache ; copie le code ; reçoit la version par un argument de build `APP_VERSION` (défaut : `dev`) et la conserve dans une variable d'environnement ; définit `APP_NAME=tp5` ; documente le port 8000 ; s'exécute avec un utilisateur non root `app` (UID 10001) ; lance l'application avec Flask sur `0.0.0.0:8000` (forme exec).
2. Construisez l'image `tp5-app:1.0.0` avec `APP_VERSION=1.0.0`, lancez-la sur le port 8000 et testez-la.
3. Vérifiez que le fichier `.env` et le répertoire `.git` ont été copiés dans l'image. Écrivez un `.dockerignore` adapté, reconstruisez, et vérifiez qu'ils n'y sont plus.
4. Remplacez `APP_NAME` au lancement du conteneur avec `-e`. Pouvez-vous faire de même pour la version ? Et pour l'utilisateur ?
5. Utilisez `docker build --check` (ou hadolint) pour analyser votre Dockerfile.
6. Nettoyez.

### TP 6 — Optimiser un Dockerfile

Dans `~/tp6/tp6`, reprenez `app.py` et `requirements.txt` du TP 5, et ce Dockerfile :

```dockerfile
FROM python:3.13
COPY . /app
RUN cd /app
RUN apt-get update
RUN apt-get install -y curl
RUN pip install -r /app/requirements.txt
RUN rm -rf /var/lib/apt/lists/*
WORKDIR /app
CMD python -m flask --app app run --host 0.0.0.0 --port 8000
```

1. Construisez l'image `tp6-avant`. Relevez sa taille et son nombre de couches.
2. Modifiez une ligne de `app.py` et reconstruisez en mesurant le temps (`time`). Quelles étapes sont réexécutées ?
3. Listez tous les problèmes de ce Dockerfile.
4. Écrivez une version optimisée (`tp6-apres`), construisez-la et comparez taille, nombre de couches et temps de reconstruction après une modification de `app.py`.
5. Démontrez, avec un Dockerfile de test, qu'un fichier supprimé dans une instruction `RUN` séparée occupe toujours de la place dans l'image.
6. Nettoyez, y compris le cache de construction.

### TP 7 — Taguer et publier

1. Lancez un registry local sur le port 5000, avec un volume.
2. Ajoutez à l'image `tp5-app:1.0.0` (reconstruisez-la si besoin) les tags `1.0`, `1` et `latest`, ainsi que les noms nécessaires pour la publier dans le registry local. Combien d'images différentes existent ?
3. Publiez toutes les versions dans le registry local. Que signifient les messages affichés lors du second `push` ? Listez le contenu du registry avec son API.
4. Supprimez toutes les images locales `tp5-app`, puis lancez un conteneur directement depuis le registry local.
5. Construisez une version `1.1.0` (modification de `app.py`). Faites pointer les tags `1.1`, `1` et `latest` vers elle, en conservant `1.0` et `1.0.0` sur l'ancienne version. Publiez et vérifiez avec l'API du registry quel digest porte chaque tag.
6. (Facultatif) Créez un jeton d'accès Docker Hub, connectez-vous avec `--password-stdin`, publiez l'image dans votre namespace, vérifiez sa présence sur `hub.docker.com`, puis déconnectez-vous et révoquez le jeton.
7. Nettoyez (registry, volumes, images).

---

➡️ **Chapitre suivant** : [7. Réseau Docker](07_ReseauDocker.md)
