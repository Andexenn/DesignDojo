# DesignDojo Cloud Infrastructure (Single 24 GB Server)

Production deployment, reverse proxy / TLS, split-tunnel VPN, and OCI Terraform IaC matching [docs/guides/DEPLOYMENT.md](../docs/guides/DEPLOYMENT.md) and [docs/architecture/SECURITY_AND_QUOTAS.md](../docs/architecture/SECURITY_AND_QUOTAS.md), sized for a **single 24 GB RAM cloud VM** (e.g., OCI Always Free `4 OCPU / 24 GB` Ampere A1 or a 24 GB Linux VPS).

---

## Directory Layout

```text
infrastructure/
├── README.md
├── ingress/                         # Generic VM-wide Caddy reverse proxy (`vm-caddy`, all apps)
│   ├── caddy/
│   │   └── Caddyfile                # Shared HTTPS/TLS gateway: DesignDojo + NextTurn + Keycloak
│   ├── docker-compose.yml           # Standalone `vm-ingress` Podman Compose stack
│   └── .env.example                 # Domains & upstream ports template (`PRIMARY_DOMAIN`, etc.)
├── deploy/                          # DesignDojo-specific container build & rollout
│   ├── Dockerfile                   # Multi-stage Node 20 -> Python 3.12 unified container
│   ├── Dockerfile.dockerignore        # Build ignore rules passed via `--ignorefile` to Podman
│   ├── docker-compose.yml           # DesignDojo container (`designdojo-app`) joining `vm-ingress`
│   ├── .env.cloud.example           # DesignDojo cloud runtime env template (`DEPLOYMENT_MODE=cloud`)
│   ├── init_mysql.sql               # MySQL HeatWave bootstrap notes (canonical SQL in backend migrations)
│   └── scripts/
│       ├── compose_stack.sh         # Start/redeploy/migrate/stop `designdojo-app` + OCI Vault injection
│       ├── fetch_vault_secrets.sh   # Pull secrets via Instance Principal into RAM tmpfs (`/dev/shm`)
│       └── backup_sqlite.sh         # Hot `.backup` snapshot of WAL SQLite DBs + 14d rotation
├── terraform/                       # OCI 4 OCPU / 24 GB VM + VCN + Always Free Vault + $1 budget guardrail + optional MySQL
│   ├── versions.tf
│   ├── variables.tf
│   ├── main.tf
│   ├── outputs.tf
│   ├── imports.tf
│   ├── terraform.tfvars.example
│   ├── modules/
│   │   ├── network/                 # VCN, IGW, public subnet & optional private MySQL subnet
│   │   ├── compute/                 # Ubuntu 24.04 ARM VM + Podman cloud-init + UFW
│   │   ├── database/                # Optional Always Free MySQL.Free HeatWave DB
│   │   ├── vault/                   # Standard OCI Vault + AES-256 key + Instance Principal IAM
│   │   ├── storage/                 # Always Free OCI Object Storage bucket + 30d lifecycle
│   │   └── budget/                  # $1 monthly Always Free billing guardrail alert
│   └── README.md
└── vpn/                             # Split-tunnel OpenVPN guard to private UIT GPU host
    ├── uit-split.conf.example
    ├── uit-vpn-watchdog.service
    ├── uit-vpn-watchdog.sh
    ├── uit-vpn-watchdog.timer
    └── setup-split-vpn.sh
```

---

## Architecture on a 24 GB Cloud Server

Because DesignDojo mounts the compiled static Next.js export (`frontend/out` -> `backend/src/designdojo/static`) directly from FastAPI, production runs cleanly as **two base containers** with zero extra Node server overhead:

