"""도구가 AI에게 건네는 글은 영어다 — 돌려주는 글(검사 결과·알림·입력 오류·서버 오류, #102)과 도구 설명·인자 설명·서버 안내문(#103).
영어 이름만 쓴 입력이면 돌려주는 글에 한글이 하나도 없어야 한다 — 불합격 종류마다 그 종류를 내는 입력을 하나씩 두고 결과 글 전체를
본다. 옮기다 빠뜨린 문구를 잡으려는 것이다."""
import ast
import re
from pathlib import Path

import anyio
import pytest
from mcp import Client

import test_sequencecheck as SCT
from cysuml import boxcheck as K
from cysuml import boxdiagram as B
from cysuml import classdiagram as C
from cysuml import packagediagram as P
from cysuml import sequencecheck as SC
from cysuml import sequencediagram as S
from cysuml import server, statediagram, usecasediagram
from cysuml.parsing import InputError

HANGUL = re.compile(r"[ᄀ-ᇿ㄰-㆏가-힣]")
TILDE = re.compile(r"\S*[~～〜∼]\S*")


def no_hangul(text):
    found = HANGUL.findall(text)
    assert not found, text


def box(name, left, top, **more):
    return {"name": name, "left": left, "top": top, **more}


def el(kind, name, left, top, **more):
    return {"kind": kind, "name": name, "left": left, "top": top, **more}


def inside(parent, kind, name, left, top, **more):
    return el(kind, name, left, top, **{"in": parent}, **more)


def rel(kind, source, target, **more):
    return {"kind": kind, "from": source, "to": target, **more}


def classes(boxes, relations=()):
    return K.check(C.render({"classes": list(boxes), "relations": list(relations)}))


def packages(elements, relations=()):
    return K.check(P.render({"elements": list(elements), "relations": list(relations)}))


def middle_only(monkeypatch):
    """선 글자를 가운데에만 둔다(test_classcheck의 같은 도우미) — 겹친 글자를 내려고 쓴다."""
    monkeypatch.setattr(B, "slide_spots", lambda points, lines: iter(()))
    monkeypatch.setattr(B, "on_spots", lambda points, lines: iter(()))


SERVER_NODE = [el("node", "Server", 0, 0), inside("Server", "component", "Api", 20, 52),
               inside("Server", "component", "Db", 130, 52)]

BOX_CASES = {  # 불합격 종류 → 그 종류를 내는 그림(영어 이름만). 입력은 그 종류를 보는 테스트의 것을 옮겼다
    "box_overlap": lambda m: classes([box("A", 0, 0), box("B", 50, 0)]),
    "inner_off_area": lambda m: packages([el("package", "P", 0, 0), inside("P", "class", "C", 10, 44)]),
    "line_through_box": lambda m: packages([el("class", "A", 0, 0), el("class", "B", 400, 0), el("package", "P", 200, -10)],
                                           [rel("association", "A", "B", navigable="none")]),
    "line_through_name": lambda m: packages([el("package", "P", 0, 0), inside("P", "class", "C", 20, 44),
                                             el("class", "X", -60, -150)], [rel("dependency", "C", "X")]),
    "line_along_container": lambda m: packages([*SERVER_NODE, el("class", "T", -33, -200)],
                                               [rel("dependency", "Api", "T", via=[[65, 11], [12, 11], [12, -100]])]),
    "line_along_own_box": lambda m: classes([box("A", 0, 0), box("B", 300, 0)],
                                            [rel("association", "A", "B", via=[[10, -2], [200, -2], [200, 24]])]),
    "head_near_own_box": lambda m: classes([box("A", 0, 0), box("B", 0, 58)], [rel("dependency", "A", "B")]),
    "head_under_own_box": lambda m: classes([box("A", 0, 0, width=300), box("B", 1105, -300)], [rel("aggregation", "A", "B")]),
    "line_overlap": lambda m: classes([box("A", 0, 0), box("B", 300, 0)],
                                      [rel("association", "A", "B", name="a"), rel("dependency", "A", "B", name="b")]),
    "line_through_head": lambda m: classes([box("A", 0, 0), box("B", 400, 0), box("C", 200, -200), box("D", 200, 30)],
                                           [rel("association", "A", "B"), rel("generalization", "C", "D")]),
    "head_overlap": lambda m: classes([box("P", 200, 0), box("A", 0, 200), box("B", 200, 200)],
                                      [rel("generalization", "A", "P", via=[[45, 120], [230, 120]]),
                                       rel("realization", "B", "P")]),
    "line_through_text": lambda m: classes([box("A", 0, 0), box("B", 300, 0), box("C", 225, -200), box("D", 225, 200)],
                                           [rel("association", "A", "B", to_multiplicity="0..* {ordered, unique}"),
                                            rel("dependency", "C", "D")]),
    "text_on_box": lambda m: classes([box("A", 0, 0), box("B", 300, 0), box("C", 95, -40, width=190, height=59),
                                      box("D", 95, 29, width=190)], [rel("association", "A", "B", name="has")]),
    "text_overlap": lambda m: (middle_only(m), classes(
        [box("A", 0, 0), box("B", 300, 0)], [rel("association", "A", "B", name="a"), rel("dependency", "A", "B", name="b"),
                                             rel("association", "B", "A", name="c")]))[1],
}


