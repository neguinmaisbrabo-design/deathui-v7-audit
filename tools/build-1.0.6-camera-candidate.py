#!/usr/bin/env python3
"""Offline camera candidate with opt-in legacy EGL experiment. No OTA, flashing or vendor changes."""
import argparse, copy, hashlib, io, json, os, pathlib, re, runpy, stat, struct, subprocess, tarfile, uuid, zipfile
P=pathlib.Path
BASE='be01480349e5a2527776751dd85e5f43378f400df16044b7e41cd9aee4da9262'
CAP=6617055232
CAM='/system/cameradata/camera-feature.xml'
FLOAT='/system/etc/floating_feature.xml'
PROP='/system/build.prop'
LIB='/system/lib64/libhigh_dynamic_range.arcsoft.so'
APK='/system/priv-app/SamsungCamera/SamsungCamera.apk'
GUI='/system/lib64/libgui.so'
GUI_SHA='f3b80567bb482dc5f2b9ba587b381a08e586f7f05904dd014e336de30bb62bf4'
GUI_PATCH_SHA='dbc7258047cde367058a61ddbec5ab518d863a1399391961ebbe5e480094cd06'
def sha(data): return hashlib.sha256(data).hexdigest()
def fsha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def load_candidate(path, expected, lib_hash, isolation_path, get_isolation, require_isolation):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        need(len(names) == len(set(names)), 'Duplicate candidate archive entries')
        need(archive.testzip() is None, 'Invalid candidate archive')
        hashes = {}
        for name, data in expected.items():
            need(archive.read(name) == data, 'Candidate content mismatch: ' + name)
            hashes[name] = sha(data)
        lib_name = LIB.lstrip('/')
        library = archive.read(lib_name)
        need(sha(library) == lib_hash, 'Wrong HDR library')
        hashes[lib_name] = lib_hash
        isolated = None
        if require_isolation or isolation_path in names:
            isolated = get_isolation()
            need(archive.read(isolation_path) == isolated, 'Isolation candidate mismatch')
            hashes[isolation_path] = sha(isolated)
        manifest = json.loads(archive.read('manifest.json'))
        need(manifest.get('changes') == hashes, 'Candidate manifest entries or digests differ')
        lines = archive.read('SHA256SUMS').decode('ascii').splitlines()
        need(sorted(lines) == sorted(f'{digest}  {name}' for name, digest in hashes.items()),
             'Candidate SHA256SUMS entries or digests differ')
        return library, isolated


def inode_metadata(info, mode):
    return {'mode': f'{mode:06o}', 'uid': info.uid, 'gid': info.gid, 'xattrs': info.pax_headers}


def inventory(image):
    records = {}
    file_inodes = {}

    def visit(nid, path):
        info, mode, size = image.attributes(nid, path)
        record = inode_metadata(info, mode)
        records[path] = record
        if stat.S_ISDIR(mode):
            for child, name in sorted(image.children(nid), key=lambda entry: entry[1]):
                visit(child, path.rstrip('/') + '/' + name)
        elif stat.S_ISREG(mode):
            if nid in file_inodes:
                first_path, digest = file_inodes[nid]
                record['hardlink'] = first_path
            else:
                with subprocess.Popen([image.dump, '--cat', f'--nid={nid}', image.image],
                                      stdout=subprocess.PIPE) as proc:
                    digest = hashlib.file_digest(proc.stdout, 'sha256').hexdigest()
                    need(proc.wait() == 0, 'Could not hash ' + path)
                file_inodes[nid] = (path, digest)
            record.update(size=size, sha256=digest)
        elif stat.S_ISLNK(mode):
            record['target'] = image.read('--cat', f'--nid={nid}').decode('utf-8', 'surrogateescape')
        elif stat.S_ISCHR(mode) or stat.S_ISBLK(mode):
            record['rdev'] = struct.unpack('<I', image.at(image.meta + nid * 32 + 16, 4))[0]
        else:
            raise ValueError('Unsupported EROFS inode type: ' + path)

    visit(image.root(), '/')
    return records


def verify_changes(before, after, replacements, lib_info, lib_data):
    expected = dict(before)
    for path, data in replacements.items():
        expected[path] = dict(before[path], size=len(data), sha256=sha(data))
    expected[LIB] = dict(inode_metadata(lib_info, stat.S_IFREG | lib_info.mode),
                         size=len(lib_data), sha256=sha(lib_data))
    unexpected = sorted(path for path in expected.keys() | after.keys()
                        if expected.get(path) != after.get(path))
    need(not unexpected, 'Unexpected output bytes or metadata: ' + ', '.join(unexpected[:20]))
    return {path: {'before': before.get(path), 'after': after[path]}
            for path in sorted(set(replacements) | {LIB})}


