"""Keep the verified latest stable application release and its tag."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys

from release_package import ARCHIVE,CHECKSUMS,CURRENT,EXE,REPO,ROOT,published_assets,sha,verify_package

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
    assets=published_assets(doc,expected)
    size,digest=assets[ARCHIVE]
    return digest,verify_package(folder,digest,size,manifest=assets[CHECKSUMS])

def check_scanned(digests):
    expected = (os.environ.get("SCANNED_ZIP_SHA"), os.environ.get("SCANNED_EXE_SHA"))
    if not all(re.fullmatch("[a-f0-9]{64}", val or "") for val in expected) or digests != expected:
        raise ValueError("ZIP or EXE does not match the completed security scan")


def file_info(folder, tag, commit, digest, data):
    if not re.fullmatch("[a-f0-9]{40}", commit) or tag != 'v'+CURRENT:
        raise ValueError("Release identity mismatch")
    pair = digest,sha(data)
    check_scanned(pair)
    legacy = hashlib.md5(data,usedforsecurity=False).hexdigest()
    return (f"PDFVectorTrim {tag} · Windows x64\n"
            f"源码 https://github.com/{REPO}/tree/{commit}\n"
            f"{ARCHIVE} · {(Path(folder)/ARCHIVE).stat().st_size:,} 字节\n"
            f"ZIP SHA-256  {pair[0]}\n"
            f"{EXE} · {len(data):,} 字节\n"
            f"EXE SHA-256  {pair[1]}\n"
            f"EXE MD5（仅用于比对隔离日志）  {legacy}\n")


def release_template():
    template = (ROOT/'RELEASE.md').read_text(encoding='utf-8').rstrip()
    if not template.startswith(f"## PDFVectorTrim {CURRENT} "):
        raise ValueError("Release notes do not match VERSION")
    return template


def zip_declared(template):
    """A version bump alone must never distribute an unrequested ZIP."""
    prefix = f'https://github.com/{REPO}/releases/download/v{CURRENT}/'
    return all(f']({prefix}{name})' in template for name in (ARCHIVE, CHECKSUMS))


def release_notes(info):
    template = release_template()
    return template + "\n\n### 文件校验\n\n" + (
        "校验值用于核对文件是否与发布记录一致，不能证明文件安全。\n\n"
        "```text\n" + info + "```\n")


def preflight():
    folder = Path("dist")
    digest = sha((folder/ARCHIVE).read_bytes())
    binary = verify_package(folder, digest)
    info = file_info(folder, 'v'+CURRENT, os.environ['GITHUB_SHA'], digest, binary)
    (folder/'RELEASE.md').write_text(release_notes(info), encoding='utf-8')


def review_info(folder,doc,tag,commit):
    if not re.fullmatch("[a-f0-9]{40}",commit) or doc.get("target_commitish") != commit:
        raise ValueError("Release source mismatch")
    digest,data = verify(folder,doc,tag)
    return file_info(folder, tag, commit, digest, data)


def verify_notes(doc, info):
    body = doc.get('body')
    if not isinstance(body, str) or body.replace('\r\n', '\n').strip() != release_notes(info).strip():
        raise ValueError("Published checksums or release notes differ from the verified files")


def recheck(current, fresh, expected, info):
    # The release id alone stays the same if attachments or notes are edited.
    if (fresh['id'] != current['id'] or fresh.get('target_commitish') != current['target_commitish']
            or published_assets(fresh, expected) != published_assets(current, expected)):
        raise RuntimeError('Verified release changed during cleanup')
    verify_notes(fresh, info)


def main():
    if os.environ.get('GITHUB_REPOSITORY')!=REPO or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise RuntimeError('Only run on the canonical main branch')
    distribute = zip_declared(release_template())
    if sys.argv[1:] == ['--plan']:
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            print(f'zip_release={str(distribute).lower()}', file=output)
        if not distribute:
            print('No public ZIP declared for this version. No release or cleanup.')
        return
    if not distribute:
        raise RuntimeError('This version does not declare a public ZIP')
    if sys.argv[1:]==["--preflight"]:
        return preflight()
    api=f'repos/{REPO}/releases'
    expected='v'+CURRENT
    def latest():
        data=json.loads(gh('api',api+'/latest'))
        if data['tag_name']!=expected or data['draft'] or data['prerelease']:
            raise RuntimeError('Latest published stable release does not match VERSION')
        return data
    current=latest()
    published_assets(current,expected)
    with tempfile.TemporaryDirectory() as d:
        gh('release','download',expected,'--pattern',ARCHIVE,'--pattern',CHECKSUMS,'--dir',d)
        info=review_info(d,current,expected,os.environ["GITHUB_SHA"])
        verify_notes(current,info)
        digest=os.environ["SCANNED_ZIP_SHA"]
        print(info)
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as summary:
            print("### 文件复核信息\n\n```text\n"+info+"```",file=summary)
    pages=json.loads(gh('api',api+'?per_page=100','--paginate','--slurp'))
    old=plan(expected,[r for p in pages for r in p])
    print('Verified',expected,digest,'older releases',len(old))
    for tag in old:
        recheck(current,latest(),expected,info)
        gh('release','delete',tag,'--cleanup-tag','--yes')
        print('Pruned',tag)

if __name__=='__main__':main()
