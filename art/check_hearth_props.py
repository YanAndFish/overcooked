"""把四件游戏 GLB 放在同一组柔光下，从厨师能看见的方向检查轮廓。"""

from math import radians
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]


def place(name, position, length, tilt=0, turn=0):
    """导入实际发布的道具并摆到检查台上。"""
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(ROOT / "public" / "models" / f"{name}.glb"))
    imported = set(bpy.context.scene.objects) - before
    carrier = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(carrier)
    for obj in imported:
        if obj.parent is None:
            obj.parent = carrier
    carrier.location = position
    carrier.scale = (length,) * 3
    carrier.rotation_euler = (0, radians(tilt), radians(turn))


def softbox(position, target, watts, size, color):
    """用大面积光源照亮铁器的内壁和卷边。"""
    bpy.ops.object.light_add(type="AREA", location=position)
    light = bpy.context.object
    light.rotation_euler = (Vector(target) - light.location).to_track_quat("-Z", "Y").to_euler()
    light.data.energy = watts
    light.data.shape = "DISK"
    light.data.size = size
    light.data.color = color


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
place("wok-spatula", (-1.41, 0, 0), 1.24, 25, -9)
place("soup-ladle", (-0.61, 0, 0), 1.24, 24, -14)
place("water-jug", (0.62, 0, 0.09), 0.76, 0, -16)
place("salt-crock", (1.37, 0, 0.09), 0.61, 0, 8)
scene.world = bpy.data.worlds.new("器物棚光")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.13, 0.11, 0.085, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.45
softbox((-2.2, -2.4, 3.5), (0, 0, 0.5), 280, 2.1, (1.0, 0.84, 0.68))
softbox((2.5, -1.6, 2.1), (0, 0, 0.55), 230, 1.6, (0.74, 0.83, 1))
softbox((0.4, 1.9, 2.9), (0, 0, 0.65), 360, 1.8, (1, 0.79, 0.6))
bpy.ops.object.camera_add(location=(0.12, -5, 1.25))
camera = bpy.context.object
camera.rotation_euler = (Vector((0.12, 0, 0.59)) - camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.type = "ORTHO"
camera.data.ortho_scale = 3.55
scene.camera = camera
scene.render.engine = "CYCLES"
scene.cycles.samples = 20
scene.cycles.use_denoising = True
scene.render.resolution_x = 1250
scene.render.resolution_y = 550
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "AgX"
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(ROOT / "art" / "references" / "hearth-props-check.png")
bpy.ops.render.render(write_still=True)
