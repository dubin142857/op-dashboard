# Panel: 算法图示（Tab 1）— 规范 v2

---

## 数据来源

| 优先级 | 文件 | 内容 |
|--------|------|------|
| 1（必须） | `algo_flow.json`（位于算子 panels/algo/ 或 op-dir/） | 计算流图：units + nodes + shape_vars |
| 2（辅助） | `op_kernel/*_custom.cpp` | 验证 API 名称与 Pass 注释 |
| 3（辅助） | `*_dsl.py` | header 注释（算法步骤描述） |
| 4（辅助） | `*_op_desc.json` | IO 名称、dtype、shape |

---

## 分析协议

Claude 在生成 `algo_flow.json` 之前，必须阅读算子内核源码，并回答：

1. **算子语义**：数学上在做什么？（一句话描述，如"对每行 x 做 softmax：exp(x)/sum(exp(x))"）
2. **硬件单元划分**：哪些计算在 Cube Core（AIC）完成，哪些在 Vector Core（AIV）完成？
3. **计算节点序列**：每个核内依次调用哪些 AscendC API？顺序是什么？
4. **IO 形态**：输入张量名/shape/dtype？输出张量名/shape/dtype？（支持多输入多输出）
5. **无关内容**：哪些是 DataCopy（内存搬运）不应出现在计算流图？

---

## 输出格式（algo_flow.json）

```json
{
  "op_name": "算子名",
  "description": "一句话数学描述",
  "shape_vars": ["M", "K", "N"],
  "inputs": [
    {"name": "A", "dtype": "int8", "tmpl": "{M}, {K}"},
    {"name": "B", "dtype": "int8", "tmpl": "{K}, {N}"}
  ],
  "outputs": [
    {"name": "y", "dtype": "float16", "tmpl": "{M}, {N}"}
  ],
  "units": [
    {
      "id": "cube",
      "label": "Cube Core  MAC",
      "bg": "#fffbf0",
      "accent": "#bf8700",
      "nodes": [
        {
          "api": "Matmul",
          "formula": "C[M,N] = Σₖ A[M,k] × B[k,N]",
          "in_tmpl": "{M}, {K}",
          "out_tmpl": "{M}, {N}"
        }
      ]
    },
    {
      "id": "vector",
      "label": "Vector Core  Compute",
      "bg": "#f5f0ff",
      "accent": "#8250df",
      "nodes": [
        {
          "api": "Cast",
          "formula": "x = float32(C[m,n])",
          "in_tmpl": "{M}, {N}",
          "out_tmpl": "{M}, {N}"
        }
      ]
    }
  ]
}
```

### 字段约束

| 字段 | 规则 |
|------|------|
| `id` | 只允许 `"vector"` 或 `"cube"` |
| `api` | 与内核源码 AscendC API 名称完全一致 |
| `formula` | LaTeX 风格数学公式，用 {VarName} 引用 shape 变量 |
| `in_tmpl/out_tmpl` | 使用 `{M}`, `{N}` 等 shape_vars 中的变量 |
| DataCopy/Mte2/Mte3 | **禁止出现**，计算流图仅含纯计算节点 |
| `inputs`/`outputs` | 数组，每个元素含 name/dtype/tmpl |

### Unit id 与颜色规范

| id | 标签 | bg | accent |
|----|------|----|--------|
| `vector` | Vector Core  Compute | `#f5f0ff` | `#8250df` |
| `cube` | Cube Core  MAC | `#fffbf0` | `#bf8700` |

---

## 验收规则（check_dashboard.py 可验证）

- [ ] `units` 数组非空
- [ ] 每个 `unit.id` ∈ `{"vector", "cube"}`
- [ ] 每个 `node` 含 `api / formula / in_tmpl / out_tmpl` 四个字段
- [ ] 无 `DataCopy` 节点
- [ ] `shape_vars` 为非空字符串数组
- [ ] `inputs[]` 和 `outputs[]` 数组非空（或兼容旧 `inp_name`/`out_name`）
