#!/system/bin/sh
# Read-only diagnostics. Run from Termux with root. No log buffers are cleared.
set -u
# Usage: validate-byi4-on-device.sh [--full-system-hash] [output-dir]
# --full-system-hash additionally reads the tester's system image size from the active
# system partition (about 6.6 GB). It is off by default.
full_hash=false
if [ "${1:-}" = "--full-system-hash" ]; then
    full_hash=true
    shift
fi
out="${1:-/sdcard/Download/deathui9-validation-$(date +%Y%m%d-%H%M%S)}"
# Expected hashes: SYSTEM-FILES.sha256, SHA256SUMS and SYSTEM-IMAGE.size from the same tester
# artifact when they sit next to this script; otherwise the built-in values of the 72ddead tester.
here=$(cd "$(dirname "$0")" && pwd)
expected_files=
[ -f "$here/SYSTEM-FILES.sha256" ] && expected_files="$here/SYSTEM-FILES.sha256"
mkdir -p "$out" || exit 1
if [ "$(id -u)" != 0 ]; then
    echo "Run this script with su" >&2
    exit 1
fi
capture() {
    name="$1"; shift
    "$@" > "$out/$name.txt" 2>&1
}
capture build sh -c 'getprop ro.build.fingerprint; getprop ro.build.version.incremental; getprop ro.vendor.build.fingerprint; getprop ro.boot.slot_suffix; getenforce; uptime; sha256sum /system/cameradata/camera-feature.xml /system/framework/framework.jar /system/etc/floating_feature.xml /system/etc/vintf/manifest.xml'
# Build identity. Expected values come from the artifact's SYSTEM-FILES.sha256, else the 72ddead tester.
# A difference needs review: another build, a pending Virtual A/B snapshot or merge, or a
# modified file can all cause it. It is not by itself proof of a wrong build.
identity() {
    slot=$(getprop ro.boot.slot_suffix)
    echo "slot=$slot dynamic_partitions=$(getprop ro.boot.dynamic_partitions) virtual_ab=$(getprop ro.virtual_ab.enabled) vab_compression=$(getprop ro.virtual_ab.compression.enabled)"
    echo "product: $(getprop ro.product.build.fingerprint)"
    echo "system_ext: $(getprop ro.system_ext.build.fingerprint)"
    echo "vendor: $(getprop ro.vendor.build.fingerprint)"
    echo "== mounts"; grep -E ' (/|/system|/product|/system_ext|/vendor|/odm) ' /proc/mounts
    echo "== mapper"; ls -l /dev/block/mapper 2>&1
    if command -v dmctl >/dev/null 2>&1; then
        dmctl list devices 2>&1
        dmctl table "system$slot" 2>&1
    fi
    echo "== snapshots"
    if [ -e /metadata/ota/snapshot-boot ]; then echo "snapshot-boot marker present"; else echo "no snapshot-boot marker"; fi
    command -v snapshotctl >/dev/null 2>&1 && snapshotctl dump 2>&1 | head -n 60
    echo "== tester file hashes (${expected_files:-built-in 72ddead values})"
    expected_list | while read -r want path; do
        got=$(sha256sum "$path" 2>/dev/null | cut -d' ' -f1)
        if [ "$got" = "$want" ]; then echo "MATCH $path"; else echo "DIFFERS (needs review) $path got=${got:-unreadable}"; fi
    done
}
expected_list() {
    if [ -n "$expected_files" ]; then
        sed -n 's/^\([0-9a-f]\{64\}\)  *\(\/.*\)$/\1 \2/p' "$expected_files"
    else
        cat <<'EOF'
351f6529a18ab2373378acf784678bdc6731e24da9644254767c9d9ee8c5c92d /system/cameradata/camera-feature.xml
47e0c9c6b84bf0c035700957b0fa0a276f678e51e7e2893dfa391c7682b347a0 /system/framework/framework.jar
b1f48d731f297eecc5c8edb2c39369b768b7e5f6ad0c3261c68deb5f3405de6c /system/etc/floating_feature.xml
f67dfd0b429dd158668d7e95b934d05e26c0a07ef1e5d76da309bd336d99b16c /system/etc/vintf/manifest.xml
EOF
    fi
}
capture build-identity identity

