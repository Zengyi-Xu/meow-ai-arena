# /compact 自动化操作规程（KimiCU 鼠标键盘方案）

> 用途：上下文逼近上限时，自动向本会话输入 `/compact` 并点击发送，触发压缩。
> 2026-12-13 实测验证。技能：`kimi-cu-win:kimi-cu`（先读其 references/api.md）。

## 黄金法则：全部动作必须在同一个 js 单元格内完成

回合之间有任何用户消息到达，已暂存的输入框内容会被客户端清空；
回合执行期间 Enter 和发送按钮都被客户端忽略。因此跨单元格/分步执行必失败。

## 操作序列（坐标基于 1920×1080、Kimi Code 桌面客户端默认布局）

```
1. 点击会话输入框        (760, 762)   左键单击
2. type_text "/compact"              斜杠菜单会弹出并自动选中 compact，勿按 Enter
3. 等待                  900 ms       等输入框稳定/菜单渲染
4. 点击发送箭头          (1050, 810)  ← 注意是箭头不是输入框位置；输入框右下角圆形箭头
5. （可选）截图确认        队列提示"1 个任务等待发送 /compact"
```

等本轮回复结束后，客户端自动执行压缩；压缩完成后继续工作（可用 CronCreate 排"压缩后继续"的提示）。

## 参考 JS 单元格（kimi-cu-win MCP js 工具内整段执行）

```js
// 第 1 步：聚焦输入框并输入（单元格内不允许 await import 之外的跨单元状态依赖）
await kimiCU.click(760, 762, { button: 'left' });
await kimiCU.sleep(300);
await kimiCU.type_text('/compact');
await kimiCU.sleep(900);
await kimiCU.click(1050, 810, { button: 'left' });
// 验证：截图查看输入框下方是否出现"队列·1个任务"提示
await kimiCU.sleep(500);
const shot = await kimiCU.screenshot();
// shot 交回主代理目视确认
```

（API 具体函数名以 `references/api.md` 为准：点击可能是 `kimiCU.mouseClick(x,y)` 或
`click(x,y)`；输入可能是 `typeText`/`type_text`；截图 `screenshot()`。执行前先用
`listWindows`+`screenshot` 确认 Kimi Code 窗口在前台且坐标未因窗口移动而偏移。）

## 已知的失败模式（都踩过）

| 症状 | 原因 | 对策 |
|---|---|---|
| 输入框有字但点发送无反应 | 在回合执行期间发送被忽略 | 必须在回合边界执行（作为回合的最后动作） |
| 下回合输入框空了 | 回合间用户消息清空了暂存 | 同一单元格内一气呵成 |
| 点了没反应的位置 | 发送箭头坐标漂移（窗口最大化状态变） | 先截图定位箭头中心再点击 |
| 菜单弹出了但选了别的 | type 太快 | type 后等 900ms 再点发送 |

## 与其他压缩手段的关系

- 客户端自身在接近上下文上限时会自动压缩（被动）——本规程是主动提前压缩，用于
  "每 20 训练批次"这类节奏性维护或 200k 阈值预案。
- 用户在场时优先请用户手动 `/compact`（最可靠）；本规程用于无人值守的长任务窗口。
