"""README 맨 위 비교 그림 docs/images/vs-auto-layout.png(영어)·vs-auto-layout-ko.png(한국어)를 그린다.

docs/images/의 같은 클래스 그림 입력 셋(vs-auto-layout.puml·.mmd·.cysuml.json)을 PlantUML·Mermaid·cysUML로 그려 세 칸으로 합친다.
- PlantUML 칸: 다중도 글자가 화살촉이나 선에 닿는지 SVG 좌표로 세어, 닿은 글자에 빨간 원을 두고 그 수를 설명에 쓴다.
- Mermaid 칸: 상속 삼각형 끝이 Payment 상자 밑변에서 떨어져 있는지 SVG에서 재어, 떨어져 있으면 그 자리에 빨간 원을 둔다. 다중도
  글자도 PlantUML 칸과 같은 판정으로 세어 하나도 닿지 않아야 한다. 둘 가운데 하나라도 어긋나면 설명과 맞지 않으므로 그리지 않고 멈춘다.
- cysUML 칸: 검사에 합격해야 한다.
- 두 README의 본문과 그림 설명 글에 적은 수(클래스·관계 수, PlantUML에서 닿는 수)가 다시 그린 그림과 다르면 알리고 멈춘다.
PlantUML·Mermaid 칸은 글꼴을 두 도구의 기본값 그대로 둔다(운영체제·브라우저 글꼴). 그래서 다른 운영체제에서 다시 그리면 칸 모양과
닿는 수가 달라질 수 있다.

PlantUML(Java·Graphviz)과 mermaid-cli가 있어야 돌아가므로 CI에서는 돌리지 않고 손으로 돌린다. 버전을 올리는 PR에서
readme_images.py로 README 그림을 다시 그려도 이 그림은 다시 그리지 않는다. 대신 그림 아래에 그린 도구 넷의 버전을 적는다.

실행: uv run python scripts/compare_images.py <plantuml.jar> <mermaid-cli를 npm으로 설치한 폴더> [Chrome 실행 파일]
mermaid-cli는 설치할 때 내려받은 브라우저로 그린다. 내려받지 않았으면 이미 있는 Chrome의 실행 파일 경로를 셋째 인자로 준다.
"""
import json
import re
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

import anyio
from mcp import Client
from PIL import Image, ImageDraw, ImageFont

from cysuml import server
from cysuml.report import Report

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "docs" / "images"
FONTS = ROOT / "src" / "cysuml" / "fonts"
NAME = "vs-auto-layout"
RED, GREEN, GREY = (220, 30, 30), (30, 120, 50), (90, 90, 90)
# 세 칸의 클래스 글자 높이가 비슷해지게 눈으로 맞춘 배율 — PlantUML은 dpi 220 PNG, Mermaid는 -s 2 PNG, cysUML은 그린 그대로에 곱한다
SCALE_PU, SCALE_MM, SCALE_CY = 0.62, 0.72, 1.0
NUMBER = r"-?[\d.]+(?:[eE][-+]?\d+)?"  # SVG 좌표 하나


def find(pattern: str, text: str, what: str) -> re.Match:
    found = re.search(pattern, text)
    if found is None:
        raise SystemExit(f"{what}을 찾지 못했다 — 도구의 출력 형식이 바뀌었으면 이 스크립트를 맞춘다")
    return found


def run(*args: str) -> str:
    done = subprocess.run(args, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"{' '.join(args)} 실패:\n{done.stdout}{done.stderr}")
    return done.stdout + done.stderr


