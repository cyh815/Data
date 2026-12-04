# RUNBOOK — Internal fc_shell / Linux

## Recommended file layout

```text
/user/cyh815/AI/chipcanvas/
├─ ChipCanvas_AI_v1.5_ARLO_MIB_VersionSafe.html
├─ hier_def_to_chipcanvas_fast_v1_9.py
└─ make_chipcanvas_hier_json.sh
```

## fc_shell invocation

```tcl
fc_shell> sh /user/cyh815/AI/chipcanvas/make_chipcanvas_hier_json.sh \
/user/nvlpchf1/NVLPCH_C0/SOURCE_CODES/FFN/post_netlist/.def \
pch \
/user/cyh815/AI/chipcanvas/JSON/NVLPCH_chipcanvas.json
```

사용자가 `.csh` 이름을 유지하고 싶으면 package의 compatibility copy를 사용할 수 있지만,
내용은 POSIX sh이며 반드시:

```tcl
sh make_chipcanvas_hier_json.csh ...
```

형태로 실행한다.

## Direct Python

```bash
python3 hier_def_to_chipcanvas_fast_v1_9.py \
  /path/to/DEF_DIR \
  --top TOP_DESIGN \
  -o output.json \
  --engine auto \
  --decompressor auto
```

Optional:
```text
--block-json-dir
--pretty
--stats-json
--missing-report   # backward-compatible no-op
```

## Disk-space issue history

과거 script에서 unknown COMPONENT master를 모두 `missing`으로 모아
`*_missing_child_defs.txt`를 기록하면서 standard cell 수백만 개가 들어가
`OSError: [Errno 28] No space left on device`가 발생했다.

현재 fast flow 원칙:
- authoritative missing-child report를 만들지 않는다.
- wrapper는 combined JSON만 생성한다.
- block JSON/stats/pretty를 기본 off.

## Performance note

`zgrep`도 `.gz`를 sequential decompression 해야 하므로 magic random access는 아니다.
속도 개선 핵심은:
- early close
- reachable hierarchy only
- awk-side filtering
- pigz availability
이다.
