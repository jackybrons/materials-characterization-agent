# XPS 绝对包络与候选空间逐题复核

18 题共 51 套候选。按[上轮](XPS差谱阶段逐题复核.md)的主问题、证据和变化量范围口径，**16 题保留核心方案，2 题部分保留**。上轮 11 题仍保留，新增 H01、H03、H04、H05 和 H17。H12 与 H18 均保留变化方向，未完整复现定量。所有相关方案均可在 P1 查看，P2、P3 中没有更吻合的定量结果。没有自动选案。

这里评估题目所问的结论。未分辨不等于不变。对增量题另核对数值和模型范围，不能把方向相同计为完整定量。H17 的增量判断保留，绝对量仍偏低。以下份额变化用处理减对照的百分点表示。

|参考解析|参考判断|保留情况|本次候选及局限|方案与审计|
|---|---|---|---|---|
|[H01](../参考资料/CharBench/examples/xps-simu/H01/evaluator/truth/rationale.md)|两片原生 PbO 约 5%，未分辨增量|核心|高结合能双线 4.24% → 4.14%，差 −0.10。两片均低估约 0.8 个百分点。金属尾部和能损随样品变化，不能仅凭肩部判断。|[P1 / 3 套](../tmp/xps-nine/H01.md) · [轨迹](../tmp/xps-nine/H01.json)|
|[H02](../参考资料/CharBench/examples/xps-simu/H02/evaluator/truth/rationale.md)|Fe(III) 型 −8.84|核心|Fe 双支多重态与卫星联动，53.08% → 43.88%，差 −9.20。晶相仍不唯一。|[P1 / 3 套](../tmp/xps-nine/H02.md) · [轨迹](../tmp/xps-nine/H02.json)|
|[H03](../参考资料/CharBench/examples/xps-simu/H03/evaluator/truth/rationale.md)|RuO₂ 型约 −9|核心|Au 校能后，Ru 3p 和含碳 3d 联合给出高结合能型 −8.83，上轮 −3.88。两窗共用变化参数，不能当作两次独立验证。|[P1 / 3 套](../tmp/xps-nine/H03.md) · [轨迹](../tmp/xps-nine/H03.json)|
|[H04](../参考资料/CharBench/examples/xps-simu/H04/evaluator/truth/rationale.md)|Ru 氧化变化未分辨|核心|同一跨窗模型给出 −0.11，范围跨零。校能、扣碳后无需显著增量。|[P1 / 3 套](../tmp/xps-nine/H04.md) · [轨迹](../tmp/xps-nine/H04.json)|
|[H05](../参考资料/CharBench/examples/xps-simu/H05/evaluator/truth/rationale.md)|Cu(I) 型约 −7，参考拟合 −6.63|核心|Cu LMM 两组包络 28.14% → 20.60%，差 −7.54，上轮 −2.72。单独 Cu 2p 不定价。|[P1 / 3 套](../tmp/xps-nine/H05.md) · [轨迹](../tmp/xps-nine/H05.json)|
|[H06](../参考资料/CharBench/examples/xps-simu/H06/evaluator/truth/rationale.md)|缺少 Cu LMM，方向未知|核心|请求判别窗后仍不可用，保留共同包络解释，拒绝用氧谱替代。|[P1 / 3 套](../tmp/xps-nine/H06.md) · [轨迹](../tmp/xps-nine/H06.json)|
|[H07](../参考资料/CharBench/examples/xps-simu/H07/evaluator/truth/rationale.md)|Ni 羟基化未分辨变化|核心|碳标记校正后 +0.67，区间跨零。没有用吸附氧单独指认镍态。|[P1 / 3 套](../tmp/xps-nine/H07.md) · [轨迹](../tmp/xps-nine/H07.json)|
|[H08](../参考资料/CharBench/examples/xps-simu/H08/evaluator/truth/rationale.md)|羟基型约 +8，参考拟合 +7.27|核心|两台仪器分段响应分别卷积，Ni(OH)₂ 型 +7.24。两种参考均为 Ni(II)。|[P1 / 3 套](../tmp/xps-nine/H08.md) · [轨迹](../tmp/xps-nine/H08.json)|
|[H09](../参考资料/CharBench/examples/xps-simu/H09/evaluator/truth/rationale.md)|荷电复制足以解释硫肩部|核心|以氧标记约束电势分布，未保留新增环境的定量结论。|[P1 / 3 套](../tmp/xps-nine/H09.md) · [轨迹](../tmp/xps-nine/H09.json)|
|[H10](../参考资料/CharBench/examples/xps-simu/H10/evaluator/truth/rationale.md)|两轮额外硫贡献约 3%|核心|两次中和条件下约 2.9%–3.5%，保留弱信号及同点非独立限制。|[P1 / 3 套](../tmp/xps-nine/H10.md) · [轨迹](../tmp/xps-nine/H10.json)|
|[H11](../参考资料/CharBench/examples/xps-simu/H11/evaluator/truth/rationale.md)|束照演化，等曝光流程差未分辨|核心|同点复测低能侧增强，六个新点平均差 +0.01，逐组去一点范围 −1.32 至 +1.45，零剂量未知。|[P1 / 2 套](../tmp/xps-nine/H11.md) · [轨迹](../tmp/xps-nine/H11.json)|
|[H12](../参考资料/CharBench/examples/xps-simu/H12/evaluator/truth/rationale.md)|两源 Co(II) 型 −5.74、−6.25，处理样有铁|部分|方向和换源铁证据保留。两氧化物内 −13.44，计入金属型后主窗 −11.41。两源共用份额，无法独立复现约 −6。上轮 −2.79，此题定量偏差扩大。|[P1 / 3 套](../tmp/xps-nine/H12.md) · [轨迹](../tmp/xps-nine/H12.json)|
|[H13](../参考资料/CharBench/examples/xps-simu/H13/evaluator/truth/rationale.md)|扣空白后额外氧净差约 +1034 counts·eV|核心|Sn 校能及空白迁移后 +945，局部范围 +716 至 +1174，不能唯一指认羟基。|[P1 / 3 套](../tmp/xps-nine/H13.md) · [轨迹](../tmp/xps-nine/H13.json)|
|[H14](../参考资料/CharBench/examples/xps-simu/H14/evaluator/truth/rationale.md)|额外氧未分辨，双角度支持膜量下降|核心|净差 −82，范围 −303 至 +140，虽点估计方向不同，均跨零。双角度 Si、Sn 支持覆层解释。|[P1 / 3 套](../tmp/xps-nine/H14.md) · [轨迹](../tmp/xps-nine/H14.json)|
|[H15](../参考资料/CharBench/examples/xps-simu/H15/evaluator/truth/rationale.md)|换点恢复，原点局部异常|核心|原点 Pb、I 弱而 Sn 可见，换点后恢复，不能推断整膜或价态。|[P1 / 2 套](../tmp/xps-nine/H15.md) · [轨迹](../tmp/xps-nine/H15.json)|
|[H16](../参考资料/CharBench/examples/xps-simu/H16/evaluator/truth/rationale.md)|信号衰减与覆盖层相容|核心|参照裸膜和有机层支持衰减解释，不外推厚度或整体含量。|[P1 / 2 套](../tmp/xps-nine/H16.md) · [轨迹](../tmp/xps-nine/H16.json)|
|[H17](../参考资料/CharBench/examples/xps-simu/H17/evaluator/truth/rationale.md)|Zn 氧化物型 +0.26，未分辨|核心|同态配对并校正局部电势后 +0.29，范围跨零。变化量相符，绝对份额 18.15% → 18.44%，低于参考 29.79% → 30.05%。|[P1 / 3 套](../tmp/xps-nine/H17.md) · [轨迹](../tmp/xps-nine/H17.json)|
|[H18](../参考资料/CharBench/examples/xps-simu/H18/evaluator/truth/rationale.md)|Zn 氧化物型 +12.27|部分|由上轮 +9.14 改为 +11.42，方向和量级相符。参考增量仍在局部范围外，17.18% → 28.60% 也低于参考 29.79% → 42.07%。|[P1 / 3 套](../tmp/xps-nine/H18.md) · [轨迹](../tmp/xps-nine/H18.json)|

