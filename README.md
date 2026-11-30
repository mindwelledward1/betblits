# BetBlits

A sportsbook and casino platform: a player website, an admin portal, a Django
REST backend, an in-house Aviator crash game, a WhatsApp bot and an Erlang
realtime engine for live odds and chat. Everything runs in Docker behind one
Nginx gateway with Let's Encrypt TLS.

> **Read [NOTICE.md](NOTICE.md) before going live.** The operator, not the
> software, is responsible for licensing, KYC/AML, responsible gambling and the
> legal pages under `apps/web/src/app/legal/` (templates with placeholders).

---

## Contents

1. [What's inside](#whats-inside)
2. [Requirements](#requirements)
3. [Install for local development (Docker)](#install-for-local-development-docker) ← start here
4. [Backend without Docker (for tests and backend work)](#backend-without-docker)
5. [Install on a production server](#install-on-a-production-server)
6. [Configuration reference](#configuration-reference)
7. [Everyday commands](#everyday-commands)
8. [Troubleshooting](#troubleshooting)
9. [Further docs](#further-docs)

---

## What's inside

| Part | Folder | Tech |
|------|--------|------|
| Player website | `apps/web` | Next.js 16, React 19, TypeScript, Tailwind v4 |
| Admin portal (served at `/admin-portal`) | `apps/admin` | Next.js 16 |
| Shared UI components | `packages/ui` | shadcn/ui + Tailwind |
| REST API, Django admin, Celery jobs, Aviator round runner | `backend` | Python 3.12, Django 5.1, DRF, Celery |
| Realtime WebSockets (live odds, chat) | `realtime` | Erlang/OTP 27, Cowboy |
| Gateway | `nginx` | Nginx + certbot |
| Data | — | PostgreSQL 16, Redis 7 |

Backend apps (`backend/apps/`): `accounts`, `wallet`, `sportsbook`, `casino`,
`jet` (Aviator), `promotions`, `affiliates`, `revenue`, `risk`, `livechat`,
`chatbot` (WhatsApp), `notifications`, `branding`. See
[backend/apps/README.md](backend/apps/README.md) for how they are structured.

**How requests are routed** (Nginx is the only service exposed to the outside):

| URL path | Goes to |
|----------|---------|
| `/` | Player website |
| `/admin-portal` | Admin portal |
| `/api/` | Django REST API |
| `/django-admin/` | Django's raw database admin |
| `/ws/` | Erlang WebSocket engine |

---

## Requirements

**For the Docker install (recommended):**

- [Docker Engine](https://docs.docker.com/engine/install/) 24+ with the
  **Docker Compose v2** plugin (the `docker compose` command, not
  `docker-compose`). On Windows/macOS, Docker Desktop includes both.
- Git
- About 6 GB of free disk space and 4 GB of RAM for the full stack.

**Only if you also want to run parts outside Docker:**

- Python 3.12 or newer (for the backend and its tests)
- Node.js 20+ and pnpm 9 (`corepack enable` installs the pinned pnpm)

---

## Install for local development (Docker)

This gives you the whole platform on your machine with hot reload, over plain
HTTP, with no TLS.

### Step 1 — Get the code

```bash
git clone https://github.com/mindwelledward1/betblits.git
```

```bash
cd betblits
```

### Step 2 — Create your `.env` file

```bash
cp .env.example .env
```

For local use the defaults work as they are. If you want to change the
passwords, open `.env` and edit `POSTGRES_PASSWORD`, `DJANGO_SECRET_KEY` and
`DJANGO_SUPERUSER_PASSWORD`. Leave `PSP_PROVIDER=stub` so deposits are credited
instantly with test money and no real payment provider is needed.

> `.env` holds secrets and is git-ignored. Never commit it.

### Step 3 — Build and start everything

```bash
docker compose up --build
```

The first build takes several minutes (it installs Node, Python and Erlang
dependencies). `docker-compose.override.yml` is picked up automatically and
switches the stack into dev mode. Wait until the logs show
`[entrypoint] starting gunicorn on :8000…` and the Next.js servers report
`Ready`.

To run it in the background instead, add `-d`, then follow logs with
`docker compose logs -f`.

### Step 4 — Load the demo data (optional)

In a second terminal:

```bash
docker compose exec django python manage.py seed_demo
```

This adds the Aviator game entry and demo promotions/tournaments. It is safe to
run more than once. Matches arrive from the football feed once
`API_FOOTBALL_KEY` is set (see [Configuration](#configuration-reference)).

### Step 5 — Open the apps

| What | URL |
|------|-----|
| Player website | http://localhost/ (or directly http://localhost:3000) |
| Admin portal | http://localhost/admin-portal (or http://localhost:3001/admin-portal) |
| REST API | http://localhost/api/ |
| Health check | http://localhost/api/health/ |
| Django admin | http://localhost/django-admin/ |

### Step 6 — Sign in as admin

The superuser from `.env` (`DJANGO_SUPERUSER_USERNAME` /
`DJANGO_SUPERUSER_PASSWORD`, default `admin` / `change-me-superuser-password`)
is created on first boot. If you need another one:

```bash
docker compose exec django python manage.py createsuperuser
```

### Stopping

```bash
docker compose down
```

Your database is kept in a Docker volume. To wipe it and start fresh, add
`-v` (this deletes all local data):

```bash
docker compose down -v
```

---

## Backend without Docker

Useful for running the test suite or working on the Django code quickly. With
no `DATABASE_URL` or `POSTGRES_*` variables set, Django uses a local SQLite
file (`backend/db.sqlite3`), so you don't need Postgres.

### Step 1 — Create a virtual environment

```bash
cd backend
```

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

On Windows PowerShell use `.venv\Scripts\Activate.ps1` instead.

### Step 2 — Install dependencies

```bash
pip install -r requirements.txt
```

### Step 3 — Create the database and demo data

```bash
python manage.py migrate
```

```bash
python manage.py seed_demo
```

```bash
python manage.py createsuperuser
```

### Step 4 — Run the API

```bash
DJANGO_DEBUG=true python manage.py runserver
```

The API is now at http://127.0.0.1:8000/ (no `/api` prefix — Nginx adds that
in the Docker setup) and the Django admin at http://127.0.0.1:8000/django-admin/.

### Step 5 — Run the tests

```bash
pytest
```

Run one file with e.g. `pytest apps/wallet/test_paynow.py`, or stop at the
first failure with `pytest -x`.

### Frontend checks without Docker

From the repository root:

```bash
corepack enable
```

```bash
pnpm install
```

```bash
pnpm --filter web typecheck
```

```bash
pnpm build
```

---

## Install on a production server

These are the steps for a single Linux server (Ubuntu 22.04/24.04 or similar)
with a public IP address. The full background is in
[DEPLOYMENT.md](DEPLOYMENT.md).

> **Always pass `-f docker-compose.yml`** in production. Without it, Docker
> also loads `docker-compose.override.yml` (the dev setup) and the site will
> not work correctly.

### Step 1 — Prepare the server

1. Install Docker Engine and the Compose plugin:
   https://docs.docker.com/engine/install/
2. Open ports **80** and **443** in the server firewall.
3. In your DNS provider, point an **A record** for your domain (and `www`, if
   you use it) to the server's IP. Let's Encrypt checks this over port 80, so
   it must resolve before Step 5.

### Step 2 — Get the code onto the server

```bash
git clone https://github.com/mindwelledward1/betblits.git
```

```bash
cd betblits
```

### Step 3 — Create `.env` with strong secrets

```bash
./scripts/generate-secrets.sh .env
```

This copies `.env.example` to `.env` and replaces every `change-me…`
placeholder with a random value. **Save the superuser password it prints** —
it is shown only once.

Then open `.env` and set at least:

| Variable | Set it to |
|----------|-----------|
| `DOMAIN` | your domain, e.g. `example.com` |
| `CERTBOT_EMAIL` | an email for certificate expiry notices |
| `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_EMAIL` | your admin login |
| `PSP_PROVIDER` | `paynow` for real payments (`stub` hands out free test money) |
| `PAYNOW_INTEGRATION_ID`, `PAYNOW_INTEGRATION_KEY`, `PAYNOW_AUTH_EMAIL` | from your Paynow account |

Add any optional variables you need from the
[configuration reference](#configuration-reference) (email, football feed,
WhatsApp, geo-blocking).

### Step 4 — Build the images and start the backend

```bash
export COMPOSE_FILE=docker-compose.yml
```

```bash
docker compose build
```

```bash
docker compose up -d postgres redis django celery_worker celery_beat jet erlang player_frontend admin_frontend
```

The site's public URLs (`NEXT_PUBLIC_*`) are baked into the frontend images
from `DOMAIN` at build time. **If you change `DOMAIN` later, rebuild.**

### Step 5 — Get the TLS certificate (first time only)

Test against Let's Encrypt's staging server first, so a mistake doesn't hit
their rate limits:

```bash
chmod +x init-letsencrypt.sh
```

```bash
STAGING=1 ./init-letsencrypt.sh
```

If that succeeds, request the real certificate:

```bash
./init-letsencrypt.sh
```

### Step 6 — Start the full stack

```bash
docker compose up -d
```

This also starts Nginx and the certbot container, which renews the certificate
automatically every 12 hours when needed.

### Step 7 — Load initial data and check it works

```bash
docker compose exec django python manage.py seed_demo
```

```bash
docker compose ps
```

All services should show `running` / `healthy`. Then open
`https://your-domain/` and `https://your-domain/admin-portal`, and sign in with
the superuser from Step 3.

### Updating to a new version

```bash
git pull
```

```bash
docker compose build
```

```bash
docker compose up -d
```

Database migrations run automatically when the `django` container starts.

> **Alternative setup:** `docker-compose.prod.yml` + `.env.prod` +
> `scripts/deploy.sh` is a second production layout with fixed image names,
> separate prod volumes and the Celery database scheduler. Create its env file
> with `./scripts/generate-secrets.sh .env.prod`. Note that `deploy.sh` runs
> `seed_demo` on every deploy.

> **Running your own mail server on the same host?** See
> [MAILCOW.md](MAILCOW.md).

---

## Configuration reference

All settings are environment variables in `.env` (or `.env.prod`). The most
common ones:

| Area | Variables | Notes |
|------|-----------|-------|
| Core | `DOMAIN`, `DJANGO_SECRET_KEY`, `POSTGRES_DB/USER/PASSWORD` | Required |
| Admin login | `DJANGO_SUPERUSER_USERNAME/EMAIL/PASSWORD` | Created on first boot |
| Payments | `PSP_PROVIDER` (`stub` or `paynow`), `PAYNOW_*` | Also editable in Admin → Money → Payment methods |
| KYC | `KYC_PROVIDER` (`stub` or `onfido`) | |
| Email | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `FRONTEND_URL` | SMTP for password resets etc. |
| Football matches & odds | `API_FOOTBALL_KEY`, `SPORTSBOOK_LIVE_BETTING`, `SPORTSBOOK_LIVE_ODDS_INTERVAL` | Key from api-football.com; blank disables the feed |
| Live updates | `REALTIME_PUBLISH_ENABLED`, `REALTIME_PUBLISH_URL` | `http://erlang:8080/publish` inside Docker |
| WhatsApp bot | `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `CHATBOT_SECRET_KEY` | From Meta's WhatsApp Business platform |
| AI assistant | `GEMINI_API_KEY`, `GEMINI_MODEL` | For the WhatsApp AI replies |
| Affiliates / agents | `AFFILIATE_DEFAULT_REVSHARE`, `AFFILIATE_DEFAULT_CPA`, `AFFILIATE_AUTO_APPROVE` | Per-agent terms are editable in the admin |
| Compliance | `BLOCKED_COUNTRIES` | Comma-separated ISO codes |
| Cloudflare | `REAL_IP_TRUSTED` | Only if a proxy sits between Cloudflare and Nginx |

`.env.prod.example` documents more of them with comments, and every variable
is read in `backend/config/settings.py`.

---

## Everyday commands

All run from the repository root (add `-f docker-compose.yml` in production):

| Task | Command |
|------|---------|
| See running services | `docker compose ps` |
| Follow logs of one service | `docker compose logs -f django` |
| Open a Django shell | `docker compose exec django python manage.py shell` |
| Run migrations manually | `docker compose exec django python manage.py migrate` |
| Run backend tests in Docker | `docker compose exec django pytest` |
| Restart one service | `docker compose restart django` |
| Rebuild frontends after changing dependencies | `docker compose build player_frontend admin_frontend` |
| Back up the database | `docker compose exec postgres pg_dump -U slyk slyk > backup.sql` |

(Replace `slyk slyk` with your `POSTGRES_USER` and `POSTGRES_DB` if you changed them.)

---

## Troubleshooting

**Port 80 or 443 is already in use.** Another web server (Apache, a local
Nginx, IIS, Skype) is using it. Stop it, or change the left-hand side of the
`ports:` lines for `nginx` in `docker-compose.yml`.

**The site shows dev behaviour or `localhost` links in production.** You
started without `-f docker-compose.yml`, so the dev override was merged. Run
`export COMPOSE_FILE=docker-compose.yml`, then rebuild and start again.

**Frontend still calls the old domain.** `NEXT_PUBLIC_*` values are baked in
at build time. Rebuild: `docker compose build player_frontend admin_frontend`.

**Certificate request fails.** Check that the domain's DNS points to this
server (`ping your-domain`), that port 80 is open to the internet, and try
`STAGING=1 ./init-letsencrypt.sh` first.

**Django can't connect to the database.** Make sure `POSTGRES_*` in `.env`
haven't changed since the volume was first created; Postgres only reads them
on first start. In dev you can reset with `docker compose down -v` (deletes
data).

**Deposits don't need real money locally.** That's intended:
`PSP_PROVIDER=stub` credits deposits instantly. Never use `stub` in production.

---

## Further docs

- [DEPLOYMENT.md](DEPLOYMENT.md) — architecture, routing and network security in depth
- [MAILCOW.md](MAILCOW.md) — running a mail server on the same host
- [backend/apps/README.md](backend/apps/README.md) — backend structure, idempotent wallet ledger, recovery jobs
- [NOTICE.md](NOTICE.md) — operator responsibilities and warranty
