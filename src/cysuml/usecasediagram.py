"""유즈케이스도: 액터·유즈케이스·시스템 경계와 그 사이의 연관·의존(«include»·«extend»)·일반화를 그린다.

액터는 교류도와 같은 사람 모양(sequencediagram.draw_actor)에 이름을 모양 밖에 쓰고, 유즈케이스는 이름을 안 가운데에 쓴 타원,
시스템 경계는 이름을 위쪽 가운데에 쓰고 안에 유즈케이스를 두는 사각형이다. 읽기·자리 잡기·그리기는 공용 엔진(boxdiagram),
검사는 공용 검사(boxcheck)가 한다. 요소·관계의 짜임이 UML 표기에 맞는지는 표기 규칙(UseCaseRules)이 읽기 끝에 본다. 도구
설명(TOOL)·인자 설명(ARGS)과 배치 요령(TIPS)도 여기 둔다.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from dataclasses import replace
from typing import Any, Callable, Optional, Union

from . import boxdiagram as B
from . import text as T
from .boxdiagram import (ELEMENT_WORDS, LABEL_LINE, NEST_PAD, TRIANGLE_HEAD, Diagram, Drawing, Element, NameZone, PlacedBox,
                         RelationType, Rules, Shape, Spec, end_of, ends_of, fail_loops, floored, line_ys,
                         parent_path)
from .canvas import SCALE, Canvas, Point
from .classdiagram import RELATIONS as CLASS_RELATIONS
from .geom import Border, EllipseBorder
from .guide import NAME_SIDE, box_args, box_tool, drawn_as_given, relation_fields, spacing_tips
from .parsing import Reader
from .parsing import at as _at
from .parsing import show as _show
from .report import Notice, article, either, sentence
from .sequencediagram import ACTOR_FIGURE, draw_actor
from .text import Box

USE_CASE_MIN = (120, 50)  # 유즈케이스 타원의 최소 폭·높이
USE_CASE_PAD = (10, 6)    # 이름 글자 둘레 여백(가로, 세로). 타원은 여백을 더한 글자 상자를 가로·세로 √2배로 덮는다
SYSTEM_NAME_PAD = 5       # 시스템 경계 이름 줄 위아래 여백
SYSTEM_NAME_SIDE = 6      # 시스템 경계 이름 칸이 이름 글자 좌우로 더 차지하는 폭
SYSTEM_BODY = 40          # 비어 있는 시스템 경계에서 이름 칸 밖에 더하는 높이


def _lines_width(lines: tuple[str, ...], bold: bool = False) -> float:
    return math.ceil(max(T.text_width(s, bold) for s in lines))


class ActorShape(Shape):
    """액터: 교류도와 같은 사람 모양. 이름은 모양 밖(name_side, 기본 아래)에 쓰고, 선 끝은 사람 모양을 덮는 사각형 테두리에 닿는다.
    선이 향하는 점은 가운데를 정수로 내린 점이고(boxdiagram.floored — 사람 모양 높이가 홀수거나 사람이 준 폭이 홀수·좌표가 소수여도
    가운데를 맞춘 두 요소의 선이 곧다), 사람 모양도 그 x에 그려 곧게 내려오는 선이 몸 한가운데에 닿는다."""

    outside_name = True
    sized = False
    stereotyped = False

    def size(self, e: Element) -> tuple[float, float]:
        return ACTOR_FIGURE

    def anchor(self, e: Element, rect: Box) -> Point:
        return floored(rect)

    def draw(self, c: Canvas, p: PlacedBox) -> None:
        draw_actor(c, floored(p.shape_rect)[0], p.shape_rect[1], p.key)


def _even(v: float) -> int:
    """v 이상인 가장 작은 짝수."""
    return 2 * math.ceil(v / 2)


@lru_cache(maxsize=4096)
def _ellipse(rect: Box) -> EllipseBorder:
    """자리 사각형에 꼭 맞는 타원 — 테두리와 겹침 조각이 같은 타원(꼭짓점 많은 다각형)을 한 번만 만들게."""
    l, t, r, b = rect
    return EllipseBorder((l + r) / 2, (t + b) / 2, (r - l) / 2, (b - t) / 2)


class UseCaseShape(Shape):
    """유즈케이스: 이름을 안 가운데에 쓴 타원. 여백을 더한 이름 글자 상자를 가로·세로 √2배 하면 그 상자의 네 모서리가 타원 위에
    놓이므로, 타원은 그 크기(최소 USE_CASE_MIN)로 이름을 덮는다. 폭·높이는 짝수로 올려, 정수 좌표에 놓으면 선이 향하는 점
    (boxdiagram.floored)이 타원 가운데와 같다. 선 끝과 겹침은 타원 테두리로 본다."""

    stereotyped = False

    def size(self, e: Element) -> tuple[float, float]:
        w = _lines_width(e.name) + 2 * USE_CASE_PAD[0]
        h = LABEL_LINE * len(e.name) + 2 * USE_CASE_PAD[1]
        return max(USE_CASE_MIN[0], _even(math.sqrt(2) * w)), max(USE_CASE_MIN[1], _even(math.sqrt(2) * h))

    def border(self, e: Element, rect: Box) -> Border:
        return _ellipse(rect)

    def anchor(self, e: Element, rect: Box) -> Point:
        return floored(rect)

    def parts(self, e: Element, rect: Box) -> tuple[Border, ...]:
        """타원 — 자리 사각형의 네 모서리 쪽은 유즈케이스가 아니다."""
        return (_ellipse(rect),)

    def draw(self, c: Canvas, p: PlacedBox) -> None:
        l, t, r, b = p.rect
        c.ellipse(l, t, r - l, b - t, owner=p.key)
        for s, y in zip(p.box.name, line_ys((t + b) / 2, len(p.box.name))):
            c.text((l + r) / 2, y, s, anchor="mm", owner=p.key)


def _system_name_height(lines: int) -> float:
    """이름이 lines줄인 시스템 경계의 이름 칸 높이."""
    return LABEL_LINE * lines + 2 * SYSTEM_NAME_PAD


@lru_cache(maxsize=1024)
def _system_name(name: tuple[str, ...]) -> tuple[float, float]:
    """(이름 칸 폭, 이름 칸 높이). 모양의 메서드마다 쓰므로 글자 폭은 한 번만 잰다."""
    return _lines_width(name, True) + 2 * SYSTEM_NAME_SIDE, _system_name_height(len(name))


class SystemShape(Shape):
    """시스템 경계: 이름(굵게)을 위쪽 가운데에 쓴 사각형. 안에 요소를 두는 칸은 이름 줄 아래이고, 이름 칸은 이름 글자 폭만큼이라
    그 옆으로는 선이 윗변을 건널 수 있다."""

    holds = True
    stereotyped = False

    def _name(self, e: Element) -> tuple[float, float]:
        return _system_name(e.name)

    def size(self, e: Element) -> tuple[float, float]:
        w, h = self._name(e)
        return w + 2 * NEST_PAD, h + SYSTEM_BODY

    def insets(self, e: Element) -> Box:
        return 0.0, self._name(e)[1], 0.0, 0.0

    def name_zones(self, e: Element, rect: Box) -> tuple[NameZone, ...]:
        w, h = self._name(e)
        cx = (rect[0] + rect[2]) / 2
        return (NameZone((cx - w / 2, rect[1], cx + w / 2, rect[1] + h), False),)

    def draw(self, c: Canvas, p: PlacedBox) -> None:
        l, t, r, b = p.rect
        c.rect(l, t, r - l, b - t, owner=p.key)
        h = self._name(p.box)[1]
        for s, y in zip(p.box.name, line_ys(t + h / 2, len(p.box.name))):
            c.text((l + r) / 2, y, s, bold=True, anchor="mm", owner=p.key)


ACTOR = ActorShape()
USE_CASE = UseCaseShape()
SYSTEM = SystemShape()

SHAPES = {"actor": ACTOR, "use_case": USE_CASE, "system": SYSTEM}
RELATIONS = {
    "association": replace(CLASS_RELATIONS["association"], reflexive=False),
    "dependency": CLASS_RELATIONS["dependency"],
    "generalization": RelationType("generalization", end=TRIANGLE_HEAD, trunk=True, role="child", reflexive=False),
}

# ---------------------------------------------------------------- 표기 규칙

STEPS = ("include", "extend")  # 유즈케이스 사이의 의존에만 다는 스테레오타입(대소문자는 가리지 않는다)

Edge = tuple[str, str, str, Optional[str]]  # (kind, from, to, 소문자로 맞춘 stereotype)


def _stereo(rel: B.Relation) -> Optional[str]:
    return rel.stereotype.casefold() if rel.stereotype is not None else None


def _step(rel: B.Relation) -> bool:
    return _stereo(rel) in STEPS


def _other(s: str, t: str) -> Optional[str]:
    """시스템 경계가 한 끝인 관계에서 다른 끝의 종류. 두 끝이 다 시스템 경계면 None."""
    return t if s == "system" and t != "system" else s if t == "system" and s != "system" else None


class UseCaseRules(Rules):
    """유즈케이스도의 표기 규칙. 모두 입력 오류다(그리지 않는다) — 알림은 없다.

    액터는 시스템 밖의 사람이나 외부 시스템이라 시스템 경계 안에 두지 않는다(in). 시스템 경계는 시스템의 범위를 그린 것이라 어떤
    관계의 끝도 되지 않는다. 연관은 액터와 유즈케이스 사이에 긋는다 — 액터끼리 잇는 연관(UML 명세 Actor 제약: 액터의 연관은
    유즈케이스·컴포넌트·클래스로만 간다), 같은 주체의 유즈케이스끼리 잇는 연관(UseCase 제약: 같은 주체를 가리키는 유즈케이스끼리는
    연관을 맺지 않는다 — 주체는 유즈케이스를 품은 가장 가까운 시스템 경계이고, 둘 다 경계 밖이면 같은 주체로 친다)은 틀렸다.
    일반화는 액터끼리, 유즈케이스끼리 긋고 고리를 이루지 않는다(자기 자신으로 가는 일반화는 관계 종류가 막는다 — RELATIONS의
    reflexive). «include»·«extend»는 유즈케이스 사이의 의존에만 단다. 유즈케이스는 자기 자신을 포함·확장하지 않고, «include»끼리·
    «extend»끼리 고리를 이루지 않는다(UseCase 제약: 저를 바로나 거쳐서 포함하는 유즈케이스를 포함할 수 없다 — «extend» 고리는 명세에
    없지만 서로 확장하는 뜻이 성립하지 않아 함께 막는다. 둘이 섞인 고리는 받는다). 관계 하나에는 오류를 하나만 알린다(«include»·
    «extend»를 먼저 본다). 고치는 법은 _Plan이 고른다."""

    def check(self, r: Reader, spec: Spec, elements: list[tuple[str, Element]],
              relations: list[tuple[str, B.Relation]]) -> list[Notice]:
        out, r = r, _InOrder()  # 규칙 오류는 모아 두었다가 입력 순서로 넘긴다
        kinds = {e.key: e.kind for _, e in elements}

        def holds(key: str) -> bool:
            """key가 읽힌 요소이고 안에 요소를 두는 종류인지 — 아니면 그 in은 엔진이 이미 알렸다."""
            return key in kinds and spec.shapes[kinds[key]].holds

        for path, e in elements:
            if e.parent is not None and holds(e.parent) and not self.nests(kinds[e.parent], e.kind):
                r.fail(_at(path, "in"), f"an actor cannot be inside a system boundary ({_show(e.parent)}) — an actor is a "
                                        "person or external system outside the system. Remove in and place the actor outside "
                                        "the system boundary (to its left or right)")
        parent_of = {e.key: e.parent for _, e in elements}

        def subject(key: str) -> tuple[bool, Optional[str]]:
            """(주체를 알 수 있는지, 주체 — 품은 가장 가까운 시스템 경계, 경계 밖이면 None). 그 경계까지의 in이 맞으면 안다 — 경계
            바깥쪽 in이 틀린 것은 주체를 바꾸지 않는다. 품은 경계가 없으면 끝까지 in이 맞아야 경계 밖으로 친다. 틀린 in(읽히지 않은 요소·
            품을 수 없는 요소·고리)은 엔진이 이미 알렸다."""
            chain = B.ancestors(parent_of, key)
            for k in chain:
                if not holds(k):
                    return False, None
                if kinds[k] == "system":
                    return True, k
            return parent_of.get(chain[-1] if chain else key) is None, None  # 품는 종류가 경계뿐이면 chain이 빈 때만 닿는다

        plan = _Plan()
        inherits: list[tuple[str, B.Relation]] = []
        steps: dict[str, list[tuple[str, B.Relation]]] = {"include": [], "extend": []}  # 오류 없는 «include»·«extend»
        faults: list[tuple[str, str, B.Relation, str, str]] = []
        for path, rel in relations:
            s, t = kinds.get(rel.source), kinds.get(rel.target)
            if s is None or t is None:
                continue
            if (fault := _fault(rel, s, t, subject)) is not None:
                faults.append((fault, path, rel, s, t))
                continue
            plan.add((rel.kind, rel.source, rel.target, _stereo(rel)))
            if rel.kind == "generalization":
                inherits.append((path, rel))
            elif (stereotype := _stereo(rel)) in steps:
                steps[stereotype].append((path, rel))
        # 고리는 고치는 법을 계획에 더하기 전의 입력으로 본다 — 알린 순서는 _InOrder가 입력 순서로 다시 놓는다
        graphs = plan.graphs
        fail_loops(r, inherits, graphs["generalization"], "generalization", "an ancestor cannot become a child of its own descendant")
        fail_loops(r, steps["include"], graphs["include"], "«include»", "a use case cannot include a use case that includes it")
        fail_loops(r, steps["extend"], graphs["extend"], "«extend»", "a use case cannot extend a use case that extends it")
        for fault, path, rel, s, t in faults:  # 앞 오류의 고치는 법이 만들 관계까지 보고 고른다
            r.fail(*_explain(plan, fault, path, rel, s, t, subject))
        r.flush(out)
        return []

    def nests(self, outer: str, inner: str) -> bool:
        """액터는 시스템 경계 안에 두지 않는다 — 읽기 끝의 검사와 겹침 안내(boxcheck)가 함께 본다."""
        return inner != "actor"

    def guide(self, spec: Spec) -> str:
        return "\n".join([
            "  - Rule: connect no relation to a system boundary — it draws the scope of the system, so a relation of any kind with a "
            "system boundary at an end is an input error.",
            "  - Rule: an association connects an actor and a use case. An association between actors, or between use cases inside the "
            "same system boundary or both outside any boundary, is an input error (between use cases in different system boundaries, or "
            "with only one of them inside a boundary, it is accepted).",
            "  - Rule: a generalization connects actors to actors and use cases to use cases. A generalization between different kinds, "
            "or one that forms a cycle (the parent of A is B and the parent of B is A, also over several steps), is an input error.",
            f'  - Rule: a relation with stereotype "include" or "extend" («include», «extend») must be a dependency between use cases — '
            f'unlike "any relation can have one" under "Common input (keys and names)" in {spec.list_field}, on any other relation it is '
            'an input error. Other stereotypes go on any relation. An «include» or «extend» from a use case to itself, and a cycle of «include» '
            "or of «extend» (A includes or extends B, and B in turn A, also over several steps), are input errors too (a cycle that "
            "mixes «include» and «extend» is accepted)."])


def _fault(rel: B.Relation, s: str, t: str, subject: Callable[[str], tuple[bool, Optional[str]]]) -> Optional[str]:
    """관계가 어긋난 규칙의 이름(_explain이 이 이름으로 오류 글을 고른다). 어긋나지 않았으면 None — 일반화·«include»·«extend»
    고리는 따로 본다. 주체를 알 수 없는 유즈케이스끼리의 연관은 보지 않는다(품은 요소의 문제는 이미 알렸다)."""
    if _step(rel):
        if rel.kind == "dependency" and s == t == "use_case":
            return "self_step" if rel.source == rel.target else None
        return "step"
    if rel.kind == "generalization":
        return "system_generalization" if "system" in (s, t) else "mixed_generalization" if s != t else None
    if "system" in (s, t):
        return "system_association" if rel.kind == "association" else "system_dependency"
    if rel.kind != "association":
        return None
    if s == t == "actor":
        return "actor_association"
    if s == t == "use_case":
        (known, here), (sure, there) = subject(rel.source), subject(rel.target)
        if known and sure and here == there:
            return "use_case_association"
    return None


def _graph(edge: Edge) -> Optional[str]:
    """고리를 보는 관계면 그 그래프 이름(일반화·«include»·«extend»)."""
    kind, _, _, stereotype = edge
    if kind == "generalization":
        return kind
    return stereotype if kind == "dependency" and stereotype in STEPS else None


def _same(edge: Edge) -> tuple:
    """같은 관계로 치는 열쇠 — 연관은 방향이 없고, 의존은 stereotype이 다르면 다른 관계다."""
    kind, a, b, stereotype = edge
    if kind == "association":
        return kind, frozenset((a, b))
    return (kind, a, b, stereotype) if kind == "dependency" else (kind, a, b)


class _Plan:
    """고치는 법을 모두 따랐을 때 남을 관계. 오류 없는 관계에서 시작해, 오류마다 입력 순서대로 고치는 법이 권하는 관계를 더한다.
    권하는 관계와 같은 관계가 이미 있거나(권한 것 포함) 권하는 관계가 일반화·«include»·«extend» 고리를 만들면 권하지 않고 지우라고
    한다.
    같은 관계와 고리는 관계가 있어야 생기는 문제라, 권한 관계를 다 더한 집합에 문제가 없으면 어느 것을 고르거나 지워도 문제가 생기지
    않는다. 종류가 다른 관계가 같은 두 끝을 이어 선이 포개지는 것은 검사가 알리고 꺾는 점(via)으로 푼다."""

    def __init__(self) -> None:
        self.edges: dict[tuple, Optional[str]] = {}  # 같은 관계 열쇠(_same) → 그 관계를 권한 오류의 자리(입력에 있으면 None)
        # 일반화는 자식 → 부모들, «include»·«extend»는 포함·확장하는 쪽 → 포함·확장되는 쪽들
        self.graphs: dict[str, dict[str, list[str]]] = {"generalization": {}, "include": {}, "extend": {}}

    def add(self, edge: Edge, origin: Optional[str] = None) -> None:
        _, a, b, _ = edge
        self.edges.setdefault(_same(edge), origin)
        if (graph := _graph(edge)) is not None and a != b:
            self.graphs[graph].setdefault(a, []).append(b)

    def clash(self, edge: Edge) -> Optional[str]:
        """edge를 더하면 생기는 문제의 글. 없으면 None."""
        kind, a, b, _ = edge
        if (key := _same(edge)) in self.edges:
            if kind == "association":
                what = "an association between the two ends"
            elif kind == "dependency":  # 의존은 stereotype이 다르면 다른 관계다 — 밝히지 않으면 다른 stereotype의 의존도 막힌 것으로 읽힌다
                # 사용자가 준 stereotype 앞에는 관사를 짐작하지 않는다(«uses»는 모음 글자로 시작해도 a)
                what = "a dependency " + (f"with stereotype «{edge[3]}» and" if edge[3] else "without a stereotype and")
                what += " the same from and to"
            else:
                what = f"{article(kind)} with the same from and to"
            origin = self.edges[key]
            return f"{what} {'already exists' if origin is None else f'would come from the fix for {origin}'}"
        graph = _graph(edge)
        if graph is not None and (back := parent_path(self.graphs[graph], b, a)) is not None:
            label = "generalization" if graph == "generalization" else f"«{graph}» dependency"
            keys = [("generalization", x, y) if graph == "generalization" else ("dependency", x, y, graph)
                    for x, y in zip(back, back[1:])]
            # 고리의 관계 가운데 다른 오류의 고치는 법이 만들 것이 있으면 밝힌다 — 입력에 있는 고리로 읽히지 않게
            origins = list(dict.fromkeys(o for key in keys if (o := self.edges.get(key)) is not None))
            how = f" — once the fix for {either(origins, 'and')} is applied" if origins else ""
            return f"as {article(label)}, it would form a cycle ({' → '.join(_show(k) for k in [a, *back])}{how})"
        return None

    def offer(self, path: str, what: str, options: list[tuple[str, str, Union[Edge, list[Edge]], str]], maybe: bool,
              together: str = "") -> str:
        """options는 (뒤에 말이 이어지는 꼴, 끝맺는 꼴, 그 말대로 바꾼 관계 — 여럿이면 다 되어야 한다, 그 바꿈을 부르는 말 — 의존·일반화 등) — 다른 뜻의
        바꿈이다. 문제가 없는 것만 권하고 그 관계를 계획에 더한다. 막힌 바꿈은 이유를 적는다 — 적지 않으면 그 바꿈도 된다고 읽힌다.
        maybe면 권하는 말이 뜻에 따른 것이라(…이면 바꾼다) 끝에 아니면 지우라는 말을 붙인다. what은 이 관계를 부르는
        말(관계·연관·일반화)이다. together는 모든 바꿈이 될 때 하나로 묶어 쓰는 말(뒤에 말이 이어지는 꼴)이다."""
        drop = f"delete this {what}"
        def edges(o) -> list[Edge]:
            return o[2] if isinstance(o[2], list) else [o[2]]

        def problem(o) -> Optional[str]:
            found = list(dict.fromkeys(p for p in map(self.clash, edges(o)) if p))
            # 두 방향(_either)이 다 막혔으면 거꾸로의 이유도 적는다 — 하나만 적으면 뒤집으면 되는 것으로 읽힌다
            return None if not found else found[0] if len(found) == 1 else f"{found[0]}; with from and to swapped, {found[1]}"

        problems = [problem(o) for o in options]
        good = [o for o, p in zip(options, problems) if p is None]
        for o in good:
            for edge in edges(o):
                self.add(edge, path)
        if not good:  # 바꿈이 여럿이면 저마다 막힌 이유를 이름과 함께 적는다
            if len(options) == 1:
                return f"{sentence(problems[0])}. {sentence(drop)}"
            return "".join(f"{sentence(o[3])} is not an option ({p}). " for o, p in zip(options, problems)) + sentence(drop)
        # 막힌 바꿈은 앞에 따로 적는다 — 권하는 말 뒤에 붙이면 그 말의 조건처럼 읽힌다
        blocked = "".join(f"{sentence(o[3])} is not an option ({p}). " for o, p in zip(options, problems) if p)
        said = [together] if together and len(good) == len(options) else [o[0] for o in good]
        if maybe:
            said.append(f"otherwise {drop}")
        else:  # 뜻에 따르지 않는 바꿈은 끝맺는 꼴로 쓴다(together는 maybe일 때만 쓴다)
            said[-1] = good[-1][1]
        return blocked + sentence("; ".join(said))


class _InOrder(Reader):
    """규칙 오류를 모아 두는 읽기. 입력 순서(요소 다음 관계, 그 안에서는 입력의 자리, 같은 자리면 알린 순서)로 다른 읽기에 넘긴다 —
    규칙마다 따로 보느라 알린 순서가 입력 순서와 다르다."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, str]] = []

    def fail(self, path: str, message: str) -> None:
        self.found.append((path, message))

    def flush(self, r: Reader) -> None:
        def order(path: str) -> tuple[bool, int]:
            m = re.match(r"(\w+)\[(\d+)\]", path)
            return (False, 0) if m is None else (m.group(1) == "relations", int(m.group(2)))

        for path, message in sorted(self.found, key=lambda found: order(found[0])):
            r.fail(path, message)


