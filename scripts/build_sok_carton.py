#!/usr/bin/env python3
"""Build and preview a textured 250 ml SOK orange juice carton in Blender."""

import argparse
import json
import math
import os
import struct
import sys
import tempfile

import bpy
from mathutils import Vector
from PIL import Image


WIDTH = 0.055
DEPTH = 0.055
HEIGHT = 0.115
CORNER_CHAMFER = 0.003
REPOSITORY_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXTURE_DIR = os.path.join(REPOSITORY_DIR, "assets", "textures")
PAPERBOARD_COLOR = (0.63, 0.107, 0.017, 1.0)
WHITE = (0.92, 0.94, 0.95, 1.0)
PAPERBOARD_ROUGHNESS = 0.68
MAX_TEXTURE_SIZE = 2048


def parse_arguments():
    args = sys.argv
    args = args[args.index("--") + 1 :] if "--" in args else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="Output .glb path")
    parser.add_argument("--preview", required=True, help="Output contact-sheet .png path")
    return parser.parse_args(args)


def load_image(texture_name, color_space):
    texture_path = os.path.join(TEXTURE_DIR, texture_name)
    if not os.path.isfile(texture_path):
        return None
    image = bpy.data.images.load(texture_path, check_existing=True)
    image.colorspace_settings.name = color_space
    width, height = image.size
    if max(width, height) > MAX_TEXTURE_SIZE:
        scale = MAX_TEXTURE_SIZE / max(width, height)
        image.scale(max(1, round(width * scale)), max(1, round(height * scale)))
    image.pack()
    return image


def connect_image(material, image, socket_name):
    if image is None:
        return None
    texture = material.node_tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    texture.interpolation = "Linear"
    material.node_tree.nodes.active = texture
    if socket_name == "Normal":
        normal_map = material.node_tree.nodes.new("ShaderNodeNormalMap")
        material.node_tree.links.new(texture.outputs["Color"], normal_map.inputs["Color"])
        material.node_tree.links.new(normal_map.outputs["Normal"], material.node_tree.nodes["Principled BSDF"].inputs["Normal"])
    else:
        material.node_tree.links.new(
            texture.outputs["Color"],
            material.node_tree.nodes["Principled BSDF"].inputs[socket_name],
        )
    return texture


def make_material(
    name,
    color,
    roughness,
    texture_name=None,
    metallic=0.0,
    normal_texture_name=None,
    roughness_texture_name=None,
    metallic_texture_name=None,
):
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = color
    principled.inputs["Roughness"].default_value = roughness
    principled.inputs["Metallic"].default_value = metallic

    if texture_name:
        connect_image(material, load_image(texture_name, "sRGB"), "Base Color")
    if roughness_texture_name:
        connect_image(material, load_image(roughness_texture_name, "Non-Color"), "Roughness")
    if metallic_texture_name:
        connect_image(material, load_image(metallic_texture_name, "Non-Color"), "Metallic")
    if normal_texture_name:
        connect_image(material, load_image(normal_texture_name, "Non-Color"), "Normal")
    return material


def make_paperboard_material(name, color, texture_name=None):
    return make_material(
        name,
        color,
        PAPERBOARD_ROUGHNESS,
        texture_name,
        normal_texture_name="normal.png",
        roughness_texture_name="roughness.png",
        metallic_texture_name="metallic.png",
    )


