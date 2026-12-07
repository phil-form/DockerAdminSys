# Chapitre 8 — Sécurité

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - appliquer le **principe du moindre privilège** : exécuter sans être *root*, retirer les *capabilities* inutiles, refuser `--privileged` et l'exposition du socket Docker ;
> - comprendre et ajuster les mécanismes du noyau qui protègent les conteneurs — **seccomp**, **AppArmor** (Debian/Ubuntu) et **SELinux** (RHEL/Rocky) ;
> - installer et utiliser **Docker rootless**, et connaître ses limites ;
> - rendre le système de fichiers d'un conteneur en **lecture seule** et gérer les écritures par **tmpfs** ;
> - gérer les **secrets** (Swarm, Compose) et les **configs**, et connaître leurs pièges (variables d'environnement) ;
> - déléguer les secrets à un **gestionnaire externe** (Vault) et comprendre le rôle d'un **HSM** (virtuel et physique) ;
> - **signer** et **vérifier** la provenance des images (Docker Content Trust, Cosign, SBOM et attestations) ;
> - **détecter** les actions suspectes en envoyant les journaux et événements Docker à un **SIEM/HIDS** (Wazuh) ;
> - **surveiller à l'exécution** ce que font les processus des conteneurs avec **Falco** (appels système, eBPF, règles) ;
> - **filtrer** le trafic applicatif avec un **WAF** (ModSecurity + CRS OWASP), en reverse proxy sur l'hôte ou en conteneur.

> 💡 Prérequis : partie 1, chapitres 1 (namespaces, cgroups, capabilities, seccomp, LSM), 2 (groupe `docker` = root) et 6 (images, `USER`, Dockerfile) ; partie 2, chapitres 2 (BuildKit, attestations, scan), 3 (registry) et 5-6 (cluster, services, stacks, secrets du Raft). Le laboratoire est le cluster de trois nœuds : `manager1` (manager), `worker1` et `worker2` (workers). Les fichiers sont dans `~/demos/avance/08/` sur chaque VM.

---

## Sommaire

- [8.1. Principe du moindre privilège](#81-principe-du-moindre-privilège)
  - [8.1.1. Exécuter en utilisateur non-root (`USER`)](#811-exécuter-en-utilisateur-non-root-user)
  - [8.1.2. Capabilities Linux (`--cap-drop`, `--cap-add`)](#812-capabilities-linux---cap-drop---cap-add)
  - [8.1.3. Éviter `--privileged` et l'exposition du socket Docker](#813-éviter---privileged-et-lexposition-du-socket-docker)
  - [8.1.4. Profils seccomp, AppArmor et SELinux](#814-profils-seccomp-apparmor-et-selinux)
- [8.2. Rootless Docker](#82-rootless-docker)
  - [8.2.1. Principe et user namespaces](#821-principe-et-user-namespaces)
  - [8.2.2. Installation et configuration](#822-installation-et-configuration)
  - [8.2.3. Limitations](#823-limitations)
- [8.3. Read-only filesystem](#83-read-only-filesystem)
  - [8.3.1. Option `--read-only`](#831-option---read-only)
  - [8.3.2. Utilisation de `tmpfs` pour les écritures temporaires](#832-utilisation-de-tmpfs-pour-les-écritures-temporaires)
- [8.4. Secrets](#84-secrets)
  - [8.4.1. Risques des variables d'environnement](#841-risques-des-variables-denvironnement)
  - [8.4.2. Docker secrets (Swarm)](#842-docker-secrets-swarm)
  - [8.4.3. Configs Swarm](#843-configs-swarm)
  - [8.4.4. Secrets dans Compose](#844-secrets-dans-compose)
  - [8.4.5. Gestionnaires de secrets externes et HSM (Vault, PKCS#11)](#845-gestionnaires-de-secrets-externes-et-hsm-vault-pkcs11)
- [8.5. Signature / provenance des images](#85-signature--provenance-des-images)
  - [8.5.1. Docker Content Trust](#851-docker-content-trust)
  - [8.5.2. Signature avec Cosign](#852-signature-avec-cosign)
  - [8.5.3. SBOM et attestations de provenance](#853-sbom-et-attestations-de-provenance)
- [8.6. Sécurité en exploitation : détection et pare-feu applicatif](#86-sécurité-en-exploitation--détection-et-pare-feu-applicatif)
  - [8.6.1. Détection : envoyer les journaux Docker à Wazuh (SIEM/HIDS)](#861-détection--envoyer-les-journaux-docker-à-wazuh-siemhids)
  - [8.6.2. Pare-feu applicatif (WAF) : ModSecurity + CRS](#862-pare-feu-applicatif-waf--modsecurity--crs)
  - [8.6.3. Détection à l'exécution : Falco](#863-détection-à-lexécution--falco)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## 8.1. Principe du moindre privilège

Le **principe du moindre privilège** (*least privilege*) est la règle de base de la sécurité : un processus ne doit disposer **que** des droits strictement nécessaires à sa tâche, et rien de plus. Un conteneur compromis par une faille de l'application ne doit pas devenir une porte ouverte sur l'hôte et le reste du cluster.

Or, par défaut, un conteneur part avec **beaucoup** de privilèges. Rappelez-vous (partie 1, chapitre 2) : appartenir au groupe `docker`, ou pouvoir lancer `docker run`, **équivaut à être root sur la machine**. La démonstration tient en une ligne :

```bash
# manager1 — un conteneur « anodin » écrit dans /etc de l'HÔTE
docker run --rm -v /etc:/hote alpine:3.22 sh -c 'echo "# ajouté par un conteneur" >> /hote/demo-root.txt'
ls -l /etc/demo-root.txt
```

```
-rw-r--r-- 1 root root 27 Oct 22 09:25 /etc/demo-root.txt
```

Le fichier appartient à **root** sur l'hôte : l'`uid 0` du conteneur **est** l'`uid 0` de l'hôte (sans *user namespace*, voir [8.2](#82-rootless-docker)). Le moindre privilège vise à réduire chacun de ces leviers : qui est l'utilisateur ([8.1.1](#811-exécuter-en-utilisateur-non-root-user)), ce qu'il a le droit de faire ([8.1.2](#812-capabilities-linux---cap-drop---cap-add)), ce qu'on lui interdit absolument ([8.1.3](#813-éviter---privileged-et-lexposition-du-socket-docker)) et quels appels système lui sont permis ([8.1.4](#814-profils-seccomp-apparmor-et-selinux)).

```
 Les couches de défense d'un conteneur (de la plus large à la plus fine)
 ┌─────────────────────────────────────────────────────────────┐
 │  Utilisateur        root ? non-root ? user namespace ?        │  8.1.1 / 8.2
 │  ┌───────────────────────────────────────────────────────┐  │
 │  │  Capabilities    14 par défaut → --cap-drop ALL         │  │  8.1.2
 │  │  ┌─────────────────────────────────────────────────┐  │  │
 │  │  │  seccomp       ~filtre les appels système        │  │  │  8.1.4
 │  │  │  AppArmor      docker-default (accès fichiers)    │  │  │  8.1.4
 │  │  │  no-new-privs  interdit l'escalade (setuid)       │  │  │  8.1.1
 │  │  │  read-only     système de fichiers figé           │  │  │  8.3
 │  │  └─────────────────────────────────────────────────┘  │  │
 │  └───────────────────────────────────────────────────────┘  │
 │  INTERDITS :  --privileged, montage du socket Docker          │  8.1.3
 └─────────────────────────────────────────────────────────────┘
```

> 📌 **À retenir** : la sécurité d'un conteneur est une **superposition** de défenses (*defense in depth*). Aucune n'est suffisante seule, mais `--privileged` ou le socket Docker **les contournent toutes d'un coup**.

### 8.1.1. Exécuter en utilisateur non-root (`USER`)

Par défaut, le processus principal d'un conteneur tourne en **root** (`uid 0`). C'est le cas de la plupart des images officielles, pour des raisons de commodité (installer des paquets, écrire partout). Vérifions :

```bash
# manager1 — nginx : le maître tourne en root
docker run -d --name r1 nginx:1.28-alpine
ps -o user,pid,cmd -C nginx | head -4
docker rm -f r1
```

```
USER         PID CMD
root        9585 nginx: master process nginx -g daemon off;
_rpc        9632 nginx: worker process
_rpc        9633 nginx: worker process
```

Le **maître** nginx est root (il lit la configuration, ouvre le port 80) ; seuls les **workers**, qui traitent les requêtes, abandonnent leurs privilèges pour l'utilisateur `nginx` (ici nommé `_rpc`, numéro 101, dans l'image Alpine). C'est déjà mieux que tout en root, mais le maître — donc la cible d'une faille de nginx — reste root.

#### Choisir l'utilisateur

Deux moyens de fixer l'utilisateur :

| Moyen | Où | Exemple |
|---|---|---|
| Instruction `USER` | Dans le **Dockerfile** (persiste dans l'image) | `USER 10001` |
| Option `--user` (`-u`) | À l'**exécution** (surcharge l'image) | `docker run --user 10001:10001 …` |

```bash
# manager1 — un UID numérique quelconque fonctionne, même absent de /etc/passwd
docker run --rm --user 4242 alpine:3.22 sh -c 'id; whoami; echo $HOME'
```

```
uid=4242 gid=0(root) groups=0(root)
whoami: unknown uid 4242
/
```

**Constat** : l'`uid 4242` n'existe pas dans l'image, donc `whoami` échoue et `$HOME` vaut `/`, mais le conteneur **tourne**. Le noyau ne travaille qu'avec des **numéros** ; le fichier `/etc/passwd` n'est qu'un agrément. Notez aussi que le **gid** reste `0` (root) si on ne précise que l'uid : préférez `--user 4242:4242`.

> 💡 Un **UID numérique haut** (par exemple `10001`), sans entrée dans `/etc/passwd`, est la pratique recommandée pour une image : Kubernetes peut vérifier `runAsNonRoot`, et aucun nom d'utilisateur n'est à gérer. Donnez à l'application un `$HOME` accessible si elle en a besoin (`ENV HOME=/app`).

#### Le piège : une application pensée pour root

Changer l'utilisateur ne suffit pas si l'application **écrit** dans des répertoires qui appartiennent à root :

```bash
# manager1 — nginx forcé en uid 1000 : il ne peut plus préparer ses caches
docker run --rm --user 1000 nginx:1.28-alpine 2>&1 | tail -3
```

```
nginx: [warn] the "user" directive makes sense only if the master process runs with super-user privileges, ignored in /etc/nginx/nginx.conf:2
2026/10/22 09:25:44 [emerg] 1#1: mkdir() "/var/cache/nginx/client_temp" failed (13: Permission denied)
nginx: [emerg] mkdir() "/var/cache/nginx/client_temp" failed (13: Permission denied)
```

Deux solutions : utiliser une image **déjà prévue** pour le non-root (`nginxinc/nginx-unprivileged`, les images `-nonroot` de *distroless*…), ou adapter l'image (créer l'utilisateur, lui donner les répertoires, rendre le reste en lecture seule — voir [8.3](#83-read-only-filesystem)). Un `Dockerfile` typique :

```dockerfile
# syntax=docker/dockerfile:1
FROM alpine:3.22
RUN adduser -D -u 10001 appuser          # utilisateur dédié, sans mot de passe
WORKDIR /app
COPY --chown=10001:10001 . .             # les fichiers appartiennent à l'utilisateur
USER 10001                               # tout ce qui suit s'exécute en non-root
ENTRYPOINT ["/app/serveur"]
```

> ⚠️ `USER` dans le Dockerfile fixe l'utilisateur par **défaut**, mais quiconque lance l'image peut le **surcharger** avec `--user 0` (root). `USER` protège contre un défaut de configuration, pas contre un opérateur malveillant. Les garde-fous réels sont côté exécution : `--user`, un orchestrateur qui impose `runAsNonRoot`, et les couches suivantes.

#### `no-new-privileges` : interdire l'escalade

Même en non-root, un binaire **setuid root** présent dans l'image (par exemple `su`, `sudo`, `ping` ancien) peut redonner les droits de root. L'option `--security-opt no-new-privileges` l'interdit définitivement :

```bash
# manager1 — un binaire setuid root redonne euid=0… sauf avec no-new-privileges
docker run --rm debian:bookworm-slim sh -c \
  'cp /usr/bin/id /usr/local/bin/id-suid; chmod u+s /usr/local/bin/id-suid; su nobody -s /bin/sh -c "id-suid"'
docker run --rm --security-opt no-new-privileges debian:bookworm-slim sh -c \
  'cp /usr/bin/id /usr/local/bin/id-suid; chmod u+s /usr/local/bin/id-suid; su nobody -s /bin/sh -c "id-suid"'
```

```
uid=65534(nobody) gid=65534(nogroup) euid=0(root) groups=65534(nogroup)
uid=65534(nobody) gid=65534(nogroup) groups=65534(nogroup)
```

**Constat** : sans l'option, `id-suid` obtient `euid=0(root)` grâce au bit setuid. Avec `no-new-privileges`, l'`euid` reste `nobody` : l'escalade est bloquée par le noyau (`NoNewPrivs: 1` dans `/proc/self/status`).

> 📌 **À retenir** : activez **`no-new-privileges`** par défaut. En Compose : `security_opt: ["no-new-privileges=true"]`. Combiné avec un utilisateur non-root et `--cap-drop ALL`, il ferme la voie d'escalade la plus courante.

### 8.1.2. Capabilities Linux (`--cap-drop`, `--cap-add`)

Sous Linux, les privilèges de root sont découpés en **capabilities** : des droits unitaires qu'on peut accorder ou retirer un par un (partie 1, chapitre 1). Un conteneur Docker ne reçoit **pas** toutes les capabilities, même en root : il en reçoit **14** par défaut.

```bash
# manager1 — les capabilities par défaut d'un conteneur
docker run --rm alpine:3.22 grep CapEff /proc/self/status
capsh --decode=00000000a80425fb        # (capsh vient du paquet libcap2-bin)
```

```
CapEff:	00000000a80425fb
0x00000000a80425fb=cap_chown,cap_dac_override,cap_fowner,cap_fsetid,cap_kill,cap_setgid,
cap_setuid,cap_setpcap,cap_net_bind_service,cap_net_raw,cap_sys_chroot,cap_mknod,
cap_audit_write,cap_setfcap
```

La plupart des applications n'ont besoin d'**aucune** de ces capabilities. La bonne pratique est de **tout retirer** puis de **rajouter** le strict nécessaire :

```bash
# manager1 — tout retirer : plus aucune capability
docker run --rm --cap-drop ALL alpine:3.22 grep CapEff /proc/self/status
docker run --rm --cap-drop ALL alpine:3.22 sh -c 'chown nobody /tmp; echo rc=$?'
```

```
CapEff:	0000000000000000
chown: /tmp: Operation not permitted
rc=1
```

Sans `CAP_CHOWN`, le `chown` échoue : c'est exactement le but. Inversement, une tâche d'administration réseau a besoin de `CAP_NET_ADMIN`, absente par défaut :

```bash
# manager1 — créer une interface réseau : refusé par défaut, autorisé avec NET_ADMIN
docker run --rm alpine:3.22 sh -c 'ip link add dummy0 type dummy; echo rc=$?'
docker run --rm --cap-add NET_ADMIN alpine:3.22 sh -c 'ip link add dummy0 type dummy && ip -br link show dummy0'
```

```
ip: RTNETLINK answers: Operation not permitted
rc=2
dummy0           DOWN           0a:d6:c5:d4:aa:51 <BROADCAST,NOARP>
```

#### Les capabilities les plus utiles

| Capability | Ce qu'elle autorise | Remarque |
|---|---|---|
| `CHOWN`, `FOWNER`, `DAC_OVERRIDE`, `FSETID` | Changer propriétaire et droits, ignorer les permissions | Souvent nécessaires aux images qui ajustent des fichiers au démarrage |
| `SETUID`, `SETGID` | Changer d'identité (abandon de privilèges) | Nécessaires à nginx, apache… qui passent root → non-root |
| `NET_BIND_SERVICE` | Écouter sur un port < 1024 | Utile si l'application tourne en **non-root** et doit ouvrir le port 80/443 |
| `NET_RAW` | Sockets bruts (anciennement nécessaire à `ping`) | Souvent retirable (voir ci-dessous) |
| `NET_ADMIN` | Configurer le réseau (interfaces, routes, pare-feu) | À n'accorder qu'aux conteneurs réseau (VPN, proxy) |
| `SYS_ADMIN` | « La capability fourre-tout » : montages, etc. | **Très puissante**, à éviter ; équivaut presque à `--privileged` |
| `SYS_TIME` | Changer l'horloge du noyau | Retirée par défaut : l'heure vient de l'hôte |
| `MKNOD` | Créer des fichiers de périphérique | Dans les 14 par défaut |

> 💡 **`ping` sans `NET_RAW`.** Historiquement, `ping` exigeait `CAP_NET_RAW`. Sur un noyau récent, `net.ipv4.ping_group_range` autorise les sockets ICMP « non privilégiés » pour tous les groupes : `ping` fonctionne donc **même avec `--cap-drop ALL`** ou `--cap-drop NET_RAW`. Ne concluez pas trop vite qu'une capability est indispensable : testez.

#### Exemple complet : nginx au plus juste

```bash
# manager1 — nginx avec AUCUNE capability : il n'arrive pas à préparer son cache
docker run -d --name n1 --cap-drop ALL nginx:1.28-alpine; sleep 1
docker logs n1 2>&1 | tail -1; docker rm -f n1
# Le minimum vital : CHOWN, SETUID, SETGID (ici le maître écoute en root, pas besoin de NET_BIND_SERVICE)
docker run -d --name n2 --cap-drop ALL \
  --cap-add CHOWN --cap-add SETUID --cap-add SETGID nginx:1.28-alpine; sleep 1
docker exec n2 wget -qO- localhost | grep -o '<title>.*</title>'; docker rm -f n2
```

```
nginx: [emerg] chown("/var/cache/nginx/client_temp", 101) failed (1: Operation not permitted)
<title>Welcome to nginx!</title>
```

**Conclusion** : partez de `--cap-drop ALL`, lancez, lisez l'erreur, rajoutez **une** capability, recommencez. En Compose et en Swarm : `cap_drop: [ALL]` et `cap_add: [CHOWN, SETUID, SETGID]` (ou `--cap-drop`/`--cap-add` sur `docker service create`).

### 8.1.3. Éviter `--privileged` et l'exposition du socket Docker

Deux raccourcis, souvent proposés sur Internet pour « faire marcher » un conteneur, **anéantissent** toute l'isolation. Il faut savoir précisément ce qu'ils font pour les refuser en connaissance de cause.

#### `--privileged` : l'isolation désactivée

```bash
# manager1 — ce qu'un conteneur --privileged obtient
docker run --rm --privileged alpine:3.22 sh -c \
  'grep CapEff /proc/self/status; cat /proc/self/attr/current; grep Seccomp: /proc/self/status; ls /dev | wc -l'
# pour comparaison, un conteneur normal
docker run --rm alpine:3.22 sh -c 'grep CapEff /proc/self/status; cat /proc/self/attr/current; ls /dev | wc -l'
```

```
CapEff:	000001ffffffffff          ← toutes les capabilities
unconfined                        ← AppArmor désactivé
Seccomp:	0                     ← seccomp désactivé
149                               ← tous les périphériques de l'hôte (/dev)

CapEff:	00000000a80425fb          ← 14 capabilities
docker-default (enforce)          ← AppArmor actif
15                                ← 15 entrées seulement dans /dev
```

Avec `--privileged`, le conteneur a **toutes** les capabilities, **aucun** filtre seccomp, AppArmor **désactivé**, et accès à **tous les périphériques** de l'hôte. Conséquence directe : il monte le disque de l'hôte et prend son contrôle complet.

```bash
# manager1 — monter le volume racine de l'hôte, puis exécuter un shell dans le contexte de l'hôte
docker run --rm --privileged --pid=host alpine:3.22 \
  nsenter -t 1 -m -u -n -i sh -c 'hostname; id; head -1 /etc/os-release'
```

```
manager1
uid=0(root) gid=0(root) groups=0(root),1(daemon),2(bin),3(sys),4(adm),6(disk)…
PRETTY_NAME="Debian GNU/Linux 13 (trixie)"
```

Le conteneur obtient un shell **root sur l'hôte `manager1`** : l'évasion est totale. `--privileged` n'est justifié que dans de rares cas (Docker-in-Docker de confiance, certains outils système) et **jamais** pour une application.

> 📌 **À retenir** : au lieu de `--privileged`, accordez le strict nécessaire : `--cap-add` pour une capability précise, `--device /dev/xxx` pour **un** périphérique, `--security-opt seccomp=profil.json` pour un appel système particulier. Si vous croyez avoir besoin de `--privileged`, vous avez presque toujours besoin de bien moins.

#### Le socket Docker : contrôle total, même en lecture seule

Monter `/var/run/docker.sock` dans un conteneur lui donne accès à l'**API du daemon**, qui tourne en root. Ce conteneur peut alors lancer **d'autres** conteneurs — privilégiés, montant l'hôte. Le `:ro` n'y change **rien** : l'API ne distingue pas lecture et écriture.

```bash
# manager1 — un conteneur « sans privilège », socket monté en LECTURE SEULE
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock:ro docker:29-cli sh -c '
  docker run -d -v /:/hote alpine:3.22 sleep 60 >/dev/null
  echo "conteneur montant / de l hôte lancé via le socket en :ro"
  docker ps --format "{{.Image}} {{.Command}}" | head -2'
```

```
conteneur montant / de l hôte lancé via le socket en :ro
alpine:3.22 "sleep 60"
docker:29-cli "docker-entrypoint.s…"
```

Le premier conteneur, pourtant lancé sans la moindre capability supplémentaire, a demandé au daemon d'en créer un second qui monte **tout le disque de l'hôte**. C'est le vecteur d'évasion le plus fréquent (il touche Portainer agent, les runners de CI, Traefik…).

| Besoin | Mauvaise réponse | Bonne réponse |
|---|---|---|
| Un outil lit la liste des conteneurs | Monter le socket (même `:ro`) | Un **proxy de socket** filtrant (`tecnativa/docker-socket-proxy`) qui n'expose que `GET /containers/json` |
| Un reverse proxy découvre les services | Socket dans le conteneur Traefik | Socket sur un **manager** uniquement, ou proxy filtrant (voir chapitre 7) |
| Un CI construit des images | Socket de l'hôte | **BuildKit** rootless, `docker:dind` isolé, ou buildx distant |

> ⚠️ Donner le socket Docker à un conteneur, c'est lui donner **root sur l'hôte** (et sur **tout le cluster** s'il s'agit d'un manager). Traitez tout conteneur qui a le socket comme un composant aussi sensible que le daemon lui-même.

### 8.1.4. Profils seccomp, AppArmor et SELinux

Au-delà des capabilities, deux mécanismes du noyau filtrent plus finement ce qu'un conteneur peut faire. Docker les active **par défaut**.

#### seccomp : filtrer les appels système

**seccomp** (*secure computing mode*) restreint les **appels système** (*syscalls*) qu'un processus peut faire. Le profil par défaut de Docker (`builtin`) autorise la grande majorité des ~450 appels mais en **bloque une quarantaine** jugés dangereux (modules du noyau, horloge, `reboot`, certains montages…).

```bash
# manager1 — créer un user namespace imbriqué est bloqué par le profil par défaut
docker run --rm alpine:3.22 sh -c 'unshare -U echo ok 2>&1; echo rc=$?'
docker run --rm --security-opt seccomp=unconfined alpine:3.22 sh -c 'unshare -U echo ok 2>&1; echo rc=$?'
```

```
unshare: unshare(0x10000000): Operation not permitted
rc=1
ok
rc=0
```

On peut fournir **son propre** profil, par exemple pour interdire précisément `chmod` :

```bash
# manager1 — profil qui autorise tout SAUF les appels de changement de droits
cat > no-chmod.json <<'JSON'
{"defaultAction":"SCMP_ACT_ALLOW",
 "syscalls":[{"names":["chmod","fchmod","fchmodat","fchmodat2"],"action":"SCMP_ACT_ERRNO"}]}
JSON
docker run --rm --security-opt seccomp=no-chmod.json alpine:3.22 sh -c 'chmod 777 /tmp; echo rc=$?'
```

```
chmod: /tmp: Operation not permitted
rc=1
```

> ⚠️ Ne lancez **jamais** `--security-opt seccomp=unconfined` pour « régler » un problème : vous retirez le filtre entièrement. Écrivez plutôt un profil dérivé du profil par défaut (téléchargeable depuis `moby/profiles`) en ajoutant le seul appel manquant.

**Ce qui a changé avec Docker 29** : le profil seccomp par défaut a été durci au fil des versions 29.4.x. Depuis Docker 29.4.2, il **bloque les sockets `AF_ALG`** et le multiplexeur `socketcall(2)` (utilisés par certaines techniques d'évasion) ; la version 29.4.3 a remplacé ce dernier blocage, qui cassait des programmes 32 bits, par une règle **AppArmor** ciblée, et corrige la mise à jour du profil AppArmor au redémarrage du daemon. Si un vieux programme 32 bits échoue, n'utilisez pas `seccomp=unconfined` : appliquez le profil `seccomp/v0.2.1` de `moby/profiles`.

#### AppArmor : contrôler l'accès aux ressources

**AppArmor** (sur Debian/Ubuntu) est un module de sécurité (*LSM*) qui restreint les **fichiers** et **ressources** qu'un processus peut toucher. Docker applique le profil **`docker-default`** à chaque conteneur :

```bash
# manager1 — le profil AppArmor appliqué à un conteneur
docker run --rm alpine:3.22 cat /proc/self/attr/current
docker run --rm --security-opt apparmor=unconfined alpine:3.22 cat /proc/self/attr/current
```

```
docker-default (enforce)
unconfined
```

Le profil `docker-default` interdit notamment l'écriture dans des parties sensibles de `/proc` et `/sys`, et le montage. On peut charger un profil **personnalisé** (`apparmor_parser -r mon-profil`) et l'appliquer avec `--security-opt apparmor=mon-profil`.

**Ce qui a changé avec Docker 29** : depuis la version 29.8.0, le daemon peut **configurer le modèle du profil AppArmor par défaut** des conteneurs (option de configuration dédiée) ; la version 29.4.0 corrige un bug où un conteneur privilégié perdait son profil AppArmor explicite.

#### SELinux : le contrôle d'accès obligatoire des distributions Red Hat

AppArmor est le *LSM* (module de sécurité Linux) des distributions **Debian/Ubuntu**. Sur la famille **Red Hat** (RHEL, Rocky, AlmaLinux, Fedora) — fréquente côté serveurs — le *LSM* par défaut est **SELinux** (*Security-Enhanced Linux*), en mode **enforcing**. But identique (un **contrôle d'accès obligatoire**, *MAC*, que même `root` dans le conteneur ne contourne pas), approche différente :

- **AppArmor** raisonne par **chemins** de fichiers, dans un profil unique (`docker-default`) appliqué à tous les conteneurs ;
- **SELinux** raisonne par **étiquettes** (*labels*) : chaque processus et chaque fichier porte un contexte `utilisateur:rôle:type:niveau`, et le noyau n'autorise un accès que si une **règle de type** le permet.

Docker (comme Podman) étiquette les processus des conteneurs avec le type **`container_t`** et ne leur donne accès qu'aux fichiers étiquetés **`container_file_t`**. Sur un hôte SELinux, le contexte se lit au même endroit que le profil AppArmor, mais il contient un **type** et une **catégorie MCS** unique :

```bash
# Sur un hôte RHEL/Rocky (SELinux enforcing) — à titre indicatif : le labo est sous Debian
getenforce
docker run --rm alpine:3.22 cat /proc/self/attr/current
```

```
Enforcing
system_u:system_r:container_t:s0:c123,c456      # type container_t + catégorie MCS unique
```

Deux conséquences **pratiques**, qui surprennent en passant de Debian à RHEL :

1. **Isolation entre conteneurs par MCS.** Chaque conteneur reçoit une **paire de catégories** (`c123,c456`) différente : même avec le type commun `container_t`, un conteneur ne peut pas lire les fichiers d'un autre, car leurs catégories diffèrent.
2. **Les *bind mounts* doivent être réétiquetés.** Un répertoire de l'hôte n'a pas le type `container_file_t` : monté tel quel, il renvoie **« Permission denied »** là où la même commande passe sous Debian/AppArmor. On corrige avec les suffixes de montage **`:z`** (étiquette **partagée** entre plusieurs conteneurs) ou **`:Z`** (étiquette **privée** à ce conteneur), qui **réétiquettent** le répertoire :

```bash
# Sur un hôte SELinux : sans :Z l'accès est refusé ; avec :Z le dossier est réétiqueté
docker run --rm -v /donnees:/data    alpine:3.22 ls /data   # Permission denied
docker run --rm -v /donnees:/data:Z  alpine:3.22 ls /data   # OK (relabel en container_file_t)
```

> ⚠️ **`:Z` réétiquette réellement le répertoire de l'hôte**, récursivement. Ne l'appliquez **jamais** à un chemin système partagé (`/`, `/var`, `/home`) : vous casseriez l'accès des autres processus de l'hôte. Réservez-le à des répertoires de **données dédiés**.

Le réglage par conteneur se fait, comme pour AppArmor, avec `--security-opt` ; l'activation côté daemon se fait dans `daemon.json` (`"selinux-enabled": true`).

| Besoin | **AppArmor** (Debian/Ubuntu) | **SELinux** (RHEL/Rocky/Fedora) |
|---|---|---|
| Confinement par défaut | profil `docker-default` | type `container_t` + catégorie MCS |
| Voir le contexte appliqué | `cat /proc/self/attr/current` → `docker-default (enforce)` | même fichier → `…:container_t:s0:c…` |
| Vérifier l'état sur l'hôte | `aa-status` | `getenforce` (Enforcing/Permissive/Disabled) |
| Profil/contexte personnalisé | `--security-opt apparmor=mon-profil` | `--security-opt label=type:mon_type_t` |
| Autoriser un *bind mount* | (rien de particulier) | suffixe **`:z`** / **`:Z`** sur le `-v` |
| Désactiver (déconseillé) | `--security-opt apparmor=unconfined` | `--security-opt label=disable` |
| Activation côté daemon | automatique si le noyau a AppArmor | `daemon.json` : `"selinux-enabled": true` |

> 💡 Une distribution utilise AppArmor **ou** SELinux, jamais les deux à la fois. L'essentiel, en formation comme en production, est de **savoir lequel** tourne sur l'hôte cible et d'adapter la configuration (`apparmor=` vs `label=` / `:Z`). Le laboratoire de ce cours est sous **Debian** (AppArmor) ; les sorties SELinux ci-dessus sont celles d'un hôte RHEL/Rocky.

```
 Qui filtre quoi ?
 ┌───────────────┬────────────────────────────────┬─────────────────────────┐
 │ Mécanisme     │ Filtre                          │ Exemple de blocage       │
 ├───────────────┼────────────────────────────────┼─────────────────────────┤
 │ capabilities  │ les droits « root » unitaires   │ CAP_NET_ADMIN → ip link  │
 │ seccomp       │ les appels système              │ unshare, reboot, keyctl  │
 │ AppArmor      │ l'accès aux fichiers/ressources │ écriture dans /proc/sys  │
 │ SELinux       │ idem, par étiquettes (MAC)      │ accès hors du type autorisé │
 └───────────────┴────────────────────────────────┴─────────────────────────┘
```

> 📌 **À retenir** : **ne désactivez jamais** seccomp ni le *LSM* (AppArmor sous Debian/Ubuntu, SELinux sous RHEL/Rocky) pour contourner un problème. Ils sont actifs par défaut et protègent sans que vous ayez rien à faire. Si un conteneur légitime en a besoin, écrivez un profil **ciblé** (ou, sous SELinux, réétiquetez le *bind mount* avec `:Z` plutôt que de désactiver le label).

---

## 8.2. Rootless Docker

Tout ce qui précède réduit les privilèges **dans** le conteneur, mais le **daemon** Docker, lui, tourne toujours en root. Une faille du daemon, ou une mauvaise configuration (`--privileged`, socket), redonne root sur l'hôte. **Docker rootless** s'attaque à la racine du problème : faire tourner le daemon **et** les conteneurs sous un utilisateur **non privilégié**.

### 8.2.1. Principe et user namespaces

Docker rootless repose sur les **user namespaces** (partie 1, chapitre 1) : à l'intérieur, le processus se croit `uid 0` (root) ; à l'extérieur, le noyau le **remappe** vers un `uid` non privilégié de l'hôte (par exemple `100000`). Le root du conteneur n'est donc **pas** le root de l'hôte.

```
 Docker classique (rootful)            Docker rootless
 ┌──────────────────────────┐          ┌──────────────────────────┐
 │ conteneur : uid 0  ───────┼─ = ──▶   │ conteneur : uid 0         │
 │                           │   root   │   │ user namespace          │
 │ dockerd   : uid 0 (root)  │  hôte    │   ▼ remappé                │
 └──────────────────────────┘          │ hôte : uid 100000 (vagrant)│
   root conteneur = root hôte           │ dockerd : uid 1000 (vagrant)│
                                        └──────────────────────────┘
                                          root conteneur ≠ root hôte
```

Il faut distinguer deux choses souvent confondues :

| | Daemon | Root du conteneur | Qui l'installe |
|---|---|---|---|
| **Docker rootful** (défaut) | root | = root de l'hôte | — |
| **`userns-remap`** | **root** | remappé (non privilégié) | option `userns-remap` du daemon |
| **Docker rootless** | **non-root** (`vagrant`) | remappé (non privilégié) | `dockerd-rootless-setuptool.sh` |

`userns-remap` remappe les conteneurs mais laisse le daemon en root ; **rootless** va plus loin : même le daemon est non privilégié. C'est le modèle le plus sûr.

### 8.2.2. Installation et configuration

Le paquet `docker-ce-rootless-extras` (installé avec Docker Engine) fournit les outils : `dockerd-rootless-setuptool.sh`, `dockerd-rootless.sh` et `rootlesskit`. Prérequis : le paquet `uidmap` (commandes `newuidmap`/`newgidmap`), des plages d'`uid`/`gid` subordonnés dans `/etc/subuid` et `/etc/subgid`, et une session `systemd --user`.

```bash
# worker2 — en tant qu'utilisateur NON-root (vagrant), sans sudo
# 1. Prérequis : plages subordonnées (une seule fois, par root)
grep ^$(whoami): /etc/subuid /etc/subgid
# 2. Installation du daemon rootless (service utilisateur systemd)
dockerd-rootless-setuptool.sh install
# 3. Variables d'environnement pour parler au daemon rootless
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export DOCKER_HOST=unix:///run/user/$(id -u)/docker.sock
# 4. Vérification
docker info --format 'Contexte rootless : {{.SecurityOptions}}'
docker run --rm alpine:3.22 sh -c 'cat /proc/self/uid_map'
```

L'affichage `rootless` apparaît dans les `SecurityOptions`, et la table de correspondance des `uid` (`uid_map`) montre le remappage. Pour que le daemon démarre à l'ouverture de session et persiste même sans session active :

```bash
systemctl --user enable docker          # démarre à la connexion de l'utilisateur
sudo loginctl enable-linger $(whoami)    # ... même sans session ouverte
```

> 💡 Rootless est idéal pour un **poste de développement**, un **CI**, ou pour faire tourner les conteneurs d'un utilisateur sans lui donner le groupe `docker` (donc root). Chaque utilisateur a **son** daemon, ses images et ses conteneurs, isolés des autres.

### 8.2.3. Limitations

Rootless échange de la sécurité contre quelques contraintes :

| Limitation | Détail | Contournement |
|---|---|---|
| **Ports < 1024** | Un non-root ne peut pas ouvrir le port 80/443 par défaut | `sysctl net.ipv4.ip_unprivileged_port_start=80`, ou `setcap` sur `rootlesskit`, ou publier un port haut |
| **Réseau plus lent** | Le trafic passe par un réseau en espace utilisateur | Choix du pilote (voir ci-dessous) |
| **Swarm et overlay** | Fonctionnalités réseau avancées limitées | Rootless vise surtout l'hôte unique |
| **Limites de ressources** | CPU/mémoire nécessitent cgroups v2 **et** systemd | Debian 13 : cgroups v2 par défaut, OK |
| **Stockage** | Certains pilotes indisponibles | `overlayfs` fonctionne en rootless récent |
| **Accès aux périphériques** | `--device`, montages privilégiés restreints | C'est voulu |

**Ce qui a changé avec Docker 29** : le réseau rootless a beaucoup évolué. Depuis la version 29.5.0, le pilote réseau par défaut est **`gvisor-tap-vsock`** (en remplacement de `slirp4netns`), avec un meilleur support de `--net=host` et des registries en `localhost` ; la version 29.1.2 corrige le mappage de ports avec `slirp4netns`, et `pasta` (passt) sert désormais de repli si `slirp4netns` est absent. RootlessKit est régulièrement mis à jour (v3.3.0 en 29.9.1). À noter aussi : avec Docker 29, le *containerd image store* n'est **pas** disponible quand `userns-remap` est activé.

> ⚠️ Rootless n'est **pas** une case à cocher universelle : si vous avez besoin d'overlay multi-hôtes, de Swarm, ou de performances réseau maximales, le modèle rootful avec les défenses de [8.1](#81-principe-du-moindre-privilège) reste pertinent. Rootless **supprime** la classe de risques « évasion → root hôte », mais pas les autres.

---

## 8.3. Read-only filesystem

Un conteneur bien conçu est **immuable** : son code et sa configuration ne changent pas pendant son exécution. Rendre son système de fichiers en **lecture seule** transforme toute écriture inattendue — dépôt d'un *webshell*, modification d'un binaire, fichier de persistance oublié — en **erreur visible** plutôt qu'en compromission silencieuse.

### 8.3.1. Option `--read-only`

```bash
# manager1 — tout le système de fichiers du conteneur en lecture seule
docker run --rm --read-only alpine:3.22 sh -c 'echo x > /tmp/f; echo rc=$?'
```

```
sh: can't create /tmp/f: Read-only file system
rc=1
```

La racine `/` du conteneur devient non modifiable. Les **volumes** et **bind mounts** montés explicitement restent, eux, inscriptibles (sauf `:ro`) : c'est là que vont les données qui doivent persister. Beaucoup d'applications, cependant, ont besoin d'écrire dans quelques répertoires **temporaires** (caches, sockets, PID) — d'où `tmpfs`.

### 8.3.2. Utilisation de `tmpfs` pour les écritures temporaires

Un montage **tmpfs** est un système de fichiers en **mémoire vive** : rapide, jamais écrit sur disque, et **effacé** à l'arrêt du conteneur. C'est l'endroit idéal pour les écritures volatiles d'un conteneur en lecture seule.

```bash
# manager1 — lecture seule + un tmpfs pour /tmp
docker run --rm --read-only --tmpfs /tmp alpine:3.22 sh -c 'echo x > /tmp/f && cat /tmp/f && mount | grep " /tmp "'
```

```
x
tmpfs on /tmp type tmpfs (rw,nosuid,nodev,noexec,relatime,inode64)
```

On peut **durcir** le tmpfs avec des options : taille maximale, `noexec` (interdire l'exécution), `nosuid`, `nodev`.

```bash
# manager1 — tmpfs limité à 16 Mio et non exécutable
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m alpine:3.22 \
  sh -c 'cp /bin/busybox /tmp/b && /tmp/b true; echo exec_rc=$?; df -h /tmp | tail -1'
```

```
/tmp/b: Permission denied
exec_rc=126
tmpfs                    16.0M    792.0K     15.2M   5% /tmp
```

**Constat** : la copie réussit (écriture autorisée), mais l'**exécution** est refusée (`noexec`), et la taille est plafonnée à 16 Mio. Un *webshell* déposé dans `/tmp` ne pourrait donc pas s'exécuter.

#### Exemple : nginx en lecture seule

nginx écrit dans `/var/cache/nginx` (caches) et `/var/run` (fichier PID). On lui donne deux tmpfs ciblés :

```bash
# manager1 — nginx en lecture seule, avec les deux répertoires d'écriture en tmpfs
docker run -d --name ro --read-only --tmpfs /var/cache/nginx --tmpfs /var/run nginx:1.28-alpine
sleep 2
docker exec ro sh -c 'wget -qO- 127.0.0.1 | grep -o "<title>.*</title>"'
docker rm -f ro
```

```
<title>Welcome to nginx!</title>
```

nginx fonctionne parfaitement, mais sa racine est figée. En **Compose** et en **Swarm**, c'est `read_only: true` et `tmpfs:` :

```yaml
services:
  web:
    image: nginx:1.28-alpine
    read_only: true
    tmpfs:
      - /var/cache/nginx
      - /var/run
    security_opt: ["no-new-privileges=true"]
    cap_drop: [ALL]
    cap_add: [CHOWN, SETUID, SETGID]
```

> 📌 **À retenir** : `--read-only` + `tmpfs` ciblés + `cap_drop: [ALL]` + `no-new-privileges` + utilisateur non-root forment le **socle de durcissement** d'un conteneur applicatif. Chacun est simple ; ensemble, ils réduisent énormément la surface d'attaque.

---

## 8.4. Secrets

Une application a presque toujours besoin de **secrets** : mot de passe de base de données, clé d'API, certificat, jeton. La question centrale est : **comment les lui fournir sans les exposer** — ni dans l'image, ni dans les logs, ni dans la configuration versionnée, ni à un autre conteneur.

### 8.4.1. Risques des variables d'environnement

La méthode la plus répandue — passer le secret par une **variable d'environnement** — est aussi l'une des plus risquées. Un secret dans une variable d'environnement fuit par de nombreux canaux :

```bash
# manager1 — le secret est en clair dans l'inspection du conteneur
docker run -d --name leak -e DB_PASSWORD=Sup3rSecret alpine:3.22 sleep 300 >/dev/null
docker inspect leak --format '{{json .Config.Env}}'
# ... et dans l'environnement du processus, hérité par tous ses enfants
docker exec leak sh -c 'cat /proc/1/environ | tr "\0" "\n" | grep DB_'
docker rm -f leak
```

```
["DB_PASSWORD=Sup3rSecret","PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"]
DB_PASSWORD=Sup3rSecret
```

| Canal de fuite | Détail |
|---|---|
| `docker inspect` | La valeur est en clair, lisible par quiconque accède au daemon |
| `/proc/<pid>/environ` | Lisible par les processus du conteneur et **hérité** par tous les enfants |
| **Logs** | Beaucoup d'applications affichent leur environnement au démarrage, ou en cas d'erreur |
| **Image** | Un `ENV SECRET=…` dans un Dockerfile reste dans une **couche**, visible par `docker history` |
| Plateformes tierces | Systèmes de monitoring, rapports de crash, qui capturent l'environnement |

> ⚠️ Ne mettez **jamais** un secret dans une instruction `ENV` d'un Dockerfile ni dans un `-e` pour de la production. La convention sûre est de passer le **chemin d'un fichier** (`-e DB_PASSWORD_FILE=/run/secrets/db`) et de laisser l'application lire le fichier — c'est le modèle des *secrets* ci-dessous.

### 8.4.2. Docker secrets (Swarm)

En **Swarm**, un *secret* est un objet du cluster, stocké **chiffré** dans le journal Raft des managers (partie 2, chapitre 5), et distribué **uniquement** aux nœuds qui exécutent une tâche en ayant besoin. Il est monté dans le conteneur comme un **fichier en lecture seule sur un tmpfs** (donc jamais sur disque côté conteneur).

```bash
# manager1 — créer un secret (depuis l'entrée standard, pour ne pas le laisser dans un fichier)
printf 'S3cr3t-DB-2026' | docker secret create db_password -
docker secret ls
docker secret inspect db_password --format '{{json .Spec.Data}}'   # les données sont-elles lisibles ?
```

```
snpo0vo6e5lwbwecdt0hqbv2q
ID                          NAME          CREATED                  UPDATED
snpo0vo6e5lwbwecdt0hqbv2q   db_password   Less than a second ago   Less than a second ago
null
```

**Constat** : `docker secret inspect` renvoie `null` pour les données : la valeur n'est **jamais** rendue par l'API, même au créateur. On attache le secret à un service :

```bash
# manager1 — attacher le secret à un service
docker service create -d --name app --secret db_password alpine:3.22 sleep 600
sleep 3; C=$(docker ps -q --filter name=app)
docker exec $C sh -c 'cat /run/secrets/db_password; echo; ls -l /run/secrets/; mount | grep secrets'
```

```
S3cr3t-DB-2026
total 4
-r--r--r--    1 root     root            14 Oct 22 09:29 db_password
tmpfs on /run/secrets/db_password type tmpfs (ro,relatime,inode64)
```

Le secret apparaît dans `/run/secrets/db_password`, en **lecture seule**, sur un **tmpfs** (RAM). Par défaut : propriétaire `root`, mode `0444`. On peut tout personnaliser — nom cible, `uid`, `gid`, `mode` :

```bash
# manager1 — secret avec cible, propriétaire et droits personnalisés (clé lisible par le seul uid 101)
printf 'cle-api-xyz' | docker secret create api_key -
docker service update -d \
  --secret-add 'source=api_key,target=api.key,uid=101,gid=101,mode=0400' app
sleep 3; C=$(docker ps -q --filter name=app); docker exec $C ls -l /run/secrets/
```

```
-r--------    1 101      101             11 Oct 22 09:30 api.key
```

#### Immutabilité et rotation

Un secret est **immuable** : on ne peut pas changer sa valeur. Tenter de le recréer échoue :

```bash
# manager1
printf 'autre' | docker secret create api_key -
```

```
Error response from daemon: rpc error: code = AlreadyExists desc = secret api_key already exists
```

La **rotation** d'un secret se fait donc en trois temps : créer un **nouveau** secret (`db_password_v2`), mettre à jour le service (`--secret-rm db_password --secret-add db_password_v2`), puis supprimer l'ancien. Le service redéploie ses tâches avec la nouvelle valeur.

> 💡 L'immutabilité est une **fonctionnalité** : un secret a une valeur fixe et traçable, et une rotation est un changement explicite, versionné dans la définition du service. Nommez vos secrets avec un suffixe de version (`_v1`, `_v2`) ou une date.

### 8.4.3. Configs Swarm

Les **configs** Swarm fonctionnent **exactement** comme les secrets — objet du cluster, monté en fichier read-only, immuable — mais pour des données **non sensibles** : fichier de configuration nginx, `prometheus.yml`, un modèle… La différence principale : une config n'est **pas** chiffrée au repos de la même manière et peut être montée **n'importe où** (pas seulement dans `/run/secrets`).

```bash
# manager1 — une config = un fichier de configuration distribué par le cluster
echo "fichier conf" > app.conf
docker config create app_conf app.conf
docker service update -d --config-add source=app_conf,target=/etc/app.conf app
sleep 3; C=$(docker ps -q --filter name=app)
docker exec $C sh -c 'cat /etc/app.conf; mount | grep "/etc/app.conf"'
```

```
fichier conf
tmpfs on /etc/app.conf type tmpfs (ro,relatime,inode64)
```

| | Secret | Config |
|---|---|---|
| Usage | Mot de passe, clé, certificat | Fichier de configuration, modèle |
| Montage | `/run/secrets/<nom>` (par défaut) | **N'importe où** (ex. `/etc/nginx/nginx.conf`) |
| Chiffrement au repos | **Oui** (dans le Raft) | Non (données non sensibles) |
| Visible dans `inspect` | Non (`null`) | **Oui** (données en clair, encodées base64) |
| Immuable | Oui | Oui |

> 📌 **À retenir** : règle simple — tout ce qui est **sensible** va dans un **secret** ; tout ce qui est de la **configuration** va dans une **config**. Les deux évitent de reconstruire une image pour changer un fichier, et les deux imposent une rotation explicite.

### 8.4.4. Secrets dans Compose

Hors Swarm, **Docker Compose** gère aussi des secrets, à partir de **fichiers** (ou de variables d'environnement). Ils sont montés dans `/run/secrets/<nom>`, comme en Swarm, ce qui permet d'écrire la même application pour les deux mondes.

```yaml
# compose.yml — le secret vient d'un fichier, l'application lit le CHEMIN
services:
  app:
    image: alpine:3.22
    command: sh -c 'cat /run/secrets/db_pw; sleep 300'
    secrets: [db_pw]
    environment:
      DB_PASSWORD_FILE: /run/secrets/db_pw   # on passe le chemin, jamais la valeur
secrets:
  db_pw:
    file: ./db_pw.txt                        # fichier hors du dépôt Git (.gitignore)
```

```bash
# manager1 — dans ~/demos/avance/08/secrets/
printf 'MotDePasse_Compose' > db_pw.txt
docker compose up -d && sleep 1
C=$(docker compose ps -q app); docker exec $C sh -c 'ls -l /run/secrets/; mount | grep secrets'
docker compose down
```

```
-rw-rw-r--    1 1000     1000            18 Oct 22 09:30 db_pw
tmpfs on /run/secrets/db_pw type tmpfs (ro,nosuid,nodev,size=...,inode64)
```

> 💡 Différence avec Swarm : par défaut, un secret Compose reprend le **propriétaire et les droits** du fichier source (ici `1000:1000`, `rw-rw-r--`) au lieu de `root:root 0444`. La syntaxe longue (`uid`, `gid`, `mode`) permet de les fixer. Pour **réutiliser un secret Swarm** déjà créé dans le cluster, on le déclare `external: true`.

> ⚠️ Les secrets Compose basés sur fichier restent **en clair** sur le disque de l'hôte (dans le fichier source). Protégez ce fichier (droits `0600`, hors du dépôt Git, chiffré au repos) ou déléguez à un gestionnaire externe ([8.4.5](#845-gestionnaires-de-secrets-externes-et-hsm-vault-pkcs11)).

### 8.4.5. Gestionnaires de secrets externes et HSM (Vault, PKCS#11)

Les secrets Docker/Swarm conviennent à un cluster isolé, mais montrent leurs limites à l'échelle d'une entreprise : ils sont **statiques** (pas de secret généré à la demande), sans **rotation automatique** ni **audit** détaillé des accès, et — point crucial vu au chapitre 5 — la **clé** qui déchiffre le Raft est, par défaut, posée sur le **disque du manager**. Qui vole ce disque lit tous les secrets. Un **gestionnaire de secrets externe** centralise et renforce tout cela.

```
 ┌──────────────┐   1. s'authentifie (AppRole, JWT, identité cloud…)
 │  Conteneur   │ ─────────────────────────────────────────────▶ ┌──────────┐
 │  application │ ◀─────────────────────────────────────────────  │  Vault   │
 └──────┬───────┘   2. jeton court (TTL) + secret (bail/lease)    │  (API)   │
        │                                                          └────┬─────┘
        │ 3. écrit le secret sur un tmpfs, jamais sur disque             │ clé maître
        ▼                                                                ▼ protégée par
   /run/secrets (tmpfs)                                            ┌──────────┐
                                                                   │   HSM    │  (auto-unseal)
                                                                   └──────────┘
```

#### HashiCorp Vault

**Vault** est le gestionnaire de secrets le plus répandu. Il stocke les secrets chiffrés, les expose par une **API** authentifiée, journalise chaque accès, et sait générer des **secrets dynamiques** (identifiants de base de données créés à la volée, avec une durée de vie limitée). Démonstration avec un serveur de développement :

```bash
# manager1 — serveur Vault de développement (NON destiné à la production)
docker run -d --name vault --cap-add IPC_LOCK \
  -e VAULT_DEV_ROOT_TOKEN_ID=root -e VAULT_DEV_LISTEN_ADDRESS=0.0.0.0:8200 \
  hashicorp/vault:1.20
V(){ docker exec -i -e VAULT_ADDR=http://127.0.0.1:8200 -e VAULT_TOKEN=root vault vault "$@"; }
V status
```

```
Key             Value
---             -----
Seal Type       shamir
Initialized     true
Sealed          false
Total Shares    1
Threshold       1
Version         1.20.4
```

Le **scellement** (*seal*) est au cœur de Vault : au repos, Vault est **scellé** (toutes les données chiffrées, inaccessibles). Le **descellement** (*unseal*) reconstitue la clé maître — ici par le mécanisme *Shamir* (des parts à réunir). On range et on lit un secret (moteur **KV v2**) :

```bash
# manager1 — écrire puis lire un secret
V kv put secret/app/db password=S3cr3t-DB user=app
V kv get secret/app/db
```

```
====== Data ======
Key         Value
---         -----
password    S3cr3t-DB
user        app
```

L'intérêt par rapport aux secrets Swarm : le **contrôle d'accès fin** et l'**authentification des applications**. On définit une **politique** (lecture seule sur un chemin), puis un rôle **AppRole** par lequel un conteneur s'authentifie avec un identifiant de rôle et un secret, et reçoit un **jeton court** :

```bash
# manager1 — politique en lecture seule, puis authentification AppRole d'une application
printf 'path "secret/data/app/*" { capabilities = ["read"] }' | V policy write app-ro -
V auth enable approle
V write auth/approle/role/app token_policies=app-ro token_ttl=15m
RID=$(V read -field=role_id auth/approle/role/app/role-id)
SID=$(V write -f -field=secret_id auth/approle/role/app/secret-id)
# L'application se connecte → jeton court → lit le secret, mais ne peut pas écrire
TOK=$(docker exec -e VAULT_ADDR=http://127.0.0.1:8200 vault \
      vault write -field=token auth/approle/login role_id="$RID" secret_id="$SID")
docker exec -e VAULT_ADDR=http://127.0.0.1:8200 -e VAULT_TOKEN="$TOK" vault \
      vault kv put secret/app/db password=x
```

```
Error writing data to secret/data/app/db: Error making API request.
URL: PUT http://127.0.0.1:8200/v1/secret/data/app/db
Code: 403. Errors:
* 1 error occurred: permission denied
```

Le jeton de l'application, limité à la lecture (`app-ro`) et valable 15 minutes, **ne peut pas écrire** (`403 permission denied`). Comment le secret arrive-t-il dans le conteneur ? Trois modèles courants :

| Modèle | Fonctionnement |
|---|---|
| **Vault Agent** (sidecar/init) | Un conteneur compagnon s'authentifie, récupère le secret et l'écrit sur un **tmpfs partagé** ; l'application lit un fichier (cf. patterns *sidecar* et *init*, chapitre 4) |
| **Injection** | Un *mutating webhook* (Kubernetes) injecte automatiquement l'agent Vault |
| **Appel direct par l'API** | L'application parle elle-même à Vault (bibliothèque cliente) |

> 💡 Les **secrets dynamiques** sont l'atout majeur de Vault : plutôt qu'un mot de passe de base de données partagé et éternel, Vault **crée un compte temporaire** à chaque démarrage de conteneur et le **révoque** à l'expiration du bail (*lease*). Une fuite n'expose qu'un identifiant déjà expiré. Vault offre aussi le **chiffrement à la demande** (*transit*) : l'application envoie une donnée, Vault la chiffre/déchiffre sans jamais livrer la clé.

Les fournisseurs cloud offrent des services équivalents (AWS Secrets Manager, Google Secret Manager, Azure Key Vault), souvent intégrés à l'identité des machines, ce qui évite le « secret du secret » (le problème de l'amorçage : comment authentifier l'application auprès de Vault sans lui donner, déjà, un secret).

#### HSM : le matériel comme racine de confiance

Reste une question : **où est rangée la clé maître** qui protège tout le reste (le Raft de Swarm, le scellement de Vault) ? Si elle est sur un disque, elle est volable. Un **HSM** (*Hardware Security Module*, module matériel de sécurité) est un appareil dédié qui **génère et conserve les clés sans jamais les laisser sortir** : on lui **envoie** des données à signer ou à chiffrer, il renvoie le résultat, mais la clé privée ne quitte **jamais** le matériel. L'interface standard pour dialoguer avec un HSM est **PKCS#11**.

**HSM virtuel (SoftHSM)** — pour le développement, les tests et la CI, **SoftHSM** fournit une implémentation **logicielle** de PKCS#11 : un « HSM » qui vit dans un fichier, avec la même interface que le matériel. Idéal pour apprendre et tester une intégration sans acheter d'appareil.

```bash
# manager1 — dans un conteneur muni de SoftHSM et d'OpenSC (image formation/hsm:1)
LIB=/usr/lib/softhsm/libsofthsm2.so
# 1. Initialiser un « jeton » (le HSM virtuel), protégé par un code PIN
softhsm2-util --init-token --free --label formation --so-pin 3737 --pin 1234
# 2. Générer une clé RSA DANS le jeton
pkcs11-tool --module $LIB --login --pin 1234 --keypairgen --key-type rsa:2048 --label db-signing --id 01
# 3. Lister les objets : la clé privée a un usage, mais sa valeur n'est pas lisible
pkcs11-tool --module $LIB --login --pin 1234 --list-objects
```

```
Key pair generated:
Private Key Object; RSA
  label:      db-signing
  ID:         01
  Usage:      decrypt, sign, unwrap
Public Key Object; RSA 2048 bits
  label:      db-signing
  ID:         01
  Usage:      encrypt, verify, wrap
```

```bash
# 4. Signer une donnée AVEC la clé du jeton (l'opération est faite par le « HSM »)
echo -n "donnee a signer" > /tmp/d
pkcs11-tool --module $LIB --login --pin 1234 --sign --id 01 -m SHA256-RSA-PKCS -i /tmp/d -o /tmp/sig
ls -l /tmp/sig
# 5. Tenter d'EXTRAIRE la clé privée : refusé
pkcs11-tool --module $LIB --login --pin 1234 --read-object --type privkey --id 01
```

```
Using signature algorithm SHA256-RSA-PKCS
-rw-r--r-- 1 root root 256 ... /tmp/sig          ← signature de 256 octets produite
sorry, reading private keys not (yet) supported  ← la clé privée ne sort pas
```

**Constat** : on peut **signer** avec la clé (opération déléguée au jeton), mais **pas la lire**. C'est tout l'intérêt : même un attaquant qui compromet le conteneur ne peut pas **copier** la clé ; au mieux, il peut l'**utiliser** tant qu'il a le conteneur, ce qui est détectable et révocable.

**HSM physique** — en production, le jeton SoftHSM est remplacé par un vrai appareil, qui ajoute l'inviolabilité physique et des certifications (FIPS 140-2/3, Critères Communs) :

| Forme | Exemples | Usage |
|---|---|---|
| **Appareil réseau / PCIe** | Thales Luna, Entrust nShield | Datacenter, PKI d'entreprise, racine de confiance |
| **Clé USB / jeton** | YubiHSM 2, Nitrokey HSM | Petites infrastructures, signature de code, postes |
| **Cloud** | AWS CloudHSM, Google Cloud HSM, Azure Managed HSM | HSM dédié dans le cloud, exposé en PKCS#11 ou KMS |

L'application (ou Vault) utilise **la même interface PKCS#11** : on ne change que le **module** (`.so`) et l'adresse de l'appareil. C'est ainsi qu'on fait l'**auto-descellement** (*auto-unseal*) de Vault : la clé maître de Vault est **chiffrée par une clé qui vit dans le HSM**, si bien que Vault se descelle tout seul au démarrage, sans intervention humaine, tant qu'il peut joindre le HSM (dans l'édition Enterprise, par le *seal* PKCS#11 ; une variante *transit* fait descelle un Vault par un autre, et les KMS cloud offrent un auto-unseal géré).

> 📌 **À retenir** : la hiérarchie de confiance se **remonte** jusqu'à une clé que personne ne peut copier. Secrets applicatifs → protégés par Vault → dont la clé maître est protégée par un HSM → dont la clé ne sort jamais du matériel. SoftHSM permet d'**apprendre et tester** cette chaîne sans matériel ; le passage au HSM physique ne change que le module PKCS#11.

> ⚠️ Un conteneur n'accède à un HSM physique que si on lui donne le **périphérique** (`--device`) ou l'**accès réseau** au HSM, et le **module PKCS#11**. Ces accès sont sensibles : traitez-les avec le même soin que le socket Docker ([8.1.3](#813-éviter---privileged-et-lexposition-du-socket-docker)).

---

## 8.5. Signature / provenance des images

Les sections précédentes protègent un conteneur **en cours d'exécution**. Reste une question amont : l'image que vous déployez est-elle **bien celle que vous croyez**, produite par **qui** vous croyez, et **non modifiée** depuis ? C'est le rôle de la **signature** et des **attestations de provenance**.

### 8.5.1. Docker Content Trust

**Docker Content Trust** (DCT) est le mécanisme historique de signature intégré à Docker, fondé sur le projet **Notary** (lui-même basé sur *The Update Framework*, TUF). Activé par la variable `DOCKER_CONTENT_TRUST=1`, il signait les *tags* au `push` et vérifiait la signature au `pull`, à l'aide d'un jeu de clés (clé racine hors-ligne, clés de dépôt, clés de cible).

**Ce qui a changé avec Docker 29** : **Docker Content Trust a été retiré du CLI Docker**. La commande n'existe plus :

```bash
# manager1 — Docker 29
docker trust
```

```
docker: unknown command: docker trust
```

Jusqu'à Docker 28, `docker trust sign`, `docker trust inspect` et `DOCKER_CONTENT_TRUST=1` faisaient partie du CLI. Depuis Docker 29, le code DCT a été supprimé du CLI (et le support DCT du constructeur « classique » retiré, car incompatible avec les *multi-stage builds*). La variable `DOCKER_CONTENT_TRUST` peut encore exister, mais le mécanisme n'est plus intégré ; les sous-commandes `trust` ne subsistent que sous forme d'un **plugin séparé** à compiler soi-même (`cmd/docker-trust` dans les sources de `docker/cli`).

> 📌 **À retenir** : DCT/Notary v1 est **déprécié**. Pour tout nouveau projet, utilisez **Cosign** (projet Sigstore), devenu le standard de fait de la signature d'images OCI. C'est l'objet de la section suivante.

### 8.5.2. Signature avec Cosign

**Cosign** (projet **Sigstore**, CNCF) signe et vérifie des images OCI. La signature est elle-même stockée **dans le registry**, à côté de l'image, comme un artefact OCI. Deux modes : **par clé** (une paire de clés que vous gérez) et **sans clé** (*keyless*, avec une identité OIDC et une autorité éphémère).

#### Signature par clé

```bash
# manager1 — génération d'une paire de clés (protégée par un mot de passe)
export COSIGN_PASSWORD=motdepasse
cosign generate-key-pair                        # → cosign.key (privée), cosign.pub (publique)
# Signature d'une image d'un registry local (voir chapitre 3)
cosign sign --key cosign.key localhost:5000/alpine:1
```

```
WARNING: Image reference localhost:5000/alpine:1 uses a tag, not a digest …
Pushing signature to: localhost:5000/alpine
```

La signature est **poussée dans le registry**. La vérification se fait avec la clé **publique**, qu'on peut distribuer largement :

```bash
# manager1 — vérification avec la bonne clé publique
cosign verify --key cosign.pub localhost:5000/alpine:1
# ... et avec une MAUVAISE clé
cosign verify --key autre.pub localhost:5000/alpine:1
```

```
The following checks were performed on each of these signatures:
  - The cosign claims were validated
  - The signatures were verified against the specified public key
...
Error: no matching signatures: invalid signature when validating ASN.1 encoded signature
```

**Constat** : la vérification réussit avec la bonne clé, et échoue clairement (`no matching signatures`) avec une autre. On signe de préférence par **digest** (`alpine@sha256:…`) et non par *tag* : un tag peut être redéployé vers une autre image, pas un digest (cf. chapitre 2, références par digest).

#### Signature sans clé (keyless)

Le mode *keyless* évite de gérer des clés privées : Cosign obtient un certificat **éphémère** auprès de l'autorité **Fulcio** (adossée à votre fournisseur d'identité OIDC — GitHub Actions, Google…), signe avec, puis enregistre la preuve dans le journal de transparence public **Rekor**. La vérification contrôle **l'identité** du signataire (par exemple « le workflow GitHub `org/repo`») plutôt qu'une clé. C'est le mode recommandé en CI/CD (voir chapitre 10).

> 💡 La signature se **vérifie** à l'admission : un *policy controller* (Kyverno, Sigstore `policy-controller`, Connaisseur…) refuse de déployer une image non signée ou signée par une identité non autorisée. Signer sans vérifier à l'admission ne protège de rien.

### 8.5.3. SBOM et attestations de provenance

Signer prouve **qui** a publié l'image. Les **attestations** prouvent **comment** elle a été construite et **ce qu'elle contient** :

- une **SBOM** (*Software Bill of Materials*, nomenclature logicielle) liste tous les composants et versions de l'image — indispensable pour répondre « suis-je affecté par la faille de telle bibliothèque ? » (voir chapitre 2, scan de vulnérabilités) ;
- une **attestation de provenance** (format **SLSA**/in-toto) décrit la construction : sources, image de base, paramètres, horodatage.

Comme vu au chapitre 2, **BuildKit** produit ces attestations et les range dans l'**index OCI** de l'image, à côté des manifestes par plateforme (entrées `unknown/unknown`, type `vnd.docker.reference.type: attestation-manifest`) :

```bash
# manager1 — construire avec SBOM et provenance maximale, puis inspecter l'index
docker buildx build --sbom=true --provenance=mode=max -t localhost:5000/app:1 --push .
docker buildx imagetools inspect localhost:5000/app:1 --format '{{json .Provenance}}'
```

Cosign sait **signer** et **vérifier** ces attestations (`cosign attest`, `cosign verify-attestation`) et télécharger la SBOM (`cosign download sbom`). La chaîne complète, mise en place dans un pipeline (chapitre 10), est :

```
 construire ──▶ SBOM + provenance (BuildKit)  ──▶ signer (Cosign)  ──▶ pousser au registry
                                                                           │
 déployer ◀── vérifier signature + provenance (policy controller) ◀────────┘
```

> 📌 **À retenir** : **signature** = qui ; **provenance** = comment ; **SBOM** = quoi. Les trois, attachés à l'image et vérifiés à l'admission, répondent à « puis-je faire confiance à cette image ? ». Les niveaux **SLSA** (1 à 3+) formalisent le degré de garantie de la chaîne de construction.

---

## 8.6. Sécurité en exploitation : détection et pare-feu applicatif

Tout ce qui précède **durcit** l'image et le conteneur **avant** l'exécution (moindre privilège, rootless, read-only, secrets, provenance) : c'est de la **prévention**. Mais aucune prévention n'est parfaite, et une application exposée reçoit des attaques en continu. La **défense en profondeur** (*defense in depth*) ajoute deux couches pendant l'exploitation :

- **détecter** ce qui se passe réellement — un *conteneur* lancé en `--privileged`, un `exec` dans un conteneur de production : c'est le rôle d'un **SIEM/HIDS** comme **Wazuh** ; ce qu'un processus fait **à l'intérieur** du conteneur (fichier sensible lu, binaire inconnu exécuté) : c'est le rôle d'un détecteur noyau comme **Falco** (8.6.3) ;
- **filtrer** le trafic qui atteint l'application — injections SQL, *path traversal*, *cross-site scripting* : c'est le rôle d'un **WAF** (*Web Application Firewall*).

```
   Internet
      │
      ▼
 ┌──────────┐   requêtes filtrées   ┌───────────────┐
 │   WAF    │ ────────────────────▶ │  application   │   (8.6.2 — bloque les attaques web)
 │ ModSec   │ ◀──────────────────── │  (conteneur)   │
 └──────────┘      réponses         └───────┬────────┘
      │                                     │  journaux + événements Docker
      └──────────────┬──────────────────────┘
                     ▼
              ┌──────────────┐
              │  Wazuh (SIEM)│   (8.6.1 — détecte, alerte, archive, corrèle)
              └──────────────┘
```

> 💡 À distinguer du **chapitre 9** (observabilité) : Prometheus/Grafana/Loki répondent à « l'application **fonctionne**-t-elle bien ? » (métriques, performance) ; Wazuh et le WAF répondent à « l'application est-elle **attaquée** ou **compromise** ? » (sécurité). Les deux piles sont **complémentaires** et cohabitent souvent.

### 8.6.1. Détection : envoyer les journaux Docker à Wazuh (SIEM/HIDS)

**Wazuh** est une plateforme libre de **sécurité** qui combine un **SIEM** (*Security Information and Event Management* : collecte, corrélation et archivage des journaux de sécurité) et un **HIDS** (*Host-based Intrusion Detection System* : détection d'intrusion sur l'hôte). Un **agent** Wazuh installé sur chaque hôte Docker envoie ses données à un **manager** central, qui applique des **règles** et des **décodeurs**, lève des **alertes** et conserve l'historique (indexeur + tableau de bord).

Pour qu'il « voie » Docker, on l'alimente de **deux** façons complémentaires :

**1. Les événements du daemon** (module *Docker listener* de l'agent). L'agent se connecte à l'**API Docker** et reçoit en temps réel les événements : création, démarrage, arrêt, `exec`, montage de volume… On repère ainsi un conteneur lancé en `--privileged`, un `docker exec` dans un conteneur de production, ou un conteneur inconnu.

```xml
<!-- /var/ossec/etc/ossec.conf (agent Wazuh sur l'hôte Docker) -->
<wodle name="docker-listener">
  <disabled>no</disabled>
  <attempts>5</attempts>
</wodle>
```

> 💡 Le module lit l'API via le socket `/var/run/docker.sock` et nécessite le module Python `docker` sur l'hôte. Donner accès au socket est sensible (8.1.3) : l'agent le lit en **lecture seule** et reste **sur l'hôte**, pas dans un conteneur exposé.

**2. Les journaux applicatifs des conteneurs.** Trois approches, selon le *logging driver* (chapitre 1, partie base) :

| Approche | Principe | Quand |
|---|---|---|
| **Fichier `json-file`** | L'agent surveille `/var/lib/docker/containers/*/*-json.log` (`<localfile>`) | Driver par défaut ; simple, pas de changement côté conteneurs |
| **Driver `syslog`/`gelf`** | Les conteneurs envoient leurs journaux au manager Wazuh via syslog/GELF | Flux centralisé, pas d'accès disque ; `--log-driver syslog --log-opt syslog-address=…` |
| **Via un collecteur** | Un collecteur (Fluent Bit, chapitre 9) transmet à Wazuh | Pile de logs déjà en place |

```xml
<!-- Agent : surveiller les journaux json-file des conteneurs -->
<localfile>
  <log_format>json</log_format>
  <location>/var/lib/docker/containers/*/*-json.log</location>
</localfile>
```

| Apport de Wazuh pour Docker | Détail |
|---|---|
| **Détection temps réel** | Règles sur les événements : `--privileged`, `exec`, conteneur non autorisé |
| **FIM** (*File Integrity Monitoring*) | Alerte si un fichier sensible de l'hôte change (binaire, `daemon.json`) |
| **SCA / CIS** | Évaluation de configuration : *CIS Docker Benchmark* (hôte et daemon) |
| **Corrélation & conformité** | Agrège hôtes et conteneurs, archive, répond aux audits (PCI-DSS, etc.) |

> 📌 **À retenir** : Wazuh **observe** (il ne bloque pas le trafic) et répond à « que s'est-il passé, suis-je compromis ? ». Alimentez-le par les **événements du daemon** (actions Docker suspectes) **et** par les **journaux applicatifs** des conteneurs. Gardez l'agent **sur l'hôte**, avec un accès **lecture seule** au socket.

### 8.6.2. Pare-feu applicatif (WAF) : ModSecurity + CRS

Un **WAF** inspecte le trafic **HTTP** et bloque les requêtes malveillantes **avant** qu'elles n'atteignent l'application. La référence libre est le moteur **ModSecurity** (v3, *libmodsecurity*) associé au **CRS** (*OWASP Core Rule Set*), un jeu de règles générique contre les attaques du *Top 10* OWASP (injection SQL, XSS, *path traversal*, RCE…). Le CRS fonctionne par **score d'anomalie** : chaque règle déclenchée ajoute des points ; au-delà d'un seuil, la requête est refusée (403). Le **niveau de paranoïa** (*paranoia level*, 1 à 4) règle la sévérité au prix de plus de **faux positifs**.

Deux architectures sont possibles pour placer ce WAF devant une application conteneurisée.

**Architecture A — nginx + ModSecurity en reverse proxy sur l'hôte**

Le WAF est installé **sur l'hôte** (paquet système nginx + connecteur ModSecurity), devant Docker. Les conteneurs ne publient leurs ports que sur `127.0.0.1`, et seul nginx écoute sur l'extérieur.

```
            :443 (public)
                │
   ┌────────────────────────── HÔTE ──────────────────────────┐
   │   nginx + ModSecurity  ──proxy_pass──▶ 127.0.0.1:8080     │
   │   (paquet système)                         │             │
   │                                   ┌─────────▼──────────┐  │
   │                                   │ conteneur appli    │  │
   │                                   │ (ports sur 127.0.0.1)│ │
   │                                   └────────────────────┘  │
   └───────────────────────────────────────────────────────────┘
```

```nginx
# /etc/nginx/conf.d/app.conf (sur l'hôte) — extrait
modsecurity on;                                    # activer ModSecurity
modsecurity_rules_file /etc/nginx/modsec/main.conf; # inclut le CRS OWASP
server {
    listen 443 ssl;
    location / {
        proxy_pass http://127.0.0.1:8080;          # vers le conteneur applicatif
    }
}
```

**Architecture B — un conteneur WAF devant l'application**

Le WAF est lui-même un **conteneur** (image `owasp/modsecurity-crs`), placé dans le même réseau que l'application, qu'il atteint par son nom de service. C'est l'approche « tout Docker », naturelle en Compose et en Swarm.

```
   :8080 (publié)
        │
   ┌────▼─────────┐      wafnet       ┌──────────────────┐
   │ conteneur WAF│ ────────────────▶ │ conteneur appli  │
   │ ModSec + CRS │ ◀──────────────── │  (backend:80)    │
   └──────────────┘                   └──────────────────┘
```

Test réel dans le laboratoire (CRS 4.30.0, ModSecurity v3.0.17) — une requête légitime passe, deux attaques sont bloquées :

```bash
# manager1 — WAF conteneur en reverse proxy devant un backend nginx
docker network create wafnet
docker run -d --name backend --network wafnet nginx:1.28-alpine
docker run -d --name waf --network wafnet -p 8080:8080 \
  -e BACKEND=http://backend:80 -e MODSEC_RULE_ENGINE=On -e PARANOIA=1 \
  owasp/modsecurity-crs:nginx-alpine

curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/                       # légitime
curl -s -o /dev/null -w "%{http_code}\n" "http://localhost:8080/?id=1%27%20OR%20%271%27=%271"  # SQLi
curl -s -o /dev/null -w "%{http_code}\n" "http://localhost:8080/?file=../../etc/passwd"        # traversal
```

```
200
403
403
```

```
# docker logs waf — la règle CRS qui a bloqué l'injection SQL
ModSecurity: Access denied with code 403 (phase 2).
  SQL Injection Attack Detected via libinjection
  [id "942100"] [msg "..."] [ver "OWASP_CRS/4.30.0"]
  Matched Data: 1' OR '1'='1 found within ARGS:id
  Inbound Anomaly Score Exceeded (Total Score: 5)
```

**Avantages et inconvénients des deux architectures**

| Critère | A — nginx+ModSec sur l'**hôte** | B — conteneur **WAF** |
|---|---|---|
| **Déploiement** | Paquets système à installer et maintenir sur chaque hôte | `docker run` / un service de plus dans la stack |
| **Portabilité** | Dépend de l'OS de l'hôte | Image identique partout (poste, CI, prod) |
| **Isolation** | Le WAF partage l'hôte avec le daemon | Le WAF est **isolé** dans son conteneur (moindre privilège applicable) |
| **Mise à l'échelle** | Un WAF par hôte | Répliqué comme un service Swarm, derrière le *routing mesh* (chapitre 6-7) |
| **Versions / rollback** | `apt upgrade`, redémarrage nginx | Changement de tag d'image, mise à jour progressive |
| **Couverture** | Protège **tout** ce qui passe par le proxy de l'hôte | Protège les services qu'on place **derrière lui** |
| **TLS / terminaison** | Naturelle sur l'hôte (point d'entrée réseau) | À gérer dans la stack (WAF ou proxy en amont) |
| **Idéal pour** | Un hôte unique, un parc déjà géré par configuration (Ansible…) | Un cluster, une approche « tout conteneur », Compose/Swarm |

> 💡 On combine souvent un WAF **conteneur B** avec un **ingress** / répartiteur (Traefik, chapitre 7) qui termine le TLS et route vers le WAF, lui-même devant l'application. Le même moteur ModSecurity existe aussi intégré à **Traefik** (plugin) ou en service dédié (Coraza, réécriture Go de ModSecurity).

> ⚠️ Un WAF se **règle**. Démarrez en mode **détection seule** (`MODSEC_RULE_ENGINE=DetectionOnly`) pour mesurer les **faux positifs** sur le trafic réel, ajustez les règles ou le niveau de paranoïa, **puis** passez en blocage (`On`). Un WAF mal réglé bloque des utilisateurs légitimes ou, à l'inverse, laisse tout passer.

> ⚠️ Un WAF **atténue**, il ne **corrige pas**. Il arrête des attaques **génériques** (injection SQL, XSS, *path traversal*), mais ne protège **pas** contre les failles de **logique applicative** : **IDOR** (*Insecure Direct Object Reference* — accéder à l'objet d'un autre utilisateur en changeant un identifiant), contrôle d'accès cassé, failles propres au **framework** ou au **langage** (PHP…), ou une **exécution de code à distance** (*RCE*) dans le code métier. Ces failles-là se **corrigent dans le code** et se **valident par un test dédié** ; le WAF reste une couche de défense en profondeur, jamais un substitut au correctif. En cas de faille grave suspectée dans le code applicatif (RCE, IDOR…), on la **signale** pour correction et test de validation — on ne l'exploite pas sur un environnement partagé.

### 8.6.3. Détection à l'exécution : Falco

Wazuh (8.6.1) voit les **actions Docker** (création, `exec`, `--privileged`) et les **journaux** que les applications veulent bien écrire. Il ne voit pas ce qu'un attaquant fait **à l'intérieur** d'un conteneur déjà compromis : ouvrir `/etc/shadow`, déposer un binaire puis l'exécuter, installer un outil… Aucune de ces actions ne passe par l'API Docker, et aucune n'apparaît dans les journaux de l'application.

**Falco** comble ce manque. C'est un outil libre de **détection d'intrusion à l'exécution** (*runtime security*), projet *graduated* de la CNCF (comme Kubernetes et Prometheus). Il observe **les appels système** de tous les processus de l'hôte, conteneurs compris, et les compare à des **règles**. Quand une règle correspond, il lève une **alerte**.

```
 ┌───────────── conteneur web ─────────────┐
 │  sh ─▶ cat /etc/shadow                  │
 └──────────────────┬──────────────────────┘
                    │ appel système open()
 ═══════════════════▼═══════════════ noyau Linux (partagé) ═══════
          sonde eBPF de Falco (lit les événements, ne bloque rien)
                    │
                    ▼
 ┌──────────────────────────────────┐   alerte   ┌──────────────────┐
 │ moteur Falco                     │ ─────────▶ │ stdout, fichier, │
 │ règles + contexte (nom du        │            │ HTTP, Falcosidekick│
 │ conteneur, image… via le socket) │            │ → Slack, SIEM…   │
 └──────────────────────────────────┘            └──────────────────┘
```

- **Comment voit-il tout ?** Les conteneurs **partagent le noyau** de l'hôte (partie 1, chapitre 1) : chaque appel système d'un conteneur passe par ce noyau. Falco y charge une petite sonde **eBPF** (*extended Berkeley Packet Filter* : programme vérifié et exécuté dans le noyau, sans module à compiler). Depuis Falco 0.38, la sonde par défaut est la sonde **eBPF moderne** (*modern eBPF*), intégrée au binaire, qui exige un noyau ≥ 5.8.
- **Comment sait-il quel conteneur ?** Il lit le **socket Docker** (ou containerd, CRI-O, Podman) pour associer chaque processus à un **nom de conteneur** et à une **image**.
- **Il détecte, il ne bloque pas.** Comme Wazuh, Falco **alerte**. Le blocage reste le rôle de seccomp, AppArmor et des *capabilities* (8.1).

#### Lancer Falco en conteneur

Falco s'installe en paquet sur l'hôte ou se lance **en conteneur** :

```bash
# manager1 — Falco en conteneur, avec la sonde eBPF moderne (par défaut)
docker run -d --name falco --privileged \
  -v /var/run/docker.sock:/host/var/run/docker.sock \
  -v /proc:/host/proc:ro \
  -v /etc:/host/etc:ro \
  falcosecurity/falco:0.45.2
#   --privileged         : charger un programme eBPF dans le noyau exige des droits élevés
#   docker.sock          : retrouver le nom du conteneur et de l'image de chaque processus
#   /proc, /etc (ro)     : lire les processus et les informations de l'hôte

docker logs falco 2>&1 | grep -E "Falco version|Loading rules|modern BPF"
```

```
2026-11-30T13:10:17+0000: Falco version: 0.45.2 (x86_64)
2026-11-30T13:10:17+0000: Loading rules from:
2026-11-30T13:10:17+0000: Opening 'syscall' source with modern BPF probe.
```

> ⚠️ Vous avez bien lu : on vient de lancer un conteneur `--privileged` avec le **socket Docker**, deux choses déconseillées en 8.1.3. Un agent de détection noyau est l'**exception** qui confirme la règle : il doit voir **tout** l'hôte. Traitez-le comme un composant de l'hôte (image épinglée, origine vérifiée, accès restreint). On peut aussi retirer `--privileged` au profit de *capabilities* ciblées : `--cap-drop all --cap-add sys_admin --cap-add sys_resource --cap-add sys_ptrace --security-opt apparmor=unconfined` (testé sur le laboratoire). Le gain reste limité : `SYS_ADMIN` est déjà très puissant.

> 💡 Au démarrage, le journal peut afficher des avertissements `libbpf: failed to create tracepoint 'syscalls/sys_enter_…'` suivis de `Detection will continue to work`. Ils concernent une protection secondaire (contre les attaques *TOCTOU*) qui demande l'accès au *tracefs* du noyau. Ils sont sans effet sur la détection.

#### Les règles par défaut à l'épreuve

L'image embarque un jeu de règles **stable** (`/etc/falco/falco_rules.yaml`, 25 règles en 0.45). Jouons le rôle d'un attaquant dans un conteneur nginx :

```bash
# manager1 — une cible
docker run -d --name web nginx:1.28-alpine

# 1. Lire un fichier sensible (hachages des mots de passe)
docker exec web cat /etc/shadow > /dev/null
# 2. Ouvrir un shell interactif (avec terminal) dans le conteneur
docker exec -it web sh -c "echo shell interactif"
# 3. Déposer un binaire qui n'est pas dans l'image, puis l'exécuter
docker exec web sh -c 'cp /bin/busybox /tmp/ls && /tmp/ls /tmp'
# 4. Chercher des clés privées
docker exec web find / -name id_rsa

docker logs falco 2>&1 | grep -E "^[0-9T:.+-]+: (Notice|Warning|Critical)"
```

```
2026-11-30T13:10:31.944964900+0000: Warning Sensitive file opened for reading by non-trusted program | file=/etc/shadow … evt_type=open user=root … process=cat … command=cat /etc/shadow terminal=0 container_id=44259ff3f322 container_name=web container_image_repository=nginx container_image_tag=1.28-alpine …
2026-11-30T13:10:31.989766494+0000: Notice A shell was spawned in a container with an attached terminal | evt_type=execve user=root … process=sh … command=sh -c echo shell interactif terminal=34816 exe_flags=EXE_WRITABLE|EXE_LOWER_LAYER … container_name=web …
2026-11-30T13:10:45.192446913+0000: Critical Executing binary not part of base image | proc_exe=/tmp/ls … process=ls proc_exepath=/tmp/ls … command=ls /tmp … exe_flags=EXE_WRITABLE|EXE_UPPER_LAYER … container_name=web …
2026-11-30T13:10:32.090474670+0000: Warning Grep private keys or passwords activities found | evt_type=execve … process=find … command=find / -name id_rsa … container_name=web …
```

(lignes raccourcies par `…` : chaque alerte porte aussi le parent du processus, l'UID, l'identifiant et le tag de l'image)

**Constat** : quatre actions, quatre alertes, chacune avec sa **priorité**, le **processus**, la **commande** et le **conteneur**. Aucune ne serait visible dans `docker logs web` ni dans les événements Docker.

| Règle (nom dans `falco_rules.yaml`) | Ce qu'elle détecte | Priorité |
|---|---|---|
| `Read sensitive file untrusted` | Lecture de `/etc/shadow`, `/etc/sudoers`… par un programme non prévu | Warning |
| `Terminal shell in container` | Shell avec terminal dans un conteneur (`docker exec -it … sh`) | Notice |
| `Drop and execute new binary in container` | Exécution d'un fichier **absent de l'image** (couche supérieure, `EXE_UPPER_LAYER`) | Critical |
| `Search Private Keys or Passwords` | `find` / `grep` à la recherche de clés (`id_rsa`…) | Warning |
| `Netcat Remote Code Execution in Container` | `nc -e` : ouverture d'un *reverse shell* | Warning |
| `Detect release_agent File Container Escapes` | Écriture dans `release_agent` des cgroups : technique d'**évasion** (chapitre 99) | Critical |

> 💡 Le binaire déposé est une simple copie de `busybox` renommée `ls` : son contenu est légitime, mais il **n'existait pas dans l'image**. Le drapeau `EXE_UPPER_LAYER` vient directement du système de fichiers en couches (partie 1, chapitre 6) : un binaire de l'image est dans une couche **inférieure** (*lower*) ; un binaire écrit après le démarrage est dans la couche **supérieure** (*upper*), modifiable. Un conteneur immuable n'a aucune raison d'exécuter un tel fichier. C'est aussi l'intérêt de `--read-only` (8.3) : l'attaque échoue avant même d'être détectée.

#### Écrire une règle

Une règle Falco est un document YAML. Sa `condition` s'écrit avec des **champs** (`proc.name`, `container.name`, `fd.name`, `user.name`…) et des **macros** prêtes à l'emploi (`spawned_process`, `container`, `open_read`…). Exemple : alerter quand on installe un paquet dans un conteneur en cours d'exécution, ce qui trahit une **dérive** (*drift*) par rapport à l'image.

```yaml
# ~/demos/avance/08/falco/regles-formation.yaml
- rule: Gestionnaire de paquets dans un conteneur
  desc: Un gestionnaire de paquets est lancé dans un conteneur en cours d'exécution
  condition: >                                # vraie si…
    spawned_process and container             # … un processus démarre, dans un conteneur,
    and proc.name in (apk, apt, apt-get, dpkg, yum, dnf, pip, pip3)   # … et c'est un gestionnaire de paquets
  output: >                                   # message, avec des champs %… remplacés
    Paquet installé à chaud (conteneur=%container.name image=%container.image.repository
    commande=%proc.cmdline utilisateur=%user.name)
  priority: WARNING                           # EMERGENCY … CRITICAL, WARNING, NOTICE … DEBUG
  tags: [container, drift, formation]
```

On la monte dans `/etc/falco/rules.d/` (chargé automatiquement), et l'on demande une sortie **JSON**, plus facile à traiter :

```bash
# manager1 — dans ~/demos/avance/08/falco/
docker rm -f falco
docker run -d --name falco --privileged \
  -v /var/run/docker.sock:/host/var/run/docker.sock \
  -v /proc:/host/proc:ro -v /etc:/host/etc:ro \
  -v "$PWD/regles-formation.yaml:/etc/falco/rules.d/regles-formation.yaml:ro" \
  falcosecurity/falco:0.45.2 falco -o json_output=true   # -o : surcharger une option de falco.yaml

docker exec web apk add --no-cache curl
docker logs falco 2>&1 | grep '^{' | jq '{rule, priority, output_fields}'
```

```json
{
  "rule": "Gestionnaire de paquets dans un conteneur",
  "priority": "Warning",
  "output_fields": {
    "container.id": "44259ff3f322",
    "container.image.repository": "nginx",
    "container.image.tag": "1.28-alpine",
    "container.name": "web",
    "evt.time.iso8601": 1796044259585436416,
    "k8s.ns.name": null,
    "k8s.pod.name": null,
    "proc.cmdline": "apk add --no-cache curl",
    "user.name": "root"
  }
}
```

**Constat** : la règle personnalisée est chargée (`/etc/falco/rules.d/regles-formation.yaml | schema validation: ok` au démarrage) et se déclenche. Le JSON s'envoie tel quel à un SIEM.

#### Acheminer les alertes

Écrire sur `stdout` suffit pour une démonstration. En exploitation, on dirige les alertes vers un outil qui les **conserve** et **prévient** :

| Sortie (`falco.yaml`) | Usage |
|---|---|
| `stdout_output` | Journal du conteneur : récupéré par le driver de logs, donc par **Wazuh** ou **Loki** (chapitre 9) |
| `file_output` | Fichier JSON surveillé par un agent (Wazuh `<localfile>`) |
| `http_output` | Envoi HTTP vers un récepteur, en général **Falcosidekick** |
| `program_output` | Passer l'alerte à un programme (script, `curl`…) |

**Falcosidekick** (`falcosecurity/falcosidekick`) est le compagnon officiel de Falco. Il reçoit les alertes en HTTP et les **relaie** vers plus de 50 destinations : messagerie (Slack, Teams, Mattermost), Alertmanager, Loki, Elasticsearch, webhook… Il peut aussi déclencher une **réponse** automatique, comme arrêter le conteneur fautif.

| | Wazuh (8.6.1) | Falco (8.6.3) |
|---|---|---|
| **Source** | Événements de l'API Docker, journaux, fichiers de l'hôte | **Appels système** du noyau (eBPF) |
| **Voit** | « Qui a lancé quoi avec Docker ? », « Que disent les journaux ? » | « Que **fait** chaque processus dans le conteneur ? » |
| **Exemple** | Conteneur lancé en `--privileged`, `docker exec` en production | `cat /etc/shadow`, binaire déposé puis exécuté, *reverse shell* |
| **Rôle** | SIEM : collecte, corrélation, archivage, conformité | Capteur temps réel, **sans stockage** |
| **Ensemble** | Wazuh **reçoit** les alertes de Falco (fichier ou Falcosidekick) et les corrèle avec le reste | |

> 📌 **À retenir** : **Falco** observe les **appels système** grâce à une sonde **eBPF** et confronte chaque action des conteneurs à des **règles** (`condition`, `output`, `priority`). Il voit ce que ni l'API Docker ni les journaux ne montrent (fichier sensible lu, shell interactif, binaire absent de l'image, paquet installé à chaud). Il **alerte** sans bloquer ; ses alertes partent vers un SIEM (Wazuh) ou Falcosidekick.

> ⚠️ Comme un WAF, Falco se **règle**. Les règles par défaut produisent des **faux positifs** (un `docker exec -it` légitime d'un administrateur déclenche `Terminal shell in container`). Ajoutez des **exceptions** (`exceptions:` ou une macro surchargée dans `rules.d/`) plutôt que de désactiver la règle entière, et observez une période de rodage avant de brancher des alertes d'astreinte.

---

## Résumé

- **Moindre privilège** : root dans le conteneur = root sur l'hôte (sans *userns*). Réduisez en couches — utilisateur **non-root** (`USER`, `--user`, UID numérique haut), `no-new-privileges` contre l'escalade setuid, **`--cap-drop ALL`** puis `--cap-add` du strict nécessaire (nginx : CHOWN, SETUID, SETGID).
- **Jamais** `--privileged` (toutes capabilities, seccomp et AppArmor désactivés, tous les périphériques → évasion vers l'hôte) ni le **socket Docker** monté dans un conteneur (contrôle total, même en `:ro`) : utilisez `--device`, `--cap-add`, un proxy de socket filtrant.
- **seccomp** (filtre d'appels système) et le *LSM* (**AppArmor** sous Debian/Ubuntu avec `docker-default`, **SELinux** sous RHEL/Rocky avec le type `container_t` et les catégories MCS) sont actifs par défaut : ne les désactivez pas, écrivez des profils ciblés. Sous SELinux, un *bind mount* se réétiquette avec `:z`/`:Z` plutôt que de désactiver le label. Docker 29 a durci seccomp (29.4.x) et permet de configurer le modèle AppArmor par défaut (29.8).
- **Rootless** : daemon **et** conteneurs en utilisateur non privilégié (*user namespaces*), ce qui supprime le risque « évasion → root hôte ». Limites : ports < 1024, réseau plus lent, overlay/Swarm restreints. Docker 29 : réseau `gvisor-tap-vsock` par défaut (29.5). À distinguer de `userns-remap` (daemon encore root).
- **Read-only** (`--read-only`) + **tmpfs** ciblés (avec `noexec`, `size`) figent le conteneur et transforment toute écriture imprévue en erreur.
- **Variables d'environnement** : à proscrire pour les secrets (fuite par `inspect`, `/proc/environ`, logs, couches d'image). **Secrets Swarm** : chiffrés dans le Raft, montés en fichier tmpfs read-only, distribués au besoin, immuables (rotation = nouveau secret + `update`). **Configs** : idem pour le non-sensible, montables partout. **Compose** : secrets par fichier, convention `_FILE`.
- **Gestionnaires externes** (**Vault**) : contrôle d'accès fin, audit, secrets **dynamiques** (bail court), chiffrement à la demande ; l'appli s'authentifie (AppRole) et reçoit un jeton court. **HSM** : clés qui ne sortent jamais du matériel (PKCS#11) ; **SoftHSM** = HSM virtuel pour tests ; physique = Luna, YubiHSM, CloudHSM. Auto-unseal de Vault par HSM.
- **Signature / provenance** : **DCT retiré du CLI en Docker 29** (Notary déprécié) → **Cosign** (par clé ou keyless via Fulcio/Rekor), signature stockée dans le registry, vérifiée à l'admission. **SBOM** (quoi) + **attestation de provenance** SLSA (comment), produites par BuildKit dans l'index OCI.
- **Sécurité en exploitation** (défense en profondeur) : **détecter** et **filtrer** en plus de prévenir. **Wazuh** (SIEM/HIDS) alimenté par les **événements du daemon** (module *docker-listener*, repère `--privileged`/`exec`) **et** les **journaux** des conteneurs (`json-file`, `syslog`/`gelf`) : il **observe**, ne bloque pas. **WAF** **ModSecurity + CRS OWASP** (score d'anomalie, niveaux de paranoïa) : **sur l'hôte** (nginx reverse proxy — un par hôte, dépend de l'OS) ou en **conteneur** (portable, isolé, répliquable en Swarm). Démarrer en **DetectionOnly** pour régler les faux positifs, puis **On**. **Falco** observe les **appels système** (sonde **eBPF**) et confronte chaque action des conteneurs à des **règles** YAML (`condition`, `output`, `priority`) : shell interactif, `/etc/shadow` lu, binaire absent de l'image (`EXE_UPPER_LAYER`), paquet installé à chaud. Il alerte sans bloquer ; ses alertes (JSON) partent vers Wazuh ou **Falcosidekick**. À ne pas confondre avec l'observabilité du chapitre 9.

---

## Glossaire

| Terme | Définition |
|---|---|
| **AppArmor** | Module de sécurité Linux (*LSM*) qui restreint l'accès aux fichiers et ressources ; profil Docker par défaut : `docker-default` |
| **AppRole** | Méthode d'authentification de Vault par identifiant de rôle + secret, destinée aux applications |
| **Attestation** | Document (signé ou non) attaché à une image, décrivant sa construction (provenance) ou son contenu (SBOM) |
| **Capability** | Droit « root » unitaire (chown, net_admin…) qu'on accorde ou retire indépendamment |
| **Cosign** | Outil Sigstore de signature et de vérification d'images OCI (par clé ou *keyless*) |
| **Config** (Swarm) | Objet du cluster contenant un fichier **non sensible**, monté en lecture seule dans les conteneurs |
| **CRS** (*OWASP Core Rule Set*) | Jeu de règles générique pour ModSecurity contre les attaques du Top 10 OWASP (score d'anomalie, niveaux de paranoïa) |
| **eBPF** (*extended Berkeley Packet Filter*) | Mécanisme du noyau Linux qui exécute de petits programmes vérifiés dans le noyau, sans module ; utilisé par Falco pour lire les appels système |
| **DCT** (*Docker Content Trust*) | Ancien mécanisme de signature de Docker (Notary/TUF), **retiré du CLI en Docker 29** |
| **Défense en profondeur** | Empiler plusieurs couches de sécurité (prévention, détection, filtrage) pour qu'aucune faille unique ne soit fatale |
| **Falco** | Outil libre (CNCF) de détection d'intrusion **à l'exécution** : observe les appels système et lève des alertes selon des règles |
| **Falcosidekick** | Compagnon de Falco qui relaie ses alertes vers plus de 50 destinations (Slack, Alertmanager, Loki, webhook…) |
| **HIDS** | *Host-based Intrusion Detection System* : détection d'intrusion sur un hôte (fichiers, processus, journaux) |
| **HSM** (*Hardware Security Module*) | Appareil qui génère et conserve des clés sans jamais les laisser sortir ; interface PKCS#11 |
| **Keyless** | Signature Cosign sans clé durable : certificat éphémère (Fulcio) + identité OIDC + journal Rekor |
| **LSM** (*Linux Security Module*) | Cadre du noyau pour le contrôle d'accès obligatoire ; principales implémentations : AppArmor, SELinux |
| **MAC** (*Mandatory Access Control*) | Contrôle d'accès obligatoire imposé par le noyau, que même `root` dans le conteneur ne contourne pas |
| **MCS** (*Multi-Category Security*) | Catégories SELinux uniques par conteneur, qui isolent les conteneurs entre eux |
| **ModSecurity** | Moteur de WAF libre (v3 = *libmodsecurity*) ; s'intègre à nginx/Apache via un connecteur |
| **Moindre privilège** | Principe : n'accorder que les droits strictement nécessaires |
| **`no-new-privileges`** | Option qui interdit à un processus de gagner des privilèges (binaire setuid) |
| **PKCS#11** | Interface standard de dialogue avec un jeton cryptographique ou un HSM |
| **Rootless** | Mode où le daemon Docker et les conteneurs tournent sous un utilisateur non privilégié |
| **SBOM** (*Software Bill of Materials*) | Nomenclature de tous les composants logiciels d'une image |
| **Secret** (Swarm) | Objet du cluster contenant une donnée **sensible**, chiffrée dans le Raft, montée en fichier tmpfs read-only |
| **seccomp** | Filtre des appels système autorisés pour un processus ; profil Docker par défaut : `builtin` |
| **SELinux** | *LSM* par défaut des distributions Red Hat (RHEL, Rocky, Fedora) : MAC par **étiquettes** (type `container_t`, catégories MCS) ; *bind mounts* réétiquetés par `:z`/`:Z` |
| **SIEM** | *Security Information and Event Management* : collecte, corrèle et archive les journaux de sécurité, lève des alertes |
| **SLSA** | Cadre de niveaux de garantie sur la chaîne de construction d'un logiciel |
| **SoftHSM** | Implémentation **logicielle** de PKCS#11 : un HSM virtuel pour le développement et les tests |
| **User namespace** | Espace de noms qui remappe les UID/GID : root dans le conteneur ≠ root sur l'hôte |
| **Vault** | Gestionnaire de secrets de HashiCorp : stockage chiffré, API authentifiée, secrets dynamiques, audit |
| **WAF** (*Web Application Firewall*) | Pare-feu qui inspecte le trafic HTTP et bloque les attaques web avant l'application |
| **Wazuh** | Plateforme libre de sécurité (SIEM + HIDS) : agents, règles, alertes, FIM, SCA/CIS |
| **`--privileged`** | Option qui désactive l'essentiel de l'isolation (toutes capabilities, pas de seccomp/AppArmor, tous périphériques) |

---

## Travaux pratiques

> Prérequis : les trois VM. Les TP 1 à 4, 7 et 8 se font sur un nœud seul (`manager1` suffit) ; les TP 5 et 6 utilisent le cluster Swarm `manager1` + `worker1`, `worker2` (initialisez-le si besoin, voir chapitre 5). Les images (`alpine:3.22`, `nginx:1.28-alpine`, `debian:bookworm-slim`, `docker:29-cli`, `hashicorp/vault:1.20`, `ghcr.io/sigstore/cosign/cosign:v2.6.1`, `registry:3`, `formation/hsm:1`, `owasp/modsecurity-crs:nginx-alpine`, `falcosecurity/falco:0.45.2`) sont pré-téléchargées, et les fichiers sont dans `~/demos/avance/08/`.
>
> Solutions : [Exercices/08_Securite.md](Exercices/08_Securite.md)

### TP 1 — Utilisateur et escalade

1. Montrez qu'un conteneur « anodin » peut écrire dans `/etc` de l'hôte en tant que root. Expliquez pourquoi.
2. Lancez `alpine` avec `--user 4242`. Que valent `id`, `whoami`, `$HOME` ? Pourquoi le conteneur tourne-t-il quand même ?
3. Dans `debian:bookworm-slim`, créez un binaire `id` **setuid root** et exécutez-le en tant que `nobody`, d'abord sans option, puis avec `--security-opt no-new-privileges`. Comparez l'`euid`.
4. Forcez `nginx:1.28-alpine` à tourner en `--user 1000`. Que se passe-t-il, et pourquoi ?

### TP 2 — Capabilities

1. Affichez les capabilities effectives d'un conteneur par défaut et décodez-les (`capsh`). Combien y en a-t-il ?
2. Avec `--cap-drop ALL`, tentez un `chown`. Tentez un `ping` vers une autre VM : fonctionne-t-il ? Expliquez.
3. Créez une interface `dummy0` dans un conteneur, sans puis avec `--cap-add NET_ADMIN`.
4. Faites tourner `nginx:1.28-alpine` avec `--cap-drop ALL`, puis trouvez le **jeu minimal** de capabilities pour qu'il serve une page.

### TP 3 — privileged et socket Docker

1. Comparez un conteneur normal et un conteneur `--privileged` : capabilities, profil AppArmor, seccomp, nombre d'entrées dans `/dev`.
2. Depuis un conteneur `--privileged --pid=host`, obtenez un shell dans le contexte de l'hôte (`nsenter`) et affichez le nom d'hôte. Concluez.
3. Lancez `docker:29-cli` avec le socket Docker monté **en lecture seule**, et faites-lui démarrer un autre conteneur qui monte `/` de l'hôte. Le `:ro` a-t-il protégé quoi que ce soit ?
4. Proposez, pour un outil qui a seulement besoin de **lister** les conteneurs, une solution plus sûre que monter le socket.

### TP 4 — Durcissement, secrets Compose, Vault et HSM

1. Lancez `nginx:1.28-alpine` entièrement durci : non-root impossible ici, donc `--read-only`, les deux `--tmpfs` nécessaires, `--cap-drop ALL` + le minimum, `no-new-privileges`. Vérifiez qu'il sert une page.
2. Montrez qu'un secret passé par `-e` fuit dans `docker inspect` et dans `/proc/1/environ`. Récrivez le lancement en montant le secret via un fichier (Compose, `~/demos/avance/08/secrets/`).
3. Démarrez un Vault de développement. Rangez un secret, écrivez une politique en lecture seule, créez un rôle AppRole, authentifiez-vous et vérifiez que le jeton obtenu **lit** mais ne **peut pas écrire**.
4. Dans un conteneur `formation/hsm:1`, initialisez un jeton SoftHSM, générez une clé RSA, signez une donnée, puis tentez d'extraire la clé privée. Que démontre l'échec de l'extraction ?

### TP 5 — Secrets et configs Swarm

1. Créez un secret `db_password` et une config `app_conf`. Vérifiez que `docker secret inspect` ne révèle pas la valeur, mais que `docker config inspect` montre bien le contenu de la config.
2. Déployez un service avec le secret (cible, `uid`, `gid`, `mode 0400`) et la config (montée dans `/etc/`). Vérifiez les droits et le type de montage dans le conteneur.
3. Tentez de recréer le secret avec une autre valeur. Que se passe-t-il ? Décrivez la procédure de **rotation**.
4. Sur quel(s) nœud(s) le secret est-il réellement présent ? Déplacez la tâche et vérifiez.

### TP 6 — Signature d'images avec Cosign

1. Poussez `alpine:3.22` dans le registry local sous `localhost:5000/alpine:1`. Générez une paire de clés Cosign et signez l'image. Où va la signature ?
2. Vérifiez la signature avec la bonne clé publique, puis avec une autre clé. Comparez les messages.
3. Vérifiez que `docker trust` n'existe plus sur Docker 29. Expliquez ce qui a changé et par quoi le remplacer.
4. (Bonus) Inspectez l'index OCI d'une image construite avec `--sbom=true --provenance=mode=max` : repérez les manifestes d'attestation.

### TP 7 — Détection (Wazuh) et pare-feu applicatif (WAF)

1. **Wazuh (détection)** : citez les **deux** sources qui alimentent Wazuh pour surveiller Docker, et un exemple d'action suspecte détectée par chacune. Pourquoi l'agent reste-t-il **sur l'hôte** avec un accès **lecture seule** au socket ? En quoi Wazuh diffère-t-il de la pile du chapitre 9 (Prometheus/Loki) ?
2. **WAF conteneur** : déployez `owasp/modsecurity-crs:nginx-alpine` en reverse proxy (`BACKEND`, `MODSEC_RULE_ENGINE=On`) devant un backend `nginx:1.28-alpine` sur un réseau dédié. Vérifiez qu'une requête légitime renvoie `200`.
3. Envoyez une **injection SQL** et un **path traversal** dans un paramètre d'URL. Quel code HTTP obtenez-vous ? Retrouvez dans `docker logs` la **règle CRS** déclenchée et le **score d'anomalie**.
4. **Architectures** : comparez le WAF **conteneur** au WAF **nginx + ModSecurity sur l'hôte** (reverse proxy). Donnez deux avantages de chaque. Pourquoi démarre-t-on un WAF en `DetectionOnly` avant de le passer en `On` ?

### TP 8 — Détection à l'exécution avec Falco

1. Lancez Falco en conteneur (`falcosecurity/falco:0.45.2`, sonde eBPF moderne). Vérifiez dans son journal la version et la sonde utilisée. Pourquoi ce conteneur a-t-il besoin de `--privileged` et du socket Docker, alors que la section 8.1.3 les déconseille ?
2. Dans un conteneur `nginx:1.28-alpine` nommé `web`, lisez `/etc/shadow`, ouvrez un shell avec terminal (`docker exec -it`), puis copiez `/bin/busybox` en `/tmp/ls` et exécutez-le. Quelles règles se déclenchent, avec quelle priorité ? Ces actions apparaissent-elles dans `docker logs web` ?
3. Relancez Falco avec la règle `~/demos/avance/08/falco/regles-formation.yaml` (montée dans `/etc/falco/rules.d/`) et la sortie JSON. Installez `curl` avec `apk` dans `web` et extrayez avec `jq` le nom de la règle, le conteneur et la commande.
4. Comparez Falco et Wazuh : source des données, ce que chacun voit, et comment les faire travailler ensemble.

### Nettoyage

Supprimez les conteneurs, services, secrets et configs créés (`docker rm -f`, `docker service rm`, `docker secret rm`, `docker config rm`), le réseau et les conteneurs du WAF (`docker rm -f waf backend`, `docker network rm wafnet`), les conteneurs de Falco (`docker rm -f falco web`), le registry local, le serveur Vault, les clés Cosign et les fichiers temporaires. Si vous avez installé Docker rootless, désinstallez-le (`dockerd-rootless-setuptool.sh uninstall`). `vagrant provision --provision-with demo` remet tout en état.

---

➡️ **Chapitre suivant** : [9. Monitoring / Observabilité](09_Monitoring.md)
