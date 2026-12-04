"""bench/(모델별 배치 측정)는 cysUML 내부(도구별 SPEC·parse)에 기대어 그린 입력을 문제와 견준다. 그 내부를 바꿔도 측정이
조용히 깨지지 않는지 본다."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench"))
import run_bench as bench  # noqa: E402

PROBLEM_IDS = list(bench.PROBLEMS) + list(bench.WRITTEN)


@pytest.mark.parametrize("pid", PROBLEM_IDS)
def test_problem_is_read_and_matches_itself(pid):
    tool, spec = bench.load_problem(pid)
    bench.problem_shape(spec, tool)
    assert bench.faithful(json.loads(json.dumps(spec)), spec, tool)


@pytest.mark.parametrize("pid", list(bench.PROBLEMS))
def test_layout_fields_are_not_compared(pid):
    # 자리가 든 docs/images/ 입력(README 예시와, 지금 README에는 없는 옛 전후 그림 fixed)과, 거기서 자리를 지운 문제는 같은
    # 그림으로 본다(자리 칸은 견주지 않는다)
    drawn = json.loads((bench.EXAMPLES / f"{bench.PROBLEMS[pid]}.cysuml.json").read_text(encoding="utf-8"))
    tool, spec = bench.load_problem(pid)
    assert bench.faithful(drawn, spec, tool)


def test_changed_diagram_is_not_faithful():
    tool, spec = bench.load_problem("order")
    dropped = json.loads(json.dumps(spec))
    dropped["relations"].pop()
    assert not bench.faithful(dropped, spec, tool)


CLASS = "draw_class_diagram"
NODES = "draw_deployment_diagram"
TWO_CLASSES = {"classes": [{"name": "A"}, {"name": "B"}]}


@pytest.mark.parametrize("given, drawn, same", [
    # 연관은 양 끝을 바꾸면서 navigable·다중도도 맞바꾸면 같은 그림이다
    ({"kind": "association", "from": "A", "to": "B"},
     {"kind": "association", "from": "B", "to": "A", "navigable": "from"}, True),
    ({"kind": "association", "from": "A", "to": "B", "navigable": "none", "from_multiplicity": "1", "to_multiplicity": "*"},
     {"kind": "association", "from": "B", "to": "A", "navigable": "none", "from_multiplicity": "*", "to_multiplicity": "1"},
     True),
    ({"kind": "association", "from": "A", "to": "B"}, {"kind": "association", "from": "B", "to": "A"}, False),
    # navigable: none으로 화살촉을 없애면 바뀐 그림이다(모델이 실제로 이렇게 바꿔 합격했다)
    ({"kind": "association", "from": "A", "to": "B"},
     {"kind": "association", "from": "A", "to": "B", "navigable": "none"}, False),
    # 집합은 마름모 쪽이 정해져 있어 뒤집으면 바뀐 그림이다
    ({"kind": "aggregation", "from": "A", "to": "B", "navigable": "none"},
     {"kind": "aggregation", "from": "B", "to": "A", "navigable": "none"}, False),
])
def test_relation_direction(given, drawn, same):
    assert bench.faithful({**TWO_CLASSES, "relations": [drawn]}, {**TWO_CLASSES, "relations": [given]}, CLASS) == same


def test_renamed_ids_are_the_same_but_rewired_flows_are_not():
    tool, spec = bench.load_problem("loan-xxl")
    renamed = json.loads(json.dumps(spec))
    ids = {e["id"]: f"n{i}" for i, e in enumerate(renamed["elements"]) if not e.get("name")}
    for e in renamed["elements"]:
        if e.get("id") in ids:
            e["id"] = ids[e["id"]]
    for r in renamed["relations"]:
        r["from"], r["to"] = ids.get(r["from"], r["from"]), ids.get(r["to"], r["to"])
    assert bench.faithful(renamed, spec, tool)
    rewired = json.loads(json.dumps(spec))
    flow = next(r for r in rewired["relations"] if r["from"] == "score ok?" and r.get("name") == "[no]")
    flow["to"] = "approved"
    assert not bench.faithful(rewired, spec, tool)


@pytest.mark.parametrize("given, drawn, same", [
    ("PaymentGatewayAdapter", ["PaymentGateway", "Adapter"], True),  # 긴 한 단어를 줄로 나눔
    ("Order Service", ["Order", "Service"], True),
    ("Order Service", "OrderService", False),  # 띄어쓰기를 빼면 다른 이름이다
])
def test_names(given, drawn, same):
    def one(name):
        return {"elements": [{"kind": "node", "id": "n", "name": name}], "relations": []}

    assert bench.faithful(one(drawn), one(given), NODES) == same


INIT = {"type": "system", "subtype": "init", "mcp_servers": [{"name": "cysuml", "status": "connected"}],
           "tools": ["mcp__cysuml__draw_class_diagram"]}


def _draws(spec, verdicts):
    events = []
    for n, text in enumerate(verdicts):
        events.append({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": f"t{n}", "name": "mcp__cysuml__draw_class_diagram", "input": spec}]}})
        events.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": f"t{n}", "content": text}]}})
    return events


FAIL, PASS = "Failed — 1 problem", "Passed — done"
ENDED = {"type": "result", "subtype": "success"}


@pytest.mark.parametrize("events, exit, timed_out, subtype, measured", [
    ([INIT, lambda s: _draws(s, [FAIL, PASS]), ENDED], 0, False, "success", True),
    ([INIT, lambda s: _draws(s, [FAIL]), {"type": "result", "subtype": "error_max_budget_usd", "is_error": True}],
     1, False, "error_max_budget_usd", True),
    # API 오류로 10번 전에 끊기면 상태 번호와 상관없이 잰 것이 아니다(모델 탓인 400도)
    ([INIT, {"type": "result", "subtype": "success", "is_error": True, "api_error_status": 529}], 1, False, "api_error",
     False),
    ([INIT, {"type": "result", "subtype": "success", "is_error": True, "result": "API Error: 401 bad key"}], 1, False,
     "api_error", False),
    ([INIT, {"type": "result", "subtype": "success", "is_error": True, "api_error_status": 400,
             "result": "Your credit balance is too low"}], 1, False, "api_error", False),
    ([INIT, lambda s: _draws(s, [FAIL]), {"type": "result", "subtype": "success", "is_error": True,
                                          "api_error_status": 400, "result": "Prompt is too long"}],
     1, False, "api_error", False),
    ([], 1, False, "no_init", False),
    ([INIT], None, True, "no_answer (timeout)", False),
    ([INIT, lambda s: _draws(s, [FAIL])], None, True, "timeout", True),
    ([INIT, lambda s: _draws(s, [FAIL])], 0, False, "no_result", False),
])
def test_run_classification(events, exit, timed_out, subtype, measured):
    # 실행 기록(stream-json 이벤트)에서 실행을 어떻게 가르는지: 잰 실행인지, 표에서 뺄 실행인지
    tool, spec = bench.load_problem("order")
    flat = [x for e in events for x in (e(spec) if callable(e) else [e])]
    meta = {"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": exit, "wall_s": 9.0}
    row = bench.build_row(meta, [json.dumps(x) for x in flat], tool, spec, timed_out)
    assert row["subtype"] == subtype and bench.is_measured(row["subtype"]) == measured


def test_tool_listed_at_init_means_the_model_could_draw():
    # MCP 상태가 pending이어도 그리기 도구가 목록에 있었으면, 그리지 않고 끝난 것은 모델의 판단이다
    tool, spec = bench.load_problem("order")
    pending = {**INIT, "mcp_servers": [{"name": "cysuml", "status": "pending"}]}
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 1, "wall_s": 9.0},
                          [json.dumps(e) for e in [pending, {"type": "result", "subtype": "error_max_turns"}]],
                          tool, spec, False)
    assert row["subtype"] == "error_max_turns" and bench.is_measured(row["subtype"])


def test_mcp_transport_error_is_not_the_models_failure():
    # 그리는 도중 MCP 서버가 끊긴 실행은 모델을 잰 것이 아니다
    tool, spec = bench.load_problem("order")
    events = [INIT, *_draws(spec, [FAIL, "MCP error -32000: Connection closed"])]
    events[-1]["message"]["content"][0]["is_error"] = True
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 0, "wall_s": 9.0},
                          [json.dumps(e) for e in [*events, ENDED]], tool, spec, False)
    assert row["verdicts"] == "fail mcp_error" and not bench.is_measured(row["subtype"])


def test_mcp_error_then_more_draws_is_measured():
    # MCP가 잠깐 끊긴 뒤에도 계속 그렸으면 모델을 잰 실행이다
    tool, spec = bench.load_problem("order")
    events = [INIT, *_draws(spec, [FAIL, "MCP error -32001: Request timed out", FAIL])]
    events[4]["message"]["content"][0]["is_error"] = True  # 두 번째 호출의 도구 결과
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 0, "wall_s": 9.0},
                          [json.dumps(e) for e in [*events, ENDED]], tool, spec, False)
    assert row["verdicts"] == "fail mcp_error fail" and bench.is_measured(row["subtype"])


def test_timeout_before_any_draw_is_not_measured_even_after_text():
    # 말만 하고 한 번도 그리지 않은 채 시간이 다 가면 API가 멈춘 것과 가를 수 없어 뺀다
    tool, spec = bench.load_problem("order")
    talk = {"type": "assistant", "message": {"content": [{"type": "text", "text": "생각 중"}]}}
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": None, "wall_s": 9.0},
                          [json.dumps(e) for e in [INIT, talk]], tool, spec, True)
    assert row["subtype"] == "no_answer (timeout)"


def test_tool_exception_and_internal_crash_are_not_the_models_failure():
    tool, spec = bench.load_problem("order")
    meta = {"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 0, "wall_s": 9.0}
    # cysUML 도구가 예외를 낸 뒤 더 그리지 않았다
    events = [INIT, *_draws(spec, [FAIL, "Error executing tool draw_class_diagram: KeyError 'x'"])]
    events[-1]["message"]["content"][0]["is_error"] = True
    row = bench.build_row(meta, [json.dumps(e) for e in [*events, ENDED]], tool, spec, False)
    assert row["verdicts"] == "fail tool_error" and row["subtype"] == "tool_error"
    # claude 안의 오류로 끝났다(결과 이벤트는 냈다)
    crash = {"type": "result", "subtype": "error_during_execution", "is_error": True}
    row = bench.build_row(meta, [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL]), crash]], tool, spec, False)
    assert row["subtype"] == "no_result"


def test_timeout_after_a_draw_is_the_models_failure_even_mid_tool_call():
    # 한 번이라도 그린 뒤의 시간 초과는 모델의 불합격이다(도구 호출 중에 끊겼어도 — 큰 그림은 그리는 데도 시간이 든다)
    tool, spec = bench.load_problem("order")
    unanswered = {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "late", "name": "mcp__cysuml__draw_class_diagram", "input": spec}]}}
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": None, "wall_s": 9.0},
                          [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL]), unanswered]], tool, spec, True)
    assert row["verdicts"] == "fail missing" and row["subtype"] == "timeout" and bench.is_measured(row["subtype"])


def test_budget_cut_during_a_tool_call_is_the_models_failure():
    # 옛 기록에 실제로 있는 꼴: 도구 호출이 끝나기 전에 비용 상한으로 claude가 스스로 끝났다(도구가 멈춘 것이 아니다)
    tool, spec = bench.load_problem("order")
    pending = {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "late", "name": "mcp__cysuml__draw_class_diagram", "input": spec}]}}
    budget = {"type": "result", "subtype": "error_max_budget_usd", "is_error": True}
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 1, "wall_s": 9.0},
                          [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL]), pending, budget]], tool, spec, False)
    assert row["verdicts"] == "fail missing" and row["subtype"] == "error_max_budget_usd"


def test_blind_spots_are_elements_the_comparison_cannot_tell_apart():
    # 이름 있는 행동 A에서 저마다 흐름을 받는 이름 없는 합류 6개의 고리: 모두 이름 있는 요소에 닿지만 꼬리표가 겹친다
    ring = {"elements": [{"kind": "initial", "id": "s"}, {"kind": "action", "name": "A"}]
            + [{"kind": "merge", "id": f"m{i}"} for i in range(6)],
            "relations": [{"from": "s", "to": "A"}] + [{"from": "A", "to": f"m{i}"} for i in range(6)]
            + [{"from": f"m{i}", "to": f"m{(i + 1) % 6}"} for i in range(6)]}
    assert set(bench.blind_spots(ring, "draw_activity_diagram")) == {f"m{i}" for i in range(6)}
    # 이름이 겹쳐도 비대칭 사슬은 꼬리표가 모두 갈려 경고하지 않는다
    chain = {"elements": [{"kind": "initial", "id": "s"}, {"kind": "action", "id": "a1", "name": "Item"},
                          {"kind": "action", "id": "a2", "name": "Item"}, {"kind": "merge", "id": "m1"},
                          {"kind": "final", "id": "f"}],
             "relations": [{"from": "s", "to": "a1"}, {"from": "a1", "to": "m1"}, {"from": "m1", "to": "a2"},
                           {"from": "a2", "to": "f"}]}
    assert bench.blind_spots(chain, "draw_activity_diagram") == []


@pytest.mark.parametrize("pid", PROBLEM_IDS)
def test_every_problem_is_fully_told_apart(pid):
    # RESULTS.md 한계 절의 근거: 지금 문제는 대조가 모든 요소를 서로 다른 꼬리표로 가른다
    tool, spec = bench.load_problem(pid)
    assert bench.blind_spots(spec, tool) == []


def test_non_object_lines_are_skipped():
    tool, spec = bench.load_problem("order")
    lines = ["null", "3", '"x"', *[json.dumps(e) for e in [INIT, *_draws(spec, [PASS]), ENDED]]]
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 0, "wall_s": 9.0},
                          lines, tool, spec, False)
    assert row["passed"] and row["subtype"] == "success"


def test_classification_does_not_depend_on_branch_order():
    # 고장 판정은 시간 초과보다, API 오류는 끝난 꼴보다 먼저 본다. 멈출 때 끊어 끝의 결과가 없는 실행은 stopped다
    tool, spec = bench.load_problem("order")
    meta = {"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": None, "wall_s": 9.0}
    broken = [INIT, *_draws(spec, [FAIL, "MCP error -32000: Connection closed"])]
    broken[-1]["message"]["content"][0]["is_error"] = True
    row = bench.build_row(meta, [json.dumps(e) for e in broken], tool, spec, True)
    assert row["subtype"] == "mcp_failed: during run (timeout)" and not bench.is_measured(row["subtype"])
    row = bench.build_row(meta | {"exit": -9, "signaled": True}, [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL])]],
                          tool, spec, False)
    assert row["subtype"] == "stopped"
    overload = {"type": "result", "subtype": "success", "is_error": True, "api_error_status": 529}
    row = bench.build_row(meta | {"exit": 1}, [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL]), overload]],
                          tool, spec, False)
    assert row["subtype"] == "api_error"


def test_result_is_settled_when_the_ten_draws_are_answered():
    # 10번째 그리기가 답을 기다리는 중이면 결과가 정해진 것이 아니고, 고장으로라도 답을 받았으면 정해졌다
    tool, spec = bench.load_problem("order")
    meta = {"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": -9, "wall_s": 9.0, "signaled": True}
    pending = {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "late", "name": "mcp__cysuml__draw_class_diagram", "input": spec}]}}
    row = bench.build_row(meta, [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL] * 9), pending]], tool, spec, False)
    assert row["draws"] == 10 and row["subtype"] == "stopped"
    broken = [INIT, *_draws(spec, [FAIL] * 9 + ["MCP error -32000: Connection closed"])]
    broken[-1]["message"]["content"][0]["is_error"] = True
    row = bench.build_row(meta | {"signaled": False, "exit": 0}, [json.dumps(e) for e in [*broken, ENDED]], tool, spec,
                          False)
    # 10번째 호출이 고장으로 끝났어도 지시한 10번을 다 써 결과가 정해졌다(그 뒤 합격해도 지시를 넘긴 것이다)
    assert row["subtype"] == "success" and not row["passed"] and bench.is_measured(row["subtype"])


def test_broken_draws_still_count_toward_the_ten_draws():
    # 프롬프트의 "10번 뒤에는 멈춘다"는 고장 난 호출까지 센다: 고장 하나 뒤 11번째 호출에서 합격하면 지시를 넘긴 것이다
    tool, spec = bench.load_problem("order")
    events = [INIT, *_draws(spec, ["MCP error -32001: Request timed out"] + [FAIL] * 9 + [PASS])]
    events[2]["message"]["content"][0]["is_error"] = True
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 0, "wall_s": 9.0},
                          [json.dumps(e) for e in [*events, ENDED]], tool, spec, False)
    assert row["draws"] == 11 and row["first_pass_draw"] == 11 and not row["passed"]
    assert bench.is_measured(row["subtype"])  # 그리기 10번을 다 써 결과가 정해진 잰 실행이다


def test_api_error_wins_over_missing_tool_and_the_stop_mark():
    tool, spec = bench.load_problem("order")
    meta = {"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 1, "wall_s": 9.0}
    pending = {"type": "system", "subtype": "init", "mcp_servers": [{"name": "cysuml", "status": "pending"}], "tools": []}
    outage = {"type": "result", "subtype": "success", "is_error": True, "result": "overloaded"}
    row = bench.build_row(meta, [json.dumps(e) for e in [pending, outage]], tool, spec, False)
    assert row["subtype"] == "api_error"  # MCP가 붙기 전이어도 API 오류다(시작 실패로 세지 않는다)
    overload = {"type": "result", "subtype": "success", "is_error": True, "api_error_status": 529}
    row = bench.build_row(meta | {"signaled": True}, [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL]), overload]],
                          tool, spec, False)
    assert row["subtype"] == "api_error"  # 끝의 결과를 냈으면 멈춤 표시가 붙어도 그 결과로 가른다


def test_budget_end_with_retry_noise_is_measured():
    tool, spec = bench.load_problem("order")
    meta = {"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 1, "wall_s": 9.0}
    # 비용 상한으로 끝났으면 오류 목록에 재시도 흔적(overloaded)이 있어도 모델의 불합격이다
    budget = {"type": "result", "subtype": "error_max_budget_usd", "is_error": True,
              "errors": ["Reached maximum budget", "overloaded (retried)"]}
    row = bench.build_row(meta, [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL]), budget]], tool, spec, False)
    assert row["subtype"] == "error_max_budget_usd" and bench.is_measured(row["subtype"])
    # 멈추기 전에 비용 상한으로 스스로 끝났으면 멈춤 표시가 붙어도 잰 실행이다
    row = bench.build_row(meta | {"signaled": True}, [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL]), budget]],
                          tool, spec, False)
    assert row["subtype"] == "error_max_budget_usd" and bench.is_measured(row["subtype"])


def test_run_that_timed_out_before_the_stop_keeps_the_timeout_rule():
    # 시간 초과로 먼저 끝낸 실행에 멈춤 표시가 붙어도 끊은 실행이 아니다(한 번이라도 그렸으면 모델의 불합격)
    tool, spec = bench.load_problem("order")
    meta = {"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": None, "wall_s": 9.0, "signaled": True}
    row = bench.build_row(meta, [json.dumps(e) for e in [INIT, *_draws(spec, [FAIL])]], tool, spec, True)
    assert row["subtype"] == "timeout" and bench.is_measured(row["subtype"])


def test_tool_call_rejected_by_the_sdk_is_an_input_error():
    tool, spec = bench.load_problem("order")
    sdk = "Error executing tool draw_class_diagram: 1 validation error for draw_class_diagramArguments\nfile_name"
    events = [INIT, *_draws(spec, [sdk])]
    events[-1]["message"]["content"][0]["is_error"] = True
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 0, "wall_s": 9.0},
                          [json.dumps(e) for e in [*events, ENDED]], tool, spec, False)
    assert row["verdicts"] == "input_error" and row["input_errors"] == 1


@pytest.mark.parametrize("ended, draws, subtype", [
    (None, 2, "stopped"),  # 끝의 결과 없이 끊김
    ("success", 2, "success"),  # SIGKILL로는 결과를 내지 못하니, 결과가 있으면 멈추기 전에 스스로 끝났다
    ("error_max_turns", 2, "error_max_turns"),
    (None, 10, None),  # 10번을 다 그렸으면 결과가 정해진 잰 불합격이다
])
def test_signaled_runs(ended, draws, subtype):
    tool, spec = bench.load_problem("order")
    events = [INIT, *_draws(spec, [FAIL] * draws)] + ([{"type": "result", "subtype": ended}] if ended else [])
    meta = {"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": -9, "wall_s": 9.0, "signaled": True}
    row = bench.build_row(meta, [json.dumps(e) for e in events], tool, spec, False)
    assert row["subtype"] == subtype and bench.is_measured(row["subtype"]) == (subtype != "stopped")


def test_lists_sent_as_json_text_are_read():
    tool, spec = bench.load_problem("order")
    as_text = {key: json.dumps(value) for key, value in spec.items()}
    assert bench.faithful(as_text, spec, tool)


def test_call_rejected_by_claude_code_is_the_models_input_error():
    tool, spec = bench.load_problem("order")
    events = [INIT, *_draws(spec, ["<tool_use_error>InputValidationError: classes: expected array</tool_use_error>"])]
    events[-1]["message"]["content"][0]["is_error"] = True
    row = bench.build_row({"model": "m", "effort": "high", "problem": "order", "run": 1, "exit": 0, "wall_s": 9.0},
                          [json.dumps(e) for e in [*events, ENDED]], tool, spec, False)
    assert row["verdicts"] == "input_error" and row["subtype"] == "success" and bench.is_measured(row["subtype"])


@pytest.mark.parametrize("first_line, kind", [
    ("Passed — no line passes through or overlaps a box or text", "pass"),
    ("Failed — 2 problems", "fail"),
    ("Input error — 1 problem", "input_error"),
    ("Too large — no PNG was drawn and no files were saved.", "too_big"),
    # 0.4.0 전 cysUML의 한국어 결과 — rescore.py가 그때 잰 기록을 다시 읽는다
    ("합격 — 선이 상자·글자를 지나거나 겹친 곳이 없다", "pass"),
    ("불합격 — 2건", "fail"),
    ("입력 오류 — 1건", "input_error"),
    ("그림이 너무 커서 PNG를 그리지 않았다(파일도 저장하지 않았다).", "too_big"),
    ("Saved: order.png", "other"),
])
def test_verdict_reads_the_result_head_of_now_and_of_the_korean_results_measured_before(first_line, kind):
    assert bench.verdict(first_line) == kind
