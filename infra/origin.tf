resource "tls_private_key" "origin" {
  algorithm   = "ECDSA"
  ecdsa_curve = "P256"
}

resource "tls_cert_request" "origin" {
  private_key_pem = tls_private_key.origin.private_key_pem
  subject {
    common_name = "${var.subdomain}.${var.domain}"
  }
  dns_names = ["${var.subdomain}.${var.domain}"]
}

# Cloudflare's free origin certificate, valid for 15 years. Caddy serves it
# directly on 443, so Cloudflare in Full (strict) mode verifies the origin.
resource "cloudflare_origin_ca_certificate" "origin" {
  csr                = tls_cert_request.origin.cert_request_pem
  hostnames          = ["${var.subdomain}.${var.domain}"]
  request_type       = "origin-ecc"
  requested_validity = 5475
}
