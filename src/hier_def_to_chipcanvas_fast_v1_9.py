#!/usr/bin/env python3
"""
ChipCanvas Fast Hierarchical DEF Import v1.5
============================================

Optimized for very large .def / .def.gz files.

OLD:
  read entire DEF -> one huge Python string -> regex entire COMPONENTS section

FAST:
  PASS 1: read only through DIEAREA, then stop.
  PASS 2: only reachable hierarchy DEFs scan COMPONENTS as a stream.
          Keep only COMPONENT masters matching another parsed DEF DESIGN.

Preferred fast path:
  .def     -> awk
  .def.gz  -> pigz -dc | awk   (if pigz exists)
           -> gzip -dc | awk    (otherwise)

Fallback:
  Python line-by-line streaming.

No pip package is required.
"""

from __future__ import annotations

import argparse
import colorsys
import datetime as dt
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple


NUM = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
COORD_RE = re.compile(r"\(\s*(%s)\s+(%s)\s*\)" % (NUM, NUM), re.I)

DEF_ORIENT = {
    "N": "R0",
    "S": "R180",
    "FN": "MY",
    "FS": "MX",
    "W": "R90",
    "E": "R270",
    "FE": "MYR90",
    "FW": "MXR90",
}


@dataclass
class DefComponent:
    instance: str
    master: str
    status: str = ""
    x_dbu: Optional[float] = None
    y_dbu: Optional[float] = None
    orient_def: str = "N"
    halo_dbu: Optional[Tuple[float, float, float, float]] = None


@dataclass
class DefBlock:
    path: Path
    relpath: str
    design: str
    dbu: float
    llx_um: float
    lly_um: float
    urx_um: float
    ury_um: float
    width_um: float
    height_um: float
    points_norm: List[float]
    components: Optional[List[DefComponent]] = None
    header_seconds: float = 0.0
    component_seconds: float = 0.0


def log(msg: str) -> None:
    print("[INFO] " + msg, file=sys.stderr)


def warn(msg: str) -> None:
    print("[WARN] " + msg, file=sys.stderr)


def def_file_stem(path: Path) -> str:
    name = path.name
    low = name.lower()
    if low.endswith(".def.gz"):
        return name[:-7]
    if low.endswith(".def"):
        return name[:-4]
    return path.stem


def is_gzip_def(path: Path) -> bool:
    return path.name.lower().endswith(".def.gz")


def open_def_python(path: Path):
    if is_gzip_def(path):
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return path.open("rt", encoding="utf-8", errors="replace")


def strip_comment(line: str) -> str:
    return line.split("#", 1)[0]


def parse_header_stream(path: Path, root: Path) -> DefBlock:
    """Read only through DESIGN / UNITS / DIEAREA, then close the file."""
    started = time.perf_counter()

    design: Optional[str] = None
    dbu = 1000.0
    saw_units = False
    die_buf: List[str] = []
    collecting_die = False

    with open_def_python(path) as fh:
        for raw in fh:
            line = strip_comment(raw).strip()
            if not line:
                continue

            if design is None:
                m = re.match(r"DESIGN\s+(\S+)\s*;", line, re.I)
                if m:
                    design = m.group(1)

            if not saw_units:
                m = re.match(
                    r"UNITS\s+DISTANCE\s+MICRONS\s+(%s)\s*;" % NUM,
                    line,
                    re.I,
                )
                if m:
                    dbu = float(m.group(1))
                    saw_units = True

            if collecting_die:
                die_buf.append(line)
                if ";" in line:
                    break
                continue

            if re.match(r"DIEAREA\b", line, re.I):
                collecting_die = True
                die_buf.append(line)
                if ";" in line:
                    break

            if re.match(r"COMPONENTS\b", line, re.I) and not die_buf:
                raise ValueError("COMPONENTS reached before DIEAREA")

    if not design:
        raise ValueError("DESIGN not found")
    if not die_buf:
        raise ValueError("DIEAREA not found")
    if dbu <= 0:
        raise ValueError("invalid UNITS")

    die_text = " ".join(die_buf)
    die_text = re.sub(r"^\s*DIEAREA\b", "", die_text, flags=re.I)
    die_text = die_text.split(";", 1)[0]

    coords_dbu = [(float(x), float(y)) for x, y in COORD_RE.findall(die_text)]
    if len(coords_dbu) == 2:
        (x0, y0), (x1, y1) = coords_dbu
        coords_dbu = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if len(coords_dbu) < 3:
        raise ValueError("DIEAREA has insufficient coordinates")

    pts = [(x / dbu, y / dbu) for x, y in coords_dbu]
    xs = [x for x, _ in pts]
    ys = [y for _, y in pts]
    llx, lly, urx, ury = min(xs), min(ys), max(xs), max(ys)

    norm: List[float] = []
    for x, y in pts:
        norm.extend([x - llx, y - lly])

    return DefBlock(
        path=path,
        relpath=str(path.relative_to(root)),
        design=design,
        dbu=dbu,
        llx_um=llx,
        lly_um=lly,
        urx_um=urx,
        ury_um=ury,
        width_um=urx - llx,
        height_um=ury - lly,
        points_norm=norm,
        header_seconds=time.perf_counter() - started,
    )


