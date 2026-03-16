## op_dashboard 技能升级计划书 v2.0

---

### 一、当前架构的本质问题

```
现状：gen_dashboard.py = 发现 + 解析 + 分析 + 渲染（全耦合）
                                              ↑
                            Claude 被当成"文件生成器"而不是"分析师"

目标：gen_dashboard.py = 发现 + 数据提取 + 聚合 + 渲染（纯机械）
      Claude            = 读 SPEC.md + 读数据 → 写分析结论（纯语义）
```

**核心分工原则**：脚本做机器能做的事（解析数字、格式化、渲染 HTML），Claude 做机器做不好的事（理解为什么这么设计 tiling、这个精度误差是否正常）。

---

### 二、新目录结构

```
.claude/skills/op-dashboard/
├── SKILL.md                          ← 升级：精品流程覆盖全部 panels
├── scripts/
│   ├── gen_dashboard.py              ← 升级：聚合引擎 + P0/P1 修复
│   ├── check_dashboard.py            ← 升级：新增 diagnostics 检查
│   └── validate_contract.py
├── panels/                           ← 技能级 SPEC 目录（只含规范，不含数据）
│   ├── algo/
│   │   ├── SPEC.md                   ← Claude 如何生成计算流图 + 格式约定
│   │   └── example_softmax.json      ← 示例（原 examples/ 迁入）
│   ├── memory/
│   │   ├── SPEC.md                   ← Claude 如何分析 tiling + 输出格式
│   │   └── example_softmax.md        ← tiling 分析示例文本
│   ├── precision/
│   │   ├── SPEC.md                   ← Claude 如何分析精度 + 输出格式
│   │   └── example_softmax.md
│   └── perf/
│       ├── SPEC.md                   ← Claude 如何分析性能 + 输出格式
│       └── example_softmax.md
└── subskills/
    └── algo_flowchart.md             ← 保留（被 panels/algo/SPEC.md 引用）

output/{op_name}/                     ← 算子工作目录（运行时生成）
├── panels/                           ← 算子级 panel 产物目录（Claude 写入此处）
│   ├── algo/
│   │   ├── data.json                 ← 脚本提取的结构化原始数据
│   │   └── algo_flow.json            ← Claude 按 SPEC 生成的流图
│   ├── memory/
│   │   ├── data.json                 ← 脚本提取：tiling 常量、UB buffer 原始数据
│   │   └── analysis.md               ← Claude 按 SPEC 写的 tiling 分析结论
│   ├── precision/
│   │   ├── data.json                 ← 脚本提取：每 case 精度指标
│   │   └── analysis.md               ← Claude 写的精度诊断结论
│   └── perf/
│       ├── data.json                 ← 脚本提取：每 case 性能数据
│       └── analysis.md               ← Claude 写的性能瓶颈分析
└── dashboard.html                    ← 最终产物
```

---

### 三、Panel 规范体系（SPEC.md 统一格式）

每个 `panels/{tab}/SPEC.md` 必须包含以下四节：

```markdown
## 数据来源
[Claude 应读哪些文件，路径模式，优先级]

## 分析协议
[Claude 必须分析哪些问题，逐条问题清单]

## 输出格式
[analysis.md 的精确 markdown 结构，有字段约束]

## 验收规则
[check_dashboard.py 用来验证的机器可检查条件]
```

下面是各 panel 的规范核心：

#### `panels/memory/SPEC.md` — Tiling 策略分析

**分析协议（Claude 必须回答）：**
1. 每个 tile 维度是多少？为什么选这个尺寸？（对齐约束？L1 容量？）
2. 尾块存在吗？内核用了哪种策略处理（pad/条件分支/独立 kernel）？
3. 双缓冲几级？流水线 AIC↔AIV 如何重叠？
4. UB 中每个 buffer 的作用是什么？生命周期如何？
5. 各 case 的负载均衡情况如何？最差情况是哪个 case，原因？

**输出格式（analysis.md）：**
```markdown
## Tiling 策略分析

### 切分方案
...（2-4句，说清楚 M/K/N 的切法和理由）

### 尾块处理
...（有/无尾块，如何处理）

### 流水线设计
...（双缓冲级数，AIC/AIV 重叠方式）

### UB 空间利用
| Buffer | 用途 | 大小 | 生命周期 |
...

### 负载均衡诊断
...（最优/最差 case，建议）
```

#### `panels/precision/SPEC.md` — 精度分析

**分析协议：**
1. 整体精度结论：PASS/FAIL，误差量级是否符合预期？
2. 对于每种误差类型（max_diff、match_rate），给出数值含义解释
3. 哪些 case 误差最大？有规律性吗（大 shape、特定 dtype？）
4. 误差来源推断：fp32→fp16 截断？int8 量化误差？accumulation 误差？
5. 与理论精度上界对比（如 fp16 机器精度 ~1e-3）

