"""AI가 배치하는 그림의 공용 검사: 그린 결과(boxdiagram.Drawing)를 읽어 합격·불합격과 알림을 낸다.

불합격은 문서에 못 넣는 그림이다 — 선(선 끝 모양 포함)이 요소·글자·다른 선을 가로지르거나 그것들에 붙어 한데
보이는 것, 요소나 글자끼리 겹치는 것이다. 관계 이름은 자리 잡기가 그 관계의 선 위에 얹고(boxdiagram), 이름이 얹힌 그 선
구간은 이름을 지나도 된다. 종류는 KINDS에 낸 순서대로 있다. 선끼리 엇갈린 곳, 읽기에서 나온 표기 규칙 알림, 그림
크기는 알림으로만 준다.
상속·실체화처럼 공유 줄기를 받는 관계에서 자식 여럿의 선이 한 줄기로 부모의 한 삼각형에 모이는 것은 포개짐으로도, 선 끝
모양에 닿는 것으로도 치지 않는다. 공유 줄기처럼 여러 선이 한 자리에 겹쳐 그려진 곳이 걸리면 한 항목으로 묶어 알린다.

요소는 실제 테두리(사각형·타원·볼록 다각형)로 본다. 안에 다른 요소가 없는 요소는 선 위에 그리므로 끝 요소 안으로 들어간
선은 가려 보이지 않고, 요소 안 글자에 닿는 선은 그 요소를 먼저 지난다. 그래서 요소 안 글자를 지나는 선은 "선이 요소를
지난다" 한 항목으로 알린다. 안에 다른 요소를 품은 요소(바깥 요소)는 선보다 먼저 그리고, 선의 끝 요소를 품은 바깥 요소는 그
선이 안을 지나거나 테두리를 건너도 된다 — 다만 테두리를 따라가거나 이름 칸을 지나면 안 된다. 선 글자도 그 안에 놓일 수 있다.
"""
from __future__ import annotations

import math
import operator
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator, Optional, Union

from .boxdiagram import (ARROW_BEND, ARROW_HEAD, BOX_WORDS, LABEL_CLEAR, NEST_PAD, PLACE_EPS, Drawing, HeadMark, Layout, NameZone,
                         PlacedBox, PlacedRelation, SIDE_EPS, TRIANGLE, Words, kind_aim)
from .canvas import Line, Point, Polygon
from .geom import (Border, Box, RectBorder, Segment, alongside, axis_gap, between, border_gap, crossings, distance, enters,
                   grow, hits, inside, meets, outline, overlap, span)
from .report import Finding, Notice, article, either, fmt_num, fmt_rect, nouns, round1, sentence
from .report import Report as _Report

# 검사 여유값(논리 좌표 px)
BOX_CLEARANCE = 4  # 요소를 사방으로 이만큼 넓힌 곳에 선이나 다른 요소가 닿으면 지나간·겹친 것으로 본다
TEXT_CLEARANCE = LABEL_CLEAR  # 선 글자 상자를 넓히는 폭. 글자 자리를 고를 때와 같아야 도구가 빈 자리로 고른 글자가 합격한다
OVERLAP_GAP = 2  # 나란한 두 선의 가운데가 이만큼 안이면 한 선으로 보인다
OVERLAP_MIN = 4  # 그렇게 붙어 가는 길이가 이보다 길면 포개진 것으로 본다(선이 끝 요소 테두리 BOX_CLEARANCE 안을 가는 길이도)
PARALLEL_SIN = 0.05  # 두 선분 사이 각의 사인이 이 안이면(약 3°) 나란하다고 본다
LINE_EPS = 1e-6  # 점이 선에서 이 안이면 선 위로 본다(엇갈림이 아니라 맞닿음)
HEAD_HIDE = 2  # 선 끝 모양이 그 끝의 요소 안으로 이만큼 넘게 들어가면 가려진(들어간) 것으로 본다(살짝 들어가는 건 테두리 밑으로 일부러 넣은 것)
OWN_MARGIN = 0.5  # 같은 선의 끝에 단 삼각형·마름모는 선이 그 안쪽으로 이만큼 넘게 들어가야 지난 것으로 본다(테두리에 닿거나 따라가면 이어진 것)

ROLES = {"name": "name", "from_multiplicity": "from multiplicity", "to_multiplicity": "to multiplicity"}
KINDS = (  # 불합격 종류(이 순서로 낸다)
    "box_overlap",  # 요소끼리 겹치거나 붙었다(품고 품긴 사이는 빼고)
    "inner_off_area",  # 안의 요소가 바깥 요소의 칸(안의 요소를 두는 곳) 밖으로 나가거나 테두리·이름 칸에 붙었다
    "line_through_box",  # 선이 양 끝도 아니고 끝을 품지도 않은 요소를 지나거나 붙어 지나간다
    "line_through_name",  # 선이 끝 요소의 몸통 밖 이름 칸이나, 끝을 품은 요소의 이름 칸을 지나거나 붙어 지나간다
    "line_along_container",  # 선이 끝을 품은 요소의 테두리 선을 따라간다
    "line_along_own_box",  # 선이 끝 요소 테두리에 붙어 간다(그 요소에 닿는 끝 구간은 빼고)
    "head_near_own_box",  # 선 끝 모양이 그 선의 다른 끝 요소 테두리에 붙는다
    "head_under_own_box",  # 선 끝 모양이 그 끝의 요소 안으로 들어간다(선 뒤에 그린 요소면 가려진다)
    "line_overlap",  # 선끼리 포개지거나 한 선이 왔던 길을 되짚는다
    "line_through_head",  # 선이 선 끝 모양에 닿는다
    "head_overlap",  # 선 끝 모양끼리 겹친다
    "line_through_text",  # 선이 선 글자를 지난다
    "text_on_box",  # 선 글자가 요소에 겹친다(끝을 품은 요소면 그 테두리 선·이름 칸에)
    "text_overlap",  # 선 글자끼리 겹친다
)
NESTED_KINDS = ("inner_off_area", "line_through_name", "line_along_container")  # 안에 요소를 두거나 이름 칸이 있는 그림에서만 난다


def label_hint(w: Words) -> str:
    return (f"The tool places line labels on the line (relation names) or in free space around it, and found no free "
            f"space — move the {w.nouns} apart, or add bend points (via) to clear the space around the line.")


