variable "domain" {
  description = "Apex domain already served by Cloudflare. Its existing records and zone-wide settings are left untouched."
  type        = string
  default     = "mufrad.me"
}

variable "subdomain" {
  description = "Subdomain for the live service."
  type        = string
  default     = "fde"
}

variable "location" {
  description = "Hetzner Cloud location. fsn1, hel1 and nbg1 all carry cx23."
  type        = string
  default     = "nbg1"
}

variable "server_type" {
  description = "Hetzner Cloud server type: 2 vCPU, 4 GB RAM, 40 GB disk."
  type        = string
  default     = "cx23"
}

variable "image" {
  description = "Ubuntu cloud image."
  type        = string
  default     = "ubuntu-24.04"
}

variable "ssh_public_key_path" {
  description = "Public key allowed to log in as the deploy user. The private key stays in ~/.ssh."
  type        = string
  default     = "ssh/markopolo_fde.pub"
}

variable "ssh_allowed_cidrs" {
  description = "Source ranges allowed to reach SSH. Narrow this to your own address for tighter protection."
  type        = list(string)
  default     = ["0.0.0.0/0", "::/0"]
}

variable "labels" {
  description = "Labels placed on the server so it is easy to find and remove after the examination period."
  type        = map(string)
  default = {
    project = "markopolo-fde-takehome"
    purpose = "examination-period-only"
  }
}
