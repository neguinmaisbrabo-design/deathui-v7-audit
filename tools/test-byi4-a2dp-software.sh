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
usage() { echo 'Usage: status|capture|software [--allow-false-restore]|restore [--allow-false-restore]'; exit 2; }
fail() { echo "$*" >&2; exit 1; }

action=${1:-status}
opt_in=${2:-}
[ "$#" -le 2 ] || usage
case "$action:$opt_in" in
  status:|capture:|software:|restore:|software:--allow-false-restore|restore:--allow-false-restore) ;;
  *) usage ;;
esac

property_baseline() {
    props=$(getprop) || return 1
    printf '%s\n' "$props" | awk -v key="[$prop]: [" '
      index($0, key) == 1 { found = 1; print substr($0, length(key) + 1, length($0) - length(key) - 1) }
      END { if (!found) print "absent" }
    '
}

lock_test() {
    (umask 077; mkdir "$state.lock") || fail 'Another A2DP test operation holds the lock'
    trap 'rmdir "$state.lock"' 0
    trap 'exit 1' HUP INT TERM
}

require_false_restore_consent() {
    [ "$opt_in" = --allow-false-restore ] ||
        fail 'The baseline property is absent. Pass --allow-false-restore to allow rollback to an explicit false value.'
}

case "$action" in
  status)
    for p in "$prop" ro.bluetooth.a2dp_offload.supported persist.bluetooth.samsung.a2dp_offload.cap persist.bluetooth.leaudio_offload.disabled sys.perf.fbooster sys.perf.tbooster sys.perf.viboost; do
      printf '%s=%s\n' "$p" "$(getprop "$p")"
    done
    ;;
  software)
    lock_test
    [ ! -e "$state" ] && [ ! -L "$state" ] || fail 'Previous test active; restore first'
    old=$(property_baseline) || fail 'Cannot read the original property'
    case "$old" in
      absent) require_false_restore_consent ;;
      true|false|1|0) ;;
      *) fail 'Unexpected property value' ;;
    esac
    (umask 077; set -C; printf '%s\n' "$old" > "$state")
    setprop "$prop" true && [ "$(getprop "$prop")" = true ] || fail 'Property rejected; backup retained'
    echo 'A2DP software-path request saved. Reboot manually, reconnect the same headset and test local music.'
    ;;
  restore)
    lock_test
    [ -f "$state" ] && [ ! -L "$state" ] || fail 'No original property backup'
    IFS= read -r old < "$state" || fail 'Invalid backup'
    case "$old" in
      absent|'')
        # Earlier versions recorded an absent baseline as a blank line.
        require_false_restore_consent
        current=$(property_baseline) || fail 'Cannot read the current property; backup retained'
        if [ "$current" = absent ]; then
            rm "$state"
            echo 'The property is already absent. Backup removed.'
            exit 0
        fi
        old=false
        echo 'Restoring the default behavior with an explicit false property.'
        ;;
      true|false|1|0) ;;
      *) fail 'Invalid backup' ;;
    esac
    setprop "$prop" "$old" && [ "$(getprop "$prop")" = "$old" ] || fail 'Restore rejected; backup retained'
    rm "$state"
    echo 'Original behavior restored. Reboot manually.'
    ;;
  capture)
    echo "A2DP disabled=$(getprop "$prop")"
    service list | grep -Ei 'bluetooth|audio|thermal' || true
    dumpsys media.audio_policy 2>&1 | grep -Ei 'a2dp|bluetooth|active|offload|audio patch' || true
    logcat -b main -b system -d -t 10000 | grep -Ei 'A2DP.*(offload|session|start|error)|BluetoothAudio.*(session|start|error)|route.*not ready|stream.*not started' || true
    ;;
esac
