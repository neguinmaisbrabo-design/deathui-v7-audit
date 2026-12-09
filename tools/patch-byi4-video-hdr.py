#!/usr/bin/env python3
"""Normalize video HDR on the exact DeathUI tester camera XML, without changing photo HDR or modes."""
import argparse
import hashlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

SOURCE = '3b442ad4e04be0383b0132879124ef633a4e27f5102e3d4608dd81fc7e08d488'
OUTPUT = '4c864c3a577dbd05d29e8a9aad5909cfd0ea669aed1f94bab356d89ac0c63743'
FLAGS = {'SUPPORT_VIDEO_HDR', 'SUPPORT_HDR10_PLUS_RECORDING'}
MODE = re.compile(r'(?:BACK|FRONT)_CAMCORDER_RESOLUTION_FEATURE_MAP_(\d+X\d+)(?:_(\d+)FPS)?')


def patch(data):
    digest = hashlib.sha256(data).hexdigest()
    if digest == OUTPUT:
        return data
    if digest != SOURCE:
        raise ValueError('Unknown camera XML: do not apply to a different build')
    root = ET.fromstring(data)
    changed = []
    for node in root.iter('local'):
        name = node.get('name', '')
        mode = MODE.fullmatch(name)
        if name in FLAGS:
            attrs = ['value']
        elif mode:
            attrs = ['hdr10', 'hlg']
            # Stock BYI4 explicitly disallows HDR at UHD30 and FHD60.
            # The experimental UHD60 profile must also remain SDR-only.
            if mode[1] == '3840X2160' or mode[2] == '60':
                attrs.append('hdr')
        else:
            continue
        for attr in attrs:
            if node.get(attr) != 'true':
                continue
            pattern = (rb'(<local\s+name="' + re.escape(name.encode()) +
                       rb'"[^>]*?\s' + attr.encode() + rb'=")true(")')
            data, count = re.subn(pattern, rb'\g<1>false\2', data)
            if count != 1:
                raise ValueError(f'Unexpected XML entry: {name}/{attr}')
            node.set(attr, 'false')
            changed.append((name, attr))
    if ET.tostring(ET.fromstring(data)) != ET.tostring(root):
        raise ValueError('Unexpected XML changes')
    if not FLAGS <= {name for name, attr in changed if attr == 'value'}:
        raise ValueError('Missing global HDR changes')
    if hashlib.sha256(data).hexdigest() != OUTPUT:
        raise ValueError('Output hash mismatch')
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = patch(args.source.read_bytes())
    with args.output.open('xb') as target:
        target.write(result)
    print(hashlib.sha256(result).hexdigest())
