"""도구 설명·인자 설명과 서버 안내문이 함께 쓰는 조각(영어). 그림 모듈은 그 그림의 도구 설명과 인자 설명을 만들 때 이 조각을
가져다 쓴다(고치지 않는다).

도구 설명에는 소개·결과·그리는 흐름·불합격 종류·배치 요령만 두고, 입력에 관한 글은 인자 설명에 둔다. Claude Code는 도구 검색 없이
미리 싣는 도구 설명을 MAX_DESCRIPTION자에서 자르지만 인자 설명은 자르지 않아서다. 도구 설명의 글자 수가 빠듯해 다음 글도 인자
설명에만 적는다 — 저장한 입력으로 다시 그리는 법(file_name), 결과의 자리 뒤에 덧붙는 것의 꼴과 쓰는 법(relations의 via와 공유
줄기), 관계 이름·다중도를 두는 자리(relations의 name·multiplicity).

- flow(가): AI가 배치하는 그림을 그리는 흐름과, 그 도구에서 날 수 있는 불합격 목록.
- new_input(나): 새 그림 도구가 모두 받는 입력 규칙(열쇠·여러 줄 이름·관계 스테레오타입). in은 안에 요소를 두는 도구에만 적는다.
- PLACED_ELEMENTS(다): 패키지도·컴포넌트도·배치도(deployment diagram)가 함께 받는 요소 종류.
- relation_fields(라): 도구 정의가 받는 관계 종류(클래스도 관계 여섯 가지 가운데 고른 것 등)와 연관의 기본 방향, 표기 규칙으로 만드는
  관계 필드. 공유 줄기를 받는 관계(상속·실체화)가 있으면 그 모양을 쓰는 법도 붙인다. 관계 이름을 두는 자리(NAME_SPOT)와 via 설명의
  화살촉 쪽 꺾음 거리(arrow_bend)는 상태도·액티비티도의 relations 인자 설명도 쓴다.
- NESTING(마): 요소 안에 요소 두기. 컴포넌트도·배치도(deployment diagram)는 안팎을 잇는 선의 글자가 들어갈 간격(LABEL_ROOM)도 표기
  절에 적는다.
- NAME_SIDE(바): 모양 밖 이름의 쪽.
- places_result(사): 새 도구의 결과 글 설명. 그 도구의 모양과 관계에 따라 자리 뒤에 덧붙는 것(모양 자리·선이 향하는 점·종류마다
  향하는 점)이 있음을 알린다. 그 줄(place_extras)은 클래스도 결과 설명도 쓴다.
- spacing_tips(아): AI가 배치하는 그림의 배치 요령 끝 두 항목(요소 사이 띄우기·요소 크기).
- box_tool(자): 상자 그림(공용 엔진 boxdiagram이 그리는 그림) 도구 설명 전체. 그림 모듈은 그 그림의 소개·요령과, 다르면 불합격
  종류·오류 문장을 넘긴다. 소개의 끝 문장(drawn_as_given)과 결과 절의 오류 항목(errors_result)은 클래스도·교류도도 쓴다.
- box_args(차): 상자 그림 도구의 elements·relations 인자 설명. 그림 모듈은 요소 필드·관계 필드·표기 절을 넘긴다.
- COMMON_ARGS(카): 모든 도구가 받는 file_name·out_dir·scale 인자 설명.
"""
from __future__ import annotations

from typing import Iterable, Optional

from .boxcheck import KINDS, bend_away
from .boxdiagram import (AIM_EDGE, AIM_EPS, AIM_SPLIT, ARROW, ARROW_HEAD, ELEMENT_WORDS, LABEL_LINE, NAVIGABLE, NEST_PAD,
                         SIDES, RelationType, Spec, Words, aims_off_center, kind_aim, split_kinds, trunk_kinds)
from .canvas import MIN_SCALE, SCALE
from .report import article, either, fmt_num, sentence

