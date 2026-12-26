"""Collapse only matching fill + stroke forms. All PDF numbers are copied verbatim."""
from __future__ import annotations
import re, zlib, math, hashlib
from pypdf.generic import IndirectObject

class Keep(Exception):
    """Not a supported scatter chart. Never guess a path or repair a clipping mask."""

def require(ok):
    if not ok:
        raise Keep()

NUM=rb'[+-]?(?:[0-9]{1,10}(?:\.[0-9]{0,15})?|\.[0-9]{1,15})'
NAME=rb'[a-zA-Z0-9_.-]{1,64}'
CALL=(rb'q\s+(?:0\s+g\s+)?(?:'+NUM+rb'\s+w\s+[012]\s+j\s+)?/('+NAME+
      rb')\s+gs\s+(?:0\s+TL\s*)?/('+NAME+rb')\s+Do\s+Q')
PAIR=re.compile(rb'(?<!\S)'+CALL+rb'\s+'+CALL+rb'(?=\s|$)')
FILL=re.compile(rb'/('+NAME+rb') cs ((?:'+NUM+rb' ){1,4})scn (?:/Perceptual ri )?/('+NAME+rb') gs')
EDGE=re.compile(rb'/('+NAME+rb') CS ((?:'+NUM+rb' ){1,4})SCN ('+NUM+rb') w 10 M 1 j 1 J \[\]0 d (?:/Perceptual ri )?/('+NAME+rb') gs')
PATH=re.compile(rb'q 1 0 0 1 ('+NUM+rb') ('+NUM+rb') cm 0 0 m ((?:(?:'+NUM+rb' ){6}c ){2,32})(?:h )?([fS]) Q\Z')
# Fast path for conventional, non-object-stream Adobe PDF forms. Any other syntax
# goes to the normal PDF parser. Do not use xref offsets without matching the id.
QUICK=re.compile(rb'(\d+) 0 obj\s*<</BBox\[('+NUM+rb' '+NUM+rb' '+NUM+rb' '+NUM+rb')\]/Filter/FlateDecode/Group (\d+) 0 R/Length (\d+)/Matrix\[1\.0 0\.0 0\.0 1\.0 0\.0 0\.0\]/Resources<</ColorSpace<</('+NAME+rb') (\d+) 0 R>>/ExtGState<</('+NAME+rb') (\d+) 0 R>>>>/Subtype/Form>>stream\r?\n')
GROUP=re.compile(rb'(\d+) 0 obj\s*<</I false/K false/S/Transparency/Type/Group>>\s*endobj\b')
CLIP=re.compile(rb'(?<!\S)q\s+('+NUM+rb')\s+('+NUM+rb')\s+('+NUM+rb')\s+('+NUM+rb')\s+re\s+W\s+n\s+\Z')
SCALE_EPS=0.011

def plain_state(gs,opaque=False):
    a=float(gs.get('/ca',1))
    require(math.isfinite(a) and 0<a<=1 and a==float(gs.get('/CA',1)))
    require(not opaque or a==1)
    require(gs.get('/BM','/Normal')=='/Normal' and gs.get('/SMask','/None')=='/None')
    require(all(gs.get(k,False)==False for k in ('/OP','/op','/AIS')))
    require(not set(gs).difference({'/Type','/ca','/CA','/OPM','/op','/OP','/AIS','/BM','/SMask','/SA'}))

def name(b):return '/'+b.decode('ascii')
def refnum(obj,key):
    z=obj.raw_get(key)
    return z.idnum if isinstance(z,IndirectObject) and z.generation==0 else -1

def limits(d):
    # Exact extrema of one coordinate of a chain of cubic Beziers
    p=lo=hi=0.
    for a,b,c in zip(d[::3],d[1::3],d[2::3]):
        lo=min(lo,c);hi=max(hi,c)
        if min(a,b)<lo or max(a,b)>hi:
            u=c-3*b+3*a-p;v=2*(b-2*a+p);w=a-p;disc=v*v-4*u*w
            if abs(u)<1e-12:roots=(-w/v,) if abs(v)>1e-12 else ()
            elif disc<0:roots=()
            else:
                s=math.sqrt(disc);roots=((-v-s)/(2*u),(-v+s)/(2*u))
            for t in roots:
                if 0<t<1:
                    h=1-t
                    val=p*h**3+3*a*h*h*t+3*b*h*t*t+c*t**3
                    lo=min(lo,val);hi=max(hi,val)
        p=c
    return lo,hi

def unclipped(box,x,y,lim,pad):
    left,bottom,right,top=box
    xl,xh,yl,yh=lim
    require(min(left,right)<=x+xl-pad+SCALE_EPS and max(left,right)>=x+xh+pad-SCALE_EPS and
            min(bottom,top)<=y+yl-pad+SCALE_EPS and max(bottom,top)>=y+yh+pad-SCALE_EPS)

