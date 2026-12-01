import copy
import math

import pytest
from PIL import Image

from cysuml import boxcheck as K
from cysuml import boxdiagram as B
from cysuml import classdiagram as C
from cysuml import geom as G
from cysuml import text as T
from cysuml.canvas import BG_MARGIN, Line, Mask, Polygon, Rect, Text


def two_boxes(**relation):
    """A(0, 0)와 B(300, 0) — 둘 다 90×48이고 가운데가 같은 높이(24)라 선은 (90, 24)에서 (300, 24)까지다."""
    data = {"classes": [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 300, "top": 0}]}
    if relation:
        data["relations"] = [{"from": "A", "to": "B", **relation}]
    return data


def owned(drawing, owner, typ):
    return [r for r in drawing.canvas.records if r.owner == owner and isinstance(r, typ)]


def flat(points):
    return [v for p in points for v in p]


def rect_of(drawing, name):
    (r,) = owned(drawing, name, Rect)
    return r.left, r.top, r.left + r.width, r.top + r.height


def on_edge(p, rect, eps=1e-9):
    l, t, r, b = rect
    x, y = p
    on_side = (abs(x - l) < eps or abs(x - r) < eps) and t - eps <= y <= b + eps
    on_cap = (abs(y - t) < eps or abs(y - b) < eps) and l - eps <= x <= r + eps
    return on_side or on_cap


def arrow_heads(drawing, owner):
    """열린 화살촉(갈래 끝 → tip → 갈래 끝의 세 점 선)의 tip들."""
    return [r.points[1] for r in owned(drawing, owner, Line) if len(r.points) == 3 and r.dash is None]


START, END = (90.0, 24.0), (300.0, 24.0)
DIAMOND_AT_START = [START, (99, 30), (108, 24), (99, 18)]
TRIANGLE_AT_END = [END, (282, 15), (282, 33)]


@pytest.mark.parametrize("relation, dash, polygon, arrows", [
    ({"kind": "association"}, None, None, [END]),
    ({"kind": "association", "navigable": "both"}, None, None, [START, END]),  # 끝 모양은 from 쪽, to 쪽 순서로 그린다
    ({"kind": "association", "navigable": "from"}, None, None, [START]),
    ({"kind": "association", "navigable": "none"}, None, None, []),
    ({"kind": "aggregation"}, None, ("white", DIAMOND_AT_START), [END]),
    ({"kind": "aggregation", "navigable": "none"}, None, ("white", DIAMOND_AT_START), []),
    ({"kind": "composition"}, None, ("black", DIAMOND_AT_START), [END]),
    ({"kind": "generalization"}, None, ("white", TRIANGLE_AT_END), []),
    ({"kind": "realization"}, (5.0, 4.0), ("white", TRIANGLE_AT_END), []),
    ({"kind": "dependency"}, (5.0, 4.0), None, [END]),
])
def test_each_relation_kind_draws_its_line_and_end_shapes(relation, dash, polygon, arrows):
    d = C.render(two_boxes(**relation))
    lines = owned(d, "A->B", Line)
    assert lines[0].points == (START, END) and lines[0].dash == dash
    assert arrow_heads(d, "A->B") == arrows
    polys = owned(d, "A->B", Polygon)
    if polygon is None:
        assert polys == []
    else:
        (p,) = polys
        assert p.fill == polygon[0]
        assert flat(p.points) == pytest.approx(flat(polygon[1]))


def test_relation_lines_are_drawn_under_boxes_and_labels_on_top():
    d = C.render(two_boxes(kind="association", name="has", to_multiplicity="1"))
    kinds = [type(r).__name__ if r.owner == "A->B" else "box" for r in d.canvas.records]
    first_box, last_box = kinds.index("box"), len(kinds) - 1 - kinds[::-1].index("box")
    assert set(kinds[:first_box]) == {"Line"}
    assert set(kinds[last_box + 1:]) == {"Mask", "Text"}


def test_drawing_hands_over_each_relations_records():
    d = C.render({"classes": [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 300, "top": 0}],
                  "relations": [{"kind": "association", "from": "A", "to": "B", "navigable": "both", "name": "has",
                                 "to_multiplicity": "1"},
                                {"kind": "realization", "from": "B", "to": "A", "via": [[345, 100], [45, 100]]},
                                {"kind": "composition", "from": "A", "to": "B", "via": [[45, -60], [345, -60]]}]})
    for drawn, placed in zip(d.drawn, d.layout.relations, strict=True):
        assert drawn.line.points == placed.points
        texts = [t for lines in drawn.labels for t in lines]
        assert all(r in d.canvas.records and r.owner == placed.owner for r in (drawn.line, *drawn.heads, *texts))
        assert [[t.text for t in lines] for lines in drawn.labels] == [list(lab.lines) for lab in placed.labels]
    heads = [[type(h).__name__ for h in drawn.heads] for drawn in d.drawn]
    assert heads == [["Line", "Line"], ["Polygon"], ["Polygon", "Line"]]  # 두 화살촉 / 삼각형 / 마름모와 화살촉
    assert len(d.drawn[0].labels) == 2 and d.drawn[1].labels == ()


def test_box_grows_to_fit_text_keeping_left_and_top():
    row = "-aVeryLongAttributeName: SomeLongTypeName = 42"
    d = C.render({"classes": [{"name": "Wide", "left": 10, "top": 20, "attributes": [row],
                               "operations": ["+a()", "+b()"]}]})
    (r,) = owned(d, "Wide", Rect)
    assert (r.left, r.top) == (10, 20)
    assert r.width == math.ceil(T.text_width(row) + C.ROW_PAD) > C.MIN_WIDTH
    assert r.height == 24 + (10 + 15) + (10 + 2 * 15) + 4
    for t in owned(d, "Wide", Text):
        assert r.left < t.box[0] and t.box[2] < r.left + r.width
        assert r.top < t.box[1] and t.box[3] < r.top + r.height


def test_box_keeps_larger_given_size_and_minimum_width():
    d = C.render({"classes": [{"name": "Big", "left": 0, "top": 0, "width": 400, "height": 200},
                              {"name": "Small", "left": 500, "top": 0},
                              {"name": "Narrow", "left": 700, "top": 0, "width": 10}]})
    assert [(p.width, p.height) for p in d.layout.boxes] == [
        (400, 200), (C.MIN_WIDTH, 48), (math.ceil(T.text_width("Narrow", True) + C.NAME_PAD), 48)]


def test_korean_and_long_rows_fit_inside_every_box():
    data = {"classes": [
        {"name": "결제 수단 관리자", "kind": "abstract", "left": 0, "top": 0, "stereotype": "서비스",
         "attributes": [{"name": "최대 재시도 횟수", "type": "정수", "default": "3", "static": True}],
         "operations": [{"name": "승인하기", "params": ["금액: Money", "카드: Card"], "returns": "승인 결과"}]},
        {"name": "Color", "kind": "enum", "left": 400, "top": 0, "literals": ["RED", "초록"]},
    ]}
    d = C.render(data)
    for p in d.layout.boxes:
        l, t, r, b = p.rect
        for x in owned(d, p.key, Text):
            assert l < x.box[0] and x.box[2] < r and t < x.box[1] and x.box[3] < b, x.text


def test_line_ends_are_where_center_to_center_line_meets_box_edges():
    d = C.render({"classes": [{"name": "A", "left": 0, "top": 0, "width": 100, "height": 60},
                              {"name": "B", "left": 300, "top": 200, "width": 120, "height": 80}],
                  "relations": [{"kind": "association", "from": "A", "to": "B", "navigable": "none"}]})
    (line,) = owned(d, "A->B", Line)
    start, end = line.points
    a, b = rect_of(d, "A"), rect_of(d, "B")
    assert on_edge(start, a) and on_edge(end, b)
    assert start == pytest.approx((50 + 30 * 310 / 210, 60))
    ca, cb = (50, 30), (360, 240)
    for p in (start, end):
        assert (p[0] - ca[0]) * (cb[1] - ca[1]) == pytest.approx((p[1] - ca[1]) * (cb[0] - ca[0]))


def test_line_with_bends_starts_toward_first_and_ends_toward_last_bend():
    d = C.render({"classes": [{"name": "A", "left": 0, "top": 0, "width": 100, "height": 60},
                              {"name": "B", "left": 300, "top": 0, "width": 120, "height": 60}],
                  "relations": [{"kind": "dependency", "from": "A", "to": "B", "via": [[50, 150], [360, 150]]}]})
    line = owned(d, "A->B", Line)[0]
    assert line.points == ((50, 60), (50, 150), (360, 150), (360, 60))
    assert arrow_heads(d, "A->B") == [(360, 60)]


def test_self_relation_with_bends_is_drawn():
    d = C.render({"classes": [{"name": "Node", "left": 0, "top": 0, "width": 100, "height": 60}],
                  "relations": [{"kind": "association", "from": "Node", "to": "Node", "name": "next",
                                 "via": [[50, 120], [160, 120], [160, 30]]}]})
    line = owned(d, "Node->Node", Line)[0]
    assert line.points == ((50, 60), (50, 120), (160, 120), (160, 30), (100, 30))


def test_static_rows_are_underlined_and_push_the_next_row_down():
    d = C.render({"classes": [{"name": "Policy", "left": 0, "top": 0, "attributes": [
        {"name": "RATE", "type": "double", "default": "0.1", "static": True}, {"name": "name"}],
        "operations": [{"name": "of", "static": True}]}]})
    rows = [t for t in owned(d, "Policy", Text) if not t.bold]
    assert [t.text for t in rows] == ["-RATE: double = 0.1", "-name", "+of()"]
    assert rows[1].y - rows[0].y == C.ROW + C.STATIC_PAD
    underlines = [r for r in owned(d, "Policy", Line) if r.points[0][0] == C.ROW_LEFT]
    assert [r.points for r in underlines] == [
        ((5, rows[0].y + C.UNDERLINE), (5 + T.text_width(rows[0].text), rows[0].y + C.UNDERLINE)),
        ((5, rows[2].y + C.UNDERLINE), (5 + T.text_width(rows[2].text), rows[2].y + C.UNDERLINE)),
    ]
    assert underlines[0].points[0][1] < rows[1].box[1]


