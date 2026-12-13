# Cloudflare Tunnel

## Active NUC origin

`perlimen-public-cloudflared.service` is the only connector for `perlimen-puter`. The only public origin is the host web service. Never start another connector pointing the same tunnel at a different network.

After [local production verification](public-credentials.md), check that the tunnel has only the apex, the existing webhook rule and terminal 404, with private routing off. Pull the digest referenced in the unit into system Podman. The unit stages `TUNNEL_TOKEN` from systemd credentials in a private runtime directory and mounts it read-only for UID 65532. Never put the value in an argument or log.

```bash
unit=perlimen-public-cloudflared.service
sudo systemd-analyze verify ops/systemd/perlimen-public-*.service
sudo install -m 0644 "ops/systemd/$unit" /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now perlimen-public-web.service "$unit"
curl -qfsS --noproxy '*' --retry 8 --retry-connrefused --retry-all-errors --retry-delay 2 http://127.0.0.1:23041/ready
```

Only after the connector is healthy, set the `perlimen.com` service to `http://127.0.0.1:23300` with host header `perlimen.com`. Preserve the proxied DNS records, `hooks.perlimen.com`, the final 404 and `warp-routing.enabled=false`. Re-read the remote configuration. Verify HTTP redirects to HTTPS, HTTPS `/` and `/login` return 200, anonymous `/api/me` returns 401, `/events` redirects to login and `/app` navigates there in a browser. Keep the web's `WEB_TRUSTED_PROXY_DEPTH=1`, secure cookies and no shared cache for private pages.

To isolate the site, `sudo systemctl disable --now perlimen-public-cloudflared.service` leaves the local application and data intact. Check connector disconnection. Restoring the previous cluster route requires a separate coordinated cutover with a working cluster origin; changing the service URL alone is not a rollback.
