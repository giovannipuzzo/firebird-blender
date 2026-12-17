"""Boîte à outils de modélisation procédurale pour Blender (bpy + bmesh), testée sur Blender 5.3.

Aucune fonction n'utilise d'opérateur ni de vue 3D : le kit marche pareil en arrière-plan
(Blender -b) et dans une session ouverte pilotée par le MCP Blender.

Import :
    import sys; sys.path.insert(0, "<dossier du skill>/scripts")
    import kit_modelisation as K          # importlib.reload(K) après modification du fichier

Conventions : X = avant, Y = gauche, Z = haut, mètres. Les coordonnées passées sont en repère monde.
"""
import math

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

# ======================================================================== scène et objets


def collection(name, parent=None, exist_ok=False):
    """Crée une collection sous `parent` (par défaut la collection de la scène courante).

    Lève une erreur si elle existe déjà, pour ne jamais construire deux fois par accident
    dans la scène de quelqu'un ; exist_ok=True la réutilise.
    """
    if name in bpy.data.collections:
        if not exist_ok:
            raise RuntimeError(f"La collection « {name} » existe déjà : rien n'a été modifié")
        return bpy.data.collections[name]
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def set_parent(obj, parent):
    """Rattache obj à parent sans le déplacer à l'écran."""
    bpy.context.view_layer.update()
    mw = obj.matrix_world.copy()
    obj.parent = parent
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_world = mw
    return obj


def add_object(name, data, coll, parent=None):
    o = bpy.data.objects.new(name, data)
    coll.objects.link(o)
    if parent is not None:
        set_parent(o, parent)
    return o


def empty(name, coll, location=(0, 0, 0), rotation=(0, 0, 0), display='PLAIN_AXES', size=0.5, parent=None):
    o = bpy.data.objects.new(name, None)
    o.empty_display_type, o.empty_display_size = display, size
    o.location, o.rotation_euler = location, rotation
    coll.objects.link(o)
    if parent is not None:
        set_parent(o, parent)
    return o