def crossing_hint(w: Words) -> str:
    return f"To reduce crossings, change the order or positions of the {w.nouns}, or add bend points (via) to route around."


def bend_away(w: Words) -> str:
    """화살촉 쪽 끝 구간을 꺾을 때 꺾는 점을 뗄 거리. relations 인자 설명의 via 줄(guide.arrow_bend)과, 선이 끝에 단 화살촉에 닿는 항목의 고치는 법이
    함께 쓴다."""
    return (f"When you bend the end segment on the arrowhead side, keep that bend point at least {ARROW_BEND}px from the "
            f"{w.noun} {w.edge} (farther if the segment before it slants back toward the arrowhead)")


def _passed(w: Words) -> str:
    return (f"Passed — no line passes through or overlaps {article(w.noun)} or text (except the segment that carries its own "
            f"relation name).")


def _shrink(w: Words) -> str:
    return f"move the {w.nouns} closer together or lower the scale"


@dataclass(frozen=True)
class Report(_Report):
    """report.Report에 선끼리 엇갈린 곳(crossings, 알림)과 표기 규칙 알림(notices — 읽기에서 나온 Drawing.notices)을 더한다.
    Finding의 elements는 요소 열쇠나 관계 기록의 owner이고, 불합격 종류는 KINDS, 알림 종류는 crossing이다. words는 합격 문구·
    고치는 법에 쓰는 말이다."""

    crossings: tuple[Finding, ...] = field(kw_only=True)
    words: Words = field(kw_only=True, repr=False)
    notices: tuple[Notice, ...] = field(kw_only=True, default=())

    # 클래스에서 읽으면 클래스도 도구의 말(상자)로 쓴 문구이고, 결과마다 그 도구의 말로 바꿔 둔다
    PASSED = _passed(BOX_WORDS)
    SHRINK = _shrink(BOX_WORDS)

    def __post_init__(self):
        object.__setattr__(self, "PASSED", _passed(self.words))
        object.__setattr__(self, "SHRINK", _shrink(self.words))

    def _extra(self) -> dict:
        return {"crossings": [f.to_dict() for f in self.crossings], "notices": [n.to_dict() for n in self.notices]}

    def _notices(self) -> list[str]:
        """표기 규칙 알림은 있을 때만 낸다(규칙에 맞는 입력의 결과 글은 그대로다)."""
        rules = ([f"Notice — notation rules: {len(self.notices)} (not failures — leave them if they are what you meant)"]
                 + [f"- {n}" for n in self.notices]) if self.notices else []
        return (rules + [f"Notice — line crossings: {len(self.crossings)}" + (f". {crossing_hint(self.words)}" if self.crossings else "")]
                + [f"- {f.problem}" for f in self.crossings])


@dataclass(frozen=True, eq=False)
class _Box:
    """검사가 보는 요소. first면 선보다 먼저 그렸다(안에 다른 요소를 품었다)."""

    placed: PlacedBox
    noun: str
    first: bool

    @property
    def name(self) -> str:
        return self.placed.key

    @property
    def rect(self) -> Box:
        return self.placed.rect

    @property
    def border(self) -> Border:
        return self.placed.border

    @property
    def zones(self) -> tuple[NameZone, ...]:
        return self.placed.zones

    @property
    def title(self) -> str:
        return f"{self.noun} {self.name} ({fmt_rect(self.rect)})"


@dataclass(frozen=True)
class _Head:
    """선 끝 모양 — 칠한 다각형(삼각형·마름모)이나 열린 선(화살촉, 소켓 반원 등). 이름(name)과 선 끝에 닿은 점(tip)은 그린 기록의
    점 개수로 짐작하지 않고 그 모양의 정의에서 받는다(HeadMark)."""

    name: str
    points: tuple[Point, ...]
    closed: bool
    tip: Point
    edges: tuple[Segment, ...]

    @classmethod
    def of(cls, record: Union[Line, Polygon], mark: HeadMark) -> _Head:
        return cls(mark.name, record.points, isinstance(record, Polygon), mark.tip, tuple(outline([record])))

    def holds(self, segments: Iterable[Segment]) -> bool:
        """선분 끝점이 이 모양(삼각형·마름모) 안에 있는지."""
        return self.closed and any(inside(v, self.points) for s in segments for v in s)

    def near(self, segments: Iterable[Segment]) -> bool:
        """선분들이 이 모양 테두리에서 OVERLAP_GAP 안으로 다가오거나 안에 드는지 — 그만큼 붙으면 모양과 선이 한데 붙어 보인다."""
        segments = tuple(segments)
        return (any(distance(s, e, LINE_EPS) <= OVERLAP_GAP for s in segments for e in self.edges)
                or self.holds(segments))

    def meets(self, other: _Head) -> bool:
        return self.near(other.edges) or other.near(self.edges)


@dataclass(frozen=True)
class _MissedAim:
    """도착 요소의 종류마다 향하는 점을 따르지 않고 위·아래 변으로 가운데에 들어간 선의 그 점."""

    label: str  # 관계 종류 이름
    point: Point
    side: int  # 들어온 변 — 아래 1·위 -1
    near: Box  # 도착 요소를 끝 삼각형 길이만큼 넓힌 곳 — 걸린 곳이 여기 닿아야 그 점을 따라 풀린다


