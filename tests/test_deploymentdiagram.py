"""배치도(deployment diagram): 노드 안에 두기, 통신 경로(화살촉 없는 연관), «deploy», 노드 안의 노드, 자리 잡기 요령의 수치."""
import math
import re
import string

import pytest

from cysuml import boxcheck as K
from cysuml import boxdiagram as B
from cysuml import deploymentdiagram as D
from cysuml import guide
from cysuml.canvas import Line, Text
from cysuml.parsing import InputError
from cysuml.shapes import DEPTH, NODE
from cysuml.text import text_width


def el(kind, name, left, top, **more):
    return {"kind": kind, "name": name, "left": left, "top": top, **more}


def inside(parent, kind, name, left, top, **more):
    return el(kind, name, left, top, **{"in": parent}, **more)


def rel(kind, source, target, **more):
    return {"kind": kind, "from": source, "to": target, **more}


def path(source, target, **more):
    return rel("association", source, target, **more)


def deploy(source, target, **more):
    return rel("dependency", source, target, stereotype="deploy", **more)


def https(source, target, **more):
    return path(source, target, name="HTTPS", **more)


def draw(elements, relations=()):
    return D.render({"elements": list(elements), "relations": list(relations)})


def report(elements, relations=()):
    return K.check(draw(elements, relations))


def kinds(r):
    return [f.kind for f in r.failures]


def placed(drawing, key):
    return drawing.layout.by_key[key]


def device(name, left, top, **more):
    return el("node", name, left, top, stereotype="device", **more)


# 노드 넷: PC·Web·App(안에 실행 환경 노드)·DB. 스테레오타입을 단 노드라 안의 요소는 top + 66부터 둔다
FOUR = [device("PC", 0, 0), inside("PC", "component", "Browser", 20, 66),
        device("Web Server", 240, 0), inside("Web Server", "artifact", "index.html", 260, 66),
        device("App Server", 480, 0), el("node", "JVM", 500, 66, stereotype="executionEnvironment", **{"in": "App Server"}),
        inside("JVM", "component", "OrderService", 520, 132), inside("JVM", "artifact", "order.jar", 520, 240),
        device("DB Server", 800, 0), inside("DB Server", "artifact", "orders.db", 820, 66)]
PATHS = [path("PC", "Web Server", name="HTTPS"), path("Web Server", "App Server", name="HTTP"),
         path("App Server", "DB Server", name="JDBC"),
         rel("dependency", "order.jar", "OrderService", stereotype="manifest")]


# ---------------------------------------------------------------- 이슈의 확인 넷


def test_four_nodes_with_components_and_artifacts_inside_and_paths_between_pass():
    r = report(FOUR, PATHS)
    assert r.passed, r.summary()


def test_deploy_from_a_component_or_artifact_outside_onto_a_node_passes():
    d = draw([el("artifact", "shop.war", 20, 0), el("component", "Batch", 300, 0),
              device("Server", 0, 140, width=400), inside("Server", "component", "Api", 20, 206)],
             [deploy("shop.war", "Server"), deploy("Batch", "Server")])
    assert K.check(d).passed, K.check(d).summary()
    for drawn in d.drawn:  # 점선 화살표, 이름 자리에 «deploy»
        assert drawn.line.dash is not None and [h for h in drawn.heads if isinstance(h, Line)]
        assert [t.text for t in drawn.labels[0]] == ["«deploy»"]


@pytest.mark.parametrize("target", ["Docker", "Server"])
def test_deploy_from_an_element_inside_a_node_to_that_node_is_an_input_error(target):
    # 노드 안에 두는 표기와 «deploy»를 한 그림에 섞어 쓸 수는 있어도, 안에 둔 요소에서 그 요소를 품은 노드나 그 바깥 노드로 긋지는 않는다
    elements = [device("Server", 0, 0), el("node", "Docker", 20, 66, stereotype="executionEnvironment", **{"in": "Server"}),
                inside("Docker", "artifact", "app.jar", 40, 132)]
    with pytest.raises(InputError, match="do not connect an element to the elements inside it"):
        draw(elements, [deploy("app.jar", target)])
    assert "do not draw it from an element inside a node to that node (or to a node that holds that node)" in D.ARGS["elements"]  # 표기 절


