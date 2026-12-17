# ANSYS Mechanical / PyVista 踩坑记录（fea-sim-workflow）

## Mechanical 脚本（在 `mechanical.run_python_script` 里执行）

- 脚本里 **不能 `import json`**（Mechanical 内嵌 IronPython 不加载它）→ 所有输出用 `print("KEY=value")` / TSV 行，由 Python 侧 `parse_kv` 解析。
- **不要读接触对的 `Name` / `DisplayString`**（有的版本会崩）；数 `model.Connections.Children[0].Children` 的数量即可。
- 加载力：先 `force.DefineBy = LoadDefineBy.Components`，再 `force.XComponent.Output.SetDiscreteValue(0, Quantity(v, "N"))`（Y/Z 同理）。
- 固定支撑：`AddFixedSupport().Location = SelectionInfo(...)`；`SelectionInfo(GraphicsEntities).Ids = [face_id,...]`。
- 材料：`mat.SetValue(E, "Young's Modulus", Quantity(E_GPa*1e9,"Pa"))`、`"Poisson's Ratio"` ν、密度模型 `"Density"` ρ。
- 网格：`model.Mesh.ElementSize = Quantity(elem_mm, "mm"); model.Mesh.GenerateMesh()`。
- 求解：`AN.Solution.Solve(True)` → 判 state；`AN.Solution.EvaluateAllResults()`；结果对象在 `AN.Solution.Children`，
  名字 `GetType().Name` → `max` / `min` / `unit`（Value 单位：位移 m、应力 Pa）。
- 下载结果：`mech.list_files()` 列 Project 目录文件 → 取 `.rst` 路径 → `mech.download(rst_path, target_dir=str(outdir), progress_bar=False)`。
- 每次运行新起 Mechanical：`launch_mechanical(batch=True, loglevel="ERROR", log_file=True, start_timeout=300, cleanup_on_exit=True, keep_connection_alive=True, version=261)`，结束 `mech.exit()`。
- 环境变量：`AWP_ROOT261`（脚本自动探测 261/262）、`ANSYSLMD_LICENSE_FILE=1055@localhost`。
- 导入几何：`AddGeometryImport().Import(path)` → 输出 PART/FACE 行（TSV，按零件和面：id、type、area、cx、cy、cz、r）。
  面行可能没有 radius 字段（平面面），解析要允许 5 列。
- `mech.__init__` 的 `project_directory()` 拿到的是临时 Project 目录；`.rst` 用 `list_files()` 找。
- Mechanical 图形导出（`ExtAPI.Graphics.ExportImage`）在这个 batch 环境可用性未知 → **本工作流不用它**，
  所有图都由 Python 侧用 PyVista/gmsh 重新画（场数据来自 rst）。

## 结果读取（ansys-mapdl-reader）

```python
from ansys.mapdl.reader import read_binary
grid = read_binary(rst).grid                     # pyvista UnstructuredGrid（点单位 m；×1000 → mm）
ety = grid.cell_data["ansys_elem_type_num"]      # 185/186/187 为实体单元
solid = grid.extract_cells(np.nonzero(np.isin(ety, [185,186,187]))[0])
surf  = solid.extract_surface(pass_pointid=True)
surf  = surf.triangulate()                       # ★ 必须：原 extract_surface 是 quad(4)+tri(3) 混合
faces = np.asarray(surf.faces).reshape(-1, 4)[:, 1:4]   # 三角化后是纯三角形
nnum  = surf.point_data["ansys_node_num"]
ids, U = res.nodal_solution(0)                   # 节点位移，m
ids2, S = res.nodal_stress(0)                    # [sx,sy,sz,sxy,syz,szx]，Pa
```

- ★**最大的坑**：`extract_surface().faces` 是混合多边形（典型 6220 quad + 1160 tri），直接 `reshape(-1,4)` 会把网格拼错 → 云图花屏/锯齿。必须先 `triangulate()`（然后 13600 三角）。
- `nodal_solution` / `nodal_stress` 返回的数组按 `node` 顺序；表面节点用 `ansys_node_num` 映射回场上。
  非表面节点可能有 NaN（只取表面节点）。
