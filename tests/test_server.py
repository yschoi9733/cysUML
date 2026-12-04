import base64
import importlib.util
import io
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

import anyio
import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from PIL import Image

from cysuml import (activitydiagram, boxcheck, boxdiagram, classcheck, classdiagram, componentdiagram,
                    deploymentdiagram, flowshapes, guide, packagediagram, sequencecheck, sequencediagram, server, shapes,
                    statediagram, usecasediagram)
from cysuml.canvas import SCALE
from cysuml.parsing import InputError
from cysuml.report import Finding, plural

ORDER = [{"name": "Order", "left": 0, "top": 0}, {"name": "Customer", "left": 200, "top": 0}]
PLACES = [{"kind": "association", "from": "Order", "to": "Customer", "name": "places"}]
CLASS = ("draw_class_diagram", {"file_name": "order", "classes": ORDER, "relations": PLACES})
README = Path(__file__).resolve().parent.parent / "README.md"
README_KO = README.with_name("README.ko.md")

PEOPLE = [{"name": "Customer", "kind": "actor"}, {"name": "Shop"}, {"name": "Payment"}]
TALKS = [{"from": "Customer", "to": "Shop", "name": "order()"},
         {"from": "Shop", "to": "Payment", "name": "pay(amount)"},
         {"from": "Payment", "to": "Shop", "kind": "reply", "name": "receipt"},
         {"from": "Shop", "to": "Customer", "kind": "reply"}]
CHECKS = [{"kind": "opt", "first": 1, "last": 2, "condition": "카드 결제"}]
SEQUENCE = ("draw_sequence_diagram", {"file_name": "checkout", "participants": PEOPLE, "messages": TALKS})


def run(target, *calls):
    """target(서버 객체나 stdio 실행 정보)에 붙어 안내문, 도구 목록과 calls((도구 이름, 인자))마다 결과를 받는다."""
    async def go():
        async with Client(target) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            return c.instructions, tools, [await c.call_tool(name, a) for name, a in calls]
    return anyio.run(go)


def draw(**args):
    return run(server.mcp, ("draw_class_diagram", args))[2][0]


def draw_seq(**args):
    return run(server.mcp, ("draw_sequence_diagram", args))[2][0]


def text(result):
    return result.content[0].text


def whole(tool):
    """MCP가 내놓는 도구 하나의 글 전체 — 도구 설명과 인자 설명. 입력 글은 인자 설명에 있으므로, 어떤 글이 "없다"거나 글 전체가 어떤
    규칙을 지키는지는 이것으로 본다."""
    return "\n".join([tool.description, *(p.get("description", "") for p in tool.input_schema["properties"].values())])


def arg(tool, key):
    return tool.input_schema["properties"][key]["description"]


def image(result):
    (block,) = [b for b in result.content if b.type == "image"]
    assert block.mime_type == "image/png"
    return Image.open(io.BytesIO(base64.b64decode(block.data)))


TOOLS = [  # 도구 → 필수 입력, 객체 목록 입력, 문자열 목록 입력. 도구를 더하면 줄을 더한다
    ("draw_class_diagram", ["file_name", "classes"], ("classes", "relations"), ()),
    ("draw_package_diagram", ["file_name", "elements"], ("elements", "relations"), ()),
    ("draw_component_diagram", ["file_name", "elements"], ("elements", "relations"), ()),
    ("draw_deployment_diagram", ["file_name", "elements"], ("elements", "relations"), ()),
    ("draw_use_case_diagram", ["file_name", "elements"], ("elements", "relations"), ()),
    ("draw_state_diagram", ["file_name", "elements"], ("elements", "relations"), ()),
    ("draw_activity_diagram", ["file_name", "elements"], ("elements", "relations"), ()),
    ("draw_sequence_diagram", ["file_name", "participants"], ("participants", "messages", "frames"), ("notes",)),
]
EXAMPLES = {  # README 예시 file_name → 도구. 예시를 더하면 줄을 더한다
    "order": "draw_class_diagram",
    "packages": "draw_package_diagram",
    "components": "draw_component_diagram",
    "billing": "draw_component_diagram",
    "deployment": "draw_deployment_diagram",
    "use-cases": "draw_use_case_diagram",
    "order-states": "draw_state_diagram",
    "order-flow": "draw_activity_diagram",
    "checkout": "draw_sequence_diagram",
}
PLACED_TOOLS = {  # AI가 배치하는 도구 → 그 도구 설명에 있어야 하는 배치 요령, 날 수 있는 불합격 종류, 그 도구 정의(Spec)
    "draw_class_diagram": (server.CLASS_TIPS, classcheck.KINDS, classdiagram.SPEC),
    "draw_package_diagram": (packagediagram.TIPS, boxcheck.KINDS, packagediagram.SPEC),
    "draw_component_diagram": (componentdiagram.TIPS, boxcheck.KINDS, componentdiagram.SPEC),
    "draw_deployment_diagram": (deploymentdiagram.TIPS, boxcheck.KINDS, deploymentdiagram.SPEC),
    "draw_use_case_diagram": (usecasediagram.TIPS, boxcheck.KINDS, usecasediagram.SPEC),
    "draw_state_diagram": (statediagram.TIPS, boxcheck.KINDS, statediagram.SPEC),
    "draw_activity_diagram": (activitydiagram.TIPS, activitydiagram.KINDS, activitydiagram.SPEC),
}

TRUNK_TOOLS = [n for n, (_, _, spec) in PLACED_TOOLS.items() if any(t.trunk for t in spec.relations.values())]
BOX_TOOLS = {  # 상자 그림 도구 → 그림 모듈, relations 인자 설명 첫 줄의 말, 선 글자 이름(요령 끝 항목), 혼자 그릴 요소 종류
    "draw_package_diagram": (packagediagram, "relations", "relation names and stereotypes", "class"),
    "draw_component_diagram": (componentdiagram, "relations", "relation names and stereotypes", "component"),
    "draw_deployment_diagram": (deploymentdiagram, "relations", "relation names and stereotypes", "node"),
    "draw_use_case_diagram": (usecasediagram, "relations", "relation names and stereotypes", "use_case"),
    "draw_state_diagram": (statediagram, "transitions", "transition text", "state"),
    "draw_activity_diagram": (activitydiagram, "flows", "flow text", "action"),
}
ACROSS = {"draw_component_diagram": "a package or node border",  # 안팎을 잇는 선의 글자 간격을 표기 절에 적은 도구 → 요령이 부르는 테두리
          "draw_deployment_diagram": "a node or package border"}
ARGS = {  # 도구 → 그림 입력 인자 설명(인자 이름 → 글). file_name·out_dir·scale은 모든 도구가 guide.COMMON_ARGS를 쓴다
    "draw_class_diagram": server.CLASS_ARGS,
    **{name: module.ARGS for name, (module, *_) in BOX_TOOLS.items()},
    "draw_sequence_diagram": server.SEQUENCE_ARGS,
}


def test_lists_every_tool_with_its_inputs():
    _, tools, _ = run(server.mcp)
    assert set(tools) == {name for name, *_ in TOOLS}
    for name, required, lists, strings in TOOLS:
        schema = tools[name].input_schema
        assert schema["required"] == required
        props = schema["properties"]
        assert set(props) == {"file_name", *lists, *strings, "out_dir", "scale"}
        for key in lists + strings:
            assert props[key]["type"] == "array"
            assert props[key]["items"] == {"type": "string" if key in strings else "object"}


def length(text_):
    """Claude Code가 세는 글 길이를 넉넉히 어림한 값 — 파이썬 len과 호환 정규화(NFKC)를 거친 길이 가운데 큰 값. 미리 싣는 도구 설명이
    len으로 4,094자인 자리에서 잘린 적이 있고, 그 앞의 말줄임표(…)를 NFKC처럼 점 셋으로 세면 4,096자가 된다(그렇게 센다는 것은
    추정이다)."""
    return max(len(text_), len(unicodedata.normalize("NFKC", text_)))


def test_length_counts_an_ellipsis_as_three_dots():
    assert length("…") == 3 and length("a…") == 4 and length("가나") == 2


def test_instructions_and_every_tool_description_fit_what_claude_code_loads_up_front():
    # 도구 검색 없이 도구를 미리 싣는 Claude Code는 서버 안내문과 도구 설명을 guide.MAX_DESCRIPTION자에서 자른다. 인자 설명은 자르지
    # 않으므로 입력 글은 인자 설명에 둔다(test_every_tool_reads_its_input_from_its_argument_descriptions)
    instructions, tools, _ = run(server.mcp)
    assert length(instructions) <= guide.MAX_DESCRIPTION, length(instructions)
    for name, tool in tools.items():
        assert length(tool.description) <= guide.MAX_DESCRIPTION, (name, length(tool.description))


CHECKED_ARG_LENGTH = 9000  # Claude Code가 도구 검색을 켜든 끄든 자르지 않는 것을 확인한 인자 설명 길이(실험용 MCP 서버로 잼)


def test_every_argument_description_stays_within_the_length_checked_not_to_be_cut():
    # 인자 설명이 이보다 길어지면 Claude Code가 자르지 않는지 다시 확인하고 이 값을 고친다
    _, tools, _ = run(server.mcp)
    for name, tool in tools.items():
        for key, prop in tool.input_schema["properties"].items():
            assert length(prop.get("description", "")) <= CHECKED_ARG_LENGTH, (name, key)


def test_every_tool_reads_its_input_from_its_argument_descriptions():
    # 도구 설명은 소개 바로 아래 문단에서 인자 설명을 가리키고 결과 절로 이어 간다. 그림 입력 인자 설명은 인자 이름으로 시작하는 첫
    # 줄부터 옮긴 글이고, file_name·out_dir·scale은 모든 도구가 같은 글이다
    _, tools, _ = run(server.mcp)
    assert set(ARGS) == set(tools)
    for name, tool in tools.items():
        _, note, rest = tool.description.split("\n\n", 2)
        assert note == guide.ARGS_NOTE and rest.startswith("Result\n"), name
        assert "\nInput\n" not in tool.description, name
        assert set(tool.input_schema["properties"]) == {*ARGS[name], *guide.COMMON_ARGS}, name
        for key, text_ in {**ARGS[name], **guide.COMMON_ARGS}.items():
            assert arg(tool, key) == text_, (name, key)
        for key, text_ in ARGS[name].items():
            assert text_.startswith(f"- {key}: "), (name, key)


def test_each_tool_carries_its_flow_and_tips_and_the_instructions_carry_the_flows_only():
    instructions, tools, _ = run(server.mcp)
    seq_tool = tools["draw_sequence_diagram"].description
    for name, (tips, kinds, spec) in PLACED_TOOLS.items():
        tool = tools[name].description
        assert guide.flow(spec, kinds) in tool and tips in tool
        # 표기 규칙 알림은 클래스끼리의 실체화에 알림을 내는 도구의 설명에만 적는다
        boxes = [{"name": n, "kind": "class", "left": 0, "top": 200 * i} for i, n in enumerate("AB")]
        data = {spec.list_field: boxes, "relations": [{"kind": "realization", "from": "A", "to": "B"}]}
        gives = "realization" in spec.relations and bool(boxdiagram.parse(spec, data).notices)
        assert bool(spec.rules.notice_guide(spec)) == gives and ("(notation rules)" in tool) == gives, name
        if name in TRUNK_TOOLS:  # 공유 줄기 안내가 든 관계 필드가 그 도구의 relations 인자 설명에 그대로 들어간다
            assert guide.relation_fields(spec) in arg(tools[name], "relations")
        assert server.SEQUENCE_FLOW not in tool and "repeat until the check passes" not in seq_tool
        assert tips not in instructions
        assert tips not in seq_tool
    assert server.SEQUENCE_FLOW in seq_tool
    for part in (guide.flow(), server.SEQUENCE_FLOW, *tools):
        assert part in instructions
    assert "kinds of failure (" not in instructions  # 불합격 목록은 도구 설명에만 둔다


def test_each_placed_tool_says_how_far_to_bend_beside_an_arrowhead():
    # 화살촉 쪽 끝 구간을 직각으로 꺾을 거리(boxcheck.ARROW_BEND)를 via 설명에 적는다. 그 거리로 꺾은 화살표가 합격하는지는
    # test_packagediagram이 본다
    _, tools, _ = run(server.mcp)
    for name, (_, _, spec) in PLACED_TOOLS.items():
        assert guide.arrow_bend(spec.words) in arg(tools[name], "relations"), name


def test_sequence_description_names_every_field_kind_and_limit_the_reader_takes():
    S = sequencediagram
    fields = "\n".join(server.SEQUENCE_ARGS.values())  # 필드는 인자 설명에 있다
    names = (S.DIAGRAM_FIELDS + S.PARTICIPANT_FIELDS + S.MESSAGE_FIELDS + S.ALL_FRAME_FIELDS + S.BRANCH_FIELDS)
    for name in names:  # 필드는 "- kind:"·"name (required)"처럼 바로 뒤에 쌍점·괄호가, "from, to (required):"처럼 쉼표로 이은 필드 뒤에 온다
        assert re.search(rf"(?:- |, |: ){name}(?:, [a-z]+)*(?: \(required|:)", fields), name
    for kind in S.PARTICIPANT_KINDS + S.MESSAGE_KINDS + S.FRAME_KINDS:
        assert f'"{kind}"' in fields, kind
    for limit in (S.MAX_PARTICIPANTS, S.MAX_MESSAGES, S.MAX_FRAMES, S.MAX_NOTES):
        assert f"up to {limit})" in fields
    assert "Send a reply to the side that called" in server.SEQUENCE_ARGS["messages"]


