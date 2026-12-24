"""Windows measurements and process control through ctypes. Standard library only.

Everything here is read-only towards the system, except Proc, which starts a
child process inside its own job object so that it (and anything it spawns) can
be stopped without ever looking a process up by name.
"""
import atexit
import ctypes as C
import datetime as dt
import os
import re
import statistics
import struct
import subprocess
import threading
import time
import uuid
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


# ---------------------------------------------------------------- lid and user presence

class _Setting(C.Structure):  # POWERBROADCAST_SETTING
    _fields_ = [("guid", C.c_ubyte * 16), ("length", W.DWORD), ("value", W.DWORD)]


_Changed = C.WINFUNCTYPE(W.ULONG, C.c_void_p, W.ULONG, C.POINTER(_Setting))


class _Subscription(C.Structure):  # DEVICE_NOTIFY_SUBSCRIBE_PARAMETERS
    _fields_ = [("callback", _Changed), ("context", C.c_void_p)]


class _Laptop:
    """Windows reports each of these settings once at the start and then after every change."""
    SETTINGS = {"ba3e0f4d-b817-4094-a2d1-d56379e6a0f3": ("lid", {0: "closed", 1: "open"}),
                "3c0f4548-c03f-4c4d-b9f2-237ede686376": ("user", {0: "present", 2: "away"})}

    def __init__(self):
        self.now, self.changes, self.handles = {}, [], []
        self.subscription = _Subscription(_Changed(self._changed), None)  # has to live as long as it is registered
        for guid in self.SETTINGS:
            key, handle = (C.c_ubyte * 16)(*uuid.UUID(guid).bytes_le), C.c_void_p()
            if powrprof.PowerSettingRegisterNotification(key, 2, C.byref(self.subscription), C.byref(handle)) == 0:
                self.handles.append(handle)
        atexit.register(self._end)
        end = time.monotonic() + 2
        while len(self.now) < len(self.handles) and time.monotonic() < end:
            time.sleep(0.01)

    def _changed(self, context, kind, setting):
        name, names = self.SETTINGS.get(str(uuid.UUID(bytes_le=bytes(setting[0].guid))), (None, {}))
        if name:
            value = names.get(setting[0].value, f"unknown value {setting[0].value}")
            if self.now.get(name) not in (None, value):
                self.changes.append({"time_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), name: value})
            self.now[name] = value
        return 0

    def _end(self):
        for handle in self.handles:
            powrprof.PowerSettingUnregisterNotification(handle)


_watch = None


def laptop():
    """{"lid": "open" or "closed", "user": "present" or "away", "changes": [...]}, with None for what Windows does not report.
    The first call starts to watch, and from then on every change is kept."""
    global _watch
    _watch = _watch or _Laptop()
    return {"lid": None, "user": None, **_watch.now, "changes": list(_watch.changes)}


# ---------------------------------------------------------------- battery and the log of power events

class _BatteryState(C.Structure):
    _fields_ = [("ac", C.c_ubyte), ("present", C.c_ubyte), ("charging", C.c_ubyte), ("discharging", C.c_ubyte),
                ("spare", C.c_ubyte * 4), ("max", W.DWORD), ("left", W.DWORD), ("rate", C.c_long), ("seconds", W.DWORD),
                ("alert1", W.DWORD), ("alert2", W.DWORD)]


def battery():
    """Charge in mWh and rate in mW: positive while charging, negative while discharging."""
    b = _BatteryState()
    if powrprof.CallNtPowerInformation(5, None, 0, C.byref(b), C.sizeof(b)) or not b.present:
        return {}
    return {"battery_mwh": b.left, "battery_mw": b.rate}


EVENTS = {("Microsoft-Windows-UserModePowerService", 12): "a program reset the power plan",
          ("Microsoft-Windows-Kernel-Power", 105): "the power source changed"}


def power_events(since_utc):
    """Windows' own log entries about power plan resets and charger changes since that time."""
    wanted = " or ".join(f"(Provider[@Name='{name}'] and EventID={number})" for name, number in EVENTS)
    query = f"*[System[({wanted}) and TimeCreated[@SystemTime>='{since_utc:%Y-%m-%dT%H:%M:%S.000Z}']]]"
    r = subprocess.run(["wevtutil", "qe", "System", f"/q:{query}", "/c:200", "/f:xml"], capture_output=True, timeout=30,
                       creationflags=0x08000000)
    if r.returncode:
        raise OSError(f"wevtutil failed: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
    out = []
    for xml in re.findall(r"<Event .*?</Event>", r.stdout.decode("utf-8", "replace"), re.S):
        name, number, when = (re.search(x, xml)[1] for x in (r"Provider Name='([^']+)'", r"<EventID[^>]*>(\d+)<",
                                                             r"SystemTime='([^']+)'"))
        # The computer name and user ID in the entry are left out on purpose.
        out.append({"time_utc": when, "event": int(number), "meaning": EVENTS[name, int(number)],
                    "data": dict(re.findall(r"<Data Name='([^']+)'>([^<]*)</Data>", xml))})
    return out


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


# ---------------------------------------------------------------- core types

class _CpuSet(C.Structure):
    _fields_ = [("size", W.DWORD), ("type", C.c_int), ("id", W.DWORD), ("group", W.WORD), ("logical", C.c_ubyte),
                ("core", C.c_ubyte), ("cache", C.c_ubyte), ("numa", C.c_ubyte), ("efficiency", C.c_ubyte),
                ("flags", C.c_ubyte), ("scheduling", W.DWORD), ("tag", C.c_uint64)]


class _CorePower(C.Structure):
    _fields_ = [(n, W.ULONG) for n in ("number", "max_mhz", "current_mhz", "limit_mhz", "max_idle", "idle")]


def core_types():
    """{logical processor: (type, base clock in MHz)}. Windows ranks core types by efficiency class; the
    low-power cores (LP-E) are the slower ones that do not share the P cores' cache."""
    need = W.DWORD()
    k32.GetSystemCpuSetInformation(None, 0, C.byref(need), None, 0)
    sets = (_CpuSet * (need.value // C.sizeof(_CpuSet)))()
    _check(k32.GetSystemCpuSetInformation(sets, need, C.byref(need), None, 0), "GetSystemCpuSetInformation")
    power = (_CorePower * len(sets))()
    if powrprof.CallNtPowerInformation(11, None, 0, power, C.sizeof(power)):
        raise OSError("CallNtPowerInformation failed")
    base = {p.number: p.max_mhz for p in power}
    best = max(s.efficiency for s in sets)
    cache = {s.cache for s in sets if s.efficiency == best}
    return {s.logical: ("P" if s.efficiency == best else "E" if s.cache in cache else "LP-E", base[s.logical]) for s in sets}


# ---------------------------------------------------------------- performance counters

class _CounterValue(C.Structure):
    _fields_ = [("status", W.DWORD), ("_pad", W.DWORD), ("value", C.c_double)]


class _CounterItem(C.Structure):
    _fields_ = [("name", W.LPWSTR), ("value", _CounterValue)]


class Counters:
    """Clock level and thermal zones. A missing counter yields no value, not an error."""
    PATHS = {"performance": r"\Processor Information(*)\% Processor Performance",
             "time": r"\Processor Information(*)\% Processor Time",
             "thermal_zone_k": r"\Thermal Zone Information(*)\Temperature"}

    def __init__(self):
        self.query = C.c_void_p()
        self.counters = {}
        self.cores = core_types()
        if pdh.PdhOpenQueryW(None, None, C.byref(self.query)):
            return
        for key, path in self.PATHS.items():
            h = C.c_void_p()
            if pdh.PdhAddEnglishCounterW(self.query, path, None, C.byref(h)) == 0:
                self.counters[key] = h
        pdh.PdhCollectQueryData(self.query)

    def read(self):
        if not self.counters or pdh.PdhCollectQueryData(self.query):
            return {}
        raw = {key: self._values(h) for key, h in self.counters.items()}
        out = clocks(self.cores, raw.get("performance", {}), raw.get("time", {}))
        zones = raw.get("thermal_zone_k")
        if zones:
            out["thermal_c"] = {n.split(".")[-1]: round(v - 273.15, 1) for n, v in zones.items()}
        return out

    @staticmethod
    def _values(h):
        """{instance: value} of a counter with a wildcard."""
        size, count = W.DWORD(0), W.DWORD(0)
        fmt = 0x200 | 0x8000  # as double, and not cut off at 100: turbo clocks are above it
        pdh.PdhGetFormattedCounterArrayW(h, fmt, C.byref(size), C.byref(count), None)
        if not size.value:
            return {}
        buf = (C.c_ubyte * size.value)()
        if pdh.PdhGetFormattedCounterArrayW(h, fmt, C.byref(size), C.byref(count), buf):
            return {}
        items = C.cast(buf, C.POINTER(_CounterItem))
        return {items[i].name: items[i].value.value for i in range(count.value) if items[i].value.status in (0, 1)}

    def close(self):
        if self.query:
            pdh.PdhCloseQuery(self.query)
            self.query = C.c_void_p()


def clocks(cores, performance, busy):
    """Clock speeds from "% Processor Performance" (100 = base clock) and "% Processor Time".

    Idle cores report meaningless clocks, so every average is weighted by how busy each core was."""
    rows = [(kind, mhz, performance[f"0,{n}"], busy.get(f"0,{n}", 0.0)) for n, (kind, mhz) in cores.items()
            if f"0,{n}" in performance]
    out = {}
    if "_Total" in performance:
        out["cpu_performance_pct"] = round(performance["_Total"], 1)
    if not rows:
        return out

    def average(values):
        weight = sum(b + 1e-6 for _, b in values)
        return sum(v * (b + 1e-6) for v, b in values) / weight
    kinds = dict.fromkeys(kind for kind, *_ in rows)
    out["clock_mhz"] = {k: round(average([(mhz * p / 100, b) for kind, mhz, p, b in rows if kind == k])) for k in kinds}
    out["busy_pct"] = {k: round(statistics.mean(b for kind, _, _, b in rows if kind == k), 1) for k in kinds}
    out["busy_cores"] = round(sum(b for *_, b in rows) / 100, 2)
    out["loaded_mhz"] = round(average([(mhz * p / 100, b) for _, mhz, p, b in rows]))
    out["loaded_pct"] = round(average([(p, b) for _, _, p, b in rows]), 1)  # of the base clock
    return out


def hottest(sample):
    """Temperature of the hotter thermal zone in °C, or None if Windows reports no zone."""
    return max((sample.get("thermal_c") or {}).values(), default=None)


# The clock guard. On 2026-12-24, with a closed lid, all cores of this laptop were held at about 400 MHz whenever they had
# work, and nothing reported it. In valid runs the average stayed above roughly 1,150 MHz on the CPU and 590 MHz on the GPU.
LOW_CLOCK_MHZ = 500
LOW_CLOCK_PCT = 46  # the same limit for records from before the guard: 500 MHz as average level of all cores
LOW_CLOCK_S = 10
LOADED_CORES = 0.3  # with less work than this, the clock says nothing
HEAVY_CORES = 4     # with this many busy cores, a healthy processor still runs above its base clock


def low_clock_seconds(samples):
    """The longest time that working cores spent near 400 MHz, not interrupted by work at a normal clock."""
    return _longest(samples, LOADED_CORES, lambda s: s["loaded_mhz"] < LOW_CLOCK_MHZ if "loaded_mhz" in s
                    else s["cpu_performance_pct"] < LOW_CLOCK_PCT)


def below_base_seconds(samples):
    """The same for heavy load below the base clock: a milder limit, seen here at 0.8-0.9 GHz and only 56 °C."""
    return _longest(samples, HEAVY_CORES, lambda s: s.get("loaded_pct", s["cpu_performance_pct"]) < 100)


def _longest(samples, enough, low):
    """Longest time with at least this many busy cores and low(sample), not interrupted by such work without it.

    Idle moments, such as the pause before a repetition, neither count nor end it: the clamp of 2026-12-24
    disappeared in every pause and came back with the next request."""
    longest = current = 0.0
    before = None
    for s in samples:
        step = 1.0 if before is None else s["t_s"] - before
        before = s["t_s"]
        if s.get("cpu_performance_pct") is None:
            continue
        cores = s.get("busy_cores", (s.get("cpu_load_pct") or 0) / 100 * (os.cpu_count() or 1))
        if cores >= enough:
            current = current + step if low(s) else 0.0
            longest = max(longest, current)
    return round(longest, 1)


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
powrprof.PowerSettingRegisterNotification.argtypes = [C.c_void_p, W.DWORD, C.c_void_p, C.c_void_p]
powrprof.PowerSettingUnregisterNotification.argtypes = [C.c_void_p]
pdh.PdhAddEnglishCounterW.argtypes = [C.c_void_p, W.LPCWSTR, C.c_void_p, C.c_void_p]
pdh.PdhCollectQueryData.argtypes = [C.c_void_p]
pdh.PdhCloseQuery.argtypes = [C.c_void_p]
pdh.PdhGetFormattedCounterArrayW.argtypes = [C.c_void_p, W.DWORD, C.c_void_p, C.c_void_p, C.c_void_p]


class Proc:
    """A child process in a kill-on-close job.

    It is created suspended, put in the job, then resumed, so its own children
    cannot escape. If the harness crashes, Windows closes the job and stops them.
    memory_mib and max_processes are optional limits, enforced by Windows.
    """

    def __init__(self, cmd, stdout, stderr, env, cwd, memory_mib=None, max_processes=None):
        self.job = k32.CreateJobObjectW(None, None)
        _check(self.job, "CreateJobObject")
        lim = _ExtLimits()
        lim.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if memory_mib:
            lim.basic.flags |= 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
            lim.proc_mem = memory_mib * MIB
        if max_processes:
            lim.basic.flags |= 0x8  # JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            lim.basic.active = max_processes
        _check(k32.SetInformationJobObject(self.job, 9, C.byref(lim), C.sizeof(lim)), "SetInformationJobObject")
        self.handles = {}  # pid -> (image name, handle)
        self.peaks = {}    # pid -> peak memory figures
        self.lock = threading.RLock()  # the sampler thread and the main thread both call track()
        # Without a console Windows starts no helper process, which would count towards max_processes.
        console = 0x8 if max_processes else 0x08000000  # detached, or no window
        # suspended | new process group
        self.popen = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                      env=env, cwd=cwd, creationflags=0x4 | 0x200 | console)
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

    def kill(self):
        """Ends the process and its children at once, from any thread. stop() still has to follow."""
        with self.lock:
            if self.job:
                k32.TerminateJobObject(self.job, 1)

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


def processes():
    """{pid: (name, parent pid, processor seconds)} of everything that runs."""
    size, need = 1 << 20, C.c_ulong()
    while True:
        buf = C.create_string_buffer(size)
        if ntdll.NtQuerySystemInformation(5, buf, size, C.byref(need)) == 0:
            break
        size = max(size * 2, need.value + 65536)
    start, offset, out = C.addressof(buf), 0, {}
    while True:
        step = struct.unpack_from("<I", buf, offset)[0]
        user, kernel = struct.unpack_from("<qq", buf, offset + 40)
        length, text = struct.unpack_from("<H", buf, offset + 56)[0], struct.unpack_from("<Q", buf, offset + 64)[0]
        pid, parent = struct.unpack_from("<QQ", buf, offset + 80)
        name = buf[text - start:text - start + length].decode("utf-16-le") if text else "Idle"
        out[pid] = (name, parent, (user + kernel) / 1e7)
        if not step:
            return out
        offset += step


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
    """Once a second: free RAM, CPU load, clock per core type, thermal zones, battery, power source, and what gpu.read()
    knows about the GPU.

    cost states its own overhead: the time spent on taking samples, so at most that much of one core."""

    def __init__(self, proc, interval=1.0, gpu=None, watch_lid=True):
        super().__init__(daemon=True)
        self.proc, self.interval, self.gpu, self.watch_lid = proc, interval, gpu, watch_lid
        self.rows, self.errors = [], []
        self.lost_ac = self.lid_closed = False
        self.cost = {}
        self._halt = threading.Event()
        self.t0 = time.perf_counter()

    def run(self):
        counters = Counters()
        prev, spent = _cpu_times(), 0.0
        while not self._halt.wait(self.interval):
            begin = time.perf_counter()
            try:
                now = _cpu_times()
                row = {"t_s": round(time.perf_counter() - self.t0, 2),
                       "available_mib": memory()["available_mib"], "cpu_load_pct": _load(prev, now)}
                prev = now
                row.update(counters.read(), **battery(), **(self.gpu.read() if self.gpu else {}))
                if not on_ac():
                    self.lost_ac = row["on_battery"] = True
                if self.watch_lid and laptop()["lid"] == "closed":
                    self.lid_closed = row["lid_closed"] = True
                self.proc.track()
                self.rows.append(row)
            except Exception as e:  # sampling must never break a run, but must not hide either
                self.errors.append(repr(e))
            now = time.perf_counter()
            spent += now - begin
            self.cost = {"ms_per_sample": round(1e3 * spent / max(1, len(self.rows)), 2),
                         "pct_of_one_core": round(100 * spent / (now - self.t0), 3)}
        counters.close()

    def stop(self):
        self._halt.set()
        if self.is_alive():
            self.join(10)
