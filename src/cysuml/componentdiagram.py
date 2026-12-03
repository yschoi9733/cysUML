"""컴포넌트도: 컴포넌트와 제공 인터페이스 원, 컴포넌트를 구현하는 아티팩트, 컴포넌트를 실현하는 클래스를 그린다.

요소 종류는 shapes.SHAPES(클래스·패키지·컴포넌트·아티팩트·노드와 아이콘 표기 둘)에 제공 인터페이스 원(lollipop)을 더한 것이고, 관계는 클래스도 관계 여섯 가지
(classdiagram.RELATIONS)에 소켓(requires — 쓰는 쪽에서 원으로 가는 실선이 원을 틈을 두고 감싸는 반원에서 끝난다)을 더한 것이고,
표기 규칙은 클래스도 관계 규칙(classdiagram.ClassRules)을 이어받아 소켓 잇기 규칙을 더한 것이다. 연관의 기본 방향은
'없음'이다 — 컴포넌트에서 제공 인터페이스 원으로 가는 막대가 화살촉 없는 실선이라서. 읽기·자리 잡기·그리기는 공용
엔진(boxdiagram), 검사는 공용 검사(boxcheck)가 한다. 도구 설명(TOOL)·인자 설명(ARGS)과 표기(NOTATION)·배치 요령(TIPS)도 여기 둔다.
"""
from __future__ import annotations

import math
from typing import Any

from . import boxdiagram as B
from .boxcheck import BOX_CLEARANCE
from .boxdiagram import ELEMENT_WORDS, Diagram, Drawing, Element, EndShape, PlacedBox, RelationType, Shape, Spec, floored
from .canvas import SCALE, Canvas, Line, Point
from .classdiagram import RELATIONS as CLASS_RELATIONS
from .classdiagram import ClassRules
from .geom import Border, EllipseBorder
from .guide import (LABEL_ROOM, PLACED_ELEMENTS, box_args, box_tool, drawn_as_given, relation_fields,
                    spacing_tips)
from .parsing import Reader, at, show
from .report import Notice
from .shapes import SHAPES
from .text import Box

BALL = 20  # 제공 인터페이스 원의 지름
SOCKET_GAP = 5  # 원 둘레와 소켓 반원 사이 틈
SOCKET = BALL / 2 + SOCKET_GAP  # 소켓 반원의 반지름
# 원과 모양 밖 이름 사이. 소켓 반원은 원 가운데에서 SOCKET 안에 드니, 이름 칸을 검사 여유(BOX_CLEARANCE)보다 1px 더 떼면 원
# 어느 쪽으로 소켓이 와도 반원이 이름 칸에 걸리지 않는다
BALL_NAME_GAP = SOCKET - BALL / 2 + BOX_CLEARANCE + 1
ARC_STEPS = 24  # 소켓 반원을 이 수만큼 나눈 꺾은선으로 그린다


class LollipopShape(Shape):
    """제공 인터페이스 원(lollipop): 작은 원과 모양 밖에 쓰는 이름. 클래스 모양 인터페이스(«interface» 상자)와 다른 종류다. 제공하는
    컴포넌트에서 원으로 연관(막대)을 긋고, 그 인터페이스를 쓰는 쪽은 원으로 점선 의존 화살표를 긋는다. 원은 모양 자리 가운데를
    정수로 내린 점(boxdiagram.floored)에 그리고, 선도 그 점을 향한다 — 정수 좌표에 가운데가 놓인 컴포넌트(기본 폭 90)와 잇는 막대가
    곧다."""

    outside_name = True
    sized = False
    stereotyped = False
    name_gap = BALL_NAME_GAP

    def size(self, e: Element) -> tuple[float, float]:
        return BALL, BALL

    def anchor(self, e: Element, rect: Box) -> Point:
        return floored(rect)

    def border(self, e: Element, rect: Box) -> Border:
        return EllipseBorder(*floored(rect), BALL / 2, BALL / 2)

    def draw(self, c: Canvas, p: PlacedBox) -> None:
        cx, cy = floored(p.shape_rect)
        c.ellipse(cx - BALL / 2, cy - BALL / 2, BALL, BALL, owner=p.key)


