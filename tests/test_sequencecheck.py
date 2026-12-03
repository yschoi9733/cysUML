import inspect
import itertools
import json
import random
import re
from dataclasses import replace

import pytest

from cysuml import boxcheck as K
from cysuml import sequencecheck as SC
from cysuml import sequencediagram as S
from cysuml.report import fmt_num, plural


def life(*names, actor=()):
    return [{"name": n, "kind": "actor" if n in actor else "lifeline"} for n in names]


def call(a, b, name="run()"):
    return {"from": a, "to": b, "name": name}


def reply(a, b, name=None):
    return {"from": a, "to": b, "kind": "reply", **({"name": name} if name else {})}


def make(a, b, name=None):
    return {"from": a, "to": b, "kind": "create", **({"name": name} if name else {})}


def kinds(found):
    return [f.kind for f in found]


# ---------------------------------------------------------------- 틀어 둔 배치를 잡는다

BASE = {"participants": life("U", "A", "B", "C", actor=("U",)),
        "messages": [call("U", "A", "order(items)"), call("A", "B", "find(id)"), reply("B", "A", "item"),
                     {"from": "A", "to": "C", "kind": "create", "name": "new"}, reply("A", "U", "ok")],
        "frames": [{"kind": "opt", "first": 1, "last": 2, "condition": "cached"}, {"kind": "ref", "name": "Pay", "before": 4}],
        "notes": ["메모"]}


@pytest.fixture(scope="module")
def base():
    return S.render(BASE).layout


def test_base_drawing_passes_and_has_what_the_cases_change(base):
    assert SC.find(base) == ()
    assert len(base.frames) == 1 and len(base.refs) == 1 and len(base.notes) == 1
    assert base.participants[3].lives[0].top > 0  # C는 만드는 메시지 높이로 내려온다


# 자기 호출이 든 기본 그림: 열린 막대 없이 하는 자기 호출(0), 겹친 막대 없이 일하는 중의 자기 호출(2), 맨 오른쪽 참여자의 opt 안
# 자기 호출(4), loop 안 자기 호출(6), 그 loop 바로 뒤 ref
LOOPED = {"participants": life("U", "A", "B", actor=("U",)),
          "messages": [call("A", "A", "init()"), call("U", "A", "order()"), call("A", "A", "check()"), call("A", "B", "find(id)"),
                       call("B", "B", "hold()"), reply("B", "A", "n"), call("A", "A", "sum()"), reply("A", "U", "no")],
          "frames": [{"kind": "opt", "first": 4, "last": 4, "condition": "stock"},
                     {"kind": "loop", "first": 6, "last": 6, "condition": "each"}, {"kind": "ref", "name": "Pay", "before": 7}]}
LOOPS = (0, 2, 4, 6)
LOOPED_KINDS = {"loop_on_lifeline"}  # CASES 가운데 LOOPED에서 거는 종류


@pytest.fixture(scope="module")
def looped():
    return S.render(LOOPED).layout


def test_looped_drawing_passes_and_has_what_the_cases_change(looped):
    assert SC.find(looped) == ()
    assert [k for k, m in enumerate(looped.messages) if m.turn is not None] == list(LOOPS)
    assert len(looped.frames) == 2 and len(looped.refs) == 1


def loop_bar(lay, k):
    """messages[k](자기 호출)가 돌아오는 높이에서 연 막대."""
    m = lay.messages[k]
    return next(b for b in lay.bars if b.top == m.back and abs(b.rect[2] - m.end) < 1e-6)


def part(lay, name):
    return next(p for p in lay.participants if p.participant.name == name)


def bar(lay, owner):
    return min((b for b in lay.bars if b.owner == owner), key=lambda b: b.top)


def relife(p, **kw):
    """참여자의 (하나뿐인) 머리·생명선을 바꾼다."""
    (only,) = p.lives
    return replace(p, lives=(replace(only, **kw),))


def swap(lay, field, old, new):
    return replace(lay, **{field: tuple(new if x is old else x for x in getattr(lay, field))})


def relabel(lay, k, **kw):
    m = lay.messages[k]
    return swap(lay, "messages", m, replace(m, labels=(replace(m.labels[0], **kw),)))


def remessage(lay, k, **kw):
    return swap(lay, "messages", lay.messages[k], replace(lay.messages[k], **kw))


def moved(item, top):
    return replace(item, top=top, bottom=top + item.bottom - item.top)


CASES = {
    "participant_overlap": lambda lay: swap(lay, "participants", part(lay, "B"), replace(part(lay, "B"), x=part(lay, "A").x + 10)),
    "bar_on_participant": lambda lay: swap(lay, "bars", bar(lay, "A"), replace(bar(lay, "A"), top=5)),
    "bar_off_lifeline": lambda lay: swap(lay, "bars", bar(lay, "A"), replace(bar(lay, "A"), x=bar(lay, "A").x + 7)),
    "bar_overlap": lambda lay: replace(lay, bars=lay.bars + (moved(bar(lay, "B"), bar(lay, "B").top + 3),)),
    "bar_off_message": lambda lay: swap(lay, "bars", bar(lay, "B"), replace(bar(lay, "B"), top=bar(lay, "B").top - 2)),
    "message_off_bar": lambda lay: swap(lay, "messages", lay.messages[1], replace(lay.messages[1], end=lay.messages[1].end + 3)),
    "line_at_bar_end": lambda lay: swap(lay, "bars", bar(lay, "B"), replace(bar(lay, "B"), bottom=lay.messages[3].y - 1)),
    "line_overlap": lambda lay: swap(lay, "messages", lay.messages[2], replace(lay.messages[2], y=lay.messages[1].y + 1)),
    "line_through_participant": lambda lay: swap(lay, "participants", part(lay, "B"),
                                          relife(part(lay, "B"), top=lay.messages[3].y - S.HEAD_H / 2)),
    "loop_on_lifeline": lambda lay: remessage(lay, 2, turn=part(lay, "B").x + 1),  # LOOPED: 고리가 B의 생명선을 건넌다
    "frame_cuts_bar": lambda lay: swap(lay, "frames", lay.frames[0], replace(lay.frames[0], top=bar(lay, "B").top - 2)),
    "bar_outside_frame": lambda lay: swap(lay, "frames", lay.frames[0], replace(lay.frames[0], right=part(lay, "A").x)),
    "frame_overlap": lambda lay: swap(lay, "refs", lay.refs[0], moved(lay.refs[0], lay.frames[0].bottom - 5)),
    "message_in_ref": lambda lay: swap(lay, "refs", lay.refs[0], moved(lay.refs[0], lay.messages[3].y - 10)),
    "line_on_frame": lambda lay: swap(lay, "frames", lay.frames[0], replace(lay.frames[0], bottom=lay.messages[2].y + 4)),
    "frame_on_participant": lambda lay: swap(lay, "frames", lay.frames[0], replace(lay.frames[0], top=part(lay, "C").lives[0].top + 10)),
    "tag_on_lifeline": lambda lay: swap(lay, "frames", lay.frames[0], replace(lay.frames[0], left=part(lay, "U").x - 10)),
    "line_through_text": lambda lay: relabel(lay, 1, y=lay.messages[3].y),
    "text_on_bar": lambda lay: relabel(lay, 1, x=part(lay, "A").x),
    "text_on_participant": lambda lay: relabel(lay, 1, x=part(lay, "B").x, y=20),
    "text_on_lifeline": lambda lay: relabel(lay, 1, x=part(lay, "B").x + 10),
    "text_overlap": lambda lay: relabel(lay, 2, x=lay.messages[1].labels[0].x, y=lay.messages[1].labels[0].y + 3),
    "note_covers": lambda lay: swap(lay, "notes", lay.notes[0], replace(lay.notes[0], left=part(lay, "B").x - 20,
                                                                        top=lay.messages[3].y - 10)),
    "text_outside": lambda lay: swap(lay, "notes", lay.notes[0], replace(lay.notes[0], width=20)),
}


