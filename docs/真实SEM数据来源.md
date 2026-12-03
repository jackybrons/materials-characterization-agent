# 真实 SEM 示例的来源与尺度

下载和核对日期：2026-12-03。

示例使用的是**真实实验的已发表 SEM 图像面板**，不是合成图，也不是仪器原始采集文件。图像来自当前系统已有的 Nature Communications 2023 论文，因此可与 Control / LOS 的 XPS 等数据按**处理组**关联；来源没有证明同一物理试片，不能提升为同片证据。

## 原始发表来源

Tian Chen 等，*Inhibition of defect-induced α-to-δ phase transition for efficient and stable formamidinium perovskite solar cells*，Nature Communications 14, 6125 (2023)，DOI：[10.1038/s41467-023-41853-y](https://doi.org/10.1038/s41467-023-41853-y)。

- [论文与 Fig. 2 图注](https://www.nature.com/articles/s41467-023-41853-y)：Fig. 2a 是 Control 钙钛矿薄膜的俯视 SEM，Fig. 2b 是 LOS 薄膜的俯视 SEM。面板内分别标注 1 μm 标尺。Fig. 2c/d 为 HR-TEM，不纳入 SEM 示例。
- [出版方 Figure 2 原图](https://media.springernature.com/full/springer-static/image/art%3A10.1038%2Fs41467-023-41853-y/MediaObjects/41467_2023_41853_Fig2_HTML.png)，1751 × 982 px，下载后保存为 `datasets/public/sem/original-figure2.png`。
- 论文许可为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，已在 [Europe PMC 镜像的作者全文 XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC10543379/fullTextXML) 中核对 `<license>` 与 Fig. 2 图注。全文 XML 可下载保存为 `datasets/public/sem/article-fulltext.xml`。保留作者、来源、许可并注明裁剪处理；未见 Fig. 2 另行第三方版权声明。

## 实际裁剪与尺度

坐标以出版方原图左上角为原点，采用 Pillow 的 `left, top, right, bottom`，右/下边界不含。

| 示例 | 面板 | 无文字/标尺裁剪坐标 | 输出像素 | 1 μm 标尺像素边界 |
|---|---|---|---|---|
| Control | Fig. 2a | [8, 56, 406, 325] | 398 × 269 | x=[276,390)，宽约 114 px |
| LOS | Fig. 2b | [429, 56, 827, 325] | 398 × 269 | x=[694,808)，宽约 114 px |

两例的尺度均为 `1000 / 114 = 8.7719298 nm/px`，由发表图像标尺外边缘估计。标尺纯白核心为 112 px，外侧抗锯齿过渡计入后约 114 px，边缘判断约有 1–2 px 不确定性；发表时的重采样也限制尺度精度。**这不是仪器尺度校准，输出尺寸只能作原型演示。**

处理仅限矩形裁剪；没有平滑、增强对比度、缩放、修补或生成图像像素。为排除顶部标签及右下标尺，视野已比作者完整面板缩小，不能把该 ROI 的统计等同作者整幅视野结论。标尺不进入分割图。

## 可复现文件

- `datasets/public/sem/Control-SEM.png`、`LOS-SEM.png`：可直接用于真实图像搜索示例。
- `datasets/public/sem/sem-manifest.json`：来源、许可、裁剪坐标、尺度与身份层级。
- `datasets/public/sem/prepare_sem.py`：从保留的出版方原图重新执行上述裁剪。

应用的基础灰度阈值/连通域分割可能把晶粒合并或分碎；失败方案应按实际规则显示并允许专家查看，不应为展示好看而修改图像或伪造晶粒真值。这里没有作者逐晶粒标注，也不声称真实图像的统计准确性已验证。
