#!/usr/bin/env python
"""fea.py - generic static-structural FEA workflow (Ansys Mechanical via PyMechanical).

Stages
------
    python fea.py survey MODEL.step [--out DIR]
        Start a Mechanical session, import the STEP and save <out>/geom.json
        (parts, volumes, faces with id / type / area / centroid).

    python fea.py prep config.json
        Resolve every select-rule to concrete Mechanical face ids, build material,
        mesh, contact, boundary conditions (NO solve) in a real Mechanical session,
        write <out>/state.json + <out>/front_review.html.   <-- STOP HERE and let
        the user review / edit / confirm before solving.

    python fea.py run config.json
        Requires a previous `prep` (same config).  Re-runs the whole setup, solves,
        downloads the .rst, extracts surface fields, writes peaks.json + fields/ +
        post_review.html.

Host Python used for the CLI: the project's venv that has ansys-mechanical-core,
ansys-mapdl-reader, pyvista, numpy, gmsh (e.g. <repo>/.venv-ansys/Scripts/python.exe).
Mechanical must be installed (AWP_ROOT261/262) and licensed (ANSYSLMD_LICENSE_FILE).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import fea_mech      # noqa: E402
import fea_report    # noqa: E402
import fea_select    # noqa: E402


# --------------------------------------------------------------------------- io helpers

def _read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _write_json(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _hash_config(cfg):
    kw = {k: v for k, v in cfg.items() if not k.startswith("_")}
    return hashlib.sha1(json.dumps(kw, sort_keys=True, ensure_ascii=True).encode()).hexdigest()[:16]


def load_config(path):
    cfg_path = Path(path).resolve()
    if not cfg_path.exists():
        raise SystemExit("config not found: %s" % cfg_path)
    cfg = _read_json(cfg_path)
    base = cfg_path.parent
    model = Path(cfg["model"])
    if not model.is_absolute():
        model = (base / model).resolve()
    cfg["_model_abs"] = str(model)
    cfg["_cfg_path"] = str(cfg_path)
    outdir = Path(cfg.get("outdir") or (base / (cfg_path.stem + "_run")))
    if not outdir.is_absolute():
        outdir = (base / outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    return cfg, cfg_path, outdir


# --------------------------------------------------------------------------- output parsing

def _split_kv(raw):
    for line in (raw or "").splitlines():
        if "\t" in line:
            k, v = line.split("\t", 1)
            yield k.strip(), v.strip()


def parse_out(raw):
    steps, res, misc = {}, {}, {}
    lists = {"BC.fixed": [], "BC.force": []}
    for k, v in _split_kv(raw):
        if k.startswith("STEP."):
            steps[k[5:]] = v
        elif k.startswith("RES."):
            typ, stat = k[4:].rsplit(".", 1)
            res.setdefault(typ, {})[stat] = v
        elif k in lists:
            lists[k].append(v)
        else:
            misc[k] = v
    return {"steps": steps, "res": res, "lists": lists, "misc": misc}


def parse_import(raw):
    parts = {}
    for k, v in _split_kv(raw):
        f = v.split("\t")
        if k == "PART" and len(f) >= 5:
            parts[f[0]] = {
                "volume_mm3": float(f[1]),
                "bbox_min": [float(x) for x in f[2].split(",")],
                "bbox_max": [float(x) for x in f[3].split(",")],
                "faces": [],
            }
        elif k == "FACE" and len(f) >= 5:
            parts.setdefault(f[0], {"volume_mm3": 0.0, "bbox_min": [0, 0, 0],
                                    "bbox_max": [0, 0, 0], "faces": []})
            parts[f[0]]["faces"].append({
                "id": int(f[1]), "type": f[2], "area": float(f[3]),
                "c": [float(x) for x in f[4].split(",")],
                # planar faces have no radius -> trailing empty field is stripped by
                # _split_kv, so there are only 5 fields for them
                "r": (float(f[5]) if len(f) > 5 and f[5] else None),
            })
    return parts


def _failures(steps):
    return {k: v for k, v in steps.items() if isinstance(v, str) and v.startswith("FAIL")}


def _messages_from(steps):
    out = []
    for k in ("messages", "messages_after_solve"):
        v = steps.get(k, "")
        if v and not v.startswith("nerr=0"):
            out.append(k + ": " + v)
    return out


# --------------------------------------------------------------------------- stage: survey

def do_survey(model, outdir):
    """One Mechanical session: import + dump geom.json. Returns geom dict."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    mech = fea_mech.launch()
    try:
        raw = mech.run_python_script(fea_mech.import_script(model))
    finally:
        try:
            mech.exit()
        except Exception:
            pass
    (outdir / "survey.out.txt").write_text(raw or "", encoding="utf-8")
    parts = parse_import(raw)
    if not parts:
        raise RuntimeError("survey: mechanical import produced no parts; see survey.out.txt\n"
                           + "\n".join((raw or "").splitlines()[:30]))
    geom = {"model": str(model), "parts": parts}
    _write_json(outdir / "geom.json", geom)
    return geom


