# OCI Deployment Plan: Dual-Backend DB (SQLite3 / MySQL HeatWave), BYOK CLI, Terraform & Split-Tunnel OpenVPN

> **Status:** Largely implemented (see `infrastructure/terraform/README.md` for the live layout). The stack runs at **4 OCPU / 24 GB RAM** (`ryan-a1`), and the production `MySQL.Free` DB (`nextturn`, ACTIVE at `10.0.1.100` on `private-subnet-1` `10.0.1.0/24`) plus the 150 GB block volume (`volume1`) are imported into Terraform state with `prevent_destroy`. MySQL admin credentials live in OCI Vault (`designdojo-database-url`), not in tfvars/tfstate. Remaining gaps: CLI custom-endpoint option and OpenJev CLI prompts (budget guardrail with ACTUAL + FORECAST alerts now deployed).  
> **Target Monthly Cost:** **$0.00/month** on OCI PAYG Always Free (`4 OCPU / 24 GB RAM` Ampere A1 + `MySQL.Free` 50 GB + `200 GB` Block Volume cap (47 GB boot + 150 GB data = 197 GB used) + `$1` Budget Alert).

---

## Architecture Overview

One codebase supports **two zero-friction deployment modes**:

```mermaid
flowchart TD
    subgraph LOCAL["Mode A: Local uv / CLI User (Zero-Config BYOK)"]
        U1["uvx / uv tool install designdojo"] --> CFG["designdojo config\n(~/.designdojo/config.json, 0600)\nUser's LLM Key + Optional OpenJev URL/Key"]
        CFG --> APP1["DesignDojo Backend\n(DATABASE_URL unset)"]
        APP1 --> SQL["Stdlib sqlite3\ninterviews.db + traces.db\n(0 extra DB dependencies)"]
    end

    subgraph OCI["Mode B: OCI PAYG Always Free ($0/mo, Home Region Only)"]
        JUDGES["Competition Judges / Users\n(HTTPS 443)"] --> CADDY["Caddy Reverse Proxy\n(Auto-HTTPS, ports 80/443)"]
        subgraph VM["Public Subnet 10.0.1.0/24 — Existing ryan-a1 (2 OCPU / 10 GB ARM, Terraform-Imported)"]
            CADDY --> FE["Next.js Standalone (:3000)\n~0.25 GiB"]
            CADDY --> BE["FastAPI + LangGraph (:8000)\nuvicorn --workers 1 · ~0.40 GiB"]
            BE -->|"localhost HTTP (~16% turns)"| JEV["OpenJev (:8010)\nnice -n 10 · ~1.93 GiB RSS"]
            BE -->|"Split-Tunnel OpenVPN (tun0)\nONLY Gemma IP/CIDR"| VPN["OpenVPN Client\n(route-nopull + pinned host route)"]
        end
        subgraph PRIV["Private Subnet 10.0.2.0/24 (No Public IP)"]
            MYSQL["OCI MySQL HeatWave\nshape = MySQL.Free (50 GB)\nTLS TCP 3306 (VM CIDR only)"]
        end
        BE -->|"TLS pymysql pool\n(eth0 -> 10.0.2.x:3306)"| MYSQL
        VPN -->|"Encrypted tunnel"| GEMMA["Gemma Host\nhttps://llm.uit.edu.vn/gemma/v1"]
    end
```

---

## Phase 0 — Clean Git Checkpoint (Before Starting Infra Implementation)

Commit and push the verified eval expansion, OpenJev integration, and benchmark report in 3 clean, separated commits:
1. **Eval suite expansion & comparison tooling:** `data/fixtures/dev_states.json`, `evals/dev_evals.yaml`, `evals/held_out_evals.yaml`, `scripts/run_evals.py`, `scripts/compare_evals.py`
2. **OpenJev selective NLI verifier integration:** `backend/src/designdojo/config.py`, `llm/openjev_client.py`, `prompts/openjev_decisions.yaml`, `graph/workers/jev_decider.py`, `graph/workers/__init__.py`, `graph/workflow.py`, `graph/builder.py`, `backend/tests/test_openjev_integration.py`
3. **Competition benchmark suite & report:** `scripts/benchmark_openjev.py`, [`docs/benchmarks/OPENJEV_BENCHMARK_REPORT.md`](../benchmarks/OPENJEV_BENCHMARK_REPORT.md)