def make_face(name, vertices, material, uv_coordinates):
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(vertices, [], [list(range(len(vertices)))])
    mesh.materials.append(material)
    uv_layer = mesh.uv_layers.new(name="PanelUV")
    for loop_index, uv in zip(mesh.polygons[0].loop_indices, uv_coordinates):
        uv_layer.data[loop_index].uv = uv
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def make_carton(
    chamfer,
    top_material,
    closure_material,
    cap_material,
    cap_top_material,
    seal_material,
    grip_material,
):
    half_x, half_y = WIDTH / 2, DEPTH / 2
    c = CORNER_CHAMFER
    profile = [
        (-half_x + c, -half_y),
        (half_x - c, -half_y),
        (half_x, -half_y + c),
        (half_x, half_y - c),
        (half_x - c, half_y),
        (-half_x + c, half_y),
        (-half_x, half_y - c),
        (-half_x, -half_y + c),
    ]
    face_materials = {
        0: make_paperboard_material("Front panel", PAPERBOARD_COLOR, "front.png"),
        2: make_paperboard_material("Right nutrition panel", PAPERBOARD_COLOR, "nutrition.png"),
        4: make_paperboard_material("Back panel", PAPERBOARD_COLOR, "back.png"),
        6: make_paperboard_material("Left story panel", PAPERBOARD_COLOR, "story.png"),
    }

    for index, (start, end) in enumerate(zip(profile, profile[1:] + profile[:1])):
        x1, y1 = start
        x2, y2 = end
        panel_material = face_materials.get(index, chamfer)
        make_face(
            "Carton side %d" % index,
            [(x1, y1, 0), (x2, y2, 0), (x2, y2, HEIGHT), (x1, y1, HEIGHT)],
            panel_material,
            [(0, 0), (1, 0), (1, 1), (0, 1)],
        )

    top_vertices = [(x, y, HEIGHT) for x, y in profile]
    top_uvs = [
        ((x + half_x) / WIDTH, (y + half_y) / DEPTH)
        for x, y in profile
    ]
    make_face("Carton top", top_vertices, top_material, top_uvs)
    make_face(
        "Carton bottom",
        [(x, y, 0) for x, y in reversed(profile)],
        chamfer,
        list(reversed(top_uvs)),
    )

    fold_z = HEIGHT + 0.00015
    flap_color = make_paperboard_material("Folded paperboard", (0.72, 0.075, 0.012, 1))
    for name, points in (
        ("Front fold flap", [(-0.020, -0.024, fold_z), (0.020, -0.024, fold_z), (0, -0.006, fold_z)]),
        ("Back fold flap", [(-0.020, 0.024, fold_z), (0, 0.006, fold_z), (0.020, 0.024, fold_z)]),
    ):
        make_face(name, points, flap_color, [(0, 0), (1, 0), (0.5, 1)])

    make_cylinder(
        "Cap collar",
        0.0095,
        0.0025,
        (0.008, 0.003, HEIGHT + 0.00125),
        closure_material,
        48,
        0.00045,
        cap_top_material,
    )
    make_torus(
        "Cap seal",
        0.0088,
        0.00035,
        (0.008, 0.003, HEIGHT + 0.0001),
        seal_material,
    )
    cap_bottom = HEIGHT + 0.0025
    make_cylinder(
        "Screw cap",
        0.0076,
        0.0105,
        (0.008, 0.003, cap_bottom + 0.00525),
        cap_material,
        48,
        0.0006,
        cap_top_material,
    )
    for ridge_index in range(7):
        z = cap_bottom + 0.002 + ridge_index * 0.00115
        make_torus("Cap grip ridge %02d" % ridge_index, 0.00755, 0.00022, (0.008, 0.003, z), grip_material)


def make_cylinder(name, radius, depth, location, material, vertices, bevel, cap_material=None):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices,
        radius=radius,
        depth=depth,
        location=location,
    )
    obj = bpy.context.object
    obj.name = name
    obj.data.name = name + "Mesh"
    obj.data.materials.append(material)
    if cap_material:
        obj.data.materials.append(cap_material)
    uv_layer = obj.data.uv_layers.active or obj.data.uv_layers.new(name="ClosureUV")
    for polygon in obj.data.polygons:
        is_cap = abs(polygon.normal.z) > 0.9
        if is_cap and cap_material:
            polygon.material_index = 1
        polygon.use_smooth = True
        loop_indices = list(polygon.loop_indices)
        u_values = []
        for loop_index in loop_indices:
            vertex = obj.data.vertices[obj.data.loops[loop_index].vertex_index].co
            if is_cap:
                u = 0.5 + vertex.x / (2 * radius)
                v = 0.5 + vertex.y / (2 * radius)
            else:
                u = (math.atan2(vertex.y, vertex.x) / (2 * math.pi)) % 1.0
                v = (vertex.z + depth / 2) / depth
            u_values.append(u)
            uv_layer.data[loop_index].uv = (u, v)
        if not is_cap and max(u_values) - min(u_values) > 0.5:
            for loop_index in loop_indices:
                uv = uv_layer.data[loop_index].uv
                if uv.x < 0.5:
                    uv.x += 1.0
    modifier = obj.modifiers.new("Soft molded edges", "BEVEL")
    modifier.width = bevel
    modifier.segments = 2
    return obj


