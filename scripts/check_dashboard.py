#!/usr/bin/env python3
"""
check_dashboard.py — op-dashboard 看板质量闭环检测器 v2

用法:
    python3 .claude/skills/op-dashboard/scripts/check_dashboard.py <dashboard.html>
    python3 ...check_dashboard.py <dashboard.html> --strict   # WARN 也视为 FAIL
    python3 ...check_dashboard.py <dashboard.html> --json     # 输出机器可读 JSON

退出码:
    0 — 全部通过（PASS）
    1 — 有 FAIL 项（或 --strict 下有 WARN 项）
    2 — 文件无法读取或 JSON 数据解析失败

检查分组:
    [S] Structural   — HTML 结构完整性（Tab、DOM、JS 函数、自包含）
    [D] Data         — JSON 数据无缺失/undefined 关键字段
    [C] Coverage     — 精度/性能/流图数据覆盖率
    [V] Value        — 数值合理性（speedup、re、UB 大小范围）
    [K] Contract     — op_graph 契约合规
    [H] Health       — diagnostics 完整性 + panel analysis 覆盖
"""

import json, re, sys
from pathlib import Path

# ─── 颜色输出 ──────────────────────────────────────────────────────────────────
_USE_COLOR = sys.stdout.isatty()
def _c(text, code): return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text
GREEN  = lambda t: _c(t, "32")
YELLOW = lambda t: _c(t, "33")
RED    = lambda t: _c(t, "31")
BOLD   = lambda t: _c(t, "1")
DIM    = lambda t: _c(t, "2")


# ─── 结果收集 ──────────────────────────────────────────────────────────────────
class Results:
    def __init__(self):
        self.items = []  # [{group, name, status, detail}]

    def add(self, group, name, ok, detail="", warn=False):
        status = "PASS" if ok else ("WARN" if warn else "FAIL")
        self.items.append({"group": group, "name": name,
                           "status": status, "detail": detail})

    def fail_count(self): return sum(1 for i in self.items if i["status"] == "FAIL")
    def warn_count(self): return sum(1 for i in self.items if i["status"] == "WARN")
    def pass_count(self): return sum(1 for i in self.items if i["status"] == "PASS")

    def print_report(self):
        last_group = None
        for item in self.items:
            g = item["group"]
            if g != last_group:
                print(f"\n  {BOLD('['+g+']')}")
                last_group = g
            st = item["status"]
            icon = GREEN("✓") if st == "PASS" else (YELLOW("△") if st == "WARN" else RED("✗"))
            line = f"    {icon}  {item['name']}"
            if item["detail"]:
                line += f"  {DIM(item['detail'])}"
            print(line)

    def to_dict(self):
        return {
            "summary": {
                "pass":  self.pass_count(),
                "warn":  self.warn_count(),
                "fail":  self.fail_count(),
                "total": len(self.items),
            },
            "items": self.items,
        }


# ─── HTML 解析工具 ─────────────────────────────────────────────────────────────
def _extract_data(html: str) -> dict:
    """从 HTML 中提取 const D = {...} 的 JSON 数据"""
    marker = "const D = "
    start = html.find(marker)
    if start == -1:
        raise ValueError("未找到 'const D = '，可能不是有效的 op-dashboard HTML")
    start += len(marker)
    depth, end = 0, start
    for i, ch in enumerate(html[start:], start):
        if ch == '{': depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    return json.loads(html[start:end])


def _has_id(html, id_):
    return f'id="{id_}"' in html or f"id='{id_}'" in html

def _has_fn(html, fn_name):
    return f"function {fn_name}(" in html or f"function {fn_name} (" in html

def _deep_get(obj, *keys, default=None):
    for k in keys:
        if not isinstance(obj, dict): return default
        obj = obj.get(k, default)
    return obj


# ─── 各组检查 ─────────────────────────────────────────────────────────────────

