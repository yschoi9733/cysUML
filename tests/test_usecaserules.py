"""유즈케이스도의 표기 규칙(usecasediagram.RULES): 액터는 시스템 경계 밖, 연관은 액터와 유즈케이스 사이, 일반화는 같은 종류끼리
고리 없이, «include»·«extend»는 유즈케이스 사이의 의존에만. 모두 입력 오류다."""
import random

import anyio
import pytest
from mcp import Client

from cysuml import boxcheck, guide, server
from cysuml import usecasediagram as U
from cysuml.parsing import InputError
from cysuml.report import sentence

INCLUDE_ONLY = "«include» and «extend» only go on a dependency between use cases"
SAME_SYSTEM = "use cases inside the same system boundary, or both outside any boundary, are not connected by an association"
PICK = U.PICK


def el(kind, name, left, top, **more):
    return {"kind": kind, "name": name, "left": left, "top": top, **more}


def inside(parent, kind, name, left, top, **more):
    return el(kind, name, left, top, **{"in": parent}, **more)


def rel(kind, source, target, **more):
    return {"kind": kind, "from": source, "to": target, **more}


SYSTEM = el("system", "주문 시스템", 200, 0, id="sys")
ORDER = inside("sys", "use_case", "주문한다", 240, 60)
PAY = inside("sys", "use_case", "결제한다", 240, 160)
CUSTOMER = el("actor", "고객", 40, 80, name_side="left")
BANK = el("actor", "은행", 560, 80, name_side="right")
BASE = [SYSTEM, ORDER, PAY, CUSTOMER, BANK]
LOOP = [[0, 0], [0, 10]]  # 자기 자신으로 가는 관계의 꺾는 점


def problems(relations, elements=BASE):
    with pytest.raises(InputError) as e:
        U.parse({"elements": list(elements), "relations": list(relations)})
    return e.value.problems


def reads(relations, elements=BASE):
    d = U.parse({"elements": list(elements), "relations": list(relations)})
    assert d.notices == ()
    return d


# ---------------------------------------------------------------- 이슈의 다섯 경우


ACTOR_INSIDE = [SYSTEM, ORDER, PAY, inside("sys", "actor", "고객", 240, 260)]
ISSUE_CASES = [  # (요소, 관계, 오류, 고치는 법대로 고친 요소, 고친 관계)
    (ACTOR_INSIDE, [rel("association", "고객", "주문한다")],
     "elements[3].in: an actor cannot be inside a system boundary ('sys') — an actor is a person or external system outside the "
     "system. Remove in and place the actor outside the system boundary (to its left or right)",
     BASE, [rel("association", "고객", "주문한다")]),
    (BASE, [rel("generalization", "고객", "주문한다")],
     "relations[0]: the two ends of the generalization are of different kinds (from '고객': 'actor', to '주문한다': 'use_case') — "
     "a generalization connects actors to actors and use cases to use cases. If the actor uses the use case, change kind to 'association'; otherwise delete this "
     "generalization",
     BASE, [rel("association", "고객", "주문한다")]),
    (BASE, [rel("association", "고객", "sys")],
     "relations[0]: an association touches a system boundary (to 'sys': 'system') — an association connects an actor and a use case. Change the "
     f"system boundary end to a use case that the actor uses{U.PICK}; otherwise delete this association",
     BASE, [rel("association", "고객", "주문한다")]),
    (BASE, [rel("association", "주문한다", "결제한다", stereotype="include")],
     f"relations[0].kind: {INCLUDE_ONLY} (this relation is 'association', from '주문한다': 'use_case', to '결제한다': "
     "'use_case'). Change kind to 'dependency' (from is the including side, remove multiplicity and navigable if present — "
     "you may swap from and to to fit the meaning); otherwise delete this relation",
     BASE, [rel("dependency", "주문한다", "결제한다", stereotype="include")]),
    (BASE, [rel("dependency", "고객", "주문한다", stereotype="include")],
     f"relations[0].stereotype: {INCLUDE_ONLY} (this relation is 'dependency', from '고객': 'actor', to '주문한다': 'use_case'). "
     "Connect an actor and a use case with an association without a stereotype. If it is an association, change kind to "
     "'association' and remove the stereotype; if you meant a dependency, remove only the stereotype; otherwise delete this relation",
     BASE, [rel("association", "고객", "주문한다")]),
]


@pytest.mark.parametrize("elements, relations, error, fixed_elements, fixed_relations", ISSUE_CASES)
def test_the_inputs_the_issue_lists_are_input_errors_that_say_where_and_how_to_fix(elements, relations, error,
                                                                                   fixed_elements, fixed_relations):
    assert problems(relations, elements) == (error,)
    reads(fixed_relations, fixed_elements)


def test_rule_errors_come_in_input_order():
    # 고리는 따로 보지만 오류는 입력 순서(요소 다음 관계)로 나온다
    found = problems([rel("dependency", "주문한다", "결제한다", stereotype="include"), rel("association", "고객", "은행"),
                      rel("dependency", "결제한다", "주문한다", stereotype="include"),
                      rel("dependency", "주문한다", "주문한다", stereotype="extend", via=LOOP)], ACTOR_INSIDE[:3] + [
                         ACTOR_INSIDE[3], BANK])
    assert [p.split(":")[0] for p in found] == ["elements[3].in", "relations[0]", "relations[1]", "relations[3]"]


def test_rule_errors_come_together_with_other_input_errors():
    found = problems([rel("generalization", "고객", "주문한다")], [SYSTEM, ORDER, {**PAY, "left": "x"}, ACTOR_INSIDE[3]])
    assert [p.split(":")[0] for p in found] == ["elements[2].left", "elements[3].in", "relations[0]"]
    # 다른 곳이 틀려 읽히지 않은 요소의 관계는 규칙이 보지 않는다(그 요소의 문제는 이미 알렸다)
    found = problems([rel("generalization", "고객", "주문한다")], [*ACTOR_INSIDE[:3], {**ACTOR_INSIDE[3], "left": "x"}])
    assert [p.split(":")[0] for p in found] == ["elements[3].left"]


