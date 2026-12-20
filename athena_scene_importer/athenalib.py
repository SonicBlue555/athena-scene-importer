"""Athena: Awakening from the Ordinary Life (PSX) disc reader, background decoder
and camera math. Pure Python + numpy (no bpy, no PIL) so it can be tested outside
Blender.

Disc layout: each disc (1..3, Japan) has PSATHENA.BIN in the ISO9660 root (LBA 433).
Backgrounds come in two forms:
  * TIM images (4bpp/8bpp, embedded CLUT): 512 wide and >= 120 rows tall are full-screen
    backgrounds/menus; everything else is a sprite/texture. 512x160 field TIMs are
    preceded by a metadata prefix: zeros up to a 0x800 boundary, a 32-byte 0x7777
    camera record (zeroed on 2D-only frames) and a 0x1111 scene-object list
    (count + 0x34-byte records) ending exactly where the TIM starts.
  * Raw 0x7777 blocks (0x14800 bytes, 2048-byte aligned):
        +0x000 0xD4  header: camera record + 0x1111 list
        +0x0D4 0x200 256-entry RGB15 CLUT
        +0x2D4 0x14000 512x160 8bpp image
        +0x142D4 0x52C padding
    Camera record: u16 magic 0x7777, u16 H (GTE projection distance), s32 eye[3],
    s32 target[3], s32 roll. Zeroed on 2D-only frames.

Display aspect (in-game 512x224 framebuffer shown 4:3, pixel aspect 7/12):
  * 512x160 field backgrounds/raw blocks -> 512x274 (28:15) square-pixel
  * full-screen TIMs of other heights  -> 512x384 (4:3) square-pixel
"""
import math
import re
import struct
from pathlib import Path

import numpy as np

TIM_MAGIC = b"\x10\x00\x00\x00"
RAW_SIZE = 0x14800
RAW_HDR = 0xD4
RAW_PAL_BYTES = 0x200
RAW_IMG_BYTES = 0x14000
RAW_W, RAW_H = 512, 160
FIELD_PAR = 7.0 / 12.0  # fb pixels 7/12 as wide as tall on the 4:3 display
FB_LINES = 224          # active framebuffer lines; background = top 160, text = 64
BG_LINES = 160
BG_DISPLAY_H = round(BG_LINES / FIELD_PAR)  # 274: 512x160 field background as 512x274 square pixels


def decode_sjis(data):
    """Decode Shift-JIS (CP932) text from the game data (dialogue, menus) to a
    Python str so Blender displays the Japanese characters correctly (Blender 5
    ships Noto Sans CJK for UI labels). Never decode game text as Latin-1."""
    if isinstance(data, str):
        return data
    return data.decode("cp932", "replace")


def display_size(w, h):
    if (w, h) == (RAW_W, RAW_H):
        return w, round(h / FIELD_PAR)  # 512x274 (28:15)
    return w, round(w * 3 / 4)          # full-screen 4:3 -> 512x384


# ---------------------------------------------------------------- disc / ISO9660

def _open_track(path):
    path = Path(path)
    if path.suffix.lower() == ".cue":
        for line in path.read_text(errors="replace").splitlines():
            if line.strip().upper().startswith("FILE "):
                rest = line.strip()[5:].lstrip()
                name = rest.split('"')[1] if rest.startswith('"') else rest.split()[0]
                path = path.parent / name
                break
    f = open(path, "rb")
    for ss, off in ((2352, 24), (2048, 0)):
        f.seek(16 * ss + off + 1)
        if f.read(5) == b"CD001":
            return f, ss, off
    raise ValueError("no ISO9660 PVD in %s" % path)


