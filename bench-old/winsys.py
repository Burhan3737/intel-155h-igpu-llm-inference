"""Windows measurements and process control through ctypes. Standard library only.

Everything here is read-only towards the system, except Proc, which starts a
child process inside its own job object so that it (and anything it spawns) can
be stopped without ever looking a process up by name.
"""
import ctypes as C
import os
import re
import subprocess
import threading
import time
import winreg
from ctypes import wintypes as W

k32 = C.WinDLL("kernel32", use_last_error=True)
ntdll = C.WinDLL("ntdll")
psapi = C.WinDLL("psapi", use_last_error=True)
powrprof = C.WinDLL("powrprof")
pdh = C.WinDLL("pdh")
MIB = 1024 * 1024


def _check(ok, what):
    if not ok:
        raise OSError(f"{what} failed, Windows error {C.get_last_error()}")


# ---------------------------------------------------------------- power

class _PowerStatus(C.Structure):
    _fields_ = [("ac", C.c_ubyte), ("flag", C.c_ubyte), ("percent", C.c_ubyte),
                ("saver", C.c_ubyte), ("life", W.DWORD), ("full", W.DWORD)]


def on_ac():
    s = _PowerStatus()
    _check(k32.GetSystemPowerStatus(C.byref(s)), "GetSystemPowerStatus")
    return s.ac == 1


POWER_MODES = {
    "00000000-0000-0000-0000-000000000000": "Balanced (no overlay)",
    "961cc777-2547-4f9d-8174-7d86181b8a7a": "Best power efficiency",
    "3af9b8d9-7c97-431d-ad78-34a8bfea439f": "Better performance",
    "ded574b5-45a0-4f42-8737-46345c09c238": "Best performance",
}


def power():
    s = _PowerStatus()
    _check(k32.GetSystemPowerStatus(C.byref(s)), "GetSystemPowerStatus")
    guid = (C.c_ubyte * 16)()
    mode = None
    if powrprof.PowerGetEffectiveOverlayScheme(C.byref(guid)) == 0:
        import uuid
        g = str(uuid.UUID(bytes_le=bytes(guid)))
        mode = {"guid": g, "name": POWER_MODES.get(g, "unknown")}
    out = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True,
                         text=True, errors="replace", creationflags=0x08000000).stdout
    m = re.search(r"([0-9a-fA-F-]{36})\s*(?:\((.*)\))?", out)
    return {
        "source": {1: "AC", 0: "battery"}.get(s.ac, "unknown"),
        "battery_percent": s.percent if s.percent <= 100 else None,
        "battery_saver": bool(s.saver),
        "plan": {"guid": m.group(1).lower(), "name": m.group(2)} if m else None,
        "windows_power_mode": mode,
    }


# ---------------------------------------------------------------- memory and CPU

class _MemStatus(C.Structure):
    _fields_ = [("len", W.DWORD), ("load", W.DWORD), ("total", C.c_uint64),
                ("avail", C.c_uint64), ("total_page", C.c_uint64), ("avail_page", C.c_uint64),
                ("total_virt", C.c_uint64), ("avail_virt", C.c_uint64), ("ext", C.c_uint64)]


def memory():
    s = _MemStatus()
    s.len = C.sizeof(s)
    _check(k32.GlobalMemoryStatusEx(C.byref(s)), "GlobalMemoryStatusEx")
    return {"total_mib": round(s.total / MIB, 1), "available_mib": round(s.avail / MIB, 1)}


def _cpu_times():
    i, k, u = C.c_uint64(), C.c_uint64(), C.c_uint64()
    _check(k32.GetSystemTimes(C.byref(i), C.byref(k), C.byref(u)), "GetSystemTimes")
    return i.value, k.value + u.value  # kernel time includes idle time


def _load(a, b):
    total = b[1] - a[1]
    return round(100 * (1 - (b[0] - a[0]) / total), 1) if total else None


