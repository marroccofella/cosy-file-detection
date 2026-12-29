"""Check the exact Windows file object and mark it for deletion via the same handle."""
import ctypes as ct
from ctypes import wintypes as w
import stat
from contextlib import contextmanager


class Metadata(ct.Structure):
    _fields_ = [("attributes", w.DWORD), ("created", w.FILETIME), ("accessed", w.FILETIME),
                ("written", w.FILETIME), ("volume", w.DWORD), ("high", w.DWORD),
                ("low", w.DWORD), ("links", w.DWORD), ("index_high", w.DWORD), ("index_low", w.DWORD)]


api = ct.WinDLL("kernel32", use_last_error=True)
open_file = api.CreateFileW
open_file.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ct.c_void_p, w.DWORD, w.DWORD, ct.c_void_p]
open_file.restype = w.HANDLE
api.CloseHandle.argtypes = [w.HANDLE]
api.GetFileInformationByHandle.argtypes = [w.HANDLE, ct.POINTER(Metadata)]
api.GetFinalPathNameByHandleW.argtypes = [w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD]
api.SetFileInformationByHandle.argtypes = [w.HANDLE, ct.c_int, ct.c_void_p, w.DWORD]


@contextmanager
def checked(path):
    # Read attributes + DELETE, exclusive, OPEN_EXISTING, OPEN_REPARSE_POINT.
    handle = open_file(str(path), 0x10080, 0, None, 3, 0x00200000, None)
    if handle in (None, ct.c_void_p(-1).value):
        raise OSError("Unavailable")
    try:
        name = ct.create_unicode_buffer(32768)
        n = api.GetFinalPathNameByHandleW(handle, name, len(name), 0)
        data = Metadata()
        # The root has already been canonicalized. Keep the handle check exact,
        # even on volumes that have enabled case-sensitive directories.
        if not 0 < n < len(name) or name.value != "\\\\?\\" + str(path):
            raise OSError("Path changed")
        if not api.GetFileInformationByHandle(handle, ct.byref(data)):
            raise OSError("Cannot identify file")
        blocked = (stat.FILE_ATTRIBUTE_DIRECTORY | stat.FILE_ATTRIBUTE_OFFLINE |
                   stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_SYSTEM)
        if data.links != 1 or data.attributes & blocked or not (data.index_low or data.index_high):
            raise OSError("Unsafe file")
        def ticks(t):
            return (t.dwHighDateTime << 32) + t.dwLowDateTime
        yield handle, (data.volume, data.index_high, data.index_low, ticks(data.created),
                       ticks(data.written), (data.high << 32) + data.low)
    finally:
        api.CloseHandle(handle)


def remove(path, fingerprint):
    with checked(path) as (handle, current):
        if current != fingerprint:
            raise OSError("Changed since scan")
        mark = ct.c_ubyte(1)
        if not api.SetFileInformationByHandle(handle, 4, ct.byref(mark), 1):
            raise OSError("Removal refused")
    try:
        path.lstat()
    except FileNotFoundError:
        return
    raise OSError("Could not verify removal")


def confirm(entries):
    lines = [f"{p.parent.name}/{p.name}" for p, _ in entries]
    size = sum(key[-1] for _, key in entries)
    question = (f"Permanently delete {len(lines)} files ({size:,} bytes) without the Recycle Bin?\n\n"
                + "\n".join(lines) +
                "\n\nSelect Yes only if you have stopped the worker, verified these files belong to finished "
                "remote jobs and confirmed authorized removal and recoverable storage independently. "
                "Log references cannot prove this. This is not a secure wipe.")
    return ct.windll.user32.MessageBoxW(None, question, "Cosy File Detection", 0x10134) == 6
