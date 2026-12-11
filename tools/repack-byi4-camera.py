#!/usr/bin/env python3
"""Apply BYI4 camera and VINTF corrections to a verified stability build."""
import argparse
import gzip
import hashlib
from pathlib import Path
import runpy
import subprocess
import tarfile
import tempfile
import copy
import io
import re
import xml.etree.ElementTree as ET

CAMERA = "/system/cameradata/camera-feature.xml"
FRAMEWORK_MANIFEST = "/system/etc/vintf/manifest.xml"
FRAMEWORK = "/system/framework/framework.jar"
FLOATING_FEATURES = "/system/etc/floating_feature.xml"
SDHMS = "/system/priv-app/SamsungDeviceHealthManagerService/SamsungDeviceHealthManagerService.apk"
VNDK_APEX = "/system/system_ext/apex/com.android.vndk.v34.apex"
VNDK_APEX_SHA256 = "a918c3bac8584b71062712ea0c6cfc55a744ca579a8f46baf48cb73b4fab8b37"
PRESERVE = (
    FRAMEWORK,
    FLOATING_FEATURES,
    "/system/etc/sysconfig/framework-sysconfig.xml",
    "/system/system_ext/etc/selinux/mapping/34.0.cil",
)
SYSTEM_CAPACITY = 6_937_096_192
SOURCE_CAMERA_SHA256 = "b1cf9ebe1573fb8e95d8ec7218de5dcfe92d91ed99007412622ece0820c490cb"
STOCK_SRIB = {
    "libsrib_CNNInterface.camera.samsung.so": "4361c1f7c81175784deba612cb822aa4553e6609cecef84610cde83b4784dae6",
    "libsrib_humanaware_engine.camera.samsung.so": "3a52699e789e8621cac05551b2ce929817dc6c38a07e8325e26a644f94b35268",
    "libOpenCv.camera.samsung.so": "a040f3c2d75958faf8118d535f991d7d28158a02b7846f15d0d02eae0b3acb49",
}


def add_stock_srib(source, directory):
    for name, expected in STOCK_SRIB.items():
        path = f"/system/lib64/{name}"
        original = source.read("--cat", f"--path={path}")
        stock = gzip.decompress((directory / f"{name}.gz").read_bytes())
        if hashlib.sha256(stock).hexdigest() != expected:
            raise ValueError(f"unexpected A556E BYI4 library: {name}")
        # Require an ELF64 little-endian AArch64 shared object at the exact path.
        if original[:6] != b"\x7fELF\x02\x01" or stock[:6] != original[:6]:
            raise ValueError(f"unexpected ELF format: {name}")
        if original[16:20] != b"\x03\x00\xb7\x00" or stock[16:20] != original[16:20]:
            raise ValueError(f"unexpected ELF architecture or type: {name}")
        source.file_overrides[path] = stock


SYSTEM_EXT_OVERLAY = "/system/system_ext/overlay"
SYSTEM_EXT_OVERLAY_REFERENCE = SYSTEM_EXT_OVERLAY + "/smartfaceservice_overlay.apk"
SYSTEM_EXT_OVERLAY_APKS = ("DeathUIWifiBandA55", "DeathUIWifiWificondFallbackA55")


def nid_of(image, path):
    match = re.search(rb"NID:\s*(\d+)", image.read("--path=" + path))
    if not match:
        raise ValueError(f"image path does not exist: {path}")
    return int(match[1])


def exists(image, path):
    try:
        nid_of(image, path)
        return True
    except (subprocess.CalledProcessError, ValueError):
        return False


def system_ext_overlay_entries(source, directory):
    """New files under /system/system_ext/overlay, with the stock overlay metadata."""
    dir_info, dir_mode, _ = source.attributes(nid_of(source, SYSTEM_EXT_OVERLAY), "")
    file_info, file_mode, _ = source.attributes(nid_of(source, SYSTEM_EXT_OVERLAY_REFERENCE), "")
    if not (dir_mode & 0o170000 == 0o040000 and file_mode & 0o170000 == 0o100000):
        raise ValueError("unexpected stock system_ext overlay layout")
    entries = {}
    for name in SYSTEM_EXT_OVERLAY_APKS:
        apk = (directory / f"{name}.apk").read_bytes()
        if apk[:4] != b"PK\x03\x04":
            raise ValueError(f"not an APK: {name}")
        folder = f"{SYSTEM_EXT_OVERLAY}/{name}"
        path = f"{folder}/{name}.apk"
        for candidate in (folder, path):
            if exists(source, candidate):
                raise ValueError(f"refusing to replace existing {candidate}")
        entries[folder] = (dir_info, None)
        entries[path] = (file_info, apk)
    return entries


