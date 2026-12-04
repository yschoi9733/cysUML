"""README.md의 예시 그림을 docs/images/에 다시 그린다. 실행: uv run python scripts/readme_images.py

- README.md의 JSON 예시 가운데 file_name이 있는 것은 README.md에서 읽어, 그 예시가 든 절의 "The tool is `draw_…`" 도구로 그린다.
- 예시는 검사에 합격해야 한다. 어긋나면 docs/images/를 그대로 두고 실패로 끝낸다.

두 README 맨 위의 비교 그림(vs-auto-layout)은 이 스크립트가 아니라 scripts/compare_images.py로 그린다. PlantUML·Mermaid가
있어야 그릴 수 있어, 버전을 올릴 때 이 스크립트를 돌려도 다시 그려지지 않는다.

두 README는 그림을 main의 절대 주소로 가리키고, 앞으로 낼 PyPI 판도 그 주소를 본다. README.md 예시의 file_name을 바꾸거나
지우면 이미 낸 판의 그림이 깨지므로 바꾸지 않는다. 0.2.1~0.4.0 판의 README가 보여 주던 전후 그림 OLD(이름마다 .png와
.cysuml.json, 여덟 파일. -ko 둘은 0.3.1까지 README.md의 한국어 절에, 0.4.0에서는 README.ko.md에 있었다)도 지금 README에서는
뺐지만 지우지 않는다. .png는 그 판의 README가 같은 주소로 보여 주고, .cysuml.json은
그 판의 개발 절이 그림을 그린 입력 파일로 경로를 적었다(first-try.cysuml.json 등). 그 판의 글이 지금 그림을 설명하므로 다시
그리지도 않는다. bench/run_bench.py도 fixed.cysuml.json을 문제로 읽는데, 자리를 지우고 읽으므로 검사 합격은 필요 없다. cysUML이
그 파일을 읽을 수 있는지는 tests/test_bench.py가 본다.
"""
import json
import re
import shutil
import tempfile
from pathlib import Path

import anyio
from mcp import Client

from cysuml import server
from cysuml.report import Report

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
IMAGES = ROOT / "docs" / "images"
OLD = ["first-try", "fixed", "first-try-ko", "fixed-ko"]
COMPARE = "vs-auto-layout"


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


def saved_name(file_name: str) -> str:
    """서버가 그 file_name으로 쓸 파일 이름(확장자 앞까지)을 대소문자 없이 견줄 꼴로."""
    return (server._file_name(file_name)[0] or file_name).casefold()


def main() -> None:
    jobs = readme_examples()
    # 한 폴더에 그리므로 겹치면 뒤 그림이 앞 그림을 덮는다. 서버가 실제로 쓰는 이름(앞뒤 공백과 끝의 .png·.cysuml.json을 떼고
    # NFC로 맞춘 것)으로 견주고, macOS 기본 파일 시스템은 대소문자를 가리지 않아 대소문자도 맞춘다. 못 쓰는 이름은 그릴 때 오류로 알린다
    names = [saved_name(args["file_name"]) for _, args in jobs]
    if len(set(names)) < len(names):
        raise SystemExit(f"README.md 예시의 file_name이 겹친다: {sorted({n for n in names if names.count(n) > 1})}")
    # 옛 그림(OLD)과 scripts/compare_images.py가 그린 비교 그림(COMPARE로 시작하는 파일)은 이 스크립트가 덮어쓰면 안 된다
    old = {saved_name(o) for o in OLD}
    taken = sorted(n for n in names if n in old or n.startswith(COMPARE))
    if taken:
        raise SystemExit(f"README.md 예시가 옛 그림이나 비교 그림 파일을 덮어쓴다: {taken}")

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
                if not passed:
                    problems.append(f"{name}: README.md 예시가 검사에 불합격했다")
        return problems

    with tempfile.TemporaryDirectory() as tmp:
        problems = anyio.run(go, Path(tmp))
        if problems:
            raise SystemExit("\n".join([*problems, "docs/images/는 그대로 두었다"]))
        for f in Path(tmp).iterdir():
            shutil.copyfile(f, IMAGES / f.name)


if __name__ == "__main__":
    main()