---

## Phase 1 — Dual-Backend Persistence (`sqlite3` Default + OCI MySQL HeatWave)

### 1.1 Optional Packaging for Zero-Bloat `uv` Installs
- Keep [`backend/pyproject.toml`](../../backend/pyproject.toml) core dependencies **100% free of MySQL drivers** so `uvx designdojo` / `uv tool install` remains lightweight using Python's built-in `sqlite3`.
- Add an optional dependency group in [`backend/pyproject.toml`](../../backend/pyproject.toml):
  ```toml
  [project.optional-dependencies]
  mysql = [
      "pymysql>=1.1.0",
      "cryptography>=42.0.0",  # Required by OCI MySQL HeatWave caching_sha2_password + TLS
  ]
  ```
- On OCI (`ryan-a1`), install via `uv sync --extra mysql`. If `DATABASE_URL` starts with `mysql` while `pymysql` is absent, raise a clear startup error (`"MySQL backend requires: uv sync --extra mysql"`).

### 1.2 Configuration Settings ([`backend/src/designdojo/config.py`](../../backend/src/designdojo/config.py))
- `database_url: str = ""` — Empty (default) uses local `sqlite3` (`checkpoint_db_path` & `traces_db_path`). When set to `mysql://...` or `mysql+pymysql://...`, routes **both** `InterviewCheckpointer` and `TraceStore` to OCI MySQL HeatWave.
- `db_pool_size: int = 5` — Lightweight thread-safe connection pool (`queue.Queue` over `pymysql` with `conn.ping(reconnect=True)` to avoid ORM memory overhead on a 10 GB host).
- `db_pool_recycle_seconds: int = 1800` — Prevents stale connections from OCI MySQL's `wait_timeout`.
- `db_ssl_mode: str = "REQUIRED"` & `db_ssl_ca: str = ""` — Enforces TLS by default (required by OCI MySQL HeatWave).

### 1.3 Clean Backend Abstraction (`backend/src/designdojo/db/`)
Keep existing [`InterviewCheckpointer`](../../backend/src/designdojo/graph/checkpointer.py) and [`LocalTraceStore`](../../backend/src/designdojo/observability/store.py) method signatures **100% backward-compatible**:
- `backend/src/designdojo/db/pool.py` — Parses `DATABASE_URL`, configures TLS, and manages the `MySQLConnectionPool`.
- Internal dispatch between `_SqliteCheckpointerBackend` (existing behavior untouched) and `_MySQLCheckpointerBackend`:

| Operation | SQLite3 Backend (Local `uv` / CI) | MySQL HeatWave Backend (OCI Cloud) |
| :--- | :--- | :--- |
| **Schema types** | `TEXT`, `INTEGER` | `VARCHAR(128)` keys, `INT`, `LONGTEXT` (`state_json`), `MEDIUMTEXT` (`response_text`), `ENGINE=InnoDB DEFAULT CHARSET=utf8mb4` |
| **Optimistic concurrency (`expected_turn`)** | `BEGIN IMMEDIATE` (file-wide write lock) | `START TRANSACTION` + `SELECT current_turn FROM interview_active_sessions WHERE session_id = %s FOR UPDATE` (true **row-level InnoDB lock**) |
| **Checkpoint & session upsert** | `INSERT OR REPLACE INTO ...` | `INSERT INTO ... VALUES (...) ON DUPLICATE KEY UPDATE ...` |
| **Idempotency insert** | `INSERT OR IGNORE INTO ...` | `INSERT IGNORE INTO ...` |
| **Compaction (`vacuum=True`)** | `VACUUM` | Safe no-op (avoids table-locking `OPTIMIZE TABLE` during live sessions) |
| **Session purge (EC-020)** | `DELETE` across 3 tables | Transactional `DELETE` across 3 tables |

