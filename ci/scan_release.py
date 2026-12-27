"""Read-only inspection of the exact Windows artifact before release."""
from contextlib import contextmanager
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
    return sum(f.stat().st_size > 0 for f in dest.rglob('*') if f.is_file())


def check_summary(log, expected):
    scanned = re.search(r'^Scanned files:\s*(\d+)\s*$', log, re.M)
    if (not scanned or int(scanned[1]) < expected
            or not re.search(r'^Infected files:\s*0\s*$', log, re.M)
            or re.search(r'(^ERROR|\bFOUND\b|^Total errors:\s*[1-9])', log, re.M)):
        raise RuntimeError("Incomplete or unsuccessful release scan")


@contextmanager
def definitions(image_id):
    # A named volume is seeded with the signed databases from the image.
    # FreshClam has no application mount and receives no repository secrets.
    volume = subprocess.check_output(["docker", "volume", "create"], text=True).strip()
    if not re.fullmatch(r'[a-f0-9]{64}', volume):
        raise RuntimeError("Unexpected Docker volume name")
    mount = f"type=volume,src={volume},dst=/var/lib/clamav"
    try:
        subprocess.run(["docker", "run", "--rm", "--security-opt=no-new-privileges",
                        "--mount", mount, "--entrypoint", "freshclam", image_id,
                        "--stdout"], check=True, timeout=240)
        yield mount + ",readonly"
    finally:
        subprocess.run(["docker", "volume", "rm", volume], check=True, timeout=45)


def main():
    dist = ROOT / "dist"
    digest = os.environ["BUILD_ZIP_SHA"]
    with tempfile.TemporaryDirectory(prefix="scan-pdfvectortrim-") as d:
        expected = stage(dist, Path(d), digest, os.environ["RUNTIME_SHA"],
                         int(os.environ["RUNTIME_BYTES"]))
        # Pull the official image with its regularly updated signature databases.
        # No credentials, workspace, or network inside the scanning container.
        image = "clamav/clamav:1.5"
        subprocess.run(["docker", "pull", image], check=True)
        image_id = subprocess.check_output(["docker", "image", "inspect", "--format",
                                            "{{.Id}}", image], text=True).strip()
        if not re.fullmatch('sha256:[a-f0-9]{64}', image_id):
            raise RuntimeError("Unexpected image identifier")
        args = ["docker", "run", "--rm", "--network=none", "--read-only",
                "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--user", f"{os.getuid()}:{os.getgid()}",
                "--mount", f"type=bind,src={d},dst=/scan,readonly",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=2048m", "--entrypoint", "clamscan",
                image_id, "--recursive", "--infected", "--stdout", "--official-db-only=yes",
                "--fail-if-cvd-older-than=7", "--alert-exceeds-max=yes",
                "--max-filesize=256M", "--max-scansize=3800M", "--max-files=100000",
                "--max-scantime=1050000", "/scan"]
        with definitions(image_id) as mount:
            args[3:3] = ["--mount", mount]
            run = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 timeout=1800)
            print(run.stdout, flush=True)
            run.check_returncode()
            check_summary(run.stdout, expected)
    binary = verify_package(dist, digest)
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("zip_sha=" + digest, file=output)
            print("exe_sha=" + sha(binary), file=output)
    print("Verified scanned ZIP", digest)
    print("Verified scanned EXE", sha(binary))


if __name__ == "__main__":
    main()