**输出格式：**
```markdown
## 精度分析

### 总体结论
[PASS/FAIL] — 全 N 个 case 通过，最大误差 X（理论上界 Y）

### 误差分布
...

### 风险 case
...

### 误差来源推断
...
```

#### `panels/perf/SPEC.md` — 性能分析

**分析协议：**
1. 与参考实现相比，speedup 的数值含义（当前参考是什么？MemSet？PyTorch？）
2. 小/中/大 shape 的性能规律？是否存在 overhead 占主导的拐点？
3. 当前瓶颈推断：memory-bound？compute-bound？launch overhead？
4. 针对当前 speedup 水平，给出 1-3 条可操作的优化建议

**输出格式：**
```markdown
## 性能分析

### 基准说明
参考实现为：[MemSet/PyTorch/其他]，含义：...

### 性能规律
...（小/中/大 shape 分别说）

### 瓶颈推断
...

### 优化建议
1. ...
2. ...
```

---

### 四、gen_dashboard.py 升级设计

#### 4.1 Panel 聚合逻辑

```python
def discover_panels(op_dir: Path) -> dict[str, dict]:
    """扫描 output/{op}/panels/ 下所有子文件夹，返回 panel 描述"""
    panels = {}
    panel_dir = op_dir / "panels"
    if not panel_dir.exists():
        return panels
    for sub in sorted(panel_dir.iterdir()):
        if not sub.is_dir(): continue
        panel = {"id": sub.name, "path": sub}
        if (sub / "analysis.md").exists():
            panel["analysis_md"] = sub / "analysis.md"
        if (sub / "algo_flow.json").exists():
            panel["algo_flow"] = sub / "algo_flow.json"
        if (sub / "panel.html").exists():
            panel["raw_html"] = sub / "panel.html"   # ← 完全自定义 panel 的 fallback
        if (sub / "data.json").exists():
            panel["data_json"] = sub / "data.json"
        panels[sub.name] = panel
    return panels
```

**4 种嵌入方式（优先级）：**

| Panel 内容 | 嵌入方式 |
|-----------|---------|
| `algo_flow.json` | 已有 renderOpGraph() 逻辑 |
| `analysis.md` | Python markdown→HTML 转换，嵌入对应 Tab 的顶部 |
| `panel.html` | 直接 innerHTML 嵌入，用于完全自定义的新 panel |
| 均无 | Data Health 显示 MISSING + 建议命令 |

**新 Tab 自动发现：**
若 `output/{op}/panels/` 下出现非 `algo/memory/precision/perf` 的子文件夹，且有 `panel.html` 或 `analysis.md`，自动追加为新 Tab（Tab 名取 `panel.json` 中的 `title` 字段，无则用文件夹名）。

#### 4.2 P0/P1 修复清单

```python
# P0-1: diagnostics[] 结构（贯穿全流程）
diagnostics = []  # [{tab, level, message, hint, source}]

# P0-2: CSV 解析改用标准库
import csv
with open(path, newline='') as f:
    reader = csv.DictReader(f)
    ...

# P0-3: msprof 过滤策略：按算子名而非硬编码时长
def _is_l2_flush(row, op_name):
    kernel = row.get('Op Name', row.get('Name', ''))
    return op_name.lower() not in kernel.lower() and \
           float(row.get('Duration(us)', 0)) > 200

# P0-4: profiling 配对改为键值匹配，未配对写入 diagnostics
def pair_msprof_csvs(custom_csvs, ref_csvs):
    custom_map = {extract_case_id(f): f for f in custom_csvs}
    ref_map    = {extract_case_id(f): f for f in ref_csvs}
    paired, unpaired = [], []
    for cid, cf in custom_map.items():
        if cid in ref_map: paired.append((cid, cf, ref_map[cid]))
        else: unpaired.append(('custom_only', cid, cf))
    for cid, rf in ref_map.items():
        if cid not in custom_map: unpaired.append(('ref_only', cid, rf))
    return paired, unpaired

# P1-1: shape 变量名从 op_desc 动态提取
def extract_shape_vars(op_desc):
    inputs = op_desc.get('inputs', [])
    if not inputs: return ['M', 'N', 'K']  # 通用 fallback
    var_names = []
    for i, inp in enumerate(inputs):
        shape = inp.get('shape', [])
        for j, dim in enumerate(shape):
            if isinstance(dim, str): var_names.append(dim)
            else: var_names.append(f'I{i}_D{j}')
    return list(dict.fromkeys(var_names))  # 去重保序

# P1-2: 多输入输出
io_inputs  = op_desc.get('inputs', [])   # [{name, dtype, shape}]
io_outputs = op_desc.get('outputs', [])  # [{name, dtype, shape}]
```