def normalize_master_key(master: str) -> str:
    return master.strip().lstrip("\\").lower()


def parse_component_statement(stmt: str) -> Optional[DefComponent]:
    stmt = re.sub(r"(?m)#.*$", "", stmt)
    m = re.match(r"\s*-\s+(\S+)\s+(\S+)", stmt, re.S)
    if not m:
        return None

    c = DefComponent(instance=m.group(1), master=m.group(2))

    p = re.search(
        r"\+\s+(FIXED|PLACED|COVER)\s*"
        r"\(\s*(%s)\s+(%s)\s*\)\s*(\S+)" % (NUM, NUM),
        stmt,
        re.I | re.S,
    )
    if p:
        c.status = p.group(1).upper()
        c.x_dbu = float(p.group(2))
        c.y_dbu = float(p.group(3))
        c.orient_def = p.group(4).upper()

    h = re.search(
        r"\+\s+HALO(?:\s+SOFT)?\s+"
        r"(%s)\s+(%s)\s+(%s)\s+(%s)" % (NUM, NUM, NUM, NUM),
        stmt,
        re.I | re.S,
    )
    if h:
        c.halo_dbu = tuple(float(h.group(i)) for i in range(1, 5))

    return c


AWK_PROGRAM = r"""
NR==FNR {
    key=tolower($0)
    gsub(/^[ \t]+|[ \t]+$/, "", key)
    if (key != "") masters[key]=1
    next
}
{
    raw=$0
    line=$0
    sub(/^[ \t]+/, "", line)

    if (!incomp) {
        if (line ~ /^COMPONENTS[ \t]/) incomp=1
        next
    }

    if (line ~ /^END[ \t]+COMPONENTS/) {
        incomp=0
        keep=0
        next
    }

    if (substr(line,1,1) == "-") {
        n=split(line,a,/[ \t]+/)
        master=(n >= 3 ? a[3] : "")
        sub(/^\\/, "", master)
        key=tolower(master)
        keep=(key in masters)
    }

    if (keep) {
        print raw
        if (index(raw, ";") > 0) {
            print "__CHIPCANVAS_COMPONENT_END__"
            keep=0
        }
    }
}
"""


def choose_decompressor(requested: str) -> str:
    if requested == "python":
        return "python"
    if requested == "pigz":
        if not shutil.which("pigz"):
            raise RuntimeError("pigz is not in PATH")
        return "pigz"
    if requested == "gzip":
        if not shutil.which("gzip"):
            raise RuntimeError("gzip is not in PATH")
        return "gzip"

    if shutil.which("pigz"):
        return "pigz"
    if shutil.which("gzip"):
        return "gzip"
    return "python"


def choose_engine(requested: str) -> str:
    if requested == "python":
        return "python"
    if requested == "awk":
        if not shutil.which("awk"):
            raise RuntimeError("awk is not in PATH")
        return "awk"
    return "awk" if shutil.which("awk") else "python"