- von Mises：`sqrt(0.5*((sx-sy)^2+(sy-sz)^2+(sz-sx)^2) + 3*(sxy^2+syz^2+szx^2))`
- 主应力：`eigvalsh` 3×3 对称矩阵 → 最大特征值 = P1（最大主应力），最小 = P3（注意 P3 是「最小主应力」，
  与 Mechanical 的 `MaximumPrincipalStress.min` 不完全同义；页面里的 `最大主应力.min` 用 Mechanical 的 RES 值）。
- 读 rst 时有 PyVista deprecation warning（`grid.offset`），无害。

## 自测参考值（方案A 上下叠置竖销，横向 -Z 100 N，PLA，2 mm，bonded）

模型：方案A_上下叠置竖销.step（测试用 CAD 模型）
config：自测任务的 config.json（outdir `run`）

- 选择：rodA face 50（面积 400，质心 (-70,0,10)）固定；rodB face 84（面积 400，质心 (0,70,32)）加载 -Z 100 N。
- 回读：容积 114535.0 mm³，质量 142.02 g；网格 nodes 69660 / elems 16163；接触区域 2 个 bonded；messages nerr=0。
- Mechanical 原始结果：TotalDeformation max 0.0045703769383176511 m；EquivalentStress max 151870901.056 Pa (min 0.166)；
  MaximumPrincipalStress max 235690638.881 Pa，min -52655250.425 Pa。
- 提取场：max disp **4.57038 mm** 节点 43814 @ (10, 70, 42) mm；max vm **151.871 MPa** 节点 44926 @ (0, -4.6, 22) mm；
  max p1 **235.691 MPa** 同一节点。表面节点 6802。
- 该结果与 6 方案对比报告里的一致性数据（4.5704 / 151.87 / 235.69）吻合。

## 云图/图形（PyVista）

- **pyvista 不渲染中文**（没有 CJK 字体）→ 图内文字只能用 ASCII（脚本里把 `short` 用 `re.sub(r"[^\x20-\x7E]+"," ")` 清洗；标题用英文名）。
- `add_text` 必须 `viewport=True`（如 `position=(0.03,0.935)`），否则文字位置错乱重叠。
- `add_scalar_bar(mapper=actor.mapper, position_x=0.845, position_y=0.14, width=0.05, height=0.54, n_labels=6, vertical=True, title_font_size=15, label_font_size=13, outline=True, background_color="#ffffff", color="#0f172a")`；不要传 `width_pad`。
- 位移云图：`warp_by_vector("uv", factor=...)` 或放大变形；形变放大系数 `warp_factor` 只影响显示（标题写 `display only`）。
- 应力云图色标截到表面节点 P99.5，否则峰值把整体压成深蓝；白点（marker sphere）= 真实最大值位置，可能被零件挡住 → 文案提示以坐标为准。
- 载荷箭头：`pv.Arrow(start=c - nd*L*1.3, direction=nd, scale=L)`（方向别画反）。
- 前处理示意图：用 gmsh 生成表面网格，按 **gmsh surface tag** 分面（不要按连通性分零件——STL/connectivity 只有 3 个区域，会错）；
  再把 Mechanical 选中面按质心 + 面积匹配到 gmsh 面 → `cell_data["rgba"]` 上色（灰 188,200,216；蓝 37,99,235 固定；红 220,38,38 加载）。
- gmsh 需设 `option.setNumber("General.Terminal", 0)` 静音；`gmsh.write` 产物用完删。
- 相机：`_camera_for(bounds, cam)`：target = 中心，dist = 包围盒对角线×2.6；`cam=(-0.75,0.85,0.65)`；|cam_z|≥0.9 时 up 改 (0,1,0)。
- 页面 HTML：CSS 内联、图片 base64 内嵌（自包含）；字体用系统字体栈（中文正常显示）。

## 其它

- 求解时长：单工况 25–35 s（含 launch 约 60–90 s）。
- `setup_script` 的 `KeyError 'vector'` → 用 `l.get("vector_n", l.get("vector"))`。
- 若选择规则没找到面：`ValueError: part rodA has no planar faces for an 'end' selection` → 检查 part 名（survey）。
- `run` 后 state.json stage=`solved`；`--post` 依赖 `fields/result.npz` + `peaks.json` 存在。
