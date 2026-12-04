# TEST CHECKLIST

## A. Parser

- [ ] `python3 -m py_compile src/hier_def_to_chipcanvas_fast_v1_9.py`
- [ ] `.def` input
- [ ] `.def.gz` input
- [ ] mixed input
- [ ] top DESIGN by DESIGN name
- [ ] top DESIGN by filename stem fallback
- [ ] non-zero DIEAREA origin
- [ ] rectilinear DIEAREA
- [ ] N/S/FN/FS/W/E/FE/FW
- [ ] FIXED / PLACED / COVER
- [ ] HALO
- [ ] repeated same-parent master -> MIB
- [ ] same master different parent -> distinct MIB groups
- [ ] instanceName containing `/`
- [ ] no giant missing-child report
- [ ] compact JSON default

## B. Viewer

- [ ] load latest parser JSON
- [ ] load legacy ARLO JSON
- [ ] no JS exception
- [ ] hierarchy tree count reasonable
- [ ] depth +/- keeps current view
- [ ] pan/zoom preserved
- [ ] R180/MX/MY/R90/R270/MYR90/MXR90 render
- [ ] legacy polygon local offset normalized only when span matches width/height
- [ ] MIB badge/group count
- [ ] local/effective orientation inspector
- [ ] polygon edit preserves Manhattan
- [ ] Reset Geometry exact restore
- [ ] Save JSON -> reopen
- [ ] Save HTML -> reopen
- [ ] DEF export smoke test

## C. Version Manager

- [ ] Save Snapshot
- [ ] Rename
- [ ] Duplicate
- [ ] Baseline
- [ ] Compare
- [ ] moved/resized/orientation/shape diff
- [ ] Lock prevents delete
- [ ] Delete Unlocked preserves locked
- [ ] Version Pack Export/Import
- [ ] Auto checkpoint before Open JSON
- [ ] Open JSON merges existing versions

## D. Future Connection Viewer

- [ ] selected partition connections only
- [ ] same-master MIB instances distinguished
- [ ] top PIN endpoint
- [ ] bus aggregation
- [ ] large standard-cell-only nets filtered
