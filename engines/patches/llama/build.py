r"""Builds llama.dll of llama.cpp b13683 with patch 0004 (the small copy of the word table), quietly beside other work.

    python -I -B engines\patches\llama\build.py          everything, no questions
    python -I -B engines\patches\llama\build.py stop     ends it within seconds, from anywhere

Quiet means: lowest priority, only the 8 efficiency cores, at most 6 compilers at once. It starts only with 6 GB of free RAM and ends by
itself if less than 4 GB are left. It holds the engine lock, so no benchmark can start beside it, and it refuses to start beside one.

It needs git and the Microsoft C++ Build Tools 2022 with their CMake. It downloads and installs nothing, and writes only here:
    engines\build\b13683-llama\            a copy of the source with the patch, the compiled parts, logs, build.json
    engines\llama.cpp-b13683-word-table\   the official Vulkan folder, in which only llama.dll is ours
Another call compiles only what has changed.
"""
import ctypes
import datetime as dt
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "bench"))
import bench  # noqa: E402
import winsys  # noqa: E402

PATCH = Path(__file__).with_name("0004-llama-word-table.patch")
SOURCE = ROOT / "engines/src/llama.cpp-b13683/src"
OFFICIAL = ROOT / "engines/llama.cpp-b13683-vulkan"
OFFICIAL_DLL = "5c335293754cb6cbbc011e2bab6b978e4d57a446a952356bf7c5ce98e1e6d08a"  # its llama.dll
OUT = ROOT / "engines/llama.cpp-b13683-word-table"
WORK = ROOT / "engines/build/b13683-llama"
COPY, FRESH, BUILT, LOGS, REQUEST = WORK / "src", WORK / "fresh", WORK / "b", WORK / "logs", WORK / "STOP"
PARTS = ("cmake", "ggml", "include", "licenses", "src", "vendor")  # the folders of the source that llama.dll needs
VCVARS = r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
BRIEF = ("/NFL", "/NDL", "/NJH", "/NP", "/R:2", "/W:1")  # robocopy: little output, two more tries for a file that is in use
TASK = r"building llama.dll, engines\patches\llama\build.py"

CORES, IDLE, JOBS = 0x3FC, 0x40, 6
START_MIB, LEAST_MIB = 6 * 1024, 4 * 1024
OPTIONS = {"CMAKE_BUILD_TYPE": "Release", "BUILD_SHARED_LIBS": "ON", "GGML_NATIVE": "OFF", "GGML_BACKEND_DL": "ON",
           "GGML_CPU": "OFF",  # the official parts for the processor and the graphics unit stay as they are
           "LLAMA_BUILD_COMMON": "OFF", "LLAMA_BUILD_TESTS": "OFF", "LLAMA_BUILD_TOOLS": "OFF", "LLAMA_BUILD_EXAMPLES": "OFF",
           "LLAMA_BUILD_SERVER": "OFF", "LLAMA_BUILD_APP": "OFF", "LLAMA_USE_PREBUILT_UI": "OFF",
           "LLAMA_BUILD_NUMBER": "13683", "LLAMA_BUILD_COMMIT": "d5805a310"}


class Ended(Exception):
    """Why the build ended before it was ready."""


def free_mib():
    return winsys.memory()["available_mib"]


def hold_down(job):
    """Windows itself then keeps the priority and the cores of all programs in the job, also of those that ask for more."""
    limits = winsys._ExtLimits()
    limits.basic.flags, limits.basic.priority, limits.basic.affinity = 0x2000 | 0x20 | 0x10, IDLE, CORES  # 0x2000: they end with this script
    if not winsys.k32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        raise Ended("the low priority could not be set")


