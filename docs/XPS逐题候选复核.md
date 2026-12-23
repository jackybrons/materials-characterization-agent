# XPS 18 题候选与参考解析逐题对照（联合求解前）

[查看更新后的联合求解复核](XPS联合求解逐题复核.md)

原始 50 套候选均为观测级。只有 H06 的核心停止判断已经明确保留。H11、H15、H16 等保留了关键证据，但有证据与完整复现参考分析是两回事。优化后按每题全部方案可支持的最强结论判断，6 题核心一致，6 题部分覆盖，6 题未解决。核心一致允许采用不同估计方法，要求抓住主要判别问题和证据边界。部分覆盖指能支持子问题或相关指标。没有把近似数值、同样峰数或同样保守的措辞视作化学模型命中。

每行题号链接到用户提供的题库解析。部分文件明确注明程序参考拟合未经外部人工专家签核，故按给定参考对照，未另行认定专家签核。对照属于开发回归，未使用官方评分器。

|题号|参考判断|原候选空间|优化后结果及断点|覆盖|方案与轨迹|
|---|---|---|---|---|---|
|[H01](../参考资料/CharBench/examples/xps-simu/H01/evaluator/truth/rationale.md)|两片 PbO 约 5%，额外氧化未分辨|P1 峰位、P2 净面积、P3 积分宽度。未保留。双峰存在，金属不对称尾和散射未联动|⑤⑥缺少对应包络，⑦主谱五轮均未通过。峰顶相同不足以判断氧化|未解决|[原](../tmp/xps-before-review/H01.md) · [新](../tmp/xps-before-joint/H01.md) · [轨迹](../tmp/xps-before-joint/H01.json)|
|[H02](../参考资料/CharBench/examples/xps-simu/H02/evaluator/truth/rationale.md)|Fe(III) 型整包络下降约 8.84 个百分点|P1 峰位、P2 净面积、P3 积分宽度。未保留。三组通用峰不能表达两支多重态与卫星|⑤⑥缺整套相对位置和权重。⑦连续残差，⑧不能拿独立卫星面积替代|未解决|[原](../tmp/xps-before-review/H02.md) · [新](../tmp/xps-before-joint/H02.md) · [轨迹](../tmp/xps-before-joint/H02.json)|
|[H03](../参考资料/CharBench/examples/xps-simu/H03/evaluator/truth/rationale.md)|RuO₂ 型下降约 9 个百分点|P1 峰位、P2 净面积、P3 积分宽度。只保留 Au 校正及独立 Ru 窗，未保留氧化物模型|③已校正。联合检验仍见差异，但缺 Ru 3d 与碳解混及氧化物参照，无法定方向|部分|[原](../tmp/xps-before-review/H03.md) · [新](../tmp/xps-before-joint/H03.md) · [轨迹](../tmp/xps-before-joint/H03.json)|
|[H04](../参考资料/CharBench/examples/xps-simu/H04/evaluator/truth/rationale.md)|Ru 氧化变化未分辨|P1 峰位、P2 净面积、P3 积分宽度。同样仅保留校正及独立窗口|二次背景后局部残差仍超界。它检验整条谱形，与氧化物份额无变化可并存，不能算命中|未解决|[原](../tmp/xps-before-review/H04.md) · [新](../tmp/xps-before-joint/H04.md) · [轨迹](../tmp/xps-before-joint/H04.json)|
|[H05](../参考资料/CharBench/examples/xps-simu/H05/evaluator/truth/rationale.md)|Cu(I) 型下降约 7 个百分点|P1 峰位、P2 净面积、P3 积分宽度。已取得 LMM，未保留可区分两态的参照解|⑤⑥缺可转移的两态 Auger 包络和损失项，⑦主谱四轮均无合格解|未解决|[原](../tmp/xps-before-review/H05.md) · [新](../tmp/xps-before-joint/H05.md) · [轨迹](../tmp/xps-before-joint/H05.json)|
|[H06](../参考资料/CharBench/examples/xps-simu/H06/evaluator/truth/rationale.md)|缺 LMM，不能判断 Cu(I) 方向|P1 峰位、P2 净面积、P3 积分宽度。已保留。申请失败后限制为共同信号|⑨将缺判别证据与无变化分开。未证明两套模板完全相同|核心一致|[原](../tmp/xps-before-review/H06.md) · [新](../tmp/xps-before-joint/H06.md) · [轨迹](../tmp/xps-before-joint/H06.json)|
|[H07](../参考资料/CharBench/examples/xps-simu/H07/evaluator/truth/rationale.md)|碳标记校正后羟基化变化未分辨|P1 峰位、P2 净面积、P3 积分宽度。只保留碳校正与观测，缺少不变假设检验|③⑨用标记约束平移，Ni 整包络检验未分辨差异。不能给出羟基化比例或推断升价|核心一致|[原](../tmp/xps-before-review/H07.md) · [新](../tmp/xps-before-joint/H07.md) · [轨迹](../tmp/xps-before-joint/H07.json)|
|[H08](../参考资料/CharBench/examples/xps-simu/H08/evaluator/truth/rationale.md)|仪器响应校正后氢氧化物型增加约 8 个百分点，均为二价|P1 峰位、P2 净面积。仅保留分段能轴校正|③未重建跨仪器展宽和响应，⑥通用峰不能替代卫星联动，⑦未通过|未解决|[原](../tmp/xps-before-review/H08.md) · [新](../tmp/xps-before-joint/H08.md) · [轨迹](../tmp/xps-before-joint/H08.json)|
|[H09](../参考资料/CharBench/examples/xps-simu/H09/evaluator/truth/rationale.md)|荷电复制可解释硫肩部，无需新增环境|P1 组分份额、P2 组分份额、P3 峰位。只保留匿名硫双峰和氧峰顶，缺联合模型|氧标记估计复制权重约 14%，位移约 1.55 eV。对照整谱复制已足够，附加位移触界被舍弃|核心一致|[原](../tmp/xps-before-review/H09.md) · [新](../tmp/xps-before-joint/H09.md) · [轨迹](../tmp/xps-before-joint/H09.json)|
|[H10](../参考资料/CharBench/examples/xps-simu/H10/evaluator/truth/rationale.md)|两次中和条件下均有约 3 个百分点的额外硫贡献|P1 组分份额、P2 组分份额、P3 峰位。有复测文件，无扣除荷电后的弱包络|分别转移各轮氧标记的位移与权重，额外包络约 3.49% 和 2.85%。同点复测不独立，权重相对对照模型定义|核心一致|[原](../tmp/xps-before-review/H10.md) · [新](../tmp/xps-before-joint/H10.md) · [轨迹](../tmp/xps-before-joint/H10.json)|
|[H11](../参考资料/CharBench/examples/xps-simu/H11/evaluator/truth/rationale.md)|束照演化，等曝光多点未分辨流程差，零剂量未知|P1 峰位、P2 净面积。已保留束照、换点与归因限制，低能侧积分未分解|补两组各删一点的九种组合。积分差范围跨零，但含主峰尾，不能等同参考双线拟合的还原态份额|部分|[原](../tmp/xps-before-review/H11.md) · [新](../tmp/xps-before-joint/H11.md) · [轨迹](../tmp/xps-before-joint/H11.json)|
|[H12](../参考资料/CharBench/examples/xps-simu/H12/evaluator/truth/rationale.md)|两源 Co(II) 型均降约 6 个百分点，目标有铁|P1 峰位、P2 净面积、P3 积分宽度。有换源记录，无联合干扰模型|Mg 源 Fe 窗对照与处理信噪比 3.85 与 42.99，支持追查铁。④⑥缺光源联动及 Co 多重态|部分|[原](../tmp/xps-before-review/H12.md) · [新](../tmp/xps-before-joint/H12.md) · [轨迹](../tmp/xps-before-joint/H12.json)|
|[H13](../参考资料/CharBench/examples/xps-simu/H13/evaluator/truth/rationale.md)|扣除残留后额外氧增加，约 +1034 counts·eV|P1 组分份额、P2 峰位、P3 净面积。三组结构保留，未建立基底和残留参照归属|加入 Sn 对齐及基底和残留空白约束后，处理样残差仍过大，拒绝报净差。不能据三峰数目判命中|未解决|[原](../tmp/xps-before-review/H13.md) · [新](../tmp/xps-before-joint/H13.md) · [轨迹](../tmp/xps-before-joint/H13.json)|
|[H14](../参考资料/CharBench/examples/xps-simu/H14/evaluator/truth/rationale.md)|净差范围跨零，双角度支持覆膜量下降|P1 组分份额、P2 峰位、P3 净面积。保留角度比值和三组结构，未扣空白|角度信息仍支持膜量解释。空白拟合被拒绝，未获得跨零范围。证据不足不能当成已证明未分辨|部分|[原](../tmp/xps-before-review/H14.md) · [新](../tmp/xps-before-joint/H14.md) · [轨迹](../tmp/xps-before-joint/H14.json)|
|[H15](../参考资料/CharBench/examples/xps-simu/H15/evaluator/truth/rationale.md)|换点恢复且原点露底，不能外推整膜或价态|P1 峰位、P2 净面积。已保留换点证据和暂停定量，未明确联合判据|①⑨联合原位 Pb、I 弱检出，Sn 强检出与换点恢复，支持局部异常|核心一致|[原](../tmp/xps-before-review/H15.md) · [新](../tmp/xps-before-joint/H15.md) · [轨迹](../tmp/xps-before-joint/H15.json)|
|[H16](../参考资料/CharBench/examples/xps-simu/H16/evaluator/truth/rationale.md)|覆盖衰减相容，整膜含量、厚度及价态未知|P1 峰位、P2 净面积。保留裸膜和覆盖层参照，未形成联合判断|①⑨检查裸膜双信号和覆盖层碳峰，峰顶差约 0.10 eV。只报相容性|核心一致|[原](../tmp/xps-before-review/H16.md) · [新](../tmp/xps-before-joint/H16.md) · [轨迹](../tmp/xps-before-joint/H16.json)|
|[H17](../参考资料/CharBench/examples/xps-simu/H17/evaluator/truth/rationale.md)|氧化物型约 +0.26 个百分点，未分辨|P1 峰位、P2 净面积、P3 积分宽度。保留费米边与移动积分窗，未保留同态配对|高能侧积分差随窗口变号。未按同态结合能和动能核验，也没有氧化物份额的精度界限|部分|[原](../tmp/xps-before-review/H17.md) · [新](../tmp/xps-before-joint/H17.md) · [轨迹](../tmp/xps-before-joint/H17.json)|
|[H18](../参考资料/CharBench/examples/xps-simu/H18/evaluator/truth/rationale.md)|氧化物型约 +12.27 个百分点|P1 峰位、P2 净面积、P3 积分宽度。保留高能侧增加，未保留同态氧化物模型|相对峰顶积分差约 +12.9 个百分点，含损失尾。量值接近仍不构成物种份额命中|部分|[原](../tmp/xps-before-review/H18.md) · [新](../tmp/xps-before-joint/H18.md) · [轨迹](../tmp/xps-before-joint/H18.json)|