def plantuml_labels(svg: str) -> tuple[int, list[tuple[float, float]]]:
    """다중도 글자 수와, 그 가운데 화살촉이나 선에 닿은 글자의 가운데 자리(SVG 좌표)."""
    boxes = []
    for attrs, text in re.findall(r"<text([^>]*)>([^<]*)</text>", svg):
        if not re.fullmatch(r"[0-9.*]+", text):  # 다중도만 — 관계 이름·클래스 글자는 숫자와 . * 만으로 되지 않는다
            continue
        a = {k: float(v) for k, v in re.findall(r'([\w-]+)="([\d.]+)"', attrs)}
        if not {"x", "y", "font-size"} <= a.keys():
            raise SystemExit(f"PlantUML SVG의 다중도 글자 {text}에 x·y·font-size가 없다 — PlantUML 출력 형식이 바뀌었으면 이 함수를 맞춘다")
        size = a["font-size"]
        width = a.get("textLength", size * 0.56 * len(text))  # textLength가 없는 글자는 글자 수로 어림한다
        boxes.append((a["x"], a["y"] - size * 0.75, a["x"] + width, a["y"] + size * 0.2))
    heads = []  # 화살촉·상속 삼각형·합성 마름모 — 점이 여섯 개까지이고(PlantUML은 닫는 점까지 적는다) 가로·세로가 20 안쪽인 다각형
    for points in re.findall(r'<polygon[^>]*points="([^"]+)"', svg):
        xy = [float(v) for v in points.split(",")]
        corners = list(zip(xy[0::2], xy[1::2]))
        xs, ys = xy[0::2], xy[1::2]
        if len(corners) <= 6 and max(xs) - min(xs) < 20 and max(ys) - min(ys) < 20:
            heads.append(corners)
    lines = []
    for d in re.findall(r'<path\s(?:[^>]*\s)?d="([^"]+)"', svg):  # \s 없이 d="를 찾으면 뒤에 오는 id="…"를 잡는다
        points = polyline(d)
        lines += zip(points, points[1:])
    return len(boxes), [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in touches(boxes, heads, lines)]


def mermaid_labels(svg: str) -> tuple[int, int]:
    """다중도 글자 수와, 그 가운데 화살촉·마름모·삼각형이나 선에 닿은 글자 수. 판정은 plantuml_labels와 같고, 글자 상자는 줄 높이까지
    친 foreignObject 상자라 글자보다 넉넉하다(닿는 쪽으로 더 엄하게 센다)."""
    boxes = []
    for cx, cy, dx, dy, w, h in re.findall(r'<g class="edgeTerminals" transform="translate\(([-\d.]+), ([-\d.]+)\)"><g class="inner" '
                                           r'transform="translate\(([-\d.]+), ([-\d.]+)\)"><foreignObject width="([\d.]+)" '
                                           r'height="([\d.]+)"', svg):
        left, top = float(cx) + float(dx), float(cy) + float(dy)
        boxes.append((left, top, left + float(w), top + float(h)))
    markers = {}
    for name, attrs, body in re.findall(r'<marker[^>]*?id="([^"]+)"([^>]*)>(.*?)</marker>', svg):
        a = dict(re.findall(r'([\w-]+)="([^"]+)"', attrs))
        if a.get("markerUnits") != "userSpaceOnUse":  # 선 굵기를 곱하는 표식은 아래 셈이 맞지 않는다
            continue
        scale = 1.0
        if "viewBox" in a:  # 기본 preserveAspectRatio(meet)대로 viewBox를 표식 칸에 맞춘다
            _, _, vw, vh = (float(v) for v in a["viewBox"].split())
            scale = min(float(a["markerWidth"]) / vw, float(a["markerHeight"]) / vh)
        shape = " ".join(re.findall(r'(?:points|\sd)="([^"]+)"', body))
        corners = [(float(x), float(y)) for x, y in re.findall(rf"({NUMBER}),\s*({NUMBER})", shape)]
        if re.search(r"[A-DF-KN-Ya-df-y]", shape) or len(corners) < 3:  # 꼭짓점을 x,y 쌍으로만 읽으므로 M·L·Z 밖의 명령은 못 받는다
            corners = []  # 쓰는 표식이면 아래에서 멈춘다
        markers[name] = (float(a["refX"]), float(a["refY"]), scale, corners)
    heads, lines = [], []
    for tag in re.findall(r'<path\s[^>]*data-edge="true"[^>]*>', svg):
        points = polyline(find(r'<path\s(?:[^>]*\s)?d="([^"]+)"', tag, "Mermaid 선의 경로")[1])
        lines += zip(points, points[1:])
        for side, at, toward in (("start", points[0], points[1]), ("end", points[-1], points[-2])):
            used = re.search(rf'marker-{side}="url\(#([^)]+)\)"', tag)
            if used is None:
                continue
            if used[1] not in markers or not markers[used[1]][3]:
                raise SystemExit(f"Mermaid 선의 표식 {used[1]}을 읽지 못했다 — Mermaid 판이 바뀌었으면 이 함수를 맞춘다")
            ref_x, ref_y, scale, corners = markers[used[1]]
            # orient="auto": 표식의 x축이 그 끝의 선 방향을 따르고 (refX, refY)가 선 끝에 온다
            ux, uy = (toward[0] - at[0], toward[1] - at[1]) if side == "start" else (at[0] - toward[0], at[1] - toward[1])
            length = (ux * ux + uy * uy) ** 0.5
            if length == 0:
                raise SystemExit("Mermaid 선의 끝 토막 길이가 0이라 표식 방향을 정하지 못했다 — 이 함수를 맞춘다")
            ux, uy = ux / length, uy / length
            heads.append([(at[0] + scale * ((x - ref_x) * ux - (y - ref_y) * uy), at[1] + scale * ((x - ref_x) * uy + (y - ref_y) * ux))
                          for x, y in corners])
    return len(boxes), len(touches(boxes, heads, lines))


