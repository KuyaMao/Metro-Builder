"""Converts the Low Poly People Pack (Ivan Yancharkin, CC BY-SA 4.0) into Metro Builder's segment-skinned people
(window.PEOPLEPACK, read by the PPL code in game/index.html).
usage: python3 -I tools/export_lowpoly_people.py <folder of .glb converted from the pack's FBX with FBX2glTF> <out.json>
Each figure: arms brought down from the A-pose, every vertex given one or two body segments (hips, torso, upper/lower leg,
foot, upper/lower arm) with a blend weight, a palette colour (skin marked so each person can have their own skin tone),
and its own joint positions, so the game can walk, sit and pedal it."""
import sys, json, base64, struct, io, math, pathlib
import numpy as np, pygltflib
from PIL import Image
src, out = pathlib.Path(sys.argv[1]), sys.argv[2]
def acc(g, blob, i):
    a = g.accessors[i]; bv = g.bufferViews[a.bufferView]; n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a.type]
    dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}[a.componentType]
    st = bv.byteStride or n * np.dtype(dt).itemsize; off = (bv.byteOffset or 0) + (a.byteOffset or 0)
    raw = np.frombuffer(blob, np.uint8, count=st * (a.count - 1) + n * np.dtype(dt).itemsize, offset=off)
    if st == n * np.dtype(dt).itemsize: return np.frombuffer(raw.tobytes(), dt).reshape(a.count, n)
    return np.stack([np.frombuffer(raw[k * st:k * st + n * np.dtype(dt).itemsize].tobytes(), dt) for k in range(a.count)])
def node_mat(n):
    if n.matrix: return np.array(n.matrix, float).reshape(4, 4).T
    T = np.eye(4); T[:3, 3] = n.translation or [0, 0, 0]; q = n.rotation or [0, 0, 0, 1]; x, y, z, w = q
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    S = np.diag(list(n.scale or [1, 1, 1]) + [1]); M = np.eye(4); M[:3, :3] = R; return T @ M @ S
def world(g, idx, parents):
    M = node_mat(g.nodes[idx]); p = parents.get(idx)
    while p is not None: M = node_mat(g.nodes[p]) @ M; p = parents.get(p)
    return M