- `LocalTraceStore` (`traces` table): mirrors the same dispatch (`VARCHAR(128)` PK/session index, `created_at` index, `LONGTEXT` `trace_json`, `ON DUPLICATE KEY UPDATE`), preserving non-fatal logging on transient errors.
- `GET /health`: exposes `db_backend: "sqlite" | "mysql"` and a lightweight readiness probe without leaking credentials.

---

## Phase 2 — Enhanced BYOK (`uv` User Credentials for LLM + OpenJev)

Extend `designdojo config` in [`backend/src/designdojo/cli.py`](../../backend/src/designdojo/cli.py) and `save_user_config()` in [`backend/src/designdojo/config.py`](../../backend/src/designdojo/config.py):
1. **Add Provider Option `[7] Custom OpenAI-Compatible Endpoint`:** Prompts for `openai_base_url`, `openai_model`, and optional `openai_api_key` (enables vLLM, LiteLLM, LM Studio, or self-hosted Gemma).
2. **Add Optional OpenJev Verifier Configuration:**
   - Prompt: *"Configure optional OpenJev NLI decision verifier? [y/N]"* (defaults to `N` → `jev_mode = "off"` so `uv` users without an OpenJev server run immediately).
   - If `y`: prompts for `jev_mode` (`active` / `shadow`), `jev_base_url`, and optional `jev_api_key` (Bearer token), then runs a live `GET <jev_base_url>/health` check.
3. **Credential Hygiene:** Enforce `chmod 0600` on `~/.designdojo/config.json`, merge keys instead of overwriting unrelated settings, and keep `.env` / environment variables overriding `~/.designdojo/config.json`.
4. **Update `.env.example`:** Document `DATABASE_URL`, `DB_SSL_MODE`, `JEV_MODE`, `JEV_STRATEGY`, `JEV_BASE_URL`, and `JEV_API_KEY`.

---

## Phase 3 — Always Free OCI Terraform (`infra/terraform/`)

### 3.1 Same-VCN Adoption of Existing `ryan-a1`
OCI MySQL HeatWave (`MySQL.Free`) **never receives a public IP**—it is reachable only from subnets inside the **same VCN** (or peered VCNs). Therefore Terraform (`>= 1.6`) will:
- **Adopt via native `import {}` blocks** (zero recreation/downtime):
  1. Existing VCN (`oci_core_vcn.main`)
  2. Existing Internet Gateway & Public Subnet hosting `ryan-a1`
  3. Existing `ryan-a1` VM (`oci_core_instance.ryan_a1`) with `lifecycle { ignore_changes = [source_details, metadata, create_vnic_details] }`
- **Provision new inside the same VCN:**
  1. **Private Subnet** (`10.0.2.0/24`, `prohibit_public_ip_on_vnic = true`)
  2. **Private Security List** allowing TCP `3306` & `33060` **strictly from `ryan-a1`'s Public Subnet CIDR**
  3. **`MySQL.Free` HeatWave DB System**
  4. **`$1.00` OCI Budget & Alert Rule** for PAYG billing protection

### 3.2 Terraform Directory Layout (`infra/terraform/`)

