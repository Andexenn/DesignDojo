# Optional OCI Always Free MySQL HeatWave DB System (`MySQL.Free`, 50 GB, standalone).

resource "oci_mysql_mysql_db_system" "designdojo" {
  availability_domain = var.availability_domain
  compartment_id      = var.compartment_ocid
  display_name        = "${var.name_prefix}-mysql"
  shape_name          = var.shape_name
  subnet_id           = var.subnet_id

  admin_username          = var.admin_username
  admin_password          = var.admin_password
  data_storage_size_in_gb = var.data_storage_size_in_gb
  is_highly_available     = false

  lifecycle {
    precondition {
      condition     = length(var.admin_password) >= 14
      error_message = "mysql_admin_password must be at least 14 characters when enable_mysql_heatwave = true."
    }
  }
}
