# DeathUI 9 BYI4 follow-up

This branch stages component changes separately from the [nightly Hima tested](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47258179533). That image included A55 branding, the adapted SDHMS policy, VNDK 34 and the V7-style UHD60 camera profiles. It used stock BYI4 vendor/ODM.

## December 5 tester findings and follow-up

- Camera. Hima's stock A55 XML restored macro, streamed from camera ID 60 and avoided the ID 21 crash. The next system build uses that byte-verified XML and optionally adds the two V7-style UHD60 profiles. The combined workflow defaults to UHD60 on manual dispatch. Without UHD60 the output is byte-identical to the tested stock XML. With UHD60 the only added lines are the front and rear recording profiles. Test macro and UHD60 together, and test 50 MP, Portrait and Galaxy AI Eraser separately. The native Portrait and photo-editor failures still require compatible A55 SRIB libraries and models.
- Hotspot. Hima started 2.4 GHz with Wi-Fi sharing on and off. The saved 2.4 + 5 GHz config was rejected when the 5 GHz channel list was empty. His overlay loaded but the Wi-Fi HAL still returned `NOT_SUPPORTED` for `getUsableChannels`. Inspect the exact Wi-Fi module before patching Samsung's saved-band handling. Preserve stock 6 GHz behavior and use the device's capability and country checks. Where startup is stuck, 2.4 GHz only is the tested user setting.
- Radio and audio. Hima observed a RIL restart followed by drops on both SIMs. The clearest replay followed an intentional zygote restart, so capture a spontaneous cellular drop before changing radio startup. Re-pair the headset after `PIN_OR_KEY_MISSING`. If it pairs and local audio is silent, compare A2DP offload enabled and disabled on the same headset.
- Health and performance. Shady's six-minute log showed normal SDHMS sampling and a repeated missing `ISehSem/default` service wait. Trace the caller under Enforcing. GPU polling warnings belong to the running kernel. Keep the GMS AutoLock exception separate from the local-network picker.
- Release checks. Hima requested debloating. Define the removable packages against a dependency inventory and verify Now Brief, USB OTG, NFC and the Google picker behavior afterward. Recovery OTA staging in the ROM is tracked separately from the recovery's own Updates screen.

The component diagnostics workflow extracts the exact Wi-Fi APEX and available SRIB libraries from the pinned system artifact and checks the camera output before a full repack. The follow-up branch builds a full system image only on manual dispatch.

## Stock BYI4 component comparison

- The supplied component archive passed its SHA-256 manifest. Its system fingerprint identifies A556EXXSABYI4 on Android 15. The split `super` release currently starts with the S741B Android 17 donor system. The Wi-Fi APEX recovered from that release matches the Wi-Fi APEX extracted from the current DeathUI build input byte for byte.
- Both Wi-Fi modules fall back from a null HAL channel result to `WifiNative.getChannelsForBand`. Stock sends that call through `WifiCondManager` and the donor uses `Nl80211Native`. Both then filter channel results against the configured list. The stock A55 and nightly SoftapOverlay APKs from Hima's archive are byte-identical, including their channel-149 setting. The donor's `WifiApConfigStore` also rejects unsupported saved bands during validation before a SoftAP start. Compare the fallback channel output and resolved overlays before changing channel selection. For the saved-band repair, preserve the user's security mode and the device's regulatory checks.
- All three stock SRIB libraries differ from the donor. The stock CNN and HumanAware libraries resolve the three strong CNN imports used by the stock HumanAware library in the supplied pair. The donor HumanAware library's four CNN imports also exist in stock, but symbol resolution alone cannot validate C++ object layouts or the model runtime. Stock MQA additionally switches OpenCV and C++ runtime dependencies relative to the donor and was absent from the captured Portrait stack. Test the CNN/HumanAware pair independently after checking their shared OpenCV dependency and models.
- [Component validation](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47477204247) passed against the exact system input and produced the macro plus UHD60 XML with SHA-256 `351f6529a18ab2373378acf784678bdc6731e24da9644254767c9d9ee8c5c92d`. The artifact is a component test, with a device test still pending.

The second BYI4 archive checksums and fingerprint match. The stock OpenCV library exports all OpenCV symbols directly imported by the stock CNN, HumanAware and MQA libraries (73, 119 and 32 respectively). This supports keeping the stock CNN, HumanAware and OpenCV libraries together for an isolated Portrait test. It leaves runtime object and model compatibility open. The archive also supplies stock Camera 15.0.03.61 and Photo Editor 3.6.23.22. Preserve the newer donor features while testing the narrower native change. The second archive did not contain a stock Bluetooth APK or APEX.

