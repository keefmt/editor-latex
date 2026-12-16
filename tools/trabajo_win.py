"""Vincula un proceso hijo y sus descendientes a este proceso (Job Object de Windows).

Si quien lo creó termina, aunque sea de golpe, Windows mata a los hijos: no quedan
compilaciones huérfanas. Fuera de Windows, o si falla, no hace nada.
"""
import sys

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes as w

    class _Basica(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", w.DWORD),
                    ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", w.DWORD),
                    ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class _Extendida(ctypes.Structure):
        _fields_ = [("Basica", _Basica), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]

    _k = ctypes.WinDLL("kernel32", use_last_error=True)
    _k.CreateJobObjectW.restype = w.HANDLE
    _k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    _k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    _k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    _k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
    _k.CloseHandle.argtypes = [w.HANDLE]
    _MATAR_AL_CERRAR = 0x2000
    _INFO_EXTENDIDA = 9


class Trabajo:
    def __init__(self, proceso):
        self._h = None
        if sys.platform != "win32":
            return
        h = _k.CreateJobObjectW(None, None)
        if not h:
            return
        info = _Extendida()
        info.Basica.LimitFlags = _MATAR_AL_CERRAR
        if _k.SetInformationJobObject(h, _INFO_EXTENDIDA, ctypes.byref(info), ctypes.sizeof(info)) \
                and _k.AssignProcessToJobObject(h, int(proceso._handle)):
            self._h = h
        else:
            _k.CloseHandle(h)

    def matar(self):
        if self._h:
            _k.TerminateJobObject(self._h, 1)

    def cerrar(self):
        """Suelta el trabajo; si quedaba algún descendiente, muere aquí."""
        if self._h:
            _k.CloseHandle(self._h)
            self._h = None