def test_member_text_from_objects_and_strings():
    d = C.render({"classes": [{"name": "Shop", "left": 0, "top": 0,
                               "attributes": ["+id: Long", {"name": "count", "visibility": ""},
                                              {"name": "tag", "visibility": "#", "type": "String", "default": "\"a\""}],
                               "operations": [{"name": "find", "params": ["id: Long", "all: bool"], "returns": "Item"},
                                              {"name": "reset", "visibility": "~"}]}]})
    assert [t.text for t in owned(d, "Shop", Text)] == [
        "Shop", "+id: Long", "count", "#tag: String = \"a\"", "+find(id: Long, all: bool): Item", "~reset()"]


def test_default_value_may_be_a_json_number_or_boolean():
    d = C.render({"classes": [{"name": "Cfg", "left": 0, "top": 0, "attributes": [
        {"name": "count", "type": "int", "default": 0}, {"name": "rate", "default": 0.5},
        {"name": "on", "type": "bool", "default": True}, {"name": "label", "default": "\"x\""}]}]})
    assert [t.text for t in owned(d, "Cfg", Text)][1:] == [
        "-count: int = 0", "-rate = 0.5", "-on: bool = true", "-label = \"x\""]


@pytest.mark.parametrize("box, keyword", [
    ({"kind": "interface", "stereotype": "interface"}, "«interface»"),
    ({"kind": "enum", "stereotype": "enumeration"}, "«enumeration»"),
    ({"kind": "enum", "stereotype": "enum"}, "«enumeration»"),
    ({"stereotype": "interface"}, "«interface»"),
    ({"kind": "interface", "stereotype": "Interface"}, "«interface»"),
    ({"kind": "enum", "stereotype": "Enumeration"}, "«enumeration»"),
    ({"kind": "abstract", "stereotype": "abstract"}, None),
    ({"kind": "interface", "stereotype": " interface "}, "«interface»"),
    ({"stereotype": " entity "}, "«entity»"),
    ({"kind": "abstract", "stereotype": "entity"}, "«entity»"),
    ({"kind": "enum", "stereotype": "flags"}, "«enumeration, flags»"),
])
def test_stereotype_that_repeats_the_kind_is_written_once(box, keyword):
    assert C.CLASS_SHAPE.keyword(C.parse({"classes": [{"name": "X", "left": 0, "top": 0, **box}]}).boxes[0]) == keyword


@pytest.mark.parametrize("box, texts, height", [
    ({"kind": "interface"}, [("«interface»", False, 12), ("X", True, 27)], 42),
    ({"kind": "interface", "stereotype": "remote", "operations": ["+go()"]},
     [("«interface, remote»", False, 12), ("X", True, 27), ("+go()", False, 38 + 12.5)], 42 + 25),
    ({"kind": "enum", "literals": ["ON", "OFF"]},
     [("«enumeration»", False, 12), ("X", True, 27), ("ON", False, 50.5), ("OFF", False, 65.5)], 42 + 40),
    ({"kind": "abstract"}, [("X", True, 13), ("{abstract}", False, 27)], 38 + 10 + 10 + 4),
    ({"stereotype": "entity"}, [("«entity»", False, 12), ("X", True, 27)], 38 + 10 + 10 + 4),
    ({}, [("X", True, 13)], 48),
])
def test_head_and_sections_by_kind(box, texts, height):
    d = C.render({"classes": [{"name": "X", "left": 0, "top": 0, **box}]})
    assert [(t.text, t.bold, t.y) for t in owned(d, "X", Text)] == texts
    assert d.layout.boxes[0].height == height


def test_interface_and_enum_hide_empty_sections_but_class_keeps_them():
    def section_lines(box):
        d = C.render({"classes": [{"name": "X", "left": 0, "top": 0, **box}]})
        return len([r for r in owned(d, "X", Line) if r.points[0][0] == 0])

    assert section_lines({}) == 2
    assert section_lines({"kind": "abstract"}) == 2
    assert section_lines({"kind": "interface"}) == 0
    assert section_lines({"kind": "interface", "attributes": ["+A"]}) == 1
    assert section_lines({"kind": "enum"}) == 1
    assert section_lines({"kind": "enum", "operations": ["+of()"]}) == 2


def touches_a_line(drawing, box):
    """글자의 흰 바탕이 관계선이나 선 끝 모양(그린 기록 그대로)에 닿는지."""
    owners = {r.owner for r in drawing.layout.relations}
    drawn = [r for r in drawing.canvas.records if r.owner in owners and isinstance(r, (Line, Polygon))]
    wide = G.grow(box, C.LABEL_CLEAR)
    return any(G.hits(p, q, wide) for p, q in G.outline(drawn))


def test_association_name_sits_on_the_middle_of_its_line_over_one_white_patch():
    # 이름은 선 가운데에 얹고, 글자 덩어리를 덮는 흰 바탕 하나(줄 상자 둘레 BG_MARGIN) 뒤로 선이 끊긴다
    d = C.render(two_boxes(kind="association", name="places"))
    (name,) = owned(d, "A->B", Text)
    assert (name.text, name.x, name.y, name.anchor, name.bg) == ("places", 195, 24, "mm", False)
    assert d.layout.relations[0].labels == (C.Label("name", ("places",), 195, 24, 0),)
    (patch,) = owned(d, "A->B", Mask)
    assert (patch.left, patch.top, patch.right, patch.bottom) == pytest.approx(G.grow(name.box, BG_MARGIN))
    assert K.check(d).passed


def test_name_on_a_short_line_goes_beside_it_so_the_line_still_shows():
    # A(0, 0)→B(150, 0) 의존(점선 (90, 24)–(150, 24), 60px)에 "creates"를 얹으면 흰 바탕 앞 A 쪽에 선이 2px도 안 남고 B 쪽도
    # 화살촉 앞에 3px쯤뿐이라 점선인지 알 수 없다. 흰 바탕과 선 끝(화살촉이 있으면 화살촉) 사이에 선이 LINE_SHOW(점선 무늬 한
    # 주기)만큼 보이지 않는 자리는 선 위 자리로 치지 않아 선 옆에 둔다. 선이 길면(B가 300) 선 위에 얹고 흰 바탕 앞뒤로 선이
    # LINE_SHOW 넘게 보인다
    short = {"classes": [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 150, "top": 0}],
             "relations": [{"kind": "dependency", "from": "A", "to": "B", "name": "creates"}]}
    d = C.render(short)
    assert d.layout.relations[0].labels[0].segment is None and K.check(d).passed
    d = C.render(two_boxes(kind="dependency", name="creates"))
    (label,) = d.layout.relations[0].labels
    patch = G.grow(B.lines_box(label.x, label.y, label.lines), BG_MARGIN)
    assert label.segment == 0 and patch[0] - 90 >= B.LINE_SHOW and (300 - B.ARROW) - patch[2] >= B.LINE_SHOW


def test_name_beside_a_rightward_line_sits_above_its_middle(monkeypatch):
    beside_only(monkeypatch)
    d = C.render(two_boxes(kind="association", name="places"))
    (name,) = [t for t in owned(d, "A->B", Text)]
    assert (name.text, name.x, name.anchor, name.bg) == ("places", 195, "mm", True)
    assert name.box[3] == pytest.approx(24 - C.NAME_GAP)
    assert d.layout.relations[0].labels == (C.Label("name", ("places",), name.x, name.y),)


def test_name_beside_a_vertical_line_clears_it_by_the_gap(monkeypatch):
    beside_only(monkeypatch)
    d = C.render({"classes": [{"name": "A", "left": 0, "top": 0, "width": 100, "height": 60},
                              {"name": "B", "left": 0, "top": 200, "width": 100, "height": 60}],
                  "relations": [{"kind": "association", "from": "A", "to": "B", "name": "owns"}]})
    (name,) = owned(d, "A->B", Text)
    assert name.y == pytest.approx(130)
    assert name.box[0] == pytest.approx(50 + C.NAME_GAP)  # 아래로 가는 선의 왼쪽은 화면 오른쪽
    assert not touches_a_line(d, name.box)


def test_name_spots_keep_the_gap_on_both_sides_even_for_tall_glyphs():
    text = "█"  # 잉크가 줄 상자 아래로 나가 글자 상자의 위아래가 비대칭이다
    b = T.place(0, 0, text, False, "mm").box
    assert b[3] > -b[1] + 1
    above, below = C.name_spots(((0, 0), (100, 0)), text)
    assert T.place(*above, text, False, "mm").box[3] == pytest.approx(-C.NAME_GAP)
    assert T.place(*below, text, False, "mm").box[1] == pytest.approx(C.NAME_GAP)


def test_long_names_are_cut_in_messages():
    long = "N" * 500
    with pytest.raises(C.InputError) as e:
        C.parse({"classes": [{"name": long, "left": 0, "top": 0}],
                 "relations": [{"kind": "association", "from": long, "to": "M" * 500}]})
    (problem,) = e.value.problems
    assert problem.startswith("relations[0].to: no box has the name 'MMM") and len(problem) < 150


