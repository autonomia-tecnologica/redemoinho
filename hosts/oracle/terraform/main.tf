# Oracle Free Tier instance — declared, not clicked.
#
# Pre-flight: ~/.oci/config must exist (tenancy OCID, user OCID, fingerprint,
# region, key path). The OCI provider reads it automatically when the
# credential attrs are omitted here.
#
# Usage (from infra/terraform/):
#   tofu init
#   tofu plan -var="compartment_ocid=<tenancy OCID>"
#   tofu apply -var="compartment_ocid=<tenancy OCID>"
#   (add -var="ad_number=2" if availability domain 1 is out of capacity)

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    oci = {
      source = "oracle/oci"
    }
  }
}

provider "oci" {
  region = var.region # must match the account Home Region (A1 free lives there)
}

# --- location ---------------------------------------------------------------

data "oci_identity_availability_domains" "ads" {
  compartment_id = var.compartment_ocid
}

locals {
  # prefer the explicit var; else the per-VPS infra key; else ed25519; else rsa
  ssh_key_candidates = concat(
    var.ssh_public_key_path == "" ? [] : [pathexpand(var.ssh_public_key_path)],
    [pathexpand("~/.ssh/infra_ed25519.pub"), pathexpand("~/.ssh/id_ed25519.pub"), pathexpand("~/.ssh/id_rsa.pub")],
  )
  ssh_key_path   = [for p in local.ssh_key_candidates : p if fileexists(p)][0]
  ssh_public_key = file(local.ssh_key_path)

  # 1-based index -> pick another AD if "out of host capacity"
  ad_name = data.oci_identity_availability_domains.ads.availability_domains[var.ad_number - 1].name
}

# --- image: latest Canonical Ubuntu 24.04 that supports the A1 (ARM) shape ----

data "oci_core_images" "ubuntu" {
  compartment_id           = var.compartment_ocid
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "24.04"
  shape                    = var.shape
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

locals {
  image_id = data.oci_core_images.ubuntu.images[0].id
}

# --- network ----------------------------------------------------------------

resource "oci_core_vcn" "main" {
  compartment_id = var.compartment_ocid
  cidr_blocks    = ["10.0.0.0/16"]
  display_name   = "infra-vcn"
  dns_label      = "infra"
}

resource "oci_core_internet_gateway" "main" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.main.id
  display_name   = "infra-igw"
  enabled        = true
}

resource "oci_core_route_table" "public" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.main.id
  display_name   = "infra-rt-public"
  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.main.id
  }
}

resource "oci_core_security_list" "public" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.main.id
  display_name   = "infra-sl-public"

  egress_security_rules {
    destination = "0.0.0.0/0"
    protocol    = "all"
  }

  # Only SSH from the internet. Services are tailnet-only and never bound to a
  # public listener, so 80/443 stay closed here. (Optional for Tailscale direct
  # connections: open UDP 41641 — not needed, DERP relay works without it.)
  ingress_security_rules {
    protocol = "6" # TCP
    source   = "0.0.0.0/0"
    tcp_options {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_subnet" "public" {
  compartment_id    = var.compartment_ocid
  vcn_id            = oci_core_vcn.main.id
  cidr_block        = "10.0.0.0/24"
  display_name      = "infra-subnet-public"
  route_table_id    = oci_core_route_table.public.id
  security_list_ids = [oci_core_security_list.public.id]
  dns_label         = "public"
}

# --- instance ---------------------------------------------------------------

resource "oci_core_instance" "infra" {
  compartment_id      = var.compartment_ocid
  availability_domain = local.ad_name
  shape               = var.shape
  display_name        = "infra-01"

  shape_config {
    ocpus         = var.ocpus
    memory_in_gbs = var.memory_in_gbs
  }

  source_details {
    source_type = "image"
    source_id   = local.image_id
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.public.id
    assign_public_ip = true
    display_name     = "infra-vnic"
  }

  metadata = {
    ssh_authorized_keys = local.ssh_public_key
    user_data           = base64encode(file(var.user_data_file))
  }

  # disposable box: destroy removes the boot volume too (keeps the free 200 GB clean)
  preserve_boot_volume = false
}
