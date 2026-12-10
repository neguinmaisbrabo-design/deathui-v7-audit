#!/system/bin/sh
# Run via Termux su. Read-only; no log clearing, package changes or global flags.
set -eu
[ "$(id -u)" = 0 ] || { echo 'Run with su'; exit 1; }
phase="${1:-}"
case "$phase" in
  before|camera|localtm|smartcapture|editor|bluetooth|hotspot|recording|radio|thermal|after) ;;
  *) echo 'Usage: validate-1.0.6-regression.sh before|camera|localtm|smartcapture|editor|bluetooth|hotspot|recording|radio|thermal|after'; exit 2 ;;
esac
out="/sdcard/Download/DeathUI106-${phase}-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$out"
capture() { name="$1"; shift; "$@" > "$out/$name.txt" 2>&1 || true; }
capture identity sh -c 'date; getenforce; getprop ro.build.fingerprint; getprop ro.vendor.build.fingerprint; getprop ro.boot.slot_suffix; getprop ro.hdeath.rom.version; uptime'
capture hashes sha256sum /system/cameradata/camera-feature.xml /system/etc/floating_feature.xml /system/lib64/libhigh_dynamic_range.arcsoft.so
capture crash logcat -b crash -d -t 500
capture services sh -c 'service list | grep -Ei "camera|media|audio|bluetooth|wifi|radio|thermal|neural"'
case "$phase" in
  camera|localtm|recording)
    capture camera dumpsys media.camera
    capture codecs dumpsys media.codec
    capture media sh -c 'logcat -b main -b system -d -t 15000 | grep -Ei "LocalTM|MFHDR|ARC_HDR|SGPUOpenCL|MediaRecorder|StagefrightRecorder|MPEG4Writer|CameraService|Camera3Device|MediaCodec|cameraserver"'
    ;;
  smartcapture|editor)
    capture neural sh -c 'logcat -b main -b system -d -t 15000 | grep -Ei "SmartCapture|ondemandscreenshotworker|GraphGen|NNCExport|prepareModel|NNAPI|PetDetector|photoretouching|TFLite|tensorflow"'
    capture package sh -c 'dumpsys package com.samsung.android.app.smartcapture | grep -E "versionName=|versionCode=|codePath="; dumpsys package com.sec.android.mimage.photoretouching | grep -E "versionName=|versionCode=|codePath="; ls -ld /vendor/etc/petdetector /system/etc/petdetector'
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
  radio)
    capture radio sh -c 'logcat -b radio -d -t 4000 | grep -Ei "rild|service died|RADIO_NOT_AVAILABLE|reset|modem|fatal"'
    ;;
  thermal|before|after)
    capture thermal dumpsys thermalservice
    capture power dumpsys power
    capture freq sh -c 'for p in /sys/devices/system/cpu/cpufreq/policy*/scaling_{min,max,cur}_freq; do [ -r "$p" ] && printf "%s: " "$p" && cat "$p"; done; cat /proc/loadavg; cat /proc/meminfo | head -n 6'
    ;;
esac
echo "Saved $out. Inspect/redact personal identifiers before sharing; never upload these logs to a public repo."
