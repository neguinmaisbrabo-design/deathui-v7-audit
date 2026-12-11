# DeathUI 9 A55 tester handover

Compare stock One UI 9 on the SM-A556E with DeathUI 9 on stock A556E BYI4 vendor and ODM. See [BYI4_FOLLOWUP.md](BYI4_FOLLOWUP.md) and [BYI4_COMPATIBILITY.md](BYI4_COMPATIBILITY.md) for the source audit.

- Tester build commit: `72ddead6a1a363f44558ddf30daab7d9d143b567`.
- [Actions run 47480108643 and tester ZIP](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47480108643/artifacts/15915634266).
- `system.img` SHA-256: `5c69ec45fb2cc8df543303f7f39c4a1ea792d9a99aa2f065dc14e9ba510bdc49`.

Offline checks verified the stock A55 camera XML with macro ID 60 and two V7-style UHD60 profiles, the stock CNN, HumanAware and OpenCV test set, the SDHMS policy adaptation, VNDK 34/VINTF and branding. Hardware validation is pending. The ZIP contains `SoftapOverlay-wificond-test.apk` separately for an authorized product-overlay test. Its test certificate is for the fixture. The system image does not activate it.

Stock One UI 9 reported 5 GHz SoftAP channels 149, 153, 157, 161 and 165, driver country `VN`, and capability mask `109`. No SoftAP manager was active. The earlier DeathUI capture had Wi-Fi off when queried, prior driver country `PH`, and mask `45`. Match the country, Wi-Fi state and sharing mode before drawing a backend conclusion. Preserve stock 6 GHz behavior and regulatory checks.

Open work includes camera runtime compatibility, saved hotspot bands and traffic, Bluetooth routing, spontaneous RIL resets, Knox Guard and ISehSem compatibility, NFC and Cast patch signing, GPU warnings, SystemUI jank, AOD, and emergency-alert reception. Keep SELinux Enforcing and use the ROM's trusted signing process for APEX integration.

## Current tester: Wi-Fi 5 GHz build (December 6)

- Commit `5bc8706` on session branch `ccr-e5a8ae42-a2aq1u`, [Actions run 47591628147](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47591628147).
- Public download (nightly.link): https://nightly.link/DeathThoughts/deathui-v7-audit/actions/runs/47591628147/DeathUI9-A556E-BYI4-wifi5g-test.zip. It is retained until 2026-12-20.
- `system.img` SHA-256 `93fd5500fbfa7d1ea88f8d8d5e265df7510cc80810c1da994eafd4d5f4a732f2`, 6,616,600,576 bytes.

It contains every fix from the 72ddead tester, plus two Wi-Fi overlays in `/system/system_ext/overlay`. Both are labelled `vendor_overlay_file` like the stock overlay there, and both are signed with a CI test key.

| Overlay | State | Effect |
| --- | --- | --- |
| `DeathUIWifiBandA55` (`com.deathui.a55.wifi.band.resources`) | static, always on | `config_wifi5ghzSupport=true` |
| `DeathUIWifiWificondFallbackA55` (`com.deathui.a55.wifi.wificond.fallback.resources`) | non-static, **off by default** | `config_wificondMigrationEnabled=false` (wificond backend) |

Flash `system.img` only, keeping the stock BYI4 vendor, ODM and boot chain. Copy `wifi-overlay-test.sh`, `validate-byi4-on-device.sh`, `SHA256SUMS`, `SYSTEM-FILES.sha256` and `SYSTEM-IMAGE.size` from the artifact to `/sdcard/Download`. Then:

1. Run `su -c 'sh /sdcard/Download/wifi-overlay-test.sh status'` and `su -c 'sh /sdcard/Download/validate-byi4-on-device.sh'`. The validate script compares against the hashes shipped in the artifact. Add `--full-system-hash` as the first argument to hash the whole active system partition.
2. With Wi-Fi on, test the hotspot:
   - a 5 GHz-only hotspot
   - the saved 2.4 + 5 GHz configuration
   - a client joining and passing traffic, recording the negotiated frequency

   Capture `snap hotspot` during the attempt.
3. **Fallback.** Only if the 5 GHz channel list is still empty, run `su -c 'sh /sdcard/Download/wifi-overlay-test.sh fallback on'`, reboot, and repeat steps 1–2. The command refuses if the band overlay is inactive, Wi-Fi is off, or channels are already listed. `--force` overrides it for a deliberate comparison.
4. To undo, run `fallback off` and reboot.

Do not install the `deathui-wifi-overlay-*` modules or `SoftapOverlay-wificond-test.apk` on this image. The helper and module refuse when the image already has the overlays. Hardware results are pending. A resolved value or capability mask 109 is an expected result, not a hotspot pass.

## Wi-Fi overlay test modules for older images (December 6)