# ---------------------------------------------------------------- 액터와 시스템 경계


def test_an_actor_inside_a_nested_system_is_an_input_error_and_a_bad_in_is_told_once():
    nested = [SYSTEM, inside("sys", "system", "결제 시스템", 240, 60, id="pay"), inside("pay", "actor", "카드사", 260, 100)]
    (p,) = problems([], nested)
    assert p.startswith("elements[2].in: an actor cannot be inside a system boundary ('pay')")
    # in이 없는 요소를 가리키면 그 오류만 낸다(규칙은 읽힌 시스템 경계만 본다)
    (p,) = problems([], [SYSTEM, inside("nowhere", "actor", "고객", 0, 0)])
    assert p.startswith("elements[1].in: no element has the key 'nowhere'")


@pytest.mark.parametrize("kind, told", [("actor", False), ("use_case", True)])
def test_the_overlap_hint_offers_in_only_for_elements_a_system_may_hold(kind, told):
    # 시스템 경계 칸에 놓였지만 in이 없는 요소 — 액터에게는 in을 권하지 않는다(그러면 입력 오류다)
    d = U.render({"elements": [el("system", "S", 0, 0, id="s", width=600, height=400), inside("s", "use_case", "U", 40, 60),
                               el(kind, "X", 300, 200)]})
    (f,) = [f for f in boxcheck.check(d).failures if f.kind == "box_overlap"]
    assert ("set the in of X to s" in f.hint) is told, f.hint


def test_a_use_case_in_a_system_that_did_not_read_is_not_told_it_is_outside():
    # 경계가 다른 곳이 틀려 읽히지 않았으면 주체를 모르니 유즈케이스끼리 연관 규칙을 보지 않는다(경계의 문제만 알린다)
    found = problems([rel("association", "U1", "U2")],
                     [el("system", "S", 0, 0, id="s", width=-5), inside("s", "use_case", "U1", 20, 40),
                      el("use_case", "U2", 400, 0)])
    assert found == ("elements[0].width: must be between 0 and 1000000 (got -5)",)


def test_a_wrong_in_outside_the_nearest_system_does_not_hide_the_association_rule():
    # 주체는 품은 가장 가까운 경계다 — 그 경계 자신의 in이 틀려도(엔진이 알린다) 그 안 유즈케이스끼리 연관은 본다
    found = problems([rel("association", "주문한다", "결제한다")], [{**SYSTEM, "in": "고객"}, ORDER, PAY, CUSTOMER])
    assert [p.split(":")[0] for p in found] == ["elements[0].in", "relations[0]"]
    assert found[1].startswith("relations[0]: an association connects use cases inside the same system boundary ('sys')")


def test_an_in_pointing_at_an_element_that_holds_nothing_is_told_once():
    # 품을 수 없는 요소를 가리킨 in은 엔진이 알린다 — 액터 규칙도, 유즈케이스끼리 연관 규칙도 덧붙이지 않는다
    elements = [*BASE, inside("주문한다", "actor", "직원", 0, 300), inside("고객", "use_case", "문의한다", 0, 400),
                el("use_case", "환불한다", 600, 300)]
    found = problems([rel("association", "문의한다", "환불한다")], elements)
    assert [p.split(":")[0] for p in found] == ["elements[5].in", "elements[6].in"]
    assert all("cannot hold elements" in p for p in found), found


# ---------------------------------------------------------------- 일반화


OUTSIDE = el("use_case", "문의한다", 0, 300)  # 시스템 경계 밖의 유즈케이스
OTHER_SYSTEM = el("system", "결제 시스템", 700, 0, id="pay")


@pytest.mark.parametrize("source, target, fix, fixed", [
    ("고객", "sys", "Change the system boundary end to an actor", ("고객", "은행")),
    ("sys", "은행", "Change the system boundary end to an actor", ("고객", "은행")),
    ("문의한다", "sys", "Change the system boundary end to a use case", ("문의한다", "주문한다")),
])
def test_a_system_is_never_an_end_of_a_generalization(source, target, fix, fixed):
    assert problems([rel("generalization", source, target)], [*BASE, OUTSIDE]) == (
        f"relations[0]: a system boundary ('sys') cannot be an end of a generalization — a generalization connects actors to actors and use cases to use cases. {fix}{PICK}; "
        "otherwise delete this generalization",)
    reads([rel("generalization", *fixed)], [*BASE, OUTSIDE])


def test_generalization_between_systems_is_an_input_error():
    (p,) = problems([rel("generalization", "pay", "sys")], [*BASE, OTHER_SYSTEM])
    assert p == ("relations[0]: a system boundary ('pay', 'sys') cannot be an end of a generalization — a generalization connects actors to actors and use cases to use cases. "
                 f"Make from and to both actors or both use cases{PICK}; otherwise delete this generalization")


def test_generalization_between_an_actor_and_a_use_case_already_joined_says_to_delete_it():
    assert problems([rel("association", "주문한다", "고객"), rel("generalization", "주문한다", "고객")]) == (
        "relations[1]: the two ends of the generalization are of different kinds (from '주문한다': 'use_case', to '고객': 'actor') — "
        "a generalization connects actors to actors and use cases to use cases. An association between the two ends already exists. Delete this generalization",)


def test_generalization_to_itself_is_refused_even_with_bend_points():
    assert problems([rel("generalization", "고객", "고객", via=LOOP)]) == (
        "relations[0]: a relation of kind 'generalization' cannot go from an element to itself — make from and to different "
        "elements",)


def test_generalization_loops_are_told_once_per_loop():
    assert problems([rel("generalization", "고객", "은행"), rel("generalization", "은행", "고객")]) == (
        "relations[0]: generalization relations form a cycle ('고객' → '은행' → '고객') — an ancestor cannot become a child of its "
        "own descendant. Delete one of the two",)
    three = [*BASE, inside("sys", "use_case", "환불한다", 480, 160)]
    (p,) = problems([rel("generalization", "주문한다", "결제한다"), rel("generalization", "결제한다", "환불한다"),
                     rel("generalization", "환불한다", "주문한다")], three)
    assert p.startswith("relations[0]: generalization relations form a cycle ('주문한다' → '결제한다' → '환불한다' → '주문한다')")