HIP_Y = .061          # the game puts a person's hip joint at this height
P = {'c': {}, 'J': {}}
for f in sorted(src.glob('*.glb')):
    g = pygltflib.GLTF2().load(str(f)); blob = g.binary_blob()
    parents = {c: i for i, n in enumerate(g.nodes) for c in (n.children or [])}
    ni = next(i for i, n in enumerate(g.nodes) if n.mesh is not None); M = world(g, ni, parents); pr = g.meshes[g.nodes[ni].mesh].primitives[0]
    pos = acc(g, blob, pr.attributes.POSITION).astype(float); nor = acc(g, blob, pr.attributes.NORMAL).astype(float); uv = acc(g, blob, pr.attributes.TEXCOORD_0).astype(float)
    idx = acc(g, blob, pr.indices).reshape(-1).astype(np.uint32)
    pos = (M @ np.c_[pos, np.ones(len(pos))].T).T[:, :3]; nor = (M[:3, :3] @ nor.T).T; nor /= np.linalg.norm(nor, axis=1, keepdims=True) + 1e-9
    im = g.images[0]; bv = g.bufferViews[im.bufferView]; img = Image.open(io.BytesIO(blob[bv.byteOffset or 0:(bv.byteOffset or 0) + bv.byteLength])).convert('RGB'); W, Hh = img.size; px = np.asarray(img)
    cols = px[np.clip((uv[:, 1] % 1) * Hh, 0, Hh - 1).astype(int), np.clip((uv[:, 0] % 1) * W, 0, W - 1).astype(int)] / 255.
    mn = pos.min(0); H = pos[:, 1].max() - mn[1]; pos[:, 1] -= mn[1]; pos[:, 0] -= (pos[:, 0].max() + pos[:, 0].min()) / 2; pos[:, 2] -= (pos[:, 2].max() + pos[:, 2].min()) / 2
    X, Y = pos[:, 0] / H, pos[:, 1] / H
    # crotch: the lowest height where the two legs have joined (no gap at the middle)
    crotch = .46   # human proportions (the pack's legs touch, so the gap cannot be measured)
    # hands: the farthest points out to each side below the shoulders (A-pose)
    seg = np.full((len(pos), 3), [1., 1., 1.]); J = {}
    side_pose = {}
    for s in (1, -1):
        m = (X * s > 0) & (Y > .35) & (Y < .78)
        k = np.argmax(np.where(m, np.abs(X), -1)); T = np.array([abs(X[k]), Y[k]])
        S = np.array([.105, .81]); d = T - S; L = np.linalg.norm(d); u = d / L
        v = np.c_[np.abs(X), Y] - S; t = (v @ u) / L; perp = np.abs(v[:, 0] * u[1] - v[:, 1] * u[0])
        arm = (X * s > .02) & (((t > .03) & (t < 1.15) & (perp < .06)) | ((np.abs(X) > .19) & (Y > .42)))
        side_pose[s] = (S, T, L, arm, t)
    for s, (S, T, L, arm, t) in side_pose.items():
        up, lo = (8, 9) if s > 0 else (10, 11)
        tt = t[arm]; a = np.where(tt < .47, up, lo).astype(float); b = a.copy(); w = np.ones(len(tt))
        e = np.abs(tt - .47) < .05; b[e] = np.where(tt[e] < .47, lo, up); w[e] = .5 + np.abs(tt[e] - .47) / .1
        sh = tt < .12; b[sh] = 1; w[sh] = np.clip(tt[sh] / .12, .3, 1)
        seg[arm] = np.c_[a, b, w]
        # bring the arm down beside the body (a little out from the hip)
        ang = math.atan2(T[0] - S[0], -(T[1] - S[1])) - .1; c, sn = math.cos(-ang * s), math.sin(-ang * s)
        Sx = np.array([S[0] * s * H, S[1] * H]); q = pos[arm][:, :2] - Sx; wgt = np.where(seg[arm][:, 0] == 1, 0, 1)
        rot = np.c_[q[:, 0] * c - q[:, 1] * sn, q[:, 0] * sn + q[:, 1] * c]; pos[arm, 0] = Sx[0] + rot[:, 0]; pos[arm, 1] = Sx[1] + rot[:, 1]
        n2 = nor[arm][:, :2]; nor[arm, 0] = n2[:, 0] * c - n2[:, 1] * sn; nor[arm, 1] = n2[:, 0] * sn + n2[:, 1] * c
        if s > 0: J['sh'] = [S[0] * H, S[1] * H, float(pos[arm & (t < .1), 2].mean() if (arm & (t < .1)).any() else 0)]; J['el'] = [S[0] * H + .01 * H, (S[1] - L * .47) * H, J['sh'][2]]
    X, Y = pos[:, 0] / H, pos[:, 1] / H
    legs = (Y < crotch + .02) & (seg[:, 0] == 1)
    for s, base in ((1, 2), (-1, 5)):
        m = legs & (X * s >= 0); y = Y[m]
        a = np.where(y > .285, base, np.where(y > .055, base + 1, base + 2)).astype(float); b = a.copy(); w = np.ones(len(y))
        e = np.abs(y - .285) < .025; b[e] = np.where(y[e] > .285, base + 1, base); w[e] = .5 + np.abs(y[e] - .285) / .05
        e = np.abs(y - .055) < .015; b[e] = np.where(y[e] > .055, base + 2, base + 1); w[e] = .5 + np.abs(y[e] - .055) / .03
        hp = y > crotch - .05; b[hp] = 0; w[hp] = np.clip(1 - (y[hp] - (crotch - .05)) / .07, .25, 1)
        seg[m] = np.c_[a, b, w]
    hips = (seg[:, 0] == 1) & (Y < .56); seg[hips] = np.c_[np.zeros(hips.sum()), np.ones(hips.sum()), np.clip((.56 - Y[hips]) / .08, 0, 1)]
    lx = float(np.abs(X[legs & (Y > .3) & (Y < .42)]).mean() if (legs & (Y > .3) & (Y < .42)).any() else .05)
    zc = lambda yy: float(pos[np.abs(Y - yy) < .02, 2].mean())
    J['hip'] = [lx * H, (crotch + .03) * H, zc(crotch)]; J['knee'] = [lx * .95 * H, .285 * H, zc(.285)]; J['ank'] = [lx * .9 * H, .055 * H, zc(.06) - .005 * H]; J['ty'] = (crotch + .1) * H
    # scale so the hip sits where the game expects it
    k = HIP_Y / J['hip'][1]; pos *= k; J = {q: ([v * k for v in J[q]] if isinstance(J[q], list) else J[q] * k) for q in J}
    # palette, with the face colour (and anything that matches it) marked as skin
    face = (pos[:, 1] / (H * k) > .87) & (pos[:, 1] / (H * k) < .93) & (pos[:, 2] > 0)
    qc = np.round(cols * 255).astype(int); keys = [tuple(c) for c in qc]
    from collections import Counter
    fc = Counter(keys[i] for i in np.where(face)[0]).most_common(1); skin = {fc[0][0]} if fc else set()
    # recolourable parts, so each person dresses differently: the main colour of the hair (2), the top (3) and the bottom (4);
    # small details (eyes, buttons, belts, shoes, second colours) keep the pack's own colours
    Yn = pos[:, 1] / (H * k); vc = np.array([1 if kk in skin else 0 for kk in keys])
    armv = seg[:, 0] >= 8
    regions = ((2, (Yn > .86)), (3, ((Yn > crotch + .03) & (Yn <= .86)) | armv), (4, (Yn > .07) & (Yn <= crotch + .03) & ~armv))
    for cl, m in regions:
        m = m & (vc == 0)
        if not m.any(): continue
        dom = Counter(keys[i] for i in np.where(m)[0]).most_common(1)[0][0]
        if cl == 3 and dom in skin: continue
        vc[m & np.array([kk == dom for kk in keys])] = cl
    pal = []; pidx = {}; pi = []
    for i, kk in enumerate(keys):
        key = (kk, int(vc[i]))
        if key not in pidx: pidx[key] = len(pal); c = [x / 255 for x in kk]; pal.append([c[0] ** 2.2, c[1] ** 2.2, c[2] ** 2.2, int(vc[i])])
        pi.append(pidx[key])
    mn3, mx3 = pos.min(0), pos.max(0); buf = bytearray()
    for i in range(len(pos)):
        q = [int(round((pos[i, j] - mn3[j]) / (mx3[j] - mn3[j] + 1e-9) * 65535)) - 32768 for j in range(3)]
        buf += struct.pack('<3h3bBBBBx', *q, *[int(round(x * 127)) for x in nor[i]], pi[i], int(seg[i, 0]), int(seg[i, 1]), int(round(np.clip(seg[i, 2], 0, 1) * 255)))
    nm = f.stem.split('_'); cid = ('w' if nm[0] == 'female' else 'm') + 'L' + nm[1] + nm[2]
    P['c'][cid] = {'n': len(pos), 'v': base64.b64encode(bytes(buf)).decode(), 'i': base64.b64encode(idx.astype(np.uint16).tobytes()).decode(), 'mn': mn3.tolist(), 'mx': mx3.tolist(), 'pal': pal}
    P['J'][cid] = J
    print(cid, len(pos), 'verts', 'crotch %.2f' % crotch, 'height %.3f' % (H * k))
json.dump(P, open(out, 'w'))
