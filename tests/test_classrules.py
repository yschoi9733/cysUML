"""클래스도 관계 여섯 가지의 표기 규칙(classdiagram.RULES): 상속은 같은 종류끼리, 고리·자기 자신 금지, 인터페이스가 아닌 것으로
가는 실체화는 알림. 이 관계를 받는 패키지도·컴포넌트도·배치도(deployment diagram)도 같은 규칙을 쓴다."""
import json

import anyio
import pytest
from mcp import Client

from cysuml import activitydiagram, boxcheck, boxdiagram, classcheck
from cysuml import classdiagram as C
from cysuml import componentdiagram as CD
from cysuml import deploymentdiagram as D
from cysuml import packagediagram as P
from cysuml import server, statediagram, usecasediagram
from cysuml.parsing import InputError

ROW = [{"name": "A", "left": 0, "top": 0}, {"name": "B", "left": 300, "top": 0}, {"name": "C", "left": 600, "top": 0}]
SELF_FIX = "make from and to different boxes"
NOTICE_HEAD = "Notice — notation rules: {} (not failures — leave them if they are what you meant)"


def box(name, left, top=0, kind="class"):
    return {"name": name, "left": left, "top": top, "kind": kind}


def el(kind, name, left, top=0, **more):
    return {"kind": kind, "name": name, "left": left, "top": top, **more}


def rel(kind, source, target, **more):
    return {"kind": kind, "from": source, "to": target, **more}


def class_problems(classes, relations):
    with pytest.raises(InputError) as e:
        C.parse({"classes": classes, "relations": relations})
    return e.value.problems


def class_report(classes, relations):
    return classcheck.check(C.render({"classes": classes, "relations": relations}))


def problems(module, elements, relations):
    with pytest.raises(InputError) as e:
        module.parse({"elements": elements, "relations": relations})
    return e.value.problems


def report(module, elements, relations):
    return boxcheck.check(module.render({"elements": elements, "relations": relations}))


# ---------------------------------------------------------------- 상속의 두 끝


@pytest.mark.parametrize("source, target", [("class", "class"), ("abstract", "class"), ("class", "abstract"),
                                            ("interface", "interface"), ("enum", "enum")])
def test_inheritance_between_the_same_kind_reads_and_checks_as_before(source, target):
    r = class_report([box("A", 0, kind=source), box("B", 300, kind=target)], [rel("generalization", "A", "B")])
    assert r.passed and r.notices == () and "notation rules" not in r.summary(), r.summary()


def test_class_inheriting_an_interface_is_an_input_error_that_points_to_realization():
    (p,) = class_problems([box("Circle", 0), box("Shape", 300, kind="interface")], [rel("generalization", "Circle", "Shape")])
    assert p == ("relations[0]: the two ends of the generalization are of different kinds (from 'Circle': 'class', to 'Shape': 'interface') — "
                 "a generalization connects elements of the same kind (class and abstract count as the same kind). If it implements an interface, change kind to 'realization'")


@pytest.mark.parametrize("source, target, tail", [
    ("class", "enum", "Fix from, to or the kind of an element"), ("enum", "abstract", "Fix from, to or the kind of an element"),
    # 인터페이스 -> 클래스·열거형은 실체화를 거꾸로 적었을 수 있다(바꾸면 알림 없이 받아진다)
    ("interface", "class", "If you meant a realization in the opposite direction, swap from and to and change kind to "
                           "'realization'"),
    ("interface", "enum", "If you meant a realization in the opposite direction, swap from and to and change kind to "
                          "'realization'"),
])
def test_inheritance_between_different_kinds_is_an_input_error(source, target, tail):
    (p,) = class_problems([box("A", 0, kind=source), box("B", 300, kind=target)], [rel("generalization", "A", "B")])
    assert p.startswith(f"relations[0]: the two ends of the generalization are of different kinds (from 'A': {source!r}, to 'B': {target!r})")
    assert p.endswith(f"a generalization connects elements of the same kind (class and abstract count as the same kind). {tail}")
    swapped = class_report([box("A", 0, kind=source), box("B", 300, kind=target)], [rel("realization", "B", "A")])
    assert (swapped.notices == ()) == tail.startswith("If you meant a realization in the opposite")


