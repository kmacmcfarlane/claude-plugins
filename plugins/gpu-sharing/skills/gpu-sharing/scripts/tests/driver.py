"""Run gpu_share.py's main() in a subprocess with test patches from the environment.

Real clocks and the real /proc; the VRAM reading is fixed by GS_USED and GS_TOTAL (no
nvidia-smi). GS_SAVE_DELAY lengthens every locked save (seconds), GS_SAVE_MARKER is
created when the first delayed save starts, and GS_BARRIER makes the process wait until
that file exists (all racers start together).
"""
import importlib.util
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = os.environ.get("GPU_SHARE_SCRIPT") or str(HERE.parent / "gpu_share.py")
spec = importlib.util.spec_from_file_location("gpu_share", SCRIPT)
gs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gs)

USED, TOTAL = int(os.environ.get("GS_USED", "512")), int(os.environ.get("GS_TOTAL", "24000"))
_run = gs.Host.run


def fake_run(self, argv, timeout, executable=None):
    if argv[0] == "fake-smi":
        if gs.LOCK_HELD:
            raise RuntimeError("a reading under the lock")
        return 0, f"{USED}, {TOTAL}\n"
    if argv[0] == "fake-apps":
        return 1, ""
    return _run(self, argv, timeout, executable=executable)


_reader = gs.Host.reader


def fake_reader(self, name, notes=None):
    return (name, None) if name in ("fake-smi", "fake-apps") else _reader(self, name, notes)


gs.Host.run = fake_run
gs.Host.reader = fake_reader

DELAY = float(os.environ.get("GS_SAVE_DELAY", "0"))
MARKER = os.environ.get("GS_SAVE_MARKER")
_save = gs.save_state


def slow_save(d, st):
    if MARKER and not os.path.exists(MARKER):
        Path(MARKER).write_text(str(os.getpid()))
    if DELAY:
        time.sleep(DELAY)
    _save(d, st)


gs.save_state = slow_save

BARRIER = os.environ.get("GS_BARRIER")
if BARRIER:
    end = time.monotonic() + 20
    while not os.path.exists(BARRIER) and time.monotonic() < end:
        time.sleep(0.005)

sys.exit(gs.main(sys.argv[1:]))
