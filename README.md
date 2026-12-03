# 材料表征协同解析工作台

面向材料表征解析的人机协同搜索与可视分析系统。以 XPS 光谱和 SEM 图像为输入，执行候选解析方案，通过领域规则与专家提示约束搜索，帮助研究者比较结论并追溯判断依据。

后端使用 Python、FastAPI、NumPy 和 SciPy，前端使用原生 JavaScript，数据保存在本地 SQLite。基础分析无需大模型密钥，也无需 Node.js 构建。

## 功能

| 功能 | 说明 |
| --- | --- |
| 表征解析 | Pb 4f 光谱分峰拟合、SEM 亮区分割与尺寸统计 |
| 候选搜索 | 蒙特卡洛图搜索、UCT 选路、等价状态共享和提示剪枝 |
| 过程展示 | 流式搜索事件、路径查看、暂停回放和单步操作 |
| 方案比较 | 结论分布、参数影响、拟合曲线与分割边界 |
| 专家协同 | 限定解析选项或结论上限，支持同批同类样品推广和撤销 |
| 证据核验 | 按样品身份关联 PL、UV-vis、XRD 等证据，显示一致性与缺口 |
| 分析记录 | 本地持久化，导出 Markdown 报告与完整 JSON 记录 |
| 模型辅助 | 可选调用 DeepSeek，提出待核验假设与补充测量建议 |

## 快速开始

### 环境要求

- Python 3.11 或更高
- 支持 JavaScript 的现代浏览器
- 安装依赖时需要网络；基础分析可在本地运行

### 获取代码

```bash
git clone https://github.com/jackybrons/materials-characterization-agent.git
cd materials-characterization-agent
```

### Windows 启动

在 PowerShell 中执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

脚本会创建虚拟环境、安装依赖并启动服务。

### 手动安装

```bash
python -m venv .venv
```

激活虚拟环境：

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

