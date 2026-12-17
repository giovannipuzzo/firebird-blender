# Firebird Trans Am (3e génération) — modélisation procédurale Blender

Voiture **inspirée de** la Pontiac Firebird Trans Am de 3e génération (1982–1992), entièrement générée par un script Python (`bpy` + `bmesh`) pour Blender 5.x. Deux finitions : **rouge** et **noir avec jantes dorées**.

| Noir | Rouge |
|---|---|
| ![](rendus/noir/avant.png) | ![](rendus/rouge/avant.png) |
| ![](rendus/noir/arriere.png) | ![](rendus/rouge/arriere.png) |
| ![](rendus/noir/profil.png) | ![](rendus/rouge/profil.png) |

Détails (noir) : ![](rendus/noir/detail_av.png) ![](rendus/noir/habitacle.png)

## Contenu
- `firebird_v2.py` — le script qui construit la voiture, le studio et les rendus
- `lib/kit_modelisation.py` — boîte à outils de modélisation (loft, booléens, détails plaqués, roues…)
- `lib/studio_rendu.py` — studio photo et vues automatiques (Cycles)
- `blend/firebird_v2.blend` (rouge), `blend/firebird_v2_noir.blend` (noir)
- `rendus/` — rendus HD 2560×1440

## Utilisation
```bash
# aperçu rapide (rouge)
blender -b --factory-startup --python firebird_v2.py -- ./sortie apercu
# rendus HD en noir
blender -b --factory-startup --python firebird_v2.py -- ./sortie hd avant,arriere,profil noir
```
Dimensions obtenues : L 4,91 m · l 2,15 m (rétros compris) · h 1,27 m.

Projet non officiel, aucun logo ni marque reproduit.
