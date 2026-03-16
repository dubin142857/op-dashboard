---
name: op-dashboard
description: >
  Generate a self-contained interactive HTML dashboard for a single AscendC operator result.
  Reads real data from the operator output directory and produces a 4-tab visual report.
  Modular architecture: each tab has its own SPEC.md, Claude analysis protocol, and example.
  Trigger when the user asks to "生成看板", "查看算子结果", "可视化算子", "dashboard", or wants
  a summary view of an operator's precision + performance results.
---

# op-dashboard：AscendC 算子结果汇报看板 v2

## 一句话说明

给定算子输出目录，生成自包含的可交互 HTML 看板，汇总：计算逻辑流图 + UB 内存/Tiling + 精度分析 + 性能报告。
**精品流程**中 Claude 深度阅读算子源码和数据，写出每个 panel 的分析结论，脚本负责聚合渲染。

---

## 目录结构

```
.claude/skills/op-dashboard/
├── SKILL.md                           ← 本文件
├── scripts/
│   ├── gen_dashboard.py               ← 汇总脚本：数据发现 + panel 聚合 + HTML 生成
│   ├── check_dashboard.py             ← 质量闭环检测器（43+ 项）
│   └── validate_contract.py           ← algo_flow.json 契约校验
├── panels/                            ← Panel 规范目录（按 tab 分子目录）
│   ├── algo/
│   │   ├── SPEC.md                    ← Tab 1 分析协议 + algo_flow.json 格式规范
│   │   └── example_softmax.json       ← Softmax 流图示例
│   ├── memory/
│   │   ├── SPEC.md                    ← Tab 2 Tiling 分析协议 + analysis.md 格式
│   │   └── (memory_spec.md)           ← 旧版渲染规范（仍有效，被新 SPEC 扩展）
│   ├── precision/
│   │   ├── SPEC.md                    ← Tab 3 精度分析协议 + analysis.md 格式
│   │   └── (precision_spec.md)
│   └── perf/
│       ├── SPEC.md                    ← Tab 4 性能分析协议 + analysis.md 格式
│       └── (perf_spec.md)
└── subskills/
    └── algo_flowchart.md              ← 如何阅读源码生成 algo_flow.json

output/{op_name}/                      ← 算子工作目录（运行时生成）
├── panels/                            ← Claude 写入分析结论的目录
│   ├── algo/algo_flow.json            ← Claude 生成的计算流图
│   ├── memory/
│   │   ├── data.json                  ← 脚本提取的 tiling 原始数据
│   │   └── analysis.md               ← Claude 按 SPEC 写的 tiling 分析结论
│   ├── precision/
│   │   ├── data.json                  ← 脚本提取的精度原始数据
│   │   └── analysis.md               ← Claude 写的精度诊断结论
│   └── perf/
│       ├── data.json                  ← 脚本提取的性能原始数据
│       └── analysis.md               ← Claude 写的性能瓶颈分析
└── dashboard.html                     ← 最终产物（自包含，无外部依赖）
```

---

## 核心架构原则

| 角色 | 职责 |
|------|------|
| **脚本**（gen_dashboard.py） | 机械提取数字（UB 大小、case 数据、speedup）；写 data.json；聚合 analysis.md；生成 HTML |
| **Claude**（精品流程） | 语义分析（为什么选这个 tile？误差来源是什么？性能瓶颈在哪？）；写 analysis.md |
| **SPEC.md**（每个 panel） | 定义分析协议（Claude 必须回答哪些问题）+ 输出格式（analysis.md 精确结构） |
| **check_dashboard.py** | 验收质量（43+ 项自动检测） |

---

## 快速开始（自动流程）

```bash
# 方式 1：自动发现（推荐）
python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
    --op-dir output/<op_name>/  \
    --output output/<op_name>/dashboard.html

# 方式 2：指定 Claude 生成的算子流图
python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
    --op-dir output/<op_name>/ \
    --algo-flow output/<op_name>/panels/algo/algo_flow.json \
    --output output/<op_name>/dashboard.html

# 方式 3：只提取 panel data.json（供精品流程使用）
python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
    --op-dir output/<op_name>/ \
    --extract-only
```

