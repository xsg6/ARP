"""Assemble evidence, limits, and the next confirmatory protocol from completed outputs."""
import argparse,io,json,zipfile,csv
from pathlib import Path
import numpy as np

def load(p):return json.loads(p.read_text())
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')

def run(n):
    assert (n/'repeated-shuffle-control.json').exists()
    archive=n/'publication/development-data.zip'
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        predictions=np.load(io.BytesIO(z.read('candidate-predictions.npz')),allow_pickle=False)
        outcomes=np.load(io.BytesIO(z.read('selected-outcomes-first-charged.npz')),allow_pickle=False)
        assert len(predictions['ids'])==4828 and len(predictions['models'])==15
        for model,values in zip(predictions['models'],predictions['values']):
            paths=[p for folder in ('scores','hard-negative-scores','calibration-ablation') for p in (n/folder).glob('*/predictions.csv') if p.parent.name==model]
            assert len(paths)==1
            byid={r['id']:r for r in csv.DictReader(paths[0].open())}
            expected=np.asarray([[float(byid[i].get(c,0)) for c in predictions['columns']] for i in predictions['ids']])
            assert np.array_equal(values,expected)
        idx=outcomes['index'];val=outcomes['values'];count=0
        for folder in ('development-evaluation','hard-negative-evaluation'):
            for r in load(n/folder/'summary.json'):
                if not r['feature_charged'] or r['rule']!='first':continue
                mi=outcomes['models'].tolist().index(r['model']);pi=outcomes['policies'].tolist().index(r['policy'])
                mask=(idx[:,0]==mi)&(idx[:,1]==pi)&(idx[:,2]==r['budget'])
                assert mask.sum()==198
                for column,total in zip(outcomes['value_columns'],val[mask].sum(0)):
                    assert abs(total-r[column])<1e-6,(r['model'],column,total,r[column])
                count+=1
    save(n/'publication/archive-validation.json',dict(zip_crc_passed=True,exact_candidate_score_rows=4828*15,
        policy_outcome_rows=len(idx),aggregate_groups_reconciled=count,groups_match_original_summaries=True))
    rank=[]
    for folder in ('scores','hard-negative-scores','calibration-ablation'):
        content=load(n/folder/'summary.json')
        if isinstance(content,dict):rank.extend(content.get('models',[]))
        else:rank.extend(content)
    next_round=dict(status='Prepared protocol; new confirmatory candidates and execution NOT started',
        motivation='Separate ranking/pruning gains from uncertainty and cost gains, then confirm on projects not previously used for model/design selection.',
        main_budget=240,budget_curve=[60,120,240,480],selection='Freeze now; no new tuning on confirmation labels',
        candidate_pool='Same original generated candidates for every method; no official reference insertion; report all defects and unknown-correctness bounds',
        models=['single_last','fusion_5'],beta=[0,.5],gamma_primary=0,completion_primary=False,
        cost_ablation=dict(gamma=[0,.5,1],completion=[False,True],note='Explicit ablation/extension; gamma=0 does not substantiate cost-aware innovation'),
        scoring=dict(hidden=64,attention=16,dropout=.1,epochs=12,learning_rate=.0003,weight_decay=.01,seeds=[11,23,37,53,71],
            supervision='Generated positives; 1:1 positive/negative batches; 70% preference for available compilable incorrect training negatives',
            calibration='Shared monotone calibrator, identical five member probabilities for mean and uncertainty'),
        attribution='Same beta/gamma/return rule for single versus multi-prefix; same scores/cost for uncertainty-on versus beta=0; repeated shuffled and entropy controls',
        endpoints=['Top-5/Top-10 retained correct defects at fixed K','Correct returns within budget, lower/upper unknown-label bounds','Feature+score+validation decision latency and separate setup/cleanup resource cost'],
        prospective_representation_change='Select distinct actual code-token positions, exclude artificial region headers, then re-encode and compare under the same pool and compute budget. NOT implemented/encoded in this round.',
        live_execution_gate='Integrate independent deadline controller and pre-created isolated workspaces; replay a small real Java canary before whole live experiment. Synthetic deadline regression alone is insufficient.',
        stop_rule='If multi-prefix or uncertainty does not beat the matched baseline, report lack of support/conditions; do not remove difficult defects or tune on confirmation labels.')
    save(n/'next-round-protocol.json',next_round)
    feasibility=load(n/'budget-feasibility.json');prefix=load(n/'prefix-audit.json');shuffle=load(n/'repeated-shuffle-control.json')
    report=dict(title='毕业论文实验优化与创新点归因分析',date='2026-12-07',
        scope='仅开发集探索：198 个缺陷、4828 个原始生成候选，18 个已知可修复缺陷；本轮未训练或评分测试集。旧测试集曾在历史轮次使用，不能视为全新确认集。',
        completed=dict(new_trained_heads=165,training_gpu_physical_index=5,folds=3,seeds=5,scoring_variants=15,
            new_training_variants=11,calibration_ablation_variants=4,replay_budgets=[60,120,240,480],repeated_shuffles=100,
            reference_auxiliary_candidates=197,references_used_as_evaluation_candidates=0),
        conclusions=[
            '小型归一化多前缀网络的 Top-5 从旧模型 11/18 提升到 14/18，但同训练单前缀也是 14/18；此改善不能单独归因于多前缀。',
            '困难负例条件下，5 前缀 Top-10 为 17/18，匹配单前缀为 16/18；Top-1 为 5/18 对 7/18，存在指标权衡。配对 Top-10 差异区间跨零。',
            '5 前缀困难负例方案的已知正确返回曲线为 1/10/13/15，生成顺序为 2/7/8/11（60/120/240/480 秒，计语义提取与打分成本）。短预算有退化。',
            '同一 5 前缀模型 beta=.5 与 beta=0 在 120 秒为 10 对 8，在 240 秒均为 13；第二创新点只出现局部开发集迹象，未获正式确认。',
            '5 前缀方案选中的 gamma=0，不能据此声称成本分母有贡献。10 前缀选择 gamma=.5 加完成概率，但全预算总收益低于 5 前缀。',
            '官方修复仅作训练辅助的尝试使排名变差，保留负结果，不作为推荐配置。',
            '当前最合理的主线是固定候选池的预算化正确补丁保留/返回能力；分别检验多前缀、不确定性和成本，而非用总体 AUC 或测试通过数代替创新点证据。'],
        limitations=[
            '18 个已知可修复开发缺陷较少，已进行多配置探索；配对 bootstrap 与打乱对照均为开发诊断，不是经过多重比较校正的确认性推断。',
            '预算结果是历史实测验证时长回放，非本轮真实 Java 并发端到端计时。历史设置/清理长尾未重构，不能据此直接宣称实际加速倍数。',
            '测试通过不等于语义正确；未知标注保留未知，结果同时给出上下界。',
            '独立超时控制器通过合成回归，尚未集成并完成新一轮真实修复基准验证。'],
        budget_diagnosis=feasibility,prefix_diagnosis=prefix,shuffle_diagnosis=shuffle['summary'],
        matched_factorial=load(n/'matched-factorial.json'),
        records=dict(server_root=str(n),github_branch='thesis-experiments-20261204',github_path='experiments/runs/2026-12-07/optimization',
            data_archive=load(n/'publication/data-archive.json'),validation=load(n/'publication/archive-validation.json')),
        literature=[dict(title='SeAPR',url='https://arxiv.org/abs/2104.04611',implication='Prior execution-feedback prioritization exists; feedback alone is not a new contribution'),
            dict(title='Automated Patch Correctness Assessment in the Loop',url='https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ESEM.2026.77',implication='Distinguish validation scheduling, post-hoc correctness assessment, and test plausibility')])
    save(n/'optimization-report.json',report)
    incident=load(n/'reference-ingestion-incident.json')
    save(n/'reference-ingestion-resolution.json',dict(original_incident=incident,status='resolved_before_final_training',
        cause='23 official-source files differ from roster hash only by CRLF/LF. All canonical hashes match; Mockito-22 excluded due failed fixed-version control.',
        accepted_auxiliary_references=197,raw_and_canonical_hashes_preserved=True,
        code='build_reference_supervision.py',evidence=['reference-line-ending-audit.json','reference-provenance-amendment.json','references-verified/audit.json']))
    print(json.dumps({'validation':report['records']['validation'],'shuffle':shuffle['summary'],'heads':165},ensure_ascii=True))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);run(p.parse_args().root)
