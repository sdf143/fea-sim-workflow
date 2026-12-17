"""Mechanical-side scripts + session helper for fea-sim-workflow.

The IronPython scripts are plain strings; placeholders `@NAME@` are replaced with
ASCII-only literals.  The Mechanical process keeps its model state between
`mech.run_python_script(...)` calls inside one session, so `fea.py` runs:

    session -> import_script()  (import + dump parts/faces as TSV)
            -> host evaluates the selection rules -> face ids
            -> setup_script(..., solve=False|True)  (NO import: geometry is already there)

Hard-won rules baked in (see references/ansys-pitfalls.md):
  * never read Contact Name / DisplayString (Chinese -> IronPython crash, solve silently skipped)
  * never use json inside the Mechanical script; emit TSV text and return "\\n".join(OUT)
  * Force.DefineBy must be set to Components before touching components
  * the value of a TotalDeformation Maximum is in *metres*; stress in *Pa* (we record .Unit)
"""
from __future__ import annotations

import json
import os
import re

LAUNCH_BASE = dict(
    batch=True,
    loglevel="ERROR",
    log_file=True,
    start_timeout=300,
    cleanup_on_exit=True,
    keep_connection_alive=True,
    version=261,
)


def launch_kwargs():
    kw = dict(LAUNCH_BASE)
    root = os.environ.get("AWP_ROOT261") or os.environ.get("AWP_ROOT262")
    if root:
        m = re.search(r"v(\d+)", root.replace("\\", "/"))
        if m:
            kw["version"] = int(m.group(1))
    return kw


def launch():
    """Start a headless Mechanical session (caller must .exit())."""
    os.environ.setdefault("ANSYSLMD_LICENSE_FILE", "1055@localhost")
    from ansys.mechanical.core import launch_mechanical
    return launch_mechanical(**launch_kwargs())


# --------------------------------------------------------------------------- import

IMPORT_TEMPLATE = r'''
model = ExtAPI.DataModel.Project.Model
OUT = []
def kv(k, v):
    OUT.append(str(k) + "\t" + str(v))
def step(name, fn):
    try:
        r = fn()
        kv("STEP." + name, "OK " + str(r))
        return r
    except Exception as e:
        kv("STEP." + name, "FAIL " + type(e).__name__ + ": " + str(e)[:300])
        return None

def s_import():
    model.GeometryImportGroup.AddGeometryImport().Import(r"@POSIX@")
    return "parts=" + str(len(model.Geometry.Children))
step("import", s_import)

for p in model.Geometry.Children:
    try:
        gb = p.Children[0].GetGeoBody()
    except Exception as e:
        kv("WARN.body", str(p.Name) + ": " + str(e)[:120])
        continue
    xs = []
    ys = []
    zs = []
    for f in gb.Faces:
        c = f.Centroid
        xs.append(c[0]); ys.append(c[1]); zs.append(c[2])
    vol = 0.0
    try:
        vol = float(gb.Volume)
    except Exception:
        pass
    if xs:
        kv("PART", "\t".join([str(p.Name), "%.4f" % vol,
            "%.4f,%.4f,%.4f" % (min(xs), min(ys), min(zs)),
            "%.4f,%.4f,%.4f" % (max(xs), max(ys), max(zs)),
            str(len(xs))]))
        for f in gb.Faces:
            c = f.Centroid
            st = str(f.SurfaceType).replace("GeoSurface", "")
            rad = ""
            try:
                rr = f.Radius
                if rr:
                    rad = "%.4f" % float(rr)
            except Exception:
                pass
            kv("FACE", "\t".join([str(p.Name), str(f.Id), st, "%.4f" % float(f.Area),
                "%.4f,%.4f,%.4f" % (c[0], c[1], c[2]), rad]))
    else:
        kv("WARN.nofaces", str(p.Name))
kv("DONE", "1")
"\n".join(OUT)
'''


# --------------------------------------------------------------------------- setup / solve