The verified stock `wificond` binary exposes the 5 GHz non-DFS query. The donor `WifiInjector` uses direct `nl80211` when `config_wificondMigrationEnabled` is true, which is the donor default. It also uses direct `nl80211` if the `init.svc.wificond` property is empty. On Hima's build that service property was `running`. The donor declares the migration boolean under the existing `WifiCustomization` overlay policy. A test changing only that boolean could compare the two backends while retaining country and band handling. Hima's missing-wiphy-index warnings were for scanner bands 8 and 16, not for 5 GHz. Use `cmd wifi get-nl80211-channels-mhz 5` and `cmd wifi get-allowed-channel -b 6` to distinguish the enumerated 5 GHz frequencies from the AP capability list in `dumpsys wifi` before changing the production module.

The subsequent Wi-Fi capture reported both shell queries failing while Wi-Fi was disabled and the active Wi-Fi controller had no interfaces. It cannot establish the 5 GHz channel list. The combined tester archive includes a separate product RRO that changes only `config_wificondMigrationEnabled` in the stock overlay resources. Its CI signing certificate is for component testing. The system image includes the verified stock CNN, HumanAware and OpenCV libraries together as a native camera experiment. The repacker verifies hashes, ELF architecture, readback and file metadata. Verify the regular camera, macro, UHD60, Portrait and Photo Editor on the A55 before treating the native change as stable.

The supplied stock One UI 9 capture reports a live Wi-Fi client, driver country `VN`, and 5 GHz SoftAP channels 149, 153, 157, 161 and 165. Its capability mask is 109 versus 45 in the DeathUI capture. The delta is the 5 GHz SoftAP support bit. The stock capture shows zero active SoftAP managers, so association and forwarding were not recorded. The DeathUI capture had Wi-Fi disabled and its earlier capabilities used country `PH`. Compare with the same country and Wi-Fi state before attributing the channel difference to the backend. Keep stock 6 GHz policy.

| Area | Verified result | Deployment status |
| --- | --- | --- |
| Knox Guard and SELinux | The failing process is assigned UID 5959. The runtime resolves it as `oem_5959`, while the signed package's donor seapp rule expects `vendor_kg` and selects `kg_app`. The S741B vendor partition recovered from the release contains the original passwd and group entries for 5959. The BYI4 merge adds only those records and refuses UID/GID and name collisions. | Staged as a vendor input. The account repair addresses the context lookup. The separate KG30 client-to-HAL incompatibility remains open. The stock BYI4 HAL is `vendor.samsung.hardware.tlc.kg` and the donor framework uses `vendor.samsung.hardware.kg30`. On-device enforcement and enrollment need independent verification. |
| NFC | `SecNfc` calls the framework API. The active NFC service passes through the native null return while NFC is enabled. The framework fix retains non-null results and uses the API's existing empty-map fallback. The exact DEX was assembled, disassembled and incorporated into a rebuilt NFC services APEX in a local fixture. The ext4 image passed `e2fsck`, the AVB hashtree and payload signature verified, and the aligned APEX container passed APK Signature Scheme v3 verification with a distinct local test key. The embedded APK and core manifests were preserved. | Production APEX signing and the ROM's trusted key integration are pending. Test activation and bootclasspath, tag reads, HCE and Secure Element routing on hardware. An empty result only indicates that the caller has no active endpoints to enumerate. |
| CellBroadcast | The live boot log shows two initial configuration failures while telephony initializes. The radio then acknowledges GSM broadcast config and activation on both SIM slots. The earlier background-service crash remains in historical Dropbox records. | The live trace already shows startup recovery. Emergency-alert reception remains a device test. |
| Samsung Health | The recorded package is `com.sec.android.app.shealth`. Full logs and nested archives have package activity but no matching crash stack. | New live capture reached HomeSaSignInActivity and stayed open. No confirmed Samsung Health crash; do not patch the APK. The missing icon and post-login features remain separate tests. |
| Wi-Fi | The driver exposes 2.4 GHz and 5 GHz. The initial null country transitions through the CSC default `ID`, then telephony changes the driver country to `EG`. The service updates its channel list afterward. The remaining wiphy warnings refer to the other band IDs. | Verify association and negotiated frequency on a 5 GHz AP. Preserve stock BYI4 Wi-Fi firmware and regulatory data. |
| Toggles and display | Recovered the V7 `floating_feature.xml` directly from the system image in the release. Both V7 and the Android 17 donor use optical under-display fingerprint, disable Privacy Display, and advertise desktop windowing independently of Samsung DeX. V7 advertises fullscreen AOD. The donor disables fullscreen AOD. The donor defaults to local HBM and the existing BYI4 patch aligns it to V7's legacy HBM path. | Current fingerprint adaptation remains appropriate. Fullscreen AOD needs a supported display path and hardware validation before changing the flag. |
| Branding | The donor floating-feature value `Galaxy S26 FE` changed to `Galaxy A55 5G`. Checked the XML diff, idempotence, failure on foreign values and exact readback through the system EROFS repacker. | Included in the nightly. The device also has a separate donor FCC ID value and may have a user-set Bluetooth name. Verify the stock regulatory identifier before editing it. |

