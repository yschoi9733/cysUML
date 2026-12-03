"""패키지도: 패키지와 패키지 사이 의존을 그린다. 패키지 안에 클래스·패키지를 넣고, 컴포넌트·아티팩트·노드도 함께 그린다.

요소 종류는 shapes.SHAPES, 관계는 클래스도 관계 여섯 가지(classdiagram.RELATIONS)와 그 표기 규칙(classdiagram.RULES)이고,
읽기·자리 잡기·그리기는 공용 엔진(boxdiagram), 검사는 공용 검사(boxcheck)가 한다. 도구 설명(TOOL)·인자 설명(ARGS)과 배치 요령(TIPS)도 여기 둔다.
"""
from __future__ import annotations

from typing import Any

from . import boxdiagram as B
from .boxdiagram import ELEMENT_WORDS, Diagram, Drawing, Spec
from .canvas import SCALE
from .classdiagram import RELATIONS, RULES
from .guide import PLACED_ELEMENTS, box_args, box_tool, drawn_as_given, relation_fields, spacing_tips
from .shapes import SHAPES

SPEC = Spec(SHAPES, RELATIONS, ELEMENT_WORDS, list_field="elements", navigable="to", rules=RULES)


def parse(data: Any) -> Diagram:
    return B.parse(SPEC, data)


def render(data: Any, scale: float = SCALE) -> Drawing:
    return B.render(SPEC, data, scale)


TIPS = f"""Package diagram layout tips:
- Put the packages in layers so that dependencies flow from top to bottom (the using package on top, the used package below).
- For the classes inside a package, follow the tips for class diagrams — the most connected class in the middle, the parent of a \
generalization on top and the children in one row below it.
- Let a dependency line from above meet the top edge of the body to the right of the tab. A line to or from a package aims at the \
center of the body to the right of the tab, and that point depends on the width of the package and the length of its name (the width of \
the tab). So even between stacked packages, if their widths or name lengths differ, the line comes in at a slant and easily passes \
through the tab of the lower package. Then give one bend point (via), about 20px to the right of the right end of the lower tab and 30px \
above the top of the lower package (the place of the tab shows up as the "name area" in the failure).
{spacing_tips(SPEC, "relation names and stereotypes")}"""

INTRO = f"""Draws a package diagram as a PNG and checks it. Draws packages and \
the dependencies between them, with classes and packages inside packages. Classes, packages, components, artifacts and nodes can be \
mixed in one diagram, and components and artifacts can also be drawn as icons. {drawn_as_given()}"""

TOOL = box_tool(INTRO, SPEC, TIPS)
ARGS = box_args(SPEC, PLACED_ELEMENTS, relation_fields(SPEC))
