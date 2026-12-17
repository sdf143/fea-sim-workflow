"""HTML review pages + PyVista rendering for the fea-sim-workflow toolkit.

Two pages:
  * build_front(...) -> <outdir>/front_review.html   (pre-processing review, before solving)
  * build_post(...)  -> <outdir>/post_review.html    (after solving)

Images are embedded as base64 data URIs so each page is a single self-contained file.
All labels baked into PNGs are ASCII (PyVista does not render CJK reliably).
"""
from __future__ import annotations

import base64
import datetime as _dt
import html
import json
import math
import os
import re
from pathlib import Path

import numpy as np

from fea_fields import peaks as _peaks_of_fields

# --------------------------------------------------------------------------- CSS

CSS = """
:root{--ink:#12213a;--muted:#5a6b83;--line:#dce4ef;--bg:#f1f4f9;--card:#ffffff;
--accent:#2563eb;--accent-ink:#1e3a8a;--red:#dc2626;--teal:#0f766e;--amber:#b45309;--chip:#eef3fb}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);
 font:15px/1.68 "Segoe UI","Microsoft YaHei",system-ui,-apple-system,sans-serif}
header{background:linear-gradient(135deg,#0a1a30 0%,#123a63 60%,#1b4b7d 100%);color:#fff;padding:36px 0 30px}
.wrap{max-width:1180px;margin:0 auto;padding:0 26px}
.eyebrow{font-size:12.5px;letter-spacing:.14em;text-transform:uppercase;color:#9cc4f5;font-weight:700}
h1{font-size:32px;line-height:1.25;margin:10px 0 8px;font-weight:760;letter-spacing:.01em}
.sub{color:#d3e3f8;font-size:14.5px;max-width:960px}
.tags{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.tag{display:inline-block;border:1px solid rgba(255,255,255,.28);border-radius:999px;padding:3px 12px;font-size:12.5px;color:#e2eeff;background:rgba(255,255,255,.06)}
.tag.warn{border-color:#f0b46a;color:#ffe1b8;background:rgba(240,180,106,.12)}
.tag.ok{border-color:#7fd6c2;color:#d5fff4;background:rgba(127,214,194,.12)}
nav.toc{background:#fff;border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin:20px 0 0;display:flex;flex-wrap:wrap;gap:8px}
nav.toc a{background:var(--chip);color:var(--accent-ink);text-decoration:none;font-size:13px;padding:4px 11px;border-radius:999px;border:1px solid #dbe6f7}
nav.toc a:hover{background:#e2ecfb}
.sec{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px 26px 24px;margin:20px 0;box-shadow:0 1px 2px rgba(16,32,60,.04)}
.sec h2{font-size:21px;margin:0 0 4px;display:flex;align-items:baseline;gap:10px}
.sec h2 .num{display:inline-flex;align-items:center;justify-content:center;min-width:30px;height:30px;border-radius:8px;background:var(--accent);color:#fff;font-size:15px;font-weight:700}
.sec .lead{color:var(--muted);font-size:13.5px;margin:2px 0 14px}
h3{font-size:16px;margin:20px 0 6px}
p{margin:8px 0}
ul{margin:6px 0 6px 20px;padding:0}
li{margin:5px 0}
code,.mono{font-family:Consolas,"Cascadia Mono","Courier New",monospace;font-size:12.8px}
code{background:#eef2f8;border:1px solid #dde6f2;border-radius:5px;padding:1px 5px}
pre{background:#0f2138;color:#dbe8fb;border-radius:10px;padding:12px 14px;overflow-x:auto;font-family:Consolas,"Cascadia Mono",monospace;font-size:12.8px;line-height:1.55}
table{border-collapse:collapse;width:100%;font-size:13.6px;margin:10px 0 4px}
th{background:#f1f5fb;text-align:left;font-weight:640;color:#33465f;border-bottom:1px solid var(--line);padding:7px 9px}
td{border-bottom:1px solid #e8edf5;padding:7px 9px;vertical-align:top}
tr:last-child td{border-bottom:none}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.small{font-size:12.6px;color:var(--muted)}
.callout{border-left:4px solid var(--accent);background:#f2f7ff;border-radius:0 8px 8px 0;padding:10px 14px;margin:12px 0}
.callout.bad{border-color:var(--red);background:#fff3f2}
.callout.warn{border-color:var(--amber);background:#fff9ee}
.callout.ok{border-color:var(--teal);background:#effaf7}
.grid{display:grid;gap:14px}
.g3{grid-template-columns:repeat(3,1fr)}
.g2{grid-template-columns:repeat(2,1fr)}
.stat{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:#fbfdff}
.stat .k{font-size:12.5px;color:var(--muted);letter-spacing:.02em}
.stat .v{font-size:28px;font-weight:760;line-height:1.25;margin:2px 0 1px}
.stat .v small{font-size:14px;font-weight:600;color:var(--muted)}
.stat .loc{font-size:12.3px;color:var(--muted)}
figure{margin:8px 0 4px}
figure img{width:100%;height:auto;display:block;border:1px solid var(--line);border-radius:10px;background:#fff}
figcaption{font-size:12.6px;color:var(--muted);margin-top:6px}
.figrow{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.figrow figure{margin:0}
.card{border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:14px 0;background:#fff}
.card h3{margin:0 0 4px;font-size:17px}
.card .kv{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:8px 0 10px}
.kv .cell{background:#f6f9fd;border:1px solid #e3eaf5;border-radius:9px;padding:7px 10px}
.kv .cell .k{font-size:11.5px;color:var(--muted)}
.kv .cell .v{font-size:15.5px;font-weight:680;font-variant-numeric:tabular-nums}
.steps{display:grid;grid-template-columns:repeat(2,1fr);gap:6px 18px;font-size:13px}
.steps .ok{color:#0b6b55}
.steps .fail{color:#b91c1c;font-weight:700}
details{border:1px solid var(--line);border-radius:10px;padding:8px 14px;margin:10px 0;background:#fbfcfe}
summary{cursor:pointer;font-weight:600;font-size:13.6px;color:#2a3d57}
.badge{display:inline-block;border-radius:6px;padding:1px 8px;font-size:12px;font-weight:650}
.badge.blue{background:#e0ecff;color:#1d4ed8}
.badge.red{background:#fee4e2;color:#b91c1c}
.badge.gray{background:#eef1f6;color:#475569}
footer{color:#7b8ca3;font-size:12.3px;text-align:center;padding:8px 0 34px}
@media (max-width:900px){.g3,.figrow,.g2{grid-template-columns:1fr}.card .kv{grid-template-columns:repeat(2,1fr)}}
"""