def check_structural(html: str, r: Results):
    g = "Structural"

    # Tab 容器
    for tab_id in ["tab-algo", "tab-mem", "tab-prec", "tab-perf"]:
        r.add(g, f"Tab 容器 #{tab_id}", _has_id(html, tab_id))

    # 关键 DOM 元素
    for dom_id in ["algo-flow", "shape-sel", "ub-bar", "prec-table",
                   "perf-cards", "perf-svg", "perf-note"]:
        r.add(g, f"DOM #{dom_id}", _has_id(html, dom_id))

    # JS 函数
    for fn in ["buildAlgo", "buildMemory", "buildPrecision", "buildPerf",
               "updateShapeVars", "renderOpGraph", "makeIONode"]:
        r.add(g, f"JS function {fn}()", _has_fn(html, fn))

    # 自包含：无外部 CDN
    cdn_domains = ["cdn.jsdelivr.net", "unpkg.com", "cdnjs.cloudflare.com",
                   "fonts.googleapis.com", "ajax.googleapis.com"]
    has_cdn = any(d in html for d in cdn_domains)
    r.add(g, "无外部 CDN 依赖", not has_cdn,
          detail=("发现外部 CDN 引用，离线无法使用" if has_cdn else ""))

    # 文件大小
    size_kb = len(html.encode("utf-8")) / 1024
    ok_size = 8 < size_kb < 800
    r.add(g, f"文件大小合理", ok_size,
          detail=f"{size_kb:.1f} KB（期望 8–800 KB）")


def check_data(html: str, D: dict, r: Results):
    g = "Data"

    # op_name
    op_name = D.get("op_name", "")
    r.add(g, "op_name 非空", bool(op_name) and op_name != "Unknown",
          detail=f"op_name='{op_name}'")

    # cases
    cases = D.get("cases", [])
    r.add(g, "cases 非空", len(cases) > 0,
          detail=f"共 {len(cases)} 个 case")

    # op_graph IO 字段
    og = D.get("op_graph", {})
    for field in ["inp_name", "out_name", "inp_tmpl", "out_tmpl"]:
        val = og.get(field, "")
        ok  = bool(val) and val != "undefined" and val != "null"
        r.add(g, f"op_graph.{field} 合法", ok,
              detail=f"='{val}'" if not ok else "")

    # shape_cases 与 cases 数量匹配
    sc_count = len(og.get("shape_cases", []))
    r.add(g, "shape_cases 数量与 cases 一致",
          sc_count == len(cases) or sc_count == 0,
          detail=f"shape_cases={sc_count}, cases={len(cases)}" if sc_count != len(cases) else "",
          warn=True)

    # 扫描 JSON 字符串中的字面量 "undefined"（关键字段路径）
    critical_paths = ["op_name", "category", "inp_name", "out_name"]
    json_str = json.dumps(D, ensure_ascii=False)
    # 检查 D 的顶层字符串值是否为 "undefined"
    for k in critical_paths:
        v = D.get(k)
        if v == "undefined" or v == "null":
            r.add(g, f"D.{k} 无 'undefined' 字面量", False, detail=f"值为 '{v}'")
        # else: 不添加（避免冗余 PASS）

    # ub_buffers
    ub = D.get("ub_buffers", [])
    r.add(g, "ub_buffers 存在", isinstance(ub, list),
          detail=f"共 {len(ub)} 个 buffer" if isinstance(ub, list) else "非数组类型")


def check_coverage(D: dict, r: Results):
    g = "Coverage"

    cases = D.get("cases", [])
    og    = D.get("op_graph", {})

    # 精度数据覆盖（任一精度指标非空即算：max_re / ae_max / match_rate / max_diff）
    def _has_prec(c):
        p = c.get("precision", {})
        return any(p.get(k) is not None
                   for k in ("max_re", "ae_max", "match_rate", "max_diff", "mean_re", "rmse"))
    prec_ok   = [c for c in cases if _has_prec(c)]
    prec_pct  = len(prec_ok) / max(len(cases), 1) * 100
    r.add(g, f"精度数据覆盖 {len(prec_ok)}/{len(cases)} cases",
          len(prec_ok) == len(cases),
          detail=f"{prec_pct:.0f}%", warn=len(prec_ok) < len(cases))

    # 性能数据覆盖
    perf_ok  = [c for c in cases if c.get("performance", {}).get("speedup") is not None]
    perf_pct = len(perf_ok) / max(len(cases), 1) * 100
    r.add(g, f"性能数据覆盖 {len(perf_ok)}/{len(cases)} cases",
          len(perf_ok) > 0,
          detail=f"{perf_pct:.0f}%（msprof multi_case_report.csv）",
          warn=len(perf_ok) == 0)

    # 流图单元
    units = og.get("units", [])
    r.add(g, f"op_graph 计算单元已提供",
          len(units) > 0,
          detail="needs_algo_flow=True，请提供 algo_flow.json" if not units else f"{len(units)} 个单元",
          warn=len(units) == 0)

    # Pass 注释
    pc = D.get("pass_comments", [])
    r.add(g, f"Pass 注释存在（{len(pc)} 条）",
          len(pc) > 0,
          detail="kernel .cpp 中未找到 // PassN 注释" if not pc else "",
          warn=len(pc) == 0)

    # UB buffer 覆盖
    ub = D.get("ub_buffers", [])
    r.add(g, f"UB buffer 已解析（{len(ub)} 个）",
          len(ub) > 0,
          detail="未从 *_custom.cpp 解析到 TQue/TBuf" if not ub else "",
          warn=len(ub) == 0)

    # PASS 率
    n_pass  = D.get("n_pass", 0)
    n_total = D.get("n_total", 1)
    all_pass = n_pass == n_total and n_total > 0
    r.add(g, f"精度全部通过 {n_pass}/{n_total} PASS",
          all_pass,
          detail=f"{n_pass}/{n_total}" if not all_pass else "",
          warn=not all_pass)