def move_to(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def lin(a, b, n):
    """n valeurs régulières de a à b inclus."""
    return [a + (b - a) * i / (n - 1) for i in range(n)]


# ======================================================================== matériaux


def _principled(m):
    nt = m.node_tree
    for n in nt.nodes:
        if n.type == 'BSDF_PRINCIPLED':
            return n
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(b.outputs[0], out.inputs[0])
    return b


def _set(node, names, val):
    """Les noms d'entrées changent selon les versions (Coat Weight / Clearcoat…)."""
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = val
            return True
    return False


def material(name, color, metallic=0.0, roughness=0.5, coat=0.0, emission=None, strength=0.0,
             transmission=0.0, ior=1.45, alpha=1.0):
    """Matériau Principled BSDF. color/emission en RVB linéaire 0..1."""
    m = bpy.data.materials.new(name)
    if m.node_tree is None:          # use_nodes est obsolète en 5.x : ne le régler que si nécessaire
        m.use_nodes = True
    b = _principled(m)
    _set(b, ["Base Color"], (*color, 1))
    _set(b, ["Metallic"], metallic)
    _set(b, ["Roughness"], roughness)
    if coat:
        _set(b, ["Coat Weight", "Clearcoat"], coat)
        _set(b, ["Coat Roughness", "Clearcoat Roughness"], 0.03)
    if emission:
        _set(b, ["Emission Color", "Emission"], (*emission, 1))
        _set(b, ["Emission Strength"], strength)
    if transmission:
        _set(b, ["Transmission Weight", "Transmission"], transmission)
        _set(b, ["IOR"], ior)
    if alpha < 1:
        _set(b, ["Alpha"], alpha)
    m.diffuse_color = (*(emission or color), 1)    # couleur en mode Solid du viewport
    m.metallic, m.roughness = metallic, roughness
    return m


# Recettes éprouvées. Couleurs volontairement sombres : en éclairage studio, une peinture
# à (0.8, 0, 0) sature et vire au rose. Utilisation : K.preset("Carrosserie", "peinture", (0.42, .006, .008))
PRESETS = {
    "peinture":     dict(color=(0.42, 0.006, 0.008), metallic=0.35, roughness=0.28, coat=1.0),
    "vitre_teintee": dict(color=(0.006, 0.008, 0.011), roughness=0.02, coat=1.0),   # opaque : idéal sans habitacle
    "verre":        dict(color=(0.9, 0.95, 1.0), roughness=0.0, transmission=1.0, ior=1.5),
    "noir_satin":   dict(color=(0.006, 0.006, 0.006), roughness=0.5),
    "joint":        dict(color=(0.003, 0.003, 0.003), roughness=0.8),
    "caoutchouc":   dict(color=(0.016, 0.016, 0.016), roughness=0.8),
    "alu":          dict(color=(0.85, 0.85, 0.86), metallic=1.0, roughness=0.16),
    "alu_sombre":   dict(color=(0.05, 0.05, 0.055), metallic=1.0, roughness=0.4),
    "acier":        dict(color=(0.32, 0.32, 0.32), metallic=1.0, roughness=0.45),
    "chrome":       dict(color=(0.92, 0.92, 0.92), metallic=1.0, roughness=0.07),
    "plastique":    dict(color=(0.02, 0.02, 0.02), roughness=0.85),
    "feu_rouge":    dict(color=(0.5, 0.0, 0.0), roughness=0.08, emission=(1.0, 0.02, 0.01), strength=3.5),
    "feu_ambre":    dict(color=(0.8, 0.3, 0.0), roughness=0.08, emission=(1.0, 0.35, 0.0), strength=2.0),
    "feu_blanc":    dict(color=(0.9, 0.9, 0.8), roughness=0.05, emission=(1.0, 0.92, 0.7), strength=6.0),
    "bois":         dict(color=(0.25, 0.12, 0.05), roughness=0.55),
    "tissu":        dict(color=(0.2, 0.2, 0.22), roughness=0.95),
}


def preset(name, kind, color=None, **over):
    p = dict(PRESETS[kind])
    if color is not None:
        p["color"] = color
    p.update(over)
    return material(name, **p)


# ======================================================================== maillages


def mesh_object(name, bm, coll, materials=(), parent=None):
    """Transforme un bmesh en objet (et libère le bmesh)."""
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in materials:
        me.materials.append(m)
    return add_object(name, me, coll, parent)


def smooth(obj, angle=35):
    """Lissage des normales avec arêtes vives au-delà de `angle` degrés (angle=None : tout lisse)."""
    me = obj.data
    me.shade_smooth()
    if angle is not None:
        me.set_sharp_from_angle(angle=math.radians(angle))
    return obj


def apply_modifiers(obj):
    """Applique toute la pile de modificateurs sans opérateur (marche aussi via le MCP)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    old = obj.data
    name = old.name
    obj.modifiers.clear()
    obj.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    me.name = name
    return obj


def subdivide(obj, levels=3, apply=True):
    """Subdivision Catmull-Clark. Les plis (crease) gardent les arêtes de style."""
    sub = obj.modifiers.new("Lissage", 'SUBSURF')
    sub.levels = sub.render_levels = levels
    if apply:
        apply_modifiers(obj)
    return obj


def bevel(obj, width, segments=2, limit_angle=30):
    b = obj.modifiers.new("Arrondi", 'BEVEL')
    b.width, b.segments = width, segments
    b.limit_method, b.angle_limit = 'ANGLE', math.radians(limit_angle)
    return b


def solidify(obj, thickness, offset=0.0):
    s = obj.modifiers.new("Epaisseur", 'SOLIDIFY')
    s.thickness, s.offset = thickness, offset
    return s


def _place(bm, location, rotation, scale):
    mat = Matrix.Translation(location) @ Euler(rotation).to_matrix().to_4x4() @ Matrix.Diagonal((*scale, 1))
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts)


def _prim(name, bm, coll, location, rotation, scale, material, parent):
    _place(bm, Vector(location), rotation, scale)
    return mesh_object(name, bm, coll, [material] if material else [], parent)


def box(name, coll, size=(1, 1, 1), location=(0, 0, 0), rotation=(0, 0, 0), material=None, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    return _prim(name, bm, coll, location, rotation, size, material, parent)


def cylinder(name, coll, radius, depth, location=(0, 0, 0), rotation=(0, 0, 0), segments=64,
             caps=True, radius2=None, material=None, parent=None):
    """Cylindre (ou cône si radius2) d'axe Z local. rotation=(pi/2,0,0) pour un axe le long de Y."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=segments,
                          radius1=radius, radius2=radius if radius2 is None else radius2, depth=depth)
    return _prim(name, bm, coll, location, rotation, (1, 1, 1), material, parent)