| File | Responsibility & Always Free Guardrails |
| :--- | :--- |
| `versions.tf` | Pins Terraform `>= 1.6` and `oracle/oci` provider; local state (`.gitignore`d `*.tfstate*`, `*.tfvars`). |
| `variables.tf` | `tenancy_ocid`, `user_ocid`, `compartment_ocid`, `home_region`, `allowed_ssh_cidr`, `existing_vcn_id`, `existing_public_subnet_id`, `existing_instance_id`, `mysql_admin_user`, `mysql_admin_password` (`sensitive = true`), `alert_email`. |
| `terraform.tfvars.example` | Safe placeholder template (real `terraform.tfvars` git-ignored). |
| `imports.tf` | Native `import {}` blocks for existing VCN, Public Subnet, and `ryan-a1` instance. |
| `network.tf` | Public Security List (`80/443` public, `22` locked to `allowed_ssh_cidr`) + new Private Subnet (`10.0.2.0/24`) + Private Route Table (no IGW) + Private Security List (TCP `3306`/`33060` from VM subnet CIDR only). |
| `compute.tf` | `oci_core_instance.ryan_a1` (`VM.Standard.A1.Flex`, `ocpus = 2`, `memory_in_gbs = 10`) with non-destructive `lifecycle` guards. |
| `mysql.tf` | `oci_mysql_mysql_db_system.designdojo` **hard-pinned** to `shape_name = "MySQL.Free"`, `data_storage_size_in_gb = 50`, `is_highly_available = false`, `crash_recovery = "ENABLED"`, `subnet_id = oci_core_subnet.mysql_private.id`, backups within free 50 GB tier. |
| `budget.tf` | `oci_budget_budget` (`amount = 1`, `reset_period = "MONTHLY"`) + `oci_budget_alert_rule` (`ACTUAL` & `FORECAST`) emailing `alert_email`. |
| `outputs.tf` | Outputs MySQL private endpoint IP (`endpoints[0].ip_address`), `ryan-a1` public IP, and non-sensitive `DATABASE_URL` template. |
| `README.md` | OCI CLI discovery commands to populate `imports.tf`, `terraform plan` safety checklist, and `MySQL.Free` bootstrap instructions. |

### 3.3 PAYG `$0.00` Pre-Flight Checklist (Before Every `terraform apply`)
1. Confirm provider `region == home_region`.
2. Confirm `terraform plan` shows **`0 to destroy`** and **`0 to replace`** on `ryan-a1`.
3. Confirm `shape_name = "MySQL.Free"`, `data_storage_size_in_gb = 50`, `is_highly_available = false`.
4. Confirm total OCI Block Volumes across the tenancy remain `<= 200 GB`.

---

## Phase 4 — Split-Tunnel OpenVPN (`tun0`) on `ryan-a1` to Gemma Host

### 4.1 Why Split-Tunneling Is Mandatory
University `.ovpn` profiles commonly push `redirect-gateway def1` and `dhcp-option DNS ...`. On an OCI VM, accepting a pushed default route (`0.0.0.0/0`) immediately:
- Severs your SSH session to `ryan-a1`
- Breaks incoming public HTTPS (`80/443`) for competition judges
- Disrupts private VCN routing (`10.0.2.0/24`) to MySQL HeatWave and OCI metadata (`169.254.169.254`)

### 4.2 Safe Split-Tunnel OpenVPN Blueprint (`infra/vpn/`)
1. **Secret Placement (Never in Git):** Store the profile at `/etc/openvpn/client/uit-gemma.conf` and optional auth credentials at `/etc/openvpn/client/uit-gemma.auth` (`chown root:root && chmod 600`).
2. **Client-Side Route Isolation Directives** (`infra/vpn/uit-gemma-split.conf.example`):
   ```ini
   # Ignore server-pushed default gateway and DNS hijacks
   route-nopull

   # Route ONLY the Gemma host IP (or narrow UIT LLM /24 subnet) through tun0
   route <GEMMA_HOST_IP> 255.255.255.255 vpn_gateway

   # Auto-recover cleanly on network drops
   persist-key
   persist-tun
   keepalive 10 60
   ```
   *(If `llm.uit.edu.vn` resolves only via internal UIT DNS, pin its static entry in `/etc/hosts` on `ryan-a1` so system-wide DNS on `eth0` remains untouched.)*
