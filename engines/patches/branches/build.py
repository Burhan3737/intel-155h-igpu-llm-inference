r"""Builds new versions of single DLLs of llama.cpp b13683, one in each step (server: two), into new engine folders, quietly beside other work.

    python -I -B engines\patches\branches\build.py check              can the patches of all steps be applied? Compiles nothing, a few seconds,
                                                                      needs only git and no consent
    python -I -B engines\patches\branches\build.py gpu --approved     ggml-vulkan.dll with patches 0001, 0002, 0003 and 0014. 7 to 9 minutes
    python -I -B engines\patches\branches\build.py trees --approved   the same DLL with 0009 as well. 5 to 7 minutes. Needs gpu
    python -I -B engines\patches\branches\build.py llama --approved   llama.dll with patches 0004 to 0008 and 0010. About 6 minutes.
                                                                      Needs trees
    python -I -B engines\patches\branches\build.py llama-short --approved
                                                                      only if llama does not compile because of 0005, 0006, 0007 or 0008:
                                                                      llama.dll with 0004 and 0010 alone. Needs trees
    python -I -B engines\patches\branches\build.py server --approved  llama-common.dll and llama-server-impl.dll with patch 0011, so that
                                                                      llama-server uses branches. Roughly 15 to 30 minutes (a guess, never
                                                                      done yet). Needs llama
    python -I -B engines\patches\branches\build.py cpu --approved     only to trace errors: ggml-cpu.dll with patch 0012. About 5 minutes.
                                                                      Needs llama
    python -I -B engines\patches\branches\build.py stop               ends any of them within seconds, from anywhere

Every step needs the consent of the laptop's owner, and consent to one step does not cover another one. --approved says that they gave it.

The minutes are estimates. On 24 December, ggml-vulkan.dll took 6.6 minutes, with patches 0001 to 0003 and with 8 compilers at once instead of 6.
4.7 of them went into a single file, the list of all GPU programs. 0009 changes this file, too, so trees is only a little faster than gpu, although
it takes over what gpu has compiled and 0009 does not change. llama.dll took 5.2 minutes with 0004 alone.

What the patches are for. None of them changes anything without its switch:
    0001 0002 0003   passes of more than 8 tokens, shapes for few tokens, the running state in place (P9, P7, P10)
    0014             a GPU program that reads from fewer rows at the same time (P12)
    0009             trees of guesses on the graphics unit (N25, like 0010 and 0012)
    0004 0010        the small copy of the word table (N10), and trees of guesses in llama.dll
    0005 0006 0008   faster work with that copy (N16, N20), and an exact score for each guess (N21a)
    0007             the helper DFlux uses the small copy, too (N19)
    0011             llama-server sends trees of guesses. It needs 0010
    0012             trees of guesses on the processor

The folders. No existing engine folder is ever changed. Each new one is a copy of another one, in which only the new DLL differs:
    engines\llama.cpp-b13683-shared\          from gpu: the official Vulkan folder with the new ggml-vulkan.dll. Enough to test P12
    engines\llama.cpp-b13683-shared-trees\    from trees: the one above with the next ggml-vulkan.dll
    engines\llama.cpp-b13683-branches\        from llama: the one above with the new llama.dll. With LLAMA_BRANCHES=1, this llama.dll only works
                                              together with the ggml-vulkan.dll of trees
    engines\llama.cpp-b13683-branches-short\  from llama-short: the same with fewer patches
    engines\llama.cpp-b13683-branches-server\ from server: the folder of llama with two more of our DLLs. llama-server.exe is only a small starter
                                              and stays official. This server has no web page and no HTTPS, so nothing has to be downloaded
    engines\llama.cpp-b13683-branches-cpu\    from cpu: the folder of llama with one ggml-cpu.dll instead of all official ggml-cpu-*.dll. Another
                                              compiler made it, so it is slower. Never use this folder for a timed run
    engines\build\b13683-branches\            for each DLL a copy of the source with the patches, the compiled parts, logs and build-*.json

What it makes sure of
- Before a step compiles anything, git applies its patches to fresh copies, one after the other. A mistake in a patch of another step cannot
  stop it. A patch with Windows line endings is refused.
- Every patch brings texts of its own, see MARKS. The finished DLL has to hold a text of each of its patches, and none of the other patches for
  the same DLL. It also has to hold every GPU program (.comp and .glsl files) exactly as the patches leave it. So no patch can be missing, and
  nothing of another step can be left over, without anybody noticing.
- server: its two DLLs share C++ data structures, so both come from one build. The llama.dll of that build is thrown away: the folder keeps the
  one of the step llama, which has been tested. All functions that llama-server and the two DLLs need have to exist in the new folder. Other
  programs in it, such as llama-cli, may not fit any more; the script names them.
- A new engine folder gets its name only after all checks. If a folder with this name exists, the script refuses, because its DLL may have
  been tested or timed already. To build a step anew, rename or delete its folder. Then only what has changed is compiled.
What it cannot see: mistakes in the GPU programs, because the engine compiles them when it first needs them.
At the end it says which checks have to follow before any timed run.

It works like engines\patches\llama\build.py, whose helpers it uses: lowest priority, only the 8 efficiency cores, 6 compilers at once (4 for
server, because its files need more RAM). It
starts only with 6 GB of free RAM and ends by itself if less than 4 GB are left. It holds the engine lock, so no benchmark can start beside it,
and it refuses to start beside one. It needs git and the Microsoft C++ Build Tools 2022 with their CMake, but no Vulkan SDK, no download and no
administrator rights.
"""
import argparse
import ctypes
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINES = HERE.parents[1]
spec = importlib.util.spec_from_file_location("llama_build", HERE.parent / "llama" / "build.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
bench, Ended = base.bench, base.Ended

WORK = ENGINES / "build" / "b13683-branches"
base.REQUEST = WORK / "STOP"  # the helpers look for it here from now on. Their other folders are set for each step, see Step
base.TASK = r"building a DLL, engines\patches\branches\build.py"

SOURCES = (ENGINES / "src").as_posix()
GPU_PROGRAMS = "ggml/src/ggml-vulkan/vulkan-shaders"
GPU_OPTIONS = {"GGML_VULKAN": "ON", "Vulkan_INCLUDE_DIR": f"{SOURCES}/vulkan-headers-1.4.357/src/include",
               "GGML_VULKAN_SHADERC_SOURCE_DIR": f"{SOURCES}/shaderc-2026.4/src"}  # and Vulkan_LIBRARY, see compile()
# What this laptop's processor can do. The engine's own threads instead of OpenMP, so that the DLL needs no other one.
CPU_OPTIONS = {"GGML_CPU": "ON", "GGML_CPU_ALL_VARIANTS": "OFF", "GGML_OPENMP": "OFF", "GGML_SSE42": "ON", "GGML_AVX": "ON",
               "GGML_AVX2": "ON", "GGML_BMI2": "ON", "GGML_AVX_VNNI": "ON"}
# Nothing is downloaded: no web page (LLAMA_BUILD_UI and LLAMA_USE_PREBUILT_UI, which base.OPTIONS switches off) and no OpenSSL.
SERVER_OPTIONS = {"LLAMA_BUILD_COMMON": "ON", "LLAMA_BUILD_TOOLS": "ON", "LLAMA_BUILD_SERVER": "ON", "LLAMA_BUILD_UI": "OFF", "LLAMA_OPENSSL": "OFF"}
SERVER_PARTS = "common", "tools"
SERVER_FILES = "scripts/ui-assets.cmake", *(f"ui/apps/chat/{name}" for name in ("CMakeLists.txt", "ui.cpp.in", "ui.h.in"))  # an empty web page
SERVER_DLLS = {"llama-common.dll": "guesses with branches in use",  # and the text of patch 0011 in each of them
               "llama-server-impl.dll": "a pass over guesses with branches cannot be split"}

P12 = "0001", "0002", "0003", "0014"
STEPS = {  # step: the step before it, its patches, what is compiled (also the name of the DLL), more options, its engine folder
    "gpu": (None, P12, "ggml-vulkan", GPU_OPTIONS, "llama.cpp-b13683-shared"),
    "trees": ("gpu", (*P12, "0009"), "ggml-vulkan", GPU_OPTIONS, "llama.cpp-b13683-shared-trees"),
    "llama": ("trees", ("0004", "0005", "0006", "0007", "0008", "0010"), "llama", {}, "llama.cpp-b13683-branches"),
    "llama-short": ("trees", ("0004", "0010"), "llama", {}, "llama.cpp-b13683-branches-short"),
    "server": ("llama", ("0010", "0011"), "llama-server-impl", SERVER_OPTIONS, "llama.cpp-b13683-branches-server"),
    "cpu": ("llama", ("0012",), "ggml-cpu", CPU_OPTIONS, "llama.cpp-b13683-branches-cpu"),
}
MARKS = {  # patch: texts that it brings into its DLL, such as its switch. No official DLL and no other patch for the same DLL has them
    "0001": ("GGML_VK_MMV_MAX_COLS",), "0002": ("GGML_VK_RM_KQ_INT",), "0003": ("GGML_VK_GDN_DIRECT_STATE",),
    "0014": ("GGML_VK_MMVQ_SHARED_FROM",), "0009": ("passes over trees of guesses", "ggml_backend_tree_version"),
    "0004": ("LLAMA_WORD_TABLE",), "0005": ("LLAMA_WORD_TABLE_IN_PLACE",), "0006": ("LLAMA_WORD_TABLE_SHORT_LIST",),
    "0007": ("LLAMA_WORD_TABLE_HELPER",), "0008": ("LLAMA_WORD_TABLE_GUESS",), "0010": ("LLAMA_BRANCHES",),
    "0011": tuple(SERVER_DLLS.values()),
    "0012": ("ggml_backend_tree_version", "!tree || (src_pk && K == 1"),
}
NEW_FUNCTIONS = {"llama_batch_ext_set_parent", "llama_memory_seq_commit_path", "llama_supports_branches"}


def patch_file(number):
    found = [p for place in (HERE.parent, HERE.parent / "llama", HERE) for p in place.glob(f"{number}-*.patch")]
    if len(found) != 1:
        raise Ended(f"there should be one patch with the number {number}, but there are {len(found)}")
    return found[0]


class Step(base.Build):
    """One DLL, or the two of the server, and the engine folder that they go into."""

    def __init__(self, name):
        self.before, numbers, self.target, self.options, out = STEPS[name]
        super().__init__([patch_file(number) for number in numbers])
        self.step, self.work, self.found = name, WORK / self.target, []
        self.dlls, self.jobs = (list(SERVER_DLLS), 4) if name == "server" else ([f"{self.target}.dll"], base.JOBS)
        self.logs, self.out = self.work / f"logs-{name}", ENGINES / out
        self.origin = ENGINES / STEPS[self.before][-1] if self.before else base.OFFICIAL
        # The helpers take their folders from here. gpu and trees make the same DLL, so they share the source and the compiled parts.
        base.WORK, base.COPY, base.FRESH, base.BUILT = self.work, self.work / "src", self.work / "fresh", self.work / "b"

    def environment(self):
        super().environment()
        self.env["CMAKE_BUILD_PARALLEL_LEVEL"] = str(self.jobs)  # for Shaderc, which is a build of its own and does not know the number in compile()

    def patched(self):
        """Applies the patches one after the other to fresh copies of the files that they change. Returns the names of these files."""
        shutil.rmtree(base.FRESH, ignore_errors=True)
        base.FRESH.mkdir(parents=True)
        done = set()
        for patch in self.patches:
            number, before, content = patch.name[:4], {}, patch.read_bytes()
            for name in base.changed_by(patch):
                target = base.FRESH / name
                if name not in done and (base.SOURCE / name).exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(base.SOURCE / name, target)
                before[name] = target.read_bytes() if target.exists() else None
            if not before:
                raise Ended(f"{patch.name} names no file")
            if windows := [name for name, text in {patch.name: content, **before}.items() if b"\r" in (text or b"")]:
                raise Ended(f"Windows line endings (CR LF) in {', '.join(windows)}. The patch and the source both need LF alone")
            added = [line for line in content.decode("utf-8").splitlines() if line.startswith("+")]
            if missing := [text for text in MARKS[number] if not any(text in line for line in added)]:
                raise Ended(f"{patch.name} does not add the text {missing[0]!r}, by which the finished DLL is checked")
            # As in the builds before: git counts the lines of a hunk by itself, except for the patches in llama\.
            count = [] if patch.parent.name == "llama" else ["--recount"]
            git = [self.program("git"), "-c", "core.autocrlf=false", "-C", str(base.FRESH), "apply", "-p1", *count]
            self.run(f"check-{number}", [*git, "--check", str(patch)])
            self.run(f"patch-{number}", [*git, str(patch)])
            for name, old in before.items():
                if not (base.FRESH / name).exists() or (base.FRESH / name).read_bytes() == old:
                    raise Ended(f"{patch.name} has not changed {name}")
            done.update(before)
        return done

    def source(self):
        """A copy of the source with the patches. Files that are right already stay untouched, so that nothing is compiled twice."""
        print(f"{dt.datetime.now():%H:%M:%S}  source", flush=True)
        start, patched = time.monotonic(), self.patched()
        parts, single = base.PARTS, ("CMakeLists.txt", "LICENSE")
        if self.step == "server":
            parts, single = parts + SERVER_PARTS, single + SERVER_FILES
        files = {p.relative_to(base.SOURCE).as_posix(): p for part in parts for p in (base.SOURCE / part).rglob("*") if p.is_file()}
        files |= {name: base.SOURCE / name for name in single}
        files |= {name: base.FRESH / name for name in patched}
        for name, origin in files.items():
            self.check()
            data, target = origin.read_bytes(), base.COPY / name
            if not target.exists() or target.read_bytes() != data:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        for target in [p for p in base.COPY.rglob("*") if p.is_file()]:
            if target.relative_to(base.COPY).as_posix() not in files:
                target.unlink()  # left over from another patch
        self.seconds["source"] = round(time.monotonic() - start, 1)

    def driver_library(self):
        """Makes the import library for vulkan-1.dll, which came with the graphics driver. engines\\patches\\build.cmd has the list of names."""
        text = (HERE.parent / "build.cmd").read_text("utf-8", "replace")
        names = re.findall(r"\bvk[A-Z]\w+", text.partition("echo EXPORTS")[2].partition(") do echo")[0])
        if "vkGetInstanceProcAddr" not in names or len(names) < 30:
            raise Ended("the names of the driver's functions were not found in engines\\patches\\build.cmd")
        listed, library = self.work / "vulkan-1.def", self.work / "vulkan-1.lib"
        listed.write_text("\n".join(["LIBRARY vulkan-1.dll", "EXPORTS", *names, ""]), encoding="ascii")
        self.run("driver-library", [self.program("lib"), "/nologo", f"/def:{listed}", "/machine:x64", f"/out:{library}"])
        return library.as_posix()

    def compile(self):
        cmake, options = self.program("cmake"), base.OPTIONS | self.options
        if self.target == "ggml-vulkan":
            options["Vulkan_LIBRARY"] = self.driver_library()
        self.run("configure", [cmake, "-S", str(base.COPY), "-B", str(base.BUILT), "-G", "Ninja", *(f"-D{k}={v}" for k, v in options.items())])
        text = self.run("compile", [cmake, "--build", str(base.BUILT), "--target", self.target, "--parallel", str(self.jobs)])
        return sorted(set(re.findall(r"[^\n]*: warning [^\n]*", text)))

    def links(self):
        """Every function that one of the files takes from another one has to exist there."""
        if self.target == "llama":
            result = super().links()
            if not NEW_FUNCTIONS <= set(result["only_ours"]):
                raise Ended(f"llama.dll does not offer the functions of patch 0010, only {result['only_ours']}")
            return result
        if self.step == "server":
            return self.server_links()
        built = base.BUILT / "bin" / self.dlls[0]
        ours, needed = self.exports(built), self.imports(built, "ggml-base.dll")
        if not needed or "ggml_backend_init" not in ours:
            raise Ended(f"the lists of functions of {self.dlls[0]} could not be read, or it is no backend")
        if missing := needed - self.exports(base.OFFICIAL / "ggml-base.dll"):
            raise Ended("functions are missing in ggml-base.dll: " + ", ".join(sorted(missing)))
        official = self.exports(min(base.OFFICIAL.glob(f"{self.target}*.dll")))
        return {"taken_from_ggml_base_dll": len(needed), "only_official": sorted(official - ours), "only_ours": sorted(ours - official)}

    def server_links(self):
        """The same for the server, whose folder holds DLLs of three builds. Programs that the server does not need are only named."""
        files = {p.name: p for p in [*self.origin.glob("*.dll"), *self.origin.glob("*.exe")]} | {name: base.BUILT / "bin" / name for name in self.dlls}
        exports, taken, missing, others = {}, 0, set(), set()
        for name, needs_us in [*((name, False) for name in self.dlls), *((name, True) for name in sorted(files) if name not in self.dlls)]:
            # our two DLLs may need any DLL of the engine. All other files have not changed, so only what they take from our two can be missing
            for library in self.dlls if needs_us else [n for n in files if n.endswith(".dll") and not n.startswith("ggml-cpu") and n != name]:
                needed = self.imports(files[name], library)
                if not needed:
                    continue
                if library not in exports:
                    exports[library] = self.exports(files[library])
                gone = {f"{library}: {x}" for x in needed - exports[library]}
                taken += 0 if needs_us else len(needed)
                if needs_us and name != "llama-server.exe":
                    others |= {name} if gone else set()
                else:
                    missing |= gone
        if not taken or not {"llama.dll", "llama-common.dll"} <= exports.keys() or "llama-server-impl.dll" not in exports:
            raise Ended("the lists of functions could not be read")
        if missing:
            raise Ended("functions are missing in " + ", ".join(sorted(missing)))
        if absent := NEW_FUNCTIONS - self.imports(files["llama-common.dll"], "llama.dll") - self.imports(files["llama-server-impl.dll"], "llama.dll"):
            raise Ended(f"the server does not use these functions of patch 0010: {', '.join(sorted(absent))}")
        return {"taken_by_our_dlls": taken, "programs_that_no_longer_fit": sorted(others)}

    def server_marks(self, folder):
        """Each of the two DLLs has to hold its own text of patch 0011, and the official one must not."""
        for name, text in SERVER_DLLS.items():
            if text.encode() in (base.OFFICIAL / name).read_bytes():
                raise Ended(f"the text {text!r} proves nothing, because the official {name} holds it, too")
            if text.encode() not in (folder / name).read_bytes():
                raise Ended(f"patch 0011 is missing in the finished {name}, by the text {text!r}")
        return list(SERVER_DLLS.values())

    def marks(self, file):
        """The finished DLL has to hold a text of each of its patches, and none of the other patches for the same DLL. It also has to hold every
        GPU program as it is in the patched source: embed-shader-sources.cmake puts these files into the DLL byte for byte. Returns the texts
        that were found."""
        ours, official = file.read_bytes(), b"".join(p.read_bytes() for p in base.OFFICIAL.glob(f"{self.target}*.dll"))
        own, found = {patch.name[:4] for patch in self.patches}, []
        for number in sorted({number for _, numbers, target, *_ in STEPS.values() if target == self.target for number in numbers}):
            if not official or any(text.encode() in official for text in MARKS[number]):
                raise Ended(f"the texts of patch {number} prove nothing, because the official DLL holds one of them, too, or was not found")
            here = [text for text in MARKS[number] if text.encode() in ours]
            if bool(here) != (number in own):
                raise Ended(f"patch {number} {'is in' if here else 'is missing in'} the finished {file.name}, by the text {(here or MARKS[number])[0]!r}")
            found += here
        if self.target == "ggml-vulkan":
            programs = [p for p in (base.COPY / GPU_PROGRAMS).iterdir() if p.suffix in (".comp", ".glsl")]
            if wrong := [p.name for p in programs if p.read_bytes() not in ours]:
                raise Ended(f"the finished {file.name} does not hold these GPU programs as the patches leave them: {', '.join(wrong)}")
        return found

    def folder(self):
        """A copy of the folder of the step before with the new DLL or DLLs, and the proof that nothing else differs. It gets its name at the very end.
        Returns the hashes of the files that differ from the official ones, and the number of files that do not."""
        new = self.work / "engine"
        # The engine takes the best ggml-cpu-*.dll. Only if there is none, it takes ggml-cpu.dll (ggml-backend-reg.cpp).
        gone = {p.name for p in self.origin.glob("ggml-cpu-*.dll")} if self.step == "cpu" else set()
        self.run("folder", [self.program("robocopy"), str(self.origin), str(new), "/MIR", *base.BRIEF], fine=range(8))
        for name in self.dlls:
            shutil.copy2(base.BUILT / "bin" / name, new / name)
        for name in gone:
            (new / name).unlink()
        self.found = self.server_marks(new) if self.step == "server" else self.marks(new / self.dlls[0])
        official, before, after = ({p.relative_to(d).as_posix(): bench.sha256_file(p) for p in d.rglob("*") if p.is_file()}
                                   for d in (base.OFFICIAL, self.origin, new))
        differ = {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
        if differ != {*self.dlls} | gone or self.step == "cpu" and not gone:
            raise Ended(f"in the engine folder, these files differ from {self.origin.name}: {sorted(differ)}")
        version = self.run("version", [str(new / "llama-server.exe"), "--version"], limit_s=60)
        if "build 13683, commit d5805a310" not in version:
            raise Ended(f"the engine does not start as expected: {version[-500:]}")
        for wait in (0.5, 1, 2, 4, 8, 0):  # the virus scanner may still hold a new file for a moment
            try:
                new.rename(self.out)  # Windows never replaces an existing folder here
                break
            except PermissionError as e:
                if not wait:
                    raise Ended(f"everything is ready in {new}, but it could not be renamed to {self.out.name}: {e}") from None
                time.sleep(wait)
        ours = {name: value for name, value in after.items() if official.get(name) != value}
        return ours, len(after) - len(ours)

    def following(self):
        """The checks that this folder has to pass before any timed run."""
        shared, test = "python -B engines\\patches\\check_shared.py", "python -I -B engines\\patches\\branches\\test_branches.py "
        checks = {"gpu": [shared], "trees": [shared, test + "nodes"], "cpu": [test + "nodes --cpu", test + "engine --cpu"],
                  "llama": [test + "engine", test + "engine --big", "python -I -B research\\branch_rounds.py count"]}
        checks["llama-short"] = checks["llama"]
        if self.step == "server":
            return ["the tests in research\\branching-drafts.md, \"Tests before the first use in the harness\""]
        return [f"{program} --engine {self.out.name}" for program in checks[self.step]]


def check():
    """Applies the patches of every step to fresh copies. Ends with all reasons if this does not work for one of them."""
    wrong = []
    for name in STEPS:
        try:
            step = Step(name)
            step.logs = step.work / "logs-check"  # so the logs of a build stay as they are
            step.logs.mkdir(parents=True, exist_ok=True)
            step.env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(step.work)}  # see environment() in llama\build.py
            files = step.patched()
        except Ended as e:
            wrong.append(f"step {name}: {e}")
            continue
        print(f"Step {name}: {' '.join(p.name[:4] for p in step.patches)} can be applied, one after the other. They change {len(files)} files")
    if wrong:
        raise Ended("not every step has patches that can be applied\n" + "\n".join(wrong))


def build(step):
    if base.REQUEST.exists():
        raise Ended(f"refused: {base.REQUEST} exists. Delete it first")
    if not step.origin.exists():
        raise Ended(f"refused: there is no {step.origin.name}" + (f". The step {step.before} comes first" if step.before else ""))
    if step.out.exists():
        raise Ended(f"refused: {step.out.name} exists already, and its DLL may have been tested or timed. Rename the folder, or delete it if nobody needs it")
    if base.free_mib() < base.START_MIB:
        raise Ended(f"refused: only {base.free_mib():,.0f} MiB of RAM are free, {base.START_MIB:,} are needed")
    if others := bench.other_engines():
        raise Ended(f"refused: an engine is running, {others}")
    if bench.sha256_file(base.OFFICIAL / "llama.dll") != base.OFFICIAL_DLL:
        raise Ended("the official llama.dll is not the expected one")
    # Every program started from here on inherits both.
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetPriorityClass.argtypes, k32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_uint32], [ctypes.c_void_p, ctypes.c_size_t]
    if not (k32.SetPriorityClass(k32.GetCurrentProcess(), base.IDLE) and k32.SetProcessAffinityMask(k32.GetCurrentProcess(), base.CORES)):
        raise Ended("the low priority or the choice of cores could not be set")
    k32.SetErrorMode(0x8003)  # no error windows that wait for a click

    start = dt.datetime.now()
    for folder in (step.logs, step.work / "tmp"):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
    step.environment()
    step.source()  # ends here if a patch of this step cannot be applied
    warnings = step.compile()
    links = step.links()
    ours, same = step.folder()
    end = dt.datetime.now()
    result = {"step": step.step, "start": f"{start:%Y-%m-%d %H:%M:%S}", "end": f"{end:%Y-%m-%d %H:%M:%S}",
              "minutes": round((end - start).total_seconds() / 60, 1), "seconds": step.seconds, "least_free_ram_mib": step.least,
              "engine_folder": step.out.name, "not_the_official_files_sha256": ours, "files_equal_to_the_official_ones": same,
              "patches_sha256": {patch.name: bench.sha256_file(patch) for patch in step.patches}, "found_in_the_dll": step.found, "links": links,
              "warnings": warnings}
    (step.work / f"build-{step.out.name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    names = {Path(name).name for patch in step.patches for name in base.changed_by(patch)}
    print(f"\nReady after {result['minutes']} minutes: {step.out}")
    for name, value in ours.items():
        print(f"{name}  {(step.out / name).stat().st_size:,} bytes  SHA-256 {value}")
    print(f"Texts of the patches found in {' and '.join(step.dlls)}: {', '.join(step.found)}")
    if step.step == "server":
        print(f"The other {same} files equal the official ones. Do not use these programs from this folder, because functions are missing for them: "
              f"{', '.join(links['programs_that_no_longer_fit']) or 'none'}")
    else:
        print(f"The other {same} files equal the official ones. Functions only in this {step.dlls[0]}: {', '.join(links['only_ours']) or 'none'}. "
              f"Only in the official one: {', '.join(links['only_official']) or 'none'}")
    print(f"Least free RAM: {step.least:,.0f} MiB. Warnings: {len(warnings)}, in files of the patches: "
          f"{sum(any(name in w for name in names) for w in warnings)}")
    print("\nNo build shows mistakes in the GPU programs, because the engine compiles them when it first needs them. These checks have to follow "
          "before any timed run:", *step.following(), sep="\n    ")


def stop():
    """Like stop() in llama\\build.py, whose first answer speaks of llama.dll."""
    said = base.stop()
    return "nothing to stop: no step of this script is running" if said.startswith("nothing") else said


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("check", *STEPS, "stop"))
    parser.add_argument("--approved", action="store_true", help="the laptop's owner has agreed to this step")
    args = parser.parse_args()
    if args.step == "stop":
        return print(stop())
    if args.step != "check" and not args.approved:
        raise Ended("refused: every step needs the consent of the laptop's owner. With it, add --approved")
    with bench.engine_lock(f"{base.TASK} {args.step}"):
        if args.step == "check":
            return check()
        build(Step(args.step))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (Ended, bench.RunError, KeyboardInterrupt) as e:
        raise SystemExit(f"Ended: {str(e) or 'Ctrl+C'}")