def test_every_kind_has_a_case_and_a_hint():
    assert set(CASES) == set(SC.KINDS) == set(SC.HINTS)


@pytest.mark.parametrize("kind", SC.KINDS)
def test_each_kind_is_caught(base, looped, kind):
    found = SC.find(CASES[kind](looped if kind in LOOPED_KINDS else base))
    assert kind in kinds(found), [f.problem for f in found]
    assert kinds(found) == sorted(kinds(found), key=SC.KINDS.index)


def test_rules_run_in_kind_order_one_kind_each():
    sources = [inspect.getsource(rule) for rule in SC._Scene.RULES]
    named = [re.findall(r'self\.found\("(\w+)"', s) for s in sources]  # 규칙마다 낸다고 적은 종류
    assert [len(n) for n in named] == [s.count("self.found(") for s in sources]  # 종류는 늘 글자 그대로 적는다
    assert [set(n) for n in named] == [{k} for k in SC.KINDS]


@pytest.mark.parametrize("change", [
    lambda lay: swap(lay, "refs", lay.refs[0], moved(lay.refs[0], part(lay, "C").lives[0].top + 5)),  # ref 상자가 머리를 가린다
])
def test_ref_box_over_a_head_is_caught(base, change):
    assert "frame_on_participant" in kinds(SC.find(change(base)))


@pytest.mark.parametrize("change, problem", [
    (lambda lay: swap(lay, "frames", lay.frames[0], replace(lay.frames[0], conditions=(
        replace(lay.frames[0].conditions[0], x=lay.frames[0].right - 5),))), "Condition text"),
    (lambda lay: swap(lay, "refs", lay.refs[0], replace(lay.refs[0], name=replace(lay.refs[0].name, x=lay.refs[0].left + 20))),
     "The ref name"),
])
def test_condition_and_ref_name_outside_their_box_are_caught(base, change, problem):
    found = [f for f in SC.find(change(base)) if f.kind == "text_outside"]
    assert found and found[0].problem.startswith(problem)


def test_message_end_away_from_its_lifeline_is_caught(base):
    # 반환 A→U는 U에 막대가 없어 생명선에서 끝난다 — 조금 비키면 생명선에서 떨어진 끝이다
    m = base.messages[4]
    found = SC.find(swap(base, "messages", m, replace(m, end=m.end + 3)))
    assert any(f.kind == "message_off_bar" and "lifeline" in f.problem for f in found)


def test_bar_ending_just_below_a_message_that_ended_nothing_is_cut(base):
    # A의 막대가 opt 윗변을 건너 messages[1] 선에서 CLEAR 아래에 끝난다 — 그 메시지에서 끝난 막대가 없으니 이유 없이 잘린 막대다
    a = bar(base, "A")
    cut = swap(base, "bars", a, replace(a, bottom=base.messages[1].y + S.CLEAR))
    assert any(f.kind == "frame_cuts_bar" and "crosses only the top edge" in f.problem for f in SC.find(cut))


def test_frame_side_through_a_label_or_a_message_is_caught(base):
    f = base.frames[0]
    lab = base.messages[1].labels[0]
    found = SC.find(swap(base, "frames", f, replace(f, right=lab.x)))
    assert any(x.kind == "line_through_text" and "right side" in x.problem for x in found)
    assert any(x.kind == "line_on_frame" and "right side" in x.problem for x in found)


def test_arrowhead_touching_a_head_is_caught(base):
    # B의 머리 밑변을 messages[1] 선 3px 위로 — 선은 머리를 비키지만 화살촉(위아래 ARROW_HALF)이 머리에 닿는다
    b = part(base, "B")
    y = base.messages[1].y
    moved_head = swap(base, "participants", b, relife(b, top=y - 3 - S.HEAD_H, dash_top=y - 3))
    assert any(f.kind == "line_through_participant" and "arrowhead" in f.problem for f in SC.find(moved_head))


@pytest.fixture(scope="module")
def callback():
    """C가 B를 되불러 B에 옆으로 비킨 막대(깊이 1)가 생긴다. messages[2]는 그 막대 오른쪽 변에 닿고, messages[3]은 거기서 나간다."""
    return S.render({"participants": life("A", "B", "C"),
                     "messages": [call("A", "B", "f()"), call("B", "C", "g()"), call("C", "B", "cb()"), reply("B", "C"),
                                  reply("C", "B"), reply("B", "A")]}).layout


def test_callback_layout_passes(callback):
    inner = max((b for b in callback.bars if b.owner == "B"), key=lambda b: b.depth)
    assert inner.depth == 1 and callback.messages[2].end == inner.rect[2]
    assert SC.find(callback) == ()


def test_message_end_on_the_far_edge_of_its_bar_is_caught(callback):
    # 오른쪽에서 오는 cb()가 막대를 지나 왼쪽 변에 닿는다 — 선이 막대를 가로지른다
    inner = max((b for b in callback.bars if b.owner == "B"), key=lambda b: b.depth)
    m = callback.messages[2]
    found = SC.find(swap(callback, "messages", m, replace(m, end=inner.rect[0])))
    assert any(f.kind == "message_off_bar" and "far side" in f.problem for f in found)


def test_message_end_inside_a_deeper_bar_is_caught(callback):
    # B→C 반환을 바깥 막대 오른쪽 변에서 내보내면 그 끝이 위에 그려지는 안쪽 막대 안이다
    outer = min((b for b in callback.bars if b.owner == "B"), key=lambda b: b.depth)
    m = callback.messages[3]
    found = SC.find(swap(callback, "messages", m, replace(m, start=outer.rect[2])))
    assert any(f.kind == "message_off_bar" and "offset further to the side" in f.problem for f in found)


def test_bar_tail_below_its_last_message_is_caught(base):
    # B의 막대는 반환 item(messages[2])에서 끝난다 — 2px 더 가면 화살표 밑에 꼬리가 남는다
    b = bar(base, "B")
    assert b.bottom == base.messages[2].y
    found = SC.find(swap(base, "bars", b, replace(b, bottom=b.bottom + 2)))
    assert any(f.kind == "bar_off_message" and "stub" in f.problem for f in found)