class Build:
    def __init__(self):
        self.env, self.seconds, self.least = None, {}, free_mib()

    def check(self):
        """Ends the build if somebody asked for it or if the RAM gets short."""
        free = free_mib()
        self.least = min(self.least, free)
        if REQUEST.exists():
            raise Ended("somebody asked for it")
        if free < LEAST_MIB:
            raise Ended(f"only {free:,.0f} MiB of RAM were free")

    def run(self, step, cmd, env=None, fine=(0,), limit_s=3600):
        """One program and everything it starts, with the output in a log file. Returns the output."""
        log, start = LOGS / f"{step}.txt", time.monotonic()
        print(f"{dt.datetime.now():%H:%M:%S}  {step}", flush=True)
        with open(log, "wb") as out:
            proc = winsys.Proc(cmd, out, subprocess.STDOUT, env or self.env, str(WORK))
        try:
            hold_down(proc.job)
            while (code := proc.popen.poll()) is None:
                self.check()
                if time.monotonic() - start > limit_s:
                    raise Ended(f"{step} took longer than {limit_s} s")
                time.sleep(0.5)
        finally:
            proc.stop()  # also ends what the program has left behind
            self.seconds[step] = round(time.monotonic() - start, 1)
        text = log.read_text("utf-8", "replace")
        if code not in fine:
            raise Ended(f"{step} failed with exit code {code}, see {log.relative_to(ROOT)}:\n{text[-3000:]}")
        return text

    def environment(self):
        """The variables of the Microsoft compiler, with all temporary files inside the project."""
        base = {k: v for k, v in os.environ.items() if not k.upper().startswith((*bench.ENV_PREFIXES, "CMAKE_", "CL", "_CL_"))}
        base.update(TEMP=str(WORK / "tmp"), TMP=str(WORK / "tmp"), VSCMD_SKIP_SENDTELEMETRY="1")
        text = self.run("compiler", f'cmd /d /s /c ""{VCVARS}" >nul && set"', base)
        env = dict(line.split("=", 1) for line in text.splitlines() if re.match(r"[^=]+=", line))
        if not shutil.which("cl", path=env.get("Path") or env.get("PATH")):
            raise Ended("the Microsoft compiler was not found")
        # The ceiling keeps git from taking the project's own repository for the home of the source. Then it would skip the patch without a word.
        self.env = {**env, "CC": "cl", "CXX": "cl", "GIT_CEILING_DIRECTORIES": str(WORK)}

    def program(self, name):
        path = shutil.which(name, path=self.env.get("Path") or self.env.get("PATH"))
        if not path:
            raise Ended(f"{name} was not found")
        return path

    def source(self):
        """A copy of the source with the patch. Files that are right already stay untouched, so that nothing is compiled twice."""
        print(f"{dt.datetime.now():%H:%M:%S}  source", flush=True)
        start, patched = time.monotonic(), set(re.findall(r"^\+\+\+ b/(\S+)", PATCH.read_text("utf-8"), re.M))
        shutil.rmtree(FRESH, ignore_errors=True)
        for name in patched:
            (FRESH / name).parent.mkdir(parents=True, exist_ok=True)
            if (SOURCE / name).exists():
                shutil.copyfile(SOURCE / name, FRESH / name)
        apply = [self.program("git"), "-c", "core.autocrlf=false", "-C", str(FRESH), "apply", "-p1"]
        self.run("patch-check", [*apply, "--check", str(PATCH)])
        self.run("patch", [*apply, str(PATCH)])
        for name in patched:
            if (SOURCE / name).exists() and (SOURCE / name).read_bytes() == (FRESH / name).read_bytes():
                raise Ended(f"the patch has not changed {name}")
        files = {p.relative_to(SOURCE).as_posix(): p for part in PARTS for p in (SOURCE / part).rglob("*") if p.is_file()}
        files.update({name: SOURCE / name for name in ("CMakeLists.txt", "LICENSE")})
        files.update({name: FRESH / name for name in patched})
        for name, origin in files.items():
            self.check()
            data, target = origin.read_bytes(), COPY / name
            if not target.exists() or target.read_bytes() != data:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        for target in [p for p in COPY.rglob("*") if p.is_file()]:
            if target.relative_to(COPY).as_posix() not in files:
                target.unlink()  # left over from another patch
        self.seconds["source"] = round(time.monotonic() - start, 1)

    def compile(self):
        self.run("configure", [self.program("cmake"), "-S", str(COPY), "-B", str(BUILT), "-G", "Ninja", *(f"-D{k}={v}" for k, v in OPTIONS.items())])
        text = self.run("compile", [self.program("cmake"), "--build", str(BUILT), "--target", "llama", "--parallel", str(JOBS)])
        return sorted(set(re.findall(r"[^\n]*: warning [^\n]*", text)))

    def exports(self, file):
        """The names of the functions that a file offers."""
        text = self.run(f"exports-{file.parent.name}-{file.stem}", [self.program("dumpbin"), "/nologo", "/exports", str(file)])
        return set(re.findall(r"^ +\d+ +[0-9A-F]+ +[0-9A-F]{8} +(\S+)", text, re.M))

    def imports(self, file, library):
        """The names of the functions that a file takes from a library."""
        text = self.run(f"imports-{file.stem}-{library}", [self.program("dumpbin"), "/nologo", f"/imports:{library}", str(file)])
        return set(re.findall(r"^ +[0-9A-F]+ +([?\w]\S*)\r?$", text.split("  Summary")[0], re.M))

    def links(self):
        """Every function that one of the files takes from another one has to exist there."""
        built = BUILT / "bin/llama.dll"
        ours, official, taken, missing = self.exports(built), self.exports(OFFICIAL / "llama.dll"), set(), set()
        for file in sorted([*OFFICIAL.glob("*.dll"), *OFFICIAL.glob("*.exe")]):
            taken |= self.imports(file, "llama.dll")
        if "llama_get_logits_ith" not in taken or not taken <= official:
            raise Ended("the lists of functions could not be read")
        missing |= {f"llama.dll: {name}" for name in taken - ours}
        for name in ("ggml.dll", "ggml-base.dll"):
            needed = self.imports(built, name)
            if not needed:
                raise Ended(f"llama.dll takes nothing from {name}")
            missing |= {f"{name}: {x}" for x in needed - self.exports(OFFICIAL / name)}
        if missing:
            raise Ended("functions are missing in " + ", ".join(sorted(missing)))
        return {"taken_from_llama_dll": len(taken), "only_official": sorted(official - ours), "only_ours": sorted(ours - official)}

    def folder(self):
        """The official folder with our llama.dll, and the proof that nothing else differs."""
        self.run("folder", [self.program("robocopy"), str(OFFICIAL), str(OUT), "/MIR", *BRIEF], fine=range(8))
        shutil.copy2(BUILT / "bin/llama.dll", OUT / "llama.dll")
        hashes = [{p.relative_to(d).as_posix(): bench.sha256_file(p) for p in d.rglob("*") if p.is_file()} for d in (OFFICIAL, OUT)]
        differ = {name for name in hashes[0].keys() | hashes[1].keys() if hashes[0].get(name) != hashes[1].get(name)}
        if differ != {"llama.dll"} or hashes[0]["llama.dll"] != OFFICIAL_DLL:
            raise Ended(f"in the engine folder, these files differ from the official ones: {sorted(differ)}")
        version = self.run("version", [str(OUT / "llama-server.exe"), "--version"], limit_s=60)
        if "build 13683, commit d5805a310" not in version:
            raise Ended(f"the engine does not start as expected: {version[-500:]}")
        return hashes[1]["llama.dll"], len(hashes[1]) - 1


