"""GPU clock, what holds it back, GPU load, and the power the processor chip uses. It only reads, never sets anything.

    python gpu_sensors.py [seconds]       one line per second, for that long or until Ctrl+C

In a program:
    sensors = GpuSensors()                returns at once; the first reading follows after a few seconds
    sensors.read()                        {"gpu_mhz": 1950, "gpu_allowed_mhz": 2250, "gpu_limited_by": [],
                                           "gpu_busy_pct": 97.0, "package_w": 27.9, "cores_w": 8.1, "gpu_w": 15.2}
    sensors.problems, sensors.cost        why readings are missing, and the processor time used, for the run's record

Values that cannot be read are left out, so the answer may be empty. read() never raises an error and never waits: a
background thread takes a reading every second, and read() returns the latest one unless it is older than STALE_S. A
driver call that fails or hangs therefore costs readings, never the run. The library takes about 65 MiB of RAM in the
process that uses it, so create the object before the free RAM is measured.

Sources, both without administrator rights:
- Intel's graphics driver, through its Level Zero Sysman library: clock, the clock allowed at the moment, the reasons
  for a limit, and load. An idle GPU also reports a low clock, so judge the clock only while the GPU is busy.
- Windows' "Energy Meter" counters, fed by the processor itself: average power since the previous reading of the whole
  chip (package), its CPU cores and its GPU. RAM is not included.
On this laptop the library lists no temperature sensor and does not reveal the power limits.
"""
import ctypes as C
import sys
import threading
import time

INTERVAL_S = 1.0
STALE_S = 3.0
SYSTEM32 = 0x800  # load libraries from System32 only, never from the current folder
# zes_freq_throttle_reason_flag_t in Intel's zes_api.h, lowest bit first. Average, burst and current: PL1, PL2, PL4.
LIMITS = ("average power cap", "burst power cap", "current limit", "thermal limit", "power supply alert",
          "software range", "hardware range", "voltage", "thermal conditions", "power constraints")
POWER = {"package_w": "RAPL_Package0_PKG", "cores_w": "RAPL_Package0_PP0", "gpu_w": "RAPL_Package0_PP1"}


class _Clock(C.Structure):  # zes_freq_state_t; a negative value means unknown
    _fields_ = [("stype", C.c_int), ("next", C.c_void_p), ("voltage", C.c_double), ("request", C.c_double),
                ("allowed", C.c_double), ("efficient", C.c_double), ("actual", C.c_double), ("limits", C.c_uint32)]


class _Properties(C.Structure):  # start of zes_freq_properties_t and zes_engine_properties_t, with room for either
    _fields_ = [("stype", C.c_int), ("next", C.c_void_p), ("type", C.c_int), ("rest", C.c_ubyte * 44)]


class _Activity(C.Structure):  # zes_engine_stats_t
    _fields_ = [("active", C.c_uint64), ("time", C.c_uint64)]


class _Value(C.Structure):  # PDH_FMT_COUNTERVALUE
    _fields_ = [("status", C.c_uint32), ("value", C.c_double)]


def _call(library, name, *args):
    code = getattr(library, name)(*args) & 0xFFFFFFFF
    if code:
        raise OSError(f"{name} returned {code:#x}")


class _Driver:
    def __init__(self):
        self.lib, self.entries, self.before = C.WinDLL("ze_loader.dll", winmode=SYSTEM32), {}, None
        _call(self.lib, "zesInit", C.c_uint32(0))
        devices = [d for driver in self.handles("zesDriverGet") for d in self.handles("zesDeviceGet", driver)]
        if not devices:
            raise OSError("the library found no GPU")
        self.device = devices[0]

    def handles(self, name, *parent):
        count = C.c_uint32(0)
        _call(self.lib, name, *parent, C.byref(count), None)
        found = (C.c_void_p * count.value)()
        if count.value:
            _call(self.lib, name, *parent, C.byref(count), found)
        return [C.c_void_p(h) for h in found]

    def entry(self, list_name, properties_name, stype):
        """The entry for the whole GPU, which is type 0 in both lists used here. Looked up once."""
        if list_name not in self.entries:
            for h in self.handles(list_name, self.device):
                p = _Properties(stype=stype)
                _call(self.lib, properties_name, h, C.byref(p))
                if p.type == 0:
                    self.entries[list_name] = h
                    break
            else:
                raise OSError(f"{list_name} has no entry for the whole GPU")
        return self.entries[list_name]

    def clock(self):
        s = _Clock(stype=0x1b)
        _call(self.lib, "zesFrequencyGetState",
              self.entry("zesDeviceEnumFrequencyDomains", "zesFrequencyGetProperties", 0x9), C.byref(s))
        out = {"gpu_mhz": round(s.actual), "gpu_allowed_mhz": round(s.allowed)}
        return {**{k: v for k, v in out.items() if v >= 0},
                "gpu_limited_by": [name for bit, name in enumerate(LIMITS) if s.limits >> bit & 1]}

    def load(self):
        now = _Activity()
        _call(self.lib, "zesEngineGetActivity",
              self.entry("zesDeviceEnumEngineGroups", "zesEngineGetProperties", 0x5), C.byref(now))
        before, self.before = self.before, now
        if before is None or now.time <= before.time:
            return {}
        return {"gpu_busy_pct": round(100 * (now.active - before.active) / (now.time - before.time), 1)}