The V7 floating-feature XML SHA-256 is `a478082eea3ffa8acdc23baacfc5fbc5c718080b1fb7662b5a0333175c02c7a8`. The recovered One UI 9 XML SHA-256 is `09d3f91bd811175270576f00c5e54fdbcab4000beb3b52b1dce0032438e7aa73`. The V7 and S741B extracts were recovered using partial release reads.

## Next combined build / handoff

- Baseline already built: [run 47182848164](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47182848164), commit `ce9e59ef8dd28e03cbfc1f7153419e997331e492`, system.img SHA-256 `35539077a2b19ea2ab9057e27504b9572d29437dbad6034efa1c489e9e2470be`. This is NOT the new follow-up image.
- New log (samsung-health-live.txt) repeats the SDHMS DEX enum failure. Confirm the tester's exact system image before treating it as a regression of the candidate. The SIOP patch now additionally checks the adapted XML against the verified SHA-256 and refuses layouts where scratch registers alias method parameters. No thermal threshold tuning or SDHMS disabling.
- Workflow now includes the tested A55 public branding path. It remains system-only and does not deploy the vendor account patch or NFC APEX.
- NFC: locate the active donor APEX, establish authorized production payload/container signing and the corresponding trusted build keys. Do not disable APEX verification. Run boot, tag, HCE and secure-element tests; null-map normalization is not proof of functional NFC.
- Knox Guard / SELinux: use stock BYI4 vendor/ODM, investigate legitimate version-compatible service/HAL interfaces and correct enforcing labels. Do not suppress enrollment, authorization, integrity checks, or SELinux enforcement. The staged account records alone do not resolve KG30.
- Camera: test front/rear SDR recording, JPEG, stabilization and lens switching; obtain actual video and native crash evidence if needed. Keep stock capability flags.
- CellBroadcast: verify with an authorized test alert; no code change based solely on historical/transient errors.
- Wi-Fi: verify 5 GHz association and country/channel state; do not force unsupported bands or regulatory changes. Toggles/AOD: compare resource gating and actual display capabilities before enabling; preserve existing fingerprint path.
- On-device smoke test: `su -c '/system/bin/sh /sdcard/Download/validate-byi4-on-device.sh'` after copying tools/validate-byi4-on-device.sh to Downloads. Review captured data for personal identifiers before sharing. This is read-only and does not clear logs.
- Do not claim device validation from successful offline compilation. Do not launch a new multi-GB build until remaining integration decisions are reviewed. The follow-up commits and diagnostics have not undergone CI or hardware testing yet.

## Follow-up offline verification

