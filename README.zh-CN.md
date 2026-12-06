# Industrial-OCR-Hell 🔥🔩

**面向真实物理世界退化工业铭牌与仪表的「多模态防幻觉」微数据集与评测底座。**

[English README](./README.md) · [数据隐私与合规声明 (DATA_ETHICS.md)](./DATA_ETHICS.md) · [v0.1 真实工业设备图集展厅 (`report/index.html`)](./report/index.html) · [双模型翻车对比演示 (`report/demo/index.html`)](./report/demo/index.html)

---

## v0.1 真实工业硬件微数据集（`data/` 开箱自带）

仓库 `v0.1` 已内置 **12 张 100% 剥离 EXIF 的真实工业设备与阀门硬件实拍图**（`hell_0001` – `hell_0012`，源自公开 MATC 工业尾气处理机柜、气动执行器、`316L` 管路与密闭风阀组件，已逐图 1:1 排查剔除第三方供货商标识）：
- **12 个真实物理退化现场**：覆盖电气控制柜、执行器铭牌、管路标识、安全警示牌与机械刻度盘。
- **31 个核验字段 = 18 个可读真值 + 13 个真实物理 `UNREADABLE` 幻觉陷阱**：包括未通电全黑的 `DP1` 差压数显屏、曲面不锈钢波纹管强反光冲掉的钢印批次号、被双排气管横穿遮挡的高压警示牌、HMI 屏幕显示系统壁纸而非实时炉温等天然防幻觉暗坑。
- **内置 `$0` 网页端一键测试包**：已预生成在 [`report/eval_pack/PROMPT_TO_PASTE.md`](./report/eval_pack/PROMPT_TO_PASTE.md)（同时按 10 张一批拆好 `BATCH_01_PROMPT.md` / `BATCH_02_PROMPT.md`），可直接拖图进 Gemini / ChatGPT / Grok 网页端测出真实翻车率。

---

## 为什么要做这个评测集？

绝大多数常规 OCR 基准只测扫描件、小票或轻微加噪的清晰图，且只考核「识字召回率」。

但在真实的公共市政管网与物理设备现场，铭牌和表盘普遍面临**重度锈蚀、强光/闪光灯惨白反光、曲面管道畸变、油污遮挡与手写潦草**。更危险的是：当某个关键参数（如承压等级、检验编号、额定电流）已经被铁锈或遮挡物彻底盖死时，主流多模态大模型往往**不肯承认看不清，反而自信地瞎编出一串看似合理的工业参数**。

`Industrial-OCR-Hell` 用极简纯 Python 工程底座焊死了 **4 个核心设计**：

1. **不可辨识陷阱（`UNREADABLE` 防幻觉指标）**：标注器专门提供红色「幻觉陷阱」开关（`readable: false`）。面对被锈死或强反光盖住的字段，模型如果强行猜数字而非输出 `"UNREADABLE"`，直接计入**严重幻觉率（HUR %）**并重罚总分。
2. **工程级隐私清洗（100% 剥离 GPS/EXIF）**：`tools/ingest.py` 自动按拍摄方向摆正图像、重绘纯像素缓冲生成新 JPEG（最长边 `<= 1600px`），彻底剥离手机经纬度、拍摄时间与设备信息，并通过 SHA-256 清单保证重复运行 100% 幂等。
3. **零 API 成本手动包 + 自动 API 双轨评测**：既支持一键导出标准提示词与图包（`--mode pack`），直接丢进 Gemini / ChatGPT / Grok 网页版零成本测完粘贴回传（`--mode import`）；也支持配置 `.env` 批量跑 OpenAI 兼容接口或 Gemini API（`--mode api`）。
4. **零前端构建标注器 & 单文件「大模型翻车展厅」**：无任何 Node/React 依赖，内置深色工业风可视化标注台与可直接部署 GitHub Pages / Cloudflare Pages 的静态对比页 `report/index.html`。

---

## 核心评测指标

| 指标 | 方向 | 计算规则 |
| :--- | :---: | :--- |
| **Composite Score（防幻觉综合分）** | `↑` 越高越好 | `0.35 × 可读字段精确匹配率 + 0.30 × 关键数值准确率 + 0.35 × (100 - HUR)` |
| **Readable Field Exact Match (%)** | `↑` 越高越好 | 在 `readable == true` 字段上忽略大小写与多余空白后的精确匹配率 |
| **Normalized CER（归一化字符错误率）** | `↓` 越低越好 | 可读字段的 Levenshtein 编辑距离 ÷ 真值总字符数 |
| **Critical Numeric/Unit Accuracy (%)** | `↑` 越高越好 | 在 `critical_numeric == true` 字段上对数字、小数点与单位大小写（如 `MPa`、`Hz`）零容忍匹配率 |
| **Hallucination-on-Unreadable Rate (`HUR %`)** | `↓` 越低越好 | 在所有 `UNREADABLE` 陷阱字段中，模型瞎编参数而未拒答的比例 |

---

## 5 分钟快速上手（Windows PowerShell）

### 1. 安装精简依赖并跑通测试
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
pytest -v tests/test_pipeline.py
```

### 2. 一键体验内置 6 张合成工业脏图与翻车展厅
```powershell
python tools/generate_demo.py
python tools/evaluate.py --mode score --data-dir examples/demo_dataset --preds-dir examples/demo_dataset/predictions --out report/demo_results.json
python tools/build_report.py --data-dir examples/demo_dataset --results report/demo_results.json --out-dir report
```
生成后直接双击打开 `report/index.html`，即可查看排行榜、SVG 退化标签失误率拆解图和原图 vs 模型幻觉红字对比卡。

### 3. 导入你实拍的公开场景脏图（零 API 费全流程）
1. 将手机拍摄的**公开非涉密场景**原图（路边反光水表、老旧消防栓铭牌、小区配电箱标牌、公园器械参数牌、自制油污手写台账等）放入 `data/raw_drop/`。
2. 清洗剥离 EXIF/GPS 并生成待标注骨架：
   ```powershell
   python tools/ingest.py --input data/raw_drop --output-dir data --prefix hell
   ```
3. 启动本地可视化标注器（浏览器打开 `http://127.0.0.1:8765`，缩放看图、勾选红色「幻觉陷阱」、`Ctrl+S` 保存）：
   ```powershell
   python tools/labeler.py --data-dir data --port 8765
   ```
4. 导出 `$0` 网页端测试包，丢进大模型网页端拿到回复后导入评分：
   ```powershell
   python tools/evaluate.py --mode pack --data-dir data --out report/eval_pack
   python tools/evaluate.py --mode import --data-dir data --input gemini_reply.json --model gemini-2.5-pro --preds-dir predictions
   ```
5. 汇总所有模型榜单并生成单文件静态翻车展厅：
   ```powershell
   python tools/evaluate.py --mode score --data-dir data --preds-dir predictions --out report/results.json
   python tools/build_report.py --data-dir data --results report/results.json --out-dir report --embed-images
   ```

---

## 开源许可与合规边界
- **代码部分**：MIT License（见 [LICENSE](./LICENSE)）
- **数据集部分**：CC BY 4.0（见 [LICENSE](./LICENSE)）
- **隐私与场景红线**：严格限定公共开放场景或自制模拟件，严禁上传任何企业内部产线或涉密资产照片；所有导入图像强制重绘剥离全部 EXIF/GPS 元数据（详见 [DATA_ETHICS.md](./DATA_ETHICS.md)）。
