"""Build Windows resources for the native launcher, without a resource SDK."""
from pathlib import Path
import struct,math,io
from PIL import Image,ImageDraw

def u(s):return (s+'\0').encode('utf-16-le')
def pack(fmt,*args):return struct.pack('<'+fmt,*args)
def pad(blob):return blob+b'\0'*(-len(blob)%4)
def record(t,n,data):
    return pack('IIHHHHIHHII',len(data),32,65535,t,65535,n,0,0x1030 if n else 0,1033 if n else 0,0,0)+pad(data)
def tag(name,typ,value=b'',children=b''):
    b=pad(pack('HHH',0,len(value)//2 if typ else len(value),typ)+u(name))
    b+=(pad(value)+children if children else value)
    return pack('H',len(b))+b[2:]
version=Path('VERSION').read_text().strip()
maj,minor,patch=map(int,version.split('.'))
def ver():
    v=pack('13I',0xFEEF04BD,0x10000,(maj<<16)|minor,patch<<16,(maj<<16)|minor,patch<<16,63,0,0x40004,1,0,0,0)
    desc={'FileDescription':'PDFVectorTrim – PDF vector optimizer','FileVersion':version+'.0','OriginalFilename':'PDFVectorTrim.exe','InternalName':'PDFVectorTrim','ProductName':'PDFVectorTrim','ProductVersion':version}
    st=tag('040904B0',1,children=b''.join(pad(tag(k,1,u(v))) for k,v in desc.items()))
    return tag('VS_VERSION_INFO',0,v,pad(tag('StringFileInfo',1,children=st))+tag('VarFileInfo',1,children=tag('Translation',0,pack('HH',1033,1200))))

def icon(size):
    # This is the same cubic segment as the window logo, rendered into a DIB.
    n=4*size
    im=Image.new('RGBA',(n,n));draw=ImageDraw.Draw(im);c='#FFFFFF'
    draw.rounded_rectangle((0,0,n-1,n-1),n*.25,fill='#6559DC',outline='#978DF2',width=max(1,n//50))
    def p(x,y):return (int(n*x),int(n*y))
    path=[]
    for i in range(129):
        t=i/128;r=1-t
        path.append(p(.19*r**3+3*.55*r*r*t+3*.45*r*t*t+.81*t**3,.73*r**3+3*.73*r*r*t+3*.27*r*t*t+.27*t**3))
    draw.line(path,fill=c,width=max(2,int(n*.066)))
    for x,y in [(.19,.73),(.81,.27)]:draw.rounded_rectangle([p(x-.081,y-.081),p(x+.081,y+.081)],int(n*.02),fill=c)
    im=im.resize((size,size),Image.Resampling.LANCZOS)
    if size>=128:
        b=io.BytesIO();im.save(b,format='PNG');return b.getvalue()
    pixels=im.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes('raw','BGRA')
    mask=b'\0'*(((size+31)//32)*4*size)
    return pack('IiiHHIIiiII',40,size,2*size,1,32,0,len(pixels),0,0,0,0)+pixels+mask

manifest=b'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
 <assemblyIdentity version="1.0.0.0" processorArchitecture="amd64" name="PDFVectorTrim.Desktop" type="win32"/>
 <description>VectorTrim</description>
 <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
 <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility>
 <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings><dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true</dpiAware></windowsSettings></application>
</assembly>'''
if __name__=='__main__':
    sizes=[16,20,24,32,40,48,64,128,256]
    group=pack('HHH',0,1,len(sizes));res=record(0,0,b'')
    for i,s in enumerate(sizes,1):
        img=icon(s);res+=record(3,i,img);group+=pack('BBBBHHIH',s%256,s%256,0,0,1,32,len(img),i)
    res+=record(10,320,Path('build/runtime.bin').read_bytes())
    res+=record(14,101,group)+record(16,1,ver())+record(24,1,manifest.replace(b"1.0.0.0",(version+".0").encode("ascii")))
    Path('build/VectorTrim.res').write_bytes(res)