---

## 精品流程（Claude 深度分析，9 步）

精品流程生产"有分析、有见解"的看板，而非只有数据。

**Step 1 — 确认算子目录路径**

**Step 2 — 提取原始数据到 panels/*/data.json**
```bash
python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
    --op-dir output/<op_name>/ --extract-only
```
→ 生成 `panels/{memory,precision,perf}/data.json`

**Step 3 — 生成算法流图（Tab 1 核心）**
- 阅读 `panels/algo/SPEC.md`
- 阅读算子 kernel 源码（`op_kernel/*_custom.cpp`）
- 阅读 `panels/algo/example_softmax.json`（格式参考）
- 写入 `output/<op_name>/panels/algo/algo_flow.json`
- 校验：`python3 scripts/validate_contract.py output/<op_name>/panels/algo/algo_flow.json`

**Step 4 — Tiling 策略深度分析（Tab 2）**
- 阅读 `panels/memory/SPEC.md`（分析协议 + 输出格式）
- 阅读 `output/<op_name>/panels/memory/data.json`（提取的 tiling 常量 + UB buffer）
- 阅读 `op_host/*_custom.cpp` 和 `op_kernel/*_custom.cpp`
- 写入 `output/<op_name>/panels/memory/analysis.md`（严格遵守 SPEC 格式）

**Step 5 — 精度诊断分析（Tab 3）**
- 阅读 `panels/precision/SPEC.md`
- 阅读 `output/<op_name>/panels/precision/data.json`
- 写入 `output/<op_name>/panels/precision/analysis.md`

**Step 6 — 性能瓶颈分析（Tab 4）**
- 阅读 `panels/perf/SPEC.md`
- 阅读 `output/<op_name>/panels/perf/data.json`
- 写入 `output/<op_name>/panels/perf/analysis.md`

**Step 7 — 聚合生成 dashboard.html**
```bash
python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
    --op-dir output/<op_name>/ \
    --algo-flow output/<op_name>/panels/algo/algo_flow.json \
    --output output/<op_name>/dashboard.html
```

**Step 8 — 质量门禁**
```bash
python3 .claude/skills/op-dashboard/scripts/check_dashboard.py \
    output/<op_name>/dashboard.html --strict
```
所有 PASS → 交付。有 FAIL → 修复后重新 Step 7-8。

**Step 9 — 告知用户**
- 输出路径和文件大小
- diagnostics 摘要（FOUND/DERIVED/MISSING 统计）
- 精度 n/N PASS，平均 Speedup

---

## 数据源自动发现

`gen_dashboard.py --op-dir` 会递归扫描算子目录，自动识别：

| 数据源类型 | 发现方式 |
|-----------|---------|
| `*_op_desc.json` | 算子描述（IO 形态、属性） |
| `evaluation_result*.txt` | 评测日志（每 case 精度 + 性能） |
| `op_summary_custom_fn_*.csv` + `op_summary_reference_fn_*.csv` | 平铺 msprof CSV |
| `profiling/multi_case_report.csv` | 多 case msprof 汇总 |
| `op_host/*.cpp` | Tiling 常量（constexpr） |
| `op_kernel/*.cpp` | UB buffer 声明 + InitBuffer 大小 |
| `panels/*/analysis.md` | Claude 分析结论（自动嵌入对应 Tab） |
| `panels/<custom>/panel.html` | 自定义 panel（自动追加新 Tab） |

---

## 新增 Panel 扩展（自定义 Tab）

任何在 `output/{op}/panels/<custom_name>/` 下的子目录，若含 `analysis.md` 或 `panel.html`，
会被自动追加为新 Tab。Tab 标题取 `panel.json` 中的 `title` 字段，无则用目录名。

```
output/{op}/panels/
└── my_custom_analysis/
    ├── panel.json       # {"title": "自定义分析"}  （可选）
    └── analysis.md      # 或 panel.html
```

---

## 闭环质量检测

```bash
python3 .claude/skills/op-dashboard/scripts/check_dashboard.py \
    output/<op_name>/dashboard.html