def test_names_never_take_a_particle_whose_form_depends_on_their_last_sound():
    # 영어 이름은 받침을 알 수 없어(Circle은, Shape는) 이름 바로 뒤에 은·는·이·가·을·를을 붙이지 않는다
    classes = [box("Circle", 0), box("Shape", 300), box("Shape2", 600, kind="interface")]
    (p,) = class_problems(classes, [rel("generalization", "Circle", "Shape2")])
    (n,) = class_report(classes[:2], [rel("realization", "Circle", "Shape")]).notices
    for text in (p, n.problem, n.hint):
        assert not any(f"'{name}'{j}" in text for name in ("Circle", "Shape", "Shape2") for j in "은는이가을를")


def test_the_issue_example_now_reports_the_interface_inheriting_a_class():
    # 인터페이스 Shape, 클래스 Circle·Canvas에 Shape -> Circle 상속, Circle -> Shape 실체화, Canvas -> Circle 실체화
    classes = [box("Shape", 150, 0, kind="interface"), box("Circle", 0, 150), box("Canvas", 300, 150)]
    (p,) = class_problems(classes, [rel("generalization", "Shape", "Circle"), rel("realization", "Circle", "Shape"),
                                    rel("realization", "Canvas", "Circle")])
    assert p.startswith("relations[0]: the two ends of the generalization are of different kinds (from 'Shape': 'interface', to 'Circle': 'class')")


# ---------------------------------------------------------------- 자기 자신, 고리


@pytest.mark.parametrize("kind, label", [("generalization", "a relation of kind 'generalization'"), ("realization", "a relation of kind 'realization'")])
@pytest.mark.parametrize("via", [None, [[200, -60], [45, -60], [-60, 24]]])
def test_inheritance_or_realization_to_itself_is_one_input_error(kind, label, via):
    # 꺾는 점이 모자라도 "꺾는 점이 둘 이상" 오류를 함께 내지 않는다 — 꺾는 점을 더해도 그릴 수 없는 관계라서
    more = {} if via is None else {"via": via}
    assert class_problems([box("A", 0)], [rel(kind, "A", "A", **more)]) == (
        f"relations[0]: {label} cannot go from a box to itself — {SELF_FIX}",)


def test_other_relations_to_itself_still_need_two_bends_and_then_draw():
    (p,) = class_problems([box("A", 0)], [rel("dependency", "A", "A")])
    assert "needs at least two bend points (via)" in p
    r = class_report([box("A", 0)], [rel("dependency", "A", "A", via=[[45, -60], [-60, -60], [-60, 24]])])
    assert r.notices == ()


def test_two_classes_inheriting_each_other_are_one_cycle_at_the_first_relation():
    assert class_problems(ROW[:2], [rel("generalization", "A", "B"), rel("generalization", "B", "A")]) == (
        "relations[0]: generalization relations form a cycle ('A' → 'B' → 'A') — an ancestor cannot inherit from its own "
        "descendant. Delete one of the two",)


def test_a_longer_cycle_names_every_class_on_it():
    (p,) = class_problems(ROW, [rel("association", "A", "C"), rel("generalization", "A", "B"),
                                rel("generalization", "B", "C"), rel("generalization", "C", "A")])
    assert p.startswith("relations[1]: generalization relations form a cycle ('A' → 'B' → 'C' → 'A')")


def test_cycles_sharing_classes_are_each_reported_once_by_their_relations():
    # 세 클래스가 서로 상속한다 — 상속마다 가장 짧은 고리(두 클래스끼리)를 찾고, 같은 상속들로 된 고리는 한 번만 알린다
    found = class_problems(ROW, [rel("generalization", "A", "B"), rel("generalization", "B", "C"),
                                 rel("generalization", "C", "A"), rel("generalization", "A", "C"),
                                 rel("generalization", "C", "B"), rel("generalization", "B", "A")])
    assert [p.split(" — ")[0] for p in found] == [
        "relations[0]: generalization relations form a cycle ('A' → 'B' → 'A')",
        "relations[1]: generalization relations form a cycle ('B' → 'C' → 'B')",
        "relations[2]: generalization relations form a cycle ('C' → 'A' → 'C')"]