@pytest.fixture(scope="module")
def alt():
    """alt 두 칸에서 B가 C를 한 번씩 부른다 — C의 막대는 칸마다 열고 닫힌다."""
    return S.render({"participants": life("A", "B", "C"),
                     "messages": [call("A", "B", "f()"), call("B", "C", "g()"), reply("C", "B"), call("B", "C", "h()"),
                                  reply("C", "B"), reply("B", "A")],
                     "frames": [{"kind": "alt", "branches": [{"condition": "p", "first": 1, "last": 2},
                                                             {"condition": "else", "first": 3, "last": 4}]}]}).layout


def test_bar_opened_in_an_alt_branch_running_into_the_next_is_caught(alt):
    assert SC.find(alt) == ()
    (divider,) = alt.frames[0].dividers
    first = bar(alt, "C")
    assert first.bottom < divider
    found = SC.find(swap(alt, "bars", first, replace(first, bottom=divider + 12)))
    assert any(f.kind == "frame_cuts_bar" and "branch divider" in f.problem for f in found)


def test_bar_at_a_divider_that_continues_nothing_is_caught(alt):
    # C의 앞 칸 막대는 그 칸 안에서 열렸으므로, 나눔선 EDGE_CLEAR 아래에서 메시지 없이 시작하는 C의 막대는 이어 가는 막대가 아니다
    (divider,) = alt.frames[0].dividers
    orphan = replace(bar(alt, "C"), top=divider + S.EDGE_CLEAR, bottom=divider + S.EDGE_CLEAR + 10)
    found = SC.find(replace(alt, bars=alt.bars + (orphan,)))
    assert any(f.kind == "bar_off_message" and "No message opens" in f.problem for f in found)


def test_layout_tells_which_bars_continue_and_where_bars_end(base):
    # 배치가 아는 막대의 시작·끝을 검사가 좌표로 짐작하지 않게 싣는다
    assert bar(base, "B").closer == 2 and not bar(base, "B").continued  # B는 반환 item에서 끝난다
    lay = S.render({"participants": life("A", "B", "C"),
                    "messages": [call("A", "B"), reply("B", "A", "ok"), call("A", "C", "log()"), reply("B", "A", "late")],
                    "frames": [{"kind": "alt", "branches": [{"condition": "x", "first": 1, "last": 1},
                                                            {"condition": "else", "first": 2, "last": 2}]}]}).layout
    first, goes_on = sorted((b for b in lay.bars if b.owner == "B"), key=lambda b: b.top)
    assert goes_on.continued and goes_on.closer is None and not first.continued
    assert SC.find(lay) == ()
    found = SC.find(swap(lay, "bars", goes_on, replace(goes_on, top=goes_on.top + 2, bottom=goes_on.bottom)))
    assert any(f.kind == "bar_off_message" and "continues in an alt branch" in f.problem for f in found)


@pytest.fixture(scope="module")
def recreated():
    """alt 두 칸에서 B가 C를 한 번씩 만든다 — C는 머리·생명선이 둘이고, 첫 생명선은 칸 나눔선에서 끝난다."""
    return S.render({"participants": life("A", "B", "C"),
                     "messages": [call("A", "B", "f()"), make("B", "C"), call("B", "C", "g()"), reply("C", "B"),
                                  make("B", "C"), call("B", "C", "g()"), reply("C", "B"), reply("B", "A")],
                     "frames": [{"kind": "alt", "branches": [{"condition": "x", "first": 1, "last": 3},
                                                             {"condition": "else", "first": 4, "last": 6}]}]}).layout


def test_recreated_layout_passes(recreated):
    assert len(part(recreated, "C").lives) == 2
    assert SC.find(recreated) == ()


def test_message_where_a_recreated_lifeline_is_missing_is_caught(recreated):
    # g()를 C의 첫 생명선이 끝난 칸 나눔선과 다시 만든 머리 사이로 옮기면 그 높이에 C의 생명선이 없다
    first, second = part(recreated, "C").lives
    m = recreated.messages[2]
    found = SC.find(swap(recreated, "messages", m, replace(m, y=(first.bottom + second.top) / 2)))
    assert any(f.kind == "message_off_bar" and "outside the lifeline" in f.problem for f in found)


def test_bar_where_a_recreated_lifeline_is_missing_is_caught(recreated):
    _, second = part(recreated, "C").lives
    b = bar(recreated, "C")
    found = SC.find(swap(recreated, "bars", b, replace(b, bottom=second.top - 2)))
    assert any(f.kind == "bar_off_lifeline" and "does not fit within one lifeline" in f.problem for f in found)


def test_create_message_reaching_a_head_it_did_not_make_is_caught(recreated):
    # 다시 만드는 messages[4]를 첫 머리 높이로 올리면 화살촉이 같은 참여자의 머리 변에 닿지만, 그 머리는 messages[1]이 만들었다
    first, _ = part(recreated, "C").heads
    m = recreated.messages[4]
    found = SC.find(swap(recreated, "messages", m, replace(m, y=(first[1] + first[3]) / 2)))
    assert any(f.kind == "message_off_bar" and "participant box this message creates" in f.problem and f.elements[0] == "messages[4]"
               for f in found)


def test_first_life_running_through_the_next_head_is_caught(recreated):
    c = part(recreated, "C")
    first, second = c.lives
    longer = replace(c, lives=(replace(first, bottom=second.dash_top + 5), second))
    found = SC.find(swap(recreated, "participants", c, longer))
    assert any(f.kind == "participant_overlap" and "another lifeline of the same participant" in f.problem for f in found)


def test_ranges_are_written_low_to_high_with_an_en_dash(base, looped, recreated):
    def says(lay, kind, *ranges):
        problems = [f.problem for f in SC.find(lay) if f.kind == kind]
        assert any(re.search(".*".join(map(re.escape, ranges)), p) for p in problems), (ranges, problems)

    def span(axis, low, high):
        assert low < high
        return f"({axis} {fmt_num(low)}–{fmt_num(high)})"

    def y(item):
        return span("y", item.top, item.bottom)

    line = part(base, "A").lives[0]
    says(CASES["bar_on_participant"](base), "bar_off_lifeline", span("y", line.dash_top, line.bottom))
    c, m = part(recreated, "C"), recreated.messages[2]
    first, second = c.lives
    says(swap(recreated, "messages", m, replace(m, y=(first.bottom + second.top) / 2)), "message_off_bar",
         f"y {fmt_num(first.dash_top)}–{fmt_num(first.bottom)}, {fmt_num(second.dash_top)}–{fmt_num(second.bottom)})")
    longer = replace(first, bottom=second.dash_top + 5)
    says(swap(recreated, "participants", c, replace(c, lives=(longer, second))), "participant_overlap",
         span("y", longer.dash_top, longer.bottom))
    lay = CASES["bar_outside_frame"](base)
    says(lay, "bar_outside_frame", span("x", lay.frames[0].left, lay.frames[0].right))
    lay = CASES["frame_overlap"](base)
    says(lay, "frame_overlap", "frames[0]", y(lay.frames[0]), "frames[1]", y(lay.refs[0]))
    lay = CASES["message_in_ref"](base)
    says(lay, "message_in_ref", y(lay.refs[0]))
    loop = looped.messages[6]
    lay = swap(looped, "refs", looped.refs[0], moved(looped.refs[0], loop.back - 1))
    says(lay, "message_in_ref", "messages[6]", span("y", loop.y, loop.back), "frames[2]", y(lay.refs[0]))


