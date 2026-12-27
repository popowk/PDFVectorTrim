"""Offline ZIP validation and publication must agree on the same bytes."""
import io
import json
import os
import shutil
from contextlib import chdir, redirect_stdout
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

def descriptor(data=b'x'*66000):
    tag='v'+u.CURRENT
    def asset(name,raw):
        return {'name':name,'state':'uploaded','size':len(raw),'digest':'sha256:'+u.sha(raw),
                'browser_download_url':f'https://github.com/{u.REPO}/releases/download/{tag}/{name}'}
    return {'draft':False,'prerelease':False,'tag_name':tag,'assets':[
            asset(u.EXE,data)]}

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
        for raw in (data[:-1],data+b'overlay',bytes(bad),b'MZ'+data):
            with self.subTest(length=len(raw)),patch.object(u,'inspect_pe') as inspect:
                (self.dir/u.ARCHIVE).write_bytes(raw)
                self.assertRaisesRegex(ValueError,"digest or size mismatch",u.verify_package,self.dir,u.sha(data))
                self.assertRaises(u.PackageError,self.read,raw)
                inspect.assert_not_called()
        self.assertRaises(u.PackageError,self.read,data)
        self.assertEqual(self.target.read_bytes(),b'old application')
    def test_only_exact_stable_tag(self):
        tag='v'+u.CURRENT
        doc=descriptor()
        self.assertEqual(u.published_assets(doc,tag)[u.EXE],(66000,u.sha(b'x'*66000)))
        for other in ('v0.9.0','v1.0.0-beta','v01.0.0','v1.0','x1.2.3','v1.3.90000','v1.2.3/../../','v1.2.3\n'):
            self.assertRaises(u.PackageError,u.published_assets,dict(doc,tag_name=other),tag)
            self.assertRaises(u.PackageError,u.published_assets,doc,other)
        for option in ('draft','prerelease'):
            self.assertRaises(u.PackageError,u.published_assets,dict(doc,**{option:True}),tag)
    def test_reject_ambiguous_or_incomplete_assets(self):
        doc=descriptor()
        tag=doc['tag_name']
        exe,=doc['assets']
        for files in ([],[None],[exe,exe],[exe,dict(exe,name=u.CHECKSUMS)],
                      [exe,dict(exe,name=u.ARCHIVE)],[dict(exe,name=u.ARCHIVE)]):
            self.assertRaises(u.PackageError,u.published_assets,dict(doc,assets=files),tag)
        for key,value in [('size',True),('size',0),('size',u.MAX_SIZE+1),('state','new'),
                          ('name','other.zip'),('name','other.exe'),('digest',None),('digest','sha256:x'),
                          ('browser_download_url','https://example.org/installer.exe')]:
            self.assertRaises(u.PackageError,u.published_assets,dict(doc,assets=[dict(exe,**{key:value})]),tag)

    def test_cleanup_rechecks_assets_source_and_notes(self):
        tag='v'+u.CURRENT
        info='Verified release fixture'
        doc=dict(descriptor(),id=17,target_commitish='a'*40,body=latest.release_notes(info))
        exe,=doc['assets']
        latest.recheck(doc,dict(doc),tag,info)
        for change in [dict(id=18),dict(target_commitish='b'*40),dict(body='changed'),
                       dict(assets=[dict(exe,digest='sha256:'+'a'*64)]),
                       dict(assets=[dict(exe,size=77777)]),dict(assets=[exe,exe])]:
            with self.subTest(change=change), self.assertRaises((ValueError,RuntimeError)):
                latest.recheck(doc,dict(doc,**change),tag,info)

    def test_reject_mismatched_public_bytes(self):
        data=b'z'*67000
        doc=descriptor(data)
        tag=doc['tag_name']
        with patch.dict(os.environ,{'SCANNED_EXE_SHA':u.sha(data)}),patch.object(latest,'inspect_pe') as check:
            for raw in (data[:-1],data+b'x',b'X'+data[1:]):
                self.target.write_bytes(raw)
                self.assertRaisesRegex(ValueError,'digest or size',latest.verify,self.dir,doc,tag)
            altered=descriptor(self.target.read_bytes())
            self.assertRaisesRegex(ValueError,'scanned EXE',latest.verify,self.dir,altered,tag)
            check.assert_not_called()

    def test_manifest_bytes_must_match_metadata_and_contents(self):
        data=package(u.EXE)
        (self.dir/u.ARCHIVE).write_bytes(data)
        manifest=self.dir/u.CHECKSUMS
        raw=f'{u.sha(data)}  {u.ARCHIVE}\n{u.sha(b"application")}  {u.EXE}\n'.encode('ascii')
        with patch.object(u,'read_package',return_value=b'application'):
            for valid in (raw,raw.replace(b'\n',b'\r\n')):
                manifest.write_bytes(valid)
                metadata=(len(valid),u.sha(valid))
                self.assertEqual(u.verify_package(self.dir,u.sha(data),manifest=metadata),b'application')
            manifest.write_bytes(raw)
            self.assertRaisesRegex(ValueError,'checksum file digest',u.verify_package,self.dir,u.sha(data),manifest=metadata)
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
    def test_release_lifecycle_without_installing(self):
        tag='v'+u.CURRENT
        commit='a'*40
        exe=(ROOT/'dist'/u.EXE).read_bytes()
        archive=(ROOT/'dist'/u.ARCHIVE).read_bytes()
        dist=self.dir/'dist'
        dist.mkdir()
        for name in (u.ARCHIVE,u.CHECKSUMS):
            shutil.copyfile(ROOT/'dist'/name,dist/name)
        env={'SCANNED_ZIP_SHA':u.sha(archive),'SCANNED_EXE_SHA':u.sha(exe),
             'GITHUB_REPOSITORY':u.REPO,'GITHUB_REF':'refs/heads/main','GITHUB_SHA':commit,
             'GITHUB_STEP_SUMMARY':str(self.dir/'summary.md')}
        with chdir(self.dir),patch.dict(os.environ,env),redirect_stdout(io.StringIO()):
            with patch.dict(os.environ,{'SCANNED_EXE_SHA':'0'*64}):
                self.assertRaises(ValueError,latest.preflight)
                self.assertFalse(Path('build/publish').exists())
            latest.preflight()
            out=self.dir/'build'/'publish'
            self.assertEqual({f.name for f in out.iterdir()},{u.EXE,'RELEASE.md'})
            self.assertEqual((out/u.EXE).read_bytes(),exe)
            doc=dict(descriptor(exe),target_commitish=commit,id=8,
                     body=(out/'RELEASE.md').read_text(encoding='utf-8'))
            info=latest.review_info(out,doc,tag,commit)
            self.assertIn(u.sha(exe),info)
            self.assertNotIn(u.sha(archive),doc['body'])
            self.assertRaises(u.PackageError,latest.verify,out,doc,'v99.0.0')
            events=[]
            def api(*args):
                events.append(args)
                if args[:2]==('release','download'):
                    self.assertEqual(args[2:5],(tag,'--pattern',u.EXE))
                    shutil.copyfile(out/u.EXE,Path(args[-1])/u.EXE)
                elif args[:2]==('release','delete'):
                    return ''
                elif args[1].endswith('/latest'):
                    return json.dumps(doc)
                elif '/commits/' in args[1]:
                    return commit
                elif '?per_page=' in args[1]:
                    return json.dumps([[doc,dict(tag_name='v0.1.1',draft=False)]])
                else:
                    self.fail(str(args))
            with patch.object(latest,'gh',side_effect=api),patch.object(sys,'argv',['latest.py','--verify-and-cleanup']):
                latest.main()
                self.assertEqual(events[-1],('release','delete','v0.1.1','--cleanup-tag','--yes'))
                events.clear()
                (out/u.EXE).write_bytes(exe[:-1]+bytes([exe[-1]^1]))
                self.assertRaises(ValueError,latest.main)
                self.assertFalse(any(a[:2]==('release','delete') for a in events))
        self.assertEqual(self.target.read_bytes(),b'old application')
        self.assertEqual((self.dir/'design.pdf').read_bytes(),b'unchanged')

if __name__=='__main__':unittest.main()
