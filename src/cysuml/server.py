"""MCP 서버: UML 그림을 그리는 도구를 stdio로 내놓는다(그림 목록은 README).

도구는 그린 PNG와 그 입력 파일(guide.INPUT_SUFFIX)을 저장하고, 검사 결과 글과 그림을 함께 돌려준다. 입력이 틀렸거나, 그림이
너무 커서 PNG로 못 그리거나, 저장할 폴더에 쓸 수 없으면 저장하지 않고 오류 결과(isError)로 돌려준다 — AI가 읽고 고칠 수 있게 예외
대신 결과로 낸다. 그림은 바꿔 넣었는데 입력 파일에서 멈춘 때만 그림이 바뀐 채 오류가 되고, 오류 글이 그렇다고 알린다.
새 그림의 도구 설명과 인자 설명은 그 그림 모듈이 guide의 공용 조각으로 만든다(처음부터 있던 두 도구의 설명은 여기 있다). 입력에
관한 글은 도구 설명이 아니라 인자 설명에 둔다(guide 머리말). 상자 그림(공용 엔진 boxdiagram이 그리는 그림) 도구는 _box_tool
하나로 등록한다.
"""
from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import secrets
import stat
import threading
import unicodedata
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from types import ModuleType
from typing import Annotated, Any, Callable, Optional, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent
from PIL import Image
from pydantic import Field, WithJsonSchema

from . import (activitydiagram, boxcheck, boxdiagram, classcheck, classdiagram, componentdiagram, deploymentdiagram,
               packagediagram, sequencecheck, sequencediagram, statediagram, usecasediagram)
from .canvas import MIN_SCALE, SCALE
from .guide import (ARGS_NOTE, COMMON_ARGS, DEFAULT_DIR, IMAGE_RESULT, INPUT_SUFFIX, MAX_IMAGE_EDGE, MEMBERS,
                    SAVED, SAVED_INPUT, drawn_as_given, errors_result, flow, place_extras, relation_fields, spacing_tips)
from .parsing import InputError
from .report import INPUT_ERROR, TOO_LARGE, Report, fmt_num, fmt_rect, plural
from .sequencediagram import MAX_FRAMES, MAX_MESSAGES, MAX_NOTES, MAX_PARTICIPANTS, LayoutError

MAX_NAME_BYTES = 200  # 파일 이름(확장자 빼고) UTF-8 길이 상한. 파일 시스템 한도는 보통 255바이트
NAME_FORBIDDEN = set('/\\:*?"<>|')

CLASS_TIPS = f"""Class diagram layout tips:
- Put the most connected class in the middle.
- For generalization and realization, put the parent on top and the children in one row below it.
- If lines cross or the check fails, first change the order and positions of the boxes, and if that does not help, give bend points \
(via).
{spacing_tips(classdiagram.SPEC, "relation names and multiplicities", f" (at least {classdiagram.MIN_WIDTH}px wide)")}"""

# 교류도 배치 버그를 비켜 가는 법
SEQUENCE_WAY_AROUND = ("change the order of participants or messages or the range a frame covers (first, last, branches, "
                       "before), shorten the text, or split the diagram")

SEQUENCE_FLOW = f"""Steps for a sequence diagram:
1. Choose the order of participants and messages, the messages each frame covers and where refs go, add notes if needed, and draw. \
Give no coordinates — the tool sets the lifeline spacing, the message heights and the activation bars.
2. Read the check result and look at the image. The tool lays out sequence diagrams, so a failure is a cysUML layout bug. If you \
still need the diagram, work around it by changing the input as the hint on each item says — {SEQUENCE_WAY_AROUND}. Do the same if \
an error says that the diagram could not be laid out.
3. Draw the corrected input with the same file_name (the files are overwritten).
Diagram size is a notice, not a failure. But even within the count limits, a diagram too large to render as PNG is an error, so \
split a diagram that many messages make long."""