def test_node_inside_a_node_passes():
    r = report([device("Server", 0, 0), el("node", "Docker", 20, 66, stereotype="executionEnvironment", **{"in": "Server"}),
                el("node", "Tomcat", 40, 132, stereotype="executionEnvironment", **{"in": "Docker"}),
                inside("Tomcat", "component", "Api", 60, 198), inside("Docker", "artifact", "app.jar", 340, 198)],
               [deploy("app.jar", "Tomcat")])
    assert r.passed, r.summary()


def test_path_through_a_node_it_does_not_connect_and_the_element_inside_fails():
    # PC에서 DB Server로 곧게 가는 경로가 사이의 Web Server와 그 안의 index.html을 지난다
    elements = [device("PC", 0, 0, height=180), device("Web Server", 240, 0, height=180),
                inside("Web Server", "artifact", "index.html", 260, 66), device("DB Server", 480, 0, height=180)]
    r = report(elements, [path("PC", "DB Server")])
    through = [f.elements[1] for f in r.failures if f.kind == "line_through_box"]
    assert through == ["Web Server", "index.html"] and not r.passed


def test_path_into_a_nested_node_through_a_sibling_element_fails():
    # App 안 JVM으로 가는 경로는 끝을 품은 App은 지나도 되지만, 그 안의 다른 요소 Cache를 지나면 불합격이다
    r = report([el("node", "PC", 0, 60), el("node", "App", 200, 0), inside("App", "component", "Cache", 220, 52),
                inside("App", "node", "JVM", 380, 52), inside("JVM", "component", "Svc", 400, 104)],
               [path("PC", "JVM", name="RMI")])
    assert [(f.kind, f.elements) for f in r.failures] == [("line_through_box", ("PC->JVM", "Cache"))]


# ---------------------------------------------------------------- 통신 경로와 표기


def test_communication_path_has_no_arrowhead_unless_navigable_says_so():
    nodes = [el("node", "A", 0, 0), el("node", "B", 300, 0)]
    plain, = draw(nodes, [path("A", "B", name="HTTPS")]).drawn
    assert plain.heads == () and plain.line.dash is None
    one_way, = draw(nodes, [path("A", "B", navigable="to")]).drawn
    assert [h for h in one_way.heads if isinstance(h, Line)]
    assert '"to", "from", "both" or "none" (default)' in D.ARGS["relations"] and guide.relation_fields(D.SPEC) == D.ARGS["relations"]
    # 기본 방향은 도구 전체에 걸리므로(클래스끼리 이은 연관도 화살촉 없이 그린다) 표기 절이 그것을 알린다
    classes, = draw([el("class", "Order", 0, 0), el("class", "Customer", 200, 0)], [path("Order", "Customer")]).drawn
    assert classes.heads == () and "the same goes for association, aggregation and composition between classes" in D.ARGS["elements"]


def test_path_takes_a_name_and_a_stereotype_on_the_line():
    d = draw([el("node", "A", 0, 0), el("node", "B", 300, 0)], [path("A", "B", name="HTTPS", stereotype="internet")])
    assert [t.text for t in d.drawn[0].labels[0]] == ["«internet»", "HTTPS"]
    assert K.check(d).passed


def test_node_kinds_are_stereotypes_above_the_name_on_the_same_shape():
    d = draw([device("PC", 0, 0), el("node", "JVM", 200, 0, stereotype="executionEnvironment")])
    texts = [(t.text, t.bold) for t in d.canvas.records if isinstance(t, Text)]
    assert texts == [("«device»", False), ("PC", True), ("«executionEnvironment»", False), ("JVM", True)]
    assert placed(d, "PC").shape is placed(d, "JVM").shape is NODE


