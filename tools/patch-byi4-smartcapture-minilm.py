#!/usr/bin/env python3
"""Stage one SmartCapture CPU-selection DEX edit. No APK signing or installation."""
import argparse, hashlib, pathlib, struct, zipfile, zlib
APK_SHA='6c02eed4b2139e46a7579df798d23cf21755e37d2b42442ed26d8ffa8ebc2ab5'
DEX_SHA='e4d2ed3a588f06e67919516b634388ff94d70b49cc40506bfb83428bbd239a7c'
OFFSET=0x1c148a
WINDOW_START=0x1c1480
WINDOW=bytes.fromhex('54b65bc213090800120a1217120807c57707d92e0400')
def sha(b): return hashlib.sha256(b).hexdigest()
def patch(dex):
    if sha(dex)!=DEX_SHA: raise ValueError('Unexpected classes4.dex')
    if dex[WINDOW_START:WINDOW_START+len(WINDOW)]!=WINDOW: raise ValueError('Unexpected call site')
    if dex[12:32]!=hashlib.sha1(dex[32:]).digest() or struct.unpack_from('<I',dex,8)[0]!=(zlib.adler32(dex[12:])&0xffffffff): raise ValueError('Invalid source DEX header')
    result=bytearray(dex)
    # TinyVitMiniLmClassifier.initInner -> createInterpreter$default(context,model,true,...)
    # const/4 v7, 1 -> const/4 v7, 0. Mask 0x08 defaults the resource flag, not acceleration.
    result[OFFSET:OFFSET+2]=bytes.fromhex('1207')
    result[12:32]=hashlib.sha1(result[32:]).digest()
    struct.pack_into('<I',result,8,zlib.adler32(result[12:])&0xffffffff)
    if result[32:OFFSET+1]!=dex[32:OFFSET+1] or result[OFFSET+2:]!=dex[OFFSET+2:] or result[OFFSET+1]!=7: raise ValueError('Unexpected DEX edits')
    return bytes(result)
def stage(apk,output):
    if sha(apk.read_bytes())!=APK_SHA: raise ValueError('Unexpected SmartCapture APK')
    with zipfile.ZipFile(apk) as z:
        if z.testzip() is not None: raise ValueError('Bad APK ZIP')
        original=z.read('classes4.dex')
    result=patch(original)
    output.mkdir(parents=True,exist_ok=False)
    (output/'classes4.dex').write_bytes(result)
    (output/'SHA256SUMS').write_text(sha(result)+'  classes4.dex\n')
    (output/'README.txt').write_text('Experimental TinyVit/MiniLM CPU candidate. DEX only, not a signed APK. Integration requires the approved SmartCapture signing process; do not disable signature checks. Runtime testing required.\n')
    print('Patched DEX SHA256',sha(result))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('apk',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();stage(a.apk,a.output)