```text
Internet (HTTPS 443 / HTTP 80)
  └── vm-caddy (`infrastructure/ingress/`, ~64 MB)  ──▶ Shared VM TLS termination & ingress
        ├── designdojo-app (`vm-ingress`:8000, --workers 1, ~400 MB)  ── [`infrastructure/deploy/`]
        │     ├── Static React UI (/)
        │     ├── Interview SSE + REST API (/interview/*, /api/*, /health)
        │     ├── Persistent SQLite WAL volume (`designdojo_runtime`) or OCI MySQL HeatWave
        │     └── LLM + OpenJev upstream (remote, never packaged on VM):
        │           1. Split-tunnel OpenVPN (`tun0` -> remote UIT GPU server `:8080` LLM + `:8081` OpenJev)
        │           2. Cloud BYOK / OpenRouter / Gemini HTTPS APIs
        ├── nextturn-keycloak (`host.containers.internal:8180`) via `KEYCLOAK_DOMAIN` or `/realms*`, `/admin*`, `/auth*`, `/resources*`, `/js*`
        └── nextturn-backend (`host.containers.internal:8080`) via `NEXTTURN_DOMAIN` or `/api/v1/*`, `/actuator/*`, `/swagger-ui/*`, `/v3/api-docs/*`, `/scalar*`, `/nextturn/*`
```

### 24 GB RAM Footprint

| Stack Mode | Active Services | Typical RAM | Compose Limits | Headroom Left (of 24 GB) |
| :--- | :--- | :--- | :--- | :--- |
| **Shared Ingress + DesignDojo** | `vm-caddy` + `designdojo-app` (LLM & OpenJev over VPN / Cloud APIs) | ~0.5 GB | 2.25 GB | **~21.7 GB** (shared cleanly with NextTurn / Keycloak) |

> **Important Runtime Notes:**
> - **Always keep `--workers 1`** while SQLite WAL (`CHECKPOINT_DB_PATH` / `TRACES_DB_PATH`) and in-memory IP rate limits run in-process (`designdojo` `v0.2.0`).
> - **Timestamped MySQL HeatWave migrations (`V<YYYYMMDDHHMMSS>__*.sql`)**: when `DEPLOYMENT_MODE=cloud` and `DATABASE_URL=mysql+pymysql://...` is set (e.g. via OCI Vault), `cd.yml` and `make prod-migrate` automatically run `python -m designdojo.core.migrations apply --create-db` (`backend/src/designdojo/migrations/mysql/`); when `DATABASE_URL` is unset (or in `local` mode), SQLite WAL is used and MySQL migrations skip cleanly.
> - **Never expose port `8000` publicly** (`docker-compose.yml` binds `127.0.0.1:8000:8000`), ensuring all traffic passes through Caddy so external visitors cannot forge `X-Forwarded-For` headers to bypass free-tier rate limits.

---

## Quick Cloud Deploy (Existing 24 GB Ubuntu Server)

### 1. Server Prerequisites

Install Podman + Podman Compose (`ubuntu` 22.04/24.04), allow rootless Podman to bind ports `80`/`443`, and open firewall ports `22`, `80`, `443/tcp`, `443/udp`:

```bash
sudo apt-get update
sudo apt-get install -y podman podman-compose make

# Allow rootless Podman (Caddy) to bind ports 80 & 443 and auto-restart containers after reboot
echo "net.ipv4.ip_unprivileged_port_start=80" | sudo tee /etc/sysctl.d/99-podman-ports.conf
sudo sysctl --system
sudo loginctl enable-linger "$USER"
systemctl --user enable --now podman-restart.service

sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw --force enable
```

### 2. Configure Shared VM Ingress & DesignDojo Environment

```bash
git clone <your-repo-url> /mnt/data/DesignDojo
cd /mnt/data/DesignDojo

# A) Shared VM Caddy ingress (generic reverse proxy for all apps on VM)
cp infrastructure/ingress/.env.example infrastructure/ingress/.env
nano infrastructure/ingress/.env

# B) DesignDojo app env
cp infrastructure/deploy/.env.cloud.example infrastructure/deploy/.env.cloud
chmod 600 infrastructure/deploy/.env.cloud
nano infrastructure/deploy/.env.cloud
```

Key fields to set:
- **In `infrastructure/ingress/.env`**:
  - `PRIMARY_DOMAIN=:80` (keep `:80` for raw IP testing, or assign real DNS domains per service: `DESIGNDOJO_DOMAIN=dojo.yourdomain.com`, `KEYCLOAK_DOMAIN=auth.yourdomain.com`, `NEXTTURN_DOMAIN=api.nextturn.yourdomain.com`).
- **In `infrastructure/deploy/.env.cloud`**:
  - `CORS_ORIGINS=https://dojo.yourdomain.com`
  - `DEPLOYMENT_MODE=cloud` (required: locks `/api/config` -> `403`, blocks SSRF, enforces BYOK limits)
  - **LLM keys (pick either):**
    - Set `OCI_VAULT_OCID=ocid1.vault.oc1...` (recommended on OCI — CD automatically runs `fetch_vault_secrets.sh` via Instance Principal into RAM-backed `/dev/shm/designdojo-vault.env`, leaving keys blank in `.env.cloud`), **or**
    - Put hosted Free Tier keys directly in `.env.cloud` (`OPENROUTER_API_KEY`, `GEMINI_API_KEY`, etc.), or leave empty for strict BYOK-only mode.

### 3. Deploy Shared Ingress + DesignDojo App (CD or VM Makefile)

Start the shared VM Caddy reverse proxy once (manages `vm-caddy` for all projects independently of DesignDojo redeploys):

```bash
make ingress-up
```

Pushing to `main` triggers [`.github/workflows/cd.yml`](../.github/workflows/cd.yml) (builds the ARM64 image on GitHub, pushes to GHCR, pulls on the server, injects OCI Vault secrets into RAM, runs pending MySQL migrations, rolls out `designdojo-app`, and hot-reloads `vm-caddy` if running).

* **Redeploy by hand from GitHub Actions UI**: Open **Actions -> CD Pipeline -> Run workflow** and pick:
  * `mode = redeploy-only` (skips rebuilding the image; pulls `image_tag` such as `latest` or `sha-<short>` and recreates containers with fresh `.env.cloud` / OCI Vault secrets), or `build-and-deploy`.
* **Manage containers by hand on the VM (`Makefile`)**:

```bash
# Start DesignDojo app container (`designdojo-app` + Vault)
make prod-up

# Backup SQLite, apply pending MySQL migrations, refresh Vault secrets & recreate containers
make prod-redeploy
make prod-redeploy PROD_IMAGE=ghcr.io/<owner>/<repo>/designdojo:latest
make prod-migrate
```

Verify health:

```bash
curl -fsS http://127.0.0.1:8000/health
# -> {"status":"healthy"}
```

---

## Automated SQLite Backups

Take hot online backups safely while sessions are running:

```bash
bash infrastructure/deploy/scripts/backup_sqlite.sh
```

Add a daily cron job (03:15 UTC):

```cron
15 3 * * * /mnt/data/DesignDojo/infrastructure/deploy/scripts/backup_sqlite.sh >> /var/log/designdojo-backup.log 2>&1
```

Backups are compressed to `/mnt/data/DesignDojo/backups/<timestamp>/*.db.gz` (configurable via `BACKUP_DIR` in `.env.cloud`) and rotated after 14 days (`RETENTION_DAYS=14`).

---

## Optional Split-Tunnel VPN (University / Private GPU)

If the 24 GB cloud VM talks to UIT's private GPU server (LLMs + OpenJev) over OpenVPN (`route-nopull` so SSH and public HTTPS never go through VPN):

1. Populate `/etc/openvpn/client/uit-split.conf` from [`infrastructure/vpn/uit-split.conf.example`](vpn/uit-split.conf.example).
2. Create `/etc/openvpn/client/uit.auth` (`chmod 600`) with username/password.
3. Run the guarded installer (includes a **180-second dead-man rollback** if SSH/routes break):
   ```bash
   sudo bash infrastructure/vpn/setup-split-vpn.sh
   ```
4. Point `.env.cloud` (`OPENAI_BASE_URL=http://192.168.20.166:8080/v1`) and verify `host.containers.internal` / subnet routing.

---

## Optional OCI Terraform Provisioning

See [`infrastructure/terraform/README.md`](terraform/README.md) to provision a fresh OCI `VM.Standard.A1.Flex` (`4 OCPU`, `24 GB RAM`) or import an existing manual VM with `$1` billing guardrails.