def test_name_goes_on_the_middle_of_the_longest_segment_and_moves_along_it_if_blocked():
    data = two_boxes(kind="dependency", name="«use»", via=[[150, 200], [450, 200]])
    (label,) = C.render(data).layout.relations[0].labels
    assert (label.x, label.y, label.segment) == (300, 200, 1)
    data["classes"].append({"name": "Lid", "left": 270, "top": 145})  # 아래 변(y 193)이 선 위 7px — 선 위 가운데 자리의 글자에 겹친다
    d = C.render(data)
    (label,) = d.layout.relations[0].labels
    assert (label.y, label.segment) == (200, 1) and label.x != 300 and K.check(d).passed


def test_name_beside_goes_on_the_longest_segment_and_other_side_if_blocked(monkeypatch):
    beside_only(monkeypatch)
    d = C.render(two_boxes(kind="dependency", name="«use»", via=[[150, 200], [450, 200]]))
    (name,) = owned(d, "A->B", Text)
    assert name.x == pytest.approx(300) and name.y < 200
    assert not touches_a_line(d, name.box)

    blocked = two_boxes(kind="dependency", name="«use»", via=[[150, 200], [450, 200]])
    blocked["classes"].append({"name": "Lid", "left": 270, "top": 150, "width": 60, "height": 40})
    d2 = C.render(blocked)
    (name2,) = owned(d2, "A->B", Text)
    assert name2.y > 200 and not touches_a_line(d2, name2.box)


def walled(left, right, **relation):
    """two_boxes 선(y=24) 위아래에 상자 Up·Down(선에서 5px)을 x left~right에 둔다."""
    data = two_boxes(**relation)
    data["classes"] += [{"name": "Up", "left": left, "top": -40, "width": right - left, "height": 59},
                        {"name": "Down", "left": left, "top": 29, "width": right - left}]
    return data


def nearest_box(drawing, spot, lines, keys=None):
    """spot에 둔 글자 상자와 가장 가까운 상자(keys가 있으면 그 상자들 가운데) 사이 거리(G.gap — 겹치면 -1)."""
    box = B.lines_box(*spot, lines)
    return min(G.gap(box, p.rect) for p in drawing.layout.boxes if keys is None or p.key in keys)


def test_name_on_its_line_blocked_in_the_middle_moves_along_it_to_the_nearest_roomy_spot():
    # 선 위 가운데 자리(195, 24)가 위아래 상자에 걸리면 선 위에 얹은 채 NAME_STEP씩 옮겨, 글자 상자가 상자들과 NAME_GAP 이상 떨어진
    # 가장 가까운 빈 자리에 둔다. 한 칸 덜 옮긴 자리는 상자를 LABEL_CLEAR 넘게 비켜 빈 자리지만 여유가 모자라 지나친다(#82)
    d = C.render(walled(140, 250, kind="dependency", name="has"))
    (label,) = d.layout.relations[0].labels
    assert K.check(d).passed and (label.y, label.segment) == (24, 0)
    away = abs(label.x - 195)
    assert away > 0 and away % B.NAME_STEP == 0
    assert nearest_box(d, (label.x, 24), ("has",)) >= B.NAME_GAP
    closer = 195 + (away - B.NAME_STEP) * (1 if label.x > 195 else -1)  # 가운데 쪽으로 한 칸 덜 옮긴 자리
    assert C.LABEL_CLEAR < nearest_box(d, (closer, 24), ("has",), ("Up", "Down")) < B.NAME_GAP


def test_name_beside_blocked_on_both_sides_moves_to_the_nearest_roomy_spot_along_the_line(monkeypatch):
    # 선 옆에 놓는 이름은 선 가운데(x 195) 위아래가 다 막혀 있으면 선을 따라 NAME_STEP씩 옮겨, 글자 상자가 상자들과 NAME_GAP 이상
    # 떨어진 가장 가까운 빈 자리에 둔다. 한 칸 덜 옮긴 자리 둘은 상자를 LABEL_CLEAR 넘게 비켰지만 여유가 모자라 지나친다(#82)
    beside_only(monkeypatch)
    d = C.render(walled(120, 260, kind="dependency", name="has"))
    (name,) = owned(d, "A->B", Text)
    (label,) = d.layout.relations[0].labels
    assert K.check(d).passed
    away = abs(label.x - 195)
    assert away > 0 and away % B.NAME_STEP == 0 and label.y in (s[1] for s in C.name_spots(((90, 24), (300, 24)), "has"))
    assert nearest_box(d, (label.x, label.y), ("has",)) >= B.NAME_GAP
    closer = 195 + (away - B.NAME_STEP) * (1 if label.x > 195 else -1)  # 가운데 쪽으로 한 칸 덜 옮긴 자리
    for spot in C.name_spots(((closer - 1, 24), (closer + 1, 24)), "has"):
        assert C.LABEL_CLEAR < nearest_box(d, spot, ("has",), ("Up", "Down")) < B.NAME_GAP


def test_name_moved_off_a_box_in_its_way_keeps_name_gap_from_it():
    # #82 재현 입력(README 그림 PR #80 초안의 첫 배치 — 지금 README 그림과는 다르다): 고객→결제 선 가운데가 주문항목 밑에 가려져
    # "낸다"를 선을 따라 옮긴다. 주문항목 위 변을 막 비킨 자리(3.7px)가 아니라 NAME_GAP 넘게 떨어진 자리에 둔다. 불합격은 선이
    # 주문항목을 지나는 것 하나뿐이다(첫 배치라 일부러 남긴 것)
    data = {"classes": [{"name": "고객", "left": 0, "top": 0, "attributes": ["-이름: String", "-이메일: String"]},
                        {"name": "주문", "left": 240, "top": 0, "attributes": ["-번호: long", "-주문일: Date"],
                         "operations": ["+합계(): Money"]},
                        {"name": "결제", "left": 0, "top": 360, "kind": "abstract", "width": 110, "attributes": ["-금액: Money"]},
                        {"name": "카드결제", "left": 0, "top": 520, "width": 110, "attributes": ["-카드번호: String"]},
                        {"name": "주문항목", "left": 0, "top": 200, "attributes": ["-수량: int"], "operations": ["+소계(): Money"]},
                        {"name": "상품", "left": 500, "top": 200, "attributes": ["-이름: String", "-가격: Money"]}],
            "relations": [{"kind": "association", "from": "고객", "to": "주문", "name": "주문한다", "from_multiplicity": "1",
                           "to_multiplicity": "0..*"},
                          {"kind": "composition", "from": "주문", "to": "주문항목", "to_multiplicity": "1..*"},
                          {"kind": "association", "from": "주문항목", "to": "상품", "to_multiplicity": "1"},
                          {"kind": "association", "from": "고객", "to": "결제", "name": "낸다", "to_multiplicity": "0..*"},
                          {"kind": "association", "from": "주문", "to": "결제", "to_multiplicity": "0..1"},
                          {"kind": "generalization", "from": "카드결제", "to": "결제"}]}
    d = C.render(data)
    (pay,) = [r for r in d.layout.relations if r.owner == "고객->결제"]
    name = pay.labels[0]
    k = B._segments_by_length(pay.points)[0]
    assert name.lines == ("낸다",) and name.segment is not None
    assert math.dist((name.x, name.y), B._along(pay.points[k], pay.points[k + 1])) > 0  # 선 위 가운데 자리에서 옮겼다
    assert nearest_box(d, (name.x, name.y), name.lines) >= B.NAME_GAP
    assert [(f.kind, f.elements) for f in K.check(d).failures] == [("line_through_box", ("고객->결제", "주문항목"))]


def test_name_leaves_its_longest_segment_when_that_has_only_snug_free_spots():
    # 가장 긴 구간(가로, y 24)은 Up1(x 95~182)·Up2(x 213~335) 사이 틈(x 197.5)만 빈 자리인데 두 상자와 5px이라 여유가 모자라다. 선을
    # 따라 어디에도 여유 있는 빈 자리가 없을 때만 그런 자리를 쓰므로(#82), 다음 구간(세로)의 가운데 자리로 간다
    data = {"classes": [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 300, "top": 200},
                        {"name": "Up1", "left": 95, "top": -40, "width": 87, "height": 59},
                        {"name": "Up2", "left": 213, "top": -40, "width": 122, "height": 59}],
            "relations": [{"kind": "dependency", "from": "A", "to": "B", "name": "has", "via": [[345, 24]]}]}
    d = C.render(data)
    (label,) = d.layout.relations[0].labels
    assert K.check(d).passed and (label.x, label.y, label.segment) == (345, 112, 1)
    assert C.LABEL_CLEAR < nearest_box(d, (197.5, 24), ("has",), ("Up1", "Up2")) < B.NAME_GAP


def test_loop_name_moved_beside_its_line_keeps_name_gap_from_boxes():
    # 고리 선의 이름은 늘 선 옆에 놓는다. 가장 긴 구간(y -120, x 45~245) 가운데 위아래를 Lid·Mid가 막아 선을 따라 옮기는데, Lid를
    # 막 비킨 자리(4.7px)가 아니라 NAME_GAP 넘게 떨어진 자리에 둔다(#82)
    data = {"classes": [{"name": "A", "left": 0, "top": 0},
                        {"name": "Lid", "left": 115, "top": -192, "width": 60},
                        {"name": "Mid", "left": 115, "top": -110, "width": 60}],
            "relations": [{"kind": "association", "from": "A", "to": "A", "name": "has",
                           "via": [[45, -120], [245, -120], [245, 24]]}]}
    d = C.render(data)
    (label,) = d.layout.relations[0].labels
    assert K.check(d).passed and label.segment is None and label.x != 145
    assert nearest_box(d, (label.x, label.y), ("has",)) >= B.NAME_GAP


