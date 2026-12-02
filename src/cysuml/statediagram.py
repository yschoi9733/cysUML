"""상태도: 시작·끝 점, 상태(안에 상태를 넣은 복합 상태 포함), 선택 마름모를 전이로 잇는다.

모양은 액티비티도와 함께 쓰는 flowshapes에 있고, 읽기·자리 잡기·그리기는 공용 엔진(boxdiagram), 검사는 공용 검사(boxcheck)가
한다. 도구 설명(TOOL)·인자 설명(ARGS)과 배치 요령(TIPS)도 여기 둔다.
"""
from __future__ import annotations

from typing import Any

from . import boxdiagram as B
from .boxdiagram import ARROW_HEAD, ELEMENT_WORDS, LABEL_LINE, NEST_PAD, Diagram, Drawing, RelationType, Spec
from .canvas import SCALE
from .classdiagram import ROW, SECTION_PAD
from .flowshapes import (DIAMOND, DIAMOND_SIZE, FINAL, FINAL_POINT, NAME_BAND, START, START_POINT, STATE, ends_errors,
                         parse_flow)
from .guide import arrow_bend, box_args, box_tool, drawn_as_given, name_spot, spacing_tips

TRANSITION = RelationType("transition", end=ARROW_HEAD)
SHAPES = {"initial": START_POINT, "final": FINAL_POINT, "state": STATE, "choice": DIAMOND}
SPEC = Spec(SHAPES, {"transition": TRANSITION}, ELEMENT_WORDS, list_field="elements")


def parse(data: Any) -> Diagram:
    return parse_flow(SPEC, data)


def render(data: Any, scale: float = SCALE) -> Drawing:
    return B.draw(parse(data), scale)


_ZONE = NAME_BAND + LABEL_LINE  # 이름 한 줄·동작 없는 상태의 이름 칸 높이

TIPS = f"""State diagram layout tips:
- Put the initial point at the top or on the left, and line up the states so that transitions flow in one direction (top to bottom or \
left to right).
- Take a transition that goes back around the outside of the states with bend points (via) — drawn straight, it overlaps the transition \
going forward or passes through another state.
- For a transition back to the same state (self-transition), give two bend points 25px outside the right side of the state (12px above \
and 12px below the middle height of the state) — the line makes a loop that leaves the right side and comes back to it at a slant. If \
no other transition goes through the middle of the top edge or of the right side, three bend points (30px above the top edge at the \
center x of the state; 25px outside the right side at that height; the middle height of the state at that x) can draw a square loop \
around the top right corner instead.
- Let transitions to a choice diamond, and those branching off from it, go straight in and out of its corners (horizontal and vertical \
lines meet the corners).
- A transition between a state inside a composite state and one outside fails if it passes through the name area, so let it cross the \
left, right or bottom border of the composite state.
{spacing_tips(SPEC, "transition text")}"""

INTRO = f"""Draws a state diagram as a PNG and checks it. Connects initial and \
final points, states and choice diamonds with transitions, and puts states inside states (composite states). \
{drawn_as_given(lines="transitions", label="transition text")}"""

ELEMENTS = f"""- elements: list of elements (at least one).
  - kind (required): "initial" (initial point — a filled black circle), "final" (final point — a bull's-eye), "state" (state — a box \
with rounded corners), "choice" (choice — a diamond).
  - name, id: see "Common input (keys and names)". A state takes a name (required). Initial and final points and choices have no name, \
so give an id (required) instead.
  - left, top (required): top-left corner of the position.
  - actions: list of lines in the action compartment of a state, drawn as given in the compartment below the name — write the prefix \
too, as in "entry / reset", "do / watch", "exit / clean up".
  - in: key of the state (composite state) that holds this element. See "Elements inside elements (nesting)".
  - width, height: minimum size of the position of a state; it grows to fit the text and inner elements. Initial points ({START}px \
across), final points ({FINAL}px across) and choice diamonds ({DIAMOND_SIZE}×{DIAMOND_SIZE}px) have a fixed size.
  - The name area of a state covers the name lines and the action compartment at its top. It is {_ZONE}px high for a one-line name, plus \
{LABEL_LINE}px for each further name line and, with an action compartment, {SECTION_PAD}px plus {ROW}px per action line. Put the elements \
inside a composite state below this area (from top + {_ZONE + NEST_PAD} for a state with a one-line name and no actions)."""

RELATION_FIELDS = f"""- relations: list of transitions (optional).
  - kind: "transition" (the only kind, so it can be left out).
  - from, to (required): element keys. The arrowhead is always at to. An initial point is only used as from, a final point only as to.
  - name: transition text in the form "event [condition] / action", drawn as given — write the brackets and the slash too (the tool \
does not add them). Split long text into a list with a string per line. {name_spot(SPEC.words)} stereotype: see "Common input (keys and \
names)" in elements.
  - via: bend points [[x, y], …]. A line starts where the segment from the center of the element to the first bend point (without bend \
points, to the center of the other element) meets the border of the element. A transition back to the same state (self-transition) \
needs at least two bend points. {arrow_bend(SPEC.words)}"""

TOOL = box_tool(INTRO, SPEC, TIPS, errors=ends_errors(SPEC))
ARGS = box_args(SPEC, ELEMENTS, RELATION_FIELDS)
