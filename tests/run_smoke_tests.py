#!/usr/bin/env python3
from pathlib import Path
import subprocess, json, tempfile, shutil, sys, re

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / "src" / "hier_def_to_chipcanvas_fast_v1_9.py"
HTML = ROOT / "src" / "ChipCanvas_AI_v1.5_ARLO_MIB_VersionSafe.html"
FIXTURE = ROOT / "tests" / "fixture_def"
ARLO = ROOT / "samples" / "ARLO_v5.4_original.json"

def fail(msg):
    print("FAIL:", msg)
    raise SystemExit(1)

def check(cond, msg):
    if not cond:
        fail(msg)
    print("PASS:", msg)

# 1. Python compile
p = subprocess.run([sys.executable, "-m", "py_compile", str(PY)], capture_output=True, text=True)
check(p.returncode == 0, "parser py_compile")

# 2. Synthetic DEF conversion
tmp = Path(tempfile.mkdtemp(prefix="chipcanvas_smoke_"))
try:
    out = tmp / "fixture.json"
    p = subprocess.run([
        sys.executable, str(PY), str(FIXTURE),
        "--top", "TOP_ORIENT_MIB",
        "-o", str(out),
        "--engine", "python",
        "--decompressor", "python",
    ], capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stdout)
        print(p.stderr)
        fail("synthetic DEF conversion")
    check(out.exists(), "fixture JSON created")

    data = json.loads(out.read_text(encoding="utf-8"))
    children = data.get("children", [])
    check(len(children) == 8, "8 top MIB instances retained")

    expected = {
        "N":"R0", "S":"R180", "FN":"MY", "FS":"MX",
        "W":"R90", "E":"R270", "FE":"MYR90", "FW":"MXR90",
    }
    got = {}
    for n in children:
        suffix = n["instanceName"].split("_")[-1]
        got[suffix] = n["orientation"]
        hp = n.get("hierarchyPath", [])
        check(hp and hp[-1] == n["instanceName"], "hierarchyPath preserves instance segment: " + n["instanceName"])
        check(n["mib"]["isMib"] is True, "MIB metadata: " + n["instanceName"])
        check(n["mib"]["instanceCount"] == 8, "MIB instanceCount=8: " + n["instanceName"])

    check(got == expected, "DEF orientation mapping")

    # Slash must remain inside a single hierarchyPath segment.
    n0 = children[0]
    check("u_cluster/mib_N" in n0["hierarchyPath"], "slash-containing instance name is not split")

finally:
    shutil.rmtree(tmp, ignore_errors=True)

# 3. Viewer structural checks
h = HTML.read_text(encoding="utf-8")
for token in [
    "function placementMatrix",
    "function sourceShapes",
    "MIB recognition",
    "toggleVersionLock",
    "autoCheckpointBeforeOpen",
    "exportVersionPack",
    "importVersionPackRaw",
]:
    check(token in h, "viewer contains " + token)

# 4. ARLO legacy regression structure
arlo = json.loads(ARLO.read_text(encoding="utf-8"))
check(arlo.get("instanceName") == "compute_0", "ARLO root")
check(arlo.get("orientation") == "R0", "ARLO root orientation")

node_count = 0
orient_counts = {}
offset_like = 0
stack = [arlo]
while stack:
    n = stack.pop()
    node_count += 1
    o = str(n.get("orientation", "R0"))
    orient_counts[o] = orient_counts.get(o, 0) + 1

    pts = n.get("points")
    if isinstance(pts, list) and len(pts) >= 6 and len(pts) % 2 == 0:
        xs = [float(pts[i]) for i in range(0, len(pts), 2)]
        ys = [float(pts[i]) for i in range(1, len(pts), 2)]
        w = float(n.get("width", 0) or 0)
        hh = float(n.get("height", 0) or 0)
        if xs and ys:
            sx = max(xs)-min(xs)
            sy = max(ys)-min(ys)
            if abs(sx-w) < max(1e-6, abs(w)*1e-8) and abs(sy-hh) < max(1e-6, abs(hh)*1e-8):
                if abs(min(xs)) > 1e-6 or abs(min(ys)) > 1e-6:
                    offset_like += 1

    stack.extend(n.get("children") or [])

check(node_count > 1000, "ARLO has >1000 hierarchy nodes")
check(any(k != "R0" for k in orient_counts), "ARLO includes non-R0 orientations")
check(offset_like > 0, "ARLO includes legacy offset-origin polygons")

print("\nAll ChipCanvas smoke tests passed.")
print("ARLO nodes:", node_count)
print("ARLO orientations:", orient_counts)
print("Legacy offset-origin candidates:", offset_like)
