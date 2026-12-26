"""Isolated entry for the native Windows frontend. No shell expansion or COM."""
import os,sys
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

def fmt(n):
    return ('%.2f MB'%(n/1048576)) if n>=1048576 else ('%.0f KB'%(n/1024) if n>=1024 else str(n)+' B')

def dispatch(argv):
    import engine,illustrator
    from pypdf.errors import PdfReadError
    no_open=argv[:1]==['--no-open']
    if no_open:argv=argv[1:]
    if not argv or len(argv)>24:line('E','请一次选择 1 至 24 个 PDF 文件。');return 1
    error=0;saved=0;opened=0;exe=None;detected=False;plain=0
    for i,item in enumerate(argv):
        p=Path(item)
        line('F',p.name)
        try:
            result=engine.process(p,lambda pct,s:line('P',str(pct)+' '+s))
            saved+=1
            if result.mode=='copy':plain+=1
            line('O',result.output)
            saving=(1-result.size/result.original)*100
            detail=fmt(result.original)+'   →   '+fmt(result.size)
            if saving>0:detail+='      减少 %.1f%%'%saving
            line('M',detail)
            line('S',fmt(result.original))
            line('T',fmt(result.size))
            line('R',f'{-saving:+.1f}%' if abs(saving)>=.05 else '0%')
            line('V',f'{result.pages} 页')
            line('G',f'{min(max(0,round(10000*result.size/result.original)),10000)}')
            line('D',result.detail)
            line('K',result.mode)
            line('H',result.hint)
            if not no_open:
                line('P','96 正在用 Illustrator 打开副本')
                if not detected:
                    exe=illustrator.detect();detected=True
                if not exe:raise ValueError('未找到 Illustrator 31.x，请从文件夹打开副本。')
                illustrator.launch(exe,result.output,p)
                opened+=1
                line('A','sent')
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
    import io,engine,illustrator,updates
    from pypdf import PdfWriter
    w=PdfWriter();w.add_blank_page(width=16,height=12)
    buf=io.BytesIO();w.write(buf)
    meta,_=engine.external_proof(buf.getvalue())
    if len(meta)!=1 or meta[0][:2]!=[16.0,12.0]:raise ValueError("Renderer")
    updates.number(updates.CURRENT)

if __name__=='__main__' and sys.argv[1:]==['--self-test']:
    self_test()
    raise SystemExit

if __name__=='__main__':
    try:raise SystemExit(dispatch(sys.argv[1:]))
    except Exception as ex:
        line('E','组件无法启动。请检查程序文件和本机缓存。 '+str(ex)[:150])
        raise SystemExit(2)