def test_name_falls_back_to_the_first_free_spot_when_no_spot_along_its_line_has_name_gap():
    # Up(x 100~250)이 선 위 가운데를 막는다. 선을 따라 옮길 수 있는 자리는 x 265까지라(B 쪽 화살촉 앞 선이 보여야 한다) 여유 NAME_GAP인
    # 자리가 없으니, 지금처럼 Up을 LABEL_CLEAR 넘게 비킨 첫 빈 자리에 둔다
    data = two_boxes(kind="dependency", name="has")
    data["classes"].append({"name": "Up", "left": 100, "top": -40, "width": 150, "height": 59})
    d = C.render(data)
    (label,) = d.layout.relations[0].labels
    assert K.check(d).passed and (label.x, label.y, label.segment) == (265, 24, 0)
    assert C.LABEL_CLEAR < nearest_box(d, (265, 24), ("has",), ("Up",)) < B.NAME_GAP


def test_name_free_in_the_middle_of_its_line_stays_even_close_to_a_box():
    # 선 위 가운데 자리(195, 24)가 Up(x 100~180)을 LABEL_CLEAR 넘게 비켜 빈 자리면, NAME_GAP 안이어도 옮기지 않는다(#82)
    data = two_boxes(kind="dependency", name="has")
    data["classes"].append({"name": "Up", "left": 100, "top": -40, "width": 80, "height": 59})
    d = C.render(data)
    (label,) = d.layout.relations[0].labels
    assert K.check(d).passed and (label.x, label.y, label.segment) == (195, 24, 0)
    assert C.LABEL_CLEAR < nearest_box(d, (195, 24), ("has",), ("Up",)) < B.NAME_GAP


def test_name_moves_to_another_segment_when_the_longest_one_has_no_room():
    # 가장 긴 구간(가로 310px)은 위아래가 다 막혀 있고, 다음 구간(세로 276px)의 가운데는 비어 있다
    data = {"classes": [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 355, "top": 300},
                        {"name": "Up", "left": 95, "top": -40, "width": 300, "height": 59},
                        {"name": "Down", "left": 95, "top": 29, "width": 295}],
            "relations": [{"kind": "dependency", "from": "A", "to": "B", "name": "has", "via": [[400, 24]]}]}
    d = C.render(data)
    (r,) = d.layout.relations
    assert [math.dist(p, q) for p, q in zip(r.points, r.points[1:])] == [310, 276]
    (label,) = r.labels
    assert (label.x, label.y, label.segment) == (400, 162, 1)
    assert K.check(d).passed


def test_name_moves_even_with_multiplicities_when_they_keep_their_free_spots():
    d = C.render(walled(140, 250, kind="association", name="has", from_multiplicity="1", to_multiplicity="0..*"))
    (r,) = d.layout.relations
    assert (r.labels[0].y, r.labels[0].segment) == (24, 0) and r.labels[0].x != 195
    assert [lab.role for lab in r.labels] == ["name", "from_multiplicity", "to_multiplicity"] and K.check(d).passed


def beside_only(monkeypatch):
    """이름을 선 위에 얹지 않고 모두 선 옆에 놓는다(선 옆 배치와 같다) — 선 옆 이름의 자리 고르기를 보려고."""
    monkeypatch.setattr(B._Spots, "pick_on_line", lambda self, *args, **kwargs: None)


def middle_only(monkeypatch):
    """선을 따라 더 볼 자리(선 옆 slide_spots·선 위 on_spots)를 없애 이름 글자를 가운데에만 둔다 — 선 위 가운데 자리가 빈
    자리면 거기, 아니면 선 옆 가운데 후보다."""
    monkeypatch.setattr(B, "slide_spots", lambda points, lines: iter(()))
    monkeypatch.setattr(B, "on_spots", lambda points, lines: iter(()))


def kinds_of(drawing):
    return [f.kind for f in K.check(drawing).failures]


def without_multiplicities(data):
    bare = copy.deepcopy(data)
    for r in bare["relations"]:
        r.pop("from_multiplicity", None)
        r.pop("to_multiplicity", None)
    return bare


def test_name_is_not_moved_when_its_multiplicities_would_fail_more(monkeypatch):
    # 짧고 비스듬한 선이라 선 옆에 놓는 이름의 가운데 자리 둘이 상자에 붙는다. 다중도가 없으면 이름을 선을 따라 옮겨 합격한다. 다중도가
    # 있으면 옮긴 이름 때문에 다중도가 선에 닿고 서로 겹쳐(걸린 것 둘) 가운데에 둔 것(이름이 상자에 붙음, 하나)보다 나쁘니 옮기지 않는다
    beside_only(monkeypatch)
    data = {"classes": [{"name": "A", "left": 30, "top": 180}, {"name": "B", "left": -10, "top": 270}],
            "relations": [{"kind": "aggregation", "from": "A", "to": "B", "name": "«use»",
                           "from_multiplicity": "1..*", "to_multiplicity": "1"}]}
    moved = C.render(without_multiplicities(data))
    (r,) = moved.layout.relations
    assert (r.labels[0].x, r.labels[0].y) not in C.name_spots(r.points, "«use»") and K.check(moved).passed
    d = C.render(data)
    assert kinds_of(d) == ["text_on_box"]
    with monkeypatch.context() as m:
        middle_only(m)
        assert d.layout.relations[0].labels == C.render(data).layout.relations[0].labels
    with monkeypatch.context() as m:
        m.setattr(B._Spots, "misses", lambda self, start: (0, 0))  # 견주지 않고 옮긴 쪽을 쓰면 다중도가 걸린다
        assert kinds_of(C.render(data)) == ["line_through_text", "text_overlap"]


def test_name_moves_when_that_trades_a_box_overlap_for_one_label_overlap(monkeypatch):
    # 선 옆에 놓는 이름의 걸린 것이 가운데(이름이 상자에 붙음)와 옮긴 쪽(다중도가 이름에 겹침) 모두 하나면, 피할 것에 걸린 글자가
    # 없는 옮긴 쪽을 쓴다
    beside_only(monkeypatch)
    data = {"classes": [{"name": "A", "left": 120, "top": -100}, {"name": "B", "left": 160, "top": -20}],
            "relations": [{"kind": "composition", "from": "A", "to": "B", "name": "has",
                           "from_multiplicity": "1..*", "to_multiplicity": "*"}]}
    d = C.render(data)
    (r,) = d.layout.relations
    assert (r.labels[0].x, r.labels[0].y) not in C.name_spots(r.points, "has") and kinds_of(d) == ["text_overlap"]
    middle_only(monkeypatch)
    assert kinds_of(C.render(data)) == ["text_on_box"]


def test_name_on_its_line_stays_in_the_middle_when_moving_it_does_not_help_its_multiplicities(monkeypatch):
    # C4→C2 연관 "places"의 선 위 가운데 자리는 C3→C1 합성의 마름모(다른 관계의 선 끝 모양)가 NAME_GAP 안에 있어 빈 자리가
    # 아니어서, 선 위에서 한 칸(NAME_STEP) 옮기면 빈 자리다. 그런데 같은 관계의 다중도 "0..1"이 따로 걸려(C4→C3 선이 지난다) 옮겨도
    # 걸린 것이 가운데에 둔 것과 같으니, 빈 자리가 아닌 선 위 가운데 자리에 둔다(선 위에 얹은 이름의 다중도 견주기 — 같으면 가운데).
    # 무작위 클래스도에서 찾아 줄인 입력이라 그 밖의 불합격(선이 상자 P를 지난다)도 있다
    data = {"classes": [{"name": "C1", "left": 455, "top": 15}, {"name": "C2", "left": 595, "top": 130},
                        {"name": "C3", "left": 455, "top": 240}, {"name": "C4", "left": 295, "top": 155},
                        {"name": "P", "left": 415, "top": 132}],
            "relations": [{"kind": "composition", "from": "C3", "to": "C1"},
                          {"kind": "aggregation", "from": "C4", "to": "C3", "name": "관리한다"},
                          {"kind": "association", "from": "C4", "to": "C2", "name": "places", "from_multiplicity": "0..1",
                           "via": [[675, 240]]}]}
    d = C.render(data)
    r = d.layout.relations[2]
    name = r.labels[0]
    middle = tuple((a + b) / 2 for a, b in zip(r.points[0], r.points[1]))
    assert name.segment == 0 and (name.x, name.y) == pytest.approx(middle)
    (diamond,) = owned(d, "C3->C1", Polygon)
    box = B.lines_box(name.x, name.y, name.lines)
    for pad, near in ((C.NAME_GAP, True), (C.LABEL_CLEAR, False)):
        assert any(G.hits(p, q, G.grow(box, pad)) for p, q in G.outline([diamond])) == near
    monkeypatch.setattr(B._Spots, "misses", lambda self, start: (0, 0))  # 견주지 않으면 옮긴 자리를 쓴다
    moved = C.render(data)
    slid = moved.layout.relations[2].labels[0]
    assert slid.segment == 0 and math.dist((slid.x, slid.y), middle) == pytest.approx(B.NAME_STEP)
    assert kinds_of(moved) == kinds_of(d) == ["line_through_box", "line_through_text"]


def test_name_with_no_free_spot_stays_in_the_middle_even_beside_a_spot_that_only_touches_lines(monkeypatch):
    # 가운데는 Up·Down이 막고, 그 옆 빈 곳(x 90~120, 260~300)은 세로선 U0→D0(x 105)·U1→D1(x 280)이 지난다. 선 위에는 빈 자리가
    # 없어 이름을 선 옆에 놓는다. 상자에는 안 걸리고 선에만 닿는 자리는 있지만 빈 자리가 아니라 옮기지 않는다 — 그런 자리는 선 여러
    # 개에 닿아 불합격이 늘 수 있다
    data = walled(120, 260, kind="dependency", name="has")
    for i, x in enumerate((105, 280)):
        data["classes"] += [{"name": f"U{i}", "left": x - 45, "top": -300}, {"name": f"D{i}", "left": x - 45, "top": 300}]
        data["relations"].append({"kind": "association", "from": f"U{i}", "to": f"D{i}", "navigable": "none"})
    d = C.render(data)
    label = d.layout.relations[0].labels[0]
    assert (label.x, label.y) in C.name_spots(((90, 24), (300, 24)), "has") and label.segment is None
    assert kinds_of(d) == ["text_on_box"]
    middle_only(monkeypatch)
    assert C.render(data).layout.relations[0].labels == d.layout.relations[0].labels