@dataclass(frozen=True, eq=False)
class _Relation:
    index: int
    placed: PlacedRelation
    points: tuple[Point, ...]  # 그린 선의 점
    heads: tuple[_Head, ...]
    path: tuple[Segment, ...]  # 선만(선 끝 모양 빼고)
    segments: tuple[Segment, ...]  # 선과 선 끝 모양의 테두리
    bounds: Box  # segments를 덮는 상자
    end_shape: Optional[_Head]  # to 쪽 끝의 삼각형·마름모
    trunk: bool  # 공유 줄기를 받는 관계 종류인지
    holders: frozenset[str]  # 끝 요소를 품은 요소들
    missed_aim: Optional[_MissedAim] = None

    @property
    def owner(self) -> str:
        return self.placed.owner

    @property
    def via(self) -> bool:
        return bool(self.placed.relation.via)

    @property
    def name(self) -> str:
        return f"{self.owner} (relations[{self.index}])"

    @property
    def title(self) -> str:
        return f"line {self.name}"

    def _ends_at(self, box: str) -> list[int]:
        """끝 요소 box에 닿는 끝(points의 처음 0, 마지막 -1)."""
        rel = self.placed.relation
        return [i for i, name in ((0, rel.source), (-1, rel.target)) if name == box]

    def heads_at(self, box: str) -> list[_Head]:
        """끝 요소 box에 닿는 끝에 얹힌 선 끝 모양."""
        tips = [self.points[i] for i in self._ends_at(box)]
        return [h for h in self.heads if any(math.dist(h.tip, t) <= LINE_EPS for t in tips)]

    def away_from(self, box: str) -> tuple[tuple[Segment, ...], tuple[Segment, ...]]:
        """끝 요소 box에 붙어 가는지 볼 (선 구간, 선 끝 모양 테두리). 그 요소에 닿는 끝 구간과 그 끝에 얹힌 선 끝 모양은 뺀다 —
        끝 구간은 요소 가운데를 향해 나가므로, 넓은 요소 테두리를 비스듬히 나가는 평범한 선도 처음 몇 px는 테두리에 붙어 있다."""
        drop = {0 if i == 0 else len(self.path) - 1 for i in self._ends_at(box)}
        attached = self.heads_at(box)
        return (tuple(s for i, s in enumerate(self.path) if i not in drop),
                tuple(e for h in self.heads if h not in attached for e in h.edges))

    def over_own(self, head: _Head) -> list[Segment]:
        """이 선이 끝에 단 모양 head를 지나는 구간들. 그 모양이 얹힌 끝 구간은 빼고, 삼각형·마름모는 안쪽으로 OWN_MARGIN 넘게
        들어간 구간만 친다 — 테두리에 닿거나 따라가는 것(끝 구간이 모양 길이와 같은 직교 꺾음, 밑변으로 올라와 붙는 꺾음)은 선이
        모양에 이어진 것이다. 열린 모양(화살촉·소켓 반원)은 끝 구간에만 붙어 있어, 다른 구간이 다른 관계의 선처럼 OVERLAP_GAP 안으로
        다가오면 모양과 선이 한데 붙어 보인다(끝 구간이 화살촉 길이와 같은 직각 꺾음은 갈래 끝 옆 1.2px을 지난다)."""
        end = self._end_of(head)
        rest = [s for i, s in enumerate(self.path) if i != end]
        if head.closed:
            return [s for s in rest if enters(s, head.points, OWN_MARGIN)]
        return [s for s in rest if head.near([s])]

    def _end_of(self, head: _Head) -> int:
        """선 끝 모양 head가 얹힌 끝 구간의 path 번호(0부터)."""
        return 0 if math.dist(head.tip, self.points[0]) <= LINE_EPS else len(self.path) - 1

    def bent_beside(self, head: _Head, hit: tuple[Segment, ...]) -> bool:
        """화살촉이 얹힌 끝 구간과 꺾여 이어진 앞 구간이 그 화살촉에 닿았는지 — 꺾는 점을 끝 요소에서 더 떼면 풀리는 경우다(멀리 있는
        다른 구간이 화살촉을 지나는 것은 꺾는 점을 떼어도 안 풀린다)."""
        end = self._end_of(head)
        nxt = 1 if end == 0 else end - 1
        return head.name == ARROW_HEAD.name and len(self.path) > 1 and any(_same(self.path[nxt], s) for s in hit)


@dataclass(frozen=True, eq=False)
class _Label:
    """segment는 이름을 그 관계의 선 위에 얹었을 때 얹은 구간의 번호다(Label.segment)."""

    relation: _Relation
    role: str
    text: str
    box: Box
    segment: Optional[int] = None

    @property
    def title(self) -> str:
        return f"{ROLES[self.role]} '{self.text}' of relation {self.relation.name} at ({fmt_rect(self.box)})"


Pairs = list[tuple[_Relation, _Relation]]
Overlap = tuple[_Relation, _Relation, list[Segment]]  # 포개진 두 선과 포개진 조각들


def check(drawing: Drawing) -> Report:
    lay = drawing.layout
    w = lay.spec.words
    boxes, relations, labels = _read(drawing)
    pairs = [(r, o) for i, r in enumerate(relations) for o in relations[i + 1:]
             if meets(grow(r.bounds, OVERLAP_GAP), o.bounds)]  # 서로 닿을 수 있는 두 선(앞 선, 뒤 선)
    retraces, overlaps = _line_overlaps(relations, pairs)
    near = _overlap_pieces(overlaps)
    failures = [*_box_overlaps(boxes, lay, w), *_inner_off_area(boxes, lay, w), *_lines_through_boxes(relations, boxes, w),
                *_lines_through_names(relations, boxes, w), *_lines_along_containers(relations, boxes, w),
                *_heads_under_own_box(relations, boxes, w), *retraces, *_merged_overlaps(overlaps),
                *_lines_through_heads(relations, pairs, near, w), *_head_overlaps(relations, pairs, near, w),
                *_lines_through_labels(relations, labels, w), *_labels_on_boxes(labels, boxes, w), *_label_overlaps(labels, w)]
    failures.sort(key=lambda f: KINDS.index(f.kind))
    measured = drawing.canvas.measure()
    if measured is None:
        raise ValueError("nothing has been drawn")
    return Report(tuple(failures), measured.size, measured.png, drawing.canvas.scale,
                  crossings=tuple(_crossings(relations, pairs, w)), words=w, notices=drawing.notices)


def _read(drawing: Drawing) -> tuple[list[_Box], list[_Relation], list[_Label]]:
    """요소 자리와 관계선의 점은 자리 잡기 결과에서, 선 끝 모양과 선 글자는 관계마다 그린 기록(Drawing.drawn)에서 읽는다."""
    lay = drawing.layout
    boxes = [_Box(p, lay.spec.words.noun, p.key in lay.parents) for p in lay.boxes]
    relations, labels = [], []
    for i, (p, d) in enumerate(zip(lay.relations, drawing.drawn, strict=True)):
        points = d.line.points
        heads = tuple(_Head.of(h, m) for h, m in zip(d.heads, d.marks, strict=True))
        path = tuple(zip(points, points[1:]))
        segments = path + tuple(e for h in heads for e in h.edges)
        end = next((h for h in heads if h.closed and math.dist(h.tip, points[-1]) <= LINE_EPS), None)
        target, missed = lay.by_key[p.relation.target], None
        point = target.aim_of(p.relation.kind)
        if point is not None and p.aim is None and p.relation.source != p.relation.target:
            _, top, _, bottom = target.border.bounds
            side = next((s for s, edge in ((1, bottom), (-1, top)) if abs(points[-1][1] - edge) <= SIDE_EPS), 0)
            if side:
                missed = _MissedAim(lay.kind_of(p.relation).label, point, side, grow(target.border.bounds, TRIANGLE[0]))
        rel = _Relation(i, p, points, heads, path, segments, _cover(segments), end, lay.kind_of(p.relation).trunk,
                        lay.holders(p.relation), missed)
        relations.append(rel)
        labels += [_Label(rel, lab.role, " ".join(t.text for t in texts), span(pt for t in texts for pt in (t.box[:2], t.box[2:])),
                          lab.segment)
                   for lab, texts in zip(p.labels, d.labels, strict=True)]
    return boxes, relations, labels


