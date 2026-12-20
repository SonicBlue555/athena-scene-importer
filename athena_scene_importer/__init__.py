bl_info = {
    "name": "Athena Scene Importer",
    "author": "SonicBlue",
    "version": (0, 2, 0),
    "blender": (4, 0, 0),
    "location": "File > Import > Athena Scene",
    "description": "Import Athena: Awakening from the Ordinary Life (PSX) backgrounds and cameras from the discs",
    "doc_url": "",
    "category": "Import-Export",
}

import math

import bpy
from bpy.props import StringProperty, EnumProperty, BoolProperty
from mathutils import Matrix

from . import athenalib


class AthenaPreferences(bpy.types.AddonPreferences):
    bl_idname = __name__

    disc_dir: StringProperty(
        name="Disc folder",
        description="Folder holding the Athena PSX disc images (.cue/.bin, all 3 discs)",
        subtype="DIR_PATH",
        default="",
    )

    def draw(self, context):
        self.layout.prop(self, "disc_dir")


def _get_disc_dir(context):
    addon = context.preferences.addons.get(__name__)
    prefs = getattr(addon, "preferences", None) if addon is not None else None
    return getattr(prefs, "disc_dir", "") if prefs is not None else ""


# Scenes come from PSATHENA.BIN on each disc (TIM backgrounds + raw 0x7777 blocks);
# the scan reads every disc once, so it is cached per folder.
_CACHE = {"dir": None, "items": None, "discs": None, "areas": None}

_DISC_ITEMS = (
    ("all", "All discs", "Scenes from all three discs"),
    ("1", "Disc 1", "Scenes on disc 1"),
    ("2", "Disc 2", "Scenes on disc 2"),
    ("3", "Disc 3", "Scenes on disc 3"),
)


def _scan_scenes(folder):
    """Return ([(identifier, label, description, category, disc)], discs) for every
    scene. Categories: 'field' (512x160 game backgrounds: TIMs + raw blocks, with
    their game cameras) and 'menu' (full-screen 4:3 TIMs: title, logos, options,
    panels). Areas (athenalib.group_areas) are cached alongside."""
    if _CACHE["dir"] == folder and _CACHE["items"] is not None:
        return _CACHE["items"], _CACHE["discs"]
    items, discs, areas = [], [], []
    try:
        discs = athenalib.find_discs(folder)
        scenes = athenalib.scan_scenes(discs)
        areas = athenalib.group_areas(scenes)
        area_of = {}
        for a in areas:
            for s in a["scenes"]:
                area_of[s["ident"]] = a
        for s in scenes:
            ident = s["ident"]
            label = athenalib.scene_label(s)
            desc = "%s at 0x%08x · Disc %d" % (
                "TIM" if s["kind"] == "tim" else "RAW 0x7777", s["offset"], s["disc"])
            a = area_of.get(ident)
            if a is not None:
                desc += " · area %d (scenes %d–%d)" % (a["number"], a["first"], a["last"])
            if s["kind"] == "tim":
                cat = "field" if s["native_h"] == athenalib.BG_LINES else "menu"
            else:
                cat = "field"
            items.append((ident, label, desc, cat, s["disc"]))
    except Exception:
        items, discs, areas = [], [], []
    if not items:
        items = [("none", "No scenes found — set the Disc folder in add-on preferences", "", "none", 0)]
    _CACHE["dir"], _CACHE["items"], _CACHE["discs"], _CACHE["areas"] = folder, items, discs, areas
    return items, discs


def _scan_areas(folder):
    _scan_scenes(folder)
    return _CACHE["areas"] or []


def _area_label(a):
    # ASCII only: dynamic enum labels with non-ASCII dashes showed up garbled on
    # some Blender/Windows setups, so keep the dropdown text plain ASCII.
    short = [s["ident"][3:] for s in a["scenes"]]
    more = ", +%d more" % (len(short) - 6) if len(short) > 6 else ""
    return "D%d%s area %d - scenes %d-%d (%d): %s%s" % (
        a["disc"], "" if a["part"] == 1 else " p%d" % a["part"], a["number"],
        a["first"], a["last"], len(a["scenes"]), ", ".join(short[:6]), more)