# 사람이 고르는 끝을 권할 때 — 고를 요소를 몰라 계획으로 볼 수 없다
PICK = " (pick one so that the relation does not go to itself, form a cycle, or duplicate an existing relation)"
UNASSOCIATED = "remove multiplicity and navigable if present"  # 연관을 다른 종류로 바꾸라고 할 때 — 그 칸은 연관만 받는다
UNASSOCIATE = f" ({UNASSOCIATED})"
FLIP = "you may swap from and to to fit the meaning"
ACTOR_TO_USE_CASE = "Connect an actor and a use case with an association without a stereotype."


def _either(plan: _Plan, clause: str, edge: Edge, name: str, side: str, extra: str = "") -> tuple[str, str, list[Edge], str]:
    """방향이 없는 연관을 방향이 있는 관계(edge — from·to는 연관 그대로)로 바꾸라는 바꿈 하나(_Plan.offer의 options 꼴). side는
    from이 무엇인지(포함하는 쪽·자식 등)이고, extra는 같은 괄호에 덧붙일 말이다. 뜻에 맞게 from·to를 바꿔도 되게 두 방향을 다 계획으로 보고, 한 방향만 되면 어느 쪽인지
    적는다. 두 방향 다 막히면 offer가 막힌 이유를 적는다."""
    kind, a, b, stereotype = edge
    back = (kind, b, a, stereotype)
    ahead, behind = plan.clash(edge), plan.clash(back)
    if ahead is None and behind is None:
        return f"{clause} (from is the {side}{extra} — {FLIP})", "", [edge, back], name
    if ahead is None:
        return f"{clause} (from is the {side}{extra} — do not swap from and to: {behind})", "", [edge], name
    if behind is None:
        return f"{clause} (from is the {side}{extra} — not as given; swap from and to: {ahead})", "", [back], name
    return clause, "", [edge, back], name  # offer가 두 방향의 막힌 이유를 함께 적는다


