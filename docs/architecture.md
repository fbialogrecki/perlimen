# Perlimen Architecture

This is the current architecture summary. `PROJECT_SPECIFICATION.md` is the source of truth for shipped product behavior and service ownership, and `AGENTS.md` for working rules; this file describes how the pieces run and talk to each other.

The product and source are Perlimen. Deployed legacy identifiers are intentionally retained until a separate live migration; see `docs/rebranding.md`.

## Runtime

Perlimen is one product in one repository. “Lite” denotes a local runtime configuration, not a separate product or fork. The opt-in [Lite backend](perlimen-lite-backend.md) runs the product routers in one local FastAPI process, with four isolated schemas in one dedicated PostgreSQL database and media blobs in a private local directory. It does not change the deployed topology below.

The [NUC system services](runbooks/public-credentials.md) run the same backend in production mode with a standalone Next.js build, dedicated PostgreSQL volume and private media. They listen on loopback only, use separate host+TPM2 credentials and do not depend on the Lite timer or k3s. Installing them does not publish the application or move the Cloudflare routes.

The existing cluster deployment uses single-node k3s on the maintainer's home server. Manifests stay plain Kubernetes so a managed cluster can replace k3s later; no production cloud is provisioned yet.

Application workloads, all in namespace `threshold`:

- `apps/web`: Next.js app and BFF routes for browser-facing calls.
- `services/users`: product auth, sessions, profiles, Pages, follows, notifications, the canonical block registry, account erasure.
- `services/social`: groups, posts, comments, votes, emoji, Feed, reports, block enforcement for social flows.
- `services/media`: image validation, backend-owned object keys, WebP derivatives, S3 access.
- `services/events`: event CRUD, public event read model, posters, follow, boost, guestlist/check-in.
- `services/auth-gateway`: internal/admin SSO edge that validates Authentik tokens.

Platform:

| Concern | Component |
|---|---|
| Desired state | Argo CD app-of-apps, root Application `threshold-root` on `infra/argocd` in this repository, branch `main` |
| Manifests | Kustomize bases in `infra/kustomize/base`, one overlay `infra/kustomize/overlays/local`; Helm values in `infra/helm` |
| Ingress | Traefik bundled with k3s |
| Secrets | OpenBao (KV v2 mount `secret`) + External Secrets Operator through `ClusterSecretStore/openbao` |
| Images | Harbor, `core.harbor.domain/threshold/<service>` |
| CI | GitHub Actions for pull requests (`ci-ok`), Woodpecker for automatic main-push publication |
| Postgres | CloudNativePG, one cluster per service |
| Postgres backups | Barman Cloud plugin (`barman-cloud.cloudnative-pg.io`) with `ObjectStore` resources; needs cert-manager |
| Object storage | SeaweedFS S3 gateway |
| Messaging | NATS Core |
| TLS | cert-manager with a private LAN CA exposed as `ClusterIssuer/threshold-internal-ca` |
| DNS | AdGuard Home on the host rewrites private `.internal` names |
| Observability | OpenTelemetry Collector, Alloy, Loki, Tempo, Mimir, Grafana |

There is one Kustomize overlay, `local`. Separate staging and production overlays are deferred until there is a second environment to run them in.

Argo CD manages the application services and most of the platform (ESO, CNPG operator, cert-manager, Barman Cloud plugin, NATS, SeaweedFS, observability, Woodpecker). OpenBao, Harbor and Authentik run in the cluster but are installed and upgraded outside Argo CD. `threshold-security` owns targeted NetworkPolicies, TLS additions and notification RBAC; partial server-side apply owns only Authentik server hostPort/seccomp fields. Preserve these overrides when upgrading their external installations.

## Component Layout

