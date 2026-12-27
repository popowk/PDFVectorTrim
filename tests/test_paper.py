"""Metadata-heavy papers must not silently skip every page."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pypdf.annotations import Link
from pypdf.generic import TextStringObject
from test_all import A,Bool,D,N,Num,PdfReader,PdfWriter,engine,sample,stream


def paper(dest, count=17, tags=True):
    doc=PdfWriter()
    doc.pdf_header="%PDF-1.7"
    font=doc._add_object(D({N('/Type'):N('/Font'),N('/Subtype'):N('/Type1'),N('/BaseFont'):N('/Helvetica')}))
    image=stream(bytes([48,93,128])*100*100)
    image.update({N('/Type'):N('/XObject'),N('/Subtype'):N('/Image'),N('/Width'):Num(100),
                  N('/Height'):Num(100),N('/BitsPerComponent'):Num(8),N('/ColorSpace'):N('/DeviceRGB')})
    im=doc._add_object(image)
    for idx in range(count):
        page=doc.add_blank_page(width=400,height=600)
        page[N('/Resources')]=D({N('/Font'):D({N('/F1'):font}),N('/XObject'):D({N('/Art'):im})})
        page[N('/Contents')]=A([doc._add_object(stream(
            f'BT /F1 11 Tf 24 505 Td (Paper page {idx+1}) Tj ET\n'.encode()+
            b'q 64 0 0 64 40 200 cm /Art Do Q\n')),
            doc._add_object(stream(b'q 0.33 0.48 0.7 RG 40 48 m 80 138 120 55 165 85 c S Q\n'*120))])
        if tags:page[N('/StructParents')]=Num(idx)
    doc.add_outline_item('Figure 1',min(count-1,1))
    doc.add_uri(0,'https://example.org/paper',[20,350,100,372])
    doc.add_annotation(0,Link(rect=(30,380,110,392),target_page_index=count-1))
    doc.add_metadata({'/Title':'Article · 图表'})
    doc.add_named_destination('chapter',count-1)
    if tags:
        doc.root_object[N('/MarkInfo')]=D({N('/Marked'):Bool(True)})
        doc.root_object[N('/StructTreeRoot')]=doc._add_object(D({N('/Type'):N('/StructTreeRoot'),N('/K'):A()}))
    doc.write(dest)
    return dest


class Papers(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src=Path(tmp.name)/'journal.pdf'

    def test_17_page_mixed_paper(self):
        path=paper(self.src)
        original=path.read_bytes()
        result=engine.process(path,parallel=False)
        self.assertEqual(result.mode,'compressed',result.detail)
        self.assertLess(result.size,result.original)
        self.assertEqual(result.pages,17)
        self.assertEqual(result.mean,0)
        self.assertEqual(path.read_bytes(),original)
        src=PdfReader(path)
        out=PdfReader(result.output)
        self.assertGreater(len(out.xref_objStm),0)
        self.assertEqual(src.metadata.title,out.metadata.title)
        self.assertEqual(out.get_destination_page_number(out.outline[0]),1)
        self.assertEqual(out.get_destination_page_number(out.named_destinations['chapter']),16)
        links=out.pages[0]['/Annots']
        self.assertEqual(links[0].get_object()['/A']['/URI'],'https://example.org/paper')
        self.assertEqual(links[1].get_object()['/Dest'][0],out.pages[-1].indirect_reference)
        for i,(a,b) in enumerate(zip(src.pages,out.pages)):
            self.assertEqual(engine.get_body(a),engine.get_body(b))
            self.assertEqual(b['/StructParents'],i)
            self.assertEqual(b['/Resources']['/XObject']['/Art'].get_data(),a['/Resources']['/XObject']['/Art'].get_data())
        self.assertIn('/StructTreeRoot',out.root_object)

    def test_bookmark_does_not_disable_marker_optimization(self):
        sample(self.src,2,'dots')
        w=PdfWriter(clone_from=PdfReader(self.src))
        w.add_outline_item('Results',1)
        w.write(self.src)
        result=engine.process(self.src,parallel=False)
        self.assertEqual(result.markers,2,result.detail)
        restored=PdfReader(result.output)
        self.assertEqual(restored.get_destination_page_number(restored.outline[0]),1)

    def test_stored_streams_and_annotation_survive_second_pass(self):
        path=paper(self.src,4)
        first=engine.process(path,parallel=False)
        second=engine.process(first.output,parallel=False)
        self.assertLessEqual(second.size,first.size)
        self.assertEqual(len(PdfReader(second.output).pages[0]['/Annots']),2)
        self.assertEqual(engine.get_body(PdfReader(second.output).pages[2]),engine.get_body(PdfReader(path).pages[2]))

    def test_unknown_catalog_does_not_get_discarded(self):
        sample(self.src,2)
        doc=PdfWriter(clone_from=PdfReader(self.src))
        doc.root_object[N('/ExtensionPrivate')]=D()
        doc.write(self.src)
        result=engine.process(self.src,parallel=False)
        self.assertEqual(result.mode,'copy')
        self.assertEqual(result.output.read_bytes(),self.src.read_bytes())

    def test_changed_link_is_detected(self):
        reader=PdfReader(paper(self.src,2))
        before=engine.paper_graph(reader)
        reader.pages[0]['/Annots'][0].get_object()['/A'][N('/URI')]=TextStringObject('https://example.org/other')
        self.assertNotEqual(before,engine.paper_graph(reader))

    def test_if_structure_changes_fall_back(self):
        path=paper(self.src,2)
        with patch.object(engine,'paper_graph',side_effect=[b'one',b'two']):
            result=engine.process(path,parallel=False)
        self.assertEqual(result.mode,'copy')
        self.assertIn('复核未通过',result.detail)
        self.assertEqual(path.read_bytes(),result.output.read_bytes())
