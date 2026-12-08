# XPS 自动分峰工作台

系统用于 XPS 分峰：导入数值谱或光谱图片，比较候选模型，通过专家约束重新拟合，查看残差、历史记录并导出结果。支持任务 JSON、化学背景、可积累的专家规则库和 DeepSeek 高推理辅助建议及文字报告。后端使用 FastAPI、NumPy 和 SciPy，前端为原生 JavaScript，记录保存在本地 SQLite。本地数值分峰无需大模型密钥或 Node.js 构建；AI 助手需要 DeepSeek API Key。

## 启动

需要 Python 3.11 或更高版本。Windows 下双击项目根目录的 `start.bat`，启动后会自动打开 XPS 页面；保持启动窗口开启。

也可在 PowerShell 中执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

脚本创建虚拟环境、安装运行依赖并启动当前项目目录下的服务。双击 `start.bat` 会在本次服务启动成功后打开 [XPS 工作台](http://127.0.0.1:8000/xps)，接口说明见 [API 文档](http://127.0.0.1:8000/docs)。页面和静态资源在刷新时重新验证，避免继续显示缓存的旧界面。保持启动窗口开启，按 `Ctrl+C` 停止服务。如果端口已被占用，先关闭之前的启动窗口，或执行 `powershell -ExecutionPolicy Bypass -File .\start.ps1 -OpenBrowser -Port 8001`。

手动安装与启动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 使用

1. 选择已有任务，或填写样品名称、已知组成后导入 CSV/TSV 或图片。可添加到当前任务，组织多个谱区及配对样品。
2. 选择元素谱区与样品，查看原始谱、背景、分峰、总拟合和残差。
3. 点击“一键分析全部谱区”，或仅运行当前谱区的自动分峰。全谱用于概览，不自动提取高分辨窄谱。
4. 按实验依据限定背景、峰形、各样品组分数、峰位、峰宽、能量校正或拟合窗口，再提交新轮次。可补充归属证据、查看后台进度和停止计算；未知条件保留未知。
5. 回看运行记录，导出 Markdown 报告、JSON 或当前候选的拟合 CSV。

CSV/TSV 使用 UTF-8 编码的两列数值（结合能 eV、强度），可有首行表头，至少 30 个有限采样点。支持升序或降序能量轴；导入时选择匹配的元素窄谱。

### 整组资料分析

左侧点击“导入整组资料”，可一次选择多个 CSV 或一个资料目录。系统会按 `o1s_control.csv`、`sn3d_target.csv`、`survey_control.csv` 等文件名预填谱区和样品角色；其他命名可在预览表内手动指定。文件名识别不是从全谱自动识别元素，确认映射后才导入。目录中有 `case.json` 或 `scan_info.json` 时，可预填标签和采集信息；`fits/`、`evaluator/` 内的参考答案不进入拟合。

可先选择 `datasets/xps/cases/wzr-1-sno2-interface/` 试用，填写对照和处理样品的已知组成及处理差异，保留未知能量参考为空，再点击“确认导入并分析全部谱区”。这会创建独立新任务，导入两张全谱和六个配对窄谱区，不继承示例的历史答案或峰模型。纯全谱资料可以保存和查看，但须补充窄谱后才能分峰。

“整组分析计划”列出谱区、点数、配对条件和证据缺口。整组分析结束后展开“全部谱区分析记录”，查看每区推荐状态、各样品的峰组数、R²、RMSE，导出整组 Markdown 或 JSON 报告。无合格推荐会明确显示，不把排在第一位的失败模型当作推荐。停止分析会停止当前轮次并阻止继续启动后续谱区。

### 分析后核对参考答案

完成拟合后，在曲线下方展开“与参考答案比较”，上传当前样品对应的历史拟合 CSV。参考文件须包含 `binding_energy_eV,observed_intensity,fit_sum`；可使用上述示例目录中的 `fits/o1s_control.csv`，同时选择 O 1s 和对照样品。参考轴存在已知额外偏移时填写“参考轴减原始轴”，系统不会自行寻找最佳偏移。

“系统分峰结果”默认展开，显示当前样品的各峰组主峰位、宽度、窗口面积占比及分支峰位/FWHM。图例的组分颜色与参数表一致；切换样品、候选或历史轮次时同步更新。

“答案对比”自动将项目中对应样品及谱区的实验人工分峰作为测试答案，支持切换人工版本。显示峰组数量、双方拟合 RMSE、总拟合曲线差异、曲线叠加，以及共同采样窗口内的双方组分峰顶、曲线 FWHM 和面积占比。单峰谱区且组分数相同时，按峰顶距离一对一匹配并列出差值；峰数不同或包含双峰组时分别展示参数。人工曲线参数由扣背景曲线计算，裁剪峰或多分支包络没有完整单峰半高宽时显示“—”。模拟任务主谱区显示标准答案的组分比例、系统偏差及可辨识性判断。

评价仅使用共同采样点，并核对原始强度属于同一条观测谱；历史平滑曲线与当前实测输入不同的，展示答案但不混算误差。没有内置答案的谱区会明确提示，仍可手动上传参考 CSV。上传对照记录绑定轮次、候选及样品，独立保存并可导出、重开后回看。答案在拟合后用于测试，不作为候选搜索输入；结果表示与所选答案的一致程度。

### 多面板图片

“导入光谱 → PNG / JPG 谱图”可点击“识别图中坐标框”获取可见直角坐标轴的子图框建议，也支持在整张原图内框选一个子图，标定坐标轴并选择原始测量曲线。核对预览后点击“保存此曲线，继续标定下一谱区／样品”，原图保留，后续曲线加入同一任务。最后一条可点击“采用提取曲线并自动分峰”，再执行整组分析。这是人工确认的连续标定流程，坐标框建议需要核对，尚不包含轴值 OCR、自动识别谱区和自动区分任意重叠曲线。

```csv
binding_energy_eV,intensity_au
530.0,120.0
530.1,128.5
530.2,143.2
```

以上仅展示格式。PNG/JPG 输入需标定绘图区两点与轴值，再选择原始谱线颜色，核对提取预览并确认后才能分析。图片不能恢复仪器原始计数噪声。

支持 Pb 4f、Si 2p、Sn 3d、I 3d、S 2p、P 2p、O 1s、C 1s、P 2s、S 2s 及声明的 Cu、Fe、Ni 参考包络。拟合质量不能直接确认化学态；能量参考和归属需实验依据。参考包络见 [reference-models.json](datasets/xps/reference-models.json)，各任务的来源和采集条件见 `datasets/xps/cases/*/case.json`。

## 文件与记录

| 路径 | 用途 |
| --- | --- |
| `app/main.py` | XPS 应用入口 |
| `app/xps_api.py` | 兼容接口、已有任务与报告 |
| `app/xps/` | 冻结轮次、后台执行、规则、证据、缓存、资格筛选和搜索 |
| `app/xps_fitting.py` | 候选模型与数值优化 |
| `app/xps_digitize.py` | 光谱图片数字化 |
| `app/xps_benchmark.py` | 离线回归评价 |
| `static/xps*` | XPS 页面、样式与交互 |
| `datasets/xps/` | 实验、模拟任务、参考包络和离线评价标签 |
| `tests/` | XPS 数值、接口和浏览器测试 |
| `tools/` | 专家经验采集模板等维护脚本 |
| `data/` | 本机分析记录及导入图片，不纳入 Git |
| `参考资料/` | 本机原始资料，供数据重建使用，不纳入 Git |

XPS 记录保存在 `data/xps.sqlite3`，原图保存在 `data/xps-images/`。停止服务后备份整个 `data/`。旧版 `data/workspace.sqlite3` 保留供历史留存，当前系统不再读取。

旧 SEM 和跨表征核验功能已移除。XPS 图搜索与枚举使用相同候选和求解器，默认使用枚举；图搜索作为可设置预算的研究比较入口。`httpx` 用于 DeepSeek 请求。

### 研究任务、专家规则与 DeepSeek

展开“研究助手”，上传标准 JSON 任务说明，或直接编辑研究问题、化学背景及“报告要求 · 每行一条”，再保存。支持 `question`、`submission` 等全部任务字段；FE-05 示例默认加载 `datasets/xps/task-briefs/XPS-FE-05.json` 中的四条报告要求，自定义任务说明优先。`initial_files` 仅保存资料清单，不会自动读取本机路径。实际 CSV 和光谱照片仍从左侧导入；照片需要核对坐标标定和提取曲线。

当前谱区运行数值分峰后，可输入专家的自然语言意见并点击“生成当前谱区报告”；也可生成整组研究报告。所有新生成的 Markdown 报告使用同一结构：先由程序生成固定格式的分峰结果（谱区、轮次、所选候选与状态、背景、峰型/模板、组分峰位/宽度/面积、分支参数、R²、RMSE、残差、能量参考、约束和配对变化），然后由 LLM 自然语言回答任务的 `question` 和每一条 `submission`。原始问题及要求按顺序保留；模型漏答条目时返回错误，不保存为完整报告。没有合格推荐时仍列出所选候选的实际参数和复核原因。

顶部“导出报告”对当前轮次及所选候选调用模型，保存并下载完整报告；整组导出使用该流程保存的轮次。直接调用单轮、研究或整组的 Markdown 导出接口也会生成完整报告，需要服务端密钥或 `X-Deepseek-Key` 请求头。JSON 和 CSV 数据导出不调用模型。已有报告的 Markdown 下载直接读取已保存内容，不重复调用模型。

助手接收样品背景、采集元数据、证据缺口、各区拟合、候选指标与规则，不读取离线答案。建议约束可编辑，点击“应用至拟合”后核对并重新拟合。数值引擎负责候选生成和拟合推荐，AI 提供解释及修改建议；未达到资格的候选不会被强行推荐。

将专家认可的约束填入规则库，记录名称、谱区、适用材料/条件、来源和依据，保存后可跨任务复用、持续更新版本。规则需由用户判断适用性后填入拟合表单；规则编号、版本、来源和约束随重拟合记录保存。自然语言意见需要经结构化约束确认后才影响优化。规则更新不会改写旧轮次。

DeepSeek 可在界面中输入本次页面会话使用的 Key，也可在启动前配置服务端环境变量：

```powershell
$env:DEEPSEEK_API_KEY = '你的密钥'
$env:DEEPSEEK_MODEL = 'deepseek-v4-pro'
.\start.bat
```

`DEEPSEEK_BASE_URL` 默认为 `https://api.deepseek.com`。按照 [DeepSeek 官方思考模式接口](https://api-docs.deepseek.com/guides/thinking_mode/)，请求固定发送 `thinking.type=enabled`、`reasoning_effort=high`。Key 不写入分析记录；界面 Key 刷新后需重新输入。资料摘要会发送至所配置的 DeepSeek 服务。

AI 报告标为“待专家复核”，可在界面查看、重开和下载 Markdown；每份报告保存其任务与轮次快照。修改数据或完成新轮次后需要重新生成报告。未配置密钥或接口失败时不生成假报告，已有本地结果保留。Cu 任务计划会解释 Cu 2p、O 1s 和 Cu LMM 能区的区分能力；缺少 Cu LMM 时不能据 Cu 2p/O 1s 直接确认 Cu(I) 增加。

## 开发验证

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

若本机安全环境阻塞事件循环的 socketpair，可运行 `.\.venv\Scripts\python.exe -m tests.socketless_runner -q` 执行进程内 ASGI 验收。GitHub Actions 执行常规测试。Windows 下安装 Node.js 和 Microsoft Edge 后，可运行 `node tests/browser_assistant.cjs` 等 `tests/browser_*.cjs` 脚本检查浏览器交互；截图及临时记录写入 `tmp/`。保留本机 `参考资料/examples/` 时，可运行 `python datasets/xps/prepare.py` 重建数据。

## 数据与许可

当前 XPS 数据来自用户提供的实验和模拟资料，来源与处理见 [数据整理脚本](datasets/xps/prepare.py)、各任务的 `case.json` 和 [第三方材料声明](THIRD_PARTY_NOTICES.md)。模拟任务用于开发回归，没有据此训练模型或证明泛化性能。用户提供资料的外部分发权限需由权利人确认；仓库尚未声明代码开源许可证。

需要专家经验采集模板时，可额外安装 `python-docx` 并运行 `python tools/build_xps_expert_example.py`，生成 `docs/XPS专家分峰经验采集_示例与填写模板.docx`；该依赖不是系统运行前提。
