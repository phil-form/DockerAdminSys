# Chapitre 15 — Kubernetes

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous saurez :
> - décrire l'**architecture** de Kubernetes (plan de contrôle, nœuds) et le rôle de ses composants ;
> - expliquer le lien entre Kubernetes, le **CRI**, **containerd** et vos images **Docker/OCI** ;
> - monter un **cluster de test** (k3s, kind, minikube) ;
> - créer et manipuler les objets fondamentaux : **Pods**, **Deployments**, **Services**, **Namespaces**, **labels** ;
> - gérer la **configuration** et le **stockage** : ConfigMaps, Secrets, Volumes, PV/PVC ;
> - exploiter un cluster avec **`kubectl`** : mises à jour progressives, *rollback*, sondes, *requests*/*limits*, **Ingress** ;
> - faire la **correspondance** entre Compose, Swarm et Kubernetes, et migrer un fichier Compose avec **Kompose**.

> 💡 Prérequis : toute la partie 2, en particulier les chapitres 4 (pods, stateless, patterns), 6 (Swarm : répliques, mise à jour progressive), 7 (réseau overlay, *ingress mesh*), 8 (secrets et configs), 11 (limites de ressources) et 14 (pods Podman, `kube play`). Les démonstrations utilisent un cluster **k3s** sur `manager1`. Fichiers dans `~/demos/avance/15/`.

---

## Sommaire

- [Kubernetes, l'orchestrateur de référence](#kubernetes-lorchestrateur-de-référence)
- [15.1. Architecture](#151-architecture)
  - [15.1.1. Plan de contrôle et nœuds](#1511-plan-de-contrôle-et-nœuds)
  - [15.1.2. Runtime de conteneurs (CRI, containerd) et images Docker](#1512-runtime-de-conteneurs-cri-containerd-et-images-docker)
  - [15.1.3. Distributions et cluster de test (k3s, kind, minikube)](#1513-distributions-et-cluster-de-test-k3s-kind-minikube)
- [15.2. Objets fondamentaux](#152-objets-fondamentaux)
  - [15.2.1. Pods](#1521-pods)
  - [15.2.2. Deployments et ReplicaSets](#1522-deployments-et-replicasets)
  - [15.2.3. Services (ClusterIP, NodePort, LoadBalancer)](#1523-services-clusterip-nodeport-loadbalancer)
  - [15.2.4. Namespaces et labels](#1524-namespaces-et-labels)
- [15.3. Configuration et stockage](#153-configuration-et-stockage)
  - [15.3.1. ConfigMaps et Secrets](#1531-configmaps-et-secrets)
  - [15.3.2. Volumes, PersistentVolumes et PersistentVolumeClaims](#1532-volumes-persistentvolumes-et-persistentvolumeclaims)
- [15.4. Exploitation](#154-exploitation)
  - [15.4.1. `kubectl` : `apply`, `get`, `describe`, `logs`, `exec`](#1541-kubectl--apply-get-describe-logs-exec)
  - [15.4.2. Mises à jour progressives et rollback](#1542-mises-à-jour-progressives-et-rollback)
  - [15.4.3. Sondes (liveness, readiness), requests et limits](#1543-sondes-liveness-readiness-requests-et-limits)
  - [15.4.4. Ingress](#1544-ingress)
- [15.5. De Docker à Kubernetes](#155-de-docker-à-kubernetes)
  - [15.5.1. Correspondance des concepts (Compose, Swarm, Kubernetes)](#1551-correspondance-des-concepts-compose-swarm-kubernetes)
  - [15.5.2. Migrer un fichier Compose (Kompose)](#1552-migrer-un-fichier-compose-kompose)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Kubernetes, l'orchestrateur de référence

**Kubernetes** (souvent abrégé **K8s**) est l'orchestrateur de conteneurs **standard de l'industrie**. Né chez Google en 2014, confié à la *Cloud Native Computing Foundation* (CNCF), il fait tourner des conteneurs sur un **cluster** de machines : il les place, les réplique, les redémarre, les met à jour, les expose et gère leur configuration et leur stockage — ce que fait Swarm ([chapitres 5-7](06_OrchestrationAvecDockerSwarm.md)), mais à une **échelle** et avec une **richesse** bien supérieures.

Tout ce que vous avez appris reste valable : Kubernetes exécute **vos images** (OCI, [chapitre 2](02_GestionAvanceeDesImages.md)), reprend les **patterns** du [chapitre 4](04_PatternsDArchitecture.md) (pods, sidecars, init containers, services sans état) comme **objets natifs**, et retrouve des notions de Swarm (répliques, mises à jour progressives, secrets, configs). Ce chapitre n'est pas un cours complet de Kubernetes — il en faudrait plusieurs — mais une **passerelle** : relier ce que vous savez de Docker aux concepts de Kubernetes, et savoir lire et écrire les objets de base.

> 📌 **À retenir** : Kubernetes n'est pas « autre chose » que Docker : c'est un **orchestrateur** qui exécute les **mêmes images** de conteneurs, avec un modèle **déclaratif** (on décrit l'état voulu, Kubernetes l'atteint et le maintient) beaucoup plus complet que Compose ou Swarm.

---

## 15.1. Architecture

### 15.1.1. Plan de contrôle et nœuds

Un cluster Kubernetes se divise en deux rôles : le **plan de contrôle** (*control plane*), qui **décide**, et les **nœuds** (*nodes*, ou *workers*), qui **exécutent** les conteneurs. (On retrouve la distinction manager/worker de Swarm, [chapitre 5](05_ClusterDocker.md).)

```
  ┌─────────────────── PLAN DE CONTRÔLE ───────────────────┐
  │  kube-apiserver   ← porte d'entrée (API REST), kubectl  │
  │  etcd             ← base clé-valeur : l'état du cluster  │
  │  kube-scheduler   ← choisit le nœud pour chaque pod      │
  │  controller-mgr   ← maintient l'état voulu (boucles)     │
  └───────────────────────────┬─────────────────────────────┘
                              │ API
      ┌───────────────────────┼───────────────────────┐
  ┌───▼──── nœud 1 ────┐  ┌───▼──── nœud 2 ────┐       │
  │  kubelet           │  │  kubelet           │  ← pilote les conteneurs du nœud
  │  kube-proxy        │  │  kube-proxy        │  ← règles réseau des Services
  │  containerd (CRI)  │  │  containerd (CRI)  │  ← exécute les conteneurs
  │  [ pods… ]         │  │  [ pods… ]         │
  └────────────────────┘  └────────────────────┘
```

| Composant | Rôle | Analogie Swarm |
|---|---|---|
| **kube-apiserver** | Unique point d'entrée : toute action passe par son API REST (c'est lui que `kubectl` appelle) | API du manager |
| **etcd** | Base de données clé-valeur qui stocke **tout l'état** du cluster (à sauvegarder, [chapitre 12](12_SauvegardeEtReprise.md)) | Journal Raft de Swarm |
| **kube-scheduler** | Décide **sur quel nœud** placer chaque nouveau pod (ressources, contraintes) | Planificateur de Swarm |
| **kube-controller-manager** | Boucles de réconciliation : compare l'état **voulu** et l'état **réel**, agit pour les faire coïncider | Réconciliation Swarm |
| **kubelet** | Agent sur **chaque nœud** : démarre/surveille les conteneurs demandés, remonte leur état | Agent Swarm du nœud |
| **kube-proxy** | Programme les règles réseau qui réalisent les **Services** | *Routing mesh* de Swarm |

Sur le cluster k3s du laboratoire (un seul nœud qui cumule les deux rôles), `kubectl` interroge l'API :

```bash
kubectl get nodes -o wide
kubectl cluster-info
```

```
NAME       STATUS   ROLES                  AGE   VERSION        CONTAINER-RUNTIME
manager1   Ready    control-plane,master   5m    v1.36.5+k3s1   containerd://2.3.4-k3s1.36

Kubernetes control plane is running at https://127.0.0.1:6443
CoreDNS is running at https://127.0.0.1:6443/api/v1/namespaces/kube-system/.../proxy
```

> 📌 **À retenir** : Kubernetes est **déclaratif** et repose sur des **boucles de réconciliation**. On ne dit pas « démarre ce conteneur » ; on **déclare** « je veux 3 répliques de cette image », et les contrôleurs s'arrangent en permanence pour que ce soit vrai — même après la panne d'un nœud.

---

### 15.1.2. Runtime de conteneurs (CRI, containerd) et images Docker

Kubernetes ne sait pas **lui-même** lancer un conteneur : il délègue à un **runtime** via une interface standard, la **CRI** (*Container Runtime Interface*). Le kubelet parle CRI ; en face, un runtime l'implémente — le plus courant est **containerd** (le même qui est sous Docker et sous le magasin d'images de Docker 29, [chapitre 2](02_GestionAvanceeDesImages.md)).

```
  kubelet ──CRI──► containerd ──► runc / crun ──► conteneur
```

```bash
kubectl get nodes -o wide --no-headers | awk '{print "runtime:", $NF}'
sudo k3s crictl version | grep -i runtime
```

```
runtime: containerd://2.3.4-k3s1.36
RuntimeName:  containerd
```

> **Ce qui a changé** : jusqu'à la **version 1.24** (2022), Kubernetes pouvait piloter Docker via une couche d'adaptation, le *dockershim*. Celui-ci a été **retiré** : Kubernetes parle désormais **directement** à un runtime CRI (containerd, CRI-O). Cela ne change **rien pour vos images** : construites avec Docker ou Podman, elles sont au format **OCI** et tournent sans modification. « Kubernetes n'utilise plus Docker » signifie seulement qu'il n'utilise plus le **démon** Docker comme runtime — pas qu'il rejette les images Docker.

> 💡 En pratique : vous continuez à **construire** vos images avec `docker build` (ou `podman build`), à les **pousser** dans un registre ([chapitre 3](03_RegistryPrive.md)), et Kubernetes les **tire** via containerd. La chaîne « build Docker → registre → run Kubernetes » est la norme.

---

### 15.1.3. Distributions et cluster de test (k3s, kind, minikube)

Installer Kubernetes « à la main » est complexe (*the hard way*). On utilise des **distributions** : gérées par un fournisseur de cloud (EKS, GKE, AKS) en production, ou **légères** pour apprendre et tester.

| Outil | Principe | Idéal pour |
|---|---|---|
| **k3s** | Distribution complète et **légère** (un binaire, containerd, Traefik, stockage inclus) | Postes, IoT, périphérie, labo (utilisé ici) |
| **kind** (*Kubernetes in Docker*) | Chaque nœud est un **conteneur Docker** | Tests d'intégration, CI |
| **minikube** | Un cluster dans une **VM** ou des conteneurs, avec modules (tableau de bord, Ingress) | Apprentissage sur poste |

Le laboratoire utilise **k3s** : un seul binaire installe un cluster complet, avec containerd, un contrôleur d'Ingress (**Traefik**) et une classe de stockage par défaut (`local-path`).

```bash
# Installation d'un cluster mono-nœud (sur manager1)
curl -sfL https://get.k3s.io | sudo sh -
kubectl get nodes
```

```
NAME       STATUS   ROLES                  AGE   VERSION
manager1   Ready    control-plane,master   30s   v1.36.5+k3s1
```

> 💡 `kubectl` lit sa configuration (adresse de l'API, certificats) dans un fichier **kubeconfig** (`~/.kube/config`, ou `/etc/rancher/k3s/k3s.yaml` pour k3s). C'est l'équivalent, pour Kubernetes, du contexte Docker ([chapitre 1](01_AdministrationDocker.md)).

---

## 15.2. Objets fondamentaux

Tout, dans Kubernetes, est un **objet** décrit en **YAML** (ou JSON) : on déclare un `kind` (Pod, Deployment, Service…), ses métadonnées (nom, **labels**) et sa `spec` (l'état voulu). On l'envoie à l'API avec `kubectl apply -f`.

### 15.2.1. Pods

Le **Pod** est la plus petite unité déployable : un ou plusieurs conteneurs qui **partagent le réseau et des volumes** — exactement le **pod** du [chapitre 4](04_PatternsDArchitecture.md) et de Podman ([chapitre 14](14_Podman.md)). Un pod tourne sur **un** nœud ; ses conteneurs se joignent par `localhost`.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: web
  labels: { app: web }
spec:
  containers:
    - name: nginx
      image: nginx:1.28-alpine
      ports:
        - containerPort: 80
```

> ⚠️ On ne crée **presque jamais** un Pod seul en production : un pod n'est **pas** redémarré s'il meurt, ni répliqué, ni mis à jour. On le laisse à un contrôleur de plus haut niveau — le **Deployment** — qui gère son cycle de vie. Le pod « nu » sert au test et au débogage.

---

### 15.2.2. Deployments et ReplicaSets

Le **Deployment** est l'objet qu'on manipule au quotidien pour une application sans état. Il décrit **combien** de répliques d'un pod on veut et **quelle image** ; il crée pour cela un **ReplicaSet** (qui maintient le bon **nombre** de pods), lequel crée les **Pods**.

```
  Deployment  ──►  ReplicaSet  ──►  Pod  Pod  Pod
  (image,          (maintient        (les conteneurs)
   répliques,       N répliques)
   stratégie)
```

```bash
kubectl -n demo create deployment web --image=nginx:1.28-alpine --replicas=3
kubectl -n demo get deploy,rs,pods
```

```
NAME                  READY   UP-TO-DATE   AVAILABLE
deployment.apps/web   3/3     3            3
NAME                             DESIRED   CURRENT   READY
replicaset.apps/web-6bbc9c7555   3         3         3
NAME                       READY   STATUS    RESTARTS
pod/web-6bbc9c7555-ggbkh   1/1     Running   0
pod/web-6bbc9c7555-q9k4b   1/1     Running   0
pod/web-6bbc9c7555-wzvgs   1/1     Running   0
```

Un pod tué est **immédiatement recréé** par le ReplicaSet (auto-réparation), et `kubectl scale deployment/web --replicas=5` ajuste le nombre. C'est le `docker service` de Swarm ([chapitre 6](06_OrchestrationAvecDockerSwarm.md)), en plus riche.

---

### 15.2.3. Services (ClusterIP, NodePort, LoadBalancer)

Les pods sont **éphémères** : ils naissent, meurent, changent d'adresse IP. Un **Service** leur donne une **adresse stable** et **répartit** le trafic sur les pods qui portent les bons **labels**. Il existe trois types, du plus interne au plus externe.

| Type | Portée | Usage |
|---|---|---|
| **ClusterIP** (défaut) | **Interne** au cluster : une IP et un nom DNS stables | Communication entre services (microservices, [chapitre 4](04_PatternsDArchitecture.md)) |
| **NodePort** | Ouvre un **port** (30000-32767) sur **chaque nœud** | Accès externe simple, test |
| **LoadBalancer** | Demande un **répartiteur externe** (cloud, ou MetalLB en interne) | Exposition en production |

```bash
kubectl -n demo expose deployment web --port=80 --name=web-clusterip
kubectl -n demo get svc web-clusterip
# Un pod joint le service par son NOM (DNS interne)
kubectl -n demo run tt --rm -i --restart=Never --image=alpine:3.22 -- \
  wget -qO- http://web-clusterip | grep -o '<title>.*</title>'
```

```
NAME            TYPE        CLUSTER-IP     PORT(S)
web-clusterip   ClusterIP   10.43.27.217   80/TCP
<title>Welcome to nginx!</title>
```

```bash
kubectl -n demo expose deployment web --port=80 --type=NodePort --name=web-nodeport
kubectl -n demo get svc web-nodeport
```

```
NAME           TYPE       CLUSTER-IP      PORT(S)
web-nodeport   NodePort   10.43.175.146   80:32148/TCP     # joignable sur <IP nœud>:32148
```

> 📌 **À retenir** : un Service relie un **nom DNS stable** à un **ensemble de pods** choisis par leurs **labels** (pas par leur IP). C'est la découverte de services ([chapitre 4](04_PatternsDArchitecture.md)) et la répartition de charge, natives et déclaratives.

---

### 15.2.4. Namespaces et labels

Deux mécanismes organisent les objets d'un cluster :

- les **Namespaces** (*espaces de noms*) **cloisonnent** le cluster en environnements logiques (par équipe, par application, `dev`/`prod`). Chaque namespace a ses objets ; on cible avec `-n <namespace>`. (À ne pas confondre avec les *namespaces* du noyau Linux de la [partie 1, chapitre 1](../01_Base/01_IntroductionALaVirtualisation.md).)
- les **labels** sont des **étiquettes** `clé=valeur` posées sur les objets ; les Services, Deployments et requêtes les utilisent pour **sélectionner** des pods.

```bash
kubectl create namespace demo
kubectl -n demo get pods -l app=web          # sélection par label
```

```
NAME                   READY   STATUS
web-6bbc9c7555-ggbkh   1/1     Running
web-6bbc9c7555-q9k4b   1/1     Running
web-6bbc9c7555-wzvgs   1/1     Running
```

> 💡 Les **labels** sont le ciment de Kubernetes : un Deployment sait quels pods lui appartiennent par label, un Service sait lesquels servir, et vous filtrez l'affichage (`-l app=web`). Prévoyez une convention de labels dès le début (`app`, `version`, `env`…).

---

## 15.3. Configuration et stockage

### 15.3.1. ConfigMaps et Secrets

On ne met **jamais** la configuration ni les secrets dans l'image (facteur III, [chapitre 4](04_PatternsDArchitecture.md)). Kubernetes les externalise en deux objets, injectables comme **variables d'environnement** ou **fichiers montés** :

| Objet | Pour | Équivalent |
|---|---|---|
| **ConfigMap** | Configuration **non sensible** (URL, options, fichiers de conf) | `docker config` (Swarm, [chapitre 8](08_Securite.md)) |
| **Secret** | Données **sensibles** (mots de passe, clés, jetons) | `docker secret` |

```yaml
apiVersion: v1
kind: ConfigMap
metadata: { name: web-config, namespace: demo }
data:
  MESSAGE: "bonjour depuis une ConfigMap"
---
apiVersion: v1
kind: Secret
metadata: { name: web-secret, namespace: demo }
type: Opaque
stringData:
  API_KEY: "cle-secrete-2026"
```

Injectés en variables d'environnement dans un Deployment (`envFrom`) :

```yaml
      envFrom:
        - configMapRef: { name: web-config }
        - secretRef:    { name: web-secret }
```

```bash
kubectl apply -f app.yaml
kubectl -n demo exec deploy/app -- sh -c 'echo "MESSAGE=$MESSAGE ; API_KEY=$API_KEY"'
```

```
MESSAGE=bonjour depuis une ConfigMap ; API_KEY=cle-secrete-2026
```

> ⚠️ **Un Secret Kubernetes n'est pas chiffré par défaut** : il est seulement encodé en **base64** (réversible) et stocké dans etcd. Pour une vraie protection : activer le **chiffrement d'etcd au repos**, restreindre les accès (RBAC), et/ou utiliser un gestionnaire externe (Vault, [chapitre 8](08_Securite.md)). « Secret » désigne le **type d'objet**, pas une garantie de confidentialité.

---

### 15.3.2. Volumes, PersistentVolumes et PersistentVolumeClaims

Comme un conteneur, un pod est **éphémère** : son système de fichiers disparaît avec lui. Pour **persister** des données, Kubernetes sépare le **besoin** du **stockage réel** :

| Objet | Rôle | Analogie Docker |
|---|---|---|
| **PersistentVolume** (PV) | Un morceau de stockage **réel** (disque, NFS, volume cloud) | Le volume concret |
| **PersistentVolumeClaim** (PVC) | Une **demande** de stockage par l'application (taille, mode d'accès) | « je veux un volume de 100 Mio » |
| **StorageClass** | Comment **provisionner** un PV automatiquement à la demande | Le pilote de volume |

Le pod réclame un **PVC** ; une **StorageClass** crée le **PV** correspondant. Sur k3s, la classe `local-path` provisionne un répertoire local automatiquement.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata: { name: web-data, namespace: demo }
spec:
  accessModes: ["ReadWriteOnce"]
  resources: { requests: { storage: 100Mi } }
```

```bash
kubectl -n demo get pvc web-data
```

```
NAME       STATUS   VOLUME        CAPACITY   ACCESS MODES   STORAGECLASS
web-data   Bound    pvc-9f70...   100Mi      RWO            local-path
```

La persistance se **prouve** en recréant le pod : la donnée survit.

```bash
# Écrire dans le volume, supprimer le pod, relire depuis le nouveau pod
kubectl -n demo exec deploy/app -- sh -c 'echo "donnee persistante 2026" > /data/f.txt'
kubectl -n demo delete pod -l app=app --wait
kubectl -n demo exec deploy/app -- cat /data/f.txt
```

```
donnee persistante 2026
```

Le pod a été **recréé** (nouveau nom, nouvelle IP), mais le PVC — donc la donnée — est resté. C'est le principe du [chapitre 4](04_PatternsDArchitecture.md) : les conteneurs sont jetables, l'état vit **ailleurs**.

---

## 15.4. Exploitation

### 15.4.1. `kubectl` : `apply`, `get`, `describe`, `logs`, `exec`

`kubectl` est le couteau suisse de l'exploitation. Les verbes de base couvrent 90 % du quotidien.

| Commande | Rôle | Équivalent Docker |
|---|---|---|
| `kubectl apply -f fichier.yaml` | Créer/mettre à jour depuis un manifeste (**déclaratif**) | `docker compose up` |
| `kubectl get <type>` | Lister (`pods`, `svc`, `deploy`, `all`…) ; `-o wide`, `-o yaml` | `docker ps` |
| `kubectl describe <type>/<nom>` | Détail et **événements** d'un objet (diagnostic) | `docker inspect` + events |
| `kubectl logs <pod>` | Journaux (`-f` pour suivre, `--previous` pour le conteneur précédent) | `docker logs` |
| `kubectl exec -it <pod> -- sh` | Ouvrir un shell / lancer une commande dans un conteneur | `docker exec` |

```bash
P=$(kubectl -n demo get pods -l app=web -o jsonpath='{.items[0].metadata.name}')
kubectl -n demo describe pod $P | grep -E '^(Name:|Node:|Status:)'
kubectl -n demo exec $P -- nginx -v
```

```
Name:             web-6bbc9c7555-l4t6s
Node:             manager1/10.0.2.15
Status:           Running
nginx version: nginx/1.28.3
```

> 💡 Préférez **`apply -f`** (déclaratif, versionnable dans Git) aux commandes impératives (`create`, `expose`, `scale`), pratiques pour explorer mais non reproductibles. L'infrastructure décrite en YAML, c'est l'*Infrastructure as Code* ([chapitre 12](12_SauvegardeEtReprise.md)).

---

### 15.4.2. Mises à jour progressives et rollback

Un Deployment met à jour ses pods **progressivement** (*rolling update*, [chapitre 6](06_OrchestrationAvecDockerSwarm.md)) : il remplace les anciens par les nouveaux **par vagues**, sans coupure, et garde l'**historique** pour revenir en arrière.

```bash
kubectl -n demo set image deployment/web nginx=nginx:1.29-alpine   # nouvelle version
kubectl -n demo rollout status deployment/web
```

```
Waiting for deployment "web" rollout to finish: 2 out of 3 new replicas have been updated...
Waiting for deployment "web" rollout to finish: 1 old replicas are pending termination...
deployment "web" successfully rolled out
```

```bash
kubectl -n demo rollout history deployment/web
```

```
REVISION  CHANGE-CAUSE
1         <none>
2         <none>
```

Si la nouvelle version pose problème, on **revient à la précédente** en une commande :

```bash
kubectl -n demo rollout undo deployment/web
kubectl -n demo get pods -l app=web -o jsonpath='{.items[0].spec.containers[0].image}'
```

```
nginx:1.28-alpine                 # retour à la version précédente
```

> 📌 **À retenir** : le modèle déclaratif rend la mise à jour et le *rollback* **triviaux** : on change l'image voulue, Kubernetes converge ; on annule, il revient. L'historique des ReplicaSets rend chaque révision restaurable.

---

### 15.4.3. Sondes (liveness, readiness), requests et limits

Deux réglages rendent un déploiement **robuste** et **bon voisin**, repris dans la `spec` du conteneur.

Les **sondes** (*probes*) disent à Kubernetes **comment** juger l'état d'un conteneur (bien au-delà du processus vivant) :

| Sonde | Question | Conséquence de l'échec |
|---|---|---|
| **liveness** (vivacité) | Le conteneur est-il **bloqué** ? | Kubernetes le **redémarre** |
| **readiness** (disponibilité) | Est-il **prêt** à recevoir du trafic ? | Il est **retiré** des Services (plus de trafic) jusqu'à ce qu'il soit prêt |
| **startup** (démarrage) | A-t-il **fini de démarrer** ? | Laisse du temps au démarrage avant les autres sondes |

Les **requests** et **limits** réservent et plafonnent les ressources (CPU, mémoire, [chapitre 11](11_Optimisation.md)) : `requests` sert au **scheduler** pour placer le pod, `limits` **plafonne** (dépassement mémoire → OOM, code 137).

```yaml
      readinessProbe: { httpGet: { path: /, port: 80 }, initialDelaySeconds: 2, periodSeconds: 5 }
      livenessProbe:  { httpGet: { path: /, port: 80 }, initialDelaySeconds: 5, periodSeconds: 10 }
      resources:
        requests: { cpu: "50m", memory: "32Mi" }    # réservé (placement)
        limits:   { cpu: "200m", memory: "128Mi" }  # plafond
```

```bash
kubectl -n demo describe pod -l app=app | grep -E 'Liveness|Readiness|Limits|Requests' -A1 | head
```

```
    Limits:        cpu: 200m   memory: 128Mi
    Requests:      cpu: 50m    memory: 32Mi
    Liveness:   http-get http://:80/ delay=5s period=10s #failure=3
    Readiness:  http-get http://:80/ delay=2s period=5s  #failure=3
```

> ⚠️ **La sonde de disponibilité (readiness) décide du trafic.** Si elle échoue, le pod reste vivant mais **ne reçoit plus de requêtes** via le Service. C'est ce qui garantit une mise à jour **sans erreur** : un nouveau pod ne reçoit du trafic qu'une fois réellement **prêt** (`cpu: 50m` = 50 millicœurs = 0,05 CPU).

---

### 15.4.4. Ingress

Un Service `NodePort` ou `LoadBalancer` expose **un** service sur **un** port. Pour exposer **plusieurs** services en HTTP(S) derrière **une seule** adresse, avec un routage par **nom d'hôte** et par **chemin**, on utilise un **Ingress** — l'équivalent de la **passerelle d'API** du [chapitre 4](04_PatternsDArchitecture.md) et du Traefik du [chapitre 7](07_ReseauAvance.md). Un **contrôleur d'Ingress** (ici **Traefik**, fourni par k3s) réalise le routage.

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata: { name: web, namespace: demo }
spec:
  rules:
    - host: boutique.local
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service: { name: web-clusterip, port: { number: 80 } }
```

```bash
kubectl apply -f ingress.yaml
kubectl -n demo get ingress web
curl -s -H 'Host: boutique.local' http://localhost/ | grep -o '<title>.*</title>'
```

```
NAME   CLASS     HOSTS            ADDRESS      PORTS
web    traefik   boutique.local   10.0.2.15    80
<title>Welcome to nginx!</title>
```

> 💡 L'Ingress gère aussi la **terminaison TLS** (certificats, souvent via *cert-manager* et Let's Encrypt), le routage `/api` vers un service, `/` vers un autre, etc. C'est la porte d'entrée HTTP(S) standard d'un cluster — ce que faisait la passerelle nginx de la boutique ([chapitre 4](04_PatternsDArchitecture.md)), en déclaratif et géré par le cluster.

---

## 15.5. De Docker à Kubernetes

### 15.5.1. Correspondance des concepts (Compose, Swarm, Kubernetes)

Vous connaissez déjà la plupart des idées de Kubernetes sous d'autres noms. Le passage est surtout un **changement de vocabulaire** et un modèle plus **déclaratif**.

| Besoin | Docker / Compose | Swarm | Kubernetes |
|---|---|---|---|
| Unité d'exécution | Conteneur | Tâche (*task*) | **Pod** |
| Définir des répliques sans état | `deploy.replicas` | Service répliqué | **Deployment** (+ ReplicaSet) |
| Adresse stable + répartition | DNS Compose | *routing mesh* / VIP | **Service** (ClusterIP) |
| Exposer à l'extérieur | `ports:` | Port publié | **NodePort / LoadBalancer / Ingress** |
| Configuration | Variables, fichiers | `docker config` | **ConfigMap** |
| Secrets | Variables, `_FILE` | `docker secret` | **Secret** |
| Volume persistant | Volume nommé | Volume (par nœud) | **PVC / PV / StorageClass** |
| Cloisonnement | Projets Compose | — | **Namespace** |
| Tâche ponctuelle / init | `depends_on` + init | `replicated-job` | **Job / initContainers** |
| Un fichier décrit tout | `compose.yaml` | `stack.yaml` | **manifestes YAML** (`kubectl apply`) |

> 📌 **À retenir** : Swarm est **simple** et intégré à Docker (chapitres 5-7) ; Kubernetes est **plus complexe** mais **standard**, bien plus riche (sondes, PVC, RBAC, autoscaling, Ingress, écosystème immense) et porté par tous les fournisseurs de cloud. On choisit Swarm pour un petit cluster simple, Kubernetes pour l'échelle, la portabilité et l'écosystème.

---

### 15.5.2. Migrer un fichier Compose (Kompose)

**Kompose** traduit automatiquement un `compose.yaml` en manifestes Kubernetes — un bon point de départ pour migrer (sans être une conversion « production-ready »).

```bash
kompose convert -f compose.yaml
```

```
INFO Kubernetes file "catalogue-service.yaml" created
INFO Kubernetes file "commandes-service.yaml" created
INFO Kubernetes file "catalogue-deployment.yaml" created
INFO Kubernetes file "commandes-deployment.yaml" created
```

Chaque **service** Compose devient un **Deployment** + un **Service** :

```bash
grep -E 'kind:|image:|containerPort:' catalogue-deployment.yaml
```

```
kind: Deployment
        - image: boutique/catalogue:1.0
            - containerPort: 3000
```

> ⚠️ Kompose fait le **gros œuvre** (Deployments, Services, un PVC par volume), mais la conversion **n'est pas** directement bonne pour la production : il faut revoir les **sondes**, les **requests/limits**, les **Secrets** (vs variables en clair), l'**Ingress**, les contraintes de placement, et l'**ordre de démarrage** (que Kubernetes ne garantit pas — comme Swarm, l'application doit **réessayer**, [chapitre 4](04_PatternsDArchitecture.md)). C'est un **tremplin**, pas une solution clé en main.

> 💡 Rappel du [chapitre 14](14_Podman.md) : **Podman** sait déjà exécuter et produire des manifestes Kubernetes (`podman kube play` / `generate`). Entre `podman kube generate`, Kompose et les manifestes écrits à la main, vous avez tout pour **amener la boutique du [chapitre 4](04_PatternsDArchitecture.md) vers Kubernetes**.

---

## Résumé

- **Kubernetes** orchestre des conteneurs sur un **cluster**, de façon **déclarative** (on décrit l'état voulu, des **boucles de réconciliation** le maintiennent). Il exécute vos **images OCI** inchangées.
- **Architecture** : un **plan de contrôle** (apiserver, **etcd**, scheduler, controller-manager) décide ; des **nœuds** (kubelet, kube-proxy, **containerd**) exécutent. Kubernetes parle à containerd via la **CRI** (le *dockershim* est retiré depuis la 1.24 — sans effet sur vos images).
- **Cluster de test** : **k3s** (léger, utilisé ici), **kind**, **minikube**. `kubectl` pilote l'API via un **kubeconfig**.
- **Objets** : le **Pod** (unité, réseau partagé), géré par un **Deployment** (→ **ReplicaSet** → Pods, réplication, auto-réparation) ; le **Service** (nom DNS stable + répartition par **labels** : ClusterIP, NodePort, LoadBalancer) ; les **Namespaces** (cloisonnement) et **labels** (sélection).
- **Config et stockage** : **ConfigMap** (non sensible) et **Secret** (sensible, **base64 non chiffré** par défaut), injectés en variables ou fichiers ; **PVC/PV/StorageClass** pour la persistance (la donnée survit à la recréation du pod).
- **Exploitation** : `kubectl apply/get/describe/logs/exec` ; **mises à jour progressives** et **rollback** (`rollout`) ; **sondes** liveness/readiness (la readiness décide du trafic) ; **requests/limits** ; **Ingress** (routage HTTP par hôte/chemin, TLS) via un contrôleur (Traefik).
- **De Docker à Kubernetes** : surtout un changement de vocabulaire (Pod, Deployment, Service, ConfigMap/Secret, PVC, Namespace) et un modèle plus déclaratif. **Kompose** convertit un `compose.yaml` en manifestes (un tremplin, à durcir). On choisit **Swarm** pour la simplicité, **Kubernetes** pour l'échelle, la portabilité et l'écosystème.

---

## Glossaire

| Terme | Définition |
|---|---|
| **ConfigMap / Secret** | Objets de configuration (non sensible / sensible) injectables dans les pods |
| **containerd / CRI** | Runtime de conteneurs et interface standard par laquelle Kubernetes le pilote |
| **Control plane** (plan de contrôle) | Composants qui décident de l'état du cluster (apiserver, etcd, scheduler, controller-manager) |
| **Deployment** | Objet qui gère des répliques sans état d'un pod (via un ReplicaSet) |
| **etcd** | Base clé-valeur qui stocke l'état du cluster |
| **Ingress** | Routage HTTP(S) par hôte/chemin vers des Services, réalisé par un contrôleur (Traefik…) |
| **kubectl** | Client en ligne de commande de l'API Kubernetes |
| **kubelet** | Agent présent sur chaque nœud, qui exécute et surveille les pods |
| **Label** | Étiquette `clé=valeur` servant à sélectionner des objets |
| **Namespace** | Cloisonnement logique des objets d'un cluster |
| **Node** (nœud) | Machine du cluster qui exécute les pods |
| **Pod** | Plus petite unité déployable : un ou plusieurs conteneurs partageant réseau et volumes |
| **Probe** (sonde) | Test de vivacité (*liveness*), de disponibilité (*readiness*) ou de démarrage (*startup*) |
| **PV / PVC / StorageClass** | Stockage réel / demande de stockage / provisionnement automatique |
| **ReplicaSet** | Contrôleur qui maintient un nombre voulu de pods identiques |
| **Service** | Adresse stable et répartition de charge sur un ensemble de pods (ClusterIP, NodePort, LoadBalancer) |
| **requests / limits** | Ressources réservées (placement) / plafonnées (CPU, mémoire) |

---

## Travaux pratiques

> Prérequis : le cluster **k3s** sur `manager1` (installé par le provisionnement, **démarré** pour la séance : `sudo systemctl start k3s`). Manifestes dans `~/demos/avance/15/` ; `kubectl` et `kompose` disponibles ; `export KUBECONFIG=/etc/rancher/k3s/k3s.yaml`.
>
> Solutions : [Exercices/15_Kubernetes.md](Exercices/15_Kubernetes.md)

### TP 1 — Architecture et premier Deployment

1. Affichez le nœud (`-o wide`) : quel est le **runtime de conteneurs** ? Listez les pods de `kube-system` : quels composants reconnaissez-vous ?
2. Dans un namespace `demo`, créez un Deployment `web` (`nginx:1.28-alpine`, 3 répliques). Affichez `deploy`, `rs`, `pods`. Quel objet crée quel objet ?
3. Supprimez **un** pod. Que se passe-t-il, et pourquoi ? Passez à 5 répliques.

### TP 2 — Services et labels

1. Exposez `web` en **ClusterIP**. Depuis un pod jetable (`kubectl run … --rm`), joignez le service **par son nom**. Qu'est-ce qui résout ce nom ?
2. Exposez `web` en **NodePort**. Sur quel port ? Testez-le.
3. Filtrez les pods par label `-l app=web`. À quoi servent les labels pour un Service ?

### TP 3 — ConfigMap, Secret et stockage persistant

1. Appliquez `~/demos/avance/15/app.yaml` (ConfigMap + Secret + PVC + Deployment). Vérifiez que le `MESSAGE` et l'`API_KEY` sont bien dans l'environnement d'un pod.
2. Vérifiez que le **PVC** est `Bound`. Quelle StorageClass l'a provisionné ?
3. Écrivez un fichier dans le volume, **supprimez le pod**, et relisez le fichier depuis le nouveau pod. Que démontrez-vous ? Pourquoi un Secret n'est-il pas « sûr » tel quel ?

### TP 4 — Mise à jour, rollback, sondes

1. Mettez `web` à jour en `nginx:1.29-alpine`. Suivez le `rollout status`. Consultez l'historique.
2. Faites un `rollout undo`. Quelle image tourne ensuite ?
3. Dans `app.yaml`, repérez les sondes `liveness`/`readiness` et les `requests`/`limits`. Que se passe-t-il si la **readiness** échoue ? Et la **liveness** ?

### TP 5 — Ingress et migration depuis Compose

1. Appliquez l'Ingress `~/demos/avance/15/ingress.yaml`. Joignez le service avec `curl -H 'Host: boutique.local'`. Quel composant réalise le routage ?
2. Avec **Kompose**, convertissez le `compose.yaml` fourni (deux services de la boutique). Quels objets Kubernetes sont produits par service ?
3. Citez trois choses à **revoir** dans la sortie de Kompose avant une mise en production.

---

> 🎓 **Fin de la partie 2.** Vous avez parcouru Docker en profondeur — images, registre, patterns, cluster, orchestration Swarm, réseau, sécurité, observabilité, CI/CD, optimisation, sauvegarde, tests de charge — puis élargi à **Podman** et à **Kubernetes**. Vous disposez des repères pour exploiter des conteneurs en production et poursuivre, si besoin, vers une formation Kubernetes dédiée.
