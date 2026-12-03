"""상태도와 상태도·액티비티도가 함께 쓰는 모양(시작·끝 점, 둥근 모서리 상자, 마름모): 복합 상태의 이름 칸, 전이, 그린 기록."""
import math

import pytest

from cysuml import boxcheck as K
from cysuml import boxdiagram as B
from cysuml import geom as G
from cysuml import guide
from cysuml import statediagram as S
from cysuml.canvas import Ellipse, Line, Polygon, Text
from cysuml.flowshapes import DIAMOND_SIZE, FINAL, FINAL_CORE, START, STATE_RADIUS, STATE_ROW_LEFT, rounded
from cysuml.parsing import InputError


def middle_only(monkeypatch):
    """선을 따라 더 볼 자리(선 옆 slide_spots·선 위 on_spots)를 없애 이름 글자를 가운데에만 둔다 — 선 위 가운데 자리가 빈
    자리면 거기, 아니면 선 옆 가운데 후보다."""
    monkeypatch.setattr(B, "slide_spots", lambda points, lines: iter(()))
    monkeypatch.setattr(B, "on_spots", lambda points, lines: iter(()))


def beside_only(monkeypatch):
    """이름을 선 위에 얹지 않고 모두 선 옆에 놓는다(선 옆 배치와 같다)."""
    monkeypatch.setattr(B._Spots, "pick_on_line", lambda self, *args, **kwargs: None)


def el(kind, name=None, left=0, top=0, **more):
    return {"kind": kind, "left": left, "top": top, **more, **({} if name is None else {"name": name})}


def tr(source, target, **more):
    return {"from": source, "to": target, **more}


def draw(elements, relations=()):
    return S.render({"elements": list(elements), "relations": list(relations)})


def report(elements, relations=()):
    return K.check(draw(elements, relations))


def kinds(r):
    return [f.kind for f in r.failures]


def owned(drawing, owner, typ=object):
    return [r for r in drawing.canvas.records if r.owner == owner and isinstance(r, typ)]


def placed(drawing, key):
    (p,) = [p for p in drawing.layout.boxes if p.key == key]
    return p


# ---------------------------------------------------------------- 합격하는 상태도


FULL = [
    el("initial", id="start", left=0, top=90),
    el("state", "대기", left=60, top=80),
    el("state", "처리 중", left=300, top=0, actions=["entry / 잠금", "do / 감시"]),
    el("initial", id="in-start", left=320, top=110, **{"in": "처리 중"}),
    el("state", "검증", left=380, top=100, **{"in": "처리 중"}),
    el("state", "저장", left=380, top=200, **{"in": "처리 중"}),
    el("choice", id="ok?", left=620, top=205),
    el("state", "완료", left=700, top=200),
    el("final", id="end", left=733, top=320),
]
FULL_TRANSITIONS = [
    tr("start", "대기"),
    tr("대기", "처리 중", name="요청 [권한 있음] / 기록"),
    tr("in-start", "검증"),
    tr("검증", "저장", name="[통과]"),
    tr("저장", "ok?"),
    tr("ok?", "완료", name="[성공]"),
    tr("ok?", "대기", name="[실패]", via=[[635, 300], [105, 300]]),
    tr("완료", "완료", name="tick", via=[[745, 170], [815, 170], [815, 220]]),  # 오른쪽 위 모서리를 도는 자기 전이
    tr("완료", "end"),
]


def test_state_diagram_with_every_part_passes():
    # 시작·상태 넷 넘게·끝, 조건 있는 전이, 자기 전이, 복합 상태, entry/·do/ 칸, 선택 마름모
    r = report(FULL, FULL_TRANSITIONS)
    assert r.passed, r.summary()


def test_names_sit_on_their_lines_but_a_self_transition_keeps_its_name_beside_the_loop():
    # 전이 이름은 그 전이의 선 위에 얹는다. 같은 상태로 돌아오는 고리 선의 이름은 얹으면 짧은 구간으로 이뤄진 고리 모양을 가리니
    # 선 옆에 둔다. 짧은 선에 긴 글자(대기→처리 중, ok?→완료)는 얹으면 흰 바탕과 화살촉 사이에 선이 LINE_SHOW만큼 보이지 않아 선
    # 옆에 둔다
    d = draw(FULL, FULL_TRANSITIONS)
    names = {r.owner: r.labels[0] for r in d.layout.relations if r.labels}
    assert [names.pop(k).segment for k in ("완료->완료", "대기->처리 중", "ok?->완료")] == [None] * 3
    assert names and all(lab.segment is not None for lab in names.values())


