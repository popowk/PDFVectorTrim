"""Keep the verified latest stable application release and its tag."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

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
    assets={a['name']:a for a in current['assets'] if a['state']=='uploaded'}
    exe='PDFVectorTrim.exe';sums='SHA256SUMS.txt'
    with tempfile.TemporaryDirectory() as d:
        gh('release','download',expected,'--pattern',exe,'--pattern',sums,'--dir',d)
        data=(Path(d)/exe).read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        if (not data.startswith(b'MZ') or len(data)!=assets[exe]['size'] or assets[exe]['digest']!='sha256:'+digest
                or (Path(d)/sums).read_text(encoding='ascii').split()!=[digest,exe]):
            raise RuntimeError('Published asset validation failed. No old releases removed.')
    pages=json.loads(gh('api',api+'?per_page=100','--paginate','--slurp'))
    old=plan(expected,[r for p in pages for r in p])
    print('Verified',expected,digest,'older releases',len(old))
    for tag in old:
        if latest()['id']!=current['id']:raise RuntimeError('Latest release changed during cleanup')
        gh('release','delete',tag,'--cleanup-tag','--yes')
        print('Pruned',tag)

if __name__=='__main__':main()
