"""Prune only page-local unused XObjects and reuse exact simple image bytes.
No rasterization, content rewriting, or merging distinct placements."""
from dataclasses import dataclass,field
import hashlib
from pypdf.generic import (DictionaryObject, NameObject as N, ContentStream,
                            IndirectObject,NumberObject,StreamObject)

IMAGE_KEYS={'/Type','/Subtype','/Width','/Height','/ColorSpace','/BitsPerComponent','/Filter'}
SCOPES={'/ProcSet','/XObject','/Font','/ColorSpace'}

@dataclass
class ResourcePass:
    dropped:int=0
    reused:int=0
    remaining:int=8*1024*1024
    objects:int=12000
    hash_bytes:int=64*1024*1024
    seen:dict=field(default_factory=dict)

    def apply(self,pg,reader,body):
        # Skip shared nested resources and cap both parser and hashing costs.
        try:self._apply(pg,reader,body)
        except Exception:
            # An unknown dictionary or syntax stays intact.
            return

    def _apply(self,pg,reader,body):
        res=pg['/Resources'];xo=res['/XObject']
        if not isinstance(xo,DictionaryObject) or set(res)-SCOPES:return
        if not 1<=len(xo)<=min(self.objects,3000) or not 0<len(body)<=min(1024*1024,self.remaining):return
        self.objects-=len(xo);self.remaining-=len(body)
        if '/Font' in res and any(f.get_object().get('/Subtype')=='/Type3' for f in res['/Font'].values()):return
        used=set()
        for operands,op in ContentStream(pg.raw_get('/Contents'),reader).operations:
            if op in (b'INLINE IMAGE',b'BX',b'EX',b'gs',b'sh',b'scn',b'SCN'):return
            if op==b'Do':
                if len(operands)!=1 or not isinstance(operands[0],N) or operands[0] not in xo:return
                used.add(operands[0])
        active={}
        for k in used:
            raw=xo.raw_get(k)
            if not isinstance(raw,IndirectObject):return
            ob=raw.get_object()
            if not isinstance(ob,StreamObject) or ob.get('/Subtype')!='/Image':return
            active[k]=(raw,ob)
        clean=DictionaryObject();reused=0
        for k in xo:
            if k not in active:continue
            ref,ob=active[k]
            data=getattr(ob,'_data',None)
            if (isinstance(data,bytes) and 0<len(data)<=self.hash_bytes and not set(ob)-IMAGE_KEYS
                    and ob.get('/ColorSpace') in ('/DeviceRGB','/DeviceGray','/DeviceCMYK')
                    and all(isinstance(v,(N,NumberObject)) for v in ob.values())):
                self.hash_bytes-=len(data)
                ident=(tuple(sorted((str(n),type(v).__name__,str(v)) for n,v in ob.items())),
                       hashlib.sha256(data).digest())
                other=self.seen.setdefault(ident,ref)
                if other!=ref and other.get_object()._data==data:
                    ref=other;reused+=1
            clean[k]=ref
        removed=len(xo)-len(used)
        if not removed and not reused:return
        # Clone the resource dictionary before changing bindings on this page.
        new=DictionaryObject(dict(res))
        if clean:new[N('/XObject')]=clean
        else:del new['/XObject']
        pg[N('/Resources')]=new
        self.dropped+=removed;self.reused+=reused
