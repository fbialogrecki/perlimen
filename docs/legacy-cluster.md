# Retired Perlimen targets

Production uses the public host monolith. The old k3s cluster and separate synthetic Lite instance are offline. Preserve their data and recovery paths. Historical deployment instructions do not authorize a restart. Never run the cluster connector alongside the public host connector. The latter checks for inactive k3s at startup. Keep deployed identifiers until a coordinated migration ([rebranding](rebranding.md)).

## Historical dependencies

- [Lite development and recovery](runbooks/perlimen-lite.md) documents `go-task lite:start`, `go-task lite:stop` and the separate poller. Its synthetic data, credentials and ports are independent of production. The optional operator gateway uses private HTTP.
- [Cluster publication](release-and-deploy.md) used Woodpecker for application/build-input pushes on main. It waited for exact-SHA GitHub Actions ci-ok, published Harbor images and opened an auto-merging digest PR under `infra/`. Docs and infra changes did not republish images. Argo CD followed main. This flow cannot update the host monolith. Keep manual release pipelines and CI bypasses off.
- Standalone services used JSON over HTTP or NATS Core request/reply, pub/sub for noncritical events, CNPG per service, backend-only SeaweedFS S3 keys and OpenBao/ESO for secrets including peppers and internal tokens. Authentik and auth-gateway handled internal/admin SSO. Telemetry included OpenTelemetry, OTel Collector, Alloy, Loki, Grafana, Tempo and Mimir. Durable delivery would require an outbox, retries and idempotent consumers before relying on Core. JetStream was deferred.

## Only for explicitly scoped legacy maintenance

- Argo CD manages Kustomize and adopted Helm releases via one Application or ApplicationSet entry per app. Manual apply only for reviewed bootstrap or emergency recovery. No direct Helm upgrade unless directed by a runbook. Keep settings, ConfigMaps and ExternalSecrets aligned. Run `go-task infra:check` for manifests. ConfigMap-only envFrom changes need a rollout restart in namespace `threshold`. Allow new HTTP callers in the callee NetworkPolicy to avoid timeouts.
- Migration hooks use `python -m <svc>.migrate` with the venv first on PATH. uv is build-only. Non-editable installs lack the source checkout. Keep failed Jobs for investigation (HookSucceeded only, no BeforeHookCreation). Check the sync operation itself even if Synced/Healthy. A CNPG spec change can restart PostgreSQL during migration. Diagnose and resolve failures before removing failed hooks and syncing again.
- The CNPG backup and disposable restore drill requires explicit approval. Leave its weekly cron disabled. If changing `ops/backup/` or `ops/cnpg-restore-gate.sh`, review and install the copies with `go-task ops:backup:install` for host jobs. Preserve host backups. For legacy Buildah profile maintenance after runtime updates use `sudo python3 ops/install-buildah-seccomp.py`.
