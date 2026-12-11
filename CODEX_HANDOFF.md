# DeathUI 9 (SM-A556E) — handoff report for Codex

Written 2026-12-06. Source: repo `DeathThoughts/deathui-v7-audit`, session branch `ccr-e5a8ae42-a2aq1u` (head `f6c8211`). Read this file, [BYI4_FOLLOWUP.md](BYI4_FOLLOWUP.md) and [CLAUDE_HANDOVER.md](CLAUDE_HANDOVER.md) before changing anything.

## 0. Latest: DeathUI 9 1.0.5 (2026-12-06)

- Built from the **1.0.4** system.img (`be01480349e5a2527776751dd85e5f43378f400df16044b7e41cd9aee4da9262`, Codex's integration build of the Wi-Fi tester 93fd5500 + Hima's fixes) by editing two files in place with `tools/build-1.0.5-from-1.0.4.py`:
  - `/system/cameradata/camera-feature.xml`: the file inside 1.0.4 was stock A55 `2d08a053`. `patch_image_config` (tools/patch-byi4-camera.py) adds the V7 UHD60 rows (back and front), HDR/HDR10 flags on the recording rows and switches taken from two A55 mods (mikhailfur/A55_cameratweaks, XDA PhillipVilla v2.1). Result `3b442ad4…`. `CAMERA_SUPPORT_PICTURE_FORMAT` stays false. The A55 post-processing data from 1.0.4 is kept.
  - `/system/build.prop`: `ro.hdeath.rom.version=1.0.5`.
- system.img `f35c48bde7b20bde8a80dff6a19476aeb87e2639458494fc6d6b3660adec0a64`, 6,403,158,016 bytes. The filesystem UUID is kept; fsck passed. The 1.0.4→1.0.5 block diff is 4 blocks.
- OTA (format 2, **unsigned**, replay-verified, in `releases/1.0.5/`): `DeathUI9-1.0.4-to-1.0.5-UNSIGNED.zip` (12,739 B) and `DeathUI9-claude-93fd5500-to-1.0.5-UNSIGNED.zip` (23,562,462 B), plus `portal-draft.json`. Recovery is not shipped.
- Workflow `.github/workflows/deathui-9-1.0.5.yml` rebuilds the image from the 1.0.4 release and uploads it only if the SHA matches.
- Not added: `SUPPORT_SUPER_STEADY_HORIZONTAL_LOCK` exists only in the S26 FE XML, not in the A55 or its mods; it needs a separate on-device test.
- Untested on hardware: 4K60, HDR/HDR10+, every new camera switch.

## 1. Project and architecture

- **DeathUI 9** = the S26 FE **S741BXXS3AZK1** system (Android 17 / One UI 9) running on the Galaxy A55's **A556EXXSABYI4** stock vendor, ODM, kernel and boot chain (Android 15 / One UI 7).
- The payload is **system.img only**. Users keep the stock BYI4 vendor, ODM and boot images. Some fixes therefore deliberately take files from One UI 7 (BYI4), because the system has to run on that vendor.
- Stock A55 One UI 9 captures are a **diagnostic reference only**. That capture also ran a custom kernel, SELinux Permissive and a load average near 20.
- Branches:
  - `deathui-9-a55-followup` is the mainline follow-up branch, at `fe791a9`.
  - `ccr-e5a8ae42-a2aq1u` is the session branch with all work below. It is **not merged**, and merging needs the owner's approval.
- The repo is public, so Actions artifacts are shareable through nightly.link.

## 2. Hard rules (owner's constraints; do not break)

- Keep SELinux **Enforcing**. Never disable SELinux, thermal protection, APEX verification or other security verification to hide errors.
- Do not modify:
  - the firmware base, bootloader, anti-rollback, EFS or calibration
  - other device-specific partitions
  - the stock BYI4 vendor and ODM. Do not replace them with the V7, S26 FE or stock A55 One UI 9 vendor.
