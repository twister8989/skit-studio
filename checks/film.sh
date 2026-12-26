#!/bin/sh
# checks/film.sh SCENE.skit OUT.mp4   films a scene through its first camera. Needs web/build.sh to have run,
# ffmpeg, and python with playwright.
H=$(cd "$(dirname "$0")/.." && pwd); D=$(mktemp -d); cp "$H/web/index.html" "$H/web/studio.js" "$D/"
python3 - "$1" "$D" "$H" <<'P'
import sys,json
s=open(sys.argv[3]+'/web/engine.js').read(); i=s.index('window.SKIT_START=')
open(sys.argv[2]+'/engine.js','w').write(s[:i]+'window.SKIT_START='+json.dumps(open(sys.argv[1]).read())+';\n')
P
python3 "$H/checks/film.py" "$2" "file://$D/index.html"
