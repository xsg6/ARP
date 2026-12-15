# ARIS 运行与交接

本次工作流为 run_20261215_fc5c5cac，使用 [ARIS Codex 技能集](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/tree/676f77f0b4bb0d6e76a9188517f550d60fe4b1e6/skills/skills-codex) 的 experiment-bridge 和 auto-review-loop。自动化运行于当前 Codex 设备，负责周期性复核和同步。服务器上的 Python 任务可在 SSH 断开后独立继续。

## 路径与职责

- 工作区为 `work/aris-dev-20261215`，服务器为 `~/TYY/thesis-experiments/aris-dev-20261215`。先在 `~/TYY` 下执行 `source ./env.sh`，再进入该实验目录。使用已有 SSH 密钥及 `work/tyy_known_hosts`，不得在日志或仓库中写入登录凭据。
- 只读使用相邻 `budgeted-repair-20261213` 中冻结的代码、缓存、模型和旧标签。原有扩容实验 `expanded-validation-20261214` 及其先行串行计时与此任务相互隔离。仅在规定的阶段读取独立集的正式汇总，不得将其作为开发反馈。
- 归档分支 `xsg6/ARP` 的 `thesis-experiments-20261204`，目录 `experiments/runs/2026-12-15/aris-dev`。用 GitHub 连接器对指定路径非强制提交，回读核验，同步服务器与工作区。保留逐缺陷记录和负面结果。不要发布环境凭据、缓存张量、原始源代码数据集或本机绝对路径。仅同步此次开发产物。

## 复核及重启

1. 检查 `round1/status.json`、`round1/complete.json`、`run.log`、进程命令及目录。完成后核对三池共 353 个缺陷、每个缺陷 11 组策略 × 6 个预算，旧标签可命中上限分别为 23、8、0。不要重启正常运行或已有完整结果的任务。
2. 使用现有虚拟环境，将 CUDA_VISIBLE_DEVICES 置空，OMP_NUM_THREADS、OPENBLAS_NUM_THREADS、MKL_NUM_THREADS 和 NUMEXPR_NUM_THREADS 设为 1。先执行 `nice -n 10 python -u launch.py sanity`，通过后使用 `nohup nice -n 10 python -u launch.py all >>run.log 2>&1 </dev/null &`。同一个开发目录使用进程锁和队列检查点。若中断先查日志和进程；若需修订脚本，保存旧脚本和所有输出，换新轮次目录、先登记再重跑。
3. 依次读 refine-logs 下的计划、初检和结果，review-stage 下的评审状态、记忆与日志，核验每轮脚本、原始明细和指标。按同一原生 Codex 评审会话继续。若后续设备唤醒时原会话不可用，使用技能规定的新上下文，传递完整记忆并标出变更。原生同系列评审结果仅作内部参考，缺失评审时不伪造通过。每轮保存原文、改动、失败及复测证据。
4. 最多四轮。只有完成范围内复核且分数至少 6/10，结论为 ready 或 almost，才可按 ARIS 暂定通过。对否定结果同样如实归档。如果无法改善主指标，不靠改预算或筛样本声称有效。不得自动改写论文主分支或未经同意使用付费服务。
5. 开发复核结束后，仅维护原任务的运行恢复与最终记录。既有队列位于 `expanded-validation-20261214/experiment_queue/20261214T103102Z`，其 `queue_state.json`、`progress.json`、`watch.log`、`driver.log` 和原实验的 status.json 是运行依据。检查上游旧计时和预算计时是否还活跃。原队列结束时单独归档 report.md 及 independent-summary.json，按轮次区分开发、回放与真实计时。各项归档核验后停用本机自动化。

## 开发流程已结束

第二轮同系列内部复核仅认可开发回放的负面诊断。以 review-stage/REVIEW_STATE.json 为准。上述重启命令只用于解释原运行方式，不要重新执行完整开发实验。第二轮可通过 [round2 的核验命令](round2/README.md)只读复算。

后续只维护原扩容队列、旧计时以及按原协议排队的预算计时。先查队列状态、日志与进程，出现实质故障再按已完成检查点恢复。原定汇总阶段前不读取独立结果做方法比较。分别核验服务器与仓库归档后停用自动化。