def test_each_separate_cycle_is_reported():
    classes = ROW + [box("D", 900)]
    found = class_problems(classes, [rel("generalization", "A", "B"), rel("generalization", "B", "A"),
                                     rel("generalization", "C", "D"), rel("generalization", "D", "C")])
    assert [p.split(":")[0] for p in found] == ["relations[0]", "relations[2]"]


def test_multiple_inheritance_and_repeated_lines_are_not_cycles():
    classes = [box("A", 150, 0), box("B", 0, 150), box("C", 300, 150), box("E", 150, 300)]
    d = C.parse({"classes": classes, "relations": [
        rel("generalization", "B", "A"), rel("generalization", "C", "A"), rel("generalization", "E", "B"),
        rel("generalization", "E", "C"), rel("generalization", "B", "A")]})
    assert len(d.relations) == 5 and d.notices == ()


def test_a_wrong_inheritance_is_not_counted_again_in_a_cycle():
    found = class_problems([box("A", 0), box("I", 300, kind="interface")],
                           [rel("generalization", "A", "I"), rel("generalization", "I", "A")])
    assert len(found) == 2 and all("the two ends of the generalization are of different kinds" in p for p in found)


def test_rule_errors_come_together_with_the_other_input_errors():
    found = class_problems(ROW, [rel("generalization", "A", "B"), rel("generalization", "B", "A"),
                                 rel("dependency", "A", "C", navigable="to")])
    assert [p.split(":")[0] for p in found] == ["relations[2].navigable", "relations[0]"]


# ---------------------------------------------------------------- 실체화 알림


def test_realization_to_a_class_draws_and_passes_with_a_notice():
    r = class_report([box("Circle", 0), box("Shape", 300)], [rel("realization", "Circle", "Shape")])
    assert r.passed
    (n,) = r.notices
    assert n.path == "relations[0]" and n.elements == ("Circle", "Shape")
    assert n.problem == "The realization does not go to an interface (to 'Shape': 'class')."
    assert n.hint == ("If you meant a generalization, change kind to 'generalization'; if it implements an interface, change "
                      "'to' to the interface.")
    lines = r.summary().splitlines()
    assert lines[0].startswith("Passed")
    assert lines[1:3] == [NOTICE_HEAD.format(1), f"- relations[0]: {n.problem} {n.hint}"]
    assert lines[3].startswith("Notice — line crossings: 0")
    data = json.loads(json.dumps(r.to_dict(), ensure_ascii=False))
    assert data["notices"] == [{"path": "relations[0]", "elements": ["Circle", "Shape"], "problem": n.problem,
                                "hint": n.hint}]


def test_realization_between_inheritable_kinds_asks_about_inheritance():
    r = class_report([box("A", 0), box("B", 300, kind="abstract")], [rel("realization", "A", "B")])
    (n,) = r.notices
    assert "(to 'B': 'abstract')" in n.problem and n.hint.startswith("If you meant a generalization, change kind to 'generalization'")


def test_realization_hint_never_leads_to_an_input_error():
    # class -> enum은 상속으로 바꾸면 종류가 다른 상속 오류라, 상속을 권하지 않고 실체화를 긋는 자리를 알린다
    r = class_report([box("A", 0), box("B", 300, kind="enum")], [rel("realization", "A", "B")])
    (n,) = r.notices
    assert n.hint == "A realization goes from what implements an interface to the interface — if you meant something else, use a dependency."
    assert "generalization" not in n.hint


