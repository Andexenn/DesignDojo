data "oci_objectstorage_namespace" "this" {
  compartment_id = var.compartment_ocid
}

data "oci_identity_region_subscriptions" "this" {
  tenancy_id = var.tenancy_ocid
}

locals {
  effective_region     = (var.region != null && trimspace(var.region) != "") ? trimspace(var.region) : [for r in data.oci_identity_region_subscriptions.this.region_subscriptions : r.region_name if r.is_home_region][0]
  resolved_bucket_name = var.bucket_name != "" ? var.bucket_name : "${var.name_prefix}-uploads"
}

# Always Free: Standard Object Storage gives 20 GiB total, 10 GiB of which is
# the Standard tier the bucket lives in here.
resource "oci_objectstorage_bucket" "uploads" {
  compartment_id = var.compartment_ocid
  namespace      = data.oci_objectstorage_namespace.this.namespace
  name           = local.resolved_bucket_name
  access_type    = "NoPublicAccess"
  storage_tier   = "Standard"
  auto_tiering   = "Disabled"
  versioning     = "Disabled"
}

resource "oci_identity_policy" "objectstorage_lifecycle" {
  count          = var.manage_lifecycle ? 1 : 0
  compartment_id = var.tenancy_ocid
  name           = "${var.name_prefix}-objectstorage-lifecycle-policy"
  description    = "Allows OCI Object Storage service principal to apply lifecycle rules to the uploads bucket"

  statements = [
    "Allow service objectstorage-${local.effective_region} to manage object-family in compartment id ${var.compartment_ocid}",
  ]
}

resource "oci_objectstorage_object_lifecycle_policy" "uploads" {
  count = var.manage_lifecycle ? 1 : 0

  bucket    = oci_objectstorage_bucket.uploads.name
  namespace = data.oci_objectstorage_namespace.this.namespace

  rules {
    action      = "DELETE"
    is_enabled  = true
    name        = "expire-uploads-after-retention"
    target      = "objects"
    time_amount = var.retention_days
    time_unit   = "DAYS"

    object_name_filter {
      inclusion_prefixes = ["sessions/"]
    }
  }

  depends_on = [oci_identity_policy.objectstorage_lifecycle]
}