def test_description_names_the_failure_kinds_of_each_tool_in_check_order():
    assert tuple(guide.KIND_NAMES) == boxcheck.KINDS
    assert set(classcheck.KINDS) == set(boxcheck.KINDS) - set(boxcheck.NESTED_KINDS)
    # 클래스도 도구는 요소를 상자, 테두리를 변이라고 부른다(그 도구의 입력·결과·검사 글과 같은 말)
    class_names = guide.kind_names(classcheck.KINDS, boxdiagram.BOX_WORDS)
    assert f"{len(class_names)} kinds of failure (unfit for a document): {'; '.join(class_names)}." in server.CLASS_TOOL
    assert {"boxes overlapping or touching", "a line along the side of its end box",
            "an end shape touching the side of the box at the line's other end", "an end shape inside the box at its end"} <= set(class_names)
    assert not any("element" in n or "border" in n for n in class_names)
    class_all = "\n".join([server.CLASS_TOOL, *server.CLASS_ARGS.values()])  # "없다"는 인자 설명까지 함께 본다
    assert not any(n in class_all for n in guide.kind_names(boxcheck.NESTED_KINDS, boxdiagram.BOX_WORDS))
    names = guide.kind_names(boxcheck.KINDS)
    assert f"{len(names)} kinds of failure (unfit for a document): {'; '.join(names)}." in packagediagram.TOOL
    assert "a line through a part of its end element outside the body (such as a name area) or through the name area of an element holding its end" in names


def test_relation_fields_follow_the_relation_kinds_a_tool_takes():
    # 유즈케이스도처럼 연관·의존·일반화만 받고 연관의 기본 방향이 '없음'인 도구
    kinds = ("association", "dependency", "generalization")
    spec = boxdiagram.Spec(classdiagram.CLASS_SHAPES, {k: classdiagram.RELATIONS[k] for k in kinds}, navigable="none")
    text = guide.relation_fields(spec)
    assert '  - kind (required): "association", "dependency", "generalization".' in text
    assert ("dependency — from is the dependent side, an arrowhead at to; generalization — from is the child, a triangle at to." in text
            and "diamond" not in text)
    assert 'only for association. navigable is the end with an arrowhead: "to", "from", "both" or "none" (default).' in text
    # 공유 줄기는 받는 관계 종류(상속)만 적고(종류가 하나면 두 줄기를 나누는 법은 없다), 받는 관계가 없는 도구에는 넣지 않는다
    assert "  - Shared trunk: several generalization lines to the same parent (to) may merge" in text and "realization" not in text
    assert "aim point per kind" not in text
    plain = boxdiagram.Spec(classdiagram.CLASS_SHAPES, {k: classdiagram.RELATIONS[k] for k in kinds[:2]}, navigable="none")
    assert "Shared trunk" not in guide.relation_fields(plain)


def test_box_tools_are_registered_from_their_module():
    # 클래스도 밖의 AI가 배치하는 도구는 모두 _box_tool로 등록한다. 입력 스키마 이름은 도구 이름을 따르고(SDK가 함수 이름으로 짓는다),
    # elements·relations 인자 설명은 그림 모듈의 ARGS다
    assert set(BOX_TOOLS) == set(PLACED_TOOLS) - {"draw_class_diagram"}
    _, tools, _ = run(server.mcp)
    for name, (module, word, _, _) in BOX_TOOLS.items():
        tool = tools[name]
        assert tool.description == module.TOOL, name
        schema = tool.input_schema
        assert schema["title"] == f"{name}Arguments"
        assert arg(tool, "elements") == module.ARGS["elements"] and arg(tool, "relations") == module.ARGS["relations"], name
        assert set(module.ARGS) == {"elements", "relations"}
        assert module.ARGS["elements"].startswith("- elements: list of elements (at least one).")
        assert module.ARGS["relations"].startswith(f"- relations: list of {word} (optional).\n")
        assert schema["properties"]["relations"]["default"] is None and schema["properties"]["scale"]["default"] == SCALE
        assert module.SPEC.list_field == "elements"


@pytest.mark.parametrize("name", BOX_TOOLS)
def test_each_box_tool_draws_with_and_without_relations(tmp_path, name):
    kind = BOX_TOOLS[name][3]
    elements = [{"kind": kind, "name": n, "left": x, "top": 0} for n, x in (("A", 0), ("B", 300))]
    alone, both = run(server.mcp, (name, {"file_name": "alone", "elements": elements[:1], "out_dir": str(tmp_path)}),
                      (name, {"file_name": "both", "elements": elements, "relations": [], "out_dir": str(tmp_path),
                              "scale": 1}))[2]
    for r in (alone, both):
        assert not r.is_error and text(r).startswith("Passed"), text(r)
    assert image(both).size == Image.open(tmp_path / "both.png").size
    assert (tmp_path / "alone.png").exists()


def test_box_tool_descriptions_share_their_input_result_and_closing_tips():
    for name, (module, _, label, _) in BOX_TOOLS.items():
        tool, spec, elements = module.TOOL, module.SPEC, module.ARGS["elements"]
        holds = any(s.holds for s in spec.shapes.values())
        # 도구 설명은 소개, 인자 설명을 가리키는 줄, 결과로 시작해 배치 요령으로 끝난다
        assert tool.startswith(f"{module.INTRO}\n\n{guide.ARGS_NOTE}\n\nResult\n") and tool.endswith("\n\n" + module.TIPS), name
        for part in (guide.places_result(spec), guide.IMAGE_RESULT):
            assert tool.count(part) == 1, name
        # 공용 입력·중첩·표기 절은 요소 목록 인자 설명 끝에 이 순서로, 빈 줄 하나씩 띄워 붙는다
        sections = [guide.new_input(spec)] + ([guide.NESTING] if holds else []) + ([module.NOTATION] if name in ACROSS else [])
        assert elements.endswith("\n\n" + "\n\n".join(sections)) and elements.count(guide.new_input(spec)) == 1, name
        assert guide.new_input(spec) not in tool and guide.NESTING not in tool and guide.new_input(spec) not in module.ARGS["relations"], name
        assert ('and "in", refer' in elements) == holds, name
        # 중첩 절과 "inner elements"는 안에 요소를 두는 모양이 있는 도구에만(액티비티도는 없다)
        assert (guide.NESTING in elements) == holds == (name != "draw_activity_diagram"), name
        assert module.TIPS.endswith("\n" + guide.spacing_tips(spec, label, across=ACROSS.get(name, "")))
        assert ("to fit their text and inner elements" in module.TIPS) == holds
        # 안팎을 잇는 선의 글자 간격은 표기 절에 적고, 요령은 그 절을 가리킨다
        assert (guide.LABEL_ROOM in elements) == ("see Room for labels in elements" in module.TIPS) == (name in ACROSS), name
        assert ("\n- Room for labels: " in elements) == (name in ACROSS), name
        # 따로 모아 알리는 오류는 시작·끝 점이 있는 그림(상태도·액티비티도)만 넣는다
        more = flowshapes.ends_errors(spec) + " " if module in (statediagram, activitydiagram) else ""
        assert ("is reported separately" in tool) == bool(more), name
        assert (f"\n- Error: invalid elements, relations or file_name draws nothing; the problems found come back together with their places, as in elements[0].left. "
                f"{more}A diagram too large") in tool
    assert "A transition into an initial point or out of a final point is " in statediagram.TOOL
    assert "A flow into an initial point or out of a final point is " in activitydiagram.TOOL
    assert deploymentdiagram.NOTATION.startswith("Deployment diagram notation:\n")
    assert componentdiagram.NOTATION.startswith("Component diagram notation:\n")


def test_closing_tips_of_every_placed_tool_say_the_next_input():
    for name, (tips, _, spec) in PLACED_TOOLS.items():
        assert tips.endswith(f'Read the drawn sizes from "{spec.words.places}" in the result and use them to lay out the next input.'), name
    assert server.CLASS_TIPS.endswith("\n" + guide.spacing_tips(classdiagram.SPEC, "relation names and multiplicities",
                                                                f" (at least {classdiagram.MIN_WIDTH}px wide)"))
    assert "(at least 90px wide)" in server.CLASS_TIPS


def test_tools_with_trunk_relations():
    assert TRUNK_TOOLS == ["draw_class_diagram", "draw_package_diagram", "draw_component_diagram", "draw_deployment_diagram",
                           "draw_use_case_diagram"]  # 상태도·액티비티도는 전이·흐름뿐이라 없다


@pytest.mark.parametrize("name", TRUNK_TOOLS)
def test_tools_taking_inheritance_tell_how_to_share_one_trunk(name):
    # relations 인자 설명에 관계 필드가 그대로 들어가는 것은 test_each_tool_carries_its_flow_and_tips_…가 본다
    spec = PLACED_TOOLS[name][2]
    trunks = [t for t in spec.relations.values() if t.trunk]
    assert trunks
    text = guide.relation_fields(spec)
    noun, nouns = spec.words.noun, spec.words.nouns
    outside = any(s.outside_name for s in spec.shapes.values())
    edges = " (of the shape place if one is listed)" if outside else ""
    same = " or ".join(f"{t.label} lines" for t in trunks)  # 유즈케이스도는 일반화 하나뿐이다
    for phrase in (f"  - Shared trunk: several {same} to the same parent (to) may merge into one trunk that shares one triangle. Lines whose "
                   "triangles are drawn at exactly the same spot may overlap without failing",
                   "Put the parent on top and the children in one row below it", " and give:\n    - Center x, y:",
                   f'    - Center x, y: left + width/2, top + height/2 of the {noun} in "{spec.words.places}" in the result',
                   "    - Trunk height y: about halfway between the bottom edge of the parent and the top edges of the children" + edges + ". ",
                   f"Closer than {boxdiagram.TRIANGLE[0]}px, the length of the triangle, to the bottom edge of the parent is an input error.",
                   "    - For each child (from), two points in via: [child center x, trunk height y] and [parent center x, trunk height y].",
                   "If the child center x equals the parent center x, the two points would be the same, so give only [parent center x, "
                   "trunk height y]."):
        assert phrase in text, phrase
    half, narrow = boxdiagram.AIM_SPLIT // 2, boxdiagram.AIM_EDGE
    within = ", of the shape place if one is listed" if outside else ""
    away = (" (if the outside name of the parent is on its right, use the left x2 of the next sentence from the start and come in through "
            "the left side)" if outside else "")
    split, clear, near = guide.TRUNK_SPLIT, guide.TRUNK_CLEAR, guide.TRUNK_NEAR
    two = (f"    - When both generalization and realization lines go to one parent, each kind gets its own aim point — generalization "
           f"{half}px left of the center, realization {half}px right of it — listed after the position of that parent in the result as "
           '"generalization aim point x, y, realization aim point x, y" (use the listed values).',
           "A generalization line whose last bend point is directly below the generalization aim point, or a realization line whose last "
           f"bend point is directly below the realization aim point (same x — within {boxdiagram.AIM_EPS}px it is aligned to that point), "
           "goes straight to it, so the two triangles sit side by side.",
           "A line without bend points aims at the point of its kind if the center of the child is directly below it; any other line still "
           "aims at the center.",
           "So instead of [parent center x, trunk height y] above, give generalization children [generalization aim point x, trunk height y] "
           "and realization children [realization aim point x, trunk height y], which gathers a trunk per kind (if the child center x equals "
           "that x, give only [that x, trunk height y] or draw straight without bend points).",
           f"    - If the center x of every generalization child is at least {clear}px left of the realization aim point and of every "
           f"realization child, and the center x of every realization child is at least {clear}px right of the generalization aim point, the "
           "two horizontal trunks stay apart, so put both at the same height y.",
           f"Otherwise they would overlap or look like one line, so put the trunk of one kind at y + {split} (toward the children). Then move "
           f"any child of the upper-trunk kind whose center x is within {near}px of the aim point x of the other kind, or their vertical "
           "lines overlap.",
           "    - With an aim point per kind, keep the trunk height y (of two heights, the upper one) at least "
           f"{boxdiagram.TRIANGLE[0] + clear}px (triangle length + {clear}) from the bottom edge of the parent so that it does not pass under "
           "the triangle of the other kind.",
           f"With trunks at y and y + {split} (in the item above and in the narrow-parent item below), keep the lower one at least {clear}px "
           f"above the top edges of the child {nouns} — leaving {guide.TRUNK_ROOM}px or more between parent and children with y exactly "
           "halfway satisfies all of this.",
           f"    - If the result lists no aim point per kind for the parent (when its bottom edge is narrower than {narrow}px, so two triangles "
           "do not fit side by side, and so on), gather only one kind at the middle of the bottom edge as above and bring the other in "
           "through a side.",
           f"Set the vertical line x2 = x of the right side of the parent (left + width{within}) + {guide.TRUNK_SIDE}, and give each child of "
           f"that kind three points in via: [child center x, y + {split}], [x2, y + {split}], [x2, parent center y] (only [x2, parent center "
           f"y] if the child center x equals x2){away}.",
           f"If another {noun} is in the way of the x2 line (from y + {split} to parent center y), another line meets the right side of the "
           f"parent, or the center x of a child going to the bottom edge is within {near}px of x2, mirror it: x2 = x of the left side of the "
           f"parent (left{within}) − {guide.TRUNK_SIDE}, coming in through the left side. If both sides are blocked, move the {noun} in the "
           "way or change the order of the children.")
    for phrase in two:  # 줄기 종류가 하나인 도구(유즈케이스도)에는 종류마다 향하는 점이 없다
        assert (phrase in text) == (len(trunks) > 1), phrase
    # 가운데는 그 도구의 결과에 덧붙는 것으로 셈한다 — 패키지를 받는 도구는 향하는 점, 모양 밖 이름이 있는 도구(유즈케이스도의
    # 액터·컴포넌트도의 막대사탕)는 모양 자리
    aims = any(boxdiagram.aims_off_center(s) for s in spec.shapes.values())
    assert ('If an "aim point x, y" without a relation kind before it is listed, use that point' in text) == aims == ("package" in spec.shapes)
    assert ("(of the shape place if one is listed, rounded down from half pixels)" in text) == outside
    assert ('(outside names at the side, name_side "left" or "right" — above or below, the trunk would pass through them)' in text) == outside


