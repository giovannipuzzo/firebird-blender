"""Firebird V2 — coupé inspiré de la Pontiac Firebird Trans Am GTA 3e génération (1987-1990). Sans logo.

Blender -b --factory-startup --python firebird_v2.py -- <dossier> [apercu|hd] [vue1,vue2,...]
Axes : X = avant, Y = côté gauche, Z = haut, mètres. Empattement 2,565 m, largeur 1,84 m, longueur 4,9 m.
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import kit_modelisation as K
import studio_rendu as S

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else os.getcwd()
MODE = argv[1] if len(argv) > 1 else "apercu"
VUES = argv[2].split(",") if len(argv) > 2 else ["avant", "arriere", "profil"]

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
BLEND = "firebird_v2_noir.blend" if "noir" in argv else "firebird_v2.blend"
scene = bpy.context.scene
scene.name = "Firebird_V2"
coll = K.collection("Firebird_V2")

# =========================================================== matériaux
NOIR = "noir" in argv                      # peinture noire au lieu du rouge
RED = (0.40, 0.006, 0.008)


def nodes_of(m):
    nt = m.node_tree
    nt.nodes.clear()
    return nt, nt.nodes.new


def paint_material(name):
    """Peinture vernie ; les faces vues de dos (intérieur de la coque) deviennent une garniture sombre."""
    if NOIR:
        m = K.preset(name, "peinture", (0.003, 0.003, 0.0035), metallic=0.2, roughness=0.16)
    else:
        m = K.preset(name, "peinture", RED)
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    dark = nt.nodes.new('ShaderNodeBsdfPrincipled')
    dark.inputs["Base Color"].default_value = (0.012, 0.012, 0.013, 1)
    dark.inputs["Roughness"].default_value = 0.8
    geo, mix = nt.nodes.new('ShaderNodeNewGeometry'), nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(geo.outputs['Backfacing'], mix.inputs[0])
    nt.links.new(bsdf.outputs[0], mix.inputs[1])
    nt.links.new(dark.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


def glass_material(name, tint, reflect=0.06):
    """Vitrage mince : transparent teinté + reflet selon l'angle (identique des deux côtés)."""
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    nt, new = nodes_of(m)
    out, mix = new('ShaderNodeOutputMaterial'), new('ShaderNodeMixShader')
    tr, gl = new('ShaderNodeBsdfTransparent'), new('ShaderNodeBsdfGlossy')
    lw, pw = new('ShaderNodeLayerWeight'), new('ShaderNodeMath')
    mul, add = new('ShaderNodeMath'), new('ShaderNodeMath')
    tr.inputs[0].default_value = (*tint, 1)
    gl.inputs['Roughness'].default_value = 0.015
    lw.inputs['Blend'].default_value = 0.5
    pw.operation, mul.operation, add.operation = 'POWER', 'MULTIPLY', 'ADD'
    nt.links.new(lw.outputs['Facing'], pw.inputs[0])
    pw.inputs[1].default_value = 4.0
    nt.links.new(pw.outputs[0], mul.inputs[0])
    mul.inputs[1].default_value = 0.35
    nt.links.new(mul.outputs[0], add.inputs[0])
    add.inputs[1].default_value = reflect
    nt.links.new(add.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(gl.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    m.diffuse_color = (0.05, 0.07, 0.08, 0.5)
    return m


P = "F2_"
M = {
    "peinture": paint_material(P + ("Peinture_Noire" if NOIR else "Peinture_Rouge")),
    "vitre": glass_material(P + "Vitre", (0.46, 0.53, 0.55), 0.035),
    "toit": glass_material(P + "Vitre_ToitT", (0.05, 0.058, 0.065), 0.05),
    "noir": K.preset(P + "Noir_Satin", "noir_satin"),
    "dessous": K.preset(P + "Soubassement", "plastique"),
    "passage": K.preset(P + "Passage_Roue", "plastique", roughness=0.95, color=(0.008, 0.008, 0.008)),
    "joint": K.preset(P + "Joint", "joint"),
    "gomme": K.preset(P + "Caoutchouc_Joint", "noir_satin", roughness=0.35),
    "pneu": K.preset(P + "Pneu", "caoutchouc", roughness=0.72),
    "or": K.material(P + "Jante_Or", (0.62, 0.40, 0.11), metallic=1.0, roughness=0.26),
    "alu": K.preset(P + "Alu_Poli", "alu", roughness=0.12),
    "alu_s": K.preset(P + "Alu_Sombre", "alu_sombre"),
    "acier": K.preset(P + "Acier", "acier"),
    "chrome": K.preset(P + "Chrome", "chrome"),
    "miroir": K.material(P + "Miroir", (0.8, 0.82, 0.85), metallic=1.0, roughness=0.02),
    "rouge": K.material(P + "Feu_Rouge", (0.35, 0.0, 0.0), roughness=0.08, emission=(1.0, 0.015, 0.008), strength=1.1),
    "rouge_v": K.material(P + "Cabochon_Rouge", (0.45, 0.0, 0.0), roughness=0.06, emission=(1.0, 0.02, 0.01), strength=2.2),
    "ambre": K.material(P + "Feu_Ambre", (0.75, 0.28, 0.0), roughness=0.08, emission=(1.0, 0.3, 0.0), strength=0.22),
    "brouill": K.material(P + "Antibrouillard", (0.36, 0.37, 0.36), metallic=0.85, roughness=0.07,
                          emission=(1.0, 0.9, 0.65), strength=0.04),
    "plaque": K.material(P + "Plaque", (0.75, 0.75, 0.72), roughness=0.35),
    "cuir": K.material(P + "Cuir_Gris", (0.17, 0.16, 0.15), roughness=0.5),
    "cuir_c": K.material(P + "Cuir_Clair", (0.36, 0.34, 0.30), roughness=0.6),
    "habillage": K.material(P + "Habillage", (0.018, 0.018, 0.02), roughness=0.7),
}
SLOTS = ["peinture", "vitre", "toit", "noir", "dessous", "passage", "joint"]
SI = {k: i for i, k in enumerate(SLOTS)}

# =========================================================== carrosserie
# x, demi-largeur, bas, ceinture, haut, demi-larg. haute, bossage, flèche en plan (nez/poupe), avancée du haut
ST = [
    (2.462, .60, .385, .470, .474, .44, .000, .085, 0),
    (2.450, .71, .345, .488, .493, .51, .000, .095, 0),
    (2.425, .78, .255, .522, .527, .56, .000, .095, 0),
    (2.365, .835, .170, .557, .563, .59, .004, .080, 0),
    (2.22, .878, .150, .606, .612, .62, .008, .048, 0),
    (2.05, .897, .150, .648, .655, .64, .012, .022, 0),
    (1.80, .908, .155, .700, .706, .65, .018, 0, 0),
    (1.55, .916, .155, .742, .748, .655, .022, 0, 0),
    (1.24, .920, .155, .782, .788, .66, .026, 0, 0),
    (0.95, .915, .155, .815, .823, .662, .022, 0, 0),
    (0.76, .908, .150, .832, .845, .668, .014, 0, 0),
    (0.45, .902, .150, .848, 1.008, .636, 0, 0, 0),
    (0.15, .900, .150, .860, 1.168, .606, 0, 0, 0),
    (-0.06, .900, .150, .868, 1.250, .586, 0, 0, 0),
    (-0.11, .900, .150, .870, 1.258, .580, 0, 0, 0),
    (-0.34, .901, .150, .880, 1.272, .576, 0, 0, 0),
    (-0.575, .905, .150, .890, 1.265, .573, 0, 0, 0),
    (-0.655, .907, .150, .893, 1.260, .570, 0, 0, .065),
    (-0.73, .909, .150, .896, 1.250, .569, 0, 0, .025),
    (-0.90, .913, .155, .903, 1.224, .567, 0, 0, 0),
    (-1.10, .916, .155, .912, 1.182, .565, 0, 0, 0),
    (-1.325, .919, .160, .922, 1.124, .566, 0, 0, 0),
    (-1.55, .917, .170, .932, 1.056, .578, 0, 0, 0),
    (-1.78, .909, .190, .942, .988, .612, 0, 0, 0),
    (-2.02, .899, .220, .950, .972, .650, 0, 0, 0),
    (-2.22, .889, .245, .956, .972, .668, 0, -.012, 0),
    (-2.36, .877, .272, .952, .968, .668, 0, -.022, 0),
    (-2.432, .850, .305, .934, .948, .645, 0, -.028, 0),
    (-2.452, .815, .345, .900, .915, .615, 0, -.028, 0),
]


def section(w, zb, zbelt, zroof, wr, bulge):
    h = zbelt - zb
    d = min(0.06, (zroof - zbelt) * 0.5)
    return [
        (0.0, zb), (w * 0.70, zb),
        (w * 0.978, zb + 0.015 * h),       # 2 bas de jupe
        (w * 1.014, zb + 0.070 * h),       # 3 jupe en saillie
        (w * 1.012, zb + 0.235 * h),       # 4 haut de jupe
        (w * 0.978, zb + 0.270 * h),       # 5 retrait sous la porte
        (w * 0.992, zb + 0.480 * h),
        (w * 1.000, zbelt - 0.215 * h),    # 7 épaulement
        (w * 0.987, zbelt - 0.080 * h),
        (w * 0.955, zbelt),                # 9 ligne de caisse
        (w * 0.915, zbelt + 0.008),        # 10 bas de vitre
        (wr, zroof - d),                   # 11 haut de vitre
        (wr - 0.035, zroof - d * 0.35),    # 12 bord de toit
        (wr * 0.55, zroof + bulge * 0.3),  # 13
        (min(0.095, wr * 0.3), zroof + bulge),
        (0.0, zroof + bulge),
    ]


def strip_slot(k, xm):
    ws, ttop, hatch = -0.06 < xm < 0.76, -0.575 < xm < -0.12, -1.78 < xm < -0.73
    if k in (0, 1):
        return "dessous" if -2.0 < xm < 2.0 else "peinture"
    if k == 10 and -0.655 < xm < 0.70:
        return "vitre"                                   # vitre de porte (pas de custode sur la Firebird)
    if k == 11 and hatch:
        return "vitre"                                   # retombées latérales de la lunette
    if k in (12, 13, 14):
        if ws or hatch:
            return "vitre"
    if ttop and k in (12, 13):
        return "toit"                                    # panneaux de toit en T (longeron k11 conservé)
    return "peinture"


def build_body():
    bm = bmesh.new()
    rings = []
    for x, w, zb, zbelt, zroof, wr, bulge, vee, fwd in ST:
        R = section(w, zb, zbelt, zroof, wr, bulge)
        half = len(R)
        loop = [(y, z, i) for i, (y, z) in enumerate(R)] + [(-y, z, i) for i, (y, z) in reversed(list(enumerate(R))[1:-1])]
        rings.append([bm.verts.new((x - vee * (abs(y) / w) ** 2.2 + (fwd if i >= 11 else 0), y, z)) for y, z, i in loop])
    N, half = len(rings[0]), 16
    for i in range(len(rings) - 1):
        xm = (ST[i][0] + ST[i + 1][0]) / 2
        a, b = rings[i], rings[i + 1]
        for k in range(N):
            rk = k if k < half - 1 else N - 1 - k
            bm.faces.new((a[k], a[(k + 1) % N], b[(k + 1) % N], b[k])).material_index = SI[strip_slot(rk, xm)]

    def cap(ring, dx, scale):
        cz = sum(v.co.z for v in ring) / len(ring)
        cx = sum(v.co.x for v in ring) / len(ring)
        inner = [bm.verts.new((cx + (v.co.x - cx) * scale + dx, v.co.y * scale, cz + (v.co.z - cz) * scale)) for v in ring]
        for k in range(N):
            bm.faces.new((ring[k], ring[(k + 1) % N], inner[(k + 1) % N], inner[k]))
        bm.faces.new(inner)

    cap(rings[0], 0.006, 0.72)
    cap(rings[-1], -0.004, 0.82)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    cl = bm.edges.layers.float.new("crease_edge")
    for ring, val in ((rings[1], 0.35), (rings[-1], 0.75), (rings[-2], 0.4)):
        for k in range(N):
            bm.edges.get((ring[k], ring[(k + 1) % N]))[cl] = val
    for idx, val in {2: .5, 3: .7, 4: .85, 5: .85, 7: .45, 9: .65, 10: .55, 11: .3, 12: .25}.items():
        for i in range(len(rings) - 1):
            for j in (idx, N - idx):
                e = bm.edges.get((rings[i][j], rings[i + 1][j]))
                if e:
                    e[cl] = val
    return K.mesh_object(P + "Carrosserie", bm, coll, [M[s] for s in SLOTS])


body = build_body()
K.subdivide(body, 3)

AX_F, AX_R, R_W, Y_W = 1.24, -1.325, 0.325, 0.778
K.cut(body, [K.cylinder("tmp", coll, 0.368, 0.70, (x, s * 0.96, R_W), (math.pi / 2, 0, 0), 128)
             for x in (AX_F, AX_R) for s in (1, -1)], material=M["passage"])

# copie de référence : tous les détails sont mesurés sur la surface lisse, avant les rainures
ref = K.add_object(P + "Reference", body.data.copy(), coll)
bpy.context.view_layer.update()


def hit(origin, direction, target=None):
    p, n = K.surface_point(target or ref, origin, direction)
    return p, n


# =========================================================== rainures (joints de carrosserie)
def rounded(pts, r, closed, step=0.018):
    """Ligne brisée 2D aux angles arrondis, rééchantillonnée."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    poly = []
    for i in range(n):
        if not closed and i in (0, n - 1):
            poly.append(pts[i])
            continue
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        rr = min(r, (a - b).length * 0.45, (c - b).length * 0.45)
        p0, p1 = b + (a - b).normalized() * rr, b + (c - b).normalized() * rr
        poly += [p0 * (1 - t) ** 2 + b * 2 * t * (1 - t) + p1 * t ** 2 for t in (0, .2, .4, .6, .8, 1)]
    if closed:
        poly.append(poly[0])
    out = []
    for a, b in zip(poly, poly[1:]):
        m = max(1, int((b - a).length / step))
        out += [a.lerp(b, j / m) for j in range(m)]
    if not closed:
        out.append(poly[-1])
    return out


def dedupe(pts, dmin=0.004, closed=False):
    """Des points confondus donnent des faces dégénérées qui font échouer le booléen."""
    out = [pts[0]]
    for p in pts[1:]:
        if (p - out[-1]).length >= dmin:
            out.append(p)
    if closed and (out[0] - out[-1]).length < dmin:
        out.pop()
    return out


def project(uv, plane, s=1):
    """Projette des points 2D sur la carrosserie. side:(x,z)  top:(x,y)  front/rear:(y,z)."""
    ray, axis = {"side": ((0, -s, 0), (0, s, 0)), "top": ((0, 0, -1), (0, 0, 1)),
                 "front": ((-1, 0, 0), (1, 0, 0)), "rear": ((1, 0, 0), (-1, 0, 0))}[plane]
    out = []
    for u, v in uv:
        o = {"side": (u, s * 4, v), "top": (u, v, 4), "front": (4, u, v), "rear": (-4, u, v)}[plane]
        p, _ = hit(o, ray)
        if p:
            out.append(p)
    return out, Vector(axis)


def groove(path, plane, s=1, closed=False, r=0.045, width=0.0055):
    pts, axis = project(rounded(path, r, closed), plane, s)
    pts = dedupe(pts, 0.008, closed)
    normals = []
    for p in pts:                                   # normale de surface, puis lissée le long du tracé
        normals.append(ref.closest_point_on_mesh(p)[2].copy())
    for _ in range(4):
        m = len(normals)
        normals = [(normals[i - 1 if (closed or i) else i] + normals[i] * 2 +
                    normals[(i + 1) % m if (closed or i < m - 1) else i]).normalized() for i in range(m)]
    bm = bmesh.new()
    rings = []
    n = len(pts)
    for i, p in enumerate(pts):
        a = pts[i - 1] if (closed or i > 0) else p
        b = pts[(i + 1) % n] if (closed or i < n - 1) else p
        t = (b - a).normalized()
        nor = normals[i]
        side = nor.cross(t).normalized() * width / 2
        rings.append([bm.verts.new(q) for q in (p + nor * .010 + side, p + nor * .010 - side,
                                                   p - nor * .007 - side, p - nor * .007 + side)])
    for i in range(n if closed else n - 1):
        a, b = rings[i], rings[(i + 1) % n]
        for k in range(4):
            bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    if not closed:
        bm.faces.new(rings[0])
        bm.faces.new(rings[-1][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return K.mesh_object("tmp_rainure", bm, coll, [M["joint"]])


grooves = []
for s in (1, -1):
    grooves += [
        groove([(0.665, 0.852), (0.665, 0.245), (-0.615, 0.245), (-0.595, 0.895)], "side", s, r=0.07),   # porte
        groove([(2.055, 0.185), (2.055, 0.615)], "side", s),                       # bouclier avant / aile
        groove([(-2.215, 0.30), (-2.215, 0.66), (-2.40, 0.66)], "side", s),        # bouclier arrière / aile
        groove([(2.03, s * 0.42), (2.31, s * 0.42), (2.31, s * 0.765), (2.03, s * 0.775)], "top", closed=True, r=0.03),
        groove([(0.80, s * 0.745), (2.005, s * 0.755)], "top"),                    # bords du capot
    ]
grooves += [
    groove([(2.005, -0.748), (2.005, 0.748)], "top"),
    groove([(-0.755, 0.345), (0.755, 0.345)], "front"),
    groove([(-0.81, 0.635), (0.81, 0.635)], "rear"),
    groove([(-1.66 + 0.072 * math.cos(a), 0.80 + 0.072 * math.sin(a)) for a in [i * math.pi / 12 for i in range(24)]],
           "side", 1, closed=True, r=0.0),                                          # trappe à carburant
]


# =========================================================== logements (découpes épousant la surface)
def grid(plane, u0, u1, v0, v1, nu, nv, s=1):
    ray = {"side": Vector((0, -s, 0)), "top": Vector((0, 0, -1)),
           "front": Vector((-1, 0, 0)), "rear": Vector((1, 0, 0))}[plane]
    g = []
    for j in range(nv):
        v = v0 + (v1 - v0) * j / (nv - 1)
        row = []
        for i in range(nu):
            u = u0 + (u1 - u0) * i / (nu - 1)
            o = {"side": (u, s * 4, v), "top": (u, v, 4), "front": (4, u, v), "rear": (-4, u, v)}[plane]
            p, _ = hit(o, ray)
            if p is None:
                raise RuntimeError(f"rayon raté {plane} {u:.3f} {v:.3f}")
            row.append(p)
        g.append(row)
    return g, ray


def pocket(g, depth, material):
    gg, d = g
    nv, nu = len(gg), len(gg[0])
    bm = bmesh.new()
    a = [[bm.verts.new(p - d * 0.10) for p in row] for row in gg]     # dehors
    b = [[bm.verts.new(p + d * depth) for p in row] for row in gg]    # fond
    for j in range(nv - 1):
        for i in range(nu - 1):
            bm.faces.new((a[j][i], a[j][i + 1], a[j + 1][i + 1], a[j + 1][i]))
            bm.faces.new((b[j][i], b[j + 1][i], b[j + 1][i + 1], b[j][i + 1]))
    border = ([(0, i) for i in range(nu)] + [(j, nu - 1) for j in range(1, nv)] +
              [(nv - 1, i) for i in range(nu - 2, -1, -1)] + [(j, 0) for j in range(nv - 2, 0, -1)])
    for (j0, i0), (j1, i1) in zip(border, border[1:] + border[:1]):
        bm.faces.new((a[j0][i0], a[j1][i1], b[j1][i1], b[j0][i0]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return K.mesh_object("tmp_logement", bm, coll, [material])


details = []


def patch(name, g, inset, material, thick=0.004, bev=True):
    """Pièce qui suit la surface, enfoncée de `inset` (lentilles, lamelles, plaque…)."""
    gg, d = g
    nv, nu = len(gg), len(gg[0])
    verts = [tuple(p + d * inset) for row in gg for p in row]
    faces = [(j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i)
             for j in range(nv - 1) for i in range(nu - 1)]
    me = bpy.data.meshes.new(P + name)
    me.from_pydata(verts, [], faces)
    me.materials.append(material)
    o = K.add_object(P + name, me, coll)
    K.solidify(o, thick)
    if bev:
        K.bevel(o, thick * 0.35, 2)
    K.smooth(o, 45)
    details.append(o)
    return o


pockets = []
# nez : fentes des clignotants sous les phares escamotables
for s in (1, -1):
    pockets.append((grid("front", s * 0.30, s * 0.775, 0.428, 0.485, 16, 3), 0.045, M["noir"]))
    patch("Clignotant_Av", grid("front", s * 0.47, s * 0.745, 0.438, 0.474, 10, 3), 0.022, M["ambre"], 0.008)
    patch("Lentille_Fente", grid("front", s * 0.32, s * 0.455, 0.438, 0.474, 6, 3), 0.026, M["alu_s"], 0.006)
    # antibrouillards dans la lame inférieure
    pockets.append((grid("front", s * 0.43, s * 0.70, 0.215, 0.292, 10, 4), 0.040, M["noir"]))
    patch("Antibrouillard", grid("front", s * 0.475, s * 0.655, 0.228, 0.278, 8, 3), 0.020, M["brouill"], 0.008)
    for i in range(5):                                        # stries des lentilles
        u = s * (0.495 + i * 0.035)
        patch("Strie_Antibrouillard", grid("front", u, u + s * 0.004, 0.232, 0.274, 2, 3), 0.012, M["chrome"], 0.003, False)
    for i in range(7):
        u = s * (0.49 + i * 0.037)
        patch("Strie_Clignotant", grid("front", u, u + s * 0.004, 0.440, 0.472, 2, 3), 0.015, M["alu_s"], 0.003, False)
# prise d'air centrale basse
pockets.append((grid("front", -0.30, 0.30, 0.215, 0.285, 20, 3), 0.05, M["noir"]))
for z in (0.236, 0.262):
    patch("Barre_Calandre", grid("front", -0.29, 0.29, z, z + 0.008, 20, 2), 0.022, M["alu_s"], 0.004, False)

# bandeau arrière : lentilles rouges, centre noir, lamelles
pockets.append((grid("rear", -0.785, 0.785, 0.700, 0.862, 48, 6), 0.036, M["noir"]))
for s in (1, -1):
    patch("Feu_Ar", grid("rear", s * 0.235, s * 0.765, 0.722, 0.850, 18, 5), 0.022, M["rouge"], 0.006)
    patch("Feu_Recul", grid("rear", s * 0.25, s * 0.36, 0.730, 0.760, 5, 2), 0.012, M["brouill"], 0.004)
patch("Panneau_Central", grid("rear", -0.205, 0.205, 0.718, 0.852, 12, 5), 0.016, M["noir"], 0.006)
for z in (0.738, 0.763, 0.788, 0.813, 0.838):
    patch("Lamelle_Feu", grid("rear", -0.775, 0.775, z, z + 0.008, 48, 2), 0.004, M["noir"], 0.006, False)
patch("Jonc_Rouge", grid("rear", -0.775, 0.775, 0.705, 0.717, 48, 2), 0.004, M["rouge_v"], 0.006, False)
# plaque
pockets.append((grid("rear", -0.175, 0.175, 0.455, 0.598, 10, 5), 0.022, M["noir"]))
patch("Plaque", grid("rear", -0.155, 0.155, 0.468, 0.585, 8, 4), 0.012, M["plaque"], 0.004)

# capot : deux extracteurs à lamelles + petite ouïe près du pare-brise (côté droit)
for s in (1, -1):
    pockets.append((grid("top", 1.60, 1.86, s * 0.165, s * 0.405, 8, 8), 0.024, M["noir"]))
    for i in range(6):
        x = 1.615 + i * 0.041
        patch("Lamelle_Capot", grid("top", x, x + 0.020, s * 0.175, s * 0.395, 3, 8), 0.003 + 0.001 * i, M["peinture"], 0.005, False)
pockets.append((grid("top", 0.875, 0.915, -0.66, -0.45, 3, 8), 0.02, M["noir"]))
# ouïes d'aile avant
for s in (1, -1):
    pockets.append((grid("side", 0.715, 0.845, 0.430, 0.600, 6, 6, s), 0.022, M["noir"]))
    for i in range(3):
        x = 0.735 + i * 0.037
        patch("Lamelle_Aile", grid("side", x, x + 0.018, 0.438, 0.592, 2, 6, s), 0.005, M["peinture"], 0.005, False)
    # poignées encastrées
    pockets.append((grid("side", -0.540, -0.385, 0.768, 0.815, 8, 3, s), 0.018, M["noir"]))
    patch("Poignee", grid("side", -0.525, -0.400, 0.790, 0.808, 6, 2, s), 0.002, M["gomme"], 0.008)

def safe_cut(tool, material, label):
    """Booléen vérifié : si le résultat est cassé, on restaure le maillage et on le signale."""
    backup = body.data.copy()
    before = len(backup.polygons)
    K.cut(body, [tool], material=material)
    if len(body.data.polygons) < before * 0.9:
        bad = body.data
        body.data = backup
        bpy.data.meshes.remove(bad)
        print("ECHEC_BOOLEEN", label, flush=True)
        return False
    bpy.data.meshes.remove(backup)
    return True


print("boolean: rainures", len(grooves), "logements", len(pockets), flush=True)
for i, g in enumerate(grooves):
    safe_cut(g, M["joint"], f"rainure {i}")
for i, (g, depth, mat) in enumerate(pockets):
    safe_cut(pocket(g, depth, mat), mat, f"logement {i}")
print("faces carrosserie", len(body.data.polygons), flush=True)


# =========================================================== vitrages séparés et joints d'étanchéité
def split_glass():
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.normal_update()
    bg = bm.copy()
    glass = {SI["vitre"], SI["toit"]}
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in glass], context='FACES')
    bmesh.ops.delete(bg, geom=[f for f in bg.faces if f.material_index not in glass], context='FACES')
    bg.normal_update()
    bg.verts.ensure_lookup_table()

    # boucles de bord -> joints en caoutchouc
    adj = {}
    for e in bg.edges:
        if len(e.link_faces) == 1:
            a, b = e.verts
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    seen, loops = set(), []
    for start in adj:
        if start in seen:
            continue
        loop, prev, v = [], None, start
        while v is not None and v not in seen:
            seen.add(v)
            loop.append(v)
            nxt = [u for u in adj[v] if u is not prev and u not in seen]
            prev, v = v, (nxt[0] if nxt else None)
        if len(loop) > 12:
            loops.append([(u.co.copy(), u.normal.copy()) for u in loop])
    for v in bg.verts:
        v.co -= v.normal * 0.005
    bm.to_mesh(body.data)
    bm.free()
    for f in bg.faces:
        f.material_index = 0 if f.material_index == SI["vitre"] else 1
    gl = K.mesh_object(P + "Vitrages", bg, coll, [M["vitre"], M["toit"]])
    K.smooth(gl, 60)
    for i, loop in enumerate(loops):
        curve(P + f"Joint_Vitre_{i}", [co - n * 0.001 for co, n in loop], 0.0062, M["gomme"], cyclic=True)
    return gl


def curve(name, pts, radius, material, cyclic=False, res=3):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = '3D', radius, res
    cu.use_fill_caps = True
    sp = cu.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    for pt, co in zip(sp.points, pts):
        pt.co = (*co, 1)
    sp.use_cyclic_u = cyclic
    cu.materials.append(material)
    o = K.add_object(name, cu, coll)
    details.append(o)
    return o


glass = split_glass()
K.smooth(body, 38)
bpy.context.view_layer.update()

# =========================================================== habillage de carrosserie
# lèvres d'ailes
for x0 in (AX_F, AX_R):
    for s in (1, -1):
        angs = [math.radians(-3 + 186 * i / 60) for i in range(61)]
        la = [(x0 + 0.372 * math.cos(a), s * 4, R_W + 0.372 * math.sin(a)) for a in angs]
        lb = [(x0 + 0.397 * math.cos(a), s * 4, R_W + 0.397 * math.sin(a)) for a in angs]
        details.append(K.surface_strips(P + "Levre_Aile", coll, ref, [(la, lb)], (0, -s, 0), M["peinture"],
                                        lift=0.002, thickness=0.012, bevel_width=0.004))
# baguette latérale noire
for s in (1, -1):
    for x0, x1, n in ((2.04, 1.66, 14), (0.70, -0.91, 44), (-1.74, -2.20, 14)):
        details.append(K.surface_strips(
            P + "Baguette", coll, ref, [K.ribbon((x0, s * 4, 0.535), (x1, s * 4, 0.560), (x0, s * 4, 0.512), (x1, s * 4, 0.537), n)],
            (0, -s, 0), M["gomme"], lift=0.003, thickness=0.009))
    details.append(K.surface_strips(P + "Repetiteur_Av", coll, ref,
                                    [K.ribbon((2.215, s * 4, 0.462), (2.09, s * 4, 0.462), (2.215, s * 4, 0.432), (2.09, s * 4, 0.432), 8)],
                                    (0, -s, 0), M["ambre"], lift=0.003, thickness=0.007))
    details.append(K.surface_strips(P + "Repetiteur_Ar", coll, ref,
                                    [K.ribbon((-2.23, s * 4, 0.735), (-2.35, s * 4, 0.735), (-2.23, s * 4, 0.700), (-2.35, s * 4, 0.700), 8)],
                                    (0, -s, 0), M["rouge"], lift=0.003, thickness=0.007))
# lame noire sous le nez
details.append(K.surface_strips(P + "Lame_Av", coll, ref,
                                [K.ribbon((4, -0.74, 0.200), (4, 0.74, 0.200), (4, -0.74, 0.178), (4, 0.74, 0.178), 50)],
                                (-1, 0, 0), M["noir"], lift=0.002, thickness=0.012))

details.append(K.surface_strips(P + "Lame_Ar", coll, ref,
                                [K.ribbon((-4, -0.76, 0.375), (-4, 0.76, 0.375), (-4, -0.76, 0.338), (-4, 0.76, 0.338), 50)],
                                (1, 0, 0), M["noir"], lift=0.002, thickness=0.010))

# essuie-glaces (posés sur les vitrages)
for y0, y1 in ((-0.60, -0.05), (0.00, 0.56)):
    pts = []
    for i in range(16):
        t = i / 15
        p, n = hit((0.71 - 0.07 * math.sin(math.pi * t * 0.5), y0 + (y1 - y0) * t, 4), (0, 0, -1), glass)
        if p:
            pts.append(p + n * 0.016)
    curve(P + "Essuie_Glace", pts, 0.0065, M["noir"])
    p, _ = hit((0.775, y0, 4), (0, 0, -1), body)
    curve(P + "Bras_Essuie_Glace", [p + Vector((0, 0, 0.008)), pts[len(pts) // 2]], 0.005, M["noir"])
pts = []
for i in range(16):
    t = i / 15
    p, n = hit((-1.70 + 0.24 * t, 0.05 - 0.52 * t, 4), (0, 0, -1), glass)
    if p:
        pts.append(p + n * 0.016)
curve(P + "Essuie_Glace_Ar", pts, 0.007, M["noir"])

# aileron : profil d'aile extrudé, extrémités retombant sur le coffre
prof = [(-2.215, 0.000), (-2.26, 0.014), (-2.34, 0.017), (-2.425, 0.012), (-2.432, 0.004),
        (-2.425, -0.004), (-2.34, -0.010), (-2.26, -0.009)]
bm = bmesh.new()
rings = []
for i in range(73):
    y = -0.855 + 1.71 * i / 72
    t = min(1.0, max(0.0, (abs(y) - 0.64) / 0.215))
    drop = 1 - t * t * (3 - 2 * t)
    p, _ = hit((-2.31, y * 0.985, 4), (0, 0, -1))
    base = p.z if p else 0.96
    z0 = base + 0.004 + 0.082 * drop
    rings.append([bm.verts.new((x, y, z0 + dz * (0.75 + 0.25 * drop) + (0 if drop > 0.6 else (x + 2.32) * -0.03)))
                  for x, dz in prof])
for a, b in zip(rings, rings[1:]):
    for k in range(len(prof)):
        bm.faces.new((a[k], a[(k + 1) % len(prof)], b[(k + 1) % len(prof)], b[k]))
bm.faces.new(rings[0])
bm.faces.new(rings[-1][::-1])
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
wing = K.mesh_object(P + "Aileron", bm, coll, [M["peinture"]])
K.subdivide(wing, 1)
K.smooth(wing, 50)
details.append(wing)
for y in (-0.56, 0.56):
    p, _ = hit((-2.31, y, 4), (0, 0, -1))
    o = K.box(P + "Pied_Aileron", coll, (0.11, 0.05, 0.085), (-2.31, y, p.z + 0.035), material=M["noir"])
    K.bevel(o, 0.012)
    details.append(o)
p, _ = hit((-2.33, 0.0, 4), (0, 0, -1))
o = K.box(P + "Troisieme_Feu", coll, (0.012, 0.22, 0.018), (-2.434, 0, p.z + 0.091), material=M["rouge_v"])
details.append(o)

# rétroviseurs profilés
for s in (1, -1):
    p, _ = hit((0.56, s * 4, 0.82), (0, -s, 0))
    ys = abs(p.y)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co
        x = max(x, -0.35)
        v.co = (x * (0.135 if x > 0 else 0.11), y * 0.105, z * 0.062 * (1.0 - 0.25 * max(x, 0)))
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0.555, s * (ys + 0.095), 0.928))
    m = K.mesh_object(P + "Retroviseur", bm, coll, [M["peinture"]])
    K.smooth(m, 45)
    g = K.cylinder(P + "Glace_Retro", coll, 1.0, 0.004, (0.555 - 0.0395, s * (ys + 0.095), 0.928),
                   (0, math.pi / 2, 0), 40, material=M["miroir"])
    g.data.transform(Matrix.Translation((0.5155, s * (ys + 0.095), 0.928)) @ Matrix.Diagonal((1, 0.088, 0.050, 1))
                     @ Matrix.Translation((-0.5155, -s * (ys + 0.095), -0.928)))
    st = K.box(P + "Pied_Retro", coll, (0.085, 0.13, 0.026), (0.575, s * (ys + 0.012), 0.895),
               (s * 0.28, 0, 0), M["noir"])
    K.bevel(st, 0.01)
    details += [m, g, st]

# antenne, bavettes, échappements
p, _ = hit((0.93, -0.74, 4), (0, 0, -1))
curve(P + "Antenne", [p, p + Vector((-0.06, 0, 0.56))], 0.0028, M["chrome"])
o = K.cylinder(P + "Base_Antenne", coll, 0.016, 0.014, (p.x, p.y, p.z + 0.004), material=M["gomme"])
details.append(o)
for s in (1, -1):
    o = K.box(P + "Bavette", coll, (0.016, 0.20, 0.13), (0.845, s * 0.795, 0.165), (0, 0.12, 0), M["gomme"])
    K.bevel(o, 0.004)
    details.append(o)
    for dy in (0.0, 0.095):
        o = K.cylinder(P + "Echappement", coll, 0.036, 0.16, (-2.375, s * (0.50 + dy), 0.262), (0, math.pi / 2, 0),
                       40, caps=False, material=M["chrome"])
        K.solidify(o, 0.006)
        K.smooth(o, 40)
        details.append(o)
        o = K.cylinder(P + "Fond_Echappement", coll, 0.031, 0.01, (-2.30, s * (0.50 + dy), 0.268), (0, math.pi / 2, 0),
                       24, material=M["passage"])
        details.append(o)


# =========================================================== habitacle
def cab(name, size, loc, mat, rot=(0, 0, 0), bev=0.03):
    o = K.box(P + name, coll, size, loc, rot, mat)
    if bev:
        K.bevel(o, bev, 4)
        K.smooth(o, 40)
    details.append(o)
    return o


cab("Plancher", (1.55, 1.56, 0.03), (-0.05, 0, 0.215), M["habillage"], bev=0)
cab("Tablier", (0.04, 1.50, 0.52), (0.745, 0, 0.49), M["habillage"], bev=0)
cab("Planche_Bord", (0.30, 1.54, 0.15), (0.585, 0, 0.725), M["habillage"], bev=0.065)
cab("Casquette_Compteurs", (0.17, 0.44, 0.085), (0.52, 0.375, 0.815), M["habillage"], bev=0.038)
cab("Console", (0.95, 0.19, 0.22), (0.14, 0, 0.35), M["habillage"], bev=0.05)
cab("Levier", (0.03, 0.03, 0.14), (0.16, 0, 0.52), M["gomme"], bev=0.012)
cab("Pommeau", (0.06, 0.05, 0.05), (0.16, 0, 0.60), M["cuir"], bev=0.022)
tilt = math.radians(-70)
wheel_c = Vector((0.33, 0.375, 0.745))
v = K.torus(P + "Volant", coll, 0.172, 0.019, wheel_c, (0, tilt, 0), major_segments=72, material=M["gomme"])
K.smooth(v, None)
details.append(v)
for a in (math.pi / 2, -math.pi / 2, math.pi):
    local = Vector((math.cos(a) * 0.086, math.sin(a) * 0.086, 0))
    pos = wheel_c + Matrix.Rotation(tilt, 3, 'Y') @ local
    o = K.box(P + "Branche_Volant", coll, (0.17, 0.028, 0.014), pos, material=M["alu_s"])
    o.data.transform(Matrix.Translation(pos) @ Matrix.Rotation(tilt, 4, 'Y') @ Matrix.Rotation(a, 4, 'Z')
                     @ Matrix.Translation(-pos))
    details.append(o)
cab("Moyeu_Volant", (0.05, 0.11, 0.08), wheel_c, M["habillage"], (0, math.radians(20), 0), 0.02)
curve(P + "Colonne", [wheel_c, Vector((0.55, 0.375, 0.665))], 0.026, M["habillage"])
lean = math.radians(-17)
for s in (1, -1):
    y = s * 0.39
    cab("Assise", (0.50, 0.44, 0.13), (-0.08, y, 0.335), M["cuir"], (0, math.radians(-4), 0), 0.05)
    cab("Assise_Centre", (0.40, 0.25, 0.03), (-0.06, y, 0.40), M["cuir_c"], (0, math.radians(-4), 0), 0.014)
    cab("Dossier", (0.13, 0.44, 0.60), (-0.385, y, 0.665), M["cuir"], (0, lean, 0), 0.06)
    cab("Dossier_Centre", (0.03, 0.25, 0.46), (-0.317, y, 0.655), M["cuir_c"], (0, lean, 0), 0.014)
    for dy in (-0.215, 0.215):
        cab("Bourrelet_Dossier", (0.15, 0.085, 0.54), (-0.35, y + dy, 0.645), M["cuir"], (0, lean, 0), 0.042)
        cab("Bourrelet_Assise", (0.47, 0.085, 0.09), (-0.07, y + dy, 0.385), M["cuir"], (0, math.radians(-4), 0), 0.042)
    cab("Appui_Tete", (0.10, 0.24, 0.15), (-0.51, y, 1.045), M["cuir"], (0, lean * 0.5, 0), 0.05)
    cab("Banquette_Dos", (0.14, 0.56, 0.40), (-0.95, s * 0.34, 0.60), M["cuir"], (0, math.radians(-22), 0), 0.06)
    cab("Banquette_Assise", (0.30, 0.56, 0.11), (-0.74, s * 0.34, 0.40), M["cuir"], bev=0.045)
    cab("Accoudoir", (0.95, 0.07, 0.06), (0.02, s * 0.775, 0.66), M["habillage"], bev=0.025)
cab("Plage_Coffre", (0.85, 1.46, 0.035), (-1.47, 0, 0.665), M["habillage"], bev=0)
cab("Retro_Interieur", (0.035, 0.20, 0.065), (0.02, 0, 1.165), M["gomme"], bev=0.018)

# =========================================================== roues GTA à rayons croisés
def lathe(name, c, s, profile, material, seg=128, arc=(0, 2 * math.pi), smooth=35):
    """Révolution d'un profil fermé [(rayon, axial)] autour de l'axe de la roue (axial > 0 = vers l'extérieur)."""
    bm = bmesh.new()
    full = abs(arc[1] - arc[0] - 2 * math.pi) < 1e-6
    n = seg if full else seg + 1
    rings = []
    for i in range(n):
        a = arc[0] + (arc[1] - arc[0]) * i / seg
        rings.append([bm.verts.new((c[0] + r * math.cos(a), c[1] + s * ax, c[2] + r * math.sin(a))) for r, ax in profile])
    m = len(profile)
    for i in range(seg):
        a, b = rings[i], rings[(i + 1) % n]
        for k in range(m):
            bm.faces.new((a[k], a[(k + 1) % m], b[(k + 1) % m], b[k]))
    if not full:
        bm.faces.new(rings[0])
        bm.faces.new(rings[-1][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = K.mesh_object(P + name, bm, coll, [material])
    K.smooth(o, smooth)
    return o


def tyre_profile():
    tread = []
    for ax in (-0.062, -0.022, 0.022, 0.062):                  # quatre rainures
        tread += [(0.325, ax - 0.006), (0.314, ax - 0.004), (0.314, ax + 0.004), (0.325, ax + 0.006)]
    outer = [(0.206, 0.098), (0.222, 0.112), (0.246, 0.122), (0.262, 0.123), (0.264, 0.126), (0.272, 0.126),
             (0.274, 0.122), (0.296, 0.119), (0.312, 0.111), (0.321, 0.098), (0.325, 0.086)]
    inner = [(r, -ax) for r, ax in reversed(outer)]
    return [(0.205, 0.090)] + outer + tread[::-1] + inner + [(0.205, -0.090)]


def lattice(c, s):
    """Seize paires de rayons croisés, en un seul maillage."""
    bm = bmesh.new()
    n = 16
    for i in range(n):
        for d, off in ((1, 0.000), (-1, 0.0045)):
            a0 = 2 * math.pi * i / n
            a1 = a0 + d * math.radians(37)
            p0 = Vector((c[0] + 0.058 * math.cos(a0), c[1] + s * (0.094 + off), c[2] + 0.058 * math.sin(a0)))
            p1 = Vector((c[0] + 0.190 * math.cos(a1), c[1] + s * (0.082 + off), c[2] + 0.190 * math.sin(a1)))
            t = (p1 - p0).normalized()
            w = Vector((0, 1, 0)).cross(t).normalized()
            vs = []
            for p, hw in ((p0, 0.0058), (p1, 0.0040)):
                vs.append([bm.verts.new(q) for q in (p + w * hw + Vector((0, s * .006, 0)), p - w * hw + Vector((0, s * .006, 0)),
                                                     p - w * hw * 1.3 - Vector((0, s * .008, 0)), p + w * hw * 1.3 - Vector((0, s * .008, 0)))])
            for k in range(4):
                bm.faces.new((vs[0][k], vs[0][(k + 1) % 4], vs[1][(k + 1) % 4], vs[1][k]))
            bm.faces.new(vs[0])
            bm.faces.new(vs[1][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = K.mesh_object(P + "Rayons", bm, coll, [M["or"]])
    K.bevel(o, 0.0016, 2)
    K.smooth(o, 40)
    return o


def make_wheel(x, s, tag):
    c = (x, s * Y_W, R_W)
    root = K.empty(P + f"Roue_{tag}", coll, c, display='CIRCLE', size=0.36)
    parts = [
        lathe("Pneu", c, s, tyre_profile(), M["pneu"], smooth=40),
        lathe("Levre_Jante", c, s, [(0.214, 0.092), (0.213, 0.108), (0.206, 0.113), (0.198, 0.108), (0.192, 0.090),
                                    (0.188, 0.070), (0.196, 0.072), (0.205, 0.090)], M["alu"]),
        lathe("Tonneau", c, s, [(0.196, 0.072), (0.188, -0.095), (0.212, -0.100), (0.204, -0.090), (0.205, 0.070)], M["alu_s"], 96),
        lathe("Jonc_Or", c, s, [(0.180, 0.078), (0.181, 0.090), (0.192, 0.091), (0.194, 0.078)], M["or"]),
        lathe("Moyeu", c, s, [(0.010, 0.070), (0.072, 0.070), (0.072, 0.092), (0.062, 0.100), (0.010, 0.102)], M["or"], 64),
        lathe("Cache_Moyeu", c, s, [(0.002, 0.098), (0.040, 0.098), (0.038, 0.118), (0.028, 0.125), (0.002, 0.127)], M["noir"], 48),
        lathe("Bague_Cache", c, s, [(0.040, 0.099), (0.047, 0.100), (0.045, 0.107), (0.040, 0.109)], M["chrome"], 64),
        lathe("Disque", c, s, [(0.075, 0.012), (0.162, 0.012), (0.162, 0.040), (0.075, 0.040)], M["acier"], 96),
        lathe("Bol_Disque", c, s, [(0.010, 0.025), (0.080, 0.025), (0.080, 0.066), (0.010, 0.066)], M["alu_s"], 48),
        lathe("Fond", c, s, [(0.010, -0.075), (0.192, -0.075), (0.192, -0.062), (0.010, -0.062)], M["passage"], 64),
        lattice(c, s),
    ]
    a0 = math.radians(145 if x > 0 else 35)
    parts.append(lathe("Etrier", c, s, [(0.105, 0.000), (0.176, 0.000), (0.176, 0.058), (0.150, 0.064), (0.105, 0.055)],
                       M["alu_s"], 20, (a0 - 0.42, a0 + 0.42), 30))
    for k in range(5):
        a = 2 * math.pi * k / 5 + 0.3
        parts.append(K.cylinder(P + "Ecrou", coll, 0.0085, 0.02, (c[0] + 0.056 * math.cos(a), c[1] + s * 0.108, c[2] + 0.056 * math.sin(a)),
                                (math.pi / 2, 0, 0), 6, material=M["chrome"]))
    parts.append(K.cylinder(P + "Valve", coll, 0.005, 0.03, (c[0], c[1] + s * 0.11, c[2] - 0.197), (math.pi / 2, 0, 0), 12,
                            material=M["gomme"]))
    for o in parts:
        K.set_parent(o, root)
    return root


wheels = [make_wheel(x, s, f"{t}_{sd}") for x, t in ((AX_F, "Av"), (AX_R, "Ar")) for s, sd in ((1, "G"), (-1, "D"))]

bpy.data.objects.remove(ref, do_unlink=True)
root = K.empty(P + "Firebird_V2", coll, display='ARROWS', size=1.0)
for o in [body, glass] + details + wheels:
    if o.parent is None:
        K.set_parent(o, root)

# =========================================================== contrôles
lo, hi = S.bounds([o for o in coll.all_objects if o.name != P + "Antenne"])
print("DIMENSIONS L %.3f  l %.3f  h %.3f" % (hi.x - lo.x, hi.y - lo.y, hi.z - lo.z), "objets", len(coll.all_objects), flush=True)

# =========================================================== studio
lo, hi = Vector((-2.45, -0.95, 0.0)), Vector((2.46, 0.95, 1.28))
S.studio(lo, hi, floor=False, world_strength=0.55, power=0.9)
studio = bpy.data.collections["Studio"]


def fading_floor():
    """Sol gris qui s'efface au loin : plus de ligne d'horizon visible."""
    m = bpy.data.materials.new(P + "Sol_Studio")
    if m.node_tree is None:
        m.use_nodes = True
    nt, new = nodes_of(m)
    out, mix = new('ShaderNodeOutputMaterial'), new('ShaderNodeMixShader')
    b, tr = new('ShaderNodeBsdfPrincipled'), new('ShaderNodeBsdfTransparent')
    tc, ln, mr = new('ShaderNodeTexCoord'), new('ShaderNodeVectorMath'), new('ShaderNodeMapRange')
    b.inputs["Base Color"].default_value = (0.20, 0.205, 0.215, 1)
    b.inputs["Roughness"].default_value = 0.38
    ln.operation = 'LENGTH'
    nt.links.new(tc.outputs['Object'], ln.inputs[0])
    nt.links.new(ln.outputs['Value'], mr.inputs['Value'])
    mr.inputs['From Min'].default_value, mr.inputs['From Max'].default_value = 7.0, 34.0
    mr.interpolation_type = 'SMOOTHSTEP'
    nt.links.new(mr.outputs[0], mix.inputs[0])
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    me = bpy.data.meshes.new(P + "Sol")
    n = 96
    me.from_pydata([(45 * math.cos(2 * math.pi * i / n), 45 * math.sin(2 * math.pi * i / n), 0) for i in range(n)],
                   [], [tuple(range(n))])
    me.materials.append(m)
    studio.objects.link(bpy.data.objects.new(P + "Sol", me))


fading_floor()
for s in (1, -1):
    ld = bpy.data.lights.new(P + "Bandeau", 'AREA')
    ld.shape, ld.size, ld.size_y, ld.energy = 'RECTANGLE', 6.0, 0.35, 70
    o = bpy.data.objects.new(P + "Bandeau", ld)
    studio.objects.link(o)
    o.location = (-0.3, s * 3.6, 1.9)
    o.rotation_euler = (Vector((0, 0, 0.6)) - o.location).to_track_quat('-Z', 'Y').to_euler()

ld = bpy.data.lights.new(P + "Appoint_Habitacle", 'AREA')
ld.shape, ld.size, ld.size_y, ld.energy = 'RECTANGLE', 0.9, 0.8, 3.0
o = bpy.data.objects.new(P + "Appoint_Habitacle", ld)
studio.objects.link(o)
o.location = (-0.15, 0, 1.13)
o.visible_camera = False
o.visible_glossy = False

cam = S.camera(P + "Camera", lens=70)
T = Vector((0.02, 0, 0.55))
VIEWS = {
    "avant": (Vector((8.7, -6.6, 1.85)), T),
    "arriere": (Vector((-8.5, 6.6, 2.15)), T),
    "profil": (Vector((0.0, -13.2, 0.85)), T),
    "face": (Vector((11.0, 0.0, 1.25)), T),
    "dos": (Vector((-11.0, 0.0, 1.45)), T),
    "dessus": (Vector((0.0, 0.0, 15.0)), T),
    "detail_av": (Vector((5.0, -2.6, 1.45)), Vector((1.55, -0.3, 0.52))),
    "detail_roue": (Vector((2.6, -3.9, 0.85)), Vector((1.0, -0.75, 0.45))),
    "habitacle": (Vector((2.4, -4.2, 2.6)), Vector((-0.1, 0.0, 0.75))),
}
S.settings(hd=(MODE == "hd"), samples=192 if MODE == "hd" else 40, resolution=(2560, 1440) if MODE == "hd" else (1280, 720))
scene.cycles.transparent_max_bounces = 24
cam.location, cam.rotation_euler = VIEWS["avant"][0], (T - VIEWS["avant"][0]).to_track_quat('-Z', 'Y').to_euler()
S.gpu()
if MODE != "hd" or not os.path.exists(os.path.join(OUT, BLEND)) or "save" in argv:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, BLEND))
if VUES != ["aucune"]:
    res = S.render_views(cam, {n: VIEWS[n] for n in VUES}, OUT, ("fb2_" if MODE == "hd" else "apercu2_") + ("noir_" if NOIR else ""))
    print("RESULTAT", res)
