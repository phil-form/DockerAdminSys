# Exercice 1 — Les images
1.  Téléchargez l'image nginx:alpine sans lancer de container.
2.  Listez les images présentes localement. Notez la taille de nginx:alpine.
3.  Avec docker image inspect, retrouvez : le port exposé par l'image, la commande lancée au démarrage (Cmd) et le point d'entrée (Entrypoint).
4.  Affichez l'historique des couches de l'image.

# Exercice 2 — Premier container

1.  Lancez un container nginx en arrière-plan, nommé web1.
2.  Vérifiez qu'il tourne. Affichez ses logs.
3.  Depuis votre navigateur ou avec curl localhost, essayez d'atteindre nginx. (Q) Pourquoi ça ne répond pas ?
4.  Récupérez l'adresse IP du container avec docker inspect et un filtre -f, puis faites un curl sur cette IP (Linux natif uniquement).
5.  Arrêtez web1, listez les containers actifs, puis tous les containers. Redémarrez-le.
6.  Supprimez web1 en une seule commande alors qu'il tourne.

# Exercice 3 — Publier un port (port forwarding)
1.  Lancez web2 en publiant le port 80 du container sur le port 8080 de l'hôte. Vérifiez avec curl -I localhost:8080.
2.  Affichez la correspondance des ports du container avec une commande dédiée.
3.  Lancez web3 sur le même port 8080 de l'hôte. (Q) Que se passe-t-il ? Dans quel état est web3 ?
4.  Lancez web4 publié uniquement sur 127.0.0.1, port 8081. (Q) Quel est l'intérêt sur un serveur exposé à Internet ?
5.  Lancez web5 avec -P (majuscule). Quel port de l'hôte a été choisi ?

# Exercice 4 — Entrer dans un container
1.  Lancez web publié sur 8080. Ouvrez un shell interactif dedans (attention : l'image alpine n'a pas bash).
2.  Trouvez où nginx sert ses fichiers et où se trouve sa configuration.
3.  Sans entrer dans le container, exécutez une commande qui remplace le contenu de index.html par `<h1>Modifie a chaud</h1>`. Vérifiez avec curl. (echo "`<h1>Hello</h1>`" > fichier.html)
4.  Supprimez le container puis recréez-le avec la même commande. (Q) Qu'est devenue votre modification ? Pourquoi ?
5.  Copiez le fichier /etc/nginx/conf.d/default.conf du container vers ~/tp-docker/conf/ sur l'hôte (il servira à l'exercice 7).

# Exercice 5 — Bind mount

1.  Créez ~/tp-docker/site/index.html avec un contenu de votre choix.
2.  Lancez web (port 8080) en montant ce dossier sur le dossier servi par nginx, en lecture seule.
3.  Modifiez index.html sur l'hôte, sans toucher au container. Rechargez la page.
4.  Depuis le container, essayez de créer un fichier dans le dossier monté. (Q) Quel message obtenez-vous ?
5.  Supprimez index.html de l'hôte. (Q) Que renvoie nginx ? Pourquoi la page par défaut de nginx n'apparaît-elle pas ?
6.  Réécrivez la commande de l'étape 2 avec la syntaxe --mount.

# Exercice 6 — Volume nommé

1.  Créez un volume site-data. Listez les volumes, puis inspectez-le : où sont stockées ses données sur l'hôte ?
2.  Lancez web (port 8080) en montant site-data sur le dossier servi par nginx. Faites un curl.
3.  (Q) Le volume était vide à sa création, et pourtant nginx sert sa page par défaut. Expliquez. Comparez avec l'étape 5 de l'exercice 5.
4.  Modifiez index.html via docker exec. Supprimez le container, recréez-le avec le même volume : la modification est-elle toujours là ?
5.  Lancez un container jetable alpine qui monte le même volume et affiche le contenu de index.html.

# Exercice 7 — Modifier la configuration nginx : déplacer le port

Objectif : nginx doit écouter sur le port 8080 dans le container au lieu de 80, sans reconstruire d'image.
1.  Dans la copie ~/tp-docker/conf/default.conf (exercice 4), changez listen 80; en listen 8080; (et la ligne IPv6 si présente).
2.  Lancez webconf en montant le dossier conf/ sur /etc/nginx/conf.d, en lecture seule, avec -p 9000:80. Faites curl localhost:9000. (Q) Que se passe-t-il, et pourquoi ?
3.  Prouvez votre diagnostic : affichez depuis le container les ports sur lesquels nginx écoute.
4.  Corrigez le lancement pour que curl localhost:9000 fonctionne.