def test_trunk_numbers_fit_together():
    # 가장 좁은 간격에서 위 줄기를 가운데에 두어도 끝 구간이 끝 모양보다 길고, 아래 줄기 종류의 삼각형(아래 변에서 끝 모양 길이까지)과도
    # 검사 여유 넘게 떨어진다
    for name in TRUNK_TOOLS:
        spec = PLACED_TOOLS[name][2]
        longest = max(t.end.length for t in spec.relations.values() if t.trunk and t.end is not None)
        assert guide.TRUNK_ROOM / 2 - longest > boxcheck.OVERLAP_GAP
        assert guide.TRUNK_SIDE > longest  # 좁은 부모의 옆 변으로 들이는 끝 구간이 끝 모양보다 길다(짧으면 입력 오류)
    # 그때 아래 줄기가 자식 위 변에서 TRUNK_CLEAR 떨어지고, 그 거리는 붙어 감 판정(BOX_CLEARANCE)보다 넉넉하다
    assert guide.TRUNK_ROOM / 2 - guide.TRUNK_SPLIT >= guide.TRUNK_CLEAR > boxcheck.BOX_CLEARANCE
    # 두 높이일 때 위 줄기는 다른 종류의 삼각형 밑변(아래 변 + 삼각형 길이)에서 TRUNK_CLEAR 떨어지라고 하고(실측: 3px부터 합격 —
    # 선 끝 모양 검사 여유 OVERLAP_GAP 2), 가운데에 두면 그만큼 떨어진다
    triangle = boxdiagram.TRIANGLE[0]
    assert guide.TRUNK_CLEAR > boxcheck.OVERLAP_GAP and guide.TRUNK_ROOM / 2 >= triangle + guide.TRUNK_CLEAR
    assert guide.TRUNK_NEAR > boxcheck.OVERLAP_GAP
    # 아래 변에 나란히 놓인 두 삼각형 사이(한 종류의 세로 줄과 다른 종류의 삼각형 사이는 더 넓다)도 검사 여유보다 넓다
    assert boxdiagram.AIM_SPLIT - 2 * boxdiagram.TRIANGLE[1] > boxcheck.OVERLAP_GAP


NUM = r"(-?[\d.]+)"
PLACE = re.compile(rf"([^\s(),:]+) \({NUM}, {NUM}, {NUM}×{NUM}(?:, shape {NUM}, {NUM}, {NUM}×{NUM})?(?:, aim point {NUM}, {NUM})?"
                   rf"((?:, [^\s(),:]+ aim point {NUM}, {NUM})*)\)")
KIND_AIM = re.compile(rf", ([^\s(),:]+) aim point {NUM}, {NUM}")
INNER = {"kind": "class", "name": "Inner", "in": "P", "left": 300, "top": 44}  # 부모 패키지를 오른쪽·아래로 넓힌다


def middles(name, field, args):
    """도구를 불러 결과 글의 자리를 읽는다(read_places)."""
    (r,) = run(server.mcp, (name, args))[2]
    out = read_places(text(r))
    assert set(out) == {b.get("id", b.get("name")) for b in args[field]}, text(r)
    return out


def read_places(result):
    """결과 글의 자리에서 요소마다 (자리, 가운데 x, 가운데 y, 향하는 점이 붙었는지, {관계 이름: 종류마다 향하는 점})를 설명대로
    읽는다 — 모양 자리가 덧붙어 있으면 자리는 모양 자리이고, 향하는 점이 덧붙어 있으면 그 점이 가운데다."""
    out = {}
    places = next(line for line in result.splitlines() if " positions (left, top, width×height): " in line)  # 검사 항목의 자리는 읽지 않는다
    for m in PLACE.finditer(places.split(": ", 1)[1]):
        key, nums = m.group(1), m.groups()[1:11]
        left, top, width, height = map(float, nums[4:8] if nums[4] else nums[:4])
        aim = tuple(map(float, nums[8:])) if nums[8] else (left + width / 2, top + height / 2)
        kinds = {label: (float(x), float(y)) for label, x, y in KIND_AIM.findall(m.group(12))}
        out[key] = ((left, top, width, height), *aim, bool(nums[8]), kinds)
    return out


@pytest.mark.parametrize("name, field, parent, children, more, kind, child_top, points", [
    ("draw_class_diagram", "classes", {"kind": "class"}, "class", [], "generalization", 120, [2, 1, 2]),
    ("draw_class_diagram", "classes", {"kind": "interface"}, "class", [], "realization", 120, [2, 1, 2]),
    ("draw_package_diagram", "elements", {"kind": "class"}, "class", [], "generalization", 120, [2, 1, 2]),
    # 패키지는 상속의 끝이 될 수 없어(#37) 패키지 부모의 줄기는 같은 삼각형을 쓰는 실체화로 본다(표기 규칙 알림만 붙는다)
    ("draw_package_diagram", "elements", {"kind": "package"}, "package", [], "realization", 120, [2, 1, 2]),
    ("draw_package_diagram", "elements", {"kind": "package", "width": 500}, "package", [], "realization", 120, [2, 2, 2]),
    ("draw_package_diagram", "elements", {"kind": "package"}, "package", [INNER], "realization", 180, [2, 2, 2]),
    ("draw_component_diagram", "elements", {"kind": "component"}, "component", [], "generalization", 120, [2, 1, 2]),
    ("draw_deployment_diagram", "elements", {"kind": "node"}, "node", [], "generalization", 120, [2, 1, 2]),
])
def test_shared_trunk_given_as_the_description_says_passes(tmp_path, name, field, parent, children, more, kind, child_top,
                                                          points):
    """부모 하나·자식 셋을 놓고, 결과의 자리에서 가운데 x(향하는 점이 덧붙어 있으면 그 x)를 읽어 설명대로 꺾는 점을 준다.
    폭을 같게 준 가운데 자식은 부모와 x가 같아 점 하나를 받는다. 넓은 부모 패키지는 향하는 점이 가운데에서 멀다."""
    boxes = [{**parent, "name": "P", "left": 200, "top": 0}, *more]
    boxes += [{"kind": children, "name": f"C{i}", "left": left, "top": child_top, "width": 140}
              for i, left in enumerate((0, 200, 400))]
    boxes[0].setdefault("width", 140)
    args = {"file_name": "trunk", field: boxes, "out_dir": str(tmp_path)}
    m = middles(name, field, args)
    assert m["P"][3] == (parent["kind"] == "package")
    (_, parent_top, _, parent_height), px = m["P"][0], m["P"][1]
    parent_bottom = parent_top + parent_height
    y = (parent_bottom + child_top) / 2
    assert y - parent_bottom > boxdiagram.TRIANGLE[0]
    via = {k: [[px, y]] if m[k][1] == px else [[m[k][1], y], [px, y]] for k in ("C0", "C1", "C2")}
    assert [len(v) for v in via.values()] == points
    relations = [{"kind": kind, "from": k, "to": "P", "via": v} for k, v in via.items()]
    (r,) = run(server.mcp, (name, {**args, "relations": relations}))[2]
    assert not r.is_error and text(r).startswith("Passed"), text(r)


@pytest.mark.parametrize("kind, more, passes", [
    ("actor", {"name_side": "right"}, True),
    ("actor", {"name_side": "left"}, True),
    ("actor", {}, False),  # 이름이 아래(기본)면 자식 줄기가 부모 이름을 지난다 — 배치 요령이 이름을 옆에 두라고 한다
    ("actor", {"name_side": "top"}, False),  # 위면 자식 줄기가 그 자식의 이름을 지난다 — 설명이 이름을 옆에 쓰라고 한다
    ("use_case", {}, True),
])
def test_use_case_trunk_given_as_the_description_says(tmp_path, kind, more, passes):
    """유즈케이스도 일반화 — 액터는 결과에 덧붙는 모양 자리(사람 모양)로 가운데와 위·아래 변을 셈한다."""
    parent = {"kind": kind, "name": "P", "left": 200, "top": 0, **more}
    first = {"file_name": "trunk", "elements": [parent], "out_dir": str(tmp_path)}
    (left, top, width, height), px, *_ = middles("draw_use_case_diagram", "elements", first)["P"]
    child_top = top + height + 60
    boxes = [parent] + [{**more, "kind": kind, "name": f"C{i}", "left": x, "top": child_top} for i, x in enumerate((0, 200, 400))]
    args = {"file_name": "trunk", "elements": boxes, "out_dir": str(tmp_path)}
    m = middles("draw_use_case_diagram", "elements", args)
    tops = {m[f"C{i}"][0][1] for i in range(3)}
    y = (top + height + min(tops)) / 2
    via = {k: [[px, y]] if m[k][1] == px else [[m[k][1], y], [px, y]] for k in ("C0", "C1", "C2")}
    relations = [{"kind": "generalization", "from": k, "to": "P", "via": v} for k, v in via.items()]
    (r,) = run(server.mcp, ("draw_use_case_diagram", {**args, "relations": relations}))[2]
    assert not r.is_error and text(r).startswith("Passed" if passes else "Failed"), text(r)


R, G = "realization", "generalization"
LABEL = {R: "realization", G: "generalization"}
CHILD = {R: "class", G: "interface"}  # 실체화는 클래스가, 상속은 인터페이스가 한다
LEFTS = (0, 200, 400, 600)


def two_kinds(tmp_path, name, field, kinds, lefts=LEFTS, room=guide.TRUNK_ROOM, upper=None, together=False, more=(),
              others=()):
    """인터페이스 P(왼 200, 폭 140) 아래 room 띄운 줄에 자식(kinds[i])을 두고, 설명대로 종류마다 향하는 점(상속은 가운데에서
    왼쪽으로, 실체화는 오른쪽으로 AIM_SPLIT/2)으로 꺾는 점을 준다. 줄기 높이 y는 부모와 자식 사이 가운데 — upper를 주면 그 종류는
    y에, 다른 종류는 y + TRUNK_SPLIT에 두고, 주지 않으면 둘 다 y에 둔다. together면 두 종류를 부모 가운데 한 점으로 모은다.
    more·others는 더 둘 요소·관계. (결과 글, 그 결과의 P 자리 뒤에 덧붙은 종류마다 향하는 점)."""
    parent = {"kind": "interface", "name": "P", "left": 200, "top": 0, "width": 140}
    (left, top, width, height), px, py, *_ = middles(name, field, {"file_name": "trunk", field: [parent],
                                                                   "out_dir": str(tmp_path)})["P"]
    child_top = top + height + room
    boxes = [parent, *more] + [{"kind": CHILD[k], "name": f"C{i}", "left": x, "top": child_top, "width": 140}
                               for i, (k, x) in enumerate(zip(kinds, lefts))]
    args = {"file_name": "trunk", field: boxes, "out_dir": str(tmp_path)}
    m = middles(name, field, args)
    assert m["P"][:3] == ((left, top, width, height), px, py)
    half = boxdiagram.AIM_SPLIT / 2
    y = (top + height + child_top) / 2
    relations = list(others)
    for i, k in enumerate(kinds):
        cx = m[f"C{i}"][1]
        ax = px if together else px - half if k == G else px + half
        yk = y + guide.TRUNK_SPLIT if upper is not None and k != upper else y
        relations.append({"kind": k, "from": f"C{i}", "to": "P", "via": [[ax, yk]] if cx == ax else [[cx, yk], [ax, yk]]})
    (r,) = run(server.mcp, (name, {**args, "relations": relations}))[2]
    return text(r), read_places(text(r))["P"][4]