## 为什么此前全部停在观测级

1. ⑤和⑥的通用峰组最多默认三组。列出化学假设并没有自动生成相应的整套多重态、损失尾、卫星或相对响应。缺少模型时，正确解释可能从未进入数值空间。
2. ⑦同窗诊断与化学归属分离是正确的。原结果的 52 个拟合谱区中 36 个有数值合格候选。未合格的主谱常见连续残差。其余谱区即使通过，也可能只有匿名峰。旧轨迹仅留每轮赢家及合并诊断，无法追认某个未记录参数组是否被剪掉。现按每轮保存结构、组数、诊断、同窗差值与理由。
3. ⑧原来把不同报告指标作为多套方案。50 套中只有 6 套带主谱分峰份额，其余 44 套主指标为峰顶、净面积或积分宽度。缺分态证据时，换指标不会产生新的化学假设。
4. ⑨原有条件结论必须同时满足可辨识参考模板、配对与校准、独立确认的逐组归属、无共同漂移疑点及跨模型差值范围不跨零。题面初始化没有逐组归属，通用模型的可辨识性为未知。即使数值计算完美，未分辨变化也不能满足方向稳定的出口。

## 新检验与边界

[配对检验](../app/xps/paired.py) 在已取得的测量上检验同一包络、荷电复制、重复曝光和独立参照。新增结果与原拟合并列，同一组的候选共享配对结果，不能据此当作多个独立支持票。信号变化、未分辨、缺判别证据和材料归属分别记录。以计数近似加权，均方根 1.5 和滑窗界限 4 为开发筛查参数，未校准为统计显著性。H04 的二次背景残差峰值 5.81 表明模型还不足，不能从这一差异推断钌氧化改变。H13、H14 的处理样空白拟合残差分别为 1.77、1.80，失败参数仅保留在诊断记录。

## 隔离与复现

先复制旧结果到本地 tmp/xps-before-review，再读取题库解析。优化依据是失败机制，应用中不包含题号判定、参考分数、答案曲线或私有模板。用 [运行脚本](../tools/test_xps_flow.py) 重新执行，子进程禁止回读 tmp 下的报告和参考目录中的非测量文件，只允许本题公开输入与模拟仪器测量。未调用外部模型。上表属于搜索结束后的离线解读，重跑时不会加载。原始和新报告链接依赖本工作区的 tmp 文件。