full_system_hash() {
    # Default: 6616592384 bytes = 1615379 blocks of 4096, the exact system.img of the 72ddead tester.
    want=5c69ec45fb2cc8df543303f7f39c4a1ea792d9a99aa2f065dc14e9ba510bdc49
    blocks=1615379
    label="72ddead system.img"
    # A tester artifact ships SHA256SUMS (image hash) and SYSTEM-IMAGE.size (exact byte count).
    if [ -f "$here/SHA256SUMS" ] && [ -f "$here/SYSTEM-IMAGE.size" ]; then
        want=$(sed -n 's/^\([0-9a-f]\{64\}\)  *system\.img$/\1/p' "$here/SHA256SUMS")
        bytes=$(tr -dc 0-9 < "$here/SYSTEM-IMAGE.size")
        if [ -z "$want" ] || [ -z "$bytes" ] || [ $((bytes % 4096)) -ne 0 ]; then echo "INCONCLUSIVE: unreadable SHA256SUMS or SYSTEM-IMAGE.size next to the script"; return; fi
        blocks=$((bytes / 4096))
        label="artifact system.img"
    fi
    dev=$(readlink -f "/dev/block/mapper/system$(getprop ro.boot.slot_suffix)")
    echo "device: $dev"
    if [ ! -b "$dev" ]; then echo "INCONCLUSIVE: no block device for the active system slot"; return; fi
    size=$(blockdev --getsize64 "$dev" 2>/dev/null)
    echo "device size: ${size:-unknown}"
    echo "expected: $label, $((blocks * 4096)) bytes"
    if [ -z "$size" ] || [ "$size" -lt $((blocks * 4096)) ]; then echo "INCONCLUSIVE: device smaller than the image or size unknown"; return; fi
    got=$(dd if="$dev" bs=4096 count=$blocks 2>"$out/full-system-hash-dd.txt" | sha256sum | cut -d' ' -f1)
    cat "$out/full-system-hash-dd.txt"
    if ! grep -q "^$blocks+0 records in" "$out/full-system-hash-dd.txt"; then echo "INCONCLUSIVE: did not read exactly $blocks blocks"; return; fi
    echo "read $((blocks * 4096)) bytes, sha256=$got"
    if [ "$got" = "$want" ]; then echo "MATCH $label"; else echo "DIFFERS (needs review: other build, snapshot or modification)"; fi
}
if $full_hash; then
    echo "Reading the active system partition for the full hash; this takes a few minutes."
    capture full-system-hash full_system_hash
fi

capture wifi-resources sh -c 'getprop init.svc.wificond; dumpsys wifi | grep -E "Resource Name: |SupportedFeatures=|SupportedChannelListIn|mCountryCodeFromDriver" | sort | uniq -c | sort -rn | head -n 120; cmd overlay list --user 0 | grep -iE "wifi|softap"; cmd overlay lookup --user 0 com.android.wifi.resources com.android.wifi.resources:bool/config_wifi5ghzSupport; cmd overlay lookup --user 0 com.android.wifi.resources com.android.wifi.resources:bool/config_wificondMigrationEnabled'
capture sdhms-process-start sh -c 'date; pidof com.sec.android.sdhms; ps -A -Z | grep -F com.sec.android.sdhms'
capture sdhms-exit dumpsys activity exit-info com.sec.android.sdhms
capture thermal dumpsys thermalservice
capture nfc dumpsys nfc
capture nfc-bootclasspath sh -c 'ls -lZ /apex/com.android.nfcservices/javalib/framework-nfc.jar; sha256sum /apex/com.android.nfcservices/javalib/framework-nfc.jar'
capture apex sh -c 'cmd apexservice list --active || dumpsys apexservice'
capture wifi-capabilities sh -c 'cmd wifi status; cmd wifi get-country-code'
capture network-before dumpsys connectivity
capture hotspot-tethering dumpsys tethering
capture bluetooth-offload sh -c 'getprop ro.bluetooth.a2dp_offload.supported; getprop persist.bluetooth.a2dp_offload.disabled'
capture bluetooth-profiles dumpsys bluetooth_manager
capture audio-routing dumpsys media.audio_policy
capture display dumpsys display
capture camera dumpsys media.camera
capture quick-settings settings --user current get secure sysui_qs_tiles
capture health-launcher cmd package resolve-activity --brief --user 0 -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p com.sec.android.app.shealth
capture health-exit dumpsys activity exit-info com.sec.android.app.shealth
capture kg-context sh -c 'getent passwd 5959; ps -A -Z | grep -Ei "knoxguard|kgclient|vendor_kg|kg_app"; service list | grep -Ei "kg30|tlc[.]kg"; lshal 2>/dev/null | grep -Ei "kg30|tlc[.]kg"'
capture vintf sh -c 'if command -v checkvintf >/dev/null; then checkvintf --check-compat; elif command -v vintf >/dev/null; then vintf --check-compat; else echo "No VINTF command found"; fi'
# Sample new events without erasing existing evidence.
echo "Sampling compatibility events for 45 seconds. Reproduce the issue now, or leave the phone idle for a baseline."
since="$(date '+%m-%d %H:%M:%S.000')"
sleep 45
logcat -b main -b system -b crash -v threadtime -d -T "$since" 2>"$out/logcat-errors.txt" |
    grep -Ei 'SDHMS|OverheatComplexType|SiopExpression|ThermalService|NfcOemExtension|NFCEE|CellBroadcast|kg30|tlc[.]kg|avc: denied|CameraService|MediaRecorder|CCodec|SRIB|photoretouching|JPEG|SoftAp|hostapd|Tethering|A2DP|BluetoothAudioHal|NsdPicker|_googlecast[.]_tcp' > "$out/compat-live.txt"
logcat -b main -b system -b radio -v threadtime -d -T "$since" 2>"$out/network-logcat-errors.txt" |
    grep -Ei 'ConnectivityService|NetworkMonitor|DnsResolver|DataNetwork|DcTracker|SoftAp|hostapd|Tethering|UpstreamNetworkMonitor' > "$out/network-live.txt"
capture network-after dumpsys connectivity
capture hotspot-tethering-after dumpsys tethering
capture camera-after dumpsys media.camera
capture sdhms-process-end sh -c 'date; pidof com.sec.android.sdhms; ps -A -Z | grep -F com.sec.android.sdhms'
capture sdhms-exit-after dumpsys activity exit-info com.sec.android.sdhms
echo "Results: $out"
echo "Inspect for identifiers and private data before sharing. A clean sample is not a full hardware validation."