DEPENDENCY_ON_SYSTEM = "— do not connect any relation to a system boundary (the boundary draws the scope of the system). "


@pytest.mark.parametrize("relation, elements, ends, fix, fixed", [
    (rel("dependency", "고객", "sys"), BASE, "to 'sys': 'system'",
     "If the actor uses a use case, change kind to 'association' and change the system boundary end to that use case; if you "
     "meant a dependency, change only the system boundary end to a use case",
     rel("association", "고객", "주문한다")),
    # 다른 stereotype을 달아도 같다 — stereotype은 어느 관계에든 달지만 시스템 경계는 관계의 끝이 되지 않는다
    (rel("dependency", "sys", "은행", stereotype="trace"), BASE, "from 'sys': 'system'",
     "If the actor uses a use case, change kind to 'association' and change the system boundary end to that use case; if you "
     "meant a dependency, change only the system boundary end to a use case",
     rel("association", "결제한다", "은행")),
    (rel("dependency", "문의한다", "sys"), [*BASE, OUTSIDE], "to 'sys': 'system'",
     "Change the system boundary end to an actor or a use case", rel("dependency", "문의한다", "주문한다")),
    (rel("dependency", "sys", "pay"), [*BASE, OTHER_SYSTEM], "from 'sys': 'system', to 'pay': 'system'",
     "Make from and to actors or use cases", None),
])
def test_a_dependency_touching_a_system_is_an_input_error(relation, elements, ends, fix, fixed):
    assert problems([relation], elements) == (
        f"relations[0]: a dependency touches a system boundary ({ends}) {DEPENDENCY_ON_SYSTEM}{fix}{PICK}; otherwise delete this "
        "dependency",)
    if fixed is not None:
        reads([fixed], elements)


def test_include_on_an_association_between_use_cases_of_different_subjects_may_just_drop_the_stereotype():
    # 주체가 다른 유즈케이스끼리는 연관을 받으니 stereotype만 빼도 된다
    other = [OTHER_SYSTEM, inside("pay", "use_case", "승인한다", 740, 60)]
    (p,) = problems([rel("association", "결제한다", "승인한다", stereotype="include")], [*BASE, *other])
    assert p.endswith("; if you meant an association, remove the stereotype; otherwise delete this relation")
    reads([rel("association", "결제한다", "승인한다")], [*BASE, *other])
    (p,) = problems([rel("dependency", "고객", "sys")])
    reads([rel("dependency", "고객", "주문한다")])  # 액터에서 유즈케이스로 가는 의존은 받는다


def test_a_system_depending_on_itself_with_include_is_told_to_go():
    # 액터의 자기 의존은 stereotype만 빼면 받지만, 시스템 경계는 자기 자신과도 잇지 않는다
    (p,) = problems([rel("dependency", "sys", "sys", stereotype="include", via=LOOP)])
    assert p.startswith("relations[0]: ") and p.endswith("). Delete this relation from an element to itself")


@pytest.mark.parametrize("relation", [rel("association", "고객", "고객", via=LOOP), rel("association", "주문한다", "주문한다"),
                                      rel("association", "주문한다", "주문한다", stereotype="extend", via=LOOP)])
def test_an_association_to_itself_is_refused_by_its_kind_even_without_bend_points(relation):
    # 유즈케이스도에서 자기 자신 연관은 늘 틀렸다(액터끼리이거나 같은 주체의 유즈케이스끼리) — 꺾는 점을 달라고 먼저 하지 않는다
    assert problems([relation]) == ("relations[0]: a relation of kind 'association' cannot go from an element to itself — make from and to different "
                               "elements",)


def test_a_loop_with_the_same_relation_twice_is_told_to_remove_all_of_them():
    found = problems([rel("generalization", "고객", "은행"), rel("generalization", "고객", "은행", via=[[100, 0], [100, 50]]),
                      rel("generalization", "은행", "고객")])
    assert found == ("relations[0]: generalization relations form a cycle ('고객' → '은행' → '고객') — an ancestor cannot become "
                     "a child of its own descendant. Delete every relation in one direction ('고객' → '은행': 2, '은행' → '고객': 1)",)
    (p,) = problems([rel("generalization", "고객", "은행"), rel("generalization", "고객", "은행", via=[[100, 0], [100, 50]]),
                     rel("generalization", "은행", "카드사"), rel("generalization", "카드사", "고객")], [*BASE, CARD])
    assert p.endswith("an ancestor cannot become a child of its own descendant. Pick one from–to pair in the cycle and delete every "
                      "generalization with that from and to (some pairs have more than one generalization)")


def test_generalization_between_actors_or_between_use_cases_reads():
    reads([rel("generalization", "은행", "고객"), rel("generalization", "결제한다", "주문한다")])


# ---------------------------------------------------------------- 연관


def test_association_touching_a_system_names_the_system_ends():
    assert problems([rel("association", "sys", "pay")], [*BASE, OTHER_SYSTEM]) == (
        "relations[0]: an association touches a system boundary (from 'sys': 'system', to 'pay': 'system') — an association connects an actor and a use case. "
        f"Make from and to an actor and a use case{PICK}; otherwise delete this association",)
    (p,) = problems([rel("association", "문의한다", "sys")], [*BASE, OUTSIDE])
    assert p.endswith(f"Change the system boundary end to an actor that uses the use case{PICK}; otherwise delete this association")
    reads([rel("association", "문의한다", "고객")], [*BASE, OUTSIDE])


CARD = el("actor", "카드사", 560, 200, name_side="right")


