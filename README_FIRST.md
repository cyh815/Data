# ChipCanvas AI — Codex Handoff

이 폴더는 ChatGPT 대화에서 개발해 온 **ChipCanvas AI**를 Codex에서 바로 이어서 개발할 수 있도록 만든 handoff package입니다.

## 가장 먼저 볼 파일

1. `docs/CODEX_START_PROMPT.md`  
   Codex 새 작업 세션에 그대로 붙여 넣을 시작 프롬프트입니다.
2. `docs/PROJECT_HANDOFF.md`  
   프로젝트 목적, 지금까지의 결정, 현재 구현 상태, 알려진 제약을 정리했습니다.
3. `docs/ARCHITECTURE_AND_SCHEMA.md`  
   DEF → JSON → HTML Viewer 데이터 흐름과 JSON schema/convention입니다.
4. `docs/ROADMAP_NEXT.md`  
   다음 개발 우선순위입니다. 가장 우선순위가 높은 항목은 **Partition Connection Viewer**입니다.
5. `tests/run_smoke_tests.py`  
   third-party package 없이 실행하는 회귀 테스트입니다.

## 현재 Source of Truth

- Viewer: `src/ChipCanvas_AI_v1.5_ARLO_MIB_VersionSafe.html`
- DEF parser: `src/hier_def_to_chipcanvas_fast_v1_9.py`
- fc_shell wrapper: `src/make_chipcanvas_hier_json.sh`

이전 버전보다 위 세 파일을 우선합니다.

## 빠른 테스트

```bash
python3 tests/run_smoke_tests.py
```

## 사내 fc_shell 사용 예

```tcl
fc_shell> sh /user/cyh815/AI/chipcanvas/make_chipcanvas_hier_json.sh \
/user/nvlpchf1/NVLPCH_C0/SOURCE_CODES/FFN/post_netlist/.def \
pch \
/user/cyh815/AI/chipcanvas/JSON/NVLPCH_chipcanvas.json
```

사내 정책 때문에 standalone csh 실행이 kill되는 사례가 있어 **fc_shell에서 `sh`로 wrapper를 호출하는 방식**을 사용했습니다.

## 매우 중요한 유지 원칙

- 브라우저에서 단독 실행 가능한 standalone HTML을 유지할 것.
- 사내망을 고려해 외부 CDN/npm/pip dependency를 기본 요구사항으로 만들지 말 것.
- 대형 `.def/.def.gz`를 Python으로 전체 materialize하지 말 것.
- Hierarchy instance name에는 `/`가 포함될 수 있으므로 path를 문자열 split으로 해석하지 말 것.
- MIB는 동일 master가 **같은 parent 아래 반복 instantiation**되는 경우를 기본 heuristic으로 삼을 것.
- DEF placement와 viewer orientation coordinate convention을 변경할 때는 실제 FC/ICC2 결과로 회귀 검증할 것.
- 새 기능을 추가할 때 `ARLO_v5.4_original.json`과 synthetic DEF fixture를 regression input으로 사용할 것.
