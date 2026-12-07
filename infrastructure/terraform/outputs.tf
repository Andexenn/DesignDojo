output "vm_public_ip" {
  description = "Public IPv4 address of the DesignDojo 24 GB server (point DNS A record here)"
  value       = module.compute.public_ip
}

output "vm_private_ip" {
  description = "Private VCN IP of the DesignDojo VM"
  value       = module.compute.private_ip
}

output "vm_ocid" {
  description = "OCID of the compute instance"
  value       = module.compute.instance_id
}

output "vcn_ocid" {
  description = "OCID of the DesignDojo VCN"
  value       = module.network.vcn_id
}

output "mysql_private_ip" {
  description = "Private IP of optional MySQL.Free DB system (null when disabled)"
  value       = try(module.database[0].private_ip, null)
}

output "vault_ocid" {
  description = "OCID of the Always Free Standard OCI Vault (null when enable_vault = false)"
  value       = try(module.vault[0].vault_id, null)
}

output "vault_key_ocid" {
  description = "OCID of the software-protected AES-256 KMS master key inside the Vault"
  value       = try(module.vault[0].key_id, null)
}

output "vault_management_endpoint" {
  description = "KMS management endpoint URL for the provisioned OCI Vault"
  value       = try(module.vault[0].management_endpoint, null)
}

output "vault_dynamic_group_name" {
  description = "IAM Dynamic Group name authorized to read DesignDojo Vault secrets"
  value       = try(module.vault[0].dynamic_group_name, null)
}

output "vault_secret_ocids" {
  description = "Map of Terraform-managed Vault secret names to their OCIDs"
  value       = try(module.vault[0].secret_ocids, {})
}

output "object_storage_namespace" {
  description = "Object Storage namespace (null when enable_object_storage = false)"
  value       = try(module.storage[0].namespace, null)
}

output "object_storage_bucket_name" {
  description = "Name of the diagram uploads bucket (null when enable_object_storage = false)"
  value       = try(module.storage[0].bucket_name, null)
}

output "object_storage_s3_endpoint" {
  description = "S3-compatible endpoint URL for the uploads bucket region"
  value       = try(module.storage[0].s3_compat_endpoint, null)
}