def check_values(D: dict, r: Results):
    g = "Value"

    cases      = D.get("cases", [])
    ub_used    = D.get("ub_used_kb", 0)
    ub_total   = D.get("ub_total_kb", 256)
    ub_pct     = D.get("ub_util_pct", 0)

    # Speedup 合理性 [0.05, 100]
    speedups = [c["performance"]["speedup"]
                for c in cases if c.get("performance", {}).get("speedup") is not None]
    if speedups:
        bad_sp = [s for s in speedups if not (0.05 <= s <= 100)]
        r.add(g, "Speedup 值合理 [0.05x, 100x]",
              len(bad_sp) == 0,
              detail=f"异常值: {bad_sp}" if bad_sp else f"范围 {min(speedups):.2f}x–{max(speedups):.2f}x")

    # max_re 合理性 [0, 100000]
    max_res = [c["precision"]["max_re"]
               for c in cases if c.get("precision", {}).get("max_re") is not None]
    if max_res:
        bad_re = [v for v in max_res if not (0 <= v <= 1e5)]
        r.add(g, "max_re 值合理 [0, 1e5]",
              len(bad_re) == 0,
              detail=f"异常值: {bad_re}" if bad_re else f"范围 {min(max_res):.4f}–{max(max_res):.4f}")

    # UB 使用率 [0, 100%]
    r.add(g, f"UB 使用率合理 {ub_used:.1f}/{ub_total:.0f} KB",
          0 <= ub_used <= ub_total,
          detail=f"{ub_pct:.1f}%" if 0 <= ub_used <= ub_total else f"超出范围: {ub_used}>{ub_total}")

    # avg_speedup 与单 case 一致性（若有多 case）
    avg_sp = D.get("avg_speedup")
    if avg_sp is not None and speedups:
        expected = round(sum(speedups) / len(speedups), 2)
        diff_ok  = abs(avg_sp - expected) < 0.05
        r.add(g, "avg_speedup 与 cases 一致",
              diff_ok,
              detail=f"avg={avg_sp:.2f} vs 计算={expected:.2f}" if not diff_ok else f"{avg_sp:.2f}x")


def check_contract(D: dict, html_path: Path, r: Results):
    g = "Contract"

    og = D.get("op_graph", {})

    # shape_vars 格式
    sv = og.get("shape_vars", [])
    sv_ok = isinstance(sv, list) and len(sv) > 0 and all(isinstance(v, str) for v in sv)
    r.add(g, f"shape_vars 格式合法 {sv}",
          sv_ok,
          detail="" if sv_ok else "非字符串数组或为空")

    # units schema
    units = og.get("units", [])
    for ui, unit in enumerate(units):
        uid = unit.get("id", "")
        r.add(g, f"units[{ui}].id='{uid}' 合法",
              uid in ("vector", "cube"),
              detail=f"非法 id='{uid}'" if uid not in ("vector", "cube") else "")

        nodes = unit.get("nodes", [])
        r.add(g, f"units[{ui}] nodes 非空",
              len(nodes) > 0,
              detail=f"nodes 为空" if not nodes else f"{len(nodes)} 个节点")

        for ni, node in enumerate(nodes):
            for req in ["api", "formula", "in_tmpl", "out_tmpl"]:
                if req not in node:
                    r.add(g, f"units[{ui}].nodes[{ni}].{req} 存在",
                          False, detail="字段缺失")
            # DataCopy 不应出现在计算图中
            if node.get("api") == "DataCopy":
                r.add(g, f"units[{ui}].nodes[{ni}] 非 DataCopy",
                      False, detail="计算流图不应包含 DataCopy（内存搬运节点）")

    # 查找同目录下的 algo_flow.json 并用 validate_contract.py 校验
    # Try panels/algo/algo_flow.json first, then direct algo_flow.json
    algo_flow = html_path.parent / "panels" / "algo" / "algo_flow.json"
    if not algo_flow.exists():
        algo_flow = html_path.parent / "algo_flow.json"
    if algo_flow.exists() and units:
        import subprocess
        vc = Path(__file__).parent / "validate_contract.py"
        if vc.exists():
            res = subprocess.run(
                [sys.executable, str(vc), str(algo_flow)],
                capture_output=True, text=True
            )
            r.add(g, "algo_flow.json 通过 validate_contract.py",
                  res.returncode == 0,
                  detail=res.stdout.strip().split("\n")[0])


