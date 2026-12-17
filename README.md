# fea-sim-workflow

一个给 **AI 编码代理** 用的 ANSYS Mechanical 静力结构仿真工作流：**前处理审查页 → 用户确认 → 求解 → 后处理结果页**。

它不是插件，而是一个 **DeepSeek Harness (DSH) 技能**（`SKILL.md` + 一套可独立运行的 Python 脚本）。本机实体目录是 **`C:\DSH\插件\fea-sim-workflow`**，DSH 从 `~/.dsh/skills/fea-sim-workflow` 发现它——那里是一个指向实体目录的目录联结（junction），不是副本，不要删。装到别的机器上：把本文件夹放到任意位置，再在 `~/.dsh/skills/` 下创建同名目录联结（或复制）即可。之后在任意对话里说一句「用 fea-sim-workflow 给 `<模型>` 做静力仿真：……」，AI 就会按这套流程走完整个仿真并产出两页中文审查报告（脚本本身不依赖 DSH，也可以手动用 CLI 运行）。来龙去脉与升级说明见本机档案 `HISTORY.md`（不入公开仓库）。

## 它做什么

```
CAD 模型 + 前处理输入 (config.json)
        │
        ▼  fea.py prep        （Mechanical：导入 → 选面 → 材料/网格/接触/约束/载荷 → 回读校验，不求解）
 front_review.html             前处理审查页（7 段：任务与假设 / 几何零件表 / 边界条件表 / 检查图 /
        │                      网格与求解设置 / Mechanical 回读 / 确认-修改-下一步）
        │  用户确认或修改 ──► 改 config.json → 再 prep
        ▼  fea.py run         （Mechanical 求解 → 下载 .rst → 提取表面场 → 云图）
 post_review.html              后处理结果页（6 段：先看结论 / 怎么读 / 结果总表 / 逐项结果卡（3 张云图）/
                               可信度与边界 / 溯源复现）
```

## 环境要求

- Windows，已装 **ANSYS Mechanical 2026 R1**（`AWP_ROOT261`；许可默认 `1055@localhost`，可用 `ANSYSLMD_LICENSE_FILE` 覆盖）
- Python 3.10+（装好 `requirements.txt` 里的依赖即可）
- 依赖见 `requirements.txt`：`ansys-mechanical-core`、`ansys-mapdl-reader`、`pyvista`、`numpy`、`gmsh`、`pillow`

> 脚本本身不写死任何本机路径：用你装好依赖的 Python 运行 `scripts/fea.py` 即可；下面的 `$py` / `$fea` 换成你自己的路径。

## 快速开始

```powershell
$py  = '<你的 python.exe>'
$fea = '<本技能目录>\scripts\fea.py'   # 本机 = C:\DSH\插件\fea-sim-workflow\scripts\fea.py
$env:PYTHONIOENCODING = 'utf-8'

& $py $fea survey <model.step> --out <outdir>   # 只导入并列出零件/面清单 geom.json（选面用）
& $py $fea prep   <task>\config.json            # 前处理（不求解）→ <outdir>\front_review.html
& $py $fea run    <task>\config.json            # 求解 → <outdir>\post_review.html
& $py $fea page   <task>\config.json            # 只重建前处理页（不启动 Mechanical）
& $py $fea page   <task>\config.json --post     # 只重建后处理页
```

示例 `config.json`（完整字段与选面规则见 `references/config.md`，模板见 `examples/config.example.json`）：

```json
{
  "project": "悬臂支架 100 N 端部载荷",
  "model": "C:/path/to/model.step",
  "outdir": "run",
  "material": { "name": "PLA", "E_GPa": 3.5, "nu": 0.35, "rho_kgm3": 1240 },
  "mesh": { "element_size_mm": 2.0 },
  "contact": { "mode": "bonded" },
  "outputs": ["total_deformation", "equivalent_stress", "maximum_principal_stress"],
  "constraints": [
    { "label": "底座端面固定",
      "select": { "type": "end", "part": "base", "axis": "auto", "side": "min" } }
  ],
  "loads": [
    { "label": "悬臂端 -Z 100 N", "vector_n": [0, 0, -100],
      "select": { "type": "end", "part": "arm", "axis": "auto", "side": "max" } }
  ]
}
```

### 选面规则速览

每条规则都带 `part`（零件名）；`surface` 可选 `Plane`/`Cylinder`/…/`any`。

| 规则 | 含义 |
|---|---|
| `end` | 零件一个端面（`axis`: `"auto"`/0/1/2，`side`: `min`/`max`） |
| `largest` / `smallest` | 面积最大/最小的 n 个面（`surface`, `n`） |
| `near` | 质心离 `point` 最近的 n 个面 |
| `box` | 质心落在 `min`..`max` 盒内的面（给 `n` 则按面积取前 n） |
| `ids` | 直接给 Mechanical face id 列表 |
| `all` | 该零件所有面 |

## 输出文件

```
<outdir>/
  front_review.html   前处理审查页（自包含：CSS + base64 图片）
  post_review.html    后处理结果页（自包含）
  geom.json           零件/面清单
  state.json          阶段、config hash、选择结果、Mechanical 回读、结果摘要
  prep.out.txt / run.out.txt    Mechanical 脚本原始输出（RES@ 行）
  peaks.json          各量峰值 + 节点号 + 坐标 + 表面分位 + Top5 热点
  fields/result.rst   ANSYS 结果（~18 MB，可删）
  fields/result.npz   提取后的表面场
  img/*.png           5 张图
```

## 目录结构

```
SKILL.md                    技能入口（给 AI 看：流程、命令、字段、规则）
scripts/fea.py              CLI 入口（survey / prep / run / page）
scripts/fea_mech.py         Mechanical 脚本模板与启动（launch_mechanical）
scripts/fea_select.py       选面迷你语言
scripts/fea_report.py       前/后处理审查页与 PyVista/gmsh 渲染
scripts/fea_fields.py       .rst → 表面场（位移 / von Mises / 主应力）
references/config.md        配置与选面规则完整说明
references/ansys-pitfalls.md  ANSYS / PyVista 踩坑记录与自测参考值
examples/config.example.json
requirements.txt
```

## 自测参考（方案 A 竖销，横向 −Z 100 N，PLA，2 mm，bonded）

- 选择：rodA face 50（A=400 mm²，c=(−70,0,10)）固定；rodB face 84（A=400 mm²，c=(0,70,32)）加载 −Z 100 N
- 回读：体积 114535 mm³，质量 142.02 g；网格 69660 节点 / 16163 单元；2 个 bonded 接触；报错 0
- 结果：**最大总变形 4.57038 mm** @ 节点 43814 (10, 70, 42)；
  **最大等效应力 151.871 MPa**、**最大主应力 235.691 MPa** @ 节点 44926 (0, −4.6, 22)
- 与 Mechanical 原始结果、6 方案对比报告一致

## 目前边界

静力结构、小变形、线弹性；全模型一个材料、所有接触对同一模式
（bonded / frictionless / nosep / frictional）；单一全局网格尺寸；
结果项限位移 + 等效应力 + 最大主应力等 6 种。非线性/屈曲/模态/温度/多材料分体尚未实现。