def test_realization_made_by_an_interface_has_a_notice_from_its_source():
    same = class_report([box("I", 0, kind="interface"), box("J", 300, kind="interface")], [rel("realization", "I", "J")])
    (n,) = same.notices
    assert n.problem == "The realization starts from an interface (from 'I': 'interface')."
    assert n.hint == "Between interfaces, change kind to 'generalization'."
    turned = class_report([box("Shape", 0, kind="interface"), box("Circle", 300)], [rel("realization", "Shape", "Circle")])
    (n,) = turned.notices
    assert n.problem.startswith("The realization starts from an interface (from 'Shape'")
    assert n.hint.endswith("— if the direction is reversed, swap from and to.")


def test_realization_to_an_interface_has_no_notice():
    r = class_report([box("Circle", 0), box("Shape", 300, kind="interface")], [rel("realization", "Circle", "Shape")])
    assert r.passed and r.notices == () and r.to_dict()["notices"] == []
    assert r.summary().splitlines()[1].startswith("Notice — line crossings")


def test_notices_come_only_after_the_input_is_right():
    # 오류가 있으면 그리지 않으므로 알림도 없다 — 오류만 돌려준다
    found = class_problems(ROW, [rel("realization", "A", "B"), rel("generalization", "B", "B")])
    assert found == (f"relations[1]: a relation of kind 'generalization' cannot go from a box to itself — {SELF_FIX}",)


# ---------------------------------------------------------------- 클래스 관계를 받는 다른 도구


def test_every_tool_that_takes_the_class_relations_checks_their_rules():
    modules = [C, P, CD, D, usecasediagram, statediagram, activitydiagram]
    takers = [m for m in modules if m.SPEC.relations.get("generalization") is C.RELATIONS["generalization"]]
    assert takers == [C, P, CD, D] and all(m.SPEC.rules is C.RULES for m in (C, P, D))
    assert isinstance(CD.SPEC.rules, C.ClassRules) and type(CD.SPEC.rules) is not C.ClassRules


@pytest.mark.parametrize("module", [P, D])
@pytest.mark.parametrize("kind", ["component", "artifact", "node"])
def test_inheritance_between_components_artifacts_or_nodes_of_one_kind_reads(module, kind):
    d = module.parse({"elements": [el(kind, "a", 0), el(kind, "b", 400)], "relations": [rel("generalization", "a", "b")]})
    assert len(d.relations) == 1 and d.notices == ()


@pytest.mark.parametrize("source, target", [("class", "component"), ("component", "node"), ("artifact", "class")])
def test_inheritance_across_element_kinds_is_an_input_error(source, target):
    (p,) = problems(P, [el(source, "a", 0), el(target, "b", 400)], [rel("generalization", "a", "b")])
    assert p.startswith(f"relations[0]: the two ends of the generalization are of different kinds (from 'a': {source!r}, to 'b': {target!r})")


def test_inheritance_into_a_component_points_to_realization():
    (p,) = problems(CD, [el("class", "Impl", 0, 200), el("component", "Api", 0)], [rel("generalization", "Impl", "Api")])
    assert p.endswith(". If a class realizes a component, change kind to 'realization'")


@pytest.mark.parametrize("source, target, problem", [
    ("lollipop", "class", "The realization starts from an interface (from 'a': 'lollipop')."),
    ("package", "interface", "A package ('a') does not realize anything."),
])
def test_realization_made_by_a_ball_or_a_package_has_a_notice(source, target, problem):
    r = report(CD, [el(source, "a", 0), el(target, "b", 300)], [rel("realization", "a", "b")])
    (n,) = r.notices
    assert n.problem == problem


