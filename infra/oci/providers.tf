terraform {
  required_version = ">= 1.12.0"

  backend "oci" {
    bucket              = "finance-mlops-tfstate"
    namespace           = "bmdwssnajfvs"
    key                 = "finance-mlops/terraform.tfstate"
    config_file_profile = "DEFAULT"
    auth                = "APIKey"
  }

  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "~> 9.15"
    }
  }
}

provider "oci" {
  config_file_profile = "DEFAULT"
}
