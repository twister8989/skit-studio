#!/bin/sh
# Build only the optional Vulkan plugin. Keep the Blood build SDK-independent.
set -eu
if [ "$#" -gt 1 ]; then echo "usage: $0 [path/to/libskit_vk.so]" >&2; exit 2; fi
output=${1:-./libskit_vk.so}
src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
temp=$(mktemp -d "$(dirname -- "$output")/.skit-vulkan.XXXXXX")
trap 'rm -f "$temp/intersect.h" "$temp/plugin.so"; rmdir "$temp"' EXIT
"${GLSLANG:-glslangValidator}" -V --target-env vulkan1.2 --vn skit_intersection_spv \
    "$src/intersect.comp" -o "$temp/intersect.h"
# Standard environment overrides allow builds against a local Vulkan SDK.
# shellcheck disable=SC2086
"${CC:-cc}" -std=c11 -O3 -fPIC -Wall -Wextra -Werror ${CPPFLAGS:-} ${CFLAGS:-} \
    -I"$temp" -shared "$src/trace.c" ${LDFLAGS:-} -Wl,-z,defs -lvulkan -o "$temp/plugin.so"
mv -f "$temp/plugin.so" "$output"
