"""배치도(deployment diagram): 소프트웨어(컴포넌트·아티팩트)가 어느 컴퓨터(노드)에 놓여 도는지 그린다. 노드 안에 컴포넌트·아티팩트·
노드를 넣고, 노드끼리는 통신 경로(연관)로, 노드 밖 요소에서 노드로는 «deploy»(스테레오타입을 단 의존)로 잇는다.

요소 종류·관계 종류·읽기·자리 잡기·그리기·검사는 패키지도와 같은 공용 엔진(boxdiagram)·공용 검사(boxcheck)를 쓰고, 연관의 기본
방향만 '없음'으로 둔다(통신 경로는 화살촉 없는 실선). 도구 설명(TOOL)·인자 설명(ARGS)과 표기(NOTATION)·자리 잡기 요령(TIPS)도 여기 둔다.
"""
from __future__ import annotations

from typing import Any

from . import boxdiagram as B
from .boxdiagram import ELEMENT_WORDS, NEST_PAD, Diagram, Drawing, Spec
from .canvas import SCALE
from .classdiagram import HEAD, NAME_LINE, RELATIONS, RULES
from .guide import (LABEL_ROOM, PLACED_ELEMENTS, box_args, box_tool, drawn_as_given, relation_fields,
                    spacing_tips)
from .shapes import DEPTH, SHAPES

SPEC = Spec(SHAPES, RELATIONS, ELEMENT_WORDS, list_field="elements", navigable="none", rules=RULES)


def parse(data: Any) -> Diagram:
    return B.parse(SPEC, data)


def render(data: Any, scale: float = SCALE) -> Drawing:
    return B.render(SPEC, data, scale)


INNER_TOP = DEPTH + HEAD + NEST_PAD  # 이름 한 줄 노드에서 안의 요소를 둘 수 있는 가장 위(노드 top에서)

NOTATION = f"""Deployment diagram notation:
- Inside a node: put the components and artifacts that run on a node, and nodes inside a node (an execution environment inside a server \
and so on), inside that node (in). Inner elements start at top + {INNER_TOP:g} of a node with a one-line name, and {NAME_LINE:g}px lower \
for a stereotype and for each further name line (top + {INNER_TOP + NAME_LINE:g} in a «device» node, top + {INNER_TOP + 2 * NAME_LINE:g} in a \
«device» node with a two-line name).
- Communication path: connect nodes with kind "association". Associations default to navigable "none" in this tool, so it is a solid line \
without an arrowhead (the same goes for association, aggregation and composition between classes, so give navigable where you want an \
arrowhead). Write a name such as a protocol (name — "HTTPS", "JDBC" and so on) or a stereotype on the line.
- «deploy»: from a component or artifact outside a node to the node, kind "dependency" with stereotype "deploy" (a dashed arrow). In one \
diagram some elements can be inside nodes and others connected with «deploy». But do not draw it from an element inside a node to that \
node (or to a node that holds that node) — a line between an element and one that holds it is an input error.
- «manifest»: from an artifact to the component it contains, kind "dependency" with stereotype "manifest". Proper UML 2 deploys the \
artifact to the node (inside it, or with «deploy») and connects the artifact to the component with «manifest»; putting the component \
straight inside the node is a common shorthand. Keep to one of them within a document.
- Kind of node: a stereotype of a node ("device", "executionEnvironment" and so on) is drawn in the text row above the name. The shape is the \
same 3D box.
- A line into a node from above: if a line from outside ends at a node directly inside the outermost node, the element it comes from (the \
sending element) can be above the outermost node. Do not put it directly above the name area of the outermost node, and give one bend point (via) about 40px outside that name area on \
the side of the sending element and 10px below the bottom of that area (the bend point may lie off the front face, on the depth bands or outside \
the node, if the front face beside the name area is narrower than 40px; the place of the name area shows up as "name area" in a failure). \
If the sending element is near the top right corner of the outermost node and the line to the bend point fails because it runs along the \
slanted line of the depth bands at that corner, move the sending element about 20px sideways. If the line ends deeper, do not put the \
sending element above — this bend point does not clear the names of the inner nodes.
- Room for labels: the tool places the label of a line between an element inside a node and one outside («deploy», protocol names) along \
the line, clear of the borders of the nodes, so it is enough to keep the outside element far enough from the outermost node for that \
label — {LABEL_ROOM}. A one-line «deploy» actually fits in the usual 80px sideways \
or 60px down."""

TIPS = f"""Deployment diagram layout tips:
- Put the user-side nodes (PCs, phones) at one end and the server and database nodes in order toward the other, so that communication \
paths do not cross.
- Communication paths connect the centers of two nodes. To make them straight, give nodes in one row the same top and height, and \
nodes in one column the same left and width: give the drawn height (width) of the tallest (widest) node of that row (column) to its \
others, and again whenever a node grows.
- A line from an element outside a node (the outside element) to one inside it (the end element, which may be a node) fails if it passes \
through the name (top middle of the front face) of a node holding the end element. Put the outside element beside the outermost node \
with its own top between the top and bottom edges of the end element, or below that node with its own left between the left and right \
sides of the end element. Choose left, right or below, with no other element between the node border and the end element. For above, see \
"A line into a node from above" in elements.
{spacing_tips(SPEC, "relation names and stereotypes", across="a node border")}"""

INTRO = f"""Draws a deployment diagram as a PNG and checks it. Shows which \
software (components, artifacts) runs on which computer (node), by putting it inside nodes or drawing «deploy» from outside, with \
communication paths between nodes. Classes and packages can be mixed in, and components and artifacts drawn as icons. \
{drawn_as_given()}"""

TOOL = box_tool(INTRO, SPEC, TIPS)
ARGS = box_args(SPEC, PLACED_ELEMENTS, relation_fields(SPEC), notation=NOTATION)
