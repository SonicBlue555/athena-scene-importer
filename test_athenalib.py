"""Parser / camera / scene-load checks for athenalib (no Blender needed).

    python test_athenalib.py [disc-folder]
"""
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "athena_scene_importer"))
import athenalib as al
import testdata

FOLDER = testdata.folder(sys.argv[1] if len(sys.argv) > 1 else None)


def test_discs_and_scan():
    discs = al.find_discs(FOLDER)
    assert [d["disc"] for d in discs] == [1, 2, 3], discs
    t0 = time.time()
    scenes = al.scan_scenes(discs)
    print("scan: %d scenes in %.2f s" % (len(scenes), time.time() - t0))
    assert len(scenes) == 1283, len(scenes)
    by = {}
    for s in scenes:
        by.setdefault(s["disc"], []).append(s)
    assert [len(by[d]) for d in (1, 2, 3)] == [131, 672, 480], [len(by[d]) for d in (1, 2, 3)]
    cams = [s for s in scenes if s["camera"]]
    # cameras: TIM metadata prefixes + raw blocks (D1 67+11, D2 293+54, D3 341+0)
    assert [sum(1 for s in cams if s["disc"] == d) for d in (1, 2, 3)] == [78, 347, 341]
    assert sum(1 for s in cams if s["kind"] == "tim") == 701
    ids = {s["ident"] for s in scenes}
    assert "d1_tim079" in ids and "d1_raw001" in ids and "d2_raw053" in ids
    # game scene numbers from PSATHENA's scene tables (field scenes only)
    with_sid = [s for s in scenes if s["scene_id"] is not None]
    assert [sum(1 for s in with_sid if s["disc"] == d) for d in (1, 2, 3)] == [80, 532, 367], \
        [sum(1 for s in with_sid if s["disc"] == d) for d in (1, 2, 3)]
    assert len(with_sid) == 979, len(with_sid)
    assert all(s["kind"] == "raw" or s["native_h"] == 160 for s in with_sid)  # no menu TIMs
    assert {s["scene_part"] for s in with_sid if s["disc"] == 1} == {1}
    assert {s["scene_part"] for s in with_sid if s["disc"] == 2} == {1, 2, 3}
    assert {s["scene_part"] for s in with_sid if s["disc"] == 3} == {1, 2}
    by_id = {s["ident"]: s for s in scenes}
    for ident, sid, part in (("d1_tim088", 2, 1), ("d1_tim107", 8, 1), ("d1_tim110", 9, 1),
                             ("d1_tim112", 10, 1), ("d1_raw001", 32, 1), ("d1_raw003", 34, 1),
                             ("d2_tim881", 0, 2), ("d2_raw060", 43, 2), ("d3_tim1512", 0, 2),
                             ("d1_tim079", None, None), ("d1_tim286", None, None), ("d2_tim534", None, None)):
        assert (by_id[ident]["scene_id"], by_id[ident]["scene_part"]) == (sid, part), \
            (ident, by_id[ident]["scene_id"], by_id[ident]["scene_part"])
    # scene numbers are per disc/table and follow the tables (TIMs and raw blocks are
    # interleaved, while scan_scenes lists all TIMs before all raw blocks)
    for d in (1, 2, 3):
        for part in (1, 2, 3):
            ids = [s["scene_id"] for s in scenes
                   if s["disc"] == d and s["scene_part"] == part and s["kind"] == "tim"]
            assert ids == sorted(ids) and len(set(ids)) == len(ids), (d, part)
    return discs, scenes


