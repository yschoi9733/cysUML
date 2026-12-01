"""그림마다의 parsing이 함께 쓰는 것(그림 목록은 README): 틀린 입력(InputError), 자리 표기(at), 값 보이기(show), 공용 Reader.

Reader는 틀린 곳을 만나도 멈추지 않고 문제를 모은다. 문제마다 "classes[0].left: …"처럼 입력 안의 자리를 붙인다.
그림마다 다른 부분은 Reader를 이어받아 더한다.
"""
from __future__ import annotations

from typing import Any, Optional

from . import text as T


class InputError(ValueError):
    """틀린 입력. problems는 문제마다 한 줄이다."""

    def __init__(self, problems):
        self.problems = tuple(problems)
        super().__init__("\n".join(self.problems))


def show(v: Any) -> str:
    try:
        s = repr(v)
    except ValueError:  # 파이썬이 글자로 바꾸지 않는 아주 큰 정수(4300자리 넘게)
        return "(a very large integer)"
    return s if len(s) <= 40 else s[:37] + "..."


def at(path: str, key) -> str:
    return f"{path}[{key}]" if isinstance(key, int) else f"{path}.{key}" if path else str(key)


class Reader:
    def __init__(self):
        self.problems: list[str] = []

    def fail(self, path: str, message: str) -> None:
        self.problems.append(f"{path or 'input'}: {message}")

    def obj(self, v, path: str, fields: tuple[str, ...], required: tuple[str, ...] = ()) -> Optional[dict]:
        if not isinstance(v, dict):
            self.fail(path, f"must be an object (got {show(v)})")
            return None
        for k in v:
            if k not in fields:
                self.fail(at(path, k) if isinstance(k, str) else path,
                          f"unknown field{'' if isinstance(k, str) else f' {show(k)}'}. Allowed fields: {', '.join(fields)}")
        for k in required:
            if k not in v:
                self.fail(path, f"missing field '{k}'")
        return v

    def items(self, v, path: str) -> list:
        if not isinstance(v, (list, tuple)):
            self.fail(path, f"must be a list (got {show(v)})")
            return []
        return list(v)

    def text(self, v, path: str, bold: bool = False, name: bool = False) -> Optional[str]:
        """name이면 상자·참여자를 가리키는 이름이라 앞뒤 공백을 뗀다("A "와 "A"를 같은 것으로)."""
        if not isinstance(v, str):
            self.fail(path, f"must be a string (got {show(v)})")
            return None
        if not v.strip():
            self.fail(path, "is empty")
            return None
        try:
            T.text_width(v, bold)
        except ValueError as e:
            self.fail(path, str(e))
            return None
        return T.normalize(v).strip() if name else T.normalize(v)

    def flag(self, v, path: str) -> bool:
        if not isinstance(v, bool):
            self.fail(path, f"must be true or false (got {show(v)})")
            return False
        return v

    def choice(self, v, path: str, options: tuple[str, ...]) -> Optional[str]:
        if not isinstance(v, str) or v not in options:
            self.fail(path, f"must be one of {' · '.join(repr(o) for o in options)} (got {show(v)})")
            return None
        return v