class Decoder:
    def __init__(self,r,res,raw):
        self.r=r;self.data=raw;self.res=res;self.xo=res['/XObject'];self.xref=r.xref.get(0,{})
        self.profiles={};self.limits={};self.states=set()
    def read(self,key):
        ref=self.xo.raw_get(key)
        if isinstance(ref,IndirectObject) and ref.generation==0:
            start=self.xref.get(ref.idnum,-1)
            m=QUICK.match(self.data,start) if start>=0 else None
            if m and int(m[1])==ref.idnum:
                n=int(m[3]);pos=self.xref.get(n,-1)
                g=GROUP.match(self.data,pos) if pos>=0 else None
                if g and int(g[1])==n:
                    spec=m[5],m[6],m[7],m[8]
                    if spec not in self.profiles:
                        require(refnum(self.res['/ColorSpace'],name(m[5]))==int(m[6]))
                        require(refnum(self.res['/ExtGState'],name(m[7]))==int(m[8]))
                        self.profiles[spec]=(m[5],m[7])
                    end=m.end()+int(m[4])
                    require(end<=len(self.data) and self.data[end:end+19].lstrip().startswith(b'endstream'))
                    z=zlib.decompressobj()
                    body=z.decompress(self.data[m.end():end],16384)
                    require(z.eof and not z.unused_data)
                    return body,tuple(map(float,m[2].split())),self.profiles[spec]
        f=ref.get_object()
        require(f.get('/Subtype')=='/Form' and list(f.get('/Matrix',[1,0,0,1,0,0]))==[1,0,0,1,0,0])
        require(not set(f).difference({'/Type','/Subtype','/BBox','/Matrix','/Resources','/Group','/Filter','/DecodeParms','/FormType','/Length'}))
        group=f['/Group']
        require(group.get('/S')=='/Transparency' and group.get('/K',False)==False and group.get('/I',False)==False and '/CS' not in group)
        res=f['/Resources']
        cols,states=res['/ColorSpace'],res['/ExtGState']
        body=f.get_data()
        require(len(body)<16384)
        used_col=re.match(rb'/('+NAME+rb')\s+(?:cs|CS)\b',body.strip())
        used_state=re.search(rb'/('+NAME+rb')\s+gs\b',body)
        require(used_col and used_state)
        col=name(used_col[1]);state=name(used_state[1])
        require(cols.raw_get(col)==self.res['/ColorSpace'].raw_get(col) and states.raw_get(state)==self.res['/ExtGState'].raw_get(state))
        return body,tuple(map(float,f['/BBox'])),(col[1:].encode(),state[1:].encode())

    def read_pair(self,m):
        gs,fill,gs2,edge=m.groups()
        require(gs==gs2 and fill!=edge)
        if gs not in self.states:
            plain_state(self.res['/ExtGState'][name(gs)])
            self.states.add(gs)
        fb,box1,profile=self.read(name(fill))
        sb,box2,profile2=self.read(name(edge))
        require(profile==profile2)
        cs,inner=profile
        if (cs,inner) not in self.states:
            plain_state(self.res['/ExtGState'][name(inner)],True)
            self.states.add((cs,inner))
        fb=b' '.join(fb.split());sb=b' '.join(sb.split())
        u=PATH.search(fb);v=PATH.search(sb)
        require(u and v and u[4]==b'f' and v[4]==b'S' and u.groups()[:3]==v.groups()[:3])
        f=FILL.fullmatch(fb[:u.start()].strip());s=EDGE.fullmatch(sb[:v.start()].strip())
        require(f and s and f[1]==s[1]==cs and f[3]==s[4]==inner and f[2]==s[2])
        require(all(0<=float(n)<=1 for n in f[2].split()))
        sw=float(s[3]);x=float(u[1]);y=float(u[2])
        require(0<sw<50)
        if u[3] not in self.limits:
            vals=[float(n) for n in u[3].split() if n!=b'c']
            require(vals[-2:]==[0,0] and max(map(abs,vals))<150)
            lim=(*limits(vals[0::2]),*limits(vals[1::2]))
            require(lim[0]<lim[1] and lim[2]<lim[3])
            self.limits[u[3]]=lim
        lim=self.limits[u[3]]
        unclipped(box1,x,y,lim,0);unclipped(box2,x,y,lim,sw/2)
        # Preserve every coordinate, tool width and color. Never refit or simplify curves.
        path=b'q 1 0 0 1 '+u[1]+b' '+u[2]+b' cm 0 0 m '+u[3]
        op=(b'q /'+gs+b' gs /'+cs+b' cs '+f[2]+b'scn /'+cs+b' CS '+s[2]+b'SCN '+s[3]+b' w 10 M 1 j 1 J []0 d '+path+b'h B Q Q')
        return op,u[3].count(b'c ')

def collapse(reader,pg,raw,body):
    res=pg['/Resources']
    require('/XObject' in res and '/ExtGState' in res and '/ColorSpace' in res)
    xo=res['/XObject']
    require(2<=len(xo)<=500000 and len(xo)%2==0 and '/Group' in pg and pg['/Group'].get('/S')=='/Transparency')
    require(not re.search(rb'(?<!\S)BI(?=\s)',body))
    dec=Decoder(reader,res,raw)
    out=[];at=0;seen=set();nodes=0;hits=0
    for m in PAIR.finditer(body):
        pre=body[at:m.start()]
        require(not re.search(rb'(?<!\S)Do(?!\S)',pre))
        op,n=dec.read_pair(m)
        if not hits and pg.mediabox==pg.cropbox:
            # Remove only a redundant clip exactly equal to the page rectangle,
            # before the data. Retain the q/Q scope and every non-page clip.
            tail=pre[-220:];clip=CLIP.search(tail)
            if clip:
                x,y,w,h=map(float,clip.groups())
                if [min(x,x+w),min(y,y+h),max(x,x+w),max(y,y+h)]==list(map(float,pg.mediabox)):
                    pre=pre[:len(pre)-len(tail)+clip.start()]+b'q\n'
        seen.update([m[2],m[4]])
        out.extend([pre,op]);nodes+=n;hits+=1;at=m.end()
    require(hits and len(seen)==len(xo)==hits*2)
    tail=body[at:]
    require(not re.search(rb'(?<!\S)Do(?!\S)',tail))
    out.append(tail)
    return b''.join(out),hits,nodes
