#!/usr/bin/env bash
# Build the separate DeathUI 9 Wi-Fi test overlays and their root-manager modules.
#
#   tools/build-wifi-overlays.sh OUTDIR [--overlayable-apk ServiceWifiResources.apk]
#
# Needs aapt2, zipalign and apksigner (BUILD_TOOLS or ANDROID_HOME/build-tools; AAPT2 may
# override aapt2), an android.jar (ANDROID_JAR or ANDROID_HOME/platforms), keytool and zip.
# Nothing here touches system.img: every output is a separate test component.
set -euo pipefail

out=${1:?usage: build-wifi-overlays.sh OUTDIR [--overlayable-apk ServiceWifiResources.apk]}
shift
overlayable_apk=
while [[ $# -gt 0 ]]; do
    case $1 in
        --overlayable-apk) overlayable_apk=${2:?missing APK}; shift 2 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

root=$(cd "$(dirname "$0")/.." && pwd)
bt=${BUILD_TOOLS:-$(find "${ANDROID_HOME:?set BUILD_TOOLS or ANDROID_HOME}/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)}
jar=${ANDROID_JAR:-$(find "$ANDROID_HOME/platforms" -maxdepth 2 -name android.jar | sort -V | tail -1)}
aapt2=${AAPT2:-$bt/aapt2}
for tool in "$aapt2" "$bt/zipalign" "$bt/apksigner"; do test -x "$tool" || { echo "missing $tool" >&2; exit 1; }; done
test -f "$jar"
command -v keytool >/dev/null && command -v zip >/dev/null

mkdir -p "$out"
out=$(cd "$out" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Overlayable reference. The committed list is derived from the donor ServiceWifiResources.apk;
# when that APK is available, regenerate the list and require it to be identical.
list="$root/inputs/wifi-overlayable/WifiCustomization.txt"
grep -v '^#' "$list" > "$work/overlayable.txt"
if [[ -n $overlayable_apk ]]; then
    grep -q "$(sha256sum "$overlayable_apk" | cut -d' ' -f1)" "$list" || { echo "overlayable APK hash differs from the committed source" >&2; exit 1; }
    "$aapt2" dump overlayable "$overlayable_apk" | cmp - "$work/overlayable.txt"
    echo "Committed overlayable list matches $overlayable_apk"
fi
awk '/^name=/{o=($0 ~ /"WifiCustomization"/)} o' "$work/overlayable.txt" > "$work/wc.txt"
# Static RROs placed under /product/overlay satisfy the "product" policy by location.
grep -Eq 'policies="([a-z_]+\|)*product(\|[a-z_]+)*"' "$work/wc.txt"

# One throwaway CI test key per build. Product-partition static RROs need no platform or
# target signature for a "product" overlayable policy.
keytool -genkeypair -storetype PKCS12 -keystore "$work/overlay.p12" -storepass changeit \
    -alias tester -keyalg RSA -keysize 2048 -validity 14 -dname "CN=DeathUI Wi-Fi Component Test" >/dev/null 2>&1

build_rro() {  # name source-dir package key value [static|dynamic]
    local name=$1 src=$2 pkg=$3 key=$4 value=$5 kind=${6:-static} w="$work/$1"
    mkdir -p "$w"
    "$aapt2" compile --dir "$src/res" -o "$w/compiled.zip"
    "$aapt2" link -I "$jar" --manifest "$src/AndroidManifest.xml" \
        --min-sdk-version 35 --target-sdk-version 35 -o "$w/unsigned.apk" "$w/compiled.zip"
    "$bt/zipalign" -p 4 "$w/unsigned.apk" "$w/aligned.apk"
    "$bt/apksigner" sign --ks "$work/overlay.p12" --ks-pass pass:changeit --out "$out/$name.apk" "$w/aligned.apk"
    rm -f "$out/$name.apk.idsig"
    "$bt/apksigner" verify "$out/$name.apk"
    "$aapt2" dump resources "$out/$name.apk" > "$out/$name.resources.txt"
    "$aapt2" dump xmltree --file AndroidManifest.xml "$out/$name.apk" > "$out/$name.manifest.txt"
    grep -Eo '^ +resource 0x[0-9a-f]+ [a-z]+/[A-Za-z0-9_]+' "$out/$name.resources.txt" | awk '{print $3}' | sort > "$w/keys"
    # Exactly one resource, with the intended value, overlayable in WifiCustomization.
    [[ $(cat "$w/keys") == "$key" ]] || { echo "$name: unexpected resources: $(tr '\n' ' ' < "$w/keys")" >&2; exit 1; }
    grep -A1 -E "^ +resource 0x[0-9a-f]+ $key\$" "$out/$name.resources.txt" | tail -1 | grep -Eq "\) $value\$"
    grep -qx "    $key" "$work/wc.txt" || { echo "$name: $key is not in WifiCustomization" >&2; exit 1; }
    grep -q "package=\"$pkg\"" "$out/$name.manifest.txt"
    grep -q 'targetPackage(0x01010021)="com.android.wifi.resources"' "$out/$name.manifest.txt"
    grep -q 'targetName(0x0101044d)="WifiCustomization"' "$out/$name.manifest.txt"
    if [[ $kind == static ]]; then
        grep -q 'isStatic(0x0101055a)=true' "$out/$name.manifest.txt"
        grep -q 'priority(0x0101001c)=100' "$out/$name.manifest.txt"
    else
        # Non-static: ships disabled and mutable, enabled only on request.
        if grep -Eq 'isStatic\(0x0101055a\)|priority\(0x0101001c\)' "$out/$name.manifest.txt"; then
            echo "$name: a fallback overlay must be non-static" >&2; exit 1
        fi
    fi
}

build_rro DeathUIWifiBandA55 "$root/inputs/wifi-band-a55" \
    com.deathui.a55.wifi.band.resources bool/config_wifi5ghzSupport true
build_rro DeathUIWifiWificondA55 "$root/inputs/wifi-wificond-only" \
    com.deathui.a55.wifi.wificond.resources bool/config_wificondMigrationEnabled false
# System image fallback (installed under /system/system_ext/overlay, disabled by default).
build_rro DeathUIWifiWificondFallbackA55 "$root/inputs/wifi-wificond-fallback" \
    com.deathui.a55.wifi.wificond.fallback.resources bool/config_wificondMigrationEnabled false dynamic

# Coexistence: the two overlays define no common resource, so their relative order cannot
# change either value.
[[ -z $(comm -12 "$work/DeathUIWifiBandA55/keys" "$work/DeathUIWifiWificondA55/keys") ]]
[[ -z $(comm -12 "$work/DeathUIWifiBandA55/keys" "$work/DeathUIWifiWificondFallbackA55/keys") ]]

# Root-manager modules (Magisk; KernelSU and APatch with a mount metamodule). One module id for
# every variant: installing one replaces the previous one, removal restores the stock overlay set.
make_module() {  # variant apk-name...
    local variant=$1 m="$work/module-$1" name
    shift
    mkdir -p "$m/META-INF/com/google/android"
    cp "$root/tools/wifi-overlay-module/update-binary" "$m/META-INF/com/google/android/update-binary"
    echo '#MAGISK' > "$m/META-INF/com/google/android/updater-script"
    cp "$root/tools/wifi-overlay-module/customize.sh" "$m/customize.sh"
    for name in "$@"; do
        mkdir -p "$m/system/product/overlay/$name"
        cp "$out/$name.apk" "$m/system/product/overlay/$name/$name.apk"
    done
    cat > "$m/module.prop" <<PROP
id=deathui_wifi_overlay_test
name=DeathUI 9 A55 Wi-Fi overlay test ($variant)
version=1-$variant
versionCode=1
author=DeathUI
description=Test only. Adds $* under /product/overlay. Requires the stock A556EXXSABYI4 vendor. Remove and reboot to restore.
PROP
    (cd "$m" && find . -exec touch -h -d '2026-01-01 00:00:00' {} + && zip -qrX "$out/deathui-wifi-overlay-$variant.zip" META-INF module.prop customize.sh system)
    unzip -Z1 "$out/deathui-wifi-overlay-$variant.zip" | sort > "$out/deathui-wifi-overlay-$variant.files.txt"
}
make_module band DeathUIWifiBandA55
make_module wificond DeathUIWifiWificondA55
make_module band-wificond DeathUIWifiBandA55 DeathUIWifiWificondA55
cp "$root/tools/wifi-overlay-test.sh" "$out/"

(cd "$out" && sha256sum DeathUIWifiBandA55.apk DeathUIWifiWificondA55.apk DeathUIWifiWificondFallbackA55.apk deathui-wifi-overlay-band.zip \
    deathui-wifi-overlay-wificond.zip deathui-wifi-overlay-band-wificond.zip wifi-overlay-test.sh > COMPONENTS.sha256 && cat COMPONENTS.sha256)