def sphere(name, coll, radius, location=(0, 0, 0), rotation=(0, 0, 0), scale=(1, 1, 1),
           segments=48, rings=24, material=None, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius)
    return _prim(name, bm, coll, location, rotation, scale, material, parent)


def torus(name, coll, major, minor, location=(0, 0, 0), rotation=(0, 0, 0), scale=(1, 1, 1),
          major_segments=96, minor_segments=24, material=None, parent=None):
    """Tore d'axe Z local."""
    bm = bmesh.new()
    grid = []
    for i in range(major_segments):
        a = 2 * math.pi * i / major_segments
        row = []
        for j in range(minor_segments):
            b = 2 * math.pi * j / minor_segments
            r = major + minor * math.cos(b)
            row.append(bm.verts.new((r * math.cos(a), r * math.sin(a), minor * math.sin(b))))
        grid.append(row)
    for i in range(major_segments):
        for j in range(minor_segments):
            i2, j2 = (i + 1) % major_segments, (j + 1) % minor_segments
            bm.faces.new((grid[i][j], grid[i2][j], grid[i2][j2], grid[i][j2]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _prim(name, bm, coll, location, rotation, scale, material, parent)


# ======================================================================== loft de sections


def loft(name, coll, stations, section, materials, strip_material=None,
         caps=((0.012, 0.8), (-0.006, 0.85)), crease_ends=(0.55, 0.8), crease_profile=None, parent=None):
    """Volume lisse par sections successives le long de X : carrosserie, fuselage, coque, flacon…

    stations : liste de tuples (x, *params), x décroissant de l'avant vers l'arrière de préférence.
    section(*params) : demi-section [(y, z), ...] partant de la ligne médiane basse (y = 0), passant
        par le côté +Y et finissant sur la ligne médiane haute (y = 0). Même nombre de points partout ;
        le côté -Y est obtenu par symétrie.
    materials : liste de matériaux (emplacements 0, 1, 2…).
    strip_material(k, xm) -> indice d'emplacement pour la bande k de la demi-section (0 = bande du bas)
        dans le tronçon dont le milieu est à x = xm. Sert à peindre vitres, montants, soubassement.
    caps : ((dx, échelle) avant, (dx, échelle) arrière) ; chaque bout est fermé par une couronne de
        quads rétrécie + un n-gone, ce qui reste net après subdivision. None = bout ouvert.
    crease_ends : plis (0..1) sur les anneaux de bout.
    crease_profile : {rang du point dans la demi-section: pli 0..1} = arêtes de style longitudinales.
    Renvoie l'objet (cage non subdivisée) : enchaîner avec subdivide().
    """
    bm = bmesh.new()
    rings = []
    half = None
    for st in stations:
        x, params = st[0], st[1:]
        R = section(*params)
        if half is None:
            half = len(R)
        elif len(R) != half:
            raise ValueError("Toutes les demi-sections doivent avoir le même nombre de points")
        loop = list(R) + [(-y, z) for (y, z) in reversed(R[1:-1])]
        rings.append([bm.verts.new((x, y, z)) for (y, z) in loop])
    N = len(rings[0])

    for i in range(len(rings) - 1):
        xm = (stations[i][0] + stations[i + 1][0]) / 2
        a, b = rings[i], rings[i + 1]
        for k in range(N):
            rk = k if k < half - 1 else N - 1 - k
            f = bm.faces.new((a[k], a[(k + 1) % N], b[(k + 1) % N], b[k]))
            f.material_index = strip_material(rk, xm) if strip_material else 0

    def cap(ring, dx, scale):
        cz = sum(v.co.z for v in ring) / len(ring)
        inner = [bm.verts.new((v.co.x + dx, v.co.y * scale, cz + (v.co.z - cz) * scale)) for v in ring]
        for k in range(N):
            bm.faces.new((ring[k], ring[(k + 1) % N], inner[(k + 1) % N], inner[k]))
        bm.faces.new(inner)

    if caps:
        if caps[0]:
            cap(rings[0], *caps[0])
        if caps[1]:
            cap(rings[-1], *caps[1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    cl = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    if crease_ends:
        for ring, val in ((rings[0], crease_ends[0]), (rings[-1], crease_ends[1])):
            if val:
                for k in range(N):
                    bm.edges.get((ring[k], ring[(k + 1) % N]))[cl] = val
    for idx, val in (crease_profile or {}).items():
        for i in range(len(rings) - 1):
            for j in {idx % N, (N - idx) % N}:
                e = bm.edges.get((rings[i][j], rings[i + 1][j]))
                if e:
                    e[cl] = val
    return mesh_object(name, bm, coll, materials, parent)


def cut(obj, cutters, material=None, remove_cutters=True):
    """Soustrait des volumes (passages de roues, ouvertures…) avec le solveur booléen EXACT.

    Appliquer la subdivision AVANT la découpe : un booléen sur une cage non subdivisée donne des
    bords mous et mal placés. `material` habille les faces de coupe (ex. intérieur de passage de roue).
    """
    bm = bmesh.new()
    for c in cutters:
        start = len(bm.verts)
        bm.from_mesh(c.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.transform(bm, matrix=c.matrix_world, verts=bm.verts[start:])
    tool = mesh_object("_outil_decoupe", bm, obj.users_collection[0], [material] if material else [])
    mod = obj.modifiers.new("Decoupe", 'BOOLEAN')
    mod.operation, mod.solver, mod.object = 'DIFFERENCE', 'EXACT', tool
    if hasattr(mod, "material_mode"):
        mod.material_mode = 'TRANSFER'
    apply_modifiers(obj)
    me = tool.data
    bpy.data.objects.remove(tool, do_unlink=True)
    bpy.data.meshes.remove(me)
    if remove_cutters:
        for c in cutters:
            m = c.data
            bpy.data.objects.remove(c, do_unlink=True)
            if m.users == 0:
                bpy.data.meshes.remove(m)
    return obj


# ======================================================================== détails plaqués sur une surface


def surface_point(target, origin, direction):
    """Premier impact d'un rayon (repère monde) sur `target`. Renvoie (point, normale) ou (None, None)."""
    mw = target.matrix_world
    inv = mw.inverted()
    o = inv @ Vector(origin)
    d = (inv.to_3x3() @ Vector(direction)).normalized()
    ok, loc, nor, _ = target.ray_cast(o, d)
    if not ok:
        return None, None
    return mw @ loc, (mw.to_3x3().inverted().transposed() @ nor).normalized()


def ribbon(a0, a1, b0, b1, n):
    """Deux lignes de n origines de rayons : bord a de a0 à a1, bord b de b0 à b1."""
    a0, a1, b0, b1 = map(Vector, (a0, a1, b0, b1))
    return ([a0.lerp(a1, i / (n - 1)) for i in range(n)], [b0.lerp(b1, i / (n - 1)) for i in range(n)])


def surface_strips(name, coll, target, pairs, direction, material, lift=0.004, thickness=0.01,
                   bevel_width=None, smooth_angle=50, parent=None):
    """Rubans qui épousent `target` : joints, feux, grilles, lamelles, bandes déco, poignées.

    pairs : liste de (ligne_a, ligne_b) (voir ribbon) ; les rayons partent de ces points dans
    `direction` (vers la surface). Chaque paire devient un ruban de quads décollé de `lift` le long
    de la normale, épaissi par Solidify. Garder lift ≥ 1 mm pour éviter le scintillement.
    Les points sans impact sont ignorés (bord de pièce).
    """
    verts, faces = [], []
    for line_a, line_b in pairs:
        start, n = len(verts), 0
        for oa, ob in zip(line_a, line_b):
            pa, na = surface_point(target, oa, direction)
            pb, nb = surface_point(target, ob, direction)
            if pa is None or pb is None:
                continue
            verts += [pa + na * lift, pb + nb * lift]
            n += 1
        for i in range(n - 1):
            j = start + 2 * i
            faces.append((j, j + 2, j + 3, j + 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.materials.append(material)
    o = add_object(name, me, coll, parent)
    solidify(o, thickness)
    if bevel_width is None:
        bevel_width = thickness * 0.4
    if bevel_width:
        bevel(o, bevel_width, 2)
    smooth(o, smooth_angle)
    return o


# ======================================================================== roues


def wheel(name, coll, center, radius=0.325, width=0.245, side=1, mats=None, style="turbine",
          spokes=12, parent=None):
    """Roue complète (pneu, jante, disque, moyeu, étrier) sous un Empty, axe le long de Y.

    side = +1 pour une roue côté +Y (gauche), -1 côté -Y : la face de la jante regarde vers l'extérieur.
    mats : dict avec les clés pneu, jante, jante_fond, disque, etrier (créées si absentes).
    style : "turbine" (ailettes inclinées), "rayons" (branches plates) ou "plein" (enjoliveur).
    """
    defaults = {"pneu": "caoutchouc", "jante": "alu", "jante_fond": "alu_sombre", "disque": "acier", "etrier": "alu_sombre"}
    mats = dict(mats or {})
    for k, kind in defaults.items():
        if k not in mats:      # matériaux par défaut partagés entre toutes les roues
            mats[k] = bpy.data.materials.get(f"Kit_Roue_{k}") or preset(f"Kit_Roue_{k}", kind)
    cx, cy, cz = center
    s = 1 if side >= 0 else -1
    R, W = radius, width
    axle = (math.pi / 2, 0, 0)                      # axe local Z -> -Y monde
    root = empty(name, coll, (cx, cy, cz), axle, display='CIRCLE', size=R * 1.05, parent=parent)
    parts = []

    minor = R * 0.246
    t = torus(f"{name}_Pneu", coll, R - minor, minor, (cx, cy, cz), axle, (1, 1, (W / 2) / minor),
              128, 32, mats["pneu"])
    parts.append(t)

    def disc(tag, r, d, off, m, seg=96):
        parts.append(cylinder(f"{name}_{tag}", coll, r, d, (cx, cy + s * off, cz), axle, seg, material=m))

    disc("Fond_Jante", R * 0.63, W * 0.57, -W * 0.14, mats["jante_fond"])
    disc("Disque", R * 0.49, W * 0.09, W * 0.18, mats["disque"])
    disc("Moyeu", R * 0.17, W * 0.2, W * 0.35, mats["jante"], 32)
    parts.append(torus(f"{name}_Bord_Jante", coll, R * 0.61, R * 0.034, (cx, cy + s * W * 0.39, cz), axle,
                       (1, 1, 1), 128, 12, mats["jante"]))
    if style == "plein":
        disc("Enjoliveur", R * 0.6, W * 0.06, W * 0.34, mats["jante"])
    else:
        n = spokes
        for k in range(n):
            a = k * 2 * math.pi / n
            if style == "turbine":
                rot, size, rr = (s * math.radians(32), a, 0), (R * 0.46, R * 0.068, R * 0.092), R * 0.37
            else:
                rot, size, rr = (0, a, 0), (R * 0.45, R * 0.05, R * 0.1), R * 0.36
            loc = (cx + rr * math.cos(a), cy + s * W * 0.31, cz - rr * math.sin(a))
            parts.append(box(f"{name}_Branche", coll, size, loc, rot, mats["jante"]))
    cal = box(f"{name}_Etrier", coll, (R * 0.18, W * 0.2, R * 0.37),
              (cx - R * 0.37 if cx > 0 else cx + R * 0.37, cy + s * W * 0.12, cz + R * 0.15),
              (0, 0, 0), mats["etrier"])
    bevel(cal, R * 0.035)
    for o in parts:
        bevel(o, R * (0.009 if "_Branche" in o.name else 0.018))
        smooth(o, 35)
    for o in parts + [cal]:
        set_parent(o, root)
    smooth(cal, 35)
    return root


# ======================================================================== mesures


def bounds(objs):
    """Boîte englobante monde (min, max) des objets maillés, modificateurs compris."""
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in objs:
        if o.type != 'MESH':
            continue
        ev = o.evaluated_get(dg)
        for c in ev.bound_box:
            p = ev.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi
