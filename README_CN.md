<div align="center">

# P-Accept v4.1

### 在苦等 6 个月审稿结果之前，先看清你的 AI 论文真实站位。

**面向顶级 AI 会议（`ICLR`、`NeurIPS`、`ICML`、`CVPR`、`ACL`）的严格盲审录用概率与定位评估工具，并可零微调迁移至体系结构、系统、人机交互与安全等领域会议或期刊（`ISCA`、`ASPLOS`、`MICRO`、`HPCA`、`OSDI`、`SOSP`、`CHI`、`CCS` 或任意自定义会议）。**

[English](README.md) · [简体中文](README_CN.md) · [**数学证明 (`PROOF.md`)**](PROOF.md) · [**技术报告 (v3.0 PDF)**](docs/P_Accept_Technical_Report.pdf) · [**中文评审报告示例 (v3.0 PDF)**](examples/example_report_ICLR2025_Oral_zh.pdf)

[![Version](https://img.shields.io/badge/版本-v4.1-0f172a.svg)](pyproject.toml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-1d4ed8.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-0d9488.svg)](LICENSE)
[![Proofs](https://img.shields.io/badge/数学证明-定理%201--10-2563eb.svg)](PROOF.md)
[![Technical Report](https://img.shields.io/badge/技术报告-v3.0%20PDF-dc2626.svg)](docs/P_Accept_Technical_Report.pdf)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Codex%20%C2%B7%20Claude%20%C2%B7%20Gemini%20%C2%B7%20Cursor-15803d.svg)](#1-直接通过你的-ai-agent-使用推荐)

</div>

---

![P-Accept 核心实测效果一览](figures/hero_summary_zh.png)

> *当前激活的 `v4_1` 解耦 $V/H$ 验证器形式化保证（定理 1–10）请参阅 **[`PROOF.md`](PROOF.md)**，实测基准与置信区间请参阅 **[`RESULTS.md`](RESULTS.md)**；早期 `v1`–`v3.0` 消融与 Oracle 理论推导请参阅 **[P-Accept v3.0 技术报告 (PDF)](docs/P_Accept_Technical_Report.pdf)**。*

---

## 为什么直接让大模型打分会失效，以及 `v4_1` 如何解决

可靠地定义与量化科学创新性，是构建基于文献对比的论文录用预测器的核心瓶颈。现有方法试图通过提示词工程直接把审稿审美注入大语言模型（LLM），但端到端评估会陷入两难：仅给抽象细则时，模型表现出剧烈的随机方差、分数漂移与排序反转，系统性偏爱行文精致却缺乏实质突破的套路稿或自动生成论文（auto-slop）；一旦引入具体范例，模型又迅速退化为表层关键词与模板匹配，误杀偏离参考范式的真正原创工作。

让大模型在原始稿件空间直接给出端到端分数或结论，会把**真实科学创新性（$V$）**与**工程/行文完成度（$H$）**挤压到同一条病态、非凸的轴上。在这条崎岖轴线上，做工精良但仅解决窄小人工微问题的“安全玩具（Safe Toys）”会与实质性突破难分高下，而强硬的提示词约束又极易诱发过纠与误杀。受凸优化思想启发，**P-Accept `v4_1`** 不再在原空间强行纠正模型，而是通过结构化升维、松弛与对偶化重构评估流程：

1. **原子事实提取与高维解耦（阶段 A & B）：** P-Accept 彻底剥离模型提示词中的所有数值打分。在保留附录的篇幅均衡盲审下，**阶段 A** 仅允许模型提取无分数事实骨架（核心声明、反事实基线、认知视角与正交证据缺口）。**阶段 B** 随后通过物理隔离的独立系统提示词，将评估升维到相互分离的维度：把**条件价值（$V \mid H=1$：假设声明成立时科学增量有多大）**与**可信度（$H$：方法严谨性、实验、清晰度与致命伤抗性）**分开，在多轮随机置换下与 $K=10$ 篇同领域前一年录用论文进行纯序数对比排名，依靠单调尺度不变性自动抵消各模型自身的严苛度曲线偏置。
2. **连续松弛、对称投影与冲突仲裁（阶段 B & C）：** 为抑制离散排名噪声，系统通过创新性加权的 Plackett-Luce 模型拟合连续潜强度，并引入**离散 Hodge 分解**将全局一致的梯度排序与“石头剪刀布”式的循环矛盾（旋度能量）剥离。**阶段 C** 按层抽样同行锚点执行换位对称（`A/B` 与 `B/A`）二元裁决，利用反对称投影消除位置偏置；当检测到分歧或循环矛盾时，自动升级至彼此上下文隔离的 **检察官 → 证据约束辩护人 → 法官** 三步仲裁机制，并严格执行防误杀不变量（仅当核心声明被直接证伪且影响全局时才触发致命否决，绝不因缺少次要消融而误杀）。
3. **超模协同与对数赔率对偶凸校准（阶段 D）：** 线性加权会让高完成度（$H$）掩盖平庸的创新度（$V$）。阶段 D 改用**超模调和平均**（$u_{\text{harm}} = \frac{2 r_V r_H}{r_V + r_H}$）强制两者协同，并设计 $C^1$ 光滑的三次 Hermite **Safe-Toy 门控**，在平滑压制高 $H$ 低 $V$ 剪刀差稿件的同时对真正原创工作保持无损（$1.0$）。随后在对数赔率（Bayes 因子）对偶空间求解全局凸非负逻辑回归模型，叠加目标会议先验录用率 $\pi_v$，结合 Arbuzov 审稿噪声缩放与高斯 Probit 反卷积，稳定映射回校准录用概率、冲突感知的 90% 置信区间及离散定位档位。

![P-Accept 全自动盲审工作流](figures/workflow_overview_zh.png)

### 核心特性与工程保障

- **内置顶会预设论文目录（预设优先同领域检索）：** 内置轻量级纯元数据顶会录用论文目录（`data/presets/`，覆盖 **36 届顶会 / 55,787 篇经核验的主会录用论文**：`ICLR`、`NeurIPS`、`ICML`、`COLM`、`AAAI`、`CVPR`、`ICCV`、`ECCV`、`ACL`、`EMNLP`、`KDD`、`ISCA`、`ASPLOS`、`MICRO`、`HPCA`、`DAC`、`OSDI`、`SOSP`、`SIGMOD`、`CHI`、`CCS`、`MICCAI`）。指定目标会议与年份后，P-Accept 先在本地预设目录中通过 TF-IDF 匹配同细分领域论文（排除自匹配并保持 Poster/Spotlight/Oral 比例均衡），下载开放获取 PDF（对 IEEE/ACM 等自动执行精确标题 arXiv 检索，仅对目录外会议回退到 OpenAlex），随后锁定进入严格离线盲审。若付费会议开放 PDF 不足 10 篇，则输出最相近论文标题与 DOI 供 `--refs-dir` 手动补充，绝不拿无关论文凑数。
- **保留附录的零泄漏盲审与篇幅对齐：** 将草稿与参考论文洗牌为一致的匿名槽位（`Paper_01..Paper_N`、`doc_01..doc_N/page_m*.jpg`），按目标会议参考论文篇幅对齐文本（上限 70k 字符，并通过 `preserve_technical_appendix=True` 保留技术附录与数学证明）与脱敏图页数量，避免长稿在短篇幅会议上获得篇幅红利。
- **物理隔离通道、分层对决与持久化缓存：** 阶段 B 每轮置换复用一次前缀 KV 缓存并物理分叉 `Value`、`Credibility` 与 `Overall` 独立提示词（`src/p_accept/ranking.py`）；阶段 C 使用分层锚点抽样（`select_stratified_pairwise_anchors`）、精确有限总体分层置信区间及冲突触发的 `C1 检察官 → C2 辩护人 → C3 法官` 仲裁；参考论文档案按 SHA-256 持久化缓存（`~/.cache/p-accept/eval_cache.jsonl`），修改草稿后可快速复测。
- **高分论文自动触发第二阶段（最佳论文 + Oral / 提名论文并行对比）：** 当第一阶段达到 **Accept** 或 **Strong Accept** 时，P-Accept 自动复用相同的并行盲审流程，额外对比 **10 篇独立的顶档录用论文（AI 顶会为 3 篇官方最佳/杰出/提名奖论文 + 7 篇同领域 Oral/Spotlight；体系结构与系统顶会如 `ISCA`、`MICRO`、`ASPLOS`、`HPCA`、`OSDI`、`SOSP` 汇总本会及最相近姊妹顶会的官方最佳论文与提名论文）**，施加更强的跨年门槛惩罚，给出论文在录用论文中的**录用论文内得分（Accepted Score）**，且绝不修改第一阶段的 $P(\text{Accept})$（可用 `--oral-awards` 调整名额、`--no-oral` 跳过，或用 `--oral-refs-dir` 指定本地文件夹）。
- **代码级反偷工减料协议锁（`protocol.py`）：** 在代码中强制执行标准评测流程（`K >= 10` 篇去重同领域参考论文、`M >= 3` 轮置换、视觉审计、独立分维与双向换位对决全开），未经用户显式许可（`--allow-nonstandard-protocol`）无法降级跳过，并在每份报告首页嵌入**协议合规回执（Protocol Compliance Receipt）**。
- **底座模型分辨力门禁与 Peer 对齐度审计（`sanity.py`）：** 阶段 A 前拦截已知轻量、蒸馏及 `<30B` 小模型（`*-mini`、`*-nano`、`*-flash`、`*-haiku`、`*-lite`、`*-distill`），显式放行须提供 `--allow-weak-model "<reason>"`；阶段 B 结束后基于可用 `Award > Oral > Spotlight > Poster/Main` 层级计算一致率 $C_{\text{tier}}$、Somers' $D$ 与置换检验 $p$ 值，一致率 `<35%`（$\ge 6$ 对）阻断进入阶段 C，`<55%` 输出告警横幅，单层级池标记为 `insufficient_tiers`（`UNVERIFIED`）。
- **任意会议通用：** 内置 **19 个主流顶会配置**（`configs/venues.yaml`：`ICLR`、`NeurIPS`、`ICML`、`CVPR`、`ACL`、`ISCA`、`ASPLOS`、`MICRO`、`HPCA`、`DAC`、`ASP-DAC`、`DATE`、`ICCAD`、`OSDI`、`SOSP`、`SIGMOD`、`CHI`、`CCS`、`MICCAI`），并支持通过 `--accept-rate` 一键评估任意自定义会议或期刊。

### 实测验证摘要（`v4_1`）

- **ICLR 2023 五折交叉验证（`results/v41/v41_cv_summary.json`）：** 融合模型（$N=120$）达到 `ROC-AUC = 0.824`（`95% CI [0.743, 0.897]`），列表排序模型（$N=200$）达到 `ROC-AUC = 0.778`（`ECE = 0.042`）。
- **干净留出集 ICLR 2025（$N=60$ 双模型集成）：** 在 6 个投稿档位上严格单调递增：`Withdrawn`（`6.7%`）< `Desk-Rejected`（`20.8%`）< `Reject`（`30.4%`）< `Poster`（`33.7%`）< `Spotlight`（`38.4%`）< `Oral`（`72.5%`），`sol_1shot` 与人类评分的 Spearman $\rho = 0.494$（$p = 6.0 \times 10^{-5}$），跨模型一致性 Spearman $\rho = 0.937$，并在 Safe-Toy 压力测试中实现 `0%` 反转（`0/243`）。
- **零样本体系结构顶会迁移（`ISCA/ASPLOS/MICRO/HPCA`，`N=45`）：** 无需领域重训，以 `ROC-AUC = 0.778`（`95% CI [0.611, 0.912]`，Mann-Whitney $p = 0.00136$）区分最佳论文与普通录用论文（2026 年训练截止期后论文 $n=20$ 上为 `0.707`）。
- **8 篇盲审混合基准测试（4 篇自动生成/负样本 vs. 4 篇强正样本）：** 准确分离 `4/4` 负样本（`2 Reject`、`2 Borderline Reject`）与 `4/4` 强正样本（`2 Strong Accept`、`2 Accept`），有效拦截此前易欺骗无校准打分基线的灌水稿件。

---

## Agent 直接输出的出版级两段式 PDF 评审报告（支持中英文）

只需让你的 AI Agent 对论文 PDF 运行盲审，P-Accept 会自动生成一份**两段式 PDF 评审报告**（**第一部分：评审概览卡**并排呈现**综合定位 S 型曲线**（展示录用线以下 → 边缘竞争区 → 第二阶段高分饱和区站位，对比 **3 篇最佳/获奖 + 7 篇 Oral/Spotlight** 并内置跨年惩罚）与**六边形多维同行画像**；**第二部分：详细评审意见**，支持 `--lang zh` 中文版与 `--lang en` 英文版，同时保存 `.md` 与 `.json`）：

![P-Accept 中文两段式 PDF 评审报告预览](figures/report_pdf_preview_zh.png)

| 定位档位 | 投稿含义 |
| :--- | :--- |
| **Strong Accept（强烈推荐）** | 显著领先往年录用论文**且（第二阶段已评分时）第二阶段录用论文内得分 > 50%**，具备 Oral / Spotlight / Best Paper 竞争力（若第二阶段不可用、被禁用或运行失败，则保留第一阶段档位并在报告中标明状态） |
| **Accept（建议录用）** | 稳健高于目标会议往年平均录用门槛（若第一阶段达到强烈推荐线但第二阶段得分 ≤ 50%，亦归入此档） |
| **Borderline Accept（边缘录用）** | 处于录用分数线附近，审稿人匹配与 Rebuttal 影响较大 |
| **Borderline Reject（边缘拒稿）** | 略低于往年录用中位数，建议按诊断意见补强后再投 |
| **Reject（拒稿风险高）** | 与往年录用水平差距明显，建议进行较大规模重做 |

*查看 v3.0 生成的示例 PDF 与 Markdown 报告：**[ICLR 2025 Oral 中文 PDF（`Kinetix` — 强烈推荐，91.3% · 第二阶段得分 70%）](examples/example_report_ICLR2025_Oral_zh.pdf)** · **[英文 PDF](examples/example_report_ICLR2025_Oral.pdf)**（[MD](examples/example_report_ICLR2025_Oral.md)） · **[NeurIPS 2026 最佳论文（`Scale-Sensitive Shattering` — 强烈推荐，95.5% · 第二阶段得分 96% PDF）](examples/example_report_Scale_Sensitive_Shattering_ICLR2027.pdf)**（[MD](examples/example_report_Scale_Sensitive_Shattering_ICLR2027.md)） · **[大语言模型（`Context Language Models / CLM`，ICLR 2027 — 强烈推荐，86.9% · 第二阶段得分 56% PDF）](examples/example_report_CLM_ICLR2027.pdf)**（[MD](examples/example_report_CLM_ICLR2027.md)） · **[跨学科体系结构（`RPU` vs. ISCA — 边缘拒稿，17.7% PDF）](examples/example_report_RPU_vs_ISCA2025.pdf)**（[MD](examples/example_report_RPU_vs_ISCA2025.md)）。*

---

## 30 秒快速上手

```bash
git clone https://github.com/mikutyan4/P-Accept.git && cd P-Accept
uv venv && uv pip install -e ".[dev]" && source .venv/bin/activate
# 或使用标准 pip: python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"
```

### 1. 直接通过你的 AI Agent 使用（推荐）

一行命令将 P-Accept 安装为 Codex / Claude Code / Gemini / Antigravity / Cursor 的原生 **Agent Skill**，之后直接对话即可完成盲审并输出 PDF 报告：

```bash
p-accept install-skill --agent all
# 或直接运行脚本: ./scripts/install_skill.sh all
```

| AI 助手 | 示例提问 |
| :--- | :--- |
| **Codex CLI** | *“用 P-Accept 帮我盲审评估这篇论文投 ICLR 2027 的录用概率。”* |
| **Claude Code** | *“用 P-Accept 对 `draft.pdf` 跑一次 NeurIPS 2026 盲审对比。”* |
| **Gemini CLI / Antigravity** | *“用 P-Accept 评估 `paper.pdf` 投 ICML 2026 的定位，并给出最优先的修改项。”* |
| **Cursor** | *“按照 P-Accept 流程评估我的 CVPR 2026 手稿。”* |

### 2. 一行全自动 CLI 或交互式向导

```bash
# 交互式引导向导（无需记忆参数）
p-accept wizard

# 查看全部 36 届内置顶会预设目录（55,787 篇录用论文），或预先检索同领域参考论文：
p-accept presets
p-accept search-peers --candidate ./my_draft.pdf --venue ICLR --year 2027 --top 15

# 一行命令全自动评估（优先从预设目录匹配并下载 10 篇同领域前一年录用论文，离线盲审并输出中文 .pdf + .md + .json）：
p-accept evaluate --candidate ./my_draft.pdf --venue ICLR --year 2027 --lang zh --out ./p_accept_report.pdf

# 任意其他会议或自定义会议（只需传入历史录用率 --accept-rate）：
p-accept evaluate --candidate ./my_draft.pdf --venue CHI --year 2026 --accept-rate 0.25 --lang zh --out ./report.pdf

# 可选：对付费闭源会议指定本地参考 PDF 目录，或开启双模型集成：
p-accept evaluate --candidate ./my_draft.pdf --refs-dir ./refs_ISCA_2025 --venue ISCA --year 2026 \
  --model codex:gpt-6.2-sol --ensemble-model codex:gpt-6.2-astra --lang zh --out ./report.pdf

# 可选：使用 PROOF.md（定理 1–6）对应的独立 MonotoneBordaCalibrator 权重：
p-accept evaluate --candidate ./my_draft.pdf --venue ICLR --year 2027 \
  --weights configs/calibration_weights_rigorous_borda.json --lang zh --out ./report.pdf

# 随时将任意已有 JSON 报告重新渲染为中文或英文 PDF：
p-accept render-pdf ./report.json --lang zh --out ./report_zh.pdf
```

**推荐评估模型：** **GPT 6.3 Astra**、**GPT 6.2 Sol**、**Gemini 4 Neon**、**Gemini 4 Carbon**、**Opus 5.5**、**Fable 5.2**。已知轻量、蒸馏或 `<30B` 本地小模型（`mini`、`nano`、`flash`、`haiku`、`lite`、`distill`）会在推理前被自动拦截，用户显式放行须提供 `--allow-weak-model "<reason>"`。

默认的 **`--model auto`** 检测到 Claude Code、Gemini CLI、Antigravity 或 Cursor 会话时，优先使用宿主的隔离子代理。若宿主没有传递会话标记，可传入 `--model host` 或将 `P_ACCEPT_HOST_MODEL` 设为宿主模型名。其余情况下，自动模式依次尝试 Codex、API 密钥、Claude CLI 和 Ollama，最后回退到宿主子代理。

显式指定的 `--model`（`host:*`、`codex:*`、`openai:*`、`gemini:*`、`claude:*`、`deepseek:*` 或 `ollama:*`）优先级最高，可能消耗对应服务的额度。**Codex CLI** 评估会忽略个人配置，默认使用 `medium` 推理档位，可用 `--codex-reasoning-effort high` 等参数切换到模型支持的其他档位。

---

## 参与贡献

非常欢迎社区贡献 Bug 修复、[`configs/venues.yaml`](configs/venues.yaml) 会议配置、预设论文目录更新、评估器适配与校准基准测试。提交 Pull Request 前请先阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)，了解 **Issue 先行规范**、**Fork 本地开发流**、**盲审与版权合规要求** 及 **PR 前必跑检查清单**。

> **欢迎通过 Issue 提交正负样本：** 如果你在实践中遇到容易让自动审稿失真的典型论文（如高颜值低创新的 *Auto-Slop*、公式堆砌或表格注水负样本，或容易被误杀的纯理论、重算力单种子正样本），欢迎提交 **GitHub Issue** 分享匿名正负样本与会议归属信息，帮助我们持续完善 [`prompts/`](prompts/README.md) 基准集。

---

## 技术文档与开源协议

| 文档 | 说明 |
| :--- | :--- |
| [**`PROOF.md`**](PROOF.md) | `v4_1` 验证器数学基础与形式化保证（定理 1–10） |
| [**`RESULTS.md`**](RESULTS.md) | 全部实验基准表格、`v4_1` 交叉验证结果与 95% 置信区间 |
| **[技术报告 (v3.0 PDF)](docs/P_Accept_Technical_Report.pdf)** | 完整 16 页 `v1`–`v3.0` 技术报告：Oracle 分析、消融与三模型实验 |
| [`prompts/README.md`](prompts/README.md) | 当前激活的 `v4_1` 阶段 A/B/C 提示词套件说明 |
| [`main_idea.md`](main_idea.md) | 项目核心动机与面向 AI 自主科研验证的愿景 |
| [`DATA_SOURCES.md`](DATA_SOURCES.md) | 公开 OpenReview 与会议论文集重建指南 |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Issue 先行规范、开发流、盲审/版权规范与 PR 前检查清单 |

代码基于 **MIT 协议**开源（[`LICENSE`](LICENSE)）。本仓库绝不分发任何受版权保护的论文全文。
