# Deployment

DesignDojo ships as a single container that serves the compiled Next.js UI and the FastAPI engine on one port, sitting behind a shared Caddy reverse proxy on a single cloud VM. This document describes the as-built production topology, the container build, the Terraform IaC, the OCI Vault and Object Storage integrations, the automated CD, the operational scripts, and the optional split-tunnel VPN.

Target host: a single **OCI Always Free** ARM VM, `VM.Standard.A1.Flex` with **4 OCPU / 24 GB RAM** (boot volume 100 GB of the 200 GB Always Free allowance). Everything below runs on that one machine.

---

## 1. Topology

Three layers on one VM, plus remote model endpoints that are never packaged on it:

```text
Internet (HTTPS 443 / HTTP 80)
  └── vm-caddy  (`infrastructure/ingress/`, ~64 MB, publishes 80/443)
        ├── designdojo-app  (`127.0.0.1:8000`, --workers 1)
        │     ├── Static React UI (/)
        │     ├── Interview SSE + REST API (/interview/*, /api/*, /health)
        │     ├── SQLite WAL volume (`designdojo_runtime`) or OCI MySQL HeatWave
        │     └── LLM + OpenJev upstream (remote):
        │           ├── split-tunnel OpenVPN (`tun0` → self-hosted GPU `:8080` LLM, `:8081` OpenJev), or
        │           └── cloud APIs (OpenRouter / OpenAI / Gemini / Anthropic / Groq)
        ├── nextturn-keycloak   (`host.containers.internal:8180`)
        └── nextturn-backend    (`host.containers.internal:8080`)
```

Footprint: `vm-caddy` + `designdojo-app` use roughly 0.5 GB (compose limits total ~2.25 GB), leaving ~21.7 GB for co-hosted apps.

Runtime invariants:

- **Keep `--workers 1`.** SQLite WAL checkpoints and in-memory IP rate limits run in-process.
- **Never expose port `8000` publicly.** The container binds `127.0.0.1:8000:8000` on the host so all traffic passes through Caddy and external clients cannot forge `X-Forwarded-For` to bypass Free Tier rate limits.

---

## 2. Container build

`infrastructure/deploy/Dockerfile` is a two-stage build.

**Stage 1 — `frontend-builder` (`node:20-alpine`).** Copies `frontend/package.json` + `package-lock.json`, runs `npm ci --no-audit --no-fund`, copies `frontend/`, and runs `npm run build` to produce the static export in `frontend/out`. `NEXT_PUBLIC_API_BASE` defaults to empty (same-origin calls via Caddy); `NEXT_PUBLIC_SITE_URL` is optional — both are build args, not runtime env.

**Stage 2 — `runtime` (`python:3.12-slim`).** Installs `ca-certificates curl sqlite3 tini`, copies the `uv` binary, and:

1. `uv sync --frozen --no-dev --no-install-project` (locked dependency layer, only `pyproject.toml` + `uv.lock`).
2. Copies `backend/src`, `data/problems`, and `frontend/out` → `backend/src/designdojo/static`, then `uv sync --frozen --no-dev`.
3. Creates the non-root user `designdojo` (uid/gid 10001) and `/var/lib/designdojo/{checkpoints,observability}`.

Entrypoint is `tini`; the command is:

```text
uvicorn designdojo.main:app --host 0.0.0.0 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips=127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
```

Healthcheck: `curl -fsS http://127.0.0.1:8000/health` every 30 s (start period 20 s, 3 retries).

Build manually from the repository root:

```bash
podman build --ignorefile infrastructure/deploy/Dockerfile.dockerignore \
  -f infrastructure/deploy/Dockerfile -t localhost/designdojo:latest .
```

---

## 3. Shared reverse proxy (`vm-caddy`)

`infrastructure/ingress/` defines the VM-wide Caddy gateway, independent of app redeploys.