def touches(boxes: list, heads: list, lines: list) -> list:
    """글자 상자 가운데 선 토막이나 표식(화살촉 등) 다각형의 변을 지나거나, 표식 안에 통째로 든 것."""
    edges = lines + [(p, q) for head in heads for p, q in zip(head, head[1:] + head[:1])]
    return [b for b in boxes if any(meets(p, q, b) for p, q in edges)
            or any(inside((x, y), head) for head in heads for x in (b[0], b[2]) for y in (b[1], b[3]))]


def meets(p: tuple[float, float], q: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    """선분 pq가 사각형(왼·위·오른·아래)을 지나거나 그 안에 있는지 — 선분을 사각형으로 잘라(Liang–Barsky) 남는 토막이 있는지 본다."""
    lo, hi = 0.0, 1.0
    for step, room in ((p[0] - q[0], p[0] - box[0]), (q[0] - p[0], box[2] - p[0]),
                       (p[1] - q[1], p[1] - box[1]), (q[1] - p[1], box[3] - p[1])):
        if step == 0:
            if room < 0:
                return False
        elif step < 0:
            lo = max(lo, room / step)
        else:
            hi = min(hi, room / step)
    return lo <= hi


def inside(point: tuple[float, float], polygon: list[tuple[float, float]]) -> bool:
    """점이 다각형 안에 있는지(반직선 교차 수). 글자 상자가 화살촉 안에 통째로 들어간 경우를 잡는다."""
    x, y = point
    hits = 0
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hits += 1
    return hits % 2 == 1


def polyline(d: str) -> list[tuple[float, float]]:
    """SVG 경로를 꺾은선의 점으로 편다. 두 도구의 선은 M 뒤에 L, C(3차 베지어)나 Q(2차 베지어)만 쓰므로(모두 절대 좌표) 그것만
    받고, 곡선은 식대로 20토막으로 짚는다."""
    points = []
    for command, body in re.findall(r"([A-DF-Za-df-z])([^A-DF-Za-df-z]*)", d):  # e·E는 명령이 아니라 지수 표기다
        xy = [(float(x), float(y)) for x, y in re.findall(rf"({NUMBER}),({NUMBER})", body)]
        if command not in "MLCQ":
            raise SystemExit(f"선 경로에 이 스크립트가 모르는 명령이 있다: {command}{body}")
        group = {"M": 1, "L": 1, "C": 3, "Q": 2}[command]
        if not xy or len(xy) % group or (command != "M" and not points):
            raise SystemExit(f"선 경로의 {command} 명령에 좌표 수가 맞지 않는다: {command}{body}")
        if group == 1:
            points += xy
            continue
        for controls in zip(*(xy[i::group] for i in range(group))):
            curve = [points[-1], *controls]
            for t in (i / 20 for i in range(1, 21)):
                step = curve
                while len(step) > 1:  # 드카스텔조 — 이웃한 점 사이를 t로 거듭 나눈다
                    step = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(step, step[1:])]
                points.append(step[0])
    return points