```mermaid
flowchart TB
    Browser["Browser"]
    Traefik["Traefik (k3s)"]
    Web["Next.js web + BFF"]
    Users["users"]
    Social["social"]
    Media["media"]
    Events["events"]
    AuthGateway["auth-gateway"]
    Authentik["Authentik (operator SSO)"]
    NATS["NATS Core"]
    Postgres["CNPG Postgres per service"]
    Seaweed["SeaweedFS S3"]
    OpenBao["OpenBao"]
    ESO["External Secrets Operator"]
    ArgoCD["Argo CD"]
    Woodpecker["Woodpecker"]
    Harbor["Harbor"]
    Observability["OTel + LGTM"]

    Browser -->|"HTTPS"| Traefik --> Web
    Web -->|"HTTP JSON"| Users
    Web -->|"HTTP JSON"| Social
    Web -->|"HTTP JSON"| Media
    Web -->|"HTTP JSON"| Events
    AuthGateway -->|"OIDC/JWT"| Authentik
    AuthGateway -->|"request/reply"| NATS
    Users <--> NATS
    Social <--> NATS
    Users --> Postgres
    Social --> Postgres
    Events --> Postgres
    Media --> Postgres
    Media --> Seaweed
    Postgres -->|"WAL + base backups"| Seaweed
    OpenBao --> ESO
    Woodpecker -->|"images"| Harbor
    Woodpecker -->|"digest PR"| ArgoCD
    ArgoCD -->|"sync"| Web
    Web --> Observability
    Users --> Observability
```

## Data And Trust Boundaries

- Browser traffic reaches services through `apps/web` BFF routes whenever cookies or internal tokens are involved.
- Services never join across each other's databases. Each service owns its CNPG cluster: `users-postgres`, `social-postgres`, `events-postgres`, `media-postgres`.
- Internal shared tokens stay server-side and come from OpenBao through ESO.
- Browsers never receive S3 credentials, bucket names or raw object keys.
- NATS Core carries request/reply and non-critical pub/sub. A flow that must not lose messages needs an outbox, retries and idempotent consumers before it relies on NATS.
- Every service has a `NetworkPolicy`. An HTTP caller must be listed in the callee's policy; a missing entry shows up as a timeout, not a 403.
- `threshold-security` restricts Puter/Grafana ingress to Traefik, NATS to service clients and nats-box, Dragonfly to Authentik, Harbor Redis to Harbor. Observability query/write/gossip stays inside observability; Perlimen can send OTLP to the collector. Egress remains unchanged. Node-local/hostNetwork traffic and any routed traffic SNATed to the node are not a NetworkPolicy security boundary; host/NetBird filtering must cover those paths.
- Grafana/Loki sidecars discover ConfigMaps only in observability; kube-state-metrics excludes Secrets. Notifications retain namespace-local secret access, not cluster-wide. General and release CI agents have separate service accounts and namespace-scoped job permissions. Only Buildah steps use the node-local `perlimen/buildah.json` seccomp profile: runtime default plus user/mount/UTS `unshare`, `mount` and `umount2`. No added capabilities, privileged container or host-wide seccomp exception; see the release runbook.

The public forge-hook path is Cloudflare → connector → webhook-only NGINX → Woodpecker HTTP. It exposes only exact `POST /api/hook`, with body/query/signature preserved and request logging disabled; private UI/OAuth remain unchanged. Main source pushes wait for exact-SHA GitHub Actions `ci-ok`, then publish all six SHA-tagged images with push-only credentials and auto-merge a digest-only PR; Argo deploys. Docs/infra-only pushes cannot republish. The proxy has its own Argo application and narrow two-sided NetworkPolicies. Public tunnel route registration is an operator action.

## Service-To-Service Transports

