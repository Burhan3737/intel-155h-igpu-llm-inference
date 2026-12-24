"""Where does the RAM go? One CSV row per second for one process. Reads Windows counters only, starts and changes nothing.

free_mib            free RAM of the whole laptop ("available", what the 2 GiB limit looks at)
working_set_mib     RAM the process has in use, including shared and file pages
private_ws_mib      the part of it that belongs to the process alone
private_commit_mib  memory the process reserved for itself, in RAM or not
gpu_shared_mib      GPU memory of the process. An integrated GPU has no memory of its own, so this is normal RAM
file_mib            working set minus private part: mapped model files and memory shared with the GPU driver
modified_mib        whole laptop: changed file pages waiting to be written to disk
"""
import ctypes as C
import re
import sys
import threading
import time
from ctypes import wintypes as W

sys.dont_write_bytecode = True
import winsys  # noqa: E402  (bench/winsys.py; the caller puts bench/ on sys.path)

FIELDS = ["t_s", "free_mib", "working_set_mib", "private_ws_mib", "private_commit_mib", "gpu_shared_mib", "file_mib", "modified_mib"]
MIB = 1024 * 1024


class _Ex2(C.Structure):  # PROCESS_MEMORY_COUNTERS_EX2, Windows 11
    _fields_ = [("cb", W.DWORD), ("faults", W.DWORD), ("peak_ws", C.c_size_t), ("ws", C.c_size_t), ("q1", C.c_size_t),
                ("q2", C.c_size_t), ("q3", C.c_size_t), ("q4", C.c_size_t), ("pagefile", C.c_size_t),
                ("peak_pagefile", C.c_size_t), ("private", C.c_size_t), ("private_ws", C.c_size_t), ("shared_commit", C.c_uint64)]


class _Query:
    """Windows performance counters, one value per instance."""

    def __init__(self, **paths):
        self.q, self.counters = C.c_void_p(), {}
        if winsys.pdh.PdhOpenQueryW(None, None, C.byref(self.q)):
            raise OSError("PdhOpenQuery failed")
        for key, path in paths.items():
            h = C.c_void_p()
            if winsys.pdh.PdhAddEnglishCounterW(self.q, path, None, C.byref(h)) == 0:
                self.counters[key] = h

    def read(self):
        out = {}
        if winsys.pdh.PdhCollectQueryData(self.q):
            return out
        for key, h in self.counters.items():
            size, count = W.DWORD(0), W.DWORD(0)
            winsys.pdh.PdhGetFormattedCounterArrayW(h, 0x200, C.byref(size), C.byref(count), None)
            if not size.value:
                continue
            buf = (C.c_ubyte * size.value)()
            if winsys.pdh.PdhGetFormattedCounterArrayW(h, 0x200, C.byref(size), C.byref(count), buf) == 0:
                items = C.cast(buf, C.POINTER(winsys._CounterItem))
                out[key] = {items[i].name: items[i].value.value for i in range(count.value) if items[i].value.status in (0, 1)}
        return out

    def close(self):
        winsys.pdh.PdhCloseQuery(self.q)


class MemLog(threading.Thread):
    def __init__(self, pid, path, interval=1.0):
        super().__init__(daemon=True)
        self.pid, self.path, self.interval = pid, path, interval
        self.rows, self.error, self.halt = [], None, threading.Event()
        self.handle = winsys.k32.OpenProcess(0x1000 | 0x0010, False, pid)  # limited query, read
        self.t0 = time.monotonic()

    def sample(self, query):
        m = _Ex2()
        m.cb = C.sizeof(m)
        if not winsys.psapi.GetProcessMemoryInfo(self.handle, C.byref(m), m.cb):
            return None
        c = query.read()
        gpu = [v for k, v in c.get("gpu", {}).items() if re.match(rf"pid_{self.pid}_", k)]
        return {"t_s": round(time.monotonic() - self.t0, 1), "free_mib": round(winsys.memory()["available_mib"]),
                "working_set_mib": m.ws // MIB, "private_ws_mib": m.private_ws // MIB, "private_commit_mib": m.private // MIB,
                "gpu_shared_mib": round(sum(gpu) / MIB) if gpu else 0, "file_mib": (m.ws - m.private_ws) // MIB,
                "modified_mib": round(sum(c.get("modified", {}).values()) / MIB)}

    def run(self):
        query = None
        try:
            with open(self.path, "w", encoding="utf-8", newline="\n") as f:
                f.write(",".join(FIELDS) + "\n")
                while not self.halt.wait(self.interval):
                    if query is None or (len(self.rows) % 5 == 0 and not self.rows[-1]["gpu_shared_mib"]):
                        if query:
                            query.close()  # a new query also sees processes that started using the GPU later
                        query = _Query(gpu=r"\GPU Process Memory(*)\Shared Usage", modified=r"\Memory\Modified Page List Bytes")
                    row = self.sample(query)
                    if row is None:
                        break
                    self.rows.append(row)
                    f.write(",".join(str(row[k]) for k in FIELDS) + "\n")
                    f.flush()  # survives a restart of the laptop
        except Exception as e:  # logging must never stop a check, but it must not fail silently either
            self.error = repr(e)
        finally:
            if query:
                query.close()

    def stop(self):
        self.halt.set()
        if self.is_alive():
            self.join(10)
        winsys.k32.CloseHandle(self.handle)

    def peak(self):
        """The row with the least free RAM."""
        return min(self.rows, key=lambda r: r["free_mib"]) if self.rows else None