SETUP_TEMPLATE = r'''
model = ExtAPI.DataModel.Project.Model
OUT = []
def kv(k, v):
    OUT.append(str(k) + "\t" + str(v))
def step(name, fn):
    try:
        r = fn()
        kv("STEP." + name, "OK " + str(r))
        return r
    except Exception as e:
        kv("STEP." + name, "FAIL " + type(e).__name__ + ": " + str(e)[:400])
        return None

PARTS = {}
for p in model.Geometry.Children:
    try:
        PARTS[str(p.Name)] = p.Children[0].GetGeoBody()
    except Exception:
        pass

def s_material():
    mat = model.Materials.Children[0]
    ie = None
    den = None
    for m in mat.MaterialModels:
        if str(m.Name) == "Isotropic Elasticity":
            ie = m
        if str(m.Name) == "Density":
            den = m
    if ie is None:
        raise Exception("material has no Isotropic Elasticity model")
    ym = None
    pr = None
    dm = None
    for v in ie.MaterialPropertyData.AllVariables:
        if str(v.Name) == "Young's Modulus":
            ym = v
        if str(v.Name) == "Poisson's Ratio":
            pr = v
    if den is not None:
        for v in den.MaterialPropertyData.AllVariables:
            if str(v.Name) == "Density":
                dm = v
    ym.SetDatum(0, @E@, "Pa", True)
    pr.SetDatum(0, @NU@, "", True)
    rho = @RHO@
    if dm is not None and rho > 0:
        dm.SetDatum(0, rho, "kg m^-3", True)
    return "E=" + str(ym.GetAsDouble(0)) + " nu=" + str(pr.GetAsDouble(0)) + " rho=" + str(rho)
step("material", s_material)

def s_volume():
    tot = 0.0
    for name in sorted(PARTS):
        try:
            vv = float(PARTS[name].Volume)
        except Exception:
            vv = 0.0
        tot += vv
        kv("VOL." + name, repr(round(vv, 1)))
    kv("VOL.total_mm3", repr(round(tot, 1)))
    kv("MASS.total_g", repr(round(tot * @RHO@ * 1e-6, 2)))
    return "total=" + str(round(tot, 1)) + " mm^3 mass=" + str(round(tot * @RHO@ * 1e-6, 2)) + " g"
step("volume", s_volume)

def s_mesh():
    model.Mesh.ElementSize = Quantity(@ELEM@, "mm")
    model.Mesh.GenerateMesh()
    return "nodes=" + str(model.Mesh.Nodes) + " elems=" + str(model.Mesh.Elements)
step("mesh", s_mesh)

def s_contact():
    from Ansys.Mechanical.DataModel.Enums import ContactType
    conn = model.Connections
    if conn is None:
        return "no Connections object (single part?)"
    if conn.Children is None or conn.Children.Count == 0:
        return "no contact group"
    g = conn.Children[0]
    total = g.Children.Count
    mode = "@CONTACT@"
    n = 0
    for i in range(total):
        c = g.Children[i]
        if mode == "bonded":
            c.ContactType = ContactType.Bonded
        elif mode == "frictionless":
            c.ContactType = ContactType.Frictionless
        elif mode == "nosep":
            c.ContactType = ContactType.NoSeparation
        elif mode == "frictional":
            c.ContactType = ContactType.Frictional
            c.FrictionCoefficient = @MU@
        elif mode == "asis":
            pass
        else:
            raise Exception("unknown contact mode " + mode)
        n += 1
    return "regions=" + str(total) + " set=" + str(n) + " mode=" + mode
step("contact", s_contact)

AN = None
def s_weak_spring():
    if "@WEAKSPRING@" != "on":
        return "skipped"
    from Ansys.Mechanical.DataModel.Enums import WeakSpringsType
    aset = AN.Children[0]
    aset.WeakSprings = WeakSpringsType.On
    return "WeakSprings=" + str(aset.WeakSprings)

def s_bc():
    from Ansys.ACT.Interfaces.Common import SelectionTypeEnum
    from Ansys.Mechanical.DataModel.Enums import LoadDefineBy
    global AN
    AN = model.AddStaticStructuralAnalysis()
    CONSTRAINTS = @CONSTRAINTS@
    LOADS = @LOADS@
    OUTPUTS = @OUTPUTS@
    for c in CONSTRAINTS:
        si = ExtAPI.SelectionManager.CreateSelectionInfo(SelectionTypeEnum.GeometryEntities)
        si.Ids = c["ids"]
        fs = AN.AddFixedSupport()
        fs.Location = si
        kv("BC.fixed", c["label"] + "\tids=" + str(c["ids"]) + "\tstate=" + str(fs.ObjectState))
    for ld in LOADS:
        si2 = ExtAPI.SelectionManager.CreateSelectionInfo(SelectionTypeEnum.GeometryEntities)
        si2.Ids = ld["ids"]
        fr = AN.AddForce()
        fr.Location = si2
        fr.DefineBy = LoadDefineBy.Components
        for comp, key in [("XComponent", "fx"), ("YComponent", "fy"), ("ZComponent", "fz")]:
            getattr(fr, comp).Output.SetDiscreteValue(0, Quantity(float(ld[key]), "N"))
        kv("BC.force", ld["label"] + "\tids=" + str(ld["ids"]) + "\tvec="
           + str(ld["fx"]) + "," + str(ld["fy"]) + "," + str(ld["fz"])
           + "\tstate=" + str(fr.ObjectState))
    for out_name, add_fn in OUTPUTS:
        getattr(AN.Solution, add_fn)()
    return "an=" + str(AN.ObjectState)
step("bc", s_bc)
step("weak_spring", s_weak_spring)

def s_msgs():
    out = []
    for m in ExtAPI.Application.Messages:
        sev = str(m.Severity)
        if sev == "Error":
            out.append(str(getattr(m, "StringID", "?")))
    return ("nerr=" + str(len(out)) + " " + "|".join(out)) if out else "nerr=0"
step("messages", s_msgs)
kv("DONE", "1")
@EXTRA@
"\n".join(OUT)
'''

