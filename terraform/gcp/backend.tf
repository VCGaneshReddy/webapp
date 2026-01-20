# Backend configuration for GCP Terraform state
# This can be configured via environment variables or command line
# terraform init -backend-config="bucket=<your-bucket>"

terraform {
  backend "local" {
    path = "terraform.tfstate"
  }
}