def test_heads_of_one_participant_overlapping_are_caught(recreated):
    c = part(recreated, "C")
    first, second = c.lives
    up = replace(c, lives=(first, replace(second, top=first.top + 10, dash_top=first.dash_top + 10)))
    found = SC.find(swap(recreated, "participants", c, up))
    assert any(f.kind == "participant_overlap" and f.problem.startswith("Participant boxes overlap") and f.elements == ("participants[2]",)
               for f in found)


def test_messages_meeting_end_to_end_at_one_height_are_caught(callback):
    # A→B와 B→C가 거의 같은 높이면 B의 막대를 사이에 두고 한 선(A→C)처럼 보인다
    m0, m1 = callback.messages[:2]
    found = SC.find(swap(callback, "messages", m1, replace(m1, y=m0.y + 1)))
    (f,) = [f for f in found if f.kind == "line_overlap" and f.elements[:2] == ("messages[0]", "messages[1]")]
    assert f.where[0] <= f.where[2] and f.where[1] <= f.where[3]  # 가로로 안 겹쳐도 자리는 올바른 상자(두 끝 사이 틈)


@pytest.mark.parametrize("field", ["frames", "refs"])
def test_frame_or_ref_side_along_a_lifeline_is_caught(base, field):
    f = getattr(base, field)[0]
    found = SC.find(swap(base, field, f, replace(f, right=part(base, "B").x + 1)))
    assert any(x.kind == "frame_on_participant" and "lifeline" in x.problem for x in found)


def test_tag_side_along_a_lifeline_is_caught(base):
    f = base.frames[0]
    u = part(base, "U")
    found = SC.find(swap(base, "frames", f, replace(f, left=u.x - (f.tag[2] - f.tag[0]))))  # 꼬리표 오른쪽 변이 U의 생명선 위
    assert "tag_on_lifeline" in kinds(found)


def test_lowered_head_side_along_another_lifeline_is_caught(base):
    # C의 머리 왼쪽 변이 B의 생명선에서 1px — 가리지 않아도 테두리와 점선이 한 선으로 보인다
    c, b = part(base, "C"), part(base, "B")
    found = SC.find(swap(base, "participants", c, replace(c, width=2 * (c.x - b.x - 1))))
    assert any(f.kind == "participant_overlap" and "lifeline" in f.problem for f in found)


def test_lowered_head_covering_another_lifeline_is_caught(base):
    # 만들어지는 C의 머리는 내려와 있어 B의 머리와는 안 겹치지만, 넓으면 B의 생명선을 가린다
    c = part(base, "C")
    found = SC.find(swap(base, "participants", c, replace(c, width=2 * (c.x - part(base, "B").x) + 20)))
    assert any(f.kind == "participant_overlap" and "lifeline" in f.problem for f in found)


def test_frame_lines_too_close_are_caught(base):
    # 프레임 밑변과 ref 윗변이 0.5px — 겹치지 않아도 한 굵은 선으로 보인다
    found = SC.find(swap(base, "refs", base.refs[0], moved(base.refs[0], base.frames[0].bottom + 0.5)))
    assert any(f.kind == "frame_overlap" and "only 0.5px apart" in f.problem for f in found)


@pytest.mark.parametrize("gap", [-9, 0, 2])  # 겹침·맞닿음·BAR_GAP 안
def test_bars_of_different_lifelines_overlapping_or_touching_are_caught(base, gap):
    b, a = bar(base, "B"), bar(base, "A")
    found = SC.find(swap(base, "bars", b, replace(b, x=a.rect[2] + gap + S.ACT_W / 2)))
    assert any(f.kind == "bar_overlap" and "different lifelines" in f.problem for f in found)


def test_bar_covering_another_lifeline_is_caught(base):
    b = bar(base, "B")
    found = SC.find(swap(base, "bars", b, replace(b, x=part(base, "U").x)))
    assert any(f.kind == "bar_on_participant" and "lifeline" in f.problem for f in found)


def test_arrowhead_over_a_bar_of_another_lifeline_is_caught(base):
    # find(id)의 화살촉(B 막대 왼쪽 변에서 ARROW만큼 뒤) 자리에 다른 생명선의 막대가 있다
    m = base.messages[1]
    tip = m.end
    stray = replace(bar(base, "A"), owner="U", x=tip - 12, top=m.y - 10, bottom=m.y + 10)
    found = SC.find(replace(base, bars=base.bars + (stray,)))
    assert any(f.kind == "message_off_bar" and "other than the receiver's" in f.problem for f in found)


def test_report_crossings_must_be_named():
    with pytest.raises(TypeError):
        K.Report((), (), (1, 1), (1, 1), 1.0)  # 옛 순서(failures, crossings, size, …)로 부르면 조용히 틀리는 대신 멈춘다


def test_message_line_on_a_frame_line_is_caught_without_bars_nearby():
    # 액터끼리 주고받는 반환에는 막대가 없다 — 프레임 선이 막대 끝에 붙어 우연히 걸리는 일이 없다
    lay = S.render({"participants": life("A", "B", actor=("A", "B")), "messages": [reply("A", "B", "x"), reply("B", "A", "y")],
                    "frames": [{"kind": "opt", "first": 0, "last": 0}]}).layout
    assert lay.bars == () and SC.find(lay) == ()
    moved_frame = swap(lay, "frames", lay.frames[0], replace(lay.frames[0], bottom=lay.messages[1].y))
    assert kinds(SC.find(moved_frame)) == ["line_on_frame"]


def test_white_background_of_a_label_counts_as_covering(base):
    # 줄 상자는 막대에서 2px(TEXT_BAR_GAP 넘게) 떨어졌지만, 그 밑에 깐 흰 바탕(잉크 둘레 BG_MARGIN)이 막대 변을 지운다
    a, lab = bar(base, "A"), base.messages[1].labels[0]
    shifted = relabel(base, 1, x=lab.x + (a.rect[2] + 2 - lab.box[0]))
    box = shifted.messages[1].labels[0].box
    assert not SC._overlap(box, a.rect, SC.TEXT_BAR_GAP)
    assert "text_on_bar" in kinds(SC.find(shifted))