def test_labels_and_load(discs, scenes):
    s = next(s for s in scenes if s["ident"] == "d1_raw001")
    lab = al.scene_label(s)
    assert lab.startswith("scene 32 · d1_raw001 — 512x160 → 512x274 · camera H=964"), lab
    s = next(s for s in scenes if s["ident"] == "d1_tim079")
    lab = al.scene_label(s)
    assert lab == "d1_tim079 — 512x240 → 512x384", lab
    s = next(s for s in scenes if s["ident"] == "d2_raw060")
    assert al.scene_label(s) == "scene 43 (part 2) · d2_raw060 — 512x160 → 512x274 · 2D", al.scene_label(s)
    s = next(s for s in scenes if s["ident"] == "d1_tim286")  # field TIM without metadata prefix
    assert al.scene_label(s) == "d1_tim286 — 512x160 → 512x274 · 2D", al.scene_label(s)
    # field TIM backgrounds carry their own camera in the metadata prefix
    s = next(s for s in scenes if s["ident"] == "d1_tim088")
    assert al.scene_label(s) == "scene 2 · d1_tim088 — 512x160 → 512x274 · camera H=482", al.scene_label(s)
    s = next(s for s in scenes if s["ident"] == "d1_tim110")
    assert al.scene_label(s).endswith("· camera H=614"), al.scene_label(s)
    s = next(s for s in scenes if s["ident"] == "d1_tim079")
    assert al.scene_label(s) == "d1_tim079 — 512x240 → 512x384", al.scene_label(s)

    # full-screen TIM -> 512x384, no camera
    d = al.load_scene(discs, "d1_tim079")
    assert (d["w"], d["h"], d["native_w"], d["native_h"]) == (512, 384, 512, 240)
    assert d["rgb"].shape == (384, 512, 3) and d["rgb"].dtype == np.uint8 and d["camera"] is None
    assert d["rgb"].std() > 5

    # camera raw block -> 512x274 with camera H=964, eye/target from the header
    d = al.load_scene(discs, "d1_raw001")
    assert (d["w"], d["h"]) == (512, 274) and d["rgb"].shape == (274, 512, 3)
    cam = d["camera"]
    assert cam["H"] == 964 and cam["eye"] == [3072, -2371, -171977]
    assert cam["target"] == [19362, -3856, -172916] and cam["roll_raw"] == 0
    assert abs(al.camera_fov(cam) - 2 * math.atan(137.0 / 964.0)) < 1e-12
    # square-pixel focal H in the 512x274 frame: horizontal FOV = 2*atan(256/H)
    assert abs(math.tan(al.camera_fov(cam) / 2) * 512.0 / 274.0 - 256.0 / 964.0) < 1e-12
    assert abs(al.SHIFT_Y - 0.2) < 1e-12

    # 2D raw block
    d = al.load_scene(discs, "d2_raw060")
    assert (d["w"], d["h"]) == (512, 274) and d["camera"] is None

    # TIM background camera from the metadata prefix (corridor tim_110 / plaza tim_088)
    d = al.load_scene(discs, "d1_tim088")
    cam = d["camera"]
    assert (d["w"], d["h"]) == (512, 274) and d["rgb"].shape == (274, 512, 3)
    assert cam["H"] == 482 and cam["eye"] == [19708, -15606, -185299]
    assert cam["target"] == [12671, -5075, -174906] and cam["roll_raw"] == 0
    d = al.load_scene(discs, "d1_tim110")
    assert d["camera"]["H"] == 614 and d["camera"]["eye"] == [1677, -2662, -127351]
    # menu TIM (512x240 title screen): no metadata prefix, no camera
    d = al.load_scene(discs, "d1_tim079")
    assert d["camera"] is None

    # roll scene (nonzero roll): roll_4096 = -355 for roll_raw 53248
    d = al.load_scene(discs, "d1_raw003")
    assert d["camera"]["roll_raw"] == 53248 and d["camera"]["roll_4096"] == -355
    assert abs(d["camera"]["roll_deg"] - (-31.2)) < 1e-6


def test_areas(discs, scenes):
    areas = al.group_areas(scenes)
    assert len(areas) == 284, len(areas)
    cnt = {}
    for a in areas:
        cnt[(a["disc"], a["part"])] = cnt.get((a["disc"], a["part"]), 0) + 1
    assert cnt == {(1, 1): 17, (2, 1): 88, (2, 2): 22, (2, 3): 3, (3, 1): 114, (3, 2): 40}, cnt
    # every field scene with a game scene number is in exactly one area
    in_areas = [s["ident"] for a in areas for s in a["scenes"]]
    assert len(in_areas) == len(set(in_areas)) == 979, len(in_areas)
    field_sid = {s["ident"] for s in scenes if s["scene_id"] is not None and (s["kind"] == "raw" or s["native_h"] == 160)}
    assert set(in_areas) == field_sid
    by_area = {a["area"]: a for a in areas}
    # D1: plaza (0-5), stairwell + corridor (6-13), classroom (14-18), classroom (19-23), red corridor + 2D raw (24-26)
    a = by_area["d1_a01"]
    assert (a["first"], a["last"], len(a["scenes"])) == (0, 5, 6)
    assert [s["ident"] for s in a["scenes"]] == ["d1_tim080", "d1_tim085", "d1_tim088", "d1_tim092", "d1_tim094", "d1_tim097"]
    a = by_area["d1_a02"]
    assert [s["ident"] for s in a["scenes"]] == ["d1_tim099", "d1_tim103", "d1_tim107", "d1_tim110",
                                                 "d1_tim112", "d1_tim114", "d1_tim117", "d1_tim120"]
    assert [len(by_area[k]["scenes"]) for k in ("d1_a03", "d1_a04", "d1_a06")] == [5, 5, 5]
    a = by_area["d1_a05"]
    assert [s["ident"] for s in a["scenes"]] == ["d1_tim193", "d1_tim195", "d1_raw000"]
    assert [s["camera"] is not None for s in a["scenes"]] == [True, True, False]
    # areas never mix discs or scene tables, and scene numbers are ascending inside an area
    for a in areas:
        ids = [s["scene_id"] for s in a["scenes"]]
        assert ids == sorted(ids) and {s["disc"] for s in a["scenes"]} == {a["disc"]}
        assert {s["scene_part"] for s in a["scenes"]} == {a["part"]}


