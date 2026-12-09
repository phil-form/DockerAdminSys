# Exercice 2 — Galerie : des sidecars

Notions travaillées : **sidecar** (conteneur auxiliaire qui partage le réseau, un volume ou les processus d'un autre), sidecar **proxy** (`network_mode: service:`), sidecar de **journaux** (volume partagé en lecture seule), sidecar de **débogage** (`--network container:`, `--pid container:`), **appariement** sidecar / réplique, piège du **redémarrage**, et en bonus un **ambassadeur**.

> Prérequis : l'exercice 1 terminé (`compose.yaml` *stateless* : `lb`, `app` en 3 répliques, `redis`, volume `fichiers`). Chapitre de référence : partie 2, chapitre 4 (4.2, et 4.3 pour le bonus).

## Le scénario

L'équipe sécurité impose trois règles pour la mise en production :

1. l'application ne doit **jamais** être joignable directement : chaque réplique est protégée par un **proxy** qui ajoute des en-têtes de sécurité, limite la taille des dépôts et refuse les méthodes inutiles ;
2. le journal d'accès **dans un fichier** doit être conservé (un outil d'audit le lit) **et** visible dans `docker compose logs` ;
3. aucun outil de diagnostic (`curl`, `ss`, `ps`) dans l'image de l'application.

**On ne modifie ni le code ni l'image** : tout se fait par la configuration et par des conteneurs supplémentaires.

---

## Partie 1 — Un sidecar proxy (une réplique)

Travaillez d'abord avec **une** seule réplique, dans un fichier `sidecar.yaml` (projet séparé : `docker compose -f sidecar.yaml -p sidecar ...`).

1. Écrivez `sidecar.yaml` :
   - `app` (image `galerie:1.0.0`, `STOCKAGE=memoire`) qui n'écoute que sur **`127.0.0.1`** (variable `HOST`) ;
   - `proxy` (`nginx:1.28-alpine`) **dans l'espace réseau** de `app` (`network_mode: "service:app"`), qui écoute sur le port **80** et relaie vers `127.0.0.1:8000`, avec :
     - les en-têtes `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` et `Referrer-Policy: no-referrer` ;
     - des dépôts limités à **1 Mo** ;
     - seules les méthodes `GET`, `HEAD`, `POST` et `PUT` acceptées (sinon **405**) ;
   - le port **8081** de l'hôte publié vers le port 80 du proxy. Sur quel service faut-il le déclarer ?
2. Testez :

   ```bash
   curl -si localhost:8081/api/info | head -12
   curl -s -o /dev/null -w '%{http_code}\n' -X DELETE localhost:8081/api/images/x
   head -c 2000000 /dev/zero > /tmp/gros.bin
   curl -s -o /dev/null -w '%{http_code}\n' -X PUT --data-binary @/tmp/gros.bin localhost:8081/api/images/gros.bin
   ```

3. (Q) Peut-on joindre l'application **sans** le proxy (depuis l'hôte, depuis un autre conteneur du même réseau) ? Prouvez-le. Comparez le nom d'hôte, l'adresse IP et les ports en écoute des conteneurs `app` et `proxy`.

---

## Partie 2 — Un sidecar de journaux

L'application écrit son journal d'accès dans `/app/journaux/acces.log` (comportement par défaut, sans `JOURNAL=-`).

1. Ajoutez à `sidecar.yaml` un volume `journaux` monté dans `app`, et un service **`journaux`** (`alpine:3.22`) qui le monte **en lecture seule** et recopie le fichier sur sa sortie standard (`tail -F`).
2. Faites quelques requêtes, puis comparez `docker compose -p sidecar logs app` et `docker compose -p sidecar logs journaux`. (Q) Pourquoi `tail -F` et non `tail -f` ? Pourquoi la lecture seule ?
3. (Q) Ce fichier grossit sans fin. Qui doit le faire tourner (*rotation*) ? Que se passe-t-il pour `tail -F` lors d'une rotation ?
4. (Q) Quand faut-il préférer ce pattern, et quand faut-il plutôt modifier l'application (sortie standard) ?

