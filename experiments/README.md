# 语义表征引导的补丁验证实验

这是基于本仓库阶段计划新写的参考实现。原实验代码、模型修订号、395 个缺陷的逐候选数据及历史日志未随稿件提交。这里的默认超参数、提示词、分类器和成本模型属于本实现的选择。历史统计不作为程序输入或期望输出。新实验需要保存真实候选、标签、配置和运行结果后才能引用。

## 直接运行两组实验

从仓库根目录进入 experiments 后运行。第一条实验命令只需要 CPU，使用微型合成数据和正式 PyTorch 评分器，结果及输入保存在新目录 demo-run。

```bash
cd experiments
python -m pip install -r requirements.txt
python check_pipeline.py --paper --output demo-run
```

真实实验从 prepare.py validate 的输出接入。将每个通过原测试的候选的人工判定写入 UTF-8 CSV，表头为 `id,correct`，正确记 1、过拟合记 0；未通过原测试的候选自动记 0。下面三条命令依次合并标签、生成特征、运行两个对照并出图。run_config.json 用下节的 lock 命令生成。已有对应候选的特征缓存时可以跳过 encode。

```bash
python run.py labels validation.jsonl decisions.csv adjudicated.jsonl
python run.py --config run_config.json encode adjudicated.jsonl cache.npz
python run.py --config run_config.json study adjudicated.jsonl cache.npz results --roster bugs.jsonl
```

标签合并会检查缺失、重复、冲突及多余 ID。study 沿用 evaluate 的参数；请指定新的结果目录。若训练评估成功但绘图中断，可单独运行 `python run.py report results`。第一组对照查看 rank_all_bugs.csv 和 paired.csv；第二组查看 schedule.csv、changed_repairs.csv 和 budget_curve.pdf。演示目录的 SYNTHETIC.txt 标明数据来源。

## 使用论文配置

在仓库根目录执行以下命令。已具备标注清单和特征缓存时，可直接从 evaluate 开始。正式生成与提取前，lock 将配置里的模型分支解析为精确提交哈希，保留生成的 JSON 即可重用同一版本。

```bash
cd experiments
python -m pip install -r requirements.txt
python run.py lock run_config.json
python run.py --config run_config.json generate bugs.jsonl candidates.jsonl
python run.py --config run_config.json validate candidates.jsonl validation.jsonl
# 将通过测试的候选结合开发者修复和人工复核结果标注，生成 adjudicated.jsonl。
python run.py --config run_config.json encode adjudicated.jsonl cache.npz
python run.py --config run_config.json evaluate adjudicated.jsonl cache.npz results --roster bugs.jsonl
python run.py --config run_config.json report results
```

将输入和输出路径放在阶段名称后，再写可选参数。命令行可覆盖配置数值。例如在已有缓存的 CPU 机器上评估，可在 evaluate 命令末尾加 `--device cpu`。配置键和运行结果的 settings.json 可逐项核对。

| 参数来源 | 配置或实现 |
|---|---|
| 原小论文的生成和评分 | 每缺陷采样 50 次，温度 0.8、top-p 0.95、最多 512 个新 token。固定十个相对位置，按解码器分别注意力汇聚；评分头宽度 512、dropout 0.2、批量 64、AdamW 学习率 0.001、权重衰减 0.0001、排序间隔 0.2、排序损失系数 0.5、最多 100 轮、早停耐心 10。 |
| 本实现选定 | 注意力宽度 64，五个初始化种子为 11、23、37、53、71。RQ5 注入原型维度 128。模型锁定的是本次复现采用的版本。 |
| 第二个创新点的预实验设置 | 每缺陷 30、60、120 秒，分歧奖励系数 0.25。联合策略按“校准正确概率加上加权模型分歧，再除以预计耗时”排序。固定预算基线启用 select_fixed 后，由开发集选择 K 和阈值，目标为保留至少 95% 的可修复缺陷。正式测试前冻结预算和奖励系数。 |