def make_torus(name, major_radius, minor_radius, location, material):
    bpy.ops.mesh.primitive_torus_add(
        major_segments=48,
        minor_segments=8,
        major_radius=major_radius,
        minor_radius=minor_radius,
        location=location,
    )
    obj = bpy.context.object
    obj.name = name
    obj.data.name = name + "Mesh"
    obj["torus_major_radius"] = major_radius
    obj.data.materials.append(material)
    uv_layer = obj.data.uv_layers.active or obj.data.uv_layers.new(name="ClosureUV")
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
        loop_indices = list(polygon.loop_indices)
        u_values = []
        v_values = []
        for loop_index in loop_indices:
            vertex = obj.data.vertices[obj.data.loops[loop_index].vertex_index].co
            u = (math.atan2(vertex.y, vertex.x) / (2 * math.pi)) % 1.0
            v = (math.atan2(vertex.z, math.hypot(vertex.x, vertex.y) - major_radius) / (2 * math.pi)) % 1.0
            u_values.append(u)
            v_values.append(v)
            uv_layer.data[loop_index].uv = (u, v)
        for values, coordinate in ((u_values, "x"), (v_values, "y")):
            if max(values) - min(values) > 0.5:
                for loop_index in loop_indices:
                    uv = uv_layer.data[loop_index].uv
                    if getattr(uv, coordinate) < 0.5:
                        setattr(uv, coordinate, getattr(uv, coordinate) + 1.0)
    return obj


def mesh_center(mesh):
    coordinates = [vertex.co for vertex in mesh.vertices]
    minimum = Vector(
        tuple(min(coordinate[axis] for coordinate in coordinates) for axis in range(3))
    )
    maximum = Vector(
        tuple(max(coordinate[axis] for coordinate in coordinates) for axis in range(3))
    )
    return (minimum + maximum) / 2


def center_and_apply_transforms():
    objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    bpy.context.view_layer.update()
    world_vertices = [
        obj.matrix_world @ vertex.co
        for obj in objects
        for vertex in obj.data.vertices
    ]
    minimum = Vector(
        tuple(min(vertex[axis] for vertex in world_vertices) for axis in range(3))
    )
    maximum = Vector(
        tuple(max(vertex[axis] for vertex in world_vertices) for axis in range(3))
    )
    center = (minimum + maximum) / 2
    for obj in objects:
        obj.location -= center
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.context.view_layer.update()

    for obj in objects:
        if (obj.location.length > 1e-8 or Vector(obj.rotation_euler).length > 1e-8
                or (obj.scale - Vector((1, 1, 1))).length > 1e-8):
            raise RuntimeError("Object transforms were not applied: " + obj.name)
    centered_vertices = [
        obj.matrix_world @ vertex.co
        for obj in objects
        for vertex in obj.data.vertices
    ]
    for axis in range(3):
        bounds = [vertex[axis] for vertex in centered_vertices]
        midpoint = (min(bounds) + max(bounds)) / 2
        if abs(midpoint) > 1e-7:
            raise RuntimeError("Model is not centered at the world origin")
    dimensions = Vector(
        tuple(max(vertex[axis] for vertex in centered_vertices)
              - min(vertex[axis] for vertex in centered_vertices) for axis in range(3))
    )
    expected_dimensions = Vector((WIDTH, DEPTH, HEIGHT + 0.013))
    if (dimensions - expected_dimensions).length > 1e-5:
        raise RuntimeError("Unexpected model dimensions: %s" % tuple(dimensions))


