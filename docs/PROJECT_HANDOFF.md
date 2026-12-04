# PROJECT HANDOFF — ChipCanvas AI

## 1. 프로젝트 개요

**ChipCanvas AI — 백지에서 PnR까지, AI 기반 Interactive Floorplanning Platform**

Semiconductor Physical Design에서 floorplan 정보를 PnR tool DB에만 가두지 않고,
portable JSON + standalone HTML로 옮겨서 다음을 가능하게 하는 프로젝트다.

- PnR tool 없이 hierarchical floorplan 확인
- full-chip ↔ partition navigation
- partition shape/placement/orientation inspection
- Manhattan polygon editing
- initial/paper floorplanning
- physical planning
- version history
- 협업 공유
- 향후 AI 분석 및 connectivity visualization

대표 사용 환경은 Synopsys FC/ICC2 계열 hierarchical PnR flow이며,
사내망/제한된 Linux 환경에서 별도 설치를 최소화하는 것이 중요하다.

---

## 2. 현재 최신 버전

### Viewer
`ChipCanvas_AI_v1.5_ARLO_MIB_VersionSafe.html`

### DEF converter
`hier_def_to_chipcanvas_fast_v1_9.py`

### Wrapper
`make_chipcanvas_hier_json.sh`

### 실제 regression input
`ARLO_v5.4_original.json`

---

## 3. 개발 역사에서 중요한 결정

### 3.1 HTML은 standalone 유지

브라우저에서 파일을 직접 열 수 있는 단일 HTML 구조를 기본으로 한다.
사내망에서 CDN/npm이 막힐 수 있으므로 외부 dependency를 기본 요구사항으로 두지 않는다.

현재 외부 URL 형태로 보이는 것은 local AI endpoint:
`http://127.0.0.1:8787/api/chipcanvas-ai`
정도이며, viewer 자체 기본 동작은 local JSON/HTML 중심이다.

### 3.2 Geometry는 실제 polygon을 보존

과거 rectangle proxy 방식 대신 실제 `points/shapes` Manhattan polygon을 편집한다.

원칙:
- vertex drag 후에도 orthogonal edge 유지
- invalid Manhattan commit 방지
- Alt+drag polygon translation
- Reset Geometry는 load-time geometry로 exact restore
- hierarchy depth 변경 시 fitView 금지

### 3.3 DEF coordinate/orientation

초기 converter에서 orientation을 적용하면서 x/y를 width/height로 한 번 보정하고,
Viewer에서 placementMatrix가 다시 orientation transform을 적용해 double translation 문제가 있었다.

현재 project convention:
- DEF component placement로부터 얻은 x/y를 JSON의 oriented bbox lower-left로 사용
- Python에서 orientation별 추가 translation 금지
- Viewer에서 orientation matrix만 적용

이 결정은 `tests/fixture_def`의 8 orientation test로 회귀 검증한다.

실제 FC/ICC2와 불일치가 발견되면 LEF ORIGIN / DEF placement semantics를 다시 확인하고,
converter와 Viewer를 동시에 수정해야 한다. 한쪽만 바꾸면 안 된다.

### 3.4 Legacy polygon origin

실제 ARLO JSON에서 다음 유형이 발견됐다.

예:
- declared height: 4611.072
- polygon Y: 9.728 ~ 4620.8
- span은 정확히 4611.072이지만 local origin이 9.728 offset

R0에서는 눈에 띄지 않지만 MX/R180 같은 transform에서 위치가 밀릴 수 있다.

Viewer v1.5는:
- polygon union bbox span == width/height
- bbox min != (0,0)
인 경우에만 local polygon origin을 normalize한다.

의도적인 inset shape(span < width/height)는 변경하지 않는다.

### 3.5 Instance path

DEF instance name 자체에 `/`가 들어갈 수 있다.

잘못된 방식:
```js
path.split("/")
```

현재 방식:
```json
"hierarchyPath": ["TOP", "u_cluster/mib0"]
```

각 segment를 배열로 유지한다.

### 3.6 MIB

MIB를 전역 repeated `cellName`으로 정의하면 TXRX 같은 leaf가 잘못 MIB로 묶인다.

현재 heuristic:
**같은 parent 아래 같은 master/cellName이 2개 이상 반복될 때 MIB**

새 converter는 metadata를 JSON에 명시한다.
legacy JSON은 Viewer가 sibling repetition을 추론한다.

각 MIB instance:
- 독립 x/y
- 독립 orientation
- 독립 placement status
- shared master/source metadata

### 3.7 Version history