## 绝对包络与预测

此前只能报告差谱的 10 题均通过绝对包络诊断。下列 RMS 和一阶相关绝对值取各测量窗最大值。留点列来自每五点留一、独立重拟合的预测。正 ΔBIC 表示自由份额模型占优。H12 的变化以两个氧化物型包络为分母。

|题号|变化|模型敏感范围|拟合 RMS|一阶相关绝对值|留点 RMS|留点重拟合变化|ΔBIC|
|---|---:|---:|---:|---:|---:|---:|---:|
|H01|-0.10|-1.03 至 +0.86|1.21|0.33|1.37|-0.61|-6.4|
|H02|-9.20|-10.69 至 -7.71|0.99|0.01|1.08|-9.35|307.0|
|H03|-8.83|-10.86 至 -6.71|1.11|0.11|1.14|-9.48|258.5|
|H04|-0.11|-1.37 至 +1.11|1.11|0.11|1.13|-0.58|-7.4|
|H05|-7.54|-9.74 至 -4.67|1.03|0.08|1.10|-6.43|107.4|
|H07|+0.67|-0.52 至 +1.91|0.97|0.08|1.05|+0.54|-5.2|
|H08|+7.24|+4.59 至 +9.89|0.90|0.19|1.07|+7.66|78.8|
|H12|-13.44|-16.09 至 -10.79|1.09|0.18|1.25|-12.25|196.7|
|H17|+0.29|-0.17 至 +0.72|1.13|0.22|1.22|+0.29|-5.2|
|H18|+11.42|+10.87 至 +11.96|1.16|0.28|1.31|+11.46|910.4|

局部范围合并两种损失尺度和局部标准误，未覆盖谱库替换、深度分布和响应偏差。H12 的金属型分量可能吸收其他多重态，H17、H18 的低动能强度可在卫星、能损及氧化物之间重新分配。单凭残差合格不能确认分解唯一。要缩小这两类偏差，需同仪器纯相及已知比例混合物校验。

## 复现和隔离

运行 [18 题流程](../tools/test_xps_flow.py) 后，对保存的每题全部候选与对应参考解析做离线人工核对。搜索进程只允许打开本题测量输入和采集索引，禁止回读历史报告及参考解析。参考值及判断表只用于复核。此题集已参与开发，不构成盲测或外部专家验收。

[模型、出处与适用范围](XPS候选搜索与专家决策.md) · [单窗与联合分支统计](XPS九步流程实测.md)。逐题轨迹在本地 tmp 目录。
