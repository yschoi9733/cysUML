# 이 레포의 게이트가 만드는 자리를 판정하는 repo/ignored.sh 의 테스트. 실행하지 않고 tests/run.sh 가 source 한다 — 그 파일의
# run·check·has·hasnt·ok·bad·setup_fail 과, 이 레포 .gitignore 를 그대로 둔 시험용 워크트리 "$IG"("$R" 은 그 레포)를 쓴다.
# 레포마다 따로 쓰는 파일이다(SKILL.md "이 스킬을 고칠 때"). 만든 것은 다 치워 "$IG" 를 CLEAN 으로 돌려준다.

# 게이트(uv sync·uv run pytest)와 JetBrains IDE 가 만드는 자리는 다시 만들 수 있다 — 어느 깊이든 __pycache__, 최상위
# .venv·.pytest_cache, 최상위 *.iml.
mkdir -p "$IG/__pycache__" "$IG/src/cysuml/__pycache__" "$IG/.venv/bin" "$IG/.pytest_cache/v/cache"
touch "$IG/__pycache__/conftest.cpython-312.pyc" "$IG/src/cysuml/__pycache__/draw.cpython-312.pyc" "$IG/.venv/bin/python" \
  "$IG/.pytest_cache/v/cache/nodeids" "$IG/cysUML.iml"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 게이트·JetBrains IDE 가 만드는 자리뿐" CLEAN
# .ruff_cache·*.egg-info 는 게이트가 늘 만든다고 실측한 자리가 아니다 — 최상위·src/ 바로 아래여도 사람이 본다.
mkdir -p "$IG/.ruff_cache/0.1" "$IG/cysuml.egg-info" "$IG/src/cysuml.egg-info"
touch "$IG/.ruff_cache/0.1/r" "$IG/cysuml.egg-info/PKG-INFO" "$IG/src/cysuml.egg-info/PKG-INFO"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: .ruff_cache·egg-info" KEEP
has "ignored: .ruff_cache 줄" "keep .ruff_cache/"
has "ignored: 최상위 egg-info 줄" "keep cysuml.egg-info/"
has "ignored: src 아래 egg-info 줄" "keep src/cysuml.egg-info/"
rm -rf "$IG/.ruff_cache" "$IG/cysuml.egg-info" "$IG/src/cysuml.egg-info"
# __pycache__ 라도 *.pyc 밖의 것이 들었으면 사람이 본다 — 이름만 보고 넘기지 않는다.
printf 'memo\n' > "$IG/src/cysuml/__pycache__/notes.txt"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: pyc 밖의 것이 든 __pycache__" KEEP
has "ignored: 그 __pycache__ 줄" "keep src/cysuml/__pycache__/"
rm -f "$IG/src/cysuml/__pycache__/notes.txt"
# 바이트코드를 쓰다 끊긴 임시 파일(<이름>.pyc.<숫자>)은 다시 만들 수 있다 — import 와 pytest 를 SIGKILL 로 끊어 본 이름
# 꼴 그대로다.
: > "$IG/src/cysuml/__pycache__/draw.cpython-310.pyc.4429462048" || setup_fail "ignored 끊긴 import 임시 파일"
: > "$IG/__pycache__/test_canvas.cpython-310-pytest-9.2.0.pyc.53332" || setup_fail "ignored 끊긴 pytest 임시 파일"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 끊긴 바이트코드 임시 파일" CLEAN
rm -f "$IG/src/cysuml/__pycache__/draw.cpython-310.pyc.4429462048" "$IG/__pycache__/test_canvas.cpython-310-pytest-9.2.0.pyc.53332"
# 꼴이 비슷해도 .pyc. 뒤가 숫자만이 아니거나 비었거나, .pyc. 앞이 비었으면 사람이 본다.
for n in draw.cpython-310.pyc. draw.cpython-310.pyc.12a draw.cpython-310.pyc.tmp draw.cpython-310.pyc.1.2 .pyc.123 draw.pyc12; do
  : > "$IG/src/cysuml/__pycache__/$n" || setup_fail "ignored 임시 파일 꼴이 아닌 이름 $n"
  run "$R" "$S/ignored-check.sh" "$IG"
  check "ignored: 임시 파일 꼴이 아닌 이름($n)" KEEP
  has "ignored: 그 __pycache__ 줄($n)" "keep src/cysuml/__pycache__/"
  rm -f "$IG/src/cysuml/__pycache__/$n"
done
# *.pyc 이름이든 임시 파일 이름이든 링크·디렉터리면 사람이 본다.
for n in draw.cpython-312.pyc.123 link.cpython-312.pyc; do
  ln -s draw.cpython-312.pyc "$IG/src/cysuml/__pycache__/$n" || setup_fail "ignored 링크 $n"
  run "$R" "$S/ignored-check.sh" "$IG"
  check "ignored: __pycache__ 안의 링크($n)" KEEP
  rm -f "$IG/src/cysuml/__pycache__/$n"
