# Adopted production OCI Always Free MySQL HeatWave DB System (`MySQL.Free`, standalone).
# Imported via imports.tf; credentials are managed outside Terraform (OCI Vault
# `designdojo-database-url`) and never stored in terraform.tfstate.

resource "oci_mysql_mysql_db_system" "designdojo" {
  availability_domain = var.availability_domain
  compartment_id      = var.compartment_ocid
  display_name        = var.db_display_name != "" ? var.db_display_name : "${var.name_prefix}-mysql"
  shape_name          = var.shape_name
  subnet_id           = var.subnet_id

  admin_username          = var.admin_username
  admin_password          = var.admin_password
  data_storage_size_in_gb = var.data_storage_size_in_gb
  is_highly_available     = false

  lifecycle {
    prevent_destroy = true
    ignore_changes = [
      admin_username,
      admin_password,
      data_storage_size_in_gb,
    ]
  }
}