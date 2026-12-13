# Perlimen social

The monolith mounts groups, posts, comments, reactions and feed under `/social`.
The web backend supplies `X-Threshold-Internal-Token` on all requests and trusted
identity headers on authenticated requests. Browser input cannot set author
snapshot fields.

The in-process adapter resolves follows, blocks and mention recipients through
their owning modules. Users holds the authoritative block registry.