---

## Partie 3 — Le piège du redémarrage

1. Redémarrez **l'application seule**, hors de Compose : `docker restart sidecar-app-1`. Testez `localhost:8081`. (Q) Que se passe-t-il ? Inspectez le réseau du proxy (`docker exec sidecar-proxy-1 ip addr`). Expliquez, puis réparez.
2. Recommencez avec `docker compose -p sidecar restart app`. (Q) Le proxy suit-il ? Ajoutez au proxy `depends_on: app: {condition: service_started, restart: true}` et recommencez.
3. (Q) Que se passe-t-il si `app` est **recréé** (`docker compose up -d --force-recreate app`) ?

---

## Partie 4 — Un sidecar de débogage

L'image de l'application ne contient aucun outil de diagnostic.

1. Essayez `docker exec sidecar-app-1 ss -tlnp` et `docker exec sidecar-app-1 ps aux`.
2. Lancez un conteneur `nicolaka/netshoot` **temporaire** (`docker run --rm -it ...`) qui partage le réseau **et** les processus de `sidecar-app-1`, et, depuis ce conteneur :
   - listez les ports en écoute et les processus ;
   - appelez l'application sur `127.0.0.1:8000` sans passer par le proxy ;
   - lisez le journal d'accès par `/proc/<pid>/root/app/journaux/acces.log`. (Q) Pourquoi est-ce refusé alors que vous êtes `root` ? Quelle capacité faut-il ajouter ?
3. (Q) Que voit-on avec `--pid container:` et pas sans ? Pourquoi ce sidecar ne doit-il **pas** rester en production ?

---

## Partie 5 — Plusieurs répliques

Revenez au `compose.yaml` *stateless* de l'exercice 1 et ajoutez-y le proxy et le sidecar de journaux.

1. **Essai naïf** : un service `proxy` avec `network_mode: "service:app"` et `deploy.replicas: 3`, comme `app`. Lancez, puis :

   ```bash
   docker compose ps -a
   docker compose logs proxy | grep -i -m3 -e emerg -e error
   ```

   (Q) Combien de proxys fonctionnent ? Dans quels espaces réseau sont-ils ? Pourquoi ?
2. **Un couple par réplique** : réécrivez le fichier avec des services `app-1`, `app-2`, `app-3` et leurs sidecars `proxy-N` et `journaux-N`, **sans** répéter la configuration (ancres YAML `x-app: &app` et `<<: *app`). Le répartiteur `lb` doit viser les **proxys**, jamais les applications : utilisez un **alias réseau** commun (`galerie`) et adaptez `lb.conf`.
3. Vérifiez : 6 appels à `/api/info` par le répartiteur (les en-têtes de sécurité sont-ils présents ?), `docker compose logs journaux-2`, et l'impossibilité de joindre `app-1:8000` depuis `lb`.
4. (Q) Combien de conteneurs pour 3 répliques ? Qu'est-ce qui serait plus simple si le proxy et l'application étaient **dans la même image** (ou si l'application gérait elle-même les en-têtes) ? Quand le sidecar vaut-il ce coût ?

---

## Bonus — Un ambassadeur

Redis est déplacé sur une autre machine (`worker1`) : `docker run -d --name redis-externe -p 6379:6379 redis:8-alpine`.

1. Sans changer `REDIS_URL` de l'application (qui reste `redis://redis:6379/0`), ajoutez un service **`redis`** qui est un **ambassadeur** : un nginx en mode `stream` qui relaie le port 6379 vers `192.168.56.112:6379`.
2. (Q) Qu'apporte l'ambassadeur par rapport à `REDIS_URL=redis://192.168.56.112:6379/0` ? Ajoutez une bascule (`backup`) vers un second Redis sur `worker2`.

## Nettoyage

```bash
docker compose -p sidecar -f sidecar.yaml down -v
docker compose down -v
rm -f /tmp/gros.bin
# Bonus, sur worker1 (et worker2) :
docker rm -f redis-externe redis-secours
```