def _area_items(self, context):
    areas = _scan_areas(_get_disc_dir(context))
    disc = getattr(self, "disc", "all")
    if disc != "all":
        areas = [a for a in areas if a["disc"] == int(disc)]
    q = getattr(self, "search", "").lower()
    if q:
        areas = [a for a in areas if q in a["area"].lower() or q in _area_label(a).lower()
                 or any(q in s["ident"].lower() for s in a["scenes"])]
    if not areas:
        return [("none", "No areas match - change the disc or clear the search", "")]
    return [(a["area"], _area_label(a),
             "Disc %d - %d scene(s) - cameras on timeline markers" % (a["disc"], len(a["scenes"])))
            for a in areas]


def _scene_items(self, context):
    items, _ = _scan_scenes(_get_disc_dir(context))
    cat = getattr(self, "category", "all")
    if cat != "all":
        items = [i for i in items if i[3] == cat]
    disc = getattr(self, "disc", "all")
    if disc != "all":
        items = [i for i in items if i[4] == int(disc)]
    q = self.search.lower()
    if q:
        items = [i for i in items if q in i[0].lower() or q in i[1].lower() or q in i[2].lower()]
    if not items:
        return [("none", "No scenes match — change the disc, category or search", "")]
    return [(i[0], i[1], i[2]) for i in items]


class ATH_OT_import_scene(bpy.types.Operator):
    """Import an Athena scene (background and camera, if the scene has one)"""
    bl_idname = "import_scene.athena_scene"
    bl_label = "Import Athena Scene"
    bl_options = {"REGISTER", "UNDO"}

    disc: EnumProperty(
        name="Disc",
        description="Filter the scene list by disc",
        items=_DISC_ITEMS,
        default="all",
    )

    category: EnumProperty(
        name="Category",
        description="Filter the scene list",
        items=(
            ("field", "Game backgrounds", "512x160 field scenes: TIM backgrounds and raw blocks (with their game cameras)"),
            ("menu", "Menu / full-screen TIMs", "Full-screen 4:3 TIMs: title, logos, options, disk change, panels"),
            ("all", "All scenes", "Every background on the discs"),
        ),
        default="field",
    )

    search: StringProperty(
        name="Search",
        description="Filter the scene list by scene number, id, size or offset",
        default="",
    )

    scene_name: EnumProperty(
        name="Scene",
        description="Scene to import",
        items=_scene_items,
    )

    def invoke(self, context, event):
        if not _get_disc_dir(context):
            self.report({"ERROR"}, "Set the Disc folder in Preferences > Add-ons first")
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=600)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "disc")
        layout.prop(self, "category")
        layout.prop(self, "search")
        layout.prop(self, "scene_name")

    def execute(self, context):
        if self.scene_name == "none":
            self.report({"ERROR"}, "Pick a scene")
            return {"CANCELLED"}
        return import_scene(context, _get_disc_dir(context), self.scene_name, self)


class ATH_OT_import_area(bpy.types.Operator):
    """Import an Athena area: every scene of the area as a camera + background, with timeline markers so scrubbing switches cameras"""
    bl_idname = "import_scene.athena_area"
    bl_label = "Import Athena Area"
    bl_options = {"REGISTER", "UNDO"}

    disc: EnumProperty(
        name="Disc",
        description="Filter the area list by disc",
        items=_DISC_ITEMS,
        default="all",
    )

    search: StringProperty(
        name="Search",
        description="Filter the area list by scene number or id",
        default="",
    )

    area_name: EnumProperty(
        name="Area",
        description="Area to import",
        items=_area_items,
    )

    def invoke(self, context, event):
        if not _get_disc_dir(context):
            self.report({"ERROR"}, "Set the Disc folder in Preferences > Add-ons first")
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=700)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "disc")
        layout.prop(self, "search")
        layout.prop(self, "area_name")

    def execute(self, context):
        if self.area_name == "none":
            self.report({"ERROR"}, "Pick an area")
            return {"CANCELLED"}
        return import_area(context, _get_disc_dir(context), self.area_name, self)


# ---------------------------------------------------------------------------
# Import logic
# ---------------------------------------------------------------------------

