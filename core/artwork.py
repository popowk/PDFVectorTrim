"""Editable, z-ordered figure primitives in top-left page coordinates."""
from __future__ import annotations
from dataclasses import dataclass,field
from math import hypot,atan2,degrees,isfinite
import ctypes as c
import io,re
import pypdfium2 as pdf
import pypdfium2.raw as raw
from probe import CAPTION

MAX_OBJECTS=160000
MAX_SEGMENTS=1500000
MAX_IMAGES=32000000
BLACK=(0,0,0,255)

@dataclass(slots=True)
class Item:
    kind:str
    box:tuple
    path:tuple=()
    fill:tuple|None=None
    stroke:tuple|None=None
    width:float=0
    even:bool=False
    cap:int=0
    join:int=0
    dash:tuple=()
    phase:float=0
    text:str=''
    font:str=''
    size:float=0
    angle:float=0
    origin:tuple=()
    bold:bool=False
    italic:bool=False
    image:bytes=b''
    clips:tuple=()

@dataclass
class Art:
    box:tuple
    items:list=field(default_factory=list)
    notes:set=field(default_factory=set)
    label:str=''

def bounds(cmds):
    pts=[(s[i],s[i+1]) for s in cmds for i in range(1,len(s),2)]
    if not pts:raise ValueError('没有可读的轮廓。')
    x,y=zip(*pts)
    return min(x),min(y),max(x),max(y)

def union(items):
    boxes=list(zip(*(v.box for v in items)))
    return min(boxes[0]),min(boxes[1]),max(boxes[2]),max(boxes[3])

def inside(b,r,eps=.03):
    return b[0]>=r[0]-eps and b[1]>=r[1]-eps and b[2]<=r[2]+eps and b[3]<=r[3]+eps

def outside(b,r):
    return b[2]<r[0] or b[0]>r[2] or b[3]<r[1] or b[1]>r[3]

def rectangle(cmd):
    pts=[s[1:] for s in cmd if s[0]!='Z']
    if not 4<=len(pts)<=5 or sum(s[0]=='M' for s in cmd)!=1:return False
    return len(set(pts))==4 and all(len(p)==2 and (p[0]==q[0] or p[1]==q[1]) for p,q in zip(pts,pts[1:]+pts[:1]))

def segments(count,get,m,budget):
    if not 0<count<=budget[1]:raise ValueError('路径数据无效或超出导出上限。')
    budget[1]-=count
    x=c.c_float();y=c.c_float()
    path=[];bezier=[]
    for i in range(count):
        seg=get(i)
        if not seg or not raw.FPDFPathSegment_GetPoint(seg,x,y):raise ValueError('无法读取矢量节点。')
        kind=raw.FPDFPathSegment_GetType(seg)
        point=m.on_point(x.value,y.value)
        if not all(isfinite(k) and abs(k)<1e8 for k in point):raise ValueError('路径坐标异常。')
        if kind==raw.FPDF_SEGMENT_BEZIERTO:
            bezier.extend(point)
            if len(bezier)==6:path.append(('C',*bezier));bezier=[]
        elif kind in (raw.FPDF_SEGMENT_MOVETO,raw.FPDF_SEGMENT_LINETO) and not bezier:
            path.append(('M' if kind==raw.FPDF_SEGMENT_MOVETO else 'L',*point))
        else:raise ValueError('无法转换此路径段。')
        if raw.FPDFPathSegment_GetClose(seg):path.append(('Z',))
    if bezier:raise ValueError('贝塞尔曲线数据不完整。')
    return tuple(path)

def getclips(o,parent,budget):
    cp=raw.FPDFPageObj_GetClipPath(o)
    if not cp:return ()
    clips=[]
    for j in range(raw.FPDFClipPath_CountPaths(cp)):
        n=raw.FPDFClipPath_CountPathSegments(cp,j)
        if n<=0:raise ValueError('无法提取复杂剪切蒙版，请使用 Illustrator 模式。')
        clips.append(segments(n,lambda i:raw.FPDFClipPath_GetPathSegment(cp,j,i),parent,budget))
    return tuple(clips)