@pytest.mark.parametrize("relations, fix", [
    ([rel("association", "고객", "은행")],
     "If one actor is a kind of the other, change kind to 'generalization' (from is the child, re"
     "move multiplicity and navigable if present — you may swap from and to to fit the meaning); otherwise delete this association"),
    ([rel("generalization", "고객", "은행"), rel("association", "은행", "고객")],
     "As a generalization, it would form a cycle ('은행' → '고객' → '은행'); with from and to swapped, a generalization with the "
     "same from and to already exists. Delete this association"),
    # 일반화로 바꾸면 여러 단계 고리가 된다
    ([rel("generalization", "고객", "은행"), rel("generalization", "은행", "카드사"), rel("association", "카드사", "고객")],
     "If one actor is a kind of the other, change kind to 'generalization' (from is the child, remove multiplicity and navigable "
     "if present — not as given; swap from and to: as a generalization, it would form a cycle ('카드사' → '고객' → '은행' → "
     "'카드사')); otherwise delete this association"),
])
def test_association_between_actors_is_an_input_error(relations, fix):
    (p,) = problems(relations, [*BASE, CARD])
    i = len(relations) - 1
    a, b = relations[-1]["from"], relations[-1]["to"]
    assert p == (f"relations[{i}]: an association connects two actors (from '{a}': 'actor', to '{b}': 'actor') — an actor connects to use cases with associations. "
                 f"{fix}")


# ---------------------------------------------------------------- 고치는 법끼리(앞 오류의 고치는 법이 만들 관계를 본다)


SAME_AHEAD = "a generalization with the same from and to would come from the fix for relations[0]"  # 앞 오류가 두 방향을 다 권했다


@pytest.mark.parametrize("second, fix", [
    (rel("association", "은행", "고객"), f"{sentence(SAME_AHEAD)}. Delete this association"),
    # 액터 사이 의존은 받으니 stereotype만 빼라고 하고, 일반화는 고리가 되어 권하지 않는다
    (rel("dependency", "은행", "고객", stereotype="include"),
     f"Generalization is not an option ({SAME_AHEAD}). If you meant a dependency, remove the stereotype; otherwise delete this "
     "relation"),
    (rel("generalization", "은행", "고객", stereotype="include"), f"{sentence(SAME_AHEAD)}. Delete this relation"),
])
def test_a_later_error_on_the_same_two_actors_is_not_offered_what_an_earlier_fix_offered(second, fix):
    first, then = problems([rel("association", "고객", "은행"), second])
    assert first.endswith("change kind to 'generalization' (from is the child, remove multiplicity and navigable if present — "
                          "you may swap from and to to fit the meaning); otherwise delete this association")
    assert then.endswith(f" {fix}")
    reads([rel("generalization", "고객", "은행")])


def test_errors_whose_fixes_would_close_a_loop_of_three_are_told_to_go():
    found = problems([rel("association", "고객", "은행"), rel("association", "은행", "카드사"), rel("association", "카드사", "고객")],
                     [*BASE, CARD])
    ends = ["— an actor connects to use cases with associations. If one actor is a kind of the other, change kind to 'generalization' (from is the "
            "child, remove multiplicity and navigable if present — you may swap from and to to fit the meaning); otherwise delete this "
            "association"] * 2 + [
        "— an actor connects to use cases with associations. As a generalization, it would form a cycle ('카드사' → '고객' → '은행' → '카드사' — "
        "once the fix for relations[0] and relations[1] is applied); with from and to swapped, as a generalization, it would "
        "form a cycle ('고객' → '카드사' → '은행' → '고객' — once the fix for relations[1] and relations[0] is applied). Delete this "
        "association"]
    assert len(found) == 3 and all(p.endswith(end) for p, end in zip(found, ends)), found
    found = problems([rel("association", "고객", "은행"), rel("association", "은행", "카드사"),
                      rel("generalization", "카드사", "고객")], [*BASE, CARD])
    assert found[1].endswith("not as given; swap from and to: as a generalization, it would form a cycle ('은행' → '카드사' → '고객' "
                             "→ '은행' — once the fix for relations[0] is applied)); otherwise delete this association")
    reads([rel("generalization", "고객", "은행"), rel("generalization", "카드사", "고객")], [*BASE, CARD])


def test_two_fixes_that_would_make_the_same_association_are_not_both_given():
    first, then = problems([rel("generalization", "고객", "주문한다"), rel("dependency", "고객", "주문한다", stereotype="include")])
    assert first.endswith("change kind to 'association'; otherwise delete this generalization")
    assert then.endswith(". Connect an actor and a use case with an association without a stereotype. Association is not an "
                         "option (an association between the two ends would come from the fix for relations[0]). If you meant a "
                         "dependency, remove only the stereotype; otherwise delete this relation")


def test_two_use_case_generalizations_with_extend_the_other_way_round_get_one_fix():
    first, then = problems([rel("generalization", "주문한다", "결제한다", stereotype="extend"),
                            rel("generalization", "결제한다", "주문한다", stereotype="extend")])
    assert first.endswith("). If it is an «extend», change kind to 'dependency'; if you meant a generalization, remove the "
                          "stereotype; otherwise delete this relation")
    # 거꾸로 가는 «extend»도, 일반화도 앞 것의 고치는 법과 고리가 된다
    assert then.endswith("). Dependency is not an option (as an «extend» dependency, it would form a cycle ('결제한다' → '주문한다' "
                         "→ '결제한다' — once the fix for relations[0] is applied)). Generalization is not an option (as a "
                         "generalization, it would form a cycle ('결제한다' → '주문한다' → '결제한다' — once the fix for relations[0] "
                         "is applied)). Delete this relation")


def test_two_use_case_associations_the_other_way_round_do_not_become_includes_of_each_other():
    first, then = problems([rel("association", "주문한다", "결제한다"), rel("association", "결제한다", "주문한다")])
    assert first.endswith("If it is an «include» or an «extend», change kind to 'dependency' (remove multiplicity and navigable if present) and set stereotype to 'include' or "
                          "'extend' (from is the including or extending side — you may swap from and to to fit the meaning); otherwise delete this "
                          "association")
    # 앞 것이 두 방향을 다 권했으니(뜻에 맞게 뒤집어도 되게) 거꾸로 쓴 같은 연관에는 권할 것이 없다
    same = "and the same from and to would come from the fix for relations[0]"
    assert then.endswith(f"«include» is not an option (a dependency with stereotype «include» {same}). «extend» is not an option "
                         f"(a dependency with stereotype «extend» {same}). Delete this association")


