# outagebell

[English](README.md)

outagebell vérifie une liste de sites web et envoie un message Discord quand l'un d'eux tombe, quand il revient, ou quand son certificat SSL va expirer.

![Tableau de bord avec un site en panne et trois autres sites](docs/dashboard.png)

## Installation

Il faut Python 3.11 ou plus récent et [pipx](https://pipx.pypa.io).

```
pipx install git+https://github.com/0qjr/outagebell
```

## Utilisation

### 1. Créer le hash du mot de passe

```
$ outagebell hash-password --lang fr
Mot de passe :
Répétez le mot de passe :
scrypt:32768:8:1$KiJHoyvLn4n6mpSn$094062cfe6ff83a8d52bfd5cf8b810bd44c5a6c6da2267aa30d7a18cd45e6efae4ca0e3a5f7f1d4598906104e94711855f8ef7edf4bc1e480a327eb1a37736ba
```

### 2. Créer une clé secrète

Elle signe le cookie de connexion.

```
python -c "import secrets; print(secrets.token_hex(32))"
```

### 3. Définir les variables et lancer

Gardez les guillemets simples : le hash contient des signes `$`.

Linux et macOS :

```
export OUTAGEBELL_PASSWORD_HASH='scrypt:...'
export OUTAGEBELL_SECRET_KEY='...'
export OUTAGEBELL_DISCORD_WEBHOOK='https://discord.com/api/webhooks/...'
outagebell run
```

Windows PowerShell :

```
$env:OUTAGEBELL_PASSWORD_HASH = 'scrypt:...'
$env:OUTAGEBELL_SECRET_KEY = '...'
$env:OUTAGEBELL_DISCORD_WEBHOOK = 'https://discord.com/api/webhooks/...'
outagebell run
```

Ouvrez http://127.0.0.1:8000, connectez vous et ajoutez un site. Il est vérifié tout de suite, puis toutes les 5 minutes sauf si vous choisissez une autre fréquence.

Pour obtenir l'adresse du webhook dans Discord : paramètres du salon, Intégrations, Webhooks, Nouveau webhook, Copier l'URL du webhook.

### Alertes

Messages reçus pendant un essai où un serveur local a été coupé, puis relancé :

```
Boutique est en panne
Connexion impossible. Premier échec : 21 décembre 2026 21:01.

Boutique est de nouveau en ligne
La coupure a duré 16 s.
```

| Événement | Moment de l'envoi |
|---|---|
| Panne | Après 2 échecs de suite, une fois par incident |
| Retour en ligne | À la première vérification réussie, avec la durée de la coupure |
| Certificat SSL | 14, 7 et 1 jours avant l'expiration, une fois par seuil |

Une vérification échoue quand le site ne répond pas en 10 secondes, renvoie un code HTTP de 400 ou plus, a un certificat invalide, ou ne contient pas le texte attendu.

### Page de statut publique

Cochez « Afficher sur la page de statut publique » dans les réglages d'un site. Il apparaît alors sur `/status`, accessible sans mot de passe. Cette page montre le nom, l'état et la disponibilité, jamais l'adresse ni la cause d'une panne. Elle n'existe pas tant qu'aucun site n'est public.

## Configuration

| Variable | Obligatoire | Rôle |
|---|---|---|
| `OUTAGEBELL_PASSWORD_HASH` | oui | Hash affiché par `outagebell hash-password` |
| `OUTAGEBELL_SECRET_KEY` | oui | Texte aléatoire d'au moins 32 caractères |
| `OUTAGEBELL_DISCORD_WEBHOOK` | non | Adresse du webhook. Sans elle, aucune alerte n'est envoyée |
| `OUTAGEBELL_DATABASE` | non | Chemin du fichier SQLite, `outagebell.db` par défaut |
| `OUTAGEBELL_PROXY_COUNT` | non | Nombre de proxys de confiance devant l'application, 0 par défaut |
| `OUTAGEBELL_LANGUAGE` | non | Langue des alertes, `en` ou `fr`. Celle du système par défaut |

Les pages web suivent la langue du navigateur. Des liens en bas de chaque page changent la langue et le thème.

`outagebell run` accepte `--host`, `--port`, `--debug` et `--lang`. Toutes les commandes répondent à `--help`.

### Serveur de production

`outagebell run` utilise le serveur de développement de Flask. Sur un serveur Linux ou macOS, utilisez gunicorn, installé avec outagebell :

```
git clone https://github.com/0qjr/outagebell
cd outagebell
python3 -m venv .venv
.venv/bin/pip install .
.venv/bin/gunicorn outagebell.wsgi:application --workers 1 --threads 8
```

Gardez un seul worker. Les vérifications tournent dans le processus web : deux workers feraient chaque vérification en double et pourraient compter une coupure comme deux échecs d'un coup.

Derrière un proxy HTTPS comme nginx ou Caddy, mettez `OUTAGEBELL_PROXY_COUNT` à 1. Le cookie de connexion est alors réservé au HTTPS et la limite de tentatives s'applique à l'adresse du visiteur. Laissez 0 quand il n'y a pas de proxy.

### Railway

Le dépôt contient un `Dockerfile` et un `railway.json`.

1. Créez un projet à partir de votre copie du dépôt.
2. Ajoutez un volume au service, avec `/data` comme chemin de montage. Sans volume, l'historique est perdu à chaque déploiement.
3. Ajoutez les variables `OUTAGEBELL_PASSWORD_HASH`, `OUTAGEBELL_SECRET_KEY` et `OUTAGEBELL_DISCORD_WEBHOOK`.
4. Ajoutez `OUTAGEBELL_DATABASE` avec la valeur `/data/outagebell.db`, et `OUTAGEBELL_PROXY_COUNT` avec la valeur `1`.
5. Générez un domaine public dans les réglages réseau.

Gardez un seul réplica et n'activez pas la mise en veille, qui arrêterait les vérifications.

## Limites connues

* Toutes les vérifications partent d'un seul endroit. Un problème de réseau sur la machine qui fait tourner outagebell ressemble à une panne de vos sites.
* Si outagebell s'arrête, rien ne vous prévient.
* Le texte attendu est cherché dans les 2 premiers Mo du code source envoyé par le serveur, pas dans ce que JavaScript ajoute ensuite.
* La page est demandée sans cookie ni connexion, et les sites qui bloquent les robots peuvent apparaître en panne.
* La disponibilité est la part de vérifications réussies. Une coupure plus courte que l'intervalle entre deux vérifications peut passer inaperçue.
* Une alerte refusée par Discord est réessayée pendant 24 heures, puis abandonnée. Si le processus est tué juste après l'acceptation d'un message par Discord, ce message peut partir deux fois.
* Les mesures sont supprimées après 90 jours. Les incidents sont conservés.
* Le tableau de bord a un seul mot de passe et pas de comptes utilisateurs. Celui qui le possède peut faire appeler n'importe quelle adresse par le serveur, y compris sur son réseau local.

## Développement

```
python -m venv .venv
```

Activez l'environnement, puis :

```
pip install -e ".[dev]"
ruff check .
pytest
```

## Licence

[MIT](LICENSE)
