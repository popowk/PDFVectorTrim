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

def main():
    if os.environ.get('GITHUB_REPOSITORY')!='popowk/PDFVectorTrim' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise RuntimeError('Only run on the canonical main branch')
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
        digest,exe_sha=verify(d,current,expected)
        print('Verified extracted application',exe_sha)
    pages=json.loads(gh('api',api+'?per_page=100','--paginate','--slurp'))
    old=plan(expected,[r for p in pages for r in p])
    print('Verified',expected,digest,'older releases',len(old))
    for tag in old:
        if latest()['id']!=current['id']:raise RuntimeError('Latest release changed during cleanup')
        gh('release','delete',tag,'--cleanup-tag','--yes')
        print('Pruned',tag)

if __name__=='__main__':main()