@pytest.mark.parametrize("source", ["artifact", "node", "enum", "component"])
def test_only_classes_realize_components_quietly(source):
    # 아티팩트는 «manifest» 의존으로 컴포넌트를 구현한다 — 클래스·추상 클래스 밖의 실체화는 알리고, 그 상속 오류도 실체화를 권하지 않는다
    elements = [el(source, "a", 0, 250), el("component", "c", 0)]
    (n,) = report(P, elements, [rel("realization", "a", "c")]).notices
    if source == "component":  # 같은 종류끼리는 상속을 뜻했는지 묻는다
        assert n.problem == "The realization does not go to an interface (to 'c': 'component')."
        assert n.hint.startswith("If you meant a generalization, change kind to 'generalization'")
    else:  # 컴포넌트는 실체화가 가는 종류다 — 걸린 것은 하는 쪽 종류다
        assert n.problem == f"The realization starts from a kind that does not realize its to end (from 'a': {source!r}, to 'c': 'component')."
        # «manifest» 의존은 아티팩트일 때만 권한다
        manifest = ("if an artifact implements the component, use a dependency with the stereotype 'manifest'; "
                if source == "artifact" else "")
        assert n.hint == f"Only a class or an abstract class realizes a component — {manifest}if you meant something else, use a dependency."
        (p,) = problems(P, elements, [rel("generalization", "a", "c")])
        assert p.endswith("Fix from, to or the kind of an element")
    assert report(P, [el("abstract", "a", 0, 250), el("component", "c", 0)], [rel("realization", "a", "c")]).notices == ()


@pytest.mark.parametrize("module", [P, CD, D])
def test_icon_notations_count_as_the_kind_they_draw(module):
    # 아이콘 표기(#45)는 같은 요소를 다르게 그린 것 — 기본 표기와 서로 상속하고, 클래스가 아이콘 컴포넌트를 실현해도 알리지 않는다
    for icon, plain in (("component_icon", "component"), ("artifact_icon", "artifact")):
        d = module.parse({"elements": [el(icon, "a", 0), el(plain, "b", 400)], "relations": [rel("generalization", "a", "b")]})
        assert len(d.relations) == 1 and d.notices == ()
    r = report(module, [el("class", "Impl", 250, 0), el("component_icon", "C", 0)], [rel("realization", "Impl", "C")])
    assert r.notices == (), r.summary()


def test_icon_notation_mistakes_name_the_icon_kinds():
    # 종류가 다른 상속 오류는 아이콘 표기도 같은 종류로 친다고 적고, 아이콘 아티팩트가 하는 컴포넌트 실현은 «manifest»를 권한다
    (p,) = problems(P, [el("class", "a", 0), el("component_icon", "c", 400)], [rel("generalization", "a", "c")])
    assert ("(class and abstract count as the same kind, and so do the icon notations (component_icon and artifact_icon) and "
            "their default notations). If a class realizes a component, change kind to 'realization'") in p
    (n,) = report(P, [el("artifact_icon", "a", 0, 250), el("component_icon", "c", 0)], [rel("realization", "a", "c")]).notices
    assert n.problem.startswith("The realization starts from a kind that does not realize its to end (from 'a': 'artifact_icon'")
    assert "stereotype 'manifest'" in n.hint


def test_inheritance_hint_is_left_out_when_inheriting_would_close_a_cycle():
    # B가 이미 A를 상속하는데 A -> B 실체화를 상속으로 바꾸면 고리 오류가 난다 — 그 말 대신 실체화를 지우라고 한다
    (n,) = class_report([box("A", 0), box("B", 300)], [rel("generalization", "B", "A"),
                                                        rel("realization", "A", "B", via=[[45, -60], [345, -60]])]).notices
    assert n.hint == ("The to end ('B') already inherits from the from end ('A'), so a generalization would make a cycle — if it "
                      "implements an interface, change 'to' to the interface; otherwise delete this realization.")
    (n,) = class_report([box("I", 0, kind="interface"), box("J", 300, kind="interface")],
                        [rel("generalization", "J", "I"), rel("realization", "I", "J", via=[[45, -60], [345, -60]])]).notices
    assert n.hint == ("The to end ('J') already inherits from the from end ('I'), so a generalization would make a cycle — delete "
                      "this realization.")


@pytest.mark.parametrize("kind", ["interface", "class"])
def test_mutual_realizations_are_told_to_keep_only_one_as_inheritance(kind):
    # A -> B와 B -> A 실체화를 둘 다 상속으로 바꾸면 고리 오류가 난다 — 둘 가운데 하나만 바꾸라고 한다
    notices = class_report([box("A", 0, kind=kind), box("B", 300, kind=kind)],
                           [rel("realization", "A", "B"), rel("realization", "B", "A", via=[[345, -60], [45, -60]])]).notices
    assert len(notices) == 2
    for n in notices:
        assert ("A realization in the opposite direction also exists — delete one of the two and change the kind of the other to "
            "'generalization'") in n.hint


