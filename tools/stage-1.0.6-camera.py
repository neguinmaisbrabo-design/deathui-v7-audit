#!/usr/bin/env python3
"""Stage the verified 1.0.6 camera files; no device writes or signature changes."""
import argparse, hashlib, json, runpy, shutil, zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
CAM = 'system/cameradata/camera-feature.xml'
FLOAT = 'system/etc/floating_feature.xml'
HDR = 'system/lib64/libhigh_dynamic_range.arcsoft.so'
APK = 'system/priv-app/SamsungCamera/SamsungCamera.apk'
FLOAT_SHA = '25111a3dfc1f39e66cef2b56ffb4e5e43091d80e1c3004ac6c54c2eb69130d34'
OUT_SHA = 'b49e46f17cca9b9b97c4c13f9c5bd8680c8bb7822a32718bb01026d355f69d48'
def digest(data): return hashlib.sha256(data).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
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
    require(digest(apk.read_bytes())==hdr['APK_SHA'],'Unknown Camera APK')
    library=stock.read_bytes()
    require(digest(library)==hdr['LIB_SHA'],'Unknown HDR library')
    with zipfile.ZipFile(apk) as z:
        require(digest(z.read('lib/arm64-v8a/libmpbase.so'))==hdr['MP_SHA'],'Wrong dependency')
        jni=z.read('lib/arm64-v8a/libnode-jni.so')
        require(all(x in jni for x in (b'mfhdr',b'_tag_ARC_HDR_Param_V2',hdr['LIB'].encode())), 'Missing MFHDR wrapper')
    if isolate_localtm:
        tag=hdr['TAG']
        node=ET.fromstring(fixed_xml).find('.//'+tag)
        require(node is not None and node.text.split(',').count('localtm.samsung.v1_1')==1,'Unexpected LocalTM token')
        old=node.text
        new=','.join(x for x in old.split(',') if x!='localtm.samsung.v1_1')
        fixed_xml=fixed_xml.replace(('<'+tag+'>'+old+'</'+tag+'>').encode(),('<'+tag+'>'+new+'</'+tag+'>').encode(),1)
        require(ET.fromstring(fixed_xml).find('.//'+tag).text==new,'LocalTM variant failed')
    out.mkdir(parents=True,exist_ok=False)
    changes={CAM:fixed_video,FLOAT:fixed_xml,HDR:library}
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