def test_takes_the_elements_of_the_package_tool_and_nothing_else():
    # 패키지도·컴포넌트도와 함께 받는 공용 요소 종류(아이콘 표기 두 종류 포함) 그대로다 — 다른 도구의 종류가 섞이면 걸린다
    assert set(D.SPEC.shapes) == {"class", "abstract", "interface", "enum", "package", "component", "artifact", "component_icon",
                                  "artifact_icon", "node"}
    with pytest.raises(InputError) as e:
        draw([el("usecase", "U", 0, 0)])
    assert [p.split(":")[0] for p in e.value.problems] == ["elements[0].kind"]


# ---------------------------------------------------------------- 자리 잡기 요령의 수치


def test_nodes_in_a_row_with_the_same_top_and_height_get_straight_paths():
    # App Server는 안의 JVM에 맞춰 늘어나 다른 노드보다 높다 — 결과의 높이를 다른 노드의 height로 주면 경로가 곧다
    slanted = draw(FOUR, PATHS)
    assert any(len({y for _, y in r.points}) > 1 for r in slanted.layout.relations[:3])
    tallest = placed(slanted, "App Server").height
    same = [{**e, "height": tallest} if e["kind"] == "node" and "in" not in e else e for e in FOUR]
    straight = draw(same, PATHS)
    assert all(len({y for _, y in r.points}) == 1 for r in straight.layout.relations[:3])
    assert K.check(straight).passed
    assert "give nodes in one row the same top and height, and nodes in one column the same left and width" in D.TIPS
    assert "and again whenever a node grows" in D.TIPS


def test_nodes_stacked_in_a_column_with_the_same_left_and_width_get_a_straight_path():
    # 위아래로 쌓은 두 노드는 이름 길이가 달라 폭이 달라 경로가 비스듬하다 — 넓은 쪽 폭을 다른 노드의 width로 주면 곧다
    column = [device("PC", 0, 0), device("Application Server", 0, 200)]
    slanted = draw(column, [path("PC", "Application Server")])
    assert len({x for x, _ in slanted.layout.relations[0].points}) > 1
    widest = max(placed(slanted, k).width for k in ("PC", "Application Server"))
    straight = draw([{**e, "width": widest} for e in column], [path("PC", "Application Server")])
    assert len({x for x, _ in straight.layout.relations[0].points}) == 1 and K.check(straight).passed


@pytest.mark.parametrize("node, top", [(el("node", "N", 0, 0), 52), (device("N", 0, 0), 66),
                                       (el("node", ["App", "Server"], 0, 0, id="N", stereotype="device"), 80)])
def test_element_inside_a_node_starts_14px_lower_for_each_name_line(node, top):
    # 이름 한 줄 노드는 top + 52, 스테레오타입이나 이름 줄이 하나 늘 때마다 14px 아래부터 둔다
    assert report([node, inside("N", "component", "C", 20, top)]).passed
    (f,) = report([node, inside("N", "component", "C", 20, top - 14)]).failures
    assert f.kind == "inner_off_area"
    assert "Inner elements start at top + 52 of a node with a one-line name, and 14px lower" in D.NOTATION
    assert "(top + 66 in a «device» node, top + 80 in a «device» node with a two-line name)" in D.NOTATION


OUTER = [device("App Server", 0, 0),
         el("node", "Tomcat", 20, 66, stereotype="executionEnvironment", **{"in": "App Server"}),
         inside("Tomcat", "component", "Svc", 40, 132)]


def size_of(element):
    p = placed(draw([element]), element.get("id", element["name"]))
    return p.width, p.height


def internet(*names):
    """«internet» 스테레오타입과 이름 줄(names)을 단 통신 경로 — 선 글자가 1 + 이름 줄 수만큼의 줄이다."""
    def make(source, target, **more):
        return path(source, target, stereotype="internet", name=list(names), **more)
    return make


