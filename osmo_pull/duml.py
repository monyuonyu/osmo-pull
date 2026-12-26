"""DUML の組み立てと一覧の読み解き。手順は smithplus/Osmotic（MIT）と KonradIT/osmosis（MIT）による。"""
import struct
IDENT='284ae5b8d76b3375a04a6417ad71bea3'
def crc8(d):
    c=0x77
    for b in d:
        c^=b
        for _ in range(8): c=(c>>1)^0x8C if c&1 else c>>1
    return c
T16=[]
for n in range(256):
    c=n
    for _ in range(8): c=(c>>1)^0x8408 if c&1 else c>>1
    T16.append(c)
def crc16(d):
    c=0x3692
    for b in d: c=(c>>8)^T16[(c^b)&255]
    return c
u16=lambda v:struct.pack('<H',v&0xFFFF)
def encode(target,mid,typ,payload=b''):
    n=13+len(payload);o=bytes([0x55,n&255,4|(n>>8)&3]);o+=bytes([crc8(o)])
    o+=u16(target)+u16(mid)+typ.to_bytes(3,'little')+bytes(payload)
    return o+u16(crc16(o))
def frames(raw):
    """[(set,cmd,flags,target,id,payload,bytes)]"""
    out=[];i=0
    while i+13<=len(raw):
        if raw[i]==0x55:
            n=(raw[i+1]|raw[i+2]<<8)&0x3FF
            if n>=13 and i+n<=len(raw) and crc8(raw[i:i+3])==raw[i+3] and crc16(raw[i:i+n-2])==raw[i+n-2]|raw[i+n-1]<<8:
                f=raw[i:i+n];out.append((f[9],f[10],f[8],f[4]|f[5]<<8,f[6]|f[7]<<8,bytes(f[11:-2]),bytes(f)));i+=n;continue
        i+=1
    return out
def cmd(s,c,p=b'',target=0x0102,mid=0x8000): return encode(target,mid,0x40|s<<8|c<<16,p)
ps=lambda s:bytes([len(s.encode())])+s.encode()
def pair(): return cmd(7,0x45,ps(IDENT)+ps('osmo'),0x0702,0x8092)
def info():
    b=bytearray(62);b[1:4]=b'APP';b[41]=2;b[50]=2;b[51]=8;return bytes(b)
def response(f):
    s,c,_,t,mid,p,_=f
    return encode((t&255)<<8|t>>8,mid,0xC0|s<<8|c<<16,info() if (s,c)==(0,0x81) else p)
# ---- 一覧 ----
def manifest(raw,ctr=None):
    o=b''
    for s,c,_,_,_,p,_ in frames(raw):
        if (s,c)==(0,0x27) and len(p)>10 and p[0]==0x4A and p[1]==1 and (ctr is None or p[4]==ctr): o+=p[10:]
    return o
def tally(raw):
    t={}
    for s,c,_,_,_,p,_ in frames(raw):
        if (s,c)==(0,0x27) and len(p)>=10 and p[0]==0x4A: d=t.setdefault(p[4],{});d[p[1]]=d.get(p[1],0)+1
    return t
def ended(raw,req):
    t=tally(raw)
    if not any(d.get(1) for d in t.values()): return False
    cl=lambda k:k in t and (t[k].get(3,0)>0 or (t[k].get(4,0)>0 and not t[k].get(1)))
    return all(map(cl,req)) and all(map(cl,t))
def field(b,i,sub,pre):
    if i+6>len(b) or b[i]!=0x1A or b[i+2:i+5]!=b'\0\0\0' or b[i+5]!=sub: return None
    n=b[i+1]-6
    if n<len(pre) or i+6+n>len(b): return None
    s=b[i+6:i+6+n]
    if any(x<0x20 or x>0x7E for x in s) or not s.startswith(pre): return None
    return s.decode(),i+6+n
u32=lambda b,i:int.from_bytes(b[i:i+4],'little')
def decode(b):
    M=[];i=0
    while i<len(b):
        f=field(b,i,1,b'DCIM/')
        if f: M.append((i,f[1],f[0]));i=f[1]
        else: i+=1
    out={};V={'MP4','MOV'};S={'JPG','JPEG','DNG','HEIC'}
    for k,(pos,end,path) in enumerate(M):
        if path in out: continue
        lo=M[k-1][1] if k else 0;hi=M[k+1][0] if k+1<len(M) else len(b);base=path.split('/')[-1].encode();ext=''
        for n in range(lo,hi-2):
            if b[n]==0x0D and b[n+1]>len(base)+1:
                v=b[n+2:n+2+b[n+1]]
                if v.startswith(base+b'.'):
                    e=v[len(base)+1:].decode('latin1').upper()
                    if e in V|S: ext=e
        head=-1;me=pos if lo+1<=pos<=hi else hi
        for m in range(max(lo,8),me-4):
            if b[m] in(0,3) and b[m+1] in(0xFF,0xFE) and b[m+2]==0x19 and b[m+3]==6: head=m-8;break
        tag=pos>=17 and b[pos-7]==0x19 and b[pos-6]==6
        if not ext and tag: ext={0:'JPG',4:'JPG',1:'DNG',2:'MOV',3:'MP4'}.get(b[pos-9],'')
        h=u32(b,head) if head>=0 else 0
        if not h and tag: h=u32(b,pos-17)
        out[path]=dict(path=path+('.'+ext if ext else ''),handle=h,sec=(b[head+4]|b[head+5]<<8) if head>=0 and ext in V else 0)
    return list(out.values()),(u32(b,0) if len(b)>=4 else -1)
def listcmd(ctr,cursor):
    p=bytearray.fromhex('4a002a10010000000000010000002d000d0100ffffffffffffffff000100000000000000000000000000')
    p[4]=ctr;p[10:14]=cursor.to_bytes(4,'little');return bytes(p)
TRIGGER=bytes.fromhex('4a040e1001000000000001000000')
