variable "compartment_ocid" {
  description = "OCID of the OCI compartment (or tenancy root OCID) where resources will be created"
  type        = string
}

variable "ssh_public_key_path" {
  description = "Path to the SSH public key used to access the OCI compute instance"
  type        = string
  default     = "~/.ssh/id_rsa.pub"
}

variable "vm_display_name" {
  description = "Display name for the OCI Always Free ARM compute instance"
  type        = string
  default     = "finance-mlops-vm"
}
