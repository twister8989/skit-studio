#!/bin/sh
# Builds the browser studio. Needs blood 0.0.20, clang 20 and, if present, wasm-opt.
set -e
cd "$(dirname "$0")/.."
blood build skitweb.skit_root --emit cdylib --target wasm32-unknown-unknown --opt ${OPT:-3} -o web/skit.wasm
if [ -n "$WASM_OPT" ]; then "$WASM_OPT" -O3 --all-features web/skit.wasm -o web/skit.wasm; fi
# Keep file:// support without shipping raw Wasm and a half-megabyte starter scene.
python3 - > web/engine.js <<'PYTHON'
import base64, gzip
from pathlib import Path

def pack(path):
    return base64.b64encode(gzip.compress(Path(path).read_bytes(), mtime=0)).decode('ascii')

print('// Built by build.sh from core/ and web/exports.blood. Do not edit.')
print('window.SKIT_WASM="' + pack('web/skit.wasm') + '";')
if Path('web/start.skit').exists():
    print('window.SKIT_START={gzip:"' + pack('web/start.skit') + '"};')
PYTHON
ls -la web/skit.wasm web/engine.js
