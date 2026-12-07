output "namespace" {
  description = "Object Storage namespace for the tenancy (S3-compat endpoint host component)"
  value       = data.oci_objectstorage_namespace.this.namespace
}

output "bucket_name" {
  description = "Resolved name of the DesignDojo uploads bucket"
  value       = oci_objectstorage_bucket.uploads.name
}

output "bucket_id" {
  description = "OCID of the DesignDojo uploads bucket"
  value       = oci_objectstorage_bucket.uploads.bucket_id
}

output "region" {
  description = "Region identifier used for the S3-compat endpoint"
  value       = local.effective_region
}

output "s3_compat_endpoint" {
  description = "S3-compatible endpoint URL for the bucket region"
  value       = "https://${data.oci_objectstorage_namespace.this.namespace}.compat.objectstorage.${local.effective_region}.oraclecloud.com"
}
