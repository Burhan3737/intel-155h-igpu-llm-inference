"""Runs one model-written answer and its tests. quality.py starts it as

    python -I -S -B -X utf8 sandbox.py JOB.json

in an empty folder, with an almost empty environment, a time limit, a memory limit and no child processes.
The guard below also blocks file writes, network and process calls made from Python. This stops accidents by
untrusted code. It is not a complete sandbox: such code can still read files.
"""
import json
import os
import sys

WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
BLOCKED = {"os", "socket", "subprocess", "ctypes", "winreg", "_winapi", "shutil", "msvcrt", "urllib", "http", "ftplib",
           "smtplib"}
ALLOWED = {"os.listdir", "os.scandir"}  # Python uses these to find its own modules


def guard(event, args):
    if event == "open":
        if isinstance(args[2], int) and args[2] & WRITE:
            raise PermissionError("writing files is blocked in this check")
    elif event.partition(".")[0] in BLOCKED and event not in ALLOWED:
        raise PermissionError(f"{event} is blocked in this check")


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        job = json.load(f)
    del sys.argv[1:]
    sys.addaudithook(guard)
    # Not "__main__": a demo below "if __name__ == '__main__'" is not part of the answer.
    scope = {"__name__": "answer"}
    exec(compile(job["source"], "answer.py", "exec"), scope)
    exec(compile(job["tests"], "tests.py", "exec"), scope)
    sys.stdout.flush()
    os.write(1, job["token"].encode())  # the only proof of success; the exit code alone could come from sys.exit(0)
    os._exit(0)


main()
