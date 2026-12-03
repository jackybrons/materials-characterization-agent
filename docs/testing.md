# 测试与数据重建

## 自动化测试

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

数值与接口测试使用临时数据库，不覆盖本地工作记录。覆盖 XPS 合成信号拟合、CSV/图像导入、无效输入、专家提示推广与撤销、持久化、导出、搜索预算和复现性、共享状态与边统计、流式事件快照、关联身份和模型响应过滤。

## 浏览器检查

安装开发依赖后，先启动服务，再运行：

```bash
python -m tests.browser_graph
python -m tests.browser_research
python -m tests.browser_workflow
```

脚本使用 Playwright 和本机 Microsoft Edge，访问 http://127.0.0.1:8000。检查会在运行中的工作台创建示例数据和分析记录，建议使用单独的开发副本。截图保存在 tmp/browser/。

## 公开数据重建

应用可直接使用仓库中的 manifest、CSV 与裁剪图像，无需重新下载原始材料。

如需核对和重建，请按《公开论文数据来源》下载两篇论文的工作簿：2024 工作簿保存为 datasets/public/s41467-024-50019-3/source-data.xlsx；2023 压缩包解包后的工作簿保存为 datasets/public/s41467-023-41853-y/original/Source Data.xlsx。保留来源及许可信息，然后运行：

```bash
python datasets/public/prepare_sources.py
```

SEM 重建按《真实SEM数据来源》下载 Figure 2 原图为 datasets/public/sem/original-figure2.png，再运行：

```bash
python datasets/public/sem/prepare_sem.py
```

原始下载文件不纳入代码仓库。重建会覆盖对应的整理数据，应在修改前检查工作区状态。

## 结果解释

测试通过说明已覆盖流程符合预期，不代表真实样品定量准确性、搜索效率优于其他算法或模型建议科学正确。科学有效性仍需专家参考、真实实验及用户评估。
