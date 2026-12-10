#!/usr/bin/env python3
"""Experimental H2B DEFAULT compatibility candidate for one pinned ARM64 libgui.
Not flashable. No change to Vulkan, GPU drivers, permissions, or other producer modes.
"""
import argparse, hashlib, struct
from pathlib import Path
SHA='f3b80567bb482dc5f2b9ba587b381a08e586f7f05904dd014e336de30bb62bf4'
OUTPUT_SHA='dbc7258047cde367058a61ddbec5ab518d863a1399391961ebbe5e480094cd06'
ENTRY=0x16e4cc
CAVE=0x1c8c10
STUB=bytes.fromhex('3f04007141010054080040f9e9380b101f0109eb8000005489ec0b101f0109eb61000054e0031f2ac0035fd6a0048012c0035fd6')
ORIGINAL=bytes.fromhex('5f2403d5a0048012c0035fd6')

def require(ok,msg):
    if not ok: raise ValueError(msg)

def patch(data):
    require(hashlib.sha256(data).hexdigest()==SHA,'Unknown original libgui')
    require(data[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',data,18)[0]==183,'Not ARM64 ELF')
    require(data[ENTRY:ENTRY+12]==ORIGINAL,'Unexpected original stub')
    phoff=struct.unpack_from('<Q',data,32)[0]
    entsize,num=struct.unpack_from('<HH',data,54)
    require(entsize==56,'Unexpected program header size')
    headers=[(phoff+i*entsize,struct.unpack_from('<IIQQQQQQ',data,phoff+i*entsize)) for i in range(num)]
    rx=[(off,p) for off,p in headers if p[0]==1 and p[1]==5]
    require(len(rx)==1,'Unexpected executable segments')
    off,p=rx[0]; _,_,fo,va,pa,fs,ms,align=p
    require((fo,va,fs,ms,align)==(0xc0000,0xc0000,0x108bf8,0x108bf8,0x4000),'Unexpected executable segment')
    oldend=fo+fs; end=CAVE+len(STUB)
    require(oldend<=CAVE and end<0x1cc000 and not any(data[oldend:end]),'Padding unavailable')
    require(all((oldend-1)//page==(end-1)//page for page in (4096,16384)),'Would expand executable page mapping')
    for h,q in headers:
        if q[0]==1 and h!=off:
            require(end<=q[2] or oldend>=q[2]+q[5],'Overlapping load segment')
        if q[0]==7:
            require(q[5]==0 and CAVE>=q[3]+q[6],'TLS overlaps stub')
    result=bytearray(data)
    struct.pack_into('<QQ',result,off+32,end-fo,end-va)
    struct.pack_into('<I',result,ENTRY+4,0x140169d0)
    result[CAVE:end]=STUB
    allowed=set(range(off+32,off+48))|set(range(ENTRY+4,ENTRY+8))|set(range(CAVE,end))
    require(len(result)==len(data) and all(i in allowed for i,(a,b) in enumerate(zip(data,result)) if a!=b),'Unexpected diff')
    require(hashlib.sha256(result).hexdigest()==OUTPUT_SHA,'Unexpected output')
    return bytes(result)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    result=patch(a.source.read_bytes())
    with a.output.open('xb') as f:f.write(result)
    print(hashlib.sha256(result).hexdigest(),a.output)
