# Release the public monolith

One NUC runs a root-owned release at `/opt/perlimen-public/current` with systemd credentials. The [production units](runbooks/public-credentials.md), [host connector](runbooks/cloudflare-tunnel.md) and [backup service](runbooks/backup-restore.md) are installed separately. A push runs CI. Only run the foreground release command with explicit production approval.

## Install the controller

The NUC needs system Git, GitHub CLI (logged in as the publishing user), Bubblewrap, uv, curl, a uv-managed standalone CPython 3.13 for x86_64 Linux and Bun at `~/.bun/bin/bun` matching CI. Check the production backup unit uses a trusted interpreter outside the release. Review controller changes and explicitly install the reviewed version once and after controller edits.

```bash
git diff --exit-code HEAD -- ci/deploy/release.py
sudo install -o root -g root -m 0755 ci/deploy/release.py /usr/local/libexec/perlimen-release.py
```

Only the installed controller runs with sudo. Never run checkout scripts as root. No CI runner needs access to the NUC or its credentials.

## Ship

From the repository root on verified local main, check that the outgoing commits belong to the task. Use the commands below only when both direct push and production activation are authorized. Allow 30 minutes for CI, 25 for the builder and extra time for activation and recovery. Keep the session open until the command exits.

```bash
sha=$(git rev-parse HEAD)
git push origin "${sha}:refs/heads/main" &&
  python3 -I ci/deploy/release.py ship "$sha"
```

- `ship` waits up to 30 minutes as the operator for that exact main push. If CI fails, inspect the reported run with `gh run view RUN_ID --log-failed`, fix the cause and publish the corrected revision. If main moved, inspect the newer commit first.
- The installed controller checks GitHub independently before and after the build. It requires the latest push run of `.github/workflows/ci.yml` to have successful `security`, `python`, `web` and `ci-ok` jobs in the same attempt. Rerun **all** jobs together. A partial response, rate limit, newer run or changed main blocks promotion.
- The unprivileged builder fetches public main into a temporary directory, verifies ancestry, and builds only committed inputs in a namespace with a private home, network for dependencies, frozen locks and no production credentials. The controller accepts regular files through a pipe, preserves the old release and records SHA, CI run and attempt in `.ci-main`.
- For a local packaging check without publication or sudo, use `python3 -I ci/deploy/release.py build "$sha" /var/tmp/perlimen-trial-"$sha"` with a fresh destination. An existing output directory is never overwritten. `python3 -I ci/deploy/release.py verify "$sha"` checks CI and main without a deployment.

**First adoption only.** An existing hand-built release may predate the published history. Compare the installed commit with its published equivalent using `git diff LIVE_SHA PUBLISHED_EQUIVALENT`. Require equivalent application and migration inputs. Append `--adopt-current LIVE_SHA PUBLISHED_EQUIVALENT` to `ship` with both full SHAs. The live link must match exactly. Controller-issued releases refuse this override.

## Activation and recovery

The controller serializes switches. It checks service identities, isolation and protected release files. Only the original runtime may contain root-owned links confined to its own release. The controller refuses a change to the four packaged migration trees or the shared database and migration modules. For those changes, rehearse on a disposable DB, verify the latest backup and agree on a migration and recovery plan before touching production. There is no automatic database downgrade.

Expect a brief interruption. The controller stops web and API, atomically switches the symlink, then starts web with its migration and API dependencies. It checks a new successful migrator invocation, both process directories, local API health and readiness, and local and public login (200) and anonymous session (401). Verify the task-specific behavior separately. Repeating the current SHA only checks health.

If the public check fails before promotion, the running services stay untouched. After activation a public failure triggers a fresh local check. If local checks still pass, the controller keeps the selected release and exits with an error. Inspect DNS, the tunnel and public responses, then repeat the same SHA check. Require passing public checks before reporting success.

On migration, startup or local health failure the controller attempts to restart and recheck the prior compatible version. Inspect the error, service states and both links before retrying. Failed candidates remain under their SHA for diagnosis. Do not overwrite or delete the current or previous release. For a manual rollback, verify the expected previous SHA and run the installed command.

```bash
readlink /opt/perlimen-public/current
readlink /opt/perlimen-public/previous
sudo -n /usr/bin/python3 -I /usr/local/libexec/perlimen-release.py rollback PREVIOUS_FULL_SHA
```

If recovery fails or power is lost during a switch, inspect the links and `systemctl status perlimen-public-{migrate,api,web}.service` locally. Confirm migration state before restarting a known compatible version. Keep credentials and logs private.