- **SDHMS and build identity.** Recovered the pinned framework and signed SDHMS APK. Reassembled the framework DEX using the workflow's BYI4 XML, then independently decrypted the model asset from the assembled bytecode. It matches the pinned adapted policy. Every other framework JAR entry was byte-identical. The patch now performs the decryption check during assembly and rejects a changed payload. The combined workflow exports `SYSTEM-FILES.sha256` for comparison with `build.txt` from the tester, including framework JAR, floating features and the VINTF manifest. Initialization and thermal protection still need verification on hardware after matching those hashes.
- **NFC.** Artifacts from the component-diagnostics run supplied the original `com.android.nfcservices.capex`. The new packaging tool reproduces the verified NFCEE patch from this pinned CAPEX, stages its ext4 payload, compares every file's contents, modes, owners and xattrs, and checks that only `framework-nfc.jar` changes. It verifies the AVB hashtree, payload key fingerprint, container certificate fingerprint, v3 signature and 4096-byte payload alignment. The resulting uncompressed `.apex` was verified offline with distinct fixture keys. A wrong expected container fingerprint was rejected and produced no output.
- **Knox Guard and SELinux.** Rechecked the recovered compatibility matrix and stock vendor manifest. The donor uses `vendor.samsung.hardware.kg30.ISehKg30/default` and stock BYI4 declares `vendor.samsung.hardware.tlc.kg.ISehKg/default` at version 2. The previously staged UID/GID correction addresses identity lookup. Restoring service functionality requires a genuine compatible Samsung backend and matching framework/JNI/HAL contracts. No policy relaxation, vendor update or build deployment was applied.
- **Camera, branding and protected fixes.** The recovered camera configuration repatches to the exact workflow output digest `4b6be1b741ae61c9dcb8a3ea2b5d649481b288e9b64d88af4a09f0cb34336b02`. The recorded HDR10/HLG overrides are off. The branding test changes only the public name and is idempotent on the recovered floating features. These checks leave camera hardware validation, VNDK 34 activation and the existing fingerprint path in the usual system test.
- **Device evidence.** The read-only smoke test now captures the active NFC framework hash and SELinux file label, the display and camera dumps and the current Quick Settings tile list. It also saves logcat errors separately from sampled events. Use those results to compare a real 5 GHz connection, AOD display modes and Quick Settings behavior. Enable fullscreen AOD only after demonstrating support on the A55 display. CellBroadcast still requires an authorized alert test and Samsung Health remains unpatched.

### Build a signed NFC staging APEX

Run with `avbtool`, `apksigner`, `debugfs`, `e2fsck`, OpenSSL and Java on PATH. Use the payload and container signing keys approved by the target ROM. The two fingerprints must come from that build's trusted key configuration. Keep private keys local.

```sh
python3 tools/build-byi4-nfc-apex.py com.android.nfcservices.capex com.android.nfcservices.apex \
  --smali-jar /path/to/jadx-all.jar \
  --payload-key /path/to/apex-payload.pem --payload-pubkey-sha256 TRUSTED_AVB_PUBKEY_SHA256 \
  --container-key /path/to/apex-container.pk8 --container-cert /path/to/apex-container.x509.pem \
  --container-cert-sha256 TRUSTED_CONTAINER_CERT_SHA256
```

The staging output requires production trust integration, module activation and bootclasspath verification before inclusion in the combined image. Verify the original CAPEX is the active module on the exact baseline. The combined system workflow still contains the stock NFC module. No additional system image was generated in this follow-up.

## Camera recording modes and hotspot report

- The SM-A556E stock recording maximum is UHD at 30 fps. The previous camera adaptation left the donor's 8K and high-frame-rate UHD entries enabled. The new recording patch disables those entries for the front and rear cameras, including cropped variants and the Pro Video 8K flag. The exact workflow input produced XML SHA-256 `b95aa0569df86b59e3b768dcb59905fd99213d842265a522c630a9c6cc0bb37f`. The XML comparison against the previous output found ten capability switches and no other changes. UHD30, other recording profiles, snapshot sizes and portrait zoom settings were preserved.
- Hima captured the ID 21 camera failure and the separate native Portrait crash. The hotspot report also captured startup rejection of a saved 2.4 + 5 GHz band selection. BYI4 declares the AIDL hostapd service. The smoke test captures tethering state and SoftAP/hostapd events to distinguish a startup failure from a later client or routing failure.
- Extracted the V7 system camera XML from `DeathUI-V7.zip.001` in the BYI4-OTA release. Its SHA-256 is `bb59f8db2c7fb53a2fb001fce6d586e921379b5b9408b9e8fa605d97a3bbad0e`. It enables front and rear 3840×2160 at 60 fps, uses a 1920×1080 preview and turns off front-camera VDIS in that mode. It has no 8K resolution rows or Pro Video 8K flag. The manual workflow input `v7_uhd60` selects the experimental 4K60 adaptation and pins its output hash. Only the two standard 4K60 profiles change relative to the default XML. The 8K and HDR10/HLG modes remain disabled. Verify an original recorded file and frame timestamps on-device before considering the 4K60 test successful.

## Shady's camera and network recordings