def test_inheritance_hint_is_left_out_when_the_same_inheritance_already_exists():
    # 같은 from·to의 상속이 이미 있으면 실체화를 상속으로 바꾸라고 하지 않는다(두 선이 겹쳐 그려진다)
    (n,) = class_report([box("A", 0), box("B", 300)], [rel("generalization", "A", "B"),
                                                        rel("realization", "A", "B", via=[[45, -60], [345, -60]])]).notices
    assert n.hint.startswith("A generalization with the same from and to already exists — ") and n.hint.endswith("delete this realization.")


@pytest.mark.parametrize("realization, fix", [
    (("A", "I"), "A realization with the same from and to already exists. Delete this generalization"),
    (("I", "A"), "If it implements an interface, change kind to 'realization'"),  # 거꾸로 가는 실체화는 다른 선이라 바꿔도 된다
])
def test_realization_hint_of_an_inheritance_error_is_left_out_when_that_realization_exists(realization, fix):
    # 클래스 A -> 인터페이스 I 상속을 실체화로 바꾸라고 하되, 같은 실체화가 이미 있으면 선이 겹치니 상속을 지우라고 한다
    found = class_problems([box("A", 0), box("I", 300, kind="interface")],
                           [rel("realization", *realization), rel("generalization", "A", "I")])
    assert found[-1].endswith(fix), found


def test_reversed_realization_hint_is_left_out_when_the_reversed_realization_exists():
    # 인터페이스 I -> 클래스 A 상속은 거꾸로 적은 실체화일 수 있는데, A -> I 실체화가 이미 있으면 상속을 지우라고 한다
    (p,) = class_problems([box("A", 0), box("I", 300, kind="interface")],
                          [rel("realization", "A", "I"), rel("generalization", "I", "A")])
    assert p.endswith("A realization in the opposite direction already exists. Delete this generalization")
    assert p.count(" — ") == 1  # 오류 글과 고치는 법을 가르는 줄표는 하나다


def test_reversed_realization_notice_says_to_delete_when_the_right_one_exists():
    # 컴포넌트 -> 클래스 실체화는 방향이 거꾸로인데, 클래스 -> 컴포넌트 실체화가 이미 있으면 바꾸라고 하지 않고 지우라고 한다
    (n,) = report(CD, [el("component", "K", 0), el("class", "X", 0, 200)],
                  [rel("realization", "X", "K"), rel("realization", "K", "X", via=[[-40, 200], [-40, 0]])]).notices
    assert n.hint.endswith("a realization in the opposite direction already exists. Delete this realization.")


def test_realization_hint_in_tools_with_components_names_component_realization():
    r = report(D, [el("class", "Impl", 0, 250), el("node", "x", 0)], [rel("realization", "Impl", "x")])
    (n,) = r.notices
    assert n.hint == ("A realization goes from what implements an interface to the interface, or from a class to the component "
                      "it realizes — if you meant something else, use a dependency.")


@pytest.mark.parametrize("module", [P, CD, D])
@pytest.mark.parametrize("source, target, end", [("package", "package", "a"), ("class", "package", "b"),
                                                 ("package", "class", "a")])
def test_packages_are_never_an_end_of_inheritance(module, source, target, end):
    assert problems(module, [el(source, "a", 0), el(target, "b", 0, 200)], [rel("generalization", "a", "b")]) == (
        f"relations[0]: a package ({end!r}) cannot be an end of a generalization — draw a relation that ends at a package as a "
        "dependency (put «import» and the like between packages in stereotype)",)


