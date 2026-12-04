"""README.md와 README.ko.md의 그림을 docs/images/에 다시 그린다. 실행: uv run python scripts/readme_images.py

- README.md의 JSON 예시 가운데 file_name이 있는 것은 README.md에서 읽어, 그 예시가 든 절의 "The tool is `draw_…`" 도구로 그린다.
- 두 README에서 비교 그림 아래의 불합격 그림(FAILING)은 docs/images/의 입력 파일(<이름>.cysuml.json)로 다시 그린다.
- 예시는 검사에 합격해야 하고, 불합격 그림은 불합격해야 한다. 어긋나면 docs/images/를 그대로 두고 실패로 끝낸다.
- 불합격 그림 check-fails는 비교 그림의 cysUML 입력(vs-auto-layout.cysuml.json)에서 Category를 Order와 Payment 사이로 옮겨,
  Order→Payment 선이 Category 밑에 가려지게 한 것이다. Product→Category 선에는 꺾는 점을 하나 두어 Product 밑으로 내려왔다가
  Category로 꺾이게 한다. 곧은 선이면 OrderLine을 지나고, Category를 더 내리면 Order→Payment의 다중도 1..*가 Category에 겹쳐,
  어느 쪽이든 불합격이 두 건이 된다.

두 README 맨 위의 비교 그림(vs-auto-layout)은 이 스크립트가 아니라 scripts/compare_images.py로 그린다. PlantUML·Mermaid가
있어야 그릴 수 있어, 버전을 올릴 때 이 스크립트를 돌려도 다시 그려지지 않는다.

두 README는 그림을 main의 절대 주소로 가리키고, 앞으로 낼 PyPI 판도 그 주소를 본다. 그림 파일 이름(불합격 그림 이름과 README.md
예시의 file_name)을 바꾸거나 지우면 이미 낸 판의 그림이 깨지므로 바꾸지 않는다. 같은 까닭으로 0.2.1~0.4.0 판의 README가 맨 위에
보이던 전후 그림 OLD(이름마다 .png와 .cysuml.json, 여덟 파일)도 지우지 않는다. 그 판의 글이 지금 그림을 설명하므로 다시 그리지도
않는다. bench/run_bench.py도 fixed.cysuml.json을 문제로 읽는데, 자리를 지우고 읽으므로 검사 합격은 필요 없다. cysUML이 그
파일을 읽을 수 있는지는 tests/test_bench.py가 본다.
"""
import json
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

import anyio
from mcp import Client

from cysuml import server
from cysuml.report import Report

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
IMAGES = ROOT / "docs" / "images"
FAILING = ["check-fails"]
OLD = ["first-try", "fixed", "first-try-ko", "fixed-ko"]


def readme_examples() -> list[tuple[str, dict]]:
    """README.md의 (도구, 예시) 목록."""
    found = []
    for section in re.split(r"^##+ ", README.read_text(encoding="utf-8"), flags=re.M)[1:]:
        for block in re.findall(r"```json\n(.*?)```", section, re.S):
            try:
                example = json.loads(block)
            except ValueError as e:
                raise SystemExit(f"README.md '{section.splitlines()[0]}' 절의 JSON 예시를 읽지 못했다: {e}")
            if "file_name" not in example:
                continue
            tool = re.search(r"The tool is `(draw_\w+)`", section)
            if tool is None:
                raise SystemExit(f"README.md '{section.splitlines()[0]}' 절에 \"The tool is `draw_…`\" 문장이 없어 "
                                 f"예시 {example['file_name']}을 그릴 도구를 모른다")
            found.append((tool.group(1), example))
    return found


def failing() -> list[tuple[str, dict]]:
    """불합격 그림의 (도구, 입력) 목록 — 저장된 입력 파일에서 도구 이름을 떼어 낸다."""
    found = []
    for name in FAILING:
        try:
            record = json.loads((IMAGES / f"{name}.cysuml.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise SystemExit(f"docs/images/{name}.cysuml.json을 읽지 못했다: {e}")
        if record.get("file_name") != name or "tool" not in record:
            raise SystemExit(f"docs/images/{name}.cysuml.json에 tool이 없거나 file_name이 {name}이 아니다")
        found.append((record.pop("tool"), record))
    return found


def main() -> None:
    jobs = [*readme_examples(), *failing()]
    # 한 폴더에 그리므로 겹치면 뒤 그림이 앞 그림을 덮는다. macOS 기본 파일 시스템은 대소문자도 유니코드 정규화(NFC·NFD)도 가리지
    # 않아, 둘을 맞춘 뒤 견준다
    names = [unicodedata.normalize("NFC", args["file_name"]).casefold() for _, args in jobs]
    if len(set(names)) < len(names):
        raise SystemExit(f"README.md 예시와 불합격 그림의 file_name이 겹친다: {sorted({n for n in names if names.count(n) > 1})}")
    old = set(names) & {n.casefold() for n in OLD}
    if old:
        raise SystemExit(f"README.md 예시나 불합격 그림이 옛 그림 파일을 덮어쓴다: {sorted(old)}")

    async def go(drawn: Path) -> list[str]:
        # 멈출 일은 모아 두었다가 클라이언트를 닫은 뒤 알린다 — 그 안에서 멈추면 anyio가 예외 묶음으로 감싸 메시지가 묻힌다
        problems = []
        async with Client(server.mcp) as c:
            for tool, args in jobs:
                name = args["file_name"]
                try:
                    result = await c.call_tool(tool, {**args, "out_dir": str(drawn)})
                except Exception as e:  # 도구가 오류 결과가 아니라 예외를 내도(인자 검증 등) 모아 두었다가 알린다
                    problems.append(f"{name}: {type(e).__name__}: {e}")
                    continue
                if result.is_error:
                    problems.append(f"{name}: {result.content[0].text}")
                    continue
                verdict = result.content[0].text.splitlines()[0]
                print(f"{name}: {verdict}")
                passed = verdict.startswith(Report.PASSED)  # 그림마다 다른 합격 문구가 모두 이것으로 시작한다
                if name not in FAILING and not passed:
                    problems.append(f"{name}: README.md 예시가 검사에 불합격했다")
                elif name in FAILING and passed:
                    problems.append(f"{name}: 불합격 그림이 README 설명과 다르게 합격했다")
        return problems

    with tempfile.TemporaryDirectory() as tmp:
        problems = anyio.run(go, Path(tmp))
        if problems:
            raise SystemExit("\n".join([*problems, "docs/images/는 그대로 두었다"]))
        for f in Path(tmp).iterdir():
            shutil.copyfile(f, IMAGES / f.name)


if __name__ == "__main__":
    main()
