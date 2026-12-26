"""Read-only, bounded PDF object inspection and caption-page hints."""
import re
import pypdfium2.raw as pdf

CAPTION=re.compile(r'(?im)(?:^|[\r\n])\s*(?:fig(?:ure)?\.?|图)\s*(?:S\s*)?\d{1,4}(?:[a-z])?(?=\s|[.．:：、()—\-]|$)')

def scan(page,text,budget=4096):
    counters=[0,0,0];left=budget;partial=False
    def visit(parent,level):
        nonlocal left,partial
        length=pdf.FPDFPage_CountObjects(parent) if level==0 else pdf.FPDFFormObj_CountObjects(parent)
        if length<0:partial=True;return
        # A sample is a hint. It must never decide which objects get optimized.
        count=min(length,left)
        if count<length:partial=True
        for j in range(count):
            if not left:partial=True;break
            i=(j*length//count) if count<length else j
            item=pdf.FPDFPage_GetObject(parent,i) if level==0 else pdf.FPDFFormObj_GetObject(parent,i)
            left-=1
            if not item:partial=True;continue
            typ=pdf.FPDFPageObj_GetType(item)
            if typ in (pdf.FPDF_PAGEOBJ_PATH,pdf.FPDF_PAGEOBJ_SHADING):counters[0]+=1
            elif typ==pdf.FPDF_PAGEOBJ_TEXT:counters[1]+=1
            elif typ==pdf.FPDF_PAGEOBJ_IMAGE:counters[2]+=1
            elif typ==pdf.FPDF_PAGEOBJ_FORM:
                if level<4:visit(item,level+1)
                else:partial=True
            else:partial=True
    try:visit(page,0)
    except Exception:partial=True
    return [*counters,partial,bool(CAPTION.search(text[:240000]))]

def classify(scans):
    paths=any(s[0] for s in scans);text=any(s[1] for s in scans);images=any(s[2] for s in scans)
    if images and (paths or text):kind='图文混合' if not paths else '矢量与位图'
    elif paths:kind='矢量图'
    elif images:kind='位图'
    elif text:kind='文字'
    else:kind='未识别'
    if any(s[3] for s in scans):kind+='（抽样）'
    return kind
