"""액티비티도: 시작·끝 점, 행동, 결정·합류 마름모를 흐름으로 잇는다.

모양은 상태도와 함께 쓰는 flowshapes에 있고, 읽기·자리 잡기·그리기는 공용 엔진(boxdiagram), 검사는 공용 검사(boxcheck)가 한다.
안에 요소를 두는 모양이 없어 중첩에서만 나는 불합격 종류는 나지 않는다. 도구 설명(TOOL)·인자 설명(ARGS)과 배치 요령(TIPS)도 여기 둔다.
"""
from __future__ import annotations

from typing import Any

from . import boxdiagram as B
from .boxcheck import KINDS as ALL_KINDS
from .boxcheck import NESTED_KINDS
from .boxdiagram import ARROW_HEAD, ELEMENT_WORDS, Diagram, Drawing, RelationType, Spec
from .canvas import SCALE
from .flowshapes import ACTION, DIAMOND, DIAMOND_SIZE, FINAL, FINAL_POINT, START, START_POINT, ends_errors, parse_flow
from .guide import arrow_bend, box_args, box_tool, drawn_as_given, name_spot, spacing_tips

FLOW = RelationType("flow", end=ARROW_HEAD)
SHAPES = {"initial": START_POINT, "final": FINAL_POINT, "action": ACTION, "decision": DIAMOND, "merge": DIAMOND}
SPEC = Spec(SHAPES, {"flow": FLOW}, ELEMENT_WORDS, list_field="elements")
KINDS = tuple(k for k in ALL_KINDS if k not in NESTED_KINDS)  # 이 도구에서 날 수 있는 불합격 종류


def parse(data: Any) -> Diagram:
    return parse_flow(SPEC, data)


def render(data: Any, scale: float = SCALE) -> Drawing:
    return B.draw(parse(data), scale)


TIPS = f"""Activity diagram layout tips:
- Put the initial point at the top and line up the actions so that the flow runs from top to bottom.
- For branches off a decision diamond, spread the actions sideways, and put the merge diamond at the middle below the branches to join \
them again. Give each of these flows one bend point (via): a flow to a branch leaves the left or right corner of the diamond and turns down above \
the action of the branch, and a flow from a branch to the merge turns below the action of the branch and enters the left or right corner \
of the merge diamond (horizontal and vertical lines meet the corners of a diamond).
- Give a flow out of a decision its condition as the name, in brackets, as in "[in stock]".
- Take a flow that goes back (a loop) around the outside of the actions with bend points (via) — drawn straight, it overlaps the flow \
going forward or passes through another action.
{spacing_tips(SPEC, "flow text")}"""

INTRO = f"""Draws an activity diagram as a PNG and checks it. Connects initial \
and final points, actions, and decision and merge diamonds with flows. {drawn_as_given(lines="flows", label="flow text")}"""

ELEMENTS = f"""- elements: list of elements (at least one).
  - kind (required): "initial" (initial point — a filled black circle), "final" (final point — a bull's-eye), "action" (action — a box \
with rounded corners), "decision" (decision — a diamond), "merge" (merge — a diamond).
  - name, id: see "Common input (keys and names)". An action takes a name (required). Initial and final points and diamonds have no \
name, so give an id (required) instead.
  - left, top (required): top-left corner of the position.
  - width, height: minimum size of the position of an action. Longer text makes it larger. Initial points ({START}px across), final \
points ({FINAL}px across) and diamonds ({DIAMOND_SIZE}×{DIAMOND_SIZE}px) have a fixed size."""

RELATION_FIELDS = f"""- relations: list of flows (optional).
  - kind: "flow" (the only kind, so it can be left out).
  - from, to (required): element keys. The arrowhead is always at to. An initial point is only used as from, a final point only as to.
  - name: flow text, drawn as given — write the condition of a flow out of a decision with its brackets, as in "[in stock]" (the tool \
does not add them). Split long text into a list with a string per line. {name_spot(SPEC.words)} stereotype: see "Common input (keys and \
names)" in elements.
  - via: bend points [[x, y], …]. A line starts where the segment from the center of the element to the first bend point (without bend \
points, to the center of the other element) meets the border of the element. A flow back to the same element needs at least two bend \
points. {arrow_bend(SPEC.words)}"""

TOOL = box_tool(INTRO, SPEC, TIPS, kinds=KINDS, errors=ends_errors(SPEC))
ARGS = box_args(SPEC, ELEMENTS, RELATION_FIELDS)
