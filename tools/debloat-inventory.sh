#!/usr/bin/env bash
# Read-only debloat dependency inventory. Lists every APK under the given extracted partition
# roots with the facts that decide whether removing it is safe. It removes nothing.
#
#   tools/debloat-inventory.sh AAPT2 OUT.tsv LABEL=ROOT...   (e.g. system=extract/system product=extract/product)
#
# Columns: package, path, size_kb, partition, privileged, persistent, sharedUserId,
# uses-library (required), references (other files that name the package: permission
# allowlists, sysconfig, default-permissions, init and other XML/RC configuration).
# A reference does not prove a hard dependency, and no reference does not prove it is safe.
set -euo pipefail
aapt2=${1:?aapt2}; out=${2:?out.tsv}; shift 2
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
# Configuration files where a package name is a meaningful reference, indexed as
# "label/relative-path<TAB>quoted dotted name" so each package lookup is one awk pass.
for spec in "$@"; do
    label=${spec%%=*} r=${spec#*=}
    (cd "$r" && find . \( -path '*/etc/*' -o -path '*/overlay/*' \) -type f \
        \( -name '*.xml' -o -name '*.rc' -o -name '*.conf' -o -name '*.txt' \) -print0 2>/dev/null |
        xargs -0 -r grep -oHE '"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+"' 2>/dev/null |
        sed -E "s|^\./|$label/|; s/:\"(.*)\"\$/\t\1/") || true
done | sort -u > "$tmp/index"
printf 'package\tpath\tsize_kb\tpartition\tprivileged\tpersistent\tsharedUserId\tuses_library\treferences\n' > "$out"
for spec in "$@"; do
    part=${spec%%=*} r=${spec#*=}
    find "$r" \( -path '*/app/*' -o -path '*/priv-app/*' \) -name '*.apk' -type f | sort | while read -r apk; do
        "$aapt2" dump xmltree --file AndroidManifest.xml "$apk" > "$tmp/m" 2>/dev/null || continue
        pkg=$(grep -m1 -oP 'A: package="\K[^"]+' "$tmp/m") || continue
        suid=$(grep -m1 -oP 'sharedUserId\(0x0101000b\)="\K[^"]+' "$tmp/m" || true)
        pers=$(grep -q 'persistent(0x0101000d)=true' "$tmp/m" && echo yes || echo no)
        libs=$(awk '/E: uses-library/{u=1;n="";r="true";next} u&&/A: .*name\(0x01010003\)="/{match($0,/"[^"]+"/);n=substr($0,RSTART+1,RLENGTH-2)} u&&/required\(0x0101028e\)=false/{r="false"} u&&/E: /&&!/uses-library/{if(n!=""&&r=="true")print n;u=0} END{if(u&&n!=""&&r=="true")print n}' "$tmp/m" | sort -u | paste -sd, -)
        priv=$([[ $apk == */priv-app/* ]] && echo yes || echo no)
        refs=$(awk -F'\t' -v p="$pkg" '$2==p{print $1}' "$tmp/index" | grep -v -F "$part$(dirname "${apk#"$r"}")/" | sort -u | head -n 8 | paste -sd, - || true)
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$pkg" "${apk#"$r"}" "$(( $(stat -c %s "$apk") / 1024 ))" "$part" "$priv" "$pers" "$suid" "$libs" "$refs" >> "$out"
    done
done
echo "$(($(wc -l < "$out") - 1)) packages written to $out (nothing removed)"