def test_white_background_wiping_another_text_is_caught(base):
    # 조건 글자를 꼬리표에서 1px 떨어뜨리면 줄 상자는 안 겹치지만, 조건 밑에 깐 흰 바탕이 꼬리표 테두리를 지운다
    f = base.frames[0]
    (cond,) = f.conditions
    near = swap(base, "frames", f, replace(f, conditions=(replace(cond, x=cond.x + f.tag[2] + 1 - cond.box[0]),)))
    (found,) = [x for x in SC.find(near) if x.kind == "text_overlap"]
    assert "erases another text" in found.problem


def test_note_text_is_checked_with_other_texts(base):
    note = base.notes[0].label
    found = SC.find(relabel(base, 1, x=note.box[0] + 20, y=note.y))
    assert ("messages[1]", "notes[0]") in [f.elements for f in found if f.kind == "text_overlap"]


def test_elements_are_input_places(base):
    (f,) = [f for f in SC.find(CASES["participant_overlap"](base)) if f.problem.startswith("Participant boxes overlap")]
    assert f.elements == ("participants[1]", "participants[2]")
    found = SC.find(CASES["text_on_bar"](base))
    assert ("messages[1]", "participants[1]") in [f.elements for f in found if f.kind == "text_on_bar"]


def mid(m):
    return (m.y + m.back) / 2


@pytest.mark.parametrize("kind, change", [
    # 돌아오는 끝이 자기 호출 막대 변에서 떨어진다
    ("message_off_bar", lambda lay: remessage(lay, 2, end=lay.messages[2].end + 3)),
    # 자기 호출 막대 윗변이 돌아오는 높이가 아니라 나가는 높이다
    ("bar_off_message", lambda lay: swap(lay, "bars", loop_bar(lay, 2), replace(loop_bar(lay, 2), top=lay.messages[2].y))),
    # 나가는 선이 자기 호출 막대 윗변에 붙는다
    ("line_at_bar_end", lambda lay: swap(lay, "bars", loop_bar(lay, 2), replace(loop_bar(lay, 2), top=lay.messages[2].y + 2))),
    # 다른 메시지 선이 고리 세로 선을 건넌다
    ("line_overlap", lambda lay: remessage(lay, 3, y=mid(lay.messages[2]))),
    # 고리 세로 선이 다른 메시지 글자를 지난다
    ("line_through_text", lambda lay: relabel(lay, 3, x=lay.messages[2].turn, y=mid(lay.messages[2]))),
    # 고리 세로 선이 (그 높이로 내려온) 머리를 지난다
    ("line_through_participant", lambda lay: swap(lay, "participants", part(lay, "B"), replace(
        relife(part(lay, "B"), top=mid(lay.messages[2]) - S.HEAD_H / 2), x=lay.messages[2].turn + 20))),
    # 고리가 남의 막대에 닿는다
    ("loop_on_lifeline", lambda lay: replace(lay, bars=lay.bars + (replace(bar(lay, "B"), x=lay.messages[2].turn,
                                                                           top=lay.messages[2].y, bottom=lay.messages[2].back),))),
    # 고리 세로 선이 프레임 윗변을 건넌다(나가는 선·돌아오는 선과는 떨어져 있다)
    ("line_on_frame", lambda lay: swap(lay, "frames", lay.frames[0], replace(lay.frames[0], top=mid(lay.messages[4])))),
    # 고리 세로 선이 프레임 오른쪽 변에 붙는다
    ("line_on_frame", lambda lay: swap(lay, "frames", lay.frames[0], replace(lay.frames[0], right=lay.messages[4].turn + 1))),
    # ref 상자가 고리의 아래쪽(돌아오는 높이)에만 걸친다
    ("message_in_ref", lambda lay: swap(lay, "refs", lay.refs[0], moved(lay.refs[0], lay.messages[6].back - 1))),
    # 노트가 고리 세로 선만 덮는다
    ("note_covers", lambda lay: replace(lay, notes=(S.PlacedNote("n", "notes[0]", lay.messages[2].turn - 2, mid(lay.messages[2]) - 2,
                                                                 4, 4),))),
])
def test_self_call_loop_is_checked_on_all_its_lines(looped, kind, change):
    found = SC.find(change(looped))
    assert kind in kinds(found), [f.problem for f in found]


def test_frame_side_crossed_only_by_the_return_line_is_placed_at_the_return_height(looped):
    m = looped.messages[4]
    lay = swap(looped, "frames", looped.frames[0], replace(looped.frames[0], top=mid(m), right=m.turn - 5))
    (f,) = [f for f in SC.find(lay) if f.kind == "line_on_frame" and "right side" in f.problem and "crosses" in f.problem
            and "vertical line" not in f.problem]
    assert f.where[1] == m.back


def test_self_call_arrowhead_points_left_at_the_return_height(looped):
    m = looped.messages[2]
    assert m.arrow == (m.end, m.back - S.ARROW_HALF, m.end + S.ARROW, m.back + S.ARROW_HALF)
    assert m.rows == ((m.y, m.start, m.turn), (m.back, m.end, m.turn)) and m.riser == (m.turn, m.y, m.turn, m.back)


def test_kind_names_shared_with_the_placed_diagram_check_mean_the_same():
    # 두 검사 결과를 같은 꼴로 돌려주므로, 이름이 같으면 뜻도 같다(선끼리 포개진다·선이 글자를 지난다·글자끼리 겹친다).
    # AI가 배치하는 그림의 검사(boxcheck)는 클래스도와 새 그림 도구가 함께 쓴다

    assert set(SC.KINDS) & set(K.KINDS) == {"line_overlap", "line_through_text", "text_overlap"}


# ---------------------------------------------------------------- 걸지 않는 것


def test_label_may_cover_a_lifeline_its_message_crosses():
    # 글자가 A–B·B–C 어느 칸에도 안 들어가 막대 없는 가운데 생명선 B를 건너 놓인다(그 점선은 글자 밑에서 지운다)
    lay = S.render({"participants": life("A", "B", "C"),
                    "messages": [call("A", "C", "processPaymentWithRetry(orderId, amount, currency)")]}).layout
    (lab,) = lay.messages[0].labels
    assert lab.box[0] < part(lay, "B").x < lab.box[2]
    assert SC.find(lay) == ()


def test_condition_may_cover_lifelines():
    # 조건 글자는 꼬리표 오른쪽 같은 줄에 쓰는 자리라 생명선 점선을 지우며 건넌다 — 막대·머리만 비킨다
    lay = S.render({"participants": life("A", "B", "C"), "messages": [reply("A", "B"), reply("B", "C")],
                    "frames": [{"kind": "opt", "first": 0, "last": 1, "condition": "a very long condition for every lifeline"}]}).layout
    (cond,) = lay.frames[0].conditions
    assert all(cond.box[0] < p.x < cond.box[2] for p in lay.participants[1:])
    assert SC.find(lay) == ()


