variable "tenancy_ocid" {
  description = "OCI Tenancy OCID (used to resolve the home region for the S3-compat endpoint)"
  type        = string
}

variable "compartment_ocid" {
  description = "Target OCI Compartment OCID for the Object Storage bucket"
  type        = string
}

variable "name_prefix" {
  description = "Prefix applied to derived bucket names (e.g. the VM display name)"
  type        = string
}

variable "region" {
  description = "Object Storage region identifier; empty/null uses the tenancy home region"
  type        = string
  default     = null
}

variable "bucket_name" {
  description = "Optional explicit bucket name; empty derives `$${name_prefix}-uploads`"
  type        = string
  default     = ""
}

variable "retention_days" {
  description = "Days to keep uploaded session objects before the lifecycle policy deletes them"
  type        = number
  default     = 30
}

variable "manage_lifecycle" {
  description = "Manage the bucket lifecycle policy (expire `sessions/` objects after retention_days)"
  type        = bool
  default     = true
}