def check_health(D: dict, html_path: Path, r: Results):
    """[H] Health — diagnostics 字段完整性 + panel analysis 覆盖"""
    g = "Health"

    # diagnostics 字段存在
    diags = D.get("diagnostics")
    r.add(g, "diagnostics 字段存在", isinstance(diags, list),
          detail=f"{len(diags)} 项" if isinstance(diags, list) else "缺失",
          warn=not isinstance(diags, list))

    # panels 字段存在
    panels = D.get("panels")
    r.add(g, "panels 字段存在", isinstance(panels, dict),
          detail=f"{len(panels)} 个 panel" if isinstance(panels, dict) else "缺失",
          warn=not isinstance(panels, dict))

    if not isinstance(panels, dict):
        return

    # 对每个 panel 检查是否有 analysis_html（精品流程产物）
    for tab in ("memory", "precision", "perf"):
        has_analysis = bool(panels.get(tab, {}).get("analysis_html"))
        r.add(g, f"panels.{tab} 含 Claude 分析（analysis.md）",
              has_analysis,
              detail="已嵌入" if has_analysis else f"缺失 — 运行精品流程 Step {'4' if tab=='memory' else '5' if tab=='precision' else '6'}",
              warn=not has_analysis)

    # algo panel — purely informational, never fail
    has_algo_analysis = bool(panels.get("algo", {}).get("analysis_html"))
    r.add(g, "panels.algo 含说明文字（可选）",
          True,  # always PASS — this is optional
          detail="已嵌入 Claude 算法说明" if has_algo_analysis else "未生成（可选，运行精品流程 Step 3 可补充）")

    # diagnostics 中无 MISSING 项（严格要求）
    if isinstance(diags, list):
        missing_items = [d for d in diags if d.get("level") == "MISSING"]
        r.add(g, f"无 MISSING 数据项",
              len(missing_items) == 0,
              detail=f"{len(missing_items)} 项缺失: {[d.get('source') for d in missing_items]}"
                     if missing_items else "全部数据源已找到",
              warn=len(missing_items) > 0)


# ─── 主入口 ───────────────────────────────────────────────────────────────────
def main():
    args    = sys.argv[1:]
    strict  = "--strict" in args
    as_json = "--json" in args
    files   = [a for a in args if not a.startswith("--")]

    if not files:
        print("用法: python3 check_dashboard.py <dashboard.html> [--strict] [--json]")
        sys.exit(0)

    html_path = Path(files[0])
    if not html_path.exists():
        print(f"错误：文件不存在 {html_path}", file=sys.stderr)
        sys.exit(2)

    html = html_path.read_text(encoding="utf-8", errors="replace")

    try:
        D = _extract_data(html)
    except Exception as e:
        print(f"错误：无法提取 JSON 数据 — {e}", file=sys.stderr)
        sys.exit(2)

    r = Results()
    check_structural(html, r)
    check_data(html, D, r)
    check_coverage(D, r)
    check_values(D, r)
    check_contract(D, html_path, r)
    check_health(D, html_path, r)

    if as_json:
        print(json.dumps(r.to_dict(), ensure_ascii=False, indent=2))
    else:
        size_kb = html_path.stat().st_size / 1024
        print(f"\n{BOLD('op-dashboard 质量检测')}  {DIM(html_path.name)}  {DIM(f'{size_kb:.1f} KB')}")
        r.print_report()

        total = len(r.items)
        fp    = r.fail_count()
        wp    = r.warn_count()
        pp    = r.pass_count()

        print(f"\n  {'─'*52}")
        summary = f"  总计 {total} 项：{GREEN(str(pp)+' PASS')}  {YELLOW(str(wp)+' WARN')}  {RED(str(fp)+' FAIL')}"
        print(summary)

        if fp == 0 and wp == 0:
            print(f"  {GREEN('✓ 看板质量优秀，可交付。')}")
        elif fp == 0:
            print(f"  {YELLOW('△ 看板基本可用，存在警告项，建议修复后交付。')}")
        else:
            print(f"  {RED('✗ 存在失败项，看板不完整，请修复后重新生成。')}")
        print()

    fail = r.fail_count() > 0 or (strict and r.warn_count() > 0)
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
