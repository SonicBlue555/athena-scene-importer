"""Headless check: register the Athena scene add-on, scan scenes, import, toggles, unregister.

    blender.exe --background --python test_operator.py [-- DiscDir]
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _k in list(sys.modules):
    if _k.startswith("athena_scene_importer"):
        del sys.modules[_k]

import bpy
from mathutils import Vector, Matrix

import athena_scene_importer as at
from athena_scene_importer import athenalib as al
import testdata

_argv = testdata.after_dashdash()
FOLDER = testdata.folder(_argv[0] if _argv else None)

bpy.ops.wm.read_factory_settings(use_empty=True)
at.register()
assert at.bl_info["name"] == "Athena Scene Importer", at.bl_info["name"]
at._get_disc_dir = lambda context: FOLDER

items, discs = at._scan_scenes(FOLDER)
assert len(discs) == 3, discs
assert len(items) == 1283, len(items)
labels = {i[0]: i[1] for i in items}
print("scenes:", len(items), "| sample:", labels["d1_raw001"], "|", labels["d1_tim079"])
assert labels["d1_tim079"] == "d1_tim079 — 512x240 → 512x384", labels["d1_tim079"]
assert labels["d1_raw001"] == "scene 32 · d1_raw001 — 512x160 → 512x274 · camera H=964", labels["d1_raw001"]
assert labels["d2_raw060"].endswith("· 2D"), labels["d2_raw060"]
assert labels["d1_tim107"].startswith("scene 8 · d1_tim107 "), labels["d1_tim107"]

def _items(search, category="all", disc="all"):
    ns = type("NS", (), {"search": search, "category": category, "disc": disc})
    return at._scene_items(ns, bpy.context)


# Categories: game backgrounds (512x160 TIMs + raw blocks, with their cameras) and menu TIMs.
assert sum(1 for i in items if i[3] == "field") == 1065
assert sum(1 for i in items if i[3] == "menu") == 218
assert len(_items("", "field")) == 1065
assert len(_items("", "menu")) == 218
assert len(_items("", "all")) == 1283
assert len(_items("camera", "field")) == 766      # 701 TIM + 65 raw cameras
assert len(_items("· 2D", "field")) == 299
assert len(_items("512x384", "menu")) == 218
assert all("512x384" in i[1] for i in _items("", "menu"))
assert not any("512x384" in i[1] for i in _items("", "field"))
assert any(i[0] == "d1_tim088" for i in _items("camera", "field"))
assert [i[0] for i in _items("d2_raw053", "all")] == ["d2_raw053"]
assert _items("d1_tim088", "menu")[0][0] == "none"
assert _items("zzz-no-such-scene", "all")[0][0] == "none"
print("category + search filter OK")

# Disc filter: per-disc counts (field / menu / all)
assert [len(_items("", "field", d)) for d in ("1", "2", "3")] == [86, 572, 407]
assert [len(_items("", "menu", d)) for d in ("1", "2", "3")] == [45, 100, 73]
assert [len(_items("", "all", d)) for d in ("1", "2", "3")] == [131, 672, 480]
assert [i[0] for i in _items("scene 9 ·", "field", "1")] == ["d1_tim110"]
assert [i[0] for i in _items("scene 8 ·", "field", "1")] == ["d1_tim107"]
assert [i[0] for i in _items("scene 0 (part 2)", "field", "2")] == ["d2_tim881"]
assert _items("d1_tim088", "field", "2")[0][0] == "none"
assert _items("scene 9 ·", "field", "2")[0][0].startswith("d2_")  # scene numbers are per disc
assert all(i[0].startswith("d3_") for i in _items("", "all", "3"))
print("disc filter OK")


def _cam(ident):
    return next(o for o in bpy.data.objects if o.get("ath_camera") and o.get("ath_scene") == ident)


def _card(ident):
    return next(o for o in bpy.data.objects if o.get("ath_bg_card") and o.get("ath_scene") == ident)


def _root(import_name):
    return next(c for c in bpy.data.collections if c.get("ath_root") and c.get("ath_import") == import_name)


def _child(root, prefix):
    return next(c for c in root.children if c.name.startswith(prefix))


# ---- full-screen menu TIM scene: 512x240 -> 512x384, framing camera ------------
result = bpy.ops.import_scene.athena_scene("EXEC_DEFAULT", category="menu", scene_name="d1_tim079")
assert result == {"FINISHED"}, result
scene = bpy.context.scene
cam = _cam("d1_tim079")
card = _card("d1_tim079")
assert cam.name == "d1_tim079_Camera" and card.name == "d1_tim079_BG", (cam.name, card.name)
tex = next(n for n in card.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
print("d1_tim079: image", tuple(tex.image.size), "res", scene.render.resolution_x, scene.render.resolution_y)
assert card.parent == cam
assert tuple(tex.image.size) == (512, 384), tuple(tex.image.size)
assert tex.interpolation == "Closest"
assert (scene.render.resolution_x, scene.render.resolution_y) == (512, 384)
assert (scene.render.pixel_aspect_x, scene.render.pixel_aspect_y) == (1.0, 1.0)
assert scene.camera == cam
assert cam.data.sensor_fit == "VERTICAL" and abs(cam.data.angle - at.FRAMING_FOV) < 1e-6
assert abs(cam.data.shift_y) < 1e-6
assert cam.matrix_world == Matrix.Identity(4)
assert len(cam.constraints) == 0 and not any(o.get("ath_focus") and o.get("ath_import") == "ATH d1_tim079" for o in bpy.data.objects)
assert abs(card.location.z + at.CARD_DIST) < 1e-6 and abs(card.location.y) < 1e-6
# Outliner: root "ATH d1_tim079" with Cameras / Backgrounds children
root = _root("ATH d1_tim079")
assert root.name == "ATH d1_tim079" and root.name in scene.collection.children
cams_col, bg_col = _child(root, "Cameras"), _child(root, "Backgrounds")
assert cam.name in cams_col.objects and card.name in bg_col.objects
assert not bg_col.hide_viewport and not bg_col.hide_render
bgs = cam.data.background_images
assert len(bgs) == 1 and bgs[0].image is tex.image and bgs[0].source == "IMAGE"
assert abs(bgs[0].alpha - 1.0) < 1e-6 and bgs[0].frame_method == "STRETCH"
assert not cam.data.show_background_images  # planes mode on import, RE2-style
print("full-screen 2D TIM OK")

# ---- camera raw scene: d1_raw001 (H=964) ---------------------------------------
result = bpy.ops.import_scene.athena_scene("EXEC_DEFAULT", category="field", scene_name="d1_raw001")
assert result == {"FINISHED"}, result
cam = _cam("d1_raw001")
card = _card("d1_raw001")
tex = next(n for n in card.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
assert tuple(tex.image.size) == (512, 274), tuple(tex.image.size)
assert (scene.render.resolution_x, scene.render.resolution_y) == (512, 274)
assert abs(cam.data.angle - 2.0 * math.atan(137.0 / 964.0)) < 1e-6, cam.data.angle
assert abs(cam.data.shift_y - 0.2) < 1e-6
s = at.SCENE_SCALE
eye = cam.matrix_world.translation
exp = Vector((3072 * s, -171977 * s, 2371 * s))
assert (eye - exp).length < 1e-4, (tuple(eye), tuple(exp))
d = Vector((19362 - 3072, -3856 + 2371, -172916 + 171977)).normalized()
d_b = Vector((d.x, d.z, -d.y))
fwd = cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
assert (fwd - d_b).length < 1e-5, (tuple(fwd), tuple(d_b))
right = cam.matrix_world.to_3x3() @ Vector((1.0, 0.0, 0.0))
assert abs(right.z) < 1e-6, right  # roll = 0 -> camera right vector is horizontal
# RE2-style camera rig: focus empty at the look-at target + TRACK_TO constraint
focus = bpy.data.objects["d1_raw001_Focus"]
assert focus.get("ath_focus") and (focus.location - Vector((19362 * s, -172916 * s, 3856 * s))).length < 1e-4
assert len(cam.constraints) == 1 and cam.constraints[0].type == "TRACK_TO"
assert cam.constraints[0].target == focus and cam.constraints[0].track_axis == "TRACK_NEGATIVE_Z"
assert cam.constraints[0].up_axis == "UP_Y"
assert cam.show_name
hh = at.CARD_DIST * math.tan(cam.data.angle_y * 0.5)
assert abs(card.location.z + at.CARD_DIST) < 1e-6
assert abs(card.location.y - 0.4 * hh) < 1e-5, (card.location.y, 0.4 * hh)
assert not card.hide_viewport and not card.hide_render
# Toggle Background Mode (RE2-style): planes -> camera Background Images -> planes
bpy.ops.athena.toggle_bg("EXEC_DEFAULT")
bgs = cam.data.background_images
assert cam.data.show_background_images and bgs[0].show_background_image
root = _root("ATH d1_raw001")
assert _child(root, "Backgrounds").hide_viewport and _child(root, "Backgrounds").hide_render
bpy.ops.athena.toggle_bg("EXEC_DEFAULT")
assert not cam.data.show_background_images and not bgs[0].show_background_image
assert not _child(root, "Backgrounds").hide_viewport and not _child(root, "Backgrounds").hide_render
print("camera scene d1_raw001 OK: eye %.2f,%.2f,%.2f fov %.2f deg" % (
    eye.x, eye.y, eye.z, math.degrees(cam.data.angle)))

# ---- roll scene d1_raw003 (roll_raw 53248 -> -31.2 deg) ------------------------
result = bpy.ops.import_scene.athena_scene("EXEC_DEFAULT", category="field", scene_name="d1_raw003")
assert result == {"FINISHED"}
cam = _cam("d1_raw003")
R, eye_raw = al.camera_frame(al.load_scene(discs, "d1_raw003")["camera"])
m3 = cam.matrix_world.to_3x3()
fwd = m3 @ Vector((0.0, 0.0, -1.0))
d = Vector((R[2][0], R[2][2], -R[2][1]))
assert (fwd - d).length < 1e-5
right = m3 @ Vector((1.0, 0.0, 0.0))
er = Vector((R[0][0], R[0][2], -R[0][1]))
assert (right - er).length < 1e-5
assert abs(right.z) > 0.2, right  # rolled camera: right vector is not horizontal
assert len(cam.constraints) == 0  # rolled camera keeps its matrix (TRACK_TO would drop the roll)
print("roll scene OK: right %s" % (tuple(round(c, 3) for c in right),))

# ---- TIM background camera scene: d1_tim088 (plaza, metadata prefix H=482) -----
result = bpy.ops.import_scene.athena_scene("EXEC_DEFAULT", disc="1", category="field", scene_name="d1_tim088")
assert result == {"FINISHED"}, result
cam = _cam("d1_tim088")
card = _card("d1_tim088")
tex = next(n for n in card.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
assert tuple(tex.image.size) == (512, 274) and (scene.render.resolution_x, scene.render.resolution_y) == (512, 274)
assert abs(cam.data.angle - 2.0 * math.atan(137.0 / 482.0)) < 1e-6, cam.data.angle
assert abs(cam.data.shift_y - 0.2) < 1e-6
exp = Vector((19708 * s, -185299 * s, 15606 * s))
assert (cam.matrix_world.translation - exp).length < 1e-4, tuple(cam.matrix_world.translation)
d = Vector((12671 - 19708, -5075 + 15606, -174906 + 185299)).normalized()
fwd = cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
assert (fwd - Vector((d.x, d.z, -d.y))).length < 1e-5
hh = at.CARD_DIST * math.tan(cam.data.angle_y * 0.5)
assert abs(card.location.y - 0.4 * hh) < 1e-5
print("TIM camera scene d1_tim088 OK: fov %.2f deg" % math.degrees(cam.data.angle))

# ---- 2D raw block: framing camera, 512x274 ------------------------------------
result = bpy.ops.import_scene.athena_scene("EXEC_DEFAULT", category="field", scene_name="d2_raw060")
assert result == {"FINISHED"}
cam = _cam("d2_raw060")
card = _card("d2_raw060")
tex = next(n for n in card.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
assert tuple(tex.image.size) == (512, 274)
assert (scene.render.resolution_x, scene.render.resolution_y) == (512, 274)
assert abs(cam.data.angle - at.FRAMING_FOV) < 1e-6 and abs(cam.data.shift_y) < 1e-6
assert cam.matrix_world == Matrix.Identity(4)
print("2D raw block OK")

# ---- area import: all scenes of an area as cameras + timeline markers -----------
def _areas(search, disc="all"):
    ns = type("NS", (), {"search": search, "disc": disc})
    return at._area_items(ns, bpy.context)

assert len(_areas("")) == 284
assert [len(_areas("", d)) for d in ("1", "2", "3")] == [17, 88 + 22 + 3, 114 + 40]
assert [i[0] for i in _areas("tim110", "1")] == ["d1_a02"]
assert _areas("zzz", "1")[0][0] == "none"
assert any(i[0] == "d1_a03" and "scenes 14-18" in i[1] for i in _areas("", "1"))
assert all(ord(ch) < 128 for i in _areas("", "1") for ch in i[1])  # ASCII labels
assert any(i[0] == "d1_tim110" and "area 2" in i[2] for i in _items("d1_tim110", "field", "1"))
print("area list OK")

result = bpy.ops.import_scene.athena_area("EXEC_DEFAULT", disc="1", area_name="d1_a02")
assert result == {"FINISHED"}, result
area_idents = ["d1_tim099", "d1_tim103", "d1_tim107", "d1_tim110",
               "d1_tim112", "d1_tim114", "d1_tim117", "d1_tim120"]
area_cams = [ident + "_Camera" for ident in area_idents]
root = _root("ATH d1_a02")
cams_col, bg_col = _child(root, "Cameras"), _child(root, "Backgrounds")
assert (scene.render.resolution_x, scene.render.resolution_y) == (512, 274)
assert scene.frame_start == 1 and scene.frame_end == 8
assert scene.camera == bpy.data.objects[area_cams[0]]
for i, ident in enumerate(area_idents):
    c = bpy.data.objects[area_cams[i]]
    assert c.get("ath_camera") and c.get("ath_scene") == ident and c.name in cams_col.objects
    H = al.load_scene(discs, ident)["camera"]["H"]
    assert abs(c.data.angle - 2.0 * math.atan(137.0 / H)) < 1e-6, (ident, H)
    fname = ident + "_Focus"
    assert fname in bpy.data.objects and fname in cams_col.objects
    assert c.constraints[0].type == "TRACK_TO" and c.constraints[0].target.name == fname
    bgp = bpy.data.objects[ident + "_BG"]
    assert bgp.get("ath_bg_card") and bgp.get("ath_scene") == ident and bgp.parent == c and bgp.name in bg_col.objects
# timeline markers F_01..F_08 bound to the cameras
markers = sorted(scene.timeline_markers, key=lambda m: m.frame)
assert [(m.name, m.frame, m.camera.name) for m in markers] == [
    ("F_%02d" % (i + 1), i + 1, area_cams[i]) for i in range(8)], markers
scene.frame_set(3)
assert scene.camera == bpy.data.objects[area_cams[2]], scene.camera.name
# RE2-style keyed backdrop planes: only the active cut's plane is visible per frame
for f in (1, 3, 8):
    scene.frame_set(f)
    vis = [i + 1 for i in range(8) if not bpy.data.objects[area_idents[i] + "_BG"].hide_viewport]
    assert vis == [f], (f, vis)
scene.frame_set(3)
print("area import OK: 8 cameras, markers F_01..F_08, frame 3 -> %s" % scene.camera.name)

# re-import replaces the previous area import (no duplicates)
n_obj = len(bpy.data.objects)
n_mark = len(scene.timeline_markers)
result = bpy.ops.import_scene.athena_area("EXEC_DEFAULT", disc="1", area_name="d1_a02")
assert result == {"FINISHED"}, result
assert len(bpy.data.objects) == n_obj and len(scene.timeline_markers) == n_mark, (len(bpy.data.objects), n_obj)
assert len([c for c in bpy.data.collections if c.get("ath_root") and c.get("ath_import") == "ATH d1_a02"]) == 1
print("area re-import replaces OK")

at.unregister()
print("OPERATOR TEST PASSED")