@pytest.mark.parametrize("name, field", [("draw_class_diagram", "classes"), ("draw_package_diagram", "elements")])
@pytest.mark.parametrize("kinds, upper", [((G, G, R, R), None), ((R, R, G, G), R), ((R, R, G, G), G), ((G, R, G, R), G),
                                          ((R, G, R, G), R)])
@pytest.mark.parametrize("room", [guide.TRUNK_ROOM, 120])
def test_two_kinds_to_one_parent_given_as_the_description_says_pass(tmp_path, name, field, kinds, upper, room):
    """인터페이스 P를 클래스가 실체화하고 인터페이스가 상속한다 — 결과에 덧붙는 종류마다의 향하는 점(가운데 270의 왼쪽·오른쪽
    AIM_SPLIT/2)으로 줄기를 따로 모은다. 상속 자식이 모두 왼쪽, 실체화 자식이 모두 오른쪽이면 같은 높이에, 아니면 한 종류를
    TRUNK_SPLIT 아래에. 간격은 설명이 말하는 가장 좁은 것(TRUNK_ROOM)과 넉넉한 것."""
    passed, aims = two_kinds(tmp_path, name, field, kinds, room=room, upper=upper)
    assert passed.startswith("Passed"), passed
    half = boxdiagram.AIM_SPLIT / 2
    assert [(k, x) for k, (x, _) in aims.items()] == [("generalization", 270 - half), ("realization", 270 + half)]


@pytest.mark.parametrize("kinds, lefts, passes", [
    ((G, G, R, R), LEFTS, True),
    ((G, G, R), (0, 200, 400), True),  # 상속 자식 C1(가운데 270)이 두 점(255·285) 사이여도 실체화 점·자식보다 왼쪽이면 된다
    ((R, R, G, G), LEFTS, False),
    ((G, R, G, R), LEFTS, False),
])
def test_two_kinds_at_one_height_overlap_unless_each_kind_keeps_to_its_side(tmp_path, kinds, lefts, passes):
    # 설명의 같은 높이 조건 — 상속 자식이 모두 실체화 점·자식보다 왼쪽이고 실체화 자식이 모두 상속 점보다 오른쪽이면 합격, 아니면
    # 두 가로 줄기가 포개진다
    same, _ = two_kinds(tmp_path, "draw_class_diagram", "classes", kinds, lefts=lefts)
    if passes:
        assert same.startswith("Passed"), same
    else:
        assert same.startswith("Failed") and "Lines overlap" in same, same


def test_two_kinds_gathered_to_the_parent_middle_fail(tmp_path):
    together, _ = two_kinds(tmp_path, "draw_class_diagram", "classes", (G, G, R, R), together=True)
    assert together.startswith("Failed"), together


def test_child_right_under_its_kinds_aim_gets_one_point(tmp_path):
    # 상속 자식 C1의 가운데 x(255)가 상속 향하는 점과 같아 [255, y] 하나만 받는다 — 두 점을 주면 같은 점이 이어져 입력 오류
    passed, aims = two_kinds(tmp_path, "draw_class_diagram", "classes", (G, G, R), lefts=(-100, 185, 400))
    assert aims["generalization"][0] == 255 and passed.startswith("Passed"), passed


@pytest.mark.parametrize("shift, passes", [(0, False), (guide.TRUNK_NEAR + 1, True)])
def test_upper_kind_child_right_under_the_other_kinds_aim_overlaps(tmp_path, shift, passes):
    # 위 줄기(상속) 자식 C1의 가운데 x가 실체화 향하는 점(285)과 같으면 그 세로 줄이 아래 줄기(실체화)의 마지막 세로 줄과 포개진다 —
    # 설명대로 TRUNK_NEAR 밖으로 옮기면 합격
    result, _ = two_kinds(tmp_path, "draw_class_diagram", "classes", (R, G, R), lefts=(-100, 215 + shift, 500), upper=G)
    assert result.startswith("Passed" if passes else "Failed"), result


@pytest.mark.parametrize("name_side, chosen, other", [("right", "left", "right"), ("left", "right", "left")])
def test_parent_too_narrow_for_two_triangles_takes_the_other_kind_on_a_side(tmp_path, name_side, chosen, other):
    """이름을 모양 밖 옆에 쓰는 부모(아이콘 표기 아티팩트, 폭 30)는 삼각형 둘이 나란히 들지 않아 향하는 점이 나뉘지 않는다(덧붙지
    않는다) — 클래스가 실현하고 아티팩트가 상속한다. 설명대로 한 종류는 아래 변에, 다른 종류는 y + TRUNK_SPLIT 줄기로 이름 반대쪽
    옆 변에 들인다(마지막 꺾는 점은 모양 자리 변에서 TRUNK_SIDE 밖). 이름 쪽 변으로 들이면 그 이름을 지난다."""
    parent = {"kind": "artifact_icon", "id": "P", "name": "app.jar", "left": 200, "top": 0, "name_side": name_side}
    first = {"file_name": "trunk", "elements": [parent], "out_dir": str(tmp_path)}
    (left, top, width, height), px, py, *_ = middles("draw_package_diagram", "elements", first)["P"]
    assert width < boxdiagram.AIM_EDGE
    y = top + height + 30
    kinds = (R, G, R, G)
    boxes = [parent] + [{"kind": "class" if k == R else "artifact", "name": f"C{i}", "left": x, "top": top + height + 60,
                         "width": 140} for i, (k, x) in enumerate(zip(kinds, LEFTS))]
    args = {"file_name": "trunk", "elements": boxes, "out_dir": str(tmp_path)}
    straight = [{"kind": k, "from": f"C{i}", "to": "P"} for i, k in enumerate(kinds)]
    m = middles("draw_package_diagram", "elements", {**args, "relations": straight})
    assert m["P"][4] == {}

    def draw_to(side):
        x2 = left + width + guide.TRUNK_SIDE if side == "right" else left - guide.TRUNK_SIDE
        relations = []
        for i, k in enumerate(kinds):
            cx = m[f"C{i}"][1]
            if k == kinds[0]:
                via = [[px, y]] if cx == px else [[cx, y], [px, y]]
            else:
                via = [[x2, py]] if cx == x2 else [[cx, y + guide.TRUNK_SPLIT], [x2, y + guide.TRUNK_SPLIT], [x2, py]]
            relations.append({"kind": k, "from": f"C{i}", "to": "P", "via": via})
        (r,) = run(server.mcp, ("draw_package_diagram", {**args, "relations": relations}))[2]
        return text(r)

    assert draw_to(chosen).startswith("Passed"), draw_to(chosen)
    crossed = draw_to(other)
    assert crossed.startswith("Failed") and "name area" in crossed, crossed


@pytest.mark.parametrize("more, others, blocked", [
    ([{"name": "S", "left": 260, "top": 0}], [], "A line passes through a box"),  # 오른쪽 세로 줄에 다른 상자
    ([{"name": "Q", "left": 400, "top": 0}], [{"kind": "association", "from": "P", "to": "Q", "navigable": "none"}],
     "Lines overlap"),  # 오른쪽 변 가운데에서 같은 높이의 Q로 나가는 선
])
def test_narrow_parent_takes_the_other_kind_on_the_left_when_the_right_is_taken(tmp_path, more, others, blocked):
    """폭 40 클래스 P는 아래 변이 AIM_EDGE보다 좁아 향하는 점이 정해지지 않는다 — 상속은 아래 변에, 실체화(클래스로 가니 표기 규칙
    알림이 붙는다)는 옆 변으로 들인다.
    오른쪽 세로 줄이 다른 상자에 걸리거나 오른쪽 변에 다른 선이 닿으면 설명대로 왼쪽으로 들여야 합격한다."""
    boxes = [{"name": "P", "left": 200, "top": 0, "width": 40}, *more,
             {"name": "A", "left": 0, "top": 108}, {"name": "B", "left": 300, "top": 108}]
    args = {"file_name": "narrow", "classes": boxes, "out_dir": str(tmp_path)}
    m = middles("draw_class_diagram", "classes", {**args, "relations": [{"kind": G, "from": "A", "to": "P"},
                                                                         {"kind": R, "from": "B", "to": "P"}]})
    (left, top, width, height), px, py, _, aims = m["P"]
    assert width < boxdiagram.AIM_EDGE and aims == {}
    y = (top + height + 108) / 2

    def draw_to(side):
        x2 = left + width + guide.TRUNK_SIDE if side == "right" else left - guide.TRUNK_SIDE
        y2 = y + guide.TRUNK_SPLIT
        relations = [*others, {"kind": G, "from": "A", "to": "P", "via": [[m["A"][1], y], [px, y]]},
                     {"kind": R, "from": "B", "to": "P", "via": [[m["B"][1], y2], [x2, y2], [x2, py]]}]
        (r,) = run(server.mcp, ("draw_class_diagram", {**args, "relations": relations}))[2]
        return text(r)

    right = draw_to("right")
    assert right.startswith("Failed") and blocked in right, right
    assert draw_to("left").startswith("Passed"), draw_to("left")


@pytest.mark.parametrize("name, parent, end", [
    ("draw_package_diagram", {"kind": "package", "name": "P"}, "a package ('P')"),
    ("draw_component_diagram", {"kind": "lollipop", "id": "P", "name": "Payment API", "name_side": "right"},
     "a lollipop ('P')"),
])
def test_two_kinds_cannot_meet_at_a_package_or_ball_parent(tmp_path, name, parent, end):
    """패키지·제공 인터페이스 원은 상속의 끝이 될 수 없어(#37) 상속과 실체화 두 종류가 이 부모에 모이는 그림은 입력 오류다 — 종류마다
    향하는 점을 나누는 것은 두 종류를 받는 부모(클래스·인터페이스·컴포넌트 등)에만 쓰인다."""
    boxes = [{**parent, "left": 200, "top": 0}, {"kind": "class", "name": "C0", "left": 0, "top": 150},
             {"kind": "component", "name": "C1", "left": 400, "top": 150}]
    relations = [{"kind": R, "from": "C0", "to": "P"}, {"kind": G, "from": "C1", "to": "P"}]
    (r,) = run(server.mcp, (name, {"file_name": "trunk", "elements": boxes, "relations": relations,
                                   "out_dir": str(tmp_path)}))[2]
    assert r.is_error and f"relations[1]: {end} cannot be an end of a generalization" in text(r), text(r)


def test_result_adds_the_point_each_kind_aims_at_after_the_place(tmp_path):
    # UML 1 표기 컴포넌트 P는 비켜난 향하는 점(상자 가운데) 뒤에 종류마다 그 점의 왼쪽·오른쪽 AIM_SPLIT/2를 덧붙인다. 한 종류만
    # 받거나 받지 않는 요소에는 덧붙지 않는다
    boxes = [{"kind": "component_icon", "name": "P", "left": 200, "top": 0, "width": 140},
             {"kind": "class", "name": "A", "left": 0, "top": 150},
             {"kind": "component_icon", "name": "B", "left": 400, "top": 150},
             {"kind": "class", "name": "D", "left": 400, "top": 300}]
    relations = [{"kind": R, "from": "A", "to": "P"}, {"kind": G, "from": "B", "to": "P"}, {"kind": R, "from": "D", "to": "B"}]
    (r,) = run(server.mcp, ("draw_component_diagram", {"file_name": "aims", "elements": boxes, "relations": relations,
                                                       "out_dir": str(tmp_path)}))[2]
    assert ("Element positions (left, top, width×height): P (200, 0, 140×48, aim point 274, 24, generalization aim point 259, 24, "
            "realization aim point 289, 24), A (0, 150, 90×48), B (400, 150, 98×48, aim point 453, 174), D (400, 300, 90×48)") in text(r), text(r)
    assert 274 - boxdiagram.AIM_SPLIT / 2 == 259
    m = middles("draw_component_diagram", "elements", {"file_name": "aims", "elements": boxes, "out_dir": str(tmp_path)})
    assert m["P"][4] == {}  # 관계가 없으면 나누지 않는다


SHAPE_PLACE = '"shape left, top, width×height" for an element with its name outside its shape'


def test_relation_fields_say_where_lines_start_for_each_tool():
    # 클래스도는 상자 가운데, 새 도구는 요소 종류에 따로 적은 점(패키지는 탭 오른쪽 몸통의 가운데)
    assert ("A line starts where the segment from the center of the box to the first bend point (without bend points, to the center of the "
            "other box) meets the side of the box." in server.CLASS_ARGS["relations"])
    assert ("from the center of the element (or the point lines aim at, where one is described for that kind of element) to the first"
            in packagediagram.ARGS["relations"])
    elements = packagediagram.ARGS["elements"]
    assert "aims at the center of the body to the right of the tab" in elements
    # 아이콘 표기 두 종류도 선이 향하는 점을 적는다
    assert ("at the center of the box without the small rectangles for a UML 1 component (4px, half of what sticks out, to the right of the "
            "center of the position)" in elements)
    assert shapes.PART[0] / 4 == 4  # 위 글의 4px — 부품 네모 폭을 바꾸면 안내 글도 고친다
    assert ("at the center of the document for a document-icon artifact (the center of its shape in the result), both rounded down from half "
            "pixels" in elements)
    # 패키지도도 모양 밖 이름이 있는 문서 아이콘 아티팩트를 받으므로 이름 쪽(요소 목록 인자 설명)과 모양 자리를 쓰는 법(relations
    # 인자 설명)을 넣는다(한 번씩)
    for module in (packagediagram, componentdiagram, deploymentdiagram):
        tool, all_ = module.TOOL, "\n".join([module.TOOL, *module.ARGS.values()])
        assert guide.PLACES_RESULT in tool and guide.NAME_SIDE in module.ARGS["elements"]
        assert SHAPE_PLACE in module.ARGS["relations"]
        assert all_.count(SHAPE_PLACE) == 1 and all_.count(guide.NAME_SIDE) == 1