MAX_IMAGE_EDGE = 1568  # 돌려주는 그림의 긴 변 상한(px). Claude는 이보다 큰 그림을 어차피 줄여서 본다
# 도구 설명·서버 안내문 길이 상한. Claude Code(2.1.296~)가 미리 싣는 글을 이 글자 수에서 자른다(4,097자부터 잘림 — 실측)
MAX_DESCRIPTION = 4096
DEFAULT_DIR = "diagrams"
INPUT_SUFFIX = ".cysuml.json"  # 그림 옆에 저장하는 입력 파일의 끝. package.json 같은 남의 파일과 이름이 겹치지 않게 cysUML만 쓴다
# 같은 부모로 종류가 다른 두 줄기를 높이를 달리해 둘 때의 수(px). 맞물리는 조건은 test_server가 본다
TRUNK_SPLIT = 20  # 한 종류의 줄기를 다른 종류의 줄기보다 이만큼 아래(자식 쪽)에 둔다
TRUNK_CLEAR = 10  # 아래 줄기가 자식 위 변에서 떨어져야 하는 거리(실측 5px까지 합격 — 붙어 감 판정은 4px)
TRUNK_ROOM = 60  # 부모와 자식 사이 간격. 위 줄기를 가운데에 두면 아래 줄기가 자식 위 변에서 TRUNK_CLEAR 떨어진다
TRUNK_NEAR = 4  # 위 줄기 종류 자식의 세로 줄이 아래 줄기의 마지막 세로 줄에서 이만큼 안이면 포개진다(boxcheck.OVERLAP_GAP 2 + 여유)
TRUNK_SIDE = 30  # 좁은 부모로 한 종류를 옆 변으로 들일 때 마지막 꺾는 점을 그 변에서 떼는 거리. 끝 구간이 끝 모양 길이보다 길어야 한다

KIND_NAMES = {  # 불합격 종류(boxcheck.KINDS)를 도구 설명에 쓰는 말. 빈칸은 도구의 말로 채운다(kind_names — 클래스도는 box·side)
    "box_overlap": "{nouns} overlapping or touching",
    "inner_off_area": "an inner {noun} sticking out of the inner area of its outer {noun} or touching the outer {edge} or name area",
    "line_through_box": "a line through an unrelated {noun}",
    "line_through_name": "a line through a part of its end {noun} outside the body (such as a name area) or through the name "
                         "area of {a_noun} holding its end",
    "line_along_container": "a line along the {edge} of {a_noun} holding its end",
    "line_along_own_box": "a line along the {edge} of its end {noun}",
    "head_near_own_box": "an end shape touching the {edge} of the {noun} at the line's other end",
    "head_under_own_box": "an end shape inside the {noun} at its end",
    "line_overlap": "lines overlapping or a line doubling back",
    "line_through_head": "a line touching an end shape",
    "head_overlap": "end shapes overlapping",
    "line_through_text": "a line through a line label such as a name or multiplicity (except the segment carrying that name)",
    "text_on_box": "a line label on {a_noun}",
    "text_overlap": "line labels overlapping",
}
assert tuple(KIND_NAMES) == KINDS

PLACED_FLOW = """{steps} — repeat until the check passes:
1. Choose where {nouns} go (left, top) and, where needed, bend points (via), and draw.
2. Read the check result and look at the image. Each problem names what is involved, its place (left, top, width×height in \
logical coordinates) and its own fix to follow.
3. Draw the corrected input with the same file_name (the files are overwritten).
Line crossings{notices} and diagram size are notices, not failures, but fewer crossings read better."""


def kind_names(kinds: Iterable[str], words: Words = ELEMENT_WORDS) -> list[str]:
    """불합격 종류를 도구 설명에 쓰는 말. 요소·테두리를 그 도구의 말(words — 클래스도는 box·side)로 부른다."""
    return [KIND_NAMES[k].format(noun=words.noun, nouns=words.nouns, a_noun=article(words.noun), edge=words.edge) for k in kinds]


def flow(spec: Optional[Spec] = None, kinds: Iterable[str] = KINDS) -> str:
    """(가) AI가 배치하는 그림의 그리는 흐름. 도구 정의(spec)를 주면 그 도구의 말로 쓰고 끝에 그 도구에서 날 수 있는 불합격(kinds)의
    목록을 붙인다 — 서버 안내문에는 목록 없이 넣는다. 표기 규칙 알림은 그 알림을 내는 규칙이 있는 도구에만 적는다."""
    told = ", relations whose meaning to double-check (notation rules{})"
    if spec is None:
        return PLACED_FLOW.format(steps="Steps for a diagram you lay out", nouns="elements (boxes in a class diagram)",
                                  notices=told.format(", in tools that have them"))
    names = kind_names(tuple(kinds), spec.words)
    steps = PLACED_FLOW.format(steps="Steps", nouns=spec.words.nouns, notices=told.format("") if spec.rules.notice_guide(spec) else "")
    return f"{steps}\n\n{len(names)} kinds of failure (unfit for a document): {'; '.join(names)}."


