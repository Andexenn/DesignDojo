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
  description = "MySQL admin username"
  type        = string
}

variable "admin_password" {
  description = "MySQL admin password (14+ chars)"
  type        = string
  sensitive   = true
}