| Clip | Observation |
| --- | --- |
| `9794.mp4` | UHD60 is selected at 0:09 and the video preview stays blurred while the controls remain responsive. After clearing Camera data, the preview recovers in FHD30. Selecting 8K30 at 0:40–0:41 produces “Couldn't save recording.” The Hotspot card briefly appears in Recents with the toggle off. The clip lacks a client association or traffic test. |
| `9792.mp4` | Roblox reports “Unable to contact server” at 0:55 with Wi-Fi off and mobile data enabled on TNT. It reaches its sign-in screen by 1:29 after Wi-Fi connects. This establishes the difference between the two connections for this launch. Cellular browsing, gameplay, and the cause of the timeout are still unverified. |
| `9793.mp4` | A 12 MP photo appears in Gallery and opens in the Galaxy AI editor after sign-in. During the same 08:44 local minute, the round 2 log records a native write SIGSEGV in `com.sec.android.mimage.photoretouching`. The stack goes through `LvmUtility_isHumanSeg`, `SRIBCnnCLATNet::Run`, and `checkForErrors` into `memset`. This identifies a Photo Editor crash in the human-segmentation path. The exact editor action and the cause of the invalid write remain open. |

The camera clip predates the V7-style profile test and supplies no original 4K60 or 8K recording for stream verification. Test the experimental UHD60 profile in SDR and retain a saved sample if it works. Keep 8K disabled pending evidence of a working profile.

Run the on-device validation script with Wi-Fi off to compare Roblox against a browser on cellular. In a separate capture, enable the 2.4 GHz hotspot and check whether a second device sees it, joins it, and can load a page. The script captures connectivity, tethering, and camera state before and after the reproduction window and collects matching radio and encoder events. Review captures for private details before sharing.

## Round 2 Bluetooth media and local-network picker

- The earbuds paired and reached an active A2DP media route with SBC. At 09:04:48 and 09:05:08 the Samsung hardware-offload session was created. The audio HAL then reported that the route was not ready and that its stream had not started. The log also shows a parallel software-encoding session, so a hardware-offload defect remains a hypothesis. Test a local audio file with Developer options → Disable Bluetooth A2DP hardware offload on, restart, reconnect and repeat. The smoke test records the offload properties, Bluetooth profiles and audio-policy route.
- The dialog is Android's `NsdPickerActivity` and repeatedly accompanies discovery of `_googlecast._tcp.local` while Spotify is active. [Connectivity source patch](patches/connectivity-deny-gms-cast-picker.patch) rejects only Google Play services Cast discovery that would launch the picker, using the existing permission-failure callback before opening the dialog. Requests that can already discover without a picker and requests from other callers retain their existing behavior. Disabling the picker activity alone is unsafe because the matched Android 17 launch path calls `startActivityAsUser` without catching a missing activity.
- The patch applies to AOSP Connectivity `android17-qpr2-release`. The DeathUI image uses a prebuilt tethering APEX. Deployment requires matching its service bytecode, rebuilding or patching the service and signing the resulting APEX with the target ROM's trusted signing setup. The ROM artifact still contains the original service.

## December 6 Wi-Fi overlay test round and offline findings

Session branch `ccr-e5a8ae42-a2aq1u`, based on `fe791a9`. Nothing in this round builds or repacks a system image, changes the firmware base, or merges into `deathui-9-a55-followup`. Stock A55 One UI 9 data is a diagnostic reference only. That capture ran a custom kernel, SELinux Permissive and a load average near 20. Hardware functionality remains unverified until testers confirm it.

### 5 GHz SoftAP: corrected explanation

The earlier note above attributed the empty 5 GHz SoftAP channel list to the channel backend alone. That is incomplete:

- The donor `service-wifi.jar` sets SoftAP feature bit 64 (5 GHz) in `ApConfigUtil.updateCapabilityFromResource` only when `isSoftApBandSupported(2)` is true. That requires both `config_wifi5ghzSupport` and `config_wifiSoftap5ghzSupported`.
- The donor default for `config_wifi5ghzSupport` is `false`. When the band is unsupported, the 5 GHz SoftAP channel list is never filled. `checkSupportAllConfiguration` then rejects any saved configuration containing band 2 with "5Ghz band requires HAL support".
- Mask 45 = 109 − 64, so the observed masks are consistent with that resource gate. Stock A55 resolves `config_wifi5ghzSupport=true`.
- Mask 109 after a fix would be an *expected* result only. A pass needs the 5 GHz channel list, a 5 GHz start, the saved 2.4 + 5 GHz configuration accepted, and a client joining and passing traffic.

### Separate overlay test modules

Two independent static RROs target `com.android.wifi.resources` / `WifiCustomization` at priority 100. Each changes exactly one key. The build asserts this, and asserts the two share no key.