def _img_uri(path: Path) -> str:
    b = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return "data:image/png;base64," + b


def _fmt(v, nd=4):
    try:
        return ("%." + str(nd) + "g") % float(v)
    except Exception:
        return str(v)


def _page(title, eyebrow, subtitle, tags, sections, footer):
    body = []
    toc = ['<nav class="toc">']
    for i, (sid, head, inner) in enumerate(sections, 1):
        toc.append('<a href="#%s">%d %s</a>' % (sid, i, html.escape(head)))
        body.append('<section class="sec" id="%s"><h2><span class="num">%d</span><span>%s</span></h2>%s</section>'
                    % (sid, i, html.escape(head), inner))
    toc.append("</nav>")
    chunks = []
    for t in tags:
        if isinstance(t, str):
            chunks.append('<span class="tag">%s</span>' % html.escape(t))
        else:
            txt = t[0]
            cls = (" " + t[1]) if len(t) > 1 and t[1] else ""
            chunks.append('<span class="tag%s">%s</span>' % (cls, html.escape(txt)))
    tag_html = "".join(chunks)
    return ("<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>%s</title><style>%s</style></head><body>"
            "<header><div class=\"wrap\"><div class=\"eyebrow\">%s</div><h1>%s</h1>"
            "<div class=\"sub\">%s</div><div class=\"tags\">%s</div>%s</div></header>"
            "<main class=\"wrap\">%s</main><footer>%s</footer></body></html>"
            % (html.escape(title), CSS, html.escape(eyebrow), html.escape(title),
               subtitle, tag_html, "".join(toc), "".join(body), footer))


# --------------------------------------------------------------------------- rendering helpers

def _camera_for(bounds, cam=(-0.75, 0.85, 0.65)):
    b = np.asarray(bounds, dtype=float)
    lo = b[0::2]
    hi = b[1::2]
    center = (lo + hi) / 2.0
    ext = hi - lo
    ref = float(max(ext.min(), 1e-6))
    ref = float(max(ext))
    d = np.asarray(cam, dtype=float)
    d = d / np.linalg.norm(d)
    dist = ref * 2.6
    up = [0, 1, 0] if abs(d[2]) >= 0.9 else [0, 0, 1]
    return [tuple(center + d * dist), tuple(center), up], ref


def render_contour(fields, scalar, out_png, title, subtitle, warp_factor=None,
                   clim=None, cam=(-0.75, 0.85, 0.65), marker_xyz=None,
                   bar_title=None, size=(1100, 780), cmap="turbo", bar_fmt="%.3g"):
    """Render one surface-field picture. warp_factor=None -> no warping."""
    import pyvista as pv
    from fea_fields import polydata

    m = polydata(fields)
    if warp_factor:
        m = m.warp_by_vector("uv", factor=float(warp_factor))
    vals = np.asarray(m.point_data[scalar], dtype=float)
    vmin, vmax = float(np.nanmin(vals)), float(np.nanmax(vals))
    if clim is None:
        clim = (vmin, vmax)
    pl = pv.Plotter(off_screen=True, window_size=size)
    pl.set_background("#ffffff")
    actor = pl.add_mesh(m, scalars=scalar, cmap=cmap, clim=clim, smooth_shading=True,
                        show_scalar_bar=False, lighting=True, specular=0.15,
                        diffuse=0.85, ambient=0.18)
    pl.add_scalar_bar(title=bar_title or scalar, mapper=actor.mapper,
                      position_x=0.845, position_y=0.14, width=0.05, height=0.54,
                      n_labels=6, fmt=bar_fmt, color="#0f172a", vertical=True,
                      title_font_size=15, label_font_size=13,
                      background_color="#ffffff", outline=True)
    if marker_xyz is not None:
        bb = np.asarray(m.bounds, float)
        ref = float((bb[1::2] - bb[0::2]).max())
        sp = pv.Sphere(radius=ref * 0.016, center=tuple(float(x) for x in marker_xyz))
        pl.add_mesh(sp, color="#ffffff", smooth_shading=True)
    pl.add_text(title, position=(0.03, 0.935), viewport=True, font_size=16, color="#0f172a")
    pl.add_text(subtitle, position=(0.03, 0.888), viewport=True, font_size=12, color="#475569")
    cp, ref = _camera_for(m.bounds, cam)
    pl.camera_position = cp
    try:
        pl.show_axes()
    except Exception:
        pass
    pl.screenshot(str(out_png))
    pl.close()
    return Path(out_png)