def test_new_tools_tell_what_the_result_adds_to_the_places_of_their_shapes():
    # 결과 절은 자리 뒤에 덧붙는 것이 있음을 알리고, 그 꼴과 쓰는 법은 relations 인자 설명의 via(모양 자리·선이 향하는 점)와 공유
    # 줄기(종류마다 향하는 점)에 있다
    _, tools, _ = run(server.mcp)
    for name, (_, _, spec) in PLACED_TOOLS.items():
        if spec.extended:
            assert guide.places_result(spec) in tools[name].description, name
            assert (guide.place_extras(spec) != "") == (name not in ("draw_state_diagram", "draw_activity_diagram")), name
        assert guide.place_extras(spec) in tools[name].description, name
    # 패키지도: 문서 아이콘 아티팩트의 모양 자리, 패키지와 UML 1 표기 컴포넌트가 향하는 점, 상속·실체화를 함께 받는 부모의 종류마다
    # 향하는 점이 붙는다
    both = ("  After a position come, where they apply, the place of the shape without its outside name and the points lines aim at (see via "
            "and Shared trunk in relations).")
    assert guide.places_result(packagediagram.SPEC) == guide.PLACES_RESULT + "\n" + both
    via = ("The result lists after the position: " + SHAPE_PLACE + " (the place of the shape alone, for bend points around it), and "
           '"aim point x, y" for the kinds of element that lines do not aim at the center of ("package", "component_icon"; for bend points '
           "above, below or beside that point).")
    assert via in packagediagram.ARGS["relations"]
    # 클래스도: 종류마다 향하는 점만 붙는다
    class_extras = ("  After a position come, where they apply, the points the two kinds of line aim at, for a parent that both "
                    "generalization and realization lines go to (see Shared trunk in relations).")
    assert guide.place_extras(classdiagram.SPEC) == class_extras
    assert '"aim point x, y"' not in whole(tools["draw_class_diagram"])  # 클래스도에는 비켜난 점을 향하는 모양이 없다
    # 유즈케이스도: 액터의 모양 자리는 붙고, 액터·유즈케이스가 향하는 점은 가운데를 정수로 내린 점이라 붙이지 않는다. 공유 줄기는
    # 일반화 하나뿐이라 종류마다 향하는 점도 없다
    shape = ("  After a position comes, where it applies, the place of the shape without its outside name (see via in relations).")
    assert guide.places_result(usecasediagram.SPEC) == guide.PLACES_RESULT + "\n" + shape
    assert SHAPE_PLACE in usecasediagram.ARGS["relations"] and "aim point" not in whole(tools["draw_use_case_diagram"])
    # 비켜난 점을 향하는 모양도 모양 밖 이름도 공유 줄기 종류 둘도 없는 도구는 PLACES_RESULT만
    plain = boxdiagram.Spec({k: s for k, s in packagediagram.SPEC.shapes.items()
                             if not boxdiagram.aims_off_center(s) and not s.outside_name},
                            {k: t for k, t in classdiagram.RELATIONS.items() if k != "realization"}, extended=True)
    assert guide.places_result(plain) == guide.PLACES_RESULT
    assert "The result lists after the position" not in guide.relation_fields(plain)


def test_shapes_that_aim_aside_are_the_shapes_whose_lines_aim_away_from_the_middle():
    # aims_aside는 모양이 손으로 켠다 — 모든 도구의 모든 모양을 그려, 향하는 점이 모양 가운데에서 1px 넘게 비켜났는지와 맞춰 본다
    # (액터·유즈케이스는 가운데를 정수로 내린 점이라 0.5px 안이다)
    for _, _, spec in PLACED_TOOLS.values():
        for kind, shape in spec.shapes.items():
            element = {"kind": kind, "left": 0.5, "top": 0.5, **({"id": "X"} if spec.extended else {})}
            try:
                d = boxdiagram.render(spec, {spec.list_field: [{**element, "name": "X"}]})
            except InputError:  # 이름을 받지 않는 모양
                d = boxdiagram.render(spec, {spec.list_field: [element]})
            (p,) = d.layout.boxes
            l, t, r, b = p.shape_rect
            aside = abs(p.anchor[0] - (l + r) / 2) > 1 or abs(p.anchor[1] - (t + b) / 2) > 1
            assert boxdiagram.aims_off_center(shape) == aside, kind


def test_component_description_carries_the_lollipop_its_name_side_and_its_circle_place():
    # 컴포넌트도는 모양 밖 이름이 있는 제공 인터페이스 원을 받으므로 이름 쪽(바)과 모양 자리를 쓰는 법을 넣고, 연관 기본 방향은 '없음'이다
    tool, args = componentdiagram.TOOL, componentdiagram.ARGS
    for part in (guide.PLACED_ELEMENTS, guide.new_input(componentdiagram.SPEC), guide.NESTING, guide.NAME_SIDE):
        assert part in args["elements"]
    assert guide.PLACES_RESULT in tool and SHAPE_PLACE in args["relations"]
    assert 'kind "lollipop"' in args["elements"] and '"to", "from", "both" or "none" (default)' in args["relations"]


def test_component_tool_returns_the_circle_place_of_a_lollipop(tmp_path):
    elements = [{"kind": "component", "name": "Order", "left": 0, "top": 0},
                {"kind": "lollipop", "name": "OrderApi", "left": 160, "top": 14, "name_side": "right"}]
    relations = [{"kind": "association", "from": "Order", "to": "OrderApi"}]
    (r,) = run(server.mcp, ("draw_component_diagram", {"file_name": "c", "elements": elements, "relations": relations,
                                                         "out_dir": str(tmp_path)}))[2]
    assert not r.is_error and text(r).startswith("Passed"), text(r)
    assert "OrderApi (160, 14, " in text(r) and ", shape 160, 14, 20×20)" in text(r)


def test_korean_readme_always_gives_the_deployment_diagram_its_english_name():
    # 이 레포는 "배치"를 자리 잡기 뜻으로도 쓰므로, README.ko.md는 그림 이름에 늘 영어 이름을 붙인다
    korean = README_KO.read_text(encoding="utf-8")
    assert "배치도" in korean
    assert not re.search(r"배치도(?!(\*\*)?\(deployment diagram\))", korean)


def test_draws_saves_and_returns_the_check_the_boxes_and_the_image(tmp_path):
    r = draw(file_name="order", classes=ORDER, relations=PLACES, out_dir=str(tmp_path))
    assert not r.is_error
    saved = tmp_path / "order.png"
    t = text(r)
    assert t.startswith("Passed")
    assert "Box positions (left, top, width×height): Order (0, 0, 90×48), Customer (200, 0, 90×48)" in t
    with Image.open(saved) as f:
        assert t.splitlines()[-1] == f"Saved: {saved} ({f.width}×{f.height}px), input {tmp_path / 'order.cysuml.json'}"
        assert image(r).size == f.size


def test_failed_check_is_not_a_tool_error_and_still_saves(tmp_path):
    boxes = ORDER + [{"name": "Payment", "left": 100, "top": 0}]
    r = draw(file_name="order", classes=boxes, relations=PLACES, out_dir=str(tmp_path))
    assert not r.is_error
    assert text(r).startswith("Failed")
    assert (tmp_path / "order.png").exists()


def test_saves_under_diagrams_in_the_working_folder_by_default(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = draw(file_name="order", classes=ORDER)
    assert not r.is_error
    assert (tmp_path / "diagrams" / "order.png").exists()


def test_relative_out_dir_is_under_the_working_folder_and_png_suffix_is_not_doubled(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    draw(file_name="주문 모델.png", classes=ORDER, out_dir="docs/img")
    folder = tmp_path / "docs" / "img"
    assert sorted(p.name for p in folder.iterdir()) == ["주문 모델.cysuml.json", "주문 모델.png"]
    assert json.loads((folder / "주문 모델.cysuml.json").read_text(encoding="utf-8"))["file_name"] == "주문 모델"


def test_same_file_name_overwrites_the_picture_and_its_input(tmp_path):
    draw(file_name="order", classes=ORDER, out_dir=str(tmp_path))
    first = [(tmp_path / n).read_bytes() for n in ("order.png", "order.cysuml.json")]
    draw(file_name="order", classes=ORDER, relations=PLACES, out_dir=str(tmp_path))
    assert [(tmp_path / n).read_bytes() for n in ("order.png", "order.cysuml.json")] != first
    assert json.loads((tmp_path / "order.cysuml.json").read_text(encoding="utf-8"))["relations"] == PLACES


def test_unwritable_folder_is_a_clear_error(tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("")
    r = draw(file_name="order", classes=ORDER, out_dir=str(blocker / "sub"))
    assert r.is_error
    assert text(r).startswith(f"Could not save the diagram — cannot write order.png to out_dir {blocker / 'sub'} (")
    assert "in out_dir as an absolute path" in text(r)
    assert "Box positions (left, top, width×height): Order (0, 0, 90×48)" in text(r)


def test_home_of_an_unknown_user_is_an_error_not_a_folder_named_tilde(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = draw(file_name="order", classes=ORDER, out_dir="~no-such-user-for-cysuml/img")
    assert r.is_error
    assert text(r).startswith("Cannot expand the '~' in out_dir '~no-such-user-for-cysuml/img' to a home folder")
    assert list(tmp_path.iterdir()) == []


def home_of_someone(monkeypatch, home):
    """'~someone'이 home으로 풀리게 한다(Windows의 expanduser는 그 사용자가 없어도 이렇게 푼다)."""
    real, tilde = os.path.expanduser, "~someone"
    monkeypatch.setattr(os.path, "expanduser", lambda p: f"{home}{p[len(tilde):]}" if str(p).startswith(tilde) else real(p))


REST = list(dict.fromkeys(["", "/img", f"{os.sep}img"]))


@pytest.mark.parametrize("rest", REST)
def test_a_user_whose_home_folder_is_missing_is_an_error(tmp_path, monkeypatch, rest):
    home_of_someone(monkeypatch, tmp_path / "someone")
    r = draw(file_name="order", classes=ORDER, out_dir=f"~someone{rest}")
    assert r.is_error
    assert text(r).startswith(f"Cannot expand the '~' in out_dir {f'~someone{rest}'!r} to a home folder")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("rest", REST)
def test_saves_under_the_home_folder_of_a_named_user(tmp_path, monkeypatch, rest):
    home = tmp_path / "someone"
    home.mkdir()
    home_of_someone(monkeypatch, home)
    r = draw(file_name="order", classes=ORDER, out_dir=f"~someone{rest}")
    assert not r.is_error
    assert (Path(f"{home}{rest}") / "order.png").exists()


@pytest.mark.parametrize("user", ["..", ".", " ", "D:"])
def test_a_name_no_user_can_have_is_an_error(tmp_path, monkeypatch, user):
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(tmp_path))  # Windows에서는 이런 이름도 있는 폴더로 풀린다
    r = draw(file_name="order", classes=ORDER, out_dir=f"~{user}/img")
    assert r.is_error
    assert text(r).startswith(f"Cannot expand the '~' in out_dir '~{user}/img' to a home folder")
    assert list(tmp_path.iterdir()) == []


def test_own_home_folder_is_made_when_missing(tmp_path, monkeypatch):
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path / "home"))
    r = draw(file_name="order", classes=ORDER, out_dir="~/img")
    assert not r.is_error
    assert (tmp_path / "home" / "img" / "order.png").exists()


def test_own_home_folder_that_cannot_be_found_is_an_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os.path, "expanduser", lambda p: p)  # 홈 폴더를 모르면 받은 경로를 그대로 돌려준다
    r = draw(file_name="order", classes=ORDER, out_dir="~/img")
    assert r.is_error
    assert text(r).startswith("Cannot expand the '~' in out_dir '~/img' to a home folder")
    assert list(tmp_path.iterdir()) == []


def test_null_character_in_the_user_name_is_an_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = draw(file_name="order", classes=ORDER, out_dir="~a\0b/img")
    assert r.is_error
    assert text(r).startswith("Cannot expand the '~' in out_dir '~a\\x00b/img' to a home folder")
    assert list(tmp_path.iterdir()) == []


def test_unwritable_default_folder_names_the_working_folder(tmp_path, monkeypatch):
    (tmp_path / "diagrams").write_text("")
    monkeypatch.chdir(tmp_path)
    r = draw(file_name="order", classes=ORDER)
    assert r.is_error
    assert f"the default folder {tmp_path / 'diagrams'} (diagrams/ under the server's working folder)" in text(r)


