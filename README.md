# outagebell

[Français](README.fr.md)

outagebell checks a list of websites and sends a Discord message when one goes down, when it comes back, or when its SSL certificate is about to expire.

![Dashboard with one site down and three other sites](docs/dashboard.png)

## Installation

Python 3.11 or later and [pipx](https://pipx.pypa.io) are required.

```
pipx install git+https://github.com/0qjr/outagebell
```

## Usage

### 1. Create the password hash

```
$ outagebell hash-password --lang en
Password:
Repeat the password:
scrypt:32768:8:1$KiJHoyvLn4n6mpSn$094062cfe6ff83a8d52bfd5cf8b810bd44c5a6c6da2267aa30d7a18cd45e6efae4ca0e3a5f7f1d4598906104e94711855f8ef7edf4bc1e480a327eb1a37736ba
```

### 2. Create a secret key

It signs the login cookie.

```
python -c "import secrets; print(secrets.token_hex(32))"
```

### 3. Set the variables and start

Keep the single quotes: the hash contains `$` signs.

Linux and macOS:

```
export OUTAGEBELL_PASSWORD_HASH='scrypt:...'
export OUTAGEBELL_SECRET_KEY='...'
export OUTAGEBELL_DISCORD_WEBHOOK='https://discord.com/api/webhooks/...'
outagebell run
```

Windows PowerShell:

```
$env:OUTAGEBELL_PASSWORD_HASH = 'scrypt:...'
$env:OUTAGEBELL_SECRET_KEY = '...'
$env:OUTAGEBELL_DISCORD_WEBHOOK = 'https://discord.com/api/webhooks/...'
outagebell run
```

Open http://127.0.0.1:8000, log in and add a site. It is checked right away, then every 5 minutes unless you choose another frequency.

To get the webhook address in Discord: channel settings, Integrations, Webhooks, New webhook, Copy webhook URL.

### Alerts

Messages received during a test where a local server was stopped, then started again:

```
Boutique is down
Connection impossible. First failure: December 21, 2026 9:01 PM.

Boutique is back online
The outage lasted 16 s.
```

| Event | When the message is sent |
|---|---|
| Down | After 2 failed checks in a row, once per incident |
| Back online | At the first successful check, with the length of the outage |
| SSL certificate | 14, 7 and 1 days before it expires, once per threshold |

A check fails when the site does not answer within 10 seconds, returns an HTTP code of 400 or more, has an invalid certificate, or does not contain the expected text.

### Public status page

Tick "Show on the public status page" in the settings of a site. It then appears on `/status`, which needs no password. That page shows the name, the state and the availability, never the address or the cause of an outage. It does not exist while no site is public.

## Configuration

| Variable | Required | Role |
|---|---|---|
| `OUTAGEBELL_PASSWORD_HASH` | yes | Hash printed by `outagebell hash-password` |
| `OUTAGEBELL_SECRET_KEY` | yes | Random text of at least 32 characters |
| `OUTAGEBELL_DISCORD_WEBHOOK` | no | Webhook address. Without it, no alert is sent |
| `OUTAGEBELL_DATABASE` | no | Path of the SQLite file, `outagebell.db` by default |
| `OUTAGEBELL_PROXY_COUNT` | no | Number of trusted proxies in front of the application, 0 by default |
| `OUTAGEBELL_LANGUAGE` | no | Language of the alerts, `en` or `fr`. The system language by default |

The web pages follow the language of the browser. Links at the bottom of each page change the language and the theme.

`outagebell run` accepts `--host`, `--port`, `--debug` and `--lang`. All commands answer to `--help`.

### Production server

`outagebell run` uses the Flask development server. On a Linux or macOS server, use gunicorn, which is installed with outagebell:

```
git clone https://github.com/0qjr/outagebell
cd outagebell
python3 -m venv .venv
.venv/bin/pip install .
.venv/bin/gunicorn outagebell.wsgi:application --workers 1 --threads 8
```

Keep a single worker. The checks run inside the web process, so two workers would run every check twice and could count one outage as two failures at once.

Behind an HTTPS proxy such as nginx or Caddy, set `OUTAGEBELL_PROXY_COUNT` to 1. The login cookie is then limited to HTTPS and the login limit applies to the address of the visitor. Leave 0 when there is no proxy.

### Railway

The repository contains a `Dockerfile` and a `railway.json`.

1. Create a project from your copy of the repository.
2. Add a volume to the service, with `/data` as mount path. Without a volume, the history is lost at each deployment.
3. Add the variables `OUTAGEBELL_PASSWORD_HASH`, `OUTAGEBELL_SECRET_KEY` and `OUTAGEBELL_DISCORD_WEBHOOK`.
4. Add `OUTAGEBELL_DATABASE` with the value `/data/outagebell.db`, and `OUTAGEBELL_PROXY_COUNT` with the value `1`.
5. Generate a public domain in the network settings.

Keep one replica and do not enable the sleep mode, which would stop the checks.

## Known limits

* All checks start from one place. A network problem on the machine running outagebell looks like an outage of your sites.
* If outagebell itself stops, nothing warns you.
* The expected text is searched in the first 2 MB of the source sent by the server, not in what JavaScript adds later.
* The page is requested without cookies or login, and sites that block robots can appear as down.
* Availability is the share of successful checks. An outage shorter than the interval between two checks can go unnoticed.
* An alert that Discord did not accept is tried again for 24 hours, then dropped. If the process is killed just after Discord accepted a message, that message can be sent twice.
* Measurements are deleted after 90 days. Incidents are kept.
* The dashboard has a single password and no user accounts. Whoever has it can make the server request any address, including on its local network.

## Development

```
python -m venv .venv
```

Activate the environment, then:

```
pip install -e ".[dev]"
ruff check .
pytest
```

## License

[MIT](LICENSE)
