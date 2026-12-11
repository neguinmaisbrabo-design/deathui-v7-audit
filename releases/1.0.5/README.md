**Experimental tester build, untested on hardware.** SM-A556E / BYI4 only.

DeathUI 9 **1.0.5** = the 1.0.4 image with only two files edited in place:
- `camera-feature.xml` (stock A55 `2d08a053` → `3b442ad4`): 4K60 (UHD60) on the back and front cameras; video HDR/HDR10 flags; post-processing and Pro switches taken from two A55 camera mods (mikhailfur/A55_cameratweaks and the XDA v2.1 by PhillipVilla). `CAMERA_SUPPORT_PICTURE_FORMAT` stays false. The A55 post-processing data already in 1.0.4 is kept.
- `build.prop`: `ro.hdeath.rom.version=1.0.5`

Everything else is byte-identical to 1.0.4 (the OTA diff has 4 changed blocks). Vendor, ODM, boot chain and SELinux are untouched.

**Full image:** nightly artifact `DeathUI9-A556E-BYI4-1.0.5-EXPERIMENTAL` (built by `.github/workflows/deathui-9-1.0.5.yml` from the 1.0.4 release, pinned to the SHA below). system.img SHA-256 `f35c48bde7b20bde8a80dff6a19476aeb87e2639458494fc6d6b3660adec0a64`, 6,403,158,016 bytes.

**OTA patches (format 2, UNSIGNED, offline test only):**
- `DeathUI9-1.0.4-to-1.0.5-UNSIGNED.zip`: base 1.0.4 (`be014803…`)
- `DeathUI9-claude-93fd5500-to-1.0.5-UNSIGNED.zip`: base Wi-Fi tester run 47591628147 (`93fd5500…`)

Each patch was replayed and reproduces the 1.0.5 image exactly. The installer refuses to run unless the system SHA matches the base. Recovery is not included. `portal-draft.json` holds metadata for the portal (not published to it).
