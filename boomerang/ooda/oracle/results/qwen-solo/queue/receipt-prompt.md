# 任务：小黑回传产物初检（RECEIPT 协议，只报告不判断）

读 D:\BaiduSyncdisk\temp_transit\jobs\JOB-20261213-bt-baseline\RESULT\ 下全部产物
（VERIFIED.txt, DONE.txt, bt_r1.txt, bt_r2.txt, machine.txt；r1.json/r2.json 各 1.3MB 只读头部结构不必全读）。
输出 RECEIPT.md 内容（≤15 行）：
1. 文件清单与大小
2. bt 两遍数值与差（噪声底）
3. machine.txt 要点（CPU/内存/占用状态）
4. 异常标记（缺文件、数值格式错、与 VERIFIED 声明不符处）
红线：不判断"数值是否合理/是否采信"，那是主代理的终审。
