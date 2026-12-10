#!/system/bin/sh
# DeathUI 9 A55 Wi-Fi overlay test helper. Run from Termux with root, files in Downloads:
#   su -c 'sh /sdcard/Download/wifi-overlay-test.sh status'
#   su -c 'sh /sdcard/Download/wifi-overlay-test.sh install /sdcard/Download/deathui-wifi-overlay-band.zip'
#   su -c 'sh /sdcard/Download/wifi-overlay-test.sh remove'
#   su -c 'sh /sdcard/Download/wifi-overlay-test.sh fallback on|off'   (images with built-in overlays)
# install, remove and fallback take effect after a reboot. status captures diagnostics;
# its -n channel query uses the framework's temporary override, reset by the shell command.
set -u
ID=deathui_wifi_overlay_test
MOD=/data/adb/modules/$ID
UPD=/data/adb/modules_update/$ID
TARGET=com.android.wifi.resources
OURS="com.deathui.a55.wifi.band.resources com.deathui.a55.wifi.wificond.resources com.deathui.a55.wifi.wificond.fallback.resources"
BAND=com.deathui.a55.wifi.band.resources
FALLBACK=com.deathui.a55.wifi.wificond.fallback.resources
IMAGE_OVERLAY=/system/system_ext/overlay/DeathUIWifiBandA55/DeathUIWifiBandA55.apk
SAMSUNG="com.samsung.android.wifi.resources com.samsung.android.wifi.softap.resources com.samsung.android.wifi.softapwpathree.resources com.samsung.android.wifi.softapqc.resources com.samsung.android.wifi.p2paware.resources com.samsung.android.wifi.h2e.resources"
KEYS="bool/config_wifi5ghzSupport bool/config_wifiSoftap5ghzSupported bool/config_wifi24ghzSupport bool/config_wifiSoftap24ghzSupported bool/config_wifi6ghzSupport bool/config_wifiSoftap6ghzSupported bool/config_wificondMigrationEnabled string/config_wifiSoftap2gChannelList string/config_wifiSoftap5gChannelList string/config_wifiSoftap6gChannelList bool/config_wifi_softap_acs_supported bool/config_wifiSoftapAcsIncludeDfs bool/config_wifi_softap_sae_supported bool/config_wifiBridgedSoftApSupported integer/config_wifiHardwareSoftapMaxClientCount"

die() { echo "ERROR: $*" >&2; exit 1; }
image_has_overlays() { [ -f "$IMAGE_OVERLAY" ]; }
overlay_state() {
    cmd overlay list --user 0 2>/dev/null | awk -v pkg="$1" '$NF == pkg { print; exit }'
}
wifi_bool() {
    cmd overlay lookup --user 0 "$TARGET" "$TARGET:bool/$1" 2>/dev/null
}
wifi_country() {
    result=$(cmd wifi get-country-code 2>/dev/null) || return 1
    case "$result" in
        "Wifi Country Code = "[A-Z][A-Z])
            code=${result##* }
            case "$code" in XX|ZZ) return 1 ;; esac
            printf '%s\n' "$code"
            ;;
        *) return 1 ;;
    esac
}
[ "$(id -u)" = 0 ] || die "run with su"

manager() {
    for m in magisk /data/adb/magisk/magisk /debug_ramdisk/magisk; do
        command -v "$m" >/dev/null 2>&1 && { echo "magisk $m"; return; }
    done
    for k in ksud /data/adb/ksud; do command -v "$k" >/dev/null 2>&1 && { echo "ksu $k"; return; }; done
    for a in apd /data/adb/apd; do command -v "$a" >/dev/null 2>&1 && { echo "apatch $a"; return; }; done
    echo none
}