安装依赖并启动：

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 [工作台](http://127.0.0.1:8000)，接口说明见 [API 文档](http://127.0.0.1:8000/docs)。按 `Ctrl+C` 停止服务。

## 使用流程

1. 点击“载入标准测试数据”载入真实 XPS 和公开标注 SEM，也可单独选择公开数据或导入自己的实验数据。
2. 设置搜索预算和随机种子，开始蒙特卡洛图搜索。
3. 查看搜索路径、共享状态、UCT 选择和奖励回传；可逐步回放已完成的搜索。
4. 比较候选结论、曲线或分割边界，查看规则与提示的排除依据。
5. 根据样品背景添加专家提示，作用于当前样品或同批同类样品，然后重新搜索。
6. 核对关联证据与待检验解释，按需请求模型建议，导出分析记录。

系统不提供合成实验数据。公开论文数据可重复导入，不会重复创建样品或覆盖已有提示。

默认真实数据测试来源为 5 份作者 Pb 4f 数值谱和 [Zenodo 钙钛矿 SEM 标注集](https://zenodo.org/records/21263625)的 6 个固定裁剪视野。SEM 保留原始标注和参考标签，可运行 `python -m app.benchmark` 输出前景 IoU / Dice；这些是回归子集，不是认证标准或独立泛化测试。选择依据、尺度和评测方式见[标准测试数据集](docs/标准测试数据集.md)。

## 数据格式

### XPS 光谱

使用 UTF-8 编码的 CSV 或 TSV，包含两列：结合能（eV）和强度；允许首行表头。

```csv
binding_energy_eV,intensity_au
136.0,120.0
136.1,128.5
136.2,143.2
```

以上仅展示格式。实际文件需至少 30 个有限数值采样点，覆盖 136–146 eV，结合能不得重复，强度须有变化。支持升序或降序输入；导入前应完成荷电校正。解析对象限定为 Pb 4f 窄谱。

### SEM 图像

- 支持 PNG、JPEG 和 TIFF，图像至少为 32 × 32 像素。
- 填写原始图像的物理尺度（nm/px），必须大于零。
- 导入前裁去标尺、文字和边框。
- 图像会转为灰度，最长边超过 640 像素时缩小，并同步换算尺度。

### 关联证据

在跨表征面板导入 JSON，为当前样品设置关联身份并替换证据列表：

```json
{
  "specimen_id": "sample-A",
  "evidence": [
    {
      "id": "PL-1",
      "technique": "PL",
      "specimen_id": "sample-A",
      "identity_level": "specimen",
      "source": "实验记录/PL.csv",
      "x_unit": "nm",
      "x": [750, 775, 800],
      "y": [1, 10, 1]
    }
  ]
}
```

曲线的 `x`、`y` 必须等长且为有限数值。支持 PL/nm、UVvis/nm、XRD/degree、XPS-I3d/eV；UVvis 曲线需注明 `y_unit: absorbance`。定量带隙使用 `technique: UVvis-gap`、`value` 和 `unit: eV`。身份未匹配的证据不参与数值核验。

### 本地保存

记录保存在 `data/workspace.sqlite3`。备份时先停止服务，再复制整个 `data/` 目录。该目录和密钥文件不纳入 Git。

## 可选模型配置

复制 `.env.example` 为 `.env`，填写：

```dotenv
DEEPSEEK_API_KEY=your_api_key
DEEPSEEK_MODEL=deepseek-flash
```

也可设置同名环境变量，环境变量优先。只有点击“DeepSeek 建议”才调用远程接口，发送样品名称、备注、统计摘要、候选示例、来源与关联证据核验摘要，不发送原始图像或完整曲线。

模型建议需要专家确认并手动应用。未配置密钥不影响基础功能，密钥不会写入数据库或返回前端。

## 方法与适用范围

搜索使用 `MCGS-UCT-DAG`：节点表示已确定的参数集合，不同选择顺序可共享同一状态；边独立保存访问次数与回报，按 UCT 选择路径。每次模拟执行一个尚未计算的完整方案，沿实际访问路径回传奖励。相同数据、提示和随机种子下，访问顺序可复现。

XPS 搜索空间包含 72 个组合，SEM 包含 12 个组合。规则或提示不满足时奖励为 −0.8，否则采用质量启发值加新结论分组奖励。具体参数与规则见 [方法说明](docs/methodology.md)。

- XPS 使用固定参考峰位与双峰约束，尚不支持任意元素谱区及完整的自由峰参数联合优化。
- SEM 统计对象为亮区连通域，不能直接等同于晶体学晶粒；尚未接入 SAM、分水岭或区域物相标注。
- XPS 的质量项为截断后的 R²；SEM 使用区域数量启发值，不代表分割准确率。
- 候选范围只表示已访问方案下的结论变化，不是统计置信区间。
- 测量因素解释和模型假设需要进一步验证，系统不自动确认异常来源。

## 项目结构

| 路径 | 内容 |
| --- | --- |
| `app/main.py` | API、导入、持久化与导出 |
| `app/analysis.py` | XPS 拟合、SEM 分割、候选评价与解释 |
| `app/search.py` | 蒙特卡洛图搜索与事件记录 |
| `app/evidence.py` | 关联证据校验与跨表征检查 |
| `app/llm.py` | DeepSeek 配置与结构化建议 |
| `static/` | 页面、样式与搜索可视化 |
| `datasets/public/` | 示例数据、来源清单与处理脚本 |
| `datasets/benchmarks/` | 固定标注测试子集、参考掩膜与重建脚本 |
| `docs/` | 方法、测试与数据来源说明 |
| `tests/` | 数值、接口与浏览器检查 |

## 开发与测试

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

测试使用临时数据库，覆盖拟合、导入、提示推广与撤销、图状态共享、奖励回传、流式事件、证据核验和导出。GitHub Actions 在推送与拉取请求中执行测试。

浏览器检查需要本机 Microsoft Edge，并先启动应用：

```bash
python -m tests.browser_graph
```

浏览器检查会创建示例记录，截图写入 `tmp/browser/`。其他入口和数据重建步骤见 [测试说明](docs/testing.md)。提交问题时请附复现步骤、运行环境与错误信息；提交代码时请说明改动目的及验证方式。

## 数据来源与使用许可

测试使用 Zenodo 钙钛矿 SEM 标注子集及两篇 Nature Communications 论文公开的源数据；原 SEM 发表图像仍可通过原导入接口使用。来源、许可、列映射和裁剪处理见：

- [公开论文数据来源](docs/公开论文数据来源.md)
- [SEM 数据来源与尺度](docs/真实SEM数据来源.md)
- [第三方材料声明](THIRD_PARTY_NOTICES.md)
- [标准测试数据集](docs/标准测试数据集.md)

示例数据沿用原作者的 CC BY 4.0 许可，使用时应保留作者、出处与处理说明。公开标签只能确认处理组，不能证明不同表征来自同一物理试片。原始工作簿和发表原图可按来源文档下载，应用运行直接使用整理后的示例数据。

仓库尚未声明代码的开源许可证。第三方数据许可不自动适用于本项目代码。
