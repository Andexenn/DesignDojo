# Always Free OCI Vault (Standard Vault + Software KMS Key + Secrets + Instance Principal IAM)
#
# Cost & Free-Tier Guardrails:
# - Uses `vault_type = "DEFAULT"` (Standard Vault). NEVER use "VIRTUAL_PRIVATE".
# - Uses `protection_mode = "SOFTWARE"` (AES-256) and up to 150 secrets — Always Free.

locals {
  use_identity_domain_drg = var.manage_iam && var.existing_dynamic_group_name == "" && var.identity_domain_name != ""
  use_legacy_dg           = var.manage_iam && var.existing_dynamic_group_name == "" && var.identity_domain_name == ""

  vault_dg_name = (
    var.existing_dynamic_group_name != ""
    ? var.existing_dynamic_group_name
    : (
      local.use_identity_domain_drg
      ? oci_identity_domains_dynamic_resource_group.designdojo_vm[0].display_name
      : (
        local.use_legacy_dg
        ? oci_identity_dynamic_group.designdojo_vm[0].name
        : ""
      )
    )
  )

  vault_policy_principal = (
    local.vault_dg_name == ""
    ? ""
    : (
      var.identity_domain_name != ""
      ? "'${var.identity_domain_name}'/'${local.vault_dg_name}'"
      : local.vault_dg_name
    )
  )
}

resource "oci_kms_vault" "designdojo" {
  compartment_id = var.compartment_ocid
  display_name   = "${var.name_prefix}-vault"
  vault_type     = "DEFAULT"
}

resource "oci_kms_key" "designdojo" {
  compartment_id      = var.compartment_ocid
  display_name        = "${var.name_prefix}-master-key"
  management_endpoint = oci_kms_vault.designdojo.management_endpoint
  protection_mode     = "SOFTWARE"

  key_shape {
    algorithm = "AES"
    length    = 32 # 256-bit AES
  }
}

resource "oci_vault_secret" "secrets" {
  for_each       = nonsensitive(toset(keys(var.vault_secrets)))
  compartment_id = var.compartment_ocid
  vault_id       = oci_kms_vault.designdojo.id
  key_id         = oci_kms_key.designdojo.id
  secret_name    = each.key
  description    = "DesignDojo runtime secret (${each.key})"

  secret_content {
    content_type = "BASE64"
    content      = base64encode(var.vault_secrets[each.key])
  }

  lifecycle {
    precondition {
      condition     = length(trimspace(var.vault_secrets[each.key])) > 0
      error_message = "OCI Vault secret values in var.vault_secrets cannot be empty."
    }
    # Allow out-of-band rotation in OCI Console / CLI without Terraform overwrite drift
    ignore_changes = [secret_content]
  }
}

data "oci_identity_domains" "selected" {
  count          = local.use_identity_domain_drg ? 1 : 0
  compartment_id = var.tenancy_ocid
  display_name   = var.identity_domain_name
}

resource "oci_identity_domains_dynamic_resource_group" "designdojo_vm" {
  count         = local.use_identity_domain_drg ? 1 : 0
  idcs_endpoint = data.oci_identity_domains.selected[0].domains[0].url
  display_name  = "${var.name_prefix}-vault-dg"
  description   = "Grants the DesignDojo OCI compute instance Instance Principal access to Vault secrets"
  matching_rule = "ALL {instance.id = '${var.instance_id}'}"
  schemas       = ["urn:ietf:params:scim:schemas:oracle:idcs:DynamicResourceGroup"]
}

resource "oci_identity_dynamic_group" "designdojo_vm" {
  count          = local.use_legacy_dg ? 1 : 0
  compartment_id = var.tenancy_ocid
  name           = "${var.name_prefix}-vault-dg"
  description    = "Grants the DesignDojo OCI compute instance Instance Principal access to Vault secrets"
  matching_rule  = "ALL {instance.id = '${var.instance_id}'}"
}

resource "oci_identity_policy" "vault_secret_reader" {
  count          = var.manage_iam ? 1 : 0
  compartment_id = var.tenancy_ocid
  name           = "${var.name_prefix}-vault-reader-policy"
  description    = "Allows DesignDojo compute instance dynamic group to read Vault secrets"

  statements = [
    "Allow dynamic-group ${local.vault_policy_principal} to read secret-family in compartment id ${var.compartment_ocid}"
  ]
}