COMMON_ARGS = {
    "file_name": f"File name to save as, without extension. Names both the image (.png) and, beside it, the input file "
                 f"({INPUT_SUFFIX}: the tool name in \"tool\", and this input without out_dir); existing files are overwritten. To "
                 f"change an existing diagram, read its input file, edit it and draw it with the tool it names, giving its "
                 f"folder as out_dir. Unedited, it draws the same picture (the tools ignore \"tool\").",
    "out_dir": f"Folder to save in. The default is {DEFAULT_DIR}/ under the server's working folder; a relative path is taken "
               f"from the server's working folder.",
    "scale": f"Output scale (default {SCALE:g}, at least {MIN_SCALE:g}). Usually leave it out.",
}

ARGS_NOTE = "Input fields are described on each argument."  # 모든 도구 설명의 소개 바로 아래 문단


def drawn_as_given(words: Words = ELEMENT_WORDS, lines: str = "relation lines", label: str = "line label") -> str:
    """좌표대로 그리는 그림의 소개 끝. lines는 선을, label은 선 글자를 부르는 말이다(그림마다 다르다)."""
    return (f"{sentence(words.nouns)} go at the given left, top and {lines} through the given bend points (via); the tool sets only "
            f"{words.noun} sizes, line ends and {label} spots. Coordinates are in px; y grows downward.")


IMAGE_RESULT = f"- Image: the saved PNG (shrunk only in the reply, if its long side is over {MAX_IMAGE_EDGE}px)."

# 그림 옆에 저장하는 입력 파일. SAVED_INPUT은 서버 안내문에, SAVED는 모든 도구의 결과 절에 넣는다. 다시 그리는 법은 file_name 인자
# 설명(COMMON_ARGS)에 있다
SAVED_INPUT = (f"Each tool also saves the input it drew as <file_name>{INPUT_SUFFIX} beside the image. To change an existing diagram, "
               "read that file, edit it and draw it again (see the file_name argument).")
SAVED = f"the saved file paths (the image and its input, <file_name>{INPUT_SUFFIX} — see file_name) and the image size in px"

PLACES_RESULT = (f"- Text: the check result, where each element was drawn (key and left, top, width×height), {SAVED}. Elements given "
                 "the same left, top in the next input do not move.")


def _aiming(spec: Spec) -> list[str]:
    """선이 모양 가운데에서 비켜난 점을 향하는 요소 종류(kind)."""
    return [k for k, s in spec.shapes.items() if aims_off_center(s)]


def _outside(spec: Spec) -> bool:
    return any(s.outside_name for s in spec.shapes.values())


def _holds(spec: Spec) -> bool:
    """안에 요소를 두는 모양이 있는지 — 없으면 in을 받을 곳이 없다."""
    return any(s.holds for s in spec.shapes.values())


def _types(spec: Spec, kinds: Iterable[str]) -> list[RelationType]:
    return [spec.relations[k] for k in kinds]


def place_extras(spec: Spec) -> str:
    """결과 글의 자리 뒤에 덧붙는 것(모양 자리·선이 향하는 점·종류마다 향하는 점)을 알리는 줄. 무엇이 어떻게 붙고 어떻게 쓰는지는
    relations 인자 설명의 via(_place_notes)와 공유 줄기(_trunk)에 있다. 덧붙는 것이 없는 도구는 빈 글."""
    parts = ["the place of the shape without its outside name"] if _outside(spec) else []
    if aims := bool(_aiming(spec)):
        parts.append("the points lines aim at")
    elif aims := bool(split_kinds(spec)):
        both = _joined(t.label for t in _types(spec, split_kinds(spec)))
        parts.append(f"the points the two kinds of line aim at, for a parent that both {both} lines go to")
    if not parts:
        return ""
    where = " and ".join((["via"] if _place_notes(spec) else []) + (["Shared trunk"] if split_kinds(spec) else []))
    return f"  After a position {'come, where they apply,' if aims else 'comes, where it applies,'} {either(parts, 'and')} (see {where} in relations)."


