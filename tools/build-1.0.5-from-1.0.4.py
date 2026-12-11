#!/usr/bin/env python3
"""Patch the 1.0.4 system image in place into 1.0.5: camera-feature.xml (UHD60 + A55 extras)
and ro.hdeath.rom.version. Nothing else changes. EROFS metadata and filesystem UUID are kept."""
import argparse, hashlib, io, os, pathlib, re, runpy, stat, subprocess, tarfile, uuid
P = pathlib.Path
CAP = 6617055232
BASE_SHA = "be01480349e5a2527776751dd85e5f43378f400df16044b7e41cd9aee4da9262"
CAM = "/system/cameradata/camera-feature.xml"
PROP = "/system/build.prop"
def sha(b): return hashlib.sha256(b).hexdigest()
def fsha(p):
    with p.open("rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()
ap = argparse.ArgumentParser()
ap.add_argument("source", type=P); ap.add_argument("output", type=P)
ap.add_argument("--repo", type=P, required=True); ap.add_argument("--erofs", type=P, required=True)
ap.add_argument("--dump-only", type=P)
a = ap.parse_args()
assert fsha(a.source) == BASE_SHA, "not the 1.0.4 image"
E = runpy.run_path(str(a.repo/"tools/merge-system-ext.py"))["Erofs"]
cam = runpy.run_path(str(a.repo/"tools/patch-byi4-camera.py"))
src = E(a.erofs/"dump.erofs", a.source)
def read(p): return src.read("--cat", "--path="+p)
old_cam, old_prop = read(CAM), read(PROP)
if a.dump_only:
    a.dump_only.mkdir(parents=True, exist_ok=True)
    (a.dump_only/"camera-feature-1.0.4.xml").write_bytes(old_cam)
    (a.dump_only/"build-1.0.4.prop").write_bytes(old_prop)
    print("camera", sha(old_cam)); raise SystemExit
new_cam = cam["patch_image_config"](old_cam, (a.repo/"inputs/a55-camera-uhd60.xml").read_bytes())
s = old_prop.decode()
assert re.search(r"(?m)^ro\.hdeath\.rom\.version=1\.0\.4$", s), "1.0.4 version prop missing"
s = re.sub(r"(?m)^ro\.hdeath\.rom\.version=1\.0\.4$", "ro.hdeath.rom.version=1.0.5", s)
new_prop = s.encode()
changed = {CAM: new_cam, PROP: new_prop}
for p, d in changed.items(): src.file_overrides[p] = d
# Files whose content must not change (spot checks beyond the full-tree compare below).
keep = ["/system/framework/framework.jar", "/system/etc/floating_feature.xml",
        "/system/priv-app/FotaAgent/FotaAgent.apk", "/system/framework/semwifi-service.jar",
        "/system/system_ext/overlay/HDeathSoftap5g.apk",
        "/system/system_ext/overlay/DeathUIWifiBandA55/DeathUIWifiBandA55.apk",
        "/system/system_ext/overlay/DeathUIWifiWificondFallbackA55/DeathUIWifiWificondFallbackA55.apk"]
before = {p: sha(read(p)) for p in keep}
with a.source.open("rb") as f:
    f.seek(1024+24); build_time = int.from_bytes(f.read(8), "little")
    f.seek(1024+48); fsuuid = str(uuid.UUID(bytes=f.read(16)))
# Reproducible output: mkfs.erofs writes the current time into the superblock unless
# SOURCE_DATE_EPOCH is set. Reuse 1.0.4's build time. mkfs clamps newer file mtimes to it,
# so every emitted entry is checked to be no newer (no mtime changes).
env = dict(os.environ, SOURCE_DATE_EPOCH=str(build_time))
newest = [0]
class Tar(tarfile.TarFile):
    def addfile(self, info, fileobj=None, **kw):
        newest[0] = max(newest[0], int(info.mtime))
        return super().addfile(info, fileobj, **kw)
partial = a.output.with_suffix(".partial"); assert not a.output.exists() and not partial.exists()
try:
    with subprocess.Popen([a.erofs/"mkfs.erofs", "-zlz4hc,level=12", "-C65536", "-U", fsuuid,
                           "--tar=f", partial], stdin=subprocess.PIPE, env=env) as proc:
        with Tar.open(fileobj=proc.stdin, mode="w|", format=tarfile.PAX_FORMAT) as tar:
            src.emit(tar, src.root(), ".")
        assert newest[0] <= build_time, f"an mtime ({newest[0]}) is newer than {build_time}"
        proc.stdin.close()
        if proc.wait(): raise RuntimeError("mkfs failed")
    assert 0 < partial.stat().st_size <= CAP, "exceeds system_a"
    dst = E(a.erofs/"dump.erofs", partial)
    for p, d in changed.items():
        assert dst.read("--cat", "--path="+p) == d, p
    for p, h in before.items(): assert sha(dst.read("--cat", "--path="+p)) == h, p
    with partial.open("rb") as f:
        f.seek(1024+48); assert str(uuid.UUID(bytes=f.read(16))) == fsuuid
    subprocess.run([a.erofs/"fsck.erofs", partial], check=True)
    partial.rename(a.output)
    print("camera", sha(old_cam), "->", sha(new_cam))
    print("newest mtime", newest[0], "build_time", build_time)
    print("Verified", a.output, a.output.stat().st_size, fsha(a.output), "uuid", fsuuid)
finally: partial.unlink(missing_ok=True)
