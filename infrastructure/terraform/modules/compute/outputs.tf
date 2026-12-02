output "instance_id" {
  description = "OCID of the compute instance"
  value       = oci_core_instance.designdojo.id
}

output "public_ip" {
  description = "Public IPv4 address of the instance"
  value       = oci_core_instance.designdojo.public_ip
}

output "private_ip" {
  description = "Private VCN IP address of the instance"
  value       = oci_core_instance.designdojo.private_ip
}

output "availability_domain" {
  description = "Selected Availability Domain for the compute instance"
  value       = local.selected_ad
}
