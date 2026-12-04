# NOTE: despite .csh extension this file intentionally contains POSIX sh syntax.
# Invoke with: sh make_chipcanvas_hier_json.csh ...
#!/bin/sh
# ChipCanvas FAST hierarchical DEF import v1.9
# .def / .def.gz, orientation-safe, sibling-scoped MIB metadata
#
# fc_shell:
# sh /path/make_chipcanvas_hier_json.sh <DEF_DIR> <TOP_DESIGN> <OUTPUT_JSON>

if [ "$#" -lt 2 ]; then
  echo "Usage: $0 <DEF_DIR> <TOP_DESIGN> [OUTPUT_JSON]"
  exit 2
fi

DEF_DIR=$1
TOP_DESIGN=$2
if [ "$#" -ge 3 ]; then
  OUT_JSON=$3
else
  OUT_JSON="${TOP_DESIGN}_chipcanvas.json"
fi

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PYTHON_SCRIPT="$SCRIPT_DIR/hier_def_to_chipcanvas_fast_v1_9.py"

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is not available."
  exit 1
fi

OUT_DIR=$(dirname -- "$OUT_JSON")
[ -d "$OUT_DIR" ] || mkdir -p "$OUT_DIR" || exit 1

echo "------------------------------------------------------------"
echo "ChipCanvas FAST DEF import v1.9"
echo "DEF directory : $DEF_DIR"
echo "Top DESIGN    : $TOP_DESIGN"
echo "Output JSON   : $OUT_JSON"
echo "MIB inference : repeated same master under same parent"
echo "------------------------------------------------------------"

python3 "$PYTHON_SCRIPT" \
  "$DEF_DIR" \
  --top "$TOP_DESIGN" \
  -o "$OUT_JSON" \
  --engine auto \
  --decompressor auto

RC=$?
if [ "$RC" -ne 0 ]; then
  echo "ERROR: conversion failed (rc=$RC)"
  exit "$RC"
fi

echo "Completed: $OUT_JSON"
exit 0
