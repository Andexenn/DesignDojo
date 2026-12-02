data "oci_identity_availability_domains" "ads" {
  compartment_id = var.tenancy_ocid
}

data "oci_core_images" "ubuntu_arm" {
  compartment_id           = var.compartment_ocid
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "24.04"
  shape                    = var.vm_shape
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

locals {
  selected_ad = (
    var.availability_domain != ""
    ? var.availability_domain
    : data.oci_identity_availability_domains.ads.availability_domains[0].name
  )

  cloud_init = <<-EOT
    #cloud-config
    package_update: true
    packages:
      - ca-certificates
      - curl
      - git
      - make
      - podman
      - podman-compose
      - sqlite3
      - openvpn
      - ufw
    runcmd:
      - echo "net.ipv4.ip_unprivileged_port_start=80" > /etc/sysctl.d/99-podman-ports.conf
      - sysctl --system
      - loginctl enable-linger ubuntu
      - mkdir -p /mnt/data/DesignDojo
      - chown -R ubuntu:ubuntu /mnt/data/DesignDojo
      - ufw default deny incoming
      - ufw default allow outgoing
      - ufw allow 22/tcp
      - ufw allow 80/tcp
      - ufw allow 443/tcp
      - ufw allow 443/udp
      - ufw --force enable
  EOT
}

resource "oci_core_instance" "designdojo" {
  availability_domain = local.selected_ad
  compartment_id      = var.compartment_ocid
  display_name        = var.vm_display_name
  shape               = var.vm_shape

  shape_config {
    ocpus         = var.vm_ocpus
    memory_in_gbs = var.vm_memory_in_gbs
  }

  create_vnic_details {
    subnet_id              = var.subnet_id
    display_name           = var.vnic_display_name != "" ? var.vnic_display_name : "${var.vm_display_name}-vnic"
    hostname_label         = var.vnic_hostname_label != "" ? var.vnic_hostname_label : null
    assign_public_ip       = true
    skip_source_dest_check = var.skip_source_dest_check
  }

  instance_options {
    are_legacy_imds_endpoints_disabled = true
  }

  source_details {
    source_type             = "image"
    source_id               = data.oci_core_images.ubuntu_arm.images[0].id
    boot_volume_size_in_gbs = var.boot_volume_size_in_gbs
  }

  metadata = {
    ssh_authorized_keys = var.ssh_public_key
    user_data           = base64encode(local.cloud_init)
  }

  lifecycle {
    prevent_destroy = true
    # Prevent cloud-init, image refreshes, or existing imported boot/SSH metadata from recreating the live VM
    ignore_changes = [
      source_details[0].source_id,
      source_details[0].boot_volume_size_in_gbs,
      metadata["user_data"],
      metadata["ssh_authorized_keys"],
    ]
  }
}

resource "oci_core_volume" "data" {
  count               = var.data_volume_size_in_gbs > 0 ? 1 : 0
  availability_domain = local.selected_ad
  compartment_id      = var.compartment_ocid
  display_name        = var.data_volume_display_name != "" ? var.data_volume_display_name : "${var.vm_display_name}-data"
  size_in_gbs         = var.data_volume_size_in_gbs
  vpus_per_gb         = var.data_volume_vpus_per_gb

  lifecycle {
    prevent_destroy = true
  }
}

resource "oci_core_volume_attachment" "data" {
  count           = var.data_volume_size_in_gbs > 0 ? 1 : 0
  attachment_type = "paravirtualized"
  instance_id     = oci_core_instance.designdojo.id
  volume_id       = oci_core_volume.data[0].id
  display_name    = var.data_volume_attachment_display_name != "" ? var.data_volume_attachment_display_name : null
  is_read_only    = false

  lifecycle {
    prevent_destroy = true
  }
}
