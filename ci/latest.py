"""Publish the checked EXE and keep only the verified current stable application release."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from release_package import (CURRENT, EXE, REPO, ROOT, inspect_pe,
                             published_assets, sha, verify_package)


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', tag):
        return None
    return tuple(map(int, tag[1:].split('.')))


def plan(keep, releases):
    current = version(keep)
    if not current:
        raise ValueError('Unexpected release tag')
    result = []
    for release in releases:
        tag = release['tag_name']
        v = version(tag)
        if release['draft'] or release.get('prerelease') or not v or tag == keep:
            continue
        if v >= current:
            raise ValueError('A newer or ambiguous release exists')
        result.append(tag)
    return result


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True, encoding='utf-8').strip()


def check_scanned(digests):
    expected = (os.environ.get("SCANNED_ZIP_SHA"), os.environ.get("SCANNED_EXE_SHA"))
    if not all(re.fullmatch("[a-f0-9]{64}", val or "") for val in expected) or digests != expected:
        raise ValueError("ZIP or EXE does not match the completed security scan")


def checked_candidate(folder):
    # The ZIP and checksum list are used only within Actions. Keep both integrity
    # checks and all scanner checks before selecting the sole public file.
    digest = os.environ['SCANNED_ZIP_SHA']
    data = verify_package(folder, digest)
    check_scanned((digest, sha(data)))
    return data


def verify(folder, doc, expected):
    size, digest = published_assets(doc, expected)[EXE]
    if digest != os.environ.get('SCANNED_EXE_SHA'):
        raise ValueError('Published digest differs from the scanned EXE')
    with (Path(folder) / EXE).open('rb') as stream:
        data = stream.read(size + 1)
    if len(data) != size or sha(data) != digest:
        raise ValueError('Published EXE digest or size mismatch')
    inspect_pe(data, CURRENT)
    return data


def file_info(tag, commit, data):
    if not re.fullmatch("[a-f0-9]{40}", commit) or tag != 'v'+CURRENT:
        raise ValueError("Release identity mismatch")
    digest = sha(data)
    if digest != os.environ.get('SCANNED_EXE_SHA'):
        raise ValueError('Release file does not match the completed security scan')
    return (f"PDFVectorTrim {tag} · Windows x64\n"
            f"源码 https://github.com/{REPO}/tree/{commit}\n"
            f"{EXE} · {len(data):,} 字节\n"
            f"SHA-256  {digest}\n")


def release_template():
    template = (ROOT / 'RELEASE.md').read_text(encoding='utf-8').rstrip()
    if not template.startswith(f"## PDFVectorTrim {CURRENT} "):
        raise ValueError("Release notes do not match VERSION")
    if '/releases/download/' in template:
        raise ValueError("Release download links are generated from the verified EXE")
    return template


def release_notes(info):
    title, body = release_template().split('\n', 1)
    link = f'https://github.com/{REPO}/releases/download/v{CURRENT}/{EXE}'
    return (f"{title}\n\n[下载 {EXE}]({link})\n\n{body.strip()}\n\n"
            "### 文件校验\n\n"
            "校验值用于核对文件是否与发布记录一致，不能证明文件安全。\n\n"
            "```text\n" + info + "```\n")


def preflight():
    data = checked_candidate(Path('dist'))
    notes = release_notes(file_info('v'+CURRENT, os.environ['GITHUB_SHA'], data))
    # Keep the publication directory separate from the CI inputs.
    out = Path('build') / 'publish'
    out.mkdir(parents=True, exist_ok=False)
    with (out / EXE).open('xb') as stream:
        stream.write(data)
    if (out / EXE).read_bytes() != data:
        raise ValueError("Staged EXE changed")
    (out / 'RELEASE.md').write_text(notes, encoding='utf-8')


def review_info(folder, doc, tag, commit):
    if not re.fullmatch("[a-f0-9]{40}", commit) or doc.get("target_commitish") != commit:
        raise ValueError("Release source mismatch")
    return file_info(tag, commit, verify(folder, doc, tag))


def verify_notes(doc, info):
    body = doc.get('body')
    if not isinstance(body, str) or body.replace('\r\n', '\n').strip() != release_notes(info).strip():
        raise ValueError("Published checksums or release notes differ from the verified files")


def recheck(current, fresh, expected, info):
    if (fresh['id'] != current['id'] or fresh.get('target_commitish') != current.get('target_commitish')
            or published_assets(fresh, expected) != published_assets(current, expected)):
        raise RuntimeError('Verified release changed during cleanup')
    verify_notes(fresh, info)


def main():
    if os.environ.get('GITHUB_REPOSITORY') != REPO or os.environ.get('GITHUB_REF') != 'refs/heads/main':
        raise RuntimeError('Only run on the canonical main branch')
    if sys.argv[1:] == ['--preflight']:
        return preflight()
    if sys.argv[1:] != ['--verify-and-cleanup']:
        raise ValueError('Expected --preflight or --verify-and-cleanup')
    api = f'repos/{REPO}/releases'
    expected = 'v'+CURRENT
    commit = os.environ['GITHUB_SHA']

    def latest():
        data = json.loads(gh('api', api+'/latest'))
        if data['tag_name'] != expected or data['draft'] or data['prerelease']:
            raise RuntimeError('Latest published stable release does not match VERSION')
        if gh('api', f'repos/{REPO}/commits/{expected}', '--jq', '.sha') != commit:
            raise RuntimeError('Published tag does not point at the tested commit')
        return data

    current = latest()
    published_assets(current, expected)
    candidate = checked_candidate(Path('dist'))
    with tempfile.TemporaryDirectory() as d:
        gh('release', 'download', expected, '--pattern', EXE, '--dir', d)
        info = review_info(d, current, expected, commit)
        if (Path(d) / EXE).read_bytes() != candidate:
            raise ValueError('Published bytes do not match the checked candidate')
        verify_notes(current, info)
        print(info)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            print("### 文件复核信息\n\n```text\n"+info+"```", file=summary)
    pages = json.loads(gh('api', api+'?per_page=100', '--paginate', '--slurp'))
    old = plan(expected, [r for page in pages for r in page])
    print('Verified', expected, sha(candidate), 'older releases', len(old))
    for tag in old:
        recheck(current, latest(), expected, info)
        gh('release', 'delete', tag, '--cleanup-tag', '--yes')
        print('Pruned', tag)


if __name__ == '__main__':
    main()
