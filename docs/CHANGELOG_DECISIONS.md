# CHANGELOG / DECISION LOG

## v1.2 — Persistent Versions
- version history를 JSON/HTML에 embed
- Open JSON 시 version merge
- localStorage-only 방식 사용하지 않음

## v1.3 / converter v1.6 — Orientation Fix
- Python orientation-dependent x/y width-height 보정 제거
- Viewer/DEF export coordinate convention 통일
- 8-way orientation test

## v1.5.1 / v1.7 — Fast + fc_shell safety
- large DEF streaming
- missing report no-op
- minimal output wrapper
- `fc_shell> sh wrapper ...` 사용

## v1.4 / parser v1.8 — MIB metadata
- explicit MIB metadata
- hierarchyPath array
- advanced version manager 초기 확장

## Viewer v1.5 / parser v1.9 — ARLO Legacy/MIB Safe
- actual ARLO regression
- sibling-scoped MIB heuristic
- global repeated leaf MIB 오인식 방지
- legacy polygon local-origin normalization
- Lock/Unlock
- Version Pack Export/Import
- Auto checkpoint
- fc_shell-safe wrapper

## Next
- Top DEF NETS 기반 Partition Connection Viewer
