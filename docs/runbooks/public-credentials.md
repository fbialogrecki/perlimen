# Public monolith credentials on the NUC

Bitwarden Secrets Manager (BWS) is the recovery source. The offline copy for system services is encrypted with both the NUC host key and TPM2. This does not change k3s/OpenBao, the Lite timer, the tunnel route or any existing database password.

1. In Secrets Manager, create the separate `perlimen-public` project. As its owner, populate the keys printed by `python3 ops/public_credentials.py --names`. For a **new, empty** database generate independent random values (at least 32 characters) using the password generator. `TUNNEL_TOKEN` is instead the actual connector token for the selected Cloudflare tunnel. Do not copy credentials from the synthetic Lite target. Never paste secrets into chat or put them in command arguments.
2. Give a dedicated machine account **read only** access to that project and no other projects. Issue a deploy token. Do not use the legacy unseal token. Keep recovery access through a separate human BWS account.
3. As `peregrin`, run `python3 ops/public_credentials.py` from a reviewed checkout in a local terminal. Enter the deploy token at the hidden prompt. For a non-default BWS region set `BWS_SERVER_URL` explicitly to the trusted Bitwarden server first. Only the BWS client receives the token; no token is installed. On success every ciphertext has been decrypted and compared before the `current` symlink changes. A failed fetch, missing key or TPM error leaves the previous selection in place.
4. Configure each **system** unit with individual `LoadCredentialEncrypted=NAME:/etc/credstore.encrypted/perlimen-public/current/NAME` entries. Give the web BFF only the internal token; give the connector only `TUNNEL_TOKEN` and use `--token-file %d/TUNNEL_TOKEN`. Give PostgreSQL its bootstrap password via a file, the migrator the bootstrap and role passwords, and the API its four runtime passwords, internal token, pepper, session HMAC key and independent `THRESHOLD_AUTH_AUDIT_HASH_KEY`. Never give these units the BWS token, the entire store or a shared plaintext env file. Installing ciphertext alone does not start a service.

A refresh does not rotate passwords in PostgreSQL or reload running services. Coordinate actual rotations with the consumer before restarting; replacing a pepper can invalidate existing password verification. Previous encrypted generations are retained for deliberate rollback. On replacement hardware or a TPM policy change, authenticate to BWS again and re-encrypt there; copying the old ciphertext alone does not restore access. Test recovery before accepting real accounts.

## Optional public SMTP

Keep the 14 baseline credentials. The only optional extra in `perlimen-public` is `THRESHOLD_SMTP_PASSWORD`, a Resend **sending-only** key scoped to `perlimen.com`. Do not reuse the Resend CLI administrator key. Use a short-lived, project-only writer for enrollment, verify the value through the reader and revoke the writer. Never put the key in command arguments, a shell history, a build or a log. The installer refuses to drop an existing mail credential.

Check sending verification and disable both click and open tracking in Resend before sending auth links. Deploy the production SMTP guard in the monolith before enabling mail. After sync and an authenticated STARTTLS check, render `ops/systemd/perlimen-public-smtp.conf.in` as `/etc/systemd/system/perlimen-public-api.service.d/50-resend.conf` with `@RESEND_IPV4@` replaced by only the verified public IPv4 addresses of `smtp.resend.com`, space separated. Keep the base deny-all policy and loopback. Refresh the allowlist if provider addresses change; these are IP permissions, not a port filter. Run `systemctl daemon-reload`, restart `perlimen-public-api.service`, then start `perlimen-public-web.service` and check API readiness, public login and real delivery. To roll back, remove only that drop-in and repeat the reload and service steps. Do not remove the BWS value or rotate unrelated credentials.

## Local production start (no ingress)

For the separately authorized public route and boot activation, see [Active NUC origin](cloudflare-tunnel.md#active-nuc-origin). The steps below are only the prerequisite local check, not an isolation procedure for an already public host.

The system units in `ops/systemd/perlimen-public-*.service` use a root-owned `/opt/perlimen-public/current` release with `bun`, `web/server.js` (Next standalone plus `.next/static`), `with-credentials.sh`, `perlimen_lite/` and `python/bin/python3.13` with the frozen non-editable workspace packages in its site-packages. Do not symlink into an operator checkout. The `perlimen-public` system user owns `/var/lib/perlimen-public/media` (0700). The web and migration units use separate dynamic users.

System Podman must already have `docker.io/library/postgres:17-alpine` (postgres UID 70). The dedicated `perlimen-public-pg` volume persists across stops. For a first installation verify the volume does not already exist. Never reuse Lite or cluster storage. PostgreSQL uses host networking with `listen_addresses=127.0.0.1` and SCRAM on TCP and Unix sockets. Do not replace this with a bridge port mapping: DNAT breaks the localhost-only systemd policy on the API and migrator.

After installing the release, units and **verified production credentials**:

```bash
sudo systemd-analyze verify /etc/systemd/system/perlimen-public-*.service
sudo systemctl daemon-reload
sudo systemctl start perlimen-public-web.service
sudo systemctl show perlimen-public-migrate.service -p Result -p ExecMainStatus
curl -qfsS --noproxy '*' http://127.0.0.1:23800/readyz
curl -qfsS --noproxy '*' -H 'Host: perlimen.com' http://127.0.0.1:23300/login -o /dev/null
sudo ss -ltn 'sport = :23300 or sport = :23800 or sport = :25432'
```

Startup orders PostgreSQL, one-shot migrations, API readiness and web readiness. A successful one-shot exits. Expect only IPv4 loopback listeners. API calls require the internal token; browser mutations require `Origin: https://perlimen.com`. SMTP is disabled unless the separate drop-in is installed. Local HTTP probes do not prove external HTTPS or mail delivery. Stop with `sudo systemctl stop perlimen-public-{web,api,db}.service` in Bash. Do not enable boot startup, publish a route or start the connector as part of this check.