def test_null_character_in_out_dir_is_a_clear_error(tmp_path):
    r = draw(file_name="order", classes=ORDER, out_dir=str(tmp_path) + "/a\0b")
    assert r.is_error
    assert text(r).startswith("Could not save the diagram — cannot write order.png to out_dir ")
    assert list(tmp_path.iterdir()) == []


def test_blank_out_dir_means_the_default_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    draw(file_name="order", classes=ORDER, out_dir="   ")
    assert [p.name for p in tmp_path.iterdir()] == ["diagrams"]
    assert (tmp_path / "diagrams" / "order.png").exists()


@pytest.mark.parametrize("in_the_way", ["order.png", "order.cysuml.json"])
def test_a_folder_in_the_way_of_either_file_is_an_error_and_writes_nothing(tmp_path, in_the_way):
    (tmp_path / in_the_way).mkdir()
    r = draw(file_name="order", classes=ORDER, out_dir=str(tmp_path))
    assert r.is_error
    assert text(r).startswith(f"Could not save the diagram — there is a folder named {in_the_way} in out_dir {tmp_path}. Move "
                              "that folder or give another file_name.\n")
    assert [p.name for p in tmp_path.iterdir()] == [in_the_way]
    assert list((tmp_path / in_the_way).iterdir()) == []


def test_saving_leaves_only_the_png_and_its_input(tmp_path):
    draw(file_name="order", classes=ORDER, out_dir=str(tmp_path))
    draw(file_name="order", classes=ORDER, relations=PLACES, out_dir=str(tmp_path))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["order.cysuml.json", "order.png"]


# ---------------------------------------------------------------- 입력 파일(그림 옆 .cysuml.json)


def saved_input(folder, name):
    return json.loads((folder / f"{name}.cysuml.json").read_text(encoding="utf-8"))


def test_the_saved_input_as_it_is_draws_the_same_picture_with_every_tool(tmp_path):
    blocks = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", README.read_text(encoding="utf-8"), re.S)]
    examples = [b for b in blocks if "file_name" in b]
    assert {EXAMPLES[b["file_name"]] for b in examples} == {t[0] for t in TOOLS}
    first, again, bare = tmp_path / "first", tmp_path / "again", tmp_path / "bare"
    for b in examples:
        tool, name = EXAMPLES[b["file_name"]], b["file_name"]
        run(server.mcp, (tool, {**b, "out_dir": str(first)}))
        record = saved_input(first, name)
        assert record == {"tool": tool, **b, "scale": SCALE}
        without_tool = {k: v for k, v in record.items() if k != "tool"}
        (r, r2) = run(server.mcp, (record["tool"], {**record, "out_dir": str(again)}),
                      (record["tool"], {**without_tool, "out_dir": str(bare)}))[2]
        assert not r.is_error and not r2.is_error
        for ext in ("png", "cysuml.json"):
            assert (again / f"{name}.{ext}").read_bytes() == (first / f"{name}.{ext}").read_bytes(), (name, ext)
            assert (bare / f"{name}.{ext}").read_bytes() == (first / f"{name}.{ext}").read_bytes(), (name, ext)


def test_the_saved_input_keeps_what_was_given_and_nothing_about_the_folder(tmp_path):
    names = [{"name": "주문", "left": 0, "top": 0}]
    draw(file_name="한글", classes=json.dumps(names), out_dir=str(tmp_path), scale=2)
    raw = (tmp_path / "한글.cysuml.json").read_text(encoding="utf-8")
    assert json.loads(raw) == {"tool": "draw_class_diagram", "file_name": "한글", "classes": names, "scale": 2}
    assert "주문" in raw and raw.endswith("}\n")  # 한글을 이스케이프하지 않고, 끝에 줄바꿈
    assert str(tmp_path) not in raw
    draw_seq(file_name="seq", participants=PEOPLE, frames=None, out_dir=str(tmp_path), scale=SCALE)
    assert saved_input(tmp_path, "seq") == {"tool": "draw_sequence_diagram", "file_name": "seq", "participants": PEOPLE,
                                            "scale": SCALE}  # 기본값이어도 넣는다


def test_nothing_is_saved_when_the_input_is_wrong_or_too_big(tmp_path):
    draw(file_name="order", classes=[{"name": "A", "left": "x", "top": 0}], out_dir=str(tmp_path))
    draw(file_name="far", classes=[{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 100_000, "top": 0}],
         out_dir=str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_the_input_file_puts_one_item_on_a_line_like_the_readme(tmp_path):
    bent = [{**PLACES[0], "via": [[120, 40], [120, 200]]}]
    draw(file_name="order", classes=ORDER, relations=bent, out_dir=str(tmp_path))
    assert (tmp_path / "order.cysuml.json").read_text(encoding="utf-8") == (
        '{\n'
        '  "tool": "draw_class_diagram",\n'
        '  "file_name": "order",\n'
        '  "classes": [\n'
        '    {"name": "Order", "left": 0, "top": 0},\n'
        '    {"name": "Customer", "left": 200, "top": 0}\n'
        '  ],\n'
        '  "relations": [\n'
        '    {"kind": "association", "from": "Order", "to": "Customer", "name": "places", "via": [[120, 40], [120, 200]]}\n'
        '  ],\n'
        f'  "scale": {SCALE}\n'
        '}\n')
    draw(file_name="order", classes=ORDER, relations=[], out_dir=str(tmp_path))
    assert '  "relations": [],\n' in (tmp_path / "order.cysuml.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("given", ["order.cysuml.json", "order.png"])
def test_a_file_name_ending_in_a_saved_file_suffix_names_the_same_pair(tmp_path, given):
    draw(file_name=given, classes=ORDER, out_dir=str(tmp_path))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["order.cysuml.json", "order.png"]
    assert saved_input(tmp_path, "order")["file_name"] == "order"


def test_a_json_file_of_another_tool_with_the_same_name_is_left_alone(tmp_path):
    # 입력 파일 끝이 .cysuml.json이라 package.json 같은 다른 도구의 파일과 이름이 겹치지 않는다
    other = tmp_path / "package.json"
    other.write_text('{"name": "my-app", "version": "1.0.0"}')
    r = draw(file_name="package", classes=ORDER, out_dir=str(tmp_path))
    assert not r.is_error
    assert other.read_text() == '{"name": "my-app", "version": "1.0.0"}'
    assert sorted(p.name for p in tmp_path.iterdir()) == ["package.cysuml.json", "package.json", "package.png"]


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="Windows와 root는 권한을 빼도 연다")
def test_a_folder_that_cannot_be_searched_is_a_write_error(tmp_path):
    folder = tmp_path / "img"
    folder.mkdir()
    folder.chmod(0o600)  # 읽고 쓸 수는 있지만 안의 파일을 찾지 못한다
    try:
        r = draw(file_name="order", classes=ORDER, out_dir=str(folder))
    finally:
        folder.chmod(0o755)
    assert r.is_error
    assert text(r).startswith(f"Could not save the diagram — cannot write order.png to out_dir {folder} (Permission denied). ")
    assert list(folder.iterdir()) == []


def failing_replace(monkeypatch, suffix):
    real = os.replace

    def replace(src, dst):
        if str(dst).endswith(suffix):
            raise PermissionError(1, "Operation not permitted")
        real(src, dst)
    monkeypatch.setattr(server.os, "replace", replace)


def test_a_picture_that_cannot_be_put_in_place_leaves_both_files_as_they_were(tmp_path, monkeypatch):
    draw(file_name="order", classes=ORDER, out_dir=str(tmp_path))
    before = [(tmp_path / n).read_bytes() for n in ("order.png", "order.cysuml.json")]
    failing_replace(monkeypatch, ".png")  # Windows에서 뷰어가 PNG를 잡고 있을 때
    r = draw(file_name="order", classes=ORDER, relations=PLACES, out_dir=str(tmp_path))
    assert r.is_error
    assert text(r).startswith(f"Could not save the diagram — cannot write order.png to out_dir {tmp_path} (Operation not "
                              "permitted). ")
    assert [(tmp_path / n).read_bytes() for n in ("order.png", "order.cysuml.json")] == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["order.cysuml.json", "order.png"]  # 임시 파일도 남지 않는다


@pytest.mark.parametrize("before, removable, left, names", [
    (False, True, "There is no order.cysuml.json", ["order.png"]),
    (True, True, "The earlier order.cysuml.json did not match this diagram, so it was deleted", ["order.png"]),
    (True, False, "The earlier order.cysuml.json is still there and does not match this diagram (it could not be deleted)",
     ["order.cysuml.json", "order.png"]),
], ids=["no-input-before", "stale-removed", "stale-kept"])
def test_when_only_the_picture_is_put_in_place_the_old_input_file_is_removed(tmp_path, monkeypatch, before, removable, left,
                                                                              names):
    if before:
        draw(file_name="order", classes=ORDER, out_dir=str(tmp_path))
    old_png = (tmp_path / "order.png").read_bytes() if before else None
    failing_replace(monkeypatch, ".cysuml.json")
    if not removable:
        real = Path.unlink

        def unlink(self, missing_ok=False):
            if self.name == "order.cysuml.json":
                raise PermissionError(1, "Operation not permitted")
            real(self, missing_ok)
        monkeypatch.setattr(Path, "unlink", unlink)
    r = draw(file_name="order", classes=ORDER, relations=PLACES, out_dir=str(tmp_path))
    assert r.is_error
    assert text(r).startswith(f"Could not save the input file — the diagram order.png was written to out_dir {tmp_path}, but "
                              f"order.cysuml.json could not be written (Operation not permitted). {left}. Remove what blocks it "
                              "and draw again with the same input.\n")
    assert sorted(p.name for p in tmp_path.iterdir()) == names  # 임시 파일도 남지 않는다
    assert (tmp_path / "order.png").read_bytes() != old_png


def test_an_input_that_cannot_be_encoded_is_still_valid_json():
    raw = server._record("draw_class_diagram", "a", {"classes": [{"name": "A\ud800"}]}, SCALE)
    assert b"\\ud800" in raw
    assert json.loads(raw)["classes"][0]["name"] == "A\ud800"


def test_calls_saving_the_same_name_at_the_same_time_leave_a_matching_pair(tmp_path, monkeypatch):
    # 관계가 있는 부름(하나뿐이고 먼저 그린다)이 그림을 바꿔 넣고 입력 파일을 바꿔 넣기 전에 오래 멈춘다. 저장을 한 번에 하나씩
    # 하지 않으면 그 사이 뒤 부름들이 두 파일을 다 바꿔 넣고, 마지막에 그 부름의 입력 파일이 뒤 부름의 그림과 짝지어진다. 멈출 부름은
    # 순서가 아니라 내용으로 고른다 — 느린 기계에서 그리는 순서가 바뀌어도 관계 없는 부름끼리만 멈춰 경합을 놓치지 않게
    real = os.replace

    def replace(src, dst):
        if str(dst).endswith(".cysuml.json") and b'"places"' in Path(src).read_bytes():
            time.sleep(0.3)
        real(src, dst)
    monkeypatch.setattr(server.os, "replace", replace)

    async def go():
        async with Client(server.mcp) as c:
            async def one(i):
                await anyio.sleep(0.05 if i else 0)  # 첫 부름이 먼저 그린다
                await c.call_tool("draw_class_diagram", {"file_name": "same", "classes": ORDER,
                                                         "relations": [] if i else PLACES, "out_dir": str(tmp_path)})
            async with anyio.create_task_group() as tg:
                for i in range(8):
                    tg.start_soon(one, i)
    anyio.run(go)
    monkeypatch.undo()
    record = saved_input(tmp_path, "same")
    again = tmp_path / "again"
    run(server.mcp, ("draw_class_diagram", {**record, "out_dir": str(again)}))
    assert (again / "same.png").read_bytes() == (tmp_path / "same.png").read_bytes()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["again", "same.cysuml.json", "same.png"]


def test_every_tool_and_the_instructions_tell_about_the_input_file():
    instructions, tools, _ = run(server.mcp)
    assert instructions.count(guide.SAVED_INPUT) == 1
    for name, tool in tools.items():
        assert tool.description.count(guide.SAVED) == 1 and guide.INPUT_SUFFIX in guide.SAVED, name
        assert tool.description.count(guide.IMAGE_RESULT) == 1, name
        file_name = arg(tool, "file_name")  # 저장한 입력으로 다시 그리는 법은 file_name 인자 설명에 있다
        assert guide.INPUT_SUFFIX in file_name and "existing files are overwritten" in file_name, name
        assert "To change an existing diagram, read its input file" in file_name, name


@pytest.mark.parametrize("name, problem", [
    ("", "is empty"),
    (" .png ", "is empty"),
    ("docs/order", "'/'"),
    ("a\\b", "'\\\\'"),
    ("tab\there", "'\\t'"),
    (".hidden", "cannot start with a dot (.)"),
    ("가" * 67, "is too long"),
])
def test_bad_file_name_is_an_input_error_and_nothing_is_written(tmp_path, monkeypatch, name, problem):
    monkeypatch.chdir(tmp_path)
    r = draw(file_name=name, classes=ORDER)
    assert r.is_error
    assert text(r).startswith("Input error — 1 problem\n- ") and problem in text(r)
    assert list(tmp_path.iterdir()) == []


def test_input_errors_come_back_with_their_place_and_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = draw(file_name="order", classes=[{"name": "A", "left": "x", "top": 0}],
             relations=[{"kind": "association", "from": "A", "to": "B"}])
    assert r.is_error
    assert text(r).splitlines() == [
        "Input error — 2 problems",
        "- classes[0].left: must be a number (got 'x')",
        "- relations[0].to: no box has the name 'B' (existing boxes: 'A')",
    ]
    assert list(tmp_path.iterdir()) == []


def test_a_bad_file_name_comes_back_with_the_other_input_errors(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = draw(file_name="docs/order", classes=[{"name": "A", "left": "x", "top": 0}])
    assert r.is_error
    lines = text(r).splitlines()
    assert lines[0] == "Input error — 2 problems"
    assert lines[1].startswith("- file_name has characters that cannot be used in a file name: '/'")
    assert lines[2] == "- classes[0].left: must be a number (got 'x')"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("args, problems", [
    ({"classes": "nope"}, ["classes: must be a list (got 'nope')"]),
    ({"classes": ["A"], "relations": {"kind": "association"}},
     ["classes[0]: must be an object (got 'A')", "relations: must be a list (got {'kind': 'association'})"]),
])
def test_classes_and_relations_of_the_wrong_shape_come_back_from_the_reader(tmp_path, args, problems):
    r = draw(**{"file_name": "order", "out_dir": str(tmp_path), **args})
    assert r.is_error
    assert text(r).splitlines() == [f"Input error — {plural(len(problems), 'problem')}"] + [f"- {p}" for p in problems]
    assert list(tmp_path.iterdir()) == []


def test_classes_sent_as_a_json_string_still_draw(tmp_path):
    r = draw(file_name="order", classes=json.dumps(ORDER), relations=json.dumps(PLACES), out_dir=str(tmp_path))
    assert not r.is_error
    assert (tmp_path / "order.png").exists()


def test_scale_below_the_least_is_a_tool_error(tmp_path):
    r = draw(file_name="order", classes=ORDER, out_dir=str(tmp_path), scale=0.1)
    assert r.is_error
    assert list(tmp_path.iterdir()) == []


def test_too_big_to_draw_is_an_error_with_the_check_and_nothing_is_saved(tmp_path):
    far = [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 100_000, "top": 0}]
    r = draw(file_name="far", classes=far, out_dir=str(tmp_path))
    assert r.is_error
    t = text(r)
    assert t.startswith("Too large — no PNG was drawn")
    assert f"too large to render as PNG at scale {SCALE:g}" in t
    assert "Box positions" in t
    assert list(tmp_path.iterdir()) == []


def test_big_image_is_shrunk_for_the_answer_but_saved_at_full_size(tmp_path):
    wide = [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 1200, "top": 0}]
    r = draw(file_name="wide", classes=wide, out_dir=str(tmp_path))
    shown = image(r)
    with Image.open(tmp_path / "wide.png") as f:
        full = f.size
    assert full[0] > server.MAX_IMAGE_EDGE
    assert shown.width == server.MAX_IMAGE_EDGE
    assert shown.height == round(full[1] * server.MAX_IMAGE_EDGE / full[0])
    assert f"shrunk to {server.MAX_IMAGE_EDGE}px on its long side ({shown.width}×{shown.height}px)" in text(r)