def _front_surface_mesh(step_path, outdir, lc):
    """Mesh the STEP surface with gmsh; return triangle soup grouped by gmsh surface.

    Returns dict: pts (n,3), tris (m,3), tri_face (m,), face_tags, face_cen, face_area.
    (One gmsh surface = one CAD face of the STEP, which is what we need to match the
    Mechanical face centroids against; plain mesh connectivity is NOT per-face.)
    """
    import gmsh

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        gmsh.model.add("fea_front")
        gmsh.model.occ.importShapes(str(step_path))
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", float(lc))
        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", float(lc) * 0.25)
        gmsh.model.mesh.generate(2)
        ntags, nco, _ = gmsh.model.mesh.getNodes()
        ntags = np.asarray(ntags, dtype=np.int64)
        co = np.asarray(nco, dtype=float).reshape(-1, 3)
        order = np.argsort(ntags)
        sn = ntags[order]
        sc = co[order]
        tris, tface, cents, areas = [], [], [], []
        for dim, tag in gmsh.model.getEntities(2):
            etypes, etags, enodes = gmsh.model.mesh.getElements(2, tag)
            for et, en in zip(etypes, enodes):
                if int(et) != 2:
                    continue
                arr = np.asarray(en, dtype=np.int64).reshape(-1, 3)
                idx = np.searchsorted(sn, arr)
                p = sc[idx]
                a = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
                tris.append(idx)
                tface.append(np.full(len(idx), int(tag)))
                cents.append(p.mean(axis=1))
                areas.append(a)
    finally:
        gmsh.finalize()

    tri = np.vstack(tris) if tris else np.zeros((0, 3), dtype=np.int64)
    tf = np.concatenate(tface) if tface else np.zeros((0,), dtype=np.int64)
    cen = np.vstack(cents) if cents else np.zeros((0, 3))
    ar = np.concatenate(areas) if areas else np.zeros((0,))
    tags, fcen, farea = [], [], []
    for t in np.unique(tf):
        m = tf == t
        a = float(ar[m].sum())
        c = (cen[m] * ar[m, None]).sum(axis=0) / max(a, 1e-12)
        tags.append(int(t)); fcen.append(c); farea.append(a)
    return {"pts": sc, "tris": tri, "tri_face": tf, "face_tags": tags,
            "face_cen": fcen, "face_area": farea}


def render_front_view(step_path, outdir, c_fixed_faces, c_load_faces, out_png,
                      title, subtitle, lc=None, size=(1100, 780), cam=(-0.75, 0.85, 0.65)):
    """Colour the selected faces on a fresh gmsh surface mesh:
    blue = fixed, red = load.  c_*_faces: lists of {'c':[x,y,z], 'area':..., 'vector':...}"""
    import pyvista as pv

    fm = _front_surface_mesh(step_path, outdir, lc or 1.2)
    pts, tris = fm["pts"], fm["tris"]
    if len(tris) == 0:
        raise RuntimeError("gmsh produced no surface triangles")
    lo = pts.min(axis=0); hi = pts.max(axis=0)
    diag = float(np.linalg.norm(hi - lo))
    tol = 0.06 * diag
    colors = np.tile(np.array([[188, 200, 216, 255]], dtype=np.uint8), (len(tris), 1))
    matched = []

    for kind, faces, col in (("fixed", c_fixed_faces, (37, 99, 235, 255)),
                             ("load", c_load_faces, (220, 38, 38, 255))):
        for f in faces:
            tgt = np.asarray(f["c"], float)
            best = None
            for tag, cen, area in zip(fm["face_tags"], fm["face_cen"], fm["face_area"]):
                d = float(np.linalg.norm(np.asarray(cen) - tgt))
                if d > tol:
                    continue
                ar = float(f.get("area") or 0.0)
                if ar > 0 and not (0.55 <= area / ar <= 1.45):
                    continue
                sc = d + (0.0 if ar <= 0 else abs(math.log(max(area, 1e-9) / ar)) * diag * 0.02)
                if best is None or sc < best[0]:
                    best = (sc, tag)
            if best is not None:
                colors[fm["tri_face"] == best[1]] = col
                matched.append((kind, best[1]))
    if os.environ.get("FEA_DEBUG"):
        print("[front] matched faces:", matched)

    conn = np.hstack([np.full((len(tris), 1), 3, dtype=np.int64), tris]).ravel()
    m = pv.PolyData(pts, conn)
    m.cell_data["rgba"] = colors

    pl = pv.Plotter(off_screen=True, window_size=size)
    pl.set_background("#ffffff")
    pl.add_mesh(m, scalars="rgba", rgb=True, show_scalar_bar=False, lighting=False)

    # load arrows (global vector, length not to scale)
    for f in c_load_faces:
        v = f.get("vector")
        if not v:
            continue
        v = np.asarray(v, float)
        n = float(np.linalg.norm(v))
        if n < 1e-12:
            continue
        nd = v / n
        c = np.asarray(f["c"], float)
        L = 0.12 * diag
        try:
            # arrow tail sits upstream of the face and the head points along +vector into it
            arr = pv.Arrow(start=tuple(c - nd * L * 1.3), direction=tuple(nd), scale=L)
            pl.add_mesh(arr, color="#111827", lighting=False)
        except Exception:
            pass
    pl.add_text(title, position=(0.03, 0.935), viewport=True, font_size=16, color="#0f172a")
    pl.add_text(subtitle, position=(0.03, 0.888), viewport=True, font_size=12, color="#475569")
    pl.add_text("blue = fixed support    red = loaded face + arrow (global vector)",
                position=(0.03, 0.03), viewport=True, font_size=12, color="#334155")
    cp, ref = _camera_for(list(np.concatenate([lo, hi])), cam)
    pl.camera_position = cp
    try:
        pl.show_axes()
    except Exception:
        pass
    pl.screenshot(str(out_png))
    pl.close()
    return Path(out_png)


# --------------------------------------------------------------------------- front page

def _mat_summary(cfg):
    mat = cfg.get("material", {})
    E = mat.get("E_GPa", 3.5)
    nu = mat.get("nu", 0.35)
    rho = mat.get("rho_kgm3", 1240.0)
    return ("E = %s GPa, ν = %s, ρ = %s kg/m³" % (_fmt(E), _fmt(nu), _fmt(rho)))


def _vector_text(v):
    v = [float(x) for x in v]
    mag = math.sqrt(sum(x * x for x in v))
    if mag < 1e-12:
        return "(0, 0, 0) N"
    return "(%s, %s, %s) N，合力 %s N" % (_fmt(v[0], 5), _fmt(v[1], 5), _fmt(v[2], 5), _fmt(mag, 5))


def _bbox_from_geom(part):
    lo = part.get("bbox_min")
    hi = part.get("bbox_max")
    return lo, hi


