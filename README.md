# Kasir DB Backup API

A small multi-tenant backup service for [Cashier_App_Renal](https://github.com/faqih28alam/Cashier_App_Renal) deployments. Each client's POS install can push its `cashier.db` here for safekeeping, list its own backup history, and pull one down again if their machine dies or the local database gets corrupted.

Meant to run as a standalone FastAPI service on Railway, separate from any client's local install.

## How it works

- You (the operator) provision one account per client via `POST /admin/clients` — a `client_id` + password, guarded by an admin secret. There's no public self-registration.
- The client logs in with those credentials from their app's Settings screen and gets back a long-lived JWT.
- Every other endpoint requires that token, and only ever operates on that token's own client folder — one client can never see or download another's backups.
- Uploads are validated to actually be SQLite files (checked via file header) before being stored.
- Only the last 10 backups per client are kept; older ones are pruned automatically on each upload.

## Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | none | Health check |
| POST | `/admin/clients` | `X-Admin-Key` header | Provision a new client (`client_id`, `password`) |
| POST | `/auth/login` | none (rate-limited 5/min) | `client_id` + `password` → JWT |
| POST | `/auth/change-password` | Bearer token | `old_password` + `new_password` |
| POST | `/backup` | Bearer token | Multipart upload of `cashier.db` |
| GET | `/backups` | Bearer token | List this client's backups (filename, size, timestamp) |
| GET | `/backup/{filename}` | Bearer token | Download one backup |

Interactive docs at `/docs` once running.

## Local development

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # fill in SECRET_KEY and ADMIN_SECRET
uvicorn main:app --reload --port 8090
```

## Environment variables

| Variable | Description |
|---|---|
| `SECRET_KEY` | JWT signing key (64-char random hex recommended) |
| `ADMIN_SECRET` | Shared secret required to provision new clients via `/admin/clients` |
| `TOKEN_EXPIRE_DAYS` | JWT lifetime in days (default 180) |
| `DATA_DIR` | Where backup files are stored (default `./data/backups`) |
| `META_DB_PATH` | Path to the small SQLite metadata DB holding client accounts (default `./data/meta.db`) |

## Deploying on Railway

1. Attach a persistent Volume to the service (mounted at, e.g., `/data`) so backups and the metadata DB survive redeploys.
2. Set `DATA_DIR=/data/backups` and `META_DB_PATH=/data/meta.db` to point at that volume.
3. Set `SECRET_KEY` and `ADMIN_SECRET` in the service's environment variables.
4. Railway uses the included `Procfile` to start the app (`uvicorn main:app --host 0.0.0.0 --port $PORT`).
5. Provision each client with a `POST /admin/clients` call once the service is live.