def cpu_load(seconds=3.0):
    a = _cpu_times()
    time.sleep(seconds)
    return _load(a, _cpu_times())


def hardware():
    def reg(path, name):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                return winreg.QueryValueEx(k, name)[0]
        except OSError:
            return None
    gpus = []
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    for i in range(8):
        name = reg(f"{base}\\{i:04d}", "DriverDesc")
        if name:
            gpus.append({"name": name, "driver": reg(f"{base}\\{i:04d}", "DriverVersion")})
    v = __import__("sys").getwindowsversion()
    return {
        "cpu": (reg(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString") or "").strip(),
        "logical_cpus": os.cpu_count(),
        "ram_total_mib": memory()["total_mib"],
        "gpus": gpus,
        "windows": f"{v.major}.{v.minor}.{v.build}.{reg(r'SOFTWARE\Microsoft\Windows NT\CurrentVersion', 'UBR')}",
    }


# ---------------------------------------------------------------- performance counters

class _CounterValue(C.Structure):
    _fields_ = [("status", W.DWORD), ("_pad", W.DWORD), ("value", C.c_double)]


class _CounterItem(C.Structure):
    _fields_ = [("name", W.LPWSTR), ("value", _CounterValue)]


class Counters:
    """Clock level and thermal zones. A missing counter yields no value, not an error."""
    PATHS = {"cpu_performance_pct": r"\Processor Information(_Total)\% Processor Performance",
             "thermal_zone_k": r"\Thermal Zone Information(*)\Temperature"}

    def __init__(self):
        self.query = C.c_void_p()
        self.counters = {}
        if pdh.PdhOpenQueryW(None, None, C.byref(self.query)):
            return
        for key, path in self.PATHS.items():
            h = C.c_void_p()
            if pdh.PdhAddEnglishCounterW(self.query, path, None, C.byref(h)) == 0:
                self.counters[key] = h
        pdh.PdhCollectQueryData(self.query)

    def read(self):
        out = {}
        if not self.counters or pdh.PdhCollectQueryData(self.query):
            return out
        for key, h in self.counters.items():
            size, count = W.DWORD(0), W.DWORD(0)
            pdh.PdhGetFormattedCounterArrayW(h, 0x200, C.byref(size), C.byref(count), None)
            if not size.value:
                continue
            buf = (C.c_ubyte * size.value)()
            if pdh.PdhGetFormattedCounterArrayW(h, 0x200, C.byref(size), C.byref(count), buf):
                continue
            items = C.cast(buf, C.POINTER(_CounterItem))
            vals = {items[i].name: items[i].value.value for i in range(count.value)
                    if items[i].value.status in (0, 1)}
            if key == "thermal_zone_k":
                out["thermal_c"] = {n.split(".")[-1]: round(v - 273.15, 1) for n, v in vals.items()}
            elif vals:
                out[key] = round(next(iter(vals.values())), 1)
        return out

    def close(self):
        if self.query:
            pdh.PdhCloseQuery(self.query)
            self.query = C.c_void_p()


# ---------------------------------------------------------------- processes

class _BasicLimits(C.Structure):
    _fields_ = [("t1", C.c_int64), ("t2", C.c_int64), ("flags", W.DWORD),
                ("min_ws", C.c_size_t), ("max_ws", C.c_size_t), ("active", W.DWORD),
                ("affinity", C.c_size_t), ("priority", W.DWORD), ("sched", W.DWORD)]


class _ExtLimits(C.Structure):
    _fields_ = [("basic", _BasicLimits), ("io", C.c_uint64 * 6),
                ("proc_mem", C.c_size_t), ("job_mem", C.c_size_t),
                ("peak_proc", C.c_size_t), ("peak_job", C.c_size_t)]


class _PidList(C.Structure):
    _fields_ = [("assigned", W.DWORD), ("count", W.DWORD), ("pids", C.c_size_t * 256)]


class _ProcMem(C.Structure):
    _fields_ = [("cb", W.DWORD), ("faults", W.DWORD), ("peak_ws", C.c_size_t), ("ws", C.c_size_t),
                ("q1", C.c_size_t), ("q2", C.c_size_t), ("q3", C.c_size_t), ("q4", C.c_size_t),
                ("pagefile", C.c_size_t), ("peak_pagefile", C.c_size_t)]


for f, res, args in [
    (k32.CreateJobObjectW, W.HANDLE, [C.c_void_p, W.LPCWSTR]),
    (k32.SetInformationJobObject, W.BOOL, [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]),
    (k32.QueryInformationJobObject, W.BOOL, [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.c_void_p]),
    (k32.AssignProcessToJobObject, W.BOOL, [W.HANDLE, W.HANDLE]),
    (k32.TerminateJobObject, W.BOOL, [W.HANDLE, W.UINT]),
    (k32.OpenProcess, W.HANDLE, [W.DWORD, W.BOOL, W.DWORD]),
    (k32.CloseHandle, W.BOOL, [W.HANDLE]),
    (k32.QueryFullProcessImageNameW, W.BOOL, [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]),
    (psapi.GetProcessMemoryInfo, W.BOOL, [W.HANDLE, C.c_void_p, W.DWORD]),
    (psapi.EnumProcessModulesEx, W.BOOL, [W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), W.DWORD]),
    (psapi.GetModuleBaseNameW, W.DWORD, [W.HANDLE, W.HMODULE, W.LPWSTR, W.DWORD]),
    (ntdll.NtResumeProcess, C.c_long, [W.HANDLE]),
]:
    f.restype, f.argtypes = res, args
pdh.PdhAddEnglishCounterW.argtypes = [C.c_void_p, W.LPCWSTR, C.c_void_p, C.c_void_p]
pdh.PdhCollectQueryData.argtypes = [C.c_void_p]
pdh.PdhCloseQuery.argtypes = [C.c_void_p]
pdh.PdhGetFormattedCounterArrayW.argtypes = [C.c_void_p, W.DWORD, C.c_void_p, C.c_void_p, C.c_void_p]


class Proc:
    """A child process in a kill-on-close job.

    It is created suspended, put in the job, then resumed, so its own children
    cannot escape. If the harness crashes, Windows closes the job and stops them.
    """

    def __init__(self, cmd, stdout, stderr, env, cwd):
        self.job = k32.CreateJobObjectW(None, None)
        _check(self.job, "CreateJobObject")
        lim = _ExtLimits()
        lim.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        _check(k32.SetInformationJobObject(self.job, 9, C.byref(lim), C.sizeof(lim)), "SetInformationJobObject")
        self.handles = {}  # pid -> (image name, handle)
        self.peaks = {}    # pid -> peak memory figures
        self.lock = threading.RLock()  # the sampler thread and the main thread both call track()
        # suspended | new process group | no window
        self.popen = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                      env=env, cwd=cwd, creationflags=0x4 | 0x200 | 0x08000000)
        self.pid = self.popen.pid
        try:
            _check(k32.AssignProcessToJobObject(self.job, int(self.popen._handle)), "AssignProcessToJobObject")
            if ntdll.NtResumeProcess(int(self.popen._handle)):
                raise OSError("NtResumeProcess failed")
        except OSError:
            self.popen.kill()
            self.popen.wait()
            raise
        self.track()

    def pids(self):
        if not self.job:
            return []
        lst = _PidList()
        _check(k32.QueryInformationJobObject(self.job, 3, C.byref(lst), C.sizeof(lst), None), "job pid list")
        return list(lst.pids[:lst.count])

    def track(self):
        """Refresh peak memory for every process in the job."""
        with self.lock:
            self._track()

    def _track(self):
        for pid in self.pids():
            if pid not in self.handles:
                h = k32.OpenProcess(0x1000 | 0x0010, False, pid)  # query-limited, vm-read
                if not h:
                    continue
                buf, n = C.create_unicode_buffer(1024), W.DWORD(1024)
                k32.QueryFullProcessImageNameW(h, 0, buf, C.byref(n))
                self.handles[pid] = (os.path.basename(buf.value).lower(), h)
        for pid, (image, h) in self.handles.items():
            m = _ProcMem()
            m.cb = C.sizeof(m)
            if psapi.GetProcessMemoryInfo(h, C.byref(m), m.cb) and m.peak_ws:
                self.peaks[pid] = {"image": image, "peak_working_set_mib": round(m.peak_ws / MIB, 1),
                                   "peak_commit_mib": round(m.peak_pagefile / MIB, 1)}

    def peak(self, image):
        """Peak memory of the largest process with this image name in our own job."""
        with self.lock:
            self._track()
            rows = [p for p in self.peaks.values() if p["image"] == image]
        return max(rows, key=lambda p: p["peak_working_set_mib"]) if rows else None

    def modules(self, image, pattern):
        """Names of loaded DLLs matching pattern in our processes with this image name."""
        alive, found = set(self.pids()), set()
        with self.lock:
            handles = list(self.handles.items())
        for pid, (img, h) in handles:
            if img != image or pid not in alive:
                continue
            need = W.DWORD()
            arr = (W.HMODULE * 1024)()
            if psapi.EnumProcessModulesEx(h, arr, C.sizeof(arr), C.byref(need), 3):
                buf = C.create_unicode_buffer(260)
                for i in range(min(1024, need.value // C.sizeof(W.HMODULE))):
                    if psapi.GetModuleBaseNameW(h, arr[i], buf, 260) and re.search(pattern, buf.value, re.I):
                        found.add(buf.value.lower())
        return sorted(found)

    def stop(self, timeout=15):
        """Stop only what this object started. Returns PIDs still alive (should be empty)."""
        if not self.job:
            return []
        self.track()
        if self.popen.poll() is None:
            self.popen.terminate()
        k32.TerminateJobObject(self.job, 1)
        end = time.time() + timeout
        while self.pids() and time.time() < end:
            time.sleep(0.1)
        left = self.pids()
        try:
            self.popen.wait(5)
        except subprocess.TimeoutExpired:
            pass
        with self.lock:
            for _, h in self.handles.values():
                k32.CloseHandle(h)
            self.handles.clear()
            k32.CloseHandle(self.job)
            self.job = None
        return left


def listeners(port):
    """PIDs listening on a local TCP port."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                         errors="replace", creationflags=0x08000000).stdout
    pids = set()
    for line in out.splitlines():
        p = line.split()
        if len(p) >= 5 and p[0] == "TCP" and p[1].endswith(f":{port}") and p[2].endswith(":0"):
            pids.add(int(p[-1]))
    return pids


class Sampler(threading.Thread):
    """Once a second: free RAM, CPU load, clock level, thermal zones, power source."""

    def __init__(self, proc, interval=1.0):
        super().__init__(daemon=True)
        self.proc, self.interval = proc, interval
        self.rows, self.errors = [], []
        self.lost_ac = False
        self._halt = threading.Event()
        self.t0 = time.perf_counter()

    def run(self):
        counters = Counters()
        prev = _cpu_times()
        while not self._halt.wait(self.interval):
            try:
                now = _cpu_times()
                row = {"t_s": round(time.perf_counter() - self.t0, 2),
                       "available_mib": memory()["available_mib"], "cpu_load_pct": _load(prev, now)}
                prev = now
                row.update(counters.read())
                if not on_ac():
                    self.lost_ac = row["on_battery"] = True
                self.proc.track()
                self.rows.append(row)
            except Exception as e:  # sampling must never break a run, but must not hide either
                self.errors.append(repr(e))
        counters.close()

    def stop(self):
        self._halt.set()
        if self.is_alive():
            self.join(10)
