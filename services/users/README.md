# Perlimen users

The monolith mounts the Users router under `/users`. The same-origin web backend
handles browser cookies and authenticates internal calls. Registration, login,
verification, recovery, profiles, follows, blocks, notifications and Pages belong
to Users. The optional operator gateway checks SSO identities separately.

Account erasure revokes sessions and records a durable job in one transaction.
The worker resumes at the last committed stage across restarts. Social, Events
and Media use their own sessions before Users erases local data.

Run `uv run --frozen pytest services/users` from the repository root.