def material_base_color_image(material):
    principled = material.node_tree.nodes.get("Principled BSDF")
    if principled is None:
        return None
    for link in material.node_tree.links:
        if link.to_node == principled and link.to_socket.name == "Base Color":
            if link.from_node.type == "TEX_IMAGE":
                return link.from_node.image
    return None


def validate_material_aspect(material, expected_aspect, label):
    image = material_base_color_image(material)
    if image is None:
        return
    actual_aspect = image.size[0] / image.size[1]
    if abs(actual_aspect - expected_aspect) / expected_aspect > 0.03:
        raise RuntimeError(
            "%s texture aspect %.4f does not match %s aspect %.4f"
            % (image.name, actual_aspect, label, expected_aspect)
        )


def validate_geometry():
    objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    names = [obj.name for obj in objects]
    if len(names) != len(set(names)):
        raise RuntimeError("Mesh object names must be unique and deterministic")

    for obj in objects:
        mesh = obj.data
        if not mesh.uv_layers:
            raise RuntimeError("Mesh has no UV map: " + obj.name)
        uv_layer = mesh.uv_layers.active
        if len(uv_layer.data) != len(mesh.loops):
            raise RuntimeError("UV loop count mismatch: " + obj.name)
        for polygon in mesh.polygons:
            points = [uv_layer.data[index].uv for index in polygon.loop_indices]
            area = sum(
                points[index].x * points[(index + 1) % len(points)].y
                - points[(index + 1) % len(points)].x * points[index].y
                for index in range(len(points))
            ) / 2
            if abs(area) < 1e-10:
                raise RuntimeError("Degenerate UV face: %s/%d" % (obj.name, polygon.index))
            for uv in points:
                if not math.isfinite(uv.x) or not math.isfinite(uv.y):
                    raise RuntimeError("Non-finite UV coordinate: " + obj.name)
            center = mesh_center(mesh)
            if obj.name.startswith(("Cap seal", "Cap grip ridge")):
                face_center = polygon.center
                radial = Vector((face_center.x - center.x, face_center.y - center.y, 0))
                if radial.length == 0:
                    raise RuntimeError("Invalid torus face center: " + obj.name)
                ring_center = center + radial.normalized() * obj["torus_major_radius"]
                ring_center.z = center.z
                outward = face_center - ring_center
            else:
                outward = polygon.center - center
            if polygon.normal.dot(outward) < -1e-8:
                raise RuntimeError("Inward-facing polygon: %s/%d" % (obj.name, polygon.index))
            if obj.name == "Carton top" and polygon.normal.z < 0.99:
                raise RuntimeError("Carton top normal is not outward")
            if obj.name == "Carton bottom" and polygon.normal.z > -0.99:
                raise RuntimeError("Carton bottom normal is not outward")

    profile = [
        (-WIDTH / 2 + CORNER_CHAMFER, -DEPTH / 2),
        (WIDTH / 2 - CORNER_CHAMFER, -DEPTH / 2),
        (WIDTH / 2, -DEPTH / 2 + CORNER_CHAMFER),
        (WIDTH / 2, DEPTH / 2 - CORNER_CHAMFER),
        (WIDTH / 2 - CORNER_CHAMFER, DEPTH / 2),
        (-WIDTH / 2 + CORNER_CHAMFER, DEPTH / 2),
        (-WIDTH / 2, DEPTH / 2 - CORNER_CHAMFER),
        (-WIDTH / 2, -DEPTH / 2 + CORNER_CHAMFER),
    ]
    for panel_index, (start, end) in enumerate(zip(profile, profile[1:] + profile[:1])):
        obj = bpy.data.objects["Carton side %d" % panel_index]
        tangent = Vector((end[0] - start[0], end[1] - start[1], 0))
        expected_normal = Vector((tangent.y, -tangent.x, 0)).normalized()
        if obj.data.polygons[0].normal.dot(expected_normal) < 0.99:
            raise RuntimeError("Carton side normal is flipped: " + obj.name)

    for panel_index in (0, 2, 4, 6):
        obj = bpy.data.objects["Carton side %d" % panel_index]
        start, end = obj.data.vertices[0].co, obj.data.vertices[1].co
        width = (end - start).length
        validate_material_aspect(
            obj.data.materials[0],
            width / HEIGHT,
            obj.name,
        )
    validate_material_aspect(
        bpy.data.materials["Top panel"],
        WIDTH / DEPTH,
        "Carton top",
    )
    cap_image = material_base_color_image(bpy.data.materials["Semi-gloss white plastic"])
    if cap_image is not None:
        validate_material_aspect(
            bpy.data.materials["Semi-gloss white plastic"],
            (2 * math.pi * 0.0076) / 0.0105,
            "Screw cap wrap",
        )