# 严格模式（WARN 也视为 FAIL，用于交付前）
python3 ...check_dashboard.py output/<op_name>/dashboard.html --strict

# 机器可读输出
python3 ...check_dashboard.py output/<op_name>/dashboard.html --json
```

| 退出码 | 含义 |
|--------|------|
| `0` | 全部通过，可交付 |
| `1` | 有 FAIL（--strict 下有 WARN）|
| `2` | HTML 解析失败 |

---

## 注意事项

- HTML 完全自包含（无 CDN 依赖），可离线打开、发送邮件
- 自动适配亮色/暗色主题（`prefers-color-scheme`）
- 文件大小约 50–80 KB（含 analysis.md 内容后）
- UB buffer 大小为近似值（TPipe 实际分配有对齐开销）
- `report.txt` 中的 ref_time 若来自 tilelang_eval_adapter.py 则无效（见 PITFALL-060）；
  应使用 `msprof_fair_bench.py` 产出的 report.txt


# op-dashboard：AscendC 算子结果汇报看板

## 一句话说明

给定算子输出目录，生成一份自包含的可交互 HTML 看板，汇总：计算逻辑流图 + UB 内存 + 精度分析 + 性能报告。

---

## 快速开始

```bash
# 方式 1：自动发现（推荐）
python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
    --op-dir output/<op_name>/  \
    --output dashboard.html

# 方式 2：指定 Claude 生成的算子流图（元技能模式）
python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
    --op-dir output/<op_name>/ \
    --algo-flow output/<op_name>/algo_flow.json \
    --output dashboard.html
```

---

## 目录结构

```
.claude/skills/op-dashboard/
├── SKILL.md                           ← 本文件：入口与架构说明
├── scripts/
│   └── gen_dashboard.py               ← 汇总脚本：读取数据源 → 生成 HTML
├── panels/
│   ├── algo_spec.md                   ← Tab 1 设计规范 + 示例渲染函数
│   ├── memory_spec.md                 ← Tab 2 设计规范 + 示例渲染函数
│   ├── precision_spec.md              ← Tab 3 设计规范 + 示例渲染函数
│   └── perf_spec.md                   ← Tab 4 设计规范 + 示例渲染函数
├── subskills/
│   └── algo_flowchart.md              ← 如何生成 algo_flow.json（Claude 阅读源码）
└── examples/
    └── algo_flow_softmax.json         ← Softmax 算子计算流图示例
```

---

## 模块化架构（元技能设计）

看板由 **4 个独立 Tab 模块**组成，每个模块有独立的数据来源和设计规范：

| Tab | 模块 | 数据来源 | 规范文件 |
|-----|------|---------|---------|
| 1 算法图示 | algo | `algo_flow.json`（Claude生成）/ 规则回退 | `panels/algo_spec.md` |
| 2 内存 Tiling | memory | `*_custom.cpp` 自动解析 | `panels/memory_spec.md` |
| 3 精度分析 | precision | `precision_results.json` | `panels/precision_spec.md` |
| 4 性能报告 | perf | `multi_case_report.csv` / `report.txt` | `panels/perf_spec.md` |

### 关键设计原则：Tab 解耦

- 每个 Tab 的数据 schema、视觉风格、渲染规则在对应 SPEC.md 中完整定义
- `gen_dashboard.py` 是**纯汇总脚本**，不做分析，只组装数据 → HTML
- 新增 Tab 只需增加 SPEC.md + 在 gen_dashboard.py 中注册数据源

---

## 数据源说明

| 参数 | 文件 | 提取内容 |
|------|------|---------|
| `--op-desc` | `*_op_desc.json` | 算子名、类别、输入输出形状、属性 |
| `--algo-flow` | `algo_flow.json` | Claude 生成的计算流图（覆盖自动提取）|
| `--eval` | `evaluation_results.json` | 编译状态、精度结果、单 case 性能 |
| `--precision` | `precision_results.json` | 多 case 精度指标（v2 schema）|
| `--multi-csv` | `profiling/multi_case_report.csv` | 多 case msprof 硬件计时 |
| `--profiling-dir` | `profiling/` | Model_*/ModelNew_* 目录配对 |
| `--dsl` | `*_dsl.py` | 算法注释（algo_flow 回退）|
| `--kernel` | `*_custom.cpp` | UB buffer 声明、Tiling 参数 |
| `--test-cases` | `test_cases.csv` | 测试用例列表 |

所有数据源均为**可选**。缺失时对应模块显示"无数据"。

---

## 闭环质量检测（必做步骤）

生成看板后，**必须**运行检测器验收，确保保质保量：

```bash
python3 .claude/skills/op-dashboard/scripts/check_dashboard.py \
    output/<op_name>/dashboard.html

