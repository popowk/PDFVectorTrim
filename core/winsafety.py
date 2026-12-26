"""Windows download policy and antimalware inspection for a staged EXE.

Only the update bytes, never artwork, enter these APIs. A veto, inability to
scan, or a cancelled Windows dialog must leave the current application intact.
"""
import ctypes as c
from ctypes import wintypes as w
import os
from uuid import UUID


class SecurityError(Exception):
    pass


def require_scan(status, result):
    # AMSI_RESULT_CLEAN and AMSI_RESULT_NOT_DETECTED are the only clear outcomes.
    if status != 0:
        raise SecurityError(f"Windows 未完成扫描，已停止更新。({status & 0xFFFFFFFF:08X})")
    if result not in (0, 1):
        raise SecurityError("安全软件未放行新版，已停止。请查看防护记录。")


def scan(data, name):
    amsi = c.WinDLL("amsi.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    context = c.c_void_p()
    amsi.AmsiInitialize.argtypes = [w.LPCWSTR, c.POINTER(c.c_void_p)]
    amsi.AmsiInitialize.restype = c.c_long
    amsi.AmsiScanBuffer.argtypes = [c.c_void_p, c.c_void_p, w.ULONG, w.LPCWSTR,
                                    c.c_void_p, c.POINTER(c.c_int)]
    amsi.AmsiScanBuffer.restype = c.c_long
    amsi.AmsiUninitialize.argtypes = [c.c_void_p]
    amsi.AmsiUninitialize.restype = None
    if amsi.AmsiInitialize("PDFVectorTrim", c.byref(context)) != 0 or not context:
        raise SecurityError("Windows 安全扫描服务不可用，已停止更新。")
    try:
        result = c.c_int(-1)
        status = amsi.AmsiScanBuffer(context, c.c_char_p(data), len(data), name,
                                     None, c.byref(result))
        require_scan(status, result.value)
    finally:
        amsi.AmsiUninitialize(context)


def allow_execution(policy, prompt):
    if policy == 0:  # S_OK
        return
    if policy != 1:  # S_FALSE requires the user's Windows dialog
        raise SecurityError("Windows 策略阻止此更新，请查看防护记录。")
    status, action = prompt()
    if status != 0 or action != 2:  # ATTACHMENT_ACTION_EXEC
        raise SecurityError("未获得 Windows 确认，已停止更新。")


def save_attachment(path, source, report):
    """Use the Windows attachment manager to retain web origin and apply OS policy."""
    ole = c.WinDLL("ole32.dll", winmode=0x800)
    ptr = c.c_void_p
    ole.CoInitializeEx.argtypes = [ptr, w.DWORD]
    ole.CoInitializeEx.restype = c.c_long
    ole.CoUninitialize.argtypes = []
    ole.CoUninitialize.restype = None
    ole.CoCreateInstance.argtypes = [ptr, ptr, w.DWORD, ptr, c.POINTER(ptr)]
    ole.CoCreateInstance.restype = c.c_long
    if ole.CoInitializeEx(None, 2) not in (0, 1):
        raise SecurityError("无法启动 Windows 附件检查，已停止更新。")
    obj = ptr()
    try:
        clsid = c.create_string_buffer(UUID('4125dd96-e03a-4103-8f70-e0597d803b9c').bytes_le)
        iid = c.create_string_buffer(UUID('73db1241-1e85-4581-8e4f-a81e1d0f8c57').bytes_le)
        if ole.CoCreateInstance(clsid, None, 1, iid, c.byref(obj)) != 0 or not obj:
            raise SecurityError("Windows 附件检查不可用，已停止更新。")
        table = c.cast(obj, c.POINTER(c.POINTER(ptr)))[0]

        def method(slot, *types):
            return c.WINFUNCTYPE(c.c_long, ptr, *types)(table[slot])

        def prompt():
            report('t', '等待 Windows 安全确认')
            action = c.c_int(0)
            # IAttachmentExecute::Prompt, ATTACHMENT_PROMPT_EXEC
            hr = method(10, w.HWND, c.c_int, c.POINTER(c.c_int))(obj, None, 2, c.byref(action))
            return hr, action.value

        try:
            # IAttachmentExecute, in shobjidl_core.h order: SetLocalPath,
            # SetSource, Save (may remove the file), CheckPolicy.
            if (method(5, w.LPCWSTR)(obj, str(path)) != 0 or
                    method(7, w.LPCWSTR)(obj, source) != 0 or method(11)(obj) != 0):
                raise SecurityError("Windows 未允许保存新版，已停止。请查看防护记录。")
            allow_execution(method(9)(obj), prompt)
        finally:
            method(2)(obj)  # Release
    finally:
        ole.CoUninitialize()


def approve(path, source, data, report):
    if os.name != 'nt':
        raise SecurityError("无法执行 Windows 安全检查，已停止更新。")
    try:
        report('t', '正在通过 Windows 扫描更新文件')
        scan(data, str(path))
        report('t', '正在核对 Windows 附件策略')
        save_attachment(path, source, report)
    except OSError as exc:
        raise SecurityError("Windows 未完成安全检查，已停止更新。") from exc
