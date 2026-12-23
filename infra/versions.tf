terraform {
  required_version = ">= 1.9"

  required_providers {
    hcloud = {
      source  = "hetznercloud/hcloud"
      version = "1.72.0"
    }
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.30.0"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }

  # State stays on the operator's machine (gitignored), never in the repository.
  backend "local" {}
}

# HCLOUD_TOKEN and CLOUDFLARE_API_TOKEN are read from the environment.
provider "hcloud" {}

provider "cloudflare" {}
