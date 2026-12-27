"""Read the organization of the signer accepted by Windows for a local program."""
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
from uuid import UUID


class _FileInfo(c.Structure):
    _fields_ = [('size', w.DWORD), ('path', w.LPCWSTR), ('handle', w.HANDLE),
                ('subject', c.c_void_p)]


class _TrustData(c.Structure):
    _fields_ = [('size', w.DWORD), ('policy', c.c_void_p), ('client', c.c_void_p),
                ('ui', w.DWORD), ('revocation', w.DWORD), ('kind', w.DWORD),
                ('file', c.POINTER(_FileInfo)), ('action', w.DWORD), ('state', w.HANDLE),
                ('url', w.LPWSTR), ('flags', w.DWORD), ('context', w.DWORD),
                ('settings', c.c_void_p)]


class _ProviderCert(c.Structure):
    # Only the documented prefix of CRYPT_PROVIDER_CERT is accessed.
    _fields_ = [('size', w.DWORD), ('certificate', c.c_void_p)]


def _library(name):
    return c.WinDLL(name, use_last_error=True, winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32


def _function(lib, name, result, *params):
    fn = getattr(lib, name)
    fn.argtypes = params
    fn.restype = result
    return fn


def _organization(trust, state):
    # Use the verified signer, not an arbitrary certificate in the file or a timestamp.
    ptr = c.c_void_p
    provider = _function(trust, 'WTHelperProvDataFromStateData', ptr, w.HANDLE)(state)
    if not provider:
        return None
    signer = _function(trust, 'WTHelperGetProvSignerFromChain', ptr, ptr, w.DWORD,
                       w.BOOL, w.DWORD)(provider, 0, False, 0)
    if not signer:
        return None
    leaf = _function(trust, 'WTHelperGetProvCertFromChain', c.POINTER(_ProviderCert),
                     ptr, w.DWORD)(signer, 0)
    if not leaf or leaf.contents.size < c.sizeof(_ProviderCert) or not leaf.contents.certificate:
        return None
    name = _function(_library('crypt32.dll'), 'CertGetNameStringW', w.DWORD, ptr,
                     w.DWORD, w.DWORD, c.c_char_p, w.LPWSTR, w.DWORD)
    args = (leaf.contents.certificate, 3, 0, b'2.5.4.10')  # CERT_NAME_ATTR_TYPE, subject O
    size = name(*args, None, 0)
    if not 1 < size <= 512:
        return None
    value = c.create_unicode_buffer(size)
    if name(*args, value, size) != size or len(value.value) != size - 1:
        return None
    return value.value


def verified_signer(path, handle):
    """Use the local Authenticode policy without UI or network requests."""
    trust = _library('wintrust.dll')
    verify = _function(trust, 'WinVerifyTrust', w.LONG, w.HWND, c.c_void_p, c.POINTER(_TrustData))
    action = (c.c_ubyte * 16).from_buffer_copy(UUID('00aac56b-cd44-11d0-8cc2-00c04fc295ee').bytes_le)
    subject = _FileInfo(c.sizeof(_FileInfo), str(path), handle, None)
    data = _TrustData()
    data.size = c.sizeof(data)
    data.ui = 2  # WTD_UI_NONE
    data.kind = 1  # WTD_CHOICE_FILE
    data.file = c.pointer(subject)
    data.action = 1  # WTD_STATEACTION_VERIFY
    data.flags = 0x1000 | 0x2000  # WTD_CACHE_ONLY_URL_RETRIEVAL | WTD_DISABLE_MD2_MD4
    try:
        if verify(-1, c.byref(action), c.byref(data)) != 0 or not data.state:
            return None
        return _organization(trust, data.state)
    finally:
        data.action = 2  # WTD_STATEACTION_CLOSE
        verify(-1, c.byref(action), c.byref(data))


@contextmanager
def locked_file(path):
    """Keep a read-only handle excluding writes and deletion through process creation."""
    if not path.is_absolute() or len(path.drive) != 2 or path.drive[1:] != ':':
        raise ValueError('需要本机程序路径。')
    kernel = _library('kernel32.dll')
    drive = _function(kernel, 'GetDriveTypeW', w.UINT, w.LPCWSTR)
    if drive(path.anchor) not in (2, 3):  # removable or fixed local drive
        raise ValueError('需要本机程序路径。')
    create = _function(kernel, 'CreateFileW', w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD,
                       c.c_void_p, w.DWORD, w.DWORD, w.HANDLE)
    close = _function(kernel, 'CloseHandle', w.BOOL, w.HANDLE)
    final = _function(kernel, 'GetFinalPathNameByHandleW', w.DWORD, w.HANDLE, w.LPWSTR,
                      w.DWORD, w.DWORD)
    handle = create(str(path), 0x80000000, 1, None, 3, 0, None)  # READ, SHARE_READ, OPEN_EXISTING
    if handle == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        buf = c.create_unicode_buffer(32768)
        length = final(handle, buf, len(buf), 0)
        if not 0 < length < len(buf):
            raise OSError('无法确认程序路径。')
        actual = Path(buf.value.removeprefix('\\\\?\\'))
        if actual != path:
            raise ValueError('程序路径不是所选的本地文件。')
        yield handle
    finally:
        close(handle)
