variable "compartment_ocid" {
  description = "Compartment to create resources in. Free-tier root = your Tenancy OCID (the ocid1.tenancy.oc1.. one). Pass with -var or put in a gitignored terraform.tfvars."
  type        = string
}

variable "region" {
  description = "Must match the account Home Region — Always Free A1 only exists there."
  type        = string
  default     = "eu-frankfurt-1"
}

variable "shape" {
  description = "Always Free A1 (ARM) shape."
  type        = string
  default     = "VM.Standard.A1.Flex"
}

variable "ocpus" {
  description = "A1 OCPUs (free quota is 2 OCPU / 12 GB total as of 2026)."
  type        = number
  default     = 2
}

variable "memory_in_gbs" {
  description = "A1 RAM in GB."
  type        = number
  default     = 12
}

variable "ad_number" {
  description = "1-based availability domain to try. If you hit 'out of host capacity' on AD 1, retry with ad_number=2 or 3."
  type        = number
  default     = 1
}

variable "ssh_public_key_path" {
  description = "Path to your SSH public key. Defaults to ~/.ssh/id_ed25519.pub, falling back to id_rsa.pub."
  type        = string
  default     = ""
}

variable "user_data_file" {
  description = "cloud-init bootstrap, relative to this module."
  type        = string
  default     = "../cloud-init/user-data.yaml"
}
