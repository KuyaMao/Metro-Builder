"""Kenney Watercraft Pack (CC0) -> Metro Builder boat models: each face takes its colour from the pack's palette texture,
faces are grouped by colour, positions in metres (Y up, bow towards +Z). Writes game/boatpack.json, merged into modelpack.js."""
import trimesh, numpy as np, json, sys, pathlib
SRC = pathlib.Path('/home/claude/assets/kenney/kenney_watercraft-pack/Models/GLB format')
NAMES = ['boat-sail-a', 'boat-sail-b', 'boat-speed-a', 'boat-speed-e', 'boat-fishing-small', 'boat-row-large', 'boat-house-a', 'boat-tug-a', 'buoy', 'buoy-flag']
out = {}
for n in NAMES:
    sc = trimesh.load(SRC / f'{n}.glb'); groups = {}
    for name, geo in sc.geometry.items():
        T = sc.graph.get(name)[0] if name in sc.graph.nodes else np.eye(4)
        for node in sc.graph.nodes_geometry:
            M, gname = sc.graph[node]
            if gname != name: continue
            v = trimesh.transformations.transform_points(geo.vertices, M); f = geo.faces
            img = geo.visual.material.baseColorTexture if hasattr(geo.visual.material, 'baseColorTexture') else geo.visual.material.image
            arr = np.asarray(img.convert('RGB')); H, W = arr.shape[:2]; uv = geo.visual.uv
            fac = getattr(geo.visual.material, 'baseColorFactor', None)
            for tri in f:
                u, w = uv[tri].mean(0); c = arr[int((1 - w % 1) * (H - 1)), int((u % 1) * (W - 1))]
                if fac is not None: c = (c * (np.array(fac[:3]) / (255 if max(fac[:3]) > 1 else 1))).astype(int)
                key = '%02x%02x%02x' % tuple(int(x) for x in c)
                groups.setdefault(key, []).extend(np.round(v[tri].reshape(-1), 4).tolist())
    b = np.array([p for g in groups.values() for p in g]).reshape(-1, 3)
    mn, mx = b.min(0), b.max(0)
    out['w_' + n.replace('-', '_')] = {'g': [{'c': int(k, 16), 'p': p} for k, p in groups.items()], 'b': np.round(np.concatenate([mn, mx]), 3).tolist()}
    print(n, len(groups), 'colours', len(b) // 3, 'tris', np.round(mx - mn, 2))
json.dump(out, open('/home/claude/metro-builder/game/boatpack.json', 'w'), separators=(',', ':'))
print('size', pathlib.Path('/home/claude/metro-builder/game/boatpack.json').stat().st_size // 1024, 'KB')
