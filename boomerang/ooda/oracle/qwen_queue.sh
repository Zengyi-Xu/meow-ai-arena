#!/usr/bin/env bash
# Qwen4 探索任务队列：顺序执行，逐个落盘。用法: bash qwen_queue.sh
set -u
cd "$(dirname "$0")"
mkdir -p results/qwen-solo/queue

run() {  # run <name> <prompt> <ctx1> [ctx2...]
  local name=$1; shift
  local prompt=$1; shift
  local ctxargs=()
  for c in "$@"; do ctxargs+=(--context "$c"); done
  echo "[queue] $name start $(date +%H:%M:%S)"
  if py -3 -X utf8 qwen_delegate.py --prompt-file "$prompt" --out "results/qwen-solo/queue/$name.json" \
      --max-tokens 8192 --reasoning low --thinking-budget 3072 "${ctxargs[@]}" > "results/qwen-solo/queue/$name.out" 2>&1; then
    echo "[queue] $name done $(date +%H:%M:%S)"
  else
    echo "[queue] $name FAILED"
  fi
}

A=../../bots/gpt-6.2-astra
F=../../bots/claude-fable-5.2

run astra-habits prompts/q-astra-habits.md "$A/notes.md:1:97" "$A/player.cpp:1:1624"
run fable-habits prompts/q-fable-habits.md "$F/player.cpp:1:814"
echo "[queue] all done $(date +%H:%M:%S)"
