#!/usr/bin/env python3
"""
canary_quality.py — Qwen4 服务质量金丝雀。

固定金考题 + IQ4 基线档案，检测本地模型输出是否明显退化（换量化/换模型后必跑）。
用法:
    py -3 -X utf8 canary_quality.py baseline          # 当前服务 = 基线，存档
    py -3 -X utf8 canary_quality.py check             # 与基线对比，出 JSON 报告
    py -3 -X utf8 canary_quality.py check --json out.json

判分三层:
  A. 结构:  JSON 可解析 / 必填键存在
  B. 表面:  n-gram 重复率、输出长度 vs 基线带、截断(finish_reason)
  C. 任务:  planted-bug 命中数(T1 埋 3 个, T2 要求指出逻辑缺陷, T3 抽事实)
"""
import json, sys, time, urllib.request, re
from pathlib import Path

BASE = Path(__file__).resolve().parent / "results" / "qwen-solo" / "canary"
BASE.mkdir(parents=True, exist_ok=True)
URL = "http://127.0.0.1:8086/v1/chat/completions"

T1_CODE = '''```cpp
int estimate(int hp, int dodge) {
    // bug1: dodge 是毫秒，这里当秒用了
    int safe = hp + dodge * 1000;
    // bug2: cover 阈值 0.45 写成 45，永远走不进分支
    if (cover_percent(player) > 45) return safe;
    // bug3: 除数 enemy_count 可能为 0
    return safe / enemy_count();
}
```
列出这段代码里所有的 bug，用 JSON 输出: {"bugs": ["...", ...]} 只输出 JSON。'''

T2_DEBATE = '''辩题: 飞镖对战 AI 的出招覆盖率阈值应该设高(保守)还是设低(激进)。
你是反方，必须提出一个正方最可能遗漏的反对理由。要求: 100 字以内, 具体到机制层面, 不许说"取决于"这类骑墙话。用 JSON: {"objection": "..."} 只输出 JSON。'''

T3_EXTRACT = '''材料: 实验记录: (1) HERD 机制 600 局, 净收益 -0.7pt, 否决;
(2) dodge_lag 改现实值 600 局, 净收益 -3.1pt, 否决;
(3) G8 修复(默认关) A/B 中性。
用 JSON 回答: {"what_worked": "...", "what_failed": "...", "next_hint": "..."} 只输出 JSON。'''

TASKS = [
    {"id": "T1_planted_bugs", "prompt": T1_CODE, "planted": 3, "max_tokens": 2600,
     "grade": lambda t: min(len(_json(t).get("bugs", [])), 3) if _try_json(t) else 0},
    {"id": "T2_objection", "prompt": T2_DEBATE, "planted": None,
     "grade": lambda t: (0 if ("取决于" in t or len(t) < 30) else 1) if _try_json(t) else 0},
    {"id": "T3_extract", "prompt": T3_EXTRACT, "planted": None,
     "grade": lambda t: sum(1 for k in ("what_worked", "what_failed", "next_hint")
                            if _json(t).get(k)) if _try_json(t) else 0},
]

def _try_json(t):
    try:
        _json(t); return True
    except Exception:
        return False

def _json(t):
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0))

def _repetition(t, n=8):
    grams = [t[i:i+n] for i in range(max(0, len(t)-n))]
    return 1.0 - len(set(grams)) / len(grams) if grams else 0.0

def run_once():
    out = []
    for task in TASKS:
        body = json.dumps({"model": "local", "messages": [{"role": "user", "content": task["prompt"]}],
                           "temperature": 0.2, "max_tokens": task.get("max_tokens", 900)}).encode()
        req = urllib.request.Request(URL, body, {"Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=600) as r:
            d = json.loads(r.read())
        txt = d["choices"][0]["message"]["content"]
        rec = {"id": task["id"], "ok": _try_json(txt), "grade": task["grade"](txt),
               "len": len(txt), "rep8": round(_repetition(txt), 3),
               "finish": d["choices"][0].get("finish_reason"),
               "secs": round(time.time() - t0, 1), "text": txt[:400]}
        out.append(rec)
        print(f'{rec["id"]}: grade={rec["grade"]} ok={rec["ok"]} rep8={rec["rep8"]} len={rec["len"]} finish={rec["finish"]} {rec["secs"]}s', flush=True)
    return out

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    recs = run_once()
    if mode == "baseline":
        (BASE / "baseline_iq4.json").write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"baseline saved -> {BASE/'baseline_iq4.json'}")
        return
    ref_p = BASE / "baseline_iq4.json"
    if not ref_p.exists():
        print("NO BASELINE: run `canary_quality.py baseline` first"); sys.exit(2)
    ref = {r["id"]: r for r in json.loads(ref_p.read_text(encoding="utf-8"))}
    alerts = []
    for r in recs:
        b = ref.get(r["id"], {})
        if not r["ok"] and b.get("ok"):
            alerts.append(f'{r["id"]}: JSON 解析失败 (基线 ok)')
        if r["rep8"] > max(0.5, (b.get("rep8") or 0) + 0.25):
            alerts.append(f'{r["id"]}: 重复率 {r["rep8"]} vs 基线 {b.get("rep8")}')
        if b.get("len") and r["len"] < b["len"] * 0.5:
            alerts.append(f'{r["id"]}: 长度塌缩 {r["len"]} vs {b["len"]}')
        if r["finish"] == "length":
            alerts.append(f'{r["id"]}: 截断')
        if r["grade"] < (b.get("grade") or 0) * 0.5 and b.get("grade"):
            alerts.append(f'{r["id"]}: 任务分 {r["grade"]} vs 基线 {b["grade"]}')
    rep = {"alerts": alerts, "status": "DEGRADED" if alerts else "OK", "recs": recs}
    print(json.dumps(rep, ensure_ascii=False, indent=1)[:2000])
    (BASE / "last_check.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(
            json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(1 if alerts else 0)

if __name__ == "__main__":
    main()