def verify_glb(path, expected_mesh_names, expected_material_names, source_image_paths):
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise RuntimeError("GLB export is missing or empty: " + path)
    with open(path, "rb") as glb:
        header = glb.read(12)
        if len(header) != 12:
            raise RuntimeError("Invalid GLB header")
        magic, version, total_length = struct.unpack("<4sII", header)
        if magic != b"glTF" or version != 2 or total_length != os.path.getsize(path):
            raise RuntimeError("Invalid GLB 2.0 container")
        json_length, json_type = struct.unpack("<II", glb.read(8))
        if json_type != 0x4E4F534A:
            raise RuntimeError("GLB JSON chunk is missing")
        document = json.loads(glb.read(json_length).decode("utf-8").rstrip(" \t\r\n\0"))

    mesh_names = [mesh.get("name") for mesh in document.get("meshes", [])]
    material_names = [material.get("name") for material in document.get("materials", [])]
    if sorted(mesh_names) != sorted(expected_mesh_names) or len(mesh_names) != len(set(mesh_names)):
        raise RuntimeError("Exported mesh names are missing, duplicated, or nondeterministic")
    if (sorted(material_names) != sorted(expected_material_names)
            or len(material_names) != len(set(material_names))):
        raise RuntimeError("Exported material names are missing, duplicated, or nondeterministic")

    images = document.get("images", [])
    if source_image_paths and not images:
        raise RuntimeError("One or more packed image textures are missing from the GLB")
    buffer_views = document.get("bufferViews", [])
    for index, image in enumerate(images):
        if "bufferView" in image:
            if not 0 <= image["bufferView"] < len(buffer_views):
                raise RuntimeError("Image has an invalid GLB bufferView: %d" % index)
        elif not image.get("uri", "").startswith("data:"):
            raise RuntimeError("Image is not embedded in the GLB: %d" % index)
    for texture in document.get("textures", []):
        if "source" not in texture or not 0 <= texture["source"] < len(images):
            raise RuntimeError("Texture references a missing image")
    for image_path in source_image_paths:
        if not os.path.isfile(image_path):
            raise RuntimeError("Source image texture is missing: " + image_path)
    materials = document.get("materials", [])
    for material in materials:
        if "pbrMetallicRoughness" not in material:
            raise RuntimeError("Material is not glTF metallic-roughness PBR: " + material["name"])
    for mesh in document.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            material_index = primitive.get("material")
            if material_index is not None and not 0 <= material_index < len(materials):
                raise RuntimeError("Mesh primitive references a missing material")


