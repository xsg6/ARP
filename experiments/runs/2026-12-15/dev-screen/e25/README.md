# E25　独立目录恢复的整批验证记录

**117 对已跑完，恢复路径没有执行。** 两种方案的项目树检查均发现硬链接，每个待编译候选都走了重新检出流程。原计划希望检验的 427 次后续恢复全部回退。完整记录可以核验部署条件和验证结果，不能据此判断成功恢复后是否节时。

[结果与适用范围](RESULTS.md)　[事前方案](PLAN.md)　[逐池结果](summary.json)　[独立复算](audit.json)　[复核意见](review-stage/AUTO_REVIEW.md)

## 路径与诊断

- 每种方案均处理 878 项。对应的验证判定与原 E21 B3 一致。先后顺序分层、去一池及去一项目分析均保留在记录中。
- 另行检查 4 份临时项目检出，发现多重硬链接文件均在 Git 对象库中。这是[事后诊断](diagnosis.json)，完整的原始计时日志未记录文件位置。检查方法见 [diagnose.py](diagnose.py)。
- 不重新启动本轮。仅在有同级 E21 和 E24 冻结开发依赖、保持归档文件原始字节的情况下，使用 Python 3.10 以上版本运行 `python -B check.py check` 和 `python -B verify.py` 复核。

[执行脚本](full.py)　[核验](check.py)　[独立核验](verify.py)　[执行日志](run.log)　[封存输入](sealed.json)　[文件摘要](finished.json)

[启动说明](README_START.md)　[启动清单](MANIFEST_START.md)　[最终清单](MANIFEST.md)　[部署审查](refine-logs/EXPERIMENT_CODE_REVIEW.md)　[跟踪记录](refine-logs/EXPERIMENT_TRACKER.md)