def _cover(segments: Iterable[Segment]) -> Box:
    return span(pt for s in segments for pt in s)


def _clipped(segments: Iterable[Segment], border: Border) -> list[Segment]:
    """선분마다 테두리 안(테두리 위 포함)에 든 부분."""
    return [c for p, q in segments if (c := border.clip(p, q)) is not None]


def _parts(segments: Iterable[Segment], rect: Box) -> list[Segment]:
    return _clipped(segments, RectBorder(rect))


def _same(a: Any, b: Any) -> bool:
    """두 열쇠가 같은지 — 수는 PLACE_EPS 안이면 같다(계산 순서에 따른 오차나 반올림 경계로 한 자리가 갈리지 않게)."""
    if isinstance(a, tuple) and isinstance(b, tuple):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= PLACE_EPS
    return a == b


class _Places:
    """열쇠가 _same인 항목을 한 자리로 모은다(입력 순서를 지킨다)."""

    def __init__(self) -> None:
        self.items: list[tuple[Any, Any]] = []

    def get(self, key: Any, make: Callable[[], Any]) -> Any:
        for k, v in self.items:
            if _same(k, key):
                return v
        v = make()
        self.items.append((key, v))
        return v

    def values(self) -> list[Any]:
        return [v for _, v in self.items]


_index = operator.attrgetter("index")


def _add(found: list[_Relation], *rels: _Relation) -> None:
    for r in rels:
        if r not in found:
            found.append(r)


def _titles(rels: Iterable[_Relation]) -> str:
    return ", ".join(r.title for r in sorted(rels, key=_index))


def _owners(*groups: Iterable[_Relation]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(r.owner for g in groups for r in sorted(g, key=_index)))


def _box_overlaps(boxes: list[_Box], lay: Layout, w: Words) -> Iterator[Finding]:
    """품고 품긴 사이(여러 겹 포함)가 아닌 두 요소가 겹치거나 BOX_CLEARANCE 안으로 붙었다. 그 요소를 이루는 테두리들(PlacedBox.parts
    — 패키지는 탭과 몸통, 노드는 육각형, 그 밖은 자리 사각형)로 본다. 사각형끼리는 가로·세로 가운데 더 떨어진 쪽의 틈으로, 다른
    모양이 끼면 테두리 사이 거리로 잰다."""
    fit = "their text and inner elements" if lay.spec.extended else "their text"

    def apart(x: Border, y: Border) -> float:
        if isinstance(x, RectBorder) and isinstance(y, RectBorder):
            return axis_gap(x.rect, y.rect)
        return border_gap(x, y)

    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a.name in lay.ancestors(b.name) or b.name in lay.ancestors(a.name):
                continue
            if axis_gap(a.rect, b.rect) > BOX_CLEARANCE:  # 조각은 자리 안에 있어 자리끼리 떨어졌으면 조각도 떨어졌다
                continue
            g, pa, pb = min(((apart(pa, pb), pa.bounds, pb.bounds) for pa in a.placed.parts for pb in b.placed.parts),
                            key=operator.itemgetter(0))
            if g > BOX_CLEARANCE:
                continue
            what = (f"{sentence(w.nouns)} overlap" if g < -LINE_EPS else f"{sentence(w.nouns)} touch" if round1(g) == 0
                    else f"{sentence(w.nouns)} are only {fmt_num(g)}px apart")
            hint = (f"Move one so they are more than {BOX_CLEARANCE}px apart horizontally or vertically. The {w.noun} sizes "
                    f"above have grown to fit {fit}, so use those sizes when you move them.")
            for outer, inner in ((a, b), (b, a)):
                o = outer.placed.inner  # 안의 요소를 두는 칸에 든 요소만 — 칸 밖(패키지 탭 오른쪽 등)이면 in을 줘도 걸린다
                if (lay.spec.extended and o is not None and o[0] <= inner.rect[0] and o[1] <= inner.rect[1]
                        and inner.rect[2] <= o[2] and inner.rect[3] <= o[3]
                        and lay.spec.rules.nests(outer.placed.box.kind, inner.placed.box.kind)):
                    hint += f" To put {inner.name} inside {outer.name}, set the in of {inner.name} to {outer.name}."
            yield Finding("box_overlap", (a.name, b.name), between(pa, pb), f"{what}: {a.title}, {b.title}.", hint)


def _inner_off_area(boxes: list[_Box], lay: Layout, w: Words) -> Iterator[Finding]:
    """안의 요소는 바깥 요소의 칸(안의 요소를 두는 곳)의 테두리에서 NEST_PAD 이상 떨어져야 한다. 바깥 요소는 그 여백을 두고
    오른쪽·아래로 늘어나므로 걸리는 것은 대개 왼쪽·위다."""
    by_key = {b.name: b for b in boxes}
    for b in boxes:
        parent = b.placed.box.parent
        if parent is None:
            continue
        p = by_key[parent]
        area = p.placed.inner
        assert area is not None
        r = b.rect
        room = min(r[0] - area[0], r[1] - area[1], area[2] - r[2], area[3] - r[3])
        if room >= NEST_PAD - LINE_EPS:
            continue
        if any(overlap(r, z.rect) for z in p.zones):  # 맞닿기만 한 것은 걸친 게 아니다(테두리에 붙은 것으로 알린다)
            what = f"An inner {w.noun} overlaps the name area of its outer {w.noun}"
        elif room < 0:
            what = f"An inner {w.noun} sticks out of the inner area of its outer {w.noun}"
        else:
            what = f"An inner {w.noun} is only {fmt_num(room)}px from the border of the inner area of its outer {w.noun}"
        yield Finding("inner_off_area", (b.name, p.name), r,
                      f"{what}: {b.title}, {p.title}, inner area ({fmt_rect(area)}).",
                      f"Keep the inner {w.noun} at least {NEST_PAD}px inside the border of that area — the outer {w.noun} only "
                      f"grows right and down to fit its inner {w.nouns}, so move the inner {w.noun} right or down, or move the "
                      f"left and top of the outer {w.noun} left or up.")


