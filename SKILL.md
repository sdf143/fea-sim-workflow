---
name: fea-sim-workflow
description: ANSYS Mechanical 静力结构仿真的完整两阶段工作流——先用 fea.py prep 生成中文「前处理审查页」(front_review.html) 让用户核对/修改，确认后再 fea.py run 求解并生成「后处理结果页」(post_review.html，含位移/应力云图、峰值位置、数据表与结论)。当用户说「给这个模型做仿真/有限元分析/静力分析/强度校核/算一下受力变形应力」，或提供 CAD 模型 + 材料/约束/载荷/网格等输入要求结果，或要求重新生成/修改仿真审查页面时使用。
whenToUse: 用户要求对某个三维模型按给定条件做有限元/静力仿真、生成前处理审查页或后处理结果页、或复现/修改已有 fea-sim-workflow 配置时加载本技能。
metadata:
  version: "1.0"
  scripts: "scripts/fea.py"
---

# FEA 仿真工作流（ANSYS Mechanical 2026 R1 + PyVista）

通用两阶段流程：**前处理 → 用户确认 → 求解 → 后处理**。本技能是一套可直接运行的脚本（`scripts/`），
不是插件；在任何对话里加载本技能后按下面步骤执行即可。

## 环境

- Python：任意 3.10+ 的 Python 虚拟环境，装好 `requirements.txt` 里的依赖（ansys-mechanical-core、ansys-mapdl-reader、pyvista、gmsh、numpy）；把下面命令里的 `$py` 换成你自己的 python.exe（本机上通常是工作仓库根目录下的 `.venv-ansys\Scripts\python.exe`）
- 脚本：`<本技能目录>\scripts\fea.py`（同目录 fea_mech.py / fea_select.py / fea_report.py / fea_fields.py）。**本机技能实体目录 = `C:\DSH\插件\fea-sim-workflow`**（`~\.dsh\skills\fea-sim-workflow` 是指向它的目录联结，DSH 从那里发现本技能）
- 运行前设 `$env:PYTHONIOENCODING='utf-8'`（PowerShell）
- ANSYS Mechanical 2026 R1 已装（AWP_ROOT261）；许可默认 `ANSYSLMD_LICENSE_FILE=1055@localhost`
- 每次 `prep` / `run` 都会新起一个 Mechanical 进程（30–90 s，单次求解约 25–35 s）

```powershell
$py = '<你的 python.exe>'
$fea = '<本技能目录>\scripts\fea.py'   # 本机 = C:\DSH\插件\fea-sim-workflow\scripts\fea.py
$env:PYTHONIOENCODING = 'utf-8'
& $py $fea prep  <task>\config.json          # 前处理（不求解）→ <outdir>\front_review.html
& $py $fea run   <task>\config.json          # 求解 → <outdir>\post_review.html
& $py $fea page  <task>\config.json          # 只重建前处理页（不启动 Mechanical）
& $py $fea page  <task>\config.json --post   # 只重建后处理页
& $py $fea survey <model.step> --out <outdir>  # 只导入并列出各零件面清单 geom.json（选面用；参数是模型路径）
```

## 必须遵守的流程