def test_message_line_may_cross_a_bar_in_its_middle():
    # B가 A를 되부른 채 기다리는 동안, 되불린 A가 C를 부르는 선이 B의 막대 가운데를 건넌다
    lay = S.render({"participants": life("A", "B", "C"),
                    "messages": [call("A", "B", "f()"), call("B", "A", "cb()"), call("A", "C", "g()"), reply("C", "A"),
                                 reply("A", "B"), reply("B", "A")]}).layout
    b = bar(lay, "B")
    assert b.top < lay.messages[2].y < b.bottom
    assert SC.find(lay) == ()


# ---------------------------------------------------------------- 결과 형식


def test_passing_report():
    d = S.render(BASE)
    r = SC.check(d)
    assert r.passed and r.failures == ()
    lines = r.summary().splitlines()
    assert lines[0] == SC.Report.PASSED
    assert lines[1].startswith("Notice — diagram size: ") and len(lines) == 2
    data = json.loads(json.dumps(r.to_dict(), ensure_ascii=False))
    assert set(data) == {"passed", "failures", "size"} and data["passed"] is True


def test_failing_report_says_it_is_a_layout_bug_and_how_to_get_around_it(base):
    canvas = S.render(BASE).canvas
    r = SC.check(S.Drawing(canvas, CASES["text_overlap"](base)))
    lines = r.summary().splitlines()
    assert lines[0].startswith(f"Failed — {plural(len(r.failures), 'problem')}. cysUML lays out sequence diagrams itself, so this is a "
                                "cysUML layout bug")
    assert lines[1].startswith("1. ") and lines[1].endswith(SC.HINTS[r.failures[0].kind])
    (f,) = json.loads(json.dumps(r.to_dict(), ensure_ascii=False))["failures"][:1]
    assert set(f) == {"kind", "elements", "where", "problem", "hint"}


@pytest.mark.parametrize("scale", [1.0, S.SCALE, 2.5])
def test_size_is_the_png_the_canvas_draws(scale):
    d = S.render(BASE, scale)
    r = SC.check(d)
    assert r.png_size == d.canvas.to_image().size and r.scale == scale


def test_picture_too_big_for_a_png_has_no_png_size():
    d = S.render(BASE, 1e308)
    r = SC.check(d)
    assert r.png_size is None and r.to_dict()["size"]["png_width"] is None
    assert f"too large to render as PNG at scale" in r.summary() and SC.Report.SHRINK in r.summary()


# ---------------------------------------------------------------- 조합 테스트: 여러 입력으로 배치 규칙을 시험한다

NAMES = ["A", "Customer", ": Service", ": 주문 서비스", ": VeryLongRepositoryName", "UI", ": Db"]
WORDS = ["get", "save(order)", "find(id)", "check()", "send(phoneNumbers, message)", "조회", "결제 승인(금액)",
         "processPaymentWithRetry(orderId, amount, currency)", "ok", "x", "목록", "ƴƴƴƴƴ", "Ȉ(ƴ)"]  # ƴ·Ȉ는 진행 폭 밖으로 칠해진다


def random_frames(rnd, n, word):
    frames, k = [], 0
    while k < n:
        if rnd.random() < 0.35:
            length = rnd.randint(1, min(5, n - k))
            kind = rnd.choice(["loop", "opt", "alt"] if length >= 2 else ["loop", "opt"])
            if kind == "alt":
                cuts = sorted(rnd.sample(range(k + 1, k + length), min(length - 1, rnd.randint(1, 2))))
                starts = [k, *cuts]
                ends = [c - 1 for c in cuts] + [k + length - 1]
                branches = [{"condition": word(), "first": a, "last": b} for a, b in zip(starts, ends)]
                if rnd.random() < 0.5:
                    branches[-1]["condition"] = "else"
                frames.append({"kind": "alt", "branches": branches})
            else:
                frames.append({"kind": kind, "first": k, "last": k + length - 1,
                               **({"condition": word()} if rnd.random() < 0.7 else {})})
            k += length
        else:
            if rnd.random() < 0.15:
                frames.append({"kind": "ref", "name": word(), "before": k})
            k += 1
    if rnd.random() < 0.2:
        frames.append({"kind": "ref", "name": word(), "before": n})
    rnd.shuffle(frames)
    return frames


def random_diagram(seed):
    """보내는 쪽·받는 쪽·종류를 따로 뽑는 입력 — 실제로는 드문 짜임까지 고루 나온다."""
    rnd = random.Random(seed)
    word = lambda: rnd.choice(WORDS)  # noqa: E731
    parts = []
    for i in range(rnd.randint(1, 6)):
        parts.append({"name": f"{rnd.choice(NAMES)}{i}", "kind": "actor" if rnd.random() < 0.2 else "lifeline"})
    lifelines = [p["name"] for p in parts if p["kind"] == "lifeline"]
    later = set(rnd.sample(lifelines, min(len(lifelines), rnd.randint(0, 2))))
    alive = [p["name"] for p in parts if p["name"] not in later]
    messages = []
    for _ in range(rnd.randint(0, 16)):
        pending = [n for n in lifelines if n in later and n not in alive]
        if alive and pending and (len(alive) < 2 or rnd.random() < 0.2):
            dst = rnd.choice(pending)
            messages.append({"from": rnd.choice(alive), "to": dst, "kind": "create",
                             **({"name": word()} if rnd.random() < 0.6 else {})})
            alive.append(dst)
            continue
        if len(alive) < 2:
            break
        src, dst = rnd.sample(alive, 2)
        if rnd.random() < 0.4:
            messages.append({"from": src, "to": dst, "kind": "reply", **({"name": word()} if rnd.random() < 0.8 else {})})
        else:
            messages.append(call(src, dst, word()))
    frames = random_frames(rnd, len(messages), word)
    return {"participants": parts, "messages": messages, "frames": frames,
            "notes": [word() for _ in range(rnd.randint(0, 2))]}


def nested_diagram(seed):
    """실제 교류도처럼, 불린 쪽이 일하는 동안 더 부르고 부른 순서를 거슬러 돌려주는 입력. 맨 앞 참여자는 액터이기 쉽고, 불린
    액터도 대답하기도 한다."""
    rnd = random.Random(seed)
    word = lambda: rnd.choice(WORDS)  # noqa: E731
    n = rnd.randint(2, 6)
    parts = [{"name": f"{rnd.choice(NAMES)}{i}",
              "kind": "actor" if rnd.random() < (0.6 if i == 0 else 0.1) else "lifeline"} for i in range(n)]
    names = [p["name"] for p in parts]
    actors = [p["name"] for p in parts if p["kind"] == "actor"]
    lifelines = [x for x in names if x not in actors]
    later = rnd.sample(lifelines, rnd.randint(0, min(2, len(names) - 2, len(lifelines))))
    alive = [x for x in names if x not in later]
    waiting = []  # (불린 쪽, 부른 쪽) — 부른 순서대로 쌓이고 맨 뒤부터 대답한다
    messages = []
    for _ in range(rnd.randint(1, 18)):
        pending = [x for x in later if x not in alive]
        busy = waiting[-1][0] if waiting else None
        r = rnd.random()
        if pending and r < 0.12:
            dst = rnd.choice(pending)
            messages.append({"from": busy or rnd.choice(alive), "to": dst, "kind": "create",
                             **({"name": word()} if rnd.random() < 0.5 else {})})
            alive.append(dst)
        elif waiting and r < 0.5:
            callee, caller = waiting.pop()
            messages.append(reply(callee, caller, word() if rnd.random() < 0.7 else None))
        else:
            src = busy or rnd.choice(alive)
            dst = rnd.choice([x for x in alive if x != src])
            messages.append(call(src, dst, word()))
            if dst not in actors or rnd.random() < 0.5:
                waiting.append((dst, src))
    return {"participants": parts, "messages": messages, "frames": random_frames(rnd, len(messages), word),
            "notes": [word() for _ in range(rnd.randint(0, 1))]}