def test_scale_changes_the_saved_size(tmp_path):
    big = draw(file_name="big", classes=ORDER, out_dir=str(tmp_path))
    small = draw(file_name="small", classes=ORDER, out_dir=str(tmp_path), scale=0.8)
    assert not small.is_error
    assert image(small).width < image(big).width


def test_calls_at_the_same_time_all_draw(tmp_path):
    async def go():
        async with Client(server.mcp) as c:
            results = {}

            async def one(i):
                results[i] = await c.call_tool("draw_class_diagram", {
                    "file_name": f"d{i}", "classes": ORDER, "relations": PLACES, "out_dir": str(tmp_path)})
            async with anyio.create_task_group() as tg:
                for i in range(4):
                    tg.start_soon(one, i)
            return results
    results = anyio.run(go)
    assert not any(r.is_error for r in results.values())
    assert len({(tmp_path / f"d{i}.png").read_bytes() for i in range(4)}) == 1


# README 그림 — 그림 PNG는 Pillow·FreeType 버전에 따라 글자 가장자리 픽셀이 달라질 수 있어 바이트로 견주지 않고, 그린 입력과 검사 결과를 본다.
# 예시·전후 그림을 읽는 법과 그 목록은 그림을 다시 그리는 스크립트의 것을 쓴다
REDRAW = "uv run python scripts/readme_images.py"