1. **建任务目录**：在项目下新建 `_ansys\<task>\`，把 `config.json` 放进去（`outdir` 默认 `<config名>_run\`，
   也可写 `"outdir": "run"`）。模型路径写绝对路径或相对 config 的路径。
2. **收集输入**：用户若给了模型 + 前处理输入（材料、网格尺寸、接触、约束、载荷）→ 写成 config；
   没给的用默认值（PLA 3.5 GPa / ν0.35 / ρ1240、2 mm 网格、bonded、弱弹簧关）并在页面「任务与假设」里写明。
   用户描述位置（如「左侧底面固定」「右端面加 100 N 向下的力」）→ 用 select 规则表达；不确定就先 `survey`
   看零件名/面清单，或先 `prep` 出前处理页让用户核对（**不要跳过确认直接求解**）。
3. **prep** → 拿到 `front_review.html`。向用户说明：要核对哪 5 件事（几何/材料/网格/接触/约束与载荷面），
   页面给出的规则→面号→面积→质心是否对，加载方向是否正确。**等用户明确确认或给出修改意见**。
4. 用户修改 → 改 `config.json` → 重新 `prep`（hash 会变）→ 再确认。用户确认 → **run**。
5. **run** → 解析打印的 `max disp / vm / p1`，并给用户一段**结论先行**的汇报：
   最大总变形、最大等效应力、最大主应力 + 各自位置（mm、节点号）；与用户要求/判据对照；
   提醒「未给许用值不做合格判定」；必要时建议查看 post_review.html。
6. 只有用户当前消息已明确说「直接算 / 不用给我看前处理」时才可跳过确认直接 run。

## config.json

完整字段见 `references/config.md`，最小示例见 `examples/config.example.json`。核心字段：

| 字段 | 说明 |
|---|---|
| `project` | 项目名（页面标题） |
| `model` | CAD 路径（.step/.stp/.x_t/.stl 等 Mechanical 可导入格式） |
| `outdir` | 输出目录，相对 config 所在目录；默认 `<config文件名>_run` |
| `material` | `{name, E_GPa, nu, rho_kgm3}`，默认 PLA 3.5/0.35/1240 |
| `mesh` | `{element_size_mm}`，默认 2.0（实体/默认单元由 Mechanical 自动选） |
| `contact` | `{mode: bonded\|frictionless\|nosep\|frictional\|asis, friction}`，作用于全部接触对 |
| `weak_springs` | `"on"` / `"off"`（默认 off） |
| `constraints` | `[{ "select": <rule>, "label": "说明" }]` → Fixed Support |
| `loads` | `[{ "select": <rule>, "label": "说明", "vector_n": [Fx,Fy,Fz] }]` → 全局坐标系分量力，单位 N |
| `outputs` | 结果项，默认 `["total_deformation","equivalent_stress","maximum_principal_stress"]` |
| `short` | 页面/图片里的短名（建议 ASCII；PyVista 图内文字只能英文） |
| `question` | 用户需求/工况的一句话描述（显示在前处理页「任务与假设」） |

### 选面规则 select（fea_select.py）

面号只有导入后才知道；规则写在 config 里，由脚本解析成 Mechanical 面并做回读校验。
**每条规则都必须带 `part`**（零件名；用 `survey` 或 `geom.json` 查）。

```json
{"type": "end", "part": "rodA", "axis": "auto", "side": "min"}
{"type": "largest", "part": "rodA", "surface": "Plane", "n": 1}
{"type": "smallest", "part": "rodA", "surface": "Plane", "n": 1}
{"type": "near", "part": "rodA", "point": [70, 0, 10], "n": 1, "surface": "Plane"}
{"type": "box", "part": "rodA", "min": [-80, -20, -5], "max": [-60, 20, 25], "surface": "Plane"}
{"type": "ids", "part": "rodA", "ids": [50, 84]}
{"type": "all", "part": "rodA"}
```

- `surface` 可省（默认 `any`）；可选 `Plane` / `Cylinder` / `Cone` / `Sphere` / `Torus` / `BSpline` / `Other`（大小写不敏感）。
- `end`：零件的一个**端面**——在该零件的 Plane 面里取质心沿轴投影最小/最大的那 **1 个**面。
  `axis` 可写 `"auto"`（取零件面质心包围盒的最长轴）或 0/1/2（X/Y/Z）；`side` `min`/`max`。
- `largest` / `smallest` / `near`：取 n 个（默认 1）；`box`：返回质心落在盒内的全部面（若给 `n` 按面积取前 n）。
- `constraints` 里一个规则选中的多个面会合并成一个固定支撑；`loads` 的 `vector_n` 为全局分量（必须给 3 个数）。
- 不确定零件名/面时先跑 `fea.py survey <model.step> --out <outdir>`：会在 outdir 生成 `geom.json` 并打印零件名、面 id、类型、面积、质心。
  直接 `prep` 时若 outdir 没有 geom.json 也会自动先 survey。详细说明见 `references/config.md`。

## 输出（outdir）

| 文件 | 内容 |
|---|---|
| `front_review.html` | 前处理审查页（7 段：任务与假设 / 几何零件表 / 边界条件表 / 前处理检查图 / 网格与求解设置 / Mechanical 回读 / 确认-修改-下一步） |
| `post_review.html` | 后处理结果页（6 段：先看结论 / 怎么读 / 结果总表 / 逐项结果卡（3 张云图）/ 可信度与边界 / 溯源复现） |
| `geom.json` | 零件/面清单（`fea_select` 的输入） |
| `state.json` | 阶段、config hash、回读 steps、结果摘要 |
| `prep.out.txt` / `run.out.txt` | Mechanical 脚本原始输出（含回读 RES 行与最终 `KEY=value`） |
| `fields/result.rst`、`fields/result.npz` | 求解结果文件与提取后的表面场（pts/faces/U/uv/vm/p1/p3） |
| `peaks.json` | 各量峰值 + 节点号 + 坐标 + 表面分位数 + Top5 热点 |
| `img/front_iso.png`、`front_iso2.png`、`post_disp.png`、`post_vm.png`、`post_p1.png` | 页面用图（1100×780） |

## 坑与注意（详见 `references/ansys-pitfalls.md`）

- 改了 `config.json` 之后 `run` 会因为 hash 不匹配拒绝（先重新 `prep`）；`--force` 可跳过校验。
- 结果单位：模型 mm → 位移 mm、应力 MPa（Mechanical 原始值是 m / Pa，`run.out.txt` 里保留原始值与单位）。
- 云图色标：应力截到表面节点 P99.5；位移用真实 0→max 并放大变形（`shape magnified xN (display only)`）。
  白点 = 最大值位置，但峰值常在内孔/接触边缘被挡住，位置以表中坐标为准。
- PyVista 图内文字必须英文（不能渲染中文）；HTML 正文是中文。
- 若 `run` 报错/超时：看 `outdir\run.out.txt`；最常见是 Contact 名字读取、脚本里 json 不可用（见 pitfalls）。
- 想用同一 config 换工况：复制 config 改 `loads` / 文件名，或改 `project`；不要覆盖旧 outdir。
- 交付后可提醒用户：删掉 `fields\result.rst`（约 18 MB）不影响其他产物；要重出图只靠 `result.npz`。
