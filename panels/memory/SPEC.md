# Panel: 内存 & Tiling（Tab 2）— 规范 v2

---

## 数据来源

| 文件 | 提取内容 |
|------|---------|
| `op_host/*_custom.cpp` | constexpr tile 常量（L1_M/L1_N/L1_K/EPILOGUE_TILE_M/WORKSPACE_STAGES 等） |
| `op_kernel/*_custom.cpp` | TQue/TBuf 声明 + pipe.InitBuffer() 大小表达式 + Pass 注释 |
| `panels/memory/data.json` | 脚本提取的机器可读原始数据（Claude 读此文件做分析） |

### data.json 结构（脚本生成，Claude 读取）

```json
{
  "tiling_consts": {
    "L1_M": 128, "L1_N": 256, "L1_K": 512,
    "EPILOGUE_TILE_M": 32, "WORKSPACE_STAGES": 2
  },
  "ub_buffers": [
    {"name": "tmpBufFloat", "kind": "TBuf", "position": "VECCALC",
     "multiplier": 1, "size_kb": 32.0}
  ],
  "ub_used_kb": 34.0,
  "ub_total_kb": 256.0,
  "tiling_analysis": [
    {"case_name": "small_basic", "M": 32, "K": 64, "N": 48,
     "total_tiles": 1, "has_tail": true, "balance_pct": 3}
  ]
}
```

---

## 分析协议

Claude 读取 `data.json` + 内核源码后，**必须回答以下六个问题**：

1. **切分方案**：M/K/N 各维度如何切分？选择当前 tile 尺寸（L1_M×L1_N×L1_K）的约束原因是什么？（L0 容量限制？对齐要求？AIC 核数整除？）

2. **K 方向循环**：K 维度是否分块？若分块，外层 K-loop 与内层 Matmul 如何配合？

3. **尾块处理**：数据中有哪些 case 存在尾块（M/N/K 不整除 tile size）？内核采用了哪种策略处理？（条件分支/pad 补零/独立尾块路径？）

4. **流水线设计**：双缓冲有几级（WORKSPACE_STAGES）？AIC（Cube）与 AIV（Vector）的流水线 overlap 机制是什么？哪些同步原语保证正确性？

5. **UB 空间利用**：每个 buffer 的具体用途是什么？它的生命周期（何时 alloc/free）？UB 使用率是否合理？

6. **负载均衡**：哪些 case 负载均衡最差？原因是什么？有没有改进建议（比如调整 tile 尺寸使 total_tiles 整除 AIC 核数）？

---

## 输出格式（analysis.md）

Claude 写入 `output/{op_name}/panels/memory/analysis.md`，**必须严格遵守以下结构**：

```markdown
## Tiling 策略分析

### 切分方案
（2-4 句。说明 M/K/N 的切法和选择这个尺寸的理由，例如约束来源。）

### K 方向循环
（有无 K 分块；若有，说明循环结构。）

### 尾块处理
（有哪些 case 含尾块；内核采用了什么策略处理非对齐边界。）

### 流水线设计
（双缓冲级数；AIC↔AIV overlap 原理；关键同步点。）

### UB 空间利用

| Buffer | 用途 | 大小 | 生命周期 |
|--------|------|------|---------|
| bufName | 具体功能描述 | X KB | Init → GetTensor → Free |

UB 利用率：X/256 KB = Y%（评价：偏低/合理/较高）

### 负载均衡诊断
（列出最差均衡 case；分析原因；给出建议。）
```

---

## 验收规则

- [ ] `analysis.md` 包含全部 6 个 `###` 小节
- [ ] UB 表格至少包含 1 行 buffer 数据（从 data.json 读取）
- [ ] 尾块小节中提到了 data.json 中 `has_tail=true` 的 case 名称
- [ ] 均衡诊断小节中提到了 `balance_pct` 最低的 case
- [ ] 不包含性能数字（μs/ms/speedup）和精度指标
