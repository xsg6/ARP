# E26　独立工作副本的整批验证

117 对实测已完成。Qwen 与 DeepSeek 相比逐项检出的整批累计用时分别下降 12.04% 和 13.49%。两种方法采用相同轻量短名单和固定双预检。513 个执行副本核验通过。所有通过项与已知正确项均保留。

[结果与范围](RESULTS.md) · [预登记](PLAN.md) · [逐池汇总](summary.json) · [独立复算](audit.json) · [复核意见](review-stage/AUTO_REVIEW.md)

## 核验材料

- [启动快照](README_START.md) · [启动文件清单](MANIFEST_START.md) · [真实项目自检](preflight.json) · [封存名单](sealed.json)
- [执行程序](replicas.py) · [启动脚本](launch.sh) · [匿名时间日志](run.log) · [234 份记录摘要](finished.json)
- [汇总校验](check.py) · [独立校验](verify.py) · [文件清单](MANIFEST.md)

同级封存依赖齐备时可用 Python 3.10 以上版本运行 `python -B check.py check` 及 `python -B verify.py`。保留原文件字节。实测已结束，不重新启动。
