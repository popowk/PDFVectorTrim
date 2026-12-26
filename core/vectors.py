"""Self-contained SVG output and local raster-to-path conversion."""
from base64 import b64encode
from html import escape
import io,re,math
from xml.etree import ElementTree as ET
from artwork import Art,Item,bounds,MAX_OBJECTS,MAX_SEGMENTS

def number(n):
    return f'{n:.5f}'.rstrip('0').rstrip('.') if n else '0'

def dstring(commands):
    return ''.join(k[0]+' '.join(map(number,k[1:])) for k in commands)

def paint(attr,color):
    if color is None:return f' {attr}="none"'
    val='#{:02x}{:02x}{:02x}'.format(*color[:3])
    alpha='' if color[3]==255 else f' {attr}-opacity="{number(color[3]/255)}"'
    return f' {attr}="{val}"'+alpha

def svg(art):
    x0,y0,x1,y1=art.box;w=number(x1-x0);h=number(y1-y0)
    result=[f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}pt" height="{h}pt" viewBox="{number(x0)} {number(y0)} {w} {h}">']
    masks={}
    for ob in art.items:
        for clip in ob.clips:
            if clip not in masks:
                key='c'+str(len(masks));masks[clip]=key
                result.append(f'<defs><clipPath id="{key}"><path d="{dstring(clip)}"/></clipPath></defs>')
            result.append(f'<g clip-path="url(#{masks[clip]})">')
        style=paint('fill',ob.fill)
        if ob.stroke:
            style+=paint('stroke',ob.stroke)+f' stroke-width="{number(ob.width)}"'
            style+=' stroke-linecap="'+('butt','round','square')[ob.cap]+'" stroke-linejoin="'+('miter','round','bevel')[ob.join]+'"'
            if ob.dash:style+=' stroke-dasharray="'+' '.join(map(number,ob.dash))+f'" stroke-dashoffset="{number(ob.phase)}"'
        if ob.kind=='path':
            if ob.even:style+=' fill-rule="evenodd"'
            result.append(f'<path d="{dstring(ob.path)}"{style}/>')
        elif ob.kind=='text':
            x,y=map(number,ob.origin)
            if ob.angle:style+=f' transform="rotate({number(ob.angle)} {x} {y})"'
            if ob.bold:style+=' font-weight="bold"'
            if ob.italic:style+=' font-style="italic"'
            result.append(f'<text x="{x}" y="{y}" font-family="{escape(ob.font)}, sans-serif" font-size="{number(ob.size)}" xml:space="preserve"{style}>{escape(ob.text)}</text>')
        elif ob.kind=='image':
            a,b,c,d=ob.box
            data=b64encode(ob.image).decode('ascii')
            result.append(f'<image x="{number(a)}" y="{number(b)}" width="{number(c-a)}" height="{number(d-b)}" preserveAspectRatio="none" xlink:href="data:image/png;base64,{data}"/>')
        result.extend('</g>' for _ in ob.clips)
    result.append('</svg>')
    data='\n'.join(result).encode('utf-8')
    # Validate syntax without retaining the second object tree.
    for _,el in ET.iterparse(io.BytesIO(data)):el.clear()
    return data

def parse_path(s):
    # VTracer is pinned with optimizer off, so all coordinates are absolute.
    tokens=re.findall(r'[a-zA-Z]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?',s)
    i=0;path=[];kind=None
    while i<len(tokens):
        if tokens[i].isalpha():
            kind=tokens[i];i+=1
        if kind in ('Z','z'):
            path.append(('Z',));kind=None
            continue
        if kind not in ('M','L','C'):raise ValueError('描摹产生了不支持的路径指令。')
        n=6 if kind=='C' else 2
        values=tuple(map(float,tokens[i:i+n]));i+=n
        if len(values)!=n or not all(math.isfinite(x) for x in values):raise ValueError('描摹数据异常。')
        path.append((kind,*values))
        if kind=='M':kind='L'
    return tuple(path)

def trace(data):
    from PIL import Image,ImageOps
    import vtracer
    with Image.open(io.BytesIO(data),formats=('PNG','JPEG','WEBP')) as src:
        if src.width*src.height>40000000:raise ValueError('图片超过 4000 万像素，请先缩小。')
        if getattr(src,'n_frames',1)!=1:raise ValueError('只支持单帧图片。')
        image=ImageOps.exif_transpose(src).convert('RGBA')
    w,h=image.size
    if min(w,h)<2 or not image.getbbox():raise ValueError('图片为空白或尺寸过小。')
    image.thumbnail((2400,2400),Image.Resampling.LANCZOS)
    if image.width*image.height>3200000:
        scale=(3200000/(image.width*image.height))**.5
        image.thumbnail((max(1,int(image.width*scale)),max(1,int(image.height*scale))),Image.Resampling.LANCZOS)
    art=Art((0,0,*image.size))
    if (w,h)!=image.size:art.notes.add('已缩放描摹')
    # Keep cut-outs transparent, while compositing antialiased partial coverage on white.
    alpha=image.getchannel('A')
    if alpha.getextrema()!=(255,255):
        composite=Image.new('RGBA',image.size,'white')
        composite.alpha_composite(image)
        composite.putalpha(alpha.point(lambda a:255 if a>=96 else 0))
        image=composite
    flat=image.getcolors(256) is not None
    cfg=vtracer.Config(optimize=0,mode='spline',filter_speckle=1 if flat else 3,
                       color_precision=8 if flat else 6,layer_difference=4 if flat else 16,
                       max_colors=None if flat else 48,path_precision=3)
    try:
        text=cfg.convert_pixels(image.tobytes(),*image.size)
    except BaseException as exc:
        if isinstance(exc,(KeyboardInterrupt,SystemExit)):raise
        raise ValueError('自动描摹失败，请试用更清晰的图像。') from exc
    if len(text)>60000000:raise ValueError('图片细节太多，建议缩小后再试。')
    remaining=MAX_SEGMENTS
    for element in ET.fromstring(text):
        if element.tag!='{http://www.w3.org/2000/svg}path' or element.get('transform'):
            raise ValueError('描摹器返回的图形超出支持范围。')
        cmds=parse_path(element.attrib['d'])
        remaining-=len(cmds)
        if remaining<0 or len(art.items)>=MAX_OBJECTS:raise ValueError('描摹结果过于密集。')
        rgb=bytes.fromhex(element.attrib['fill'].removeprefix('#'))
        art.items.append(Item('path',bounds(cmds),path=cmds,fill=(*rgb,255)))
    if not art.items:raise ValueError('未描摹出可用的轮廓。')
    return art
