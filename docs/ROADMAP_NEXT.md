# ROADMAP — Next Development

## P0. Partition Connection Viewer

가장 최근 논의된 다음 기능이며 우선순위 1.

### 목표
Floorplan에서 partition 간 연결 강도와 개별 net을 확인한다.

### 입력
1차: Top DEF `NETS`
2차 optional: Verilog
3차 optional: SDC

### Parser 작업
- PASS3 또는 별도 connectivity scan 추가
- Top/relevant DEF의 `NETS ... END NETS` streaming parser
- component statement처럼 net statement를 `;` 단위로 안전하게 accumulate
- hierarchy partition instance set을 먼저 만든다.
- endpoint에 partition instance가 없는 standard-cell-only net은 discard
- top PIN endpoint도 보존
- `SPECIALNETS`는 기본 exclude 또는 별도 power mode

### 저장 정책
JSON 폭증 방지:
- 모든 standard cell net 저장 금지
- partition endpoint 포함 net만 저장
- aggregate `partitionConnections`를 미리 생성
- full individual net list는 옵션으로 줄 수 있음

### Viewer
기본:
- CONNECTION toggle
- selected partition scope
- aggregate edge
- edge thickness = bitCount/netCount
- peer partition list

고급:
- individual nets
- bus grouping
- clock-only
- top IO connection
- filter by netCount / bitCount

### 완료 기준
- synthetic fixture NETS에서 tile0↔tile1 edge 정확히 1개
- MIB instance를 master가 아닌 instance/path로 구분
- connection overlay를 꺼도 기존 viewer rendering 영향 없음
- large JSON에서 UI freeze를 유발하지 않음

---

## P1. Version Manager 강화

현재 이미:
- snapshot
- baseline
- compare
- lock
- pack import/export
- auto checkpoint

다음 후보:
- timeline view
- version parent/branch relationship
- diff only navigation (Next/Previous changed partition)
- change summary CSV
- compare overlay legend
- selected subtree-only snapshot
- release tag / immutable release

---

## P1. Geometry/Validation

- parent containment check
- sibling overlap detector
- Manhattan self-intersection validation
- MIB geometry consistency report
- effective bbox inspector
- normalized legacy origin report UI
- orientation roundtrip DEF import/export test 강화

---

## P2. DEF overlay

아직 명시적으로 강화할 가치가 있는 항목:
- PINS geometry
- BLOCKAGES
- REGIONS
- GROUPS
- ROW / TRACK optional
- selected route/channel planning overlays

대용량 문제 때문에 기본 load와 optional overlay load를 분리하는 방안을 고려.

---

## P2. SRAM / Macro planning

기존 요구사항:
- SRAM R0 기준, flip 가능
- overlap 금지
- boundary-first
- center logic area 확보
- design port를 막지 않음
- grouping priority:
  1. similar instance name
  2. SRAM connectivity
  3. port connection
  4. logic connection

Connection Viewer가 구현되면 SRAM placement scoring에 connectivity를 활용할 수 있다.

---

## P3. AI Co-designer

Standalone viewer와 AI를 느슨하게 결합.

가능한 기능:
- floorplan issue summary
- partition shrink candidate
- channel risk
- repeated MIB common edit recommendation
- SRAM grouping/placement recommendation
- version diff explanation

원칙:
AI가 geometry를 바로 overwrite하지 말고,
`proposal -> preview -> user apply` 형태를 우선.

---

## P3. Performance

- path/mtime/size 기반 DEF scan cache
- parsed header cache
- hierarchy extraction cache
- optional connectivity cache
- huge JSON lazy rendering
- spatial index for hit testing