class Iso:
    def __init__(self, path):
        self.f, self.ss, self.off = _open_track(path)
        self.f.seek(16 * self.ss + self.off)
        pvd = self.f.read(2048)
        root = pvd[156:190]
        self.root = (struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0])

    def read(self, lba, size):
        n = (size + 2047) // 2048
        self.f.seek(lba * self.ss)
        raw = self.f.read(n * self.ss)
        if self.ss == 2048:
            return raw[:size]
        out = bytearray(n * 2048)
        for i in range(n):
            out[i * 2048:(i + 1) * 2048] = raw[i * self.ss + self.off:i * self.ss + self.off + 2048]
        return bytes(out[:size])

    def walk(self, lba=None, size=None, path=""):
        if lba is None:
            lba, size = self.root
        data = self.read(lba, size)
        pos = 0
        while pos + 33 <= len(data):
            rl = data[pos]
            if rl == 0:
                pos = (pos // 2048 + 1) * 2048
                continue
            rec = data[pos:pos + rl]
            pos += rl
            elba = struct.unpack_from("<I", rec, 2)[0]
            esize = struct.unpack_from("<I", rec, 10)[0]
            flags = rec[25]
            name = rec[33:33 + rec[32]].decode("ascii", "replace")
            if name in ("\x00", "\x01"):
                continue
            name = name.split(";")[0]
            full = path + "/" + name
            if flags & 2:
                yield full + "/", elba, esize, "DIR"
                yield from self.walk(elba, esize, full)
            else:
                yield full, elba, esize, "FILE"


def find_discs(folder):
    """Return [{disc, cue}] for the Athena disc images under `folder` (root with
    Disc 1/2/3 subfolders, a single disc folder, or a .cue)."""
    root = Path(folder)
    if not root.exists():
        return []
    if root.suffix.lower() == ".cue":
        cues = [root]
    else:
        cues = sorted(root.glob("*.cue"))
        if not cues:
            cues = sorted(p for d in sorted(root.iterdir()) if d.is_dir() for p in d.glob("*.cue"))
    discs = []
    for i, cue in enumerate(cues):
        m = re.search(r"Disc\s*(\d+)", cue.name, re.I)
        discs.append({"disc": int(m.group(1)) if m else i + 1, "cue": cue})
    discs.sort(key=lambda d: d["disc"])
    return discs


def read_psathena(cue):
    iso = Iso(cue)
    for f, lba, size, kind in iso.walk():
        if kind == "FILE" and f.upper().endswith("/PSATHENA.BIN"):
            return iso.read(lba, size)
    raise ValueError("PSATHENA.BIN not found on %s" % cue)


# ---------------------------------------------------------------- TIM

def parse_tim(data, o):
    if o + 8 > len(data) or data[o:o + 4] != TIM_MAGIC:
        return None
    flags, = struct.unpack_from("<I", data, o + 4)
    if flags not in (8, 9, 10, 11):
        return None
    mode = flags & 3
    if mode > 1:
        return None
    p = o + 8
    if p + 12 > len(data):
        return None
    clen, cx, cy, cw, ch = struct.unpack_from("<IHHHH", data, p)
    if cw == 0 or ch == 0 or clen != 12 + cw * ch * 2 or p + clen > len(data):
        return None
    clut = np.frombuffer(data, "<u2", cw * ch, p + 12).copy()
    p += clen
    if p + 12 > len(data):
        return None
    ilen, ix, iy, iw, ih = struct.unpack_from("<IHHHH", data, p)
    if iw == 0 or ih == 0 or ilen != 12 + iw * ih * 2 or p + ilen > len(data):
        return None
    w = iw * (2 if mode == 1 else 4)
    if len(clut) < (256 if mode == 1 else 16):
        return None
    return {"offset": o, "size": p + ilen - o, "mode": mode, "w": w, "h": ih,
            "iw": iw, "ih": ih, "clut": clut, "img_off": p + 12}


def find_tims(data):
    tims = []
    for m in re.finditer(re.escape(TIM_MAGIC), data):
        t = parse_tim(data, m.start())
        if t:
            tims.append(t)
    return tims


def rgb15_to_rgb(pal):
    pal = np.asarray(pal, dtype=np.uint16) & 0x7FFF
    r = ((pal & 31).astype(np.uint32) * 255 // 31).astype(np.uint8)
    g = (((pal >> 5) & 31).astype(np.uint32) * 255 // 31).astype(np.uint8)
    b = (((pal >> 10) & 31).astype(np.uint32) * 255 // 31).astype(np.uint8)
    return np.stack([r, g, b], axis=1)


def decode_tim(data, tim):
    rgb = rgb15_to_rgb(tim["clut"])
    img = np.frombuffer(data, "<u2", tim["iw"] * tim["ih"], tim["img_off"]).reshape(tim["ih"], tim["iw"])
    if tim["mode"] == 1:
        px = np.empty((tim["ih"], tim["iw"] * 2), np.uint8)
        px[:, 0::2] = img & 0xFF
        px[:, 1::2] = img >> 8
    else:
        px = np.empty((tim["ih"], tim["iw"] * 4), np.uint8)
        px[:, 0::4] = img & 0xF
        px[:, 1::4] = (img >> 4) & 0xF
        px[:, 2::4] = (img >> 8) & 0xF
        px[:, 3::4] = (img >> 12) & 0xF
    return rgb[px]


def is_background_tim(t):
    return t["w"] == 512 and t["h"] >= 120


# ---------------------------------------------------------------- raw 0x7777 blocks

def find_raw_blocks(data, tim_spans):
    spans = sorted(tim_spans)
    out = []
    si = 0
    o = 0
    while o + RAW_SIZE <= len(data):
        while si < len(spans) and spans[si][1] <= o:
            si += 1
        if si < len(spans) and spans[si][0] < o + RAW_SIZE:
            o = (spans[si][1] + 0x7FF) & ~0x7FF
            continue
        if (data[o:o + 2] == b"\x77\x77" and data[o + 0x50:o + 0x52] == b"\x11\x11"
                and not (np.frombuffer(data, "<u2", 256, o + RAW_HDR) & 0x8000).any()):
            out.append(o)
            o += RAW_SIZE
            continue
        o += 0x800
    return out


def decode_raw(data, o):
    rgb = rgb15_to_rgb(np.frombuffer(data, "<u2", 256, o + RAW_HDR))
    px = np.frombuffer(data, np.uint8, RAW_W * RAW_H, o + RAW_HDR + RAW_PAL_BYTES).reshape(RAW_H, RAW_W)
    return rgb[px]


def parse_camera(data, o):
    """Camera record at the start of a 0x7777 raw block (32 bytes):
    u16 magic, u16 H (GTE projection distance), s32 eye[3], s32 target[3], s32 roll.
    Blocks with an all-zero record are 2D-only frames (no camera)."""
    magic, H = struct.unpack_from("<HH", data, o)
    if magic != 0x7777:
        return None
    eye = struct.unpack_from("<3i", data, o + 4)
    target = struct.unpack_from("<3i", data, o + 0x10)
    roll, = struct.unpack_from("<i", data, o + 0x1C)
    if H == 0 and not any(eye) and not any(target) and roll == 0:
        return None
    v = -roll  # EXE 0x80074df8: -roll -> 4096-unit angle (360 deg = 4096)
    ang = ((v * 0xB60B60B7 >> 32) + v) >> 8
    ang -= v >> 31
    return {"H": H, "eye": list(eye), "target": list(target), "roll_raw": roll,
            "roll_4096": ang, "roll_deg": round(ang * 360.0 / 4096.0, 2)}


# ---------------------------------------------------------------- display aspect

def to_display(rgb, dw, dh):
    """Vertical Catmull-Rom resample of an RGB uint8 image to (dw, dh)."""
    h, w = rgb.shape[:2]
    if (w, h) == (dw, dh):
        return rgb
    y = np.linspace(0.0, h - 1.0, dh)
    y0 = np.floor(y).astype(int)
    f = (y - y0)[:, None, None].astype(np.float32)
    p0 = rgb[np.clip(y0 - 1, 0, h - 1)].astype(np.float32)
    p1 = rgb[y0].astype(np.float32)
    p2 = rgb[np.clip(y0 + 1, 0, h - 1)].astype(np.float32)
    p3 = rgb[np.clip(y0 + 2, 0, h - 1)].astype(np.float32)
    a = -0.5 * p0 + 1.5 * p1 - 1.5 * p2 + 0.5 * p3
    b = p0 - 2.5 * p1 + 2.0 * p2 - 0.5 * p3
    c = -0.5 * p0 + 0.5 * p2
    out = ((a * f + b) * f + c) * f + p1
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- camera math

def _sincos4096(angle):
    r = (angle & 0xFFF) * (2.0 * math.pi / 4096.0)
    return math.sin(r), math.cos(r)


def camera_frame(cam):
    """Return (R, eye): view = R * (p - eye). R rows = camera right / down / forward
    in the game world (X right, Y down, Z forward, right-handed).
    EXE 0x80074858: R = Rz(roll) * Rx(pitch) * Ry(yaw), look from eye to target,
    world up = -Y."""
    ex, ey, ez = cam["eye"]
    tx, ty, tz = cam["target"]
    dx, dy, dz = tx - ex, ty - ey, tz - ez
    length = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
    horiz = math.sqrt(dx * dx + dz * dz)
    sp, cp = dy / length, horiz / length
    if horiz > 1e-9:
        sy, cy = -dx / horiz, dz / horiz
    else:
        sy, cy = 0.0, 1.0
    sr, cr = _sincos4096(cam.get("roll_4096", 0))
    Rx = [[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]]
    Ry = [[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]]
    Rz = [[cr, -sr, 0.0], [sr, cr, 0.0], [0.0, 0.0, 1.0]]
    def mm(A, B):
        return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return mm(mm(Rz, Rx), Ry), (ex, ey, ez)


def camera_fov(cam):
    """Vertical FOV over the 512x274 display frame.

    The painted 512x160 backgrounds match a square-pixel camera with focal length
    H display pixels: corridor vanishing point x = 256 - H*tan(yaw), horizon row
    = 191.8 - H*tan(pitch), stairs/doors fit with rms ~1 px (tim_103, tim_112).
    Horizontal FOV is therefore 2*atan(256/H) (the GTE's own horizontal focal).
    (The GTE's character projection is anamorphic, vertical focal 274/160*H, but
    the pre-rendered backgrounds are not)."""
    return 2.0 * math.atan((BG_DISPLAY_H / 2.0) / cam["H"])


# principal point of the 512x224 framebuffer is (256, 112); the 512x160 background
# is rows 0..159, so the axis sits 112 - 80 = 32 lines below the background centre.
SHIFT_Y = (FB_LINES / 2.0 - BG_LINES / 2.0) / BG_LINES  # 0.2


# ---------------------------------------------------------------- scene list / load

def _find_tim_meta(data, tim_off, prev_end):
    """Metadata prefix of a 512x160 TIM background: zeros up to a 0x800 boundary,
    then a 32-byte 0x7777 camera record (zeroed on 2D-only frames) and a 0x1111
    scene-object list that ends exactly where the TIM starts.
    Returns (record offset or None, camera or None, object_count)."""
    a = (prev_end + 0x7FF) & ~0x7FF
    for o in range(a, tim_off - 0x20, 0x800):
        if data[o:o + 2] != b"\x77\x77":
            continue
        for q in range(o + 0x20, min(o + 0x100, tim_off - 4), 4):
            if data[q:q + 2] == b"\x11\x11":
                cnt, = struct.unpack_from("<h", data, q + 2)
                if q + 8 + cnt * 0x34 == tim_off:
                    return o, parse_camera(data, o), cnt
    return None, None, 0


def find_tim_meta(data, tim_off, prev_end):
    """Returns (camera or None, object_count) for a 512x160 TIM background."""
    _o, cam, cnt = _find_tim_meta(data, tim_off, prev_end)
    return cam, cnt


def find_scene_table(data, tims):
    """Map scene data offsets to the game's scene numbers.

    PSATHENA's first gap holds the field scene tables: cumulative (u32 sector offset,
    u32 sector count) pairs indexed by scene number, each table's scene 0 starting at
    its first scene's 0x800-aligned sector (EXE scene loader 0x80015d90). A scene's
    range holds its metadata prefix + 512x160 TIM + overlay TIMs, or a raw 0x7777
    block. D1 has one table (279 scenes), D2 two (767 + 576), D3 two (761 + 431).
    Returns {offset: (scene_id, table_no)} for the scene starts in the tables;
    backgrounds stored outside the tables get no entry."""
    starts = set()
    for i, t in enumerate(tims):
        if t["w"] == 512 and t["h"] == BG_LINES:
            prev_end = tims[i - 1]["offset"] + tims[i - 1]["size"] if i > 0 else 0
            o, _cam, _n = _find_tim_meta(data, t["offset"], prev_end)
            if o is not None:
                starts.add(o)
    starts.update(find_raw_blocks(data, [(t["offset"], t["offset"] + t["size"]) for t in tims]))
    secs = sorted({o // 0x800 for o in starts})
    if len(secs) < 3:
        return {}
    gap_end = secs[0] * 0x800  # tables live in the first gap, before the first scene
    out = {}
    tried = set()
    part = 0
    i = 0
    while i + 2 < len(secs):
        base = secs[i]
        d0, d1 = secs[i + 1] - base, secs[i + 2] - secs[i + 1]
        if (d0, d1) not in tried:
            tried.add((d0, d1))
            p = data.find(struct.pack("<4I", 0, d0, d0, d1), 0, gap_end)
            if p >= 0:
                off = 0
                sid = 0
                entries = {}
                while p + (sid + 1) * 8 <= len(data):
                    a, b = struct.unpack_from("<2I", data, p + sid * 8)
                    if a != off or not 0 < b <= 0x10000:
                        break
                    entries[base + a] = sid
                    off += b
                    sid += 1
                if sid >= 3:
                    part += 1
                    for s, k in entries.items():
                        out[s * 0x800] = (k, part)
                    while i < len(secs) and secs[i] < base + off:
                        i += 1
                    continue
        i += 1
    return out


def scan_scenes(discs):
    """Return [{ident, disc, kind, index, offset, scene_id, w, h, native_w, native_h, camera}]."""
    out = []
    for d in discs:
        data = read_psathena(d["cue"])
        tims = find_tims(data)
        raws = find_raw_blocks(data, [(t["offset"], t["offset"] + t["size"]) for t in tims])
        scene_ids = find_scene_table(data, tims)
        for i, t in enumerate(tims):
            if not is_background_tim(t):
                continue
            dw, dh = display_size(t["w"], t["h"])
            cam = None
            sid = None
            part = None
            if t["h"] == BG_LINES:  # field TIMs carry a metadata prefix (camera + objects)
                prev_end = tims[i - 1]["offset"] + tims[i - 1]["size"] if i > 0 else 0
                mo, cam, _nobj = _find_tim_meta(data, t["offset"], prev_end)
                hit = scene_ids.get(mo) if mo is not None else None
                if hit is not None:
                    sid, part = hit
            out.append({"ident": "d%d_tim%03d" % (d["disc"], i), "disc": d["disc"], "kind": "tim",
                        "index": i, "offset": t["offset"], "scene_id": sid, "scene_part": part,
                        "w": dw, "h": dh, "native_w": t["w"], "native_h": t["h"], "camera": cam})
        for i, o in enumerate(raws):
            dw, dh = display_size(RAW_W, RAW_H)
            hit = scene_ids.get(o)
            out.append({"ident": "d%d_raw%03d" % (d["disc"], i), "disc": d["disc"], "kind": "raw",
                        "index": i, "offset": o, "scene_id": hit[0] if hit else None,
                        "scene_part": hit[1] if hit else None, "w": dw, "h": dh,
                        "native_w": RAW_W, "native_h": RAW_H, "camera": parse_camera(data, o)})
    return out


def scene_label(s):
    cam = s["camera"]
    if cam:
        tail = "camera H=%d" % cam["H"]
    elif s["kind"] == "raw" or s["native_h"] == BG_LINES:
        tail = "2D"
    else:
        tail = ""
    base = "%s — %dx%d → %dx%d" % (s["ident"], s["native_w"], s["native_h"], s["w"], s["h"])
    sid = s.get("scene_id")
    if sid is not None:
        part = s.get("scene_part") or 1
        base = "scene %d%s · %s" % (sid, "" if part == 1 else " (part %d)" % part, base)
    return base + (" · " + tail if tail else "")


def _forward(cam):
    R, _eye = camera_frame(cam)
    return R[2]


def group_areas(scenes, d_near=17000.0, d_far=40000.0, cone_deg=25.0):
    """Group field scenes into areas (one room or corridor stretch).

    The scene tables list scenes by area (consecutive scene numbers), and the
    camera world positions confirm it: views of the same room sit within a few
    metres of each other (d_near = 17000 units = 8.3 m), corridor views continue
    along the previous view direction (within d_far = 40000 units = 19.5 m and
    cone_deg of the previous camera's forward axis). 2D-only scenes join the
    current area but do not bridge to the next. Returns a list of
    {"area", "disc", "part", "number", "first", "last", "scenes"} sorted by disc,
    scene table and first scene number."""
    cos_cone = math.cos(math.radians(cone_deg))
    out = []
    for disc in sorted({s["disc"] for s in scenes}):
        parts = sorted({s["scene_part"] for s in scenes if s["disc"] == disc and s["scene_part"] is not None})
        for part in parts:
            ss = [s for s in scenes if s["disc"] == disc and s["scene_part"] == part
                  and (s["kind"] == "raw" or s["native_h"] == BG_LINES) and s["scene_id"] is not None]
            if not ss:
                continue
            ss.sort(key=lambda s: s["scene_id"])
            groups = []
            cur = [ss[0]]
            last_cam = ss[0] if ss[0]["camera"] else None
            for s in ss[1:]:
                cam = s["camera"]
                join = cam is None  # 2D-only scene stays with the current area
                if not join and last_cam is not None:
                    ea, eb = last_cam["camera"]["eye"], cam["eye"]
                    d = math.dist(ea, eb)
                    if d <= d_near:
                        join = True
                    elif d <= d_far:
                        f = _forward(last_cam["camera"])
                        join = sum(f[k] * (eb[k] - ea[k]) for k in range(3)) / d >= cos_cone
                if join:
                    cur.append(s)
                    if cam is not None:
                        last_cam = s
                else:
                    groups.append(cur)
                    cur = [s]
                    last_cam = s
            groups.append(cur)
            for n, g in enumerate(groups, 1):
                area = "d%d_a%02d" % (disc, n) if part == 1 else "d%d_p%d_a%02d" % (disc, part, n)
                out.append({"area": area, "disc": disc, "part": part, "number": n,
                            "first": g[0]["scene_id"], "last": g[-1]["scene_id"], "scenes": g})
    return out


def load_scene(discs, ident):
    """Decode one scene: display-aspect RGB image + camera record (or None)."""
    m = re.match(r"^d(\d+)_(tim|raw)(\d+)$", ident)
    if not m:
        raise ValueError("bad scene id %r" % ident)
    disc_no, kind, idx = int(m.group(1)), m.group(2), int(m.group(3))
    d = next((x for x in discs if x["disc"] == disc_no), None)
    if d is None:
        raise ValueError("disc %d not found" % disc_no)
    data = read_psathena(d["cue"])
    tims = find_tims(data)
    if kind == "tim":
        t = tims[idx]
        if not is_background_tim(t):
            raise ValueError("%s is not a background" % ident)
        dw, dh = display_size(t["w"], t["h"])
        rgb = to_display(decode_tim(data, t), dw, dh)
        cam = None
        if t["h"] == BG_LINES:
            prev_end = tims[idx - 1]["offset"] + tims[idx - 1]["size"] if idx > 0 else 0
            cam, _nobj = find_tim_meta(data, t["offset"], prev_end)
        return {"ident": ident, "disc": disc_no, "kind": "tim", "offset": t["offset"],
                "w": dw, "h": dh, "native_w": t["w"], "native_h": t["h"], "rgb": rgb, "camera": cam}
    raws = find_raw_blocks(data, [(t["offset"], t["offset"] + t["size"]) for t in tims])
    o = raws[idx]
    dw, dh = display_size(RAW_W, RAW_H)
    rgb = to_display(decode_raw(data, o), dw, dh)
    return {"ident": ident, "disc": disc_no, "kind": "raw", "offset": o,
            "w": dw, "h": dh, "native_w": RAW_W, "native_h": RAW_H, "rgb": rgb,
            "camera": parse_camera(data, o)}