def build_front(outdir, cfg, cfg_path, geom, sel, state, steps):
    """Write <outdir>/front_review.html and return its path."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    img_dir = outdir / "img"
    img_dir.mkdir(exist_ok=True)

    model_path = Path(cfg["_model_abs"])
    project = cfg.get("project") or model_path.stem
    mat = cfg.get("material", {})
    mesh_cfg = cfg.get("mesh", {})
    contact_cfg = cfg.get("contact", {})
    outs = cfg.get("outputs") or []
    constraints = sel["constraints"]
    loads = sel["loads"]

    # ---------- images
    fixed_faces = []
    for c in constraints:
        for f in c["faces"]:
            fixed_faces.append({"c": f["c"], "area": f["area"], "ids": c["ids"]})
    load_faces = []
    for l in loads:
        for f in l["faces"]:
            load_faces.append({"c": f["c"], "area": f["area"], "ids": l["ids"],
                               "vector": l.get("vector_n")})
    front_imgs = []
    diag = None
    try:
        allp = []
        for p in geom["parts"].values():
            allp.append(p.get("bbox_min"))
            allp.append(p.get("bbox_max"))
        a = np.asarray([x for x in allp if x is not None], float)
        diag = float(np.linalg.norm(a.max(0) - a.min(0)))
    except Exception:
        pass
    lc = max(diag / 90.0, 0.35) if diag else 1.2
    views = cfg.get("prep_views") or [
        {"name": "iso", "cam": [-0.75, 0.85, 0.65], "title": "Overall view - constraint / load faces"},
        {"name": "iso2", "cam": [0.55, 0.72, -0.42], "title": "Overall view (other side)"},
    ]
    for i, vw in enumerate(views):
        out = img_dir / ("front_%s.png" % vw.get("name", i))
        try:
            render_front_view(model_path, outdir, fixed_faces, load_faces, out,
                              vw.get("title", "view %d" % i),
                              "gmsh preview surface; colours mark Mechanical face selections",
                              lc=lc, cam=vw.get("cam", (-0.75, 0.85, 0.65)))
            front_imgs.append((out, vw.get("title", "view %d" % i)))
        except Exception as e:  # keep the page buildable even if rendering is unavailable
            front_imgs.append((None, "render failed: %s" % e))

    # ---------- sections
    secs = []

    # 1 任务与假设
    question = cfg.get("question") or ("对 %s 做静力结构分析：%d 个固定约束，%d 个力载荷，输出 %s。"
                                       % (model_path.name, len(constraints), len(loads),
                                          ", ".join(outs) or "默认结果项"))
    assumptions = cfg.get("assumptions") or [
        "线弹性、各向同性材料：%s（%s）" % (mat.get("name", "未命名材料"), _mat_summary(cfg)),
        "小变形静力分析（Static Structural）；不含屈曲、接触非线性、塑性、疲劳、温度。",
        "接触：%s%s" % (contact_cfg.get("mode", "bonded"),
                      ("，摩擦系数 %s" % _fmt(contact_cfg.get("friction", 0.2))) if contact_cfg.get("mode") == "frictional" else ""),
        "载荷为全局坐标系下的合力分量，均匀施加在选定面上；方向见下表。",
        "网格：全局单元尺寸 %s mm，实体/默认单元由 Mechanical 自动选择。" % _fmt(mesh_cfg.get("element_size_mm", 2.0)),
    ]
    a_html = "<p>%s</p><h3>本次采用的前提与简化</h3><ul>%s</ul>" % (
        html.escape(question), "".join("<li>%s</li>" % html.escape(x) for x in assumptions))
    secs.append(("task", "任务与假设", a_html))

    # 2 geometry table
    rows = []
    tot_v = 0.0
    for name in sorted(geom["parts"]):
        p = geom["parts"][name]
        v = float(p.get("volume_mm3") or 0.0)
        tot_v += v
        lo, hi = _bbox_from_geom(p)
        rows.append("<tr><td><b>%s</b></td><td class='num'>%s</td><td class='num'>%s</td>"
                    "<td class='num'>%d</td><td class='mono'>%s .. %s</td></tr>"
                    % (html.escape(str(name)), _fmt(v, 6), _fmt(v * float(mat.get("rho_kgm3", 1240)) * 1e-6, 4),
                       len(p.get("faces", [])),
                       "(" + ", ".join(_fmt(x, 3) for x in lo) + ")",
                       "(" + ", ".join(_fmt(x, 3) for x in hi) + ")"))
    rows.append("<tr><td><b>合计</b></td><td class='num'><b>%s</b></td><td class='num'><b>%s</b></td><td></td><td></td></tr>"
                % (_fmt(tot_v, 6), _fmt(tot_v * float(mat.get("rho_kgm3", 1240)) * 1e-6, 4)))
    g_html = ("<p class='lead'>来自 model.Geometry.Children 的实体属性（体积按材料密度折合质量；坐标范围是各面质心的范围）。</p>"
              "<table><tr><th>零件</th><th class='num'>体积 mm³</th><th class='num'>质量 g</th><th class='num'>面数</th><th>面质心范围 (mm)</th></tr>"
              + "".join(rows) + "</table>")
    secs.append(("geom", "几何与零件清单", g_html))

    # 3 boundary conditions
    b = []
    b.append("<p class='lead'>这一节是审查重点：每条约束/载荷的「规则 → Mechanical 面号 → 面积/位置」。</p>")
    b.append("<h3>固定约束 Fixed Support</h3>")
    b.append("<table><tr><th>#</th><th>名称</th><th>选择规则（写在 config 里）</th><th>面号</th>"
             "<th class='num'>面积 mm²</th><th>面质心 (mm)</th></tr>")
    for i, c in enumerate(constraints, 1):
        fs = c["faces"]
        area = sum(float(f["area"]) for f in fs)
        cen = np.asarray([f["c"] for f in fs], float).mean(axis=0)
        b.append("<tr><td>%d</td><td><b>%s</b></td><td class='small'>%s</td><td class='mono'>%s</td>"
                 "<td class='num'>%s</td><td class='mono'>(%s)</td></tr>"
                 % (i, html.escape(c["label"]), html.escape(c["rule_desc"]),
                    ",".join(str(x) for x in c["ids"]), _fmt(area, 6),
                    ", ".join(_fmt(x, 4) for x in cen)))
    b.append("</table>")
    b.append("<h3>力载荷 Force</h3>")
    b.append("<table><tr><th>#</th><th>名称</th><th>选择规则</th><th>面号</th><th class='num'>面积 mm²</th>"
             "<th>面质心 (mm)</th><th>合力向量 (全局 XYZ)</th></tr>")
    for i, l in enumerate(loads, 1):
        fs = l["faces"]
        area = sum(float(f["area"]) for f in fs)
        cen = np.asarray([f["c"] for f in fs], float).mean(axis=0)
        b.append("<tr><td>%d</td><td><b>%s</b></td><td class='small'>%s</td><td class='mono'>%s</td>"
                 "<td class='num'>%s</td><td class='mono'>(%s)</td><td><b>%s</b></td></tr>"
                 % (i, html.escape(l["label"]), html.escape(l["rule_desc"]),
                    ",".join(str(x) for x in l["ids"]), _fmt(area, 6),
                    ", ".join(_fmt(x, 4) for x in cen), html.escape(_vector_text(l["vector_n"]))))
    b.append("</table>")
    b.append("<div class='callout'><b>请核对：</b>（1）面号是否落在我以为的位置（看下一节彩图）；（2）力向量的符号与坐标轴"
             "（本表是全局 XYZ，+Z 向上）；（3）固定面是否是实际被夹持/支撑的那一块；（4）单位是 mm / N / MPa。</div>")
    secs.append(("bc", "边界条件（核对重点）", "".join(b)))

    # 4 pictures
    figs = []
    for pth, cap in front_imgs:
        if pth is None:
            figs.append("<div class='callout bad'>%s</div>" % html.escape(cap))
        else:
            figs.append("<figure><img alt='front view' src='%s'><figcaption>%s</figcaption></figure>"
                        % (_img_uri(pth), html.escape(cap)))
    secs.append(("pic", "前处理检查图（面选择是否正确）",
                 "<p class='lead'>蓝色 = 固定约束面；红色 = 加载面 + 箭头（方向为全局向量，长度不代表大小）。"
                 "预览网格来自 gmsh 表面三角化，仅用于看清位置，不是求解网格。</p>" + "".join(figs)))

    # 5 mesh / solve settings
    st = steps or {}
    mrows = []
    mrows.append(("材料", "%s — %s" % (mat.get("name", "(未指定)"), _mat_summary(cfg))))
    mrows.append(("网格单元尺寸", "%s mm" % _fmt(mesh_cfg.get("element_size_mm", 2.0))))
    for k in ("nodes", "elems"):
        v = st.get("mesh", "")
        mrows.append(("网格 " + ("节点数" if k == "nodes" else "单元数"), v.replace("OK ", "") if isinstance(v, str) else "(见回读)"))
    mrows.append(("接触", "%s（共 %s 个接触区域）" % (contact_cfg.get("mode", "bonded"), (st.get("contact", "").replace("OK ", "") if isinstance(st.get("contact"), str) else "见回读"))))
    mrows.append(("弱弹簧", "开启" if str(cfg.get("weak_springs", "off")).lower() == "on" else "关闭"))
    mrows.append(("输出结果项", ", ".join(outs) or "(默认)"))
    mhtml = "<table>" + "".join("<tr><th style='width:190px'>%s</th><td>%s</td></tr>" % (html.escape(a), html.escape(str(vv))) for a, vv in mrows) + "</table>"
    secs.append(("mesh", "网格与求解设置", mhtml))

    # 6 mechanical readback
    lines = []
    for k, v in st.items():
        cls = "fail" if (isinstance(v, str) and v.startswith("FAIL")) else "ok"
        lines.append("<div class='%s'><code>%s</code> — %s</div>" % (cls, html.escape(k), html.escape(str(v))))
    msgs = state.get("messages") or []
    msg_html = ("<div class='callout warn'><b>Mechanical 报错：</b>%s</div>" % html.escape("；".join(msgs))) if msgs \
        else "<div class='callout ok'>Mechanical 消息：无 Error。</div>"
    secs.append(("check", "Mechanical 回读（前处理是否真的建好了）",
                 ("<p class='lead'>Session 里跑完 import → 材料 → 网格 → 接触 → 边界条件后，从 IronPython 读回的状态。</p>"
                  "<div class='steps'>%s</div>%s" % ("".join(lines), msg_html))))

    # 7 how to proceed
    cmd = "fea.py run %s" % cfg_path.name
    j = json.dumps({k: v for k, v in cfg.items() if not k.startswith("_")}, ensure_ascii=False, indent=2)
    h = ("<p>本页是 <b>求解前</b> 的审查稿，任何数字都还没做求解。修改方法：</p>"
         "<ul><li>位置/面选错了 → 改 config 里对应条目的 <code>select</code> 规则（见 references/select-rules.md），重跑 <code>fea.py prep</code>。</li>"
         "<li>材料/网格/接触/载荷 → 改 config 的 <code>material</code> / <code>mesh</code> / <code>contact</code> / <code>loads[].vector_n</code>，重跑 <code>fea.py prep</code>。</li>"
         "<li>确认无误 → 运行求解（会重新跑一遍前处理并 Solve，然后生成 <code>post_review.html</code>）：</li></ul>"
         "<pre>cd %s\npython fea.py run %s</pre>"
         "<details><summary>本次 config 快照（JSON）</summary><pre>%s</pre></details>"
         % (html.escape(str(cfg_path.parent)), html.escape(cfg_path.name), html.escape(j)))
    secs.append(("next", "确认 / 修改 / 下一步", h))

    footer = "fea-sim-workflow · 前处理审查页 · %s · 尚未求解" % _dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    tags = ["模型: " + model_path.name, "E = %s GPa" % _fmt(mat.get("E_GPa", 3.5)),
            "网格 %s mm" % _fmt(mesh_cfg.get("element_size_mm", 2.0)),
            ("接触 " + str(contact_cfg.get("mode", "bonded"))),
            ("待确认 · 尚未求解", "warn")]
    out_html = _page("%s · 前处理审查" % project, "FEA · 前处理审查页 · PRE-PROCESSING REVIEW",
                     "求解前请核对：几何、材料、接触、网格、约束、载荷。确认无误后再运行求解；求解后的结果页会另出 post_review.html。",
                     tags, secs, footer)
    out = outdir / "front_review.html"
    out.write_text(out_html, encoding="utf-8")
    return out


# --------------------------------------------------------------------------- post page

def _hot_spots(fields, k=5, sep=None):
    """Top distinct von-Mises hot spots (nodes with vm within sep of a higher one are merged)."""
    pts = fields["pts"]
    vm = fields["vm"]
    diag = float(np.linalg.norm(pts.max(0) - pts.min(0)))
    sep = sep if sep is not None else max(diag * 0.04, 1e-6)
    order = np.argsort(-vm)
    chosen = []
    for i in order:
        p = pts[i]
        if all(np.linalg.norm(p - pts[j]) > sep for j in chosen):
            chosen.append(i)
        if len(chosen) >= k:
            break
    return [{"node": int(fields["nnum"][i]), "xyz": [float(x) for x in pts[i]],
             "vm": float(vm[i]), "U": float(fields["U"][i])} for i in chosen]


def _stat(k, v, unit, loc):
    return ("<div class='stat'><div class='k'>%s</div><div class='v'>%s <small>%s</small></div>"
            "<div class='loc'>%s</div></div>" % (html.escape(k), html.escape(_fmt(v, 5)), html.escape(unit), html.escape(loc)))


def build_post(outdir, cfg, cfg_path, geom, sel, state, peaks, fields, steps, peaks_all=None):
    """Write <outdir>/post_review.html and return its path."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    img_dir = outdir / "img"
    img_dir.mkdir(exist_ok=True)

    model_path = Path(cfg["_model_abs"])
    project = cfg.get("project") or model_path.stem
    mat = cfg.get("material", {})
    mesh_cfg = cfg.get("mesh", {})
    outs = cfg.get("outputs") or ["total_deformation", "equivalent_stress", "maximum_principal_stress"]
    loads = sel["loads"]
    constraints = sel["constraints"]

    pts = fields["pts"]
    diag = float(np.linalg.norm(pts.max(0) - pts.min(0)))
    Umax = float(fields["U"].max())
    vmmax = float(fields["vm"].max())
    p1max = float(fields["p1"].max())
    p3min = float(fields["p3"].min())
    p995 = float(np.percentile(fields["vm"], 99.5))

    peak_disp = peaks["disp"]
    peak_vm = peaks["vm"]
    peak_p1 = peaks["p1"]

    def coords(xyz):
        return "(" + ", ".join(_fmt(x, 4) for x in xyz) + ") mm"

    # ---------- renders
    cam = tuple(cfg.get("post_camera") or (-0.75, 0.85, 0.65))
    cards = []
    disp_note = "true scale x1" if Umax / diag < 0.02 else "true scale x1"

    items = []
    if "total_deformation" in outs:
        items.append(("disp", "U", "总变形 Total Deformation",
                      "云图 = 总位移大小 |u|（0 → 最大值），变形按真实比例 ×1。",
                      "U", 1.0, (0.0, Umax), peak_disp))
    if "equivalent_stress" in outs:
        ws = 0.05 * diag / Umax if Umax > 0 else 1.0
        items.append(("vm", "vm", "等效应力 Equivalent (von-Mises) Stress",
                      "云图 = von Mises 等效应力；色标截到表面节点 P99.5 = %s MPa（否则峰值把整体压成深蓝）；白点 = 真实最大值 %s MPa 的位置"
                      "（峰值多在内孔/接触边缘，可能被其他零件挡住而看不见，位置以表中坐标为准）。"
                      % (_fmt(p995, 5), _fmt(vmmax, 5)),
                      "vm", ws, (0.0, p995), peak_vm))
    if "maximum_principal_stress" in outs:
        ws = 0.05 * diag / Umax if Umax > 0 else 1.0
        ax = float(np.percentile(np.abs(fields["p1"]), 99.5))
        items.append(("p1", "p1", "最大主应力 Maximum Principal Stress",
                      "云图 = 最大主应力（拉为正、压为负）；色标对称截到 ±P99.5 = ±%s MPa；白点为最大主应力点。"
                      % _fmt(ax, 5), "p1", ws, (-ax, ax), peak_p1))

    EN_NAME = {"disp": "Total Deformation", "vm": "Equivalent Stress (von Mises)",
               "p1": "Max Principal Stress"}
    BAR_NAME = {"U": "U (mm)", "vm": "von Mises (MPa)", "p1": "P1 (MPa)"}
    short = re.sub(r"[^\x20-\x7E]+", " ", str(cfg.get("short") or "FEA")).strip() or "FEA"

    for key, scalar, name, note, var, ws, clim, pk in items:
        img = img_dir / ("post_%s.png" % key)
        en = EN_NAME.get(key, key)
        try:
            if key == "disp":
                sub = "max = %s mm at %s mm  |  shape: true scale x1" % (
                    _fmt(Umax, 5), ", ".join(_fmt(x, 4) for x in peak_disp["xyz"]))
            else:
                sub = "max = %s MPa at %s mm" % (
                    _fmt(pk["value"], 5), ", ".join(_fmt(x, 4) for x in pk["xyz"]))
                if ws > 1.01:
                    sub += "  |  shape magnified x%.1f (display only)" % ws
            render_contour(fields, var, img,
                           "%s  |  %s" % (short, en), sub,
                           warp_factor=ws, clim=clim, cam=cam, marker_xyz=pk["xyz"],
                           bar_title=BAR_NAME.get(scalar, scalar), bar_fmt="%.3g")
            img_uri = _img_uri(img)
            ok_img = True
        except Exception as e:
            img_uri = None
            ok_img = False
            note += "  [render failed: %s]" % e
        cards.append((key, name, note, img_uri, pk, ws))

    # ---------- sections
    secs = []

    # 1 conclusions
    top = _hot_spots(fields, k=5)
    strength = mat.get("strength_MPa") or mat.get("yield_MPa")
    headlines = []
    headlines.append("<b>最大总变形 %s mm</b>，位于 %s（节点 %d）%s。" % (
        _fmt(Umax, 5), coords(peak_disp["xyz"]), peak_disp["node"],
        ("，位移向量 (%s) mm" % ", ".join(_fmt(x, 4) for x in peak_disp.get("vec", []))) if peak_disp.get("vec") else ""))
    headlines.append("<b>最大等效应力 %s MPa</b>，位于 %s（节点 %d）。表面节点中 ≥ 80%% 峰值的节点 %d 个（占 %.2f%%），说明峰值%s。" % (
        _fmt(vmmax, 5), coords(peak_vm["xyz"]), peak_vm["node"],
        int((fields["vm"] >= 0.8 * vmmax).sum()),
        100.0 * float((fields["vm"] >= 0.8 * vmmax).sum()) / len(fields["vm"]),
        "较局部，属应力集中" if (fields["vm"] >= 0.8 * vmmax).sum() <= max(20, 0.01 * len(fields["vm"])) else "分布较广"))
    headlines.append("<b>最大主应力 %s MPa</b>（%s，节点 %d）；<b>最小主应力 %s MPa</b>。" % (
        _fmt(p1max, 5), coords(peak_p1["xyz"]), peak_p1["node"], _fmt(p3min, 5)))
    if strength:
        ratio = vmmax / float(strength) * 100.0
        headlines.append("与 config 给出的材料强度 %s MPa 比：最大等效应力为其 <b>%.1f%%</b>（只按这一单一判据，较粗略）。" % (_fmt(strength, 4), ratio))
    else:
        headlines.append("config 未提供许用应力/屈服强度 → 本页只报告数值与位置，<b>不做合格判定</b>。")

    h1 = ["<div class='grid g3'>",
          _stat("最大总变形", Umax, "mm", "节点 %d · %s" % (peak_disp["node"], coords(peak_disp["xyz"]))),
          _stat("最大等效应力", vmmax, "MPa", "节点 %d · %s" % (peak_vm["node"], coords(peak_vm["xyz"]))),
          _stat("最大主应力", p1max, "MPa", "节点 %d · %s" % (peak_p1["node"], coords(peak_p1["xyz"]))),
          "</div><ul>"]
    h1 += ["<li>%s</li>" % x for x in headlines]
    h1.append("</ul>")
    h1.append("<h3>应力热点 Top %d（按节点 vm 去重，间距 > %.3g mm）</h3>" % (len(top), max(diag * 0.04, 1e-9)))
    h1.append("<table><tr><th>#</th><th class='num'>节点</th><th>坐标 (mm)</th><th class='num'>vm MPa</th><th class='num'>总位移 mm</th></tr>")
    for i, t in enumerate(top, 1):
        h1.append("<tr><td>%d</td><td class='num'>%d</td><td class='mono'>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
                  % (i, t["node"], coords(t["xyz"]), _fmt(t["vm"], 5), _fmt(t["U"], 5)))
    h1.append("</table>")
    secs.append(("concl", "先看结论", "".join(h1)))

    # 2 how to read
    howto = ("<ul>"
             "<li><b>单位</b>：长度 mm，应力 MPa（= N/mm²），力 N。</li>"
             "<li><b>变形图</b>：按位移向量真实比例 ×1 绘制总位移幅值；若看起来「没怎么动」，是因为最大位移只占模型尺寸的 %.2f%%。应力图的变形被放大（仅为了看清形状，数值不受影响）。</li>"
             "<li><b>色标</b>：总变形 0 → 最大值；等效应力 0 → P99.5 分位（%s MPa，为了不让一两个峰值节点把其余颜色压成一片深蓝），真实峰值另用白点 + 数字标出；最大主应力对称色标 ±P99.5。</li>"
             "<li><b>节点号</b>是 ANSYS 的节点编号，可用 Mechanical 里同号查看；坐标是未变形位置。</li>"
             "<li>所有数字来自本次求解的真实 .rst 结果文件（表面节点值），不是示意。</li></ul>"
             % (100.0 * Umax / diag, _fmt(p995, 5)))
    secs.append(("howto", "怎么读这页", howto))

    # 3 summary table
    trs = []
    trs.append("<tr><td>总变形（最大）</td><td class='num'>%s</td><td>mm</td><td class='num'>%d</td><td class='mono'>%s</td></tr>"
               % (_fmt(Umax, 6), peak_disp["node"], coords(peak_disp["xyz"])))
    trs.append("<tr><td>等效应力（最大）</td><td class='num'>%s</td><td>MPa</td><td class='num'>%d</td><td class='mono'>%s</td></tr>"
               % (_fmt(vmmax, 6), peak_vm["node"], coords(peak_vm["xyz"])))
    trs.append("<tr><td>最大主应力（最大）</td><td class='num'>%s</td><td>MPa</td><td class='num'>%d</td><td class='mono'>%s</td></tr>"
               % (_fmt(p1max, 6), peak_p1["node"], coords(peak_p1["xyz"])))
    trs.append("<tr><td>最小主应力（最小，最压）</td><td class='num'>%s</td><td>MPa</td><td class='num'>—</td><td class='mono'>—</td></tr>"
               % _fmt(p3min, 6))
    t_html = ("<table><tr><th>结果量</th><th class='num'>值</th><th>单位</th><th class='num'>节点</th><th>位置 (mm)</th></tr>"
              + "".join(trs) + "</table>"
              "<h3>表面节点分布（MPa / mm）</h3><table><tr><th>量</th><th class='num'>P50</th><th class='num'>P99</th>"
              "<th class='num'>P99.5</th><th class='num'>最大</th></tr>"
              "<tr><td>等效应力 vm</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
              "<tr><td>总位移 U</td><td class='num'>%s</td><td class='num'>—</td><td class='num'>%s</td><td class='num'>%s</td></tr></table>"
              % (_fmt(peaks["surface"]["vm_p50"], 4), _fmt(peaks["surface"]["vm_p99"], 4),
                 _fmt(peaks["surface"]["vm_p995"], 4), _fmt(vmmax, 4),
                 _fmt(peaks["surface"]["U_p50"], 4), _fmt(peaks["surface"]["U_p995"], 4), _fmt(Umax, 4)))
    secs.append(("table", "结果总表", t_html))

    # 4 cards
    cc = []
    for key, name, note, img_uri, pk, ws in cards:
        kv = [("最大值", _fmt(pk["value"], 6)),
              ("节点", str(pk["node"])),
              ("位置 (mm)", coords(pk["xyz"]))]
        if key == "disp" and pk.get("vec"):
            kv.append(("位移向量 (mm)", ", ".join(_fmt(x, 4) for x in pk["vec"])))
        else:
            kv.append(("显示放大", ("×%.1f" % ws) if ws > 1.01 else "×1"))
        cells = "".join("<div class='cell'><div class='k'>%s</div><div class='v'>%s</div></div>" % (html.escape(a), html.escape(b)) for a, b in kv)
        img_html = ("<figure><img alt='%s' src='%s'></figure>" % (html.escape(name), img_uri)) if img_uri else "<div class='callout bad'>图像生成失败</div>"
        cc.append("<div class='card'><h3>%s</h3><div class='kv' style='grid-template-columns:repeat(%d,1fr)'>%s</div>%s<p class='small'>%s</p></div>"
                  % (html.escape(name), len(kv), cells, img_html, html.escape(note)))
    secs.append(("cards", "逐项结果卡", "<p class='lead'>每项一张云图；白点是该量的最大值位置。应力图变形放大只为看清形状。</p>" + "".join(cc)))

    # 5 caveats
    cav = cfg.get("caveats") or [
        "线弹性、小变形、各向同性材料（%s）；不考虑塑性、接触分离/滑移的非线性、屈曲、疲劳、温度、冲击。" % _mat_summary(cfg),
        "表面节点峰值对网格敏感：单元尺寸 %s mm。若要比较不同设计，请用同一网格设置并做一次更细网格的复核。" % _fmt(mesh_cfg.get("element_size_mm", 2.0)),
        "应力峰值通常出现在约束/加载边缘或几何突变处（应力集中），是网格相关的局部值；设计判断请看热点位置与趋势，而不是单个绝对值。",
        "未提供许用/屈服强度时不做合格判定；提供的强度也只作量级参考。",
        "体单元为 Mechanical 自动选择（通常高阶四面体/六面体）；结果仅含表面节点。",
    ]
    c_html = "<ul>" + "".join("<li>%s</li>" % html.escape(x) for x in cav) + "</ul>"
    c_html += ("<h3>本次求解步骤回读</h3><div class='steps'>%s</div>" % "".join(
        "<div class='%s'><code>%s</code> — %s</div>" % (
            "fail" if (isinstance(v, str) and v.startswith("FAIL")) else "ok",
            html.escape(k), html.escape(str(v))) for k, v in (steps or {}).items() if not k.startswith("RES.")))
    secs.append(("caveats", "可信度与边界", c_html))

    # 6 provenance
    pv = ("<table>"
          "<tr><th style='width:170px'>模型</th><td class='mono'>%s</td></tr>"
          "<tr><th>config</th><td class='mono'>%s</td></tr>"
          "<tr><th>工作目录</th><td class='mono'>%s</td></tr>"
          "<tr><th>结果文件</th><td class='mono'>%s</td></tr>"
          "<tr><th>表面节点 / 三角面</th><td class='mono'>%d / %d</td></tr>"
          "<tr><th>表面节点字段</th><td class='mono'>fields/*.npz（U, uv, vm, p1, p3, nnum）</td></tr>"
          "<tr><th>峰值记录</th><td class='mono'>peaks.json</td></tr>"
          "<tr><th>求解设置</th><td>%s；单元尺寸 %s mm；接触 %s；%d 条固定约束；%d 条力载荷</td></tr>"
          "<tr><th>复现</th><td><code>python fea.py run %s</code></td></tr>"
          "</table>"
          % (html.escape(str(model_path)), html.escape(str(cfg_path)), html.escape(str(outdir)),
             html.escape(str(state.get("rst", ""))), len(pts), len(fields["faces"]),
             html.escape(_mat_summary(cfg)), _fmt(mesh_cfg.get("element_size_mm", 2.0)),
             html.escape(str(cfg.get("contact", {}).get("mode", "bonded"))), len(constraints), len(loads),
             html.escape(cfg_path.name)))
    secs.append(("prov", "溯源 / 复现", pv))

    footer = "fea-sim-workflow · 后处理页 · %s · 结果来自本次求解" % _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    tags = ["模型: " + model_path.name, "材料: " + str(mat.get("name", "")),
            "网格 %s mm" % _fmt(mesh_cfg.get("element_size_mm", 2.0)),
            "表面节点 %d" % len(pts), ("已求解", "ok")]
    out_html = _page("%s · 后处理结果" % project, "FEA · 后处理页 · POST-PROCESSING RESULTS",
                     "先结论、再证据：每个数字都来自本次求解的 .rst 结果；数值与位置、云图、可信度边界与溯源都在本页。",
                     tags, secs, footer)
    out = outdir / "post_review.html"
    out.write_text(out_html, encoding="utf-8")
    return out
