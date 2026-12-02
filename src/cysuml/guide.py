"""도구 설명·인자 설명과 서버 안내문이 함께 쓰는 조각. 그림 모듈은 그 그림의 도구 설명과 인자 설명을 만들 때 이 조각을 가져다
쓴다(고치지 않는다).

도구 설명에는 소개·결과·그리는 흐름·불합격 종류·배치 요령만 두고, 입력에 관한 글은 인자 설명에 둔다. Claude Code는 도구 검색 없이
미리 싣는 도구 설명을 MAX_DESCRIPTION자에서 자르지만 인자 설명은 자르지 않아서다.

- flow(가): AI가 배치하는 그림을 그리는 흐름과, 그 도구에서 날 수 있는 불합격 목록.
- NEW_INPUT(나): 새 그림 도구가 모두 받는 입력 규칙(열쇠·여러 줄 이름·관계 스테레오타입).
- PLACED_ELEMENTS(다): 패키지도·컴포넌트도·배치도(deployment diagram)가 함께 받는 요소 종류.
- relation_fields(라): 도구 정의가 받는 관계 종류(클래스도 관계 여섯 가지 가운데 고른 것 등)와 연관의 기본 방향, 표기 규칙으로 만드는
  관계 필드. 공유 줄기를 받는 관계(상속·실체화)가 있으면 그 모양을 쓰는 법도 붙인다. via 설명의 화살촉 쪽 꺾음 거리(arrow_bend)는
  상태도·액티비티도의 via 설명도 쓴다.
- NESTING(마): 요소 안에 요소 두기.
- NAME_SIDE(바): 모양 밖 이름의 쪽.
- places_result(사): 새 도구의 결과 글 설명. 그 도구의 모양과 관계에 따라 자리 뒤에 덧붙는 것(모양 자리·선이 향하는 점·종류마다
  향하는 점)도 적는다. 종류마다 향하는 점(trunk_aims)은 클래스도 결과 설명도 쓴다.
- spacing_tips(아): AI가 배치하는 그림의 배치 요령 끝 두 항목(요소 사이 띄우기·요소 크기).
- box_tool(자): 상자 그림(공용 엔진 boxdiagram이 그리는 그림) 도구 설명 전체. 그림 모듈은 그 그림의 소개·요령만 넘긴다.
- box_args(차): 상자 그림 도구의 elements·relations 인자 설명. 그림 모듈은 요소 필드·관계 필드·표기 절을 넘긴다.
- COMMON_ARGS(카): 모든 도구가 받는 file_name·out_dir·scale 인자 설명.
"""
from __future__ import annotations

from typing import Iterable, Optional

from .boxcheck import KINDS, bend_away
from .boxdiagram import (AIM_EDGE, AIM_EPS, AIM_SPLIT, ARROW, ARROW_HEAD, ELEMENT_WORDS, LABEL_LINE, NAVIGABLE, NEST_PAD,
                         SIDES, RelationType, Spec, Words, aims_off_center, kind_aim, split_kinds, trunk_kinds)
from .canvas import MIN_SCALE, SCALE
from .report import fmt_num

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

KIND_NAMES = {  # 불합격 종류(boxcheck.KINDS)를 도구 설명에 쓰는 말. "요소"는 도구의 말(클래스도는 상자)로 바꿔 쓴다(kind_names)
    "box_overlap": "요소끼리 겹치거나 붙음",
    "inner_off_area": "안의 요소가 바깥 요소의 칸 밖으로 나가거나 테두리·이름 칸에 붙음",
    "line_through_box": "선이 그 선과 상관없는 요소를 지나감",
    "line_through_name": "선이 끝 요소의 몸통 밖 자리(이름 칸 등)나 끝을 품은 요소의 이름 칸을 지나감",
    "line_along_container": "선이 끝을 품은 요소의 테두리를 따라감",
    "line_along_own_box": "선이 끝 요소 테두리에 붙어 감",
    "head_near_own_box": "선 끝 모양이 그 선의 다른 끝 요소 테두리에 붙음",
    "head_under_own_box": "선 끝 모양이 그 끝의 요소 안으로 들어감",
    "line_overlap": "선끼리 포개지거나 선이 왔던 길을 되짚음",
    "line_through_head": "선이 선 끝 모양에 닿음",
    "head_overlap": "선 끝 모양끼리 겹침",
    "line_through_text": "선이 선 글자(관계 이름·다중도 등)를 지나감(이름이 얹힌 그 관계의 선 구간은 빼고)",
    "text_on_box": "선 글자가 요소에 겹침",
    "text_overlap": "선 글자끼리 겹침",
}
assert tuple(KIND_NAMES) == KINDS