LABELS = {  # 선 글자 → (선 만들기, 줄)
    "deploy": (deploy, ("«deploy»",)),
    "https": (https, ("HTTPS",)),
    "two-lines": (internet("HTTPS"), ("«internet»", "HTTPS")),
    "three-lines": (internet("HTTPS", "port 443"), ("«internet»", "HTTPS", "port 443")),
}


SIDE_GAP, VERTICAL_GAP = 80, 60  # 요령의 요소 사이 기본 간격(가로·세로)


def test_tips_send_from_outside_a_node_with_room_for_the_label():
    assert "start at about 80px sideways and 60px down" in D.TIPS and "for lines across a node or package border, see Room for labels in elements" in D.TIPS
    assert guide.LABEL_ROOM in D.NOTATION
    assert "so keep the outside element far enough from the outermost of them for that label" in D.NOTATION
    assert ("to the left or right, at least the width of the longest label line + 15px; above or below, at least the number of label lines × 15 + the "
            "width of the longest label line ÷ 4 + 25px." in guide.LABEL_ROOM)
    assert "A one-line «deploy» actually fits in the usual 80px sideways or 60px down" in D.NOTATION


def basic_gap(side):
    return VERTICAL_GAP if side == "below" else SIDE_GAP


def estimate(s):
    """표기 절의 선 글자 폭 어림: 영문·숫자·ASCII 기호 한 글자 11px(W·@·%는 14px), 한글 12px, 그 밖의 글자 14px."""
    def one(c):
        if c.isascii():
            return 14 if c in "W@%" else 11
        return 12 if "가" <= c <= "힣" else 14
    return sum(one(c) for c in s)


def drawable(c):
    try:
        text_width(c)
    except ValueError:  # 함께 넣은 글꼴에 없는 글자 — 도구는 입력 오류로 돌려준다
        return False
    return True


def test_label_width_estimate_of_the_tip_is_an_upper_bound_for_every_character():
    # 글자마다 상한이라 어떤 선 글자든 어림이 실제 폭 이상이다(대문자 프로토콜 이름 AMQP·MQTT·CORBA·WWW 등과 한자·가나·화살표도).
    # 함께 넣은 글꼴에 없는 글자는 도구가 입력 오류로 돌려주므로 보지 않는다
    others = [chr(c) for r in ((0xA0, 0x100), (0x2010, 0x2060), (0x2190, 0x2200), (0x3041, 0x30FF), (0x4E00, 0x9FFF),
                               (0xFF01, 0xFF5F)) for c in range(*r)]
    chars = ([c for c in string.printable if c.isprintable()] + ["«", "»"] + [chr(c) for c in range(0xAC00, 0xD7A4)]
             + [c for c in others if c.isprintable() and drawable(c)])
    assert [c for c in chars if text_width(c) > estimate(c)] == []
    for label in ("«deploy»", "«internet»", "HTTPS", "AMQP", "MQTT", "SMTP", "SOAP", "CORBA", "WWW", "user@host",
                  "100%", "port 443", "웹 소켓", "애플리케이션", "gRPC → 日本 キュー"):
        assert text_width(label) <= estimate(label), label
    assert ("at 11px per ASCII letter, digit or symbol (14px for W, @ and %), 12px per Korean character and 14px per other character"
            in guide.LABEL_ROOM)


def label_room(side, lines, measure=text_width):
    """표기 절의 간격: 옆이면 가장 긴 줄의 글자 폭(measure로 잰다) + 15, 아래·위면 줄 수 × 15 + 가장 긴 줄의 글자 폭 ÷ 4 + 25."""
    w = max(measure(s) for s in lines)
    return w + 15 if side in ("left", "right") else 15 * len(lines) + w / 4 + 25