INSTRUCTIONS = f"""cysUML draws UML diagrams as PNGs to put straight into documents, checks whether lines pass through elements or text, and \
returns the result with the image. You, the calling AI, lay out every diagram except the sequence diagram; cysUML draws at the \
coordinates it is given.
- draw_class_diagram: class diagram.
- draw_package_diagram: package diagram. Put classes and packages inside packages; components, artifacts and nodes can be drawn too.
- draw_component_diagram: component diagram. Draws components, provided interface balls, artifacts that implement components and \
classes that realize components. The element that uses an interface connects to its ball with a dependency arrow or a socket (a half \
circle around the ball).
- draw_deployment_diagram: deployment diagram. Put components, artifacts and nodes inside nodes, connect nodes with communication \
paths, and draw «deploy» from an element outside a node to the node.
- draw_use_case_diagram: use case diagram. Put use cases inside a system boundary. Connect them to actors outside with associations \
and to each other with «include» and «extend», and connect actors to actors, and use cases to use cases, with \
generalizations.
- draw_state_diagram: state diagram. Connect initial and final points, states and choice diamonds with transitions, and put states \
inside states.
- draw_activity_diagram: activity diagram. Connect initial and final points, actions, and decision and merge diamonds with flows.
- draw_sequence_diagram: sequence diagram. cysUML lays it out; you give the order of participants and messages, the messages each \
frame covers and where refs go, and notes if needed.
The kinds of failure and the layout tips of each diagram are in its tool description.
{SAVED_INPUT}

{flow()}

{SEQUENCE_FLOW}"""

CLASS_TOOL = f"""Draws a class diagram as a PNG and checks it. \
{drawn_as_given(classdiagram.SPEC.words)}

{ARGS_NOTE}

Result
- Text: the check result, where each box was drawn and its size, {SAVED}.
{place_extras(classdiagram.SPEC)}
{IMAGE_RESULT}
{errors_result(("classes", "relations"), "classes[0].left")}

{flow(classdiagram.SPEC, classcheck.KINDS)}

{CLASS_TIPS}"""

CLASS_ARGS = {  # 클래스도 도구의 그림 입력 인자 설명(인자 이름 → 글)
    "classes": f"""- classes: list of boxes (at least one).
  - name (required): relations refer to boxes by this name, so names must be unique.
  - left, top (required): top-left corner of the box.
  - kind: "class" (default), "abstract", "interface", "enum".
  - stereotype: the name without «».
  - attributes, operations: {MEMBERS}
  - literals: list of enum values (only if kind is "enum").
  - width, height: minimum size. Longer text makes the box larger (default width 90).""",
    "relations": relation_fields(classdiagram.SPEC),
}

SEQUENCE_TOOL = f"""Draws a sequence diagram as a PNG and checks it. The tool \
lays it out — it takes no coordinates, fits the lifeline spacing and the message heights to the text, and derives the activation \
bars from the messages.

{ARGS_NOTE}

Result
- Text: the check result, {SAVED}. Check items refer to messages, frames and notes by their \
place in the input (messages[3], frames[0], notes[0]) and to participants by name.
{IMAGE_RESULT}
{errors_result(("participants", "messages", "frames", "notes"), "messages[2].to", also=("a diagram the tool could not lay out",))}

{SEQUENCE_FLOW}"""

SEQUENCE_ARGS = {  # 교류도 도구의 그림 입력 인자 설명(인자 이름 → 글)
    "participants": f"""- participants: list of participants (at least one, up to {MAX_PARTICIPANTS}), placed from the left in this order.
  - name (required): messages refer to participants by this name, so names must be unique.
  - kind: "lifeline" (default), "actor".""",
    "messages": f"""- messages: list of messages (optional, up to {MAX_MESSAGES}), placed from the top in this order.
  - from, to (required): participant names. A lifeline can call itself (a call whose from and to are the same — a self-call). The bar \
of a self-call ends right away, and later messages are drawn as happening after it — put what happens inside a self-call in notes, \
saying which call it belongs to. A self-call of an actor, and a reply or create to itself, are not accepted.
  - kind: "call" (default), "reply" (return, a dashed line), "create" (creates a lifeline — the participant box of that lifeline goes \
at the height of this message).
  - name: message text. Always give it for a call (the operation called). For a reply give it only if there is a returned value, and \
for a create only to write a further line below «create».
  - Send a reply to the side that called: if A called B, from B to A. The other way round is drawn too, but its meaning is wrong.
  - A create cannot go to an actor, and must be the first message its lifeline sends or receives. The same lifeline can be created \
again only in another branch of the same alt — each branch draws the participant box at its own height, and a lifeline created in an \
earlier branch ends with that branch and cannot be used until it is created again.
  - The tool derives the activation bars. Usually a call opens a bar on the called lifeline, which closes when that lifeline replies \
or the calling side sends its next message (calls that an actor receives, the bars of self-calls and the surroundings of frames have \
rules of their own).""",
    "frames": f"""- frames: list of frames (optional, up to {MAX_FRAMES}). Frames refer to messages by index in messages (from 0). A frame is \
drawn across the whole diagram, and frames must not cover the same message (do not put a frame or a ref inside a frame).
  - kind (required): "loop", "opt", "alt", "ref".
  - loop, opt: first, last (required, the first and the last message covered), condition.
  - alt: branches (required, at least two). Give condition, first and last for every branch, with no gap between branches ("first" \
of a branch = "last" of the previous branch + 1). The condition of the last branch is often "else".
  - ref: name (required, the text in the box), before (required, the ref goes directly before the message at this index — at the very \
end if it equals the number of messages).
  - condition: written without brackets (the tool adds them).""",
    "notes": f"- notes: list of note texts (up to {MAX_NOTES}), gathered in order below the lifelines in the same diagram.",
}


