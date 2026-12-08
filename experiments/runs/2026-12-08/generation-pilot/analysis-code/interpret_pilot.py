"""Post-hoc explanation; never changes frozen proposals, labels, or outcomes."""
from pathlib import Path
import collections,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'code'))
from pilot_common import read,save,utc

r=read(ROOT/'analysis/report.json');f=read(ROOT/'analysis/output-format-diagnostics.json')
assert r['complete'] and r['draws']==288 and read(ROOT/'final-integrity-audit.json')['passed']
assert [a['compilable_draws'] for a in r['by_arm']]==[29,20,22]
mapping=[x for x in f['failures'] if x['parse_status']=='invalid_region_map']
counts=dict(collections.Counter(x['arm'] for x in mapping))
bad_keys=collections.Counter(k for x in mapping for k in x.get('extra_keys',[]))
out=dict(
    analysis_type='Post-hoc interpretation of the frozen pilot; no corrected parsing, candidate filtering, new generation, or label upgrade.',
    written_utc=utc(),
    conclusion_zh='本轮明确边界提示及错误反馈均未优于原提示。应先修正新提示的输出接口歧义，再单独检验边界和反馈的作用；当前结果不能支持创新点优势。',
    observed_evidence=dict(
        raw_draws_per_arm=96,compilable_draws=[29,20,22],unique_compilable_candidates=[20,15,15],
        known_correct_defects=[2,0,1],invalid_region_map_draws=counts,
        invalid_region_map_total=len(mapping),mapping_errors_on_multiple_regions=sum(x['regions']>1 for x in mapping),
        extra_key_occurrences=bad_keys.most_common(),
        test_passing_unknown_candidates=[dict(candidate_id=p['candidate_id'],defect=p['defect'],arm=p['arm'])
            for p in read(ROOT/'analysis/passing-candidates.json') if p['correct'] is None]),
    explanations_zh=[
        '新提示使用 REPLACE_REGION_1、Region 1 等边界标签，但仅要求 region-number keys，未显式枚举合法数字字符串键或提供具体 JSON 模板。实际输出多次把标签当作键，严格解析器拒绝它们。这是这版提示接口的明确缺陷；不能据此断定边界信息本身无效。',
        '本轮反馈对解析错误只给 invalid_region_map 等状态名，没有指出实际缺失键和多余键；因此并未充分纠正已观察到的输出协议错误。',
        '去重且成功解析后的可编译比例从 20/64 提高至 15/32 和 15/31，但新方案大量输出在解析阶段被拒绝；不同方案保留下来的候选集合不同，该条件比例不能替代每次原始生成的产出率。',
        '反馈相对边界重采样增加 2 次可编译输出，去重后的可编译候选仍为 15 个；且只覆盖 1 个已知正确缺陷，弱于原提示的 2 个，不能声称稳定增益。',
        '更短的验证耗时部分来自解析失败而跳过编译测试，不能解释为有效修复效率提高。所有原始生成、重复、无修改及格式失败均已保留。',
        '本轮仅 2 次输出截断，不能把主要退化归因于 512 token 上限；但多区域和复杂补丁的预算适配仍需单独检验。'
    ],
    proposed_next_controlled_test_zh=[
        '先在合成单区域、多区域、插入和删除案例上验证输出协议：显式列出所有合法数字字符串键，提供占位模板，并把边界标签与输出键清楚分开。',
        '解析反馈提供实际缺失键和多余键，仍只使用当前候选可观察信息；不向生成器提供参考补丁或正确性标注。',
        '将修正后的接口作为所有对照共同基础，再分别消融边界信息与反馈；冻结提示、预算和种子后开展新的开发实验，保留本轮负结果。',
        '随后单独比较表达式或语句级编辑与完整方法生成，以及类型/接口上下文；不要在同一轮同时修改提示、粒度、温度和 token 上限。',
        '开发阶段选定方案后，在未参与调参的缺陷上开展独立评估，以缺陷为统计单位，并同时报告原始生成产出、去重覆盖、正确修复和实测总成本。'
    ],
    limitations_zh=[
        '12 个复用的开发缺陷，按项目和区域数量分层抽样；不是独立确认集，也不能直接与旧候选池 80.7% 的编译失败率比较。',
        '288 次生成共享缺陷与链式历史，不能作为 288 个独立样本；本轮描述性差异不构成独立显著性证明。',
        '仍沿用已定位的编辑位置；尚未检验端到端故障定位。一个新测试通过候选语义正确性未知，保留未知标注。',
        '采用相同上限，而非强制相同实际 token 消耗；反馈额外输入、共享服务器排队及各环节耗时均单独记录。'
    ],
    analysis_incident='Post-run prompt audit newline normalization only; 288 raw prompt hashes match, no experimental generation or validation was rerun.',
    protocol_and_raw_results_unchanged=True)
save(ROOT/'analysis/interpretation.json',out)
print(json.dumps({'mapping_errors':counts,'mapping_errors_on_multiple_regions':out['observed_evidence']['mapping_errors_on_multiple_regions'],'unknown_passing':out['observed_evidence']['test_passing_unknown_candidates'],'top_extra_keys':bad_keys.most_common(8)},ensure_ascii=False))
