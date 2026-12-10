#!/system/bin/sh
# Explicit diagnostic A/B only. Never called by init or installed as a boot script.
set -eu
prop=persist.bluetooth.a2dp_offload.disabled
state=/data/local/tmp/deathui106-a2dp-original
[ "$(id -u)" = 0 ] || { echo 'Run via Termux su'; exit 1; }
[ "$(getenforce)" = Enforcing ] || { echo 'Requires SELinux Enforcing'; exit 1; }
case "$(getprop ro.vendor.build.fingerprint)" in
  *a55x*A556EXXSABYI4*) ;;
  *) echo 'Not the expected BYI4 A55 vendor'; exit 1 ;;
esac
[ "$(getprop ro.hdeath.rom.version)" != "" ] || { echo 'Not identified as DeathUI'; exit 1; }
case "${1:-status}" in
  status)
    for p in "$prop" ro.bluetooth.a2dp_offload.supported persist.bluetooth.samsung.a2dp_offload.cap persist.bluetooth.leaudio_offload.disabled sys.perf.fbooster sys.perf.tbooster sys.perf.viboost; do
      printf '%s=%s\n' "$p" "$(getprop "$p")"
    done
    ;;
  software)
    [ ! -e "$state" ] || { echo 'Previous test active; restore first'; exit 1; }
    old=$(getprop "$prop")
    case "$old" in ''|true|false|1|0) ;; *) echo 'Unexpected property value'; exit 1;; esac
    (umask 077; set -C; printf '%s\n' "$old" > "$state")
    setprop "$prop" true
    [ "$(getprop "$prop")" = true ] || { echo 'Property rejected; backup retained'; exit 1; }
    echo 'A2DP software-path request saved. Reboot manually, reconnect same headset and test local music. Do not change other variables.'
    ;;
  restore)
    [ -f "$state" ] && [ ! -L "$state" ] || { echo 'No original property backup'; exit 1; }
    IFS= read -r old < "$state"
    case "$old" in ''|true|false|1|0) ;; *) echo 'Invalid backup'; exit 1;; esac
    if [ -z "$old" ]; then
      old=false
      echo 'Original property absent: restoring its false default, not removing the property.'
    fi
    setprop "$prop" "$old"
    [ "$(getprop "$prop")" = "$old" ] || { echo 'Restore rejected; backup retained'; exit 1; }
    rm "$state"
    echo 'Original behavior restored. Reboot manually.'
    ;;
  capture)
    echo "A2DP disabled=$(getprop "$prop")"
    service list | grep -Ei 'bluetooth|audio|thermal' || true
    dumpsys media.audio_policy 2>&1 | grep -Ei 'a2dp|bluetooth|active|offload|audio patch' || true
    logcat -b main -b system -d -t 10000 | grep -Ei 'A2DP.*(offload|session|start|error)|BluetoothAudio.*(session|start|error)|route.*not ready|stream.*not started' || true
    ;;
  *) echo 'Usage: status|software|capture|restore'; exit 2 ;;
esac