def test_japanese_text():
    # real Shift-JIS text from PSATHENA.BIN (disc 1, 0x4812): the game stores
    # Japanese as CP932; decoding must give Unicode (never Latin-1 byte garbage)
    raw = bytes.fromhex("979d8d818146643332683072376e8cae82a082c182bd82f182be81426e82cd82e282ad8a4a82af82e682a482e681427731")
    assert al.decode_sjis(raw) == "理香：d32h0r7n鍵あったんだ。nはやく開けようよ。w1", al.decode_sjis(raw)
    assert al.decode_sjis("すでに文字列") == "すでに文字列"
    assert "\ufffd" in al.decode_sjis(b"\x81\x00")  # invalid bytes -> replacement, no exception


def test_camera_math():
    # straight ahead: eye at origin looking +Z, world up = -Y
    cam = {"H": 500, "eye": [0, 0, 0], "target": [0, 0, 100], "roll_4096": 0}
    R, eye = al.camera_frame(cam)
    for i in range(3):
        for j in range(3):
            assert abs(R[i][j] - (1.0 if i == j else 0.0)) < 1e-9, (i, j, R[i][j])

    # diagonal target: forward row = direction, right row horizontal (roll 0)
    cam = {"H": 500, "eye": [0, 0, 0], "target": [1, -1, 1], "roll_4096": 0}
    R, _ = al.camera_frame(cam)
    f = np.array([1.0, -1.0, 1.0]) / math.sqrt(3.0)
    assert np.allclose(R[2], f, atol=1e-9), R[2]
    assert abs(R[0][1]) < 1e-9, R[0]            # right vector level
    assert np.allclose(np.cross(R[0], R[1]), R[2], atol=1e-9)
    assert np.allclose(np.array(R) @ np.array(R).T, np.eye(3), atol=1e-9)

    # real camera with roll: still orthonormal, right-handed, forward = target dir
    cam = {"H": 614, "eye": [7818, -1649, -175405], "target": [-339, -4831, -161557], "roll_4096": 0}
    R, _ = al.camera_frame(cam)
    d = np.array(cam["target"], float) - np.array(cam["eye"], float)
    d /= np.linalg.norm(d)
    assert np.allclose(R[2], d, atol=1e-9)
    assert np.linalg.det(np.array(R)) > 0.999999
    cam["roll_4096"] = -676
    R, _ = al.camera_frame(cam)
    assert abs(np.linalg.det(np.array(R)) - 1.0) < 1e-9
    assert np.allclose(R[2], d, atol=1e-9)  # roll does not change the view direction


def test_display_resample():
    rgb = np.zeros((160, 512, 3), np.uint8)
    rgb[:40] = 255
    out = al.to_display(rgb, 512, 274)
    assert out.shape == (274, 512, 3)
    assert out[:20].mean() > 240 and out[-20:].mean() < 15
    assert al.display_size(512, 160) == (512, 274)
    for h in (134, 148, 156, 200, 216, 224, 240):
        assert al.display_size(512, h) == (512, 384)


if __name__ == "__main__":
    discs, scenes = test_discs_and_scan()
    test_labels_and_load(discs, scenes)
    test_areas(discs, scenes)
    test_japanese_text()
    test_camera_math()
    test_display_resample()
    print("ATHENALIB TESTS PASSED")
