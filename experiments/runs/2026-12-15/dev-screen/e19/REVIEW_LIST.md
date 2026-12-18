# E19 匿名人工复核清单

以下候选均已通过原有测试，正确性均待判定。使用同一缺陷、来源和从 0 开始的原池编号定位，不使用合并后的名次。一个请求的结论适用于所有包含它的比较。缺少行为依据时保留未知。不要将通过测试、分数高低、同一缺陷的其他补丁或是否入选清单当作正确性证据。

## 只核对双源轻量合并和单用 Qwen 的差异

两个时限的名单相同。当前差值为已知部分 1 加上前两项的正确指示之和，再减后两项的正确指示之和。这里的正负表示该项作用于差值的方向。四项均有明确裁决时，区间 [−1, 3] 将收缩到一个确切的缺陷数差值，方向取决于实际裁决。若只想判断方向，部分裁决有可能已经足够。

|缺陷|来源|原池编号|首过方案|方向|状态|
|---|---|---:|---|---|---|
|Codec-17|DeepSeek|3|双源轻量|加|未知|
|JacksonCore-4|DeepSeek|7|双源轻量|加|未知|
|Codec-17|Qwen|4|单用 Qwen|减|未知|
|JacksonCore-4|Qwen|29|单用 Qwen|减|未知|

## 全部历史方案的五项复核参照

如果目标是尽量缩小全部比较中最宽的区间，枚举得到的 210 个同等最优组合之一如下。五项都能明确裁决的条件下，最大宽度从 15 降到 10。该组合只适用于这批已知历史轨迹。与上面的专项清单分别使用，不将二者合计为五个名额。

|缺陷|来源|原池编号|影响的比较数|状态|
|---|---|---:|---:|---|
|Csv-11|Qwen|1|10|未知|
|Codec-17|Qwen|5|6|未知|
|Csv-8|Qwen|16|10|未知|
|Csv-2|Qwen|11|6|未知|
|Csv-9|Qwen|30|10|未知|

## 预登记 balance 规则的完整顺序

以下 20 项覆盖所有可能影响比较的未知首过补丁，前五项为该启发式的预登记选择。每一步优先使各比较剩余宽度的平方和下降最多的请求。并列按固定哈希顺序处理。影响列中，每个编号对应的比较都将因该项获得明确裁决而减少一个宽度单位。末列是按本表顺序逐项完成明确裁决后仍可能存在的最大宽度。

|序号|缺陷|来源|原池编号|首过频次|影响的比较|平方和降幅|剩余最大宽度|
|---:|---|---|---:|---:|---|---:|---:|
|1|Csv-11|Qwen|1|5|P01 P04 P07 P08 P10 P11 P13 P16 P19 P20|242|14|
|2|Csv-8|Qwen|16|5|P01 P04 P07 P08 P10 P11 P13 P16 P19 P20|222|13|
|3|Csv-9|Qwen|30|5|P01 P04 P07 P08 P10 P11 P13 P16 P19 P20|202|12|
|4|Codec-16|Qwen|9|5|P01 P04 P07 P08 P10 P11 P13 P16 P19 P20|182|12|
|5|Csv-2|Qwen|20|5|P01 P04 P07 P08 P10 P11 P13 P16 P19 P20|162|12|
|6|JacksonCore-4|DeepSeek|7|4|P01 P02 P03 P05 P09 P11 P13 P15 P16 P18 P19 P21|146|11|
|7|Codec-17|DeepSeek|3|3|P01 P05 P06 P07 P08 P09 P14 P15 P17 P18 P19 P20|122|10|
|8|Csv-7|Qwen|12|3|P01 P02 P03 P04 P10 P11 P14 P15 P17 P18 P19 P20|106|10|
|9|Codec-17|Qwen|5|1|P04 P09 P13 P16 P19 P20|96|9|
|10|Csv-2|Qwen|11|1|P04 P09 P13 P16 P19 P20|84|8|
|11|Codec-17|Qwen|4|3|P01 P04 P05 P06 P07 P08 P13 P14 P15 P16 P17 P18|74|8|
|12|JacksonCore-5|DeepSeek|4|1|P04 P09 P13 P16 P19 P20|66|7|
|13|JacksonCore-4|DeepSeek|22|1|P04 P09 P13 P16 P19 P20|54|6|
|14|Codec-9|DeepSeek|13|2|P01 P03 P07 P09 P10 P11 P12 P16 P17 P18|50|5|
|15|Codec-16|Qwen|3|1|P04 P09 P13 P16 P19 P20|38|4|
|16|Csv-8|Qwen|15|1|P04 P09 P13 P16 P19 P20|26|3|
|17|Codec-10|Qwen|21|6|P01 P07 P08 P09 P10 P11|24|2|
|18|JacksonCore-4|Qwen|29|2|P01 P02 P03 P04 P05 P11 P15 P18 P20 P21|18|2|
|19|JacksonCore-8|Qwen|21|1|P04 P09 P13 P16 P19 P20|8|1|
|20|Gson-16|DeepSeek|3|1|P01 P07 P08 P09 P10 P11|6|0|

## 比较编号

两个时限的同名方案首过向量相同，故省略时限。alt_q 同时代表 gen_head，light 同时代表 mean 和 multi。以下次序采用前项减后项。专项分析的方向为 light 减 q_only，和对应编号的方向相反。

|编号|方法对|
|---|---|
|P01|q_only / d_only|
|P02|q_only / alt_q|
|P03|q_only / alt_d|
|P04|q_only / generation|
|P05|q_only / light|
|P06|q_only / single|
|P07|d_only / alt_q|
|P08|d_only / alt_d|
|P09|d_only / generation|
|P10|d_only / light|
|P11|d_only / single|
|P12|alt_q / alt_d|
|P13|alt_q / generation|
|P14|alt_q / light|
|P15|alt_q / single|
|P16|alt_d / generation|
|P17|alt_d / light|
|P18|alt_d / single|
|P19|generation / light|
|P20|generation / single|
|P21|light / single|

详情见 [priority.json](priority.json)、[comparisons.json](comparisons.json) 和 [summary.json](summary.json)。清单不含源代码、登录信息或个人身份。
