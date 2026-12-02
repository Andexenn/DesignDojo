variable "tenancy_ocid" {
  description = "OCI Tenancy OCID"
  type        = string
}

variable "compartment_ocid" {
  description = "Target OCI Compartment OCID"
  type        = string
}

variable "subnet_id" {
  description = "OCID of the public subnet for the compute VNIC"
  type        = string
}

variable "availability_domain" {
  description = "Optional explicit Availability Domain name"
  type        = string
  default     = ""
}

variable "ssh_public_key" {
  description = "SSH public key installed for the ubuntu user"
  type        = string
}

variable "vm_display_name" {
  description = "Display name for the cloud compute instance"
  type        = string
}

variable "vm_shape" {
  description = "OCI compute shape"
  type        = string
}

variable "vm_ocpus" {
  description = "OCPUs allocated to the VM"
  type        = number
}

variable "vm_memory_in_gbs" {
  description = "RAM allocated in GB"
  type        = number
}

variable "boot_volume_size_in_gbs" {
  description = "Boot volume size in GB"
  type        = number
}

variable "vnic_display_name" {
  description = "Optional VNIC display name (defaults to <vm_display_name>-vnic)"
  type        = string
  default     = ""
}

variable "vnic_hostname_label" {
  description = "Optional VNIC hostname label in VCN DNS"
  type        = string
  default     = ""
}

variable "skip_source_dest_check" {
  description = "Disable source/destination check on primary VNIC (required when forwarding VPN/overlay traffic)"
  type        = bool
  default     = false
}
