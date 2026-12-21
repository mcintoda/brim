#!/usr/bin/env bash
# Build one unit's firmware, and refuse to hand over the wrong one.
#   ./build.sh parent|child [pattern] [idf.py targets, e.g. flash monitor]
# The pair secret lives in sdkconfig.pair (made on first use, not in git) and is the same for both units.
set -euo pipefail
cd "$(dirname "$0")"
role=${1:-}; shift || true
case $role in parent) swell=90;; child) swell=65;; *) echo "usage: ./build.sh parent|child [pattern] [flash monitor]"; exit 2;; esac
command -v idf.py >/dev/null || { echo "load ESP-IDF first:  . ~/esp/esp-idf/export.sh"; exit 2; }
if [ ! -f sdkconfig.pair ]; then
    printf 'CONFIG_SQZ_PAIR_SECRET="%s"\n' "$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')" > sdkconfig.pair
    echo "made sdkconfig.pair: use this same file for both units"
fi
defs="sdkconfig.defaults;sdkconfig.$role;sdkconfig.pair"; dir=build-$role
if [ "${1:-}" = pattern ]; then defs="$defs;sdkconfig.pattern"; dir=build-$role-pattern; shift; fi
# Each build has its own sdkconfig, made fresh: a leftover one would silently win over the role file
mkdir -p "$dir"; rm -f "$dir/sdkconfig"
idf.py -B "$dir" -D SDKCONFIG="$dir/sdkconfig" -D IDF_TARGET=esp32c3 -D "SDKCONFIG_DEFAULTS=$defs" build
R=$(echo "$role" | tr a-z A-Z)
grep -q "^CONFIG_SQZ_ROLE_$R=y" "$dir/sdkconfig" && grep -q "^CONFIG_SQZ_SWELL_DEG=$swell$" "$dir/sdkconfig" &&
    grep -qF "$(cat sdkconfig.pair)" "$dir/sdkconfig" ||
    { echo "STOP: $dir is not a correct $role build"; exit 1; }
echo "OK: $role unit, $swell deg of squeeze, pair secret from sdkconfig.pair"
[ $# -eq 0 ] || idf.py -B "$dir" -D SDKCONFIG="$dir/sdkconfig" "$@"
