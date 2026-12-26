"""Write actual DrawingML paths, text boxes and pictures using a blank OPC package."""
from __future__ import annotations
import io,math,re,zipfile
from pathlib import Path
from html import escape
from xml.etree import ElementTree as ET
from artwork import inside,rectangle,bounds

REL='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
SLIDE_TYPE='application/vnd.openxmlformats-officedocument.presentationml.slide+xml'
SLIDE=('<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
       'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="'+REL+'">'
       '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
       '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/>'
       '<a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
END='</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
NO_LINE='<a:ln><a:noFill/></a:ln>'
RECT='<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'

def blank():
    # Build-time only. No Office installation or Python Office stack at runtime.
    from pptx import Presentation
    shell=Presentation()
    shell.core_properties.author='PDFVectorTrim'
    shell.core_properties.last_modified_by='PDFVectorTrim'
    shell.core_properties.title='Vector artwork'
    buf=io.BytesIO();shell.save(buf)
    with zipfile.ZipFile(buf) as archive:
        parts={n:archive.read(n) for n in archive.namelist() if n!='docProps/thumbnail.jpeg' and not n.startswith('ppt/printerSettings/')}
    for name in ('_rels/.rels','ppt/_rels/presentation.xml.rels'):
        parts[name]=re.sub(rb'<Relationship [^>]*?Type="[^"]*/(?:thumbnail|printerSettings)"[^>]*/>',b'',parts[name])
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for k,v in parts.items():z.writestr(zipfile.ZipInfo(k),v,zipfile.ZIP_DEFLATED)
    return out.getvalue()

def paint(c):
    if not c:return '<a:noFill/>'
    a='' if c[3]==255 else f'<a:alpha val="{round(100000*c[3]/255)}"/>'
    return '<a:solidFill><a:srgbClr val="{:02X}{:02X}{:02X}">'.format(*c[:3])+a+'</a:srgbClr></a:solidFill>'

def line(v,scale):
    if not v.stroke:return NO_LINE
    cap=('flat','rnd','sq')[v.cap];join=('<a:miter lim="1000000"/>','<a:round/>','<a:bevel/>')[v.join]
    dash=''
    if v.dash:
        d=[max(1,round(100000*n/v.width)) for n in v.dash]
        if len(d)%2:d*=2
        dash='<a:custDash>'+''.join(f'<a:ds d="{a}" sp="{b}"/>' for a,b in zip(d[::2],d[1::2]))+'</a:custDash>'
    return f'<a:ln w="{min(20116800,max(1,round(v.width*scale)))}" cap="{cap}">'+paint(v.stroke)+dash+join+'</a:ln>'

def clip_segment(p,q,r):
    a,b=p;c,d=q
    x=c-a;y=d-b;lo=0.;hi=1.
    for delta,room in ((-x,a-r[0]),(x,r[2]-a),(-y,b-r[1]),(y,r[3]-b)):
        if delta==0:
            if room<0:return None
        elif delta<0:lo=max(lo,room/delta)
        else:hi=min(hi,room/delta)
        if lo>hi:return None
    return (('M',a+x*lo,b+y*lo),('L',a+x*hi,b+y*hi))

def ppt_path(v,page):
    cmds=v.path;box=v.box
    clips=list(v.clips)
    if not inside(box,page,.1):
        a,b,c,d=page
        clips.append((('M',a,b),('L',c,b),('L',c,d),('L',a,d),('Z',)))
    for mask in clips:
        if not rectangle(mask):raise ValueError('PPTX 无法准确表达这种剪切路径，请改用 SVG。')
        rect=bounds(mask)
        if inside(box,rect):continue
        if v.kind=='path' and not v.fill and len(cmds)==2 and cmds[1][0]=='L':
            cmds=clip_segment(cmds[0][1:],cmds[1][1:],rect)
            if not cmds:return None,None
        elif v.kind=='path' and not v.stroke and rectangle(cmds):
            a=max(rect[0],box[0]);b=max(rect[1],box[1]);c=min(rect[2],box[2]);d=min(rect[3],box[3])
            if c<=a or d<=b:return None,None
            cmds=(('M',a,b),('L',c,b),('L',c,d),('L',a,d),('Z',))
        else:raise ValueError('部分对象穿过剪切边界，PPTX 无法安全还原，请改用 SVG。')
        box=bounds(cmds)
    return cmds,box

def shape(v,index,scale,ox,oy,media,page):
    cmds,box=ppt_path(v,page)
    if box is None:return ''
    a,b,c,d=box
    angle=0
    if v.kind=='text':
        # Anchor the run to its original baseline, including vertical axis labels.
        angle=v.angle;cos=math.cos(math.radians(angle));sin=math.sin(math.radians(angle))
        w=max(v.size,(c-a)*abs(cos)+(d-b)*abs(sin)+v.size*.6)
        h=v.size*1.27
        x=v.origin[0]+cos*w/2+sin*v.size*.345
        y=v.origin[1]+sin*w/2-cos*v.size*.345
        a=x-w/2;b=y-h/2
    else:w=c-a;h=d-b
    x=round(a*scale+ox);y=round(b*scale+oy);cx=max(1,round(w*scale));cy=max(1,round(h*scale))
    rot=round((angle%360)*60000)
    xf=f'<a:xfrm rot="{rot}"><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
    if v.kind=='image':
        media.append(v.image)
        return (f'<p:pic><p:nvPicPr><p:cNvPr id="{index}" name="Image {index}"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>'
                f'<p:blipFill><a:blip r:embed="pic{len(media)}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
                f'<p:spPr>{xf}{RECT}{NO_LINE}</p:spPr></p:pic>')
    boxflag=' txBox="1"' if v.kind=='text' else ''
    start=(f'<p:sp><p:nvSpPr><p:cNvPr id="{index}" name="{v.kind} {index}"/><p:cNvSpPr{boxflag}/>'
           f'<p:nvPr/></p:nvSpPr><p:spPr>{xf}')
    if v.kind=='text':
        face=escape(v.font);size=max(100,min(400000,round(v.size*scale/127)))
        return (start+RECT+'<a:noFill/>'+NO_LINE+'</p:spPr><p:txBody>'
                '<a:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="t"><a:noAutofit/></a:bodyPr>'
                '<a:lstStyle/><a:p><a:pPr algn="l"><a:buNone/></a:pPr>'
                f'<a:r><a:rPr sz="{size}" b="{int(v.bold)}" i="{int(v.italic)}">{paint(v.fill)}'
                f'<a:latin typeface="{face}"/><a:ea typeface="{face}"/><a:cs typeface="{face}"/></a:rPr>'
                f'<a:t>{escape(v.text)}</a:t></a:r></a:p></p:txBody></p:sp>')
    path=[]
    for cmd in cmds:
        if cmd[0]=='Z':path.append('<a:close/>');continue
        tag={'M':'moveTo','L':'lnTo','C':'cubicBezTo'}[cmd[0]]
        pts=''.join(f'<a:pt x="{round((cmd[i]-a)*scale)}" y="{round((cmd[i+1]-b)*scale)}"/>' for i in range(1,len(cmd),2))
        path.append('<a:'+tag+'>'+pts+'</a:'+tag+'>')
    return (start+'<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="l" t="t" r="r" b="b"/>'
            f'<a:pathLst><a:path w="{cx}" h="{cy}" stroke="{int(bool(v.stroke))}" fill="{"norm" if v.fill else "none"}">'
            +''.join(path)+'</a:path></a:pathLst></a:custGeom>'+paint(v.fill)+line(v,scale)+'</p:spPr></p:sp>')

def pptx(arts):
    p=Path(__file__).with_name('blank.pptx')
    template=p.read_bytes() if p.is_file() else blank()
    with zipfile.ZipFile(io.BytesIO(template)) as z:parts={name:z.read(name) for name in z.namelist()}
    slides=[];rels=[];types=['<Default Extension="png" ContentType="image/png"/>']
    a,b,c,d=arts[0].box
    ratio=max(1/12,min(12,(c-a)/(d-b)))
    sw=round(12192000*min(1,ratio));sh=round(sw/ratio)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for i,art in enumerate(arts,1):
            a,b,c,d=art.box
            s=min(sw/(c-a),sh/(d-b));ox=(sw-(c+a)*s)/2;oy=(sh-(d+b)*s)/2
            media=[]
            slides.append(f'<p:sldId id="{255+i}" r:id="art{i}"/>')
            rels.append(f'<Relationship Id="art{i}" Type="{REL}/slide" Target="slides/slide{i}.xml"/>')
            types.append(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{SLIDE_TYPE}"/>')
            with z.open(f'ppt/slides/slide{i}.xml','w') as f:
                f.write(SLIDE.encode())
                for index,v in enumerate(art.items,2):
                    f.write(shape(v,index,s,ox,oy,media,art.box).encode('utf-8'))
                f.write(END.encode())
            rr=['<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
                f'<Relationship Id="rId1" Type="{REL}/slideLayout" Target="../slideLayouts/slideLayout7.xml"/>']
            for j,im in enumerate(media,1):
                file=f'art-{i}-{j}.png'
                z.writestr(f'ppt/media/{file}',im)
                rr.append(f'<Relationship Id="pic{j}" Type="{REL}/image" Target="../media/{file}"/>')
            z.writestr(f'ppt/slides/_rels/slide{i}.xml.rels',''.join(rr)+'</Relationships>')
        name='ppt/presentation.xml'
        parts[name],n=re.subn(rb'<p:sldSz [^>]+/>',('<p:sldIdLst>'+''.join(slides)+f'</p:sldIdLst><p:sldSz cx="{sw}" cy="{sh}" type="custom"/>').encode(),parts[name])
        if n!=1:raise ValueError('PPTX 模板无法识别。')
        for name,closing,extra in [('ppt/_rels/presentation.xml.rels',b'</Relationships>',rels),('[Content_Types].xml',b'</Types>',types)]:
            parts[name]=parts[name].replace(closing,''.join(extra).encode()+closing)
        for name,content in parts.items():z.writestr(name,content)
    data=out.getvalue()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.testzip():raise ValueError('PPTX 压缩校验失败。')
        for name in z.namelist():
            if name.endswith(('.xml','.rels')):
                with z.open(name) as f:
                    for _,e in ET.iterparse(f):e.clear()
    return data