@dataclass(eq=False)
class _BoxHit:
    """요소 하나에 같은 자리로 걸린 선들. own이면 그 요소가 선들의 끝 요소다. inside는 묶인 선 가운데 하나라도 요소 안을 지나는지,
    along은 (끝 요소일 때) 선 구간이 그 요소 둘레 BOX_CLEARANCE 안을 OVERLAP_MIN 넘게 가는지다 — 아니면 반대쪽 끝의 선 끝 모양만
    그 요소 테두리에 붙었다."""

    box: _Box
    where: Box
    own: bool
    inside: bool = False
    along: bool = False
    rels: list[_Relation] = field(default_factory=list)


def _length(parts: Iterable[Segment]) -> float:
    return sum(math.dist(p, q) for p, q in parts)


def _lines_through_boxes(relations: list[_Relation], boxes: list[_Box], w: Words) -> Iterator[Finding]:
    """선이 양 끝도 아니고 끝을 품지도 않은 요소(몸통 밖 이름 칸까지)를 지나거나, 끝 요소 테두리에 붙어 간다(따라가면 테두리가 두
    겹으로 보인다). 선 끝 모양이 그 선의 다른 끝 요소 테두리에 붙는 것도 여기서 본다. 같은 요소를 같은 자리에서 지나는 선들(공유
    줄기)은 한 항목으로 묶는다. 끝을 품은 요소는 따로 본다."""
    found = _Places()
    for b in boxes:
        wide = b.border.grown(BOX_CLEARANCE)
        names = [grow(z.rect, BOX_CLEARANCE) for z in b.zones if z.outside]
        reach = span(pt for r in (wide.bounds, *names) for pt in (r[:2], r[2:]))
        for r in relations:
            if not meets(r.bounds, reach) or b.name in r.holders:
                continue
            own = b.name in (r.placed.relation.source, r.placed.relation.target)
            if own:
                path, edges = r.away_from(b.name)
                on_path, on_heads = _clipped(path, wide), _clipped(edges, wide)
                parts = on_path + on_heads
                if _length(parts) <= OVERLAP_MIN:
                    continue  # 끝 요소 띠를 잠깐 스치는 꺾음은 테두리를 따라가는 게 아니다
            else:
                on_path, parts = [], _clipped(r.segments, wide) + [c for n in names for c in _parts(r.segments, n)]
            if parts:
                where = _cover(parts)
                along = own and _length(on_path) > OVERLAP_MIN
                hit = found.get((b.name, own, along, where), lambda: _BoxHit(b, where, own, along=along))
                hit.inside = hit.inside or (not own and any(
                    b.border.hits(p, q) or any(hits(p, q, z.rect) for z in b.zones if z.outside) for p, q in parts))
                _add(hit.rels, r)
    for hit in found.values():
        b, rels, vias = hit.box, hit.rels, {r.via for r in hit.rels}
        if hit.own and hit.along:
            yield Finding("line_along_own_box", (*_owners(rels), b.name), hit.where,
                          f"A line runs within {BOX_CLEARANCE}px of its end {w.noun}: {_titles(rels)}, {b.title}.",
                          f"The line looks stuck to the {w.noun} (running along its {w.edge} makes the {w.edge} look doubled) "
                          f"— fix the bend points (via) to keep it more than {BOX_CLEARANCE}px from that {w.noun}.")
        elif hit.own:
            fix = (f"move the two {w.nouns} farther apart" if vias == {False}
                   else f"fix the bend points (via) or move the two {w.nouns} farther apart")
            yield Finding("head_near_own_box", (*_owners(rels), b.name), hit.where,
                          f"An end shape comes within {BOX_CLEARANCE}px of the {w.edge} of the {w.noun} at the line's other "
                          f"end: {_titles(rels)}, {b.title}.",
                          f"The end shape at the far end looks like it touches this {w.noun} {w.edge} — {fix}.")
        else:
            what = (f"A line passes through {article(w.noun)}" if hit.inside
                    else f"A line passes within {BOX_CLEARANCE}px of {article(w.noun)}")
            fix = ("fix the bend points (via)" if vias == {True} else "add bend points (via)" if vias == {False}
                   else "add or fix bend points (via)")
            yield Finding("line_through_box", (*_owners(rels), b.name), hit.where, f"{what}: {_titles(rels)}, {b.title}.",
                          f"Move that {w.noun}, or {fix} so the line goes around it.")


def _lines_through_names(relations: list[_Relation], boxes: list[_Box], w: Words) -> Iterator[Finding]:
    """선이 끝 요소의 몸통 밖 자리(패키지 탭·모양 밖 이름 같은 이름 칸, UML 1 표기 컴포넌트의 부품 네모)나, 끝을 품은 요소의
    이름 칸을 지나거나 BOX_CLEARANCE 안으로 붙는다. 글은 그 자리를 NameZone.what으로 부른다. 끝 요소의 몸통 안 이름 칸은 보지
    않는다 — 선 끝과 끝 모양은 그 칸 쪽 테두리에 닿아도 되고, 칸 안으로 들어가는 선은 입력 오류(선이 끝 요소 안을 지난다)나 선 끝
    모양이 그 요소 안으로 들어간 것으로 따로 걸린다."""
    found = _Places()
    for b in boxes:
        for r in relations:
            holder = b.name in r.holders
            if not holder and b.name not in (r.placed.relation.source, r.placed.relation.target):
                continue
            for z in b.zones:
                if not (holder or z.outside):
                    continue
                wide = grow(z.rect, BOX_CLEARANCE)
                if meets(r.bounds, wide) and (parts := _parts(r.segments, wide)):
                    where = _cover(parts)
                    _add(found.get((b.name, z.rect, where), lambda: (b, z, where, []))[3], r)
    for b, z, where, rels in found.values():
        what = z.what
        if z.lettered:
            hint = (f"No line may pass through the {what} — not even a line that ends at that {w.noun} (when the {what} is "
                    f"outside its body) or one that connects {w.nouns} inside it — add or fix bend points (via) so the line "
                    f"stays more than {BOX_CLEARANCE}px away from the {what}.")
        else:  # 글자 없이 몸통 밖에 붙은 자리(부품 네모) — 선이 향하는 점을 비켜 둘러 있으니 끝 구간을 곧게 들인다
            many = nouns(what)
            hint = (f"Even a line that ends at that {w.noun} must not pass through its {many} — keep the end segment that "
                    f"reaches the {w.noun} away from the {many}. For a line coming in from the left, enter straight between "
                    f"the {many}: put the other element (if there are no bend points) or the bend point at this {w.noun}'s end "
                    f"(if there are) at the same height as the point the line aims at. For a line coming in at a slant, move "
                    f"the other element or the bend point so the line enters through the top or bottom side.")
        yield Finding("line_through_name", (*_owners(rels), b.name), where,
                      f"A line passes through or within {BOX_CLEARANCE}px of the {what} of {article(w.noun)}: "
                      f"{_titles(rels)}, {what} of {b.title} at ({fmt_rect(z.rect)}).", hint)