# 严格模式（WARN 也算 FAIL，用于 CI/交付前）
python3 ...check_dashboard.py output/<op_name>/dashboard.html --strict

# 机器可读输出（供脚本消费）
python3 ...check_dashboard.py output/<op_name>/dashboard.html --json
```

### 检测覆盖（42 项）

| 分组 | 检查内容 |
|------|---------|
| `[S] Structural` | 4 个 Tab 容器、7 个关键 DOM、8 个 JS 函数、无 CDN、文件大小 |
| `[D] Data` | op_name / cases / op_graph IO 字段 / ub_buffers，无 undefined 字面量 |
| `[C] Coverage` | 精度/性能/流图/Pass注释/UB buffer 覆盖率，精度全 PASS |
| `[V] Value` | Speedup ∈ [0.05, 100]、max_re 合理、UB 使用率、avg_speedup 一致性 |
| `[K] Contract` | shape_vars 格式、unit id 合法、nodes 非空、无 DataCopy、validate_contract.py |

### 退出码与判定

| 退出码 | 含义 | 处理 |
|--------|------|------|
| `0` | 全部通过 | 可交付 |
| `1` | 有 FAIL（或 --strict 下有 WARN）| 修复后重新生成 + 重新检测 |
| `2` | HTML 解析失败 | 检查 gen_dashboard.py 是否报错 |

---



### 标准流程（自动数据 + 自动流图）

**Step 1** — 确认算子目录路径

**Step 2** — 运行脚本（自动发现所有数据源）
```bash
python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
    --op-dir <路径> --output <输出>.html
```

**Step 3** — 告知用户输出路径和大小

### 精品流程（Claude 生成算子流图）

**Step 1** — 阅读算子源码和 op_desc.json

**Step 2** — 阅读 `subskills/algo_flowchart.md` 了解流图生成规则

**Step 3** — 参考 `examples/algo_flow_softmax.json` 理解格式

**Step 4** — 生成 `algo_flow.json`（写入算子目录）

**Step 5** — 运行 gen_dashboard.py 并指定 `--algo-flow`

---

## Tab 1 算法图示：通用化说明

**本 Tab 为元技能设计的核心**。规则提取仅支持 Softmax/LayerNorm/GELU 等常见算子；
对于新算子、Cube 算子、自定义融合算子，**必须由 Claude 生成 algo_flow.json**。

生成方法：参见 `subskills/algo_flowchart.md`

示例（Softmax 标准流图）：参见 `examples/algo_flow_softmax.json`

---

## 多轮进化对比

```bash
for r in 0 1 2; do
  for p in 0 1 2 3 4; do
    dir="output/<Op>_evo_*/round_${r}/parallel_${p}"
    python3 .claude/skills/op-dashboard/scripts/gen_dashboard.py \
        --op-dir $dir --output dashboard_r${r}p${p}.html
  done
done
```

---

## 注意事项

- HTML 完全自包含（无 CDN 依赖），可离线打开
- 自动适配亮色/暗色主题（`prefers-color-scheme`）
- 文件大小约 40–50 KB
- UB buffer 大小为**近似值**（TPipe 实际分配有对齐开销）
- `report.txt` 中的 ref_time 若来自 tilelang_eval_adapter.py 则无效（见 PITFALL-060）；
  应使用 `msprof_fair_bench.py` 产出的 report.txt