PLACED_FLOW = """AI가 배치하는 그림(클래스도·패키지도 등)을 그리는 흐름 — 검사에 합격할 때까지 되풀이한다:
1. 요소(클래스도에서는 상자)의 자리(left·top)와, 필요하면 관계선의 꺾는 점(via)을 정해 그린다.
2. 돌려받은 검사 결과와 그림을 본다. 불합격 항목마다 걸린 요소, 자리(논리 좌표 왼, 위, 폭×높이), 고치는 법이 붙는다. \
고치는 법은 종류마다 다르니(요소를 옮긴다, 꺾는 점을 고친다, 두 요소를 떼어 놓는다 등) 항목에 적힌 대로 고친다.
3. 고친 입력을 같은 file_name으로 다시 그린다(파일을 덮어쓴다).
관계 이름은 도구가 그 관계의 선 위에 얹는다(이름 앞뒤로 선이 끊긴다). 얹을 빈 자리가 없는 이름(선이 짧아 이름 앞이나 뒤에 \
선이 거의 보이지 않을 때도)과 같은 요소로 돌아오는 선의 이름은 선 옆에 두고, 얹으면 그림 전체에서 걸리는 곳이 더 많아질 때는 모든 이름을 선 옆에 둔다. 다중도는 선 끝 옆에 둔다.
선끼리 엇갈린 곳, 표기 규칙 알림(관계 규칙이 있는 도구에서 뜻을 확인해 볼 관계), 그림 크기는 알림이라 불합격이 아니다. 다만 \
엇갈림은 적을수록 읽기 좋다."""


# 검사 글의 말(Words, 영어)을 한국어 도구 설명에 쓰는 말. 도구 설명을 영어로 옮길 때(#103) 걷어 낸다 — 그때까지 한국어 문장에
# 영어 낱말을 끼우면 한 문장에 두 말이 섞이고 설명만 길어진다(컴포넌트도 설명이 상한 MAX_DESCRIPTION을 넘었다)
KO_WORDS = {"element": "요소", "border": "테두리", "box": "상자", "side": "변"}


def ko(word: str) -> str:
    """한국어 도구 설명에 쓰는 말(KO_WORDS). 표에 없는 말은 그대로 쓴다. 요소를 부르는 말(요소·상자)은 받침이 없어 설명 문장의
    조사(가·는·를·와·나)가 맞는다 — 테두리·변은 조사가 갈리므로 조사를 붙이는 자리에는 넣지 않는다(그 자리는 영어 그대로다)."""
    return KO_WORDS.get(word, word)


def kind_names(kinds: Iterable[str], words: Words = ELEMENT_WORDS) -> list[str]:
    """불합격 종류를 도구 설명에 쓰는 말. "요소"·"테두리"를 그 도구의 말(words — 클래스도는 상자·변)로 바꿔 쓴다. 바꿔 넣는 요소의
    말은 받침이 없어("요소"·"상자") 뒤 조사가 그대로 맞고, 클래스도 종류에서 "테두리" 뒤 조사는 받침과 상관없는 "에"뿐이다."""
    return [KIND_NAMES[k].replace("요소", ko(words.noun)).replace("테두리", ko(words.edge)) for k in kinds]


def flow(kinds: Optional[Iterable[str]] = None, words: Words = ELEMENT_WORDS) -> str:
    """(가) AI가 배치하는 그림의 그리는 흐름. kinds(그 도구에서 날 수 있는 불합격 종류)를 주면 끝에 불합격 목록을 그 도구의 말
    (words)로 붙인다 — 서버 안내문에는 목록 없이 넣는다."""
    if kinds is None:
        return PLACED_FLOW
    names = kind_names(tuple(kinds), words)
    return (f"{PLACED_FLOW}\n\n불합격(선이 {ko(words.noun)}나 글자를 지나는 등 문서에 넣을 수 없는 그림) "
            f"{len(names)}가지: {', '.join(names)}.")


COMMON_ARGS = {
    "file_name": f"저장할 파일 이름(확장자 없이). 그림(.png)과 입력 파일({INPUT_SUFFIX})에 쓰고, 같은 이름이면 둘 다 덮어쓴다.",
    "out_dir": f"저장할 폴더. 주지 않으면 서버 작업 폴더 아래 {DEFAULT_DIR}/이고, 상대 경로도 서버 작업 폴더 기준이다.",
    "scale": f"출력 배율(기본 {SCALE:g}, {MIN_SCALE:g} 이상). 보통은 주지 않는다.",
}

