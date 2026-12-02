variable "tenancy_ocid" {
  description = "OCI Tenancy OCID (for tenancy-level IAM policies)"
  type        = string
}

variable "compartment_ocid" {
  description = "Target OCI Compartment OCID"
  type        = string
}

variable "name_prefix" {
  description = "Display name prefix for Vault, KMS key, and IAM resources"
  type        = string
}

variable "instance_id" {
  description = "OCID of the compute instance granted Instance Principal access"
  type        = string
}

variable "vault_secrets" {
  description = "Optional map of secret_name => plaintext value (empty {} recommended)"
  type        = map(string)
  sensitive   = true
  default     = {}
}

variable "manage_iam" {
  description = "Create IAM dynamic group and policy for Instance Principal read access"
  type        = bool
  default     = true
}

variable "existing_dynamic_group_name" {
  description = "Optional pre-existing IAM Dynamic Group name"
  type        = string
  default     = ""
}

variable "identity_domain_name" {
  description = "Optional OCI Identity Domain prefix for IAM policy statements"
  type        = string
  default     = ""
}