def mermaid_triangles(svg: str) -> tuple[list[float], tuple[float, float, float, float]]:
    """상속 삼각형 끝과 Payment 상자 밑변 사이의 거리(삼각형마다)와, 두 삼각형을 감쌀 타원(SVG 좌표의 왼·위·오른·아래)."""
    node = re.search(r'id="[^"]*classId-Payment-\d+"[^>]*transform="translate\(([\d.]+),\s*([\d.]+)\)"><g[^>]*>'
                     r'<path d="M-[\d.]+ -([\d.]+)', svg)
    used = set(re.findall(r'marker-start="url\(#([^)]*extensionStart[^)]*)\)"', svg))  # 상속 선이 실제로 쓰는 삼각형 표식
    # 크기를 viewBox 비율로만 셈하므로 선 굵기를 곱하지 않는 userSpaceOnUse 표식만 받는다
    marker = len(used) == 1 and re.search(r'<marker[^>]*id="(' + re.escape(*used) + r')"[^>]*refX="([\d.]+)"[^>]*markerWidth="([\d.]+)"'
                                          r'[^>]*markerHeight="([\d.]+)"[^>]*markerUnits="userSpaceOnUse"[^>]*viewBox="0 0 ([\d.]+) ([\d.]+)"'
                                          r'[^>]*>\s*<polygon points="([^"]+)"', svg)
    if node is None or not marker:
        raise SystemExit("Mermaid SVG에서 Payment 상자나 상속 표식을 찾지 못했다 — Mermaid 판이 바뀌었으면 이 함수를 맞춘다")
    bottom = float(node[2]) + float(node[3])
    ref, mw, mh, vw, vh = (float(marker[i]) for i in range(2, 7))
    # 표식은 선 시작점에 refX를 맞추고 선 방향으로 돌아간다. 다각형에서 refX보다 가장 뒤쪽 꼭짓점까지가 삼각형 끝이다
    reach = (ref - min(float(p.split(",")[0]) for p in marker[7].split())) * min(mw / vw, mh / vh)
    starts = re.findall(r'<path d="M([\d.]+),([\d.]+)L([\d.]+),([\d.]+)[^"]*"[^>]*marker-start="url\(#'
                        + re.escape(marker[1]) + r'\)"', svg)
    if len(starts) != 2 or any(float(x0) != float(x1) or float(y1) <= float(y0) for x0, y0, x1, y1 in starts):
        raise SystemExit("Mermaid SVG의 상속 선이 둘이 아니거나 Payment 밑에서 곧게 내려가지 않는다 — 이 함수를 맞춘다")
    xs, tips = [float(x) for x, *_ in starts], [float(y) - reach for _, y, *_ in starts]
    return [tip - bottom for tip in tips], (min(xs) - 30, bottom - 10, max(xs) + 30, max(tips) + reach + 10)


def view_box(svg: str) -> tuple[float, float, float]:
    x, y, w = (float(v) for v in find(r'<svg[^>]*viewBox="([-\d.]+) ([-\d.]+) ([\d.]+)', svg, "SVG의 viewBox").groups())
    return x, y, w


def wrap(text: str, font: ImageFont.FreeTypeFont, width: float) -> list[str]:
    lines = [""]
    for word in text.split(" "):
        line = f"{lines[-1]} {word}".strip()
        if lines[-1] and font.getlength(line) > width:
            lines.append(word)
        else:
            lines[-1] = line
    return lines