ARGS_NOTE = "입력 필드는 인자마다 붙은 설명에 있다."  # 모든 도구 설명의 소개 바로 아래 문단

IMAGE_RESULT = f"- 그림: 저장한 PNG. 긴 변이 {MAX_IMAGE_EDGE}px를 넘으면 그 길이로 줄여 돌려준다(저장한 그림은 줄이지 않는다)."

# 그림 옆에 저장하는 입력 파일. SAVED_INPUT은 서버 안내문에, INPUT_RESULT는 모든 도구의 결과 절에 넣는다
SAVED_INPUT = (f"그림을 저장할 때 그린 입력도 그림 옆 <file_name>{INPUT_SUFFIX}에 함께 저장한다. 있던 그림을 고칠 때는 그 파일을 "
               "읽어 고친 뒤 다시 그린다(도구 설명의 결과 절).")
INPUT_RESULT = (f"- 입력 파일: 그림 옆 <file_name>{INPUT_SUFFIX}에 그린 도구 이름(tool)과 이 입력(out_dir만 빼고)을 저장한다. 있던 "
                "그림을 고칠 때는 이 파일을 읽어 고친 뒤 out_dir에 그 폴더를 주어 tool의 도구로 다시 그린다 — 그대로 넣으면 같은 "
                "그림이 나온다(tool은 도구가 무시한다).")

PLACES_RESULT = ("- 글: 검사 결과, 요소마다 그린 자리(열쇠와 왼, 위, 폭×높이), 저장한 그림·입력 파일 경로와 그림 픽셀 크기. 자리를 "
                 "그대로 다음 입력에 넣으면 요소가 움직이지 않는다.")
OUTSIDE_PLACES = ("  모양 밖 이름이 있는 요소의 자리는 모양과 이름을 함께 덮고, 그 뒤에 모양 자리를 \"shape 왼, 위, 폭×높이\"로 "
                  "덧붙인다(꺾는 점을 모양 둘레에 줄 때 쓴다).")  # places_result가 모양 밖 이름이 있는 모양을 받는 도구에만 붙인다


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


def trunk_aims(spec: Spec) -> str:
    """결과 글의 자리 뒤에 덧붙는 종류마다의 향하는 점(boxdiagram._split_aims) 설명. 엔진이 나누지 않는 도구(split_kinds가 빈
    튜플)는 빈 글."""
    types = _types(spec, split_kinds(spec))
    if not types:
        return ""
    noun, labels = ko(spec.words.noun), _joined(t.label for t in types)
    shown = ", ".join(kind_aim(t.label, "x", "y") for t in types)
    return (f"  같은 부모로 {labels}가 함께 오는 {noun}는 그 {noun}의 자리 뒤에 종류마다 "
            f"향하는 점을 \"{shown}\"로 덧붙인다(마지막 꺾는 점 — 꺾는 점이 없으면 자식 가운데 — 이 그 점 바로 아래인 그 종류의 선이 "
            f"그 점을 향한다. 공유 줄기를 종류마다 그 점으로 모을 때 쓴다. 모양이 좁아 두 종류의 삼각형이 나란히 들지 않으면 덧붙지 "
            f"않는다).")


def places_result(spec: Spec) -> str:
    """새 도구의 결과 글 설명 — PLACES_RESULT 뒤에, 그 도구의 모양에 따라 자리 뒤에 덧붙는 것(모양 밖 이름의 모양 자리, 선이 향하는
    점, 종류마다 향하는 점)을 적는다."""
    lines = [PLACES_RESULT] + ([OUTSIDE_PLACES] if _outside(spec) else [])
    if kinds := _aiming(spec):
        named = "·".join(f'"{k}"' for k in kinds)
        lines.append(f"  선이 모양 가운데에서 비켜난 점을 향하는 요소(kind {named})는 그 뒤에 그 점을 \"aim point x, y\"로 "
                     "덧붙인다(꺾는 점을 그 점의 위아래나 옆에 줄 때 쓴다).")
    if aims := trunk_aims(spec):
        lines.append(aims)
    return "\n".join(lines)

MEMBERS = """속성·연산은 한 줄 문자열(그대로 쓴다)이나 객체다. 속성 객체는 name(필수)·type·default·visibility(기본 "-")·static, \
연산 객체는 name(필수)·params(문자열 목록)·returns·visibility(기본 "+")·static. visibility는 "+"·"-"·"#"·"~"·""(안 씀)이고, \
static이 true면 밑줄을 긋는다."""

