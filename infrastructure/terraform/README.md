# DesignDojo OCI Terraform (4 OCPU / 24 GB Always Free Stack)

Provisions or adopts an Oracle Cloud Infrastructure **VM.Standard.A1.Flex** server sized at **4 OCPU / 24 GB RAM** (Always Free maximum), along with its VCN, least-privilege security rules (`22`, `80`, `443/tcp`, `443/udp`), a `$1` monthly spend alert guardrail, and an optional future **MySQL.Free** HeatWave instance.

## Module Layout

- [`main.tf`](main.tf) — Composes the stack from local modules under `modules/`:
  - [`modules/network`](modules/network/main.tf) — VCN, Internet Gateway, public subnet, and optional private DB subnet
  - [`modules/compute`](modules/compute/main.tf) — Ubuntu 24.04 ARM64 `VM.Standard.A1.Flex` + Podman/UFW cloud-init
  - [`modules/database`](modules/database/main.tf) — Optional `MySQL.Free` HeatWave DB system (`enable_mysql_heatwave = true`)
  - [`modules/vault`](modules/vault/main.tf) — Always Free Standard OCI Vault, software AES-256 key, and Instance Principal IAM
  - [`modules/budget`](modules/budget/main.tf) — `$1` monthly compartment spend guardrail

## Usage

```bash
cd infrastructure/terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with tenancy_ocid, compartment_ocid, ssh_public_key, and ssh_allowed_cidr.
# (user_ocid, fingerprint, private_key_path, region are read from ~/.oci/config [DEFAULT] automatically.)

terraform init
terraform plan
terraform apply
```

## Adopted Existing 24 GB Server (`ryan-a1`)

[`imports.tf`](imports.tf) is already populated with the live OCIDs from your `ap-singapore-1` tenancy (`ryan-a1`, `ryan-vnic-1`, `Internet Gateway`, `Default Route Table`, `Default Security List`, and `public-subnet-1`) so `terraform apply` records them in state without creating duplicate compute/VCN resources or recreating `ryan-a1`.
`terraform plan` only adds ports `80/tcp`, `443/tcp`, `443/udp` to the existing Security List (preserving your MySQL `3306`/`33060` rules) and creates the Always Free OCI Vault + IAM policy.

## OCI Vault (`modules/vault`) — Always Free Secret Management

By default (`enable_vault = true`), Terraform provisions:
1. A **Standard OCI Vault** (`vault_type = "DEFAULT"`, Always Free — never `VIRTUAL_PRIVATE`).
2. A **Software-protected AES-256 Master Key** (`protection_mode = "SOFTWARE"`, Always Free).
3. An **IAM Dynamic Group + Read Policy** granting the DesignDojo VM Instance Principal (`--auth instance_principal`) read access to `secret-family` without storing static OCI API keys on the server.

### Recommended Secret Seeding (Zero Plaintext Keys in `terraform.tfstate`)

Leave `vault_secrets = {}` empty in `terraform.tfvars` and push API keys directly using the OCI CLI after `terraform apply`:

```bash
VAULT_ID="$(terraform output -raw vault_ocid)"
KEY_ID="$(terraform output -raw vault_key_ocid)"
COMPARTMENT_ID="<your_compartment_ocid>"

# Example: seed OpenRouter key for Hosted Free Tier
oci vault secret create-base64 \
  --compartment-id "${COMPARTMENT_ID}" \
  --vault-id "${VAULT_ID}" \
  --key-id "${KEY_ID}" \
  --secret-name "designdojo-openrouter-api-key" \
  --secret-content-content "$(printf '%s' 'sk-or-v1-...' | base64 -w0)"
```

Supported default secret names read automatically by `infrastructure/deploy/scripts/fetch_vault_secrets.sh`:
- `designdojo-openrouter-api-key` -> `OPENROUTER_API_KEY`
- `designdojo-openai-api-key` -> `OPENAI_API_KEY`
- `designdojo-gemini-api-key` -> `GEMINI_API_KEY`
- `designdojo-anthropic-api-key` -> `ANTHROPIC_API_KEY`
- `designdojo-groq-api-key` -> `GROQ_API_KEY`
- `designdojo-analyzer-api-key` -> `ANALYZER_API_KEY`
- `designdojo-interviewer-api-key` -> `INTERVIEWER_API_KEY`
- `designdojo-vision-api-key` -> `VISION_API_KEY`
- `designdojo-jev-api-key` -> `JEV_API_KEY`
- `designdojo-langchain-api-key` -> `LANGCHAIN_API_KEY`
- `designdojo-database-url` -> `DATABASE_URL`

> **Identity Domains Support:** Setting `identity_domain_name = "Default"` automatically creates an `oci_identity_domains_dynamic_resource_group` inside the `Default` domain (`idcs` endpoint looked up via `data.oci_identity_domains`), or you can supply `existing_vault_dynamic_group_name` to reuse an existing group.

## MySQL HeatWave Note

Set `enable_mysql_heatwave = false` to stay on local-container SQLite WAL (`CHECKPOINT_DB_PATH` & `TRACES_DB_PATH`), or set `enable_mysql_heatwave = true` and pass `DATABASE_URL=mysql+pymysql://...` (via `.env.cloud` or OCI Vault `designdojo-database-url`) so cloud deployments (`DEPLOYMENT_MODE=cloud`) automatically use MySQL HeatWave while `local` mode stays on SQLite.
