#!/bin/sh
# Usage: sh photo/build-guide.sh /path/to/openpgl/install/prefix
set -eu
prefix=${1:?specify an Open PGL 0.7.1 prefix}
lib="$prefix/lib"
if [ ! -e "$lib/libopenpgl.so" ]; then lib="$prefix/lib64"; fi
"${CXX:-c++}" -O3 -std=c++17 -shared -fPIC -I"$prefix/include" \
    "$(dirname "$0")/openpgl.cpp" -L"$lib" -Wl,-rpath,'$ORIGIN' -lopenpgl \
    -o "$lib/libskit-openpgl.so"
