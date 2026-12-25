"""Writes to so many MiB of new memory once. They are free again when this program ends, which is why it is a program of its own. bench.py
starts it before every run whose speed counts, see check_memory() there.

    python -I -B bench\\fill_ram.py 14336
"""
import ctypes
import sys

if __name__ == "__main__":
    size = int(sys.argv[1]) << 20
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.VirtualAlloc.restype = ctypes.c_void_p
    kernel32.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
    block = kernel32.VirtualAlloc(None, size, 0x3000, 0x04)  # reserve and commit, for reading and writing
    if not block:
        raise ctypes.WinError(ctypes.get_last_error())
    ctypes.memset(block, 1, size)
