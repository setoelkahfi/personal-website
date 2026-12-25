# Deploying setoelkahfi.com

A static site published as a smbCloud artifact deployment: `smb deploy` uploads the servable
files, the server unpacks them into a new release directory, and nginx serves it.
Needs `smb` 1.1.0 or newer and `smb login` (or `SMB_TOKEN`).

| Thing | Value |
| --- | --- |
| Box | nbg, `api.smbcloud.xyz` |
| smbCloud project | `Personal Branding` (id 1590), App `738c8a22-0ab4-4ca9-b323-621c00c3980f` |
| Served dir | `/srv/smbcloud/sites/738c8a22-0ab4-4ca9-b323-621c00c3980f/current` |
| nginx vhost | `/etc/nginx/sites-enabled/setoelkahfi.com` (a plain file; copy in `.smb/nginx-setoelkahfi.com`) |
| TLS | certbot, renews itself; `www` redirects to the apex |

```bash
make deploy-dry   # list what would ship
make deploy       # publish, then wait for /version.txt to report this commit
```

Shipped: the four `index.html` pages, `favicon.svg`, `og.png`, `assets/` and `version.txt`. Deploy from a
commit, since `version.txt` records `HEAD`.

The previous static files are still in `/var/www/setoelkahfi.com`. To go back to them, restore
`/etc/nginx/backups/setoelkahfi.com.20261225` over the vhost, run `sudo nginx -t` and reload.

## setoelkahfi.se

Meant to redirect to setoelkahfi.com. Not set up yet. DNS is managed at Svenska Domäner: the A record for
`setoelkahfi.se` points at `159.69.86.233`, and `www` follows it. The MX and TXT records
carry email and stay as they are.

The nginx site is `.smb/nginx-setoelkahfi.se`. The certificate comes from
`sudo certbot certonly --webroot -w /var/lib/smbcloud/acme -d setoelkahfi.se -d www.setoelkahfi.se`,
so the port 80 block has to be live before the 443 block is added.
