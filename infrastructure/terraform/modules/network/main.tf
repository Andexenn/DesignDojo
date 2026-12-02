locals {
  vcn_name         = var.vcn_display_name != "" ? var.vcn_display_name : "${var.name_prefix}-vcn"
  igw_name         = var.igw_display_name != "" ? var.igw_display_name : "${var.name_prefix}-igw"
  route_table_name = var.route_table_display_name != "" ? var.route_table_display_name : "${var.name_prefix}-public-rt"
  sec_list_name    = var.security_list_display_name != "" ? var.security_list_display_name : "${var.name_prefix}-public-sl"
  public_sub_name  = var.public_subnet_display_name != "" ? var.public_subnet_display_name : "${var.name_prefix}-public-subnet"
}

resource "oci_core_vcn" "dojo" {
  compartment_id = var.compartment_ocid
  cidr_blocks    = [var.vcn_cidr]
  display_name   = local.vcn_name
  dns_label      = var.vcn_dns_label
}

resource "oci_core_internet_gateway" "dojo" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.dojo.id
  display_name   = local.igw_name
  enabled        = true
}

resource "oci_core_route_table" "public" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.dojo.id
  display_name   = local.route_table_name

  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.dojo.id
  }
}

resource "oci_core_security_list" "public" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.dojo.id
  display_name   = local.sec_list_name

  egress_security_rules {
    protocol    = "all"
    destination = "0.0.0.0/0"
  }

  # SSH management access
  ingress_security_rules {
    protocol = "6"
    source   = var.ssh_allowed_cidr
    tcp_options {
      min = 22
      max = 22
    }
  }

  # HTTP (ACME HTTP-01 challenge + Caddy HTTPS redirect)
  ingress_security_rules {
    protocol = "6"
    source   = "0.0.0.0/0"
    tcp_options {
      min = 80
      max = 80
    }
  }

  # HTTPS (TCP 443)
  ingress_security_rules {
    protocol = "6"
    source   = "0.0.0.0/0"
    tcp_options {
      min = 443
      max = 443
    }
  }

  # HTTP/3 QUIC (UDP 443)
  ingress_security_rules {
    protocol = "17"
    source   = "0.0.0.0/0"
    udp_options {
      min = 443
      max = 443
    }
  }

  # Path MTU Discovery ICMP
  ingress_security_rules {
    protocol = "1"
    source   = "0.0.0.0/0"
    icmp_options {
      type = 3
      code = 4
    }
  }

  # Existing VCN ICMP & MySQL HeatWave rules on shared default security list
  dynamic "ingress_security_rules" {
    for_each = var.preserve_existing_mysql_ingress ? [1] : []
    content {
      protocol = "1"
      source   = var.vcn_cidr
      icmp_options {
        type = 3
      }
    }
  }

  dynamic "ingress_security_rules" {
    for_each = var.preserve_existing_mysql_ingress ? [3306, 33060] : []
    content {
      description = "Connecting to MySQL Heatwave"
      protocol    = "6"
      source      = var.public_subnet_cidr
      tcp_options {
        min = ingress_security_rules.value
        max = ingress_security_rules.value
      }
    }
  }
}

resource "oci_core_subnet" "public" {
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.dojo.id
  cidr_block                 = var.public_subnet_cidr
  display_name               = local.public_sub_name
  dns_label                  = var.public_subnet_dns_label
  prohibit_public_ip_on_vnic = false
  route_table_id             = oci_core_route_table.public.id
  security_list_ids          = [oci_core_security_list.public.id]
}

resource "oci_core_security_list" "private_db" {
  count          = var.enable_private_db_subnet ? 1 : 0
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.dojo.id
  display_name   = "${var.name_prefix}-db-sl"

  # Classic MySQL port 3306 reachable ONLY from public compute subnet
  ingress_security_rules {
    protocol = "6"
    source   = var.public_subnet_cidr
    tcp_options {
      min = 3306
      max = 3306
    }
  }

  # MySQL X-Protocol port 33060 reachable ONLY from public compute subnet
  ingress_security_rules {
    protocol = "6"
    source   = var.public_subnet_cidr
    tcp_options {
      min = 33060
      max = 33060
    }
  }
}

resource "oci_core_subnet" "private_db" {
  count                      = var.enable_private_db_subnet ? 1 : 0
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.dojo.id
  cidr_block                 = var.private_db_subnet_cidr
  display_name               = "${var.name_prefix}-private-db-subnet"
  dns_label                  = "privatedb"
  prohibit_public_ip_on_vnic = true
  security_list_ids          = [oci_core_security_list.private_db[0].id]
}