def test_every_box_kind_has_a_case():
    assert tuple(BOX_CASES) == K.KINDS


@pytest.mark.parametrize("kind", K.KINDS)
def test_each_box_kind_says_its_failure_in_english(monkeypatch, kind):
    r = BOX_CASES[kind](monkeypatch)
    assert kind in [f.kind for f in r.failures], r.summary()
    assert r.summary().startswith(f"Failed — ")
    no_hangul(r.summary())


def test_box_notices_and_the_pass_line_are_english():
    crossed = classes([box("A", 0, 0), box("B", 300, 0), box("C", 150, -150), box("D", 150, 150)],
                      [rel("association", "A", "B"), rel("association", "C", "D")])
    assert crossed.passed and crossed.crossings and "Notice — line crossings: 1. To reduce crossings" in crossed.summary()
    no_hangul(crossed.summary())
    noticed = classes([box("Shape", 0, 0, kind="class"), box("Circle", 300, 0)], [rel("realization", "Circle", "Shape")])
    assert noticed.notices and "Notice — notation rules: 1" in noticed.summary()
    no_hangul(noticed.summary())
    far = classes([box("A", 0, 0), box("B", 100_000, 0)])
    assert far.png_size is None and "too large to render as PNG" in far.summary()
    no_hangul(far.summary())


@pytest.fixture(scope="module")
def english_base():
    return S.render({**SCT.BASE, "notes": ["Pay by card only"]}).layout


@pytest.fixture(scope="module")
def looped():
    return S.render(SCT.LOOPED).layout


@pytest.mark.parametrize("kind", SC.KINDS)
def test_each_sequence_kind_says_its_failure_in_english(english_base, looped, kind):
    assert not HANGUL.search(str(SCT.LOOPED))  # 자기 호출 그림도 영어 이름만 쓴다
    found = SC.find(SCT.CASES[kind](looped if kind in SCT.LOOPED_KINDS else english_base))
    assert kind in [f.kind for f in found], [f.problem for f in found]
    for f in found:
        no_hangul(f"{f.problem} {f.hint}")


def test_sequence_report_lines_are_english(english_base):
    r = SC.Report(SC.find(SCT.CASES["text_overlap"](english_base)), (300, 400), None, 2)
    assert r.summary().startswith("Failed — ") and "cysUML layout bug" in r.summary()
    no_hangul(r.summary())
    no_hangul(SC.Report((), (300, 400), (600, 800), 2).summary())


@pytest.mark.parametrize("parse, data", [
    (C.parse, {"classes": [{"name": "A", "left": "x", "top": 0, "color": "red"}, {"left": 0, "top": 0}],
               "relations": [rel("generalization", "A", "Z", to_multiplicity="1"), rel("realization", "A", "A")]}),
    (C.parse, {"classes": [box("A", 0, 0), box("A", 100, 0, kind="struct")], "relations": {"kind": "association"}}),
    (P.parse, {"elements": [el("package", "P", 0, 0, **{"in": "P"}), el("class", "C", 10, 10, **{"in": "Q"}),
                            el("class", "D", 1e9, 0, stereotype="«entity»")],
               "relations": [rel("dependency", "C", "C"), rel("association", "D", "C", navigable="sideways", via=[[1]])]}),
    (P.parse, {"elements": [el("package", "P", 0, 0), el("package", "Q", 200, 0)],
               "relations": [rel("generalization", "P", "Q")]}),
    (usecasediagram.parse, {"elements": [el("system", "Shop", 0, 0, id="s"), inside("s", "actor", "Buyer", 20, 60),
                                         inside("s", "use_case", "Order", 100, 60), inside("s", "use_case", "Pay", 100, 160)],
                            "relations": [rel("association", "Order", "Pay"), rel("generalization", "Buyer", "Order"),
                                          rel("association", "Buyer", "s"), rel("dependency", "Buyer", "Order", stereotype="include")]}),
    (statediagram.parse, {"elements": [el("initial", None, 0, 0, id="i"), el("final", None, 200, 0, id="f"),
                                       el("state", "Idle", 0, 100)],
                          "relations": [{"from": "Idle", "to": "i"}, {"from": "f", "to": "Idle"}]}),
    (S.parse, {"participants": [{"name": "U", "kind": "actor"}, {"name": "A"}, {"name": "A"}],
               "messages": [{"from": "U", "to": "U", "name": "think"}, {"from": "A", "to": "Z"}, {"from": "A", "to": "A", "kind": "reply"}],
               "frames": [{"kind": "alt", "branches": [{"condition": "[ok]", "first": 0, "last": 0}]},
                          {"kind": "loop", "first": 2, "last": 1, "name": "x"}],
               "notes": [""]}),
])
def test_input_errors_are_english(parse, data):
    data = {k: [{kk: vv for kk, vv in v.items() if vv is not None} if isinstance(v, dict) else v for v in vs]
            if isinstance(vs, list) else vs for k, vs in data.items()}
    with pytest.raises(InputError) as e:
        parse(data)
    assert e.value.problems
    for p in e.value.problems:
        no_hangul(p)


