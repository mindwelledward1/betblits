# BetBlits

BetBlits is a sportsbook and casino platform. It includes a player website, an admin console, a REST API, a realtime WebSocket engine and an in-house Aviator crash game. Everything runs in Docker behind a single Nginx gateway with Let's Encrypt TLS.

> The code still uses the earlier name **SLYK** in places (`slyk-casino`, `@slyk/ui`, `slykcasino/*` images). It is the same project.

See [NOTICE.md](NOTICE.md) for the operator responsibilities that come with this software.

---

## Contents

- [Stack](#stack)
- [Repository layout](#repository-layout)
- [Features](#features)
- [Requirements](#requirements)
- [Configuration](#configuration)
- [Local development](#local-development)
- [Production deployment](#production-deployment)
- [Backup and restore](#backup-and-restore)
- [Day-to-day operations](#day-to-day-operations)
- [Testing](#testing)
- [Further documentation](#further-documentation)

---

## Stack

| Layer | Technology |
|-------|------------|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind v4, shadcn/ui |
| Monorepo | pnpm workspaces + Turborepo |
| Backend API | Django 5.1 + Django REST Framework (gunicorn) |
| Background jobs | Celery worker + Celery beat (DatabaseScheduler) |
| Realtime | Erlang/OTP 27 + Cowboy WebSocket |
| Gateway | Nginx + certbot (Let's Encrypt) |
| Data | PostgreSQL 16, Redis 7 |
| Mail (optional) | Mailcow, side by side with the app |

## Repository layout

```text
.
├─ apps/
│  ├─ web/        Player site     (served at /)
│  └─ admin/      Admin console   (served at /admin-portal)
├─ packages/
│  └─ ui/         @slyk/ui: shared components and Tailwind theme
├─ backend/       Django project (config/) and apps/
│  └─ apps/       accounts, affiliates, branding, casino, chatbot, jet,
│                 livechat, notifications, promotions, revenue, risk,
│                 sportsbook, wallet
├─ realtime/      Erlang/Cowboy WebSocket engine
├─ nginx/         Gateway templates (prod/, templates/, templates-dev/, mail/)
├─ docker/        Frontend Dockerfile, Mailcow override
├─ scripts/       deploy.sh, generate-secrets.sh, certbot-init.sh, mailcow-install.sh
├─ docker-compose.yml           Base topology
├─ docker-compose.prod.yml      Production override
├─ docker-compose.override.yml  Local development (merged automatically)
└─ docker-compose.mail.yml      Mailcow integration (optional)
```

### URL routing (Nginx)

| Path | Goes to |
|------|---------|
| `/` | Player site (`player_frontend:3000`) |
| `/admin-portal` | Admin console (`admin_frontend:3000`) |
| `/api/` | Django REST API (`django:8000`) |
| `/django-admin/` | Django's built-in database admin |
| `/ws/` | Realtime WebSocket engine (`erlang:8080`) |

Only Nginx publishes ports (80 and 443). Every other service is reachable only on the internal Docker network.

## Features

**Player site:** sportsbook with live (in-play) betting, booking codes, multi-bet bonuses and cash-out; Aviator crash game; casino lobby; wallet with deposits and withdrawals; KYC verification; promotions and promo codes; affiliate dashboard; live chat; WhatsApp account linking; installable PWA.

**Admin console:** players, KYC and risk cases; transactions, withdrawals and payment methods; sportsbook leagues, matches, feed and settlement; betting rules; promotions, banners, bonuses, cashback and free spins; affiliates and revenue share; live chat and the WhatsApp bot with its knowledge base; branding; analytics and audit log.

**Background services:** Celery handles scheduled and async work (odds sync, settlement, payouts, notifications). A dedicated `jet` service runs the Aviator rounds. Run exactly one `jet` instance.

**Integrations:** API-Football (fixtures and odds), DisCHub (EcoCash, InnBucks and card deposits, set with `PSP_PROVIDER=dischub` or in Admin → Payment methods), Onfido (KYC), WhatsApp Cloud API, Cloudflare (real client IPs).

## Requirements

- A Linux server (tested on a VPS) with Docker Engine and the Docker Compose plugin
- A domain name with its A/AAAA record pointing at the server
- Ports 80 and 443 open

For frontend work outside Docker: Node.js 20+ and pnpm 9.

## Configuration

Configuration lives in environment files that are **not** committed to git:

| File | Used for | Template |
|------|----------|----------|
| `.env` | Local development | `.env.example` |
| `.env.prod` | Production | `.env.prod.example` |

Main settings:

| Group | Variables |
|-------|-----------|
| Domain and TLS | `DOMAIN`, `CERTBOT_EMAIL` |
| Django | `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`, `DJANGO_SUPERUSER_*` |
| Database and cache | `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `REDIS_URL`, `CELERY_*` |
| Email | `EMAIL_*`, `DEFAULT_FROM_EMAIL` |
| Sportsbook | `API_FOOTBALL_KEY`, `SPORTSBOOK_*` |
| Payments | `PSP_PROVIDER`, `DISCHUB_API_KEY`, `DISCHUB_MERCHANT_EMAIL`, `DISCHUB_RECIPIENT_NAME` |
| Affiliates | `AFFILIATE_*` |
| Access | `BLOCKED_COUNTRIES` |

Generate strong secrets with:

```bash
./scripts/generate-secrets.sh
```

> `NEXT_PUBLIC_*` values are baked into the frontend images at build time from `DOMAIN`. If you change the domain, rebuild the images.

## Local development

```bash
cp .env.example .env
docker compose up
```

`docker-compose.override.yml` is merged automatically. It gives hot reload, HTTP only and no certbot.

| URL | What |
|-----|------|
| http://localhost/ | Player site |
| http://localhost/admin-portal | Admin console |
| http://localhost/api/ | API |
| http://localhost/django-admin/ | Django admin |

After changing frontend dependencies, run `docker compose build player_frontend admin_frontend`.

## Production deployment

Production uses the base file **plus** the production override. Always use the same command. See the warning under [Backup and restore](#backup-and-restore).

```bash
# Shortcut used in the rest of this README
alias dc='docker compose --env-file .env.prod -f docker-compose.yml -f docker-compose.prod.yml'
```

### First deployment

```bash
cp .env.prod.example .env.prod     # then fill in every value
./scripts/generate-secrets.sh      # if you need fresh secrets

# Issue the TLS certificate (DNS must already point at this server)
export COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
STAGING=1 ./init-letsencrypt.sh    # test run first
./init-letsencrypt.sh              # real certificate

./scripts/deploy.sh
```

### Updating

```bash
git pull
./scripts/deploy.sh
```

`deploy.sh` builds the images, runs migrations, collects static files, runs the idempotent `seed_demo` command, restarts the stack and shows recent logs.

**Take a backup before every update.** Migrations change the database.

### With Mailcow on the same server

See [MAILCOW.md](MAILCOW.md). It adds `-f docker-compose.mail.yml` to the deploy command.

---

## Backup and restore

### What holds the data

All important data lives in **Docker volumes**, not in normal folders. Backing up `/var/www` does **not** back up this site.

| Data | Volume (production) | Importance |
|------|---------------------|------------|
| Database: players, wallets, bets, transactions, settings | `pgdata_prod` | **Critical** |
| Uploaded files: KYC identity documents, chat attachments | `media_prod` | **Critical** (private data) |
| Secrets and settings | `.env.prod` file | **Critical** (not in git) |
| Redis cache and queues | `redis_prod` | Not needed. It rebuilds itself. |
| TLS certificates | `letsencrypt` | Optional. They can be reissued. |

Docker prefixes volume names with the project folder name, for example `betblits_pgdata_prod`. List them with `docker volume ls`.

> ⚠️ **Two sets of volumes.** `docker-compose.yml` alone uses `pg_data` and `media_data`. With `docker-compose.prod.yml` added it uses `pgdata_prod` and `media_prod`. If the site is ever started with the wrong command, it connects to the other, possibly empty, database, and the data **looks** lost even though it is still in the other volume. If data goes missing, check this first:
>
> ```bash
> docker volume ls | grep -E 'pg_data|pgdata_prod|media'
> ```

### Back up (one command)

Run from the repository folder on the server while the site is running:

```bash
cd /path/to/betblits && B=/root/backups/betblits-$(date +%F-%H%M) && mkdir -p "$B" && C="docker compose --env-file .env.prod -f docker-compose.yml -f docker-compose.prod.yml" && $C exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$B/database.dump" && $C exec -T django tar -czf - -C /app media > "$B/media.tar.gz" && cp .env.prod "$B/" && chmod -R 600 "$B"/* && ls -lh "$B"
```

This creates a dated folder in `/root/backups/` containing:

- `database.dump`: the full PostgreSQL database (compressed custom format)
- `media.tar.gz`: all uploaded files
- `.env.prod`: secrets and settings

Check the sizes it prints. A `database.dump` of only a few KB means the dump failed or the database is empty.

### Copy the backup off the server

A backup that lives only on the VPS is lost with the VPS. Run this on **your own computer**:

```bash
scp -r root@YOUR_VPS_IP:/root/backups/betblits-* ./
```

These files contain player personal data and KYC documents. Store them encrypted and restrict who can access them.

### Automatic daily backups

Run `crontab -e` and add this line. It backs up at 02:30 every day and deletes backups older than 14 days:

```cron
30 2 * * * cd /path/to/betblits && B=/root/backups/betblits-$(date +\%F-\%H\%M) && mkdir -p "$B" && C="docker compose --env-file .env.prod -f docker-compose.yml -f docker-compose.prod.yml" && $C exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$B/database.dump" && $C exec -T django tar -czf - -C /app media > "$B/media.tar.gz" && cp .env.prod "$B/" && chmod -R 600 "$B"/*; find /root/backups -maxdepth 1 -name 'betblits-*' -mtime +14 -exec rm -rf {} +
```

`%` must be written as `\%` inside crontab.

On Contabo, also create a **snapshot** in the customer control panel before big changes. Consider the paid **Auto Backup** add-on for daily off-server copies.

### Restore

> ⚠️ Restoring replaces the current database and files. Take a fresh backup first.

```bash
cd /path/to/betblits
B=/root/backups/betblits-YYYY-MM-DD-HHMM     # the backup to restore
C="docker compose --env-file .env.prod -f docker-compose.yml -f docker-compose.prod.yml"

# 1) Stop everything that writes to the database
$C stop django celery_worker celery_beat jet

# 2) Restore the database
$C exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < "$B/database.dump"

# 3) Restore uploaded files
$C start django
$C exec -T django tar -xzf - -C /app < "$B/media.tar.gz"

# 4) Start everything
$C up -d
```

Restoring onto a new server: clone the repo, copy `.env.prod` from the backup into the repo folder, run `./scripts/deploy.sh` once, then follow the steps above.

---

## Day-to-day operations

Using the `dc` alias from [Production deployment](#production-deployment):

| Task | Command |
|------|---------|
| Show service status | `dc ps` |
| Follow logs | `dc logs -f --tail=100` |
| Logs for one service | `dc logs -f django` |
| Restart a service | `dc restart django` |
| Django shell | `dc exec django python manage.py shell` |
| Run migrations | `dc exec django python manage.py migrate` |
| Create an admin user | `dc exec django python manage.py createsuperuser` |
| Open the database | `dc exec postgres sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'` |
| Disk usage by Docker | `docker system df` |

Useful management commands (run with `dc exec django python manage.py <command>`):

| Command | Purpose |
|---------|---------|
| `seed_demo` | Seed the Aviator entry, demo promotions and tournaments (idempotent) |
| `clear_old_matches` | Remove old sportsbook matches |
| `check_overdue_live_matches` | Find live matches that should have finished |
| `unlock_markets` | Unlock locked betting markets |
| `revenue_lock` | Manage the revenue lock |
| `run_jet` | Aviator round runner (already runs as the `jet` service) |

## Testing

Backend tests use pytest:

```bash
dc exec django pytest
# or a single app
dc exec django pytest apps/wallet
```

Frontend lint and build:

```bash
pnpm install
pnpm lint
pnpm build
```

## Further documentation

- [DEPLOYMENT.md](DEPLOYMENT.md): architecture, routing and network details
- [MAILCOW.md](MAILCOW.md): running a mail server next to the app
- [NOTICE.md](NOTICE.md): software supply and operator responsibility
- `backend/apps/README.md`: backend app structure