- Do not remove packages. Debloating needs a reviewed list.
- APEX changes (NFC, Cast picker) go through the ROM's trusted signing process. Knox Guard is a **separate** issue from APEX signing.
- Make no hardware-functionality claims before tester results.
- Don't re-download verified multi-GB assets unnecessarily.
- Preserve every existing fix. Review the diff against `fe791a9`: currently it only adds lines, except deliberate edits to the combined workflow and the repacker.
- Never put the owner's personal data in requests to outside services.

## 3. Current tester build

| Item | Value |
| --- | --- |
| Run | [47591628147](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47591628147) (combined test workflow), commit `5bc8706` |
| Download | https://nightly.link/DeathThoughts/deathui-v7-audit/actions/runs/47591628147/DeathUI9-A556E-BYI4-wifi5g-test.zip |
| Artifact | `DeathUI9-A556E-BYI4-wifi5g-test`, id 15963416562, 6,616,693,114 bytes, expires 2026-12-20 01:17 UTC |
| system.img | SHA-256 `93fd5500fbfa7d1ea88f8d8d5e265df7510cc80810c1da994eafd4d5f4a732f2`, 6,616,600,576 bytes (BYI4 capacity 6,937,096,192) |
| Previous tester | `72ddead`, run 47480108643, system.img `5c69ec45fb2cc8df543303f7f39c4a1ea792d9a99aa2f065dc14e9ba510bdc49` |

Artifact contents:
- `system.img`, `SHA256SUMS`, `SYSTEM-IMAGE.size` and `SYSTEM-FILES.sha256`. The last one covers the camera XML, framework.jar, floating_feature.xml, the VINTF manifest and both overlay APKs.
- `BUILD-MANIFEST.txt`, `validate-byi4-on-device.sh` and `wifi-overlay-test.sh`.
- `wifi-overlay/`: overlay APKs, the older-image module zips and `COMPONENTS.sha256`.
- The legacy `SoftapOverlay-wificond-test.apk`. Do not use it with this image.

What the image contains:
- **Correction:** this image has **no 4K60**. The workflow set `V7_UHD60` only for pushes to `deathui-9-a55-followup`, so this session-branch build shipped the stock A55 camera XML `2d08a053` without UHD60 rows. Fixed in `c017268`; superseded by 1.0.5 (section 0).
- Otherwise everything from 72ddead: stock A55 camera XML with macro ID 60, the BYI4 SIOP/SDHMS adaptation, VNDK 34, A55 branding, and the experimental BYI4 CNN/HumanAware/OpenCV libraries.
- Plus the Wi-Fi overlays in section 6.

Nothing in it has been hardware-verified yet.

## 4. Pipeline map

- **`.github/workflows/deathui-9-byi4-combined-test.yml`** builds the tester image.
  - It runs on push only when the commit message contains `[build tester]` on `deathui-9-a55-followup` or the session branch, or on `workflow_dispatch` (the `v7_uhd60` input defaults to true).
  - Inputs:
    - Artifact `DeathUI9-A556E-BYI4-stability-camera` from run **47035294060**, artifact id 15685653225, system.img SHA-256 `8bbf0e11e9f4b9925ecea38f5d54e7da276e3b4f0dd4ed5d40c4ae4f4483a444`. It **expires 2026-12-08 04:34 UTC**, after which the build cannot run until the input is re-hosted. Re-hosting is the owner's decision.
    - jadx 1.5.7 from the official GitHub release, with zip SHA-256 `1755e424…ebcbf3` and jar `31d8d8ad…136ecf` verified. The old cached artifact (run 47144627987) expired.
    - erofs-utils 1.8.6 deb from Debian.
    - Optional: component diagnostics artifact run 47477204247, expiring 2026-12-07 04:17 UTC. It is only used to cross-check the Wi-Fi overlayable list.