def test_the_same_relation_twice_is_not_offered():
    first, then = problems([rel("association", "고객", "은행"), rel("association", "고객", "은행")])
    assert then.endswith(" A generalization with the same from and to would come from the fix for relations[0]. Delete this association")


# ---------------------------------------------------------------- 유즈케이스끼리 연관


def test_association_between_use_cases_of_one_subject_is_an_input_error():
    change = "change kind to 'dependency' (remove multiplicity and navigable if present) and set stereotype to"
    # «include»·«extend» 밖의 stereotype이 있으면 그 뜻대로 kind만 바꾸는 법도 권한다
    assert problems([rel("association", "주문한다", "결제한다", stereotype="trace")]) == (
        "relations[0]: an association connects use cases inside the same system boundary ('sys') (from '주문한다': 'use_case', to "
        f"'결제한다': 'use_case') — {SAME_SYSTEM}. If it is an «include», {change} 'include' (from is the including side — "
        f"you may swap from and to to fit the meaning); if it is an «extend», {change} 'extend' (from is the extending side — you may swap from and to to fit the meaning); "
        "if you meant a dependency with stereotype 'trace', change only kind to 'dependency' (remove multiplicity and navigable if present); "
        "otherwise delete this association",)
    reads([rel("dependency", "주문한다", "결제한다", stereotype="trace")])
    bare = [el("use_case", "A", 0, 0), el("use_case", "B", 300, 0)]
    (p,) = problems([rel("association", "A", "B")], bare)
    assert p.startswith("relations[0]: an association connects use cases outside any system boundary")
    reads([rel("dependency", "A", "B", stereotype="extend")], bare)


@pytest.mark.parametrize("other", [rel("dependency", "결제한다", "주문한다"), rel("generalization", "주문한다", "결제한다")])
def test_association_between_use_cases_joined_by_another_kind_is_told_to_become_a_dependency(other):
    # 다른 관계와 선이 포개지는 것은 검사가 알리고 꺾는 점으로 푼다 — 지우라고 하지 않는다
    (p,) = problems([other, rel("association", "주문한다", "결제한다")])
    assert p.endswith(f"{SAME_SYSTEM}. If it is an «include» or an «extend», change kind to 'dependency' (remove multiplicity and navigable if present) and set stereotype to "
                      "'include' or 'extend' (from is the including or extending side — you may swap from and to to fit the meaning); otherwise "
                      "delete this association")


def test_association_between_use_cases_already_included_may_only_extend():
    (p,) = problems([rel("dependency", "주문한다", "결제한다", stereotype="include"), rel("association", "주문한다", "결제한다")])
    assert p.endswith("«include» is not an option (a dependency with stereotype «include» and the same from and to already exists; with from "
                      "and to swapped, as an «include» dependency, it would form a cycle ('결제한다' → '주문한다' → '결제한다')). If "
                      "it is an «extend», change kind to 'dependency' (remove multiplicity and navigable if present) and set stereotype to 'extend' (from is the extending side — "
                      "you may swap from and to to fit the meaning); otherwise delete this association")
    (p,) = problems([rel("dependency", "주문한다", "결제한다", stereotype="extend"), rel("association", "주문한다", "결제한다")])
    assert p.endswith(f"{SAME_SYSTEM}. «extend» is not an option (a dependency with stereotype «extend» and the same from and to already "
                      "exists; with from and to swapped, as an «extend» dependency, it would form a cycle ('결제한다' → '주문한다' → "
                      "'결제한다')). If it is an «include», change kind to 'dependency' (remove multiplicity and navigable if present) and set stereotype to 'include' (from is the "
                      "including side — you may swap from and to to fit the meaning); otherwise delete this association")


def test_association_between_use_cases_that_can_become_neither_tells_both_reasons():
    (p,) = problems([rel("dependency", "결제한다", "주문한다", stereotype="include"),
                     rel("dependency", "주문한다", "결제한다", stereotype="extend"), rel("association", "주문한다", "결제한다")])
    assert p.endswith(f"{SAME_SYSTEM}. «include» is not an option (as an «include» dependency, it would form a cycle ('주문한다' "
                      "→ '결제한다' → '주문한다'); with from and to swapped, a dependency with stereotype «include» and the same from and to already "
                      "exists). «extend» is not an option (a dependency with stereotype «extend» and the same from and to already exists; with from "
                      "and to swapped, as an «extend» dependency, it would form a cycle ('결제한다' → '주문한다' → '결제한다')). Delete "
                      "this association")


def test_the_same_use_case_association_twice_is_offered_a_dependency_once():
    first, then = problems([rel("association", "주문한다", "결제한다"), rel("association", "주문한다", "결제한다")])
    assert first.endswith("set stereotype to 'include' or 'extend' (from is the including or extending side — you may swap from and to to fit the meaning); "
                          "otherwise delete this association")
    assert then.endswith(f"{SAME_SYSTEM}. «include» is not an option (a dependency with stereotype «include» and the same from and to would come "
                         "from the fix for relations[0]). «extend» is not an option (a dependency with stereotype «extend» and the same from and to "
                         "would come from the fix for relations[0]). Delete this association")