def _place_notes(spec: Spec) -> str:
    """결과 글의 자리 뒤에 덧붙는 모양 자리·선이 향하는 점의 꼴과 쓰는 법. via 설명 끝에 붙인다."""
    notes = []
    if _outside(spec):
        notes.append(f"\"shape left, top, width×height\" for {article(spec.words.noun)} with its name outside its shape (the place of the "
                     "shape alone, for bend points around it)")
    if kinds := _aiming(spec):
        notes.append(f"\"aim point x, y\" for the kinds of {spec.words.noun} that lines do not aim at the center of ({_quoted(kinds)}; for bend points "
                     "above, below or beside that point)")
    return f"The result lists after the position: {', and '.join(notes)}." if notes else ""


def places_result(spec: Spec) -> str:
    """새 도구의 결과 글 설명 — PLACES_RESULT 뒤에, 그 도구에서 자리 뒤에 덧붙는 것을 알리는 줄을 붙인다."""
    extras = place_extras(spec)
    return f"{PLACES_RESULT}\n{extras}" if extras else PLACES_RESULT


MEMBERS = """An attribute or operation is a one-line string (drawn as is) or an object. Attribute objects take name (required), type, default, \
visibility (default "-") and static; operation objects take name (required), params (list of strings), returns, visibility (default \
"+") and static. visibility is "+", "-", "#", "~" or "" (none); static true underlines the entry."""

NEW_INPUT = """Common input (keys and names):
- id: the key of the element. "from" and "to" of a relation{held} refer to elements by key. Without an id, a one-line name is the \
key. Give an id to an element with a multi-line name, no name or the same name as another. Keys must be unique.
- name: a string for one line, or a list with a string per line (["Order", "management"]). The tool does not wrap lines, so split \
a long name into a list. A line cannot contain a newline character. The name of a relation takes a list too.
- stereotype of a relation: the name without «» (include, extend, deploy, manifest, use and so on). It does not make a new kind of \
relation; any relation can have one («deploy» goes on a dependency). It is drawn in the text row above the relation name."""


def new_input(spec: Spec) -> str:
    """(나) 입력 규칙. in은 안에 요소를 두는 모양이 있는 도구에만 적는다."""
    return NEW_INPUT.replace("{held}", ', and "in",' if _holds(spec) else "")


NAME_SIDE = f"""- name_side: for an element whose name is drawn outside its shape, the side the name goes on: \
{either([f'"{s}"' for s in SIDES])} (the first is the default). The position of the element covers both shape and name, and left, \
top is the top-left corner of that position. Lines end at the border of the shape, and any line through the name fails."""

PLACED_ELEMENTS = f"""- elements: list of elements (at least one). One diagram can mix kinds.
  - kind (required): "class", "abstract", "interface", "enum" (class boxes — an interface is an «interface» box), "package" (folder \
with a tab — the name goes on the tab, elements go inside), "component" (box with a component icon at its top right), "artifact" \
(box with a document icon at its top right — the name is usually a file name), "component_icon" (component in UML 1 notation — a box \
with two small rectangles sticking out of its left side, the name inside the box), "artifact_icon" (artifact as a document icon — a \
document with a folded corner, the name outside it), "node" (3D box with its depth showing at the top and right — the name goes at \
the top of the front face, elements go inside).
  - name (required), id: see "Common input (keys and names)".
  - left, top (required): top-left corner of the position (which covers the tab of a package, the depth bands of a node, the small \
rectangles of a UML 1 component and the name of a document-icon artifact).
  - stereotype: the name without «», drawn in the text row above the name (component, subsystem, device, executionEnvironment and so \
on). Not for a document-icon artifact.
  - in: key of the element (package or node) that holds this one. See "Elements inside elements (nesting)".
  - width, height: minimum size of the position; it grows to fit the text and inner elements. Not for a document-icon artifact, \
which has a fixed size.
  {NAME_SIDE} Only for kinds that draw the name outside — of the kinds above, "artifact_icon".
  - attributes, operations, literals: class boxes only (literals only if kind is "enum"). {MEMBERS}
  - Lines end at the body of a package (below the tab), the outer border of a node, the box of a UML 1 component without its small \
rectangles, the border of the document of a document-icon artifact, and the box border of any other kind. They aim at the center of \
the box without the small rectangles for a UML 1 component (4px, half of what sticks out, to the right of the center of the \
position) and at the center of the document for a document-icon artifact (the center of its shape in the result), both rounded down \
from half pixels — to connect another element straight, align its center with that point. No line may pass through the small \
rectangles, not even one that ends at that component, so a line to or from the left of a UML 1 component runs straight horizontally \
(if it has bend points, the one next to that component — the last of an incoming line, the first of an outgoing one — is at the \
height of the point lines aim at; so only one line fits on the left). No line may pass through the tab of a package either, not even \
one that ends at that package, so a line to or from a package aims at the center of the body to the right of the tab, not at the \
center of the body. The inner area for elements is the body below the tab of a package, and the front face below the name line of a \
node (without the depth bands) — its top edge is the height of the tab below the top of a package, and 8px of depth plus the height \
of the name line below the top of a node. The tab and the name line are 24px high for a one-line name, plus 14px for a stereotype \
and for each further name line (so inner elements start at top + 44 in a package and top + 52 in a node with a one-line name)."""