- **`tools/repack-byi4-camera.py`** rebuilds the EROFS system image from the pinned input. It verifies every changed file, the preserved files, the metadata, the capacity, and `fsck.erofs`.
  - Flags: `--declare-byi4-vndk`, `--stock-byi4-sdhms` + `--smali-jar`, `--stock-recording`, `--v7-uhd60`, `--a55-camera-config`, `--experimental-stock-srib`, `--a55-branding`.
  - **New:** `--system-ext-overlays DIR`.
  - It uses `Erofs` from `tools/merge-system-ext.py` and `file_metadata` from `tools/repack-byi4-stability.py`.
- **`.github/workflows/deathui-9-wifi-overlays.yml`** plus **`tools/build-wifi-overlays.sh`**:
  - KB-size overlay APKs and root-manager modules, which never touch system.img.
  - It runs on pushes that touch the overlay paths.
- **Device scripts**, run from Termux with root:
  - `tools/wifi-overlay-test.sh`: `status`, `install`, `remove`, `fallback on|off`.
  - `tools/validate-byi4-on-device.sh`: read-only captures. `--full-system-hash` must be the first argument.
- **Link format:** `https://nightly.link/DeathThoughts/deathui-v7-audit/actions/runs/<run>/<artifact>.zip`. Query runs with `gh api repos/DeathThoughts/deathui-v7-audit/actions/runs/<id>/artifacts`.

## 5. Changes this session (session branch, base `fe791a9`)

| Commit | Change |
| --- | --- |
| `4c37991` | `inputs/wifi-band-a55/`, `inputs/wifi-wificond-only/`, `inputs/wifi-overlayable/WifiCustomization.txt`, `tools/build-wifi-overlays.sh`, `tools/wifi-overlay-module/{update-binary,customize.sh}`, `tools/wifi-overlay-test.sh`, overlay workflow |
| `b9536ff` | `tools/validate-byi4-on-device.sh`: build-identity capture, optional exact-size full-partition hash, Wi-Fi resource capture |
| `9f86391` | Fix: absolute overlay output directory. The first CI run 47585513225 failed on it; run 47585578410 passed |
| `8a6fb42` | `tools/debloat-inventory.sh`, `reports/debloat-inventory-donor.tsv` (read-only, 420 APKs) |
| `d5fa5df` | Docs: findings and tester steps |
| `5bc8706` | Overlays built into system.img (`--system-ext-overlays`), non-static wificond fallback (`inputs/wifi-wificond-fallback/`), `fallback on\|off`, duplicate-package guards, validate script reads expected hashes from the artifact, jadx from the official release, artifact renamed with 14-day retention. **Built tester run 47591628147** |
| `f6c8211` | Docs for the new tester |

## 6. Wi-Fi findings and design

- **Root cause of the missing 5 GHz hotspot:**
  - The donor `service-wifi.jar` `ApConfigUtil.updateCapabilityFromResource` sets SoftAP feature bit 64 only if `config_wifi5ghzSupport` **and** `config_wifiSoftap5ghzSupported` are true. The donor default for `config_wifi5ghzSupport` is false.
  - Then the 5 GHz SoftAP channel list stays empty, and `checkSupportAllConfiguration` rejects saved band-2 configurations ("5Ghz band requires HAL support").
  - The DeathUI capability mask was 45 and stock was 109. 109 − 64 = 45, consistent with this gate.
  - The earlier "channel backend only" explanation is superseded.
- **Overlay placement in the image:**
  - `/system/product` in system.img is a symlink to the separate product partition. So the overlays go in **`/system/system_ext/overlay/<Name>/<Name>.apk`**, with owner `0:0`, 0755/0644 and `u:object_r:vendor_overlay_file:s0`, copied from the stock `smartfaceservice_overlay.apk`. This matches plat_file_contexts.
  - The donor `IdmapManager.calculateFulfilledPolicies` grants the `system` policy to system and system_ext packages. The `WifiCustomization` overlayable policy is `odm|product|system|vendor`.
  - Overlay partition order is system, vendor, odm, oem, product, system_ext, `/prism`, carrier, and later entries win. So the static system_ext overlay beats Samsung's product Wi-Fi overlays. Only a CSC `/prism` or carrier overlay could override it, and `status` shows the resolved value.
