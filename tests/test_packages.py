"""Offline ZIP validation and publication must agree on the same bytes."""
import io
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'ci'))
import release_package as u
import latest

def package(*entries):
    out=io.BytesIO()
    with warnings.catch_warnings(),zipfile.ZipFile(out,'w') as z:
        warnings.simplefilter('ignore',UserWarning)
        for item in entries:z.writestr(item,b'x'*66560)
    return out.getvalue()

def descriptor(data):
    tag='v'+u.CURRENT
    return {'draft':False,'prerelease':False,'tag_name':tag,'assets':[{
        'name':u.ARCHIVE,'state':'uploaded','size':len(data),'digest':'sha256:'+u.sha(data),
        'browser_download_url':f'https://github.com/{u.REPO}/releases/download/{tag}/{u.ARCHIVE}'}]}

class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='VT ZIP 例 (1) ')
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.target=self.dir/u.EXE
        self.target.write_bytes(b'old application')
        (self.dir/'design.pdf').write_bytes(b'unchanged')
    def read(self,data):
        return u.read_package(io.BytesIO(data),u.CURRENT)
    def test_disallows_other_file_names_and_links(self):
        link=zipfile.ZipInfo(u.EXE);link.create_system=3;link.external_attr=(stat.S_IFLNK|0o777)<<16
        for members in (('../'+u.EXE,),('folder/'+u.EXE,),('other.exe',),('C:\\'+u.EXE,),
                        (u.EXE,u.EXE),(u.EXE,'sidecar.dll'),(link,),('dir/',)):
            with self.subTest(entries=members),patch.object(u,'inspect_pe') as inspect:
                self.assertRaises(u.PackageError,self.read,package(*members))
                inspect.assert_not_called()
        self.assertEqual({p.name for p in self.dir.iterdir()},{u.EXE,'design.pdf'})
        self.assertEqual(self.target.read_bytes(),b'old application')
    def test_corruption_and_truncation(self):
        data=package(u.EXE);bad=bytearray(data);bad[190]^=1
        doc=descriptor(data)
        for raw in (data[:-1],data+b'overlay',bytes(bad),b'MZ'+data):
            with self.subTest(length=len(raw)),patch.object(u,'inspect_pe') as inspect:
                (self.dir/u.ARCHIVE).write_bytes(raw)
                self.assertRaisesRegex(ValueError,"digest or size mismatch",latest.verify,self.dir,doc,doc['tag_name'])
                self.assertRaises(u.PackageError,self.read,raw)
                inspect.assert_not_called()
        self.assertRaises(u.PackageError,self.read,data)
        self.assertEqual(self.target.read_bytes(),b'old application')
    def test_reject_legacy_exe_and_wrong_tag(self):
        for name in (u.EXE,'other.zip'):
            doc=descriptor(b'x'*66560)
            doc['assets'][0]['name']=name
            self.assertRaises(u.PackageError,u.parse,doc,'0.0.0')
    def test_zip_declaring_unbounded_output(self):
        data=bytearray(package(u.EXE))
        pos=data.index(b'PK\x01\x02')+24
        data[pos:pos+4]=(u.MAX_SIZE+1).to_bytes(4,'little')
        with patch.object(u,'inspect_pe') as inspect:
            self.assertRaises(u.PackageError,self.read,bytes(data))
            inspect.assert_not_called()
    @unittest.skipUnless((ROOT/'dist'/u.ARCHIVE).exists(),'build ZIP first')
    def test_published_package_matches_build_without_installing(self):
        data=(ROOT/'dist'/u.ARCHIVE).read_bytes()
        exe=(ROOT/'dist'/u.EXE).read_bytes()
        doc=descriptor(data)
        info=u.parse(doc,local='0.0.0')
        self.assertIsNone(u.parse(doc))
        self.assertEqual(latest.verify(ROOT/'dist',doc,doc['tag_name']),(u.sha(data),u.sha(exe)))
        self.assertEqual(self.read(data),exe)
        self.assertNotEqual(info.sha,u.sha(exe))
        self.assertEqual(self.target.read_bytes(),b'old application')
        self.assertEqual((self.dir/'design.pdf').read_bytes(),b'unchanged')
        self.assertEqual(len(list(self.dir.iterdir())),2)
        (self.dir/u.ARCHIVE).write_bytes(data)
        (self.dir/'SHA256SUMS.txt').write_text(info.sha+'  '+u.ARCHIVE+'\n'+info.sha+'  '+u.EXE+'\n')
        self.assertRaises(ValueError,latest.verify,self.dir,doc,doc['tag_name'])
        self.assertRaises(ValueError,latest.verify,self.dir,doc,'v99.0.0')
if __name__=='__main__':unittest.main()