SOLVE_BLOCK = r'''
def s_solve():
    AN.Solution.Solve(True)
    return "state=" + str(AN.ObjectState) + " status=" + str(AN.Solution.Status)
step("solve", s_solve)

def s_results():
    try:
        AN.Solution.EvaluateAllResults()
    except Exception as e:
        kv("WARN.eval", str(e)[:150])
    got = 0
    for c in AN.Solution.Children:
        tn = c.GetType().Name
        try:
            mx = c.Maximum
            mn = c.Minimum
            kv("RES." + tn + ".max", repr(float(mx.Value)))
            kv("RES." + tn + ".unit", str(mx.Unit))
            kv("RES." + tn + ".min", repr(float(mn.Value)))
            got += 1
        except Exception as e:
            kv("WARN.res", tn + " " + str(e)[:150])
    return "count=" + str(got)
step("results", s_results)

def s_msgs2():
    out = []
    for m in ExtAPI.Application.Messages:
        sev = str(m.Severity)
        if sev == "Error":
            out.append(str(getattr(m, "StringID", "?")))
    return ("nerr=" + str(len(out)) + " " + "|".join(out)) if out else "nerr=0"
step("messages_after_solve", s_msgs2)
'''

OUTPUT_MAP = {
    "total_deformation": ("TotalDeformation", "AddTotalDeformation"),
    "equivalent_stress": ("EquivalentStress", "AddEquivalentStress"),
    "maximum_principal_stress": ("MaximumPrincipalStress", "AddMaximumPrincipalStress"),
    "minimum_principal_stress": ("MinimumPrincipalStress", "AddMinimumPrincipalStress"),
    "normal_stress": ("NormalStress", "AddNormalStress"),
    "shear_stress": ("ShearStress", "AddShearStress"),
    "total_deformation_x": ("DirectionalDeformation", "AddDirectionalDeformation"),
}

RESULT_TYPES = {
    "TotalDeformation": "max_disp_mm",
    "EquivalentStress": "max_vm_MPa",
    "MaximumPrincipalStress": "max_p1_MPa",
    "MinimumPrincipalStress": "min_p3_MPa",
    "NormalStress": "max_normal_MPa",
    "ShearStress": "max_shear_MPa",
    "DirectionalDeformation": "max_dir_disp_mm",
}


def import_script(model_path):
    posix = str(model_path).replace("\\", "/")
    return IMPORT_TEMPLATE.replace("@POSIX@", posix)


def _j(obj):
    return json.dumps(obj, ensure_ascii=True)


def setup_script(cfg, constraints, loads, solve=False):
    """constraints: [{ids:[..], label}], loads: [{ids, label, vector:[fx,fy,fz]}]"""
    mat = cfg.get("material", {})
    E = float(mat.get("E_GPa", 3.5)) * 1e9
    nu = float(mat.get("nu", 0.35))
    rho = float(mat.get("rho_kgm3", 1240.0))
    elem = float(cfg.get("mesh", {}).get("element_size_mm", 2.0))
    contact = cfg.get("contact", {}).get("mode", "bonded")
    mu = float(cfg.get("contact", {}).get("friction", 0.2))
    weak = "on" if str(cfg.get("weak_springs", "off")).lower() == "on" else "off"

    c_list = [{"ids": list(c["ids"]), "label": "fixed-%d" % i} for i, c in enumerate(constraints)]
    l_list = []
    for i, l in enumerate(loads):
        v = l.get("vector_n", l.get("vector"))
        if v is None:
            raise ValueError("loads[%d] has neither vector_n nor vector" % i)
        l_list.append({"ids": list(l["ids"]), "label": "load-%d" % i,
                       "fx": float(v[0]), "fy": float(v[1]), "fz": float(v[2])})

    outs = cfg.get("outputs") or ["total_deformation", "equivalent_stress", "maximum_principal_stress"]
    out_pairs = []
    for o in outs:
        if o not in OUTPUT_MAP:
            raise ValueError("unknown output %r (known: %s)" % (o, ", ".join(OUTPUT_MAP)))
        out_pairs.append(list(OUTPUT_MAP[o]))

    s = (SETUP_TEMPLATE
         .replace("@E@", repr(E))
         .replace("@NU@", repr(nu))
         .replace("@RHO@", repr(rho))
         .replace("@ELEM@", repr(elem))
         .replace("@CONTACT@", contact)
         .replace("@MU@", repr(mu))
         .replace("@WEAKSPRING@", weak)
         .replace("@CONSTRAINTS@", _j(c_list))
         .replace("@LOADS@", _j(l_list))
         .replace("@OUTPUTS@", _j(out_pairs)))
    if solve:
        s = s.replace("@EXTRA@", SOLVE_BLOCK)
    else:
        s = s.replace("@EXTRA@", "")
    return s