NEW_INPUT = """공용 입력(열쇠·이름):
- id: 요소의 열쇠. 관계의 from·to와 in이 이 열쇠로 요소를 가리킨다. 주지 않으면 한 줄 이름이 곧 열쇠다. 이름이 여러 줄이거나 \
이름이 없는 요소, 이름이 같은 요소는 id를 준다. 열쇠는 서로 달라야 한다.
- name: 한 줄이면 문자열, 여러 줄이면 줄마다 문자열인 목록(["주문", "관리"]). 도구는 줄을 나누지 않으니 긴 이름은 목록으로 \
나눈다. 한 줄 안에 줄바꿈 글자는 넣지 못한다. 관계 name도 여러 줄 목록을 받는다.
- 관계의 stereotype: «» 없이 이름만(include·extend·deploy·manifest·use 등). 관계 종류를 새로 만들지 않고 어느 관계에든 단다 \
(«deploy»는 의존에). 관계 이름 위 줄에 쓴다."""

NAME_SIDE = f"""- name_side: 이름을 모양 밖에 쓰는 요소의 이름 쪽 {"·".join(f'"{s}"' for s in SIDES)}(첫째가 기본). 요소 자리는 모양과 \
이름을 함께 덮고, left·top은 그 자리의 왼쪽 위다. 선 끝은 모양 테두리에 닿고, 어떤 선이든 이름을 지나가면 불합격이다."""

PLACED_ELEMENTS = f"""- elements: 요소 목록(하나 이상). 종류를 섞어 한 그림에 그린다.
  - kind(필수): "class"·"abstract"·"interface"·"enum"(클래스 상자 — 인터페이스는 «interface» 상자다), "package"(탭 달린 \
폴더 — 이름은 탭에 쓰고 안에 요소를 둔다), "component"(오른쪽 위에 부품 아이콘을 단 상자), "artifact"(오른쪽 위에 문서 아이콘을 \
단 상자 — 이름은 흔히 파일 이름), "component_icon"(UML 1 표기 컴포넌트 — 왼쪽 변에 작은 네모(부품 네모) 둘이 걸쳐 튀어나온 상자, \
이름은 상자 안), "artifact_icon"(문서 아이콘 표기 아티팩트 — 귀 접힌 문서 아이콘을 그리고 이름은 그 밖에 쓴다), "node"(오른쪽과 위에 \
두께가 보이는 입체 상자 — 이름은 앞면 위쪽에 쓰고 안에 요소를 둔다).
  - name(필수)·id: "공용 입력(열쇠·이름)" 절.
  - left·top(필수): 자리의 왼쪽 위(패키지는 탭, 노드는 두께 띠, UML 1 표기 컴포넌트는 부품 네모, 문서 아이콘 아티팩트는 이름까지 덮는 \
자리).
  - stereotype: «» 없이 이름만. 이름 위 줄에 쓴다(component·subsystem·device·executionEnvironment 등). 문서 아이콘 아티팩트는 받지 \
않는다.
  - in: 이 요소를 품은 요소(package·node)의 열쇠. "요소 안에 요소 두기(중첩)" 절.
  - width·height: 자리의 최소 크기. 글자와 안의 요소에 맞춰 더 늘어난다. 문서 아이콘 아티팩트는 크기가 정해져 있어 받지 않는다.
  {NAME_SIDE} 이름을 모양 밖에 쓰는 종류만 받는다 — 위 종류 가운데서는 "artifact_icon"이다.
  - attributes·operations·literals: 클래스 상자만 쓴다(literals는 kind가 "enum"일 때). {MEMBERS}
  - 선은 패키지 몸통(탭 아래), 노드 겉 테두리, UML 1 표기 컴포넌트는 부품 네모를 뺀 상자, 문서 아이콘 아티팩트는 문서 아이콘 테두리, \
그 밖은 상자 테두리에 닿는다. 선이 향하는 점은 UML 1 표기 컴포넌트는 부품 네모를 뺀 상자의 가운데(자리 가운데보다 튀어나온 \
폭의 반 4px 오른쪽), 문서 아이콘 아티팩트는 문서의 가운데(결과의 모양 자리 가운데)이고, 둘 다 반 픽셀이면 정수로 \
내린다 — 다른 요소와 곧게 이으려면 그 점에 가운데를 맞춘다. 부품 네모는 그 컴포넌트가 끝인 선도 지나가면 안 되므로, UML 1 표기 \
컴포넌트에 왼쪽에서 오가는 선은 가로로 곧게 긋는다(꺾는 점을 주면 그 컴포넌트 쪽 끝에 붙은 꺾는 점 — 들어오는 선은 마지막, 나가는 \
선은 첫 꺾는 점 — 을 선이 향하는 점과 같은 높이에 둔다. 그래서 왼쪽으로는 선 하나만 잇는다). 패키지 탭은 그 패키지가 끝인 선도 \
지나가면 안 되므로, 패키지로 오가는 선은 몸통 가운데가 아니라 탭 오른쪽 몸통의 가운데를 향한다. 안의 요소를 두는 칸은 패키지는 탭 아래 몸통, 노드는 \
이름 줄 아래 앞면(두께 띠 빼고)이다 — 칸 윗변은 패키지 top에서 탭 높이만큼, 노드 top에서 두께 8px과 이름 줄 높이만큼 아래다. 탭과 \
이름 줄 높이는 이름 한 줄이면 24px이고, 스테레오타입이나 이름 줄이 하나 늘 때마다 14px씩 더한다(그래서 안의 요소는 이름 한 줄 \
패키지면 top + 44, 노드면 top + 52부터 둔다)."""

