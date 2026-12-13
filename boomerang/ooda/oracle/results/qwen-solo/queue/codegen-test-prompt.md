# 任务：写一个小工具（代码生成质量测试）

写 `tools_ffi/summarize_deaths.py`（相对 boomerang/ooda/oracle/ 目录）：

输入：一个 FFA death trace 日志（stderr 重定向文件），格式如：
```
DTH t=190 seat=0 cause=1 killer=1 dead_t=189 x=6231 y=6336 mydart=5
DT t=167 act=0 why=MOVE_PATH sv=15 work=8969/10500 alive=3 | f0 d=1974 st=10 dart=3
...
```
（DTH 行开头，后面跟 0~24 行 DT 行，然后空行或下一条 DTH。）

输出（stdout，纯文本 6 行内）：
1. DTH 总数
2. 按 cause 分组的计数和占比（cause 映射：0=未知 1=镖 2=砍 3=坠坑）
3. killer>=0（他杀）vs killer<0（自杀/环境）计数
4. 死亡时刻 t 的最小/最大/均值
5. 每条 DTH 前最后一条 DT 的 sv 值分布：sv==15 的占比
6. mydart 字段的取值分布

要求：纯标准库、Python 3、只读输入文件、路径从 argv[1] 读、对畸形行不崩溃（跳过计数）。
只输出代码块，不要解释。
