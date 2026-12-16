# 排障记录

| 现象 | 已知原因与处理 |
| --- | --- |
| CodeBuddy 无头调用拒绝 Bash 或 Write | 非交互模式无法弹出审批。--allowedTools 的文件工具逐项传参，逗号合并实测未放行 Write。命令须匹配 README 中的白名单。豆包使用 ask_risky。 |
| CodeBuddy 有窗口大小却没有已用量 | 检查原始键 `codebuddy.ai/contextUsed`。勿累加多轮 input_tokens 代替当前用量。 |
| 豆包只有会话 ID，缺少窗口和用量 | 保留估算标识。恢复时确认本次工作目录，避免在另一项目继续。 |
| Windows 临时目录中原子写入报找不到文件 | 检查完整路径长度。临时文件使用同目录短随机名，再原子替换。 |
