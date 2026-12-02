output "vm_public_ip" {
  description = "Public IP address of the provisioned OCI Always Free ARM VM"
  value       = oci_core_instance.vm.public_ip
}

output "ssh_command" {
  description = "SSH command to connect to the OCI VM"
  value       = "ssh ubuntu@${oci_core_instance.vm.public_ip}"
}