NESTING = f"""Elements inside elements (nesting):
- "in" of the inner element is the key of the element that holds it. Nesting can have several levels. Coordinates are always those \
of the whole diagram.
- The outer element starts at its given left, top and grows right and down to cover its inner elements with a margin of {NEST_PAD}px \
(never smaller than its name area needs). So keep inner elements at least {NEST_PAD}px inside the left and top borders of the inner \
area of the outer element.
- A line may pass through, and cross the border of, an outer element that holds one of its ends. But running along that border or \
passing through its name area fails. The labels of that line may also lie inside the outer element. A line through any other element \
fails.
- Do not connect an element to one inside it."""

# 바깥 요소 밖의 요소와 안의 요소 사이 간격. 배치도·컴포넌트도에서 잰 합격 간격(아래·위는 선이 비스듬하면 글자 폭에도 달린다)을
# 여유를 두고 덮는 값이다
LABEL_ROOM = (f"to the left or right, at least the width of the longest label line + 15px; above or below, at least the number of label lines × "
              f"{LABEL_LINE:g} + the width of the longest label line ÷ 4 + 25px. Estimate the width generously at 11px per ASCII letter, digit "
              "or symbol (14px for W, @ and %), 12px per Korean character and 14px per other character, and if a failure shows "
              "the place of the label (width×height), use that width instead")

# 관계 이름을 두는 자리. relations 인자 설명의 name 줄에 넣는다(상태도·액티비티도도)
NAME_SPOT = ("The tool puts the name on its line (the line breaks around it). A name goes beside its line if there is no room on the "
             "line (or the line is so short that hardly any of it would show next to the name) or if the line returns to the same "
             "{noun}, and all names go beside their lines if putting them on the lines would cause more problems in the whole diagram.")


def _quoted(words: Iterable[str]) -> str:
    return ", ".join(f'"{w}"' for w in dict.fromkeys(words))


def _joined(words: Iterable[str]) -> str:
    return either(list(dict.fromkeys(words)), "and")


def name_spot(w: Words) -> str:
    """관계 이름을 두는 자리(NAME_SPOT)를 그 도구의 말로 쓴 글."""
    return NAME_SPOT.format(noun=w.noun)


def arrow_bend(w: Words) -> str:
    """via 설명에 붙이는 화살촉 쪽 꺾음 거리(boxcheck.bend_away)."""
    return (f"{bend_away(w)} — with only the length of the arrowhead ({ARROW}px), the segment before the bend touches the tips of "
            "the arrowhead and fails.")


