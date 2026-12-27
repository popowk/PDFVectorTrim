"""Read-only inspection of the exact Windows artifact before release."""
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from release_package import ARCHIVE, CLIENT_SCRIPTS, EXE, sha, verify_package

ROOT = Path(__file__).resolve().parents[1]


def stage(dist, dest, digest, payload_digest, length):
    """Use fixed paths for the EXE and numeric names for the embedded files."""
    binary = verify_package(dist, digest)
    shutil.copyfile(dist / ARCHIVE, dest / ARCHIVE)
    (dest / EXE).write_bytes(binary)
    if not 8 < length <= len(binary):
        raise ValueError("Bad payload length")
    offsets = [m.start() for m in re.finditer(b'VTB1', binary)]
    if len(offsets) > 32:
        raise ValueError("Unexpected payload markers")
    offsets = [i for i in offsets if i + length <= len(binary)
               and sha(binary[i:i + length]) == payload_digest]
    if len(offsets) != 1:
        raise ValueError("Embedded runtime does not match the Windows build")
    block = memoryview(binary)[offsets[0]:offsets[0]+length]
    count, = struct.unpack_from("<I", block, 4)
    if not 10 < count <= 600:
        raise ValueError("Bad runtime count")
    p = 8
    members = dest / "runtime"
    members.mkdir()
    expected_scripts = set(CLIENT_SCRIPTS)
    for i in range(count):
        a, b = struct.unpack_from("<II", block, p)
        p += 8
        if not 0 < a < 128 or p + a + b > len(block):
            raise ValueError("Bad runtime entry")
        name = bytes(block[p:p+a]).decode("ascii")
        if name.replace("\\", "/").rsplit("/", 1)[-1].casefold() in {
                "updates.py", "winsafety.py", "release_package.py"}:
            raise ValueError("Unexpected update or release tooling in desktop runtime")
        if "/" not in name and name.casefold().endswith((".py", ".pyc", ".pyw")):
            if name not in expected_scripts:
                raise ValueError("Unexpected or duplicate desktop script")
            expected_scripts.remove(name)
            source = (ROOT / "core" / name).read_bytes()
            embedded = bytes(block[p+a:p+a+b])
            if embedded.replace(b"\r\n", b"\n") != source.replace(b"\r\n", b"\n"):
                raise ValueError("Desktop script differs from the source being released")
        suffix = Path(name).suffix
        if not re.fullmatch(r'(?:\.[A-Za-z0-9_+-]{1,32})?', suffix):
            raise ValueError("Unexpected suffix")
        p += a
        (members / (str(i) + suffix)).write_bytes(block[p:p+b])
        p += b
    if expected_scripts:
        raise ValueError("Incomplete desktop scripts")
    if p != len(block):
        raise ValueError("Runtime bytes not accounted for")
    print("Prepared Windows ZIP, EXE and", count, "runtime members", flush=True)
    return count + 2


def snapshot(folder):
    return {f.relative_to(folder): sha(f.read_bytes()) for f in folder.rglob('*') if f.is_file()}


def scan(folder, expected):
    before = snapshot(folder)
    if len(before) != expected:
        raise RuntimeError("Incomplete staging before scan")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
                    str(ROOT / "ci" / "defender.ps1"), str(folder)],
                   check=True, timeout=480)
    if snapshot(folder) != before:
        raise RuntimeError("A staged file was removed or changed during the scan")


def main():
    dist = ROOT / "dist"
    digest = os.environ["BUILD_ZIP_SHA"]
    with tempfile.TemporaryDirectory(prefix="scan-pdfvectortrim-") as d:
        folder = Path(d)
        expected = stage(dist, folder, digest, os.environ["RUNTIME_SHA"],
                         int(os.environ["RUNTIME_BYTES"]))
        scan(folder, expected)
    binary = verify_package(dist, digest)
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("zip_sha=" + digest, file=output)
            print("exe_sha=" + sha(binary), file=output)
    print("Verified scanned ZIP", digest)
    print("Verified scanned EXE", sha(binary))


if __name__ == "__main__":
    main()