# 2048 world units = 1 m (1 unit = 0.5 mm). Calibrated on the corridor scenes:
# camera eye heights above the y=0 floor come out as 1638/2048/2662 units =
# 0.8/1.0/1.3 m, and with those the 512x160 backgrounds give ~2.2 m doors,
# 1.6 m Aya and a ~1.75 m background man (eye->target 16384 units = 8 m).
SCENE_SCALE = 1.0 / 2048.0
CARD_DIST = 16.0  # m; 2x the 8 m look-at distance, safely behind future geometry
FRAMING_FOV = math.radians(40.0)  # vertical FOV of the framing camera for 2D-only scenes

CAMERAS_COLLECTION = "Cameras"
BACKGROUNDS_COLLECTION = "Backgrounds"


def _to_blender(v):
    """Game world is Y-down: (x right, y down, z forward). Blender is Z-up:
    (X, Y, Z) = (x, z, -y)."""
    return (v[0], v[2], -v[1])


def _camera_world_matrix(cam):
    """Blender matrix_world from the GTE camera: view = R * (p - eye), R rows =
    camera right / down / forward in the game world. Blender camera: local X right,
    Y up, -Z forward."""
    R, eye = athenalib.camera_frame(cam)
    s = SCENE_SCALE
    right = _to_blender(R[0])
    up = _to_blender([-c for c in R[1]])  # Blender up = -down
    fwd = _to_blender(R[2])
    e = _to_blender([c * s for c in eye])
    return [
        [right[0], up[0], -fwd[0], e[0]],
        [right[1], up[1], -fwd[1], e[1]],
        [right[2], up[2], -fwd[2], e[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _background_image(name, rgb, import_name):
    import numpy as np

    h, w = rgb.shape[:2]
    arr = np.empty((h, w, 4), dtype=np.float32)
    arr[:, :, :3] = rgb[::-1] / 255.0  # Blender image rows are bottom-up
    arr[:, :, 3] = 1.0
    img = bpy.data.images.new(name, width=w, height=h, alpha=True)
    img.pixels.foreach_set(arr.ravel())
    img["ath_import"] = import_name
    try:
        img.pack()
    except Exception:
        pass
    return img


def _add_card(cam_obj, img, bw, bh, collection, shift_y, name, import_name):
    """Backdrop plane parented to the camera, filling the camera frame. With a
    shifted lens (camera-bearing scenes) the frame centre is offset in local Y."""
    dist = CARD_DIST
    hh = dist * math.tan(cam_obj.data.angle_y * 0.5)  # half frame height at dist
    h = 2.0 * hh
    w = h * bw / bh
    off_y = 2.0 * shift_y * hh
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-w * 0.5, -h * 0.5, 0.0), (w * 0.5, -h * 0.5, 0.0),
                      (w * 0.5, h * 0.5, 0.0), (-w * 0.5, h * 0.5, 0.0)],
                     [], [(0, 1, 2, 3)])
    mesh["ath_import"] = import_name
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for loop_i, uv in zip(mesh.polygons[0].loop_indices,
                          ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv_layer.data[loop_i].uv = uv
    mat = bpy.data.materials.new(name + "_MAT")
    mat["ath_import"] = import_name
    mat.use_nodes = True
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest"  # native-resolution pixel art: nearest neighbour
    emit = mat.node_tree.nodes.new("ShaderNodeEmission")
    out = mat.node_tree.nodes.get("Material Output")
    if out is None:
        out = mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
    mat.node_tree.links.new(tex.outputs["Color"], emit.inputs["Color"])
    mat.node_tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.parent = cam_obj
    obj.location = (0.0, off_y, -dist)
    obj["ath_bg_card"] = True
    obj["ath_import"] = import_name
    collection.objects.link(obj)
    return obj


def _root_collection(scene, import_name):
    """Outliner layout like the RE2 add-on: one root collection per import with
    'Cameras' and 'Backgrounds' child collections."""
    root = bpy.data.collections.new(import_name)
    root["ath_import"] = import_name
    root["ath_root"] = True
    scene.collection.children.link(root)
    cams = bpy.data.collections.new(CAMERAS_COLLECTION)
    bgs = bpy.data.collections.new(BACKGROUNDS_COLLECTION)
    for c in (cams, bgs):
        c["ath_import"] = import_name
        root.children.link(c)
    return root, cams, bgs


def _clear_import(scene, import_name):
    """Re-importing replaces the previous import: its timeline markers, objects,
    collections and orphaned data blocks are removed first (RE2-style)."""
    for marker in list(scene.timeline_markers):
        if marker.camera is not None and marker.camera.get("ath_import") == import_name:
            scene.timeline_markers.remove(marker)
    for obj in list(bpy.data.objects):
        if obj.get("ath_import") == import_name:
            bpy.data.objects.remove(obj, do_unlink=True)
    # remove leaf collections first, then their root
    while True:
        doomed = [c for c in bpy.data.collections if c.get("ath_import") == import_name and not c.children]
        if not doomed:
            break
        for c in doomed:
            bpy.data.collections.remove(c)
    for store in (bpy.data.cameras, bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for block in list(store):
            if block.get("ath_import") == import_name and block.users == 0:
                store.remove(block)


def _create_scene_objects(scene, cams_col, bg_col, import_name, ident, cut, data):
    """Camera rig for one scene, RE2-style: camera + focus empty at the look-at
    target with a TRACK_TO constraint (roll-free cameras), a backdrop plane
    parented to the camera and its camera Background Image. Returns (camera, plane)."""
    w, h = data["w"], data["h"]
    cam = data["camera"]
    cam_name = f"{ident}_Camera"
    img = _background_image("ATH_%s_bg" % ident, data["rgb"], import_name)

    camd = bpy.data.cameras.new(cam_name)
    camd["ath_import"] = import_name
    camd.sensor_fit = "VERTICAL"
    camd.clip_start = 0.05
    camd.clip_end = 5000.0
    cam_obj = bpy.data.objects.new(cam_name, camd)
    cam_obj["ath_camera"] = True
    cam_obj["ath_import"] = import_name
    cam_obj["ath_scene"] = ident
    cam_obj["ath_cut"] = cut
    cam_obj.show_name = True
    cams_col.objects.link(cam_obj)
    shift_y = 0.0
    if cam:
        camd.angle = athenalib.camera_fov(cam)
        camd.shift_y = athenalib.SHIFT_Y
        shift_y = athenalib.SHIFT_Y
        cam_obj.matrix_world = Matrix(_camera_world_matrix(cam))
        focus = bpy.data.objects.new(f"{ident}_Focus", None)
        focus.empty_display_type = "PLAIN_AXES"
        focus.empty_display_size = 0.5
        focus["ath_focus"] = True
        focus["ath_import"] = import_name
        focus["ath_cut"] = cut
        cams_col.objects.link(focus)
        focus.location = _to_blender([c * SCENE_SCALE for c in cam["target"]])
        # TRACK_TO gives the exact roll-free orientation; rolled cameras (35 of 766)
        # keep their matrix without a constraint so the roll is preserved.
        if cam.get("roll_4096", 0) == 0:
            track = cam_obj.constraints.new("TRACK_TO")
            track.target = focus
            track.track_axis = "TRACK_NEGATIVE_Z"
            track.up_axis = "UP_Y"
    else:
        camd.angle = FRAMING_FOV
        cam_obj.matrix_world = Matrix.Identity(4)

    card = _add_card(cam_obj, img, w, h, bg_col, shift_y, f"{ident}_BG", import_name)
    card["ath_scene"] = ident
    card["ath_cut"] = cut
    bg = cam_obj.data.background_images.new()
    bg.source = "IMAGE"
    bg.image = img
    bg.alpha = 1.0               # default 0.5 washes the image out
    bg.frame_method = "STRETCH"  # fill the frame exactly like the plane
    return cam_obj, card


def _keyframe_backgrounds(planes):
    """One backdrop plane per camera cut: visible only on its own frame (frames
    1..N), CONSTANT interpolation, like the RE2 add-on."""
    n = len(planes)
    for i, obj in enumerate(planes):
        obj.hide_viewport = i != 0
        obj.hide_render = i != 0
        obj.keyframe_insert("hide_viewport", frame=1)
        obj.keyframe_insert("hide_render", frame=1)
        if i > 0:
            obj.hide_viewport = False
            obj.hide_render = False
            obj.keyframe_insert("hide_viewport", frame=i + 1)
            obj.keyframe_insert("hide_render", frame=i + 1)
            obj.hide_viewport = True
            obj.hide_render = True
            obj.keyframe_insert("hide_viewport", frame=i + 2)
            obj.keyframe_insert("hide_render", frame=i + 2)
        elif n > 1:
            obj.hide_viewport = True
            obj.hide_render = True
            obj.keyframe_insert("hide_viewport", frame=2)
            obj.keyframe_insert("hide_render", frame=2)
    for obj in planes:
        ad = obj.animation_data
        action = ad.action if ad else None
        if action is None:
            continue
        curves = getattr(action, "fcurves", None)
        if curves is None:
            curves = []
            for layer in getattr(action, "layers", []):
                for strip in getattr(layer, "strips", []):
                    for bag in getattr(strip, "channelbags", []):
                        curves.extend(bag.fcurves)
        for fc in curves:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def _add_camera_markers(scene, cam_objs):
    """Timeline markers F_01..F_N, one per camera cut, so scrubbing flips through
    the area's shots (Blender switches the scene camera at each marker)."""
    for i, obj in enumerate(cam_objs):
        marker = scene.timeline_markers.new("F_%02d" % (i + 1), frame=i + 1)
        marker.camera = obj
    scene.frame_start = 1
    scene.frame_end = len(cam_objs)
    scene.frame_set(1)


def import_scene(context, folder, ident, operator=None):
    items, discs = _scan_scenes(folder)
    if not discs:
        _report(operator, "ERROR", f"No Athena discs found in {folder}")
        return {"CANCELLED"}
    entry = next((i for i in items if i[0] == ident), None)
    if entry is None:
        _report(operator, "ERROR", f"Scene '{ident}' not found")
        return {"CANCELLED"}
    try:
        data = athenalib.load_scene(discs, ident)
    except Exception as e:
        _report(operator, "ERROR", f"Cannot read scene '{ident}': {e}")
        return {"CANCELLED"}

    scene = context.scene
    import_name = f"ATH {ident}"
    _clear_import(scene, import_name)
    _root, cams_col, bg_col = _root_collection(scene, import_name)
    w, h = data["w"], data["h"]
    cam = data["camera"]
    scene.render.pixel_aspect_x = 1.0
    scene.render.pixel_aspect_y = 1.0
    scene.render.resolution_x, scene.render.resolution_y = w, h
    cam_obj, _card = _create_scene_objects(scene, cams_col, bg_col, import_name, ident, 1, data)
    scene.camera = cam_obj
    context.view_layer.update()

    cam_txt = ("camera H=%d, eye %s" % (cam["H"], tuple(cam["eye"]))) if cam else "2D only (framing camera)"
    _report(operator, "INFO", f"Imported {ident}: {data['native_w']}x{data['native_h']} -> {w}x{h}, {cam_txt}")
    return {"FINISHED"}


def import_area(context, folder, area_ident, operator=None):
    """Import every scene of an area: one camera rig per scene (camera + focus +
    backdrop plane), timeline markers and keyed backdrop planes per cut."""
    items, discs = _scan_scenes(folder)
    if not discs:
        _report(operator, "ERROR", f"No Athena discs found in {folder}")
        return {"CANCELLED"}
    area = next((a for a in _scan_areas(folder) if a["area"] == area_ident), None)
    if area is None:
        _report(operator, "ERROR", f"Area '{area_ident}' not found")
        return {"CANCELLED"}
    scene = context.scene
    import_name = f"ATH {area_ident}"
    _clear_import(scene, import_name)
    _root, cams_col, bg_col = _root_collection(scene, import_name)
    cam_objs, cards = [], []
    first = None
    cut = 0
    for s in area["scenes"]:
        ident = s["ident"]
        try:
            data = athenalib.load_scene(discs, ident)
        except Exception as e:
            _report(operator, "WARNING", f"Skipping '{ident}': {e}")
            continue
        cut += 1
        if first is None:
            first = data
        cam_obj, card = _create_scene_objects(scene, cams_col, bg_col, import_name, ident, cut, data)
        cam_objs.append(cam_obj)
        cards.append(card)
    if not cam_objs:
        _report(operator, "ERROR", f"Area '{area_ident}' has no importable scenes")
        return {"CANCELLED"}
    scene.render.pixel_aspect_x = 1.0
    scene.render.pixel_aspect_y = 1.0
    scene.render.resolution_x, scene.render.resolution_y = first["w"], first["h"]
    if len(cam_objs) > 1:
        _keyframe_backgrounds(cards)
        _add_camera_markers(scene, cam_objs)
    scene.camera = cam_objs[0]
    context.view_layer.update()
    _report(operator, "INFO", f"Imported {_area_label(area)}: {len(cam_objs)} camera(s), markers 1-{len(cam_objs)}")
    return {"FINISHED"}


def _report(operator, level, msg):
    if operator is not None:
        operator.report({level}, msg)
    else:
        print(f"Athena importer [{level}]: {msg}")


# ---------------------------------------------------------------------------
# N-panel: import buttons, Outliner-style collection visibility, background mode
# ---------------------------------------------------------------------------

class ATH_OT_toggle_bg(bpy.types.Operator):
    """Switch the backgrounds between backdrop planes and camera Background Images"""
    bl_idname = "athena.toggle_bg"
    bl_label = "Toggle Background Mode"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        roots = [c for c in bpy.data.collections if c.get("ath_root")]
        bgs = [c for r in roots for c in r.children if c.name.startswith(BACKGROUNDS_COLLECTION)]
        cams = [o for o in bpy.data.objects if o.get("ath_camera")]
        if not bgs or not cams:
            self.report({"WARNING"}, "No Athena backgrounds in the scene")
            return {"CANCELLED"}
        hide_planes = any(not c.hide_viewport for c in bgs)
        for c in bgs:
            c.hide_viewport = hide_planes
            c.hide_render = hide_planes
        for cam in cams:
            cam.data.show_background_images = hide_planes
            for bg in cam.data.background_images:
                bg.show_background_image = hide_planes
        self.report({"INFO"}, "Camera background images" if hide_planes else "Background planes")
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {"FINISHED"}


class ATH_OT_toggle_collection(bpy.types.Operator):
    bl_idname = "athena.toggle_collection"
    bl_label = "Toggle Collection Visibility"
    bl_description = "Toggle this collection in the viewport or render"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    collection: StringProperty(name="Collection")
    mode: StringProperty(name="Mode", default="VIEW")

    def execute(self, context):
        coll = bpy.data.collections.get(self.collection)
        if coll is None:
            self.report({"WARNING"}, f"Collection not found: {self.collection}")
            return {"CANCELLED"}
        if self.mode == "RENDER":
            coll.hide_render = not coll.hide_render
        else:
            coll.hide_viewport = not coll.hide_viewport
        return {"FINISHED"}


def _coll_buttons(row, coll):
    view = row.operator("athena.toggle_collection", text="", emboss=False,
                        icon="RESTRICT_VIEW_OFF" if not coll.hide_viewport else "RESTRICT_VIEW_ON")
    view.collection = coll.name
    view.mode = "VIEW"
    render = row.operator("athena.toggle_collection", text="", emboss=False,
                          icon="RESTRICT_RENDER_OFF" if not coll.hide_render else "RESTRICT_RENDER_ON")
    render.collection = coll.name
    render.mode = "RENDER"


class ATH_PT_tools(bpy.types.Panel):
    bl_label = "Athena Scene"
    bl_idname = "ATH_PT_tools"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Athena"

    def draw(self, context):
        layout = self.layout
        layout.operator(ATH_OT_import_scene.bl_idname, text="Import Scene...", icon="IMPORT")
        layout.operator(ATH_OT_import_area.bl_idname, text="Import Area...", icon="IMPORT")
        for root in [c for c in bpy.data.collections if c.get("ath_root")]:
            box = layout.box()
            row = box.row(align=True)
            row.label(text=root.name, icon="FILE_FOLDER")
            _coll_buttons(row, root)
            for coll in root.children:
                row = box.row(align=True)
                row.label(text=coll.name)
                _coll_buttons(row, coll)
                if coll.name.startswith(BACKGROUNDS_COLLECTION):
                    box.operator(ATH_OT_toggle_bg.bl_idname, text="Toggle Background Mode")


def menu_func(self, context):
    self.layout.operator(ATH_OT_import_scene.bl_idname, text="Athena Scene (PSX discs)")
    self.layout.operator(ATH_OT_import_area.bl_idname, text="Athena Area — cameras on timeline (PSX discs)")


classes = (AthenaPreferences, ATH_OT_import_scene, ATH_OT_import_area, ATH_OT_toggle_bg,
           ATH_OT_toggle_collection, ATH_PT_tools)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_import.append(menu_func)


def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(menu_func)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