| Module zip | Overlay package | Key |
| --- | --- | --- |
| `deathui-wifi-overlay-band.zip` | `com.deathui.a55.wifi.band.resources` | `config_wifi5ghzSupport=true` |
| `deathui-wifi-overlay-wificond.zip` | `com.deathui.a55.wifi.wificond.resources` | `config_wificondMigrationEnabled=false` |
| `deathui-wifi-overlay-band-wificond.zip` | both | both |

- **Coexistence.** The modules only add new paths, `/product/overlay/DeathUIWifi{Band,Wificond}A55/`. No Samsung APK is replaced, so there is no duplicate package name and no signature conflict. `inputs/wificond-test/` is unchanged and not shipped.
- **Overlayable.** The `WifiCustomization` policy is `odm|product|system|vendor` and contains both keys. `inputs/wifi-overlayable/WifiCustomization.txt` is the `aapt2 dump overlayable` of the donor `ServiceWifiResources.apk` (SHA-256 `9cf5557a…4373`, from `com.android.wifi.capex` `379d3dce…dc23`). CI re-verifies it against the artifact while that artifact exists.
- **Labels.** Android 17 `plat_file_contexts` maps `/(product|system/product)/overlay(/.*)?` to `system_file`. The donor product overlays are `system_file`, `0:0`, 0755/0644, and the module sets the same values.
- **Precedence** (donor `OverlayConfig`):
  - Partition order is system, vendor, odm, oem, product, system_ext, `/prism`, carrier. `/product/overlay/partition_order.xml` can override it.
  - In a partition **without** `overlay/config/config.xml`, static overlays are enabled and immutable, ordered by target, then priority, then path.
  - In a partition **with** that file, unlisted overlays default to **disabled** and mutable. The donor product has no `config.xml`. The status helper records the device's actual files.
  - A system_ext or `/prism` (CSC) overlay on the same key would still win over product. The status lookups show the resolved value.