def compose(panels: list[tuple[Image.Image, str, str, tuple]], footer: str, regular: Path, bold: Path) -> Image.Image:
    title_font, note_font, foot_font = ImageFont.truetype(bold, 60), ImageFont.truetype(regular, 44), ImageFont.truetype(regular, 36)
    pad, gap = 60, 110
    notes = [wrap(note, note_font, img.width) for img, _, note, _ in panels]
    head = pad + 80 + max(len(n) for n in notes) * 56 + 40
    width = pad * 2 + sum(img.width for img, *_ in panels) + gap * (len(panels) - 1)
    foot = wrap(footer, foot_font, width - pad * 2)
    height = head + max(img.height for img, *_ in panels) + 50 + len(foot) * 48 + pad
    canvas = Image.new("RGB", (width, height), "white")
    c = ImageDraw.Draw(canvas)
    x = pad
    for i, ((img, title, _, color), lines) in enumerate(zip(panels, notes)):
        c.text((x, pad), title, font=title_font, fill="black")
        for j, line in enumerate(lines):
            c.text((x, pad + 80 + j * 56), line, font=note_font, fill=color)
        canvas.paste(img, (x, head))
        x += img.width + gap
        if i < len(panels) - 1:
            c.line([(x - gap // 2, pad), (x - gap // 2, height - pad - len(foot) * 48 - 20)], fill=(210, 210, 210), width=3)
    for j, line in enumerate(foot):
        c.text((pad, height - pad - (len(foot) - j) * 48), line, font=foot_font, fill=GREY)
    return canvas


def main() -> None:
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__.split("\n\n")[-1])
    jar, cli = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    mmdc = cli / "node_modules" / ".bin" / "mmdc"
    record = json.loads((IMAGES / f"{NAME}.cysuml.json").read_text(encoding="utf-8"))
    classes, relations = len(record["classes"]), len(record["relations"])
    multiplicities = sum(k in r for r in record["relations"] for k in ("from_multiplicity", "to_multiplicity"))

    dot = run("java", "-Djava.awt.headless=true", "-jar", str(jar), "-testdot")
    if "Installation seems OK" not in dot:
        raise SystemExit(f"PlantUML이 Graphviz를 찾지 못했다 — 이 그림은 Graphviz로 그린다:\n{dot}")
    versions = {
        "plantuml": find(r"PlantUML version (\S+)", run("java", "-jar", str(jar), "-version"), "PlantUML 버전")[1],
        "graphviz": find(r"graphviz version (\S+)", dot, "Graphviz 버전")[1],
        "mermaid": json.loads((cli / "node_modules" / "mermaid" / "package.json").read_text())["version"],
        "mermaid-cli": json.loads((cli / "node_modules" / "@mermaid-js" / "mermaid-cli" / "package.json").read_text())["version"],
        "cysuml": version("cysuml"),
    }

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        puml = (IMAGES / f"{NAME}.puml").read_text(encoding="utf-8")
        (tmp / "pu.puml").write_text(puml, encoding="utf-8")
        hi, n = re.subn(r"^@startuml\r?\n", "@startuml\nskinparam dpi 220\n", puml, count=1)
        if n != 1:
            raise SystemExit(f"docs/images/{NAME}.puml이 @startuml 줄로 시작하지 않아 해상도를 높이지 못했다")
        (tmp / "pu-hi.puml").write_text(hi, encoding="utf-8")
        run("java", "-Djava.awt.headless=true", "-jar", str(jar), "-tsvg", str(tmp / "pu.puml"))
        run("java", "-Djava.awt.headless=true", "-jar", str(jar), "-tpng", str(tmp / "pu-hi.puml"))
        pu_svg = (tmp / "pu.svg").read_text(encoding="utf-8")
        found, touching = plantuml_labels(pu_svg)
        if found != multiplicities:
            raise SystemExit(f"PlantUML SVG에서 다중도 글자를 {multiplicities}개 가운데 {found}개만 찾았다")

        mm_args = [str(mmdc), "-i", str(IMAGES / f"{NAME}.mmd")]
        if len(sys.argv) == 4:
            (tmp / "pptr.json").write_text(json.dumps({"executablePath": sys.argv[3], "headless": "shell"}))
            mm_args += ["-p", str(tmp / "pptr.json")]
        run(*mm_args, "-o", str(tmp / "mm.svg"))
        run(*mm_args, "-o", str(tmp / "mm.png"), "-b", "white", "-s", "2")
        mm_svg = (tmp / "mm.svg").read_text(encoding="utf-8")
        gaps, ring = mermaid_triangles(mm_svg)
        if min(gaps) <= 0:
            raise SystemExit(f"Mermaid 상속 삼각형이 Payment 상자에 닿는다(틈 {gaps}) — 그림 설명을 고친다")
        mm_found, mm_touching = mermaid_labels(mm_svg)
        if mm_found != multiplicities or mm_touching:
            raise SystemExit(f"Mermaid 다중도 글자 {mm_found}개(입력은 {multiplicities}개) 가운데 {mm_touching}개가 닿는다 — 그림 설명을 고친다")

        async def draw():
            async with Client(server.mcp) as c:
                return await c.call_tool(record.pop("tool"), {**record, "out_dir": str(tmp)})

        result = anyio.run(draw)
        verdict = result.content[0].text
        if result.is_error or not verdict.startswith(Report.PASSED):
            raise SystemExit(f"cysUML 칸이 검사에 합격하지 못했다:\n{verdict}")

        pu = Image.open(tmp / "pu-hi.png").convert("RGB")
        ox, oy, ow = view_box(pu_svg)
        k = pu.width * SCALE_PU / ow
        pu = pu.resize((round(pu.width * SCALE_PU), round(pu.height * SCALE_PU)), Image.LANCZOS)
        d = ImageDraw.Draw(pu)
        for x, y in touching:
            r = 14 * k
            d.ellipse([(x - ox) * k - r, (y - oy) * k - r, (x - ox) * k + r, (y - oy) * k + r], outline=RED, width=4)
        mm = Image.open(tmp / "mm.png").convert("RGB")
        ox, oy, ow = view_box(mm_svg)
        k = mm.width * SCALE_MM / ow
        mm = mm.resize((round(mm.width * SCALE_MM), round(mm.height * SCALE_MM)), Image.LANCZOS)
        left, top, right, bottom = ring
        ImageDraw.Draw(mm).ellipse([(left - ox) * k, (top - oy) * k, (right - ox) * k, (bottom - oy) * k], outline=RED, width=4)
        cy = Image.open(tmp / f"{NAME}.png").convert("RGB")
        cy = cy.resize((round(cy.width * SCALE_CY), round(cy.height * SCALE_CY)), Image.LANCZOS)

    # 두 README는 본문과 그림 설명 글에 이 수들을 글로 적어 둔다. 수가 바뀌었으면 README와 어긋난 그림을 남기지 않게 그리기 전에 멈춘다
    said = {"README.md": [f"{classes} classes and {relations} relations", f"same {classes}-class model",
                          f"{len(touching)} of the {found} multiplicities"],
            "README.ko.md": [f"클래스 {classes}개·관계 {relations}개", f"같은 클래스 {classes}개 모델",
                             f"다중도 {found}개 가운데 {len(touching)}개"]}
    stale = [f"{name}: {text}" for name, texts in said.items() for text in texts
             if text not in (ROOT / name).read_text(encoding="utf-8")]
    if stale:
        raise SystemExit("README에 이 글이 없어 그림을 바꾸지 않았다 — 새로 센 수에 맞게 README를 고친 뒤 다시 돌린다:\n" + "\n".join(stale))

    v = versions
    NB = "\u00a0"  # 줄바꿈 없는 공백 — wrap이 도구 이름과 버전 사이에서 줄을 바꾸지 않게
    texts = {
        "": (FONTS / "LiberationSans-Regular.ttf", FONTS / "LiberationSans-Bold.ttf", [
            ("PlantUML (auto layout)", f"Red circles: {len(touching)} of {found} multiplicities touch an arrowhead or a line", RED),
            ("Mermaid (auto layout)", "Multiplicities stay clear. Red circle: the inheritance triangles stop short of Payment", RED),
            ("cysUML (the AI places, cysUML checks)", "Placed by the AI assistant in one draw; passes the check", GREEN),
        ], f"Same {classes} classes and {relations} relations in all three; PlantUML and Mermaid got no layout hints. "
           f"PlantUML{NB}{v['plantuml']} with Graphviz{NB}{v['graphviz']} (class and attribute icons hidden). "
           f"Mermaid{NB}{v['mermaid']} (mermaid-cli{NB}{v['mermaid-cli']}), default settings. cysUML{NB}{v['cysuml']}."),
        "-ko": (FONTS / "NotoSansKR-Regular.otf", FONTS / "NotoSansKR-Bold.otf", [
            ("PlantUML (자동 배치)", f"빨간 원: 다중도 {found}개 가운데 {len(touching)}개가 화살촉이나 선에 닿는다", RED),
            ("Mermaid (자동 배치)", "다중도 글자는 선에 닿지 않는다. 빨간 원: 상속 삼각형이 Payment에서 떨어져 있다", RED),
            ("cysUML (AI가 배치, cysUML이 검사)", "AI 어시스턴트가 한 번에 놓았고 검사에 합격했다", GREEN),
        ], f"세 칸 모두 같은 클래스 {classes}개·관계 {relations}개이고, PlantUML과 Mermaid에는 배치 힌트를 주지 않았다. "
           f"PlantUML{NB}{v['plantuml']}, Graphviz{NB}{v['graphviz']}(클래스·속성 아이콘만 숨김). "
           f"Mermaid{NB}{v['mermaid']}(mermaid-cli{NB}{v['mermaid-cli']}), 기본 설정. cysUML{NB}{v['cysuml']}."),
    }
    for suffix, (regular, bold, captions, footer) in texts.items():
        panels = [(img, title, note, color) for img, (title, note, color) in zip((pu, mm, cy), captions)]
        out = IMAGES / f"{NAME}{suffix}.png"
        compose(panels, footer, regular, bold).save(out)
        print(f"{out.relative_to(ROOT)}: PlantUML {len(touching)}/{found}, Mermaid 틈 {[round(g, 1) for g in gaps]}")


if __name__ == "__main__":
    main()