class _EnergyMeter:
    def __init__(self):
        self.pdh, self.query, self.counters = C.WinDLL("pdh.dll", winmode=SYSTEM32), C.c_void_p(), {}
        _call(self.pdh, "PdhOpenQueryW", None, None, C.byref(self.query))
        for key, instance in POWER.items():
            self.counters[key] = h = C.c_void_p()
            _call(self.pdh, "PdhAddEnglishCounterW", self.query, C.c_wchar_p(rf"\Energy Meter({instance})\Power"), None,
                  C.byref(h))
        _call(self.pdh, "PdhCollectQueryData", self.query)

    def power(self):
        _call(self.pdh, "PdhCollectQueryData", self.query)
        out = {}
        for key, h in self.counters.items():
            v = _Value()
            if self.pdh.PdhGetFormattedCounterValue(h, 0x200, None, C.byref(v)) == 0 and v.status in (0, 1):
                out[key] = round(v.value / 1000, 2)  # Windows counts in milliwatts
        return out


class GpuSensors:
    def __init__(self):
        self.problems = {}
        self.cost = {}  # processor time used by the readings; waiting for an answer is not counted
        self._latest, self._halt = (0.0, {}), threading.Event()
        threading.Thread(target=self._run, daemon=True, name="gpu-sensors").start()

    def read(self):
        taken, values = self._latest
        if time.monotonic() - taken < STALE_S:
            return dict(values)
        if taken:
            self.problems["readings"] = f"no answer for more than {STALE_S:g} s"
        return {}

    def close(self):
        self._halt.set()

    def _try(self, name, job):
        try:
            return job()
        except Exception as e:  # sensors must never break a run, but must not hide a failure either
            self.problems[name] = repr(e)

    def _run(self):
        driver, meter = self._try("graphics library", _Driver), self._try("energy meter", _EnergyMeter)
        jobs = ({"GPU clock": driver.clock, "GPU load": driver.load} if driver else {}) | ({"power": meter.power} if meter else {})
        start, used, n = time.monotonic(), time.thread_time(), 0
        while jobs and not self._halt.wait(INTERVAL_S):
            values = {}
            for name, job in jobs.items():
                values.update(self._try(name, job) or {})
            self._latest = (time.monotonic(), values)
            n, cpu_s = n + 1, time.thread_time() - used
            self.cost = {"cpu_ms_per_reading": round(1e3 * cpu_s / n, 2),
                         "pct_of_one_core": round(100 * cpu_s / (time.monotonic() - start), 3)}


def line(r):
    v = {key: r.get(key, "?") for key in ("gpu_mhz", "gpu_allowed_mhz", "gpu_busy_pct", *POWER)}
    limits = " + ".join(r.get("gpu_limited_by", ["?"])) or "nothing"
    return (f"GPU {v['gpu_mhz']} MHz of {v['gpu_allowed_mhz']} allowed, {v['gpu_busy_pct']}% busy, limited by {limits}"
            f" | chip {v['package_w']} W (CPU cores {v['cores_w']}, GPU {v['gpu_w']})")


def main():
    end = time.monotonic() + (float(sys.argv[1]) if len(sys.argv) > 1 else float("inf"))
    sensors = GpuSensors()
    try:
        while time.monotonic() < end:
            time.sleep(INTERVAL_S)
            r = sensors.read()
            print(f"{time.strftime('%H:%M:%S')}  {line(r) if r else 'no readings (yet)'}", flush=True)
    except KeyboardInterrupt:
        pass
    print(f"cost: {sensors.cost}", *(f"problem with {name}: {why}" for name, why in sensors.problems.items()), sep="\n")


if __name__ == "__main__":
    main()
