# Codex 시작 프롬프트 — ChipCanvas AI

당신은 기존 프로젝트 **ChipCanvas AI**를 이어서 개발한다.

먼저 이 repository/package 전체를 읽고, 특히 다음 파일을 source of truth로 사용하라.

- `src/ChipCanvas_AI_v1.5_ARLO_MIB_VersionSafe.html`
- `src/hier_def_to_chipcanvas_fast_v1_9.py`
- `src/make_chipcanvas_hier_json.sh`
- `docs/PROJECT_HANDOFF.md`
- `docs/ARCHITECTURE_AND_SCHEMA.md`
- `docs/ROADMAP_NEXT.md`
- `tests/run_smoke_tests.py`
- `samples/ARLO_v5.4_original.json`

## 프로젝트 목표

ChipCanvas AI는 semiconductor Physical Design/P&R에서 사용하는 hierarchical floorplan을
PnR tool 없이 브라우저에서 확인/수정/공유하기 위한 standalone platform이다.

핵심 방향:
1. `.def/.def.gz` → 빠른 streaming parser → canonical JSON
2. JSON → standalone HTML viewer/editor
3. Full-chip ↔ partition hierarchy navigation
4. Manhattan polygon editing / placement / orientation
5. repeated MIB instance handling
6. physical planning (ESD/OVL/CDMM 등)
7. portable version history
8. 장기적으로 AI co-designer와 connectivity visualization까지 확장

## 현재 구현 상태

Viewer:
- hierarchy view
- zoom/pan
- depth control
- Manhattan polygon editing
- orientation transform
- MIB 표시
- legacy JSON compatibility
- legacy local polygon origin normalization
- JSON/HTML save
- DEF export
- advanced version manager:
  Save Snapshot / Rename / Duplicate / Baseline / Compare / Lock / Unlock /
  Export individual version / Version Pack Export-Import /
  Auto-checkpoint before Open JSON

Parser:
- `.def` / `.def.gz`
- recursive scan
- PASS1 header streaming: DESIGN/UNITS/DIEAREA
- PASS2 reachable hierarchy COMPONENTS only
- awk fast path
- pigz/gzip/python decompression fallback
- standard-cell master를 Python까지 전달하지 않는 filtering
- orientation-safe coordinate convention
- hierarchyPath array
- sibling-scoped MIB annotation
- minimal-output fc_shell wrapper

## 절대 깨뜨리지 말아야 할 동작

1. Hierarchy depth +/- 시 fitView를 자동 호출하지 않는다.
2. zoom/pan/current center를 유지한다.
3. polygon은 rectangle proxy가 아니라 실제 Manhattan vertices를 유지한다.
4. Reset Geometry는 load-time exact geometry로 되돌린다.
5. instance name에 `/`가 포함되어도 하나의 segment로 유지한다.
6. 같은 MIB master의 각 instance는 x/y/orientation을 독립적으로 가진다.
7. Version history는 JSON/HTML에 portable하게 저장하며 localStorage에만 의존하지 않는다.
8. `.def.gz`는 sequential decompression 비용 때문에 불필요한 full read를 하지 않는다.
9. fast mode의 missing-child report는 authoritative하지 않으므로 대형 standard-cell 목록을 만들지 않는다.

## Coordinate / Orientation convention

현재 프로젝트 convention:
- JSON node `x/y` = oriented placement bounding-box lower-left
- `orientation`은 별도 field
- Python converter에서 orientation 때문에 width/height를 다시 빼거나 더하지 않는다.
- Viewer `placementMatrix()`가 geometry를 R0/R180/MX/MY/R90/R270/MYR90/MXR90로 transform한다.
- legacy polygon의 local bbox min이 (0,0)이 아니더라도 polygon bbox span이 declared width/height와
  정확히 일치하는 경우 load 시 local origin만 normalize한다.
- 이 convention을 변경하려면 synthetic 8-orientation fixture와 실제 ARLO regression을 모두 통과시켜라.

DEF mapping:
- N -> R0
- S -> R180
- FN -> MY
- FS -> MX
- W -> R90
- E -> R270
- FE -> MYR90
- FW -> MXR90

## MIB convention

새 parser:
- 같은 parent 아래 같은 `cellName/DESIGN master`가 2개 이상 반복되면 MIB group으로 annotation.
- 각 instance의 placement/orientation은 독립.
- group metadata:
  `isMib`, `master`, `groupId`, `instanceCount`, `instanceOrdinal`,
  `sharedSourceDef`, `scope`.

Viewer:
- explicit `mib` metadata가 있으면 우선 사용.
- legacy JSON에는 metadata가 없으므로 sibling repeated master를 fallback heuristic으로 추론.
- global cellName count만으로 MIB를 정의하지 말 것. TXRX 같은 leaf가 전역에서 반복되는 경우 오인식한다.

## 다음 개발 최우선 과제

**Partition Connection Viewer**

현재 JSON은 pin name/direction/x/y는 있으나 `net -> endpoints`가 없다.
1차 구현은 Verilog를 필수화하지 말고 Top DEF의 `NETS`에서 physical connectivity를 추출하라.

권장 구조:
```json
{
  "nets": [
    {
      "name": "net_A",
      "use": "SIGNAL",
      "endpoints": [
        {"nodeId":"...", "hierarchyPath":["..."], "instance":"...", "pin":"...", "direction":"OUTPUT"},
        {"nodeId":"...", "hierarchyPath":["..."], "instance":"...", "pin":"...", "direction":"INPUT"}
      ]
    }
  ],
  "partitionConnections": [
    {
      "sourceId":"...",
      "targetId":"...",
      "netCount":37,
      "bitCount":1248,
      "nets":["..."]
    }
  ]
}
```

중요:
- 수백만 NETS를 모두 JSON에 넣지 말 것.
- 먼저 hierarchy partition instance set을 알고 있으므로,
  NETS streaming 중 partition endpoint가 있는 net만 보존한다.
- partition endpoint >=2: partition-to-partition
- partition endpoint 1 + top PIN: partition-to-IO
- standard-cell-only net: discard
- Viewer 기본 모드는 individual net spaghetti가 아니라 aggregate partition connection.
- 선택 partition만 connection highlight하는 기능을 우선한다.
- Verilog는 2차 optional enrichment로 사용:
  driver/load, bus width, logical hierarchy를 보강.
- SDC는 3차로 clock-domain/async view에 사용할 수 있다.

## 작업 방식

수정을 시작하기 전에:
1. `python3 tests/run_smoke_tests.py` 실행
2. source를 읽고 현재 구현과 문서가 일치하는지 확인
3. 변경 범위를 설명
4. 구현
5. smoke test 재실행
6. 새로운 regression test 추가
7. 변경 파일과 changelog 갱신

큰 리팩터링보다 현재 standalone architecture를 유지하는 incremental patch를 우선한다.
사내망/FC 환경을 깨는 dependency 추가는 피한다.

사용자에게 결과를 전달할 때는:
- 무엇을 수정했는지
- 기존 기능 중 무엇을 보존했는지
- 실제 테스트 결과
- 사내 fc_shell 실행 명령
을 함께 제공한다.
