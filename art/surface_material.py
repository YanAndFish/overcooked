"""将木、石与灰泥的表面细节接入 Blender 和 glTF 共用的 PBR 节点。"""

from pathlib import Path

import bpy


PLASTER_REPEAT_METERS = 1.44


def bind_surface(material, surface, dark=False):
    """沿模型 UV 使用原色和凹凸图，以 G、B 通道分别控制粗糙度与金属度。"""
    root = Path(__file__).resolve().parent / "textures" / "surfaces"
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes.get("Principled BSDF")

    def tile(name, data=False):
        image = bpy.data.images.load(str(root / (name + ".jpg")), check_existing=True)
        image.colorspace_settings.name = "Non-Color" if data else "sRGB"
        if not image.packed_file:
            image.pack()
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        image.filepath = "//textures/surfaces/" + name + ".jpg"
        return node.outputs["Color"]

    links.new(tile("dark-timber" if dark else surface), shader.inputs["Base Color"])
    normal = nodes.new("ShaderNodeNormalMap")
    links.new(tile(surface + "-normal", True), normal.inputs["Color"])
    links.new(normal.outputs["Normal"], shader.inputs["Normal"])
    channels = nodes.new("ShaderNodeSeparateColor")
    links.new(tile(surface + "-orm", True), channels.inputs[0])
    links.new(channels.outputs["Green"], shader.inputs["Roughness"])
    links.new(channels.outputs["Blue"], shader.inputs["Metallic"])
