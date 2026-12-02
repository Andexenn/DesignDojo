output "db_system_id" {
  description = "OCID of the MySQL HeatWave DB system"
  value       = oci_mysql_mysql_db_system.designdojo.id
}

output "private_ip" {
  description = "Private IP address of the MySQL HeatWave DB system"
  value       = oci_mysql_mysql_db_system.designdojo.ip_address
}
