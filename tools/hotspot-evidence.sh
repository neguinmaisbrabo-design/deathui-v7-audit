#!/system/bin/sh
# Read-only SoftAP A/B evidence collection. No country, radio, security or overlay changes.
# Run once before and once after a manual 5GHz hotspot start, on each backend.
set -eu
[ "$(id -u)" = 0 ] || { echo "Run via Termux su"; exit 1; }
case "${1:-}" in before|after) phase=$1;; *) echo 'Usage: hotspot-evidence.sh before|after'; exit 2;; esac
target=com.android.wifi.resources
echo "PHASE $phase"
date
for p in ro.build.fingerprint ro.vendor.build.fingerprint ro.product.build.fingerprint ro.hdeath.rom.version init.svc.wificond init.svc.hostapd; do
  printf '%s=%s\n' "$p" "$(getprop "$p")"
done
echo "SELinux=$(getenforce)"
echo '== Resolved resources'
for key in bool/config_wifi5ghzSupport bool/config_wifiSoftap5ghzSupported bool/config_wificondMigrationEnabled bool/config_wifi_softap_acs_supported string/config_wifiSoftap5gChannelList; do
  printf '%s: ' "$key"
  cmd overlay lookup --user 0 "$target" "$target:$key" 2>&1 || true
done
echo '== Active backend and capability'
cmd wifi get-country-code 2>&1 || true
cmd wifi get-nl80211-channels-mhz 5 2>&1 || true
cmd wifi get-allowed-channel -b 6 2>&1 || true
# Do not dump the user's Wi-Fi configuration, credentials, SSID or MAC addresses.
dumpsys wifi 2>/dev/null | grep -Eo 'SupportedFeatures=[0-9]+|SupportedChannelListIn[0-9]+g=?\[[^]]*\]|mCountryCodeFromDriver[A-Z]{2}|num SoftApManagers:[0-9]+|mApState=[0-9]+|mReportedFrequency=[0-9]+|mNumAssociatedStations=[0-9]+|CMD_(START|STOP|UPDATE_AP_CAPABILITY)' | tail -n 180 || true
echo '== AP events and HAL errors (sanitized event tokens only)'
logcat -d -b main -b system -v threadtime -t 10000 2>/dev/null | grep -Ei 'SoftApManager|ApConfigUtil|WifiApConfigStore|WifiChipAidlImpl|Nl80211Native|WifiInjector|HostapdHal' | grep -Eio 'useWificond: ?(true|false)|Force enabling wificond migration|Wiphy index not recorded for band [0-9]+|getUsableChannels failed with service-specific exception|5Ghz band requires HAL support|CMD_START_FAILURE|CMD_AP_FAILURE|SAP_START_FAILURE|onFailure|SoftApState[^ ]*|Soft AP is started|Failed to start soft AP' | tail -n 150 || true
echo '== Tethering state tokens'
dumpsys tethering 2>/dev/null | grep -Eo 'TetheredState|LocalHotspotState|AvailableState|UnavailableState|lastError=[0-9]+' | tail -n 40 || true
echo 'Manually record: requested band, actual connected client frequency, client association and traffic success. Logs alone cannot prove traffic.'