- `docker-compose.yml` — stack `vm-ingress`; container `vm-caddy` (`caddy:2-alpine`, 256 MB limit) publishing `80`, `443`, `443/udp`. It joins the external `vm-ingress` network and mounts `./caddy` at `/etc/caddy` read-only (a directory mount, so `git reset --hard` never leaves a stale file inode). An optional `cloudflared` service (`--profile tunnel`) runs `vm-cloudflared`.
- `caddy/Caddyfile` — validates and terminates TLS, sets `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and strips `Server`, and routes each site:
  - `{$PRIMARY_DOMAIN::80}` — fallback gateway (Keycloak paths, NextTurn paths, else DesignDojo).
  - `{$DESIGNDOJO_DOMAIN::8001}` — dedicated DesignDojo domain.
  - `{$KEYCLOAK_DOMAIN::8181}` and `{$NEXTTURN_DOMAIN::8081}` — co-hosted services.
- The DesignDojo site block uses `request_body { max_size 6MB }` (4 MiB app cap + headroom), sets `X-Frame-Options: DENY`, and gives `/interview/*/turn` streaming paths `flush_interval -1` with 180 s read timeouts so SSE is not buffered.

Configure `infrastructure/ingress/.env` (from `.env.example`): set `DESIGNDOJO_DOMAIN` (or `http://…` when fronting with Cloudflare Tunnel), and optionally `ACME_EMAIL_DIRECTIVE`, `CLOUDFLARE_TUNNEL_TOKEN`. Start with `make ingress-up`.

---

## 4. Terraform IaC

`infrastructure/terraform/` provisions the stack with Terraform `>= 1.6.0` and the `oracle/oci` provider (`~> 6.0`; the committed lockfile pins `6.37.0`). `main.tf` wires six modules; optional modules use `count`.

| Module | Default | What it creates |
| :--- | :--- | :--- |
| `network` | always | VCN (`10.20.0.0/16`), Internet Gateway, route table, security list, public compute subnet (`10.20.1.0/24`), and a private DB subnet (`10.20.2.0/24`). SSH ingress restricted by `ssh_allowed_cidr`. |
| `compute` | always | `VM.Standard.A1.Flex`, 4 OCPU / 24 GB, 100 GB boot volume, optional block data volume, Ubuntu 24.04 ARM with a Podman + UFW cloud-init (opens 22, 80, 443/tcp, 443/udp; sets `ip_unprivileged_port_start=80`). |
| `database` | `enable_mysql_heatwave = true` | Adopted Always Free MySQL HeatWave DB system (`MySQL.Free`, 50 GB, standalone), created via `imports.tf` with `prevent_destroy`. |
| `vault` | `enable_vault = true` | Standard OCI Vault (`vault_type = DEFAULT`), a `SOFTWARE` AES-256 master key, optional secrets, and an Instance-Principal dynamic group + policy granting `read secret-family`. |
| `storage` | `enable_object_storage = true` | Object Storage bucket for diagram uploads (see §6). |
| `budget` | only when `budget_alert_email != ""` | `$1`/month (`budget_amount`) budget with a 1% actual-spend alert and a 100% forecast alert to the given email. |

Key variables (`variables.tf`): `tenancy_ocid`, `compartment_ocid`, `ssh_public_key` (required); `vm_shape` (`VM.Standard.A1.Flex`), `vm_ocpus` (`4`), `vm_memory_in_gbs` (`24`), `availability_domain`, `region`, `data_volume_size_in_gbs` (`0` = disabled). Overrides for importing an existing VCN/subnet/VNIC (`vcn_cidr`, `public_subnet_cidr`, `private_db_subnet_cidr`, `preserve_existing_mysql_ingress`, ...) are documented in the same file.

Key outputs (`outputs.tf`): `vm_public_ip`, `vm_private_ip`, `vm_ocid`, `vcn_ocid`, `mysql_private_ip`, `vault_ocid`, `vault_key_ocid`, `vault_management_endpoint`, `vault_dynamic_group_name`, `vault_secret_ocids`, `object_storage_namespace`, `object_storage_bucket_name`, `object_storage_s3_endpoint`.

Credentials are managed outside Terraform: MySQL credentials live in OCI Vault (`<prefix>-database-url`), and `vault_secrets` defaults to `{}` so secrets can be seeded via the OCI CLI and never touch `terraform.tfstate`.

```bash
cd infrastructure/terraform
cp terraform.tfvars.example terraform.tfvars   # fill in OCIDs + SSH key
terraform init
terraform plan
terraform apply
```

---

## 5. OCI Vault integration

`infrastructure/deploy/scripts/fetch_vault_secrets.sh` pulls runtime secrets from OCI Vault into a RAM-backed file so no key material rests on disk.

- **Auth:** `--auth instance_principal` (default `OCI_VAULT_AUTH`), using the `oci` CLI on the VM. The dynamic group created by the `vault` module authorises it.
- **Output:** `/dev/shm/designdojo-vault.env` (tmpfs, written via a `umask 077` temp file then `chmod 600` and atomically renamed).
- **Secret format:** store each secret in OCI Vault as **Plain-Text**; the script base64-decodes the bundle and rejects any value containing a newline (single-line env values only).
- **Prefix:** `OCI_VAULT_SECRET_PREFIX` defaults to `designdojo`.
- **Default secret set** (env var → `<prefix>-secret`):

  ```text
  OPENROUTER_API_KEY      → openrouter-api-key
  OPENAI_API_KEY          → openai-api-key
  GEMINI_API_KEY          → gemini-api-key
  ANTHROPIC_API_KEY       → anthropic-api-key
  GROQ_API_KEY            → groq-api-key
  ANALYZER_API_KEY        → analyzer-api-key
  INTERVIEWER_API_KEY     → interviewer-api-key
  VISION_API_KEY          → vision-api-key
  JEV_API_KEY             → jev-api-key
  LANGCHAIN_API_KEY       → langchain-api-key
  DATABASE_URL            → database-url
  AUTH_JWT_SECRET         → auth-jwt-secret
  OBJECT_STORAGE_ACCESS_KEY_ID     → object-storage-access-key-id
  OBJECT_STORAGE_SECRET_ACCESS_KEY → object-storage-secret-access-key
  ```

- **Required vs optional:** `OCI_VAULT_REQUIRED_SECRETS` names env vars that must resolve or the fetch aborts; others are skipped with a log line when absent. `OCI_VAULT_SECRET_MAP` fully overrides the mapping (`ENV_VAR=secret-name-or-ocid,...`).
- The fetched file is mounted into the container as a second `env_file` (`${VAULT_SECRETS_FILE:-/dev/null}`), so leave secrets blank in `.env.cloud`.

---

## 6. OCI Object Storage

Diagram attachments can be stored in an S3-compatible Always Free bucket (module `storage`) instead of local disk.

- **Bucket:** `access_type = "NoPublicAccess"`, `storage_tier = "Standard"`, `auto_tiering = "Disabled"`, `versioning = "Disabled"`. Name defaults to `<vm_display_name>-uploads`.
- **Lifecycle:** when `manage_lifecycle` is enabled, a `DELETE` rule with `inclusion_prefixes = ["sessions/"]` expires objects after `object_storage_retention_days` (default **30** days), backed by an IAM policy for the Object Storage service principal.
- **Endpoint:** the module outputs the S3-compatible URL in the form

  ```text
  https://<namespace>.compat.objectstorage.<region>.oraclecloud.com
  ```

- **Wiring:** set `OBJECT_STORAGE_PROVIDER=oci_s3`, then `OBJECT_STORAGE_REGION`, `OBJECT_STORAGE_BUCKET` (from `object_storage_bucket_name`), and `OBJECT_STORAGE_ENDPOINT` (from `object_storage_s3_endpoint`). The S3 access keys are OCI Customer Secret Keys, fetched from Vault as `OBJECT_STORAGE_ACCESS_KEY_ID` / `OBJECT_STORAGE_SECRET_ACCESS_KEY`. Uploads are capped at `OBJECT_STORAGE_MAX_BYTES` (4 MiB; Caddy allows 6 MB).

---

## 7. App environment

Copy the cloud template and fill it in:

```bash
cp infrastructure/deploy/.env.cloud.example infrastructure/deploy/.env.cloud
chmod 600 infrastructure/deploy/.env.cloud
```

Set at minimum:

- `CORS_ORIGINS=https://<your-domain>`
- `DEPLOYMENT_MODE=cloud` — locks `POST /api/config` to `403`, enforces HTTPS + SSRF blocking for BYOK URLs, and enables Free Tier rate limiting.
- `AUTH_ENABLED=true` (the JWT secret comes from Vault as `AUTH_JWT_SECRET`).
- An LLM path: `LLM_PROVIDER` plus Vault-injected keys (OpenRouter, OpenAI, Gemini, Anthropic, Groq), or a split-tunnel self-hosted endpoint (`OPENAI_BASE_URL`) over `tun0`.
- Container paths: `PROBLEMS_DIR=/app/data/problems`, `CHECKPOINT_DB_PATH=/var/lib/designdojo/checkpoints/interviews.db`, `TRACES_DB_PATH=/var/lib/designdojo/observability/traces.db`, `TRACES_FALLBACK_DB_PATH=/tmp/designdojo_traces.db`.
- Optional MySQL: set `DATABASE_URL` (from Vault). With `DEPLOYMENT_MODE=cloud` and a `mysql+pymysql://` URL the app and migrations switch to MySQL HeatWave; otherwise SQLite WAL is used.

Every variable and default is catalogued in [CONFIGURATION.md](./CONFIGURATION.md).

---

## 8. Automated CD (GitHub Actions)

Two workflows deploy to the VM over Tailscale + SSH. They share the `cd-main` concurrency group so they never `git reset --hard` the VM concurrently.

### `cd.yml` — app image and rollout

- Triggers on push to `main` (ignoring docs, `**.md`, and `infrastructure/ingress/**`), or `workflow_dispatch` with `mode` (`build-and-deploy` | `redeploy-only`), `image_tag`, `force_recreate`, and `compose_profiles`.
- **`build-and-push`** (runs on `ubuntu-24.04-arm`): builds the unified ARM64 image with Buildx, pushes `ghcr.io/<repo>/designdojo:` with `sha-<short>` and `latest` tags.
- **`deploy-to-server`** (needs the build; also runs on `redeploy-only`): joins Tailscale, writes the SSH key, then over SSH to `DEPLOY_HOST` (default `100.94.57.125`) in `DEPLOY_PATH` (default `/mnt/data/DesignDojo`):
  1. `git fetch` + `git reset --hard origin/main`; requires `.env.cloud`.
  2. Hot SQLite backup if `designdojo-app` is running (`backup_sqlite.sh`).
  3. `podman login ghcr.io`, `podman pull`, tag `localhost/designdojo:latest`.
  4. **MySQL migrations:** `compose_stack.sh migrate` runs `python -m designdojo.core.migrations apply --create-db` in a one-off container (skips cleanly for SQLite).
  5. Recreate if the image digest changed or `force_recreate` is set, then `up`.
  6. Health-check `http://127.0.0.1:8000/health` for up to 60 s; fail (with logs) otherwise.

Required repository secrets/vars: `TAILSCALE_AUTHKEY`, `SSH_KEY` (or `SSH_PRIVATE_KEY`), and optional `DEPLOY_HOST` / `DEPLOY_USER` / `DEPLOY_PATH` / `COMPOSE_PROFILES` / `SITE_URL`.

### `cd-ingress.yml` — shared Caddy rollout

- Triggers on pushes touching `infrastructure/ingress/**`, or `workflow_dispatch` with `recreate`.
- Default path **hot-reloads** Caddy without recreating the container (`caddy validate` then `caddy reload`), because `vm-caddy` is shared with NextTurn/Keycloak.
- It refuses to hot-reload if the compose file or the `/etc/caddy` mount changed, and asks you to re-run with `recreate=true` (ordered teardown + up) or run `make ingress-redeploy` on the VM.
- When `DESIGNDOJO_DOMAIN` is set, it ends with an `https://<domain>/health` check.

---

## 9. Operational scripts & Makefile

All scripts live in `infrastructure/deploy/scripts/`. The `Makefile` targets are Podman-backed and assume a Linux shell (run on the VM).

### `compose_stack.sh`

```bash
bash infrastructure/deploy/scripts/compose_stack.sh [up|redeploy|migrate|down|ps|logs] [--env-file PATH] [--profiles p1,p2]
```

- Ensures the `vm-ingress` network exists.
- If `OCI_VAULT_OCID` is set (and the action is `up`/`redeploy`/`migrate`), calls `fetch_vault_secrets.sh` into `/dev/shm/designdojo-vault.env` and exports `VAULT_SECRETS_FILE`; otherwise uses `/dev/null`.
- `up` / `redeploy` (`--force-recreate`) / `down` / `ps` / `logs` wrap `podman compose` (or `podman-compose`).
- `migrate` runs `python -m designdojo.core.migrations apply --create-db` in a one-off container of `DESIGNDOJO_IMAGE`.

### `backup_sqlite.sh`

Online, WAL-safe backup inside the running container using SQLite's `.backup` (never a raw `cp`): backs up `interviews.db` and `traces.db`, verifies with `PRAGMA integrity_check`, gzips to `${BACKUP_DIR}/<timestamp>/<label>.db.gz`, and removes snapshots older than `RETENTION_DAYS` (default **14**). Recommended cron (03:15 UTC):

```cron
15 3 * * * /mnt/data/DesignDojo/infrastructure/deploy/scripts/backup_sqlite.sh >> /var/log/designdojo-backup.log 2>&1
```

### Makefile targets

| Target | Action |
| :--- | :--- |
| `make ingress-up` / `ingress-redeploy` / `ingress-reload` | Start / recreate / hot-reload the shared `vm-caddy`. |
| `make ingress-down` / `ingress-ps` / `ingress-logs` | Stop / status / tail the Caddy stack. |
| `make ingress-tunnel-up` / `-redeploy` / `-down` / `-logs` | Manage the optional Cloudflare Tunnel profile (`vm-cloudflared`). |
| `make prod-up` | `compose_stack.sh up` (`designdojo-app` + Vault). |
| `make prod-redeploy` | Backup SQLite, pull remote `PROD_IMAGE`, run migrations, recreate. |
| `make prod-migrate` | Apply pending MySQL HeatWave migrations. |
| `make prod-down` / `prod-ps` / `prod-logs` | Stop / status / tail the app stack. |
| `make prod-backup` | Run `backup_sqlite.sh`. |
| `make migration-new NAME=add_feature` | Scaffold a timestamped MySQL migration. |

---

## 10. Optional split-tunnel OpenVPN

When the VM reaches a private self-hosted GPU host (LLMs on `:8080`, OpenJev on `:8081`), `infrastructure/vpn/` installs a split-tunnel client that routes only explicit `/32` host routes over `tun0`.

- `uit-split.conf.example` — `route-nopull` + `pull-filter ignore "redirect-gateway"` (and DNS), plus `route <LLM_HOST_IP> 255.255.255.255`. Copy to `/etc/openvpn/client/uit-split.conf`; create `/etc/openvpn/client/uit.auth` (`chmod 600`).
- `setup-split-vpn.sh` — refuses any config without `route-nopull`, arms a **180-second dead-man rollback** before starting `openvpn-client@<name>`, verifies the default route did **not** move onto `tun0`, checks routing to the target and probes `http://<ip>:8080/health`, then disarms the rollback and installs the watchdog (`uit-vpn-watchdog.service` + `.timer`).

```bash
sudo bash infrastructure/vpn/setup-split-vpn.sh \
  --target-ip 192.168.20.166 --probe-url http://192.168.20.166:8080/health
```

Then point `.env.cloud` (`OPENAI_BASE_URL=http://192.168.20.166:8080/v1`, `JEV_BASE_URL=http://<vpn-jev-host>:8081`) at the VPN-reachable host. Never commit hosts or keys.

---

## 11. Verify a deployment

```bash
curl -fsS http://127.0.0.1:8000/health            # -> {"status":"healthy"}
curl -fsS https://<DESIGNDOJO_DOMAIN>/health      # through Caddy/TLS
podman logs --tail 80 designdojo-app
```

For local development and the verification gates, see [LOCAL_DEVELOPMENT.md](./LOCAL_DEVELOPMENT.md). For the full configuration surface, see [CONFIGURATION.md](./CONFIGURATION.md).