def sender_at(outer, sender, side, gap, end="Tomcat", offset=20):
    """가장 바깥 노드의 side 쪽으로 gap 떨어진 자리에 둔 sender. 옆이면 sender의 top을 끝 요소 윗변 + offset에, 아래면 left를 끝 요소
    왼변 + offset에 둔다(요령대로 끝 요소 높이·가로 자리 안)."""
    d = draw(outer)
    o, i = placed(d, outer[0]["name"]).rect, placed(d, end).rect
    w, _ = size_of(sender)
    left, top = {"left": (o[0] - gap - w, i[1] + offset), "right": (o[2] + gap, i[1] + offset),
                 "below": (i[0] + offset, o[3] + gap)}[side]
    return {**sender, "left": left, "top": top}


def sent_from(outer, sender, side, gap, make, end="Tomcat", offset=20):
    """sender_at 자리에서 끝 요소 end로 make 선을 그은 검사 결과."""
    return report([sender_at(outer, sender, side, gap, end, offset), *outer], [make(sender["name"], end)])


def moved_off_the_middle(drawing):
    """선 하나뿐인 그림에서 이름 글자가 가운데(선 위 가운데 자리 — 가장 긴 구간의 가운데 — 나 선 옆 가운데 후보 둘)가 아닌 자리에
    놓였는지."""
    (r,) = drawing.layout.relations
    (label,) = r.labels
    longest = max(range(len(r.points) - 1), key=lambda k: math.dist(r.points[k], r.points[k + 1]))
    middle = tuple((a + b) / 2 for a, b in zip(r.points[longest], r.points[longest + 1]))
    return (label.x, label.y) != pytest.approx(middle) and (label.x, label.y) not in B.name_spots(r.points, label.lines)


def middle_only(monkeypatch):
    """선을 따라 더 볼 자리(선 옆 slide_spots·선 위 on_spots)를 없애 이름 글자를 가운데에만 둔다 — 선 위 가운데 자리가 빈
    자리면 거기, 아니면 선 옆 가운데 후보다."""
    monkeypatch.setattr(B, "slide_spots", lambda points, lines: iter(()))
    monkeypatch.setattr(B, "on_spots", lambda points, lines: iter(()))


@pytest.mark.parametrize("label", LABELS)
def test_line_into_a_nested_node_from_above_crosses_the_outer_name_but_not_from_the_side_or_below(label):
    make, lines = LABELS[label]
    sender = el("artifact", "order.war", 60, -140)
    r = report([sender, *OUTER], [make("order.war", "Tomcat")])
    assert ("line_through_name", ("order.war->Tomcat", "App Server")) in [(f.kind, f.elements) for f in r.failures]
    for side in ("left", "right", "below"):
        r = sent_from(OUTER, sender, side, basic_gap(side), make)
        assert r.passed, (side, r.summary())


# 세 겹: App Server 안 Docker 안 Tomcat 안 Svc
DEEP = [device("App Server", 0, 0),
        el("node", "Docker", 20, 66, stereotype="executionEnvironment", **{"in": "App Server"}),
        el("node", "Tomcat", 40, 132, stereotype="executionEnvironment", **{"in": "Docker"}),
        inside("Tomcat", "component", "Svc", 60, 198)]


@pytest.mark.parametrize("outer, end", [(OUTER, "Svc"), (DEEP, "Tomcat"), (DEEP, "Svc")])
@pytest.mark.parametrize("label", ["deploy", "two-lines"])
def test_side_or_below_sender_reaches_a_deeper_end_at_the_basic_spacing(outer, end, label):
    # 끝 요소가 노드 안 노드의 요소이거나 더 깊어도, 보내는 요소를 끝 요소 높이·가로 자리에 두고 가장 바깥 노드와 기본 간격만큼
    # 띄우면 합격한다(끝을 품은 노드들의 이름도 지나지 않고, 선 글자는 선을 따라 노드 테두리를 비킨다)
    make, lines = LABELS[label]
    sender = el("artifact", "a.war", 0, 0)
    for side in ("left", "right", "below"):
        for offset in (0, 20):
            r = sent_from(outer, sender, side, basic_gap(side), make, end, offset)
            assert r.passed, (side, offset, r.summary())
    assert "beside the outermost node with its own top between the top and bottom edges of the end element" in D.TIPS
    assert "below that node with its own left between the left and right sides of the end element" in D.TIPS


