# XPS 文献规则与参考值

共 32 条复核建议、36 条数值记录，来自 22 个来源。按谱区查阅时同时参考通用规则。下表是对资料的中文整理和在本系统中的使用建议，部分依据来自公开摘要、图注和厂商数据页。未做本实验室仪器标定或样品验证。

## 如何使用

在研究助手的「专家规则」页展开「文献规则与参考值」。报告输入按请求谱区筛选，整组报告使用任务包含的谱区。系统只按谱区检索，材料组成、制样历史和能量参考仍需逐项核实。文献规则不改变数值拟合。手工确认的约束仍通过原有表单保存。

[运行时 JSON](../../datasets/xps/literature.json) 中 rules 的 regions 是适用谱区列表，星号表示通用。when 描述需要核对的前提，action 是复核建议。values 的 eV 需结合 quantity 阅读。分裂间隔是两条谱线之间的能量差，其余是近似结合能。reference 记录能量基准或样本背景。sources 按编号关联出处和定位信息。

## 复核规则

| 谱区 | 环节 | 适用条件 | 复核建议 | 来源 |
|---|---|---|---|---|
| 通用 | 拟合 | 不同初始峰位给出相近误差 | 比较多组初值下的峰位、宽度和面积稳定性。若解不唯一，保留备选解释。 | [Major 等 · XPS 拟合实践指南](https://doi.org/10.1116/6.0000377) |
| 通用 | 拟合 | 背景明显弯曲或端点落在强峰尾部 | 先检查窗口和背景模型，再判断肩峰是否需要额外组分。比较背景改变后的面积差异。 | [Major 等 · XPS 拟合实践指南](https://doi.org/10.1116/6.0000377) |
| 通用 | 归属 | 主峰旁出现未解释的结构 | 先核对自旋轨道伴峰、多重态、等离激元损失与卫星，避免逐峰指定化学态。 | [Major 等 · XPS 拟合实践指南](https://doi.org/10.1116/6.0000377) |
| 通用 | 报告 | 报告拟合结果 | 列明荷电补偿与能量校正、预处理、窗口、背景、峰型和约束。未记录的项目标为未知。 | [Major 等 · XPS 拟合实践指南](https://doi.org/10.1116/6.0000377) |
| 通用 | 校正 | 使用污染碳 C 1s 作参考 | 确认所选成分是表面烃，记录设定值并检查差异荷电。存在独立参考时交叉验证。 | [Biesinger · 污染碳校正的多用户实验室研究](https://doi.org/10.1016/j.apsusc.2022.153681) |
| c1s | 校正 | 样品本身含有机碳或石墨类碳 | 区分样品固有碳与污染碳，不能因某峰最高就按污染烃校正。 | [Biesinger · 污染碳校正的多用户实验室研究](https://doi.org/10.1016/j.apsusc.2022.153681) |
| o1s | 归属 | 空气暴露氧化物在 531–532 eV 附近出现组分 | 检查吸附水和羟基的贡献。不能将该峰面积直接换算为氧空位浓度。 | [Idriss · 氧空位与 O 1s 误归属](https://doi.org/10.1016/j.susc.2021.121894) |
| o1s | 归属 | SnO₂ 表面有高结合能肩峰 | 将化学吸附水列为备选解释，核对环境与处理历史。立方相薄膜个案不能决定其他 SnO₂ 样品的峰数。 | [立方相 SnO₂ 薄膜与 CO 传感研究](https://doi.org/10.1038/s41467-025-66760-2)、[Idriss · 氧空位与 O 1s 误归属](https://doi.org/10.1016/j.susc.2021.121894) |
| sn3d | 归属 | 需要区分 SnO 和 SnO₂ | 两者 Sn 3d₅/₂ 有重叠。优先补查价带、锡俄歇谱形或俄歇参数，避免仅按小位移定价态。 | [XPS Reference Pages · Sn](https://www.xpsfitting.com/2012/02/tin.html)、[Thermo Scientific · Sn](https://www.thermofisher.com/es/en/home/materials-science/learning-center/periodic-table/other-metal/tin.html) |
| sn3d | 拟合 | 含金属锡 | 检查金属峰不对称性和 3d₃/₂ 高结合能侧损失结构，再解释附加峰。 | [Thermo Scientific · Sn](https://www.thermofisher.com/es/en/home/materials-science/learning-center/periodic-table/other-metal/tin.html) |
| sn3d | 干扰 | 样品含 Na | 核对当前激发源下 Na KLL 是否落入 Sn 3d 窗口。 | [Thermo Scientific · Sn](https://www.thermofisher.com/es/en/home/materials-science/learning-center/periodic-table/other-metal/tin.html) |
| s2p | 拟合 | 使用同一硫环境的 S 2p 双峰 | 按 2p₃/₂ 与 2p₁/₂ 面积比 2∶1 起步。等宽是近似，未分辨的伴峰也可能造成不对称。 | [XPS Reference Pages · S](https://www.xpsfitting.com/2009/06/sulphur.html)、[Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| s2p | 干扰 | 含 Se 或富 Si 基底 | 检查 Se 3p 或 Si 2s 等离激元损失，结合其他谱线核对弱硫信号。 | [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| s2p | 采集 | 含硫自组装单层 | 比较重复扫描是否随照射变化。样品均匀时可分点短时采集，降低局部损伤。 | [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| s2s | 干扰 | 含 Mo 或 Se | 检查 Mo 3d 和 Se 3s 重叠，尤其注意硫酸盐及磺酸盐。结合 S 2p 复核。 | [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| p2p | 干扰 | 含 Zn 或 Si | 检查 Zn 3s 与 Si 2p 等离激元损失，不能把全部弱信号归给磷。 | [Thermo Scientific · P](https://www.thermofisher.com/cl/en/home/materials-science/learning-center/periodic-table/non-metal/phosphorus.html) |
| p2s、p2p、si2p | 采集 | 硅基样品 P 2p 疑受硅损失峰干扰 | 可补采 P 2s 交叉检查磷的存在。含磷摩擦膜案例的归属只适用于相应材料。 | [含磷离子液体润滑硅的摩擦膜研究](https://doi.org/10.1177/1350650120984880)、[Thermo Scientific · P](https://www.thermofisher.com/cl/en/home/materials-science/learning-center/periodic-table/non-metal/phosphorus.html) |
| p2p | 拟合 | 磷酸盐仅有一条不对称包络 | 先评估未分辨的自旋轨道双峰能否解释不对称，再考虑多种磷环境。 | [Thermo Scientific · P](https://www.thermofisher.com/cl/en/home/materials-science/learning-center/periodic-table/non-metal/phosphorus.html)、[XPS Reference Pages · P](https://www.xpsfitting.com/2013/01/phosphorus.html) |
| si2p | 拟合 | 解析 Si 2p 细结构 | 将同一环境的伴峰纳入模型比较，避免把分裂间隔直接解释为氧化态差异。 | [XPS Reference Pages · Si](https://www.xpsfitting.com/search/label/Silicon)、[Major 等 · XPS 拟合实践指南](https://doi.org/10.1116/6.0000377) |
| pb4f、p2p | 干扰 | 含铅样品同时可能含磷或锌 | 检查 Pb 4f 与 P 2p、Zn 3s 窗口重叠及背景，核对伴峰后再分配面积。 | [Thermo Scientific · Pb](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/other-metal/lead.html) |
| pb4f | 归属 | Pb 4f₇/₂ 位于多种铅化合物共用的能量附近 | 结合组成及配套谱区排查氧化物、碳酸盐和羧酸盐。注意不同参考的能量校正方式。 | [Thermo Scientific · Pb](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/other-metal/lead.html) |
| pb4f、i3d | 采集 | 超高真空下测量 CH₃NH₃PbI₃ 薄膜 | 比较照射时长、扫描顺序和新鲜位置。金属铅信号及碘损失可能由测量诱发，不能直接归因于原始处理。 | [超高真空下钙钛矿的 X 射线诱导分解](https://doi.org/10.1038/s41529-021-00162-9) |
| i3d | 拟合 | 拟合金属碘化物 I 3d | 先确认 3d₅/₂ 与 3d₃/₂ 的配对和窗口覆盖，再解释多余结构。 | [Thermo Scientific · I](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/halogen/iodine.html)、[Major 等 · XPS 拟合实践指南](https://doi.org/10.1116/6.0000377) |
| cu2p、culmm | 归属 | 区分金属 Cu 与 Cu(I) 氧化物 | 主峰位置接近。联合检查同一样品的 Cu LMM 谱形和 Cu 2p，可用改进俄歇参数交叉验证。 | [Biesinger 等 · Cu 与 Zn 化学态分析](https://doi.org/10.1016/j.apsusc.2010.07.086)、[Thermo Scientific · Cu](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/copper.html) |
| cu2p | 拟合 | 评估 Cu(II) 且采集了高结合能侧 | 将振激卫星与主峰一起分析。若窗口未覆盖卫星，不能把未观察到卫星当作排除证据。 | [Biesinger 等 · Cu 与 Zn 化学态分析](https://doi.org/10.1016/j.apsusc.2010.07.086)、[Thermo Scientific · Cu](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/copper.html) |
| cu2p、culmm | 采集 | Cu(II) 化合物经过长时间照射或离子轰击 | 核对采集先后及暴露剂量，排查测量或制样引起的还原。 | [Thermo Scientific · Cu](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/copper.html) |
| fe2p | 归属 | 拟区分多个 Fe(III) 物种 | 比较参考包络并核对 O 1s。条件允许时以 Raman 或薄膜掠入射 XRD 交叉验证。 | [Biesinger 等 · Cr、Mn、Fe、Co、Ni 表面化学态](https://www.surfacesciencewestern.com/wp-content/uploads/2012/01/ass11_biesinger.pdf#page=9) |
| fe2p | 干扰 | 样品含 Ni 或 Cu | 核对 Ni LMM、Cu LMM 干扰。强重叠时可另查 Fe 3p 或 3s 的定量可行性。 | [Thermo Scientific · Fe](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/iron.html) |
| fe2p、ni2p | 采集 | 铁或镍氧化物经单原子 Ar⁺ 溅射 | 检查溅射诱导还原，优先与未溅射谱比较后再讨论原始表面价态。 | [Thermo Scientific · Fe](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/iron.html)、[Thermo Scientific · Ni](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/nickel.html) |
| ni2p | 归属 | 区分 NiO、Ni(OH)₂ 与 NiOOH | 联合 Ni 2p 和 O 1s，并检查标准谱是否覆盖候选物种。缺少 NiOOH 模板时，不能用两种二价镍模板定量 Ni(III)。 | [Biesinger 等 · 混合镍金属、氧化物与氢氧化物定量](https://doi.org/10.1002/sia.3026) |
| ni2p | 拟合 | 样品含金属镍 | 采用包含卫星及等离激元损失的金属参考谱，避免将损失结构计为氧化镍。 | [Biesinger 等 · 混合镍金属、氧化物与氢氧化物定量](https://doi.org/10.1002/sia.3026)、[Thermo Scientific · Ni](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/nickel.html) |
| ni2p | 干扰 | 含铁镍合金或混合物 | 核对当前激发源下 Fe LMM 是否干扰 Ni 2p。 | [Thermo Scientific · Ni](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/nickel.html) |

## 数值与使用条件

同一物理量的不同来源分行保留。不要将文献间的差值当作优化器容差，或用样本统计的标准差代替仪器不确定度。

| 谱区 | 量 | eV | 材料或条件 | 基准或说明 | 来源 |
|---|---|---:|---|---|---|
| s2p | 分裂间隔 | 1.18 | 常用拟合值 | 间隔 | [XPS Reference Pages · S](https://www.xpsfitting.com/2009/06/sulphur.html) |
| s2p | 分裂间隔 | 1.16 | 厂商示例 | 间隔 | [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| p2p | 分裂间隔 | 0.86 | 资料汇总 ±0.05 eV，另列 0.84 eV | 间隔 | [XPS Reference Pages · P](https://www.xpsfitting.com/2013/01/phosphorus.html) |
| p2p | 分裂间隔 | 0.87 | 厂商示例 | 间隔 | [Thermo Scientific · P](https://www.thermofisher.com/cl/en/home/materials-science/learning-center/periodic-table/non-metal/phosphorus.html) |
| sn3d | 分裂间隔 | 8.41 | 参考页数值 | 间隔 | [XPS Reference Pages · Sn](https://www.xpsfitting.com/2012/02/tin.html) |
| sn3d | 分裂间隔 | 8.4 | 金属锡 | 间隔 | [Thermo Scientific · Sn](https://www.thermofisher.com/es/en/home/materials-science/learning-center/periodic-table/other-metal/tin.html) |
| si2p | 分裂间隔 | 0.605 | 资料汇总 ±0.007 eV | 间隔 | [XPS Reference Pages · Si](https://www.xpsfitting.com/search/label/Silicon) |
| pb4f | 分裂间隔 | 4.88 | 资料汇总 ±0.05 eV，另列 4.86 eV | 间隔 | [XPS Reference Pages · Pb](https://www.xpsfitting.com/2013/01/lead.html) |
| pb4f | 分裂间隔 | 4.87 | 金属铅 | 间隔 | [Thermo Scientific · Pb](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/other-metal/lead.html) |
| i3d | 分裂间隔 | 11.5 | 厂商示例 | 间隔 | [Thermo Scientific · I](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/halogen/iodine.html) |
| sn3d | Sn 3d₅/₂ | 485.2 | 金属 Sn | 氧化物按污染碳 284.8 eV 校正，金属参考未注明 | [Thermo Scientific · Sn](https://www.thermofisher.com/es/en/home/materials-science/learning-center/periodic-table/other-metal/tin.html) |
| sn3d | Sn 3d₅/₂ | 486 | SnO | 氧化物按污染碳 284.8 eV 校正，金属参考未注明 | [Thermo Scientific · Sn](https://www.thermofisher.com/es/en/home/materials-science/learning-center/periodic-table/other-metal/tin.html) |
| sn3d | Sn 3d₅/₂ | 486.6 | SnO₂ | 氧化物按污染碳 284.8 eV 校正，金属参考未注明 | [Thermo Scientific · Sn](https://www.thermofisher.com/es/en/home/materials-science/learning-center/periodic-table/other-metal/tin.html) |
| s2p | S 2p₃/₂ | 161.5 | 金属硫化物 | 污染碳 284.8 eV | [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| s2p | S 2p₃/₂ | 162.5 | Au–S | 污染碳 284.8 eV | [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| s2p | S 2p₃/₂ | 164 | R–SH | 污染碳 284.8 eV | [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| s2p | S 2p₃/₂ | 169 | 金属硫酸盐 | 污染碳 284.8 eV | [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html) |
| p2p | P 2p | 128.5 | 金属磷化物 | 未注明，未细分支峰 | [Thermo Scientific · P](https://www.thermofisher.com/cl/en/home/materials-science/learning-center/periodic-table/non-metal/phosphorus.html) |
| p2p | P 2p | 133 | 金属磷酸盐 | 未注明，未细分支峰 | [Thermo Scientific · P](https://www.thermofisher.com/cl/en/home/materials-science/learning-center/periodic-table/non-metal/phosphorus.html) |
| i3d | I 3d₅/₂ | 619 | 金属碘化物 | 未注明 | [Thermo Scientific · I](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/halogen/iodine.html) |
| cu2p | Cu 2p₃/₂ | 933 | 金属 Cu | 未注明 | [Thermo Scientific · Cu](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/copper.html) |
| cu2p | Cu 2p₃/₂ | 933 | Cu₂O | 未注明 | [Thermo Scientific · Cu](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/copper.html) |
| cu2p | Cu 2p₃/₂ | 933.5 | CuO | 未注明 | [Thermo Scientific · Cu](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/copper.html) |
| fe2p | Fe 2p₃/₂ | 706.7 | 金属 Fe | 未注明 | [Thermo Scientific · Fe](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/iron.html) |
| fe2p | Fe 2p₃/₂ | 709.6 | FeO | 未注明 | [Thermo Scientific · Fe](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/iron.html) |
| fe2p | Fe 2p₃/₂ | 710.8 | Fe₂O₃ | 未注明 | [Thermo Scientific · Fe](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/iron.html) |
| fe2p | Fe 2p₃/₂ | 710.4 | FeCl₂ | 未注明 | [Thermo Scientific · Fe](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/iron.html) |
| ni2p | Ni 2p₃/₂ | 852.6 | 金属 Ni | 未注明 | [Thermo Scientific · Ni](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/nickel.html) |
| ni2p | Ni 2p₃/₂ | 853.7 | NiO | 未注明 | [Thermo Scientific · Ni](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/nickel.html) |
| ni2p | Ni 2p₃/₂ | 855.6 | Ni(OH)₂ | 未注明 | [Thermo Scientific · Ni](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/nickel.html) |
| pb4f | Pb 4f₇/₂ | 136.9 | 金属 Pb | 原生氧化层按金属铅，其余按污染碳 284.8 eV | [Thermo Scientific · Pb](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/other-metal/lead.html) |
| pb4f | Pb 4f₇/₂ | 137.8 | PbO₂ | 原生氧化层按金属铅，其余按污染碳 284.8 eV | [Thermo Scientific · Pb](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/other-metal/lead.html) |
| pb4f | Pb 4f₇/₂ | 138.4 | Pb₃O₄ | 原生氧化层按金属铅，其余按污染碳 284.8 eV | [Thermo Scientific · Pb](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/other-metal/lead.html) |
| pb4f | Pb 4f₇/₂ | 138.4 | 铅原生氧化层 | 原生氧化层按金属铅，其余按污染碳 284.8 eV | [Thermo Scientific · Pb](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/other-metal/lead.html) |
| o1s | O 1s | 531.74 | 立方相 SnO₂ 薄膜 O II，可能与吸附水有关 | 摘录未注明，仅限图 3f 个案 | [立方相 SnO₂ 薄膜与 CO 传感研究](https://doi.org/10.1038/s41467-025-66760-2) |
| c1s | C 1s | 284.91 | 污染碳均值，标准差 0.25 eV | 有辅助参考的 117 个样品 | [Biesinger · 污染碳校正的多用户实验室研究](https://doi.org/10.1016/j.apsusc.2022.153681) |

## 资料定位

- [Major 等 · XPS 拟合实践指南](https://doi.org/10.1116/6.0000377)，背景、拟合评价及报告建议，061203
- [Biesinger · 污染碳校正的多用户实验室研究](https://doi.org/10.1016/j.apsusc.2022.153681)，摘要，117 个有辅助参考的样品
- [Idriss · 氧空位与 O 1s 误归属](https://doi.org/10.1016/j.susc.2021.121894)，摘要，空气暴露氧化物
- [立方相 SnO₂ 薄膜与 CO 传感研究](https://doi.org/10.1038/s41467-025-66760-2)，图 3f 及 O II 讨论
- [Biesinger 等 · Cu 与 Zn 化学态分析](https://doi.org/10.1016/j.apsusc.2010.07.086)，摘要，Cu(II) 卫星和改进俄歇参数
- [Biesinger 等 · 混合镍金属、氧化物与氢氧化物定量](https://doi.org/10.1002/sia.3026)，摘要和引言，标准谱与金属镍损失结构
- [Biesinger 等 · Cr、Mn、Fe、Co、Ni 表面化学态](https://www.surfacesciencewestern.com/wp-content/uploads/2012/01/ass11_biesinger.pdf#page=9)，PDF 第 9 页，混合铁物种讨论
- [超高真空下钙钛矿的 X 射线诱导分解](https://doi.org/10.1038/s41529-021-00162-9)，图 2 及照射时间讨论
- [含磷离子液体润滑硅的摩擦膜研究](https://doi.org/10.1177/1350650120984880)，P 2s 与硅等离激元干扰讨论
- [XPS Reference Pages · Sn](https://www.xpsfitting.com/2012/02/tin.html)，Notes / 自旋轨道分裂数据
- [XPS Reference Pages · S](https://www.xpsfitting.com/2009/06/sulphur.html)，Notes / 自旋轨道分裂数据
- [XPS Reference Pages · P](https://www.xpsfitting.com/2013/01/phosphorus.html)，Notes / 自旋轨道分裂数据
- [XPS Reference Pages · Pb](https://www.xpsfitting.com/2013/01/lead.html)，Notes / 自旋轨道分裂数据
- [XPS Reference Pages · Si](https://www.xpsfitting.com/search/label/Silicon)，Notes / 自旋轨道分裂数据
- [Thermo Scientific · Sn](https://www.thermofisher.com/es/en/home/materials-science/learning-center/periodic-table/other-metal/tin.html)，常见结合能、谱线重叠及实验说明
- [Thermo Scientific · S](https://www.thermofisher.com/hk/en/home/materials-science/learning-center/periodic-table/non-metal/sulfur.html)，常见结合能、谱线重叠及实验说明
- [Thermo Scientific · P](https://www.thermofisher.com/cl/en/home/materials-science/learning-center/periodic-table/non-metal/phosphorus.html)，常见结合能、谱线重叠及实验说明
- [Thermo Scientific · I](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/halogen/iodine.html)，常见结合能、谱线重叠及实验说明
- [Thermo Scientific · Cu](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/copper.html)，常见结合能、谱线重叠及实验说明
- [Thermo Scientific · Fe](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/iron.html)，常见结合能、谱线重叠及实验说明
- [Thermo Scientific · Ni](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/transition-metal/nickel.html)，常见结合能、谱线重叠及实验说明
- [Thermo Scientific · Pb](https://www.thermofisher.com/us/en/home/materials-science/learning-center/periodic-table/other-metal/lead.html)，常见结合能、谱线重叠及实验说明
