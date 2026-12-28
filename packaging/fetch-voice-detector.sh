#!/bin/bash
# fetch-voice-detector.sh DEST [CACHE]
# Puts the voice detector's model (Silero VAD) at DEST, checked against its
# pinned SHA256: it isn't kept in git, so the AppImage build (and the .deb and
# .rpm made from it) and CI download it. The address and checksum are the ones
# audio/voice_detector.py downloads on a source install's first start, read
# from that file. CACHE, when given, keeps the download between builds.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=packaging/pinned-download.sh
source "$PROJECT_DIR/packaging/pinned-download.sh"

dest="$1"
cache="${2:-}"
# Read from the file, not imported: importing the module needs numpy and onnxruntime.
read -r url sha < <(python3 - "$PROJECT_DIR/src/tuxtalk/audio/voice_detector.py" <<'PY'
import ast, sys
tree = ast.parse(open(sys.argv[1]).read())
names = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
         if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
         and node.targets[0].id in ("MODEL_URL", "MODEL_SHA256")}
print(names["MODEL_URL"], names["MODEL_SHA256"])
PY
)
mkdir -p "$(dirname "$dest")"
tmp=$(mktemp -d)
part=$(mktemp "$dest.part.XXXXXXXX")
trap 'rm -rf "$tmp" "$part"' EXIT
# Checked before it's put at DEST: a broken download left there would be
# taken for the model, and the first start downloads it only when missing.
pinned_download "$url" "$sha" "${cache:-$tmp/silero_vad.onnx}" "$part"
chmod 644 "$part"
mv "$part" "$dest"
