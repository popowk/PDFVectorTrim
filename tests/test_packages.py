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

def descriptor(data=b'x'*66000,sums=b'checksum fixture'):
    tag='v'+u.CURRENT
    def asset(name,raw):
        return {'name':name,'state':'uploaded','size':len(raw),'digest':'sha256:'+u.sha(raw),
                'browser_download_url':f'https://github.com/{u.REPO}/releases/download/{tag}/{name}'}
    return {'draft':False,'prerelease':False,'tag_name':tag,'assets':[
            asset(u.ARCHIVE,data),asset(u.CHECKSUMS,sums)]}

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
    def test_only_exact_stable_tag(self):
        tag='v'+u.CURRENT
        doc=descriptor()
        self.assertEqual(u.published_assets(doc,tag)[u.ARCHIVE],(66000,u.sha(b'x'*66000)))
        for other in ('v0.9.0','v1.0.0-beta','v01.0.0','v1.0','x1.2.3','v1.3.90000','v1.2.3/../../','v1.2.3\n'):
            self.assertRaises(u.PackageError,u.published_assets,dict(doc,tag_name=other),tag)
            self.assertRaises(u.PackageError,u.published_assets,doc,other)
        for option in ('draft','prerelease'):
            self.assertRaises(u.PackageError,u.published_assets,dict(doc,**{option:True}),tag)
    def test_reject_ambiguous_or_incomplete_assets(self):
        doc=descriptor()
        tag=doc['tag_name']
        archive,sums=doc['assets']
        for files in ([archive],[sums],[archive,archive],[sums,sums],[archive,None],
                      [archive,sums,dict(sums,name='extra.txt')],[archive,dict(sums,name='other.txt')]):
            self.assertRaises(u.PackageError,u.published_assets,dict(doc,assets=files),tag)
        for key,value in [('size',513),('size',True),('digest','sha256:'+'x'*64),
                          ('state','new'),('browser_download_url',archive['browser_download_url'])]:
            self.assertRaises(u.PackageError,u.published_assets,dict(doc,assets=[archive,dict(sums,**{key:value})]),tag)
        for key,value in [('size',0),('size',u.MAX_SIZE+1),('state','new'),('name',u.EXE),
                          ('name','other.zip'),('digest',None),('digest','sha256:x'),
                          ('browser_download_url','https://example.org/installer.exe')]:
            doc=descriptor()
            doc['assets'][0][key]=value
            self.assertRaises(u.PackageError,u.published_assets,doc,tag)

    def test_cleanup_rechecks_assets_source_and_notes(self):
        tag='v'+u.CURRENT
        info='Verified release fixture'
        doc=dict(descriptor(),id=17,target_commitish='a'*40,body=latest.release_notes(info))
        archive,sums=doc['assets']
        latest.recheck(doc,dict(doc,assets=[sums,archive]),tag,info)
        for change in [dict(id=18),dict(target_commitish='b'*40),dict(body='changed'),
                       dict(assets=[dict(archive,digest='sha256:'+'a'*64),sums]),
                       dict(assets=[archive,dict(sums,digest='sha256:'+'0'*64)])]:
            with self.subTest(change=change), self.assertRaises((ValueError,RuntimeError)):
                latest.recheck(doc,dict(doc,**change),tag,info)

    def test_manifest_bytes_must_match_metadata_and_contents(self):
        data=package(u.EXE)
        (self.dir/u.ARCHIVE).write_bytes(data)
        manifest=self.dir/u.CHECKSUMS
        raw=f'{u.sha(data)}  {u.ARCHIVE}\n{u.sha(b"application")}  {u.EXE}\n'.encode('ascii')
        with patch.object(u,'read_package',return_value=b'application'):
            for valid in (raw,raw.replace(b'\n',b'\r\n')):
                manifest.write_bytes(valid)
                doc=descriptor(data,valid)
                self.assertEqual(latest.verify(self.dir,doc,doc['tag_name'])[1],b'application')
            manifest.write_bytes(raw)
            self.assertRaisesRegex(ValueError,'checksum file digest',latest.verify,self.dir,doc,doc['tag_name'])
            for invalid in (raw+b'extra\n',raw.replace(b'\n',b'\r'),raw[:-1],b'x'*1024):
                manifest.write_bytes(invalid)
                self.assertRaisesRegex(ValueError,'checksums do not match',u.verify_package,self.dir,u.sha(data))
    @unittest.skipUnless((ROOT/'dist'/u.EXE).is_file(),'build EXE first')
    def test_pe(self):
        buf=(ROOT/'dist'/u.EXE).read_bytes()
        u.inspect_pe(buf,u.CURRENT)
        other='0.0.1' if u.CURRENT!='0.0.1' else '0.0.2'
        self.assertRaises(u.PackageError,u.inspect_pe,buf,other)
        self.assertRaises(u.PackageError,u.inspect_pe,buf[:4096],u.CURRENT)
        self.assertRaises(u.PackageError,u.inspect_pe,b'XY'+buf[2:],u.CURRENT)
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
        doc=descriptor(data,(ROOT/'dist'/u.CHECKSUMS).read_bytes())
        digest,binary=latest.verify(ROOT/'dist',doc,doc['tag_name'])
        self.assertEqual(digest,u.sha(data))
        self.assertEqual(u.sha(binary),u.sha(exe))
        self.assertNotEqual(digest,u.sha(exe))
        commit='a'*40
        doc['target_commitish']=commit
        with patch.dict(latest.os.environ,{'SCANNED_ZIP_SHA':digest,'SCANNED_EXE_SHA':u.sha(exe)}):
            info=latest.review_info(ROOT/'dist',doc,doc['tag_name'],commit)
            self.assertIn(digest,info)
            self.assertIn(u.sha(exe),info)
        self.assertEqual(self.target.read_bytes(),b'old application')
        self.assertEqual((self.dir/'design.pdf').read_bytes(),b'unchanged')
        self.assertEqual(len(list(self.dir.iterdir())),2)
        (self.dir/u.ARCHIVE).write_bytes(data)
        (self.dir/'SHA256SUMS.txt').write_text(digest+'  '+u.ARCHIVE+'\n'+digest+'  '+u.EXE+'\n')
        self.assertRaises(ValueError,latest.verify,self.dir,doc,doc['tag_name'])
        self.assertRaises(ValueError,latest.verify,self.dir,doc,'v99.0.0')
if __name__=='__main__':unittest.main()
