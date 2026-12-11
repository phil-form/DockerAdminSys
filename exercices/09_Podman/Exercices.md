# Exercices — Podman (bases)

Environnement : la VM `worker2` du laboratoire (Podman et Docker y sont installés). Travaillez avec l'utilisateur `vagrant`, **sans `sudo`** : c'est le mode *rootless* de Podman. Placez vos fichiers dans `~/tp-podman/`.

Les questions marquées **(Q)** attendent une explication, pas seulement une commande.

# Exercice 1 — Installation et images

1.  Affichez la version de Podman. Avec `podman info`, retrouvez : s'il tourne en mode *rootless*, et dans quel dossier il stocke ses images.
2.  Téléchargez l'image `nginx:alpine`, comme avec Docker. (Q) Que se passe-t-il, et pourquoi ? Corrigez la commande.
3.  Listez les images avec `podman images`, puis avec `docker images`, puis avec `sudo podman images`. (Q) Pourquoi trois listes différentes sur la même machine ?

# Exercice 2 — Premier conteneur, sans démon

1.  Lancez un conteneur nginx en arrière-plan, nommé `web`, publié sur le port 8080. Vérifiez qu'il tourne, affichez ses journaux et testez-le avec `curl`.
2.  Affichez l'arbre des processus de `vagrant` : `ps -o pid,ppid,user,comm --forest -u vagrant`. (Q) Quel processus est le parent de nginx ? Y a-t-il un démon Podman, comme `dockerd` pour Docker ? (vérifiez aussi `systemctl --user status podman.socket`).
3.  Lancez un second nginx, `web80`, publié sur le port **80**. (Q) Que se passe-t-il ? Dans quel état est `web80` ? Pourquoi Docker n'a-t-il pas ce problème ?

# Exercice 3 — Rootless : qui est root ?

1.  Affichez l'identité de l'utilisateur dans `web` (`id`).
2.  Comparez avec `podman top web user huser pid args`, puis avec `ps -o user,pid,args -C nginx` sur l'hôte. (Q) Sous quels utilisateurs de l'hôte tournent le processus maître et les *workers* de nginx ?
3.  Affichez `/etc/subuid` et la table de correspondance des UID (`podman unshare cat /proc/self/uid_map`). (Q) Retrouvez par le calcul l'UID de l'hôte des *workers*, sachant que l'utilisateur `nginx` a l'UID 101 dans le conteneur.
4.  Lancez le même nginx avec **Docker** (`docker run -d --name cmp nginx:1.28-alpine`) et regardez ses processus sur l'hôte. (Q) Si un attaquant s'échappe du conteneur, quels droits obtient-il dans chaque cas ?

# Exercice 4 — Fichiers et volumes

1.  Créez `~/tp-podman/site/index.html`. Relancez `web` (port 8080) en montant ce dossier, en lecture seule, sur le dossier servi par nginx. Vérifiez avec `curl`, puis essayez d'écrire dans le dossier depuis le conteneur.
2.  Créez `~/tp-podman/partage`. Avec un conteneur `alpine:3.22` jetable qui monte ce dossier sur `/partage` :
    - créez `/partage/par-root.txt` (utilisateur par défaut) ;
    - avec `--user 101`, créez un dossier `/partage/d` contenant un fichier `f`.

    Affichez les propriétaires sur l'hôte avec `ls -ln`. (Q) Expliquez les UID affichés.
3.  Supprimez `~/tp-podman/partage/d` depuis l'hôte. (Q) Pourquoi cela échoue-t-il, alors que le dossier est dans **votre** répertoire personnel ? Trouvez une commande Podman qui permet de le supprimer.
4.  Créez `~/tp-podman/proprio`, puis montez-le avec l'option `:U` dans un conteneur lancé avec `--user 101`, qui y crée un fichier. (Q) Qu'a fait `:U` ?
5.  Créez un volume nommé `donnees`. (Q) Où sont stockées ses données sur l'hôte ? Comparez avec Docker.

# Exercice 5 — Construire une image

1.  Dans `~/tp-podman/image/`, écrivez un `Containerfile` (même syntaxe qu'un `Dockerfile`) qui part de `nginx:alpine` et copie votre `index.html`. Construisez l'image `monsite:1.0`. (Q) Sous quel nom complet apparaît-elle dans `podman images` ?
2.  Lancez-la avec `podman run -d --name monsite -p 8081:80 monsite`. (Q) Pourquoi l'erreur ? Corrigez.
3.  L'image `formation/web:1` existe dans Docker, pas dans Podman. Copiez-la de Docker vers Podman **sans passer par un registry**.

# Exercice 6 — Premier pod

1.  Créez un pod `site` qui publie le port 8080 vers le port 80. Listez les pods, puis les conteneurs avec `podman ps -a --pod`. (Q) Le pod est vide, et pourtant il contient déjà un conteneur : lequel, et à quoi sert-il ?
2.  Lancez un nginx `web` **dans le pod**. Testez `curl localhost:8080` depuis l'hôte, puis, depuis un conteneur `alpine:3.22` jetable lancé dans le même pod, `wget -qO- localhost`. (Q) Pourquoi `localhost` fonctionne-t-il entre deux conteneurs différents ?
3.  Lancez un second nginx, `web2`, dans le même pod. Attendez quelques secondes. (Q) Dans quel état est-il, et pourquoi ? (regardez ses journaux)
4.  Arrêtez le pod, puis supprimez-le avec tous ses conteneurs, en une commande chacun.

# Nettoyage

Supprimez tout ce que vous avez créé : conteneurs (Podman **et** Docker), pod, volume, images `monsite:1.0`, `formation/web:1` (côté Podman) et `nginx:alpine`, ainsi que `~/tp-podman` (attention aux fichiers des exercices 4.3 et 4.4).
