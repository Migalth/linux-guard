"""Optional native byte-processing helper. Never required for ClamAV scans."""
from __future__ import annotations
import ctypes
from pathlib import Path

_LIB = None
_BACKEND = "python-fallback"


def _load():
    global _LIB, _BACKEND
    if _LIB is not None:
        return _LIB
    candidates = [Path(__file__).parent / "native" / "liblgfast.so"]
    for candidate in candidates:
        try:
            lib = ctypes.CDLL(str(candidate))
            lib.lg_count_byte.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ubyte]
            lib.lg_count_byte.restype = ctypes.c_size_t
            lib.lg_native_backend.restype = ctypes.c_char_p
            _LIB = lib
            _BACKEND = lib.lg_native_backend().decode("ascii", "replace")
            return _LIB
        except (OSError, AttributeError):
            continue
    return None


def backend_name() -> str:
    _load()
    return _BACKEND


def count_byte(data: bytes, value: int) -> int:
    """Count a byte in a buffer; native when available, Python otherwise."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data precisa ser bytes-like")
    if not isinstance(value, int) or not 0 <= value <= 255:
        raise ValueError("value precisa estar entre 0 e 255")
    raw = bytes(data)
    lib = _load()
    if lib is None or not raw:
        return raw.count(bytes((value,)))
    buf = ctypes.create_string_buffer(raw, len(raw))
    return int(lib.lg_count_byte(buf, len(raw), value))
