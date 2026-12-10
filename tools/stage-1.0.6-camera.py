#!/usr/bin/env python3
"""Stage the verified 1.0.6 camera files; no device writes or signature changes."""
import argparse, hashlib, io, json, runpy, zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
CAM = 'system/cameradata/camera-feature.xml'
FLOAT = 'system/etc/floating_feature.xml'
HDR = 'system/lib64/libhigh_dynamic_range.arcsoft.so'
APK = 'system/priv-app/SamsungCamera/SamsungCamera.apk'
ISOLATION = 'test-only/floating_feature.localtm-isolation.xml'
ISOLATION_SHA = '830e4a5724775859cf9da5ec3875e39c85270fedd4f55b01edf181347e8da3a6'
FLOAT_SHA = '25111a3dfc1f39e66cef2b56ffb4e5e43091d80e1c3004ac6c54c2eb69130d34'
OUT_SHA = 'b49e46f17cca9b9b97c4c13f9c5bd8680c8bb7822a32718bb01026d355f69d48'
def digest(data): return hashlib.sha256(data).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def camera_apk_check(data, hdr):
    require(digest(data) == hdr['APK_SHA'], 'Unknown Camera APK')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        require(digest(z.read('lib/arm64-v8a/libmpbase.so')) == hdr['MP_SHA'], 'Wrong dependency')
        jni = z.read('lib/arm64-v8a/libnode-jni.so')
        require(all(x in jni for x in (b'mfhdr', b'_tag_ARC_HDR_Param_V2', hdr['LIB'].encode())),
                'Missing MFHDR wrapper')


def localtm_variant(fixed_xml, tag):
    require(digest(fixed_xml) == OUT_SHA, 'Unknown MFHDR XML')
    node = ET.fromstring(fixed_xml).find('.//' + tag)
    require(node is not None and node.text is not None, 'Missing floating feature library list')
    libraries = node.text.split(',')
    require(libraries.count('localtm.samsung.v1_1') == 1, 'Unexpected LocalTM token')
    libraries.remove('localtm.samsung.v1_1')
    new_list = ','.join(libraries)
    old_entry = f'<{tag}>{node.text}</{tag}>'.encode()
    new_entry = f'<{tag}>{new_list}</{tag}>'.encode()
    isolated = fixed_xml.replace(old_entry, new_entry, 1)
    require(digest(isolated) == ISOLATION_SHA, 'Unexpected isolation XML')
    return isolated


def prepare(cam, xml, apk, stock, out, isolate_localtm=False):
    video=runpy.run_path(str(HERE/'patch-byi4-video-hdr.py'))
    hdr=runpy.run_path(str(HERE/'patch-byi4-mfhdr.py'))
    camera=cam.read_bytes()
    fixed_video=video['patch'](camera)
    require(digest(fixed_video)==video['OUTPUT'],'Unexpected camera output')
    original=xml.read_bytes()
    require(digest(original)==FLOAT_SHA,'Unexpected floating features')
    fixed_xml=hdr['patch'](original)
    require(digest(fixed_xml)==OUT_SHA,'Unexpected MFHDR XML')
    camera_apk_check(apk.read_bytes(), hdr)
    library = stock.read_bytes()
    require(digest(library) == hdr['LIB_SHA'], 'Unknown HDR library')
    changes = {CAM: fixed_video, FLOAT: fixed_xml, HDR: library}
    if isolate_localtm:
        changes[ISOLATION] = localtm_variant(fixed_xml, hdr['TAG'])
    out.mkdir(parents=True, exist_ok=False)
    for name,data in changes.items():
        p=out/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data)
    (out/'SHA256SUMS').write_text(''.join(f'{digest(data)}  {name}\n' for name,data in changes.items()))
    (out/'manifest.json').write_text(json.dumps({'variant':'localtm-isolation-only' if isolate_localtm else 'camera-candidate','source':{CAM:digest(camera),FLOAT:FLOAT_SHA,APK:hdr['APK_SHA']},'changes':{name:digest(data) for name,data in changes.items()},'hardware_verified':False,'flashable':False},indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for x in ('cam','xml','apk','stock','out'): p.add_argument(x,type=Path)
    p.add_argument('--isolate-localtm',action='store_true',help='Test variant only: remove LocalTM advertisement, not a release fix')
    a=p.parse_args()
    prepare(a.cam,a.xml,a.apk,a.stock,a.out,a.isolate_localtm)