def point_camera(camera, target):
    direction = Vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def write_contact_sheet(preview_path, rendered_tiles):
    tile_width, tile_height, _ = rendered_tiles[0]
    width, height = tile_width * 2, tile_height * 2
    contact_sheet = Image.new("RGB", (width, height), "white")
    for index, (tile_width, tile_height, render_path) in enumerate(rendered_tiles):
        tile = Image.open(render_path).convert("RGB")
        contact_sheet.paste(tile, ((index % 2) * tile_width, (index // 2) * tile_height))
    contact_sheet.save(preview_path, format="PNG")


def render_contact_sheet(preview_path):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
    scene.render.resolution_x = 384
    scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.world.color = (0.12, 0.12, 0.12)

    light_data = bpy.data.lights.new("Softbox", type="AREA")
    light_data.energy = 18
    light_data.shape = "DISK"
    light_data.size = 0.18
    light = bpy.data.objects.new("Softbox", light_data)
    bpy.context.collection.objects.link(light)
    light.location = (0.12, -0.16, 0.22)
    point_camera(light, (0, 0, 0))

    camera_data = bpy.data.cameras.new("Contact sheet camera")
    camera = bpy.data.objects.new("Contact sheet camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 0.17
    camera_data.lens = 50
    scene.camera = camera
    views = [
        ((0, -0.27, 0), (0, 0, 0)),
        ((0.27, 0, 0), (0, 0, 0)),
        ((0, 0.27, 0), (0, 0, 0)),
        ((0, 0, 0.32), (0, 0, 0)),
    ]
    rendered_tiles = []
    with tempfile.TemporaryDirectory() as temp_dir:
        for index, (location, target) in enumerate(views):
            camera.location = location
            point_camera(camera, target)
            render_path = os.path.join(temp_dir, "view-%d.png" % index)
            scene.render.filepath = render_path
            bpy.ops.render.render(write_still=True)
            rendered_tiles.append(
                (scene.render.resolution_x, scene.render.resolution_y, render_path)
            )

        write_contact_sheet(preview_path, rendered_tiles)


def main():
    arguments = parse_arguments()
    output_path = os.path.abspath(arguments.out)
    preview_path = os.path.abspath(arguments.preview)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    os.makedirs(os.path.dirname(preview_path), exist_ok=True)

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = 1.0
    chamfer = make_paperboard_material("Orange chamfered edges", PAPERBOARD_COLOR)
    top_material = make_paperboard_material("Top panel", PAPERBOARD_COLOR, "top.png")
    closure_material = make_material("Closure white plastic", WHITE, 0.28)
    cap_material = make_material(
        "Semi-gloss white plastic",
        WHITE,
        0.24,
        "cap.png",
        normal_texture_name="cap-normal.png",
        roughness_texture_name="cap-roughness.png",
        metallic_texture_name="cap-metallic.png",
    )
    cap_top_material = make_material("Cap top white plastic", WHITE, 0.24)
    seal_material = make_material("Cap seal", (0.96, 0.94, 0.83, 1), 0.35)
    grip_material = make_material("Cap grip white plastic", WHITE, 0.3)
    make_carton(
        chamfer,
        top_material,
        closure_material,
        cap_material,
        cap_top_material,
        seal_material,
        grip_material,
    )
    center_and_apply_transforms()
    validate_geometry()

    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            obj.select_set(True)
    bpy.context.view_layer.objects.active = next(
        obj for obj in bpy.context.scene.objects if obj.type == "MESH"
    )
    bpy.ops.export_scene.gltf(
        filepath=output_path,
        export_format="GLB",
        use_selection=True,
        export_materials="EXPORT",
    )
    render_contact_sheet(preview_path)
    with Image.open(preview_path) as preview:
        if preview.size != (768, 768):
            raise RuntimeError("Contact sheet must be 768x768 pixels")
    expected_mesh_names = [obj.data.name for obj in bpy.context.scene.objects if obj.type == "MESH"]
    expected_material_names = sorted(
        {
            material.name
            for obj in bpy.context.scene.objects
            if obj.type == "MESH"
            for material in obj.data.materials
        }
    )
    source_image_paths = {
        bpy.path.abspath(node.image.filepath)
        for material in bpy.data.materials
        if material.use_nodes
        for node in material.node_tree.nodes
        if node.type == "TEX_IMAGE" and node.image is not None and node.image.source == "FILE"
    }
    verify_glb(
        output_path,
        expected_mesh_names,
        expected_material_names,
        source_image_paths,
    )


if __name__ == "__main__":
    main()