def _lines_along_containers(relations: list[_Relation], boxes: list[_Box], w: Words) -> Iterator[Finding]:
    """선이 끝을 품은 요소의 테두리 선을 BOX_CLEARANCE 안으로 OVERLAP_MIN 넘게 나란히 따라간다 — 건너는 것은 괜찮다."""
    found = _Places()
    for b in boxes:
        for r in relations:
            if b.name not in r.holders:
                continue
            parts = [c for e in b.placed.frame for s in r.path
                     if (c := alongside(e, s, BOX_CLEARANCE, OVERLAP_MIN, PARALLEL_SIN)) is not None]
            if parts:
                where = _cover(parts)
                _add(found.get((b.name, where), lambda: (b, where, []))[2], r)
    for b, where, rels in found.values():
        yield Finding("line_along_container", (*_owners(rels), b.name), where,
                      f"A line runs within {BOX_CLEARANCE}px along the border of the {w.noun} that holds its end: "
                      f"{_titles(rels)}, {b.title}, at ({fmt_rect(where)}).",
                      f"A line connecting {w.nouns} inside that {w.noun} may cross its border, but running along it makes the "
                      f"two look like one line — fix the bend points (via) to keep the line more than {BOX_CLEARANCE}px from "
                      f"the border, or cross it straight.")


def _heads_under_own_box(relations: list[_Relation], boxes: list[_Box], w: Words) -> Iterator[Finding]:
    """선 끝 모양이 그 끝의 요소 안으로 HEAD_HIDE 넘게 들어간다. 선 뒤에 그린 요소는 그 모양을 가리고, 선 앞에 그린 요소(바깥 요소)는
    안의 것과 겹쳐 보인다. 선이 넓은 테두리를 아주 비스듬히 나가면 마름모·삼각형 꼭짓점이나 화살촉 갈래가 요소 안으로 들어간다.
    모양의 점을 모두 본다 — 선 끝에 닿은 점(화살촉 끝)은 테두리 위라 HEAD_HIDE 안쪽에 들지 않고, 점이 여럿인 열린 모양(소켓
    반원 등)은 가운데 점이 들어갈 수 있다. 같은 모양(공유 줄기의 삼각형)은 한 항목으로 묶는다."""
    found = _Places()
    for b in boxes:
        inner = b.border.grown(-HEAD_HIDE)
        if inner.empty:
            continue
        for r in relations:
            for h in r.heads_at(b.name):
                if any(inner.holds(c) for c in h.points):
                    _add(found.get((b.name, h.points), lambda: (b, h, []))[2], r)
    for b, h, rels in found.values():
        whose = either([f"relation {r.name}" for r in sorted(rels, key=_index)], "and")
        at = f"the {h.name} of {whose} at ({fmt_rect(span(h.points))}), {b.title}."
        if b.first:
            yield Finding("head_under_own_box", (*_owners(rels), b.name), span(h.points),
                          f"An end shape goes inside the {w.noun} at its end: {at}",
                          f"The line meets the {w.noun} {w.edge} at too shallow an angle — move the {w.noun} or add bend "
                          f"points (via) so the line meets the {w.edge} straight.")
        else:
            yield Finding("head_under_own_box", (*_owners(rels), b.name), span(h.points),
                          f"An end shape is hidden by the {w.noun} at its end: {at}",
                          f"The line leaves the {w.noun} {w.edge} at too shallow an angle — move the {w.noun} or add bend "
                          f"points (via) so the line leaves the {w.edge} straight.")


def _trunk(a: _Relation, b: _Relation) -> bool:
    """상속·실체화 트리의 공유 줄기 — 서로 다른 자식이 같은 부모로 가는 같은 종류의 선이 한 삼각형을 함께 쓴다(끝 삼각형이 같다).
    그 두 선은 어디서 포개져도 따라가면 같은 삼각형에 닿으므로 관계가 사라지지 않는다(자식 요소에 닿으면 "선이 요소를 지난다"가
    따로 잡는다). 삼각형이 조금이라도 어긋나면 공유 줄기가 아니다 — 두 삼각형이 겹쳐 그려진다."""
    x, y = a.placed.relation, b.placed.relation
    if not (x.kind == y.kind and a.trunk and x.target == y.target and x.source != y.source):
        return False
    return a.end_shape is not None and b.end_shape is not None and _same(a.end_shape.points, b.end_shape.points)


def _alongside(s: Segment, t: Segment) -> Optional[Segment]:
    return alongside(s, t, OVERLAP_GAP, OVERLAP_MIN, PARALLEL_SIN)


def _line_overlaps(relations: list[_Relation], pairs: Pairs) -> tuple[list[Finding], list[Overlap]]:
    """한 선이 왔던 길을 되짚는 항목과, 두 선이 포개진 짝들."""
    retraces = []
    for r in relations:
        path = r.path
        parts = [c for j, s in enumerate(path) for t in path[j + 1:] if (c := _alongside(s, t)) is not None]
        if parts:
            where = _cover(parts)
            retraces.append(Finding("line_overlap", (r.owner,), where,
                                    f"A line doubles back over its own path: {r.title}, at ({fmt_rect(where)}).",
                                    "Fix the bend points (via) so the line does not go back the way it came."))
    overlaps = []
    for r, o in pairs:
        if not _trunk(r, o):
            parts = [c for s in r.path for t in o.path if (c := _alongside(s, t)) is not None]
            if parts:
                overlaps.append((r, o, parts))
    return retraces, overlaps


