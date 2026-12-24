# V3 A3 正式版前端 JSON 交付

本次把 V3 的数据层从 110 条试算候选升级为 A3 冻结的两套正式主榜，并继续按 V4/V5 的方式导出为 Vite 可直接 `fetch` 的静态文件。导出只做字段映射、符号变换和类型转换，不重算分析、不补词、不改写 A3 源表，也不改前端组件。

| 口径 | 前端文件 | 来源表 | 记录数 | A3 `wlo_main=true` |
|---|---|---|---:|---:|
| 自然构成 `overall_dev_natural` | [term_comparison_natural.json](../../src/frontend/public/data/term_comparison_natural.json) | `reports/A3/E3_稳定性/E3_自助法_主榜.csv` | 8,433 | 8,433（C 4,378 / L 4,055） |
| 来源平衡 R3 `R3_source_balanced_common_sources` | [term_comparison_r3.json](../../src/frontend/public/data/term_comparison_r3.json) | `reports/A3/E5_正式分析与交付/E5_源平衡_bootstrap_主榜.csv` | 1,478 | 1,478（C 999 / L 479） |

两份文件由 [export_targeted_frontend_data.py](../../scripts/export_targeted_frontend_data.py) 的 `build_term_comparison_natural()` / `build_term_comparison_r3()` 生成：

```powershell
python -X utf8 scripts/export_targeted_frontend_data.py
```

该命令同时重新生成原有 V4/V5 两份文件；实测 V4/V5 输出与提交前一致。旧试算版 `term_comparison.json` / `term_comparison_meta.json` 未改写。新的 V3 数据读取端应改用上面两份带 `{meta, records}` 的文件，不能继续把试算版当正式结果。

## 顶层结构

```json
{
  "meta": {
    "scope": "overall_dev_natural",
    "weighted": false,
    "staticPopulation": true,
    "orientation": { "positive": "liberal", "negative": "conservative" }
  },
  "records": [
    {
      "term": "donation",
      "wloMain": true,
      "qBh": 0.0,
      "zScore": 49.6169968,
      "delta": 1.80023378,
      "ciLow": 1.72457671,
      "ciHigh": 1.86893678,
      "direction": "liberal",
      "weighted": false,
      "conservative": { "count": 4289, "docCount": 2743, "rate": 0.0138087615 },
      "liberal": { "count": 3593, "docCount": 1445, "rate": 0.0673000792 }
    }
  ]
}
```

R3 的记录结构相同，仅 `weighted` 为 `true`，数值改用加权字段。`meta.sourceSha256` 是实际读取源表的 SHA-256；`meta.fieldMap` 记录每个前端字段到 A3 原列的对应关系。

## 方向：统一为上正下负的前端口径

A3 的 `delta = logit_C − logit_L`、`z_boot` 都是 **C 为正**；V3 现有类型约定 `zScore > 0` 为自由派。本次导出已统一成前端方向，未保留 C 为正的符号：

| 前端字段 | 导出规则 | 方向 |
|---|---|---|
| `zScore` | `−z_boot` | 正=liberal（自由派），负=conservative（保守派） |
| `delta` | `−delta` | 同上 |
| `ciLow` | `−delta_ci_high` | 取反后的区间下界 |
| `ciHigh` | `−delta_ci_low` | 取反后的区间上界 |
| `qBh` | `q_boot_BH` | BH 校正后的双侧自助法 q 值，保持不变 |
| `wloMain` | `wlo_main` | `qBh < 0.05` 且 95% delta CI 不含 0；主榜行全为 `true` |
| `direction` | `side=C → conservative`；`side=L → liberal` | 与取反后的 `zScore`、`delta` 同向 |

示例：自然榜首位 `donation` 的 A3 原值为 `side=L, delta=-1.80023378, z_boot=-49.6169968`，导出为 `delta=1.80023378, zScore=49.6169968`，即更偏自由派。R3 首位 `gala` 的 A3 原值为 `side=C, delta=2.62615814, z_boot=25.685339`，导出为 `delta=-2.62615814, zScore=-25.685339`，即更偏保守派。CI 的上下界同时交换，满足 `ciLow ≤ delta ≤ ciHigh`。

## 两组计数、文档数与出现率

每条记录的 `conservative`（C，保守派）和 `liberal`（L，自由派）子对象结构一致：`count`、`docCount`、`rate`。

| 字段 | 自然构成（`weighted=false`） | 来源平衡 R3（`weighted=true`） |
|---|---|---|
| `count` | `y_C` / `y_L`：原始 token 出现次数，非负整数 | `y_C_weighted` / `y_L_weighted`：固定来源标准化权重下的加权 token 次数，可为小数，**不是原始次数** |
| `docCount` | `n_C` / `n_L`：至少出现该词一次的正文数，非负整数 | `n_C_weighted_presence` / `n_L_weighted_presence`：加权正文出现数，可为小数，**不是原始正文数** |
| `rate` | `prev_C` / `prev_L`：去重正文出现率，0–1 小数 | `prev_C` / `prev_L`：加权正文出现率，0–1 小数 |

自然口径的固定文档分母为 C 198,642、L 21,471（`meta.denominators.*.docTotal`）。R3 是权重和分母：C 88,060、L 15,146，同样写入 `meta.denominators`，并带 `weighted: true`。导出校验逐条核对 `rate ≈ docCount / docTotal`；源表 `prev_*` 约保留 10 位有效数字，因此只能用浮点容差比较，不能把舍入末位当口径差异。

R3 是仅保留 96 个共同来源、把两组重加权到平均来源分布的敏感性估计；表里的加权量不是原始频次，也不能把 R3 的 1,478 行与自然口径的 8,433 行拼成一个榜单。R3 有效样本量更低、区间通常更宽，且本身不是因果调整或“真实立场”的修正值。

## 区间、显著性与静态总体

- `ciLow` / `ciHigh` 是 95% 正文指纹簇 percentile bootstrap 区间（自然口径 500 次、seed 20261221；R3 500 次、seed 20261224），不含模型/分词器误差，也不宣称是同时置信带。R3 重抽时携带固定来源权重，不估计权重本身的不确定性。
- `qBh` 是各自合格词族内 BH 校正的 q 值：自然口径在 21,411 个合格词上校正，R3 在 16,871 个上校正。主榜全部通过 `wloMain`，但原表把部分极小 q 下溢记成 `0`，前端应保留并标明 `<最小可表示值` 或直接显示为源表值，不能据此声称真实概率恰为 0。
- 两份文件都是**静态总体**：日期、主题、关键词等全局筛选不会使总体 CI、q 或 `wloMain` 重算；未预计算的交集只能显示“未预计算/样本不足”。不能把总体显著词直接当成筛选后子样本的显著结果。

## 校验

新增 [test_v3_frontend_export.py](../../tests/test_v3_frontend_export.py)，逐条对回两张源 CSV：主榜行数/唯一词、字段类型、未加权整体分母、R3 加权字段映射、每条 `delta/zScore/CI` 取反和交换、`qBh/wloMain` 保持、`rate` 与 `docCount/docTotal` 一致，以及重新生成结果与落盘 JSON 完全一致。运行：

```powershell
python -X utf8 -m unittest tests.test_v3_frontend_export -v
```

本次结果：6/6 通过。