Standalone services use two network transports. Lite starts neither the NATS broker nor its
clients. Product domains call the owning domain in process; the optional operator gateway
uses private HTTP to confirm identity without provisioning a product profile. See the
[Lite backend](perlimen-lite-backend.md#broker-and-operator-sso) for the subject inventory.

| Transport | Flows |
|---|---|
| NATS request/reply | `users.current_profile.v1` (auth-gateway → users), `users.follow.list_following.v1` (social → users) |
| NATS pub/sub | `users.block.changed.v1` (users → social) |
| HTTP `/internal/v1/*` with `X-Threshold-Internal-Token` | everything else: notifications and mention lookups into users/events, Page membership and artist lookups (events → users), event announcements into social, account erasure from users into social/events/media |

Service ConfigMaps are loaded with `envFrom`, so a ConfigMap-only change needs a rollout restart. See `docs/release-and-deploy.md`.

## Authentication

- Product users register and sign in through Perlimen's own UI. `users` owns credentials, password hashing, sessions, email verification, password reset, rate limiting and audit logs. The web BFF is the only browser-facing entry.
- Authentik is only for operator and admin SSO: Argo CD (OIDC), the OpenBao UI (Traefik forward auth) and `auth-gateway`. It is never the product login.
- Authentik runs from its Helm chart in namespace `authentik`, with its own CNPG cluster `authentik-postgres` and the shared Dragonfly cache (`dragonfly.infra.svc.cluster.local:6379`) instead of chart-bundled Postgres and Redis.

## Blocks

- `users` is the only writer of blocks.
- `social` keeps a local copy for enforcing blocks in social flows. It is fed by `users.block.changed.v1` and reconciled every 5 minutes against users `GET /internal/v1/blocks`, so a lost event is repaired within one interval.
- Do not create another block source of truth.

## Media

- `media` writes to bucket `threshold-media`. Only `media` generates object keys; clients never send a bucket or key.
- Keys: `assets/{uuid}/original` and `assets/{uuid}/derivatives/{variant}.webp`.
- `media` has its own S3 identity from OpenBao `threshold/media/s3`, materialized as `Secret/media-s3`. It never reuses the backup identity.
- A `MediaAsset` row records bucket, keys and variants only after validation and storage succeed.

```mermaid
sequenceDiagram
    actor User
    participant Web as Next.js BFF
    participant Users as users
    participant Media as media
    participant S3 as SeaweedFS S3

    User->>Web: Upload image with product session
    Web->>Users: Resolve current session
    Users-->>Web: Current user
    Web->>Media: Internal upload request
    Media->>Media: Validate MIME, size, magic bytes, context
    Media->>S3: Store original and WebP derivatives
    Media-->>Web: MediaAsset
    Web-->>User: Asset response
```

## Backups

- Each service CNPG cluster archives WAL and takes a daily base backup through the Barman Cloud plugin to `s3://threshold-cnpg-backups/<cluster>`, with 14-day retention.
- All four clusters share one S3 identity, `cnpg-backup`, read from OpenBao `threshold/cnpg/users-postgres/s3`. Separation between clusters is by prefix, not by credential.
- The host also runs a Borg backup chain: daily `pg_dump` of every CNPG database plus Kubernetes/Helm exports, a weekly system tar that includes SeaweedFS, and a weekly CNPG restore gate. See `docs/runbooks/backup-restore.md`.
- The public monolith uses a separate root-only, unencrypted Borg repository on the backup disk. A daily system timer pairs a PostgreSQL snapshot with the private media files and retains 14 days, independent of k3s.
- Open question: old erasure notes assume 30-day backup retention, but the Borg archives keep monthly copies for about 6 months. This is unresolved.

## Email

On the public NUC, the optional production-only API drop-in uses `smtp.resend.com:587` with STARTTLS, a sending key from BWS via systemd and verified `perlimen.com` links. The base unit has no mail credential or remote egress. Synthetic Lite is restricted to local capture. See [production SMTP](runbooks/public-credentials.md#optional-public-smtp).

`users` sends product-auth email (verification, password reset) through Resend SMTP at `smtp.resend.com:587` with STARTTLS. Host, port, security mode and timeout are in `users-config`. `ExternalSecret/users-email` reads enabled, username, password, sender and public web host from OpenBao `threshold/users/email`; the users Deployment consumes that Secret through optional `envFrom`. ESO synchronizes in Argo's wave -1 before the users rollout. With no Secret, SMTP remains off by default; after provisioning, real register/verify/reset delivery still requires a maintainer smoke.

## Public Tunnel

Cloudflare HTTPS → `perlimen-puter` → `http://127.0.0.1:23300` serves `perlimen.com`. The NUC runs a digest-pinned, non-root `cloudflared` container under systemd on the host network. It receives only the encrypted BWS connector credential through a runtime file. The web BFF trusts one proxy hop. Neither the API, PostgreSQL, connector metrics nor the synthetic development stack is published.

The inactive cluster connector (`threshold-cloudflared`) uses the same tunnel but a different network and OpenBao/ESO. Do not mix the two. The existing webhook-only route still needs its cluster origin; it is unavailable while k3s is off. The host monolith has no cluster SMTP credentials or CNPG backup coverage. See [the activation and verification runbook](runbooks/cloudflare-tunnel.md).

## Private DNS And TLS

- The host's NetBird packet-mark range must not overlap kube-router or kube-proxy bits. The native `NB_FWMARK_BASE` override and live egress verification are described in [the host runbook](runbooks/netbird-kubernetes-fwmark.md); default NetBird routed-pod marks can bypass NetworkPolicy egress rules.
- AdGuard Home on the host serves `.internal` rewrites (`threshold.internal`, `argocd.internal`, `grafana.internal`, `authentik.internal`, `openbao.internal`, `woodpecker.internal`). `.local` is avoided because of mDNS. Clients must use AdGuard as their resolver.
- HTTP for Grafana, AdGuard, Woodpecker, auth-gateway and Perlimen redirects to HTTPS. The legacy Perlimen IP entry redirects to its canonical HTTPS hostname. Woodpecker OAuth clients must allow `https://woodpecker.internal/authorize`; this does not expose the LAN service publicly.
- cert-manager holds a private ECDSA root CA (`threshold-internal-ca`) and issues leaf certificates for the `.internal` hosts. Only the public root certificate is installed on clients. If the CA secret is lost, the root rotates and every client needs the new root.

## Product Rules That Shape The Architecture

- Anonymous access covers landing, auth, reset, verify and privacy routes plus direct event, user profile and Page detail pages. Feed, `/app/*`, the event catalog, groups, post permalinks and prototypes need a session.
- The chronological stream is called **Feed**. No ranking.
- Event location modes in use are `public_location` and `tba`. `secret_location` exists in the model but create/update rejects it until the encrypted-reveal work lands.
- Cursor helpers stay local to `social` and `events`: `events` uses URL-safe base64 timestamp cursors, `social` uses `created_at|id` cursors. They are different enough that a shared helper in `libs/py` would not help.

## Web Design System

- Tokens live in `apps/web/src/app/globals.css`: the dark palette, `rounded-control`/`rounded-surface` corners, `ease-out-expo`/`ease-press` easing and the `animate-rise` entrance. The global reduced-motion rule collapses every CSS animation and transition.
- `Button`/`ButtonLink` keep the square mono `md` size for existing routes; `size="lg"` is the modern rounded control. Surfaces move to the modern shape route by route.
- Form primitives live in `components/ui/field.tsx` (`inputClass`, `Field`, `FormAlert`, `Spinner`). Login, register, reset, verify and onboarding share the server `AuthShell` frame; the auth password input (hold-to-reveal plus strength meter) is `components/auth/password-field.tsx`. Onboarding step gating lives in `lib/onboarding/steps.ts`.
- The app shell uses `PageHeader`, `EmptyState` (`tone="error"` for load failures, orange) and `Card` (rounded, filled) from `components/ui`. Load and request failures are orange; red stays for destructive actions. Do not put entry animations on wrappers that contain overlays: a filling animation creates a stacking context that traps modals and dropdowns beneath the nav.
- Organizer, guestlist and door views name people with `personName` (`lib/events/access.ts`): username first, without `@`. Follow and guestlist states use acid; protection uses full contrast plus a padlock, never violet or cyan.
- Person and Page profiles share `components/profile/profile-blocks.tsx`. Settings keeps one explicit-save form per section, and the destructive account zone sits last, in red, behind an open step and a typed `DELETE`. `app/not-found.tsx` and `app/error.tsx` (using `retry`) are the shared fallback screens; the favicon is `app/icon.svg`. Avatar cropping uses a viewport-bounded canvas in a native modal dialog for focus containment; Page creation uses native submit handling so failed requests retain entered fields.
- Only the landing hero uses three.js. `components/landing/hero-visual.tsx` renders a CSS ring fallback on the server; `hero-lifecycle.ts` skips the scene chunk under reduced motion, runs the loop only while visible and on screen, and falls back on missing WebGL, chunk failure or context loss. Other motion is CSS (`animation-timeline: view()` where supported).

## Deployment

Application pushes to `main` publish images automatically and promote their digests into `infra/` through an auto-merging pull request; Argo CD syncs after the merge. Database migrations run as Argo CD `Sync` hook Jobs. See `docs/release-and-deploy.md`.

The opt-in [Lite timer](runbooks/perlimen-lite.md#automatic-lite-deployment-dedicated-nuc-account)
is separate from Argo CD. A trusted user service trials the CI-green `main` tip in an independent
checkout and a private runtime network namespace. Only Web, API and PostgreSQL are forwarded to
host loopback. After readiness, promotion rechecks the same CI proof, then remote `main`;
recovery keeps the same private synthetic store.