Download [`DeathUI9-A55-wifi-overlay-test`](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47585578410/artifacts/15959983101) (run 47585578410) and copy every file from it to `/sdcard/Download`. Keep `COMPONENTS.sha256` next to the zips. Background is in [BYI4_FOLLOWUP.md](BYI4_FOLLOWUP.md#december-6-wi-fi-overlay-test-round-and-offline-findings).

Requirements:
- The stock A556EXXSABYI4 vendor, SELinux Enforcing, and Magisk, KernelSU or APatch.
- KernelSU and APatch also need a mount metamodule such as meta-overlayfs, or the files will not appear.

Run each step from Termux:

1. Baseline before installing anything:

   ```sh
   su -c 'sh /sdcard/Download/wifi-overlay-test.sh status'
   su -c 'sh /sdcard/Download/validate-byi4-on-device.sh'   # copy it from tools/ first; add --full-system-hash before the output dir to hash the whole system partition
   ```

2. Band overlay:

   ```sh
   su -c 'sh /sdcard/Download/wifi-overlay-test.sh install /sdcard/Download/deathui-wifi-overlay-band.zip'
   ```

   Reboot, then run `status` again. The status must show the files visible and `config_wifi5ghzSupport` resolved to `true` from `com.deathui.a55.wifi.band.resources`. If it says "installed but disabled", the printed `cmd overlay enable` command is reversible.

   Then test the hotspot with Wi-Fi on and off:
   - start a 5 GHz-only hotspot
   - save and start the 2.4 + 5 GHz configuration
   - join with a client and pass traffic, recording the negotiated frequency

   Capture `snap hotspot` (below) during the attempt.
3. Only if 5 GHz channels are still empty, install `deathui-wifi-overlay-band-wificond.zip` the same way (it replaces the band variant), reboot, and repeat step 2. Use `deathui-wifi-overlay-wificond.zip` alone only to compare the wificond backend.
4. Restore:

   ```sh
   su -c 'sh /sdcard/Download/wifi-overlay-test.sh remove'
   ```

   Reboot, then run `status` and confirm the module is gone and the stock overlay set is back.

`status` writes `identity.txt` (including the product fingerprint, which settles which product partition is installed), `module-and-mounts.txt`, `overlays.txt`, `overlay-dump.txt`, `idmaps.txt`, `wifi.txt` and `overlay-errors.txt`. Send the whole folder after reviewing it for private data. A resolved value or mask 109 is an expected result, not a hotspot pass.

## Capture setup

Run in Termux outside Debian with root after a normal reboot. Use `rom=deathui9` on the tester image. On unrooted stock, reproduce the issues and use Developer options → Take bug report. Every `logcat` command here dumps the existing buffers and exits.

```sh
termux-setup-storage
su -c id
rom=stock-ui9
out="/sdcard/Download/a55-$rom-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$out"
snap() {
  name=$1
  shift
  su -c "date; $*" > "$out/$name.txt" 2>&1
}
snap build 'getprop ro.build.fingerprint; getprop ro.vendor.build.fingerprint; getprop gsm.version.baseband; uname -a; getenforce; uptime'
snap boot-logs 'logcat -b main -b system -b radio -b crash -b events -d -v threadtime'
```

## Targeted commands for gaps in the first ZIP

Capture Wi-Fi with Wi-Fi enabled and a 5 GHz network connected. Capture hotspot again during the actual attempt. Use distinct filenames for Wi-Fi sharing on and off. For the product overlay experiment, collect the same lookup before and after applying it.

```sh
snap wifi 'getprop init.svc.wificond; cmd wifi status; cmd wifi get-country-code; cmd wifi get-nl80211-channels-mhz 5; cmd wifi get-allowed-channel -b 6; dumpsys wifi'
snap hotspot 'dumpsys wifi; dumpsys tethering; dumpsys connectivity'
snap wifi-overlay-before 'getprop init.svc.wificond; cmd overlay list --user 0; cmd overlay lookup --user 0 com.android.wifi.resources com.android.wifi.resources:bool/config_wificondMigrationEnabled; cmd overlay lookup --user 0 com.android.wifi.resources com.android.wifi.resources:string/config_wifiSoftap5gChannelList'
```

Capture Bluetooth while a re-paired headset plays a local file. Capture cellular immediately after a spontaneous drop with Wi-Fi off. Run the camera snapshot after testing macro, 50 MP, rear and front UHD60, Portrait and AI Eraser.

```sh
snap bluetooth 'dumpsys bluetooth_manager; dumpsys media.audio_policy; dumpsys media.audio_flinger'
snap cellular 'getprop gsm.version.baseband; getprop ril.rildreset; dumpsys telephony.registry; dumpsys connectivity; logcat -b radio -b crash -d -v threadtime'
snap camera 'dumpsys media.camera; dumpsys activity exit-info com.sec.android.app.camera; dumpsys activity exit-info com.sec.android.mimage.photoretouching; logcat -b crash -d -v threadtime'
snap health-and-thermal 'pidof com.sec.android.sdhms; dumpsys activity exit-info com.sec.android.sdhms; dumpsys thermalservice; dumpsys activity exit-info com.sec.android.app.shealth'
snap nfc-and-ui 'dumpsys nfc; dumpsys display; settings --user current get secure sysui_qs_tiles; dumpsys apexservice'
```

Capture services after a normal boot. Open and close Quick Settings several times before capturing SystemUI. Collect framework events after the picker or AutoLock failure, or after boot for receiver initialization.

```sh
snap service-compat 'getenforce; ps -AZ; service list; lshal; logcat -b main -b system -b radio -b crash -d -v threadtime | grep -Ei "ISehSem|kgclient|ISehKg|tlc\.kg|kg30|ISehRadioBridge|avc: denied"'
snap systemui-and-gpu 'dumpsys gfxinfo com.android.systemui; dmesg | grep -Ei "sgpu|drm_WARN_ON|poll_enabled" | tail -n 100'
snap framework-events 'logcat -b main -b system -b radio -b crash -d -v threadtime | grep -Ei "CellBroadcast|GSM_BROADCAST|NsdPicker|_googlecast|AutoLockSafetyCenterIntentOperation"'
snap end-logs 'logcat -b main -b system -b radio -b crash -b events -d -v threadtime'
tar -czf "$out.tar.gz" -C "$(dirname "$out")" "$(basename "$out")"
echo "$out.tar.gz"
```

Use an original UHD60 recording to check resolution and frame timing. A hotspot pass requires a client to join and pass traffic. An NFC pass requires a successful tag read. CellBroadcast logs verify initialization, and reception needs a supported carrier or authorized test alert. Review archives for private identifiers before sharing.
