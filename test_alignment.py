"""Headless alignment check: the Blender camera of camera-bearing scenes must
project points like the painted background's camera (square pixels, focal H in
the 512x274 display frame, optical axis at display row 191.8).

    blender.exe --background --python test_alignment.py [-- DiscDir]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _k in list(sys.modules):
    if _k.startswith("athena_scene_importer"):
        del sys.modules[_k]

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

import athena_scene_importer as at
from athena_scene_importer import athenalib as al
import testdata

_argv = testdata.after_dashdash()
FOLDER = testdata.folder(_argv[0] if _argv else None)
SCENES = ["d1_raw001", "d1_raw003", "d1_raw009", "d2_raw028", "d2_raw040", "d2_raw053",
          "d1_tim088", "d1_tim103", "d1_tim107", "d1_tim110", "d1_tim112"]


def to_blender(v):
    return Vector((v[0], v[2], -v[1]))


def check(ident, discs):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    res = at.import_scene(bpy.context, FOLDER, ident)
    assert res == {"FINISHED"}, res
    scene = bpy.context.scene
    cam_obj = next(o for o in bpy.data.objects if o.get("ath_camera") and o.get("ath_scene") == ident)
    bpy.context.view_layer.update()
    data = al.load_scene(discs, ident)
    cam = data["camera"]
    assert cam is not None
    R, eye = al.camera_frame(cam)
    H = cam["H"]
    W, Hh = data["w"], data["h"]
    s = at.SCENE_SCALE

    def world(v):
        p = [eye[k] + sum(R[m][k] * v[m] for m in range(3)) for k in range(3)]
        return to_blender([c * s for c in p])

    # optical axis: the look-at target must land at the GTE principal point:
    # framebuffer (256, 112) -> display (256, 112 * 274/160 = 191.8) in the 512x274 frame
    py0 = 112.0 * Hh / 160.0
    tgt = [cam["target"][k] * s for k in range(3)]
    co = world_to_camera_view(scene, cam_obj, to_blender(tgt))
    px, py = co.x * W, (1.0 - co.y) * Hh
    assert abs(px - 256.0) < 0.05, (ident, px)
    assert abs(py - py0) < 0.6, (ident, py)
    err = max(abs(px - 256.0), abs(py - py0))

    # painted-background projection: square pixels, focal length H display pixels
    # px = 256 + H*vx/vz, py = 191.8 + H*vy/vz (checked on axis, vertical and off-axis)
    for vx, vy in ((0.0, -600.0), (0.0, 400.0), (0.0, 900.0),
                   (-500.0, 0.0), (500.0, 0.0), (700.0, -300.0), (-700.0, 350.0)):
        vz = 2500.0
        co = world_to_camera_view(scene, cam_obj, world((vx, vy, vz)))
        px, py = co.x * W, (1.0 - co.y) * Hh
        ex, ey = 256.0 + H * vx / vz, py0 + H * vy / vz
        assert abs(px - ex) < 0.6, (ident, vx, vy, px, ex)
        assert abs(py - ey) < 0.6, (ident, vx, vy, py, ey)
        err = max(err, abs(px - ex), abs(py - ey))
    print("%s: H=%d roll=%.1f deg  axis+vertical+horizontal max error %.2f px" % (
        ident, H, cam["roll_deg"], err))
    return err


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    at.register()
    at._get_disc_dir = lambda context: FOLDER
    _, discs = at._scan_scenes(FOLDER)
    errs = [check(i, discs) for i in SCENES]
    at.unregister()
    print("ALIGNMENT TEST PASSED: max error %.2f px" % max(errs))
    assert max(errs) < 0.6


if __name__ == "__main__":
    main()
