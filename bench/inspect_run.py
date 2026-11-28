"""실행 하나(stream.jsonl)의 인증 출처·모델별 토큰·그리기 호출마다의 검사 결과 앞 세 줄을 보여 준다.

이벤트를 읽어 그리기 호출을 고르는 법(draw_uses)과 그 실행의 도구를 찾는 법(run_tool)은 run_bench.py의 것을 그대로 쓴다(도구를 못 찾으면
cysUML 그리기 도구 호출을 모두 고른다).
"""
import sys
from pathlib import Path

from run_bench import draw_results, draw_uses, init_event, read_events, result_text, run_tool

stream = Path(sys.argv[1])
events = read_events(stream.read_text(encoding="utf-8").split("\n"))
tool = run_tool(stream.parent)
if tool is None:
    print("알림: 이 실행의 도구를 알 수 없어 cysUML 그리기 도구 호출을 모두 그린 것으로 센다(results.csv의 draws와 다를 수 있다)")

init = init_event(events)
if init:
    print("init:", {k: init.get(k) for k in ("apiKeySource", "model", "permissionMode")},
          "mcp:", init.get("mcp_servers"), "tools:", init.get("tools"))
ids = [i for i, _ in draw_uses(events, tool)]
results = draw_results(events, ids)
for n, i in enumerate(ids, 1):
    text = result_text(results[i].get("content")) if i in results else "(결과 없음)"
    print(f"draw {n}:", " / ".join(text.splitlines()[:3])[:300])
for e in events:
    if e.get("type") == "result":
        keep = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens", "costUSD")
        print("result:", e.get("subtype"), "turns", e.get("num_turns"), "cost", e.get("total_cost_usd"))
        for model, u in (e.get("modelUsage") or {}).items():
            print("  ", model, {k: u.get(k) for k in keep})