def cmd_survey(args):
    model = Path(args.model).resolve()
    outdir = Path(args.out).resolve() if args.out else (model.parent / (model.stem + "_survey"))
    t0 = time.time()
    geom = do_survey(model, outdir)
    print("survey OK  ->  %s   (%.0fs)" % (outdir / "geom.json", time.time() - t0))
    for name in sorted(geom["parts"]):
        p = geom["parts"][name]
        print("\npart %-18s volume=%10.1f mm3   faces=%d" % (name, p["volume_mm3"], len(p["faces"])))
        for f in sorted(p["faces"], key=lambda x: -x["area"])[:14]:
            print("   face %4d  %-9s A=%10.2f  c=(%8.2f, %8.2f, %8.2f)%s"
                  % (f["id"], f["type"], f["area"], f["c"][0], f["c"][1], f["c"][2],
                     "  r=%.2f" % f["r"] if f.get("r") else ""))
        if len(p["faces"]) > 14:
            print("   ... %d more faces (see geom.json)" % (len(p["faces"]) - 14))
    return geom


# --------------------------------------------------------------------------- selection

def resolve_selection(cfg, geom):
    cres = fea_select.resolve_list(cfg.get("constraints"), geom, "constraints")
    lres = fea_select.resolve_list(cfg.get("loads"), geom, "loads")
    if not cres:
        raise ValueError("config has no constraints")
    if not lres:
        raise ValueError("config has no loads")
    for i, c in enumerate(cres):
        c["label"] = str(cfg["constraints"][i].get("label") or ("fix-%d" % (i + 1)))
    for i, l in enumerate(lres):
        spec = cfg["loads"][i]
        vec = spec.get("vector_n", spec.get("vector", spec.get("vector_N")))
        if vec is None:
            raise ValueError("loads[%d] has no vector_n [fx, fy, fz]" % i)
        l["vector_n"] = [float(x) for x in vec]
        l["label"] = str(spec.get("label") or ("load-%d" % (i + 1)))
    return {"constraints": cres, "loads": lres}


def print_selection(sel):
    print("\nresolved boundary conditions:")
    for c in sel["constraints"]:
        print("  FIXED  %-22s ids=%s  <- %s" % (c["label"], c["ids"], c["rule_desc"]))
    for l in sel["loads"]:
        print("  FORCE  %-22s ids=%s  vec=%s  <- %s"
              % (l["label"], l["ids"], l["vector_n"], l["rule_desc"]))


# --------------------------------------------------------------------------- stage: prep

def _load_or_make_geom(cfg, outdir, fresh=False):
    gpath = Path(outdir) / "geom.json"
    if gpath.exists() and not fresh:
        geom = _read_json(gpath)
        if Path(geom.get("model", "")).resolve() == Path(cfg["_model_abs"]).resolve():
            return geom
        print("[prep] geom.json belongs to another model -> re-survey")
    return do_survey(Path(cfg["_model_abs"]), Path(outdir))