def test_side_sender_picks_the_side_with_nothing_in_the_way():
    # Server 안에 A(왼쪽)와 B(오른쪽). 왼쪽에서 B로 보내면 선이 A를 지나고, 길이 빈 오른쪽·아래에서 보내면 합격한다
    server = [device("Server", 0, 0), inside("Server", "artifact", "A", 20, 66), inside("Server", "artifact", "B", 200, 66)]
    sender = el("artifact", "x.war", 0, 0)
    r = sent_from(server, sender, "left", SIDE_GAP, deploy, "B")
    assert ("line_through_box", ("x.war->B", "A")) in [(f.kind, f.elements) for f in r.failures]
    for side in ("right", "below"):
        assert sent_from(server, sender, side, basic_gap(side), deploy, "B").passed, side
    assert "with no other element between the node border and the end element" in D.TIPS


def test_bend_from_above_does_not_reach_a_deeper_end():
    # 꺾는 점 처방은 끝 요소가 가장 바깥 노드 바로 안의 노드일 때만 통한다. 더 깊으면 안쪽 노드(Tomcat) 이름을 지난다
    sender = above(OUTER, el("artifact", "w", 0, 0), -50, VERTICAL_GAP)
    assert report([sender, *OUTER], [deploy("w", "Tomcat", via=tip_bend(OUTER, sender))]).passed
    r = report([sender, *OUTER], [deploy("w", "Svc", via=tip_bend(OUTER, sender))])
    assert ("line_through_name", ("w->Svc", "Tomcat")) in [(f.kind, f.elements) for f in r.failures]
    assert "if a line from outside ends at a node directly inside the outermost node" in D.NOTATION
    assert "If the line ends deeper, do not put the sending element above" in D.NOTATION


@pytest.mark.parametrize("name, label, left", [("order.war", "deploy", 286), ("w", "two-lines", 297)])
def test_sender_near_the_top_right_corner_moves_20px_off_the_bevel(name, label, left):
    # 바깥 노드(오른변 260) 오른쪽 위에서 꺾는 점으로 가는 선이 45°쯤이면 오른쪽 위 모서리의 비스듬한 두께 띠 선을 따라간다.
    # 보내는 요소를 어느 쪽으로든 20px 옮기면 합격한다
    make, lines = LABELS[label]

    def sent(at):
        sender = above(OUTER, el("artifact", name, 0, 0), at, VERTICAL_GAP)
        return report([sender, *OUTER], [make(name, "Tomcat", via=tip_bend(OUTER, sender))])
    assert ("line_along_container", (f"{name}->Tomcat", "App Server")) in [(f.kind, f.elements) for f in sent(left).failures]
    assert sent(left - 20).passed and sent(left + 20).passed
    assert "slanted line of the depth bands at that corner, move the sending element about 20px sideways" in D.NOTATION


LONG = {  # 기본 간격(가로 80px)보다 넓은 선 글자 → (선 만들기, 줄)
    "env": (lambda s, t, **more: rel("dependency", s, t, stereotype="executionEnvironment", **more), ("«executionEnvironment»",)),
    "korean": (lambda s, t, **more: path(s, t, name="주문 서버 배포 경로", **more), ("주문 서버 배포 경로",)),
    "two-long": (lambda s, t, **more: path(s, t, stereotype="executionEnvironment", name="HTTPS", **more),
                 ("«executionEnvironment»", "HTTPS")),
}


