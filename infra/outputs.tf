output "url" {
  description = "Live HTTPS URL behind Cloudflare."
  value       = "https://${var.subdomain}.${var.domain}"
}

output "server_ipv4" {
  description = "Public IPv4 address (firewalled to Cloudflare on 80/443 and to SSH on 22)."
  value       = hcloud_server.app.ipv4_address
}

output "server_name" {
  description = "Hetzner Cloud server name."
  value       = hcloud_server.app.name
}

output "ssh_command" {
  description = "SSH to the deploy user."
  value       = "ssh -i ~/.ssh/markopolo_fde deploy@${hcloud_server.app.ipv4_address}"
}
