"""ZIP publication, extraction and replacement should agree on the exact same bytes."""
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
sys.path[:0]=[str(ROOT/'core'),str(ROOT/'ci')]
import updates as u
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
    def fetch(self,data,release=None):
        info=release or u.parse(descriptor(data),local='0.0.0')
        with patch.object(u,'CURRENT','0.0.0'):
            return u.download(info,self.target,lambda _:io.BytesIO(data),lambda *_:None)
    def test_disallows_other_file_names_and_links(self):
        link=zipfile.ZipInfo(u.EXE);link.create_system=3;link.external_attr=(stat.S_IFLNK|0o777)<<16
        for members in (('../'+u.EXE,),('folder/'+u.EXE,),('other.exe',),('C:\\'+u.EXE,),
                        (u.EXE,u.EXE),(u.EXE,'sidecar.dll'),(link,),('dir/',)):
            with self.subTest(entries=members),patch.object(u,'inspect_pe') as inspect:
                self.assertRaises(u.UpdateError,self.fetch,package(*members))
                inspect.assert_not_called()
        self.assertEqual({p.name for p in self.dir.iterdir()},{u.EXE,'design.pdf'})
        self.assertEqual(self.target.read_bytes(),b'old application')
    def test_corruption_and_truncation(self):
        data=package(u.EXE);bad=bytearray(data);bad[190]^=1
        info=u.parse(descriptor(data),local='0.0.0')
        for raw in (data[:-1],data+b'overlay',bytes(bad),b'MZ'+data):
            with self.subTest(length=len(raw)),patch.object(u,'inspect_pe') as inspect:
                self.assertRaises(u.UpdateError,self.fetch,raw,info)
                self.assertRaises(u.UpdateError,self.fetch,raw)
                inspect.assert_not_called()
        self.assertRaises(u.UpdateError,self.fetch,data)
        self.assertEqual(len(list(self.dir.iterdir())),2)
    def test_reject_legacy_exe_and_wrong_tag(self):
        for name in (u.EXE,'other.zip'):
            doc=descriptor(b'x'*66560)
            doc['assets'][0]['name']=name
            self.assertRaises(u.UpdateError,u.parse,doc,'0.0.0')
    def test_zip_declaring_unbounded_output(self):
        data=bytearray(package(u.EXE))
        pos=data.index(b'PK\x01\x02')+24
        data[pos:pos+4]=(u.MAX_SIZE+1).to_bytes(4,'little')
        with patch.object(u,'inspect_pe') as inspect:
            self.assertRaises(u.UpdateError,self.fetch,bytes(data))
            inspect.assert_not_called()
    @unittest.skipUnless((ROOT/'dist'/u.ARCHIVE).exists(),'build ZIP first')
    def test_published_package_to_verified_swap(self):
        data=(ROOT/'dist'/u.ARCHIVE).read_bytes()
        exe=(ROOT/'dist'/u.EXE).read_bytes()
        doc=descriptor(data)
        info=u.parse(doc,local='0.0.0')
        self.assertIsNone(u.parse(doc))
        self.assertEqual(latest.verify(ROOT/'dist',doc,doc['tag_name']),(u.sha(data),u.sha(exe)))
        staged,digest=self.fetch(data,info)
        self.assertNotEqual(info.sha,digest)
        self.assertEqual(staged.read_bytes(),exe)
        self.assertEqual(digest,u.sha(exe))
        backup=u.backup_original(self.target,self.target.read_bytes())
        ran=[]
        u.swap(self.target,staged,backup,u.sha(backup.read_bytes()),digest,
               test=lambda p:u.inspect_pe(p.read_bytes(),u.CURRENT),launch=ran.append)
        self.assertEqual(ran,[self.target])
        self.assertEqual(self.target.read_bytes(),exe)
        self.assertEqual(backup.read_bytes(),b'old application')
        self.assertEqual((self.dir/'design.pdf').read_bytes(),b'unchanged')
        self.assertEqual(len(list(self.dir.iterdir())),3)
        (self.dir/u.ARCHIVE).write_bytes(data)
        (self.dir/'SHA256SUMS.txt').write_text(info.sha+'  '+u.ARCHIVE+'\n'+info.sha+'  '+u.EXE+'\n')
        self.assertRaises(ValueError,latest.verify,self.dir,doc,doc['tag_name'])
        self.assertRaises(ValueError,latest.verify,self.dir,doc,'v99.0.0')
    def test_install_uses_executable_hash_not_zip_hash(self):
        staged=self.dir/'new.exe';staged.write_bytes(b'new application')
        release=u.Release('2.0.0','unused',123456,'a'*64)
        with patch.object(u,'parent',return_value=(self.target,lambda:True)),patch.object(u,'inspect_pe'), \
             patch.object(u,'download',return_value=(staged,u.sha(staged.read_bytes()))), \
             patch.object(u,'self_test'),patch.object(u.winsafety,'approve') as approve,patch.object(u,'progress'),patch.object(u,'swap') as swap:
            u.install(release)
            approve.assert_called_once_with(staged,release.url,b'new application',u.progress)
            self.assertEqual(swap.call_args.args[-1],u.sha(b'new application'))
            self.assertFalse(staged.exists())
if __name__=='__main__':unittest.main()