@pytest.mark.parametrize("outer", [OUTER, DEEP], ids=["one-deep", "three-deep"])
@pytest.mark.parametrize("label", [*LABELS, *LONG])
@pytest.mark.parametrize("side", ["left", "right", "below"])
def test_sender_with_room_for_the_label_passes_and_a_long_label_needs_more_than_the_basic_spacing(outer, label, side):
    # 표기 절의 간격(옆이면 가장 긴 줄의 글자 폭 + 15px, 아래면 줄 수 × 15 + 글자 폭 ÷ 4 + 25px)이면 보내는 요소를 끝 요소 변의 어디에
    # 두든 합격한다(아래에서 비스듬한 선은 넓은 글자가 구간 방향으로 더 차지한다). 80px보다 넓은 글자는 옆에서 기본 간격만 띄우면
    # 글자가 들어갈 빈 자리가 없어 불합격이다
    make, lines = {**LABELS, **LONG}[label]
    sender = el("artifact", "a.war", 0, 0)
    end = placed(draw(outer), "Tomcat").rect
    edge = end[3] - end[1] if side != "below" else end[2] - end[0]
    for offset in range(0, int(edge) + 1, 30):
        for measure in (text_width, estimate):  # 그리기 전에 어림한 폭으로 띄워도(더 넓다) 합격한다
            r = sent_from(outer, sender, side, label_room(side, lines, measure), make, offset=offset)
            assert r.passed, (offset, measure.__name__, r.summary())
    if label in LONG and side != "below":
        assert set(kinds(sent_from(outer, sender, side, SIDE_GAP, make))) == {"text_on_box"}


@pytest.mark.parametrize("side, label, offset", [("left", "deploy", 20), ("right", "deploy", 20), ("below", "three-lines", 40)])
def test_label_whose_middle_spots_sit_on_a_node_border_moves_along_the_line_and_passes(monkeypatch, side, label, offset):
    # 세 겹 노드 안 Tomcat으로 기본 간격에서 보내면 선 가운데(선 위 가운데 자리와 선 옆 가운데 후보 둘)가 다 끝을 품은 노드
    # 테두리에 걸린다(가운데에만 두면 불합격). 도구가 빈 자리로 옮겨 합격한다 — «deploy»는 선 위에 얹은 채 옮기고, 아래에서 보내는
    # 세 줄 글자는 선 위에서는 흰 바탕과 선 끝 사이에 선이 LINE_SHOW만큼 보이지 않아 선 옆에서 옮긴다
    make, lines = LABELS[label]
    data = ([sender_at(DEEP, el("artifact", "a.war", 0, 0), side, basic_gap(side), offset=offset), *DEEP],
            [make("a.war", "Tomcat")])
    d = draw(*data)
    assert K.check(d).passed, K.check(d).summary()
    assert moved_off_the_middle(d)
    with monkeypatch.context() as m:
        middle_only(m)
        assert kinds(report(*data)) == ["text_on_box"]


CLUSTER = [device("Application Server Cluster", 0, 0),
           el("node", "Tomcat", 20, 66, stereotype="executionEnvironment", **{"in": "Application Server Cluster"}),
           inside("Tomcat", "component", "Svc", 40, 132)]


def tip_bend(outer, sender):
    """표기 절의 꺾는 점: 이름 칸에서 보내는 요소 쪽으로 40px 바깥, 이름 칸 아랫변 10px 아래."""
    zone = placed(draw(outer), outer[0]["name"]).zones[0].rect
    middle = sender["left"] + size_of(sender)[0] / 2
    return [[zone[0] - 40 if middle < (zone[0] + zone[2]) / 2 else zone[2] + 40, zone[3] + 10]]


def above(outer, sender, left, gap):
    """바깥 노드 윗변에서 gap 위에 밑변이 오게 둔 sender."""
    return {**sender, "left": left, "top": placed(draw(outer), outer[0]["name"]).rect[1] - gap - size_of(sender)[1]}


