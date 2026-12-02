output "vcn_id" {
  description = "OCID of the VCN"
  value       = oci_core_vcn.dojo.id
}

output "public_subnet_id" {
  description = "OCID of the public compute subnet"
  value       = oci_core_subnet.public.id
}

output "private_db_subnet_id" {
  description = "OCID of the optional private DB subnet (null when disabled)"
  value       = try(oci_core_subnet.private_db[0].id, null)
}