NESTING = f"""요소 안에 요소 두기(중첩):
- 안의 요소에 in으로 품은 요소의 열쇠를 준다. 여러 겹도 된다. 좌표는 늘 그림 전체 기준이다.
- 바깥 요소는 준 왼쪽 위에서 시작해, 안의 요소를 여백 {NEST_PAD}px를 두고 덮도록 오른쪽·아래로 늘어난다(바깥 요소의 이름 칸이 들어갈 \
크기보다 작아지지 않는다). 그래서 안의 요소는 바깥 요소의 칸(안의 요소를 두는 곳) 왼쪽·위 테두리에서 {NEST_PAD}px 이상 들여 놓는다.
- 선의 끝 요소를 품은 바깥 요소는 그 선이 안을 지나거나 테두리를 건너도 된다. 다만 테두리를 따라가거나 이름 칸을 지나면 \
불합격이다. 그 선의 글자도 바깥 요소 안에 놓일 수 있다. 그 밖의 요소는 선이 지나가면 불합격이다.
- 품은 요소와 그 안의 요소는 선으로 잇지 않는다."""

# 바깥 요소 밖의 요소와 안의 요소 사이 간격. 배치도·컴포넌트도에서 잰 합격 간격(아래·위는 선이 비스듬하면 글자 폭에도 달린다)을
# 여유를 두고 덮는 값이다
LABEL_ROOM = (f"옆이면 가장 긴 줄의 글자 폭 + 15px, 아래·위면 글자 줄 수 × {LABEL_LINE:g} + 가장 긴 줄의 글자 폭 ÷ 4 + 25px "
              "이상이다. 글자 폭은 영문·숫자·ASCII 기호 한 글자 11px(W·@·%는 14px), 한글 12px, 그 밖의 글자 14px로 넉넉히 어림하고, "
              "불합격 항목에 글자 자리(폭×높이)가 나오면 그 폭으로 고친다")


def _joined(words: Iterable[str]) -> str:
    return "·".join(dict.fromkeys(words))


def arrow_bend(w: Words) -> str:
    """via 설명에 붙이는 화살촉 쪽 꺾음 거리(boxcheck.bend_away)."""
    return f"{bend_away(w)} — 화살촉 길이({ARROW}px)만큼만 떼면 꺾은 앞 구간이 화살촉 갈래 끝에 붙어 불합격이다."


