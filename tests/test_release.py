import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))


def project_field(key):
    # tomllib(Python 3.11부터)으로 읽지 않는다 — publish workflow가 3.10에서도 테스트를 돌린다
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    table = re.search(r"^\[project\][ \t]*\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    found = table and re.search(rf"""^{key}\s*=\s*["']([^"']+)["']""", table.group(1), re.M)
    assert found, f"pyproject.toml의 [project]에서 {key} 값을 읽지 못했다 — 이 테스트의 읽는 법을 고친다"
    return found.group(1)


def test_server_json_versions_follow_pyproject():
    version = project_field("version")
    assert SERVER["version"] == version, "server.json의 version을 pyproject.toml 버전과 같게 올린다"
    assert [p["version"] for p in SERVER["packages"]] == [version], "server.json packages의 version도 같게 올린다"


def test_readme_version_pins_follow_pyproject():
    # README.md의 버전 고정 예시(uvx cysuml@<버전>, JSON args)는 그 판의 PyPI 페이지에 그대로 실려, 올린 뒤에는 고칠 수 없다.
    # README.ko.md는 PyPI에 실리지 않지만, 버전을 올릴 때 옛 번호로 남지 않게 함께 본다
    for name in ("README.md", "README.ko.md"):
        pins = re.findall(r"\bcysuml@([0-9][0-9A-Za-z.+-]*[0-9A-Za-z]|[0-9])", (ROOT / name).read_text(encoding="utf-8"))
        assert pins, f"{name}에서 cysuml@<버전> 예시를 찾지 못했다 — 예시를 뺐으면 이 테스트도 고친다"
        assert set(pins) == {project_field("version")}, f"{name}의 cysuml@ 예시를 pyproject.toml 버전과 같게 올린다: {pins}"


def test_server_json_names_the_pypi_package():
    assert [(p["registryType"], p["identifier"]) for p in SERVER["packages"]] == [("pypi", project_field("name"))]


def test_server_json_description_fits_the_registry_limit():
    # server.json 스키마(2025-12-11)의 description 최대 길이 — 여기서 못 잡으면 태그를 단 뒤 build job의 레지스트리 검사에서야 걸린다
    assert len(SERVER["description"]) <= 100


def test_readme_carries_the_registry_name():
    # 레지스트리는 올리는 버전의 PyPI README에서 이 줄을 찾는다. 서버 이름 바로 뒤는 이름에 못 쓰는 글자나 주석 닫기여야 한다
    pattern = rf"mcp-name: {re.escape(SERVER['name'])}(?:(?![A-Za-z0-9._/-])|(?=--!?>))"
    assert re.search(pattern, (ROOT / "README.md").read_text(encoding="utf-8")), \
        f"README.md에 mcp-name: {SERVER['name']} 줄이 있어야 MCP 레지스트리에 올릴 수 있다"


def workflow_uv_commands(name):
    """줄 맨 앞(한 줄짜리 run: 값이나 run: | 블록의 줄)에 오는 uv build·uv run 명령을 모은다. 줄 끝 주석은 떼고 견준다.
    이 꼴로 모으지 못한 uv·uvx 명령(다른 하위 명령, 다른 명령 뒤나 따옴표 안, uv와 build·run 사이에 옵션을 둔 것, 앞뒤 줄과 \\로 이은 것)이
    있으면 놓치지 않게 깨진다. 견주지 않는 uv version --short·uv lock --check(둘 다 읽기만 한다)와 단계 이름(name:)만 뺀다. 접는 블록 >로 나눈 명령은 첫 줄만 본다.
    줄 끝 주석 뒤는 보지 않는데, 따옴표 안이라도 공백 뒤 #부터는 주석으로 본다(한 줄짜리 run: 값은 YAML도 그렇게 읽는다)."""
    text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
    commands = sorted(re.findall(r"^[ \t]*(?:(?:-[ \t]+)?run:[ \t]+)?(uv (?:build|run)\b.*?)(?:[ \t]+#.*)?[ \t]*$", text, re.M))
    code = re.sub(r"(?m)^[ \t]*#.*$|[ \t]+#.*$|^[ \t]*(?:-[ \t]+)?name:.*$", "", text)
    code = re.sub(r"(?m)\buv (?:version --short|lock --check)(?=\)|[ \t]*$)", "", code)
    uv = r"\buvx?[ \t]+"
    joined = re.search(rf"\\[ \t]*\n[^\n]*{uv}", code) or any(c.endswith("\\") for c in commands)
    assert len(re.findall(uv, code)) == len(commands) and not joined, \
        f"{name}에 이 테스트가 모으지 못한 uv 명령이 있다 — 견줄 명령이면 읽는 법을, 견주지 않을 명령이면 빼는 목록(uv version --short·uv lock --check)을 고친다"
    return commands


def test_test_workflow_runs_the_same_uv_commands_as_publish():
    # PR CI와 태그를 단 뒤의 publish build job이 같은 uv 명령으로 빌드·테스트해야 한다 — 한쪽만 고치면 여기서 깨진다(setup-uv 설정·env·단계 옵션(if·continue-on-error 등)·단계 순서는 견주지 않는다)
    publish = workflow_uv_commands("publish.yml")
    assert sum("pytest" in c for c in publish) == 2, "publish.yml에서 테스트 명령 둘을 찾지 못했다 — 이 테스트의 읽는 법을 고친다"
    assert workflow_uv_commands("test.yml") == publish, "test.yml과 publish.yml의 uv build·uv run 명령을 같게 맞춘다"
