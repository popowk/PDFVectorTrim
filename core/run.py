"""Isolated entry for the native Windows frontend. No shell expansion or COM."""
import sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'pypdf.zip')]
if __name__=='__main__' and sys.argv[1:]==['--proof']:
    from engine import proof_worker
    proof_worker()
    raise SystemExit

def line(key,text):
    vals=' '.join(str(text).replace('\x00',' ').splitlines())[:9000]
    sys.stdout.buffer.write((key+'\t'+vals+'\n').encode('utf-8','replace'))
    sys.stdout.buffer.flush()

def fmt_size(n):
    return ('%.2f MB'%(n/1048576)) if n>=1048576 else ('%.0f KB'%(n/1024) if n>=1024 else str(n)+' B')

def dispatch(argv):
    import engine,illustrator
    from pypdf.errors import PdfReadError
    no_open=argv[:1]==['--no-open']
    if no_open:argv=argv[1:]
    fmt='ai';crop=False
    if argv and argv[0] in ('--pptx','--svg'):fmt=argv.pop(0)[2:]
    if argv[:1]==['--figures']:crop=True;argv=argv[1:]
    if not argv or len(argv)>24:line('E','请一次选择 1 至 24 个文件。');return 1
    error=0;saved=0;opened=0;exe=None;detected=False;detect_error=None;plain=0
    for item in argv:
        p=Path(item)
        line('F',p.name)
        try:
            progress=lambda pct,s:line('P',str(pct)+' '+s)
            if fmt=='ai' and not crop and p.suffix.lower()=='.pdf':
                result=engine.process(p,progress)
                files=[result.output]
            else:
                import exports
                result,files=exports.convert(p,'svg' if fmt=='ai' else fmt,crop,progress)
            saved+=1
            if result.mode=='copy':plain+=1
            line('O',result.output)
            ratio=result.size/result.original
            delta=(ratio-1)*100
            line('S',fmt_size(result.original))
            line('T',fmt_size(result.size))
            line('R',f'{delta:+.1f}%' if abs(delta)>=.05 else '0%')
            if result.fingerprint:
                line('V',f'{result.kind}  ·  {result.pages} 页')
                line('I',p.resolve())
                line('X',result.fingerprint)
            else:
                name,unit=result.kind.split(' · ')
                line('V',f'{name}  ·  {result.pages} {unit}')
            line('G',min(round(10000*ratio),10000))
            line('D',result.detail)
            line('K',result.mode)
            line('H',result.hint)
            if not no_open and fmt=='ai':
                line('P','96 正在用 Illustrator 打开副本')
                if not detected:
                    detected=True
                    try:
                        exe=illustrator.detect()
                        if not exe:detect_error='副本已保存，未选定 Illustrator 31.x。'
                    except (OSError,ValueError) as ex:
                        detect_error=str(ex) if isinstance(ex,ValueError) else '副本已保存，未能定位 Illustrator。'
                try:
                    if detect_error:raise ValueError(detect_error)
                    illustrator.launch(exe,files[0],p,extras=files[1:])
                    opened+=1
                except (ValueError,OSError,subprocess.SubprocessError) as ex:
                    # The saved document is usable even though the requested launch failed.
                    error+=1
                    line('W',str(ex) if isinstance(ex,ValueError) else '副本已保存，Illustrator 启动失败。')
            line('P','100 已保存独立副本')
        except (engine.Invalid,ValueError,FileNotFoundError) as ex:
            error+=1;line('E',str(ex)[:195])
        except PermissionError:
            error+=1;line('E','没有读写权限，或文件正在被占用。')
        except PdfReadError:
            error+=1;line('E','无法完整解析该 PDF，请检查文件是否损坏。')
        except Exception as ex:
            error+=1;line('E',('无法完成处理 · '+type(ex).__name__+'  '+str(ex))[:160])
    if len(argv)>1:
        line('B',f'已生成 {saved} 份副本，其中原样复制 {plain} 份，发给 Illustrator {opened} 份')
    return 1 if error else 0

def self_test():
    import io,engine,illustrator,review,exports
    if not callable(illustrator.launch) or not callable(review.report):raise ValueError('Desktop integrations')
    from PIL import Image,features
    if not features.check('webp') or not features.check('jpg'):raise ValueError("Image codecs")
    b=io.BytesIO()
    Image.new("RGB",(20,20),"red").save(b,"PNG")
    scene=exports.vectors.trace(b.getvalue())
    if b'<path' not in exports.vectors.svg(scene) or not exports.drawingml.pptx([scene]).startswith(b'PK'):
        raise ValueError("Export test")
    from pypdf import PdfWriter
    w=PdfWriter();w.add_blank_page(width=16,height=12)
    buf=io.BytesIO();w.write(buf)
    meta,_=engine.external_proof(buf.getvalue())
    if len(meta)!=1 or meta[0][:2]!=[16.0,12.0]:raise ValueError("Renderer")

if __name__=='__main__' and sys.argv[1:2]==['--compare']:
    try:
        from review import report
        line('L',report(*sys.argv[2:]))
    except Exception as ex:
        line('J',str(ex)[:140] if isinstance(ex,ValueError) else '无法生成对比页，请检查文件是否可读及副本目录权限。')
        raise SystemExit(1)
    raise SystemExit

if __name__=='__main__' and sys.argv[1:]==['--self-test']:
    self_test()
    raise SystemExit

if __name__=='__main__':
    try:raise SystemExit(dispatch(sys.argv[1:]))
    except Exception as ex:
        line('E','组件无法启动。请检查程序文件和本机缓存。 '+str(ex)[:150])
        raise SystemExit(2)