def _version() -> str:
    try:
        return version("cysuml")
    except PackageNotFoundError:  # 설치하지 않은 소스에서 띄웠다
        return ""


mcp = MCPServer(name="cysUML", instructions=INSTRUCTIONS, version=_version())
_drawing = threading.Lock()  # 동기 도구는 스레드에서 돈다. 글꼴 객체를 함께 쓰므로 그리기는 한 번에 하나씩
_saving = threading.Lock()  # 같은 이름을 동시에 저장해도 그림과 입력 파일이 서로 다른 부름의 것으로 짝지어지지 않게


def _error(text: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)


def _file_name(raw: str) -> tuple[Optional[str], Optional[str]]:
    """(쓸 이름, 문제). 끝의 .png나 입력 파일의 끝(입력 파일 이름을 그대로 줬을 때)은 떼고, 경로를 가리키거나 파일 이름으로 못 쓰는
    글자가 들면 문제를 돌려준다."""
    name = unicodedata.normalize("NFC", raw.strip())
    for suffix in (".png", INPUT_SUFFIX):
        if name.lower().endswith(suffix):
            name = name[:-len(suffix)].rstrip()
            break
    if not name:
        return None, "file_name is empty"
    bad = sorted({c for c in name if c in NAME_FORBIDDEN or unicodedata.category(c).startswith("C")})
    if bad:
        return None, (f"file_name has characters that cannot be used in a file name: {', '.join(repr(c) for c in bad)}. "
                      "Give the folder in out_dir")
    if name.startswith("."):
        return None, "file_name cannot start with a dot (.)"
    if len(name.encode()) > MAX_NAME_BYTES:
        return None, f"file_name is too long (up to {MAX_NAME_BYTES} bytes in UTF-8)"
    return name, None


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _shrink(img: Image.Image) -> Image.Image:
    w, h = img.size
    if max(w, h) <= MAX_IMAGE_EDGE:
        return img
    k = MAX_IMAGE_EDGE / max(w, h)
    return img.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)


def _record(tool: str, name: str, data: dict, scale: float) -> bytes:
    """입력 파일의 내용: 그린 도구, file_name, 그린 입력, scale. 그대로 그 도구에 넣으면 같은 그림이 나온다(tool은 SDK가 모르는
    인자로 버린다). scale은 기본값이어도 넣어 기본값이 바뀌어도 같은 크기로 그린다. out_dir은 넣지 않는다 — 문서와 함께 커밋되는
    파일에 절대 경로가 남지 않고, 폴더를 옮겨도 쓸 수 있게."""
    record = {"tool": tool, "file_name": name, **data, "scale": scale}

    def one(v: Any) -> str:
        return json.dumps(v, ensure_ascii=False)

    def field(key: str, value: Any) -> str:
        # README 예시처럼 목록의 항목 하나를 한 줄에 쓴다 — 읽기 쉽고, 커밋하면 고친 항목만 diff에 나온다
        if not (isinstance(value, list) and value):
            return f"  {one(key)}: {one(value)}"
        items = ",\n".join(f"    {one(item)}" for item in value)
        return f"  {one(key)}: [\n{items}\n  ]"
    text = "{\n" + ",\n".join(field(k, v) for k, v in record.items()) + "\n}\n"
    # 짝 없는 서로게이트는 parsing이 거르지만, 남더라도 \ud800 꼴 JSON 이스케이프로 쓴다
    return text.encode("utf-8", "backslashreplace")


