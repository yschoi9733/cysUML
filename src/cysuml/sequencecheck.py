"""교류도 검사: 그린 결과(sequencediagram.Drawing)를 읽어 합격·불합격과 알림을 낸다.

교류도는 도구가 배치하므로 불합격은 cysUML의 배치 버그다. 그래도 그 그림을 쓸 수 있게, 항목마다 입력에서 무엇을 바꾸면 비켜
가는지(참여자 순서, 글자 줄이기, 그림 나누기)를 힌트로 준다 — 교류도는 좌표를 받지 않으므로 "어디로 옮겨라"가 아니다.

그리기(draw)는 배치 결과를 그대로 옮겨 그리므로 배치 결과(Drawing.layout)로 본다. 불합격 종류는 KINDS에 결과 순서대로 있고,
그림 크기는 알림으로만 준다. 종류 이름은 뜻이 다르면 AI가 배치하는 그림의 검사(boxcheck.KINDS)와 겹치지 않게 짓는다.

글자는 줄 상자와, 흰 바탕을 까는 글자(Label.bg — 메시지 글자·조건)면 그 바탕이 지우는 곳(canvas.background — 잉크 둘레
BG_MARGIN)까지 차지한 것으로 본다. 메시지 선이 사이 생명선의 점선을 건너는 것은 UML 그대로라 걸지 않는다. 메시지 글자도 그
메시지가 건너는 생명선은 가려도 되고(글자 밑 점선을 지운다), 그 밖의 생명선을 가리면 건다. 프레임 조건 글자는 프레임 윗변·칸
나눔선 바로 밑, 꼬리표 오른쪽에 쓰는 자리라 생명선 점선을 지우며 건너도 된다 — 막대·머리만 비킨다. ref 상자는 흰 바탕이라 그
밑을 지나는 생명선·막대를 덮도록 그린다.

"프레임이 막대를 자르지 않는다"는 막대 끝이 프레임 가로 선에 붙지 않는다는 것과, 막대가 프레임 윗변·밑변 가운데 하나만 건너 프레임
안에서 끝나거나 시작하지 않는다는 것으로 본다. 다만 프레임 안 메시지에서 끝나는 막대는 윗변만 건너도 된다 — 그 메시지가 막대에
닿거나, 그 메시지에서 끝난 막대(이 막대가 부른 막대 등)보다 CLEAR 아래에서 끝난 것이다.

메시지 선은 가로 선분(PlacedMessage.rows)으로 본다. 자기 호출은 나가는 선·세로 선·돌아오는 선의 고리라, 선 끝마다 그 끝의
높이(나가는 높이·돌아오는 높이)로 막대에 닿는지 보고, 고리가 둘러싼 곳이 그 고리가 잇는 두 막대 밖의 생명선·막대에 닿으면 건다.

막대 모양 가운데 교류도 배치 규칙(#8)이 정한 것은 걸지 않는다: alt 앞 칸에서 반환한 생명선의 막대는 다음 칸 나눔선 아래에서 이어
가다 alt 밑변 EDGE_CLEAR 위에서 메시지 없이 끝나고, 옆으로 비킨(깊이가 다른) 막대는 바깥 막대보다 길게 갈 수 있다(시작할 때만 바깥
막대가 열려 있으면 된다). 막대끼리 겹치는 것은 같은 깊이끼리, 그리고 다른 생명선끼리만 본다.

요소 이름(Finding.elements)은 입력 안의 자리다 — participants[i]·messages[k]·frames[i]·notes[j]. 막대는 그 생명선의 참여자로
가리킨다.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterator, Optional

from .canvas import background
from .geom import Box, between, grow, overlap, span
from .report import Finding, fmt_num, fmt_rect
from .report import Report as _Report
from .sequencediagram import (ACT_W, ARROW_HALF, BAR_GAP, CLEAR, EDGE_CLEAR, EPS, FRAME_GAP, NEST, NOTE_FOLD, PAD,
                              Drawing, Framed, Label, Layout, PlacedBar, PlacedMessage, PlacedParticipant)

TEXT_BAR_GAP = 1  # 글자가 차지한 곳과 막대 사이가 이만큼 안이면 글자가 막대를 가린 것으로 본다
END_SNAP = 0.6    # 메시지 선 끝이 막대 변에서 이만큼 안이면 그 막대에 닿으려던 끝으로 본다(변에 딱 맞아야 한다)
FRAME_LINE_CLEAR = ARROW_HALF + PAD  # 메시지 선과 프레임 가로 선 사이 — 화살촉도 프레임 선에서 PAD 이상 떨어진다
MESSAGE_GAP = 2 * ARROW_HALF + PAD   # 가로로 겹쳐 지나는 두 메시지 선 사이 — 화살촉끼리도 PAD 이상 떨어진다

KINDS = (  # 불합격 종류(이 순서로 낸다)
    "participant_overlap",       # 머리끼리 겹치거나 머리가 그 머리의 생명선 밖의 생명선을 가린다
    "bar_on_participant",        # 막대가 머리에 걸치거나 다른 생명선을 덮는다
    "bar_overlap",               # 한 생명선의 같은 깊이 막대끼리 붙거나, 다른 생명선의 막대끼리 겹친다
    "bar_off_lifeline",          # 막대가 속한 생명선(깊이만큼 비킨 자리)에 있지 않거나, 비킨 막대가 시작할 때 바깥 막대가 없다
    "bar_off_message",           # 막대 윗변이 여는 메시지에 맞지 않거나, 마지막 메시지 밑에 짧은 꼬리가 남는다
    "message_off_bar",           # 메시지 선 끝이 막대 변(그 높이에 막대가 없으면 생명선)에 닿지 않거나 화살촉이 남의 막대에 겹친다
    "line_at_bar_end",           # 메시지 선이 건너는 막대의 윗변·밑변에 붙는다
    "line_overlap",              # 메시지 선끼리 붙어 한 선으로 보인다
    "line_through_participant",  # 메시지 선·화살촉이 머리를 지나거나 머리에 닿는다
    "loop_on_lifeline",          # 자기 호출 고리가 생명선이나, 그 고리가 잇는 두 막대 밖의 막대에 닿는다
    "frame_cuts_bar",            # 프레임이 막대를 자른다
    "bar_outside_frame",         # 막대가 프레임 옆 변 밖으로 나간다
    "frame_overlap",             # 프레임·ref끼리 겹치거나 붙는다
    "message_in_ref",            # 메시지가 ref 상자 안에 있다(테두리 가까이는 line_on_frame)
    "line_on_frame",             # 메시지 선·화살촉이 프레임 가로 선에 붙거나 옆 변을 건넌다
    "frame_on_participant",      # 프레임 테두리가 머리를 지나거나 생명선에 붙고, ref 상자가 머리를 가린다
    "tag_on_lifeline",           # 프레임 꼬리표가 생명선을 가린다
    "line_through_text",         # 메시지 선·화살촉·프레임 테두리가 글자를 지난다
    "text_on_bar",               # 글자가 막대를 가린다
    "text_on_participant",       # 글자가 머리에 겹친다
    "text_on_lifeline",          # 메시지 글자가 그 메시지가 건너지 않는 생명선을 가린다
    "text_overlap",              # 글자끼리 겹치거나 한 글자의 흰 바탕이 다른 글자를 지운다
    "note_covers",               # 노트(흰 상자)가 다른 것을 덮는다
    "text_outside",              # 조건·ref 이름·노트 글자가 속한 프레임·상자·노트 밖으로 나간다
)
ORDER = {kind: i for i, kind in enumerate(KINDS)}

FRAME_HINT = ("Change the message range a frame covers (first, last, branches) or where a ref goes (before), or take the "
              "frame out and split the diagram.")
TEXT_HINT = "Shorten that text or change the participant order."
HINTS = {
    "participant_overlap": "Shorten the participant names or change the participant order. If the boxes or lifelines belong "
                           "to one participant created again in each alt branch, change the order of the create messages "
                           "or the branch ranges.",
    "bar_on_participant": "Change the participant order, or change the order of the create messages.",
    "bar_overlap": "Change the order of the messages that call that lifeline, or split the diagram.",
    "bar_off_lifeline": "Change the order of the messages that call and return from that lifeline, or split the diagram.",
    "bar_off_message": "Change the order of the messages that call and return from that lifeline, or split the diagram.",
    "message_off_bar": "Change the message order or split the diagram.",
    "line_at_bar_end": "Change the participant order so this message crosses fewer lifelines, or change the message order.",
    "line_overlap": "Change the message order or split the diagram.",
    "line_through_participant": "Change the participant order so this message crosses fewer lifelines.",
    "loop_on_lifeline": "Shorten the self-call text or change the participant order.",
    "frame_cuts_bar": FRAME_HINT,
    "bar_outside_frame": FRAME_HINT,
    "frame_overlap": FRAME_HINT,
    "message_in_ref": "Change where the ref goes (before) or split the diagram.",
    "line_on_frame": FRAME_HINT,
    "frame_on_participant": "Move the create message outside the frame or ref, or change the frame range.",
    "tag_on_lifeline": "Take the frame out and split the diagram.",
    "line_through_text": TEXT_HINT,
    "text_on_bar": TEXT_HINT,
    "text_on_participant": TEXT_HINT,
    "text_on_lifeline": TEXT_HINT,
    "text_overlap": TEXT_HINT,
    "note_covers": "Remove the note or shorten its text.",
    "text_outside": "Shorten that text (a note can also be split in two).",
}


@dataclass(frozen=True)
class Report(_Report):
    """report.Report 그대로다. 교류도에는 크기 밖의 알림이 없다."""

    PASSED = "Passed — no lines, text, activation bars or frames hide or overlap each other."
    FAILED = (". cysUML lays out sequence diagrams itself, so this is a cysUML layout bug — changing the input as the hint at "
              "the end of each item says can work around it.")
    SHRINK = "shorten participant names and message text, split the diagram, or lower the scale"


@dataclass(frozen=True)
class _Text:
    """한 줄 글자나 꼬리표. element는 입력 안의 자리, box는 줄 상자(꼬리표는 그 다각형을 덮는 상자), ink는 칠한 곳(없으면 box),
    area는 이 글자가 차지한 곳 — 흰 바탕을 깐 글자는 잉크 둘레 BG_MARGIN까지 지우므로 그만큼 넓다. over_bars는 막대·머리 위에
    놓이는지다(ref 이름·꼬리표는 흰 ref 상자가 그 밑을 덮으므로 아니다). message는 메시지 글자면 그 메시지 자리다."""

    element: str
    title: str
    box: Box
    ink: Box
    area: Box
    over_bars: bool
    message: int = -1


def check(drawing: Drawing) -> Report:
    measured = drawing.canvas.measure()
    if measured is None:
        raise ValueError("nothing has been drawn")
    return Report(find(drawing.layout), measured.size, measured.png, drawing.canvas.scale)


def find(layout: Layout) -> tuple[Finding, ...]:
    """배치 결과에서 불합격 항목을 KINDS 순서로 찾는다(check가 쓴다). 검사 순서(_Scene.RULES)는 결과 순서(KINDS)와 같고 규칙
    하나가 한 종류만 내지만, 규칙을 더하다 두 순서가 어긋나도 결과 순서로 내게 종류 번호로 한 번 더 정렬한다(한 종류 안의 순서는
    그대로)."""
    scene = _Scene(layout)
    failures = [f for rule in scene.RULES for f in rule(scene)]
    failures.sort(key=lambda f: ORDER[f.kind])
    return tuple(failures)


def _overlap(a: Box, b: Box, pad: float = 0.0) -> bool:
    """배치가 쓰는 겹침 판정(geom.overlap)에 계산 오차만큼 여유를 둔다."""
    return overlap(a, b, pad, EPS)


def _crosses(y: float, x0: float, x1: float, box: Box) -> bool:
    """가로 선분이 상자 안을 지나는지(변에 닿는 것은 치지 않는다)."""
    return _overlap((x0, y, x1, y), box)


def _crosses_v(x: float, y0: float, y1: float, box: Box) -> bool:
    """세로 선분이 상자 안을 지나는지(변에 닿는 것은 치지 않는다)."""
    return _overlap((x, y0, x, y1), box)


def _on(x: float, v: float) -> bool:
    return abs(x - v) <= EPS


def _holds(b: PlacedBar, y: float) -> bool:
    return b.top - EPS <= y <= b.bottom + EPS


Row = tuple[float, float, float]  # 가로 선분 (높이, 왼쪽 x, 오른쪽 x)


def _enters(row: Row, b: PlacedBar) -> bool:
    """가로 선분이 막대 안쪽을 가로로 지나는지(변에 닿기만 하는 것은 아니다). 높이는 보지 않는다."""
    _, x0, x1 = row
    return x0 < b.rect[2] - EPS and b.rect[0] + EPS < x1


def _ends(m: PlacedMessage) -> tuple[tuple[str, float, float, Row, str], ...]:
    """선 끝마다 (이름, x, 높이, 그 끝의 가로 선분, 그 끝의 참여자 이름). 자기 호출은 시작이 나가는 선에, 끝이 돌아오는 선에 있다."""
    return (("start", m.start, m.y, m.rows[0], m.message.source), ("end", m.end, m.tip_y, m.rows[-1], m.message.target))


def _touches(m: PlacedMessage, b: PlacedBar) -> list[float]:
    """메시지 선 끝이 그 막대 변에 바깥에서 닿는 높이들 — 맞은편 변까지 막대를 지나 닿는 것은 아니다."""
    return [y for _, x, y, row, _ in _ends(m)
            if _holds(b, y) and (_on(x, b.rect[0]) or _on(x, b.rect[2])) and not _enters(row, b)]


def _row_box(row: Row) -> Box:
    y, x0, x1 = row
    return x0, y, x1, y


def _line_hit(m: PlacedMessage, box: Box) -> Optional[Box]:
    """메시지 선(자기 호출이면 세로 선까지)이 상자 안을 지나는 곳. 안 지나면 None(화살촉은 보지 않는다)."""
    for y, x0, x1 in m.rows:
        if _crosses(y, x0, x1, box):
            return max(x0, box[0]), y, min(x1, box[2]), y
    r = m.riser
    if r is not None and _crosses_v(r[0], r[1], r[3], box):
        return r[0], max(r[1], box[1]), r[0], min(r[3], box[3])
    return None


def _message(m: PlacedMessage) -> str:
    return m.owner + (f" '{m.message.name}'" if m.message.name else "")


def _frame(f: Framed) -> str:
    return f"{f.owner} ({f.kind})"


def _label(element: str, what: str, lab: Label, over_bars: bool, message: int = -1) -> _Text:
    """lab.bg면 그 밑에 Canvas.text가 흰 바탕(canvas.background)을 깐 글자다."""
    p = lab.placed
    ink = p.ink or p.box
    wipe = background(p) if lab.bg else None
    area = span((p.box[:2], p.box[2:], wipe[:2], wipe[2:])) if wipe else p.box
    return _Text(element, f"{what} '{lab.text}' at ({fmt_rect(p.box)})", p.box, ink, area, over_bars, message)


def _tag(f: Framed) -> _Text:
    """꼬리표. ref(covers)의 꼬리표는 흰 ref 상자가 그 밑을 덮으므로 막대·머리 위에 놓인 것으로 치지 않는다."""
    return _Text(f.owner, f"the tag of {_frame(f)} at ({fmt_rect(f.tag)})", f.tag, f.tag, f.tag, not f.covers)


class _Scene:
    """규칙이 함께 쓰는 표를 한 번 만든다. 표에서 막대·메시지는 lay.bars·lay.messages 안의 자리로 가리킨다(PlacedBar는 값으로
    견주므로 값이 같은 두 막대를 가르지 못한다)."""

    def __init__(self, lay: Layout):
        self.lay = lay
        self.parts = lay.participants
        self.index = {p.participant.name: i for i, p in enumerate(self.parts)}
        self.framed: list[Framed] = sorted([*lay.frames, *lay.refs], key=lambda f: f.top)
        self.lines = [(f, self.edges(f), self.sides(f)) for f in self.framed]
        texts = []
        for k, m in enumerate(lay.messages):
            texts += [_label(m.owner, f"the text of {_message(m)}", lab, True, k) for lab in m.labels]
        for f in lay.frames:
            texts.append(_tag(f))
            texts += [_label(f.owner, f"the condition of {_frame(f)}", lab, True) for lab in f.conditions]
        for r in lay.refs:
            texts += [_tag(r), _label(r.owner, f"the name of {_frame(r)}", r.name, False)]
        texts += [_label(n.owner, f"the text of {n.owner}", n.label, True) for n in lay.notes]
        self.texts = texts
        self.over_texts = [t for t in texts if t.over_bars]
        by_owner: dict[str, list[PlacedBar]] = defaultdict(list)
        by_depth: dict[tuple[str, int], list[PlacedBar]] = defaultdict(list)
        for b in lay.bars:
            by_owner[b.owner].append(b)
            by_depth[(b.owner, b.depth)].append(b)
        self.bars_of = dict(by_owner)    # 막대는 lay.bars 순서 그대로
        self.stacked = dict(by_depth)
        self.touching: list[list[int]] = [[] for _ in lay.bars]      # 막대마다 선 끝이 그 변에 바깥에서 닿는 메시지
        self.touched: list[list[int]] = [[] for _ in lay.messages]   # 메시지마다 그 선 끝이 변에 바깥에서 닿는 막대
        self.touch_ys: list[list[float]] = [[] for _ in lay.bars]    # 막대마다 그 변에 바깥에서 닿는 선 끝의 높이
        for i, b in enumerate(lay.bars):
            for k, m in enumerate(lay.messages):
                ys = _touches(m, b)
                if ys:
                    self.touching[i].append(k)
                    self.touched[k].append(i)
                    self.touch_ys[i] += ys
        # 막대마다, 그 막대가 이어 가는 막대(PlacedBar.continued)이고 윗변이 칸 나눔선 EDGE_CLEAR 아래인 alt
        self.continued_in: list[tuple[Framed, ...]] = [
            tuple(g for g in lay.frames if g.top < b.top < g.bottom and any(_on(b.top, d + EDGE_CLEAR) for d in g.dividers))
            if b.continued else () for b in lay.bars]

    # -------- 이름

    def who(self, name: str) -> str:
        return f"participants[{self.index[name]}]"

    @staticmethod
    def head(p: PlacedParticipant, box: Box) -> str:
        return f"the participant box of '{p.participant.name}' at ({fmt_rect(box)})"

    @staticmethod
    def lifelines(p: PlacedParticipant) -> str:
        return ", ".join(f"{fmt_num(life.dash_top)}~{fmt_num(life.bottom)}" for life in p.lives)

    @staticmethod
    def bar(b: PlacedBar) -> str:
        return f"an activation bar of '{b.owner}' at ({fmt_rect(b.rect)})"

    @staticmethod
    def found(kind: str, elements, where: Box, problem: str) -> Finding:
        return Finding(kind, tuple(dict.fromkeys(elements)), where, problem, HINTS[kind])

    # -------- 머리·막대

    def participant_overlaps(self) -> Iterator[Finding]:
        """머리끼리 겹치거나(alt 칸마다 다시 만든 한 참여자의 머리끼리도), 머리가 그 머리의 생명선 밖의 생명선과 겹친다."""
        heads = [(i, n, h) for i, p in enumerate(self.parts) for n, h in enumerate(p.heads)]
        for at, (i, _, a) in enumerate(heads):
            for j, _, b in heads[at + 1:]:
                if _overlap(a, b):
                    yield self.found("participant_overlap", (f"participants[{i}]", f"participants[{j}]"), between(a, b),
                                     f"Participant boxes overlap: {self.head(self.parts[i], a)}, {self.head(self.parts[j], b)}.")
        for i, n, a in heads:  # 내려온 머리(만들어지는 참여자)는 흰 상자라 그 밑을 지나는 생명선을 가린다
            for j, p in enumerate(self.parts):
                life = next((life for o, life in enumerate(p.lives) if (i, n) != (j, o)
                             and _crosses_v(p.x, life.dash_top, life.bottom, grow(a, PAD))), None)
                if life is not None:
                    whose = (f"the lifeline of another participant (x {fmt_num(p.x)})" if i != j
                             else f"another lifeline of the same participant (y {fmt_num(life.dash_top)}~{fmt_num(life.bottom)})")
                    yield self.found("participant_overlap", (f"participants[{i}]", f"participants[{j}]"),
                                     (p.x, a[1], p.x, a[3]),
                                     f"A participant box overlaps {whose} (the box hides the lifeline or the lifeline "
                                     f"passes through the box): {self.head(self.parts[i], a)}.")

    def bars_on_participants(self) -> Iterator[Finding]:
        """막대(흰 사각형)가 머리에 걸치거나, 다른 참여자의 생명선 점선을 덮거나 그 변이 PAD 안으로 붙는다."""
        for b in self.lay.bars:
            for i, p in enumerate(self.parts):
                elements = (self.who(b.owner), f"participants[{i}]")
                on = [h for h in p.heads if _overlap(b.rect, h)]
                for h in on:
                    yield self.found("bar_on_participant", elements, between(b.rect, h),
                                     f"An activation bar overlaps a participant box: {self.bar(b)}, {self.head(p, h)}.")
                if on or p.participant.name == b.owner:
                    continue
                life = next((life for life in p.lives if _crosses_v(p.x, life.dash_top, life.bottom, grow(b.rect, PAD))), None)
                if life is not None:
                    yield self.found("bar_on_participant", elements,
                                     (p.x, max(b.top, life.dash_top), p.x, min(b.bottom, life.bottom)),
                                     f"An activation bar covers or comes within {PAD}px of the lifeline of another "
                                     f"participant '{p.participant.name}' (x {fmt_num(p.x)}): {self.bar(b)}.")

    def bar_overlaps(self) -> Iterator[Finding]:
        for (owner, _), group in self.stacked.items():
            bars = sorted(group, key=lambda b: b.top)
            for i, a in enumerate(bars):
                for b in bars[i + 1:]:
                    if b.top >= a.bottom + BAR_GAP - EPS:
                        break
                    what = ("overlap" if b.top < a.bottom - EPS else "touch" if b.top <= a.bottom + EPS
                            else f"are only {fmt_num(b.top - a.bottom)}px apart")
                    yield self.found("bar_overlap", (self.who(owner),), between(a.rect, b.rect),
                                     f"Activation bars on one lifeline {what} (bars at the same depth must be at least "
                                     f"{BAR_GAP}px apart): {self.bar(a)}, {self.bar(b)}.")
        bars = self.lay.bars
        for i, a in enumerate(bars):
            for b in bars[i + 1:]:
                if a.owner != b.owner and _overlap(a.rect, b.rect, BAR_GAP):
                    yield self.found("bar_overlap", (self.who(a.owner), self.who(b.owner)), between(a.rect, b.rect),
                                     f"Activation bars on different lifelines overlap or come within {BAR_GAP}px of each "
                                     f"other: {self.bar(a)}, {self.bar(b)}.")

    def continues(self, i: int, f: Optional[Framed] = None) -> bool:
        """막대 i가 alt 앞 칸에서 반환해 끝난 막대를 이어 가는 막대(PlacedBar.continued)이고, 그 윗변이 그 막대가 든 alt(f를 주면
        f)의 칸 나눔선 EDGE_CLEAR 아래인지."""
        alts = self.continued_in[i]
        return bool(alts) if f is None else any(g is f for g in alts)

    def bars_off_lifelines(self) -> Iterator[Finding]:
        """막대 가운데는 생명선에서 깊이 × NEST만큼 오른쪽이고, 막대는 위아래로 그 참여자의 생명선 하나 안에 든다(alt 칸마다 다시
        만든 참여자는 생명선이 끊긴 곳이 있다). 깊이 d(>0) 막대가 시작할 때는 같은 생명선에 깊이 d-1 막대가 열려 있다(그래서 옆으로
        비킨다)."""
        for b in self.lay.bars:
            p = self.parts[self.index[b.owner]]
            if not _on(b.x, p.x + NEST * b.depth):
                yield self.found("bar_off_lifeline", (self.who(b.owner),), b.rect,
                                 f"The activation bar center (x {fmt_num(b.x)}) is not offset from the lifeline "
                                 f"(x {fmt_num(p.x)}) by depth {b.depth} × {NEST}px: {self.bar(b)}.")
            if not any(life.dash_top - EPS <= b.top and b.bottom <= life.bottom + EPS for life in p.lives):
                yield self.found("bar_off_lifeline", (self.who(b.owner),), b.rect,
                                 f"The activation bar does not fit within one lifeline (y {self.lifelines(p)}): {self.bar(b)}.")
            if b.depth and not any(o.top - EPS <= b.top < o.bottom - EPS for o in self.stacked.get((b.owner, b.depth - 1), ())):
                yield self.found("bar_off_lifeline", (self.who(b.owner),), b.rect,
                                 f"When the offset activation bar (depth {b.depth}) starts, no outer bar (depth "
                                 f"{b.depth - 1}) is open: {self.bar(b)}.")

    def bar_ends(self) -> Iterator[Finding]:
        """막대 윗변은 그 막대를 여는 메시지 높이다(그 메시지 선 끝이 그 높이에서 막대 변에 닿는다 — 자기 호출 막대는 돌아오는
        높이) — alt 칸에서 이어 가는 막대는 칸 나눔선 EDGE_CLEAR 아래다. 밑변은 그 막대에 닿는 마지막 선 끝에서 끝나거나 CLEAR
        이상 더 간다 — 그 사이면 화살표 밑에 짧은 꼬리가 남는다."""
        for i, b in enumerate(self.lay.bars):
            ys = self.touch_ys[i]
            if b.continued and not self.continues(i):
                yield self.found("bar_off_message", (self.who(b.owner),), (b.rect[0], b.top, b.rect[2], b.top),
                                 f"The activation bar continues in an alt branch, but its top edge (y {fmt_num(b.top)}) is "
                                 f"not {EDGE_CLEAR}px below the branch divider: {self.bar(b)}.")
            elif not b.continued and not any(_on(y, b.top) for y in ys):
                yield self.found("bar_off_message", (self.who(b.owner),), (b.rect[0], b.top, b.rect[2], b.top),
                                 f"No message opens the activation bar at its top edge (y {fmt_num(b.top)}): {self.bar(b)}.")
            if ys and EPS < b.bottom - max(ys) < CLEAR - EPS:
                yield self.found("bar_off_message", (self.who(b.owner),), (b.rect[0], max(ys), b.rect[2], b.bottom),
                                 f"The activation bar goes only {fmt_num(b.bottom - max(ys))}px past the last message "
                                 f"(y {fmt_num(max(ys))}), leaving a stub (it must end at that message or go at least "
                                 f"{CLEAR}px further): {self.bar(b)}.")

    # -------- 메시지 선

    def message_ends(self) -> Iterator[Finding]:
        """선 끝은 그 높이에 그 생명선의 막대가 있으면 그 막대 변에 바깥에서, 없으면 생명선에 닿는다. 만드는 메시지의 화살촉은
        그 메시지가 만든 머리(Life.made_by) 변에 닿는다. 막대 변에 닿아도 선이 그 막대를 지나 맞은편 변에 닿거나, 그 끝이 더 옆으로 비킨 막대(위에
        그려진다) 안이면 건다 — 바깥 막대를 지나 안쪽 막대 변에 닿는 것은 겹친 막대를 그리는 보통 모양이다. 그 밖에 다른 생명선의
        막대 안이나 변 바로 앞에서 멈추는 끝도 건다. 자기 호출은 시작을 나가는 높이에서, 끝을 돌아오는 높이에서 본다."""
        for k, m in enumerate(self.lay.messages):
            for which, x, y, row, name in _ends(m):
                p = self.parts[self.index[name]]
                at = f"The {which} of the line of {_message(m)} (x {fmt_num(x)}, y {fmt_num(y)})"
                elements = (m.owner, self.who(name))
                where = (x, y, x, y)
                if which == "end" and m.message.kind == "create":
                    made = [h for life, h in zip(p.lives, p.heads) if life.made_by == k]
                    if not any(h[1] <= y <= h[3] and (_on(x, h[0]) or _on(x, h[2])) for h in made):
                        what = ", ".join(self.head(p, h) for h in made) or f"participant '{name}' has no such box"
                        yield self.found("message_off_bar", elements, where, f"{at} does not touch a side of the "
                                                                            f"participant box this message creates: {what}.")
                    continue
                if not any(life.dash_top - EPS <= y <= life.bottom + EPS for life in p.lives):
                    yield self.found("message_off_bar", elements, where,
                                     f"{at} is outside the lifeline of participant '{name}' (lifelines: y {self.lifelines(p)}).")
                    continue
                own = [b for b in self.bars_of.get(name, ()) if _holds(b, y)]
                on = [b for b in own if _on(x, b.rect[0]) or _on(x, b.rect[2])]
                ok = [b for b in on if not _enters(row, b)
                      and not any(c.depth > b.depth and c.rect[0] + EPS < x < c.rect[2] - EPS for c in own)]
                if own and not on:
                    yield self.found("message_off_bar", elements, where,
                                     f"{at} does not touch a side of the activation bar at that height: "
                                     f"{', '.join(self.bar(b) for b in own)}.")
                elif on and not ok:
                    b = on[0]
                    why = ("the line passes through that bar to its far side" if _enters(row, b)
                           else "it is inside a bar offset further to the side (drawn on top)")
                    yield self.found("message_off_bar", elements, where, f"{at} touches a side of an activation bar, but "
                                                                        f"{why}: {self.bar(b)}.")
                elif not own and not _on(x, p.x):
                    yield self.found("message_off_bar", elements, where,
                                     f"{at} is away from the lifeline (x {fmt_num(p.x)}) — there is no activation bar at "
                                     f"that height.")
                near = [b for b in self.lay.bars if b.owner != name and _holds(b, y)
                        and b.rect[0] - END_SNAP <= x <= b.rect[2] + END_SNAP]
                if near:
                    yield self.found("message_off_bar", (*elements, *(self.who(b.owner) for b in near)), where,
                                     f"{at} stops inside or just short of an activation bar on another lifeline: "
                                     f"{', '.join(self.bar(b) for b in near)}.")
                if which == "end":  # 화살촉은 끝에서 ARROW만큼 뒤로 뻗는다 — 받는 쪽이 아닌 생명선의 막대에 겹치면 안 된다
                    under = [b for b in self.lay.bars if b.owner != name and b not in near and _overlap(m.arrow, b.rect)]
                    if under:
                        yield self.found("message_off_bar", (*elements, *(self.who(b.owner) for b in under)),
                                         between(m.arrow, under[0].rect),
                                         f"The arrowhead of {_message(m)} overlaps an activation bar on a lifeline other "
                                         f"than the receiver's: "
                                         f"{', '.join(self.bar(b) for b in under)}.")

    def lines_at_bar_ends(self) -> Iterator[Finding]:
        for m in self.lay.messages:
            for b in self.lay.bars:
                for row in m.rows:
                    if not _enters(row, b):  # 막대에 바깥에서 닿기만 하는 선(_touches)도 여기 든다
                        continue
                    y = row[0]
                    for end, edge in ((b.top, "top edge"), (b.bottom, "bottom edge")):
                        if abs(y - end) < CLEAR - EPS:
                            yield self.found("line_at_bar_end", (m.owner, self.who(b.owner)),
                                             (b.rect[0], min(y, end), b.rect[2], max(y, end)),
                                             f"The line of {_message(m)} (y {fmt_num(y)}) is only {fmt_num(abs(y - end))}px "
                                             f"from the {edge} of an activation bar it crosses (it must be at least {CLEAR}px "
                                             f"away): {self.bar(b)}.")

    def line_overlaps(self) -> Iterator[Finding]:
        """MESSAGE_GAP보다 가까운 높이의 두 메시지 가로 선이 가로로 겹치거나, 한 생명선에서 끝과 끝이 만나면(사이에 막대 폭만큼
        떨어진 것까지) 한 선으로 보인다. 자기 호출 고리의 세로 선에 다른 메시지 선이 PAD 안으로 닿아도 건다."""
        ms = self.lay.messages
        rows = sorted(((row, k) for k, m in enumerate(ms) for row in m.rows), key=lambda r: r[0][0])
        for i, ((ay, a0, a1), ka) in enumerate(rows):
            for (by, b0, b1), kb in rows[i + 1:]:
                if by - ay >= MESSAGE_GAP - EPS:
                    break
                if ka != kb and a0 < b1 + ACT_W + PAD and b0 < a1 + ACT_W + PAD:
                    a, b = ms[ka], ms[kb]
                    yield self.found("line_overlap", (a.owner, b.owner), between((a0, ay, a1, ay), (b0, by, b1, by)),
                                     f"Message lines are only {fmt_num(by - ay)}px apart and look like one line (they must "
                                     f"be at least {MESSAGE_GAP}px apart): {_message(a)} (y {fmt_num(ay)}), {_message(b)} "
                                     f"(y {fmt_num(by)}).")
        for k, m in enumerate(ms):
            if m.riser is None:
                continue
            for j, o in enumerate(ms):
                row = next((row for row in o.rows if _overlap(_row_box(row), m.riser, PAD)), None) if j != k else None
                if row is not None:
                    yield self.found("line_overlap", (m.owner, o.owner), between(_row_box(row), m.riser),
                                     f"The line of {_message(o)} (y {fmt_num(row[0])}) touches the vertical line of the "
                                     f"self-call loop of {_message(m)} (x {fmt_num(m.riser[0])}) (it must be at least {PAD}px "
                                     f"away).")

    def lines_through_participants(self) -> Iterator[Finding]:
        for m in self.lay.messages:
            for i, p in enumerate(self.parts):
                for h in p.heads:
                    hit = _line_hit(m, h)
                    if hit is not None:
                        yield self.found("line_through_participant", (m.owner, f"participants[{i}]"), hit,
                                         f"The line of {_message(m)} passes through a participant box: {self.head(p, h)}.")
                    elif _overlap(m.arrow, h):
                        yield self.found("line_through_participant", (m.owner, f"participants[{i}]"), between(m.arrow, h),
                                         f"The arrowhead of {_message(m)} touches a participant box: {self.head(p, h)}.")

    def loops_on_lifelines(self) -> Iterator[Finding]:
        """자기 호출 고리가 둘러싼 곳(나가는 선·세로 선·돌아오는 선과 그 안)이 생명선이나, 그 고리가 잇는 두 막대(바깥 막대·
        자기 호출 막대) 밖의 막대에 PAD 안으로 닿는다 — 고리는 오른쪽 이웃과의 사이에 든다."""
        for k, m in enumerate(self.lay.messages):
            if m.riser is None:
                continue
            box = m.extent
            for i, p in enumerate(self.parts):
                life = next((life for life in p.lives if _crosses_v(p.x, life.dash_top, life.bottom, grow(box, PAD))), None)
                if life is not None:
                    yield self.found("loop_on_lifeline", (m.owner, f"participants[{i}]"),
                                     (p.x, max(box[1], life.dash_top), p.x, min(box[3], life.bottom)),
                                     f"The self-call loop of {_message(m)} at ({fmt_rect(box)}) touches the lifeline of "
                                     f"participant '{p.participant.name}' (x {fmt_num(p.x)}) (it must be at least {PAD}px "
                                     f"away).")
            for i, b in enumerate(self.lay.bars):
                if i not in self.touched[k] and _overlap(b.rect, box, PAD):
                    yield self.found("loop_on_lifeline", (m.owner, self.who(b.owner)), between(b.rect, box),
                                     f"The self-call loop of {_message(m)} at ({fmt_rect(box)}) touches an activation bar "
                                     f"(it must be at least {PAD}px away): {self.bar(b)}.")

    # -------- 프레임·ref

    @staticmethod
    def edges(f: Framed) -> list[tuple[float, str]]:
        """가로 선(높이, 이름) — 모두 f.left~f.right에 걸친다."""
        return [(f.top, "top edge"), (f.bottom, "bottom edge"), *((y, "branch divider") for y in f.dividers)]

    @staticmethod
    def sides(f: Framed) -> list[tuple[float, str]]:
        """옆 변(x, 이름) — 모두 f.top~f.bottom에 걸친다."""
        return [(f.left, "left side"), (f.right, "right side")]

    def returns_in(self, f: Framed, i: int) -> bool:
        """막대 i가 프레임 안 메시지에서 끝나는지: 밑변을 정한 메시지(PlacedBar.closer)가 프레임 안이고, 그 메시지가 이 막대에
        닿으며 밑변이 그 높이이거나, 그 메시지에 닿는 다른 막대(이 막대가 부른 막대 등)가 그 높이에서 끝나고 이 막대는 CLEAR
        아래에서 끝난다 — 배치가 알려 준 메시지를 좌표로도 확인한다."""
        b = self.lay.bars[i]
        if b.closer is None:
            return False
        m = self.lay.messages[b.closer]
        if not f.top < m.y < f.bottom:
            return False
        touched = self.touched[b.closer]
        if _on(b.bottom, m.y):
            return i in touched
        return _on(b.bottom, m.y + CLEAR) and any(j != i and _on(self.lay.bars[j].bottom, m.y) for j in touched)

    def frames_cutting_bars(self) -> Iterator[Finding]:
        """막대 끝이 프레임 가로 선에 붙거나, 막대가 프레임 윗변·밑변 하나만 건너거나, alt 칸 안에서 시작한 막대가 칸 나눔선을
        건넌다(앞 칸에서 반환한 생명선의 막대를 나눔선 EDGE_CLEAR 아래에서 이어 가는 것은 빼고)."""
        for f, edges, _ in self.lines:
            for i, b in enumerate(self.lay.bars):
                elements = (f.owner, self.who(b.owner))
                for y, edge in edges:
                    for end, side in ((b.top, "top edge"), (b.bottom, "bottom edge")):
                        if abs(y - end) < EDGE_CLEAR - EPS:
                            yield self.found("frame_cuts_bar", elements, (b.rect[0], min(y, end), b.rect[2], max(y, end)),
                                             f"The {edge} of {_frame(f)} (y {fmt_num(y)}) is too close to the {side} of an "
                                             f"activation bar (it must be at least {EDGE_CLEAR}px away): {self.bar(b)}.")
                over_top = b.top + EPS < f.top < b.bottom - EPS
                over_bottom = b.top + EPS < f.bottom < b.bottom - EPS
                if over_top and not over_bottom and not self.returns_in(f, i):
                    yield self.found("frame_cuts_bar", elements, between(b.rect, f.rect),
                                     f"An activation bar crosses only the top edge of {_frame(f)} and ends inside it without "
                                     f"a message (it looks cut off): {self.bar(b)}.")
                if over_bottom and not over_top:
                    yield self.found("frame_cuts_bar", elements, between(b.rect, f.rect),
                                     f"An activation bar starts inside {_frame(f)} and crosses its bottom edge (it looks cut "
                                     f"off): {self.bar(b)}.")
                if f.top + EPS < b.top and not self.continues(i, f):
                    for d in f.dividers:  # 이어 가는 막대는 이 alt의 칸 나눔선 아래에서 시작할 때만 봐준다
                        if b.top + EPS < d < b.bottom - EPS:
                            yield self.found("frame_cuts_bar", elements, (b.rect[0], d, b.rect[2], d),
                                             f"An activation bar starts in one branch of {_frame(f)} and crosses a branch "
                                             f"divider (y {fmt_num(d)}) (a bar opened in a branch closes in that branch): "
                                             f"{self.bar(b)}.")

    def bars_outside_frames(self) -> Iterator[Finding]:
        for f in self.framed:
            for b in self.lay.bars:
                if b.top < f.bottom and f.top < b.bottom and not (f.left < b.rect[0] and b.rect[2] < f.right):
                    yield self.found("bar_outside_frame", (f.owner, self.who(b.owner)), b.rect,
                                     f"An activation bar sticks out past a side of {_frame(f)} (x {fmt_num(f.left)}~"
                                     f"{fmt_num(f.right)}): {self.bar(b)}.")

    def frame_overlaps(self) -> Iterator[Finding]:
        for i, a in enumerate(self.framed):
            for b in self.framed[i + 1:]:
                if b.top >= a.bottom + FRAME_GAP - EPS:
                    break
                what = "overlap" if b.top < a.bottom - EPS else f"are only {fmt_num(b.top - a.bottom)}px apart"
                yield self.found("frame_overlap", (a.owner, b.owner), between(a.rect, b.rect),
                                 f"Frames {what} (they must be at least {FRAME_GAP}px apart): {_frame(a)} (y {fmt_num(a.top)}~"
                                 f"{fmt_num(a.bottom)}), {_frame(b)} (y {fmt_num(b.top)}~{fmt_num(b.bottom)}).")

    def messages_in_refs(self) -> Iterator[Finding]:
        for r in self.lay.refs:
            for m in self.lay.messages:
                if r.top < m.tip_y and m.y < r.bottom:  # 자기 호출은 나가는 높이~돌아오는 높이 가운데 어디든
                    ys = fmt_num(m.y) if m.riser is None else f"{fmt_num(m.y)}~{fmt_num(m.tip_y)}"
                    yield self.found("message_in_ref", (m.owner, r.owner), m.extent,
                                     f"Message {_message(m)} (y {ys}) is inside the box of {_frame(r)} (y {fmt_num(r.top)}~"
                                     f"{fmt_num(r.bottom)}).")

    def lines_on_frames(self) -> Iterator[Finding]:
        """프레임·ref 가로 선은 메시지 선과 나란해 가까우면 한 선으로 보이거나 화살촉이 닿는다. 옆 변을 건너는 메시지 선·화살촉은
        프레임 밖으로 나간다. 자기 호출 고리의 세로 선은 가로 선을 건너거나 옆 변에 PAD 안으로 붙으면 건다."""
        for f, edges, sides in self.lines:
            for m in self.lay.messages:
                for ry, x0, x1 in m.rows:
                    for y, edge in edges:
                        if abs(ry - y) < FRAME_LINE_CLEAR - EPS and x0 < f.right and f.left < x1:
                            yield self.found("line_on_frame", (m.owner, f.owner), (max(x0, f.left), min(y, ry),
                                                                                  min(x1, f.right), max(y, ry)),
                                             f"The line of {_message(m)} (y {fmt_num(ry)}) is only {fmt_num(abs(ry - y))}px "
                                             f"from the {edge} of {_frame(f)} (y {fmt_num(y)}) (it must be at least "
                                             f"{FRAME_LINE_CLEAR}px away).")
                r = m.riser
                if r is not None:
                    for y, edge in edges:
                        if f.left < r[0] < f.right and r[1] < y < r[3]:
                            yield self.found("line_on_frame", (m.owner, f.owner), (r[0], y, r[0], y),
                                             f"The vertical line of the self-call loop of {_message(m)} (x {fmt_num(r[0])}) "
                                             f"crosses the {edge} of {_frame(f)} (y {fmt_num(y)}).")
                    for x, side in sides:
                        if _overlap((x, f.top, x, f.bottom), r, PAD):
                            yield self.found("line_on_frame", (m.owner, f.owner), (x, max(f.top, r[1]), x, min(f.bottom, r[3])),
                                             f"The vertical line of the self-call loop of {_message(m)} (x {fmt_num(r[0])}) "
                                             f"comes within {PAD}px of the {side} of {_frame(f)} (x {fmt_num(x)}).")
                for x, side in sides:
                    ys = [row[0] for row in m.rows if _crosses_v(x, f.top, f.bottom, _row_box(row))]
                    ys += [m.tip_y] if _crosses_v(x, f.top, f.bottom, m.arrow) else []
                    if ys:  # 자리는 건넌 선분(화살촉이면 돌아오는 높이)에 둔다
                        yield self.found("line_on_frame", (m.owner, f.owner), (x, ys[0], x, ys[0]),
                                         f"The line or arrowhead of {_message(m)} crosses the {side} of {_frame(f)} "
                                         f"(x {fmt_num(x)}).")

    def frames_on_participants(self) -> Iterator[Finding]:
        for f, edges, sides in self.lines:
            for i, p in enumerate(self.parts):
                elements = (f.owner, f"participants[{i}]")
                for h in p.heads:
                    if f.covers:  # 흰 ref 상자는 머리를 가리고, 프레임은 테두리 선만 머리를 지날 수 있다
                        if _overlap(f.rect, h):
                            yield self.found("frame_on_participant", elements, between(f.rect, h),
                                             f"The box of {_frame(f)} hides a participant box: {self.head(p, h)}.")
                        continue
                    for y, edge in edges:
                        if _crosses(y, f.left, f.right, h):
                            yield self.found("frame_on_participant", elements, (h[0], y, h[2], y),
                                             f"The {edge} of {_frame(f)} (y {fmt_num(y)}) passes through a participant "
                                             f"box: {self.head(p, h)}.")
                    for x, side in sides:
                        if _crosses_v(x, f.top, f.bottom, h):
                            yield self.found("frame_on_participant", elements, (x, h[1], x, h[3]),
                                             f"The {side} of {_frame(f)} (x {fmt_num(x)}) passes through a participant "
                                             f"box: {self.head(p, h)}.")
                for x, side in sides:  # ref 상자 옆 변도 그 밖의 생명선과 한 선으로 보일 수 있다
                    if abs(x - p.x) >= PAD - EPS:
                        continue
                    life = next((life for life in p.lives if f.top < life.bottom and life.dash_top < f.bottom), None)
                    if life is not None:
                        yield self.found("frame_on_participant", elements,
                                         (x, max(f.top, life.dash_top), x, min(f.bottom, life.bottom)),
                                         f"The {side} of {_frame(f)} (x {fmt_num(x)}) comes within {PAD}px of the lifeline "
                                         f"of participant '{p.participant.name}' (x {fmt_num(p.x)}) and looks like one line "
                                         f"with it.")

    def tags_on_lifelines(self) -> Iterator[Finding]:
        """프레임 꼬리표가 생명선 점선을 덮거나 그 변이 PAD 안으로 붙는다(머리는 text_on_participant가 본다). 프레임 꼬리표만
        본다 — ref 꼬리표는 흰 ref 상자 안이라 그 밑 생명선은 상자가 이미 덮는다."""
        for f in self.lay.frames:
            tag = f.tag
            for i, p in enumerate(self.parts):
                if any(_crosses_v(p.x, life.dash_top, life.bottom, grow(tag, PAD)) for life in p.lives):
                    yield self.found("tag_on_lifeline", (f.owner, f"participants[{i}]"), (p.x, tag[1], p.x, tag[3]),
                                     f"The tag of {_frame(f)} at ({fmt_rect(tag)}) hides the lifeline of participant "
                                     f"'{p.participant.name}' (x {fmt_num(p.x)}).")

    # -------- 글자

    def lines_through_texts(self) -> Iterator[Finding]:
        for m in self.lay.messages:
            arrow = m.arrow
            for t in self.texts:
                a = t.area
                hit = _line_hit(m, a)
                if hit is not None:
                    yield self.found("line_through_text", (m.owner, t.element), hit,
                                     f"The line of {_message(m)} passes through text: {t.title}.")
                elif _overlap(arrow, a):
                    yield self.found("line_through_text", (m.owner, t.element), between(arrow, a),
                                     f"The arrowhead of {_message(m)} touches text: {t.title}.")
        for f, edges, sides in self.lines:
            for t in self.texts:
                a = t.area
                for y, edge in edges:
                    if _crosses(y, f.left, f.right, a):
                        yield self.found("line_through_text", (f.owner, t.element), (max(f.left, a[0]), y, min(f.right, a[2]), y),
                                         f"The {edge} of {_frame(f)} (y {fmt_num(y)}) passes through text: {t.title}.")
                for x, side in sides:
                    if _crosses_v(x, f.top, f.bottom, a):
                        yield self.found("line_through_text", (f.owner, t.element), (x, max(f.top, a[1]), x, min(f.bottom, a[3])),
                                         f"The {side} of {_frame(f)} (x {fmt_num(x)}) passes through text: {t.title}.")

    def texts_on_bars(self) -> Iterator[Finding]:
        for t in self.over_texts:
            for b in self.lay.bars:
                if _overlap(t.area, b.rect, TEXT_BAR_GAP):
                    yield self.found("text_on_bar", (t.element, self.who(b.owner)), between(t.area, b.rect),
                                     f"Text hides an activation bar (text must be at least {TEXT_BAR_GAP}px away from a "
                                     f"bar): {t.title}, {self.bar(b)}.")

    def texts_on_participants(self) -> Iterator[Finding]:
        for t in self.over_texts:
            for i, p in enumerate(self.parts):
                for h in p.heads:
                    if _overlap(t.area, h):
                        yield self.found("text_on_participant", (t.element, f"participants[{i}]"), between(t.area, h),
                                         f"Text overlaps a participant box: {t.title}, {self.head(p, h)}.")

    def texts_on_lifelines(self) -> Iterator[Finding]:
        """메시지 글자가 그 메시지가 건너는 사이 생명선 밖의 생명선(보내고 받는 생명선 포함)을 가린다."""
        for t in self.texts:
            if t.message < 0:
                continue
            m = self.lay.messages[t.message].message
            lo, hi = sorted((self.index[m.source], self.index[m.target]))
            a = t.area
            for i, p in enumerate(self.parts):
                if lo < i < hi:
                    continue
                if any(_crosses_v(p.x, life.dash_top, life.bottom, a) for life in p.lives):
                    yield self.found("text_on_lifeline", (t.element, f"participants[{i}]"), (p.x, a[1], p.x, a[3]),
                                     f"Text hides a lifeline its message does not cross: {t.title}, the lifeline of "
                                     f"participant '{p.participant.name}' (x {fmt_num(p.x)}).")

    def text_overlaps(self) -> Iterator[Finding]:
        for i, a in enumerate(self.texts):
            for b in self.texts[i + 1:]:
                if _overlap(a.box, b.box):
                    what, where = "Texts overlap", between(a.box, b.box)
                elif _overlap(a.area, b.ink) or _overlap(b.area, a.ink):
                    what, where = "The white background under one text erases another text", between(a.area, b.area)
                else:
                    continue
                yield self.found("text_overlap", (a.element, b.element), where, f"{what}: {a.title}, {b.title}.")

    def notes_covering(self) -> Iterator[Finding]:
        """노트는 흰 상자를 맨 나중에 그리므로 그 밑의 머리·생명선·막대·메시지·프레임·글자·다른 노트를 가린다."""
        for j, n in enumerate(self.lay.notes):
            box = n.rect
            hits: list[tuple[str, str]] = []
            for i, p in enumerate(self.parts):
                if (any(_overlap(box, h) for h in p.heads)
                        or any(_crosses_v(p.x, life.dash_top, life.bottom, box) for life in p.lives)):
                    hits.append((f"participants[{i}]", f"the participant box or lifeline of '{p.participant.name}'"))
            hits += [(self.who(b.owner), self.bar(b)) for b in self.lay.bars if _overlap(box, b.rect)]
            for m in self.lay.messages:
                if _line_hit(m, box) is not None or _overlap(m.arrow, box):
                    hits.append((m.owner, _message(m)))
            hits += [(f.owner, _frame(f)) for f in self.framed if _overlap(box, f.rect)]
            hits += [(t.element, t.title) for t in self.texts if t.element != n.owner and _overlap(box, t.area)]
            hits += [(o.owner, o.owner) for o in self.lay.notes[:j] if _overlap(box, o.rect)]  # 나중 노트가 덮는다
            if hits:
                yield self.found("note_covers", (n.owner, *(e for e, _ in hits)), box,
                                 f"Note {n.owner} at ({fmt_rect(box)}) covers other parts: {', '.join(t for _, t in hits)}.")

    def texts_outside(self) -> Iterator[Finding]:
        for f in self.lay.frames:
            for lab in f.conditions:
                box = lab.box
                if not (f.left < box[0] and box[2] < f.right and f.top < box[1] and box[3] < f.bottom):
                    yield self.found("text_outside", (f.owner,), box,
                                     f"Condition text sticks out of {_frame(f)} at ({fmt_rect(f.rect)}): "
                                     f"'{lab.text}' at ({fmt_rect(box)}).")
        for r in self.lay.refs:
            box = r.name.box
            if not (r.tag[2] < box[0] and box[2] < r.right and r.top < box[1] and box[3] < r.bottom):
                yield self.found("text_outside", (r.owner,), box,
                                 f"The ref name sticks out of the box of {_frame(r)} or touches its tag: '{r.name.text}' at "
                                 f"({fmt_rect(box)}), box ({fmt_rect(r.rect)}).")
        for n in self.lay.notes:
            box = n.label.box
            if not (n.left < box[0] and box[2] < n.left + n.width - NOTE_FOLD and n.top < box[1] and box[3] < n.top + n.height):
                yield self.found("text_outside", (n.owner,), box,
                                 f"Note text sticks out of note {n.owner} at ({fmt_rect(n.rect)}) or touches its folded "
                                 f"corner: '{n.text}' at ({fmt_rect(box)}).")

    RULES = (  # 검사 순서 — 결과 순서(KINDS)와 같고, 규칙 하나가 한 종류를 낸다
        participant_overlaps, bars_on_participants, bar_overlaps, bars_off_lifelines, bar_ends, message_ends,
        lines_at_bar_ends, line_overlaps, lines_through_participants, loops_on_lifelines, frames_cutting_bars,
        bars_outside_frames,
        frame_overlaps, messages_in_refs, lines_on_frames, frames_on_participants, tags_on_lifelines,
        lines_through_texts, texts_on_bars, texts_on_participants, texts_on_lifelines, text_overlaps, notes_covering,
        texts_outside)
