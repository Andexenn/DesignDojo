output "vault_id" {
  description = "OCID of the OCI Vault"
  value       = oci_kms_vault.designdojo.id
}

output "key_id" {
  description = "OCID of the AES-256 software KMS key"
  value       = oci_kms_key.designdojo.id
}

output "management_endpoint" {
  description = "KMS management endpoint URL"
  value       = oci_kms_vault.designdojo.management_endpoint
}

output "dynamic_group_name" {
  description = "Authorized IAM Dynamic Group name"
  value       = local.vault_dg_name != "" ? local.vault_dg_name : null
}

output "secret_ocids" {
  description = "Map of Terraform-managed Vault secret names to OCIDs"
  value       = { for k, s in oci_vault_secret.secrets : k => s.id }
}
