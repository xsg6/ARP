# 第四章 E27　完整开发候选池的多阶段验证与联合实验

run_20261219_143ae849。北京时间 2026 年 12 月 21 日 09 时 25 分 43 秒完成。四项目 70 个开发缺陷、两来源共 2,773 项候选。九个条件全部执行完毕，单会话共 1,197 份记录、24,957 次处理。全量范围为 E1 的开发批，7 个空池保留。无整臂中断。

同一轻量顺序下，双预检较标准验证在 Qwen 与 DeepSeek 分别少用 32.31% 和 47.88% 的合计时间。Qwen 满足本来源主比较条件。DeepSeek 的标准流程有一次全测超时，无法确认对应的提前拒绝，两来源共同判据未通过。更换多位置顺序后，600 秒内没有新增已知正确缺陷。实测验证与冻结评分费单列。

- [结果及完整对照](RESULTS.md) · [五次超时及计数勘误](ERRATA.md) · [同系列独立复核](review-stage/AUTO_REVIEW.md)
- [预登记](PLAN.md) · [尚未启动的独立确认设计](CONFIRMATION.md) · [启动说明](README_START.md) · [启动清单](MANIFEST_START.md)
- [执行及轮转](trial.py) · [自检](preflight.json) · [冻结顺序](sealed.json) · [日志](run.log) · [逐臂摘要](finished.json) · [原始匿名记录](jobs)
- [原始汇总](summary.json) · [独立复算](audit.json) · [全量清单核对](coverage.json) · [全部文件摘要](MANIFEST.md)

原服务器使用 CPython 3.12.3，本地复核使用 CPython 3.12.14。建议复核使用同一 3.12 系列，跨版本浮点求和末位差异会影响严格比对。在同级冻结依赖齐备的目录下运行 `python -B check.py check` 与 `python -B verify.py`。前者验证原汇总，后者直接按候选阶段复算并核对五次超时。原汇总中 R 的 probe_timeout 同名计数重复，实际次数以 [勘误](ERRATA.md) 为准。实测已经封存，不再运行。