def test_association_between_use_cases_that_would_close_an_include_loop_may_include_only_the_other_way():
    three = [*BASE, inside("sys", "use_case", "환불한다", 480, 160)]
    (p,) = problems([rel("dependency", "결제한다", "환불한다", stereotype="include"),
                     rel("dependency", "환불한다", "주문한다", stereotype="include"), rel("association", "주문한다", "결제한다")], three)
    # 주문한다가 결제한다를 포함하면 고리지만, 결제한다가 주문한다를 포함하는 것은 된다
    assert p.endswith(f"{SAME_SYSTEM}. If it is an «include», change kind to 'dependency' (remove multiplicity and navigable if present) and set stereotype to 'include' (from is "
                      "the including side — not as given; swap from and to: as an «include» dependency, it would form a cycle ('주문한다' "
                      "→ '결제한다' → '환불한다' → '주문한다')); if it is an «extend», change kind to 'dependency' (remove multiplicity and navigable if present) and set stereotype to "
                      "'extend' (from is the extending side — you may swap from and to to fit the meaning); otherwise delete this association")
    reads([rel("dependency", "결제한다", "환불한다", stereotype="include"), rel("dependency", "환불한다", "주문한다", stereotype="include"),
           rel("dependency", "결제한다", "주문한다", stereotype="include")], three)


@pytest.mark.parametrize("relation, fixed", [
    (rel("association", "주문한다", "결제한다", to_multiplicity="1", navigable="to"),
     rel("dependency", "주문한다", "결제한다", stereotype="include")),
    (rel("association", "고객", "은행", from_multiplicity="*"), rel("generalization", "고객", "은행")),
    (rel("association", "주문한다", "결제한다", stereotype="include", navigable="to"),
     rel("dependency", "주문한다", "결제한다", stereotype="include")),
])
def test_turning_an_association_into_another_kind_says_to_drop_its_multiplicity_and_navigable(relation, fixed):
    # 다중도·navigable은 연관만 받는다 — 빼라고 하지 않으면 고치는 법을 따른 입력이 다시 걸린다
    (p,) = problems([relation])
    assert "remove multiplicity and navigable if present" in p, p
    reads([fixed])
    with pytest.raises(InputError):  # 빼지 않고 종류만 바꾸면 다시 걸린다
        U.parse({"elements": BASE, "relations": [{**relation, "kind": fixed["kind"], **(
            {"stereotype": fixed["stereotype"]} if "stereotype" in fixed else {})}]})


def test_association_between_use_cases_of_different_subjects_reads():
    # 서로 다른 시스템 경계 안이거나, 하나만 경계 안이면 주체가 다르다
    other = [el("system", "결제 시스템", 700, 0, id="pay"), inside("pay", "use_case", "승인한다", 740, 60),
             el("use_case", "문의한다", 0, 300)]
    reads([rel("association", "결제한다", "승인한다"), rel("association", "문의한다", "주문한다")], [*BASE, *other])


def test_association_between_an_actor_and_a_use_case_reads_both_ways():
    reads([rel("association", "고객", "주문한다"), rel("association", "결제한다", "은행", navigable="to")])


# ---------------------------------------------------------------- «include»·«extend»


REFUND = inside("sys", "use_case", "환불한다", 480, 160)


@pytest.mark.parametrize("relations, fix", [
    ([rel("generalization", "주문한다", "결제한다", stereotype="extend")],
     "If it is an «extend», change kind to 'dependency'; if you meant a generalization, remove the stereotype; otherwise "
     "delete this relation"),
    # 일반화로 두면 고리가 된다
    ([rel("generalization", "결제한다", "환불한다"), rel("generalization", "환불한다", "주문한다"),
      rel("generalization", "주문한다", "결제한다", stereotype="extend")],
     "Generalization is not an option (as a generalization, it would form a cycle ('주문한다' → '결제한다' → '환불한다' → "
     "'주문한다')). If it is an «extend», change kind to 'dependency'; otherwise delete this relation"),
    # 막힌 까닭을 모두 적는다
    ([rel("generalization", "결제한다", "주문한다"), rel("dependency", "주문한다", "결제한다", stereotype="include"),
      rel("generalization", "주문한다", "결제한다", stereotype="include")],
     "Dependency is not an option (a dependency with stereotype «include» and the same from and to already exists). Generalization is not "
     "an option (as a generalization, it would form a cycle ('주문한다' → '결제한다' → '주문한다')). Delete this relation"),
    ([rel("dependency", "주문한다", "결제한다", stereotype="include"),
      rel("association", "주문한다", "결제한다", stereotype="include")],
     "A dependency with stereotype «include» and the same from and to already exists; with from and to swapped, as an «include» dependency, "
     "it would form a cycle ('결제한다' → '주문한다' → '결제한다'). Delete this relation"),
    # 종류·stereotype이 다른 관계와 선이 포개지는 것은 꺾는 점으로 푼다
    ([rel("dependency", "주문한다", "결제한다", stereotype="trace"),
      rel("association", "주문한다", "결제한다", stereotype="include")],
     "Change kind to 'dependency' (from is the including side, remove multiplicity and navigable if present — you may swap from and to to fit the meaning); "
     "otherwise delete this relation"),
    ([rel("association", "결제한다", "주문한다", stereotype="include")],
     "Change kind to 'dependency' (from is the including side, remove multiplicity and navigable if present — you may swap from and to to fit the meaning); "
     "otherwise delete this relation"),
    ([rel("association", "고객", "주문한다", stereotype="Include")],
     "Connect an actor and a use case with an association without a stereotype. Remove the stereotype"),
    ([rel("association", "고객", "주문한다"), rel("association", "고객", "주문한다", stereotype="include")],
     "Connect an actor and a use case with an association without a stereotype. An association between the two ends already "
     "exists. Delete this relation"),
    ([rel("association", "고객", "주문한다"), rel("dependency", "고객", "주문한다", stereotype="include")],
     "Connect an actor and a use case with an association without a stereotype. Association is not an option (an association "
     "between the two ends already exists). If you meant a dependency, remove only the stereotype; otherwise delete this relation"),
    ([rel("dependency", "고객", "sys", stereotype="include")],
     "Connect an actor and a use case with an association without a stereotype. Change the system boundary end to a use case "
     f"that the actor uses{PICK}, change kind to 'association' and remove the stereotype; otherwise delete this relation"),
    ([rel("association", "sys", "은행", stereotype="extend")],
     "Connect an actor and a use case with an association without a stereotype. Change the system boundary end to a use case "
     f"that the actor uses{PICK} and remove the stereotype; otherwise delete this relation"),
    # 액터의 자기 의존은 받으니 stereotype만 빼도 된다
    ([rel("dependency", "고객", "고객", stereotype="include", via=LOOP)], "If you meant a dependency, remove the stereotype; otherwise delete this relation"),
    ([rel("generalization", "고객", "은행", stereotype="include")], "If you meant a generalization between actors, remove the stereotype; otherwise delete this relation"),
    ([rel("generalization", "은행", "고객"), rel("generalization", "고객", "은행", stereotype="include")],
     "As a generalization, it would form a cycle ('고객' → '은행' → '고객'). Delete this relation"),
    ([rel("dependency", "고객", "은행", stereotype="include")],
     "If you meant a dependency, remove the stereotype; if one actor is a kind of the other, remove the stereotype and change "
     "kind to 'generalization' (from is the child); otherwise delete this relation"),
])
def test_include_and_extend_off_a_dependency_between_use_cases_is_one_input_error(relations, fix):
    (p,) = problems(relations, [*BASE, REFUND])  # 관계 하나에는 오류 하나 — 시스템 경계에 닿는 연관도 «include»·«extend» 오류만 낸다
    i = len(relations) - 1
    ends = (relations[-1]["from"], relations[-1]["to"])
    # 고칠 곳: 경계가 끼면 관계 자리, 유즈케이스끼리면 kind, 그 밖에는 stereotype
    where = "" if "sys" in ends else ".kind" if set(ends) <= {"주문한다", "결제한다", "환불한다"} else ".stereotype"
    assert p.startswith(f"relations[{i}]{where}: {INCLUDE_ONLY} (this relation is {relations[-1]['kind']!r}, ")
    assert p.endswith(f"). {fix}")