def _is_dir(path: Path) -> bool:
    """path 자리 자체가 폴더인지(링크는 따라가지 않는다 — 바꿔 넣으면 링크가 바뀐다). 없으면 False, 폴더를 탐색하지 못하는 등의 오류는
    올린다 — Path.is_dir은 파이썬 버전마다 오류를 삼키는 범위가 달라 쓰지 않는다(3.14는 모두 삼킨다)."""
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except FileNotFoundError:
        return False


def _stage(path: Path, data: bytes) -> Path:
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    try:
        with open(tmp, "xb") as f:
            f.write(data)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise
    return tmp


def _knows_home(given: str) -> bool:
    """'~'로 시작하는 given을 풀 홈 폴더를 아는지. '~이름'은 그 폴더가 있어야 안다 — Windows의 expanduser는 사용자 목록을 보지 않아 없는
    사용자도 푼다. 이름 없는 '~'는 풀리기만 하면 된다."""
    head = Path(given).parts[0]  # "~"나 "~이름"
    user = head[1:]
    if ":" in user or (user and not user.strip(". ")):  # 이런 사용자 이름은 없다 — Windows에서는 드라이브나 홈 폴더들의 위 폴더로 풀린다
        return False
    try:
        home = os.path.expanduser(head)
    except ValueError:  # 이름에 NUL 글자 등
        return False
    return not home.startswith("~") and (not user or os.path.isdir(home))


def _save(png: bytes, record: bytes, out_dir: Optional[str], name: str) -> tuple[Optional[tuple[Path, Path]], Optional[str]]:
    """((저장한 그림 경로, 입력 파일 경로), 문제). 비었거나 공백뿐인 out_dir은 주지 않은 것으로 본다. 두 파일을 임시 파일에 다 쓴
    뒤 바꿔 넣는다 — 쓰다 실패하거나 같은 이름으로 동시에 써도 깨진 파일이 남지 않는다. 그림을 먼저 바꿔 넣는다: 흔한 실패(Windows
    에서 뷰어가 PNG를 잡고 있다)에는 둘 다 그대로 두고, 그림만 바뀐 채 멈추면 옛 입력 파일을 지워 다음에 그 파일을 이 그림의 입력으로
    읽어 고치는 일을 막는다."""
    given = (out_dir or "").strip()
    if given.startswith("~") and not _knows_home(given):
        return None, f"Cannot expand the '~' in out_dir {given!r} to a home folder. Nothing was saved — give out_dir as an absolute path."
    try:
        folder = Path(os.path.abspath(os.path.expanduser(given or DEFAULT_DIR)))
    except OSError as e:  # 서버 작업 폴더가 지워졌다
        return None, (f"The server's working folder is unknown, so there is nowhere to save ({e.strerror or e}). Give an "
                      "absolute path in out_dir.")
    image, kept = folder / f"{name}.png", folder / f"{name}{INPUT_SUFFIX}"
    files = ((image, png), (kept, record))
    where = f"out_dir {folder}" if given else f"the default folder {folder} ({DEFAULT_DIR}/ under the server's working folder)"
    staged: list[tuple[Path, Path]] = []
    done: list[Path] = []
    at = image  # 실패하면 오류 글에 쓸 자리 — 실패할 수 있는 단계마다 그 단계가 다루는 파일로 바꿔 둔다
    left = ""  # 그림만 바뀐 채 멈췄을 때 옛 입력 파일이 어떻게 됐는지
    try:
        with _saving:
            folder.mkdir(parents=True, exist_ok=True)
            for path, _ in files:  # 한쪽만 바꿔 넣은 채 멈추지 않게 먼저 본다
                at = path
                if _is_dir(path):  # 폴더는 쓸 수 있으니 다른 폴더가 아니라 그 자리를 비우라고 한다
                    return None, (f"Could not save the diagram — there is a folder named {path.name} in {where}. Move that "
                                  "folder or give another file_name.")
            for path, data in files:
                at = path
                staged.append((_stage(path, data), path))
            for tmp, path in staged:
                at = path
                try:
                    os.replace(tmp, path)
                except OSError:
                    if done:  # 잠금 안에서 지운다 — 밖이면 그 사이 다른 부름이 저장한 새 입력 파일을 지울 수 있다
                        try:
                            kept.unlink()
                            left = f"The earlier {kept.name} did not match this diagram, so it was deleted"
                        except FileNotFoundError:
                            left = f"There is no {kept.name}"
                        except OSError:
                            left = f"The earlier {kept.name} is still there and does not match this diagram (it could not be deleted)"
                    raise
                done.append(path)
    except (OSError, ValueError) as e:  # ValueError: 경로에 NUL 글자
        reason = e.strerror if isinstance(e, OSError) and e.strerror else e
        if done:
            return None, (f"Could not save the input file — the diagram {image.name} was written to {where}, but "
                          f"{kept.name} could not be written ({reason}). {left}. Remove what blocks it and draw again with "
                          "the same input.")
        return None, (f"Could not save the diagram — cannot write {at.name} to {where} ({reason}). If another program (such "
                      "as an image viewer) holds the file, close it and draw again with the same input; if the folder is "
                      "not writable, give a writable folder in out_dir as an absolute path.")
    finally:
        for tmp, path in staged:
            if path not in done:
                with contextlib.suppress(OSError):
                    tmp.unlink()
    return (image, kept), None


