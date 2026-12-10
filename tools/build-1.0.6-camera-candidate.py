#!/usr/bin/env python3
"""Offline camera candidate with opt-in legacy EGL experiment. No OTA, flashing or vendor changes."""
import argparse, copy, hashlib, io, os, pathlib, re, runpy, stat, subprocess, tarfile, uuid, zipfile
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
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for x in ('source','candidate','output'): ap.add_argument(x,type=P)
    ap.add_argument('--repo',type=P,required=True); ap.add_argument('--erofs',type=P,required=True)
    ap.add_argument('--legacy-egl-experimental',action='store_true',help='Explicit opt-in: unverified H2B DEFAULT fallback; requires Android linker/boot and export tests')
    ap.add_argument('--localtm-isolation',action='store_true',help='Diagnostic only: omit the LocalTM feature token; not a release fix')
    a=ap.parse_args()
    need(not (a.localtm_isolation and a.legacy_egl_experimental),'Run LocalTM isolation separately from EGL to avoid confounding the tests')
    need(fsha(a.source)==BASE,'Wrong 1.0.4 source image')
    need(not a.output.exists(),'Output already exists')
    E=runpy.run_path(str(a.repo/'tools/merge-system-ext.py'))['Erofs']
    video=runpy.run_path(str(a.repo/'tools/patch-byi4-video-hdr.py'))
    hdr=runpy.run_path(str(a.repo/'tools/patch-byi4-mfhdr.py'))
    cam=runpy.run_path(str(a.repo/'tools/patch-byi4-camera.py'))
    src=E(a.erofs/'dump.erofs',a.source)
    def read(p): return src.read('--cat','--path='+p)
    # Reproduce the 1.0.5 camera XML from the exact base, then normalize video HDR.
    expected_cam=video['patch'](cam['patch_image_config'](read(CAM),(a.repo/'inputs/a55-camera-uhd60.xml').read_bytes()))
    expected_float=hdr['patch'](read(FLOAT))
    need(sha(read(APK))==hdr['APK_SHA'],'Wrong donor Camera APK')
    with zipfile.ZipFile(io.BytesIO(read(APK))) as z:
        need(sha(z.read('lib/arm64-v8a/libmpbase.so'))==hdr['MP_SHA'],'Wrong mpbase')
    with zipfile.ZipFile(a.candidate) as z:
        need(z.testzip() is None,'Invalid candidate archive')
        need(z.read(CAM.lstrip('/'))==expected_cam,'Camera mismatch')
        need(z.read(FLOAT.lstrip('/'))==expected_float,'Floating feature mismatch')
        if a.localtm_isolation:
            need(sha(expected_float)=='b49e46f17cca9b9b97c4c13f9c5bd8680c8bb7822a32718bb01026d355f69d48','Unknown MFHDR XML')
            token=b',localtm.samsung.v1_1'
            need(expected_float.count(token)==1,'Unexpected LocalTM feature count')
            isolated=expected_float.replace(token,b'',1)
            need(sha(isolated)=='830e4a5724775859cf9da5ec3875e39c85270fedd4f55b01edf181347e8da3a6','Unexpected isolation XML')
            need(z.read('test-only/floating_feature.localtm-isolation.xml')==isolated,'Isolation candidate mismatch')
            expected_float=isolated
        data=z.read(LIB.lstrip('/'))
        need(sha(data)==hdr['LIB_SHA'],'Wrong HDR library')
    prop=read(PROP)
    prop_new,count=re.subn(rb'(?m)^ro\.hdeath\.rom\.version=1\.0\.4$',b'ro.hdeath.rom.version=1.0.6',prop)
    need(count==1,'Unexpected version property')
    changes={CAM:expected_cam,FLOAT:expected_float,PROP:prop_new}
    gui_original=read(GUI)
    need(sha(gui_original)==GUI_SHA,'Unexpected libgui in base')
    gui_meta=None
    if a.legacy_egl_experimental:
        fix=runpy.run_path(str(a.repo/'tools/patch-byi4-legacy-present-mode.py'))
        patched=fix['patch'](gui_original)
        need(sha(patched)==GUI_PATCH_SHA and len(patched)==len(gui_original),'Unexpected EGL candidate')
        changes[GUI]=patched
        gui_nid=int(re.search(rb'NID:\s*(\d+)',src.read('--path='+GUI))[1])
        gui_meta,gui_mode,gui_size=src.attributes(gui_nid,GUI)
        need(stat.S_ISREG(gui_mode) and gui_size==len(gui_original),'Unexpected libgui metadata')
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
    before={p:sha(read(p)) for p in keep}
    with a.source.open('rb') as f:
        f.seek(1048); timestamp=int.from_bytes(f.read(8),'little')
        f.seek(1072); fsuuid=str(uuid.UUID(bytes=f.read(16)))
    env=dict(os.environ,SOURCE_DATE_EPOCH=str(timestamp))
    temp=a.output.with_suffix('.partial')
    need(not temp.exists(),'Partial output exists')
    try:
        with subprocess.Popen([a.erofs/'mkfs.erofs','-zlz4hc,level=12','-C65536','-U',fsuuid,'--tar=f',temp],stdin=subprocess.PIPE,env=env) as proc:
            with tarfile.open(fileobj=proc.stdin,mode='w|',format=tarfile.PAX_FORMAT) as tar:
                src.emit(tar,src.root(),'.')
                tar.addfile(info,io.BytesIO(data))
            proc.stdin.close()
            need(proc.wait()==0,'Repack failed')
        need(0<temp.stat().st_size<=CAP,'Partition size limit exceeded')
        subprocess.run([a.erofs/'fsck.erofs',temp],check=True)
        dst=E(a.erofs/'dump.erofs',temp)
        for p,d in {**changes,LIB:data}.items(): need(dst.read('--cat','--path='+p)==d,'Wrong output '+p)
        for p,h in before.items(): need(sha(dst.read('--cat','--path='+p))==h,'Protected file changed '+p)
        lib_nid=int(re.search(rb'NID:\s*(\d+)',dst.read('--path='+LIB))[1])
        actual,mode,size=dst.attributes(lib_nid,info.name)
        need((actual.uid,actual.gid,actual.mode,actual.pax_headers)==(info.uid,info.gid,info.mode,info.pax_headers),'New library metadata mismatch')
        if gui_meta is not None:
            new_nid=int(re.search(rb'NID:\s*(\d+)',dst.read('--path='+GUI))[1])
            new_meta,new_mode,new_size=dst.attributes(new_nid,GUI)
            need((new_meta.uid,new_meta.gid,new_meta.mode,new_meta.pax_headers,new_size)==(gui_meta.uid,gui_meta.gid,gui_meta.mode,gui_meta.pax_headers,len(gui_original)),'libgui metadata changed')
        with temp.open('rb') as f:
            f.seek(1072); need(str(uuid.UUID(bytes=f.read(16)))==fsuuid,'UUID changed')
        temp.rename(a.output)
        variant='LocalTM isolation TEST ONLY' if a.localtm_isolation else ('camera + legacy EGL' if a.legacy_egl_experimental else 'camera-only')
        print('EXPERIMENTAL '+variant,a.output,a.output.stat().st_size,fsha(a.output))
    finally: temp.unlink(missing_ok=True)
if __name__=='__main__': main()
