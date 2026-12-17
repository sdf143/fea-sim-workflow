"""Field extraction for the fea-sim-workflow toolkit (host side, numpy/scipy-free).

Reads a Mechanical .rst (binary result file) with ansys-mapdl-reader and returns
surface-node fields in engineering units:

    pts   (n,3) mm           coordinates of surface nodes
    faces (m,3) int          triangles into pts
    U     (n,)  mm           displacement magnitude
    uv    (n,3) mm           displacement vector (global XYZ)
    vm    (n,)  MPa          von Mises equivalent stress
    p1    (n,)  MPa          maximum principal stress (largest eigenvalue)
    p3    (n,)  MPa          minimum principal stress (smallest eigenvalue)
    nnum  (n,)  int          ANSYS node number of each surface node

Units: the .rst stores metres and Pascals; we convert x1000 / /1e6.
"""
from __future__ import annotations

import numpy as np

SOLID_TYPES = (185, 186, 187)


def _lookup(table_ids, values, want):
    """Row-index of `want` node ids inside table_ids (order-insensitive)."""
    order = np.argsort(table_ids)
    sid = np.asarray(table_ids)[order]
    pos = np.searchsorted(sid, want)
    pos = np.clip(pos, 0, len(sid) - 1)
    ok = sid[pos] == want
    out = np.full((len(want),) + values.shape[1:], np.nan, dtype=float)
    out[ok] = values[order][pos[ok]]
    return out


def read_rst(rst_path, solid_types=SOLID_TYPES):
    from ansys.mapdl.reader import read_binary

    res = read_binary(str(rst_path))
    grid = res.grid
    ety = np.asarray(grid.cell_data["ansys_elem_type_num"]).ravel()
    mask = np.isin(ety, solid_types)
    if not mask.any():
        raise ValueError("no solid elements (%s) found in %s" % (solid_types, rst_path))
    solid = grid.extract_cells(np.nonzero(mask)[0])
    surf = solid.extract_surface(pass_pointid=True)
    # extract_surface gives a mix of triangles and QUADS (6220 quads + 1160 tris for a
    # typical tet/hex mesh).  Triangulate first, otherwise reshaping .faces as 4-wide
    # rows corrupts the connectivity (jagged / noisy contour plots).
    surf = surf.triangulate()

    pts = np.asarray(surf.points, dtype=float) * 1000.0
    fa = np.asarray(surf.faces)
    if len(fa) % 4 == 0 and len(fa) and int(fa[0]) == 3:
        faces = fa.reshape(-1, 4)[:, 1:4].astype(np.int64)
    else:
        raise ValueError("surface triangulation did not yield pure triangles (len=%d)" % len(fa))
    nnum = np.asarray(surf.point_data["ansys_node_num"]).astype(np.int64).ravel()

    dids, du = res.nodal_solution(0)
    dids = np.asarray(dids).astype(np.int64).ravel()
    du = np.asarray(du, dtype=float)
    U3 = _lookup(dids, du, nnum) * 1000.0
    U = np.linalg.norm(U3, axis=1)

    sids, st = res.nodal_stress(0)
    sids = np.asarray(sids).astype(np.int64).ravel()
    st = np.asarray(st, dtype=float)
    s = _lookup(sids, st, nnum) / 1e6  # [sx, sy, sz, sxy, syz, szx] MPa
    sx, sy, sz, sxy, syz, szx = (s[:, 0], s[:, 1], s[:, 2], s[:, 3], s[:, 4], s[:, 5])
    vm = np.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2)
                 + 3.0 * (sxy ** 2 + syz ** 2 + szx ** 2))
    ten = np.zeros((len(s), 3, 3))
    ten[:, 0, 0] = sx; ten[:, 1, 1] = sy; ten[:, 2, 2] = sz
    ten[:, 0, 1] = ten[:, 1, 0] = sxy
    ten[:, 1, 2] = ten[:, 2, 1] = syz
    ten[:, 0, 2] = ten[:, 2, 0] = szx
    ev = np.linalg.eigvalsh(ten)
    p1 = ev[:, 2]
    p3 = ev[:, 0]

    return {"pts": pts, "faces": faces, "U": U, "uv": U3, "vm": vm, "p1": p1, "p3": p3,
            "nnum": nnum}


def save_fields(path, f):
    np.savez_compressed(str(path), pts=f["pts"], faces=f["faces"], U=f["U"], uv=f["uv"],
                        vm=f["vm"], p1=f["p1"], p3=f["p3"], nnum=f["nnum"])


def load_fields(path):
    z = np.load(str(path))
    return {k: z[k] for k in ("pts", "faces", "U", "uv", "vm", "p1", "p3", "nnum")}


def _peak(x, vec=None):
    i = int(np.argmax(x))
    d = {"value": float(x[i]), "node": int(vec["nnum"][i]) if vec is not None else None,
         "xyz": [float(v) for v in vec["pts"][i]]}
    if vec is not None and "uv" in vec:
        d["vec"] = [float(v) for v in vec["uv"][i]]
    return d


def peaks(fields):
    """Peaks + distribution summary of one solved field set (keys per config.outputs)."""
    out = {}
    v = fields["vm"]
    out["disp"] = _peak(fields["U"], fields)
    out["vm"] = _peak(v, fields)
    out["p1"] = _peak(fields["p1"], fields)
    out["p1_min"] = _peak(-fields["p1"], fields)
    out["p1_min"]["value"] = float(fields["p1"].min())
    out["p3_max"] = _peak(fields["p3"], fields)
    out["p3_min"] = {"value": float(fields["p3"].min()), "node": None, "xyz": None}
    out["surface"] = {
        "nodes": int(len(v)),
        "vm_p50": float(np.percentile(v, 50)),
        "vm_p99": float(np.percentile(v, 99)),
        "vm_p995": float(np.percentile(v, 99.5)),
        "vm_p999": float(np.percentile(v, 99.9)),
        "U_p50": float(np.percentile(fields["U"], 50)),
        "U_p995": float(np.percentile(fields["U"], 99.5)),
    }
    return out


def polydata(fields):
    import pyvista as pv

    pts = np.asarray(fields["pts"], dtype=float)
    faces = np.asarray(fields["faces"], dtype=np.int64)
    conn = np.hstack([np.full((len(faces), 1), 3, dtype=np.int64), faces]).ravel()
    m = pv.PolyData(pts, conn)
    m.point_data["U"] = np.asarray(fields["U"], dtype=float)
    m.point_data["vm"] = np.asarray(fields["vm"], dtype=float)
    m.point_data["p1"] = np.asarray(fields["p1"], dtype=float)
    m.point_data["p3"] = np.asarray(fields["p3"], dtype=float)
    if "uv" in fields:
        m.point_data["uv"] = np.asarray(fields["uv"], dtype=float)
    return m