def test_name_with_no_free_spot_on_or_beside_the_line_stays_beside_its_middle():
    # A와 B 쪽 화살촉 사이를 다 막아 선 위에도 선 옆에도 빈 자리가 없다 — 그 이름만 선 옆 가운데 후보에 둔다
    d = C.render(walled(95, 285, kind="association", name="has"))
    (r,) = d.layout.relations
    (label,) = r.labels
    assert (label.x, label.y) in C.name_spots(r.points, "has") and label.segment is None
    assert [f.kind for f in K.check(d).failures] == ["text_on_box"]


def test_names_of_crossing_lines_sit_on_their_own_lines_away_from_the_crossing(monkeypatch):
    # A→B 의존(점선, y 24)의 "has"와 U→D 연관(세로선, x 195)의 "owns" — 두 선은 가운데끼리 (195, 24)에서 엇갈린다. 둘 다 선 위
    # 가운데 자리가 다른 선에 걸려 각자의 선 위에서 옮겨 앉는다. 다른 관계의 선과는 NAME_GAP 넘게 떨어진다: "has"는 세로선에서
    # 9.5px, "owns"는 점선에서 12.7px
    data = two_boxes(kind="dependency", name="has")
    data["classes"] += [{"name": "U", "left": 150, "top": -150}, {"name": "D", "left": 150, "top": 150}]
    data["relations"].append({"kind": "association", "from": "U", "to": "D", "name": "owns"})
    d = C.render(data)
    has, owns = (r.labels[0] for r in d.layout.relations)
    assert (has.x, has.y, has.segment) == (215, 24, 0) and (owns.x, owns.y, owns.segment) == (195, 44, 0)
    assert B.lines_box(has.x, has.y, has.lines)[0] - 195 == pytest.approx(9.5, abs=0.05)
    assert B.lines_box(owns.x, owns.y, owns.lines)[1] - 24 == pytest.approx(12.7, abs=0.05)
    assert K.check(d).passed
    middle_only(monkeypatch)  # 가운데에만 두면 선 옆 가운데 후보에 놓여 다른 선이 이름을 지나고 두 이름이 엇갈리는 곳에서 겹친다
    assert kinds_of(C.render(data)) == ["line_through_text", "line_through_text", "text_overlap"]


# 상자 둘 사이에 관계 넷이 포개진 그림 — 선 옆 배치에서 넓혀서 옮긴 이름이 뒤 글자를 밀어 좁은 조건의 배치로 돌아간다
STACKED = {"classes": [{"name": "C0", "left": -10, "top": 190}, {"name": "C1", "left": -30, "top": 80}],
           "relations": [{"kind": "aggregation", "from": "C1", "to": "C0", "name": "«use»", "to_multiplicity": "*"},
                         {"kind": "dependency", "from": "C1", "to": "C0", "name": "«use»"},
                         {"kind": "composition", "from": "C0", "to": "C1", "from_multiplicity": "0..*"},
                         {"kind": "composition", "from": "C0", "to": "C1", "name": "places", "from_multiplicity": "0..*"}]}
# 선 위에 얹으면 그림 전체가 더 걸려 선 옆 배치로 돌아가는 그림(#71 시제품이 무작위 클래스도에서 고른 입력)
BACK_BESIDE = {"classes": [{"name": "C0", "left": 120, "top": 30}, {"name": "C1", "left": 360, "top": 140},
                           {"name": "C2", "left": 60, "top": 290}, {"name": "P", "left": 285, "top": 94}],
               "relations": [{"kind": "realization", "from": "C1", "to": "C0", "name": "has", "via": [[355, 79]]},
                             {"kind": "generalization", "from": "C0", "to": "C1", "name": "reads from"},
                             {"kind": "association", "from": "C1", "to": "C0", "name": "관리한다",
                              "from_multiplicity": "*", "to_multiplicity": "0..*"}]}


def test_widened_moves_are_undone_when_the_whole_diagram_gets_more_faults(monkeypatch):
    # 상자 둘 사이에 관계 넷이 포개진 그림(선 옆 배치). 둘째 관계의 이름은 가운데가 선과 앞 이름에만 닿아(상자에는 안 걸려) 옮기는
    # 조건을 넓혀야 옮겨 가는데, 그 자리를 뒤 관계의 글자가 쓰고 있어 뒤 글자가 밀린다. 넓히기만 하면 그림 전체의 걸린 것이 (4, 0)으로
    # 좁은 조건의 (3, 0)보다 많으니 좁은 조건의 배치를 쓴다
    beside_only(monkeypatch)
    data = STACKED
    real = B._labels
    seen = {}

    def spy(spots, *args, wide, on):
        out = real(spots, *args, wide=wide, on=on)
        seen[wide] = spots.misses(0)
        return out

    def labels_of(drawing):
        return [r.labels for r in drawing.layout.relations]

    with monkeypatch.context() as m:
        m.setattr(B, "_labels", spy)
        d = C.render(data)
    assert seen == {True: (4, 0), False: (3, 0)}
    with monkeypatch.context() as m:
        m.setattr(B, "_labels", lambda spots, *args, wide, on: real(spots, *args, wide=False, on=on))
        narrow = C.render(data)
    with monkeypatch.context() as m:
        m.setattr(B, "_beside_layout", lambda *args: ([], (math.inf, math.inf), False))  # 견주지 않고 넓힌 쪽(첫 배치)을 쓴다
        wide = C.render(data)
    assert labels_of(d) == labels_of(narrow) != labels_of(wide)
    assert (len(K.check(wide).failures), len(K.check(d).failures)) == (5, 4)


def test_names_go_back_beside_their_lines_when_putting_them_on_lines_gets_more_faults(monkeypatch):
    # 선 위에 얹은 이름이 뒤 관계의 글자가 쓸 자리를 차지해 그림 전체의 걸린 것이 선 옆 배치보다 많으면, 그림 전체를 선 옆 배치로
    # 되돌린다(선 위 배치 (2, 1), 선 옆 배치 (1, 1))
    data = BACK_BESIDE
    real_labels, real_beside = B._labels, B._beside_layout
    seen = {}

    def spy_labels(spots, *args, wide, on):  # 여유 있는 빈 자리를 먼저 고르는 배치만 본다(처음 빈 자리 배치로도 다시 놓는다)
        out = real_labels(spots, *args, wide=wide, on=on)
        if on and spots.roomy:
            seen["on"] = spots.misses(0)
        return out

    def spy_beside(*args):
        out = real_beside(*args)
        if args[-1]:  # roomy
            seen["beside"] = out[1]
        return out

    with monkeypatch.context() as m:
        m.setattr(B, "_labels", spy_labels)
        m.setattr(B, "_beside_layout", spy_beside)
        d = C.render(data)
    assert seen == {"on": (2, 1), "beside": (1, 1)}
    assert all(lab.segment is None for r in d.layout.relations for lab in r.labels)
    monkeypatch.setattr(B, "_beside_layout", lambda *args: ([], (math.inf, math.inf), False))  # 되돌리지 않는다
    kept = C.render(data)
    assert any(lab.segment is not None for r in kept.layout.relations for lab in r.labels)
    assert len(K.check(kept).failures) > len(K.check(d).failures)


# 선이 Up을 지나는 두 선 위에 places·uses를 얹고, 그 사이를 비스듬히 지나는 선에 longer name을 얹는다
CROWDED = {"classes": [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 260, "top": 0},
                       {"name": "C", "left": 0, "top": 60}, {"name": "D", "left": 260, "top": 60},
                       {"name": "Up", "left": 126, "top": 30, "width": 30, "height": 59}],
           "relations": [{"kind": "association", "from": "A", "to": "B", "name": "places", "from_multiplicity": "1",
                          "to_multiplicity": "0..*"},
                         {"kind": "aggregation", "from": "C", "to": "D", "name": "uses", "from_multiplicity": "1",
                          "to_multiplicity": "1..*"},
                         {"kind": "association", "from": "A", "to": "D", "name": "longer name"}]}


def test_names_go_back_to_the_first_free_spots_when_roomy_spots_get_more_faults(monkeypatch):
    # places·uses를 여유 있는 빈 자리까지 더 옮기면 longer name이 선 위에 얹을 빈 자리를 잃어 그림 전체가 선 옆 배치로 바뀌고 불합격이
    # 2건에서 5건이 된다. 그래서 처음 빈 자리로 옮기는 배치(#82 전과 같다)로도 놓아 보고 걸린 것이 적은 그쪽을 쓴다(#82)
    d = C.render(CROWDED)
    assert kinds_of(d) == ["line_through_box", "line_through_box"]
    assert [r.labels[0].segment for r in d.layout.relations] == [0, 0, 0]
    real = B._label_layout
    monkeypatch.setattr(B, "_label_layout", lambda *args, roomy: real(*args, roomy=roomy)[:2] + (False,))  # 다시 놓지 않는다
    roomy = C.render(CROWDED)
    assert len(kinds_of(roomy)) == 5 and all(r.labels[0].segment is None for r in roomy.layout.relations)


