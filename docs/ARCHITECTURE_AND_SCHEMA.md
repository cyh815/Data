# ARCHITECTURE AND DATA SCHEMA

## 1. Data flow

```text
PnR DEF directory
  ├─ top.def(.gz)
  ├─ child_A.def(.gz)
  ├─ child_B.def(.gz)
  └─ ...
        │
        ▼
hier_def_to_chipcanvas_fast_v1_9.py
        │
        ├─ PASS1 headers
        ├─ DESIGN map
        ├─ reachable hierarchy scan
        ├─ COMPONENT placement/orientation
        └─ MIB annotation
        │
        ▼
ChipCanvas JSON
        │
        ▼
Standalone HTML Viewer
        ├─ hierarchy model
        ├─ placement matrices
        ├─ polygon rendering/edit
        ├─ MIB inference
        ├─ version manager
        └─ export
```

---

## 2. Canonical node

대표 구조:

```json
{
  "id": "stable-or-generated-id",
  "instanceName": "u_cluster/mib0",
  "cellName": "par_compute_tile",
  "x": 100.0,
  "y": 200.0,
  "width": 1000.0,
  "height": 800.0,
  "orientation": "MY",
  "points": [0,0,1000,0,1000,800,0,800],
  "shapes": [[0,0,1000,0,1000,800,0,800]],
  "children": [],
  "hierarchyPath": ["TOP", "u_cluster/mib0"],
  "sourceDef": "path/to/block.def.gz",
  "sourceDbuPerMicron": 4000,
  "sourceDieareaOriginUm": [15.04, 15.04],
  "sourceDieareaBboxUm": [15.04, 15.04, 1015.04, 815.04],
  "placementStatus": "FIXED",
  "haloUm": [1.0,1.0,1.0,1.0],
  "mib": {
    "isMib": true,
    "master": "par_compute_tile",
    "groupId": "mib_xxx",
    "instanceCount": 40,
    "instanceOrdinal": 3,
    "sharedSourceDef": "par_compute_tile.def.gz",
    "scope": "same-parent"
  }
}
```

Legacy JSON에서는 일부 field가 없을 수 있다.
Viewer load 단계가 compatibility layer 역할을 한다.

---

## 3. Orientation map

```text
DEF N  -> R0
DEF S  -> R180
DEF FN -> MY
DEF FS -> MX
DEF W  -> R90
DEF E  -> R270
DEF FE -> MYR90
DEF FW -> MXR90
```

Viewer orientation set:
- R0
- R180
- MX
- MY
- R90
- R270
- MYR90
- MXR90

---

## 4. Coordinate convention

### Parent normalization

각 DEF DIEAREA의 lower-left를 local `(0,0)` 기준으로 normalize한다.

Child placement:
```text
JSON x = DEF component X / parent_DBU - parent_DIEAREA_LLX
JSON y = DEF component Y / parent_DBU - parent_DIEAREA_LLY
```

현재 converter에서는 orientation에 따라 x/y에 width/height offset을 별도로 추가하지 않는다.

### Local polygon

Viewer `placementMatrix`는 local polygon을 node placement로 transform한다.
따라서 geometry frame은 가능한 한 `[0..width] x [0..height]` 기준이어야 한다.

Legacy normalization:
- polygon bbox span == declared width/height
- bbox min != 0
이면 polygon만 local origin으로 shift한다.

---

## 5. MIB model

MIB group identity는 현재:
```text
parent hierarchyPath + master/cellName
```
기반이다.

중요:
- master가 같아도 다른 parent면 다른 MIB group
- same parent 반복 master가 1개뿐이면 MIB 아님
- explicit metadata가 legacy heuristic보다 우선

---

## 6. Version model

Version entry 개념:

```json
{
  "id": "ver_...",
  "name": "RTL0.5 Initial",
  "note": "...",
  "tag": "baseline",
  "locked": true,
  "createdAt": "...",
  "sourceFile": "...",
  "nodeCount": 1166,
  "snapshot": {
    "...": "full portable ChipCanvas snapshot"
  }
}
```

Root/raw JSON 또는 embedded HTML에 version list가 함께 저장된다.

Compare target:
- Added
- Removed
- Moved
- Resized
- Orientation changed
- Shape changed
- Hierarchy changed
- Cell/master changed

---

## 7. Proposed connectivity schema — NOT YET IMPLEMENTED

```json
{
  "nets": [
    {
      "name": "net_001",
      "use": "SIGNAL",
      "bus": {
        "baseName": "BUS_A",
        "width": 256,
        "range": "[255:0]"
      },
      "endpoints": [
        {
          "nodeId": "node_A",
          "hierarchyPath": ["TOP","tile_0"],
          "instance": "tile_0",
          "pin": "out",
          "direction": "OUTPUT"
        },
        {
          "nodeId": "node_B",
          "hierarchyPath": ["TOP","tile_1"],
          "instance": "tile_1",
          "pin": "in",
          "direction": "INPUT"
        }
      ]
    }
  ],
  "partitionConnections": [
    {
      "sourceId": "node_A",
      "targetId": "node_B",
      "netCount": 37,
      "bitCount": 1248,
      "nets": ["net_001"]
    }
  ]
}
```

여기서 direction/source/target은 DEF만으로 불명확한 경우 undirected edge로 보관하고,
Verilog enrichment 후 directed edge로 승격하는 설계도 가능하다.