#### 4.3 Data Health UI

每个 Tab 顶部渲染折叠式诊断面板：

```
[▶ Data Health]   ✓ 3 FOUND   △ 1 DERIVED   ✗ 0 MISSING
```

展开后：
```
✓ FOUND     evaluation_result.txt — 10 cases, msprof timing
✓ FOUND     op_host/quant_matmul_custom.cpp — tiling consts extracted
△ DERIVED   analysis.md — 未找到，请运行精品流程生成
            > python3 ... memory/SPEC.md 引导 Claude 分析
✗ MISSING   precision_results.json — 无精度原始数据
            > 运行 ascendc_evaluation 后重新生成看板
```

---

### 五、SKILL.md 精品流程升级

精品流程从 5 步升级为完整 9 步，每步对应一个 panel：

```
Step 1  确认算子目录路径

Step 2  运行脚本（提取原始数据到 panels/*/data.json）
        python3 gen_dashboard.py --op-dir <路径> --extract-only

Step 3  阅读 panels/algo/SPEC.md → 生成 panels/algo/algo_flow.json
        （Claude 读源码 → 写流图）

Step 4  阅读 panels/memory/SPEC.md + panels/memory/data.json
        → 写 panels/memory/analysis.md
        （Claude 分析 tiling 策略）

Step 5  阅读 panels/precision/SPEC.md + panels/precision/data.json
        → 写 panels/precision/analysis.md
        （Claude 诊断精度误差）

Step 6  阅读 panels/perf/SPEC.md + panels/perf/data.json
        → 写 panels/perf/analysis.md
        （Claude 分析性能瓶颈）

Step 7  聚合生成 dashboard.html
        python3 gen_dashboard.py --op-dir <路径> --output dashboard.html

Step 8  质量门禁
        python3 check_dashboard.py dashboard.html --strict

Step 9  告知用户路径、大小、diagnostics 摘要
```

**快速流程**（自动数据、无 Claude 分析）：Step 1 + Step 7 + Step 8，等同于当前行为。

---

### 六、向后兼容策略

| 场景 | 处理方式 |
|------|---------|
| 无 `panels/` 目录 | 完全回退到当前自动解析行为，不报错 |
| 只有 `algo_flow.json`（老风格）| 自动复制到 `panels/algo/algo_flow.json` |
| `panels/` 有文件夹但无 `analysis.md` | Tab 正常渲染自动数据，顶部显示 DERIVED 提示 |
| 出现未知 panel 文件夹 | 自动追加新 Tab，渲染 analysis.md 或 panel.html |
| 只用快速流程（不走精品流程）| 等价于当前行为，看板质量与现在相同 |

---

### 七、实施顺序

```
阶段 A（基础设施，不破坏现有功能）：✅ 已完成
  A1. 新建 panels/{algo,memory,precision,perf}/ 子文件夹
  A2. 写 4 个 SPEC.md（含分析协议 + 输出格式 + 验收规则）
  A3. gen_dashboard.py 增加 discover_panels() + analysis.md 嵌入逻辑
  A4. 升级 SKILL.md 精品流程为 9 步

阶段 B（P0 健壮性修复）：✅ 已完成（与阶段A合并实施）
  B1. diagnostics[] + Data Health UI
  B2. CSV 改 csv 标准库
  B3. msprof 过滤改算子名策略（20× median 动态阈值）
  B4. profiling 配对改键值匹配，未配对写入 diagnostics

阶段 C（P1 功能增强）：✅ 已完成（与阶段A合并实施）
  C1. shape 变量名动态提取（从 op_desc 读取）
  C2. Tab1 多输入多输出渲染（makeIORow + inputs[]/outputs[] 数组）
  C3. --extract-only 模式（只写 data.json，不生成 HTML）
  C4. 新 panel fallback（panel.html 自动追加 Tab）

阶段 D（quality gate 升级）：✅ 已完成
  D1. check_dashboard.py 增加 [H] Health 组检查（diagnostics 完整性 + panel 覆盖）
  D2. （待做）写一份 panels/memory/example_quantmatmul.md 作为高质量示例
```

---

### 八、一句话核心原则

> 脚本提取数字，Claude 解释意义，SPEC.md 定义标准，check_dashboard.py 验收质量。

---

### 九、当前完成状态（2026-03-11）

**验收结果**：`output/QuantMatmul/dashboard.html`
```
总计 50 项：47 PASS  3 WARN  0 FAIL
△ 看板基本可用，3 个 WARN 为预期（精品流程 Step 4-6 未运行）
```

**待做**：
- D2: 写 QuantMatmul 精品流程示例（memory/precision/perf analysis.md 各一份）
- 验证精品流程端到端（Step 2→9 完整走一遍）
