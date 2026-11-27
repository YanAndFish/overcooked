"""从 glTF 导入后的材质图和网格顶点读取漫反射颜色。"""

import numpy as np


def linear_srgb(values):
    """把 sRGB 编码值转换为光照计算使用的线性值。"""
    return np.where(values <= 0.04045, values / 12.92, ((values + 0.055) / 1.055) ** 2.4)


def image_pixels(image):
    """读取自底向上排列的线性贴图数据，保留粗糙度等数据贴图的原值。"""
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    rgb = pixels.reshape(height, width, 4)[..., :3]
    if not image.is_float and not image.colorspace_settings.is_data:
        return linear_srgb(rgb)
    return np.ascontiguousarray(rgb)


def sample_image(image, uv, wrap_x="REPEAT", wrap_y="REPEAT"):
    """按 UV 双线性采样，处理 glTF 常见的重复、镜像和边缘延伸。"""
    height, width = image.shape[:2]

    def indices(values, size, wrap):
        points = values * size - 0.5
        low = np.floor(points).astype(np.int32)
        pair = np.stack((low, low + 1))
        if wrap == "REPEAT":
            pair %= size
        elif wrap == "MIRROR":
            pair %= 2 * size
            pair = np.minimum(pair, 2 * size - 1 - pair)
        else:
            pair = pair.clip(0, size - 1)
        return pair, (points - low).astype(np.float32)[:, None]

    (x0, x1), fx = indices(uv[:, 0], width, wrap_x)
    (y0, y1), fy = indices(uv[:, 1], height, wrap_y)
    lower = image[y0, x0] * (1 - fx) + image[y0, x1] * fx
    upper = image[y1, x0] * (1 - fx) + image[y1, x1] * fx
    return lower * (1 - fy) + upper * fy


def diffuse_colors(mesh, images):
    """沿每个三角面的 UV 取样，返回去除金属成分后的平均漫反射色。"""
    triangles = mesh.loop_triangles
    triangle_loops = np.empty(len(triangles) * 3, dtype=np.int32)
    triangles.foreach_get("loops", triangle_loops)
    triangle_loops = triangle_loops.reshape(-1, 3)
    material_indices = np.empty(len(triangles), dtype=np.int32)
    triangles.foreach_get("material_index", material_indices)
    result = np.full((len(triangles), 3), (0.24, 0.18, 0.11), dtype=np.float32)
    barycentric = np.array(((1/3, 1/3, 1/3), (0.68, 0.16, 0.16),
                            (0.16, 0.68, 0.16), (0.16, 0.16, 0.68)), dtype=np.float32)
    vert_indices = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", vert_indices)
    uv_layers, color_layers = {}, {}

    def gather(layer, prop, dim, cache):
        """缓存顶点层的数据，供同一网格上的多个材质共用。"""
        if layer.name not in cache:
            data = np.empty(len(layer.data) * dim, dtype=np.float32)
            layer.data.foreach_get(prop, data)
            cache[layer.name] = data.reshape(-1, dim)
        return cache[layer.name]

    for index, material in enumerate(mesh.materials):
        if not material or not material.use_nodes:
            continue
        shader = next((node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
        mask = material_indices == index
        if shader is None or not mask.any():
            continue
        loops = triangle_loops[mask]
        count = len(loops) * len(barycentric)

        def interpolate(values):
            """在每个面片的中心和三个角附近插值 UV 或顶点色。"""
            return (barycentric @ values).reshape(count, -1)

        def evaluate(socket):
            """计算 glTF 导入器用于底色、顶点色混合和金属通道的节点。"""
            if not socket.is_linked:
                value = np.asarray(socket.default_value, dtype=np.float32).reshape(-1)
                return np.broadcast_to(value[:3], (count, min(3, len(value))))
            link = socket.links[0]
            node = link.from_node
            if node.type == "TEX_IMAGE" and node.image:
                if node.image not in images:
                    images[node.image] = image_pixels(node.image)
                vector = node.inputs["Vector"]
                uv_name = ""
                if vector.is_linked and vector.links[0].from_node.type == "UVMAP":
                    uv_name = vector.links[0].from_node.uv_map
                uv_layer = mesh.uv_layers.get(uv_name) if uv_name else mesh.uv_layers.active
                if uv_layer is None:
                    return np.broadcast_to(images[node.image].mean(axis=(0, 1)), (count, 3))
                uv = gather(uv_layer, "uv", 2, uv_layers)
                return sample_image(images[node.image], interpolate(uv[loops]), node.extension, node.extension)
            if node.type == "VERTEX_COLOR":
                color_layer = mesh.color_attributes.get(node.layer_name) if node.layer_name else mesh.color_attributes.active_color
                if color_layer is None:
                    return np.ones((count, 3), dtype=np.float32)
                colors = gather(color_layer, "color", 4, color_layers)
                vertices = vert_indices[loops] if color_layer.domain == "POINT" else loops
                return interpolate(colors[vertices, :3])
            if node.type in ("MIX", "MIX_RGB") and node.blend_type == "MULTIPLY":
                inputs = [value for value in node.inputs if value.enabled and not value.hide]
                mix, first, second = map(evaluate, inputs[:3])
                return first * (1 - mix + mix * second)
            if node.type == "MATH" and node.operation == "MULTIPLY":
                return evaluate(node.inputs[0]) * evaluate(node.inputs[1])
            if node.type in ("SEPARATE_COLOR", "SEPRGB"):
                channel = ("Red", "Green", "Blue").index(link.from_socket.name)
                return evaluate(node.inputs[0])[:, channel:channel + 1]
            if node.type == "RGB":
                return np.broadcast_to(tuple(link.from_socket.default_value)[:3], (count, 3))
            raise ValueError(f"材质 {material.name} 中的 {node.name} 无法用于昼光烘焙")

        base = evaluate(shader.inputs["Base Color"])
        metal = np.clip(evaluate(shader.inputs["Metallic"]), 0, 1)
        result[mask] = (base * (1 - metal)).reshape(len(loops), -1, 3).mean(axis=1)
    return np.clip(result, 0, 0.93)