def color(obj,stroke=False):
    channels=[c.c_uint() for _ in range(4)]
    get=raw.FPDFPageObj_GetStrokeColor if stroke else raw.FPDFPageObj_GetFillColor
    if not get(obj,*channels):raise ValueError('图案填色不支持直接导出，请用 Illustrator 模式。')
    return tuple(x.value for x in channels)

def line_style(o,m,it):
    width=c.c_float();phase=c.c_float()
    raw.FPDFPageObj_GetStrokeWidth(o,width)
    factor=(hypot(m.a,m.b)+hypot(m.c,m.d))*.5
    it.width=max(.12,width.value*factor)
    it.cap=raw.FPDFPageObj_GetLineCap(o);it.join=raw.FPDFPageObj_GetLineJoin(o)
    count=raw.FPDFPageObj_GetDashCount(o)
    if 0<count<=256:
        arr=(c.c_float*count)()
        if raw.FPDFPageObj_GetDashArray(o,arr,count):it.dash=tuple(v*factor for v in arr)
        if raw.FPDFPageObj_GetDashPhase(o,phase):it.phase=phase.value*factor

def page_art(page,budget):
    x0,y0,x1,y1=page.get_bbox()
    mat={0:(1,0,0,-1,-x0,y1),90:(0,1,1,0,-y0,-x0),
         180:(-1,0,0,1,x1,-y0),270:(0,-1,-1,0,y1,x1)}[page.get_rotation()]
    art=Art((0,0,*page.get_size()))
    textpage=page.get_textpage()
    def visit(form,parent,clips,depth):
        if depth>12:raise ValueError('嵌套层级过深，请使用 Illustrator 模式。')
        for o in page.get_objects(form=form,max_depth=1,textpage=textpage):
            budget[0]-=1
            if budget[0]<0:raise ValueError('对象超过 16 万，请分段导出。')
            active=c.c_int()
            if raw.FPDFPageObj_GetIsActive(o,active) and not active.value:continue
            m=o.get_matrix().multiply(parent)
            mask=clips+getclips(o,parent,budget)
            if o.type==raw.FPDF_PAGEOBJ_FORM:
                visit(o,m,mask,depth+1)
                continue
            box=parent.on_rect(*o.get_bounds())
            if outside(box,art.box):continue
            if o.type==raw.FPDF_PAGEOBJ_PATH:
                fill,stroke=c.c_int(),c.c_int()
                if not raw.FPDFPath_GetDrawMode(o,fill,stroke):raise ValueError('无法读取路径样式。')
                n=raw.FPDFPath_CountSegments(o)
                if not n or not (fill.value or stroke.value):continue
                cmds=segments(n,lambda i:raw.FPDFPath_GetPathSegment(o,i),m,budget)
                item=Item('path',bounds(cmds),cmds,even=fill.value==raw.FPDF_FILLMODE_ALTERNATE)
                if fill.value:item.fill=color(o)
                if stroke.value:
                    item.stroke=color(o,True)
                    line_style(o,m,item)
            elif o.type==raw.FPDF_PAGEOBJ_TEXT:
                mode=raw.FPDFTextObj_GetTextRenderMode(o)
                if mode==3:continue
                if mode not in (0,1,2):raise ValueError('图稿含文字剪切，建议用 Illustrator 编辑。')
                text=re.sub('[\x00-\x08\x0b-\x1f\ud800-\udfff\ufffe\uffff]','',o.extract())
                if not text.strip():continue
                if '\ufffd' in text:art.notes.add('部分字形无字符映射')
                f=o.get_font()
                name=(f.get_family_name() or f.get_base_name() or 'Arial').split('+')[-1]
                family=re.sub(r'(?i)(-?(?:bold|italic|regular|oblique|roman|ps|mt))+$','',name) or 'Arial'
                size=abs(o.get_font_size())*hypot(m.c,m.d)
                if size<.01:continue
                item=Item('text',box,fill=color(o,mode==1),text=text,font=family,size=size,
                          origin=(m.e,m.f),angle=degrees(atan2(m.b,m.a)),
                          bold='bold' in name.lower() or (f.get_weight() or 0)>=600,
                          italic=bool(re.search('italic|oblique',name,re.I)))
                if mode==2:
                    item.stroke=color(o,True)
                    line_style(o,m,item)
            elif o.type==raw.FPDF_PAGEOBJ_IMAGE:
                w,h=o.get_px_size()
                budget[2]-=w*h
                if w*h<=0 or budget[2]<0:raise ValueError('内嵌图片总像素过多，请分段处理。')
                bmp=o.get_bitmap(render=True)
                try:
                    image=bmp.to_pil()
                    if image.mode not in ('RGB','RGBA','L'):image=image.convert('RGBA')
                    bio=io.BytesIO();image.save(bio,'PNG')
                finally:bmp.close()
                item=Item('image',box,image=bio.getvalue())
                if depth and (abs(parent.b)+abs(parent.c))>.001:art.notes.add('嵌套图片旋转需复核')
            else:raise ValueError('存在无法独立提取的渐变或图案，请使用 Illustrator 模式。')
            keep=[]
            for clip in mask:
                extent=bounds(clip)
                if outside(item.box,extent):break
                if not rectangle(clip) or not inside(item.box,extent):keep.append(clip)
            else:
                item.clips=tuple(keep)
                art.items.append(item)
    try:visit(None,pdf.PdfMatrix(*mat),(),0)
    finally:textpage.close()
    return art