LOLLIPOP = LollipopShape()


def _socket(c: Canvas, tip: Point, frm: Point, at_: Point, o: str) -> Line:
    """소켓 반원: 원 가운데(at_ — 원이 선을 향하게 한 점)를 가운데로 한 반지름 SOCKET 반원. 원 쪽 끝 구간은 원 가운데를 향하고
    선 끝(tip)은 원 둘레에서 SOCKET_GAP 앞이라 반원 꼭대기가 선 끝이고, 양 끝은 선과 직각인 쪽이다 — 꺾는 점을 준 소켓도 반원
    가운데가 원 가운데와 같다."""
    th = math.atan2(tip[1] - at_[1], tip[0] - at_[0])
    return c.line([(at_[0] + SOCKET * math.cos(th + a), at_[1] + SOCKET * math.sin(th + a))
                   for a in (math.pi * (k / ARC_STEPS - 0.5) for k in range(ARC_STEPS + 1))], owner=o)


# 길이는 반원 꼭대기에서 꺾는 점까지 둘 거리다 — 원 쪽 끝 구간이 띄운 거리(SOCKET_GAP)에 이만큼 더 길어야 해서, 끝 구간과 직각으로
# 꺾은 앞 구간도 반원에서 이만큼 떨어진다. 길이가 없으면 그 앞 구간이 반원 꼭대기 1px 옆을 지나 검사에 걸리는데(boxcheck.OVERLAP_GAP),
# 이 흔한 꺾음은 입력에서 먼저 막아 꺾는 점을 얼마나 뗄지 알린다
SOCKET_HEAD = EndShape("socket", SOCKET_GAP, _socket, gap=SOCKET_GAP)
REQUIRES = "requires"
# 소켓은 원이 아닌 쪽에서 원으로 긋는 선이라 자기 자신으로는 바르게 이을 수 없다
RELATIONS = {**CLASS_RELATIONS, REQUIRES: RelationType(REQUIRES, end=SOCKET_HEAD, role="element that uses the interface", reflexive=False)}


class ComponentRules(ClassRules):
    """클래스도 관계 규칙에 소켓 잇기 규칙을 더한 것 — 소켓은 인터페이스를 쓰는 쪽에서 제공 인터페이스 원으로 긋는다. 끝 하나가
    읽히지 않으면 그 끝의 검사만 건너뛴다 — from 검사와 to 검사는 서로 다른 끝만 본다."""

    def check(self, r: Reader, spec: Spec, elements: list[tuple[str, Element]],
              relations: list[tuple[str, B.Relation]]) -> list[Notice]:
        notices = super().check(r, spec, elements, relations)
        kinds = {e.key: e.kind for _, e in elements}
        for path, rel in relations:
            if rel.kind != REQUIRES:
                continue
            if kinds.get(rel.source) == "lollipop":
                r.fail(at(path, "from"), f"the from of a socket ({REQUIRES}) is the element that uses the interface — the from "
                                         f"element {show(rel.source)} is a 'lollipop'")
            if (t := kinds.get(rel.target)) is not None and t != "lollipop":
                r.fail(at(path, "to"), f"a socket ({REQUIRES}) goes to a provided interface ball (kind \"lollipop\") — the "
                                       f"to element {show(rel.target)} is {t!r}")
        return notices


SPEC = Spec({**SHAPES, "lollipop": LOLLIPOP}, RELATIONS, ELEMENT_WORDS, list_field="elements", navigable="none",
            rules=ComponentRules())


def parse(data: Any) -> Diagram:
    return B.parse(SPEC, data)


def render(data: Any, scale: float = SCALE) -> Drawing:
    return B.render(SPEC, data, scale)