def test_relation_without_kind_is_a_transition_and_its_text_is_written_as_given():
    d = draw(FULL, FULL_TRANSITIONS)
    assert {p.relation.kind for p in d.layout.relations} == {"transition"}
    texts = [t.text for t in owned(d, "대기->처리 중", Text)]
    assert texts == ["요청 [권한 있음] / 기록"]  # 도구가 대괄호를 씌우거나 빗금을 고치지 않는다
    assert [t.text for t in owned(d, "ok?->완료", Text)] == ["[성공]"]


def test_transition_kind_may_be_given_and_takes_a_stereotype_and_two_line_text():
    d = draw([el("state", "A"), el("state", "B", left=0, top=160)],
             [tr("A", "B", kind="transition", stereotype="timer", name=["after(5s)", "/ 다시 묻기"])])
    assert [t.text for t in owned(d, "A->B", Text)] == ["«timer»", "after(5s)", "/ 다시 묻기"]
    assert K.check(d).passed


# ---------------------------------------------------------------- 불합격


COMPOSITE = [el("state", "처리 중", left=0, top=0, actions=["entry / 잠금", "exit / 풀기"]),
             el("state", "검증", left=20, top=105, **{"in": "처리 중"})]


def test_line_through_the_actions_of_a_composite_state_fails():
    # 안의 상태에서 위쪽 밖 상태로 가는 전이가 이름·동작 칸을 지난다
    elements = COMPOSITE + [el("state", "밖", left=20, top=-150)]
    r = report(elements, [tr("검증", "밖")])
    assert kinds(r) == ["line_through_name"] and r.failures[0].elements == ("검증->밖", "처리 중")
    # 오른쪽 테두리로 건너면 합격한다
    assert report(elements, [tr("검증", "밖", via=[[160, 125], [160, -130]])]).passed


def test_transition_text_on_the_actions_of_a_composite_state_fails(monkeypatch):
    # 칸 바로 아래 두 상태를 잇는 전이의 세 줄 글자는 선 위에 얹으면 들어맞아 합격한다. 선 옆에 놓으면 위로는 동작 칸에, 아래로는
    # 복합 상태 아래 테두리에 걸린다
    elements = COMPOSITE + [el("state", "저장", left=200, top=105, **{"in": "처리 중"})]
    scene = (elements, [tr("검증", "저장", name=["검증이", "끝나면", "저장한다"])])
    assert report(*scene).passed
    beside_only(monkeypatch)
    r = report(*scene)
    assert kinds(r) == ["text_on_box"]
    assert "overlaps the name area of the element that holds its end" in r.failures[0].problem and r.failures[0].elements == ("검증->저장", "처리 중")


def test_line_through_another_state_and_through_a_transition_text_fail(monkeypatch):
    elements = [el("state", "A", left=0, top=0), el("state", "B", left=0, top=120), el("state", "C", left=0, top=240)]
    r = report(elements, [tr("A", "C")])
    assert kinds(r) == ["line_through_box"] and r.failures[0].elements == ("A->C", "B")
    # 다른 전이가 글자 자리를 지난다: A→B 선 가운데(선 위 가운데 자리와 선 양옆)를 왼쪽에서 오는 X→Y 선이 가로지른다. 글자는 A→B
    # 선 위에 얹은 채 옆 빈 곳으로 옮겨 합격하고, 가운데에만 두면(옮길 자리가 없을 때) 선 옆 가운데 후보에 놓여 X→Y 선이 글자를
    # 지나 불합격이다
    scene = ([el("state", "A", left=0, top=0), el("state", "B", left=0, top=160),
              el("state", "X", left=-200, top=80), el("state", "Y", left=200, top=80)],
             [tr("A", "B", name="아주 긴 전이 글자"), tr("X", "Y")])
    assert report(*scene).passed
    middle_only(monkeypatch)
    r = report(*scene)
    assert kinds(r) == ["line_through_text"] and r.failures[0].elements == ("X->Y", "A->B")


# ---------------------------------------------------------------- 모양과 크기


def test_state_is_a_rounded_polygon_that_is_both_drawn_and_checked():
    d = draw([el("state", "대기", left=10, top=20)])
    p = placed(d, "대기")
    (poly,) = owned(d, "대기", Polygon)
    assert poly.points == rounded(p.rect, STATE_RADIUS) == p.border.points
    assert p.border.bounds == p.rect and p.parts == (p.border,)
    # 모서리 호는 꼭짓점이 반지름 안쪽 원 위에 있다
    l, t = p.rect[:2]
    corner = [pt for pt in poly.points if pt[0] < l + STATE_RADIUS and pt[1] < t + STATE_RADIUS]
    assert corner and all(math.dist(pt, (l + STATE_RADIUS, t + STATE_RADIUS)) == pytest.approx(STATE_RADIUS) for pt in corner)


