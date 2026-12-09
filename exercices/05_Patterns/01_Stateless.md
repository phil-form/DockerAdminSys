# Exercice 1 — Galerie : rendre une application *stateless*

Notions travaillées : **état** d'une application (mémoire, disque du conteneur, journaux), **réplication** derrière un répartiteur, diagnostic (`docker diff`, en-têtes de réponse), **sessions collantes** (et leurs limites), **externalisation** de l'état (Redis, volume partagé, sortie standard), preuve par `read_only`.

> Prérequis : voir le [README](README.md). Application : dossier `galerie/`, copié dans `~/galerie` sur `manager1`. Chapitre de référence : partie 2, chapitre 4 (4.1).

## Le scénario

La galerie a été écrite pour **un seul serveur**. Elle a du succès : il faut la passer à **trois répliques** derrière un répartiteur, et pouvoir remplacer une réplique à tout moment (mise à jour, panne) **sans que personne ne s'en aperçoive**.

Pour les tests en ligne de commande, `curl` garde le cookie de session dans un fichier (`-c` pour l'écrire, `-b` pour l'envoyer) :

```bash
J=/tmp/galerie.cookies
curl -s -c $J -X POST localhost:8080/api/connexion -H 'Content-Type: application/json' -d '{"nom": "alice"}'
curl -s -b $J localhost:8080/api/moi
curl -s -b $J -X PUT --data-binary @images-test/rouge.png localhost:8080/api/images/rouge.png
curl -s -o /dev/null -w '%{http_code}\n' localhost:8080/images/rouge.png
```

Chaque réponse porte l'en-tête **`X-Servi-Par`** (nom du conteneur) : `curl -si ... | grep -i x-servi-par`.

---

## Partie 1 — Trois répliques

1. Lancez la version livrée (`docker compose up -d --build`, port **8080**), connectez-vous, déposez une image, affichez-la. Tout fonctionne.
2. Réécrivez **`compose.yaml`** pour la production :
   - un service **`lb`** (`nginx:1.28-alpine`), seul publié (port **8080**), configuré par le fichier fourni `nginx/lb.conf` ;
   - le service **`app`** en **3 répliques**, **sans** port publié.

   (Q) Pourquoi le fichier `lb.conf` utilise-t-il `resolver 127.0.0.11` et `server app:8000 resolve` plutôt qu'un simple `proxy_pass http://app:8000` ?
3. Rejouez le scénario de test : connexion, **6** appels à `/api/moi`, dépôt des **trois** images de `images-test/`, **3** appels à `/api/images`, puis l'affichage de chaque image **3 fois**. Ouvrez aussi `http://192.168.56.111:8080` dans un navigateur et rechargez plusieurs fois.

   (Q) Décrivez chaque anomalie et expliquez-la en vous aidant de `X-Servi-Par` et du champ `par` des réponses.

---

## Partie 2 — L'inventaire de l'état

1. Lisez `app/main.py` et complétez le tableau :

   | État | Où est-il gardé ? | Perdu au redémarrage du conteneur ? | Perdu à sa recréation ? | Partagé entre répliques ? |
   |------|-------------------|:---:|:---:|:---:|
   | Sessions | | | | |
   | Liste des images (métadonnées) | | | | |
   | Fichiers des images | | | | |
   | Journal d'accès | | | | |

2. Vérifiez vos réponses :

   ```bash
   docker compose ps -q app | xargs -n1 docker diff
   docker compose restart app            # puis : /api/moi, /api/images, une image
   docker compose up -d --force-recreate app
   ```

3. (Q) Où lire les journaux d'accès ? Que montre `docker compose logs app` ? Que deviennent ces journaux quand le conteneur est supprimé ?

---

## Partie 3 — Une fausse solution : les sessions collantes

1. Ajoutez `hash $remote_addr;` au bloc `upstream` de `lb.conf` (avec `sed -i` ou un éditeur), rechargez nginx (`docker compose exec lb nginx -s reload`) et appelez 6 fois `/api/info`. (Q) La répartition a-t-elle changé ? Comparez `docker compose exec lb cat /etc/nginx/conf.d/default.conf` avec le fichier de l'hôte, puis `ls -i` des deux côtés. Expliquez, faites en sorte que la modification soit prise en compte, et corrigez le montage pour la suite.
2. Rejouez le scénario de la partie 1.
3. (Q) Qu'est-ce qui est réglé ? Dans le navigateur d'un **autre** poste (ou depuis `worker1` : `curl 192.168.56.111:8080/api/images`), voit-on les images d'alice ?
4. Arrêtez la réplique qui sert alice (`docker stop <conteneur>`). (Q) Que devient sa session ? Ses images ?
5. (Q) Citez trois raisons pour lesquelles l'affinité de session n'est pas une solution. Revenez à la configuration sans `hash`.

---

## Partie 4 — Externaliser l'état

L'application sait déjà faire mieux, par configuration :

| Variable | Effet |
|----------|-------|
| `STOCKAGE=redis` (et `REDIS_URL`) | Sessions (avec expiration) et métadonnées dans Redis |
| `FICHIERS_DIR` | Répertoire des fichiers déposés |
| `JOURNAL=-` | Journal d'accès sur la **sortie standard** au lieu d'un fichier |

1. Modifiez `compose.yaml` :
   - un service **`redis`** (`redis:8-alpine`, persistance `appendonly`, volume nommé `redis-data`), non publié ;
   - les **fichiers** dans un volume nommé **`fichiers`**, partagé par les trois répliques ;
   - le journal sur la sortie standard.
2. Rejouez le scénario de la partie 1. (Q) Reste-t-il une anomalie ?
3. (Q) Le volume `fichiers` est monté sur `/app/fichiers`, et l'utilisateur `app` (non root) peut y écrire : pourquoi, alors qu'un volume neuf appartient d'ordinaire à `root` ? Que se passerait-il en le montant sur `/donnees` ? Comment le corriger (deux solutions) ?
4. (Q) Pourquoi les sessions ont-elles une **expiration** dans Redis, et pas dans la version en mémoire ? Qu'est-ce qui limitait leur durée de vie avant ?

---

## Partie 5 — Prouver que l'application est *stateless*

1. Rendez le système de fichiers des répliques **en lecture seule** (`read_only: true`) avec un `tmpfs` sur `/tmp`. Relancez et rejouez le scénario. (Q) Tout fonctionne-t-il ? Que prouve ce test ? Que donne maintenant `docker diff` ?
2. Passez à **5** répliques (`docker compose up -d --scale app=5`), puis, pendant que vous rappelez `/api/moi` en boucle, supprimez deux répliques (`docker rm -f`). (Q) Combien de requêtes échouent ? Pourquoi (pensez au délai `valid=5s` du résolveur et aux nouvelles tentatives de nginx) ?
3. `docker compose down` (sans `-v`), puis `up -d` : (Q) qu'est-ce qui a survécu ? Où est maintenant **tout** l'état de l'application ?

---

## Bonus

- Activez `proxy_next_upstream error timeout http_502;` dans `lb.conf` et refaites la partie 5.2.
- Ajoutez un service `nettoyage` qui supprime toutes les heures les fichiers de `fichiers` qui n'ont plus d'entrée dans Redis. Est-ce une application *stateless* ?
- (Q) En Swarm, sur trois nœuds, que devient le volume `fichiers` ? Proposez deux solutions (volume NFS, stockage objet type S3/MinIO) et ce qu'il faudrait changer dans le code pour la seconde.

## Nettoyage

```bash
docker compose down -v
```
