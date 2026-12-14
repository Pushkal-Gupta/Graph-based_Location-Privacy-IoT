"""Larger Beijing graph (full OSM bbox 39.8-40.1N, 116.2-116.5E, no crop) for the
scalability study, plus T-Drive map-matched onto it. Reuses the cached raw OSM
graph; writes bjl_graph_* and device_locations_tdrive_large.csv (new files only)."""
import os, sys, json, csv, glob
import numpy as np, osmnx as ox
from pyproj import Transformer
from scipy.spatial import cKDTree
import build_real_graph as B
import process_tdrive as PT

OUT = B._OUT
tol = int(sys.argv[1]) if len(sys.argv) > 1 else 50
Gp = B._get_raw_projected(None)
Gc = ox.consolidate_intersections(Gp, tolerance=tol, rebuild_graph=True,
                                  dead_ends=True, reconnect_edges=True)
UG = ox.convert.to_undirected(Gc)
import networkx as nx
UG = UG.subgraph(max(nx.connected_components(UG), key=len)).copy()
crs = Gc.graph["crs"]; Gll = ox.project_graph(Gc, to_latlong=True)
ids = list(UG.nodes()); m = {o: str(i) for i, o in enumerate(ids)}
nodes = [{"id": m[o], "x": float(Gll.nodes[o]["x"]), "y": float(Gll.nodes[o]["y"])} for o in ids]
utm = np.array([[Gc.nodes[o]["x"], Gc.nodes[o]["y"]] for o in ids])
edges, seen = [], set()
for u, v, dd in UG.edges(data=True):
    a, b = m[u], m[v]
    if a == b or (min(a, b), max(a, b)) in seen: continue
    seen.add((min(a, b), max(a, b)))
    L = float(dd.get("length", 0.0)) or float(np.linalg.norm(utm[int(a)] - utm[int(b)]))
    edges.append({"source": a, "target": b, "distance": round(L, 2), "travel_time": int(L / 1.4)})
json.dump(nodes, open(os.path.join(OUT, "bjl_graph_nodes.json"), "w"))
json.dump(edges, open(os.path.join(OUT, "bjl_graph_edges.json"), "w"))
np.save(os.path.join(OUT, "bjl_graph_nodes_utm.npy"), utm)
json.dump({"bbox": [B.MIN_LAT, B.MAX_LAT, B.MIN_LON, B.MAX_LON], "utm_crs": str(crs),
           "n_nodes": len(nodes), "n_edges": len(edges), "consolidate_tolerance_m": tol},
          open(os.path.join(OUT, "bjl_graph_meta.json"), "w"), indent=2)
print("graph:", len(nodes), "nodes", len(edges), "edges", flush=True)

# map-match T-Drive (full bbox)
tree = cKDTree(utm); to_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
txts = sorted(glob.glob(os.path.join(PT.ensure_extracted(), "**", "*.txt"), recursive=True))
n = 0
with open(os.path.join(OUT, "device_locations_tdrive_large.csv"), "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["user_id", "location_id", "date", "time"])
    for path in txts:
        taxi = os.path.splitext(os.path.basename(path))[0]; rows = []
        with open(path) as f:
            for line in f:
                p = line.strip().split(",")
                if len(p) < 4 or " " not in p[1]: continue
                try: lon, lat = float(p[2]), float(p[3])
                except ValueError: continue
                if B.MIN_LAT <= lat <= B.MAX_LAT and B.MIN_LON <= lon <= B.MAX_LON:
                    rows.append((p[1].strip(), lon, lat))
        if not rows: continue
        rows.sort()
        ex, ey = to_utm.transform(np.array([r[1] for r in rows]), np.array([r[2] for r in rows]))
        dist, idx = tree.query(np.column_stack([ex, ey]))
        for r, j, dd in zip(rows, idx, dist):
            if dd > 200: continue                      # off-network points
            dte, tme = r[0].split(" ", 1); w.writerow([taxi, nodes[j]["id"], dte, tme]); n += 1
print("tdrive_large rows:", n)
