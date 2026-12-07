# Chapitre 3 — Registry privé

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - déployer le **registry officiel** (`registry:3`), le configurer par variables ou par fichier, l'exploiter (API, santé, métriques) et l'utiliser comme **cache** de Docker Hub ;
> - situer les **alternatives** (Harbor, GitLab, Zot, registries des fournisseurs de cloud) et choisir selon les besoins ;
> - protéger un registry par **TLS**, et faire confiance à sa CA côté client (`certs.d`, magasin du système) ;
> - mettre en place une **authentification** htpasswd ;
> - comprendre où et comment `docker login` **stocke** les identifiants, et les protéger avec un **credential helper** ;
> - attribuer des **droits par dépôt** et utiliser des **jetons** plutôt que des mots de passe.

> 💡 Prérequis : partie 1, chapitre 6 (noms d'images, `docker push`, premier registry local) et partie 2, chapitre 2 (index OCI, digests, nettoyage d'un registry). Dans le laboratoire, le registry tourne sur `manager1` ; `worker1` et `worker2` jouent les **clients** (postes, serveurs, CI). Les fichiers sont dans `~/demos/avance/03/`.

---

## Sommaire

- [3.1. Mise en place d'un registry privé](#31-mise-en-place-dun-registry-privé)
  - [3.1.1. Le registry officiel (`registry:3`, anciennement `registry:2`)](#311-le-registry-officiel-registry3-anciennement-registry2)
  - [3.1.2. Solutions alternatives (Harbor, GitLab Registry, Zot…)](#312-solutions-alternatives-harbor-gitlab-registry-zot)
  - [3.1.3. Configuration TLS](#313-configuration-tls)
- [3.2. Authentification au registry](#32-authentification-au-registry)
  - [3.2.1. Authentification basique (htpasswd)](#321-authentification-basique-htpasswd)
  - [3.2.2. `docker login` et stockage des identifiants](#322-docker-login-et-stockage-des-identifiants)
  - [3.2.3. Credential helpers](#323-credential-helpers)
  - [3.2.4. Gestion des droits et des tokens](#324-gestion-des-droits-et-des-tokens)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Pourquoi un registry privé ?

| Besoin | Ce qu'apporte un registry privé |
|---|---|
| **Confidentialité** | Les images de l'entreprise (code, configuration) ne sont pas publiées sur Internet |
| **Disponibilité** | Les déploiements ne dépendent ni de Docker Hub ni de ses **limites de téléchargement** |
| **Performance** | Téléchargements sur le réseau local ; **cache** des images publiques |
| **Contrôle** | Droits par équipe, rétention, scan, signature, audit |
| **Distribution** | Swarm et Kubernetes ne savent déployer que des images disponibles dans un registry ([partie 1, chapitre 10](../01_Base/10_IntroductionADockerSwarm.md)) |

```
                   ┌──────────────────────── manager1 ────────────────────────┐
  worker1 ─────►   │  registry:3  :5000   (TLS + htpasswd)  images de l'équipe│
  (CI, push)       │  zot         :5002   (droits par dépôt, jetons)          │
  worker2 ─────►   │  registry:3  :5003   (cache de Docker Hub)               │
  (serveur, pull)  └──────────────────────────────────────────────────────────┘
```

---

## 3.1. Mise en place d'un registry privé

### 3.1.1. Le registry officiel (`registry:3`, anciennement `registry:2`)

#### Une ou deux versions ?

Le registry officiel est le projet **Distribution** (CNCF), publié sur Docker Hub sous le nom `registry`.

| Image | Version | État |
|---|---|---|
| `registry:3` | Distribution 3.x (3.1.2 au moment de la rédaction) | **Maintenue** |
| `registry:2` | Distribution 2.8.3, construite en **octobre 2023** | Plus mise à jour |

```bash
docker run --rm registry:3 --version
docker run --rm registry:2 --version
```

```
registry github.com/distribution/distribution/v3 3.1.2
registry github.com/docker/distribution 2.8.3
```

**Ce qui a changé avec `registry:3`** (pour qui connaît `registry:2`) :

| | `registry:2` | `registry:3` |
|---|---|---|
| Fichier de configuration | `/etc/docker/registry/config.yml` | `/etc/distribution/config.yml` |
| Suppression (`storage.delete`) | Désactivée par défaut | **Activée** dans la configuration de l'image |
| Journalisation par défaut | `info` | `debug`, `environment: development` |
| `garbage-collect --delete-untagged` avec des index OCI | **Corrompt** les autres images (partie 2, chapitre 2) | Fonctionne correctement |
| Pilotes de stockage | Dont `oss`, `swift` | Retirés (restent `filesystem`, `s3`, `azure`, `gcs`, `inmemory`) |

> 📌 **À retenir** : utilisez `registry:3`. De très nombreux tutoriels et fichiers existants utilisent encore `registry:2` : ils fonctionnent, mais avec une version plus maintenue. Pensez à adapter le chemin du fichier de configuration.

#### Le minimum

```bash
docker run -d --name registry --restart unless-stopped -p 5000:5000 \
  -v registry-data:/var/lib/registry registry:3
curl -s localhost:5000/v2/_catalog
```

```
{"repositories":[]}
```

Ce registry **fonctionne**, mais en HTTP, sans authentification : à réserver à des essais locaux.

#### Utiliser un registry depuis une autre machine

Depuis `worker1`, le nom de l'image commence par l'adresse du registry (partie 1, chapitre 6) :

```bash
docker tag alpine:3.22 manager1:5000/outils/alpine:3.22
docker push manager1:5000/outils/alpine:3.22
```

```
failed to do request: Head "https://manager1:5000/v2/outils/alpine/blobs/sha256:c83674e1…": http: server gave HTTP response to HTTPS client
```

Docker exige **HTTPS** pour tout registry… sauf ceux déclarés non sécurisés :

```bash
docker info 2>/dev/null | grep -A3 'Insecure Registries'
```

```
 Insecure Registries:
  127.0.0.0/8
  ::1/128
```

C'est pourquoi `localhost:5000` fonctionne sans TLS (partie 2, chapitre 2) : la boucle locale est **implicitement** autorisée. Pour une autre machine, on peut ajouter le registry à `insecure-registries` (`daemon.json`, puis `systemctl reload docker`) :

```json
{ "insecure-registries": ["manager1:5000"] }
```

```
 Insecure Registries:
  manager1:5000
  127.0.0.0/8
  ::1/128
manager1:5000/outils/alpine:3.22
```

> ⚠️ `insecure-registries` envoie les images, **et les mots de passe** de `docker login`, en clair sur le réseau. À réserver à un laboratoire. La solution est TLS ([3.1.3](#313-configuration-tls)).

#### La configuration

Le registry se configure par un fichier YAML, et chaque clé peut être remplacée par une **variable d'environnement** : `REGISTRY_` + chemin de la clé en majuscules, séparé par `_`.

| Clé du fichier | Variable d'environnement |
|---|---|
| `http.tls.certificate` | `REGISTRY_HTTP_TLS_CERTIFICATE` |
| `storage.delete.enabled` | `REGISTRY_STORAGE_DELETE_ENABLED` |
| `auth.htpasswd.path` | `REGISTRY_AUTH_HTPASSWD_PATH` |
| `proxy.remoteurl` | `REGISTRY_PROXY_REMOTEURL` |

Configuration de l'image (`docker run --rm --entrypoint cat registry:3 /etc/distribution/config.yml`) :

```yaml
version: 0.1
log:
  level: debug
  fields:
    service: registry
    environment: development
storage:
    delete:
      enabled: true
    cache:
        blobdescriptor: inmemory
    filesystem:
        rootdirectory: /var/lib/registry
    tag:
      concurrencylimit: 5
http:
    addr: :5000
    debug:
        addr: :5001
        prometheus:
            enabled: true
            path: /metrics
health:
  storagedriver:
    enabled: true
    interval: 10s
    threshold: 3
```

Pour la production, on écrit un fichier complet, versionné, et on décrit le registry en **Compose** :

```yaml
# ~/demos/avance/03/registry/config.yml
version: 0.1
log:
  level: info                          # Pas de debug en production
  formatter: text
storage:
  filesystem:
    rootdirectory: /var/lib/registry
  delete:
    enabled: true                      # Nécessaire pour nettoyer (partie 2, chapitre 2)
  maintenance:
    uploadpurging:                     # Purge des envois interrompus
      enabled: true
      age: 168h
      interval: 24h
      dryrun: false
http:
  addr: :5000
  tls:
    certificate: /certs/registry.crt
    key: /certs/registry.key
  debug:
    addr: :5001                        # Santé et métriques : à ne PAS exposer
    prometheus:
      enabled: true
      path: /metrics
auth:
  htpasswd:
    realm: Registry de formation
    path: /auth/htpasswd
health:
  storagedriver:
    enabled: true
    interval: 10s
    threshold: 3
```

```yaml
# ~/demos/avance/03/registry/compose.yaml
services:
  registry:
    image: registry:3
    restart: unless-stopped
    ports:
      - "5000:5000"
      - "127.0.0.1:5001:5001"          # Supervision, en local seulement
    volumes:
      - ./config.yml:/etc/distribution/config.yml:ro
      - ./certs:/certs:ro
      - ./auth:/auth:ro
      - registry-data:/var/lib/registry
volumes:
  registry-data:
    name: registry-data
```

> 💡 Au démarrage, le registry avertit : `No HTTP secret provided - generated random secret. This may cause problems with uploads if multiple registries are behind a load-balancer`. Pour **plusieurs** instances derrière un répartiteur de charge (même stockage), fixez le même secret partout : `http.secret` ou `REGISTRY_HTTP_SECRET`. Une instance seule peut l'ignorer.

> ⚠️ Le registry **refuse de démarrer** sur une configuration incomplète, avec une trace de plantage. Exemple : sans `dryrun` dans `uploadpurging` : `panic: Unable to parse upload purge configuration: dryrun missing`. Lisez la première ligne de `docker compose logs registry`.

#### L'API et la supervision

Le registry expose l'**API OCI Distribution** (`/v2/…`) :

| Requête | Résultat |
|---|---|
| `GET /v2/` | `200` si le registry répond (et si l'on est authentifié) |
| `GET /v2/_catalog?n=100` | Liste des dépôts, **paginée** (en-tête `Link: …; rel="next"`) |
| `GET /v2/<dépôt>/tags/list` | Tags d'un dépôt |
| `GET`/`HEAD /v2/<dépôt>/manifests/<tag ou digest>` | Manifeste ; digest dans `Docker-Content-Digest` |
| `DELETE /v2/<dépôt>/manifests/<digest>` | Suppression (si activée) |

```bash
curl -s --cacert certs/ca.crt -u alice:… "https://manager1:5000/v2/_catalog?n=1"
curl -si --cacert certs/ca.crt -u alice:… "https://manager1:5000/v2/_catalog?n=1" | grep -i '^link'
curl -s --cacert certs/ca.crt -u alice:… https://manager1:5000/v2/outils/alpine/tags/list
curl -s localhost:5001/debug/health                      # Port de supervision
curl -s localhost:5001/metrics | grep '^registry_' | head -3
```

```
{"repositories":["equipe/web"]}
link: </v2/_catalog?last=equipe%2Fweb&n=1>; rel="next"
{"name":"outils/alpine","tags":["3.22"]}
{}
registry_http_in_flight_requests{handler="base"} 0
registry_http_in_flight_requests{handler="blob"} 0
registry_http_in_flight_requests{handler="blob_upload"} 0
```

`/debug/health` renvoie `{}` (code 200) quand tout va bien, et la liste des contrôles en échec sinon. `/metrics` est au format Prometheus (partie 2, chapitre 9).

#### Le registry comme cache de Docker Hub

Configuré avec `proxy.remoteurl`, le registry devient un **cache en lecture seule** (*pull-through cache*) : il télécharge une image depuis Docker Hub à la première demande, puis la sert localement.

```bash
docker run -d --name cache-hub -p 5003:5000 -v cache-hub:/var/lib/registry \
  -v ~/demos/avance/03/certs:/certs:ro \
  -e REGISTRY_HTTP_TLS_CERTIFICATE=/certs/registry.crt -e REGISTRY_HTTP_TLS_KEY=/certs/registry.key \
  -e REGISTRY_PROXY_REMOTEURL=https://registry-1.docker.io \
  registry:3
```

```
level=info msg="Registry configured as a proxy cache to https://registry-1.docker.io"
```

Côté clients, `daemon.json` :

```json
{ "registry-mirrors": ["https://manager1:5003"] }
```

```bash
docker pull alpine:3.18                       # Nom normal : Docker passe par le miroir
curl -s https://manager1:5003/v2/_catalog
```

```
{"repositories":["library/alpine"]}
```

| Propriété | Conséquence |
|---|---|
| Les miroirs ne servent **que Docker Hub** | `ghcr.io/…`, `quay.io/…` ne passent pas par `registry-mirrors` |
| Cache en **lecture seule** | `docker push` vers le cache : `unauthorized` |
| Un miroir défaillant est **ignoré en silence** | Docker passe à Docker Hub (`trying next host` dans `journalctl -u docker`) ; aucun message pour l'utilisateur |
| Identifiants Docker Hub côté cache | `proxy.username` / `proxy.password` : le cache télécharge avec un compte, sous ses limites (plus élevées) |

> ⚠️ **Piège rencontré sur le laboratoire (Docker 29.9, stockage containerd)** : pour un **miroir**, la CA déposée dans `/etc/docker/certs.d/manager1:5003/` n'est **pas** prise en compte. Le miroir échoue (`tls: failed to verify certificate: x509: certificate signed by unknown authority` dans les logs du daemon) et Docker télécharge **directement** depuis Docker Hub, sans erreur visible. Il a fallu ajouter la CA au **magasin du système** (`/usr/local/share/ca-certificates/` + `update-ca-certificates`) puis **redémarrer** Docker. Vérifiez toujours qu'un miroir est réellement utilisé : son catalogue doit se remplir.

> 💡 Les VM du laboratoire utilisent `mirror.gcr.io`, un cache public de Docker Hub opéré par Google, dont le certificat est signé par une autorité reconnue : aucun réglage de CA n'est nécessaire.

### 3.1.2. Solutions alternatives (Harbor, GitLab Registry, Zot…)

`registry:3` fait une chose : stocker et servir des images. Il n'a pas d'interface web, de droits par dépôt, de rétention automatique, de scan ni de réplication.

| Solution | Type | Points forts | Contraintes |
|---|---|---|---|
| **`registry:3`** (Distribution) | Libre, CNCF | Simple, léger, référence de l'API | Pas d'interface, droits « tout ou rien », nettoyage manuel |
| **Harbor** | Libre, CNCF (gradué) | Projets, rôles (RBAC), **robot accounts**, quotas, rétention, **scan Trivy** intégré, signatures, **réplication** entre sites, cache de registries publics, LDAP/OIDC | Lourd : une dizaine de conteneurs, 4 Go de mémoire au moins |
| **GitLab Container Registry** | Intégré à GitLab | Un registry par projet, droits du projet, **CI_JOB_TOKEN**, *deploy tokens*, politiques de nettoyage | Lié à GitLab |
| **Zot** | Libre, CNCF | Un seul binaire, OCI natif, **droits par dépôt**, clés d'API, interface web, recherche, scan, synchronisation | Écosystème plus jeune |
| **Nexus Repository**, **JFrog Artifactory** | Commerciaux (version libre limitée pour Nexus) | Dépôt universel (Maven, npm, PyPI, Docker…) | Licence, ressources |
| **Gitea / Forgejo** | Libres | Registry de paquets intégré à la forge | Fonctions plus limitées |
| **ECR** (AWS), **ACR** (Azure), **Artifact Registry** (Google), **GHCR** (GitHub) | Services gérés | Aucune exploitation, intégration IAM du fournisseur | Coût, dépendance au fournisseur |

```
Besoin ?
 ├─ Un registry pour un laboratoire, une CI simple, un cache  ────────────►  registry:3
 ├─ Droits par équipe, légèreté, sans base de données          ────────────►  Zot
 ├─ Plateforme d'entreprise : projets, scan, rétention, réplication ───────►  Harbor
 ├─ Le code est déjà dans GitLab / GitHub                      ────────────►  GitLab Registry / GHCR
 └─ Pas d'exploitation, cloud public                           ────────────►  ECR, ACR, Artifact Registry
```

> 💡 Toutes ces solutions implémentent la même **API OCI Distribution** : `docker login`, `push`, `pull` fonctionnent à l'identique. Changer de registry revient à changer le préfixe du nom des images.

### 3.1.3. Configuration TLS

#### Le certificat du registry

Le certificat doit couvrir **tous les noms** par lesquels les clients joignent le registry (`subjectAltName`). Avec une CA interne (sur un poste d'administration ; ici `manager1`) :

```bash
cd ~/demos/avance/03 && ./generer-certificats.sh
```

```bash
# Extrait du script
openssl genrsa -out ca.key 4096
openssl req -new -x509 -days 365 -key ca.key -sha256 -subj "/CN=Formation Registry CA" -out ca.crt
openssl genrsa -out registry.key 4096
openssl req -new -key registry.key -subj "/CN=manager1" -out registry.csr
printf 'subjectAltName = DNS:manager1,IP:192.168.56.111\nextendedKeyUsage = serverAuth\n' > ext.cnf
openssl x509 -req -days 365 -sha256 -in registry.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out registry.crt -extfile ext.cnf
```

```bash
openssl x509 -in certs/registry.crt -noout -subject -issuer -ext subjectAltName
```

```
subject=CN=manager1
issuer=CN=Formation Registry CA
X509v3 Subject Alternative Name:
    DNS:manager1, IP Address:192.168.56.111
```

Côté registry, deux variables (ou la section `http.tls` du fichier) :

```bash
-e REGISTRY_HTTP_TLS_CERTIFICATE=/certs/registry.crt -e REGISTRY_HTTP_TLS_KEY=/certs/registry.key
```

```
level=info msg="restricting TLS version to tls1.2 or higher"
level=info msg="listening on [::]:5000, tls"
```

#### Faire confiance à la CA côté client

Depuis `worker1`, avant toute configuration :

```
tls: failed to verify certificate: x509: certificate signed by unknown authority
```

| Méthode | Mise en œuvre | Portée | Redémarrage de Docker |
|---|---|---|---|
| **`certs.d`** (recommandée) | `/etc/docker/certs.d/<hôte>:<port>/ca.crt` | Docker seulement, **ce** registry seulement | Non |
| Magasin du système | `/usr/local/share/ca-certificates/*.crt` + `update-ca-certificates` (Debian) | Tout le système (curl, apt…) et tous les registries | **Oui** |
| Certificat d'une autorité publique | Let's Encrypt, autorité commerciale | Aucun réglage client | — |

```bash
# Sur worker1
sudo mkdir -p /etc/docker/certs.d/manager1:5000
sudo cp ca.crt /etc/docker/certs.d/manager1:5000/ca.crt
docker push manager1:5000/outils/alpine:3.22
```

Le `push` passe la vérification TLS… et se heurte maintenant à l'authentification ([3.2.1](#321-authentification-basique-htpasswd)).

| Fichier dans `/etc/docker/certs.d/<hôte>:<port>/` | Rôle |
|---|---|
| `ca.crt` | CA qui a signé le certificat du registry |
| `client.cert` + `client.key` | Certificat **client**, si le registry exige le TLS mutuel (`http.tls.clientcas`) |

> ⚠️ Le nom du répertoire doit correspondre **exactement** à ce qu'on écrit dans le nom de l'image : `manager1:5000` et `192.168.56.111:5000` sont deux registries différents pour Docker. Pour le port 443, on omet le port (`certs.d/registry.exemple.fr/`).

> 💡 Sur **Docker Desktop**, les CA s'ajoutent au magasin du système d'exploitation hôte (trousseau macOS, magasin Windows), puis on redémarre Docker Desktop.

#### TLS en production

| Option | Quand |
|---|---|
| **Reverse proxy** (Traefik, nginx, Caddy) devant le registry, qui gère TLS et les certificats Let's Encrypt | Registry exposé sous un vrai nom de domaine (partie 2, chapitre 7) |
| Certificat de la **PKI** de l'entreprise, CA déjà déployée sur les postes | Réseau interne |
| `http.tls.letsencrypt` du registry | Registry seul, joignable depuis Internet sur le port 443 |

> ⚠️ Derrière un reverse proxy, autorisez des **corps de requête volumineux** (couches de plusieurs centaines de Mo : `client_max_body_size 0;` pour nginx), désactivez la mise en tampon des envois (`proxy_request_buffering off;`) et transmettez l'en-tête `X-Forwarded-Proto` : sinon les `push` échouent de manière intermittente.

---

## 3.2. Authentification au registry

### 3.2.1. Authentification basique (htpasswd)

`registry:3` accepte trois modes d'authentification :

| Mode | Principe | Usage |
|---|---|---|
| `htpasswd` | Fichier d'utilisateurs et de mots de passe (bcrypt) ; authentification HTTP *Basic* | Petites équipes, CI |
| `token` | Un **serveur de jetons** externe (Docker Hub, Harbor, GitLab le font) délivre des jetons JWT limités à des dépôts et des actions | Droits fins |
| `silly` | Accepte tout en-tête `Authorization` | Tests uniquement |

#### Créer le fichier

Le registry n'accepte que le hachage **bcrypt** (`-B`). L'outil `htpasswd` n'est plus fourni dans l'image du registry : on utilise celle d'Apache.

```bash
mkdir -p auth
docker run --rm --entrypoint htpasswd httpd:2.4 -Bbn alice 'Alice-Registry-2026' > auth/htpasswd
docker run --rm --entrypoint htpasswd httpd:2.4 -Bbn ci 'Ci-Registry-2026' >> auth/htpasswd
cat auth/htpasswd
```

```
alice:$2y$05$X656WraxSyQTkzM/MutdK.0Qb6IGhARUB/myCrT1Lm9CzdIqiSTlC

ci:$2y$05$UQWzZvmTaltAA/ltpOnJHeku29q.GKFpvJaCeXI7BsgXMhKiZQV5W
```

> 💡 `-n` écrit le résultat sur la sortie standard, suivi d'une ligne vide (sans conséquence). `-b` lit le mot de passe sur la ligne de commande : pratique en script, mais il reste dans l'historique du shell ; en interactif, omettez `-b` pour le saisir.

#### Activer l'authentification

```bash
docker run -d --name registry --restart unless-stopped -p 5000:5000 \
  -v registry-data:/var/lib/registry \
  -v ~/demos/avance/03/certs:/certs:ro -v ~/demos/avance/03/auth:/auth:ro \
  -e REGISTRY_HTTP_TLS_CERTIFICATE=/certs/registry.crt \
  -e REGISTRY_HTTP_TLS_KEY=/certs/registry.key \
  -e REGISTRY_AUTH=htpasswd \
  -e REGISTRY_AUTH_HTPASSWD_REALM="Registry de formation" \
  -e REGISTRY_AUTH_HTPASSWD_PATH=/auth/htpasswd \
  registry:3
```

```bash
curl -si --cacert certs/ca.crt https://manager1:5000/v2/ | grep -iE '^HTTP|www-authenticate'
curl -s --cacert certs/ca.crt -u alice:Alice-Registry-2026 https://manager1:5000/v2/_catalog
```

```
HTTP/2 401
www-authenticate: Basic realm="Registry de formation"
{"repositories":[]}
```

Le `401` avec l'en-tête `WWW-Authenticate` indique au client **comment** s'authentifier. C'est ce que lit `docker login`.

> ⚠️ **L'authentification sans TLS n'a pas de sens** : le mot de passe circule en clair (encodé en base64 dans **chaque** requête). Le registry ne l'empêche pas : `registry:3` démarre avec `htpasswd` en HTTP simple, sans le moindre avertissement. C'est à vous de garantir le TLS, sur le registry ou sur le reverse proxy placé devant.

> 💡 Le fichier est relu automatiquement quand il change : ajouter ou supprimer un utilisateur ne nécessite pas de redémarrer le registry.

**Limite** : avec `htpasswd`, tout utilisateur authentifié a **tous les droits** (lire, écrire, supprimer) sur **tous** les dépôts. Pour des droits fins : [3.2.4](#324-gestion-des-droits-et-des-tokens).

### 3.2.2. `docker login` et stockage des identifiants

```bash
# Sur worker1
docker push manager1:5000/outils/alpine:3.22
echo mauvais | docker login manager1:5000 -u alice --password-stdin
echo 'Alice-Registry-2026' | docker login manager1:5000 -u alice --password-stdin
```

```
push access denied, repository does not exist or may require authorization: authorization failed: no basic auth credentials
Error response from daemon: login attempt to https://manager1:5000/v2/ failed with status: 401 Unauthorized
Login Succeeded

WARNING! Your credentials are stored unencrypted in '/home/vagrant/.docker/config.json'.
Configure a credential helper to remove this warning. See
https://docs.docker.com/go/credential-store/
```

> 💡 `--password-stdin` évite que le mot de passe apparaisse dans l'historique du shell et dans la liste des processus (`ps`). `-p motdepasse` provoque d'ailleurs un avertissement.

#### Où sont les identifiants ?

```bash
cat ~/.docker/config.json
jq -r '.auths["manager1:5000"].auth' ~/.docker/config.json | base64 -d
```

```json
{
	"auths": {
		"manager1:5000": {
			"auth": "YWxpY2U6QWxpY2UtUmVnaXN0cnktMjAyNg=="
		}
	}
}
```

```
alice:Alice-Registry-2026
```

Le mot de passe est simplement **encodé** en base64, pas chiffré. Quiconque lit ce fichier (sauvegarde, copie de répertoire personnel, image construite avec `COPY . .` depuis le répertoire personnel, conteneur qui monte `~`) obtient le mot de passe.

| Commande | Effet |
|---|---|
| `docker login <registry>` | Vérifie les identifiants (`GET /v2/`) et les enregistre |
| `docker logout <registry>` | Supprime les identifiants enregistrés |
| `docker login` (sans argument) | Docker Hub |
| `DOCKER_CONFIG=/chemin docker login …` | Utilise un autre répertoire de configuration (CI : un répertoire par job) |

```bash
docker logout manager1:5000
docker pull manager1:5000/outils/alpine:3.22
```

```
Removing login credentials for manager1:5000
Error response from daemon: failed to resolve reference "manager1:5000/outils/alpine:3.22": pull access denied, repository does not exist or may require authorization: authorization failed: no basic auth credentials
```

> ⚠️ Les identifiants sont ceux de l'**utilisateur** qui lance `docker` (`~/.docker/config.json`), pas du daemon. `sudo docker pull` utilise ceux de **root** (`/root/.docker/config.json`) : un `docker login` fait sans `sudo` ne sert pas à un `sudo docker pull`.

#### Identifiants et Swarm

Les nœuds d'un cluster Swarm téléchargent eux-mêmes les images : ils n'ont **pas** les identifiants du manager. `--with-registry-auth` transmet aux nœuds, avec la tâche, les identifiants de la session qui crée le service :

```bash
docker service create --name sans-auth --replicas 2 --constraint node.hostname==worker1 manager1:5000/equipe/web:1.0
docker service create --name avec-auth --replicas 2 --constraint node.hostname==worker1 --with-registry-auth manager1:5000/equipe/web:1.0
```

```
worker1 Rejected 1 second ago "failed to resolve reference "manager1:5000/equipe/web:1.0": pull access denied, repository does not exist or may require authorization: authorization failed: no basic auth credentials"
worker1 Running 9 seconds ago
```

Même option pour `docker service update` et `docker stack deploy` (partie 2, chapitre 6).

### 3.2.3. Credential helpers

Un **credential helper** est un petit programme (`docker-credential-<nom>`) auquel Docker délègue le stockage des identifiants dans un coffre **chiffré**.

| Helper | Coffre | Plateforme |
|---|---|---|
| `osxkeychain` | Trousseau macOS | macOS (installé avec Docker Desktop) |
| `wincred` | Gestionnaire d'identifiants Windows | Windows (installé avec Docker Desktop) |
| `secretservice` | GNOME Keyring, KWallet (D-Bus) | Linux **avec** session graphique |
| `pass` | Gestionnaire `pass`, chiffré par **GPG** | Linux, y compris serveur sans interface |
| `ecr-login`, `gcloud`, `acr-env` | Jetons temporaires du fournisseur de cloud | Registries ECR, Artifact Registry, ACR |

#### Mise en place de `pass` sur un serveur

```bash
sudo apt-get install -y pass gnupg
# Binaire officiel du helper (github.com/docker/docker-credential-helpers)
V=v0.9.10
sudo curl -fsSL -o /usr/local/bin/docker-credential-pass \
  https://github.com/docker/docker-credential-helpers/releases/download/$V/docker-credential-pass-$V.linux-amd64
sudo chmod +x /usr/local/bin/docker-credential-pass        # Laboratoire : sudo install -m 755 /usr/local/lib/docker-credential-pass /usr/local/bin/
docker-credential-pass version
```

```
docker-credential-pass (github.com/docker/docker-credential-helpers) v0.9.10
```

> 💡 Debian propose le paquet `golang-docker-credential-helpers`, mais en version 0.6.4 et avec des dépendances graphiques (`gnome-keyring`). Le binaire officiel est plus récent et autonome. Sur les VM du laboratoire, le provisionnement le télécharge dans `/usr/local/lib/` (hors du `PATH`) : `sudo install -m 755 /usr/local/lib/docker-credential-pass /usr/local/bin/`.

> ⚠️ **Détection automatique.** Sous Linux, si `docker-credential-pass` (ou `docker-credential-secretservice`) est dans le `PATH`, Docker l'utilise **par défaut**, même sans `credsStore` dans `config.json`. Tant que `pass` n'est pas initialisé, **tout** `docker login` échoue alors. Installer le helper, c'est s'engager à initialiser `pass` pour chaque utilisateur.
>
> ```
> error saving credentials: error storing credentials - err: exit status 1, out: `pass not initialized: exit status 1: Error: password store is empty. Try "pass init".`
> ```

```bash
# 1. Une clé GPG (ici sans phrase de passe, voir l'avertissement)
gpg --batch --passphrase '' --quick-generate-key "Docker worker1 <docker@worker1.lab>" default default 1y
# 2. Initialiser pass avec cette clé
pass init "$(gpg --list-keys --with-colons docker@worker1.lab | awk -F: '/^fpr/{print $10; exit}')"
# 3. Indiquer le helper à Docker (facultatif : un helper présent dans le PATH est détecté automatiquement)
jq '. + {"credsStore": "pass"}' ~/.docker/config.json > /tmp/c && mv /tmp/c ~/.docker/config.json
# 4. Se connecter
echo 'Alice-Registry-2026' | docker login manager1:5000 -u alice --password-stdin
cat ~/.docker/config.json
pass ls
```

```
Login Succeeded
{
	"auths": {
		"manager1:5000": {}
	},
	"credsStore": "pass"
}
Password Store
└── docker-credential-helpers
    └── bWFuYWdlcjE6NTAwMA==
        └── alice
```

- Plus d'avertissement « *stored unencrypted* ».
- `config.json` ne contient plus que le **nom** du registry.
- Le secret est dans `~/.password-store/…/alice.gpg`, **chiffré** par GPG (`bWFuYWdlcjE6NTAwMA==` est le nom du registry en base64).

```bash
docker-credential-pass list
echo manager1:5000 | docker-credential-pass get
```

```
{"manager1:5000":"alice"}
{"ServerURL":"manager1:5000","Username":"alice","Secret":"Alice-Registry-2026"}
```

Voilà le **protocole** des helpers : Docker appelle `docker-credential-<nom>` avec `store`, `get`, `erase` ou `list`, et échange du JSON sur l'entrée et la sortie standard.

> ⚠️ Une clé GPG **sans phrase de passe** protège le secret contre la lecture du fichier seul (sauvegarde, copie), pas contre un attaquant qui agit **sous le compte** de l'utilisateur (il exécute `docker-credential-pass get`). Sur un poste, protégez la clé par une phrase de passe (gardée en mémoire par `gpg-agent`) ; sur un serveur, préférez des **jetons** à durée et droits limités ([3.2.4](#324-gestion-des-droits-et-des-tokens)).

#### Un helper par registry

`credsStore` vaut pour tous les registries ; `credHelpers` choisit un helper **par registry** :

```json
{
  "credsStore": "pass",
  "credHelpers": {
    "123456789012.dkr.ecr.eu-west-3.amazonaws.com": "ecr-login",
    "europe-docker.pkg.dev": "gcloud"
  }
}
```

### 3.2.4. Gestion des droits et des tokens

#### Les besoins

| Acteur | Droits nécessaires |
|---|---|
| Développeur d'une équipe | Lire tout ; écrire dans les dépôts de **son** équipe |
| Pipeline de CI | Écrire dans les dépôts qu'il construit |
| Serveurs de production | **Lire** seulement |
| Administrateur du registry | Tout, y compris supprimer |

`registry:3` avec `htpasswd` ne sait pas faire cela : tout utilisateur authentifié a tous les droits. Il faut soit le mode `token` avec un serveur de jetons, soit un registry qui gère les droits : Harbor, GitLab, ou **Zot**, utilisé ici car léger.

#### Droits par dépôt avec Zot

```json
{
  "distSpecVersion": "1.1.1",
  "storage": { "rootDirectory": "/var/lib/registry", "gc": true },
  "http": {
    "address": "0.0.0.0",
    "port": "5000",
    "tls": { "cert": "/certs/registry.crt", "key": "/certs/registry.key" },
    "auth": {
      "htpasswd": { "path": "/etc/zot/htpasswd" },
      "apikey": true
    },
    "accessControl": {
      "repositories": {
        "**":          { "policies": [ { "users": ["ci"], "actions": ["read", "create", "update"] } ],
                         "defaultPolicy": ["read"] },
        "equipe-a/**": { "policies": [ { "users": ["alice"], "actions": ["read", "create", "update", "delete"] },
                                       { "users": ["ci"], "actions": ["read", "create", "update"] } ],
                         "defaultPolicy": ["read"] }
      },
      "adminPolicy": { "users": ["admin"], "actions": ["read", "create", "update", "delete"] }
    }
  },
  "log": { "level": "info" },
  "extensions": { "search": { "enable": true }, "ui": { "enable": true } }
}
```

| Élément | Signification |
|---|---|
| `repositories` | Motifs de dépôts (`**` : tous ; `equipe-a/**` : les dépôts de l'équipe A) ; le motif **le plus précis** s'applique |
| `policies` | Droits accordés à des utilisateurs (ou des groupes) |
| `defaultPolicy` | Droits de tout **utilisateur authentifié** qui n'est pas cité |
| `actions` | `read` (pull), `create` (nouveau tag), `update` (écraser un tag), `delete` |
| `adminPolicy` | Droits sur **tous** les dépôts |
| `anonymousPolicy` (non utilisée ici) | Droits des clients **non authentifiés** |

```bash
docker run -d --name zot -p 5002:5000 -v zot-data:/var/lib/registry \
  -v $PWD/config.json:/etc/zot/config.json:ro -v $PWD/htpasswd:/etc/zot/htpasswd:ro \
  -v ~/demos/avance/03/certs:/certs:ro ghcr.io/project-zot/zot-linux-amd64:v2.1.22
```

Essais depuis `worker2` :

```
alice → push equipe-a/web:1.0 : OK
alice → push equipe-b/web:1.0 : REFUSÉ (error from registry: requested access to the resource is denied)
lecteur → push equipe-a/web:1.1 : REFUSÉ (error from registry: requested access to the resource is denied)
ci → push equipe-b/web:1.0 : OK
ci → push outils/alpine:3.22 : OK
lecteur → pull : OK
anonyme → pull : pull access denied … no basic auth credentials
alice → DELETE equipe-a/web : 202
ci → DELETE equipe-b/web : 403
```

> 💡 Zot propose aussi une **interface web** (`https://manager1:5002`) avec recherche, détail des images et des vulnérabilités (si l'extension de scan est activée), et des **groupes** d'utilisateurs, ainsi que l'authentification LDAP et OpenID Connect.

#### Les jetons plutôt que les mots de passe

Un **jeton** (*token*) remplace le mot de passe d'un compte pour un usage précis :

| Propriété | Mot de passe | Jeton |
|---|---|---|
| Durée de vie | Illimitée | **Limitée** (expiration) |
| Révocation | Changer le mot de passe (casse tous les usages) | **Un** jeton, sans toucher aux autres |
| Traçabilité | Un compte, tous les usages confondus | Un jeton par usage (pipeline, serveur) |
| Exposition | Ouvre aussi l'interface, l'API, parfois l'annuaire | Limitée au registry |

Chaque plateforme a sa forme de jeton :

| Plateforme | Jeton | Droits |
|---|---|---|
| Docker Hub | *Personal Access Token* (PAT), *Organization Access Token* | `Read`, `Read & Write`, `Read, Write & Delete`, `Public Repo Read-only` |
| Harbor | **Robot account** (`robot$projet+nom`) | Par projet, par action, avec expiration |
| GitLab | `CI_JOB_TOKEN` (le temps d'un job), *deploy token* (`read_registry`, `write_registry`), jeton d'accès projet | Par projet |
| GitHub (GHCR) | `GITHUB_TOKEN` (le temps d'un workflow), PAT à portée `read:packages` / `write:packages` | Par paquet / dépôt |
| Zot | Clé d'API (`zak_…`) | Ceux de l'utilisateur |

Exemple avec Zot (`"apikey": true` dans la configuration) :

```bash
EXP=$(date -u -d '+30 days' +%Y-%m-%dT%H:%M:%SZ)
curl -s --cacert ca.crt -u ci:Ci-Zot-2026 -X POST https://manager1:5002/zot/auth/apikey \
  -H 'Content-Type: application/json' \
  -d "{\"label\":\"pipeline-ci\",\"scopes\":[\"equipe-b/**\"],\"expirationDate\":\"$EXP\"}"
```

```json
{"label":"pipeline-ci","apiKey":"zak_d8aa68b6…","uuid":"9ce6fdb4-b6a5-4e5e-b227-a4f4059cd99e","expirationDate":"2026-11-18T17:53:10Z","scopes":["equipe-b/**"]}
```

```bash
echo "$CLE" | docker login -u ci --password-stdin manager1:5002          # La clé remplace le mot de passe
docker push manager1:5002/equipe-b/outil:1
curl -s --cacert ca.crt -u ci:Ci-Zot-2026 -X DELETE "https://manager1:5002/zot/auth/apikey?id=$UUID"    # Révocation
echo "$CLE" | docker login -u ci --password-stdin manager1:5002
```

```
manager1:5002/equipe-b/outil:1
Error response from daemon: login attempt to https://manager1:5002/v2/ failed with status: 401 Unauthorized
```

> ⚠️ **Vérifiez ce que garantit un jeton.** Sur le laboratoire (Zot 2.1.22), le champ `scopes` de la clé n'a **pas** restreint l'accès : une clé créée pour `equipe-b/**` a pu pousser dans `outils/`. La clé avait les droits **de son utilisateur**. Moralité : un compte **dédié** par usage, avec les seuls droits nécessaires, et un jeton pour ce compte. Testez toujours un refus avant de faire confiance à une restriction.

#### Bonnes pratiques

| Pratique | Raison |
|---|---|
| Un compte (ou robot) **par usage** : CI, production, chaque équipe | Droits minimaux, révocation ciblée, traçabilité |
| Serveurs de production en **lecture seule** | Un serveur compromis ne peut pas remplacer une image |
| Jetons avec **expiration**, renouvelés automatiquement | Une fuite a une durée de vie limitée |
| Identifiants de CI dans les **secrets** du pipeline, injectés par `--password-stdin` | Jamais dans le dépôt, ni dans les logs |
| `docker logout` en fin de job, ou `DOCKER_CONFIG` temporaire | Pas d'identifiants qui traînent sur les runners |
| Tags **immuables** pour les versions publiées (Harbor, ECR, GitLab) | Même un compte autorisé ne peut pas remplacer `1.4.2` |
| Journaux d'accès du registry conservés | Savoir **qui** a poussé quoi |

---

## Résumé

- Le registry officiel est **`registry:3`** (Distribution 3.x) ; `registry:2` (2.8.3, 2023) n'est plus maintenu. Configuration par `/etc/distribution/config.yml` (anciennement `/etc/docker/registry/config.yml`) ou par variables `REGISTRY_…` ; décrivez-le en Compose, avec un volume. API `/v2/` (catalogue paginé, tags, manifestes), santé et métriques sur le port de débogage.
- Docker exige **HTTPS**, sauf pour `127.0.0.0/8` et les `insecure-registries` (à proscrire hors laboratoire). Un registry avec `proxy.remoteurl` sert de **cache** de Docker Hub (`registry-mirrors`) ; un miroir en échec est ignoré **en silence**.
- **TLS** : certificat couvrant tous les noms (`subjectAltName`) ; côté client, CA dans `/etc/docker/certs.d/<hôte>:<port>/ca.crt` (sans redémarrage) ou dans le magasin du système (avec redémarrage, nécessaire pour un miroir sur le laboratoire). En production : reverse proxy et certificats d'une autorité reconnue.
- **htpasswd** (bcrypt) : authentification simple, mais tous les droits pour tout utilisateur authentifié. Jamais sans TLS.
- `docker login` stocke les identifiants **encodés en base64** dans `~/.docker/config.json`. Un **credential helper** (`pass`, `secretservice`, `osxkeychain`, `wincred`, `ecr-login`…) les chiffre ; `credsStore` global, `credHelpers` par registry. Swarm : `--with-registry-auth`.
- **Droits** par dépôt et par action : Harbor, GitLab, Zot (ou le mode `token`). **Jetons** à durée limitée, un compte par usage, production en lecture seule ; vérifier qu'une restriction est réellement appliquée.

---

## Glossaire

| Terme | Définition |
|---|---|
| **API OCI Distribution** | Interface HTTP standard (`/v2/…`) commune à tous les registries |
| **bcrypt** | Algorithme de hachage de mots de passe, seul accepté par l'authentification htpasswd du registry |
| **`certs.d`** | Répertoire `/etc/docker/certs.d/<hôte>:<port>/` contenant la CA (et éventuellement le certificat client) d'un registry |
| **Credential helper** | Programme `docker-credential-<nom>` auquel Docker délègue le stockage chiffré des identifiants |
| **Distribution** | Projet open source (CNCF) du registry officiel, publié sous l'image `registry` |
| **Harbor** | Registry d'entreprise (CNCF) : projets, rôles, robots, scan, rétention, réplication |
| **htpasswd** | Fichier d'utilisateurs et de mots de passe hachés, issu d'Apache |
| **Insecure registry** | Registry auquel Docker accepte de parler en HTTP ou avec un certificat non vérifié |
| **Jeton** (*token*) | Secret à usage limité (durée, droits) qui remplace un mot de passe |
| **Pull-through cache** | Registry qui télécharge à la demande les images d'un registry amont et les conserve |
| **Robot account** | Compte technique (Harbor) destiné aux automatisations |
| **Zot** | Registry OCI léger (CNCF) avec droits par dépôt et clés d'API |

---

## Travaux pratiques

> Prérequis : les trois VM ; `manager1` héberge les registries, `worker1` et `worker2` sont les clients. Fichiers dans `~/demos/avance/03/` sur `manager1`. Images `registry:3`, `httpd:2.4` et Zot, ainsi que `pass` et `docker-credential-pass`, préparés par le provisionnement. Le TP 5 nécessite un accès Internet (Docker Hub).
>
> Solutions : [Exercices/03_RegistryPrive.md](Exercices/03_RegistryPrive.md)

### TP 1 — Premier registry et accès non sécurisé

1. Comparez les versions de `registry:2` et `registry:3`. Où se trouve le fichier de configuration de `registry:3` ? La suppression est-elle activée ?
2. Lancez un registry `registry:3` sans TLS sur `manager1` (port 5000, volume `registry-data`). Depuis `worker1`, poussez `alpine:3.22` sous le nom `manager1:5000/outils/alpine:3.22`. Quel message obtenez-vous ? Pourquoi `localhost:5000` fonctionnait-il au chapitre 2 ?
3. Autorisez ce registry comme non sécurisé sur `worker1`, poussez, puis revenez à la configuration initiale. Quel est le risque ?
4. Supprimez le registry et son volume.

### TP 2 — TLS

1. Avec `~/demos/avance/03/generer-certificats.sh`, créez la CA et le certificat de `manager1`. Vérifiez les noms couverts par le certificat.
2. Relancez le registry en HTTPS. Depuis `worker1`, tentez un `push`. Faites confiance à la CA **pour ce registry seulement**, sans redémarrer Docker, et recommencez.
3. Testez l'accès avec `curl` en HTTP, en HTTPS sans CA, puis avec la CA.

### TP 3 — Authentification htpasswd et `docker login`

1. Créez un fichier `htpasswd` avec les utilisateurs `alice` et `ci`. Relancez le registry avec TLS et authentification. Que renvoie `/v2/` sans identifiants ?
2. Depuis `worker1` : `push` sans connexion, connexion avec un mauvais mot de passe, puis avec le bon. Retrouvez le mot de passe dans les fichiers de `worker1`.
3. Déconnectez-vous ; un `pull` fonctionne-t-il encore ?
4. `ci` peut-il supprimer une image poussée par `alice` ? Pourquoi ?

### TP 4 — Credential helper

Sur `worker1` :

1. Créez une clé GPG, initialisez `pass`, configurez Docker pour utiliser `docker-credential-pass`.
2. Connectez-vous au registry. Que contient `config.json` ? Où est le mot de passe ? Est-il lisible ?
3. Appelez directement le helper (`list`, `get`). Que montre cette expérience sur les limites d'une clé sans phrase de passe ?
4. Déconnectez-vous et vérifiez que le secret a disparu.

### TP 5 — Registry en cache de Docker Hub

1. Lancez sur `manager1` (port 5003, TLS) un registry configuré en cache de `https://registry-1.docker.io`.
2. Configurez `worker2` pour l'utiliser comme miroir, faites confiance à la CA avec `certs.d`, téléchargez `alpine:3.20`. Le catalogue du cache contient-il l'image ? Que disent les logs du daemon de `worker2` ?
3. Corrigez pour que le miroir soit réellement utilisé. Vérifiez.
4. Peut-on pousser une image dans ce cache ?
5. Revenez à la configuration initiale de `worker2`.

### TP 6 — Droits par dépôt et jetons avec Zot

1. Créez les utilisateurs `admin`, `alice`, `ci`, `lecteur` et lancez Zot sur le port 5002 avec `~/demos/avance/03/zot/config.json`. Expliquez les règles de la configuration.
2. Depuis `worker2`, vérifiez les droits : `alice` dans `equipe-a/` et `equipe-b/`, `lecteur` en écriture, `ci` partout, un client anonyme en lecture.
3. Qui peut supprimer une image de `equipe-a/` ? de `equipe-b/` ?
4. Créez une clé d'API pour `ci`, limitée à `equipe-b/**`, valable 30 jours. Utilisez-la pour pousser une image. Peut-elle pousser hors de `equipe-b/` ? Révoquez-la.

### TP 7 — Registry de production et Swarm

1. Déployez le registry décrit par `~/demos/avance/03/registry/` (Compose, `config.yml`). Interrogez sa santé, ses métriques, et le catalogue paginé.
2. Créez un cluster Swarm `manager1` + `worker1`. Poussez une image dans le registry, puis créez un service contraint sur `worker1`, sans puis avec `--with-registry-auth`. Expliquez.
3. Démontez le cluster et le registry.

---

➡️ **Chapitre suivant** : [4. Patterns d'architecture pour applications conteneurisées](04_PatternsDArchitecture.md)