def test_a_use_case_including_itself_is_an_input_error():
    assert problems([rel("dependency", "주문한다", "주문한다", stereotype="include", via=LOOP)]) == (
        "relations[0]: a use case cannot include itself («include») — delete this relation",)
    assert problems([rel("dependency", "주문한다", "주문한다", stereotype="extend", via=LOOP)]) == (
        "relations[0]: a use case cannot extend itself («extend») — delete this relation",)
    reads([rel("dependency", "주문한다", "주문한다", stereotype="trace", via=LOOP)])


def test_include_loops_are_input_errors():
    assert problems([rel("dependency", "주문한다", "결제한다", stereotype="include"),
                     rel("dependency", "결제한다", "주문한다", stereotype="Include")]) == (
        "relations[0]: «include» relations form a cycle ('주문한다' → '결제한다' → '주문한다') — a use case cannot include a use "
        "case that includes it. Delete one of the two",)
    (p,) = problems([rel("dependency", "주문한다", "결제한다", stereotype="include"),
                     rel("dependency", "결제한다", "환불한다", stereotype="include"),
                     rel("dependency", "환불한다", "주문한다", stereotype="include")], [*BASE, REFUND])
    assert p.endswith("cannot include a use case that includes it. Delete one «include» in the cycle")
    # «extend»끼리 고리도 막는다(서로 확장하는 뜻이 성립하지 않는다) — «include»와 «extend»가 섞인 고리는 받는다
    assert problems([rel("dependency", "주문한다", "결제한다", stereotype="extend"),
                     rel("dependency", "결제한다", "주문한다", stereotype="extend")]) == (
        "relations[0]: «extend» relations form a cycle ('주문한다' → '결제한다' → '주문한다') — a use case cannot extend a use case "
        "that extends it. Delete one of the two",)
    reads([rel("dependency", "주문한다", "결제한다", stereotype="include"), rel("dependency", "결제한다", "주문한다", stereotype="extend")])


@pytest.mark.parametrize("relation, fix, fixed", [
    (rel("dependency", "문의한다", "sys", stereotype="include"),
     f"Change the system boundary end to a use case{PICK}; otherwise delete this relation",
     rel("dependency", "문의한다", "주문한다", stereotype="include")),
    (rel("association", "문의한다", "sys", stereotype="include"),
     f"Change the system boundary end to a use case{PICK} and change kind to 'dependency' (remove multiplicity and navigable if "
     "present); otherwise delete this relation",
     rel("dependency", "문의한다", "주문한다", stereotype="include")),
    (rel("dependency", "pay", "sys", stereotype="extend"), f"Make from and to use cases{PICK}; otherwise delete this relation",
     rel("dependency", "문의한다", "주문한다", stereotype="extend")),
    (rel("association", "고객", "sys", stereotype="include"),
     "Connect an actor and a use case with an association without a stereotype. Change the system boundary end to a use case "
     f"that the actor uses{PICK} and remove the stereotype; otherwise delete this relation",
     rel("association", "고객", "주문한다")),
])
def test_include_touching_a_system_is_fixed_by_the_kind_of_the_other_end(relation, fix, fixed):
    elements = [*BASE, OUTSIDE, OTHER_SYSTEM]
    (p,) = problems([relation], elements)
    assert p.startswith("relations[0]: ") and p.endswith(f"). {fix}")  # 경계가 끼면 고칠 곳은 경계 쪽 끝이다
    reads([fixed], elements)


def test_include_extend_and_other_stereotypes_read_where_they_belong():
    reads([rel("dependency", "주문한다", "결제한다", stereotype="include"),
           rel("dependency", "결제한다", "주문한다", stereotype="extend"),
           rel("association", "고객", "주문한다", stereotype="communicate"),
           rel("dependency", "고객", "주문한다", stereotype="use"),
           rel("generalization", "은행", "고객", stereotype="human")])


# ---------------------------------------------------------------- 도구 설명과 서버


