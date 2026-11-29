data "oci_core_vnic_attachments" "infra" {
  compartment_id      = var.compartment_ocid
  availability_domain = local.ad_name
  instance_id         = oci_core_instance.infra.id
}

data "oci_core_vnic" "infra" {
  vnic_id = data.oci_core_vnic_attachments.infra.vnic_attachments[0].vnic_id
}

output "instance_public_ip" {
  value = data.oci_core_vnic.infra.public_ip_address
}

output "ssh" {
  value = "ssh ubuntu@${data.oci_core_vnic.infra.public_ip_address}"
}

output "user_data_file" {
  value = var.user_data_file
}
