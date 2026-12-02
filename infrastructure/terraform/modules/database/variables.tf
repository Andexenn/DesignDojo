variable "compartment_ocid" {
  description = "Target OCI Compartment OCID"
  type        = string
}

variable "availability_domain" {
  description = "Availability Domain for the MySQL DB system"
  type        = string
}

variable "subnet_id" {
  description = "Private DB subnet OCID"
  type        = string
}

variable "name_prefix" {
  description = "Display name prefix for the DB system"
  type        = string
}

variable "db_display_name" {
  description = "Optional explicit display name for the DB system (defaults to <name_prefix>-mysql)"
  type        = string
  default     = ""
}

variable "shape_name" {
  description = "OCI MySQL DB shape"
  type        = string
  default     = "MySQL.Free"
}

variable "data_storage_size_in_gb" {
  description = "Allocated storage size in GB (Always Free = 50 GB)"
  type        = number
  default     = 50
}

variable "admin_username" {
  description = "MySQL admin username (placeholder when adopting an existing DB; ignored after import)"
  type        = string
  default     = "designdojo_admin"
}

variable "admin_password" {
  description = "MySQL admin password (placeholder when adopting an existing DB; real credential lives in OCI Vault)"
  type        = string
  sensitive   = true
  default     = "managed-outside-terraform"
}
