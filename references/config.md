# 配置与选面规则（fea-sim-workflow）

## config.json 完整字段

```jsonc
{
  "project": "方案A 上下叠置竖销 · 横向载荷",        // 必填：页面标题
  "model": "C:/path/to/model.step",                   // 必填：CAD 路径（绝对路径或相对 config 目录）
  "outdir": "run",                                    // 可选：输出目录（相对 config 目录）；缺省 <config文件名>_run
  "short": "Scheme A",                                // 可选：图片里的 ASCII 短名（缺省自动清洗 project）
  "material": {"name": "PLA", "E_GPa": 3.5, "nu": 0.35, "rho_kgm3": 1240},
  "mesh": {"element_size_mm": 2.0},
  "contact": {"mode": "bonded", "friction": 0.2},     // mode: bonded | frictionless | nosep | frictional | asis
  "weak_springs": "off",                              // "on" | "off"（默认 off）
  "outputs": ["total_deformation", "equivalent_stress", "maximum_principal_stress"],
  "constraints": [
    {"label": "rodA 端面（长轴 min 端）固定",
     "select": {"type": "end", "part": "rodA", "axis": "auto", "side": "min"}}
  ],
  "loads": [
    {"label": "rodB 端面 横向 -Z 100 N", "vector_n": [0, 0, -100],
     "select": {"type": "end", "part": "rodB", "axis": "auto", "side": "max"}}
  ],
  "question": "用户原话/工况描述（显示在前处理页「任务与假设」）"
}
```

- `material` 省略则用默认 PLA（E=3.5 GPa, ν=0.35, ρ=1240 kg/m³）。
- `mesh.element_size_mm` 缺省 2.0；全局尺寸，单元类型由 Mechanical 自动选择（六面体优先，退化为四面体）。
- `contact.mode` 缺省 `bonded`；`frictionless` = 无分离、可滑移；`nosep` = 无分离；`frictional` 需 `friction`；`asis` 不改。作用于所有 ContactRegion。
- `loads[].vector_n` 是**全局坐标系分量**（N），3 个数；也可写 `vector`。脚本设为 `DefineBy=Components`。
- `outputs` 允许值：`total_deformation`（→ 总变形）、`equivalent_stress`（→ 等效应力）、
  `maximum_principal_stress`（→ 最大主应力，页面里显示 max 与 min）、`normal_stress`、`shear_stress`、
  `total_deformation_x`。后处理页面固定只画前 3 个（disp / vm / p1）。
- 改了 `config.json` 之后必须重新 `prep`（`state.json.config_hash` 不匹配时 `run` 返回 2 并提示）。
- 输出目录里已经存在的结果（`fields/result.rst`、`peaks.json`）会被 `run` 覆盖（`--force` 或正常流程）。

## 选面规则 select

所有规则返回 Mechanical 的 **face id 列表**；geometry 面信息来自导入时读出的零件表面
（`id / type / area / c 质心 / r 半径(圆柱) / n 法向`）。规则在 `scripts/fea_select.py`。

| 规则 | 例子 | 说明 |
|---|---|---|
| `end` | `{"type":"end","part":"rodA","axis":"auto","side":"min"}` | 零件的**一个端面**：只在该零件的 `Plane` 面里取质心投影沿 axis 最小/最大那 1 个。`axis` `"auto"`=取该零件面质心包围盒的最长轴；也可 0/1/2。`side`: `min`/`max`。常用于「杆的一端端面」。|
| `largest` | `{"type":"largest","part":"rodA","surface":"Plane","n":1}` | 面积最大的 n 个面。|
| `smallest` | `{"type":"smallest","part":"rodA","surface":"Plane","n":2}` | 面积最小的 n 个面。|
| `near` | `{"type":"near","part":"rodA","point":[70,0,10],"n":1,"surface":"Plane"}` | 质心距给定点最近的 n 个面。|
| `box` | `{"type":"box","part":"rodA","min":[-80,-20,-5],"max":[-60,20,25],"surface":"Plane"}` | 质心落在盒子里的**全部**面（若给 `n` 则按面积取前 n）。|
| `ids` | `{"type":"ids","part":"rodA","ids":[50,84]}` | 直接指定该零件的 Mechanical face id（geom.json 里有）。|
| `all` | `{"type":"all","part":"rodA"}` | 该零件的所有面（当心误选）。|

- **每条规则都必须带 `part`**；`surface` 可省（默认 `any`），可选 `Plane` / `Cylinder` / `Cone` / `Sphere` / `Torus` / `BSpline` / `Other`（大小写不敏感）。
- `largest` / `smallest` / `near` 的 `n` 缺省 1；`box` 缺省返回盒内全部面。
- 规则解析结果（face ids、规则描述、面积、质心）会写入 `state.json.selection` 并显示在前处理审查页的边界条件表里。
- 零件/面清单在 `outdir\geom.json`；不确定时跑 `fea.py survey <model.step> --out <outdir>`（**参数是模型路径**，会打印零件名、面 id、类型、面积、质心并写 geom.json）。

## 流程命令速查

```powershell
& $py $fea prep   task\config.json          # 导入→材料/网格/接触/约束/载荷→回读校验→front_review.html（不求解）
& $py $fea run    task\config.json          # 求解→下载 rst→提场→peaks.json→3 张云图→post_review.html
& $py $fea page   task\config.json          # 用已有 state/geom 只重建 front_review.html
& $py $fea page   task\config.json --post   # 用已有 fields/peaks 只重建 post_review.html
& $py $fea survey <model.step> --out <outdir>   # 只导入并列出零件/面（参数是模型路径，不是 config；--out 写 geom.json 的目录）
& $py $fea prep   task\config.json --fresh  # 强制重新导入（重写 geom.json）
```

退出码：0 成功；prep 失败/步骤 FAIL 返回 1；run 时 state 不存在或 config_hash 不匹配返回 2。

## 输出文件

```
<outdir>/
  front_review.html     前处理审查页（自包含：CSS + base64 图片）
  post_review.html      后处理结果页（自包含）
  geom.json             零件/面清单（survey 产物，prep 时缺失会自动生成）
  state.json            阶段、hash、选择结果、回读 steps、结果摘要 res
  prep.out.txt / run.out.txt   Mechanical 脚本原始输出（含 RES@行）
  survey.out.txt        survey 的原始输出
  peaks.json            峰值/热点/表面分位
  fields/result.rst     ANSYS 结果文件（~18 MB；删除不影响已有页面）
  fields/result.npz     提取后的表面场（pts/faces/U/uv/vm/p1/p3）
  img/front_iso.png front_iso2.png post_disp.png post_vm.png post_p1.png
```

## 常见调整

- **换方向 / 换大小**：改 `loads[].vector_n`，重新 prep → 确认 → run。
- **换材料/网格**：改 `material` / `mesh.element_size_mm`。
- **加第二个载荷**：`loads` 数组里加一项（可指向不同面）。
- **多工况**：复制 config 为 `config_caseB.json`，改 `loads` 与 `project` / `outdir`，各自走流程。
- **只重出页面**（不动 Mechanical）：`fea.py page ... [--post]`。
- **前后处理页版式**：都在 `scripts/fea_report.py`（`_page` / `build_front` / `build_post` / `render_contour` / `render_front_view`）。
