# 이 레포에서 워크트리를 지울 때 함께 지워도 되는 것으로 치는 무시 대상의 판정. 실행하지 않고 scripts/ignored-check.sh 가
# source 한다. 레포마다 따로 쓰는 파일이다(SKILL.md "이 스킬을 고칠 때") — 어느 레포에나 있는 자리(.DS_Store·최상위
# .idea·하네스 설정·/issue 의 기록 파일·빈 디렉터리)는 ignored-check.sh 가 판정하므로 여기 적지 않는다.
#
# repo_regenerable <슬래시를 뗀 워크트리 기준 상대경로> 가 참이면 지워도 되는 것으로 친다. 이 파일에서 쓸 수 있는 것은
# ignored-check.sh 의 plain_file·plain_dir(링크가 아닌 일반 파일·디렉터리)·ide_local_only(.idea 안에 사람이 남기려고
# 만드는 것이 없다)와 임시 파일 "$probe" 다. 아무것도 지우지 않고 출력도 내지 않는다.
#
# 여기서 참으로 치는 것은 /issue 3단계 게이트(uv sync·uv run pytest)와 IDE 가 만드는 자리(다시 만들 수 있다)뿐이다:
#   - 어느 깊이든, 안에 *.pyc 파일만 든 __pycache__ 디렉터리(파이썬이 모듈을 불러올 때 만든다 — scratchpad/ 바로 아래도
#     그렇다. 사람이 거기 둔 도우미 스크립트를 돌려도 생기는 바이트코드 캐시라 ignored-check.sh 의 scratchpad 규칙이 말하는
#     "사람이 남긴 것"이 아니다). 바이트코드를 쓰다 끊긴 임시 파일 <이름>.pyc.<숫자> 도 *.pyc 와 같이 친다 — 파이썬
#     import 와 pytest 의 단언 재작성은 임시 이름으로 다 쓴 뒤 *.pyc 로 옮기는데, 그 사이에 프로세스가 죽으면 그대로
#     남는다(SIGKILL 로 끊어 실측 — CPython 3.10 은 <모듈>.cpython-310.pyc.4429462048 꼴, 3.14 는 같은 꼴에 cpython-314,
#     pytest 9.2.0 은 <모듈>.cpython-310-pytest-9.2.0.pyc.53332 꼴). 그 밖의 것이 하나라도 들었으면 사람이 본다
#   - 최상위 .venv·.pytest_cache 디렉터리(uv sync·uv run pytest 가 만든다)
#   - 최상위 *.iml 파일(워크트리를 JetBrains IDE 로 열면 생긴다 — IDE 가 다시 만든다)
# 그 밖은 사람이 본다 — 그림 출력 폴더 diagrams/, 편집기 설정 .vscode/, __pycache__ 밖의 *.pyc 같은 것이다. 최상위
# build/·dist/ 도 사람이 본다 — 패키지를 빌드하면 생기지만 /issue 게이트가 만드는 자리가 아니고, .gitignore 에 걸려
# 사람이 둔 스크립트·메모가 추적 밖에 숨을 수 있다(이전 리뷰에서 나온 기준이다). .ruff_cache 와 *.egg-info 도 사람이
# 본다 — ruff 는 게이트에 없고, *.egg-info 는 빌드 백엔드에 따라 생기지 않는다. 게이트가 늘 만든다고 실측한 자리만 이
# 목록에 더한다.
# 이름만으로 넘기지 않는다. 같은 이름이 다른 자리에 있으면 사람이 만든 것일 수 있다 — 깊은 곳의 .venv·.pytest_cache
# (.gitignore 가 어느 깊이든 무시한다), 최상위가 아닌 *.iml(이전 리뷰에서 실측).

# *.pyc 밖의 것은 링크가 아닌 파일이고 이름이 <이름>.pyc.<숫자> 일 때만 넘긴다 — 숫자는 범위(0-9) 대신 하나씩
# 적는다(lib.sh branch_unsafe 와 같은 까닭). 하위 디렉터리가 있으면 그것만으로 사람이 보므로 바로 아래만 훑는다.
only_pyc() {
  local f n
  find "$1" -mindepth 1 -maxdepth 1 \( ! -type f -o ! -name '*.pyc' \) -print0 > "$probe" 2>/dev/null || return 1
  while IFS= read -r -d '' f; do
    plain_file "$f" || return 1
    n=${f##*/}
    case "$n" in
      *.pyc. | *.pyc.*[!0123456789]*) return 1 ;;
      ?*.pyc.*) ;;
      *) return 1 ;;
    esac
  done < "$probe"
  return 0
}

repo_regenerable() {
  local q=$1
  if [ "${q##*/}" = __pycache__ ]; then
    plain_dir "$q" && only_pyc "$q"
    return
  fi
  # 아래는 최상위만 — case 의 * 는 / 도 넘으므로 / 가 든 자리를 먼저 뺀다.
  case "$q" in
    */*) return 1 ;;
    .venv | .pytest_cache)
      plain_dir "$q"
      return
      ;;
    *.iml)
      plain_file "$q"
      return
      ;;
  esac
  return 1
}
