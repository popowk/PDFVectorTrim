"""Keep the verified latest stable application release and its tag."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"core"))
from updates import ARCHIVE,EXE,parse,read_package

def version(tag):
    if not isinstance(tag,str) or not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',tag):
        return None
    return tuple(map(int,tag[1:].split('.')))

def plan(keep,releases):
    current=version(keep)
    if not current:raise ValueError('Unexpected release tag')
    result=[]
    for release in releases:
        tag=release['tag_name']
        v=version(tag)
        if release['draft'] or not v or tag==keep:continue
        if v>=current:raise ValueError('A newer or ambiguous release exists')
        result.append(tag)
    return result

def gh(*args):
    return subprocess.check_output(['gh',*args],text=True,encoding='utf-8').strip()

def verify(folder,doc,expected):
    release=parse(doc,local='0.0.0')
    if not release or 'v'+release.version!=expected:raise ValueError('Unexpected package version')
    package=Path(folder)/ARCHIVE
    if package.stat().st_size!=release.size or hashlib.sha256(package.read_bytes()).hexdigest()!=release.sha:
        raise ValueError('Published ZIP digest or size mismatch')
    with package.open('rb') as stream:
        binary=read_package(stream,release.version)
    exe_sha=hashlib.sha256(binary).hexdigest()
    lines=(Path(folder)/'SHA256SUMS.txt').read_text(encoding='ascii').splitlines()
    if lines!=[release.sha+'  '+ARCHIVE,exe_sha+'  '+EXE]:
        raise ValueError('Checksum file and ZIP contents do not agree')
    return release.sha,exe_sha

def check_scanned(digests):
    expected = (os.environ.get("SCANNED_ZIP_SHA"), os.environ.get("SCANNED_EXE_SHA"))
    if not all(re.fullmatch("[a-f0-9]{64}", val or "") for val in expected) or digests != expected:
        raise ValueError("ZIP or EXE does not match the completed security scan")


def preflight():
    import scan_release
    folder = Path("dist")
    digest = hashlib.sha256((folder/ARCHIVE).read_bytes()).hexdigest()
    binary = scan_release.verify(folder, digest)
    check_scanned((digest, hashlib.sha256(binary).hexdigest()))


def review_info(folder,doc,tag,commit):
    if not re.fullmatch("[a-f0-9]{40}",commit) or doc.get("target_commitish") != commit:
        raise ValueError("Release source mismatch")
    pair = verify(folder,doc,tag)
    check_scanned(pair)
    with (Path(folder)/ARCHIVE).open("rb") as stream:
        data = read_package(stream,tag[1:])
    legacy = hashlib.md5(data,usedforsecurity=False).hexdigest()
    return (f"PDFVectorTrim {tag} · Windows x64\n"
            f"源码 https://github.com/popowk/PDFVectorTrim/tree/{commit}\n"
            f"{ARCHIVE} · {(Path(folder)/ARCHIVE).stat().st_size:,} 字节\n"
            f"ZIP SHA-256  {pair[0]}\n"
            f"{EXE} · {len(data):,} 字节\n"
            f"EXE SHA-256  {pair[1]}\n"
            f"EXE MD5（仅用于比对隔离日志）  {legacy}\n")


def main():
    if os.environ.get('GITHUB_REPOSITORY')!='popowk/PDFVectorTrim' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise RuntimeError('Only run on the canonical main branch')
    if sys.argv[1:]==["--preflight"]:
        return preflight()
    api='repos/popowk/PDFVectorTrim/releases'
    expected='v'+Path('VERSION').read_text(encoding='ascii').strip()
    def latest():
        data=json.loads(gh('api',api+'/latest'))
        if data['tag_name']!=expected or data['draft'] or data['prerelease']:
            raise RuntimeError('Latest published stable release does not match VERSION')
        return data
    current=latest()
    with tempfile.TemporaryDirectory() as d:
        gh('release','download',expected,'--pattern',ARCHIVE,'--pattern','SHA256SUMS.txt','--dir',d)
        info=review_info(d,current,expected,os.environ["GITHUB_SHA"])
        digest=os.environ["SCANNED_ZIP_SHA"]
        print(info)
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as summary:
            print("### 文件复核信息\n\n```text\n"+info+"```",file=summary)
    pages=json.loads(gh('api',api+'?per_page=100','--paginate','--slurp'))
    old=plan(expected,[r for p in pages for r in p])
    print('Verified',expected,digest,'older releases',len(old))
    for tag in old:
        if latest()['id']!=current['id']:raise RuntimeError('Latest release changed during cleanup')
        gh('release','delete',tag,'--cleanup-tag','--yes')
        print('Pruned',tag)

if __name__=='__main__':main()