def test_server_results_and_errors_are_english(tmp_path):
    async def go():
        async with Client(server.mcp) as c:
            return [await c.call_tool(name, args) for name, args in [
                ("draw_class_diagram", {"file_name": "ok", "out_dir": str(tmp_path), "classes": [box("A", 0, 0), box("B", 50, 0)]}),
                ("draw_class_diagram", {"file_name": ".bad", "out_dir": str(tmp_path), "classes": [box("A", "x", 0)]}),
                ("draw_class_diagram", {"file_name": "far", "out_dir": str(tmp_path),
                                        "classes": [box("A", 0, 0), box("B", 100_000, 0)]}),
                ("draw_package_diagram", {"file_name": "pk", "out_dir": str(tmp_path / "file.txt" / "sub"),
                                          "elements": [el("package", "P", 0, 0)]}),
                ("draw_sequence_diagram", {"file_name": "seq", "out_dir": str(tmp_path),
                                           "participants": [{"name": "A"}, {"name": "B"}],
                                           "messages": [{"from": "A", "to": "B", "name": "go()"}]}),
            ]]
    (tmp_path / "file.txt").write_text("")
    results = anyio.run(go)
    heads = [r.content[0].text.splitlines()[0] for r in results]
    assert [h.split(" — ")[0] for h in heads] == ["Failed", "Input error", "Too large", "Could not save the diagram", "Passed"]
    for r in results:
        no_hangul(r.content[0].text)


def test_instructions_tool_descriptions_and_argument_descriptions_are_english():
    async def go():
        async with Client(server.mcp) as c:
            return c.instructions, (await c.list_tools()).tools
    instructions, tools = anyio.run(go)
    assert tools
    for text in (instructions, *(t.model_dump_json() for t in tools)):  # 이름·도구 설명·입력 스키마(인자 설명)를 통째로 본다
        no_hangul(text)


def test_english_text_uses_no_tilde():
    """영어에서 ~는 '약'이라는 뜻이라 범위는 en dash로, 어림수는 about으로 쓴다. 입력으로 내기 어려운 문구까지 보려고 소스의 문자열을
    본다(독스트링은 뺀다). 남은 것은 ~ 글자 자체를 가리키는 것뿐이다 — 가시성과 out_dir의 홈 폴더."""
    found = []
    for path in sorted(Path(server.__file__).parent.glob("*.py")):
        nodes = list(ast.walk(ast.parse(path.read_text(encoding="utf-8"))))
        docstrings = {id(n.value) for n in nodes if isinstance(n, ast.Expr)}
        found += [(path.name, word) for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)
                  and id(n) not in docstrings for word in TILDE.findall(n.value)]
    assert sorted(found) == [("classdiagram.py", "~"), ("guide.py", '"~"'),
                             ("server.py", "'~'"), ("server.py", "~"), ("server.py", "~")]


@pytest.mark.parametrize("kind", ["bar_on_participant", "bar_outside_frame", "frame_overlap", "message_in_ref"])
def test_ranges_are_written_low_to_high_with_an_en_dash(english_base, looped, kind):
    found = SC.find(SCT.CASES[kind](looped if kind in SCT.LOOPED_KINDS else english_base))
    ranges = [r for f in found for r in re.findall(r"(-?[\d.]+)–(-?[\d.]+)", f.problem)]
    assert ranges and all(float(a) < float(b) for a, b in ranges), [f.problem for f in found]