def _explain(plan: _Plan, fault: str, path: str, rel: B.Relation, s: str, t: str,
             subject: Callable[[str], tuple[bool, Optional[str]]]) -> tuple[str, str]:
    """틀린 관계(fault — _fault가 낸 규칙 이름)의 (오류 자리, 오류 글). subject는 from 쪽 유즈케이스의 주체(시스템 경계)다."""
    a, b, ends = rel.source, rel.target, ends_of(rel, s, t)
    if fault == "self_step":
        return path, f"a use case cannot {_stereo(rel)} itself («{_stereo(rel)}») — delete this relation"
    if fault == "step":
        # 고칠 곳: 경계가 끼면 경계 쪽 끝(관계 자리), 유즈케이스끼리면 kind, 그 밖에는 stereotype을 단 자리
        where = path if "system" in (s, t) else _at(path, "kind" if s == t == "use_case" else "stereotype")
        return where, (f"«include» and «extend» only go on a dependency between use cases (this relation is {rel.kind!r}, "
                       f"{ends}). {_step_fix(plan, path, rel, s, t, subject)}")
    if fault == "system_generalization":
        keys = ", ".join(_show(k) for k, kind in ((a, s), (b, t)) if kind == "system")
        other = _other(s, t)
        how = (f"change the system boundary end to {'an actor' if other == 'actor' else 'a use case'}{PICK}" if other
               else f"make from and to both actors or both use cases{PICK}")
        return path, (f"a system boundary ({keys}) cannot be an end of a generalization — a generalization connects actors to "
                      f"actors and use cases to use cases. {sentence(how)}; otherwise delete this generalization")
    if fault == "mixed_generalization":
        how = plan.offer(path, "generalization", [("if the actor uses the use case, change kind to 'association'", "",
                                                   ("association", a, b, None), "association")], maybe=True)
        return path, (f"the two ends of the generalization are of different kinds ({ends}) — a generalization connects actors "
                      f"to actors and use cases to use cases. {how}")
    systems = ", ".join(end_of(side, key, kind) for side, key, kind in (("from", a, s), ("to", b, t)) if kind == "system")
    if fault == "system_association":
        other = {"actor": "a use case that the actor uses", "use_case": "an actor that uses the use case"}.get(_other(s, t) or "")
        how = f"change the system boundary end to {other}" if other else "make from and to an actor and a use case"
        return path, (f"an association touches a system boundary ({systems}) — an association connects an actor and a use "
                      f"case. {sentence(how)}{PICK}; otherwise delete this association")
    if fault == "system_dependency":
        other = _other(s, t)
        if other == "actor":
            how = ("if the actor uses a use case, change kind to 'association' and change the system boundary end to that "
                   "use case; if you meant a dependency, change only the system boundary end to a use case")
        else:
            how = ("change the system boundary end to an actor or a use case" if other
                   else "make from and to actors or use cases")
        return path, (f"a dependency touches a system boundary ({systems}) — do not connect any relation to a system boundary "
                      f"(the boundary draws the scope of the system). {sentence(how)}{PICK}; otherwise delete this dependency")
    if fault == "actor_association":
        return path, (f"an association connects two actors ({ends}) — an actor connects to use cases with associations. "
                      f"{_actors_fix(plan, path, rel, 'association')}")
    assert fault == "use_case_association", fault
    here = subject(a)[1]
    where = f"inside the same system boundary ({_show(here)})" if here is not None else "outside any system boundary"
    problem = (f"an association connects use cases {where} ({ends}) — use cases inside the same system boundary, or both "
               "outside any boundary, are not connected by an association")
    change = f"change kind to 'dependency'{UNASSOCIATE} and set stereotype to"
    options = [_either(plan, f"if it is an «include», {change} 'include'", ("dependency", a, b, "include"), "«include»",
                       "including side"),
               _either(plan, f"if it is an «extend», {change} 'extend'", ("dependency", a, b, "extend"), "«extend»",
                       "extending side")]
    together = ""
    if all(len(o[2]) == 2 for o in options):
        together = (f"if it is an «include» or an «extend», {change} 'include' or 'extend' (from is the including or extending "
                    f"side — {FLIP})")
    if rel.stereotype is not None:  # «include»·«extend» 밖의 stereotype — 그 뜻대로 의존으로만 바꿔도 된다
        options.append((f"if you meant a dependency with stereotype {_show(rel.stereotype)}, change only kind to 'dependency'{UNASSOCIATE}", "",
                        ("dependency", a, b, _stereo(rel)), "dependency"))
        together = ""
    how = plan.offer(path, "association", options, maybe=True, together=together)
    return path, f"{problem}. {how}"