def relation_fields(spec: Spec) -> str:
    """(라) 관계 필드. 도구 정의(spec)가 받는 관계 종류와 그 정의(이름·from 쪽 뜻·끝 모양·받는 필드), 연관의 기본 방향으로
    만들고, 표기 규칙(spec.rules)이 있으면 그 글을 끝에 붙인다. 클래스도 도구(extended가 아니다)는 from·to를 상자 이름으로, 새
    도구는 요소 열쇠로 적는다."""
    types = spec.relations
    box = not spec.extended
    noun, edge = spec.words.noun, spec.words.edge
    need = " (required)" if spec.default_relation is None else " (the only kind, so it can be left out)"
    lines = ["- relations: list of relations (optional).", f"  - kind{need}: {_quoted(types)}."]
    ends = [f"{t.label} — from is the {t.role}, {article(t.end.name)} at to" for t in types.values() if t.end is not None and t.role]
    starts = [t for t in types.values() if t.start is not None]
    if starts:
        shapes = _joined(t.start.name for t in starts if t.start is not None)
        ends.append(f"{_joined(t.label for t in starts)} — {article(shapes)} at from")
    lines.append(f"  - from, to (required): {'box names' if box else 'element keys'}." + (f" {'; '.join(ends)}." if ends else ""))
    lines.append(f"  - name: relation name. {name_spot(spec.words)}" + (
        "" if box else f' stereotype: see "Common input (keys and names)" in {spec.list_field}.'))
    steered = [t for t in types.values() if t.navigable]
    counted = [t for t in types.values() if t.multiplicity]
    options = either([f'"{n}"' + (" (default)" if n == spec.navigable else "") for n in NAVIGABLE])
    fixed = [t for t in steered if t.start is not None]
    tail = f" — for {_joined(t.label for t in fixed)} only \"to\" or \"none\"" if fixed else ""
    arrows_at = f"navigable is the end with an arrowhead: {options}{tail}."
    spot = "Multiplicities go beside the line ends."
    if steered and counted == steered:
        lines.append(f"  - from_multiplicity, to_multiplicity, navigable: only for {_joined(t.label for t in steered)}. {arrows_at} {spot}")
    else:
        if counted:
            lines.append(f"  - from_multiplicity, to_multiplicity: only for {_joined(t.label for t in counted)}. {spot}")
        if steered:
            lines.append(f"  - navigable: only for {_joined(t.label for t in steered)}. {arrows_at}")
    middle, other = ((f"the center of the {noun}", f"the center of the other {noun}") if box else
                     (f"the center of the {noun} (or the point lines aim at, where one is described for that kind of {noun})",
                      f"that point of the other {noun}"))
    arrows = any(t.navigable or t.start is ARROW_HEAD or t.end is ARROW_HEAD for t in types.values())  # 화살촉을 그리는 관계가 있는지
    fixed_ends = [t.label for t in types.values() if not t.reflexive]
    never_self = f" ({_joined(fixed_ends)} cannot do this even with bend points)" if fixed_ends else ""
    lines.append(f"  - via: bend points [[x, y], …]. A line starts where the segment from {middle} to the first bend point (without "
                 f"bend points, to {other}) meets the {edge} of the {noun}. A relation from {article(noun)} to itself needs at least two bend "
                 f"points{never_self}." + (f" {arrow_bend(spec.words)}" if arrows else "") + (f" {notes}" if (notes := _place_notes(spec)) else ""))
    if trunks := _types(spec, trunk_kinds(spec)):
        lines.append(_trunk(trunks, spec))
    if rules := spec.rules.guide(spec):
        lines.append(rules)
    return "\n".join(lines)