def test_layouts_are_laid_out_again_only_when_they_can_do_better(monkeypatch):
    calls = []
    real = B._labels
    monkeypatch.setattr(B, "_labels", lambda spots, *args, wide, on: calls.append((on, wide, spots.roomy))
                        or real(spots, *args, wide=wide, on=on))
    # 선 위 배치에 걸린 것이 없으면 선 옆 배치로도, 처음 빈 자리로 옮기는 배치로도 다시 놓지 않는다
    d = C.render(walled(140, 250, kind="association", name="has", from_multiplicity="1"))
    assert calls == [(True, True, True)] and d.layout.relations[0].labels[0].segment == 0
    # 걸린 것이 있어도 선 위에 얹은 이름도 넓혀서 옮긴 이름도 없으면(이름이 상자에 막혀 선 옆 가운데 후보에 있다) 선 옆 배치가 이
    # 배치와 같으니 다시 놓지 않는다. 옮긴 이름이 없으니 처음 빈 자리로 옮기는 배치도 같다
    calls.clear()
    d = C.render(walled(95, 285, kind="association", name="has"))
    assert calls == [(True, True, True)] and d.layout.relations[0].labels[0].segment is None
    # 선 위에 얹은 이름이 있으면 선 옆 배치로도 놓는다. 선 옆 배치에 넓혀서 옮긴 이름이 없으면 좁은 조건으로 다시 놓지 않는다. 걸린
    # 것이 있고 여유 있는 빈 자리를 고르느라 앞선 빈 자리를 지나친 이름이 있으니, 처음 빈 자리로 옮기는 배치로도 같게 놓는다(#82)
    calls.clear()
    C.render(BACK_BESIDE)
    assert calls == [(True, True, True), (False, True, True), (True, True, False), (False, True, False)]
    # 선 위에 얹은 이름이 없어도 넓혀서 옮긴 이름이 있으면 선 옆 배치를 넓힌 조건·좁은 조건으로 놓는다. 앞선 빈 자리를 지나쳐 옮긴
    # 이름이 없으니 처음 빈 자리로 옮기는 배치로는 다시 놓지 않는다
    calls.clear()
    C.render(STACKED)
    assert calls == [(True, True, True), (False, True, True), (False, False, True)]


def test_label_faults_count_each_element_each_relation_line_and_each_label():
    # 글자 하나가 요소 둘, 끝을 품은 요소의 테두리 선 둘, 관계 r1의 선분 둘과 r2의 선분 하나, 앞서 놓은 글자 하나에 걸리면 걸린 것은
    # 요소 둘 + 테두리 하나 + 관계 둘 + 글자 하나 = 6이다(검사도 요소마다·관계마다·글자 쌍마다 하나씩 알린다)
    spots = B._Spots([((-30, -2), (30, -2)), ((-30, 2), (30, 2)), ((0, -30), (0, 30))], ["r1", "r1", "r2"])
    spots.labels.append((-5, -5, 5, 5))
    avoid = B.Obstacles((G.RectBorder((-20, -20, -5, 20)), G.RectBorder((5, -20, 20, 20))),
                        (((-40, -1), (40, -1)), ((-40, 1), (40, 1))), ("X", "Y"), ("H", "H"))
    best = spots._best(("abc",), [(0, 0)], avoid)
    assert (best.off, best.free, best.faults) == (False, False, 6)
    spots._keep(best)
    assert spots.misses(0) == (6, 1)


def test_label_faults_count_an_element_once_and_lines_through_one_place_once():
    # 끝을 품은 요소 H의 이름 칸과 테두리 선에 함께 걸리면 H 하나, 또 다른 품은 요소 K의 테두리 선에도 걸리면 둘이다. 같은 자리를
    # 지나는(포개진) 관계 둘의 선은 하나다(검사도 요소마다, 같은 자리의 선들은 한 항목으로 알린다)
    spots = B._Spots([((-30, 0), (30, 0)), ((-30, 0), (30, 0))], ["r1", "r2"])
    avoid = B.Obstacles((G.RectBorder((-20, -20, 20, -3)),), (((-40, 3), (40, 3)), ((-40, 4), (40, 4))), ("H",), ("H", "K"))
    assert spots._best(("abc",), [(0, 0)], avoid).faults == 2 + 1


def test_name_on_a_line_skips_its_segment_and_keeps_the_name_gap_only_from_other_relations():
    # 관계 r1의 구간 0(가로선 y 0)에 얹은 글자는 그 구간을 빼고 본다. 글자 상자 오른쪽 5px에 세로선이 있으면 — LABEL_CLEAR(3px)
    # 밖이라 걸린 것은 아니지만 — 다른 관계 r2의 선분이나 선 끝 모양 테두리(구간 번호 없음)면 NAME_GAP(8px) 안이라 빈 자리가 아니고,
    # 같은 관계 r1의 다른 구간이나 선 끝 모양이면 빈 자리다
    box = B.lines_box(0, 0, ("abc",))
    x = box[2] + 5
    for owner, path, free in (("r2", 1, False), ("r2", None, False), ("r1", 1, True), ("r1", None, True)):
        spots = B._Spots([((-60, 0), (60, 0)), ((x, -30), (x, 30))], ["r1", owner], [0, path])
        best = spots._best(("abc",), [(0, 0)], B.Obstacles(()), on=("r1", 0))
        assert (best.free, best.faults) == (free, 0), (owner, path)
    # 얹은 구간이 아닌 구간에 두면 그 구간이 글자를 지나 걸린다(검사와 같이 LABEL_CLEAR로 센다)
    spots = B._Spots([((-60, 0), (60, 0)), ((x, -30), (x, 30))], ["r1", "r1"], [0, 1])
    assert spots._best(("abc",), [(0, 0)], B.Obstacles(()), on=("r1", 1)).faults == 1


def test_name_too_wide_for_the_longest_segment_is_not_forced_into_its_middle():
    # 가장 긴 구간(가로 150px)보다 넓은 이름은 선 위 가운데 자리가 꺾인 곳(이웃 구간)에 닿아 빈 자리가 아니니 선을 따라 다음 구간(세로
    # 100px — 글자 높이만 들면 된다) 가운데에 얹는다. 다중도 견주기의 다시 놓기(slide 아님)는 빈 자리가 아니어도 가운데에 두지만,
    # 구간을 넘치는 가운데는 내지 않는다 — 넘친 흰 바탕이 꺾인 곳을 지운다
    lines = ("a_name_wider_than_the_horizontal_segment",)
    points = ((0, 0), (150, 0), (150, 100))
    assert B.lines_box(0, 0, lines)[2] > 75
    spots = B._Spots(list(zip(points, points[1:])), ["r", "r"], [0, 1])
    assert spots.pick_on_line(lines, points, B.Obstacles(()), "r", slide=False) is None
    assert spots.pick_on_line(lines, points, B.Obstacles(()), "r") == ((150, 50), 1, True)
    # 글자 상자는 들어도 LABEL_CLEAR만큼 넓힌 것이 들지 않으면(구간이 글자보다 4px 길다) 선 위 가운데 자리가 없다 — 흰 바탕
    # (BG_MARGIN)이 꺾인 곳에 닿는다
    width = B.lines_box(0, 0, ("abc",))[2] * 2
    snug = ((0, 0), (width + 4, 0), (width + 4, 10))
    spots = B._Spots(list(zip(snug, snug[1:])), ["r", "r"], [0, 1])
    assert spots.pick_on_line(("abc",), snug, B.Obstacles(()), "r", slide=False) is None


