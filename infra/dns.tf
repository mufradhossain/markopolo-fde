data "cloudflare_zone" "main" {
  filter = {
    name = var.domain
  }
}

# Only this subdomain's record is managed. Existing records (including
# markwise.mufrad.me and the apex) are not referenced by Terraform.
resource "cloudflare_dns_record" "app" {
  zone_id = data.cloudflare_zone.main.id
  name    = "${var.subdomain}.${var.domain}"
  type    = "A"
  content = hcloud_server.app.ipv4_address
  proxied = true
  ttl     = 1
  comment = "Markopolo FDE service (managed by Terraform)"
}