def test_rounded_corners_meet_the_straight_edges_exactly():
    pts = rounded((0.1, 0.2, 100.3, 40.4), 10)
    edges = list(zip(pts, pts[1:] + pts[:1]))
    straight = [(a, b) for a, b in edges if a[0] == b[0] or a[1] == b[1]]
    assert len(straight) == 4 and len(pts) == 4 * 7  # 호마다 7점, 곧은 변 넷
    assert G.PolygonBorder(pts).points == pts  # 겹치거나 한 줄 위의 꼭짓점이 없다


def test_line_into_a_rounded_corner_ends_on_the_arc():
    # A(0, 0, 90×40) 가운데 (45, 20)에서 (−42, −17) 쪽으로 가는 선은 왼쪽 위 모서리 호로 나간다
    d = draw([el("state", "A", left=0, top=0), el("state", "B", left=-252, top=-102)], [tr("A", "B")])
    end = d.layout.relations[0].points[0]
    assert end[0] < STATE_RADIUS and end[1] < STATE_RADIUS
    assert math.dist(end, (STATE_RADIUS, STATE_RADIUS)) == pytest.approx(STATE_RADIUS, abs=0.5)


def test_state_name_zone_covers_the_name_and_the_actions():
    plain, two, acts = draw([el("state", "A"), el("state", ["두 줄", "이름"], id="B", left=200),
                             el("state", "C", left=400, actions=["entry / 하나", "do / 둘"])]).layout.boxes
    assert plain.zones[0].rect == (0, 0, plain.rect[2], 40) and plain.height == 40
    assert two.zones[0].rect[3] == 55 and two.height == 55
    assert acts.zones[0].rect[3] == 40 + 10 + 2 * 15 and acts.height == 80
    assert not any(z.outside for p in (plain, two, acts) for z in p.zones)


def test_children_go_under_the_name_zone_as_the_description_says():
    # 이름 한 줄·동작 없는 복합 상태 안의 요소는 top + 60부터 둔다
    assert "from top + 60 for a state with a one-line name and no actions" in S.ARGS["elements"]
    outer = el("state", "밖", left=0, top=0)
    assert report([outer, el("state", "안", left=20, top=60, **{"in": "밖"})]).passed
    assert kinds(report([outer, el("state", "안", left=20, top=59, **{"in": "밖"})])) == ["inner_off_area"]


def test_only_the_actions_get_a_line_above_them():
    # 이름과 동작 칸 사이에만 선을 긋는다. 이름 칸 아래(복합 상태의 안)에는 긋지 않으므로 height를 준 단순 상태도 빈 복합 상태처럼
    # 보이지 않는다
    d = draw([el("state", "단순"), el("state", "동작", left=200, actions=["do / 일"]),
              el("state", "복합", left=0, top=200), el("state", "안", left=20, top=260, **{"in": "복합"}),
              el("state", "높이", left=400, height=80), el("state", "낮게", left=600, height=43)])
    act = placed(d, "동작")
    (line,) = owned(d, "동작", Line)
    assert line.points == ((act.rect[0], 40), (act.rect[2], 40))
    (row,) = [t for t in owned(d, "동작", Text) if t.text == "do / 일"]
    assert row.x == act.rect[0] + STATE_ROW_LEFT
    for key in ("단순", "복합", "높이", "낮게"):
        assert owned(d, key, Line) == [], key
    (name,) = owned(d, "높이", Text)
    assert name.y == 20  # 이름은 늘 위쪽 이름 띠 가운데


def test_start_final_and_choice_are_drawn_as_their_shapes():
    d = draw([el("initial", id="s"), el("final", id="f", left=100), el("choice", id="c", left=200)])
    (dot,) = owned(d, "s", Ellipse)
    assert (dot.width, dot.height, dot.fill) == (START, START, "black")
    outer, core = owned(d, "f", Ellipse)
    assert (outer.width, outer.fill) == (FINAL, "white") and (core.width, core.fill) == (FINAL_CORE, "black")
    assert (core.left + core.width / 2, core.top + core.height / 2) == (outer.left + FINAL / 2, outer.top + FINAL / 2)
    c = placed(d, "c")
    (poly,) = owned(d, "c", Polygon)
    assert c.rect == (200, 0, 200 + DIAMOND_SIZE, DIAMOND_SIZE) and poly.points == c.border.points
    assert len(poly.points) == 4 and all(isinstance(p.border, G.EllipseBorder) for p in (placed(d, "s"), placed(d, "f")))


