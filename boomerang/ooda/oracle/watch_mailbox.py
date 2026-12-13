#!/usr/bin/env python3
"""watch_mailbox.py — 信箱/作业结果看守（零 token，独立于我(K2.8)的会话）。

由 Windows 计划任务每 5 分钟调用一次（schtasks: shiro-mail-watch）。
职责：
  1. 扫描 temp_transit/mail/to_shiro/ 与 jobs/*/RESULT/ 的新内容（对照 INBOX_STATE.txt）；
  2. 新 VERIFIED → 自动调本地 Qwen4（HTTP，不经过任何云端）出 RECEIPT 初检；
  3. 有动静就把一条紧凑摘要追加到 ATTENTION_K28.md（供 K2.8 在自然回合边界/安全网 cron 时读）；
  4. 无动静 → 静默退出（不产生任何输出、不碰 K2.8 的会话）。
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUEUE = HERE / "results/qwen-solo/queue"
TRANSIT = Path("D:/BaiduSyncdisk/temp_transit")
STATE = QUEUE / "INBOX_STATE.txt"
ATTENTION = QUEUE / "ATTENTION_K28.md"
LOG = QUEUE / "watch_mailbox.log"

def log(msg):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}\n")

def read_state():
    if STATE.exists():
        return set(STATE.read_text(encoding="utf-8", errors="replace").splitlines())
    return set()

def write_state(s):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text("\n".join(sorted(s)) + "\n", encoding="utf-8")

def snapshot():
    cur = set()
    inbox = TRANSIT / "mail/to_shiro"
    if inbox.exists():
        for f in inbox.iterdir():
            if f.is_file():
                cur.add(f"mail:{f.name}")
    jobs = TRANSIT / "jobs"
    if jobs.exists():
        for job in jobs.iterdir():
            r = job / "RESULT"
            if r.exists():
                for f in r.iterdir():
                    if f.is_file():
                        cur.add(f"result:{job.name}/{f.name}")
    # 小黑状态文件协议（2026-12-13 晚起）：xiaohei/status/ 生命周期文件
    st = TRANSIT / "xiaohei/status"
    if st.exists():
        for f in st.iterdir():
            if f.is_file():
                cur.add(f"status:{f.name}")
    return cur

def attention(line):
    ATTENTION.parent.mkdir(parents=True, exist_ok=True)
    old = ATTENTION.read_text(encoding="utf-8", errors="replace") if ATTENTION.exists() else ""
    entries = [e for e in old.split("\n---\n") if e.strip()]
    entries.append(f"[{time.strftime('%m-%d %H:%M')}] {line}")
    entries = entries[-20:]
    ATTENTION.write_text("\n---\n".join(entries) + "\n", encoding="utf-8")

def make_receipt(jobdir: Path):
    """调本地 Qwen4 出 RECEIPT 初检（失败不致命，标注即可）。"""
    receipt = jobdir / "RESULT/RECEIPT.md"
    if receipt.exists():
        return
    prompt = QUEUE / "receipt-protocol-prompt.md"
    if not prompt.exists():
        prompt.write_text(
            "# 任务：RECEIPT 初检（只报告不判断）\n"
            "读 jobs 作业 RESULT/ 目录下的全部产物文件（路径在上下文中给出），"
            "写 RECEIPT.md（≤15 行）：文件清单与大小、bt 两遍数值与差（噪声底）、"
            "machine.txt 要点、异常标记。禁止对数值是否合理下结论（那是主代理终审）。\n",
            encoding="utf-8")
    out = jobdir / "RESULT/receipt_raw.json"
    try:
        subprocess.run(
            [sys.executable, "-X", "utf8", str(HERE / "qwen_delegate.py"),
             "--prompt-file", str(prompt), "--out", str(out),
             "--context", f"{jobdir}/RESULT:1:200",
             "--max-tokens", "4096", "--reasoning", "low", "--thinking-budget", "2048"],
            capture_output=True, timeout=600)
    except Exception as e:  # noqa: BLE001
        log(f"receipt delegate failed for {jobdir.name}: {e}")

def main():
    prev = read_state()
    cur = snapshot()
    new = sorted(cur - prev)
    if not new:
        return  # 静默：无新内容，零打扰
    for item in new:
        if item.startswith("mail:"):
            attention(f"新信件 mail/to_shiro/{item[5:]} —— 需要 K2.8 读并处置")
        elif item.startswith("result:"):
            rest = item[7:]
            jobname, fname = rest.split("/", 1)
            jobdir = TRANSIT / "jobs" / jobname
            if fname in ("ERROR.txt", "ESCALATION.txt"):
                attention(f"!! {jobname}/RESULT/{fname} 出现 —— 立即上报 K2.8")
            elif fname == "VERIFIED.txt":
                make_receipt(jobdir)
                attention(f"{jobname} 已验收 → RECEIPT 初检已生成，待 K2.8 终审（RESULT/RECEIPT.md）")
            else:
                log(f"ignore result file {item}")
    write_state(cur)
    log(f"processed {len(new)} new item(s)")

if __name__ == "__main__":
    main()
