#!/usr/bin/env python3
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path


def context(path, first, last):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    first = max(1, first)
    last = min(len(lines), last or len(lines))
    body = "\n".join(f"{i + 1}: {lines[i]}" for i in range(first - 1, last))
    return f"\n\n## {path}:{first}-{last}\n{body}"


def main():
    parser = argparse.ArgumentParser(description="Delegate a bounded review to local Qwen4; save the raw response.")
    parser.add_argument("--prompt-file", required=True)
    parser.add_argument("--context", action="append", default=[], help="path:first:last; repeatable")
    parser.add_argument("--out", required=True)
    parser.add_argument("--url", default="http://127.0.0.1:8086/v1/chat/completions")
    parser.add_argument("--model", default="qwen4-35b-a3b-ud-iq4_xs")
    parser.add_argument("--max-tokens", type=int, default=6144)
    parser.add_argument("--reasoning", default="high", choices=("off", "low", "high", "xhigh"))
    parser.add_argument("--thinking-budget", type=int, default=0,
                        help="Cap tokens inside <think>; server then injects </think> so the model answers (0 = unlimited).")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    for item in args.context:
        path, first, last = item.rsplit(":", 2)
        prompt += context(path, int(first), int(last))
    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": args.max_tokens,
        "stream": False,
        "reasoning_effort": args.reasoning,
    }
    if args.thinking_budget > 0:
        payload["thinking_budget"] = args.thinking_budget
    request = urllib.request.Request(args.url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
    started = time.time()
    with urllib.request.urlopen(request, timeout=args.timeout) as response:
        result = json.loads(response.read().decode())
    result["wall_seconds"] = round(time.time() - started, 2)
    result["delegation"] = {
        "prompt_file": args.prompt_file,
        "context": args.context,
        "reasoning": args.reasoning,
        "role": "independent_review_not_acceptance",
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    message = result["choices"][0]["message"]
    print(json.dumps({"wall_seconds": result["wall_seconds"], "finish_reason": result["choices"][0].get("finish_reason"),
                      "usage": result.get("usage"), "out": str(out)}, ensure_ascii=False))
    print(message.get("content") or message.get("reasoning_content", "")[:12000])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
