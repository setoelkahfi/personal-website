# Deploying setoelkahfi.com

A static site published as a smbCloud artifact deployment: `smb deploy` uploads the servable
files, the server unpacks them into a new release directory, and nginx serves it.
Needs `smb` 1.1.0 or newer and `smb login` (or `SMB_TOKEN`).

| Thing | Value |
| --- | --- |
| Box | nbg, `api.smbcloud.xyz` |
| smbCloud project | `Personal Branding` (id 1590), App `738c8a22-0ab4-4ca9-b323-621c00c3980f` |
| Served dir | `/srv/smbcloud/sites/738c8a22-0ab4-4ca9-b323-621c00c3980f/current` |
| nginx vhost | `/etc/nginx/sites-available/setoelkahfi.com` (copy in `.smb/nginx-setoelkahfi.com`) |
| TLS | certbot, renews itself; `www` redirects to the apex |

```bash
make deploy-dry   # list what would ship
make deploy       # publish, then wait for /version.txt to report this commit
```

Shipped: `index.html`, `favicon.svg`, `og.png`, `assets/` and `version.txt`. Deploy from a
commit, since `version.txt` records `HEAD`.
