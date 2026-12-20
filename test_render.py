"""Headless render check: the backdrop card must reproduce the scene's
display-aspect background in an F12 render (EEVEE, Standard view transform).

    blender.exe --background --python test_render.py [-- DiscDir]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _k in list(sys.modules):
    if _k.startswith("athena_scene_importer"):
        del sys.modules[_k]

import bpy
import numpy as np

import athena_scene_importer as at
from athena_scene_importer import athenalib as al
import testdata

_argv = testdata.after_dashdash()
FOLDER = testdata.folder(_argv[0] if _argv else None)
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
SCENES = ["d1_tim079", "d1_tim085", "d1_tim088", "d1_tim103", "d1_raw001", "d1_raw003", "d2_raw000", "d2_raw060", "d3_tim1004"]


def render_scene(discs, ident):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    res = at.import_scene(bpy.context, FOLDER, ident)
    assert res == {"FINISHED"}, res
    scene = bpy.context.scene
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    data = al.load_scene(discs, ident)
    W, H = data["w"], data["h"]
    assert (scene.render.resolution_x, scene.render.resolution_y) == (W, H)
    scene.render.resolution_percentage = 100
    out = os.path.join(OUT_DIR, f"render_athena_{ident}.png")
    scene.render.filepath = out
    scene.render.image_settings.file_format = "PNG"
    rendered = False
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
        try:
            scene.render.engine = engine
            bpy.ops.render.render(write_still=True)
            rendered = True
            break
        except Exception as e:
            print("engine", engine, "failed:", e)
    assert rendered, "no render engine worked"
    img = bpy.data.images.load(out)
    w, h = img.size
    assert (w, h) == (W, H), f"render {w}x{h} != scene {W}x{H}"
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    rp = arr.reshape(h, w, 4)[::-1] * 255.0  # image rows are bottom-up
    ref = data["rgb"].astype(np.float32)
    mad = float(np.abs(rp[:, :, :3] - ref).mean())
    print(f"{ident}: render {w}x{h} vs background MAD = {mad:.2f} / 255")
    bpy.data.images.remove(img)
    return mad


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    at.register()
    at._get_disc_dir = lambda context: FOLDER
    _, discs = at._scan_scenes(FOLDER)
    mads = [render_scene(discs, i) for i in SCENES]
    at.unregister()
    print("RENDER TEST PASSED: MADs", ["%.2f" % m for m in mads])
    assert max(mads) < 6.0, f"render differs from background: {mads}"


if __name__ == "__main__":
    main()
