#!/system/bin/sh
# Run via Termux su. Read-only; no log clearing, package changes or global flags.
set -eu
[ "$(id -u)" = 0 ] || { echo 'Run with su'; exit 1; }
phase="${1:-}"
case "$phase" in
  before|camera|localtm|smartcapture|editor|bluetooth|hotspot|recording|radio|radio-restart-control|thermal|ui|after) ;;
  *) echo 'Usage: validate-1.0.6-regression.sh before|camera|localtm|smartcapture|editor|bluetooth|hotspot|recording|radio|radio-restart-control|thermal|ui|after'; exit 2 ;;
esac
out="/sdcard/Download/DeathUI106-${phase}-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$out"
capture() { name="$1"; shift; "$@" > "$out/$name.txt" 2>&1 || true; }
capture identity sh -c 'date; getenforce; getprop ro.build.fingerprint; getprop ro.vendor.build.fingerprint; getprop ro.boot.slot_suffix; getprop ro.hdeath.rom.version; uname -r; cat /proc/sys/kernel/random/boot_id; uptime'
capture hashes sha256sum /system/cameradata/camera-feature.xml /system/etc/floating_feature.xml /system/lib64/libhigh_dynamic_range.arcsoft.so /system/lib64/libgui.so /system/lib64/libEGL.so /system/lib64/libvulkan.so
capture crash logcat -b crash -d -t 500
capture services sh -c 'service list | grep -Ei "camera|media|audio|bluetooth|wifi|radio|thermal|neural"'
photoeditor_identity() (
    package=com.sec.android.mimage.photoretouching
    library=libPetDetector_v1.camera.samsung.so
    temp=$(mktemp -d /data/local/tmp/deathui106-editor.XXXXXXXX) || exit 1
    trap 'rm -rf "$temp"' 0
    trap 'exit 1' HUP INT TERM
    dump=$(dumpsys package "$package") || exit 1
    printf '%s\n' "$dump" | grep -E 'versionName=|versionCode=|codePath=|nativeLibraryDir=|primaryCpuAbi=' || true
    paths=$(pm path "$package") || exit 1
    printf '%s\n' "$paths" > "$temp/paths"
    reader=
    for tool in readelf llvm-readelf /data/data/com.termux/files/usr/bin/readelf /data/data/com.termux/files/usr/bin/llvm-readelf; do
        if command -v "$tool" >/dev/null 2>&1; then
            reader=$tool
            break
        fi
    done

    native_identity() {
        echo "Native library source: $1"
        sha256sum "$2" | awk '{ print "SHA-256: " $1 }'
        if [ -n "$reader" ]; then
            "$reader" -n "$2" | grep 'Build ID:' || echo 'ELF build ID unavailable'
        else
            echo 'ELF build ID unavailable: readelf not installed'
        fi
    }

    found=false
    while IFS= read -r line; do
        case "$line" in package:*) apk=${line#package:} ;; *) continue ;; esac
        sha256sum "$apk"
        if unzip -p "$apk" "lib/arm64-v8a/$library" > "$temp/library" 2>/dev/null && [ -s "$temp/library" ]; then
            found=true
            native_identity "$apk!/lib/arm64-v8a/$library" "$temp/library"
        fi
        if [ "${apk##*/}" = base.apk ] && [ -r "${apk%/*}/lib/arm64/$library" ]; then
            found=true
            native_identity "${apk%/*}/lib/arm64/$library" "${apk%/*}/lib/arm64/$library"
        fi
    done < "$temp/paths"
    [ "$found" = true ] || echo 'PetDetector library not found in the active APKs or extracted arm64 directory'
    for pid in $(pidof "$package" 2>/dev/null); do
        echo "Mapped PetDetector paths for PhotoEditor PID $pid"
        awk -v name="$library" 'index($0, name) { print $NF }' "/proc/$pid/maps" | sort -u
    done
)

