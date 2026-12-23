# E29　传统修复工具候选材料核查

结论为资料缺口。六组材料没有可核实的完整配对。编号相交最多只能说明可继续核对的范围。详见 [结果](RESULTS.md)。

- [预登记](PLAN.md) · [锁定的开发编号与输入摘要](lock.json) · [检查程序封存](seal.json)
- [索引与摘要](inventory.json) · [逐项判断](sources.json) · [资格审查输出](screen.json)
- [部署审查](refine-logs/EXPERIMENT_CODE_REVIEW.md) · [同系列暂定复核](review-stage/AUTO_REVIEW.md) · [清单](MANIFEST.md)

保留同层 E1、E27、E28 依赖。执行 `python -B eligibility.py smoke` 检查放行逻辑，再执行 `python -B eligibility.py` 核对输入摘要和逐项判定。该脚本复算人工标注的资格矩阵，未执行原始补丁，也不会自动验证外部来源的真实性。

![资料核查矩阵](eligibility.svg)
