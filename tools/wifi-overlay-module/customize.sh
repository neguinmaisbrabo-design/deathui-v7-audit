# DeathUI 9 A55 Wi-Fi overlay test module. Sourced by the root manager's installer.
# It only adds new files under /product/overlay through the manager's mount. No partition
# is written and no Samsung overlay is replaced.

vendor_fp=$(getprop ro.vendor.build.fingerprint)
case "$vendor_fp" in
  */a55x:*A556EXXSABYI4*) ui_print "- Stock A556E BYI4 vendor: $vendor_fp" ;;
  *) abort "! This test requires the stock A556EXXSABYI4 vendor (found: ${vendor_fp:-none})" ;;
esac

# Images from the wifi5g build onward carry these overlays already; a module would duplicate packages.
if [ -f /system/system_ext/overlay/DeathUIWifiBandA55/DeathUIWifiBandA55.apk ]; then
  abort "! This system image already contains the Wi-Fi overlays. Use: wifi-overlay-test.sh fallback on|off"
fi

for apk in "$MODPATH"/system/product/overlay/*/*.apk; do
  [ -f "$apk" ] || abort "! Module contains no overlay"
  name=${apk##*/}
  rel=${apk#"$MODPATH"/system/product/overlay/}
  # Refuse to shadow anything that is not this test module's own earlier file.
  if [ -e "/product/overlay/$rel" ] && [ ! -e "/data/adb/modules/deathui_wifi_overlay_test/system/product/overlay/$rel" ]; then
    abort "! /product/overlay/$rel already exists and is not from this test module"
  fi
  ui_print "- Adds /product/overlay/$rel"
done

# Same owner, mode and SELinux label as the stock product overlays (0:0, 0755/0644, system_file).
set_perm_recursive "$MODPATH/system" 0 0 0755 0644 u:object_r:system_file:s0
ui_print "- Reboot to apply. Remove the module and reboot to restore the stock overlay set."
