module "network" {
  source = "./modules/network"

  compartment_ocid                = var.compartment_ocid
  name_prefix                     = var.vm_display_name
  vcn_cidr                        = var.vcn_cidr
  vcn_display_name                = var.vcn_display_name
  vcn_dns_label                   = var.vcn_dns_label
  igw_display_name                = var.igw_display_name
  route_table_display_name        = var.route_table_display_name
  security_list_display_name      = var.security_list_display_name
  public_subnet_cidr              = var.public_subnet_cidr
  public_subnet_display_name      = var.public_subnet_display_name
  public_subnet_dns_label         = var.public_subnet_dns_label
  preserve_existing_mysql_ingress = var.preserve_existing_mysql_ingress
  ssh_allowed_cidr                = var.ssh_allowed_cidr
  enable_private_db_subnet        = var.enable_mysql_heatwave
}

module "compute" {
  source = "./modules/compute"

  tenancy_ocid            = var.tenancy_ocid
  compartment_ocid        = var.compartment_ocid
  subnet_id               = module.network.public_subnet_id
  availability_domain     = var.availability_domain
  ssh_public_key          = var.ssh_public_key
  vm_display_name         = var.vm_display_name
  vm_shape                = var.vm_shape
  vm_ocpus                = var.vm_ocpus
  vm_memory_in_gbs        = var.vm_memory_in_gbs
  boot_volume_size_in_gbs = var.boot_volume_size_in_gbs
  vnic_display_name       = var.vnic_display_name
  vnic_hostname_label     = var.vnic_hostname_label
  skip_source_dest_check  = var.skip_source_dest_check
}

module "database" {
  count  = var.enable_mysql_heatwave ? 1 : 0
  source = "./modules/database"

  compartment_ocid    = var.compartment_ocid
  availability_domain = module.compute.availability_domain
  subnet_id           = module.network.private_db_subnet_id
  name_prefix         = var.vm_display_name
  admin_username      = var.mysql_admin_username
  admin_password      = var.mysql_admin_password
}

module "vault" {
  count  = var.enable_vault ? 1 : 0
  source = "./modules/vault"

  tenancy_ocid                = var.tenancy_ocid
  compartment_ocid            = var.compartment_ocid
  name_prefix                 = var.vm_display_name
  instance_id                 = module.compute.instance_id
  vault_secrets               = var.vault_secrets
  manage_iam                  = var.manage_vault_iam
  existing_dynamic_group_name = var.existing_vault_dynamic_group_name
  identity_domain_name        = var.identity_domain_name
}

module "budget" {
  count  = var.budget_alert_email != "" ? 1 : 0
  source = "./modules/budget"

  tenancy_ocid     = var.tenancy_ocid
  compartment_ocid = var.compartment_ocid
  alert_email      = var.budget_alert_email
  budget_amount    = var.budget_amount
}