def recreating_diagram(seed):
    """alt 칸마다 같은 참여자 X를 다시 만드는 입력. 칸 둘·셋 가운데 둘 이상에서 X를 만들고, 그 밖의 메시지는 random_diagram처럼
    뽑는다. X는 칸 안에서 만든 뒤에만 주고받고, 마지막으로 만든 칸 뒤로는 아무 데서나 주고받는다. alt 앞뒤에 다른 프레임도 둔다."""
    rnd = random.Random(seed)
    word = lambda: rnd.choice(WORDS)  # noqa: E731
    parts = [{"name": f"{rnd.choice(NAMES)}{i}", "kind": "actor" if rnd.random() < 0.2 else "lifeline"}
             for i in range(rnd.randint(3, 6))]
    x = rnd.choice(parts)
    x["kind"] = "lifeline"
    others = [p["name"] for p in parts if p is not x]
    messages = []

    def chat(count, names):
        for _ in range(count):
            src, dst = rnd.sample(names, 2)
            messages.append(reply(src, dst, word() if rnd.random() < 0.8 else None) if rnd.random() < 0.4 else call(src, dst, word()))

    chat(rnd.randint(0, 4), others)
    before = len(messages)
    count = rnd.randint(2, 3)
    makes = sorted(rnd.sample(range(count), rnd.randint(2, count)))
    branches = []
    for j in range(count):
        first = len(messages)
        if j in makes:
            chat(rnd.randint(0, 2), others)
            messages.append(make(rnd.choice(others), x["name"], word() if rnd.random() < 0.6 else None))
            chat(rnd.randint(0, 3), others + [x["name"]])
        else:
            chat(rnd.randint(1, 3), others + ([x["name"]] if j > makes[-1] else []))
        branches.append({"condition": "else" if j == count - 1 and rnd.random() < 0.5 else word(),
                         "first": first, "last": len(messages) - 1})
    after = len(messages)
    chat(rnd.randint(0, 4), others + [x["name"]])
    frames = [{"kind": "alt", "branches": branches}]
    for lo, hi in ((0, before), (after, len(messages))):
        if hi > lo and rnd.random() < 0.5:
            a = rnd.randrange(lo, hi)
            frames.append({"kind": rnd.choice(["loop", "opt"]), "first": a, "last": rnd.randrange(a, hi), "condition": word()})
    if rnd.random() < 0.3:
        frames.append({"kind": "ref", "name": word(), "before": rnd.choice([before, after])})
    rnd.shuffle(frames)
    return {"participants": parts, "messages": messages, "frames": frames,
            "notes": [word() for _ in range(rnd.randint(0, 1))]}


def looping_diagram(seed):
    """nested_diagram처럼 부르고 돌려주되, 일하는 쪽(없으면 아무 참여자)이 자기 자신을 자주 부르는 입력. 자기 호출은 짧은 막대로
    끝나 대답을 기다리지 않는다. 액터의 자기 호출은 입력 오류라 뽑지 않는다."""
    rnd = random.Random(seed)
    word = lambda: rnd.choice(WORDS)  # noqa: E731
    n = rnd.randint(1, 5)
    parts = [{"name": f"{rnd.choice(NAMES)}{i}",
              "kind": "actor" if i < n - 1 and rnd.random() < (0.5 if i == 0 else 0.1) else "lifeline"} for i in range(n)]
    names = [p["name"] for p in parts]
    actors = [p["name"] for p in parts if p["kind"] == "actor"]
    waiting = []  # (불린 쪽, 부른 쪽)
    messages = []
    for _ in range(rnd.randint(1, 16)):
        src = waiting[-1][0] if waiting else rnd.choice(names)
        r = rnd.random()
        if src not in actors and r < 0.35:
            messages.append(call(src, src, word()))
        elif waiting and r < 0.6:
            callee, caller = waiting.pop()
            messages.append(reply(callee, caller, word() if rnd.random() < 0.7 else None))
        elif n > 1:
            dst = rnd.choice([x for x in names if x != src])
            messages.append(call(src, dst, word()))
            if dst not in actors or rnd.random() < 0.5:
                waiting.append((dst, src))
    return {"participants": parts, "messages": messages, "frames": random_frames(rnd, len(messages), word),
            "notes": [word() for _ in range(rnd.randint(0, 1))]}


def messages_of(seq):
    """(보내는 쪽, 받는 쪽, 종류) 목록을 메시지로 — 호출·만들기와 반환 둘에 하나는 글자를 단다."""
    return [{"from": s, "to": t, "kind": k, **({"name": WORDS[(i * 5) % len(WORDS)]} if k != "reply" or i % 2 else {})}
            for i, (s, t, k) in enumerate(seq)]


def recreate_variants():
    """같은 참여자 X를 alt 칸마다 다시 만드는 작은 짜임 전부. 참여자 A·B·C 가운데 X는 가운데나 오른쪽이고 A는 액터일 수도 있다.
    칸 둘이면 칸마다 [만들기]·[만들기, 메시지]·[메시지, 만들기](메시지는 세 참여자 사이 호출·반환 전부)에 alt 뒤 A가 X를 부르는지,
    칸 셋이면 첫 칸 [만들기]·[만들기, 메시지], 가운데 칸 메시지 하나, 끝 칸 [만들기]다. 메시지에는 생명선의 자기 호출도 든다. 틀린
    입력(앞 칸 X를 다시 만들기 전에 쓰기 등)은 건너뛴다."""
    names = ("A", "B", "C")
    options = [(s, t, k) for s in names for t in names if s != t for k in ("call", "reply")] + [(s, s, "call") for s in names]
    for x in ("B", "C"):
        makes = [(s, x, "create") for s in names if s != x]
        first = [[c] for c in makes] + [[c, o] for c in makes for o in options]
        two = first + [[o, c] for c in makes for o in options]
        layouts = [(actors, (a, b), tail) for actors in ((), ("A",)) for a, b in itertools.product(two, repeat=2)
                   for tail in ([], [("A", x, "call")])]
        layouts += [((), (a, [o], [c]), []) for a in first for o in options for c in makes]
        for actors, branches, tail in layouts:
            seq = [m for b in branches for m in b] + tail
            spans, k = [], 0
            for b in branches:
                spans.append({"condition": f"c{len(spans)}", "first": k, "last": k + len(b) - 1})
                k += len(b)
            data = {"participants": life(*names, actor=actors), "messages": messages_of(seq),
                    "frames": [{"kind": "alt", "branches": spans}]}
            try:
                yield S.parse(data), data
            except S.InputError:
                continue