def _trunk(types: list[RelationType], spec: Spec) -> str:
    """공유 줄기를 쓰는 법. 검사(boxcheck)는 같은 부모로 가는 같은 종류의 선들이 끝 모양을 정확히 같은 자리에 그릴 때만 그 포개짐을
    봐주므로, 자식마다 마지막 꺾는 점을 같게 주는 법을 적는다. 가운데는 결과 글에 덧붙는 것(places_result)으로 셈한다."""
    same = either([f"{t.label} lines" for t in types])
    head = _joined(t.end.name for t in types if t.end is not None)
    longest = max(t.end.length for t in types if t.end is not None)
    noun, nouns = spec.words.noun, spec.words.nouns
    outside = _outside(spec)
    shape = " (of the shape place if one is listed, rounded down from half pixels)" if outside else ""
    aim = ". If an \"aim point x, y\" without a relation kind before it is listed, use that point" if _aiming(spec) else ""
    edges = " (of the shape place if one is listed)" if outside else ""
    sides = (' (outside names at the side, name_side "left" or "right" — above or below, the trunk would pass through them)'
             if outside else "")
    lines = [f"  - Shared trunk: several {same} to the same parent (to) may merge into one trunk that shares one {head}. Lines whose "
             f"{head}s are drawn at exactly the same spot may overlap without failing (mixing kinds, or {head}s even slightly apart, "
             f"fails). Put the parent on top and the children in one row below it{sides}, and give:",
             f"    - Center x, y: left + width/2, top + height/2 of the {noun} in \"{spec.words.places}\" in the result{shape}{aim}.",
             f"    - Trunk height y: about halfway between the bottom edge of the parent and the top edges of the children{edges}. "
             f"Closer than {fmt_num(longest)}px, the length of the {head}, to the bottom edge of the parent is an input error.",
             f"    - For each child (from), two points in via: [child center x, trunk height y] and [parent center x, trunk height y]. The "
             f"last points are all the same, so the {head}s land on one spot. If the child center x equals the parent center x, the two "
             f"points would be the same, so give only [parent center x, trunk height y]."]
    if split := split_kinds(spec):  # 엔진이 나누는 도구 — 왼쪽·오른쪽 종류를 엔진과 같은 판정에서 받는다
        (first, second), half = (t.label for t in _types(spec, split)), fmt_num(AIM_SPLIT / 2)
        shown = ", ".join(kind_aim(k, "x", "y") for k in (first, second))
        within = ", of the shape place if one is listed" if outside else ""
        away = (" (if the outside name of the parent is on its right, use the left x2 of the next sentence from the start and come in "
                "through the left side)" if outside else "")
        lines += [f"    - When both {first} and {second} lines go to one parent, each kind gets its own aim point — {first} {half}px left "
                  f"of the center, {second} {half}px right of it — listed after the position of that parent in the result as "
                  f"\"{shown}\" (use the listed values). A {first} line whose last bend point is directly below the {first} aim point, or a "
                  f"{second} line whose last bend point is directly below the {second} aim point (same x — within {fmt_num(AIM_EPS)}px it "
                  f"is aligned to that point), goes straight to it, so the two {head}s sit side by side. A line without bend points aims "
                  f"at the point of its kind if the center of the child is directly below it; any other line still aims at the center. So "
                  f"instead of [parent center x, trunk height y] above, give {first} children [{first} aim point x, trunk height y] and {second} "
                  f"children [{second} aim point x, trunk height y], which gathers a trunk per kind (if the child center x equals that x, "
                  f"give only [that x, trunk height y] or draw straight without bend points).",
                  f"    - If the center x of every {first} child is at least {TRUNK_CLEAR}px left of the {second} aim point and of every "
                  f"{second} child, and the center x of every {second} child is at least {TRUNK_CLEAR}px right of the {first} aim point, "
                  f"the two horizontal trunks stay apart, so put both at the same height y. Otherwise they would overlap or look like one "
                  f"line, so put the trunk of one kind at y + {TRUNK_SPLIT} (toward the children). Then move any child of the upper-trunk "
                  f"kind whose center x is within {TRUNK_NEAR}px of the aim point x of the other kind, or their vertical lines overlap.",
                  f"    - With an aim point per kind, keep the trunk height y (of two heights, the upper one) at least "
                  f"{fmt_num(longest + TRUNK_CLEAR)}px ({head} length + {TRUNK_CLEAR}) from the bottom edge of the parent so that it does "
                  f"not pass under the {head} of the other kind. With trunks at y and y + {TRUNK_SPLIT} (in the item above and in the "
                  f"narrow-parent item below), keep the lower one at least {TRUNK_CLEAR}px above the top edges of the child {nouns} — "
                  f"leaving {TRUNK_ROOM}px or more between parent and children with y exactly halfway satisfies all of this.",
                  f"    - If the result lists no aim point per kind for the parent (when its bottom edge is narrower than "
                  f"{fmt_num(AIM_EDGE)}px, so two {head}s do not fit side by side, and so on), gather only one kind at the middle of the "
                  f"bottom edge as above and bring the other in through a side. Set the vertical line x2 = x of the right side of the "
                  f"parent (left + width{within}) + {TRUNK_SIDE}, and give each child of that kind three points in via: [child center x, "
                  f"y + {TRUNK_SPLIT}], [x2, y + {TRUNK_SPLIT}], [x2, parent center y] (only [x2, parent center y] if the child center x "
                  f"equals x2){away}. If another {noun} is in the way of the x2 line (from y + {TRUNK_SPLIT} to parent center y), another "
                  f"line meets the right side of the parent, or the center x of a child going to the bottom edge is within {TRUNK_NEAR}px "
                  f"of x2, mirror it: x2 = x of the left side of the parent (left{within}) − {TRUNK_SIDE}, coming in through the left "
                  f"side. If both sides are blocked, move the {noun} in the way or change the order of the children."]
    return "\n".join(lines)