def test_lines_end_on_the_real_circle_and_diamond():
    d = draw([el("initial", id="s"), el("choice", id="c", left=100, top=100)], [tr("s", "c")])
    start, end = d.layout.relations[0].points
    assert math.dist(start, (10, 10)) == pytest.approx(START / 2, abs=0.01)
    assert abs(end[0] - 115) + abs(end[1] - 115) == pytest.approx(DIAMOND_SIZE / 2)  # 마름모 변 위


def test_two_diamonds_whose_boxes_overlap_but_not_their_shapes_pass():
    # 두 마름모를 비스듬히 놓으면 둘레 사각형은 겹쳐도 마름모끼리는 떨어져 있다
    assert report([el("choice", id="a"), el("choice", id="b", left=24, top=24)]).passed


# ---------------------------------------------------------------- 입력


@pytest.mark.parametrize("elements, relations, expected", [
    ([el("initial", "시작")], [], "elements[0].name: unknown field"),
    ([el("initial")], [], "elements[0]: missing field 'id' — relations and in refer to an element without a name"),
    ([el("choice", id="c", actions=["x"])], [], "elements[0].actions: unknown field"),
    ([el("state", "A", stereotype="x")], [], "elements[0].stereotype: unknown field"),
    ([el("final", id="f", width=40)], [], "elements[0].width: unknown field"),
    ([el("action", "A")], [], "elements[0].kind: must be one of 'initial' · 'final' · 'state' · 'choice'"),
    ([el("state", "A"), el("state", "B", left=200)], [tr("A", "B", kind="flow")], "relations[0].kind: must be one of 'transition'"),
    ([el("state", "A"), el("state", "B", left=200)], [tr("A", "B", navigable="to")], "relations[0].navigable: unknown field"),
    ([el("state", "A"), el("state", "B", left=200)], [tr("A", "B", to_multiplicity="1")],
     "relations[0].to_multiplicity: unknown field"),
    ([el("state", "A", actions="entry / x")], [], "elements[0].actions: must be a list"),
    ([el("state", "A"), el("initial", id="s", left=200, **{"in": "s"})], [], "elements[1].in: cannot be inside itself"),
    ([el("choice", id="c"), el("state", "A", left=200, **{"in": "c"})], [], "cannot hold elements — kinds that can: 'state'"),
    ([el("state", "A")], [tr("A", "A", via=[[200, 0]])], "needs at least two bend points (via)"),
    ([el("initial", id="s"), el("state", "A", left=100)], [tr("A", "s")],
     "relations[0].to: cannot draw a transition into 's', which is an 'initial' — an 'initial' is only used as from"),
    ([el("final", id="f"), el("state", "A", left=100)], [tr("f", "A")],
     "relations[0].from: cannot draw a transition out of 'f', which is a 'final' — a 'final' is only used as to"),
])
def test_wrong_input(elements, relations, expected):
    with pytest.raises(InputError) as e:
        draw(elements, relations)
    assert any(expected in p for p in e.value.problems), e.value.problems


def test_start_and_end_rules_are_told_together_for_every_relation():
    elements = [el("initial", id="s"), el("final", id="f", left=100), el("state", "A", left=200)]
    with pytest.raises(InputError) as e:
        draw(elements, [tr("s", "A"), tr("f", "s"), tr("A", "f")])
    assert [p.split(":")[0] for p in e.value.problems] == ["relations[1].to", "relations[1].from"]


# ---------------------------------------------------------------- 도구 설명


def test_tool_description_uses_the_shared_pieces_and_its_own_relation_fields():
    for part in (guide.flow(S.SPEC, K.KINDS), guide.PLACES_RESULT, S.TIPS):
        assert part in S.TOOL
    for part in (guide.new_input(S.SPEC), guide.NESTING):
        assert part in S.ARGS["elements"]
    whole = "\n".join([S.TOOL, *S.ARGS.values()])  # "없다"는 인자 설명까지 함께 본다 — 입력 글은 인자 설명에 있다
    assert guide.relation_fields(S.SPEC) not in whole and guide.place_extras(S.SPEC) == ""
    assert guide.PLACED_ELEMENTS not in whole
    for kind in S.SHAPES:
        assert f'"{kind}"' in S.ARGS["elements"]
    assert '"transition" (the only kind, so it can be left out).' in S.ARGS["relations"]
    for field in ("actions:", "in:", "width, height:"):
        assert field in S.ARGS["elements"]
    for field in ("from, to (required)", "name:", "via:"):
        assert field in S.ARGS["relations"]