done
mkdir "$IG/src/cysuml/__pycache__/draw.cpython-312.pyc.124" || setup_fail "ignored 임시 파일 이름 디렉터리"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 임시 파일 이름의 디렉터리" KEEP
rmdir "$IG/src/cysuml/__pycache__/draw.cpython-312.pyc.124"
# 안에 *.pyc 만 든 하위 디렉터리여도 사람이 본다.
mkdir "$IG/src/cysuml/__pycache__/sub" || setup_fail "ignored __pycache__ 하위 디렉터리"
: > "$IG/src/cysuml/__pycache__/sub/draw.cpython-312.pyc"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 하위 디렉터리가 든 __pycache__" KEEP
rm -rf "$IG/src/cysuml/__pycache__/sub"
# 최상위 build/·dist/ 는 게이트가 만드는 자리가 아니고, .gitignore 에 걸려 사람이 둔 스크립트가 숨을 수 있다 — 사람이
# 본다(이전 리뷰에서 나온 기준이다).
mkdir -p "$IG/build/lib" "$IG/dist"
touch "$IG/build/lib/deploy-helper.sh" "$IG/dist/cysuml-0.1.0.tar.gz"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 최상위 build·dist" KEEP
has "ignored: 최상위 build 줄" "keep build/"
has "ignored: 최상위 dist 줄" "keep dist/"
hasnt "ignored: .venv 는 목록에 없다" "keep .venv/"
hasnt "ignored: __pycache__ 는 목록에 없다" "keep src/cysuml/__pycache__/"
rm -rf "$IG/build" "$IG/dist"
# 사람이 만든 무시 대상은 다른 곳에 없을 수 있다 — remove 가 묻지 않고 지우므로 사람이 본다. 최상위 그림 출력
# 폴더가 그렇다.
mkdir -p "$IG/diagrams"
touch "$IG/diagrams/class.png"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 그림 출력 폴더" KEEP
has "ignored: 그림 출력 폴더 줄" "keep diagrams/"
rm -rf "$IG/diagrams"
# 그림 출력 폴더·빌드 산출물 폴더는 최상위만 무시한다 — 같은 이름의 소스 하위 패키지(src/cysuml/diagrams/ 등)가 조용히
# 커밋에서 빠지면 안 된다.
for want in diagrams build dist; do
  if git -C "$IG" -c core.excludesFile=/dev/null check-ignore -q --no-index -- "src/cysuml/$want/x.py"; then
    bad "ignored: 깊은 $want 는 무시하지 않는다" "src/cysuml/$want/ 가 무시된다 — .gitignore 의 $want 줄을 /$want/ 로 둔다"
  else ok; fi
done
# 이 레포의 다른 비밀 값 파일(.env 는 tests/run.sh 가 본다)과 편집기 설정, __pycache__ 밖의 *.pyc 도 사람이 본다.
printf 'OPENAI_API_KEY=y\n' > "$IG/.env.local"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: .env.local" KEEP
has "ignored: .env.local 줄" "keep .env.local"
rm -f "$IG/.env.local"
mkdir -p "$IG/.vscode"
printf '{}\n' > "$IG/.vscode/settings.json"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 편집기 설정" KEEP
has "ignored: 편집기 설정 줄" "keep .vscode/"
rm -rf "$IG/.vscode"
: > "$IG/src/legacy.pyc"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: __pycache__ 밖의 pyc" KEEP
has "ignored: __pycache__ 밖의 pyc 줄" "keep src/legacy.pyc"
rm -f "$IG/src/legacy.pyc"
# 이름만으로 넘기지 않는다 — .venv·.pytest_cache·.ruff_cache·*.egg-info·*.iml 은 어느 깊이든 무시된다. 게이트·IDE
# 가 만드는 최상위 자리가 아니면 사람이 본다.
mkdir -p "$IG/tools/.venv/bin" "$IG/tools/.pytest_cache" "$IG/tools/.ruff_cache" \
  "$IG/tools/x.egg-info" "$IG/src/cysuml/sub.egg-info" "$IG/lib"
touch "$IG/tools/.venv/bin/python" "$IG/tools/.pytest_cache/c" "$IG/tools/.ruff_cache/c" \
  "$IG/tools/x.egg-info/PKG-INFO" "$IG/src/cysuml/sub.egg-info/PKG-INFO" "$IG/lib/other.iml" "$IG/src/x.iml"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 엉뚱한 자리의 .venv·캐시·egg-info·iml" KEEP
has "ignored: 깊은 .venv 줄" "keep tools/.venv/"
has "ignored: 깊은 .pytest_cache 줄" "keep tools/.pytest_cache/"
has "ignored: 깊은 .ruff_cache 줄" "keep tools/.ruff_cache/"
has "ignored: 다른 폴더 아래 egg-info 줄" "keep tools/x.egg-info/"
has "ignored: src 보다 깊은 egg-info 줄" "keep src/cysuml/sub.egg-info/"
has "ignored: 하위 폴더 iml 줄" "keep lib/other.iml"
has "ignored: src 아래 iml 줄" "keep src/x.iml"
rm -rf "$IG/tools" "$IG/lib" "$IG/src/cysuml/sub.egg-info" "$IG/src/x.iml"
# 다시 만들 수 있는 이름(최상위 *.iml)이어도 링크면 사람이 본다 — 링크 대상은 일반 파일이라 -f 만으로는 못 가린다.
printf 'x\n' > "$T/iml-target"
ln -s "$T/iml-target" "$IG/link.iml"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 링크인 iml" KEEP
has "ignored: 링크인 iml 줄" "keep link.iml"
rm -f "$IG/link.iml" "$T/iml-target"
# 만든 것을 치운다.
rm -rf "$IG/__pycache__" "$IG/src/cysuml" "$IG/.venv" "$IG/.pytest_cache" "$IG/cysUML.iml"
REPO_TESTS_DONE=yes