- **Root managers.** Magisk mounts module `system/product` natively. KernelSU ≥ 3.0 and APatch need a mount metamodule such as meta-overlayfs ([KernelSU](https://kernelsu.org/guide/metamodule.html), [meta-overlayfs](https://modules.kernelsu.org/module/meta-overlayfs), [APatch](https://apatch.dev/meta-module.html)). Without one the module installs but is **not mounted**, and `status` reports exactly that.
- **Install safety.**
  - `customize.sh` aborts unless the vendor fingerprint is `a55x … A556EXXSABYI4`.
  - It aborts if a target path already exists from anything other than this module.
  - All variants share the module id `deathui_wifi_overlay_test`. The managers stage a fresh `modules_update` copy, so switching variants leaves no stale files.
  - The helper checks the zip SHA-256 against `COMPONENTS.sha256` from the same artifact and refuses when no Magisk/KernelSU/APatch command is found.
- **Workflow.** `.github/workflows/deathui-9-wifi-overlays.yml` builds only these KB-size components. The combined system workflow is not modified, so these changes cannot trigger a system build.
  - First run [47585513225](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47585513225) failed: a relative output path broke after `cd`. This was fixed in `9f86391`.
  - Run [47585578410](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47585578410) passed, including the overlayable cross-check against the donor APK. [Artifact `DeathUI9-A55-wifi-overlay-test`](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47585578410/artifacts/15959983101), retained until 2027-01-05.
  - Each build uses a fresh throwaway signing key, so zip hashes differ between runs. Always verify against the `COMPONENTS.sha256` in the same artifact.

### Which product partition do testers run? (hypothesis, unverified)

The donor `product.img` (SHA-256 `3376a468…0c44cbc`, donor product plus `set-a55-device.py`) contains:
- `WifiRROverlayApp.apk` (`com.samsung.android.wifi.resources`), which already sets `config_wifi5ghzSupport=true` and `config_wificondMigrationEnabled=false`
- `P2pAwareOverlay`, h2e, wifilock and other Wi-Fi RROs
- a `SoftapOverlay` that **declares 6 GHz**: `config_wifi6ghzSupport`, `config_wifiSoftap6ghzSupported`, LOHS 6 GHz, 6g channel list 1–233. The A55 has no 6 GHz radio.

Evidence that the logged tester device runs something else:
- In the DeathUI log (`deathui9-test.zip`), 14 donor-product packages that appear in the stock UI9 log never appear: the main Wi-Fi overlay, h2e, p2paware, wifilock, the telecom UI RRO, safety center, verifier and others.
- The tester's SoftapOverlay was byte-identical to stock A55's (channel 149, no 6 GHz).

So that device most likely runs a non-donor product, possibly stock BYI4. `wifi-overlay-test.sh status` records `ro.product.build.fingerprint` and `/product/etc/build.prop` to settle this. If testers do flash the donor product, its 6 GHz declaration is a separate issue to fix before release. Nothing was changed for it this round.

### Build identity check

`tools/validate-byi4-on-device.sh` now always writes `build-identity.txt`, and all earlier captures are kept. It contains:
- slot, dynamic-partition and Virtual A/B properties
- product, system_ext and vendor fingerprints
- the mounts, the `/dev/block/mapper` listing, `dmctl` table and `snapshotctl dump` where available, and the snapshot-boot marker
- MATCH or "DIFFERS (needs review)" for the four tester file hashes: camera XML, framework.jar, floating_feature.xml, VINTF manifest

The optional `--full-system-hash`:
1. Resolves `/dev/block/mapper/system$slot`.
2. Requires a block device of at least 6,616,592,384 bytes.
3. Reads exactly 1,615,379 4 KiB blocks and confirms `dd` reported that count.
4. Only then reports MATCH or DIFFERS against `5c69ec45…bdc49`. Anything else is INCONCLUSIVE.

A difference needs review: another build, a pending snapshot or merge, or a modified file can cause it. It is not by itself proof of a wrong build.

### ISehSem/default wait (offline trace, no fix applied)

- **Caller chain.** In the DeathUI log a single system_server binder thread (PID 1283, TID 1901) logged "Waited one second for vendor.samsung.hardware.security.sem.ISehSem/default" 1,827 times between 20:52:45 and 21:23:23. `ctl.interface_start` for that interface failed. The chain:
  - `SystemServer` registers `SemService` ("SEC_ESE_Service") unconditionally.
  - `SemService` loads `libsec_sem.so` → `libsec_semTlc.so` → `libsec_semAidl.so`, which calls `AServiceManager_waitForService` for `ISehSem/default`.
  - The donor `SemService` hard-codes the S26 FE secure element (`chipVendor="GEMALTO"`, `cosName="UT8.3U"`). `sem_daemon` starts at early-boot from `/system/etc/init/sem_early.rc`.
- **BYI4 vendor.** It declares no `vendor.samsung.hardware.security.sem` HAL in any VINTF manifest fragment and ships no service for it. The donor framework matrix lists it as an AIDL HAL, which is optional, so this is not a VINTF boot failure.
- **Stock UI9 reference.** The stock A55 One UI 9 capture contains no ISehSem lines.
- **Impact.** One permanently blocked system_server binder thread, plus log spam. It may contribute to load, but that is unmeasured. The trigger before 20:52:45 is outside the captured buffer.
- **Possible remedies, to review and not applied:**
  - Make the client honour the device's actual eSE configuration, as the stock A55 framework does.
  - Return `ERROR_NOT_SUPPORTED` when the HAL is not declared.

  Either one needs the stock A55 UI9 `SemService` and `libsec_sem*` for comparison first. Do not add a fake HAL or relax SELinux.

### Bluetooth audio HAL (offline check)

- The BYI4 vendor declares only `vendor.samsung.hardware.bluetooth.audio` AIDL **version 2** (`ISehBluetoothAudioProviderFactory/default`). It does not declare `android.hardware.bluetooth.audio`.
- The donor `com.android.bt` APEX `libbluetooth_jni.so` is built against `vendor.samsung.hardware.bluetooth.audio-V2-ndk` and also references the Samsung HIDL 2.0/2.1 provider factories. The AIDL interface version matches.
- The donor framework compatibility matrix does not list the Samsung AIDL HAL. servicemanager accepts it from the device manifest, so this is not a version mismatch.
- The silent-audio report therefore still needs the planned on-device comparison: re-pair after `PIN_OR_KEY_MISSING`, then A2DP offload on vs off on the same headset, with `dumpsys bluetooth_manager` and `media.audio_policy`.

### Debloat dependency inventory (read-only)

`tools/debloat-inventory.sh` produced [reports/debloat-inventory-donor.tsv](reports/debloat-inventory-donor.tsv) from the pinned build-input system (`8bbf0e11…`, including system_ext) and the donor product. It covers 420 APKs (system 381, product 39). For each it records partition, privileged, persistent, `sharedUserId`, required `uses-library`, and the configuration files that name the package.

- **Persistent, do not remove:** systemui, phone, se, the Samsung NFC app, imsservice, networkstack, ons, sdhms, teegris tui_service, sve, mdx, cloptimizer, diagmonagent, tasmanager, intc, and the bixby wakeup service.
- **Shared UIDs:** 92 packages share `android.uid.system`.
- **Required libraries:** 39 packages declare required libraries, most often `samsungkeystoreutils`, `sec_platform_library`, `saiv` and `org.apache.http.legacy`.

No package was removed. Define the removal list against this inventory, then verify Now Brief, USB OTG, NFC and the Google picker on hardware.

### target2ota (reviewed at `9dca637`, not integrated)

It converts a target-files ZIP into a recovery-flashable, block-based full OTA: img2sdat + brotli, a prebuilt aarch64 `update-binary`, signed with the AOSP test key. It is not safe for DeathUI 9 as it stands:

- Its dynamic-partition op list starts with `remove_all_groups` and re-adds only the partitions in the ZIP. A system/product-only package would delete the BYI4 vendor, ODM and dlkm logical partitions.
- It flashes any `boot`, `dtbo`, `vendor_boot`, `init_boot` or `recovery` image present, which would touch the boot chain.
- It writes non-A/B block updates on a Virtual A/B device. That belongs to the separate A/B/OTA task.
- DeathUI produces raw images. `META/misc_info.txt`, `IMAGES/` and `recovery.fstab` would have to be synthesized.
- Its prebuilts and submodules have unverified provenance.

It could later provide a single flashable ZIP, after the A/B investigation and with an op list that preserves the vendor partitions.

### Separate items and expiring inputs

- Knox Guard (UID 5959 identity; kg30 vs `tlc.kg` v2 HAL) is unrelated to APEX signing. NFC and Cast still need the ROM's trusted APEX signing. APEX verification stays enabled.
- Artifact expiry. These cannot be extended from here; re-hosting them is the owner's decision:
  - bytecode tools 15744669639 expired 2026-12-05 15:56 UTC. A verified local jadx copy matches `31d8d8ad…`.
  - component diagnostics 15914681094: 2026-12-07 04:17 UTC.
  - stability baseline 15685653225: 2026-12-08 04:34 UTC.
  - tester ZIP 15915634266: 2026-12-10.
- After 2026-12-08 the combined workflow cannot rebuild without re-hosting its pinned inputs.

### Tester image with the overlays built in (run 47591628147)

- **Build.** At the owner's request the overlays were added to the system image. Commit `5bc8706`, [run 47591628147](https://github.com/DeathThoughts/deathui-v7-audit/actions/runs/47591628147), [nightly.link download](https://nightly.link/DeathThoughts/deathui-v7-audit/actions/runs/47591628147/DeathUI9-A556E-BYI4-wifi5g-test.zip). `system.img` SHA-256 `93fd5500…32f2`, 6,616,600,576 bytes of the 6,937,096,192-byte BYI4 capacity.
- **Placement.** `/system/product` in system.img is a symlink to the separate product partition, so the overlays go in `/system/system_ext/overlay`. Owner, mode and the `vendor_overlay_file` label are copied from the stock `smartfaceservice_overlay.apk` there, matching plat_file_contexts.
  - The donor `IdmapManager.calculateFulfilledPolicies` grants the `system` overlayable policy to system and system_ext packages.
  - system_ext follows product in the overlay partition order, so the static band overlay wins over Samsung's product Wi-Fi overlays. Only `/prism` or carrier overlays come later.
- **Fallback.** The wificond overlay is non-static, so it ships disabled. `wifi-overlay-test.sh fallback on` enables it with `cmd overlay enable`, which is persistent and reversible, and is followed by a reboot. No SELinux or init change is involved.
- **Repacker.** `tools/repack-byi4-camera.py --system-ext-overlays` refuses existing paths and reads both files and their metadata back from the rebuilt EROFS image. The workflow also compares them with `cmp`. A synthetic EROFS test checked readback and the refusal. The `read inode failed` lines in the CI log are the expected result of the pre-existence check.
- **jadx.** The expired jadx artifact was replaced by the pinned official release. Zip SHA-256 `1755e424…cbf3` and jar `31d8d8ad…6ecf` are verified.
- **Payload.** system.img only. The vendor account patch, NFC APEX and Knox Guard changes remain excluded.
- **Status.** Hardware functionality is unverified until testers report.
