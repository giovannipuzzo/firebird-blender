"""Studio photo et rendus Cycles pour Blender (testé sur Blender 5.3).

Deux usages.

1. Ligne de commande, sur un .blend existant (le fichier n'est pas modifié) :
   Blender -b scene.blend --python studio_rendu.py -- --sortie DOSSIER
           [--cible OBJET_OU_COLLECTION] [--vues avant,arriere,profil,dessus] [--hd | --apercu]
           [--echantillons N] [--studio] [--prefixe nom_] [--format 1920x1080]
   --studio ajoute sol, ciel et lumières (sinon : seulement s'il n'y a aucune lumière dans la scène).
   La dernière ligne affichée commence par RESULTAT_RENDU suivi d'un JSON {vue: chemin ou null}.

2. Module, dans un script de construction :
   sys.path.insert(0, "<skill>/scripts"); import studio_rendu as S
   lo, hi = S.bounds(objets); S.studio(lo, hi); cam = S.camera()
   S.settings(hd=False); S.render_views(cam, S.auto_views(lo, hi), dossier)

Repère supposé : X = avant de l'objet, Y = gauche, Z = haut, sol à z = min de l'objet.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

STUDIO = "Studio"


def bounds(objs):
    """Boîte englobante monde (min, max) des maillages, modificateurs compris."""
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in objs:
        if o.type not in {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT'}:
            continue
        ev = o.evaluated_get(dg)
        for c in ev.bound_box:
            p = ev.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    if lo.x > hi.x:
        raise RuntimeError("Aucun objet visible à cadrer")
    return lo, hi


def targets(name=None, scene=None):
    """Objets à cadrer : une collection, un objet et ses enfants, ou tout ce qui se rend (hors studio)."""
    scene = scene or bpy.context.scene
    if name and name in bpy.data.collections:
        return [o for o in bpy.data.collections[name].all_objects if not o.hide_render]
    if name and name in bpy.data.objects:
        root = bpy.data.objects[name]
        return [root] + [o for o in root.children_recursive if not o.hide_render]
    if name:
        raise RuntimeError(f"Ni objet ni collection nommé « {name} »")
    studio = bpy.data.collections.get(STUDIO)
    skip = set(studio.all_objects) if studio else set()

    def is_floor(o):                                   # plan plat et grand : sol d'un autre studio
        d = o.dimensions
        return o.type == 'MESH' and d.z < 1e-3 and max(d.x, d.y) > 10
    return [o for o in scene.objects
            if not o.hide_render and o not in skip and o.visible_get() and not is_floor(o)]


def _coll(scene):
    c = bpy.data.collections.get(STUDIO)
    if c is None:
        c = bpy.data.collections.new(STUDIO)
    if c.name not in scene.collection.children:
        scene.collection.children.link(c)
    return c


def _aim(obj, loc, target):
    obj.location = loc
    d = Vector(target) - Vector(loc)
    if abs(d.normalized().z) > 0.999:
        # Vue verticale : to_track_quat n'a plus de « haut » fiable et peut tourner l'image de 90°.
        # On fixe l'orientation pour que l'axe X (la longueur de l'objet) soit horizontal dans l'image.
        obj.rotation_euler = (0, 0, 0) if d.z < 0 else (math.pi, 0, 0)
    else:
        obj.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def studio(lo, hi, scene=None, floor=True, world_strength=0.5, power=1.0, sky=((0.85, 0.87, 0.9), (0.45, 0.55, 0.7), (0.22, 0.32, 0.52))):
    """Sol gris, ciel en dégradé et éclairage trois points + soleil, à l'échelle de l'objet.

    Les puissances sont réglées pour un objet de 4,9 m et suivent le carré de la taille : la même
    exposition vaut pour une voiture ou un flacon de 25 cm. `power` multiplie toutes les lampes.
    Crée la collection « Studio » et un monde « Ciel_Studio » (l'ancien monde reste dans le fichier).
    """
    scene = scene or bpy.context.scene
    coll = _coll(scene)
    c = (lo + hi) / 2
    L = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    k = L / 4.87
    base = Vector((c.x, c.y, lo.z))
    made = {}

    if floor and "Studio_Sol" not in bpy.data.objects:
        m = bpy.data.materials.new("Studio_Sol")
        if m.node_tree is None:
            m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        b.inputs["Base Color"].default_value = (0.22, 0.225, 0.235, 1)
        b.inputs["Roughness"].default_value = 0.5
        me = bpy.data.meshes.new("Studio_Sol")
        s = 12 * L
        me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
        me.materials.append(m)
        o = bpy.data.objects.new("Studio_Sol", me)
        o.location = base
        coll.objects.link(o)
        made["sol"] = o

    w = bpy.data.worlds.new("Ciel_Studio")
    if w.node_tree is None:
        w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    tc, sep = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp, bg, out = nt.nodes.new('ShaderNodeValToRGB'), nt.nodes.new('ShaderNodeBackground'), nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['Z'], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs['Color'])
    nt.links.new(bg.outputs[0], out.inputs[0])
    cr = ramp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0.0, (*sky[0], 1)
    cr.elements[1].position, cr.elements[1].color = 1.0, (*sky[2], 1)
    cr.elements.new(0.3).color = (*sky[1], 1)
    bg.inputs['Strength'].default_value = world_strength
    scene.world = w
    made["monde"] = w

    aim_at = base + Vector((0, 0, 0.1 * L))

    def area(name, rel, energy, size):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy = energy * k * k * power
        ld.shape, ld.size, ld.size_y = 'RECTANGLE', size[0] * L, size[1] * L
        o = bpy.data.objects.new(name, ld)
        coll.objects.link(o)
        _aim(o, base + Vector(rel) * L, aim_at)
        made[name] = o

    area("Studio_Softbox_Haut", (0, 0, 1.23), 900, (1.64, 0.51))
    area("Studio_Cle", (1.13, -1.03, 0.62), 320, (0.62, 0.62))
    area("Studio_Contre_Jour", (-1.33, 0.82, 0.62), 450, (0.82, 0.41))
    sd = bpy.data.lights.new("Studio_Soleil", 'SUN')
    sd.energy, sd.angle = 1.5 * power, math.radians(8)
    so = bpy.data.objects.new("Studio_Soleil", sd)
    coll.objects.link(so)
    _aim(so, base + Vector((4, -2, 8)), base)
    made["soleil"] = so
    return made


def camera(name="Camera_Studio", lens=50, scene=None):
    """Caméra dédiée, devenue caméra active de la scène."""
    scene = scene or bpy.context.scene
    cam = bpy.data.objects.get(name)
    if cam is None:
        cd = bpy.data.cameras.new(name)
        cam = bpy.data.objects.new(name, cd)
        _coll(scene).objects.link(cam)
    cam.data.lens = lens
    cam.data.clip_end = 1000
    scene.camera = cam
    return cam


def auto_views(lo, hi, names=("avant", "arriere", "profil", "dessus")):
    """Points de vue classiques {nom: (position, cible)} à l'échelle de l'objet, pour un objectif de 50 mm."""
    c = (lo + hi) / 2
    L = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    h = hi.z - lo.z
    target = Vector((c.x, c.y, lo.z + 0.43 * h))
    rel = {
        "avant": (1.355, -1.027, 0.257),       # 3/4 avant gauche du spectateur
        "arriere": (-1.314, 1.006, 0.298),     # 3/4 arrière
        "profil": (0.0, -1.95, 0.154),
        "dessus": (0.002, 0.0, 2.26),
        "face": (1.95, 0.0, 0.2),
        "dos": (-1.95, 0.0, 0.2),
        "plongee": (1.3, -1.3, 1.25),
    }
    out = {}
    for n in names:
        if n not in rel:
            raise ValueError(f"Vue inconnue « {n} » ; possibles : {', '.join(rel)}")
        r = Vector(rel[n]) * L
        out[n] = (Vector((c.x, c.y, lo.z)) + r, target)
    return out


def settings(hd=False, samples=None, resolution=None, look="AgX - Medium High Contrast", scene=None):
    """Cycles, débruitage, AgX. Aperçu : 960×540 et 32 échantillons. HD : 2560×1440 et 160."""
    scene = scene or bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = samples or (160 if hd else 32)
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = resolution or ((2560, 1440) if hd else (960, 540))
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = look
    except Exception:
        pass


def gpu(scene=None):
    """Active le GPU (Metal, OptiX, CUDA, HIP, oneAPI). Modifie les préférences : en arrière-plan seulement."""
    if not bpy.app.background:
        return "ignoré : session ouverte (préférences de l'utilisateur)"
    scene = scene or bpy.context.scene
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('METAL', 'OPTIX', 'CUDA', 'HIP', 'ONEAPI'):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == kind]
        if devs:
            for d in prefs.devices:
                d.use = True
            scene.cycles.device = 'GPU'
            return kind
    scene.cycles.device = 'CPU'
    return 'CPU'


def render_views(cam, views, folder, prefix="", scene=None):
    """Rend chaque vue en PNG et vérifie que le fichier existe vraiment. Renvoie {vue: chemin ou None}."""
    scene = scene or bpy.context.scene
    os.makedirs(folder, exist_ok=True)
    first = None
    result = {}
    for name, (loc, target) in views.items():
        _aim(cam, loc, target)
        first = first or (loc, target)
        path = os.path.join(folder, f"{prefix}{name}.png")
        if os.path.exists(path):
            os.remove(path)
        scene.render.filepath = path
        try:
            bpy.ops.render.render(write_still=True)
        except Exception as e:                       # noqa: BLE001
            print(f"ECHEC_RENDU {name}: {e}")
        ok = os.path.exists(path) and os.path.getsize(path) > 0
        result[name] = path if ok else None
        print(f"VUE {name}: {'ok ' + path if ok else 'MANQUANTE'}", flush=True)
    if first:
        _aim(cam, *first)
    return result


def _cli():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

    def opt(flag, default=None):
        return argv[argv.index(flag) + 1] if flag in argv else default

    folder = opt("--sortie", os.getcwd())
    names = opt("--vues", "avant,arriere,profil").split(",")
    hd = "--hd" in argv
    fmt = opt("--format")
    res = tuple(int(v) for v in fmt.lower().split("x")) if fmt else None
    samples = int(opt("--echantillons")) if opt("--echantillons") else None
    scene = bpy.context.scene
    objs = targets(opt("--cible"))
    lo, hi = bounds(objs)
    has_light = any(o.type == 'LIGHT' and not o.hide_render for o in scene.objects)
    if "--studio" in argv or not has_light:
        studio(lo, hi)
    cam = camera()
    settings(hd=hd, samples=samples, resolution=res)
    device = gpu()
    print(f"Cadrage {tuple(round(v, 3) for v in lo)} -> {tuple(round(v, 3) for v in hi)} ; calcul : {device}", flush=True)
    result = render_views(cam, auto_views(lo, hi, names), folder, opt("--prefixe", ""))
    print("RESULTAT_RENDU " + json.dumps(result), flush=True)


if __name__ == "__main__":
    _cli()
