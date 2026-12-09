#!/bin/bash
# Installs the Fika headless start script on the 7900XTX and creates the fika_headless container.
#
# Usage: HEADLESS_PROFILE_ID=<24-hex id> headless/install.sh
#   HEADLESS_PROFILE_ID  The headless profile id: the key under headless.profiles.aliases in
#                        fika.jsonc. It works like a password on the SPT server, so it is not in git.
#   GAME_DIR             Headless EFT + SPT client files (default /mnt/fast_models/spt-headless).
#   SETUP_DIR            Where start-gpu.sh lives on the host (default /mnt/fast_models/spt-headless-setup).
#
# If the container already exists this only rewrites start-gpu.sh. Restart the container to use it,
# but not while a raid is running on the headless: docker restart fika_headless
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
: "${HEADLESS_PROFILE_ID:?set HEADLESS_PROFILE_ID to the headless profile id (see fika.jsonc headless.profiles.aliases)}"
[[ $HEADLESS_PROFILE_ID =~ ^[0-9a-f]{24}$ ]] || { echo "HEADLESS_PROFILE_ID must be 24 hex characters" >&2; exit 2; }
GAME_DIR=${GAME_DIR:-/mnt/fast_models/spt-headless}
SETUP_DIR=${SETUP_DIR:-/mnt/fast_models/spt-headless-setup}
# Pinned: :latest may change under us. This is the image the setup was tested with.
IMAGE=ghcr.io/zhliau/fika-headless-docker@sha256:0c19f45b081d725902395c07e946457e6e45e5266fd587057b9cceac58f7974b

# Things EFT needs that are not in the client install. See REBUILD.md.
[ -f "$GAME_DIR/EscapeFromTarkov.exe" ] || echo "warning: no EscapeFromTarkov.exe in $GAME_DIR" >&2
[ -f "$GAME_DIR/NLog/NLog.config" ] || echo "warning: $GAME_DIR/NLog/NLog.config is missing, so EFT writes no Logs/" >&2
[ -d "$GAME_DIR/SPT_Runtime/user/mods" ] || echo "warning: no server mod bundles under $GAME_DIR/SPT_Runtime/user/mods" >&2

mkdir -p "$SETUP_DIR"
script=$(sed "s/__HEADLESS_PROFILE_ID__/$HEADLESS_PROFILE_ID/" "$here/start-gpu.sh")
# Write in place: the container bind-mounts this single file, and a new inode would not be seen.
printf '%s\n' "$script" > "$SETUP_DIR/start-gpu.sh"
chmod 755 "$SETUP_DIR/start-gpu.sh"
echo "wrote $SETUP_DIR/start-gpu.sh"

if docker container inspect fika_headless >/dev/null 2>&1; then
    echo "container fika_headless already exists; to apply: docker restart fika_headless"
    exit 0
fi

docker run -d --name fika_headless \
    --network host --ipc host \
    --device /dev/dri:/dev/dri \
    --security-opt label=disable \
    --restart unless-stopped \
    -v "$GAME_DIR:/opt/tarkov" \
    -v "$SETUP_DIR/start-gpu.sh:/start-gpu.sh:ro" \
    --entrypoint /start-gpu.sh \
    "$IMAGE"
echo "started fika_headless; it shows up in /fika/headless/available after about 1.5 minutes"
