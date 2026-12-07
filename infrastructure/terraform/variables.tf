variable "oci_config_profile" {
  description = "Profile name in ~/.oci/config used when user/key/region variables are omitted"
  type        = string
  default     = "DEFAULT"
}

variable "tenancy_ocid" {
  description = "OCI Tenancy OCID"
  type        = string
}

variable "compartment_ocid" {
  description = "Target OCI Compartment OCID (can equal tenancy_ocid)"
  type        = string
}

variable "user_ocid" {
  description = "OCI API User OCID (optional when using ~/.oci/config)"
  type        = string
  default     = null
}

variable "fingerprint" {
  description = "API key fingerprint in OCI console (optional when using ~/.oci/config)"
  type        = string
  default     = null
}

variable "private_key_path" {
  description = "Local filesystem path to OCI API private key (.pem, optional when using ~/.oci/config)"
  type        = string
  default     = null
}

variable "region" {
  description = "OCI region identifier (e.g. ap-singapore-1, us-ashburn-1; optional when using ~/.oci/config)"
  type        = string
  default     = null
}

variable "availability_domain" {
  description = "Optional explicit Availability Domain name; empty selects the first AD in tenancy"
  type        = string
  default     = ""
}

variable "ssh_public_key" {
  description = "SSH public key installed for the ubuntu user on the 24 GB cloud VM"
  type        = string
}

variable "ssh_allowed_cidr" {
  description = "Source CIDR allowed to SSH (port 22). Lock this to your operator IP/32 in production."
  type        = string
  default     = "0.0.0.0/0"
}

variable "vm_display_name" {
  description = "Display name for the single DesignDojo cloud server"
  type        = string
  default     = "designdojo-prod-24g"
}

variable "vm_shape" {
  description = "OCI compute shape (Always Free Ampere A1 Flex by default)"
  type        = string
  default     = "VM.Standard.A1.Flex"
}

variable "vm_ocpus" {
  description = "OCPUs allocated to the DesignDojo VM (Always Free max = 4)"
  type        = number
  default     = 4
}

variable "vm_memory_in_gbs" {
  description = "RAM allocated in GB (matches current 24 GB cloud server)"
  type        = number
  default     = 24
}

variable "boot_volume_size_in_gbs" {
  description = "Boot volume size in GB (Always Free total block/boot allowance = 200 GB)"
  type        = number
  default     = 100
}

variable "enable_mysql_heatwave" {
  description = "Manage the production OCI MySQL.Free HeatWave DB (adopted via imports.tf; keep true, protected by prevent_destroy)"
  type        = bool
  default     = true
}

variable "mysql_db_display_name" {
  description = "Optional explicit display name for the adopted MySQL DB system"
  type        = string
  default     = ""
}

variable "mysql_admin_username" {
  description = "MySQL admin username when enable_mysql_heatwave is true"
  type        = string
  default     = "designdojo_admin"
}

variable "mysql_admin_password" {
  description = "MySQL admin password (14+ chars, mixed case, digit, symbol) when enable_mysql_heatwave is true"
  type        = string
  sensitive   = true
  default     = ""
}

variable "budget_alert_email" {
  description = "Email address for OCI $1 monthly cost-guardrail alert (empty skips budget creation)"
  type        = string
  default     = ""
}

variable "budget_amount" {
  description = "Monthly OCI spend threshold in currency units to trigger billing alerts"
  type        = number
  default     = 1
}

variable "enable_vault" {
  description = "Provision an Always Free Standard OCI Vault, software KMS key, and Instance Principal read access"
  type        = bool
  default     = true
}

variable "vault_secrets" {
  description = "Optional map of OCI Vault secret_name => plaintext value. Leave {} to seed via OCI CLI so secrets never touch terraform.tfstate."
  type        = map(string)
  sensitive   = true
  default     = {}
}

variable "manage_vault_iam" {
  description = "Create IAM dynamic group and policy allowing the VM to read secrets via Instance Principal"
  type        = bool
  default     = true
}

variable "existing_vault_dynamic_group_name" {
  description = "Optional existing IAM Dynamic Group name (for Identity Domains setups where dynamic groups live inside a domain)"
  type        = string
  default     = ""
}

variable "identity_domain_name" {
  description = "Optional OCI Identity Domain name for IAM Dynamic Resource Group & policy statements (e.g. 'Default'); empty uses legacy tenancy-level IAM"
  type        = string
  default     = ""
}

variable "enable_object_storage" {
  description = "Provision an Always Free Standard Object Storage bucket for diagram uploads"
  type        = bool
  default     = true
}

variable "object_storage_bucket_name" {
  description = "Optional explicit Object Storage bucket name; empty derives `$${vm_display_name}-uploads`"
  type        = string
  default     = ""
}

variable "object_storage_retention_days" {
  description = "Days to keep uploaded session objects before the lifecycle policy expires them"
  type        = number
  default     = 30
}

# Optional overrides used when importing an existing VCN / subnet / VNIC
variable "vcn_cidr" {
  description = "CIDR block for the VCN"
  type        = string
  default     = "10.20.0.0/16"
}

variable "vcn_display_name" {
  description = "Optional explicit VCN display name"
  type        = string
  default     = ""
}

variable "vcn_dns_label" {
  description = "DNS label for the VCN"
  type        = string
  default     = "designdojovcn"
}

variable "igw_display_name" {
  description = "Optional explicit Internet Gateway display name"
  type        = string
  default     = ""
}

variable "route_table_display_name" {
  description = "Optional explicit Route Table display name"
  type        = string
  default     = ""
}

variable "security_list_display_name" {
  description = "Optional explicit Security List display name"
  type        = string
  default     = ""
}

variable "public_subnet_cidr" {
  description = "CIDR block for the public compute subnet"
  type        = string
  default     = "10.20.1.0/24"
}

variable "public_subnet_display_name" {
  description = "Optional explicit public subnet display name"
  type        = string
  default     = ""
}

variable "public_subnet_dns_label" {
  description = "DNS label for the public compute subnet"
  type        = string
  default     = "public"
}

variable "private_db_subnet_cidr" {
  description = "CIDR block for the private database subnet"
  type        = string
  default     = "10.20.2.0/24"
}

variable "private_db_subnet_display_name" {
  description = "Optional explicit display name for the private DB subnet"
  type        = string
  default     = ""
}

variable "private_db_subnet_dns_label" {
  description = "DNS label for the private DB subnet (must match the imported subnet)"
  type        = string
  default     = "privatedb"
}

variable "data_volume_size_in_gbs" {
  description = "Size in GB of the attached block data volume (0 disables volume management)"
  type        = number
  default     = 0
}

variable "data_volume_display_name" {
  description = "Optional explicit display name for the block data volume"
  type        = string
  default     = ""
}

variable "data_volume_vpus_per_gb" {
  description = "Performance units per GB for the block data volume"
  type        = number
  default     = 10
}

variable "data_volume_attachment_display_name" {
  description = "Optional explicit display name for the volume attachment"
  type        = string
  default     = ""
}

variable "preserve_existing_mysql_ingress" {
  description = "Keep existing VCN ICMP & MySQL HeatWave (3306/33060) ingress rules on shared default security list"
  type        = bool
  default     = false
}

variable "vnic_display_name" {
  description = "Optional primary VNIC display name"
  type        = string
  default     = ""
}

variable "vnic_hostname_label" {
  description = "Optional primary VNIC hostname label"
  type        = string
  default     = ""
}

variable "skip_source_dest_check" {
  description = "Disable source/destination check on primary VNIC"
  type        = bool
  default     = false
}