초기에는 JS memory + Save JSON/HTML에 포함되는 snapshot 수준이었다.

현재 지원:
- Save Snapshot
- name/note/tag
- Baseline
- Compare
- Rename
- Duplicate
- individual Export
- Lock / Unlock
- Delete Unlocked
- Version Pack Export / Import
- Auto-checkpoint before opening another JSON
- Open JSON 시 history merge

Version data는 portable JSON/HTML 안에 보존하는 철학이다.
browser localStorage 하나만 source of truth로 쓰지 않는다.

---

## 4. 현재 구현 기능

Viewer:
- Open JSON
- Save JSON
- Save HTML
- hierarchy tree
- zoom / pan
- hierarchy depth +/-
- selected-node inspector
- placement/orientation rendering
- Manhattan polygon editing
- Reset Geometry
- ports/pins 표시
- ESD / OVL / CDMM 관련 planning UI
- DEF export
- MIB metadata/fallback inference
- Local orientation / Effective orientation 표시
- Version Manager
- optional local AI interface

Converter:
- recursive `.def`, `.DEF`, `.def.gz`, `.DEF.GZ`
- PASS1: DESIGN / UNITS / DIEAREA header streaming
- PASS2: reachable hierarchy COMPONENTS
- awk filter path
- auto decompressor: pigz → gzip → Python fallback
- standard-cell COMPONENT를 early discard
- normalized local DIEAREA
- placement status/orientation/HALO
- hierarchyPath
- sibling-scoped MIB metadata
- optional pretty/stats/block JSON CLI
- fast mode missing-report는 no-op

Wrapper:
- combined JSON 하나만 생성하는 minimal output
- fc_shell에서 `sh wrapper ...` 방식
- disk usage를 최소화

---

## 5. Fast parser 성능 설계

대형 `.def.gz`를 Python `read()` 후 regex하지 않는다.

PASS1:
- 각 DEF를 streaming
- DESIGN / UNITS / DIEAREA까지만 읽고 early close

PASS2:
- top에서 reachable한 DEF만 COMPONENTS scan
- known child DESIGN master set을 awk에 전달
- hierarchy master가 아닌 standard cell/macro는 Python으로 전달하지 않음
- `.gz`는 pigz가 있으면 parallel decompression, 없으면 gzip, 최종 Python fallback

중요:
gzip은 본질적으로 sequential이므로 reachable DEF의 COMPONENTS가 파일 뒤쪽까지 있으면
decompression I/O는 남는다.

미구현 최적화 후보:
- path + size + mtime 기반 extraction cache

---

## 6. 실제 ARLO regression에서 확인한 사항

`ARLO_v5.4_original.json`은 최신 parser metadata가 없는 legacy JSON이다.

이 파일을 통해 다음 compatibility를 검증했다.
- MIB metadata 없음 → Viewer sibling heuristic
- hierarchyPath 없음 → Viewer가 안전하게 path segments 생성
- points만 존재 → Viewer shapes fallback
- non-zero local polygon origin → conditional normalization

대표 반복:
- gmesh 아래 `par_compute_tile` 다수
- crossing tile / tile variants 반복
- pcie complex 반복
- 내부 PMAx4 / TXRX 등 반복

전역 cellName count를 MIB 판단에 사용하면 leaf 반복을 오인식할 수 있으므로 금지.

---

## 7. 현재 가장 중요한 미구현 기능

### Partition Connection Viewer

현재 `pins`에는 name/direction/x/y가 있으나
**어떤 net이 어떤 partition endpoint를 연결하는지**가 없다.

권장 1차 source:
**Top DEF `NETS`**

Verilog를 필수화하지 않는다.

이유:
- DEF COMPONENTS / NETS / PINS가 동일 physical namespace에 있음
- physical partition instance matching이 간단
- PnR viewer의 목적과 맞음

2차 optional Verilog:
- driver/load
- logical bus
- logical hierarchy enrichment

3차 SDC:
- clock domain
- async/exclusive
- clock-only connectivity

---

## 8. 향후 장기 방향

- Connection overlay
- routing-channel awareness
- SRAM connectivity-aware placement
- port-aware macro placement
- floorplan DRC / overlap / containment checks
- version-to-version visual diff 강화
- DEF PINS/BLOCKAGES/REGIONS overlay
- AI co-designer:
  - "이 partition을 줄일 수 있는가?"
  - "channel이 부족한 곳은?"
  - "SRAM 배치 개선안?"
  - "MIB 반복 구조에서 공통 수정 적용?"
- optional cache / index for huge DEF projects
