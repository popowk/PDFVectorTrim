"""Cross-build the offline Windows application, with an explicit allowlist of inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
work=ROOT/'build'
dist=ROOT/'dist'
version=Path('VERSION').read_text().strip()
if not re.fullmatch(r'(?:0|[1-9]\d{0,4})(?:\.(?:0|[1-9]\d{0,4})){2}',version) or max(map(int,version.split('.')))>65535:
    raise ValueError("Bad version")
if not sys.flags.dont_write_bytecode:
    sys.dont_write_bytecode=True

def digest(b):
    return hashlib.sha256(b).hexdigest()

def payload():
    inputs={}
    def add(n,b):
        if not re.fullmatch('[a-zA-Z0-9._+/-]{1,127}',n) or any(c in ('','.','..') for c in n.split('/')):
            raise ValueError(n)
        if n.lower() in inputs:raise ValueError(n)
        inputs[n.lower()]=(n,b)
    for dep in json.loads(Path('runtime.lock.json').read_text()):
        loc=work/'deps'/dep['name']
        if not loc.exists():
            if not dep['url'].startswith(('https://www.python.org/','https://files.pythonhosted.org/')):
                raise ValueError('Dependency origin')
            with urllib.request.urlopen(dep['url'],timeout=90) as response:
                blob=response.read(32*1024*1024)
            if digest(blob)!=dep['sha256']:raise ValueError('Dependency digest')
            loc.write_bytes(blob)
        blob=loc.read_bytes()
        if digest(blob)!=dep['sha256']:raise ValueError('Digest mismatch '+loc.name)
        if dep['name'].startswith('pypdf-'):
            add('pypdf.zip',blob)
            continue
        with zipfile.ZipFile(loc) as z:
            for info in z.infolist():
                if not info.is_dir():add(info.filename,z.read(info))
    for n in ['engine.py','illustrator.py','markers.py','run.py','updates.py','winsafety.py','diagnostics.py','probe.py','resources.py','review.py','artwork.py','exports.py','drawingml.py','vectors.py']:
        b=Path('core',n).read_bytes()
        compile(b,n,'exec')
        add(n,b)
    sys.path.insert(0,str(ROOT/'core'))
    from drawingml import blank
    add('blank.pptx',blank())
    add('VTracer-LICENSE.txt',Path('docs/VTracer-LICENSE.txt').read_bytes())
    add('review.html',Path('core/review.html').read_text(encoding='utf-8').encode('utf-8'))
    add('VERSION',(version+'\n').encode('ascii'))
    out=bytearray(b'VTB1'+struct.pack('<I',len(inputs)))
    for name,b in sorted(inputs.values()):
        nb=name.encode('ascii')
        out+=struct.pack('<II',len(nb),len(b))+nb+b
    return bytes(out)

def build():
    (work/'deps').mkdir(parents=True,exist_ok=True)
    dist.mkdir(exist_ok=True)
    blob=payload()
    (work/'runtime.bin').write_bytes(blob)
    (work/'vtbuild.h').write_text('#define VT_VERSION L"'+version+'"\n#define VT_CACHE L"'+version+'-'+digest(blob)[:20]+'"\n')
    subprocess.run([sys.executable,'app/resources.py'],check=True)
    zig=([os.environ['ZIG']] if os.environ.get('ZIG') else ['zig'] if shutil.which('zig') else [sys.executable,'-m','ziglang'])
    exe=dist/'PDFVectorTrim.exe'
    args=['cc','-target','x86_64-windows-gnu','-municode','-Wl,--subsystem,windows',
        '-Os','-s','-Wall','-Wextra','-Werror','-fstack-protector-strong',
        '-ffile-prefix-map='+str(ROOT)+'=.','-Ibuild','app/main.c','build/VectorTrim.res','-o',str(exe),
        '-luser32','-lshell32','-lgdi32','-lcomdlg32','-lcomctl32','-ladvapi32','-lversion','-lgdiplus','-ldwmapi','-lbcrypt']
    subprocess.run(zig+args,check=True)
    sys.path.insert(0,str(ROOT/'core'))
    from updates import ARCHIVE,EXE,inspect_pe,read_package
    data=exe.read_bytes()
    if data.count(blob)!=1 or str(ROOT).encode() in data:raise ValueError('Bundle verification')
    inspect_pe(data,version)
    print('Verified',version,exe.name,len(data),digest(data))
    if os.name=='nt':
        subprocess.run([str(exe),'--self-test'],timeout=70,check=True)

    package=dist/ARCHIVE
    # Build only from the verified binary, never the contents of the dist directory.
    entry=zipfile.ZipInfo(EXE,(2020,1,1,0,0,0))
    entry.create_system=3
    entry.external_attr=0o100755<<16
    with zipfile.ZipFile(package,'w',allowZip64=False) as archive:
        archive.writestr(entry,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    with package.open('rb') as stream:
        if read_package(stream,version)!=data:raise ValueError('ZIP round-trip failed')
    zip_digest=digest(package.read_bytes())
    (dist/'SHA256SUMS.txt').write_text(zip_digest+'  '+ARCHIVE+'\n'+digest(data)+'  '+EXE+'\n',encoding='ascii')
    print('Verified release ZIP',package.name,package.stat().st_size,zip_digest)

if __name__=='__main__':build()
