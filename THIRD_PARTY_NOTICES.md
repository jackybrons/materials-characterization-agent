# 第三方材料声明

## 当前 XPS 数据

`datasets/xps/` 整理自用户提供的 `参考资料/examples/`，包含 SnO₂ 与 PVK 实验谱、历史拟合及模拟任务。整理过程见 [数据整理脚本](datasets/xps/prepare.py)，来源、采集条件及历史能量参考说明保存在各任务的 `case.json` 和离线评价资料中。整理不改变原材料许可；本项目未另行获得用户资料的外部分发授权。

## 分峰方法与参考包络

- Practical guide for curve fitting in XPS. DOI: 10.1116/6.0000377。
- Applying appropriate constraints to synthetic peaks. DOI: 10.1116/6.0001975。
- Biesinger 的铜谱分析，DOI: 10.1002/sia.6239。
- Cr/Mn/Fe/Co/Ni 化学态分析，DOI: 10.1016/j.apsusc.2010.10.051。

参考包络从供给任务声明的参考模型提取。具体模型与模拟来源保存在任务元数据和离线评价资料中；这些任务用于开发回归，不是独立验证集。代码尚未声明开源许可证。

## 方法参考文献

- Y. Luo, X. Qin, N. Tang, G. Li. *DeepEye: Towards Automatic Data Visualization*. ICDE (2018).
- Y. Xie, Y. Luo, G. Li, N. Tang. *HAIChart: Human and AI Paired Visualization System*. Proceedings of the VLDB Endowment 17(11), 3178–3191 (2024). [DOI: 10.14778/3681954.3681992](https://doi.org/10.14778/3681954.3681992).

上述论文作为方法参考，不随系统分发论文 PDF。本项目不声称完整复现上述系统。
