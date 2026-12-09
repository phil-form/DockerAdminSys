# Formation Docker — Table des matières

- [Partie 1 — Docker : les bases](#partie-1--docker--les-bases)
- [Partie 2 — Docker avancé](#partie-2--docker-avancé)

---

## Partie 1 — Docker : les bases

### 1. Introduction à la virtualisation
- **1.1. Concept de virtualisation**
  - 1.1.1. Définition et historique
  - 1.1.2. Hyperviseurs de type 1 et type 2
  - 1.1.3. Cas d'usage
- **1.2. Virtualisation vs conteneurisation**
  - 1.2.1. Machine virtuelle vs conteneur
  - 1.2.2. Isolation : namespaces et cgroups
  - 1.2.3. Partage du noyau de l'hôte
- **1.3. Limitations**
  - 1.3.1. Limites de la virtualisation classique (poids, temps de démarrage, ressources)
  - 1.3.2. Limites des conteneurs (isolation, dépendance au noyau, persistance)

### 2. L'architecture Docker
- **2.1. Composants**
  - 2.1.1. Docker Engine et daemon (`dockerd`)
  - 2.1.2. Client Docker (CLI)
  - 2.1.3. containerd et runc
  - 2.1.4. Registry (Docker Hub, registries tiers)
- **2.2. Objets Docker**
  - 2.2.1. Images
  - 2.2.2. Conteneurs
  - 2.2.3. Volumes
  - 2.2.4. Réseaux
- **2.3. Avantages de Docker**
  - 2.3.1. Portabilité
  - 2.3.2. Reproductibilité des environnements
  - 2.3.3. Légèreté et rapidité
  - 2.3.4. Écosystème

### 3. Installation et configuration
- **3.1. Installation**
  - 3.1.1. Prérequis système
  - 3.1.2. Installation sur Linux (dépôts officiels)
  - 3.1.3. Docker Desktop (Windows / macOS)
- **3.2. Configuration**
  - 3.2.1. Ajout de l'utilisateur au groupe `docker`
  - 3.2.2. Fichier `daemon.json`
  - 3.2.3. Démarrage et activation du service
- **3.3. Vérification**
  - 3.3.1. `docker version` et `docker info`
  - 3.3.2. Premier conteneur : `hello-world`

### 4. Docker en ligne de commande
- **4.1. Gestion des conteneurs**
  - 4.1.1. `docker run` et ses options principales (`-d`, `-it`, `--name`, `--rm`)
  - 4.1.2. `docker ps`, `docker start`, `docker stop`, `docker restart`
  - 4.1.3. `docker rm` et `docker kill`
- **4.2. Interaction avec les conteneurs**
  - 4.2.1. `docker logs`
  - 4.2.2. `docker exec`
  - 4.2.3. `docker inspect`
  - 4.2.4. `docker cp`
- **4.3. Ports, variables et volumes**
  - 4.3.1. Publication de ports (`-p`)
  - 4.3.2. Variables d'environnement (`-e`, `--env-file`)
  - 4.3.3. Volumes et bind mounts (`-v`, `--mount`)
- **4.4. Cycle de vie d'un conteneur**
  - 4.4.1. États d'un conteneur
  - 4.4.2. Politiques de redémarrage (`--restart`)
- **4.5. Application pratique**
  - 4.5.1. Déployer un serveur web
  - 4.5.2. Déployer une base de données avec persistance

### 5. L'interface d'administration
- **5.1. Présentation**
  - 5.1.1. Outils disponibles (Docker Desktop, Portainer)
  - 5.1.2. Installation et accès
- **5.2. Gestion via l'interface**
  - 5.2.1. Conteneurs
  - 5.2.2. Images
  - 5.2.3. Volumes
  - 5.2.4. Réseaux

### 6. Images Docker
- **6.1. Layers / couches**
  - 6.1.1. Système de fichiers en couches (union filesystem)
  - 6.1.2. Couche en écriture du conteneur
  - 6.1.3. `docker history`
- **6.2. Images officielles**
  - 6.2.1. Docker Hub et images officielles / vérifiées
  - 6.2.2. Choisir une image de base (alpine, slim, distroless)
  - 6.2.3. `docker pull`, `docker images`, `docker rmi`
- **6.3. Le Dockerfile**
  - 6.3.1. Syntaxe et structure
  - 6.3.2. Instructions principales : `FROM`, `RUN`, `COPY`, `ADD`, `WORKDIR`
  - 6.3.3. `ENV`, `ARG`, `EXPOSE`, `USER`
  - 6.3.4. `CMD` vs `ENTRYPOINT`
- **6.4. Construire une image avec `docker build`**
  - 6.4.1. Contexte de build
  - 6.4.2. Fichier `.dockerignore`
  - 6.4.3. Options de build (`-t`, `-f`, `--no-cache`)
- **6.5. Optimisation simple d'un Dockerfile**
  - 6.5.1. Ordre des instructions et cache
  - 6.5.2. Réduction du nombre de couches
  - 6.5.3. Nettoyage des fichiers temporaires
- **6.6. Taguer et publier une image**
  - 6.6.1. Convention de nommage et tags
  - 6.6.2. `docker tag`
  - 6.6.3. `docker login` et `docker push`

### 7. Réseau Docker
- **7.1. Principe du réseau Docker**
  - 7.1.1. Drivers réseau
  - 7.1.2. `docker network ls`, `create`, `inspect`, `rm`
- **7.2. Bridge / host / none**
  - 7.2.1. Bridge par défaut vs bridge personnalisé
  - 7.2.2. Réseau host
  - 7.2.3. Réseau none
- **7.3. Communication entre conteneurs**
  - 7.3.1. Connecter un conteneur à un réseau (`docker network connect`)
  - 7.3.2. Isolation entre réseaux
  - 7.3.3. Publication de ports vers l'extérieur
- **7.4. DNS entre conteneurs**
  - 7.4.1. Résolution par nom de conteneur
  - 7.4.2. Alias réseau
  - 7.4.3. Limites du réseau bridge par défaut

### 8. Docker Compose
- **8.1. Structure d'un fichier `compose.yml`**
  - 8.1.1. Section `services`
  - 8.1.2. Sections `volumes` et `networks`
  - 8.1.3. Variables d'environnement et fichier `.env`
  - 8.1.4. Dépendances entre services (`depends_on`)
  - 8.1.5. Build d'image depuis Compose
- **8.2. Ligne de commande**
  - 8.2.1. `docker compose up` / `down`
  - 8.2.2. `docker compose ps` / `logs`
  - 8.2.3. `docker compose exec` / `run`
  - 8.2.4. `docker compose build` / `pull`
- **8.3. Application pratique**
  - 8.3.1. Déployer une application multi-conteneurs (web + base de données)

### 9. Résolution des incidents courants
- **9.1. Outils de diagnostic**
  - 9.1.1. Lire les logs
  - 9.1.2. Entrer dans le conteneur avec `docker exec`
  - 9.1.3. Vérifier les processus
  - 9.1.4. Vérifier l'utilisation CPU / RAM / disque
- **9.2. Incidents fréquents**
  - 9.2.1. Conteneur qui s'arrête immédiatement
  - 9.2.2. Conteneur qui redémarre en boucle
  - 9.2.3. Port déjà utilisé
  - 9.2.4. Problème de permissions
  - 9.2.5. Problème de volume
  - 9.2.6. Problème réseau
  - 9.2.7. Image introuvable
  - 9.2.8. Mauvaise variable d'environnement
- **9.3. Nettoyage des ressources inutilisées**
  - 9.3.1. `docker system df`
  - 9.3.2. `docker system prune` et prune par type de ressource

### 10. Introduction à Docker Swarm
- **10.1. Survol de Docker Swarm**
  - 10.1.1. Concepts : nœuds, services, tâches
  - 10.1.2. Initialiser un cluster (`docker swarm init`)
- **10.2. Docker Swarm vs Kubernetes**
  - 10.2.1. Complexité et courbe d'apprentissage
  - 10.2.2. Fonctionnalités
  - 10.2.3. Cas d'usage de chacun

---

## Partie 2 — Docker avancé

### 1. Administration Docker
- **1.1. L'interface d'administration Docker**
  - 1.1.1. Déploiement de Portainer (standalone et Swarm)
  - 1.1.2. Gestion des utilisateurs et des accès
  - 1.1.3. Gestion de plusieurs environnements
- **1.2. Administration des conteneurs**
  - 1.2.1. Limitation des ressources (CPU, mémoire)
  - 1.2.2. Politiques de redémarrage
  - 1.2.3. Drivers de logs
  - 1.2.4. Contextes Docker et administration à distance

### 2. Gestion avancée des images
- **2.1. Dockerfile avancé**
  - 2.1.1. `ARG` vs `ENV` et build arguments
  - 2.1.2. `ENTRYPOINT` + `CMD` combinés et scripts d'entrée
  - 2.1.3. `HEALTHCHECK`
  - 2.1.4. Instructions `ONBUILD`, `LABEL`, `STOPSIGNAL`
- **2.2. Multi-stage builds**
  - 2.2.1. Principe et intérêt
  - 2.2.2. Séparer build et runtime
  - 2.2.3. Cibler une étape (`--target`)
- **2.3. Optimisation de la taille des images**
  - 2.3.1. Images de base minimales (alpine, slim, distroless, scratch)
  - 2.3.2. Réduction et regroupement des couches
  - 2.3.3. Analyse d'une image (`docker history`, dive)
- **2.4. Cache de build / BuildKit**
  - 2.4.1. Fonctionnement du cache
  - 2.4.2. BuildKit et `docker buildx`
  - 2.4.3. Cache mounts et secrets de build
  - 2.4.4. Cache externe et builds multi-plateformes
- **2.5. Gestion des tags et versions**
  - 2.5.1. Versionnement sémantique
  - 2.5.2. Problèmes du tag `latest`
  - 2.5.3. Références par digest
- **2.6. Scan de vulnérabilités**
  - 2.6.1. Outils (Docker Scout, Trivy)
  - 2.6.2. Lecture d'un rapport de vulnérabilités
  - 2.6.3. Corriger les vulnérabilités
- **2.7. Gestion du cycle de vie des images**
  - 2.7.1. Mises à jour des images de base
  - 2.7.2. Politiques de rétention et nettoyage
  - 2.7.3. Dépréciation des versions

### 3. Registry privé
- **3.1. Mise en place d'un registry privé**
  - 3.1.1. Le registry officiel (`registry:3`, anciennement `registry:2`)
  - 3.1.2. Solutions alternatives (Harbor, GitLab Registry, Zot…)
  - 3.1.3. Configuration TLS
- **3.2. Authentification au registry**
  - 3.2.1. Authentification basique (htpasswd)
  - 3.2.2. `docker login` et stockage des identifiants
  - 3.2.3. Credential helpers
  - 3.2.4. Gestion des droits et des tokens

### 4. Patterns d'architecture pour applications conteneurisées
- **4.1. Stateless**
  - 4.1.1. Principe et avantages
  - 4.1.2. Externaliser l'état (bases de données, cache, stockage)
- **4.2. Sidecar**
  - 4.2.1. Principe
  - 4.2.2. Exemples : collecte de logs, proxy
- **4.3. Ambassador**
  - 4.3.1. Principe
  - 4.3.2. Exemple : proxy vers un service externe
- **4.4. Init Container**
  - 4.4.1. Principe
  - 4.4.2. Exemples : migrations, attente de dépendances
  - 4.4.3. Mise en œuvre avec Docker et Compose
- **4.5. Microservices**
  - 4.5.1. Principe
  - 4.5.2. Exemple polyglotte : Java, C# et Node

### 5. Cluster Docker
- **5.1. Architecture d'un cluster**
  - 5.1.1. Nœuds managers et workers
  - 5.1.2. Ajout et retrait de nœuds (join tokens)
  - 5.1.3. Labels de nœuds
- **5.2. Quorum / Raft**
  - 5.2.1. Algorithme de consensus Raft
  - 5.2.2. Calcul du quorum et nombre de managers
  - 5.2.3. Perte du quorum
- **5.3. Haute disponibilité**
  - 5.3.1. Répartition des managers
  - 5.3.2. Réplication des services
  - 5.3.3. Élimination des points de défaillance uniques
- **5.4. Gestion d'un nœud défaillant**
  - 5.4.1. Détection d'une panne
  - 5.4.2. Disponibilité des nœuds (`active`, `pause`, `drain`)
  - 5.4.3. Remplacement d'un manager
  - 5.4.4. Récupération du cluster (`--force-new-cluster`)

### 6. Orchestration avec Docker Swarm
- **6.1. Services et stacks**
  - 6.1.1. `docker service create`, `ls`, `ps`, `inspect`
  - 6.1.2. Déployer une stack (`docker stack deploy`)
  - 6.1.3. Section `deploy` du `compose.yml`
- **6.2. Scaling**
  - 6.2.1. Mode répliqué vs mode global
  - 6.2.2. `docker service scale`
- **6.3. Rolling updates**
  - 6.3.1. Configuration (`update_config` : parallelism, delay, order)
  - 6.3.2. Gestion des échecs de mise à jour
- **6.4. Rollback**
  - 6.4.1. Rollback manuel
  - 6.4.2. Rollback automatique (`rollback_config`)
- **6.5. Health checks**
  - 6.5.1. Définition d'un health check
  - 6.5.2. Impact sur le déploiement et les mises à jour
- **6.6. Répartition des services**
  - 6.6.1. Contraintes de placement
  - 6.6.2. Préférences de placement
  - 6.6.3. Réservations et limites de ressources

### 7. Réseau avancé
- **7.1. Configuration réseau avancée**
  - 7.1.1. Réseaux overlay
  - 7.1.2. Chiffrement des réseaux overlay
  - 7.1.3. Drivers macvlan et ipvlan
  - 7.1.4. Plages d'adresses et sous-réseaux personnalisés
- **7.2. Load balancing**
  - 7.2.1. Routing mesh et ingress
  - 7.2.2. VIP vs DNS round-robin
  - 7.2.3. Reverse proxy (Traefik, Nginx)

### 8. Sécurité
- **8.1. Principe du moindre privilège**
  - 8.1.1. Exécuter en utilisateur non-root (`USER`)
  - 8.1.2. Capabilities Linux (`--cap-drop`, `--cap-add`)
  - 8.1.3. Éviter `--privileged` et l'exposition du socket Docker
  - 8.1.4. Profils seccomp, AppArmor et SELinux
- **8.2. Rootless Docker**
  - 8.2.1. Principe et user namespaces
  - 8.2.2. Installation et configuration
  - 8.2.3. Limitations
- **8.3. Read-only filesystem**
  - 8.3.1. Option `--read-only`
  - 8.3.2. Utilisation de `tmpfs` pour les écritures temporaires
- **8.4. Secrets**
  - 8.4.1. Risques des variables d'environnement
  - 8.4.2. Docker secrets (Swarm)
  - 8.4.3. Configs Swarm
  - 8.4.4. Secrets dans Compose
  - 8.4.5. Gestionnaires de secrets externes et HSM (Vault, PKCS#11)
- **8.5. Signature / provenance des images**
  - 8.5.1. Docker Content Trust
  - 8.5.2. Signature avec Cosign
  - 8.5.3. SBOM et attestations de provenance
- **8.6. Sécurité en exploitation : détection et pare-feu applicatif**
  - 8.6.1. Détection : envoyer les journaux Docker à Wazuh (SIEM/HIDS)
  - 8.6.2. Pare-feu applicatif (WAF) : ModSecurity + CRS
  - 8.6.3. Détection à l'exécution : Falco

### 9. Monitoring / Observabilité
- **9.1. Métriques**
  - 9.1.1. `docker stats`
  - 9.1.2. cAdvisor et Prometheus
  - 9.1.3. Tableaux de bord Grafana
- **9.2. Logs**
  - 9.2.1. Drivers de logs
  - 9.2.2. Centralisation des logs (Loki, ELK)
- **9.3. Alerting**
  - 9.3.1. Définition des alertes
  - 9.3.2. Alertmanager

### 10. Intégration CI/CD
- **10.1. Build automatisé**
  - 10.1.1. Pipeline de build (GitHub Actions, GitLab CI)
  - 10.1.2. Cache de build en CI
- **10.2. Tests et qualité**
  - 10.2.1. Tests dans des conteneurs
  - 10.2.2. Scan de vulnérabilités dans le pipeline
- **10.3. Publication et déploiement**
  - 10.3.1. Tagging automatique et push vers le registry
  - 10.3.2. Déploiement automatisé sur Swarm

### 11. Optimisation
- **11.1. Optimisation des ressources**
  - 11.1.1. Limites CPU et mémoire
  - 11.1.2. Gestion du stockage et des drivers
- **11.2. Optimisation des performances**
  - 11.2.1. Temps de démarrage des conteneurs
  - 11.2.2. Performances réseau et I/O

### 12. Sauvegarde et reprise après sinistre
- **12.1. Stratégie de sauvegarde**
  - 12.1.1. Quoi sauvegarder (volumes, configurations, secrets, état Swarm, registry)
  - 12.1.2. Sauvegarde des volumes
  - 12.1.3. Sauvegarde de l'état Swarm (Raft)
  - 12.1.4. Fréquence, rétention et stockage externe
- **12.2. Plan de reprise après sinistre (DRP)**
  - 12.2.1. RPO et RTO
  - 12.2.2. Scénarios de sinistre
  - 12.2.3. Procédures de reprise documentées
- **12.3. Tests de restauration**
  - 12.3.1. Restauration d'un volume
  - 12.3.2. Restauration d'un cluster Swarm
  - 12.3.3. Validation et planification des tests

### 13. Tests de montée en charge
- **13.1. Méthodologie**
  - 13.1.1. Objectifs et indicateurs (latence, débit, erreurs)
  - 13.1.2. Types de tests (charge, stress, endurance)
- **13.2. Outils**
  - 13.2.1. k6, JMeter, Locust
- **13.3. Analyse et ajustements**
  - 13.3.1. Identification des goulots d'étranglement
  - 13.3.2. Ajustement du scaling et des ressources

### 14. Podman
- **14.1. Présentation**
  - 14.1.1. Architecture sans daemon (`conmon`, fork/exec)
  - 14.1.2. Mode rootless par défaut
  - 14.1.3. Compatibilité avec Docker (CLI, images OCI, API)
- **14.2. Utilisation**
  - 14.2.1. Installation et commandes de base
  - 14.2.2. Pods
  - 14.2.3. `podman compose` et `podman kube play`
  - 14.2.4. Intégration avec systemd (Quadlet)
- **14.3. Docker ou Podman ?**
  - 14.3.1. Différences de comportement à connaître
  - 14.3.2. Critères de choix

### 15. Kubernetes
- **15.1. Architecture**
  - 15.1.1. Plan de contrôle et nœuds (API server, etcd, scheduler, controller manager, kubelet, kube-proxy)
  - 15.1.2. Runtime de conteneurs (CRI, containerd) et images Docker
  - 15.1.3. Distributions et cluster de test (k3s, kind, minikube)
- **15.2. Objets fondamentaux**
  - 15.2.1. Pods
  - 15.2.2. Deployments et ReplicaSets
  - 15.2.3. Services (ClusterIP, NodePort, LoadBalancer)
  - 15.2.4. Namespaces et labels
- **15.3. Configuration et stockage**
  - 15.3.1. ConfigMaps et Secrets
  - 15.3.2. Volumes, PersistentVolumes et PersistentVolumeClaims
- **15.4. Exploitation**
  - 15.4.1. `kubectl` : `apply`, `get`, `describe`, `logs`, `exec`
  - 15.4.2. Mises à jour progressives et rollback
  - 15.4.3. Sondes (liveness, readiness), requests et limits
  - 15.4.4. Ingress
- **15.5. De Docker à Kubernetes**
  - 15.5.1. Correspondance des concepts (Compose, Swarm, Kubernetes)
  - 15.5.2. Migrer un fichier Compose (Kompose)