def emit_new_entries(tar, entries):
    for path, (template, data) in entries.items():
        info = copy.copy(template)
        info.pax_headers = dict(template.pax_headers)
        info.name = "." + path
        if data is None:
            info.type = tarfile.DIRTYPE
            tar.addfile(info)
        else:
            info.type = tarfile.REGTYPE
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def declare_vndk34(xml):
    manifest = ET.fromstring(xml)
    if manifest.tag != "manifest" or manifest.get("type") != "framework":
        raise ValueError("expected a framework manifest")
    if any(ndk.findtext("version") == "34" for ndk in manifest.findall("vendor-ndk")):
        return xml

    position = xml.rfind(b"</manifest>")
    if position == -1:
        raise ValueError("missing framework manifest closing tag")
    # BYI4 requires version 34 without an explicit library list.
    entry = b"    <vendor-ndk>\n        <version>34</version>\n    </vendor-ndk>\n"
    return xml[:position] + entry + xml[position:]


def verify_byi4_vndk(image):
    digest = hashlib.sha256(image.read("--cat", f"--path={VNDK_APEX}")).hexdigest()
    if digest != VNDK_APEX_SHA256:
        raise ValueError("VNDK declaration requires the verified stock BYI4 APEX")


def apply_byi4_siop(source, scripts, stock_sdhms, smali_jar):
    siop = runpy.run_path(str(scripts / "patch-byi4-siop.py"))
    donor = source.read("--cat", f"--path={SDHMS}")
    if hashlib.sha256(donor).hexdigest() != siop["DONOR_SDHMS_SHA256"]:
        raise ValueError("the SIOP model requires the verified donor SDHMS APK")
    features = ET.fromstring(source.read("--cat", f"--path={FLOATING_FEATURES}"))
    model = features.findtext("SEC_FLOATING_FEATURE_SYSTEM_CONFIG_SIOP_POLICY_FILENAME")
    if model != siop["DONOR_PROFILE_NAME"]:
        raise ValueError("unexpected SDHMS model asset selector in the input image")

    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        framework, patched = work / "framework.jar", work / "patched-framework.jar"
        framework.write_bytes(source.read("--cat", f"--path={FRAMEWORK}"))
        siop["patch_framework"](framework, stock_sdhms, patched, smali_jar)
        source.file_overrides[FRAMEWORK] = patched.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("system", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tools", type=Path, required=True)
    parser.add_argument("--source-camera-sha256", default=SOURCE_CAMERA_SHA256)
    parser.add_argument("--declare-byi4-vndk", action="store_true",
                        help="Declare the verified BYI4 VNDK 34 in the framework manifest")
    parser.add_argument("--stock-byi4-sdhms", type=Path, help="Verified BYI4 APK or its extracted model XML")
    parser.add_argument("--smali-jar", type=Path)
    parser.add_argument("--stock-recording", action="store_true",
                        help="Match stock BYI4 recording capability limits")
    parser.add_argument("--v7-uhd60", action="store_true",
                        help="Enable the experimental V7 front and rear UHD60 profiles")
    parser.add_argument("--a55-camera-config", type=Path,
                        help="Use the verified stock A55 XML that restores macro")
    parser.add_argument("--a55-camera-extras", action="store_true",
                        help="Experimental HDR, post-processing and Pro extras on the A55 camera XML")
    parser.add_argument("--experimental-stock-srib", type=Path,
                        help="Directory with the three pinned BYI4 native camera libraries")
    parser.add_argument("--system-ext-overlays", type=Path,
                        help="Directory with DeathUIWifiBandA55.apk and DeathUIWifiWificondFallbackA55.apk")
    parser.add_argument("--a55-branding", action="store_true",
                        help="Use the A55 public name in Samsung settings")
    args = parser.parse_args()
    if (args.stock_byi4_sdhms is None) != (args.smali_jar is None):
        parser.error("--stock-byi4-sdhms and --smali-jar must be supplied together")
    if args.v7_uhd60 and not args.stock_recording:
        parser.error("--v7-uhd60 requires --stock-recording")
    if args.a55_camera_config and not args.stock_recording:
        parser.error("--a55-camera-config requires --stock-recording")
    partial = args.output.with_suffix(".partial")
    if args.output.exists() or partial.exists():
        parser.error("output already exists")

    scripts = Path(__file__).resolve().parent
    erofs = runpy.run_path(str(scripts / "merge-system-ext.py"))["Erofs"]
    metadata = runpy.run_path(str(scripts / "repack-byi4-stability.py"))["file_metadata"]
    patch_config = runpy.run_path(str(scripts / "patch-byi4-camera.py"))["patch_config"]
    dump = args.tools / "dump.erofs"
    source = erofs(dump, args.system)

    camera_xml = source.read("--cat", f"--path={CAMERA}")
    if hashlib.sha256(camera_xml).hexdigest() != args.source_camera_sha256:
        raise ValueError("unexpected camera XML in the stability image")
    source.file_overrides[CAMERA] = patch_config(
        camera_xml, stock_recording=args.stock_recording, v7_uhd60=args.v7_uhd60,
        a55_config=args.a55_camera_config.read_bytes() if args.a55_camera_config else None,
        a55_extras=args.a55_camera_extras)
    if args.declare_byi4_vndk:
        verify_byi4_vndk(source)
        manifest = source.read("--cat", f"--path={FRAMEWORK_MANIFEST}")
        source.file_overrides[FRAMEWORK_MANIFEST] = declare_vndk34(manifest)

    if args.stock_byi4_sdhms:
        apply_byi4_siop(source, scripts, args.stock_byi4_sdhms, args.smali_jar)
    if args.a55_branding:
        patch_brand = runpy.run_path(str(scripts / "patch-a55-branding.py"))["patch_features"]
        source.file_overrides[FLOATING_FEATURES] = patch_brand(
            source.read("--cat", f"--path={FLOATING_FEATURES}"))
    if args.experimental_stock_srib:
        add_stock_srib(source, args.experimental_stock_srib)
    added = system_ext_overlay_entries(source, args.system_ext_overlays) if args.system_ext_overlays else {}
    preserved = tuple(path for path in PRESERVE if path not in source.file_overrides)
    if args.stock_byi4_sdhms:
        preserved += (SDHMS,)

    try:
        with subprocess.Popen(
            [args.tools / "mkfs.erofs", "-zlz4hc,level=12", "-C65536", "--tar=f", partial],
            stdin=subprocess.PIPE,
        ) as mkfs:
            with tarfile.open(fileobj=mkfs.stdin, mode="w|", format=tarfile.PAX_FORMAT) as tar:
                source.emit(tar, source.root(), ".")
                emit_new_entries(tar, added)
            mkfs.stdin.close()
            if mkfs.wait():
                raise RuntimeError("EROFS rebuild failed")
        size = partial.stat().st_size
        if size > SYSTEM_CAPACITY:
            raise ValueError(f"system image is {size} bytes, exceeding BYI4 stock capacity {SYSTEM_CAPACITY}")
        result = erofs(dump, partial)
        for path, expected in source.file_overrides.items():
            if result.read("--cat", f"--path={path}") != expected:
                raise ValueError(f"repacked contents differ from patch: {path}")
        if args.declare_byi4_vndk:
            verify_byi4_vndk(result)
        for path in preserved:
            if result.read("--cat", f"--path={path}") != source.read("--cat", f"--path={path}"):
                raise ValueError(f"stability build file changed: {path}")
        for path in (*source.file_overrides, *preserved):
            if metadata(result, path) != metadata(source, path):
                raise ValueError(f"file metadata changed: {path}")
        for path, (template, data) in added.items():
            info, mode, _ = result.attributes(nid_of(result, path), path)
            got = (info.uid, info.gid, info.mode, info.pax_headers)
            want = (template.uid, template.gid, template.mode, template.pax_headers)
            if got != want:
                raise ValueError(f"added path metadata differs: {path} {got} != {want}")
            if data is not None and result.read("--cat", f"--path={path}") != data:
                raise ValueError(f"added file differs after repack: {path}")
            print(f"Added {path} ({oct(info.mode)} {info.uid}:{info.gid} {info.pax_headers})")
        subprocess.run([args.tools / "fsck.erofs", "--extract", partial], check=True)
        print(f"Verified EROFS system image: {size} of {SYSTEM_CAPACITY} BYI4 stock bytes")
        partial.rename(args.output)
    finally:
        partial.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