def frame_variants(n):
    """메시지 n개에 놓을 수 있는 프레임 배치 전부: 없음, ref 자리마다, loop·opt 범위마다, alt 칸 나누기마다(칸 셋까지), 그리고
    프레임·ref가 잇달아 놓이는 것 하나."""
    yield []
    for k in range(n + 1):
        yield [{"kind": "ref", "name": "Sub", "before": k}]
    for a in range(n):
        for b in range(a, n):
            for kind in ("loop", "opt"):
                yield [{"kind": kind, "first": a, "last": b, "condition": "c"}]
            for r in (1, 2):
                for cuts in itertools.combinations(range(a + 1, b + 1), r):
                    starts, ends = [a, *cuts], [c - 1 for c in cuts] + [b]
                    yield [{"kind": "alt", "branches": [{"condition": f"c{i}", "first": s, "last": e}
                                                        for i, (s, e) in enumerate(zip(starts, ends))]}]
    if n >= 2:
        yield [{"kind": "opt", "first": 0, "last": 0}, {"kind": "ref", "name": "R", "before": 1},
               {"kind": "loop", "first": 1, "last": n - 1}]


def small_diagrams(n_messages, kinds_=("call", "reply", "create"), actor_sets=((), ("A",), ("B",)), frames_of=frame_variants):
    """참여자 셋(액터 자리는 actor_sets)에 메시지 n개의 모든 짝(보내는 쪽·받는 쪽·종류)과 자기 호출, frames_of가 내는 프레임
    배치. 틀린 입력(이미 쓴 참여자를 만들기, 액터의 자기 호출 등)은 건너뛴다."""
    names = ("A", "B", "C")
    options = [(s, t, k) for s in names for t in names if s != t for k in kinds_] + [(s, s, "call") for s in names]
    for actors in actor_sets:
        parts = life(*names, actor=actors)
        for seq in itertools.product(options, repeat=n_messages):
            msgs = messages_of(seq)
            for frames in frames_of(n_messages):
                data = {"participants": parts, "messages": msgs, "frames": frames}
                try:
                    yield S.parse(data), data
                except S.InputError:
                    continue


def some_frames(n):
    """frame_variants 가운데 메시지 셋에 고른 것: 없음, 가운데 ref, 전체 opt, 뒤 둘 loop, alt 칸 둘·셋."""
    yield from ([], [{"kind": "ref", "name": "Sub", "before": 1}], [{"kind": "opt", "first": 0, "last": n - 1}],
                [{"kind": "loop", "first": 1, "last": n - 1, "condition": "c"}],
                [{"kind": "alt", "branches": [{"condition": "a", "first": 0, "last": 0}, {"condition": "else", "first": 1, "last": n - 1}]}],
                [{"kind": "alt", "branches": [{"condition": f"c{i}", "first": i, "last": i} for i in range(n)]}])


def failing(diagrams):
    out = []
    for diagram, data in diagrams:
        found = SC.find(S.layout(diagram))
        if found:
            out.append((data, [f.problem for f in found]))
    return out


@pytest.mark.parametrize("seed", range(400))
def test_random_inputs_pass(seed):
    r = SC.check(S.render(random_diagram(seed), scale=0.5))
    assert r.passed, r.summary()


@pytest.mark.parametrize("seed", [1422, 2819, 6427])
def test_random_inputs_that_once_broke_the_rules(seed):
    # 400 밖에서 겹친 막대 깊이가 같게 나오던 입력(alt 칸에서 이어 가는 막대·반환으로 연 막대가 겹친다)
    assert SC.find(S.layout(S.parse(random_diagram(seed)))) == ()


@pytest.mark.parametrize("seed", range(400))
def test_nested_inputs_pass(seed):
    r = SC.check(S.render(nested_diagram(seed), scale=0.5))
    assert r.passed, r.summary()


@pytest.mark.parametrize("seed", range(400))
def test_recreating_inputs_pass(seed):
    r = SC.check(S.render(recreating_diagram(seed), scale=0.5))
    assert r.passed, r.summary()


@pytest.mark.parametrize("seed", range(400))
def test_looping_inputs_pass(seed):
    r = SC.check(S.render(looping_diagram(seed), scale=0.5))
    assert r.passed, r.summary()


def test_every_small_recreating_diagram_passes():
    cases = list(recreate_variants())
    assert len(cases) > 5000
    assert failing(cases) == []


def test_every_two_message_diagram_passes():
    cases = list(small_diagrams(2))
    assert len(cases) > 8000
    assert failing(cases) == []


def test_every_three_message_call_and_reply_passes():
    cases = list(small_diagrams(3, ("call", "reply"), ((), ("A",)), some_frames))
    assert len(cases) > 15_000
    assert failing(cases) == []


def test_generated_inputs_cover_the_interesting_cases():
    seen = set()
    for seed in range(400):
        for generate in (random_diagram, nested_diagram, recreating_diagram, looping_diagram):
            lay = S.layout(S.parse(generate(seed)))
            loops = [m for m in lay.messages if m.turn is not None]
            seen |= {"self call"} if loops else set()
            seen |= {"self call in a frame"} if any(f.top < m.y and m.back < f.bottom for m in loops for f in lay.frames) else set()
            seen |= {"nested self call"} if any(b.depth >= 2 and b.top == m.back for b in lay.bars for m in loops) else set()
            seen |= {f.fragment.kind for f in lay.frames} | ({"ref"} if lay.refs else set())
            seen |= {"nested"} if any(b.depth for b in lay.bars) else set()
            seen |= {"create"} if any(m.message.kind == "create" for m in lay.messages) else set()
            seen |= {"recreate"} if any(len(p.lives) > 1 for p in lay.participants) else set()
            seen |= {"crossing"} if any(lab.box[0] < p.x < lab.box[2] for m in lay.messages for lab in m.labels
                                        for p in lay.participants) else set()
            seen |= {"actor answers"} if any(m.message.kind == "reply" and p.participant.kind == "actor"
                                             and p.participant.name == m.message.source
                                             for m in lay.messages for p in lay.participants) else set()
    assert seen >= {"loop", "opt", "alt", "ref", "nested", "create", "recreate", "crossing", "actor answers", "self call",
                    "self call in a frame", "nested self call"}


@pytest.mark.parametrize("seed", range(0, 400, 40))
def test_random_inputs_draw(seed):
    d = S.render(random_diagram(seed), scale=0.5)
    assert d.canvas.to_image().size[0] > 0