def cmd_prep(args):
    cfg, cfg_path, outdir = load_config(args.config)
    t0 = time.time()
    geom = _load_or_make_geom(cfg, outdir, fresh=args.fresh)
    sel = resolve_selection(cfg, geom)
    print_selection(sel)

    mech = fea_mech.launch()
    try:
        raw_imp = mech.run_python_script(fea_mech.import_script(cfg["_model_abs"]))
        setup = fea_mech.setup_script(cfg, sel["constraints"], sel["loads"], solve=False)
        raw = mech.run_python_script(setup)
    finally:
        try:
            mech.exit()
        except Exception:
            pass
    (outdir / "prep.out.txt").write_text(raw or "", encoding="utf-8")
    p = parse_out(raw)
    fails = _failures(p["steps"])
    for k, v in p["steps"].items():
        print("  %-16s %s" % (k, v))

    state = {
        "stage": "preprocessed",
        "solved": False,
        "model": cfg["_model_abs"],
        "config": str(cfg_path),
        "config_hash": _hash_config(cfg),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "selection": sel,
        "steps": p["steps"],
        "res": p["res"],
        "messages": _messages_from(p["steps"]),
        "failures": fails,
    }
    _write_json(outdir / "state.json", state)

    page = fea_report.build_front(outdir, cfg, cfg_path, geom, sel, state, p["steps"])

    print("\nprep done in %.0fs  ->  %s" % (time.time() - t0, page))
    if fails:
        print("\n!! FAILED steps (fix before solving):")
        for k, v in fails.items():
            print("   %s: %s" % (k, v))
        return 1
    print("MERGE CHECK: still NOT solved. Review %s, edit config if needed, then run:"
          " fea.py run %s" % (page.name, cfg_path.name))
    return 0


# --------------------------------------------------------------------------- stage: run