def _aim_hint(rels: Iterable[_Relation], where: Box) -> str:
    """걸린 선 가운데 도착 요소의 종류마다 향하는 점을 따르지 않고 위·아래 변으로 가운데에 들어간 선이 있고 걸린 곳(where)이 그 도착
    요소 가까이(_MissedAim.near)면, 고치는 법 끝에 그 점을 쓰라는 말을 붙인다 — 두 종류를 가운데 한 점으로 모아 포개지거나 겹친
    그림이 그 점으로 곧게 풀린다. 도착 요소에서 먼 곳에서 걸린 선은 그 점을 따라도 풀리지 않아 붙이지 않는다. 들어온 변 쪽(아래
    변이면 점 바로 아래, 위 변이면 바로 위)에 마지막 꺾는 점을 두라고 하고, 꺾는 점 없는 선이 섞이면 relations 인자 설명의 공유
    줄기(guide._trunk)처럼 자식 가운데도 든다. 옆 변으로 들어온 선은 그 점을 따라도 곧게 앉지 않아 _read가 missed_aim을 두지 않는다."""
    straight: dict[_MissedAim, bool] = {}  # 그 점마다, 꺾는 점 없는 선이 있는지
    for r in rels:
        if (m := r.missed_aim) is not None and meets(where, m.near):
            straight[m] = straight.get(m, False) or not r.via
    what = ("the last bend point (the child center if there are no bend points)" if any(straight.values())
            else "the last bend point")
    groups = []
    for side, at in ((1, "directly below"), (-1, "directly above")):
        chosen = [m for m in straight if m.side == side]
        if chosen:
            kinds = either(list(dict.fromkeys(m.label for m in chosen)), "and")
            shown = ", ".join(f"\"{kind_aim(m.label, fmt_num(m.point[0]), fmt_num(m.point[1]))}\"" for m in chosen)
            groups.append(f"for {kinds} lines, put {what} {at} the aim point of the same kind listed after the parent's "
                          f"position in the result ({shown})" if not groups else
                          f"for {kinds} lines, put {what} {at} the aim point of the same kind ({shown})")
    said = "; ".join(groups)
    return f" {said[:1].upper()}{said[1:]}." if groups else ""


def _merged_overlaps(overlaps: list[Overlap]) -> Iterator[Finding]:
    """같은 자리에서 포개진 짝들(공유 줄기에 포개진 선 등)은 한 항목으로 묶는다."""
    found = _Places()
    for r, o, parts in overlaps:
        where = _cover(parts)
        _add(found.get(where, lambda: (where, []))[1], r, o)
    for where, rels in found.values():
        yield Finding("line_overlap", _owners(rels), where, f"Lines overlap: {_titles(rels)}, at ({fmt_rect(where)}).",
                      "Overlapping lines look like one line, so a relation disappears — add or fix bend points (via) on "
                      "one of them to separate the lines."
                      + _aim_hint(rels, where))


def _overlap_pieces(overlaps: list[Overlap]) -> dict[frozenset[str], list[Segment]]:
    out: dict[frozenset[str], list[Segment]] = {}
    for r, o, parts in overlaps:
        out.setdefault(frozenset((r.owner, o.owner)), []).extend(parts)
    return out


def _by_overlap(near: dict[frozenset[str], list[Segment]], a: _Relation, b: _Relation, head: _Head) -> bool:
    """포개진 두 선 a·b는 포개진 조각 끝의 선 끝 모양에도 닿기 마련이다 — 그 조각에 붙은(OVERLAP_GAP 안) 선 끝 모양은 포개짐으로
    이미 알린 것으로 본다."""
    return head.near(near.get(frozenset((a.owner, b.owner)), ()))


def _lines_through_heads(relations: list[_Relation], pairs: Pairs, near: dict[frozenset[str], list[Segment]],
                         w: Words) -> Iterator[Finding]:
    """삼각형·마름모는 칠한 다각형이라 밑을 지나는 선을 가리고, 화살촉에 다른 선이 닿으면 어느 선의 것인지 헷갈린다. 같은 모양을
    같은 구간으로 지나는 선들(공유 줄기)과, 같은 자리에 같은 모양을 그린 관계들(공유 줄기의 삼각형)은 한 항목으로 묶는다."""
    found = _Places()

    def note(passer: _Relation, owner: _Relation, head: _Head, hit: list[Segment]) -> None:
        entry = found.get((passer is owner, head.points, tuple(hit)), lambda: (passer is owner, head, [], []))
        _add(entry[2], passer)
        _add(entry[3], owner)

    for r in relations:
        for h in r.heads:
            if hit := r.over_own(h):
                note(r, r, h, hit)
    for a, b in pairs:
        if _trunk(a, b):
            continue
        for r, o in ((a, b), (b, a)):
            for h in o.heads:
                if (hit := [s for s in r.path if h.near([s])]) and not _by_overlap(near, r, o, h):
                    note(r, o, h, hit)
    for (_, _, hit), (own, h, passers, owners) in found.items:
        where = span(h.points)
        if own:
            problem = f"A line touches the end shape on its own end: {_titles(passers)}, {h.name} at ({fmt_rect(where)})."
            hint = "Fix the bend points (via) so the line goes around its own end shape." + (
                f" {bend_away(w)}." if any(r.bent_beside(h, hit) for r in passers) else "")
        else:
            whose = either([f"relation {o.name}" for o in sorted(owners, key=_index)], "and")
            problem = (f"A line touches the end shape of another relation: {_titles(passers)}, the {h.name} of {whose} at "
                       f"({fmt_rect(where)}).")
            hint = (f"It is unclear which line the touched end shape belongs to — add bend points (via) to the passing line "
                    f"so it goes around the shape, or move the {w.nouns}."
                    + _aim_hint([*passers, *owners], where))
        yield Finding("line_through_head", _owners(passers, owners), where, problem, hint)


