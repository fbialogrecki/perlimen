# Perlimen architecture

## Request path

```text
perlimen.com → Cloudflare Tunnel → Next.js / BFF 127.0.0.1:23300
                                      ↓
                               FastAPI 127.0.0.1:23800
                               ├─ users, social, events, media
                               ├─ PostgreSQL 127.0.0.1:25432
                               └─ private media directory
```

One NUC runs the public web, API, database and tunnel under systemd. The database and connector use pinned or locally provisioned Podman images. Only the web origin is public. The [connector](runbooks/cloudflare-tunnel.md) terminates the tunnel on the host. The BFF checks origins, handles secure session cookies, adds the internal token and forwards the authenticated identity. Each domain authorizes its own resource access.

The [backend](backend.md) composes four FastAPI routers in one process. Domain calls open the owner's session, never a cross-domain join. Each schema has an independent migration ledger and separate migration and runtime roles. Readiness checks those ledgers and the private media directory. See the [product specification](../PROJECT_SPECIFICATION.md) for ownership, endpoints, visibility and erasure.

## Operations

- [Production credentials](runbooks/public-credentials.md) originate in the dedicated Bitwarden Secrets Manager project. Each unit receives only its own host+TPM2 credentials. Runtime processes have no vault access.
- [Backups](runbooks/backup-restore.md) pair database and media snapshots. Recovery requires both and a matching release.
- [Release and rollback](release-and-deploy.md) use the immutable source revision. Verify migrations, readiness and external behavior separately.
- [Development](runbooks/development.md) uses isolated test data on loopback. The monolith keeps its historical [runtime identifiers](rebranding.md). No cluster, message broker, remote object storage or synthetic pull timer is required.

## Web rendering

The server loads the full locale. Client components receive only the messages for
their shell or form via `apps/web/src/i18n/client-catalog.ts`. Check both locales
and the nearest provider when adding a client translation. The standalone release
serves local WOFF2 fonts and directly requests authorized WebP derivatives from the
BFF. Media processing stays in the backend.

## Web Design System

- Tokens live in `apps/web/src/app/globals.css`: the dark palette, `rounded-control`/`rounded-surface` corners, `ease-out-expo`/`ease-press` easing and the `animate-rise` entrance. The global reduced-motion rule collapses every CSS animation and transition.
- `Button`/`ButtonLink` keep the square mono `md` size for existing routes; `size="lg"` is the modern rounded control. Surfaces move to the modern shape route by route.
- Form primitives live in `components/ui/field.tsx` (`inputClass`, `Field`, `FormAlert`, `Spinner`). Login, register, reset, verify and onboarding share the server `AuthShell` frame; the auth password input (hold-to-reveal plus strength meter) is `components/auth/password-field.tsx`. Onboarding step gating lives in `lib/onboarding/steps.ts`.
- The app shell uses `PageHeader`, `EmptyState` (`tone="error"` for load failures, orange) and `Card` (rounded, filled) from `components/ui`. Load and request failures are orange; red stays for destructive actions. Do not put entry animations on wrappers that contain overlays: a filling animation creates a stacking context that traps modals and dropdowns beneath the nav.
- Organizer, guestlist and door views name people with `personName` (`lib/events/access.ts`): username first, without `@`. Follow and guestlist states use acid; protection uses full contrast plus a padlock, never violet or cyan.
- Person and Page profiles share `components/profile/profile-blocks.tsx`. Settings keeps one explicit-save form per section, and the destructive account zone sits last, in red, behind an open step and a typed `DELETE`. `app/not-found.tsx` and `app/error.tsx` (using `retry`) are the shared fallback screens; the favicon is `app/icon.svg`. Avatar cropping uses a viewport-bounded canvas in a native modal dialog for focus containment; Page creation uses native submit handling so failed requests retain entered fields.
- Only the landing hero uses three.js. `components/landing/hero-visual.tsx` renders a CSS ring fallback on the server; `hero-lifecycle.ts` skips the scene chunk under reduced motion, runs the loop only while visible and on screen, and falls back on missing WebGL, chunk failure or context loss. Other motion is CSS (`animation-timeline: view()` where supported).