def relation_fields(spec: Spec) -> str:
    """(라) 관계 필드. 도구 정의(spec)가 받는 관계 종류와 그 정의(이름·from 쪽 뜻·끝 모양·받는 필드), 연관의 기본 방향으로
    만들고, 표기 규칙(spec.rules)이 있으면 그 글을 끝에 붙인다. 클래스도 도구(extended가 아니다)는 from·to를 상자 이름으로, 새
    도구는 요소 열쇠로 적는다."""
    types = spec.relations
    box = not spec.extended
    quoted = "·".join(f'"{k}"' for k in types)
    need = "(필수)" if spec.default_relation is None else "(관계 종류가 하나뿐이라 빼도 된다)"
    lines = ["- relations: 관계 목록(없어도 된다).", f"  - kind{need}: {quoted}."]
    meaning = []
    ends = [t for t in types.values() if t.end is not None and t.role]
    if ends:
        who, heads = _joined(t.label for t in ends), _joined(t.end.name for t in ends if t.end is not None)
        meaning.append(f"{who}는 from이 {_joined(t.role for t in ends)}이고 "
                       f"{heads}가 to 쪽에 붙는다.")
    starts = [t for t in types.values() if t.start is not None]
    if starts:
        shapes = _joined(t.start.name for t in starts if t.start is not None)
        meaning.append(f"{_joined(t.label for t in starts)}의 {shapes}는 from 쪽에 붙는다.")
    lines.append(f"  - from·to(필수): {'상자 이름' if box else '요소 열쇠'}." + "".join(f" {m}" for m in meaning))
    lines.append("  - name: 관계 이름." + ("" if box else f' stereotype: {spec.list_field} 인자 설명의 "공용 입력(열쇠·이름)" 절.'))
    steered = [t for t in types.values() if t.navigable]
    counted = [t for t in types.values() if t.multiplicity]
    options = "·".join(f'"{n}"' + ("(기본)" if n == spec.navigable else "") for n in NAVIGABLE)
    fixed = [t for t in steered if t.start is not None]
    tail = f"({_joined(t.label for t in fixed)}는 \"to\"·\"none\"만)" if fixed else ""
    if steered and counted == steered:
        lines.append(f"  - from_multiplicity·to_multiplicity·navigable: {_joined(t.label for t in steered)}만 쓴다. navigable은 "
                     f"화살촉을 둘 쪽 {options}이다{tail}.")
    else:
        if counted:
            lines.append(f"  - from_multiplicity·to_multiplicity: {_joined(t.label for t in counted)}만 쓴다.")
        if steered:
            lines.append(f"  - navigable: {_joined(t.label for t in steered)}만 쓴다. 화살촉을 둘 쪽 {options}이다{tail}.")
    noun, edge = ko(spec.words.noun), spec.words.edge
    middle, other = ((f"{noun} 가운데", f"상대 {noun} 가운데") if box
                     else (f"{noun} 가운데(요소 종류에 따로 적은 모양은 그 점)", f"상대 {noun}의 그 점"))
    arrows = any(t.navigable or t.start is ARROW_HEAD or t.end is ARROW_HEAD for t in types.values())  # 화살촉을 그리는 관계가 있는지
    fixed_ends = _joined(t.label for t in types.values() if not t.reflexive)
    never_self = f"({fixed_ends}는 꺾는 점이 있어도 자기 자신으로 갈 수 없다)" if fixed_ends else ""
    lines.append(f"  - via: 꺾는 점 [[x, y], …]. 선은 {middle}에서 첫 꺾는 점(없으면 {other})으로 가는 선이 "
                 f"{noun} {edge}와 만나는 곳에서 시작한다. 자기 자신으로 가는 관계는 꺾는 점이 둘 이상 있어야 "
                 f"한다{never_self}." + (f" {arrow_bend(spec.words)}" if arrows else ""))
    if trunks := _types(spec, trunk_kinds(spec)):
        lines.append(_trunk(trunks, spec))
    if rules := spec.rules.guide(spec):
        lines.append(rules)
    return "\n".join(lines)