def spacing_tips(spec: Spec, label: str, size_note: str = "", across: str = "") -> str:
    """(아) 배치 요령 끝 두 항목. label은 선 글자를 부르는 말("relation names and stereotypes"·"transition text" 등), size_note는 크기
    문장에 붙이는 괄호 말, across는 안팎을 잇는 선의 글자가 들어갈 간격(LABEL_ROOM)을 표기 절에 적은 도구에서 그 안팎을 가르는 요소의
    테두리("a node or package border" 등)다. 안에 요소를 두는 모양이 있는 도구면 크기가 안의 요소에도 맞춰 늘어난다고 적는다."""
    inner = f" and inner {spec.words.nouns}" if _holds(spec) else ""
    return (f"- Leave room for {label} between {spec.words.nouns}: start at about 80px sideways and 60px down, more for long "
            f"text{f'; for lines across {across}, see Room for labels in {spec.list_field}' if across else ''}.\n"
            f"- The tool grows {spec.words.nouns} to fit their text{inner}{size_note}. Read the drawn sizes from \"{spec.words.places}\" in "
            f"the result and use them to lay out the next input.")


def box_tool(intro: str, spec: Spec, tips: str, kinds: Iterable[str] = KINDS, errors: str = "") -> str:
    """(자) 상자 그림 도구 설명. 그림 모듈은 그 그림의 소개(intro), 결과 절의 오류 문장 뒤에 더할 오류(errors), 날 수 있는
    불합격 종류(kinds), 배치 요령(tips)을 넘기고, 인자 설명을 가리키는 줄·결과·그리는 흐름은 여기서 채운다. 입력은 box_args가
    인자 설명으로 만든다."""
    return "\n\n".join([
        intro, ARGS_NOTE,
        f"Result\n{places_result(spec)}\n{IMAGE_RESULT}\n"
        f"{errors_result((spec.list_field, 'relations'), f'{spec.list_field}[0].left', errors)}",
        flow(spec, kinds), tips])


def errors_result(fields: Iterable[str], where: str, more: str = "", also: tuple[str, ...] = ()) -> str:
    """결과 절의 오류 항목. fields는 틀린 곳을 모아 알리는 그림 입력 인자(file_name도 그렇다 — scale은 틀리면 그것만 먼저, 선을
    놓지 못한 문제는 필드가 다 맞을 때 알린다), where는 틀린 곳의 자리 보기, more는 입력 오류 뒤에 더할 문장, also는 그 밖에 오류가 되는 것이다."""
    others = either(["a diagram too large to render as PNG", "an unwritable folder", *also])
    return (f"- Error: invalid {either([*fields, 'file_name'])} draws nothing; the problems found come back together with their places, as in {where}. "
            f"{f'{more} ' if more else ''}{sentence(others)} is an error too.")


def box_args(spec: Spec, elements: str, relations: str, notation: str = "") -> dict[str, str]:
    """(차) 상자 그림 도구의 요소 목록·relations 인자 설명(인자 이름 → 글). 그림 모듈은 요소 필드(elements)·관계 필드(relations)·
    표기 절(notation)을 넘긴다. 요소 목록 인자 설명에는 요소 필드 뒤에 공용 입력 절, 중첩 절(안에 요소를 두는 모양이 있는 도구만),
    표기 절을 이 순서로 붙인다 — 요소와 관계를 함께 설명하는 절도 쪼개지 않고 이 인자 한곳에 둔다."""
    parts = [elements, new_input(spec)] + ([NESTING] if _holds(spec) else []) + ([notation] if notation else [])
    return {spec.list_field: "\n\n".join(parts), "relations": relations}
