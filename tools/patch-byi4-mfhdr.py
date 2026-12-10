#!/usr/bin/env python3
"""Stage a reversible MFHDR v2 test from the exact BYI4 stock library and donor camera."""
import argparse
import hashlib
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET
import zipfile

TAG = 'SEC_FLOATING_FEATURE_CAMERA_CONFIG_VENDOR_LIB_INFO'
TOKEN = 'mfhdr.arcsoft.v2'
LIB = 'libhigh_dynamic_range.arcsoft.so'
LIB_SHA = '1633f03383dcc7c66961eb1da563258fb41a0a2fd819dc8a7fb08c84469786c0'
APK_SHA = 'fde6a67a22f5f768e6d8b7a3e318183c8043518759bf07ea06a139e367f13df3'
MP_SHA = '6187fbff994699aca4ec22b27aee4b31e758093862135abbe31c6f08d7cb0e0c'
EXPECTED = 'de_flicker.arcsoft.v1,food.samsung.v1,facial_restoration.arcsoft.v1,face_landmark.arcsoft.v2_1,facial_attribute.samsung.v1,ai_clear_zoom.arcsoft.v2,super_resolution_tetra.samsung.v1,human_tracking_hand.arcsoft.v4,fr_tracking.arcsoft.v1,hybridhdr.arcsoft.v1,aebhdr.arcsoft.v1,llhdr.arcsoft.v4,super_night.mpi.v2,aimode.samsung.v3,image_codec.samsung.v2,single_bokeh.samsung.v2,dual_bokeh.samsung.v2,image_enhance.arcsoft.v1,pro_single_rgb.mpi.v1,smart_scan.samsung.v2,swuwdc.arcsoft.v1,selfie_correction.samsung.v2,event_detection.samsung.v2,beauty.samsung.v4,localtm.samsung.v1_1,pro_single_rgb.mpi.v1,ai_isp.samsung.v1,stereo_photo.samsung.v1'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def patch(data):
    root = ET.fromstring(data)
    nodes = list(root.iter(TAG))
    if len(nodes) != 1:
        raise ValueError('Expected exactly one VENDOR_LIB_INFO element')
    expected = EXPECTED + ',' + TOKEN
    if nodes[0].text == expected:
        return data
    if nodes[0].text != EXPECTED:
        raise ValueError('Unknown feature list; inspect before applying')
    old = ('<' + TAG + '>' + EXPECTED + '</' + TAG + '>').encode()
    new = ('<' + TAG + '>' + expected + '</' + TAG + '>').encode()
    if data.count(old) != 1:
        raise ValueError('Unexpected XML serialization')
    result = data.replace(old, new, 1)
    nodes[0].text = expected
    if ET.tostring(ET.fromstring(result)) != ET.tostring(root):
        raise ValueError('Unexpected XML difference')
    return result

def stage(xml, apk, library, output):
    if sha(library.read_bytes()) != LIB_SHA:
        raise ValueError('Not the verified stock BYI4 HDR library')
    if sha(apk.read_bytes()) != APK_SHA:
        raise ValueError('Unknown donor SamsungCamera APK')
    with zipfile.ZipFile(apk) as z:
        if sha(z.read('lib/arm64-v8a/libmpbase.so')) != MP_SHA:
            raise ValueError('Unexpected libmpbase dependency')
        jni = z.read('lib/arm64-v8a/libnode-jni.so')
        if b'mfhdr' not in jni or LIB.encode() not in jni or b'_tag_ARC_HDR_Param_V2' not in jni:
            raise ValueError('MFHDR v2 wrapper not found')
    original = xml.read_bytes()
    patched = patch(original)
    if patch(patched) != patched:
        raise ValueError('Idempotence check failed')
    output.mkdir(parents=True, exist_ok=False)
    cfg = output / 'system/etc/floating_feature.xml'
    dst = output / 'system/lib64' / LIB
    for p in (cfg, dst):
        p.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_bytes(patched)
    shutil.copyfile(library, dst)
    (output / 'floating_feature.original.xml').write_bytes(original)
    (output / 'SHA256SUMS').write_text(''.join(f'{sha(p.read_bytes())}  {p.relative_to(output)}\n' for p in (cfg, dst)))
    print('Staged only; no installation performed:', output)

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('xml','apk','library','output'):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    stage(a.xml, a.apk, a.library, a.output)