cmd_install() {
    zip=${1:-}
    [ -f "$zip" ] || die "module zip not found: $zip"
    image_has_overlays && die "this system image already contains the Wi-Fi overlays; use 'fallback on|off' instead of a module"
    sums="$(dirname "$zip")/COMPONENTS.sha256"
    if [ -f "$sums" ]; then
        want=$(grep " $(basename "$zip")\$" "$sums" | cut -d' ' -f1)
        [ -n "$want" ] || die "$(basename "$zip") is not listed in $sums"
        [ "$(sha256sum "$zip" | cut -d' ' -f1)" = "$want" ] || die "SHA-256 mismatch for $zip"
        echo "SHA-256 verified"
    else
        echo "WARNING: COMPONENTS.sha256 not next to the zip; skipping the checksum check"
    fi
    case "$(getprop ro.vendor.build.fingerprint)" in
        */a55x:*A556EXXSABYI4*) ;;
        *) die "requires the stock A556EXXSABYI4 vendor" ;;
    esac
    set -- $(manager)
    case $1 in
        magisk) "$2" --install-module "$zip" ;;
        ksu) "$2" module install "$zip" ;;
        apatch) "$2" module install "$zip" ;;
        *) die "no Magisk, KernelSU or APatch command found; nothing was changed" ;;
    esac || die "the root manager rejected the module; nothing will change at reboot"
    echo "Installed for the next boot. Reboot, then run: status"
    [ "$1" = magisk ] || echo "KernelSU/APatch: a mount metamodule (for example meta-overlayfs) must be installed, or the files will not appear."
}

cmd_remove() {
    found=0
    [ -d "$UPD" ] && { rm -rf "$UPD"; echo "Cancelled a pending install"; found=1; }
    if [ -d "$MOD" ]; then
        set -- $(manager)
        case $1 in
            ksu) "$2" module uninstall "$ID" || touch "$MOD/remove" ;;
            apatch) "$2" module uninstall "$ID" || touch "$MOD/remove" ;;
            *) touch "$MOD/remove" ;;
        esac
        echo "Marked for removal. Reboot, then run status to confirm the stock overlay set."
        found=1
    fi
    [ $found = 1 ] || echo "The test module is not installed"
}

soft_ap_5g_channels() {
    # A historical nonempty list does not prove current AP capability.
    # Prefer the last timestamped capability update; an empty list is meaningful.
    capabilities=$(dumpsys wifi 2>/dev/null) || { echo UNKNOWN; return; }
    line=$(printf '%s\n' "$capabilities" | grep 'CMD_UPDATE_AP_CAPABILITY' | tail -n 1 |
        grep -oE 'SupportedChannelListIn5g=?\[[^]]*\]')
    [ -n "$line" ] || { echo UNKNOWN; return; }
    printf '%s\n' "$line" | sed 's/.*\[//; s/\]$//'
}

cmd_fallback() {
    action=${1:-}
    case "$action:${2:-}" in
        on:|on:--force|off:) ;;
        *) die "usage: fallback on [--force] | fallback off" ;;
    esac
    image_has_overlays || die "this image has no built-in Wi-Fi overlays (use the modules instead)"
    pm path "$FALLBACK" >/dev/null 2>&1 || die "$FALLBACK is not installed in this image"
    case $action in
        on)
            # WifiInjector deliberately forces the new backend if wificond is absent.
            # Do not claim the RRO can select legacy mode on such a device.
            [ "$(getprop init.svc.wificond)" = running ] || die "legacy wificond is not running; do not force the backend overlay"
            cmd wifi status 2>/dev/null | grep -qx 'Wifi is enabled' || die "enable Wi-Fi and let it initialize first"
            case "$(overlay_state "$BAND")" in
                "[x] $BAND") ;;
                *) die "the band overlay is inactive; run status to check overlay precedence" ;;
            esac
            for resource in config_wifi5ghzSupport config_wifiSoftap5ghzSupported; do
                resolved=$(wifi_bool "$resource") ||
                    die "cannot resolve $resource; run status to check the active Wi-Fi resources"
                [ "$resolved" = true ] || die "$resource is inactive; run status to check overlay precedence"
            done
            country=$(wifi_country) || die "a known Wi-Fi country is required"
            ch=$(soft_ap_5g_channels)
            [ "$ch" != UNKNOWN ] || die "no recorded 5 GHz capability; capture status after Wi-Fi initializes"
            [ -z "$ch" ] || die "5 GHz SoftAP channels are already listed ($ch)"
            echo "Country $country; last recorded 5 GHz capability is empty."
            migration=$(wifi_bool config_wificondMigrationEnabled) || die "cannot resolve the current migration setting"
            previous=$(overlay_state "$FALLBACK")
            case "$previous:$migration" in
                "[x] $FALLBACK:false")
                    echo "The fallback overlay is already active and resolves to wificond."
                    return
                    ;;
                "[ ] $FALLBACK:true") ;;
                *) die "unexpected migration setting or fallback state; run status to check overlay precedence" ;;
            esac
            cmd overlay enable --user 0 "$FALLBACK" || die "could not enable $FALLBACK"
            if [ "$(wifi_bool config_wificondMigrationEnabled)" != false ]; then
                cmd overlay disable --user 0 "$FALLBACK" ||
                    die "fallback did not change the migration setting and rollback failed; run fallback off"
                die "fallback did not change the migration setting and was reverted; run status to check overlay precedence"
            fi
            echo "Enabled $FALLBACK. Reboot, then confirm the selected backend with status and test the hotspot. Undo: fallback off"
            ;;
        off)
            cmd overlay disable --user 0 "$FALLBACK" || die "could not disable $FALLBACK"
            echo "Disabled $FALLBACK. Reboot, then confirm the default nl80211 backend with status."
            ;;
        *) die "usage: fallback on [--force] | fallback off" ;;
    esac
    echo "state: $(overlay_state "$FALLBACK")"
}