@pytest.mark.parametrize("source, target, end, fix", [
    ("lollipop", "lollipop", "a", "to draw a generalization between interfaces, connect boxes of kind 'interface'"),
    ("interface", "lollipop", "b", "to draw a generalization between interfaces, connect boxes of kind 'interface'"),
    # 원 -> 클래스 상속은 클래스가 원을 구현하는 실체화를 거꾸로 적었을 수 있다
    ("lollipop", "class", "a", "if you meant a realization in the opposite direction, swap from and to and change kind to "
                               "'realization'"),
])
def test_provided_interface_balls_are_never_an_end_of_inheritance(source, target, end, fix):
    assert problems(CD, [el(source, "a", 0), el(target, "b", 300)], [rel("generalization", "a", "b")]) == (
        f"relations[0]: a lollipop ({end!r}) cannot be an end of a generalization — {fix}",)


@pytest.mark.parametrize("source", ["class", "component"])
def test_inheritance_into_a_ball_points_to_realization_which_then_passes_quietly(source):
    elements = [el(source, "Impl", 250), el("lollipop", "Api", 0)]
    (p,) = problems(CD, elements, [rel("generalization", "Impl", "Api")])
    assert p.endswith("cannot be an end of a generalization — if it implements an interface, change kind to 'realization'")
    r = report(CD, elements, [rel("realization", "Impl", "Api")])
    assert r.passed and r.notices == (), r.summary()


def test_a_reversed_class_realization_hint_says_to_swap_the_ends():
    # 컴포넌트 -> 클래스 실체화는 방향만 거꾸로다(클래스가 컴포넌트를 실현) — 의존으로 바꾸라고 하기 전에 방향을 바꾸라고 한다
    (n,) = report(CD, [el("component", "K", 0), el("class", "X", 0, 200)], [rel("realization", "K", "X")]).notices
    assert n.hint.endswith("if the direction is reversed, swap from and to.")


@pytest.mark.parametrize("target", ["package", "lollipop", "interface"])
def test_interface_realization_hint_swaps_ends_only_when_the_swap_passes(target):
    # 인터페이스 -> 클래스는 방향만 거꾸로다. 인터페이스 -> 패키지·원·인터페이스는 바꿔도 다시 걸리므로 바꾸라고 하지 않는다
    swapped = report(CD, [el("interface", "I", 0), el("class", "C", 300)], [rel("realization", "I", "C")]).notices[0]
    assert swapped.hint.endswith("if the direction is reversed, swap from and to.")
    (n,) = report(CD, [el("lollipop", "I", 0), el(target, "X", 300)], [rel("realization", "I", "X")]).notices
    assert "swap from and to" not in n.hint and n.hint.endswith("if you meant something else, use a dependency.")


@pytest.mark.parametrize("target", ["component", "lollipop", "interface"])
def test_realization_to_a_component_or_an_interface_has_no_notice(target):
    # 클래스가 컴포넌트를 실현하는 것은 컴포넌트도 배치 요령이 권하는 맞는 쓰임이다
    r = report(CD, [el("class", "Impl", 250, 0), el(target, "Api", 0)], [rel("realization", "Impl", "Api")])
    assert r.passed and r.notices == (), r.summary()


@pytest.mark.parametrize("module, target", [(P, "package"), (D, "artifact"), (D, "node")])
def test_realization_to_a_package_artifact_or_node_draws_with_a_notice(module, target):
    r = report(module, [el("class", "Impl", 0, 250), el(target, "x", 0)], [rel("realization", "Impl", "x")])
    (n,) = r.notices
    assert n.problem == f"The realization does not go to an interface (to 'x': {target!r})."
    assert n.hint.endswith("— if you meant something else, use a dependency.") and "generalization" not in n.hint
    assert NOTICE_HEAD.format(1) in r.summary()


def test_cycles_are_checked_in_the_other_tools_too():
    (p,) = problems(D, [el("node", "a", 0), el("node", "b", 400)],
                    [rel("generalization", "a", "b"), rel("generalization", "b", "a")])
    assert p.startswith("relations[0]: generalization relations form a cycle ('a' → 'b' → 'a')")


def test_self_inheritance_names_the_element_word_of_the_tool():
    assert problems(P, [el("class", "a", 0)], [rel("generalization", "a", "a")]) == (
        "relations[0]: a relation of kind 'generalization' cannot go from an element to itself — make from and to different "
        "elements",)