def extract_components_python(path: Path, master_keys: Set[str]) -> List[DefComponent]:
    result: List[DefComponent] = []
    in_components = False
    keep = False
    buf: List[str] = []

    with open_def_python(path) as fh:
        for raw in fh:
            stripped = strip_comment(raw).strip()
            if not stripped:
                continue

            if not in_components:
                if re.match(r"COMPONENTS\b", stripped, re.I):
                    in_components = True
                continue

            if re.match(r"END\s+COMPONENTS\b", stripped, re.I):
                break

            if stripped.startswith("-"):
                parts = stripped.split()
                master = parts[2] if len(parts) >= 3 else ""
                keep = normalize_master_key(master) in master_keys
                buf = [raw] if keep else []
            elif keep:
                buf.append(raw)

            if keep and ";" in raw:
                comp = parse_component_statement("".join(buf))
                if comp:
                    result.append(comp)
                keep = False
                buf = []

    return result


def extract_components_awk(
    path: Path,
    master_file: Path,
    awk_file: Path,
    decompressor: str,
) -> List[DefComponent]:
    if not is_gzip_def(path):
        proc = subprocess.run(
            ["awk", "-f", str(awk_file), str(master_file), str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
        if proc.returncode != 0:
            raise RuntimeError("awk failed: " + proc.stderr.strip())
        filtered = proc.stdout
    elif decompressor in ("pigz", "gzip"):
        dec = subprocess.Popen(
            [decompressor, "-dc", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        assert dec.stdout is not None
        awk = subprocess.run(
            ["awk", "-f", str(awk_file), str(master_file), "-"],
            stdin=dec.stdout,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
        dec.stdout.close()
        dec_stderr = dec.stderr.read().decode("utf-8", errors="replace") if dec.stderr else ""
        dec_rc = dec.wait()
        if dec_rc != 0:
            raise RuntimeError(f"{decompressor} failed: {dec_stderr.strip()}")
        if awk.returncode != 0:
            raise RuntimeError("awk failed: " + awk.stderr.strip())
        filtered = awk.stdout
    else:
        return extract_components_python(path, set(
            x.strip().lower()
            for x in master_file.read_text(encoding="utf-8").splitlines()
            if x.strip()
        ))

    result: List[DefComponent] = []
    buf: List[str] = []
    for line in filtered.splitlines(keepends=True):
        if line.strip() == "__CHIPCANVAS_COMPONENT_END__":
            comp = parse_component_statement("".join(buf))
            if comp:
                result.append(comp)
            buf = []
        else:
            buf.append(line)

    if buf:
        comp = parse_component_statement("".join(buf))
        if comp:
            result.append(comp)

    return result


def color_for(name: str) -> str:
    d = hashlib.sha1(name.encode()).digest()
    h = int.from_bytes(d[:2], "big") / 65535.0
    s = .50 + d[2] / 255.0 * .16
    v = .70 + d[3] / 255.0 * .15
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return "#{:02x}{:02x}{:02x}".format(int(r*255), int(g*255), int(b*255))


def orient_matrix(o: str):
    return {
        "R0": (1,0,0,1),
        "R180": (-1,0,0,-1),
        "MY": (-1,0,0,1),
        "MX": (1,0,0,-1),
        "R90": (0,1,-1,0),
        "R270": (0,-1,1,0),
        "MYR90": (0,-1,-1,0),
        "MXR90": (0,1,1,0),
    }.get(o, (1,0,0,1))


def apply_orient(o: str, x: float, y: float):
    a,b,c,d = orient_matrix(o)
    return a*x+c*y, b*x+d*y


def bbox_xy(origin_x: float, origin_y: float, w: float, h: float, o: str):
    return {
        "R180": (origin_x-w, origin_y-h),
        "MY": (origin_x-w, origin_y),
        "MX": (origin_x, origin_y-h),
        "R90": (origin_x-h, origin_y),
        "R270": (origin_x, origin_y-w),
        "MYR90": (origin_x-h, origin_y-w),
        "MXR90": (origin_x, origin_y),
    }.get(o, (origin_x, origin_y))


def stable_node_id(path_segments: Sequence[str], cell_name: str) -> str:
    payload = json.dumps(
        {"path": list(path_segments), "cell": cell_name},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return "def_" + hashlib.sha1(payload.encode("utf-8")).hexdigest()[:20]


def make_node(
    block: DefBlock,
    instance: Optional[str] = None,
    x: float = 0.0,
    y: float = 0.0,
    orient: str = "R0",
    children: Optional[List[dict]] = None,
    status: str = "",
    halo: Optional[List[float]] = None,
    path_segments: Optional[Sequence[str]] = None,
    def_placement: Optional[dict] = None,
) -> dict:
    inst = instance or block.design
    segments = list(path_segments or [inst])

    n = {
        "id": stable_node_id(segments, block.design),
        "instanceName": inst,
        "cellName": block.design,
        "hierarchyPath": segments,
        "x": round(x, 9),
        "y": round(y, 9),
        "width": round(block.width_um, 9),
        "height": round(block.height_um, 9),
        "orientation": orient,
        "points": [round(v, 9) for v in block.points_norm],
        "shapes": [[round(v, 9) for v in block.points_norm]],
        "color": color_for(block.design),
        "children": children or [],
        "sourceDef": block.relpath,
        "sourceDbuPerMicron": block.dbu,
        "sourceDieareaOriginUm": [
            round(block.llx_um, 9),
            round(block.lly_um, 9),
        ],
        "sourceDieareaBboxUm": [
            round(block.llx_um, 9),
            round(block.lly_um, 9),
            round(block.urx_um, 9),
            round(block.ury_um, 9),
        ],
    }
    if status:
        n["placementStatus"] = status
    if halo is not None:
        n["haloUm"] = halo
    if def_placement:
        n["defPlacement"] = def_placement
    return n


def annotate_mib(root: dict) -> dict:
    """
    Annotate PnR MIBs using sibling-scoped repeated masters.

    The older global cellName count could combine unrelated repeated leaf
    masters from different hierarchy contexts into one giant MIB group.
    v1.9 groups the same DESIGN/cellName only when it is instantiated more
    than once under the same parent. Each placed instance keeps its own
    x/y/orientation while sharing master metadata.
    """
    group_count = 0
    mib_instance_count = 0

    def walk(node: dict, path: Tuple[str, ...]) -> None:
        nonlocal group_count, mib_instance_count

        instance = str(node.get("instanceName", ""))
        here = path + (instance,)
        node["hierarchyPath"] = list(here)

        children = node.get("children", []) or []
        groups: Dict[str, List[dict]] = defaultdict(list)
        for child in children:
            groups[str(child.get("cellName", ""))].append(child)

        for cell, siblings in groups.items():
            count = len(siblings)
            if count < 2:
                child = siblings[0]
                child["mib"] = {
                    "isMib": False,
                    "master": cell,
                    "groupId": "",
                    "instanceCount": 1,
                    "instanceOrdinal": 1,
                    "sharedSourceDef": child.get("sourceDef", ""),
                    "scope": "none",
                }
                continue

            group_count += 1
            mib_instance_count += count
            parent_key = json.dumps(list(here), ensure_ascii=False, separators=(",", ":"))
            payload = f"{parent_key}|{cell}"
            group_id = "mib_" + hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]

            for ordinal, child in enumerate(siblings, start=1):
                child["mib"] = {
                    "isMib": True,
                    "master": cell,
                    "groupId": group_id,
                    "instanceCount": count,
                    "instanceOrdinal": ordinal,
                    "sharedSourceDef": child.get("sourceDef", ""),
                    "scope": "same-parent",
                }

        for child in children:
            walk(child, here)

    root["mib"] = {
        "isMib": False,
        "master": str(root.get("cellName", "")),
        "groupId": "",
        "instanceCount": 1,
        "instanceOrdinal": 1,
        "sharedSourceDef": root.get("sourceDef", ""),
        "scope": "root",
    }
    walk(root, tuple())

    return {
        "mibGroupCount": group_count,
        "mibInstanceCount": mib_instance_count,
    }


def build_maps(blocks: Iterable[DefBlock]):
    exact: Dict[str, DefBlock] = {}
    lower: Dict[str, DefBlock] = {}
    for b in blocks:
        exact[b.design] = b
        lower[b.design.lower()] = b
    return exact, lower


def child_for(master: str, exact: Dict[str, DefBlock], lower: Dict[str, DefBlock]):
    variants = (
        master,
        master.lstrip("\\"),
        master.split("/")[-1],
        master.split(":")[-1],
    )
    for c in variants:
        if c in exact:
            return exact[c]
    for c in variants:
        if c.lower() in lower:
            return lower[c.lower()]
    return None


def child_place(parent: DefBlock, child: DefBlock, comp: DefComponent):
    """
    Convert DEF COMPONENT placement to ChipCanvas coordinates.

    LEF/DEF 5.8 COMPONENT placement coordinates are the lower-left corner
    of the *oriented placement bounding box*. ChipCanvas uses the same
    convention for node.x/node.y.

    Therefore DO NOT subtract width/height again for S/FN/FS/W/E/FE/FW.
    The older converter did that and then ChipCanvas applied orientation
    once more, causing an orientation-dependent double translation.

    Parent DIEAREA is normalized to local (0,0), so only the parent's
    DIEAREA lower-left offset is removed here.
    """
    o = DEF_ORIENT.get(comp.orient_def.upper(), "R0")

    if comp.x_dbu is None or comp.y_dbu is None:
        return 0.0, 0.0, o

    x = comp.x_dbu / parent.dbu - parent.llx_um
    y = comp.y_dbu / parent.dbu - parent.lly_um

    return x, y, o


def halo_um(comp: DefComponent, parent_dbu: float):
    if comp.halo_dbu is None:
        return None
    return [round(v / parent_dbu, 9) for v in comp.halo_dbu]


class HierarchyScanner:
    def __init__(self, blocks: List[DefBlock], engine: str, decompressor: str):
        self.blocks = blocks
        self.exact, self.lower = build_maps(blocks)
        self.engine = engine
        self.decompressor = decompressor
        self.master_keys = {normalize_master_key(b.design) for b in blocks}

        self._tmp = tempfile.TemporaryDirectory(prefix="chipcanvas_def_fast_")
        self.tmpdir = Path(self._tmp.name)
        self.master_file = self.tmpdir / "masters.txt"
        self.awk_file = self.tmpdir / "filter_components.awk"

        self.master_file.write_text(
            "\n".join(sorted(self.master_keys)) + "\n",
            encoding="utf-8",
        )
        self.awk_file.write_text(AWK_PROGRAM, encoding="utf-8")

    def close(self):
        self._tmp.cleanup()

    def scan_components(self, block: DefBlock) -> List[DefComponent]:
        if block.components is not None:
            return block.components

        started = time.perf_counter()
        try:
            if self.engine == "awk":
                comps = extract_components_awk(
                    block.path,
                    self.master_file,
                    self.awk_file,
                    self.decompressor,
                )
            else:
                comps = extract_components_python(block.path, self.master_keys)
        except Exception as exc:
            if self.engine == "awk":
                warn(
                    f"{block.relpath}: AWK fast scan failed ({exc}); "
                    "fall back to Python streaming"
                )
                comps = extract_components_python(block.path, self.master_keys)
            else:
                raise

        block.components = comps
        block.component_seconds = time.perf_counter() - started
        log(
            f"COMPONENT {block.design:28s}: "
            f"hier={len(comps):4d}  "
            f"{block.component_seconds:.2f}s  <- {block.relpath}"
        )
        return comps


def build_hierarchy(
    block: DefBlock,
    scanner: HierarchyScanner,
    instance: Optional[str] = None,
    x: float = 0.0,
    y: float = 0.0,
    orient: str = "R0",
    status: str = "",
    halo: Optional[List[float]] = None,
    stack: Tuple[str, ...] = (),
    path_segments: Optional[Sequence[str]] = None,
    def_placement: Optional[dict] = None,
) -> dict:
    inst = instance or block.design
    segments = list(path_segments or [inst])

    if block.design in stack:
        warn("cycle: " + " -> ".join(stack + (block.design,)))
        node = make_node(
            block, inst, x, y, orient, [], status, halo,
            path_segments=segments,
            def_placement=def_placement,
        )
        node["cycleCut"] = True
        return node

    children: List[dict] = []
    for comp in scanner.scan_components(block):
        child = child_for(comp.master, scanner.exact, scanner.lower)
        if child is None:
            continue
        if comp.x_dbu is None or comp.y_dbu is None:
            warn(f"{block.design}/{comp.instance}: known child is unplaced; skipped")
            continue

        cx, cy, co = child_place(block, child, comp)
        child_segments = segments + [comp.instance]
        raw_place = {
            "xDbu": comp.x_dbu,
            "yDbu": comp.y_dbu,
            "parentDbuPerMicron": block.dbu,
            "defOrientation": comp.orient_def,
            "chipCanvasOrientation": co,
            "status": comp.status,
        }

        children.append(
            build_hierarchy(
                child,
                scanner,
                instance=comp.instance,
                x=cx,
                y=cy,
                orient=co,
                status=comp.status,
                halo=halo_um(comp, block.dbu),
                stack=stack + (block.design,),
                path_segments=child_segments,
                def_placement=raw_place,
            )
        )

    return make_node(
        block,
        instance=inst,
        x=x,
        y=y,
        orient=orient,
        children=children,
        status=status,
        halo=halo,
        path_segments=segments,
        def_placement=def_placement,
    )


def check_output_space(path: Path, min_free_mb: int = 10) -> None:
    parent = path.parent if str(path.parent) else Path(".")
    parent.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(parent)
    free_mb = usage.free / (1024 * 1024)
    if free_mb < min_free_mb:
        raise OSError(
            28,
            f"No space left on device: only {free_mb:.1f} MB free under {parent}. "
            f"Free at least {min_free_mb} MB before writing ChipCanvas JSON."
        )


def write_json(path: Path, data: dict, pretty: bool):
    path.parent.mkdir(parents=True, exist_ok=True)
    check_output_space(path)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(
            data,
            fh,
            ensure_ascii=False,
            indent=2 if pretty else None,
            separators=None if pretty else (",", ":"),
        )
        fh.write("\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="Fast recursive hierarchical .def/.def.gz -> ChipCanvas JSON"
    )
    p.add_argument("def_dir", type=Path)
    p.add_argument("-o", "--output", type=Path, required=True)
    p.add_argument("--top", required=True)
    p.add_argument("--block-json-dir", type=Path)
    p.add_argument("--pretty", action="store_true")
    p.add_argument(
        "--engine",
        choices=("auto", "awk", "python"),
        default="auto",
        help="auto prefers awk",
    )
    p.add_argument(
        "--decompressor",
        choices=("auto", "pigz", "gzip", "python"),
        default="auto",
        help="auto prefers pigz then gzip",
    )
    p.add_argument("--stats-json", type=Path)
    p.add_argument(
        "--missing-report",
        type=Path,
        help="Backward-compatible no-op in fast mode. No missing report is written.",
    )
    args = p.parse_args(argv)

    total_started = time.perf_counter()
    root = args.def_dir.expanduser().resolve()
    if not root.is_dir():
        p.error(f"not a directory: {root}")

    paths = sorted(set(
        list(root.rglob("*.def")) +
        list(root.rglob("*.DEF")) +
        list(root.rglob("*.def.gz")) +
        list(root.rglob("*.DEF.GZ"))
    ))
    if not paths:
        p.error(f"no .def/.def.gz files under {root}")

    # PASS 1
    header_started = time.perf_counter()
    blocks: List[DefBlock] = []
    for path in paths:
        try:
            b = parse_header_stream(path, root)
            blocks.append(b)
            log(
                f"HEADER {b.design:28s}: "
                f"{b.width_um:.3f} x {b.height_um:.3f} um  "
                f"{b.header_seconds:.3f}s  <- {b.relpath}"
            )
        except Exception as exc:
            warn(f"{path}: header skipped ({exc})")

    if not blocks:
        raise RuntimeError("no usable DEF headers found")

    header_seconds = time.perf_counter() - header_started
    exact, lower = build_maps(blocks)

    top = exact.get(args.top) or lower.get(args.top.lower())
    if not top:
        for b in blocks:
            if def_file_stem(b.path).lower() == args.top.lower():
                top = b
                break
    if not top:
        raise RuntimeError(f"top DESIGN {args.top!r} not found")

    engine = choose_engine(args.engine)
    decompressor = choose_decompressor(args.decompressor)
    log(f"component engine : {engine}")
    log(f"decompressor     : {decompressor}")

    scanner = HierarchyScanner(blocks, engine, decompressor)
    try:
        result = build_hierarchy(top, scanner)
        mib_stats = annotate_mib(result)
    finally:
        scanner.close()

    plain_count = sum(1 for b in blocks if b.path.name.lower().endswith(".def"))
    gzip_count = sum(1 for b in blocks if b.path.name.lower().endswith(".def.gz"))
    component_scanned = [b for b in blocks if b.components is not None]
    component_seconds = sum(b.component_seconds for b in component_scanned)
    total_seconds = time.perf_counter() - total_started

    result["chipCanvasImport"] = {
        "formatVersion": 7,
        "generator": "hier_def_to_chipcanvas_fast_v1_9.py",
        "generatedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "topDesign": top.design,
        "scanDirectory": str(root),
        "parsedDefCount": len(blocks),
        "plainDefCount": plain_count,
        "gzipDefCount": gzip_count,
        "componentEngine": engine,
        "gzipDecompressor": decompressor,
        "headerScanSeconds": round(header_seconds, 4),
        "componentScanSeconds": round(component_seconds, 4),
        "totalSeconds": round(total_seconds, 4),
        "reachableDefCount": len(component_scanned),
        "mibGroupCount": mib_stats["mibGroupCount"],
        "mibInstanceCount": mib_stats["mibInstanceCount"],
        "hierarchyPathEncoding": "JSON array of instance-name segments; '/' inside an instance name is preserved",
        "optimization": (
            "header-only first pass; hierarchy-only streaming component scan; "
            "standard-cell components filtered before Python parsing"
        ),
        "coordinateConvention": (
            "DEF COMPONENT placement x/y = oriented placement-bbox lower-left; "
            "ChipCanvas x/y uses the same convention"
        ),
        "orientationFixVersion": "1.9-sibling-mib",
    }

    write_json(args.output, result, args.pretty)

    if args.block_json_dir:
        for b in blocks:
            name = re.sub(r"[^A-Za-z0-9_.-]+", "_", b.design) + ".json"
            write_json(args.block_json_dir / name, make_node(b), args.pretty)

    stats = {
        "topDesign": top.design,
        "allDefCount": len(blocks),
        "reachableDefCount": len(component_scanned),
        "mibGroupCount": mib_stats["mibGroupCount"],
        "mibInstanceCount": mib_stats["mibInstanceCount"],
        "plainDefCount": plain_count,
        "gzipDefCount": gzip_count,
        "engine": engine,
        "decompressor": decompressor,
        "headerScanSeconds": round(header_seconds, 4),
        "componentScanSeconds": round(component_seconds, 4),
        "totalSeconds": round(total_seconds, 4),
        "reachable": [
            {
                "design": b.design,
                "sourceDef": b.relpath,
                "matchedHierarchyComponents": len(b.components or []),
                "componentScanSeconds": round(b.component_seconds, 4),
            }
            for b in component_scanned
        ],
    }

    if args.stats_json:
        write_json(args.stats_json, stats, True)

    if args.missing_report:
        warn(
            "--missing-report is ignored in fast mode. "
            "No file is written, avoiding huge standard-cell reports."
        )

    print("")
    print("============================================================")
    print(" ChipCanvas FAST DEF import")
    print("============================================================")
    print(f" Top DESIGN          : {top.design}")
    print(f" All DEF headers     : {len(blocks)}")
    print(f" Reachable DEF scans : {len(component_scanned)}")
    print(f" MIB groups / insts  : {mib_stats['mibGroupCount']} / {mib_stats['mibInstanceCount']}")
    print(f" Input               : .def={plain_count}, .def.gz={gzip_count}")
    print(f" Engine              : {engine}")
    print(f" Decompressor        : {decompressor}")
    print(f" Header scan         : {header_seconds:.2f} sec")
    print(f" Component scans     : {component_seconds:.2f} sec")
    print(f" Total               : {total_seconds:.2f} sec")
    print(f" Output              : {args.output}")
    print("============================================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