def _places(drawing: boxdiagram.Drawing) -> list[str]:
    """AI가 배치하는 그림의 요소마다 그린 자리(클래스도는 "Box positions"). 모양 밖 이름이 있는 요소는 모양 자리를, 선이 모양
    가운데에서 비켜난 점을 향하는 요소(aims_aside를 켠 모양)는 그 점을, 공유 줄기를 받는 관계 종류마다 향하는 점이 나뉜 요소
    (PlacedBox.aims)는 "generalization aim point x, y"처럼 종류마다의 점을 함께 적는다."""
    relations = drawing.layout.spec.relations

    def one(p: boxdiagram.PlacedBox) -> str:
        assert p.anchor is not None
        shape = f", shape {fmt_rect(p.shape_rect)}" if p.shape_rect != p.rect else ""
        aim = f", aim point {fmt_num(p.anchor[0])}, {fmt_num(p.anchor[1])}" if boxdiagram.aims_off_center(p.shape) else ""
        aim += "".join(f", {boxdiagram.kind_aim(relations[k].label, fmt_num(x), fmt_num(y))}" for k, (x, y) in p.aims)
        return f"{p.key} ({fmt_rect(p.rect)}{shape}{aim})"
    return [f"{drawing.layout.spec.words.places} (left, top, width×height): " + ", ".join(one(p) for p in drawing.layout.boxes)]


D = TypeVar("D", boxdiagram.Drawing, sequencediagram.Drawing)


def _draw(tool: str, file_name: str, data: dict, scale: float, render: Callable[[dict, float], D],
          check: Callable[[D], Report], out_dir: Optional[str],
          extra_lines: Optional[Callable[[D], list[str]]] = None) -> CallToolResult:
    """render(data, scale)로 그려 check로 검사하고, 그림과 입력 파일(그린 도구 tool과 data)을 저장해 돌려준다. extra_lines(그린
    것)는 검사 결과 뒤에 붙이는 줄이다. file_name 문제는 그림 입력 오류와 함께 모아 알린다."""
    name, problem = _file_name(file_name)
    problems = [problem] if problem else []
    with _drawing:
        try:
            drawing = render(data, scale)
        except InputError as e:
            problems += e.problems
        except LayoutError as e:  # file_name 문제가 함께 있으면 그것부터 알린다
            if not problems:
                return _error(f"Could not lay out the sequence diagram — {e}. No files were saved. The input is valid, "
                              f"but cysUML could not find a layout; to work around it, {SEQUENCE_WAY_AROUND}.")
        if problems:
            return _error(f"{INPUT_ERROR} — {plural(len(problems), 'problem')}\n" + "\n".join(f"- {p}" for p in problems))
        report = check(drawing)
        extra = extra_lines(drawing) if extra_lines else []
        if report.png_size is None:
            return _error("\n".join([f"{TOO_LARGE} — no PNG was drawn and no files were saved.", report.summary(), *extra]))
        img = drawing.canvas.to_image()
    full = _png(img)
    saved, problem = _save(full, _record(tool, name, data, scale), out_dir, name)
    if problem:
        return _error("\n".join([problem, "", report.summary(), *extra]))
    image_path, input_path = saved
    shown = _shrink(img)
    lines = [report.summary(), *extra, f"Saved: {image_path} ({img.width}×{img.height}px), input {input_path}"]
    if shown is not img:
        lines.append(f"The returned image was shrunk to {MAX_IMAGE_EDGE}px on its long side ({shown.width}×{shown.height}px). "
                     "The saved image has the full size.")
    data_b64 = base64.b64encode(full if shown is img else _png(shown)).decode("ascii")
    return CallToolResult(content=[
        TextContent(type="text", text="\n".join(lines)),
        ImageContent(type="image", data=data_b64, mime_type="image/png"),
    ])