def _head_overlaps(relations: list[_Relation], pairs: Pairs, near: dict[frozenset[str], list[Segment]],
                   w: Words) -> Iterator[Finding]:
    """선 끝 모양끼리 겹친다 — 두 선은 닿지 않아도 화살촉이 다른 관계의 삼각형에 들어가거나, 한 관계의 두 끝(자기 관계)이 붙어 두
    모양이 겹치는 등. 같은 자리에 같은 모양을 그린 관계(공유 줄기의 삼각형)는 한 모양으로 묶는다."""
    found: list[_Places] = []  # 겹친 두 모양마다 {모양 열쇠: (모양, 그 모양을 그린 관계들)}

    def note(r: _Relation, a: _Head, o: _Relation, b: _Head) -> None:
        entry = next((e for e in found if all(any(_same(k, h.points) for k, _ in e.items) for h in (a, b))), None)
        if entry is None:
            entry = _Places()
            found.append(entry)
        for h, rel in ((a, r), (b, o)):
            _add(entry.get(h.points, lambda: (h, []))[1], rel)

    for r in relations:
        for i, a in enumerate(r.heads):
            for b in r.heads[i + 1:]:
                if a.meets(b):
                    note(r, a, r, b)
    for r, o in pairs:
        if _trunk(r, o):
            continue
        for a in r.heads:
            for b in o.heads:
                if a.meets(b) and not (_by_overlap(near, r, o, a) or _by_overlap(near, r, o, b)):
                    note(r, a, o, b)
    for entry in found:
        shapes = [(h, sorted(rels, key=_index)) for h, rels in entry.values()]
        parts = [f"the {h.name} of {either([f'relation {x.name}' for x in rels], 'and')} at ({fmt_rect(span(h.points))})"
                 for h, rels in shapes]
        where = span(pt for h, _ in shapes for pt in h.points)
        yield Finding("head_overlap", _owners(*(rels for _, rels in shapes)), where,
                      f"End shapes overlap: {'; '.join(parts)}.",
                      f"It is unclear which line each overlapping shape belongs to — add bend points (via) so one line meets "
                      f"another spot on the {w.noun}, or move the {w.nouns}." + _aim_hint((r for _, rels in shapes for r in rels), where))


def _lines_through_labels(relations: list[_Relation], labels: list[_Label], w: Words) -> Iterator[Finding]:
    """같은 글자를 같은 자리에서 지나는 선들(공유 줄기)은 한 항목으로 묶는다. 그 관계의 선 위에 얹은 이름은 얹은 구간 하나만 빼고
    본다 — 같은 관계의 다른 구간·선 끝 모양과 다른 관계의 선은 지나면 걸린다."""
    found = _Places()
    for k, lab in enumerate(labels):
        wide = grow(lab.box, TEXT_CLEARANCE)
        for r in relations:
            segments = r.segments  # 관계선 구간(path 순서) 다음에 선 끝 모양 테두리
            if r is lab.relation and lab.segment is not None:
                segments = segments[:lab.segment] + segments[lab.segment + 1:]
            if meets(r.bounds, wide) and (parts := _parts(segments, wide)):
                where = _cover(parts)
                _add(found.get((k, where), lambda: (lab, where, []))[2], r)
    for lab, where, rels in found.values():
        own = rels == [lab.relation]
        hint = (label_hint(w) if own else "The tool places a line label on its own line (relation names) or in free space "
                f"around that line — add bend points (via) to the passing line so it goes around the label, or move the "
                f"{w.nouns} to separate the two relations.")
        yield Finding("line_through_text", _owners(rels, [lab.relation]), where,
                      f"A line passes through a line label: {_titles(rels)}, {lab.title}.", hint)


def _labels_on_boxes(labels: list[_Label], boxes: list[_Box], w: Words) -> Iterator[Finding]:
    """선 글자가 요소(몸통 밖 이름 칸까지)에 겹치거나 TEXT_CLEARANCE 안으로 붙는다. 끝을 품은 요소는 안에 글자를 둘 수 있으므로
    그 테두리 선과 이름 칸만 본다."""
    for lab in labels:
        wide = grow(lab.box, TEXT_CLEARANCE)
        for b in boxes:
            if b.name in lab.relation.holders:
                zone = next((z for z in b.zones if meets(wide, z.rect)), None)
                if zone is not None:
                    what, where = f"A line label overlaps the name area of the {w.noun} that holds its end", between(lab.box, zone.rect)
                elif edges := [(p, q) for p, q in b.placed.frame if hits(p, q, wide)]:
                    what, where = f"A line label overlaps the border of the {w.noun} that holds its end", _cover(edges)
                else:
                    continue
            else:
                names = [z.rect for z in b.zones if z.outside]
                if not (b.border.meets(wide) or any(meets(wide, n) for n in names)):
                    continue
                touching = b.border.meets(lab.box) or any(meets(lab.box, n) for n in names)
                what = (f"A line label overlaps {article(w.noun)}" if touching
                        else f"A line label is within {fmt_num(TEXT_CLEARANCE)}px of {article(w.noun)}")
                where = between(lab.box, b.rect)
            yield Finding("text_on_box", (lab.relation.owner, b.name), where, f"{what}: {lab.title}, {b.title}.", label_hint(w))


def _label_overlaps(labels: list[_Label], w: Words) -> Iterator[Finding]:
    for i, a in enumerate(labels):
        for b in labels[i + 1:]:
            if not meets(grow(a.box, TEXT_CLEARANCE), b.box):
                continue
            what = ("Line labels overlap" if meets(a.box, b.box)
                    else f"Line labels are within {fmt_num(TEXT_CLEARANCE)}px of each other")
            yield Finding("text_overlap", _owners([a.relation, b.relation]), between(a.box, b.box),
                          f"{what}: {a.title}, {b.title}.", label_hint(w))


def _crossings(relations: list[_Relation], pairs: Pairs, w: Words) -> Iterator[Finding]:
    """선끼리(한 선이 자기 자신을 건너가는 것도) 엇갈린 곳. 여러 선이 한 자리에서 엇갈리면(공유 줄기를 건너는 선 등) 한 곳으로 센다."""
    found = _Places()
    for r, o in [(r, r) for r in relations] + pairs:
        for x, y in crossings(r.points, None if o is r else o.points, LINE_EPS):
            _add(found.get((x, y), lambda: ((x, y, x, y), []))[1], r, o)
    for where, rels in found.values():
        who = (f"A line crosses itself: {rels[0].title}" if len(rels) == 1 else f"Lines cross: {_titles(rels)}")
        yield Finding("crossing", _owners(rels), where, f"{who}, at ({fmt_num(where[0])}, {fmt_num(where[1])}).",
                      crossing_hint(w))