- **Overlays:**
  - `DeathUIWifiBandA55` (`com.deathui.a55.wifi.band.resources`): static, priority 100, sets only `config_wifi5ghzSupport=true`. Always on.
  - `DeathUIWifiWificondFallbackA55` (`com.deathui.a55.wifi.wificond.fallback.resources`): **non-static**, sets only `config_wificondMigrationEnabled=false` (legacy wificond backend). In a partition without `overlay/config/config.xml`, non-static overlays are disabled and mutable.
    - `wifi-overlay-test.sh fallback on` enables it with `cmd overlay enable`, which persists in `/data/system/overlays.xml`, followed by a reboot. It refuses unless the band overlay is active, Wi-Fi is on and the 5 GHz SoftAP channel list is empty; `--force` overrides.
    - `fallback off` reverts it. No SELinux or init changes are involved.
  - Both are signed with a throwaway CI key per build. That is acceptable for static/system RROs, but hashes change every build.
- **Older images:** use the modules in `wifi-overlay/`: `band`, `wificond` or `band-wificond`, all sharing module id `deathui_wifi_overlay_test`.
  - They install under `/product/overlay`.
  - Magisk mounts them natively. KernelSU ≥ 3.0 and APatch need a mount metamodule such as meta-overlayfs.
  - The helper and `customize.sh` refuse when the image already contains the overlays.
- **Product partition hypothesis (unverified):**
  - The donor `product.img` (SHA-256 `3376a46890600d6c75b445bb6ff56aa43a8d8b8df86cca6fe3e07cc180c44cbc`) already sets 5 GHz true through `WifiRROverlayApp`. Its `SoftapOverlay` **declares 6 GHz**, which the A55 lacks.
  - The tester log lacks 14 donor-product packages, and the tester's SoftapOverlay equals stock A55's. So the tester probably runs a non-donor product, possibly stock BYI4.
  - `status` records `ro.product.build.fingerprint` to settle this. If the donor product is used, the 6 GHz declaration must be fixed before release.

## 7. Other offline findings (no fixes applied)

- **ISehSem/default wait:**
  - One system_server binder thread (PID 1283, TID 1901) logged "Waited one second for vendor.samsung.hardware.security.sem.ISehSem/default" 1,827 times between 20:52 and 21:23.
  - Chain: `SystemServer` registers `SemService` ("SEC_ESE_Service") unconditionally, then `libsec_sem.so` → `libsec_semTlc.so` → `libsec_semAidl.so`, which calls `AServiceManager_waitForService`.
  - The donor `SemService` hard-codes the S26 FE eSE (`chipVendor="GEMALTO"`, `cosName="UT8.3U"`). `sem_daemon` starts from `sem_early.rc`.
  - The BYI4 vendor declares **no** sem HAL. The donor FCM entry is optional, so this is not a VINTF failure. The stock UI9 log has no ISehSem lines.
  - Remedy, to review: obtain the stock A55 UI9 `SemService` and `libsec_sem*` and mirror its eSE configuration, or return `ERROR_NOT_SUPPORTED` when the HAL is undeclared. No fake HAL, no SELinux relaxation.
- **Bluetooth audio:**
  - The BYI4 vendor declares only `vendor.samsung.hardware.bluetooth.audio` AIDL v2 (`ISehBluetoothAudioProviderFactory/default`).
  - The donor `com.android.bt` `libbluetooth_jni.so` is built against `vendor.samsung.hardware.bluetooth.audio-V2-ndk`, so the versions match.
  - Silent A2DP needs on-device testing: re-pair, then offload on vs off.
