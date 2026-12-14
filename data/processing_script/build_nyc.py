"""Third city: Manhattan drive network (OSM via OSMnx, consolidated at 50 m) and the
Foursquare NYC check-ins (Yang et al., IEEE TSMC 2015) snapped to it.
Writes nyc_graph_* and device_locations_nyc.csv (user_id, location_id, date, time),
with local time = UTC + the record's timezone offset."""
import os, json, csv
from datetime import datetime, timedelta
import numpy as np, osmnx as ox, networkx as nx
from pyproj import Transformer
from scipy.spatial import cKDTree

H = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(H, "..", "processed_data")
RAW = os.path.join(H, "..", "original_data", "foursquare", "dataset_tsmc2014", "dataset_TSMC2014_NYC.txt")
import sys
TOL = int(sys.argv[1]) if len(sys.argv) > 1 else 15
BBOX = (-74.02, 40.70, -73.93, 40.80)            # west, south, east, north (Manhattan)
cache = os.path.join(OUT, "_nyc_drive_raw.graphml")
if os.path.exists(cache): G = ox.load_graphml(cache)
else:
    G = ox.graph_from_bbox(BBOX, network_type="drive", simplify=True, retain_all=False)
    ox.save_graphml(G, cache)
print("raw", G.number_of_nodes(), flush=True)
Gp = ox.project_graph(G)
Gc = ox.consolidate_intersections(Gp, tolerance=TOL, rebuild_graph=True, dead_ends=True, reconnect_edges=True)
UG = ox.convert.to_undirected(Gc)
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
json.dump(nodes, open(os.path.join(OUT, "nyc_graph_nodes.json"), "w"))
json.dump(edges, open(os.path.join(OUT, "nyc_graph_edges.json"), "w"))
np.save(os.path.join(OUT, "nyc_graph_nodes_utm.npy"), utm)
json.dump({"bbox": BBOX, "utm_crs": str(crs), "n_nodes": len(nodes), "n_edges": len(edges),
           "consolidate_tolerance_m": TOL}, open(os.path.join(OUT, "nyc_graph_meta.json"), "w"), indent=2)
print("graph", len(nodes), "nodes", len(edges), "edges", flush=True)
tree = cKDTree(utm); tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
rows = []
with open(RAW, encoding="latin-1") as f:
    for line in f:
        p = line.rstrip("\n").split("\t")
        if len(p) < 8: continue
        lat, lon = float(p[4]), float(p[5])
        if not (BBOX[1] <= lat <= BBOX[3] and BBOX[0] <= lon <= BBOX[2]): continue
        t = datetime.strptime(p[7], "%a %b %d %H:%M:%S +0000 %Y") + timedelta(minutes=int(p[6]))
        rows.append((p[0], lon, lat, t))
ex, ey = tr.transform(np.array([r[1] for r in rows]), np.array([r[2] for r in rows]))
dist, idx = tree.query(np.column_stack([ex, ey]))
rows = sorted(zip(rows, idx, dist), key=lambda z: (z[0][0], z[0][3]))
n = 0
with open(os.path.join(OUT, "device_locations_nyc.csv"), "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["user_id", "location_id", "date", "time"])
    for r, j, dd in rows:
        if dd > 300: continue
        w.writerow([r[0], nodes[j]["id"], r[3].strftime("%Y-%m-%d"), r[3].strftime("%H:%M:%S")]); n += 1
print("checkins", n, "users", len({r[0][0] for r in rows}))