@pytest.fixture(scope="module")
def readme_images():
    """scripts/readme_images.py 모듈. 스크립트가 깨져도 이 파일의 다른 테스트는 돌게 테스트 안에서 불러온다."""
    spec = importlib.util.spec_from_file_location("readme_images", README.parent / "scripts" / "readme_images.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_readme_examples_draw_pass_and_match_their_pictures(tmp_path, readme_images):
    blocks = [json.loads(b) for path in (README, README_KO)
              for b in re.findall(r"```json\n(.*?)```", path.read_text(encoding="utf-8"), re.S)]
    everywhere = sorted(b["file_name"] for b in blocks if "file_name" in b)
    examples = readme_images.readme_examples()  # 그림 스크립트는 README.md의 첫 ## 제목 뒤에서만 읽는다 — 그 밖에 둔 예시는 그리지 못한다
    assert sorted(b["file_name"] for _, b in examples) == everywhere == sorted(EXAMPLES)
    results = run(server.mcp, *[(tool, {**b, "out_dir": str(tmp_path)}) for tool, b in examples])[2]
    for (tool, b), r in zip(examples, results, strict=True):
        assert tool == EXAMPLES[b["file_name"]], b["file_name"]
        assert not r.is_error and text(r).startswith("Passed"), text(r)
        saved = readme_images.IMAGES / f"{b['file_name']}.cysuml.json"
        expected = {"tool": tool, "scale": SCALE, **b}
        assert saved.is_file() and json.loads(saved.read_text(encoding="utf-8")) == expected, \
            f"README.md 예시 {b['file_name']}의 그림이 지금 예시로 그린 것이 아니다 — {REDRAW}로 다시 그린다"


def test_readme_before_after_pictures_fail_and_pass_as_the_readme_says(tmp_path, readme_images):
    calls = [(tool, {**args, "out_dir": str(tmp_path)}) for tool, args in readme_images.before_after()]
    for (name, passes), (_, args), r in zip(readme_images.BEFORE_AFTER.items(), calls, run(server.mcp, *calls)[2], strict=True):
        assert not r.is_error and text(r).startswith("Passed") == passes, (name, text(r))
        if not passes:
            assert text(r).startswith("Failed — 1 problem"), (name, text(r))  # README가 "이 한 건으로"·"on exactly this"라고 적었다
            crossing = [re.sub(r"^\d+\. ", "", line) for line in text(r).splitlines() if "A line passes through a box" in line]
            assert crossing, (name, text(r))
            # 가려지는 선의 꺾는 점이 관계 이름 자리를 정한다(스크립트 머리말). README는 이름이 출발 상자와 가린 상자를 잇는 것처럼
            # 보인다고 설명하므로, 그린 결과에서 이름이 선이 가린 상자에 들어가기 전 토막에 앉았는지(그 토막과 앞 토막들이 모두 가린
            # 상자 밖), 그리고 그 토막의 가운데쯤(가운데 3분의 1)에 있는지 본다
            index = int(re.search(r"relations\[(\d+)\]", crossing[0]).group(1))
            drawing = classdiagram.render({k: args[k] for k in ("classes", "relations")}, args.get("scale", SCALE))
            x0, y0, x1, y1 = drawing.layout.by_key[re.search(r"box (\S+) \(", crossing[0]).group(1)].rect
            placed = drawing.layout.relations[index]
            (label,) = [x for x in placed.labels if x.role == "name"]
            assert label.segment is not None, f"{name}: 관계 이름이 선 위에 얹히지 않았다"

            def covered(k):
                (px, py), (qx, qy) = placed.points[k], placed.points[k + 1]
                return x0 < (px + qx) / 2 < x1 and y0 < (py + qy) / 2 < y1

            assert not covered(label.segment), f"{name}: 관계 이름이 가린 상자 밑 토막에 앉았다"
            assert not any(covered(k) for k in range(label.segment)), f"{name}: 관계 이름이 가린 상자를 지난 뒤 토막에 앉았다"
            (px, py), (qx, qy) = placed.points[label.segment], placed.points[label.segment + 1]
            t = ((label.x - px) * (qx - px) + (label.y - py) * (qy - py)) / ((qx - px) ** 2 + (qy - py) ** 2)
            assert 1 / 3 <= t <= 2 / 3, f"{name}: 관계 이름이 앉은 토막의 가운데에서 벗어났다(토막 위 자리 {t:.2f})"
            # 두 README 모두 첫 배치 그림 앞에 이 항목을 그대로 옮겨 보여 준다(README.ko.md도 결과는 영어 그대로)
            readme = README_KO if name.endswith("-ko") else README
            assert f"> {crossing[0]}" in readme.read_text(encoding="utf-8"), \
                f"{readme.name}가 옮긴 검사 결과가 지금 결과와 다르다: {crossing[0]}"


def test_readme_before_after_english_and_korean_pictures_share_one_layout(readme_images):
    # README.md와 README.ko.md는 같은 상자 이동을 말하므로, 글자(이름·속성·연산)만 다르고 나머지 입력은 같아야 한다.
    # 글자 칸은 개수나 상자 번호로 바꾸고 나머지는 통째로 견준다
    def layout(name):
        record = json.loads((readme_images.IMAGES / f"{name}.cysuml.json").read_text(encoding="utf-8"))
        index = {c["name"]: i for i, c in enumerate(record["classes"])}
        boxes = [{**{k: v for k, v in c.items() if k not in ("name", "attributes", "operations")},
                  "attributes": len(c.get("attributes", [])), "operations": len(c.get("operations", []))}
                 for c in record["classes"]]
        lines = [{**{k: v for k, v in r.items() if k != "name"}, "from": index[r["from"]], "to": index[r["to"]],
                  "name": "name" in r} for r in record["relations"]]
        rest = {k: v for k, v in record.items() if k not in ("file_name", "classes", "relations")}
        return boxes, lines, rest

    pairs = [(name.removesuffix("-ko"), name) for name in readme_images.BEFORE_AFTER if name.endswith("-ko")]
    assert pairs
    for english, korean in pairs:
        assert layout(english) == layout(korean), f"{english}와 {korean}의 배치가 다르다"


def test_readme_pictures_exist_and_cover_every_example(readme_images):
    base = "https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/"
    badges = {"https://glama.ai/mcp/servers/yschoi9733/cysUML/badges/score.svg",  # Glama와 GitHub이 그려 주는 배지라 docs/images/ 밖에 있다
              "https://github.com/yschoi9733/cysUML/actions/workflows/test.yml/badge.svg?branch=main&event=push"}
    korean = [n for n in readme_images.BEFORE_AFTER if n.endswith("-ko")]
    english = [n for n in [*EXAMPLES, *readme_images.BEFORE_AFTER] if n not in korean]
    for path, needed in ((README, [*english, COMPARE]), (README_KO, [*korean, f"{COMPARE}-ko"])):
        links = [link for link in re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", path.read_text(encoding="utf-8")) if link not in badges]
        # README.md는 PyPI에도 실려 절대 주소라야 그림이 나온다. README.ko.md도 같은 꼴로 맞춘다
        assert all(link.startswith(base) for link in links), [link for link in links if not link.startswith(base)]
        names = [link.removeprefix(base) for link in links]
        missing, extra = {f"{n}.png" for n in needed} - set(names), set(names) - {f"{n}.png" for n in needed}
        assert not missing and not extra, f"{path.name}에 빠진 그림 {sorted(missing)}, 없어야 할 그림 {sorted(extra)}"
        for name in names:
            redraw = COMPARE_REDRAW if name.startswith(COMPARE) else REDRAW
            assert (readme_images.IMAGES / name).is_file(), f"{path.name}가 가리키는 docs/images/{name}이 없다 — {redraw}로 그린다"
    expected = {f"{n}{ext}" for n in [*EXAMPLES, *readme_images.BEFORE_AFTER] for ext in (".png", ".cysuml.json")}
    expected |= {f"{COMPARE}{ext}" for ext in (".png", "-ko.png", ".puml", ".mmd", ".cysuml.json")}
    kept = {p.name for p in readme_images.IMAGES.iterdir() if not p.name.startswith(".")}
    assert kept == expected, f"docs/images/에 쓰지 않는 파일 {sorted(kept - expected)}, 빠진 파일 {sorted(expected - kept)}"


# README 맨 위 비교 그림 — PlantUML·Mermaid가 있어야 그려서 CI에서는 다시 그리지 않는다. 세 도구의 입력이 같은 모델인지와
# cysUML 칸의 입력이 지금도 검사에 합격하는지만 본다
COMPARE = "vs-auto-layout"
COMPARE_REDRAW = "uv run python scripts/compare_images.py <plantuml.jar> <mermaid-cli를 설치한 폴더>"


def test_readme_comparison_inputs_describe_one_model(readme_images):
    record = json.loads((readme_images.IMAGES / f"{COMPARE}.cysuml.json").read_text(encoding="utf-8"))
    puml = (readme_images.IMAGES / f"{COMPARE}.puml").read_text(encoding="utf-8")
    mmd = (readme_images.IMAGES / f"{COMPARE}.mmd").read_text(encoding="utf-8")
    # 클래스는 이름·추상 여부·속성·연산이 같아야 하고, 선언 순서가 자동 배치를 바꿀 수 있어 순서까지 같게 둔다.
    # Mermaid는 추상을 <<abstract>> 줄로, 연산의 반환형을 `+total() Money`처럼 쌍점 없이 적는다
    classes = [(c["name"], c.get("kind") == "abstract", c.get("attributes", []) + c.get("operations", []))
               for c in record["classes"]]
    assert [(name, bool(abstract), [line.strip() for line in body.splitlines()])
            for abstract, name, body in re.findall(r"^(abstract )?class (\w+) \{\n(.*?)^\}", puml, re.M | re.S)] == classes
    mermaid = []
    for name, body in re.findall(r"^\s*class (\w+) \{\n(.*?)^\s*\}", mmd, re.M | re.S):
        lines = [line.strip() for line in body.splitlines()]
        members = [re.sub(r"\) (\w+)$", r"): \1", line) for line in lines if line != "<<abstract>>"]
        mermaid.append((name, "<<abstract>>" in lines, members))
    assert mermaid == classes
    # 관계는 양 끝·종류·다중도·이름까지 같아야 한다. PlantUML과 Mermaid는 관계를 같은 글로 적는다 — `A "1" --> "0..*" B : 이름`은
    # A에서 B로 가는 연관, `*-->`는 A 쪽 마름모와 B 쪽 화살촉의 합성, `<|--`는 B에서 A로 가는 일반화다
    kinds = {"-->": "association", "*-->": "composition", "<|--": "generalization"}
    expected = [(r["kind"], r["from"], r["to"], r.get("from_multiplicity"), r.get("to_multiplicity"), r.get("name"))
                for r in record["relations"]]
    for source in (puml, mmd):
        relations = []
        for line in (line.strip() for line in source.splitlines() if "--" in line):
            match = re.fullmatch(r'(\w+)(?: "([^"]+)")? (\S+)(?: "([^"]+)")? (\w+)(?: : (\w+))?', line)
            assert match and match[3] in kinds, f"이 테스트가 읽지 못하는 관계 줄: {line}"
            a, ma, arrow, mb, b, name = match.groups()
            if kinds[arrow] == "generalization":
                a, b, ma, mb = b, a, mb, ma
            relations.append((kinds[arrow], a, b, ma, mb, name))
        assert relations == expected


def test_readme_comparison_cysuml_input_passes_the_check(tmp_path, readme_images):
    record = json.loads((readme_images.IMAGES / f"{COMPARE}.cysuml.json").read_text(encoding="utf-8"))
    assert record["file_name"] == COMPARE
    r = run(server.mcp, (record.pop("tool"), {**record, "out_dir": str(tmp_path)}))[2][0]
    assert not r.is_error and text(r).startswith("Passed"), text(r)


def test_readme_section_links_point_at_real_headings():
    def anchors(path):
        prose = re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.M | re.S)
        return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", prose, re.M)}

    for path in (README, README_KO):
        links = re.findall(r"\]\((README\.md)?#([^)]+)\)", path.read_text(encoding="utf-8"))
        assert links, f"{path.name}에서 절 링크를 찾지 못했다 — 링크를 뺐으면 이 테스트도 고친다"
        for name, anchor in links:
            target = path.with_name(name) if name else path
            assert anchor in anchors(target), f"{path.name}가 {target.name}에 없는 절을 가리킨다: #{anchor}"


def test_readmes_link_to_each_other():
    readme = README.read_text(encoding="utf-8")
    assert "](https://github.com/yschoi9733/cysUML/blob/main/README.ko.md)" in readme
    assert "](README.md)" in README_KO.read_text(encoding="utf-8")
    relative = re.findall(r"\]\((?!https?://|#)([^)]*)\)", readme)
    assert not relative, f"PyPI는 README.md의 상대 경로 링크를 열지 못한다 — 절대 주소로 바꾼다: {relative}"


def test_command_serves_over_stdio(tmp_path):
    params = StdioServerParameters(command=sys.executable, args=["-m", "cysuml"], cwd=str(tmp_path))
    _, tools, results = run(params, CLASS, SEQUENCE)
    assert {"draw_class_diagram", "draw_sequence_diagram"} <= set(tools)
    assert not any(r.is_error for r in results)
    assert sorted(p.name for p in (tmp_path / "diagrams").iterdir()) == ["checkout.cysuml.json", "checkout.png", "order.cysuml.json",
                                                                          "order.png"]


# ---------------------------------------------------------------- 교류도


def test_draws_a_sequence_diagram_and_returns_the_check_and_the_image_without_box_places(tmp_path):
    r = draw_seq(file_name="checkout", participants=PEOPLE, messages=TALKS, frames=CHECKS,
                 notes=["결제는 카드만 받는다"], out_dir=str(tmp_path))
    assert not r.is_error
    lines = text(r).splitlines()
    assert lines[0] == sequencecheck.Report.PASSED
    assert lines[1].startswith("Notice — diagram size: ")
    saved = tmp_path / "checkout.png"
    with Image.open(saved) as f:
        assert lines[2:] == [f"Saved: {saved} ({f.width}×{f.height}px), input {tmp_path / 'checkout.cysuml.json'}"]
        assert image(r).size == f.size


def test_participants_alone_draw(tmp_path):
    r = draw_seq(file_name="alone", participants=PEOPLE, out_dir=str(tmp_path))
    assert not r.is_error
    assert (tmp_path / "alone.png").exists()


def test_null_sequence_lists_are_not_given(tmp_path):
    r = draw_seq(file_name="checkout", participants=PEOPLE, messages=TALKS, frames=None, notes=None,
                 out_dir=str(tmp_path))
    assert not r.is_error


def test_sequence_input_errors_come_back_with_their_place_and_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = draw_seq(file_name="docs/checkout", participants=PEOPLE,
                 messages=[{"from": "Shop", "to": "Bank", "name": "pay()"},
                           {"from": "Shop", "to": "Shop", "kind": "reply"}],
                 frames=[{"kind": "opt", "first": 0, "last": 5}], notes=[""])
    assert r.is_error
    lines = text(r).splitlines()
    assert lines[0] == "Input error — 5 problems"
    assert lines[1].startswith("- file_name has characters that cannot be used in a file name: '/'")
    assert lines[2] == "- messages[0].to: no participant is named 'Bank' (existing participants: 'Customer', 'Shop', 'Payment')"
    assert lines[3].startswith("- messages[1]: a reply to itself ('Shop') is not accepted")
    assert lines[4] == "- frames[0].last: must be between 0 and 1 (got 5)"
    assert lines[5] == "- notes[0]: is empty"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("args, problem", [
    ({"participants": "nope"}, "participants: must be a list (got 'nope')"),
    ({"participants": None}, "participants: must be a list (got None)"),
    ({"participants": PEOPLE, "notes": "메모"}, "notes: must be a list (got '메모')"),
])
def test_sequence_lists_of_the_wrong_shape_come_back_from_the_reader(tmp_path, args, problem):
    r = draw_seq(**{"file_name": "checkout", "out_dir": str(tmp_path), **args})
    assert r.is_error
    assert text(r).splitlines() == ["Input error — 1 problem", f"- {problem}"]
    assert list(tmp_path.iterdir()) == []


def test_sequence_lists_sent_as_json_strings_still_draw(tmp_path):
    r = draw_seq(file_name="checkout", participants=json.dumps(PEOPLE), messages=json.dumps(TALKS),
                 frames=json.dumps(CHECKS), notes=json.dumps(["메모"]), out_dir=str(tmp_path))
    assert not r.is_error
    assert (tmp_path / "checkout.png").exists()


def test_a_failed_sequence_check_says_it_is_a_cysuml_bug_and_still_saves(tmp_path, monkeypatch):
    finding = Finding("text_on_bar", ("messages[1]",), (0, 0, 10, 10), "Text hides an activation bar.", sequencecheck.TEXT_HINT)
    monkeypatch.setattr(sequencecheck, "find", lambda layout: (finding,))
    r = draw_seq(file_name="checkout", participants=PEOPLE, messages=TALKS, out_dir=str(tmp_path))
    assert not r.is_error
    lines = text(r).splitlines()
    assert lines[0] == "Failed — 1 problem" + sequencecheck.Report.FAILED
    assert lines[1] == f"1. Text hides an activation bar. {sequencecheck.TEXT_HINT}"
    assert (tmp_path / "checkout.png").exists()


def _layout_bug(diagram):
    raise sequencediagram.LayoutError("layout bug: test")


def test_a_layout_bug_is_an_error_with_a_way_around_and_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.setattr(sequencediagram, "layout", _layout_bug)
    r = draw_seq(file_name="checkout", participants=PEOPLE, messages=TALKS, out_dir=str(tmp_path))
    assert r.is_error
    assert text(r) == ("Could not lay out the sequence diagram — layout bug: test. No files were saved. The input is valid, but "
                       f"cysUML could not find a layout; to work around it, {server.SEQUENCE_WAY_AROUND}.")
    assert server.SEQUENCE_WAY_AROUND in server.SEQUENCE_FLOW
    assert list(tmp_path.iterdir()) == []


def test_another_runtime_error_is_not_told_as_a_layout_bug(tmp_path, monkeypatch):
    def broken(diagram):
        raise RuntimeError("a mistake in the code")
    monkeypatch.setattr(sequencediagram, "layout", broken)
    r = draw_seq(file_name="checkout", participants=PEOPLE, messages=TALKS, out_dir=str(tmp_path))
    assert r.is_error
    assert "Could not lay out" not in text(r)
    assert list(tmp_path.iterdir()) == []


def test_a_bad_file_name_is_told_before_a_layout_bug(tmp_path, monkeypatch):
    monkeypatch.setattr(sequencediagram, "layout", _layout_bug)
    r = draw_seq(file_name="", participants=PEOPLE, out_dir=str(tmp_path))
    assert r.is_error
    assert text(r).splitlines() == ["Input error — 1 problem", "- file_name is empty"]


def test_a_sequence_too_big_to_draw_is_an_error_with_the_check_and_nothing_is_saved(tmp_path):
    r = draw_seq(file_name="huge", participants=PEOPLE, messages=TALKS, out_dir=str(tmp_path), scale=40)
    assert r.is_error
    lines = text(r).splitlines()
    assert lines[0] == "Too large — no PNG was drawn and no files were saved."
    assert lines[1] == sequencecheck.Report.PASSED
    assert lines[2].endswith(f"too large to render as PNG at scale 40 — {sequencecheck.Report.SHRINK}")
    assert len(lines) == 3
    assert list(tmp_path.iterdir()) == []


def test_a_sequence_that_cannot_be_saved_is_an_error_with_the_check(tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("")
    r = draw_seq(file_name="checkout", participants=PEOPLE, messages=TALKS, out_dir=str(blocker / "sub"))
    assert r.is_error
    lines = text(r).splitlines()
    assert lines[0].startswith(f"Could not save the diagram — cannot write checkout.png to out_dir {blocker / 'sub'} (")
    assert lines[1:3] == ["", sequencecheck.Report.PASSED]
    assert len(lines) == 4


def test_a_long_sequence_is_shrunk_for_the_answer_but_saved_at_full_size(tmp_path):
    talks = [{"from": "Customer", "to": "Shop", "name": f"step{i}()"} for i in range(40)]
    r = draw_seq(file_name="long", participants=PEOPLE, messages=talks, out_dir=str(tmp_path))
    assert not r.is_error
    with Image.open(tmp_path / "long.png") as f:
        full = f.size
    assert full[1] > server.MAX_IMAGE_EDGE
    assert image(r).height == server.MAX_IMAGE_EDGE
    assert f"shrunk to {server.MAX_IMAGE_EDGE}px on its long side" in text(r)


def test_class_and_sequence_calls_at_the_same_time_all_draw(tmp_path):
    async def go():
        async with Client(server.mcp) as c:
            results = {}

            async def one(i):
                name, args = (CLASS, SEQUENCE)[i % 2]
                results[i] = await c.call_tool(name, {**args, "file_name": f"d{i}", "out_dir": str(tmp_path)})
            async with anyio.create_task_group() as tg:
                for i in range(6):
                    tg.start_soon(one, i)
            return results
    results = anyio.run(go)
    assert not any(r.is_error for r in results.values())
    assert len({(tmp_path / f"d{i}.png").read_bytes() for i in range(0, 6, 2)}) == 1
    assert len({(tmp_path / f"d{i}.png").read_bytes() for i in range(1, 6, 2)}) == 1
