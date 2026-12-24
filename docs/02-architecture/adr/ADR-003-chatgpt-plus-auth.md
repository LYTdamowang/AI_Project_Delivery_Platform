# ADR-003：ChatGPT Plus 账号驱动与额度调度

- 状态：已采纳（额度数值未核实）
- 日期：2026-12-24

## 背景

用户确认 V0.x 优先使用 ChatGPT Plus 账号驱动 Codex，而非 OpenAI API Key（按 Token 计费）。

## 决策

1. 认证：复用本机 `codex login` 的 Plus 账号登录态；平台不读取、不复制、不记录 Codex 凭据文件
2. API Key 方式保留为可选后备（`codex_auth_mode=api_key`）
3. 调度默认并发数为 1（`codex_max_concurrency`），由 Plus 订阅额度约束
4. 额度触达（QUOTA_HIT）时任务置为 waiting 并提示，不计为失败、不消耗重试次数
5. 效果评估只记录额度消耗量，不折算金额

## 未核实项（TBD-04）

- Plus 用量上限的具体数值与重置周期
- 触达上限时 CLI 的报错/事件格式（用于 QUOTA_HIT 判定）

## 后果

- 正面：无 API 费用；凭据不出现在平台代码和配置中
- 负面：并发受限于订阅额度；QUOTA_HIT 的可靠识别依赖 TBD-04 核实

## 门禁影响

无。
