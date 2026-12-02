variable "compartment_ocid" {
  description = "Target OCI Compartment OCID"
  type        = string
}

variable "name_prefix" {
  description = "Display name prefix for VCN, subnets, and security lists"
  type        = string
}

variable "vcn_cidr" {
  description = "CIDR block for the DesignDojo VCN"
  type        = string
  default     = "10.20.0.0/16"
}

variable "vcn_display_name" {
  description = "Optional explicit display name for the VCN (defaults to <name_prefix>-vcn)"
  type        = string
  default     = ""
}

variable "vcn_dns_label" {
  description = "DNS label for the VCN"
  type        = string
  default     = "designdojovcn"
}

variable "igw_display_name" {
  description = "Optional explicit display name for the Internet Gateway"
  type        = string
  default     = ""
}

variable "route_table_display_name" {
  description = "Optional explicit display name for the public route table"
  type        = string
  default     = ""
}

variable "security_list_display_name" {
  description = "Optional explicit display name for the public security list"
  type        = string
  default     = ""
}

variable "public_subnet_cidr" {
  description = "CIDR block for the public compute subnet"
  type        = string
  default     = "10.20.1.0/24"
}

variable "public_subnet_display_name" {
  description = "Optional explicit display name for the public compute subnet"
  type        = string
  default     = ""
}

variable "public_subnet_dns_label" {
  description = "DNS label for the public compute subnet"
  type        = string
  default     = "public"
}

variable "preserve_existing_mysql_ingress" {
  description = "Keep VCN-internal ICMP and MySQL HeatWave (3306/33060) ingress rules on the shared default security list"
  type        = bool
  default     = false
}

variable "private_db_subnet_cidr" {
  description = "CIDR block for the optional private database subnet"
  type        = string
  default     = "10.20.2.0/24"
}

variable "ssh_allowed_cidr" {
  description = "Source CIDR allowed to SSH (port 22)"
  type        = string
}

variable "enable_private_db_subnet" {
  description = "Provision private DB subnet and MySQL security rules"
  type        = bool
  default     = false
}
