# Infrastructure

One small Hetzner Cloud server and the DNS/certificate for `fde.mufrad.me`, managed by Terraform and then run by Docker Compose.

## What Terraform owns

| Provider | Resource | Purpose |
|---|---|---|
| Hetzner Cloud | `hcloud_ssh_key` | `markopolo-fde-deploy` (public key in `infra/ssh/`) |
| Hetzner Cloud | `hcloud_firewall` | Port 22 from allowed operators; 80/443 from Cloudflare's published ranges only |
| Hetzner Cloud | `hcloud_server` | `markopolo-fde-1`, `cx23` in `nbg1`, Ubuntu 24.04, cloud-init installs Docker and writes the origin certificate |
| Cloudflare | `cloudflare_origin_ca_certificate` | 15-year origin certificate for Full (strict) at the edge |
| Cloudflare | `cloudflare_dns_record` | Proxied `A` record for `fde.mufrad.me` only |

Existing records (the apex, `www`, `markwise.mufrad.me`) and zone-wide settings are not managed or changed. The existing production server is in a different Hetzner project and is never referenced.

State is local to `infra/terraform.tfstate` and gitignored. Tokens are read from the shell environment:

- `HCLOUD_TOKEN`
- `CLOUDFLARE_API_TOKEN`

## Commands

From `infra/`:

```bash
terraform init
terraform plan -out=tfplan
terraform apply tfplan
terraform output
```

After the server exists, the application stack runs from `/opt/markopolo/app`:

```bash
docker compose -f compose.yaml -f compose.live.yaml up -d --build
```

Caddy is the single public door on 80/443 and serves the Cloudflare origin certificate from `/opt/markopolo/certs/`. Postgres and the payment mock are never published. The operator creates `/opt/markopolo/app/.env` on the server (mode 0600, owned by `deploy`); it is not in cloud-init, Terraform state or git.

## Destroy after the examination period

```bash
terraform destroy
```

This removes the server, firewall, SSH key, origin certificate and the `fde` DNS record. `.terraform.lock.hcl` is committed so the same provider versions are used.

## The state file

`infra/terraform.tfstate` is local and gitignored. It holds the origin certificate's private key, so treat it as a secret and keep a private copy somewhere other than this machine.

If it is lost, Terraform no longer knows the resources. They can still be removed by hand: delete the server, the firewall and the SSH key in the Hetzner Cloud console, and delete the `fde` DNS record and the origin certificate in Cloudflare.

## GitHub's deploy key

GitHub deploys with its own key, which can run one command on the server and nothing else: `deploy/server-entry.sh`, copied to `~/bin/fde-deploy`. That command prints the running commit or deploys a commit that is on `main`. The key has no shell, no port forwarding and no file access.

The key is in `~/.ssh/authorized_keys` of the `deploy` user as `restrict,command="/home/deploy/bin/fde-deploy" ssh-ed25519 ...`. The private half is only in the repository secret `FDE_DEPLOY_KEY`. `FDE_SERVER` and `FDE_KNOWN_HOSTS` are secrets too, so the address behind Cloudflare stays out of the logs. To take the access away, delete that line on the server.