- **Debloat:** `reports/debloat-inventory-donor.tsv` lists 381 system and 39 product APKs. 16 persistent apps must stay, 92 share `android.uid.system`, and 39 need libraries. Verify Now Brief, USB OTG, NFC and the Google picker after any removal list is agreed.
- **target2ota** (`DeathThoughts/target2ota` at `9dca637`): **not usable yet.**
  - Its op list starts with `remove_all_groups`, which would delete the BYI4 vendor, ODM and dlkm logical partitions.
  - It flashes any boot, dtbo, vendor_boot, init_boot or recovery images present.
  - It does non-A/B writes on a Virtual A/B device.
  - It needs synthesized target-files.
  - Its prebuilts have unverified provenance.
- **Knox Guard:** the UID 5959 account/SELinux identity fix is staged as a vendor input and not deployed. The kg30 (donor) vs `tlc.kg` v2 (BYI4) HAL mismatch is open. Knox Guard is unrelated to APEX signing.
- **NFC:** the NFCEE null-map patch and the APEX packaging tool are verified offline with fixture keys. They need trusted production keys. APEX verification stays enabled.

## 8. Open issues and next steps (priority order)

1. **Tester results for run 47591628147.** Ask for `wifi-overlay-test.sh status`, `validate-byi4-on-device.sh` (optionally `--full-system-hash`) and the hotspot tests:
   - 5 GHz-only start
   - saved 2.4 + 5 GHz configuration
   - a client joining and passing traffic, with the negotiated frequency

   If channels are still empty, `fallback on`, reboot and retest. Decide from evidence. Mask 109 alone is not a pass.
2. **Before 2026-12-08 04:34 UTC:** the owner decides whether to re-host the stability input (artifact 15685653225) so future builds stay possible.
3. Identify the tester product partition from `identity.txt`. If it is the donor product, address the 6 GHz `SoftapOverlay`.
4. ISehSem: compare with stock A55 files, then make a minimal Enforcing-safe change.
5. Bluetooth silent A2DP: offload on vs off, re-pair.
6. Camera: test regular, macro, UHD60, 50 MP, Portrait, AI Eraser and Photo Editor with the experimental SRIB libraries.
7. Spontaneous RIL drops, fullscreen AOD, CellBroadcast reception, SystemUI jank and GPU warnings. Capture evidence first.
8. Knox Guard compatible backend, and NFC/Cast trusted APEX signing.
9. Recovery and A/B OTA strategy. target2ota needs a vendor-preserving op list first.

## 9. Verification commands

```sh
# Overlays (needs aapt2, zipalign, apksigner, android.jar)
BUILD_TOOLS=... AAPT2=... ANDROID_JAR=... tools/build-wifi-overlays.sh out [--overlayable-apk ServiceWifiResources.apk]
# Syntax
bash -n tools/build-wifi-overlays.sh; sh -n tools/wifi-overlay-test.sh tools/validate-byi4-on-device.sh; python3 -m py_compile tools/repack-byi4-camera.py
# Run/artifact state
gh api repos/DeathThoughts/deathui-v7-audit/actions/runs/47591628147/artifacts --jq '.artifacts[]|"\(.id) \(.name) \(.expires_at)"'
# Diff review
git diff --stat fe791a9..ccr-e5a8ae42-a2aq1u
```

Synthetic EROFS test, used this session:
1. Build a tiny tar containing `/system/system_ext/overlay/smartfaceservice_overlay.apk` (with a `vendor_overlay_file` xattr), the PRESERVE files and the real camera XML.
2. Run `mkfs.erofs --tar=f`.
3. Run `repack-byi4-camera.py ... --system-ext-overlays out`.
4. Check that both APKs read back byte-exact with the template metadata, and that a second run refuses ("refusing to replace existing").

## 10. Known limitations and failures

- The first overlay CI run (47585513225) failed on a relative output path. It was fixed in `9f86391`.
- Overlay APK and zip hashes change every build because of the fresh CI key. Use the `COMPONENTS.sha256` and `SYSTEM-FILES.sha256` from the same artifact.
- The CI log of run 47591628147 shows two `<E> erofs: read inode failed` lines. They are the expected result of the pre-existence check for the new overlay paths.
- `/prism` or carrier overlays could override the band value. Only the device lookup shows the resolved value.
- No result in this report is hardware-verified.
