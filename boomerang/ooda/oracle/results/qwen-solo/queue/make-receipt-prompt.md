# 任务：写 make_receipt.py（常驻工具，省主代理 token）

写 `tools_ffi/make_receipt.py`：自动从小黑回传的 RESULT/ 目录生成 RECEIPT.md 骨架。

输入：argv[1] = RESULT 目录路径。
动作：
1. 列出全部文件（名/字节数/修改时间）。
2. 若存在 DONE.txt / VERIFIED.txt，提取其中的两遍数值、差值声明（正则抓数字）。
3. 若存在 machine.txt，原样引用前 3 行。
4. 若存在 bt_r1.txt / bt_r2.txt（JSON），解析头部 candidate/config/games_added 字段。
5. 与 VERIFIED 声明比对：声明提到的文件是否都存在。
6. 输出 RECEIPT.md 到该目录（覆盖前若已存在 RECEIPT.md 且含"终审结论"字样则跳过并提示）。

格式与现有样例一致：文件清单 / 两遍数值 / machine 要点 / 异常标记 /（最后一行留空给主代理写终审）。
纯标准库，只读+单文件写入，对缺文件容错。只输出代码块。
