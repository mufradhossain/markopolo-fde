# One Hetzner Cloud project, created only for this take-home and destroyed afterwards.
# The existing markwise-prod server is in a different project and is never referenced.

data "cloudflare_ip_ranges" "this" {}

resource "hcloud_ssh_key" "deploy" {
  name       = "markopolo-fde-deploy"
  public_key = trimspace(file("${path.module}/${var.ssh_public_key_path}"))
  labels     = var.labels
}

resource "hcloud_firewall" "app" {
  name   = "markopolo-fde-app"
  labels = var.labels

  # SSH, key only. Narrow ssh_allowed_cidrs to your own address for tighter protection.
  rule {
    description = "SSH from allowed operators (keys only)"
    direction   = "in"
    protocol    = "tcp"
    port        = "22"
    source_ips  = var.ssh_allowed_cidrs
  }

  # 80 and 443 accept Cloudflare only, so nobody can bypass the proxy by IP.
  # IPv4 and IPv6 ranges come from Cloudflare's published list.
  rule {
    description = "HTTP from Cloudflare IPv4"
    direction   = "in"
    protocol    = "tcp"
    port        = "80"
    source_ips  = data.cloudflare_ip_ranges.this.ipv4_cidrs
  }

  rule {
    description = "HTTPS from Cloudflare IPv4"
    direction   = "in"
    protocol    = "tcp"
    port        = "443"
    source_ips  = data.cloudflare_ip_ranges.this.ipv4_cidrs
  }

  rule {
    description = "HTTP from Cloudflare IPv6"
    direction   = "in"
    protocol    = "tcp"
    port        = "80"
    source_ips  = data.cloudflare_ip_ranges.this.ipv6_cidrs
  }

  rule {
    description = "HTTPS from Cloudflare IPv6"
    direction   = "in"
    protocol    = "tcp"
    port        = "443"
    source_ips  = data.cloudflare_ip_ranges.this.ipv6_cidrs
  }
}

resource "hcloud_server" "app" {
  name         = "markopolo-fde-1"
  image        = var.image
  server_type  = var.server_type
  location     = var.location
  ssh_keys     = [hcloud_ssh_key.deploy.id]
  firewall_ids = [hcloud_firewall.app.id]
  labels       = var.labels

  public_net {
    ipv4_enabled = true
    ipv6_enabled = true
  }

  user_data = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    ssh_public_key     = trimspace(file("${path.module}/${var.ssh_public_key_path}"))
    origin_certificate = trimspace(cloudflare_origin_ca_certificate.origin.certificate)
    origin_key         = trimspace(tls_private_key.origin.private_key_pem)
  })
}
