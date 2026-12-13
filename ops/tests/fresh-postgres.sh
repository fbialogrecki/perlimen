#!/usr/bin/env bash
# Run the opt-in migration and API test against one disposable local database.
set +x
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")/../.."

case ${1:-podman} in
    podman) engine=(podman --remote=false); options=(--image-volume=ignore --http-proxy=false) ;;
    docker) engine=(docker --host unix:///var/run/docker.sock); options=() ;;
    *) echo "Usage: $0 [podman|docker]" >&2; exit 2 ;;
esac

# Keep host database settings, application secrets and pytest overrides out of this run.
while IFS= read -r name; do
    case $name in
        HOME|USER|PATH|LANG|XDG_RUNTIME_DIR|DBUS_SESSION_BUS_ADDRESS|UV_CACHE_DIR|UV_PYTHON_INSTALL_DIR) ;;
        *) unset "$name" ;;
    esac
done < <(compgen -e)

POSTGRES_PASSWORD=$(openssl rand -hex 32)
export POSTGRES_PASSWORD
id=$("${engine[@]}" run --detach --rm "${options[@]}" --log-driver=none \
    --tmpfs /var/lib/postgresql/data:rw,size=256m --publish 127.0.0.1::5432 \
    --env POSTGRES_DB=perlimen_lite --env POSTGRES_USER=lite_bootstrap \
    --env POSTGRES_PASSWORD --env POSTGRES_HOST_AUTH_METHOD=scram-sha-256 \
    docker.io/library/postgres:17-alpine)
[[ $id =~ ^[0-9a-f]{64}$ ]] || { echo "Invalid container ID" >&2; exit 1; }
trap '"${engine[@]}" stop -t 5 "$id" >/dev/null' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
address=$("${engine[@]}" port "$id" 5432/tcp)
[[ $address =~ ^127\.0\.0\.1:[0-9]+$ ]] || { echo "Expected loopback only" >&2; exit 1; }

deadline=$((SECONDS + 60))
until "${engine[@]}" exec "$id" pg_isready -q -t 2 -h 127.0.0.1 -U lite_bootstrap -d perlimen_lite; do
    (( SECONDS < deadline )) || { echo "PostgreSQL readiness timeout" >&2; exit 1; }
    sleep 1
done

export PERLIMEN_LITE_DATABASE_URL="postgresql://$address/perlimen_lite"
export PERLIMEN_LITE_BOOTSTRAP_PASSWORD="$POSTGRES_PASSWORD"
unset POSTGRES_PASSWORD
for role in {USERS,SOCIAL,EVENTS,MEDIA}_{RUNTIME,MIGRATION}; do
    password=$(openssl rand -hex 32)
    export "PERLIMEN_LITE_${role}_PASSWORD=$password"
done
export PERLIMEN_LITE_TEST_FRESH_POSTGRES=1
uv run --frozen --no-env-file python -m pytest perlimen_lite/tests/test_postgres.py