def _trunk(types: list[RelationType], spec: Spec) -> str:
    """공유 줄기를 쓰는 법. 검사(boxcheck)는 같은 부모로 가는 같은 종류의 선들이 끝 모양을 정확히 같은 자리에 그릴 때만 그 포개짐을
    봐주므로, 자식마다 마지막 꺾는 점을 같게 주는 법을 적는다. 가운데는 결과 글에 덧붙는 것(places_result)으로 셈한다."""
    pairs = ", ".join(f"{t.label}끼리" for t in types)
    head = _joined(t.end.name for t in types if t.end is not None)
    longest = max(t.end.length for t in types if t.end is not None)
    noun, edge = ko(spec.words.noun), spec.words.edge
    ga = "가"
    outside = _outside(spec)
    shape = " — 모양 자리가 덧붙어 있으면 모양 자리로 셈한다(반 픽셀이면 정수로 내린다)" if outside else ""
    aim = ". 관계 이름이 붙지 않은 \"aim point x, y\"가 덧붙어 있으면 그 점을 쓴다" if _aiming(spec) else ""
    middle = f"결과의 \"{spec.words.places}\"에서 {noun} 자리의 왼 + 폭/2, 위 + 높이/2{shape}{aim}"
    edges = "(모양 자리가 덧붙어 있으면 모양 자리의 변)" if outside else ""
    sides = '(모양 밖 이름은 name_side "left"·"right"로 옆에 쓴다 — 위·아래면 줄기가 이름을 지난다)' if outside else ""
    lines = [f"  - 공유 줄기: 같은 부모(to)로 가는 {pairs}는 여러 선을 한 줄기로 모아 {head} 하나를 함께 쓰게 그려도 된다. "
             f"{head}{ga} 정확히 같은 자리에 그려지면 그 선들이 포개져도 불합격이 아니다(종류가 다른 선을 섞거나 {head}{ga} 조금이라도 "
             f"어긋나면 불합격이다). 부모를 위에, 자식들을 그 아래 한 줄에 두고{sides} 이렇게 준다:",
             f"    - 가운데 x·y: {middle}.",
             f"    - 줄기 높이 y는 부모 {noun}의 아래 {edge}와 자식 {noun}들의 위 {edge}{edges} 사이 가운데쯤에 "
             f"정한다. 부모 아래 {edge}에서 {head} 길이 {fmt_num(longest)}px보다 가까우면 입력 오류다.",
             f"    - 자식(from)마다 via에 [자식 가운데 x, y]와 [부모 가운데 x, y] 두 점을 준다. 마지막 점이 모두 같아 {head}{ga} 한 자리에 "
             f"그려진다. 자식 가운데 x가 부모 가운데 x와 같으면 두 점이 같아지니 [부모 가운데 x, y] 하나만 준다."]
    if split := split_kinds(spec):  # 엔진이 나누는 도구 — 왼쪽·오른쪽 종류를 엔진과 같은 판정에서 받는다
        (first, second), half = (t.label for t in _types(spec, split)), fmt_num(AIM_SPLIT / 2)
        narrow = fmt_num(AIM_EDGE)
        to = "로"
        within = ", 모양 자리가 덧붙어 있으면 모양 자리로" if outside else ""
        away = f"(부모의 모양 밖 이름이 오른쪽에 있으면 처음부터 다음 문장의 왼쪽 x2로 왼쪽 {edge}에 들인다)" if outside else ""
        lines += [f"    - 같은 부모로 {first}·{second}가 함께 오면 종류마다 향하는 점이 정해진다 — "
                  f"{first}는 가운데에서 왼쪽으로 {half}px, {second}는 오른쪽으로 "
                  f"{half}px이고, 결과의 그 부모 자리 뒤에 \"{first} aim point x, y, {second} aim point x, y\"로 덧붙는다(덧붙은 값을 "
                  f"그대로 쓴다). {first} 선은 {first} aim point, {second} 선은 {second} aim point 바로 아래(x가 같게 — "
                  f"{fmt_num(AIM_EPS)}px 안이면 그 점에 맞춘다)에 마지막 꺾는 점을 두면 그 점을 향해 곧게 들어가 두 종류의 {head}{ga} "
                  f"나란히 놓인다. 꺾는 점 없이 곧게 잇는 선은 자식 가운데가 그 점 바로 아래면 그 점을 향하고, 그 밖의 선은 그대로 "
                  f"가운데를 향한다. 그러니 위 두 점의 [부모 가운데 x, y] 대신 {first} 자식은 [{first} aim point의 x, 줄기 높이 y]를, "
                  f"{second} 자식은 [{second} aim point의 x, 줄기 높이 y]를 주어 종류마다 줄기를 따로 모은다(자식 가운데 x가 그 점의 "
                  f"x와 같으면 그 점 하나만 주거나 꺾는 점 없이 곧게 잇는다).",
                  f"    - {first} 자식의 가운데 x가 모두 {second} aim point과 {second} 자식들보다 {TRUNK_CLEAR}px 이상 왼쪽에 있고, "
                  f"{second} 자식의 가운데 x가 모두 {first} aim point보다 {TRUNK_CLEAR}px 이상 오른쪽에 있으면 두 가로 줄기가 떨어지니 "
                  f"같은 높이 y에 둔다. 아니면 같은 높이에서 두 가로 줄기가 포개지거나 한 줄로 이어져 보이니, 한 종류의 줄기를 "
                  f"y + {TRUNK_SPLIT}(자식 쪽)에 둔다. 그때 위 줄기 종류의 자식 가운데 x가 다른 종류의 향하는 점 x에서 {TRUNK_NEAR}px "
                  f"안이면 세로 줄끼리 포개지니 그 자식을 옮긴다.",
                  f"    - 종류마다 향하는 점이 있으면 줄기 높이 y(두 높이면 위 줄기)를 부모 아래 {edge}에서 "
                  f"{fmt_num(longest + TRUNK_CLEAR)}px({head} 길이 + {TRUNK_CLEAR}) 이상 떼어 다른 종류의 {head} 밑을 지나지 않게 한다. "
                  f"줄기를 y와 y + {TRUNK_SPLIT} 두 높이에 둘 때는(위 항목과 아래 좁은 부모 항목) 아래 줄기를 자식 {noun}들의 위 "
                  f"{edge}보다 {TRUNK_CLEAR}px 이상 위에 둔다 — 부모와 자식 사이를 {TRUNK_ROOM}px 이상 띄우고 y를 부모와 자식 사이 "
                  f"한가운데에 두면 다 맞는다.",
                  f"    - 결과의 부모 자리 뒤에 종류마다 향하는 점이 덧붙지 않으면(부모 아래 {edge}가 "
                  f"{narrow}px보다 좁아 {head} 둘이 나란히 들지 않을 때 등) 한 종류만 위대로 아래 {edge} 가운데에 모으고, 다른 종류는 "
                  f"옆 {edge}{to} 들인다. 세로 줄 x2 = 부모 오른쪽 {edge}의 x(왼 + 폭{within}) + {TRUNK_SIDE}로 정하고, 그 종류의 "
                  f"자식마다 via에 [자식 가운데 x, y + {TRUNK_SPLIT}], [x2, y + {TRUNK_SPLIT}], [x2, 부모 가운데 y] 세 점을 준다(자식 "
                  f"가운데 x가 x2와 같으면 [x2, 부모 가운데 y] 하나만){away}. x2 줄(y + {TRUNK_SPLIT}에서 부모 가운데 y까지)에 다른 "
                  f"{noun}가 걸리거나, 부모 오른쪽 {edge}에 다른 선이 닿거나, 아래 {edge}{to} 가는 자식의 가운데 "
                  f"x가 x2에서 {TRUNK_NEAR}px 안이면 거울처럼 x2 = 부모 왼쪽 {edge}의 x(왼{within}) − {TRUNK_SIDE}로 두어 왼쪽 "
                  f"{edge}{to} 들인다. 양쪽 다 막히면 걸린 {noun}를 옮기거나 자식 순서를 바꾼다."]
    return "\n".join(lines)