def cmd_run(args):
    cfg, cfg_path, outdir = load_config(args.config)
    state_path = Path(outdir) / "state.json"
    if not state_path.exists():
        print("!! no state.json in %s -> run `fea.py prep %s` first and get the user's OK."
              % (outdir, cfg_path.name))
        return 2
    state = _read_json(state_path)
    if state.get("config_hash") != _hash_config(cfg) and not args.force:
        print("!! config.json changed since prep (hash %s != %s)."
              % (_hash_config(cfg), state.get("config_hash")))
        print("   Re-run `fea.py prep` so the user can review the new setup, or pass --force.")
        return 2
    if state.get("stage") not in ("preprocessed", "solved"):
        print("!! unexpected state stage:", state.get("stage"))
        return 2
    geom = _load_or_make_geom(cfg, outdir)
    sel = state.get("selection") or resolve_selection(cfg, geom)

    t0 = time.time()
    mech = fea_mech.launch()
    got_rst = None
    try:
        raw_imp = mech.run_python_script(fea_mech.import_script(cfg["_model_abs"]))
        setup = fea_mech.setup_script(cfg, sel["constraints"], sel["loads"], solve=True)
        raw = mech.run_python_script(setup)
        (outdir / "run.out.txt").write_text(raw or "", encoding="utf-8")
        p = parse_out(raw)
        solved = "state=Solved" in (p["steps"].get("solve") or "")
        print("solve: %s" % p["steps"].get("solve"))
        if solved:
            try:
                files = mech.list_files()
                rsts = [f for f in files if str(f).lower().endswith(".rst")]
                if rsts:
                    fields_dir = Path(outdir) / "fields"
                    fields_dir.mkdir(exist_ok=True)
                    got = mech.download(rsts[0], target_dir=str(fields_dir), progress_bar=False)
                    g = got[0] if isinstance(got, (list, tuple)) else got
                    gp = Path(g)
                    if gp.exists():
                        target = fields_dir / "result.rst"
                        if gp.resolve() != target.resolve():
                            if target.exists():
                                target.unlink()
                            gp.replace(target)
                        got_rst = target
            except Exception:
                traceback.print_exc()
    finally:
        try:
            mech.exit()
        except Exception:
            pass

    state.update({"stage": "solved" if solved else "solve_failed", "solved": bool(solved),
                  "steps": p["steps"], "res": p["res"], "messages": _messages_from(p["steps"]),
                  "failures": _failures(p["steps"]), "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                  "rst": str(got_rst) if got_rst else state.get("rst", "")})
    _write_json(state_path, state)

    print("\nMechanical summary (raw units from result objects):")
    for typ, d in p["res"].items():
        print("  %-24s max=%s min=%s unit=%s" % (typ, d.get("max"), d.get("min"), d.get("unit")))

    if not solved:
        print("\n!! NOT SOLVED. steps:")
        for k, v in p["steps"].items():
            print("   %-16s %s" % (k, v))
        return 1

    if got_rst is None or not Path(got_rst).exists():
        print("\n!! solved but no .rst downloaded; cannot build contour fields.")
        return 1

    # ---- post-processing fields
    import fea_fields
    fld = fea_fields.read_rst(got_rst)
    fea_fields.save_fields(Path(outdir) / "fields" / "result.npz", fld)
    pk = fea_fields.peaks(fld)
    _write_json(Path(outdir) / "peaks.json", pk)

    page = fea_report.build_post(outdir, cfg, cfg_path, geom, sel, state, pk, fld, p["steps"])
    print("\nrun done in %.0fs -> %s" % (time.time() - t0, page))
    print("max disp = %.6g mm at node %s %s" % (pk["disp"]["value"], pk["disp"]["node"], pk["disp"]["xyz"]))
    print("max vm   = %.6g MPa at node %s %s" % (pk["vm"]["value"], pk["vm"]["node"], pk["vm"]["xyz"]))
    print("max p1   = %.6g MPa at node %s %s" % (pk["p1"]["value"], pk["p1"]["node"], pk["p1"]["xyz"]))
    return 0


# --------------------------------------------------------------------------- page rebuild

def cmd_page(args):
    """Rebuild the HTML page from saved state (no Mechanical, no solve)."""
    cfg, cfg_path, outdir = load_config(args.config)
    state = _read_json(Path(outdir) / "state.json")
    geom = _read_json(Path(outdir) / "geom.json")
    sel = state["selection"]
    if args.post:
        import fea_fields
        fld = fea_fields.load_fields(Path(outdir) / "fields" / "result.npz")
        pk = _read_json(Path(outdir) / "peaks.json")
        page = fea_report.build_post(outdir, cfg, cfg_path, geom, sel, state, pk, fld, state["steps"])
    else:
        page = fea_report.build_front(outdir, cfg, cfg_path, geom, sel, state, state["steps"])
    print("rebuilt ->", page)
    return 0


# --------------------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description="Generic static-structural FEA workflow (Ansys Mechanical)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("survey", help="import a STEP and list parts / faces")
    s.add_argument("model")
    s.add_argument("--out", default=None)
    s.set_defaults(fn=cmd_survey)

    p = sub.add_parser("prep", help="build setup in Mechanical (NO solve) + front review page")
    p.add_argument("config")
    p.add_argument("--fresh", action="store_true", help="re-import the model (ignore geom.json)")
    p.set_defaults(fn=cmd_prep)

    r = sub.add_parser("run", help="solve (requires confirmed prep) + post review page")
    r.add_argument("config")
    r.add_argument("--force", action="store_true", help="solve even if config changed after prep")
    r.set_defaults(fn=cmd_run)

    pg = sub.add_parser("page", help="rebuild an HTML page from saved state")
    pg.add_argument("config")
    pg.add_argument("--post", action="store_true")
    pg.set_defaults(fn=cmd_page)

    args = ap.parse_args(argv)
    try:
        rc = args.fn(args)
        return int(rc or 0)
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