def _actors_fix(plan: _Plan, path: str, rel: B.Relation, what: str) -> str:
    """액터끼리 잇는 관계(what — 연관·관계)의 고치는 법. 액터끼리는 일반화만 긋는다. 자기 자신으로 가는 연관·일반화는 관계 종류가
    먼저 막는다(RELATIONS의 reflexive)."""
    if rel.kind == "generalization":  # «include»·«extend»를 단 일반화
        options = [("if you meant a generalization between actors, remove the stereotype", "",
                    ("generalization", rel.source, rel.target, None), "generalization")]
    else:
        drop = " remove the stereotype and" if _step(rel) else ""
        fields = f", {UNASSOCIATED}" if rel.kind == "association" else ""  # UNASSOCIATE를 from 괄호에 함께
        clause = f"if one actor is a kind of the other,{drop} change kind to 'generalization'"
        options = [_either(plan, clause, ("generalization", rel.source, rel.target, None), "generalization", "child", fields)]
    return plan.offer(path, what, options, maybe=True)


def _step_fix(plan: _Plan, path: str, rel: B.Relation, s: str, t: str,
              subject: Callable[[str], tuple[bool, Optional[str]]]) -> str:
    """«include»·«extend»를 유즈케이스 사이의 의존이 아닌 관계에 달았을 때의 고치는 법. subject는 유즈케이스의 (알 수 있는지,
    주체)다 — 주체가 다른 유즈케이스끼리는 stereotype만 빼면 연관으로 받는다."""
    a, b, stereotype = rel.source, rel.target, _stereo(rel)
    if a == b:  # 유즈케이스가 자기 자신을 포함·확장하는 의존은 _explain이 본다
        if rel.kind == "dependency" and s == "actor":  # 액터의 자기 의존은 받는다(시스템 경계에는 관계를 잇지 않는다)
            return plan.offer(path, "relation", [("if you meant a dependency, remove the stereotype", "", ("dependency", a, a, None),
                                                  "dependency")], maybe=True)
        return "Delete this relation from an element to itself"
    if s == t == "use_case":  # 관계 종류만 틀렸다(연관·일반화)
        dependency = ("dependency", a, b, stereotype)
        if rel.kind == "generalization":
            meant = f"if it is an «{stereotype}»"
            return plan.offer(path, "relation", [(f"{meant}, change kind to 'dependency'", "", dependency, "dependency"),
                                                 ("if you meant a generalization, remove the stereotype", "",
                                                  ("generalization", a, b, None), "generalization")], maybe=True)
        side = "including side" if stereotype == "include" else "extending side"
        options = [_either(plan, "change kind to 'dependency'", dependency, "dependency", side, f", {UNASSOCIATED}")]
        (known, here), (sure, there) = subject(a), subject(b)
        if known and sure and here != there:  # 주체가 다르면 연관은 받는다
            options.append(("if you meant an association, remove the stereotype", "", ("association", a, b, None),
                            "association"))
        return plan.offer(path, "relation", options, maybe=True)
    if "system" in (s, t):
        other = _other(s, t)
        if other == "actor":
            todo = ([f"change the system boundary end to a use case that the actor uses{PICK}"]
                    + ([] if rel.kind == "association" else ["change kind to 'association'"]) + ["remove the stereotype"])
            return f"{ACTOR_TO_USE_CASE} {sentence(either(todo, 'and'))}; otherwise delete this relation"
        where = "change the system boundary end to a use case" if other == "use_case" else "make from and to use cases"
        todo = [f"{where}{PICK}"] + ([] if rel.kind == "dependency" else
                                     [f"change kind to 'dependency'{UNASSOCIATE if rel.kind == 'association' else ''}"])
        return f"{sentence(either(todo, 'and'))}; otherwise delete this relation"
    if s == t == "actor":
        if rel.kind == "dependency":  # 액터 사이 의존은 받는다 — stereotype만 빼도 된다
            return plan.offer(path, "relation", [("if you meant a dependency, remove the stereotype", "",
                                                  ("dependency", a, b, None), "dependency"),
                                                 ("if one actor is a kind of the other, remove the stereotype and change kind "
                                                  "to 'generalization' (from is the child)", "", ("generalization", a, b, None),
                                                  "generalization")], maybe=True)
        return _actors_fix(plan, path, rel, "relation")  # 일반화(stereotype만 틀렸다)나 연관(액터끼리 연관도 틀렸다)
    association = ("association", a, b, None)
    if rel.kind == "dependency":  # 액터와 유즈케이스 사이 의존은 받는다 — stereotype만 빼도 된다
        how = plan.offer(path, "relation", [("if it is an association, change kind to 'association' and remove the stereotype",
                                             "", association, "association"),
                                            ("if you meant a dependency, remove only the stereotype", "",
                                             ("dependency", a, b, None), "dependency")], maybe=True)
        return f"{ACTOR_TO_USE_CASE} {how}"
    change = ("remove the stereotype" if rel.kind == "association"
              else "change kind to 'association' and remove the stereotype")
    how = plan.offer(path, "relation", [("", change, association, "association")], maybe=False)
    return f"{ACTOR_TO_USE_CASE} {how}"