def figures(art):
    """Conservative caption and whitespace heuristic, restricted to explicit opt-in."""
    width,height=art.box[2:]
    labels=sorted((v for v in art.items if v.kind=='text'),key=lambda v:(v.box[1],v.box[0]))
    shapes=[v for v in art.items if v.kind!='text' and not inside(art.box,v.box,3)]
    if not shapes or not labels:return []
    captions=[]
    for i,v in enumerate(labels):
        title=v.text
        if re.fullmatch(r'\s*(?:fig(?:ure)?\.?|图)\s*',title,re.I):
            parts=[z for z in labels[max(0,i-8):i+9] if abs(z.box[1]-v.box[1])<v.size*.6 and -.1<=z.box[0]-v.box[2]<v.size*2]
            if parts:title+=' '+min(parts,key=lambda z:z.box[0]).text
        match=CAPTION.match(title)
        if match:captions.append((v,match.group().strip()))
    if len(captions)>32 or len(captions)*len(art.items)>1500000:raise ValueError('图注过多，请分段导出。')
    result=[]
    for cap,name in captions:
        left,top,right,_=cap.box
        lo,hi=0,width
        if left>width*.49:lo=width*.49
        elif right<width*.51 and any(c.box[0]>width*.49 and abs(c.box[1]-top)<height*.2 for c,n in captions):hi=width*.51
        limit=max([0]+[c.box[3] for c,n in captions if c.box[3]<top-5 and lo<=c.box[0]<hi])
        objects=[v for v in shapes if v.box[1]>=limit and v.box[3]<=top+1 and v.box[0]>=lo-3 and v.box[2]<=hi+3]
        objects.sort(key=lambda v:-v.box[3])
        group=[];edge=top
        for v in objects:
            if edge-v.box[3]>(max(48,cap.size*5) if not group else max(22,cap.size*2.3)):break
            group.append(v);edge=min(edge,v.box[1])
        if not group:continue
        a,b,c,d=union(group)
        if c-a<25 or d-b<16:continue
        gap=max(16,min(45,cap.size*3))
        extras=[v for v in labels if v is not cap and len(v.text)<90 and v.box[1]>=max(limit,b-gap)
                and v.box[3]<=min(top+.2,d+gap) and v.box[0]>=max(lo,a-gap*1.5) and v.box[2]<=min(hi,c+gap*1.5)]
        ids={id(v) for v in group+extras}
        selected=[v for v in art.items if id(v) in ids]
        a,b,c,d=union(selected)
        result.append(Art((max(0,a-4),max(0,b-4),min(width,c+4),min(height,d+4)),selected,art.notes.copy(),name))
    return result
