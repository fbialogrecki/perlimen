# Perlimen web

Run from `apps/web` with Bun. Keep `bun.lock` as the dependency lockfile.

```sh
bun install --frozen-lockfile
bun run lint
bunx tsc --noEmit
bun test
bun audit
NEXT_TELEMETRY_DISABLED=1 bun run build
```

The build needs no network after installation. It prepares the standalone
server, static assets and public files under `.next/standalone`. Archivo and
IBM Plex Mono are the original Google Fonts WOFF2 subsets, served locally
under the [SIL Open Font Licenses](public/licenses/). The browser requests
the WebP variants directly from the same-origin media proxy so session
cookies and access checks apply without a second image cache.

For local development, copy `.env.example` to `.env.local` and run
`bun run dev --hostname 127.0.0.1`. Open <http://127.0.0.1:3000>. Configure
a disposable loopback API and a matching test token for data-backed pages.
The four service URLs are prefixes of one API. Keep the token server-side.
`NEXTAUTH_URL` must match the browser origin exactly for write requests.

Production uses systemd credentials, HTTPS and secure cookies. Never reuse
production data or secrets in development.
