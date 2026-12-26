"""Advisory signals only. Never delete a PDF object on the basis of these hints."""
import hashlib
import re
from dataclasses import dataclass
from itertools import islice

# Reading the raw page stream is intentional. Parsing every path into a Python
# object can cost far more than the optimization on large CAD drawings.
CLIP=re.compile(rb'(?:^|[\s])W\*?[\s]+n(?=\s|$)')
LINE=re.compile(rb'(?:^|[\s])(?:l|c|v|y|re)(?=\s|$)')
TEXT=re.compile(rb'(?:^|[\s])T[Jj](?=\s|$)')
EMPTY=hashlib.sha256(b'').hexdigest()

@dataclass
class Signals:
    clips:int=0
    lines:int=0
    runs:int=0
    budget:int=12*1024*1024
    def page(self,body):
        if self.budget<=0:return
        # Sample up to the thresholds. Inline images can contain arbitrary bytes.
        d=body[:self.budget]
        self.budget-=len(d)
        if b'BI' in d and re.search(rb'(?<!\S)BI(?!\S)',d):return
        self.clips+=sum(1 for _ in islice(CLIP.finditer(d),max(0,16-self.clips)))
        self.lines+=sum(1 for _ in islice(LINE.finditer(d),max(0,10000-self.lines)))
        self.runs+=sum(1 for _ in islice(TEXT.finditer(d),max(0,1000-self.runs)))

    def hint(self,meta,mode):
        # PDFium top-level objects are not Illustrator's anchor count.
        objects=sum(p[-1] for p in meta)
        text=any(p[3]!=EMPTY for p in meta)
        out=[]
        if mode=='vector':return '复用原曲线，重复轮廓只计一次。'
        if objects>=5000:out.append(f'顶层对象 {objects:,} 个，导入仍可能较慢')
        elif self.lines>=10000:out.append('线段密集，编辑仍可能较慢')
        if self.clips>=16:out.append('疑似含多处裁剪，已保留遮挡关系')
        if not text:out.append('未提取到文字，可能为转曲或图片')
        elif self.runs>=1000:out.append('文字绘制指令较多，导入后可能分段')
        if not out:
            return '对象数量未减少，编辑速度可能不变。' if mode=='compressed' else '副本与原文件逐字节相同。'
        return '。'.join(out)+'。'
