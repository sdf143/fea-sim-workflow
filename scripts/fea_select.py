"""Face-selection mini-language for the fea-sim-workflow toolkit.

`geom` is the dict written to <outdir>/geom.json by `fea.py survey` / `fea.py prep`:

    {"model": "...step",
     "parts": {"rodA": {"volume_mm3": 1234.5,
                        "bbox_min": [x, y, z], "bbox_max": [x, y, z],
                        "faces": [{"id": 50, "type": "Plane", "area": 400.0,
                                   "c": [x, y, z], "r": null}, ...]}}}

`bbox_*` is the bounding box of face centroids (not the exact solid bbox); it is good
enough to find a beam's long axis, which is what the `end` rule needs.
"""
from __future__ import annotations

import math

SURFACES = ("Plane", "Cylinder", "Cone", "Sphere", "Torus", "BSpline", "Other")


def _faces(geom, part):
    if part not in geom["parts"]:
        raise KeyError(
            "unknown part %r (parts available: %s)" % (part, ", ".join(sorted(geom["parts"])))
        )
    return geom["parts"][part]["faces"]


def _surf_ok(f, surface):
    if not surface or surface == "any":
        return True
    return f["type"].lower() == surface.lower()


def _fmt_face(f):
    c = f["c"]
    return "face %d (%s, A=%.1f mm2, c=(%.1f, %.1f, %.1f))" % (
        f["id"], f["type"], f["area"], c[0], c[1], c[2])


def _dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def _take(fs, n, rule):
    """Sort by rule['sort'] (already ordered) and take n (default 1)."""
    n = int(rule.get("n", 1))
    if n <= 0:
        return fs
    return fs[:n]


def resolve(rule, geom):
    """Evaluate one select rule. Returns {'faces': [...], 'desc': '...'}."""
    if not isinstance(rule, dict):
        raise ValueError("select rule must be an object, got %r" % (rule,))
    t = rule.get("type")
    part = rule.get("part")

    if t == "all":
        fs = list(_faces(geom, part))
        return {"faces": fs, "desc": "all %d faces of part %s" % (len(fs), part)}

    if t == "ids":
        ids = [int(x) for x in rule["ids"]]
        by_id = {f["id"]: f for f in _faces(geom, part)}
        missing = [i for i in ids if i not in by_id]
        if missing:
            raise ValueError(
                "face id(s) %s not found on part %s (available ids: %s)"
                % (missing, part, sorted(by_id)[:60])
            )
        fs = [by_id[i] for i in ids]
        return {"faces": fs, "desc": "explicit face ids %s on part %s" % (ids, part)}

    if t == "end":
        # End face of an elongated part: among PLANAR faces pick the one whose
        # centroid projects to the max (or min) along the part's long axis.
        # Do NOT filter by normal direction: oblique beams (scheme D) have no
        # axis-aligned normals, yet the centroid-projection rule still works.
        fs = [f for f in _faces(geom, part) if f["type"] == "Plane"]
        if not fs:
            raise ValueError("part %s has no planar faces for an 'end' selection" % part)
        axis = rule.get("axis", "auto")
        if axis == "auto":
            lo = geom["parts"][part]["bbox_min"]
            hi = geom["parts"][part]["bbox_max"]
            ext = [hi[i] - lo[i] for i in range(3)]
            axis = ext.index(max(ext))
        axis = int(axis)
        side = rule.get("side", "min")
        fs.sort(key=lambda f: f["c"][axis])
        f = fs[0] if side == "min" else fs[-1]
        desc = ("end face: planar face of %s with %s centroid projection on axis %s "
                "-> %s" % (part, side, "XYZ"[axis], _fmt_face(f)))
        return {"faces": [f], "desc": desc}

    if t == "largest" or t == "smallest":
        surface = rule.get("surface", "any")
        fs = [f for f in _faces(geom, part) if _surf_ok(f, surface)]
        fs.sort(key=lambda f: f["area"], reverse=(t == "largest"))
        fs = _take(fs, rule.get("n", 1), rule)
        if not fs:
            raise ValueError("no faces matched %r" % (rule,))
        return {"faces": fs,
                "desc": "%s %d %s face(s) of %s by area: %s"
                        % (t, len(fs), surface, part, ", ".join(str(f["id"]) for f in fs))}

    if t == "near":
        point = rule["point"]
        surface = rule.get("surface", "any")
        fs = [f for f in _faces(geom, part) if _surf_ok(f, surface)]
        fs.sort(key=lambda f: _dist(f["c"], point))
        fs = _take(fs, rule.get("n", 1), rule)
        if not fs:
            raise ValueError("no faces matched %r" % (rule,))
        return {"faces": fs,
                "desc": "nearest %d %s face(s) of %s to point %s: %s"
                        % (len(fs), surface, part, point, ", ".join(str(f["id"]) for f in fs))}

    if t == "box":
        lo = rule["min"]; hi = rule["max"]
        surface = rule.get("surface", "any")
        fs = [f for f in _faces(geom, part)
              if _surf_ok(f, surface)
              and all(lo[i] - 1e-6 <= f["c"][i] <= hi[i] + 1e-6 for i in range(3))]
        if rule.get("n"):
            fs.sort(key=lambda f: f["area"], reverse=True)
            fs = fs[:int(rule["n"])]
        if not fs:
            raise ValueError("no face centroid inside box %s..%s" % (lo, hi))
        return {"faces": fs,
                "desc": "%d %s face(s) of %s with centroid in box %s..%s: %s"
                        % (len(fs), surface, part, lo, hi, ", ".join(str(f["id"]) for f in fs))}

    raise ValueError("unknown select type %r (use: end | largest | smallest | near | box | ids | all)" % (t,))


def resolve_list(rules, geom, what="select"):
    out = []
    for i, r in enumerate(rules or []):
        if "select" in r:
            sel = r["select"]
        elif "rule" in r:
            sel = r["rule"]
        else:
            raise ValueError("%s[%d] has no 'select' rule" % (what, i))
        res = resolve(sel, geom)
        out.append({"rule": sel, "rule_desc": res["desc"], "faces": res["faces"],
                    "ids": [f["id"] for f in res["faces"]]})
    return out
