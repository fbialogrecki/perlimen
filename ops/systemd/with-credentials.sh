#!/usr/bin/bash
# The unit selects the only credentials its process may receive.
set -eu
for file in "${CREDENTIALS_DIRECTORY:?}"/*; do
    [[ -s $file ]] || exit 1
    export "${file##*/}=$(<"$file")"
done
exec "$@"