def test_tool_description_states_the_rules():
    lines = "\n".join(U.ARGS.values()).splitlines()  # 규칙은 인자 설명(elements의 in 줄, relations의 규칙 줄)에 있다
    for line in ['  - in: key of the system boundary that holds this element. See "Elements inside elements (nesting)". Rule: an actor is a '
                 "person or an external system outside the system, so an actor inside a system boundary (in) is an input error.",
                 "  - Rule: connect no relation to a system boundary — it draws the scope of the system, so a relation of any kind with a "
                 "system boundary at an end is an input error.",
                 "  - Rule: an association connects an actor and a use case. An association between actors, or between use cases inside the "
                 "same system boundary or both outside any boundary, is an input error (between use cases in different system boundaries, "
                 "or with only one of them inside a boundary, it is accepted).",
                 "  - Rule: a generalization connects actors to actors and use cases to use cases. A generalization between different "
                 "kinds, or one that forms a cycle (the parent of A is B and the parent of B is A, also over several steps), is an input "
                 "error.",
                 '  - Rule: a relation with stereotype "include" or "extend" («include», «extend») must be a dependency between use cases — '
                 'unlike "any relation can have one" under "Common input (keys and names)" in elements, on any other relation it is an input '
                 "error. Other stereotypes go on any relation. An «include» or «extend» from a use case to itself, and a cycle of «include» or of "
                 "«extend» (A includes or extends B, and B in turn A, also over several steps), are input errors too (a cycle that mixes "
                 "«include» and «extend» is accepted)."]:
        assert line in lines, line
    assert "any relation can have one" in guide.new_input(U.SPEC)  # 위 규칙이 인용하는 말
    assert ("A relation from an element to itself needs at least two bend points (association and generalization cannot do this even with "
            "bend points)." in U.ARGS["relations"])
    # 규칙은 in만 본다 — 자리(경계 밖)는 배치 요령이 말한다
    assert "- Put actors outside the system boundary on its left and right" in U.TIPS


def test_server_returns_rule_errors_as_input_errors(tmp_path):
    async def go():
        async with Client(server.mcp) as c:
            return await c.call_tool("draw_use_case_diagram", {
                "file_name": "bad", "out_dir": str(tmp_path), "elements": ACTOR_INSIDE,
                "relations": [rel("association", "고객", "주문한다")]})
    result = anyio.run(go)
    assert result.is_error and not (tmp_path / "bad.png").exists()
    assert result.content[0].text == f"Input error — 1 problem\n- {ISSUE_CASES[0][2]}"


def test_the_drawing_and_check_of_inputs_that_keep_the_rules_are_as_before():
    r = boxcheck.check(U.render({"elements": BASE, "relations": [rel("association", "고객", "주문한다"),
                                                                 rel("dependency", "주문한다", "결제한다", stereotype="include"),
                                                                 rel("association", "결제한다", "은행")]}))
    assert r.notices == () and "notation rules" not in r.summary()


# ---------------------------------------------------------------- 고치는 법을 모두 따르면 읽힌다


def _random_input(rng):
    elements = [SYSTEM, el("system", "결제 시스템", 900, 0, id="pay")]
    elements += [inside(rng.choice(["sys", "pay"]), "use_case", f"U{i}", 0, 0) for i in range(rng.randint(2, 5))]
    elements += [el("use_case", f"O{i}", 0, 0) for i in range(rng.randint(0, 2))]
    elements += [el("actor", f"A{i}", 0, 0) for i in range(rng.randint(1, 4))]
    keys = {e.get("id", e["name"]): e for e in elements}
    relations = []
    for _ in range(rng.randint(1, 8)):
        a, b = rng.sample(list(keys), 2)
        if keys[a].get("in") == b or keys[b].get("in") == a:  # 품은 경계와 그 안의 유즈케이스는 엔진이 막는다
            continue
        r = rel(rng.choice(["association", "dependency", "generalization"]), a, b)
        if (st := rng.choice([None, None, "include", "extend", "Include", "trace"])) is not None:
            r["stereotype"] = st
        relations.append(r)
    return elements, relations


@pytest.mark.parametrize("pick", [0, -1])
def test_following_any_offered_fix_of_every_error_reads(monkeypatch, pick):
    """오류마다 고치는 법이 권한 관계 가운데 하나로 바꾸고(권한 것이 없으면 지우고) 다시 읽으면 오류가 없다 — 앞 오류의 고치는 법이
    만들 관계와 겹치거나 고리를 이루는 것은 권하지 않기 때문이다. pick 0은 권한 첫 관계, -1은 마지막 관계다(두 방향을 권했으면
    from·to를 바꾼 쪽 — "뜻에 맞게 from·to를 바꿔도 된다"). 처음부터 고리가 있는 입력은 뺀다(그 고치는 법은 사람이 고른다)."""
    offered: dict[str, list[tuple]] = {}
    add = U._Plan.add

    def logged(self, edge, origin=None):
        if origin is not None:
            offered.setdefault(origin, []).append(edge)
        add(self, edge, origin)

    monkeypatch.setattr(U._Plan, "add", logged)
    rng, checked = random.Random(42), 0
    for _ in range(600):
        elements, relations = _random_input(rng)
        offered.clear()
        try:
            U.parse({"elements": elements, "relations": relations})
            continue
        except InputError as e:
            found = e.problems
        if any("relations form a cycle" in p or "cannot include itself" in p or "cannot extend itself" in p for p in found):
            continue
        assert all(p.startswith("relations[") for p in found), found  # 요소 오류는 이 생성기가 만들지 않는다
        bad = {int(p.split("]")[0].split("[")[1]) for p in found}
        fixed = [r for i, r in enumerate(relations) if i not in bad]
        same = [U._same((r["kind"], r["from"], r["to"], r.get("stereotype", "").casefold() or None)) for r in fixed]
        for path, edges in offered.items():
            edge = edges[pick]
            assert U._same(edge) not in same, (relations, path)  # 같은 관계가 둘이면 선이 포개진다
            same.append(U._same(edge))
            kind, a, b, stereotype = edge
            fixed.append(rel(kind, a, b, **({"stereotype": stereotype} if stereotype else {})))
        U.parse({"elements": elements, "relations": fixed})
        checked += 1
    assert checked > 200
