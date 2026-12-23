"""Temporary: runs the self-test, and shows every native stack when it doesn't end."""

import subprocess
import sys
import time
from pathlib import Path

out = Path("build/diagnose")
command = [*sys.argv[1:], "--self-test", str(out)]
start = time.monotonic()
process = subprocess.Popen(command)  # noqa: S603
try:
    print("ended with", process.wait(45), "after", round(time.monotonic() - start, 1), "s", flush=True)
except subprocess.TimeoutExpired:
    print("STUCK", flush=True)
    found = list(Path("C:/Program Files (x86)/Windows Kits/10/Debuggers/x64").glob("cdb.exe"))
    print("cdb:", found, flush=True)
    if found:
        subprocess.run([str(found[0]), "-pv", "-p", str(process.pid), "-c", "~*k 40; q"], check=False, timeout=100)  # noqa: S603
    process.kill()
for f in sorted(out.glob("*")):
    print(f.name, f.stat().st_size)
    if f.suffix == ".txt":
        print(f.read_text(encoding="utf-8"), flush=True)