RULES = UseCaseRules()
SPEC = Spec(SHAPES, RELATIONS, ELEMENT_WORDS, list_field="elements", navigable="none", rules=RULES)


def parse(data: Any) -> Diagram:
    return B.parse(SPEC, data)


def render(data: Any, scale: float = SCALE) -> Drawing:
    return B.render(SPEC, data, scale)


_ONE_LINE = _system_name_height(1)

ELEMENTS = f"""- elements: list of elements (at least one).
  - kind (required): "actor" (stick figure — the name goes outside it), "use_case" (ellipse with the name in the center — it grows to \
fit the name), "system" (system boundary — a rectangle with the name at the top middle, use cases go inside).
  - name (required), id: see "Common input (keys and names)".
  - left, top (required): top-left corner of the position (the position of an actor covers the figure and the name).
  - in: key of the system boundary that holds this element. See "Elements inside elements (nesting)". Rule: an actor is a person or an \
external system outside the system, so an actor inside a system boundary (in) is an input error.
  - width, height: minimum size of the position of a use case or a system boundary; it grows to fit the text and inner elements. Not \
for an actor.
  {NAME_SIDE} Actors only.
  - Lines aim at the center of the shape and end at the rectangle around the figure of an actor ({ACTOR_FIGURE[0]}px wide and \
{ACTOR_FIGURE[1]}px high, without the name), the ellipse of a use case, or the rectangle of a system boundary. The name area of a system \
boundary is the place of its name text at the top middle, and the inner area for elements is below it — its top edge is {_ONE_LINE}px \
below top for a one-line name and {LABEL_LINE}px lower for each further line (so inner use cases start at top + {_ONE_LINE + NEST_PAD} \
with a one-line name)."""

TIPS = f"""Use case diagram layout tips:
- Line up the use cases vertically inside the system boundary, with the use cases they include or that extend them («include», \
«extend») beside that column.
- Put actors outside the system boundary on its left and right, with the name on the left ("left") of a left actor and on the right \
("right") of a right actor (name_side). With the name at the bottom (the default), association lines to lower use cases, and generalization \
lines coming up from child actors below, easily pass through the name and fail.
- For a generalization between actors, put the parent actor on top and the child actor below it. Between use cases too, put the parent \
on top.
- Draw «include» from the base use case to the included one, and «extend» from the extending use case to the base one — both are kind \
"dependency" with a stereotype.
{spacing_tips(SPEC, "relation names and stereotypes")}"""

INTRO = f"""Draws a use case diagram as a PNG and checks it. Draws actors, \
use cases and system boundaries, connected by associations, dependencies («include», «extend») and generalizations. {drawn_as_given()}"""

TOOL = box_tool(INTRO, SPEC, TIPS)
ARGS = box_args(SPEC, ELEMENTS, relation_fields(SPEC))
