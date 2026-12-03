# 第三方材料声明

## 公开示例数据

光谱数值及 SEM 示例图像来自下列论文，遵循原作者的 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可：

1. Shaobing Xiong et al. *Reducing nonradiative recombination for highly efficient inverted perovskite solar cells via a synergistic bimolecular interface*. Nature Communications 15, 5607 (2024). [DOI: 10.1038/s41467-024-50019-3](https://doi.org/10.1038/s41467-024-50019-3).
2. Tian Chen et al. *Inhibition of defect-induced α-to-δ phase transition for efficient and stable formamidinium perovskite solar cells*. Nature Communications 14, 6125 (2023). [DOI: 10.1038/s41467-023-41853-y](https://doi.org/10.1038/s41467-023-41853-y).

数值从作者工作簿中选取指定列并整理为 CSV 和 JSON；应用导入时按结合能排序，并合并重复能量点的强度。SEM 示例是发表面板的矩形裁剪，尺度由标尺估计。详细处理、身份边界和下载地址见 `docs/公开论文数据来源.md` 与 `docs/真实SEM数据来源.md`。

这些材料由原作者提供。再次使用或分发时，应保留作者、出处、许可链接，并说明所作修改。

## 公开标注 SEM 测试子集

Wang, Yixi. *Prior-Guided SEM Image Segmentation Dataset*. Zenodo, v1 (2026-07-08). [DOI: 10.5281/zenodo.21263625](https://zenodo.org/records/21263625)，许可 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。

`datasets/benchmarks/perovskite/` 使用原始编号 01–06 的左上 512×512 px 裁剪、移除嵌入图像数据的原始标注及栅格化标签。保留原作者标注类别；尺度从原图标尺估计。处理和身份边界见 `docs/标准测试数据集.md`；不声称这是认证标准物质或作者独立测试划分。

## 方法参考文献

- Y. Luo, X. Qin, N. Tang, G. Li. *DeepEye: Towards Automatic Data Visualization*. ICDE (2018).
- Y. Xie, Y. Luo, G. Li, N. Tang. *HAIChart: Human and AI Paired Visualization System*. Proceedings of the VLDB Endowment 17(11), 3178–3191 (2024). [DOI: 10.14778/3681954.3681992](https://doi.org/10.14778/3681954.3681992).

上述论文作为方法参考，不随系统分发论文 PDF。本项目不声称完整复现上述系统。