两个研究点均在一次 evaluate 中运行；rank_all_bugs.csv 和 paired.csv 对照差异、末位置、多位置和完整融合，schedule.csv 与 schedule_by_bug.csv 给出相同预算下 ratio 和 joint 的最终修复率及逐缺陷结果。基线代码参考入口见 [UniXcoder 官方实现](https://github.com/microsoft/CodeBERT/tree/master/UniXcoder) 和 [ODS 作者实现](https://github.com/ASSERT-KTH/ODSExperiment)。仅多位置基线是固定末层的受控比较，原 AutoProbe 还包含跨层选择。

## 从缺陷到候选

在隔离的实验机安装 Defects4J、项目所需 JDK、Python 3.10+ 和 requirements.txt。每个缺陷提供一行 JSON，字段为 project、bug、split、file、start_line、end_line、original、n_tests，可提供 prompt、encoding。位置为 buggy checkout 中闭区间的行号，original 为完整原片段，patch 表示该处的替换文本。本生成/验证入口支持单个连续修改区域；历史多文件候选可在原验证程序测量后走导入路径。固定 Defects4J 版本与硬件，保存命令输出。文件标识和人工标注不从测试项目训练得到。

```bash
cd experiments
python -m pip install -r requirements.txt
python prepare.py generate bugs.jsonl candidates.jsonl --revision "$GENERATOR_SHA" --samples 50
python prepare.py validate candidates.jsonl validation.jsonl
python prepare.py encode adjudicated.jsonl cache.npz --encoder-revision "$ENCODER_SHA" --decoder-revisions "$SMALL_SHA" "$LARGE_SHA"
```

生成阶段按缺陷精确去重，记录生成分数；验证阶段每个候选使用独立的 buggy checkout，记录编译与全套测试的耗时和输出。通过测试的候选 correct 留空，须按原协议独立核对功能正确性、解决分歧并保存标注依据。请在无凭据的隔离实验环境运行测试。

## 公共候选补充实验与候选池重建

`public_pilot.py` 从 [ASE Patch Correctness 数据](https://github.com/claudeyj/patch_correctness/tree/7edb0083a4e54d769c789300aa0a28def694c057/ASE_Patches) 选取已有正确性标签的工具补丁。将 GitHub API 的 `ASE_Patches` 子树递归 JSON 保存为 `ASE_INDEX_DIR/tree.json`，随后执行下列命令。补丁内容按 Git 对象哈希校验，程序用原代码片段在生产源码中定位唯一修改位置。

```bash
source /home/keyan/TYY/env.sh
python public_pilot.py select "$ASE_INDEX_DIR" "$TYY_ROOT/datasets/defects4j-395.csv" "$D4J_HOME" "$RUN"
python public_pilot.py validate "$RUN" --workers 4 --timeout 240
TYY_PILOT_GPU_PAIR=2,5 bash run_public_pilot.sh "$TYY_ROOT" "$RUN"
```

抽样种子为 57。每项目最多三个同时具备两类标签的缺陷，每缺陷每类最多两个单区域候选。开发和测试按项目分开。开发分组只在本地验证后用开发缺陷的标签覆盖检查校准集可用性。通过本地测试的候选沿用外部标签，外部已标错误且本地测试失败的候选保留为负例。应用失败、基础设施失败、超时和正确标签与本地测试冲突均留在审计记录。时间来自 Defects4J 2.0.1 与 Java 8 的本地执行，回放用各阶段实测费用和模型前向费用。源数据没有模型生成概率，顺序基线明确记为 `source_order`。

验证阶段以候选 ID 写入原子检查点和独立日志，重跑跳过已有记录。重启分析时会复用已完成的特征和评估文件，未完成的阶段使用新的暂存目录。该试跑的公共标签、受控选样、并行测时与回放口径需要随结果说明。

使用 `evaluate.py --manuscript-schedule` 可在同一清单和特征缓存上另跑第四章口径。该选项使用共享温度与样本标准差，按剩余执行预算递减奖励，用对数残差的滑动平均修正耗时，并输出关闭在线修正的对照。各评分头家族拟合的温度写入运行设置。

`reconstruct.py` 从 Defects4J 重建单区域定位输入，在提示中保留修改前代码、上下文和触发测试信息。开发者修复内容另存供结果审计。新生成池的每个采样保存原始文本、种子、模型似然、生成耗时和去重关系。生成阶段按已经保存的抽样断点续跑。

```bash
python reconstruct.py roster "$D4J_HOME" Chart-1 Math-5 Time-4 "$QWEN_RUN"
CUDA_VISIBLE_DEVICES=2,5 python reconstruct.py generate "$TYY_ROOT/models/Qwen2.5-Coder-7B-Instruct" "$QWEN_RUN" --draws 4 --max-tokens 128
python reconstruct.py validate "$QWEN_RUN" --workers 3 --timeout 240
```

第二轮使用新的结果目录，在 roster 阶段增加 `--changed-line-region`，将修改位置限制在有变更的连续行。生成阶段设 `--max-tokens 512 --prompt-version localized`。生成到上限和代码块未闭合的情况各自记录。

测试失败的候选标为错误。通过本地测试且与开发者修复一致的候选有可核对的正确性依据。其余候选需要独立的语义正确性判定。公共候选结果和 Qwen 重建池各自记录，保留历史实验与重建实验之间的版本和来源差异。

## 原始候选导入

已有候选可直接整理为 adjudicated.jsonl，每项须含 id（全局唯一字符串）、project、bug、split、original、patch、gen_score（越大越优）、n_tests、seconds、passed、correct。同一缺陷的候选须在同一划分，测试项目与开发项目隔离。cal 来自开发项目，测试项目独立。正式评估请传入 --roster bugs.jsonl，对零候选缺陷按 MRR、Top-k、最终成功均为零计入分母；缺省仅评估清单中有候选的缺陷。测试集和候选池须与论文逐项对齐后才可引用结果。

缓存 NPZ 需要 ids、diff（N×D）、prefix（N×10×H）、seconds（每个候选的表征提取秒数）。默认 diff 为 UniXcoder 原、改、绝对差向量拼接；prefix 为两个冻结 Qwen 模型在 10% 至 100% 相对位置的末层隐藏状态。在因果模型的一次前向计算中读取这些位置。保存真实修订哈希。短补丁可能重复取到同一位置。

## 训练、消融及验证调度

```bash
OPENBLAS_NUM_THREADS=1 python evaluate.py adjudicated.jsonl cache.npz results --budgets 30 60 120 --reward 0.25 --threshold 0.5 --k 10
python evaluate.py adjudicated.jsonl cache.npz results_all --budgets 30 60 120 --reward 0.25 --threshold 0.5 --k 10 --train-on all
python report.py results
python check_pipeline.py
```

命令参数为示例，在开发集确定预算、奖励权重、K 和阈值后冻结。正式后端默认训练五个独立初始化的轻量模型。每个种子结果及 ensemble 均输出。仅差异、仅多位置、末位置融合、平均汇聚、注意力融合、移除排序损失共用训练划分。仅多位置为受 AutoProbe 启发的固定层基线；原方法包含跨层选择。真实数据上应额外记录 GPU 型号、模型初始化和各阶段墙钟时间。运行另一项目划分时用新 manifest 和独立输出目录，禁止复用测试项目拟合的模型。

rank_by_bug.csv、rank_all_bugs.csv 和 quality.csv 给出排名、Top-k 及通过测试子集的 AUC。reliability.csv 和 quality.csv 给出校准分箱和 Brier。predictions.csv 可核查耗时预测、模型分歧和逐候选误差。schedule_by_bug.csv 保存执行顺序、终止时未完成的候选、最终返回及真实标签评估结果；schedule.csv 汇总全缺陷成功率、返回覆盖率、条件正确率、保留率、错误返回和总时间。paired.csv 报告以缺陷为单位的配对 bootstrap 差值、区间、改善和退化数量。逐项目分析可按两个 by_bug 表的 project 分组。settings.json 记录运行参数、输入校验和与耗时预测 MAE。report.py 生成逐项目汇总、发生修复得失的具体缺陷清单、预算曲线和可靠性曲线。

成本模型仅用训练项目已知的补丁规模和测试数量拟合。每次选择仅用预估成本和此前已完成的开销，实际耗时用于回放执行和扣除预算。预算不足以完成一次验证时无法取得测试结果。联合策略与概率/成本策略共用其余决策规则。不确定性奖励来自校准后的模型分歧。完成一次测试后更新同一缺陷的成本倍率，并未用事后正确标签更新未执行候选。回放时间由提取时间和实际编译测试时间构成，未计模型加载、训练、生成、轻量评分或调度端到端耗时。对所有使用语义打分的策略统一收取完整特征开销；best 返回规则也需要评分。对速度作最终结论需另做实机计时。

check_pipeline.py 仅用合成数组验证指标分母、预算边界、错误返回与代码路径，不产生论文证据。

## 对应原小论文各研究问题

正式评估用默认的 paper 后端。scorer.py 实现每个解码器独立的 tanh 注意力、512 维 GELU 评分头、0.2 dropout、加权分类损失、0.2 间隔与 0.5 排序损失权重、同缺陷随机及困难负例、AdamW 和验证 AUC 早停。注意力中间宽度默认 64，为原文未指定的实现选择。linear 后端仅用于快速流程检查。旧表按可修复缺陷计算 MRR、Top-k 和首个正确候选的中位排名；使用 rank_repairable.csv。新增全缺陷指标在 rank_all_bugs.csv。两者分母不同。

1. RQ1 与 RQ4。正式提取时在两个主解码器之后增加 Qwen/Qwen2.5-Coder-0.5B 并提供三个对应的 --decoder-revisions。三个模型顺序为 1.5B、7B、0.5B。仅 0.5B 探针使用第三组状态。输入包含 buggy_context、局部 original、failure 和 patched_context 时可完整保留方法级上下文。默认用通过测试的候选训练；全候选训练请显式传 --train-on all。原文用 Closure、Mockito、Time 开发，在这三个项目内按缺陷 80/20 划分训练/验证，Lang、Math、Chart 留作测试。重建划分须说明原始种子未知。
2. RQ2。random_repairable.csv 使用每个缺陷 1000 次随机排列。原文还与 ODS 比较。按 ODS 作者仓库 ASSERT-KTH/ODSExperiment 的说明，用 Java 8 构建 SpoonLabs/coming。用 prepare.py validate 的 --sources 保存完整修改前后源文件。执行 python ods.py adjudicated.jsonl coming-jar-with-dependencies.jar scored.jsonl，再将 scored.jsonl 作为 evaluate.py 的 manifest。ODS 仅在训练项目的已标注可行候选上拟合，用正确类概率排序；保存 Coming 版本及输入。已有逐候选 ODS 分数也可按 ID 写入 ods_score。
3. RQ3。fixed_k_cost_by_bug.csv 记录穷举、生成概率 Top-20、固定 K 与阈值及各消融的验证次数和耗时。与后续的“预算内择优返回”分开。静态验证使用开发集确定的 K、阈值，报告选择策略的正确候选保留率。
4. RQ5。injection.py 从训练集已标注正确的补丁形成全局语义原型，训练投影与门控后在冻结解码器输出层之前注入。原文未公布注入训练细节，本实现选择正确目标的 teacher-forced token 损失、128 维原型空间。先运行 python injection.py train adjudicated.jsonl cache.npz adapter.pt --revision "$GENERATOR_SHA"，再用相同解码参数和 50 次采样分别运行 prepare.py generate，有注入组增加 --adapter adapter.pt。两组均独立验证和标注，保留每个去重补丁的 draw_count，再运行 python injection.py compare baseline_labeled.jsonl injected_labeled.jsonl bugs.jsonl rq5.json --draws 50。只有确认每个缺陷都完成规定次数的采样时才能使用该分母。RQ5 候选池与 RQ1–RQ4 不混用。

正式运行可加 --select-fixed，在开发缺陷中搜索达到至少 95% 条件保留率且实测验证费用最低的 K 与阈值，二者记入 settings.json。fixed_k_cost.csv 汇总各分支耗时与相对穷举节省。auc_ci.csv 为逐缺陷重采样区间。缓存旁的 .json 记录各骨干前向耗时、特征字节数及 GPU 峰值分配量。论文未提供原始训练集、外部标注及精确运行设置，这些代码不能逐位复现历史表格。check_models.py 使用随机初始化的小模型检查实际库调用、特征维度与可训练注入路径。

## 第三至第五章的扩展实验

准备逐候选记录、十个位置的冻结表征缓存和完整的缺陷清单后，可在已有工作流上开启扩展实验。

```bash
cd experiments
python run.py --config run_config.json study adjudicated.jsonl cache.npz results_extended --roster bugs.jsonl --extended-studies
```

| 研究问题 | 可核对的输出 |
|---|---|
| 前缀采样密度与排名 | `rank_by_bug.csv`、`rank_repairable.csv` 和 `paired.csv` 中的 `last`、`prefix_3`、`prefix_5`、`fusion` 分别使用 1、3、5、10 个相对位置。3 个位置为 20%、60%、100%，5 个位置为 20%、40%、60%、80%、100%。在同一缓存上重新训练对应的评分头，共用划分和随机种子。配对输出给出完整模型相对各变体的差值。各密度共用的提取耗时只适用于缓存回放，首次准备的实际用时须另行测量。 |
| 预计耗时对验证决策的贡献 | `cost_errors_by_project.csv` 比较使用训练候选记录耗时中位数的常数预测与原耗时回归模型。已知完成记录给出 MAE 和中位绝对误差，超时记录给出低估误差的下界，缺少完成状态的记录单列。两种估计均保留预算可行性判断与基于已完成耗时的在线修正。 |
| 表征与分歧奖励的交互 | `validation_studies_by_bug.csv` 保存逐缺陷验证序列与返回标识。`validation_studies.csv` 给出各组的正确返回数及失败原因计数。`validation_contrasts.csv` 在同一预算、返回规则和缺陷清单上计算加奖励前后的差值，以及多前缀与末位置之间的差值之差。差值和 95% 区间均以百分点表示。 |

交互比较的四组共用耗时回归模型。预算内择优返回时，各组使用同一冻结多前缀选择器。回放统一计入缓存所记的特征准备时间。各预算单列，缺陷为配对重采样单位，重复 2,000 次。若校准器或耗时模型使用了目标项目的数据，相关结果不能作为独立项目测试。合成自检仅核查数据流、分母和四组差值计算。