case "$phase" in
  camera|localtm|recording)
    capture camera dumpsys media.camera
    capture codecs dumpsys media.codec
    capture media sh -c 'logcat -b main -b system -d -t 15000 | grep -Ei "LocalTM|MFHDR|ARC_HDR|SGPUOpenCL|MediaRecorder|StagefrightRecorder|MPEG4Writer|CameraService|Camera3Device|MediaCodec|cameraserver"'
    ;;
  smartcapture|editor)
    capture neural sh -c 'logcat -b main -b system -d -t 15000 | grep -Ei "SmartCapture|ondemandscreenshotworker|TinyVitMiniLm|epoch_5_expt_53_mix_minilm|TFLiteModelLoader|GraphGen|NNCExport|prepareModel|NNAPI|PetDetector|photoretouching|TFLite|tensorflow"'
    capture package sh -c 'dumpsys package com.samsung.android.app.smartcapture | grep -E "versionName=|versionCode=|codePath="; ls -ld /vendor/etc/petdetector /system/etc/petdetector'
    capture photoeditor-identity photoeditor_identity
    ;;
  bluetooth)
    capture bluetooth dumpsys bluetooth_manager
    capture audio dumpsys media.audio_policy
    capture offload sh -c 'getprop | grep -Ei "a2dp|bluetooth.*offload"; logcat -b main -b system -d -t 15000 | grep -Ei "A2DP|BluetoothAudio|VendorInterface|audio_hw|bt_stack|pointer tag"'
    ;;
  hotspot)
    capture wifi dumpsys wifi
    capture tether dumpsys tethering
    capture wifi_errors sh -c 'logcat -b main -b system -d -t 15000 | grep -Ei "SoftApManager|hostapd|getUsableChannels|WifiVendorHal|NOT_SUPPORTED"'
    ;;
  radio|radio-restart-control)
    printf '%s\n' "$phase" > "$out/radio-context.txt"
    capture radio-processes sh -c 'date; uptime; ps -A -o PID,ETIME,NAME | grep -Ei "zygote|ril|radio|modem"; getprop | grep -Ei "init[.]svc[.].*(ril|radio|zygote)"'
    capture radio sh -c 'logcat -b radio -d -t 4000 | grep -Ei "rild|service died|RADIO_NOT_AVAILABLE|reset|modem|fatal"'
    ;;
  ui)
    capture nfc sh -c 'dumpsys nfc; sha256sum /apex/com.android.nfcservices/javalib/framework-nfc.jar'
    capture display sh -c 'dumpsys display | grep -Ei "aod|doze|brightness|refreshRate|screenState|DisplayDeviceInfo"'
    capture systemui-frames dumpsys gfxinfo com.android.systemui framestats
    capture blur-controls sh -c 'for key in accessibility_reduce_transparency disable_window_blurs; do printf "%s=" "$key"; settings get global "$key"; done'
    capture ui-packages sh -c 'for p in com.sec.android.app.shealth com.google.android.cellbroadcastreceiver com.android.cellbroadcastreceiver com.sec.android.app.launcher com.android.systemui; do echo "$p"; pm path "$p"; dumpsys package "$p" | grep -E "versionName=|versionCode=|User 0:|enabledComponents:"; done'
    capture ui-events sh -c 'logcat -b main -b system -d -t 15000 | grep -Ei "NsdPickerActivity|_googlecast[.]_tcp|SamsungHealth|SHealth|ISehSem|CellBroadcast|Choreographer.*Skipped|SDHMS|siop_model"'
    ;;
  thermal|before|after)
    capture thermal dumpsys thermalservice
    capture power dumpsys power
    capture freq sh -c 'for p in /sys/devices/system/cpu/cpufreq/policy*/scaling_{min,max,cur}_freq; do [ -r "$p" ] && printf "%s: " "$p" && cat "$p"; done; cat /proc/loadavg; cat /proc/meminfo | head -n 6'
    ;;
esac
echo "Saved $out. Inspect/redact personal identifiers before sharing; never upload these logs to a public repo."