def test_on_spots_walk_out_from_the_middle_and_stay_on_their_segment():
    points = ((0, 0), (100, 0), (100, 30))  # 가로 100px 구간 다음 세로 30px 구간
    lines = ("uses",)
    b = B.lines_box(0, 0, lines)
    banded = list(B.on_spots(points, lines))
    assert [k for k, _, _ in banded] == [0, 1]  # 구간마다 (구간 번호, 띠, 묶음들)
    # 구간의 띠는 그 구간 묶음들의 글자 상자를 NAME_GAP만큼 넓힌 것을 다 덮는다
    assert all(span_in(G.grow(B.lines_box(x, y, lines), C.NAME_GAP), band)
               for _, band, rings in banded for ring in rings for x, y in ring)
    across, down = banded[0][2], banded[1][2]
    # 가로 구간: 가운데(50)에서 진행 방향 앞쪽·뒤쪽으로 5px씩 옮긴 두 자리씩, 선 위(y 0)에서 글자 상자가 구간 밖으로 나가기 전까지
    n = int((50 - max(-b[0], b[2])) // B.NAME_STEP)
    assert across == [[(50 + k * B.NAME_STEP, 0), (50 - k * B.NAME_STEP, 0)] for k in range(1, n + 1)]
    # 세로 구간: 가운데 한 자리 다음에 5px씩 옮긴 두 자리
    assert down[0] == [(100, 15)] and [len(r) for r in down] == [1] + [2] * int((15 - max(-b[1], b[3])) // B.NAME_STEP)
    assert all(0 <= y + b[1] and y + b[3] <= 30 and x == 100 for r in down for x, y in r)


def test_obstacle_keys_are_one_per_obstacle_or_none():
    # 열쇠가 모자라면 짝을 지을 때 열쇠 없는 피할 것이 빠져 글자가 그 위에 놓일 수 있으니 만들 때 막는다
    with pytest.raises(ValueError, match="element keys"):
        B.Obstacles((G.RectBorder((0, 0, 1, 1)), G.RectBorder((2, 2, 3, 3))), (), ("A",))
    assert len(B.Obstacles((G.RectBorder((0, 0, 1, 1)), G.RectBorder((2, 2, 3, 3)))).keyed[0]) == 2


def span_in(inner, outer):
    return outer[0] <= inner[0] and outer[1] <= inner[1] and inner[2] <= outer[2] and inner[3] <= outer[3]


def test_slide_spots_walk_out_from_the_middle_and_stay_beside_their_segment():
    points = ((0, 0), (100, 0), (100, 30))  # 가로 100px 구간 다음 세로 30px 구간
    lines = ("uses",)
    b = B.lines_box(0, 0, lines)
    banded = list(B.slide_spots(points, lines))
    assert len(banded) == 2  # 구간마다 (띠, 묶음들)
    rings = [ring for _, rings in banded for ring in rings]
    # 구간의 띠는 그 구간 묶음들의 흰 바탕을 다 덮는다
    assert all(span_in(G.grow(B.lines_box(x, y, lines), C.LABEL_CLEAR), band)
               for band, rings in banded for ring in rings for x, y in ring)
    n = int((50 - max(-b[0], b[2])) // B.NAME_STEP)  # 가로 구간에서 글자 상자가 구간 안에 드는 묶음 수
    across, down = rings[:n], rings[n:]
    # 가로 구간: 가운데(50)에서 앞쪽·뒤쪽으로 5px씩 옮긴 네 자리씩, 글자 상자가 구간(x 0~100) 밖으로 나가기 전까지
    assert [sorted({x for x, _ in r}) for r in across] == [[50 - k * B.NAME_STEP, 50 + k * B.NAME_STEP] for k in range(1, n + 1)]
    assert all(len(r) == 4 for r in across) and all(0 <= x + b[0] and x + b[2] <= 100 for r in across for x, _ in r)
    # 세로 구간: 가운데 두 자리 다음에 5px씩 옮긴 네 자리, 글자 상자가 구간(y 0~30) 안이다
    assert [len(r) for r in down] == [2] + [4] * int((15 - max(-b[1], b[3])) // B.NAME_STEP)
    assert {y for _, y in down[0]} == {15} and len(down) > 1
    assert all(0 <= y + b[1] and y + b[3] <= 30 for r in down for _, y in r)


def test_multiplicities_avoid_boxes():
    data = two_boxes(kind="association", from_multiplicity="1", to_multiplicity="0..*")
    d = C.render(data)
    rects = [p.rect for p in d.layout.boxes]
    labels = {t.text: t for t in owned(d, "A->B", Text)}
    assert set(labels) == {"1", "0..*"} and all(t.bg for t in labels.values())
    for t in labels.values():
        assert all(G.gap(t.box, r) >= C.MULT_ENOUGH for r in rects)
        assert math.dist((t.x, t.y), START if t.text == "1" else END) <= max(C.MULT_DISTANCES)

    blocked = copy.deepcopy(data)
    blocked["classes"].append({"name": "Above", "left": 95, "top": -34})  # 아래 변이 y=14 — 선(y=24) 바로 위를 막는다
    d2 = C.render(blocked)
    one = next(t for t in owned(d2, "A->B", Text) if t.text == "1")
    assert one.y > 24
    assert all(G.gap(one.box, p.rect) > 0 for p in d2.layout.boxes)
    assert labels["1"].y < 24


def test_multiplicities_keep_off_lines_and_each_other():
    d = C.render({"classes": [{"name": "A", "left": 0, "top": 0, "width": 100, "height": 60},
                              {"name": "B", "left": 0, "top": 200, "width": 100, "height": 60},
                              {"name": "C", "left": 200, "top": 200, "width": 100, "height": 60}],
                  "relations": [{"kind": "association", "from": "A", "to": "B", "name": "owns",
                                 "from_multiplicity": "0..*", "to_multiplicity": "1..*"},
                                {"kind": "association", "from": "A", "to": "C",
                                 "from_multiplicity": "0..*", "to_multiplicity": "1"}]})
    name = d.layout.relations[0].labels[0]
    assert name.segment == 0 and K.check(d).passed  # 이름은 그 관계의 선 위에 얹는다
    labels = [t for t in d.canvas.records if isinstance(t, Text) and t.bg]  # 다중도는 선 옆에 흰 바탕을 깔고 쓴다
    assert len(labels) == 4
    for i, t in enumerate(labels):
        wide = G.grow(t.box, C.LABEL_CLEAR)
        assert not touches_a_line(d, t.box), t.text
        assert all(G.gap(wide, p.rect) >= 0 for p in d.layout.boxes), t.text
        assert all(G.gap(wide, u.box) >= 0 for u in labels[:i]), t.text
        assert G.gap(wide, B.lines_box(name.x, name.y, name.lines)) >= 0, t.text


def test_labels_keep_off_end_shapes_of_other_relations():
    d = C.render({"classes": [{"name": "A", "left": 0, "top": 0, "width": 100, "height": 60},
                              {"name": "B", "left": 0, "top": 200, "width": 100, "height": 60},
                              {"name": "C", "left": 150, "top": 130, "width": 100, "height": 40}],
                  "relations": [{"kind": "generalization", "from": "C", "to": "B"},
                                {"kind": "association", "from": "A", "to": "B", "to_multiplicity": "1..*"}]})
    (label,) = [t for t in d.canvas.records if isinstance(t, Text) and t.bg]
    assert not touches_a_line(d, label.box)

    triangle = Polygon(((60, 40), (80, 30), (80, 50)))
    spots = B._Spots(G.outline([triangle]))
    first = (70, 40)  # 삼각형 위 — 선분만 보면 닿는 데가 없다
    assert spots.pick(("1",), [first, (0, 0)], B.Obstacles((G.RectBorder((-500, -500, -400, -400)),))) == (0, 0)


def test_generalization_tree_may_share_one_trunk():
    d = C.render({"classes": [{"name": "P", "left": 200, "top": 0}, {"name": "X", "left": 100, "top": 200},
                              {"name": "Y", "left": 300, "top": 200}],
                  "relations": [{"kind": "generalization", "from": "X", "to": "P", "via": [[145, 150], [245, 150]]},
                                {"kind": "generalization", "from": "Y", "to": "P", "via": [[345, 150], [245, 150]]}]})
    assert [r.points[-2:] for r in d.layout.relations] == [((245, 150), (245, 48))] * 2


def test_lines_drawn_over_each_other_are_left_to_the_check():
    """포개진 선(같은 두 상자를 꺾는 점 없이 잇는 두 관계, 왔던 길을 되짚는 선)은 그릴 수는 있으므로 입력 오류로 막지
    않는다. 상속 트리의 공유 줄기처럼 정상인 포개짐과 가르는 것은 그림 검사의 몫이다."""
    data = two_boxes(kind="association")
    data["relations"].append({"kind": "dependency", "from": "B", "to": "A"})
    assert len(C.render(data).layout.relations) == 2
    assert C.render(two_boxes(kind="association", via=[[200, 24], [150, 24]])).layout.relations[0].points == (
        (90, 24), (200, 24), (150, 24), (300, 24))


def test_lines_that_only_meet_or_run_straight_through_a_bend_are_fine():
    data = two_boxes(kind="association", via=[[200, 24]])
    data["relations"].append({"kind": "dependency", "from": "A", "to": "B", "via": [[195, 120]]})
    data["relations"].append({"kind": "dependency", "from": "B", "to": "A", "via": [[195, -80]]})
    assert len(C.render(data).layout.relations) == 3


def test_names_that_point_to_boxes_ignore_surrounding_spaces():
    d = C.render({"classes": [{"name": " A ", "left": 0, "top": 0}, {"name": "B", "left": 300, "top": 0}],
                  "relations": [{"kind": "association", "from": "A", "to": "B  "}]})
    assert [p.key for p in d.layout.boxes] == ["A", "B"] and d.layout.relations[0].owner == "A->B"


def test_relation_owners_are_unique():
    d = C.render({"classes": [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 300, "top": 0},
                              {"name": "A->B", "left": 0, "top": 200}],
                  "relations": [{"kind": "association", "from": "A", "to": "B"},
                                {"kind": "dependency", "from": "A", "to": "B", "via": [[195, 120]]}]})
    assert [r.owner for r in d.layout.relations] == ["A->B#2", "A->B#3"]
    assert owned(d, "A->B", Rect)
    assert all(200 <= y <= 248 for r in owned(d, "A->B", Line) for _, y in r.points)  # 그 이름의 상자 구획선뿐


def test_png_is_drawn_from_the_records(tmp_path):
    d = C.render(two_boxes(kind="composition", name="has", from_multiplicity="1", to_multiplicity="*"))
    size = d.canvas.save(tmp_path / "out.png")
    img = Image.open(tmp_path / "out.png")
    assert img.size == size and img.format == "PNG"
    assert img.convert("L").getextrema()[0] < 50


def test_names_are_matched_after_nfc():
    nfd = "가"  # "가"를 풀어 쓴 것
    d = C.render({"classes": [{"name": nfd, "left": 0, "top": 0}, {"name": "B", "left": 300, "top": 0}],
                  "relations": [{"kind": "association", "from": "가", "to": "B"}]})
    assert d.layout.boxes[0].key == "가"
    assert d.layout.relations[0].owner == "가->B"


def mutate(change):
    data = {"classes": [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 300, "top": 0}], "relations": []}
    change(data)
    return data


def rel(**r):
    return lambda d: d["relations"].append({"kind": "association", "from": "A", "to": "B", **r})


def cls0(**fields):
    return lambda d: d["classes"][0].update(fields)


@pytest.mark.parametrize("change, expected", [
    (rel(to="Custmer"), "relations[0].to: no box has the name 'Custmer' (existing boxes: 'A', 'B')"),
    (lambda d: d["classes"][0].pop("left"), "classes[0]: missing field 'left'"),
    (lambda d: d["classes"][1].pop("top"), "classes[1]: missing field 'top'"),
    (lambda d: d["classes"][0].pop("name"), "classes[0]: missing field 'name'"),
    (cls0(x=1), "classes[0].x: unknown field. Allowed fields: name, kind,"),
    (cls0(kind="struct"), "classes[0].kind: must be one of 'class' · 'abstract' · 'interface' · 'enum'"),
    (cls0(left="10"), "classes[0].left: must be a number (got '10')"),
    (cls0(top=True), "classes[0].top: must be a number"),
    (cls0(left=float("nan")), "classes[0].left: must be a number"),
    (cls0(left=1e9), "classes[0].left: must be between -1000000 and 1000000"),
    (cls0(width=-5), "classes[0].width: must be between 0 and 1000000"),
    (cls0(name="B"), "classes[1].name: same name as classes[0]"),
    (cls0(name="  "), "classes[0].name: is empty"),
    (cls0(name=3), "classes[0].name: must be a string"),
    (cls0(name="A😀"), "classes[0].name: the bundled fonts have no glyph for"),
    (cls0(attributes=["-a\n-b"]), "classes[0].attributes[0]: control or format characters and line breaks"),
    (cls0(attributes="-a"), "classes[0].attributes: must be a list"),
    (cls0(attributes=[{"type": "int"}]), "classes[0].attributes[0]: missing field 'name'"),
    (cls0(attributes=[{"name": "a", "params": []}]), "classes[0].attributes[0].params: unknown field"),
    (cls0(attributes=[{"name": "a", "default": None}]), "classes[0].attributes[0].default: must be a string, a number, true or false"),
    (cls0(attributes=[{"name": "a", "default": float("nan")}]), "classes[0].attributes[0].default: must be a finite number"),
    (cls0(attributes=[{"name": "a", "default": ""}]), "classes[0].attributes[0].default: is empty"),
    (cls0(attributes=[{"name": "a", "type": 3}]), "classes[0].attributes[0].type: must be a string"),
    (cls0(operations=[{"name": "go", "static": "yes"}]), "classes[0].operations[0].static: must be true or false"),
    (cls0(operations=[{"name": "go", "visibility": "public"}]), "classes[0].operations[0].visibility: must be one of '+' · '-'"),
    (cls0(operations=[{"name": "go", "params": "a, b"}]), "classes[0].operations[0].params: must be a list"),
    (cls0(operations=[{"name": "go", "params": [1]}]), "classes[0].operations[0].params[0]: must be a string"),
    (cls0(literals=["X"]), "classes[0].literals: literals are only for a box whose kind is 'enum' (this box is 'class')"),
    (cls0(stereotype="«entity»"), "classes[0].stereotype: write the name only, without «»"),
    (cls0(stereotype="<<entity>>"), "classes[0].stereotype: write the name only, without «»"),
    (rel(kind="inheritance"), "relations[0].kind: must be one of 'association' · 'aggregation'"),
    (lambda d: d["relations"].append({"from": "A", "to": "B"}), "relations[0]: missing field 'kind'"),
    (rel(kind="generalization", to_multiplicity="1"), "relations[0].to_multiplicity: multiplicity is only for association, aggregation or composition"),
    (rel(kind="dependency", navigable="to"), "relations[0].navigable: navigable is only for association, aggregation or composition"),
    (rel(kind="composition", navigable="both"), "relations[0].navigable: an aggregation or composition cannot have an arrowhead on its from end, which has the diamond"),
    (rel(navigable="forward"), "relations[0].navigable: must be one of 'to' · 'from' · 'both' · 'none'"),
    (rel(to="A"), "relations[0]: a relation whose from and to are the same needs at least two bend points (via)"),
    (rel(to="A", via=[[200, 24]]), "relations[0]: a relation whose from and to are the same needs at least two bend points (via)"),
    (cls0(left=10 ** 400), "classes[0].left: must be between -1000000 and 1000000 (got 1000"),
    (cls0(left=float("inf")), "classes[0].left: must be between -1000000 and 1000000 (got inf)"),
    (cls0(left=10 ** 5000), "classes[0].left: must be between -1000000 and 1000000 (got (a very large integer))"),
    (cls0(attributes=[{"name": "a", "default": 10 ** 5000}]), "classes[0].attributes[0].default: the number is too large"),
    (rel(via=[[1]]), "relations[0].via[0]: must be [x, y]"),
    (rel(via=[[1, "2"]]), "relations[0].via[0][1]: must be a number"),
    (rel(via=[[150, 100], [150, 100]]), "relations[0].via[1]: same as the previous bend point (150.0, 100.0)"),
    (rel(name=""), "relations[0].name: is empty"),
    (lambda d: d.update(relations={}), "relations: must be a list"),
    (lambda d: d.update(classes=[]), "classes: needs at least one box"),
    (lambda d: d.pop("classes"), "input: missing field 'classes'"),
    (lambda d: d.update(title="x"), "title: unknown field"),
    (rel(stereotype="<<use>>"), "relations[0].stereotype: unknown field"),
])
def test_wrong_input_says_where_and_what(change, expected):
    with pytest.raises(C.InputError) as e:
        C.render(mutate(change))
    assert any(p.startswith(expected) for p in e.value.problems), e.value.problems


def test_field_the_class_tool_does_not_take_is_told_once():
    with pytest.raises(C.InputError) as e:
        C.parse(mutate(rel(stereotype="<<use>>")))
    assert len(e.value.problems) == 1 and "unknown field" in e.value.problems[0]


def test_wrong_kind_still_reports_problems_in_members():
    # kind가 틀려도 속성·연산의 문제를 함께 알린다(열거 값은 kind를 알아야 가리므로 보지 않는다)
    with pytest.raises(C.InputError) as e:
        C.parse({"classes": [{"name": "A", "kind": "klass", "left": 0, "top": 0, "attributes": [{"nam": "x"}],
                              "literals": ["X"]}]})
    assert [p.split(":")[0] for p in e.value.problems] == ["classes[0].kind", "classes[0].attributes[0].nam",
                                                           "classes[0].attributes[0]"]


@pytest.mark.parametrize("box", [{"name": "A", "top": 0}, {"name": "A", "left": 0, "top": 0, "x": 1}])
def test_box_missing_or_unknown_field_is_not_built(box):
    reader = B._Reader(C.SPEC)
    key, _, element = reader.element(box, "classes[0]")
    assert (key, element) == ("A", None) and len(reader.problems) == 1


def test_wrong_input_that_is_not_an_object():
    with pytest.raises(C.InputError, match="^input: must be an object"):
        C.parse([1, 2])


def test_all_problems_are_reported_at_once():
    data = mutate(lambda d: (d["classes"][0].pop("left"), d["classes"][1].update(kind="x"),
                             d["relations"].append({"kind": "association", "from": "A", "to": "Z"})))
    with pytest.raises(C.InputError) as e:
        C.parse(data)
    assert [p.split(":")[0] for p in e.value.problems] == ["classes[0]", "classes[1].kind", "relations[0].to"]
    assert isinstance(e.value, ValueError) and str(e.value) == "\n".join(e.value.problems)


def test_missing_box_is_reported_even_when_the_relation_has_other_problems():
    data = mutate(rel(kind="bogus", **{"from": "X"}, navigable="sideways"))
    with pytest.raises(C.InputError) as e:
        C.parse(data)
    assert [p.split(":")[0] for p in e.value.problems] == ["relations[0].kind", "relations[0].from"]


@pytest.mark.parametrize("change, expected", [
    (rel(via=[[10, 10]]), "relations[0].via[0]: bend point (10.0, 10.0) is inside the from box 'A' (0, 0, 90×48) or on its side"),
    (rel(via=[[150, 100], [300, 24]]), "relations[0].via[1]: bend point (300.0, 24.0) is inside the to box 'B'"),
    (lambda d: d["classes"][1].update(left=20, top=10) or rel()(d),
     "relations[0]: boxes 'A' and 'B' overlap or touch, leaving no room for a line between them"),
    (lambda d: d["classes"][1].update(left=90) or rel(navigable="none")(d), "relations[0]: boxes 'A' and 'B' overlap or touch"),
    (lambda d: d["classes"][1].update(left=60) or rel()(d), "relations[0]: boxes 'A' and 'B' overlap or touch"),
    (lambda d: d["classes"][1].update(left=110) or rel(kind="composition")(d),
     "relations[0]: line length 20 is shorter than the end shapes at both ends (18+10)"),
    (rel(kind="composition", navigable="none", via=[[95, 24], [195, 200]]),
     "relations[0]: the end segment at the from end, length 5, is shorter than the end shape (18) — move the first bend point"),
    (rel(kind="generalization", via=[[195, 200], [345, 60]]),
     "relations[0]: the end segment at the to end, length 12, is shorter than the end shape (18) — move the last bend point"),
    (lambda d: d["classes"][0].update(left=-999_000) or rel(kind="dependency")(d), "relations[0]: line length 999210 exceeds 200000"),
    (rel(to="A", via=[[200, 24], [300, 24]]), "relations[0]: both ends of the line are the same point (90.0, 24.0)"),
    (rel(via=[[-50, 24]]), "relations[0]: the line passes through the from box 'A' (0, 0, 90×48)"),
    (rel(via=[[320, 24], [345, -60]]), "relations[0]: the line passes through the to box 'B' (300, 0, 90×48)"),
    (rel(to="A", via=[[120, 24], [-30, 24]]), "relations[0]: the line passes through the from box 'A'"),
])
def test_layout_refuses_lines_it_cannot_draw(change, expected):
    diagram = C.parse(mutate(change))
    with pytest.raises(C.InputError) as e:
        C.layout(diagram)
    assert any(p.startswith(expected) for p in e.value.problems), e.value.problems