@pytest.mark.parametrize("outer, left", [(OUTER, -50), (OUTER, 190), (CLUSTER, -140), (CLUSTER, 280)])
@pytest.mark.parametrize("label", LABELS)
def test_sender_above_beside_the_name_follows_the_tip_with_one_bend(outer, left, label):
    # 이름 칸 바로 위는 아니지만 곧은 선이 이름 칸을 지나는 자리(바깥 노드 윗변에서 기본 간격만큼 위)에서, 표기 절의 꺾는 점을
    # 하나 주면 합격한다. 이름이 길어 이름 칸 옆 앞면이 34px뿐이라 꺾는 점이 앞면 밖에 놓여도 같다
    make, lines = LABELS[label]
    sender = above(outer, el("artifact", "order.war", 0, 0), left, VERTICAL_GAP)
    assert "line_through_name" in kinds(report([sender, *outer], [make("order.war", "Tomcat")]))
    holder = placed(draw(outer), outer[0]["name"])
    ((x, _),) = via = tip_bend(outer, sender)
    if outer is CLUSTER:
        assert holder.rect[2] - DEPTH - holder.zones[0].rect[2] < 40 and not holder.rect[0] < x < holder.rect[2] - DEPTH
    r = report([sender, *outer], [make("order.war", "Tomcat", via=via)])
    assert r.passed, r.summary()
    assert "give one bend point (via) about 40px outside that name area on the side of the sending element and 10px below" in D.NOTATION
    assert "the bend point may lie off the front face, on the depth bands or outside the node" in D.NOTATION
    assert "A line into a node from above" in D.NOTATION and 'see "A line into a node from above" in elements' in D.TIPS


@pytest.mark.parametrize("outer, left", [(OUTER, -50), (OUTER, 190), (CLUSTER, -140), (CLUSTER, 280)])
@pytest.mark.parametrize("label", [*LABELS, *LONG])
def test_label_above_with_the_bend_passes_with_room_for_it(outer, left, label):
    # 위에 둘 때도 표기 절의 간격(줄 수 × 15 + 글자 폭 ÷ 4 + 25px)이면 세 줄 글자와 80px보다 넓은 글자도 합격한다
    make, lines = {**LABELS, **LONG}[label]
    sender = above(outer, el("artifact", "order.war", 0, 0), left, label_room("above", lines))
    r = report([sender, *outer], [make("order.war", "Tomcat", via=tip_bend(outer, sender))])
    assert r.passed, r.summary()


@pytest.mark.parametrize("left", [-20, 190])
@pytest.mark.parametrize("label", ["deploy", "two-lines"])
def test_label_above_with_the_bend_moves_off_the_outer_border_at_the_basic_spacing(monkeypatch, left, label):
    # 표기 절의 꺾는 점을 주고 바깥 노드 윗변에서 기본 간격(60px)만 떼면 선 가운데(선 위 가운데 자리와 선 옆 가운데 후보 둘)가 다
    # 바깥 노드 테두리에 걸린다(가운데에만 두면 불합격). 도구가 선 위에 얹은 채 빈 자리로 옮겨 합격한다
    make, lines = LABELS[label]
    sender = above(OUTER, el("artifact", "w", 0, 0), left, VERTICAL_GAP)
    data = ([sender, *OUTER], [make("w", "Tomcat", via=tip_bend(OUTER, sender))])
    d = draw(*data)
    assert K.check(d).passed and moved_off_the_middle(d)
    with monkeypatch.context() as m:
        middle_only(m)
        (f,) = report(*data).failures
    assert f.kind == "text_on_box" and f.elements == ("w->Tomcat", "App Server")
    (above_item,) = [line for line in D.NOTATION.split("\n- ") if line.startswith("A line into a node from above")]
    assert re.findall(r"(\d+)px", above_item) == ["40", "10", "40", "20"]  # 위에 둘 때도 기본 간격 밖에 따로 떼는 거리가 없다


def test_returned_places_draw_the_same_picture():
    d = draw(FOUR, PATHS)
    again = [{**e, "left": p.rect[0], "top": p.rect[1], "width": p.width, "height": p.height}
             for e, p in zip(FOUR, d.layout.boxes)]
    assert [repr(r) for r in draw(again, PATHS).canvas.records] == [repr(r) for r in d.canvas.records]