def build():
    if REQUEST.exists():
        raise Ended(f"refused: {REQUEST.relative_to(ROOT)} exists. Delete it first")
    if free_mib() < START_MIB:
        raise Ended(f"refused: only {free_mib():,.0f} MiB of RAM are free, {START_MIB:,} are needed")
    if others := bench.other_engines():
        raise Ended(f"refused: an engine is running, {others}")
    if bench.sha256_file(OFFICIAL / "llama.dll") != OFFICIAL_DLL:
        raise Ended("the official llama.dll is not the expected one")
    # Every program started from here on inherits both.
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetPriorityClass.argtypes, k32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_uint32], [ctypes.c_void_p, ctypes.c_size_t]
    if not (k32.SetPriorityClass(k32.GetCurrentProcess(), IDLE) and k32.SetProcessAffinityMask(k32.GetCurrentProcess(), CORES)):
        raise Ended("the low priority or the choice of cores could not be set")
    k32.SetErrorMode(0x8003)  # no error windows that wait for a click

    for folder in (LOGS, WORK / "tmp"):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
    start, b = dt.datetime.now(), Build()
    b.environment()
    b.source()
    warnings = b.compile()
    links = b.links()
    sha256, same = b.folder()
    end = dt.datetime.now()
    result = {"start": f"{start:%Y-%m-%d %H:%M:%S}", "end": f"{end:%Y-%m-%d %H:%M:%S}", "minutes": round((end - start).total_seconds() / 60, 1),
              "seconds": b.seconds, "least_free_ram_mib": b.least, "llama_dll": {"bytes": (OUT / "llama.dll").stat().st_size, "sha256": sha256},
              "patch_sha256": bench.sha256_file(PATCH), "other_files_equal_to_the_official_ones": same, "links": links, "warnings": warnings}
    (WORK / "build.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    names = [Path(x).name for x in re.findall(r"^\+\+\+ b/(\S+)", PATCH.read_text("utf-8"), re.M)]
    print(f"\nReady after {result['minutes']} minutes: {OUT.relative_to(ROOT)}\n"
          f"llama.dll  {result['llama_dll']['bytes']:,} bytes  SHA-256 {sha256}\n"
          f"All other {same} files equal the official ones. {links['taken_from_llama_dll']} functions are taken from llama.dll, none is missing\n"
          f"Least free RAM: {b.least:,.0f} MiB. Warnings: {len(warnings)}, in files of the patch: "
          f"{sum(any(name in w for name in names) for w in warnings)}")


def stop():
    """Asks the build to end. If it does not react, its process is ended, and Windows then ends all that it has started."""
    lock = bench.ROOT / bench.LOCK

    def owner():
        text = bench.lock_owner(lock) or ""
        return text if TASK in text else ""

    def gone(seconds):
        end = time.monotonic() + seconds
        while owner() and time.monotonic() < end:
            time.sleep(0.2)
        return not owner()
    if not owner():
        return "nothing to stop: no build of llama.dll is running"
    REQUEST.touch()
    try:
        if not gone(6):
            os.kill(int(re.search(r"\bpid (\d+)", owner())[1]), signal.SIGTERM)
            if not gone(10):
                raise Ended(f"it still runs: {owner()}")
            bench.remove(lock)
    finally:
        REQUEST.unlink(missing_ok=True)
    return "stopped. The finished parts are kept, another call goes on from there"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if sys.argv[1:] == ["stop"]:
            print(stop())
        elif sys.argv[1:]:
            raise SystemExit(__doc__)
        else:
            with bench.engine_lock(TASK):
                build()
    except (Ended, bench.RunError, KeyboardInterrupt) as e:
        raise SystemExit(f"Ended: {str(e) or 'Ctrl+C'}")