def incremental_tar(source, replacements, lib_info, lib_data):
    def entry(path):
        nid = int(re.search(rb'NID:\s*(\d+)', source.read('--path=' + path))[1])
        name = '.' + path.rstrip('/')
        return source.attributes(nid, name)

    parents = {str(parent) for name in (*replacements, LIB) for parent in P(name).parents}
    layers = io.BytesIO()
    with tarfile.open(fileobj=layers, mode='w', format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(parents):
            info, mode, _ = entry(path)
            need(stat.S_ISDIR(mode), 'Expected a directory: ' + path)
            info.type = tarfile.DIRTYPE
            tar.addfile(info)
        for path, data in sorted(replacements.items()):
            info, mode, _ = entry(path)
            need(stat.S_ISREG(mode), 'Expected a regular file: ' + path)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        tar.addfile(lib_info, io.BytesIO(lib_data))
    return layers.getvalue()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for x in ('source','candidate','output'): ap.add_argument(x,type=P)
    ap.add_argument('--repo',type=P,required=True); ap.add_argument('--erofs',type=P,required=True)
    ap.add_argument('--legacy-egl-experimental',action='store_true',help='Explicit opt-in: unverified H2B DEFAULT fallback; requires Android linker/boot and export tests')
    ap.add_argument('--localtm-isolation',action='store_true',help='Diagnostic only: omit the LocalTM feature token; not a release fix')
    ap.add_argument('--consume-base', action='store_true',
                    help='Use a disposable base copied to the output filesystem for an incremental build')
    a=ap.parse_args()
    need(not (a.localtm_isolation and a.legacy_egl_experimental),'Run LocalTM isolation separately from EGL to avoid confounding the tests')
    need(fsha(a.source)==BASE,'Wrong 1.0.4 source image')
    manifest_path = a.output.with_name(a.output.name + '.manifest.json')
    need(not a.output.exists() and not manifest_path.exists(), 'Output or manifest already exists')
    E=runpy.run_path(str(a.repo/'tools/merge-system-ext.py'))['Erofs']
    video=runpy.run_path(str(a.repo/'tools/patch-byi4-video-hdr.py'))
    hdr=runpy.run_path(str(a.repo/'tools/patch-byi4-mfhdr.py'))
    cam=runpy.run_path(str(a.repo/'tools/patch-byi4-camera.py'))
    staging = runpy.run_path(str(a.repo/'tools/stage-1.0.6-camera.py'))
    src=E(a.erofs/'dump.erofs',a.source)
    def read(p): return src.read('--cat','--path='+p)
    # Reproduce the 1.0.5 camera XML from the exact base, then normalize video HDR.
    expected_cam=video['patch'](cam['patch_image_config'](read(CAM),(a.repo/'inputs/a55-camera-uhd60.xml').read_bytes()))
    expected_float=hdr['patch'](read(FLOAT))
    staging['camera_apk_check'](read(APK), hdr)
    data, isolated = load_candidate(
        a.candidate, {CAM.lstrip('/'): expected_cam, FLOAT.lstrip('/'): expected_float}, hdr['LIB_SHA'],
        staging['ISOLATION'], lambda: staging['localtm_variant'](expected_float, hdr['TAG']),
        a.localtm_isolation,
    )
    if a.localtm_isolation:
        expected_float = isolated
    prop=read(PROP)
    prop_new,count=re.subn(rb'(?m)^ro\.hdeath\.rom\.version=1\.0\.4$',b'ro.hdeath.rom.version=1.0.6',prop)
    need(count==1,'Unexpected version property')
    changes={CAM:expected_cam,FLOAT:expected_float,PROP:prop_new}
    gui_original=read(GUI)
    need(sha(gui_original)==GUI_SHA,'Unexpected libgui in base')
    if a.legacy_egl_experimental:
        fix=runpy.run_path(str(a.repo/'tools/patch-byi4-legacy-present-mode.py'))
        patched=fix['patch'](gui_original)
        need(sha(patched)==GUI_PATCH_SHA and len(patched)==len(gui_original),'Unexpected EGL candidate')
        changes[GUI]=patched
    src.file_overrides.update(changes)
    # The new library must not overwrite a file or symlink already in the base.
    d=src.read('--path=/system/lib64')
    nid=int(re.search(rb'NID:\s*(\d+)',d)[1])
    children=dict((name,n) for n,name in src.children(nid))
    need(P(LIB).name not in children,'HDR destination already exists')
    # Require two existing sibling ArcSoft camera libraries with the same ordinary metadata.
    templates=[]
    for name,n in children.items():
        if name.endswith('.arcsoft.so') and ('hdr' in name or 'dynamic_range' in name or 'photoeditor' in name):
            info,mode,size=src.attributes(n,'./'+LIB.lstrip('/'))
            if stat.S_ISREG(mode) and info.uid==0 and info.gid==0 and info.mode==0o644:
                templates.append(info)
    need(len(templates)>=2,'Insufficient comparable file metadata')
    labels=[x.pax_headers for x in templates]
    need(all(x==labels[0] for x in labels),'Conflicting sibling labels; manual review required')
    need(set(labels[0])=={'SCHILY.xattr.security.selinux'},'Unexpected xattrs; manual review required')
    need(labels[0]['SCHILY.xattr.security.selinux'].rstrip('\x00') in ('u:object_r:system_file:s0','u:object_r:system_lib_file:s0'),'Unexpected library security context')
    info=copy.deepcopy(templates[0]); info.size=len(data)
    need(info.name=='./'+LIB.lstrip('/'),'Unexpected tar path')
    keep=[APK,'/system/framework/framework.jar','/system/framework/semwifi-service.jar',
          '/system/priv-app/FotaAgent/FotaAgent.apk',
          '/system/system_ext/overlay/HDeathSoftap5g.apk',
          '/system/system_ext/overlay/DeathUIWifiBandA55/DeathUIWifiBandA55.apk',
          '/system/system_ext/overlay/DeathUIWifiWificondFallbackA55/DeathUIWifiWificondFallbackA55.apk']
    keep += ['/system/lib64/libvulkan.so','/system/lib64/libnativewindow.so','/system/lib64/libEGL.so','/system/lib64/libcodec2_client.so','/system/lib64/libsfplugin_ccodec.so']
    if not a.legacy_egl_experimental: keep.append(GUI)
    before = inventory(src)
    need(all(p in before and 'sha256' in before[p] for p in keep), 'Missing protected file')
    for path in changes:
        need(path in before and 'sha256' in before[path], 'Missing regular file: ' + path)
    with a.source.open('rb') as f:
        f.seek(1048); timestamp=int.from_bytes(f.read(8),'little')
        f.seek(1072); fsuuid=str(uuid.UUID(bytes=f.read(16)))
    env=dict(os.environ,SOURCE_DATE_EPOCH=str(timestamp))
    temp = a.output.with_name(a.output.name + '.partial')
    manifest_temp = manifest_path.with_name(manifest_path.name + '.partial')
    layer = None
    if a.consume_base:
        original = a.source.lstat()
        need(stat.S_ISREG(original.st_mode) and original.st_nlink == 1
             and original.st_dev == a.output.parent.stat().st_dev,
             'Incremental build needs a disposable regular file on the output filesystem')
        layer = incremental_tar(src, changes, info, data)
    with temp.open('xb'):
        pass
    wrote_manifest = False
    consumed_base = False
    try:
        need(not a.output.exists() and not manifest_path.exists(), 'Output or manifest already exists')
        mkfs = [a.erofs/'mkfs.erofs', '-zlz4hc,level=12', '-U', fsuuid, '--tar=f']
        if layer is not None:
            a.source.rename(temp)
            consumed_base = True
            subprocess.run([*mkfs, '--incremental=data', temp], input=layer, env=env, check=True)
        else:
            with subprocess.Popen([*mkfs, '-C65536', temp],stdin=subprocess.PIPE,env=env) as proc:
                with tarfile.open(fileobj=proc.stdin,mode='w|',format=tarfile.PAX_FORMAT) as tar:
                    src.emit(tar,src.root(),'.')
                    tar.addfile(info,io.BytesIO(data))
                proc.stdin.close()
                need(proc.wait()==0,'Repack failed')
        need(0<temp.stat().st_size<=CAP,'Partition size limit exceeded')
        subprocess.run([a.erofs/'fsck.erofs',temp],check=True)
        dst=E(a.erofs/'dump.erofs',temp)
        after = inventory(dst)
        manifest_changes = verify_changes(before, after, changes, info, data)
        with temp.open('rb') as f:
            f.seek(1072)
            need(str(uuid.UUID(bytes=f.read(16))) == fsuuid, 'UUID changed')
        variant = 'localtm-isolation' if a.localtm_isolation else (
            'camera-plus-legacy-egl' if a.legacy_egl_experimental else 'camera-only')
        size = temp.stat().st_size
        digest = fsha(temp)
        with manifest_temp.open('x') as manifest_file:
            wrote_manifest = True
            json.dump({'variant': variant, 'base_sha256': BASE, 'image_sha256': digest,
                       'image_bytes': size, 'uuid': fsuuid, 'changes': manifest_changes,
                       'build_method': 'incremental' if consumed_base else 'full-repack',
                       'hardware_verified': False}, manifest_file, indent=2)
            manifest_file.write('\n')
        manifest_temp.rename(manifest_path)
        try:
            temp.rename(a.output)
        except OSError:
            manifest_path.unlink()
            raise
        print('EXPERIMENTAL', variant, a.output, size, digest)
    finally:
        # Keep a consumed base under its partial name if repacking or validation fails.
        if not consumed_base:
            temp.unlink(missing_ok=True)
        if wrote_manifest:
            manifest_temp.unlink(missing_ok=True)
if __name__=='__main__': main()