# 그림 입력(classes·messages 등)은 모양을 검사하지 않고 받는다 — 파서가 자리 붙은 오류를 한 번에 모아 알린다
def _listed(description: str, item: str = "object") -> WithJsonSchema:
    return WithJsonSchema({"type": "array", "items": {"type": item}, "description": description})


def _list_arg(description: str, item: str = "object") -> Any:
    return Annotated[Any, _listed(description, item)]


FileName = Annotated[str, Field(description=COMMON_ARGS["file_name"])]
OutDir = Annotated[Optional[str], Field(description=COMMON_ARGS["out_dir"])]
Scale = Annotated[float, Field(ge=MIN_SCALE, allow_inf_nan=False, description=COMMON_ARGS["scale"])]


CLASS_NAME = "draw_class_diagram"


@mcp.tool(name=CLASS_NAME, description=CLASS_TOOL)
def draw_class_diagram(
        file_name: FileName,
        classes: _list_arg(CLASS_ARGS["classes"]),
        relations: _list_arg(CLASS_ARGS["relations"]) = None,
        out_dir: OutDir = None,
        scale: Scale = SCALE,
) -> CallToolResult:
    data = {"classes": classes} if relations is None else {"classes": classes, "relations": relations}
    return _draw(CLASS_NAME, file_name, data, scale, classdiagram.render, classcheck.check, out_dir, _places)


def _box_tool(name: str, diagram: ModuleType) -> None:
    """상자 그림 도구 하나를 등록한다. 그림 모듈(diagram)의 render·TOOL·ARGS(elements·relations 인자 설명)를 쓰고, 인자는
    file_name·elements·relations·out_dir·scale이다."""
    def tool(file_name, elements, relations=None, out_dir=None, scale=SCALE):
        data = {"elements": elements} if relations is None else {"elements": elements, "relations": relations}
        return _draw(name, file_name, data, scale, diagram.render, boxcheck.check, out_dir, _places)

    # SDK는 함수 이름으로 입력 스키마 이름(<이름>Arguments)을 짓고, 글자로 남은 주석을 그 함수의 모듈에서 풀어 인자 설명을
    # 도구마다 바꿀 수 없다 — 이름은 도구 이름으로, 주석은 글자가 아닌 타입으로 준다
    tool.__name__ = tool.__qualname__ = name
    tool.__annotations__ = {"file_name": FileName, "elements": _list_arg(diagram.ARGS["elements"]),
                            "relations": _list_arg(diagram.ARGS["relations"]), "out_dir": OutDir, "scale": Scale,
                            "return": CallToolResult}
    mcp.add_tool(tool, name=name, description=diagram.TOOL)


_box_tool("draw_package_diagram", packagediagram)
_box_tool("draw_component_diagram", componentdiagram)
_box_tool("draw_deployment_diagram", deploymentdiagram)
_box_tool("draw_use_case_diagram", usecasediagram)
_box_tool("draw_state_diagram", statediagram)
_box_tool("draw_activity_diagram", activitydiagram)


SEQUENCE_NAME = "draw_sequence_diagram"


@mcp.tool(name=SEQUENCE_NAME, description=SEQUENCE_TOOL)
def draw_sequence_diagram(
        file_name: FileName,
        participants: _list_arg(SEQUENCE_ARGS["participants"]),
        messages: _list_arg(SEQUENCE_ARGS["messages"]) = None,
        frames: _list_arg(SEQUENCE_ARGS["frames"]) = None,
        notes: _list_arg(SEQUENCE_ARGS["notes"], "string") = None,
        out_dir: OutDir = None,
        scale: Scale = SCALE,
) -> CallToolResult:
    given = {"messages": messages, "frames": frames, "notes": notes}
    data = {"participants": participants, **{k: v for k, v in given.items() if v is not None}}
    return _draw(SEQUENCE_NAME, file_name, data, scale, sequencediagram.render, sequencecheck.check, out_dir)
