"""Optional vector exports. Never overwrite original files, exports or work in progress."""
import os,tempfile
from pathlib import Path
import pypdfium2 as pdf
import engine,artwork,vectors,drawingml

IMAGES={'.png','.jpg','.jpeg','.webp'}

def save(src,original,outputs):
    folder,probe=engine.destination(src)
    probe.close();Path(probe.name).unlink(missing_ok=True)
    staged=[];total=0
    try:
        for tag,data in outputs:
            total+=len(data)
            if not data or total>engine.MAXFILE:raise ValueError('导出总量超过 384 MB，请拆分文件。')
            with tempfile.NamedTemporaryFile(dir=folder,prefix='.vt-',suffix='.part',delete=False) as f:
                staged.append((tag,Path(f.name)))
                f.write(data);f.flush();os.fsync(f.fileno())
                if os.fstat(f.fileno()).st_size!=len(data):raise ValueError('导出写入不完整。')
            if engine.sha(staged[-1][1].read_bytes())!=engine.sha(data):raise ValueError('导出文件校验失败。')
        if engine.sha(src.read_bytes())!=engine.sha(original):raise ValueError('源文件有变化，请重新导出。')
        base=src.stem[:min(116,max(8,(225-len(str(folder)))//2))].rstrip('. ') or 'Figure'
        result=[]
        for tag,tmp in staged:
            for i in range(1,10000):
                dst=folder/(base+'-VT'+('' if i==1 else f'-{i}')+tag)
                if dst==src or not engine.clean(dst):continue
                try:
                    engine.atomic_new(tmp,dst);result.append(dst);break
                except (FileExistsError,IsADirectoryError):continue
            else:raise ValueError('同名导出文件过多，请换个文件名。')
        return result,total
    finally:
        for _,tmp in staged:tmp.unlink(missing_ok=True)

def convert(path,fmt,crop,progress):
    src=Path(path).expanduser().resolve(strict=True)
    image=src.suffix.lower() in IMAGES
    if not src.is_file() or src.stat().st_size>engine.MAXFILE:raise ValueError('请选择 384 MB 以内的本地文件。')
    if fmt not in ('svg','pptx'):raise ValueError('请选择 SVG 或 PPTX。')
    if image:
        progress(8,'检查图片格式和方向')
        data=src.read_bytes()
        progress(24,'在本机描摹彩色轮廓')
        arts=[vectors.trace(data)]
        crop=False
    else:
        src,data,prepared=engine.process(path,lambda n,m:progress(round(n*.58),m),prepare=True)
        arts=[];budget=[artwork.MAX_OBJECTS,artwork.MAX_SEGMENTS,artwork.MAX_IMAGES]
        with pdf.PdfDocument(prepared) as doc:
            for i in range(len(doc)):
                progress(45+int(i*27/len(doc)),f'提取第 {i+1} 页的原始图形和文字')
                pg=doc[i]
                try:
                    if crop:
                        tp=pg.get_textpage()
                        try:
                            if not artwork.CAPTION.search(tp.get_text_bounded()):continue
                        finally:tp.close()
                    art=artwork.page_art(pg,budget)
                finally:pg.close()
                if crop:arts.extend(artwork.figures(art))
                else:arts.append(art)
                if len(arts)>160:raise ValueError('插图超过 160 张，请拆分论文。')
        if not arts or not any(a.items for a in arts):
            raise ValueError('未找到有明确图注的插图，请关闭「只提取论文插图」后导出整页。' if crop else '未找到可导出的图形或文字。')
    paths=sum(o.kind=='path' for a in arts for o in a.items)
    texts=sum(o.kind=='text' for a in arts for o in a.items)
    pictures=sum(o.kind=='image' for a in arts for o in a.items)
    notes=set().union(*(a.notes for a in arts))
    progress(77,'创建 PowerPoint 原生图形与文字' if fmt=='pptx' else '写入自包含 SVG')
    if fmt=='pptx':
        outputs=[('-Figures.pptx' if crop else '.pptx',drawingml.pptx(arts))]
    else:
        def tag(i):
            if crop:return f'-Fig-{i:03}.svg'
            return '.svg' if len(arts)==1 else f'-p{i:03}.svg'
        outputs=((tag(i),vectors.svg(art)) for i,art in enumerate(arts,1))
    progress(90,'校验后另存新文件')
    files,size=save(src,data,outputs)
    unit='图' if crop else '页'
    detail=f'{paths:,} 个'+('自由形状' if fmt=='pptx' else '矢量路径')+f'，{texts:,} 段文字，{pictures:,} 张内嵌图片'
    if image:hint='自动描摹为近似轮廓，图片里的文字也会转为路径。'
    elif crop:hint='按图注和间距自动提取，请核对边界及是否漏图。'
    elif pictures:hint='原有位图已内嵌，文字和图形可分别编辑。'
    else:hint='请核对字体与细线。原 PDF 保持不变。'
    if notes:hint='、'.join(sorted(notes))+'。'+hint
    if fmt=='pptx' and paths>10000:hint='原生形状较多，PowerPoint 可能较慢。'+hint
    r=engine.Result(files[0],fmt,len(data),size,0,0,len(arts),0,detail,hint,
                    ('图片描摹' if image else '论文插图' if crop else fmt.upper())+' · '+unit,'',(0,0))
    return r,files