LOLLIPOP_INPUT = f"""  - This tool also takes kind "lollipop" (provided interface ball): a circle {BALL}px across with its name outside. \
It is another kind than an interface drawn as a class (the «interface» box of kind "interface"), and both can be used. It takes name, \
id, left, top, in and name_side, but not stereotype, width or height. Lines aim at the center of the ball and end at its edge. The name \
is {BALL_NAME_GAP:g}px away from the ball."""

SOCKET_INPUT = f"""  - This tool also takes relation kind "{REQUIRES}" (socket): a solid line from the element that uses the interface (from) to a \
provided interface ball (to, kind "lollipop"). It stops {SOCKET_GAP}px short of the ball, and a half circle around the ball (radius \
{SOCKET:g}px, with the center of the ball as its center) is at its end. The half circle covers the half of the ball facing that element \
and is open on the other side. It is an input error if to is not a ball or from is a ball. It takes name, stereotype and via, but not \
from_multiplicity, to_multiplicity or navigable. With bend points, the end segment at the ball aims at the center of the ball and the \
half circle faces that segment. That end segment must be longer than {SOCKET_GAP + SOCKET_HEAD.length:g}px from the edge of the ball (the \
bend point more than {SOCKET_HEAD.length:g}px from the half circle). One ball takes one socket — two half circles overlap and fail. Draw \
the lines of other elements that use that ball as dependency arrows, or draw another ball of the same interface. The bar of the ball and arrows come \
in from the open side of the socket."""

NOTATION = f"""Component diagram notation:
- Provided interface: draw it as a ball (lollipop). Draw an association from the component that provides it to the ball (associations \
default to navigable "none" in this tool, so it becomes a bar without an arrowhead), and a dependency (dashed arrow) or {REQUIRES} \
(socket) to the ball from each element that uses the interface. Several elements can use one ball (at most one with a socket). If the component is inside a package, put \
the ball inside that package too (in).
- Artifact that implements a component: draw a dependency with stereotype "manifest" from the artifact to the component. It is the same \
for components and artifacts drawn as icons (component_icon, artifact_icon).
- Classes that realize a component (they may be inside a package): draw a realization from the class to the component, or a dependency \
from the component to the class. The kinds of relation between classes are those of the class diagram, but association, aggregation and \
composition default to navigable "none" here (it is "to" in a class diagram), so give navigable where you want an arrowhead.
- Room for labels: the tool places the label of a line between an element inside a package or node and one outside («manifest» and so \
on) along the line, clear of the borders of the packages and nodes around the inner element, so keep the outside element far enough from the \
outermost of them for the label — {LABEL_ROOM}."""

TIPS = f"""Component diagram layout tips:
- Put a ball close beside the component that provides it, facing the elements that use it.
- Spread what comes into a ball around it. Seen from the center of the ball, the directions to the using elements (or to their last \
bend points) must be more than about 40° apart from each other and from the bar (to the providing component) — closer, arrowheads overlap \
or touch the bar and fail. Keep a socket more than 100° from the bar and more than 110° from arrows; a straight line of bar, ball and \
socket has the most room.
- Put the name of a ball on a side without its bar, arrows and socket (name_side, "bottom" by default) — "left" or "right" if the \
using elements are below the ball, "top" or "bottom" if bar, ball and socket form a horizontal line. Likewise, put the name of a \
document-icon artifact away from its line.
- Only one line, a horizontal one, fits on the left of a UML 1 component, so put its other neighbors above, below or on the right.
- Keep the components of each package together, artifacts near the component they implement, and the classes that realize a \
component below it.
{spacing_tips(SPEC, "relation names and stereotypes", across="a package or node border")}"""

INTRO = f"""Draws a component diagram as a PNG and checks it. Draws \
components, the artifacts that implement them, the classes that realize them and provided interface balls; packages and nodes can be \
mixed in, and components and artifacts drawn as icons. {drawn_as_given()}"""

TOOL = box_tool(INTRO, SPEC, TIPS)
ARGS = box_args(SPEC, f"{PLACED_ELEMENTS}\n{LOLLIPOP_INPUT}", f"{relation_fields(SPEC)}\n{SOCKET_INPUT}", notation=NOTATION)