# ---------------------------------------------------------------- 도구 설명과 서버


def test_tool_descriptions_state_the_rules_of_the_kinds_the_tool_takes():
    # 규칙·알림 줄은 relations 인자 설명에 있다(관계 필드)
    rel = {m: m.ARGS["relations"] for m in (P, CD, D, usecasediagram)}
    class_rel = server.CLASS_ARGS["relations"]
    assert ('  - Rule: a generalization connects boxes of the same kind (counting as the same kind: "class" and "abstract"; "interface"; '
            '"enum"). A class implementing an interface is a realization.') in class_rel
    assert ('  - Notice: these realizations are drawn, with a notice in the check result (not a failure) — those whose from is "interface", '
            'and those whose to is any other kind than "interface". ') in class_rel
    # 아이콘 표기는 기본 표기와 같은 종류로 묶어 적는다
    assert ('"interface"; "enum"; "component" and "component_icon"; "artifact" and "artifact_icon"; "node"). Kinds that cannot be an end of a '
            'generalization: "package".') in rel[P]
    assert 'Kinds that cannot be an end of a generalization: "package" and "lollipop".' in rel[CD]
    assert ('those whose from is "interface", "lollipop" or "package", and those whose to is any other kind than "interface" or "lollipop" '
            '(except to "component" or "component_icon" from "class" or "abstract").') in rel[CD]
    assert ('those whose from is "interface" or "package", and those whose to is any other kind than "interface" (except to "component" or '
            '"component_icon" from "class" or "abstract").') in rel[D]
    # 흐름 안내(서버 안내문·도구 설명)도 표기 규칙 알림이 불합격이 아니라고 적는다
    assert "relations whose meaning to double-check (notation rules, in tools that have them) and diagram size are notices, not failures" in server.INSTRUCTIONS
    # 자기 자신 금지는 관계 종류(reflexive)에서 꺾는 점 줄에 적는다
    assert ("A relation from a box to itself needs at least two bend points (generalization and realization cannot do this even with bend "
            "points).") in class_rel
    # 인터페이스도 패키지도 받지 않는 도구의 알림 줄도 만든다(지금은 그런 도구가 없다)
    plain = boxdiagram.Spec({k: C.CLASS_SHAPES[k] for k in ("class", "abstract", "enum")}, C.RELATIONS, rules=C.RULES)
    assert "(not a failure) — those whose to is any kind. Check" in C.RULES.guide(plain)
    # 유즈케이스도의 일반화는 클래스도 관계가 아니라 이 규칙을 적지 않는다(유즈케이스도 규칙은 test_usecaserules)
    whole = "\n".join([usecasediagram.TOOL, *usecasediagram.ARGS.values()])  # "없다"는 도구 설명과 인자 설명을 함께 본다
    assert "nherit" not in whole and "ealization" not in whole


def call(name, args):
    async def go():
        async with Client(server.mcp) as c:
            return await c.call_tool(name, args)
    return anyio.run(go)


def test_server_returns_rule_errors_as_input_errors_and_notices_with_the_picture(tmp_path):
    bad = call("draw_class_diagram", {"file_name": "loop", "classes": ROW[:2], "out_dir": str(tmp_path),
                                      "relations": [rel("generalization", "A", "B"), rel("generalization", "B", "A")]})
    assert bad.is_error and bad.content[0].text.startswith("Input error — 1 problem\n- relations[0]: generalization relations form a cycle")
    assert not (tmp_path / "loop.png").exists()
    ok = call("draw_component_diagram", {"file_name": "part", "out_dir": str(tmp_path),
                                         "elements": [el("class", "Impl", 0, 250), el("node", "x", 0)],
                                         "relations": [rel("realization", "Impl", "x")]})
    assert not ok.is_error and (tmp_path / "part.png").exists()
    assert f"{NOTICE_HEAD.format(1)}\n- relations[0]: The realization does not go to an interface (to 'x'" in ok.content[0].text