3. **Lockout-Proof First Activation:**
   - Before starting OpenVPN the first time, arm a 3-minute dead-man rollback:
     ```bash
     sudo systemd-run --on-active=180 systemctl stop openvpn-client@uit-gemma
     ```
   - Start `openvpn-client@uit-gemma`, verify `ip route` (`default` + `10.0.0.0/16` via `eth0`; `<GEMMA_HOST_IP>` via `tun0`), verify `curl -s https://llm.uit.edu.vn/gemma/v1/models`, and verify `mysql -h <MYSQL_PRIVATE_IP> --ssl-mode=REQUIRED -e "SELECT 1"`.
   - Cancel the dead-man timer once verified, then `systemctl enable openvpn-client@uit-gemma`.
4. **Auto-Heal Watchdog (`infra/vpn/gemma-vpn-watchdog.service` + `.timer`):** Polls `https://llm.uit.edu.vn/gemma/v1/models` every 2 minutes; restarts `openvpn-client@uit-gemma` cleanly after 2 consecutive failures.

---

## Phase 5 — Single-VM Production Runtime (`infra/deploy/`) for `2 OCPU / 10 GB`

Lightweight deployment templates sized for `ryan-a1` (`~5.7 GiB` total used, **`~4.2 GiB` free headroom**):
- **`infrastructure/ingress/caddy/Caddyfile`:** Automatic Let's Encrypt HTTPS (`80/443`), proxies `/api/*` and `/health` to FastAPI (`127.0.0.1:8000`, SSE flush enabled) and `/` to Next.js (`127.0.0.1:3000`).
- **`infra/deploy/docker-compose.prod.yml` (or systemd units):**
  - `openjev`: existing server on `127.0.0.1:8010`, started under `nice -n 10` so PyTorch never starves UI/API requests on 2 OCPUs.
  - `backend`: `uvicorn designdojo.main:app --host 127.0.0.1 --port 8000 --workers 1`, `DATABASE_URL=mysql+pymysql://...`, `JEV_MODE=active`, `JEV_STRATEGY=selective`, `JEV_BASE_URL=http://127.0.0.1:8010`.
  - `frontend`: Next.js **pre-built** `output: "standalone"` bundle (built on your PC or GitHub Actions, never running `npm run build` on `ryan-a1` to avoid the ~2 GB build spike).
- **`infra/deploy/init_mysql.sql`:** One-time bootstrap script creating the `designdojo` schema (`utf8mb4_unicode_ci`) and a least-privilege user (`designdojo_app`) with `REQUIRE SSL`.

---

## Phase 6 — Verification & Testing Matrix

1. **Offline Unit & Dialect Tests (`uv run pytest backend/tests -q`):**
   - All `178` existing tests pass with `sqlite3` default and **zero MySQL packages installed**.
   - New `backend/tests/test_mysql_backend.py`: verifies MySQL SQL generation, `FOR UPDATE` optimistic concurrency conflict (`SessionConcurrencyError`), idempotency, compaction, `delete_session`, TLS config parsing, and missing-driver error handling (via mocked `pymysql` cursor + optional live mark when `TEST_MYSQL_URL` is set).
   - New CLI config tests covering custom OpenAI endpoint + OpenJev credential persistence (`0600`) and `/health` probe.
2. **Offline CI Parity:** `LLM_PROVIDER=mock`, `JEV_MODE=off`, `DATABASE_URL=""` → `49/49` (`100.0%`) across `frozen`, `dev`, `held_out`.
3. **Terraform Static & Plan Verification:**
   - `terraform fmt -check -recursive infra/terraform`
   - `terraform validate`
   - `terraform plan` confirming `0 to destroy` on `ryan-a1`, `shape_name = "MySQL.Free"`, `is_highly_available = false`, and `$1` budget alert.
4. **Live OCI End-to-End Smoke Test (On `ryan-a1`):**
   - Confirm `ip route` split-tunneling (`eth0` default + `10.0.2.x` MySQL + `tun0` Gemma).
   - Run `start` → `turn` → `resume` → `delete_session` against live OCI MySQL HeatWave over TLS.
   - Verify concurrent turn lock (`expected_turn` mismatch returns HTTP `409`).
   - Verify live `GET /health` reports `db_backend="mysql"`, `jev_mode="active"`, and `< 6.5 GiB` total VM memory used.