cmd_status() {
    out=${1:-/sdcard/Download/wifi-overlay-status-$(date +%Y%m%d-%H%M%S)}
    mkdir -p "$out" || die "cannot create $out"
    {
        date; getprop ro.build.fingerprint; getprop ro.vendor.build.fingerprint
        echo "product: $(getprop ro.product.build.fingerprint) incremental=$(getprop ro.product.build.version.incremental)"
        echo "system_ext: $(getprop ro.system_ext.build.fingerprint)"
        echo "SELinux: $(getenforce)  slot: $(getprop ro.boot.slot_suffix)"
        echo "manager: $(manager)"
        grep -E '^ro\.product\.(product\.)?(name|device|model)|^ro\.product\.build\.' /product/etc/build.prop 2>&1
    } > "$out/identity.txt" 2>&1
    {
        echo "== module"; ls -la "$MOD" "$UPD" 2>&1; cat "$MOD/module.prop" 2>&1
        for f in disable remove update skip_mount; do [ -e "$MOD/$f" ] && echo "flag present: $f"; done
        echo "== module files"; (cd "$MOD" 2>/dev/null && find system -type f 2>/dev/null)
        echo "== built into the system image"; ls -lnZ /system/system_ext/overlay/DeathUIWifi*/*.apk 2>&1
        echo "== visible to Android"; ls -lnZ /product/overlay/DeathUIWifi* 2>&1
        ls -lnZ /product/overlay/DeathUIWifi*/*.apk 2>&1
        echo "== neighbouring stock overlays"; ls -lnZ /product/overlay | head -n 80
        echo "== product mounts"; grep -E ' /product(/| )' /proc/mounts
        echo "== overlay configuration"
        for f in /product/overlay/config/config.xml /product/overlay/partition_order.xml /vendor/overlay/config/config.xml /odm/overlay/config/config.xml /system/system_ext/overlay/config/config.xml; do
            [ -f "$f" ] && { echo "--- $f"; cat "$f"; }
        done
        echo "(end)"
    } > "$out/module-and-mounts.txt" 2>&1
    {
        for p in $OURS $SAMSUNG; do echo "$p: $(pm path "$p" 2>&1 | tr '\n' ' ')"; done
        echo "== overlay list"; cmd overlay list --user 0 2>&1
        echo "== lookups ($TARGET)"
        for k in $KEYS; do echo "$k = $(cmd overlay lookup --user 0 $TARGET $TARGET:$k 2>&1 | tr '\n' ' ')"; done
    } > "$out/overlays.txt" 2>&1
    cmd overlay dump > "$out/overlay-dump.txt" 2>&1
    ls -lnZ /data/resource-cache > "$out/idmaps.txt" 2>&1
    {
        getprop init.svc.wificond
        cmd wifi status; cmd wifi get-country-code
        echo '== selected backend non-DFS 5 GHz query'; cmd wifi get-nl80211-channels-mhz 5
        # The exact donor shell accepts -n, forces direct nl80211 for the query,
        # and resets the override on success and exception. It does not force wificond.
        if [ "$(getprop init.svc.wificond)" = running ] && cmd wifi status 2>/dev/null | grep -q 'Wifi is enabled'; then
            echo '== forced direct nl80211 non-DFS 5 GHz query (temporary override)'; cmd wifi get-nl80211-channels-mhz 5 -n
            echo '== selected backend after override reset'; cmd wifi get-nl80211-channels-mhz 5
        else
            echo 'Backend comparison skipped: requires initialized Wi-Fi and running wificond.'
        fi
        echo '== allowed 5 GHz channel query'; cmd wifi get-allowed-channel -b 6
        echo '== active Wi-Fi APEX'; pm path com.android.wifi.resources; ls -ld /apex/com.android.wifi
        echo '== Wi-Fi module hashes'; sha256sum /apex/com.android.wifi/javalib/service-wifi.jar /system/system_ext/overlay/DeathUIWifi*/*.apk 2>&1
        dumpsys wifi | grep -E 'Resource Name: |SupportedFeatures=|SupportedChannelListIn|mCountryCodeFromDriver|onCapabilityChanged|CMD_UPDATE_AP_CAPABILITY|SoftApManager|WifiApConfigStore' | tail -n 250
    } > "$out/wifi.txt" 2>&1
    logcat -d -b main -b system -v threadtime 2>&1 | grep -Ei 'OverlayManager|OverlayConfig|OverlayScanner|idmap2|Idmap|PackageManager.*(overlay|DeathUIWifi|deathui)|deathui\.a55|failed to find target package' | tail -n 400 > "$out/overlay-errors.txt"

    logcat -d -b main -b system -v threadtime 2>&1 | grep -Ei 'useWificond:|Force enabling wificond migration|Wiphy index not recorded|Could not get wiphy info|WifiChipAidlImpl.*getUsableChannels|Filtered channel list for band' | tail -n 250 > "$out/channel-backend.txt"
    {
        echo '== Wi-Fi HAL and hostapd services'
        service list | grep -Ei 'android[.]hardware[.]wifi|hostapd|wificond'
        getprop init.svc.hostapd
        if command -v iw >/dev/null 2>&1; then
            echo '== wiphy and regulatory state'
            iw reg get
            iw phy
        fi
        echo '== channel selection and AP startup messages'
        logcat -d -b main -b system -v threadtime 2>&1 |
            grep -Ei 'getUsableChannels|WifiVendorHal|SoftApManager|wiphy|hostapd' | tail -n 250
    } > "$out/channel-boundaries.txt" 2>&1
    echo "Results: $out"
    if image_has_overlays; then
        echo "Wi-Fi overlays are built into this system image (band static; wificond fallback off unless enabled)."
        echo "5 GHz channels in last recorded capability update (not a live AP test): $(soft_ap_5g_channels)"
    elif ls /product/overlay/DeathUIWifi*/*.apk >/dev/null 2>&1; then
        echo "Test overlay files are visible under /product/overlay."
    elif [ -d "$MOD/system" ]; then
        echo "Module installed but its files are NOT visible: not mounted. KernelSU/APatch need a mount metamodule; check the manager."
    else
        echo "Test overlay not installed (baseline state)."
    fi
    for p in $OURS; do
        line=$(cmd overlay list --user 0 2>/dev/null | grep -F "$p")
        [ -n "$line" ] && echo "state: $line"
        [ "$p" = "$FALLBACK" ] && continue
        case "$line" in *"[ ]"*) echo "  $p is installed but disabled (a partition config.xml may list overlays). Reversible: cmd overlay enable --user 0 $p   (undo: cmd overlay disable --user 0 $p)";; esac
    done
    echo "config_wifi5ghzSupport = $(cmd overlay lookup --user 0 $TARGET $TARGET:bool/config_wifi5ghzSupport 2>&1)"
    echo "config_wificondMigrationEnabled = $(cmd overlay lookup --user 0 $TARGET $TARGET:bool/config_wificondMigrationEnabled 2>&1)"
    echo "Review for private details before sharing. A value here is not a hotspot test."
}

case "${1:-}" in
    install) cmd_install "${2:-}" ;;
    remove) cmd_remove ;;
    status) cmd_status "${2:-}" ;;
    fallback) cmd_fallback "${2:-}" "${3:-}" ;;
    *) echo "usage: $0 status [dir] | install <module.zip> | remove | fallback on [--force]|off" >&2; exit 2 ;;
esac