def spacing_tips(spec: Spec, label: str, size_note: str = "") -> str:
    """(아) 배치 요령 끝 두 항목. label은 선 글자 이름("관계 이름·스테레오타입"·"전이" 등), size_note는 크기 문장에 붙이는
    괄호 말이다. 안에 요소를 두는 모양이 있는 도구면 크기가 안의 요소에도 맞춰 늘어난다고 적는다."""
    noun = ko(spec.words.noun)
    inner = f"와 안의 {noun}" if _holds(spec) else ""
    return (f"- {noun} 사이는 {label} 글자가 들어갈 만큼 띄운다. 가로 80px·세로 60px쯤에서 시작하고, 글자가 길면 더 띄운다.\n"
            f"- {noun} 크기는 도구가 글자{inner}에 맞춰 늘린다{size_note}. 그린 크기는 결과의 \"{spec.words.places}\"에서 보고 다음 입력에 쓴다.")


def box_tool(intro: str, spec: Spec, tips: str, kinds: Iterable[str] = KINDS, errors: str = "") -> str:
    """(자) 상자 그림 도구 설명. 그림 모듈은 그 그림의 소개(intro), 결과 절의 오류 문장 뒤에 더할 오류(errors), 날 수 있는
    불합격 종류(kinds), 배치 요령(tips)을 넘기고, 인자 설명을 가리키는 줄·결과·그리는 흐름은 여기서 채운다. 입력은 box_args가
    인자 설명으로 만든다."""
    field = spec.list_field
    more = f"{errors} " if errors else ""
    return "\n\n".join([
        intro, ARGS_NOTE,
        f"결과\n{places_result(spec)}\n{IMAGE_RESULT}\n{INPUT_RESULT}\n- {field}·relations·file_name이 틀리면 그리지 않고 틀린 곳을 "
        f"{field}[0].left 꼴 자리와 함께 모두 모아 오류로 돌려준다. {more}그림이 너무 커서 PNG로 그릴 수 없거나 저장할 "
        "폴더에 쓸 수 없을 때도 오류로 돌려준다.",
        flow(kinds, spec.words), tips])


def box_args(spec: Spec, elements: str, relations: str, notation: str = "") -> dict[str, str]:
    """(차) 상자 그림 도구의 요소 목록·relations 인자 설명(인자 이름 → 글). 그림 모듈은 요소 필드(elements)·관계 필드(relations)·
    표기 절(notation)을 넘긴다. 요소 목록 인자 설명에는 요소 필드 뒤에 공용 입력 절, 중첩 절(안에 요소를 두는 모양이 있는 도구만),
    표기 절을 이 순서로 붙인다 — 요소와 관계를 함께 설명하는 절도 쪼개지 않고 이 인자 한곳에 둔다."""
    parts = [elements, NEW_INPUT] + ([NESTING] if _holds(spec) else []) + ([notation] if notation else [])
    return {spec.list_field: "\n\n".join(parts), "relations": relations}
