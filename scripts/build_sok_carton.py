#!/usr/bin/env python3
"""Build and preview a textured 250 ml SOK orange juice carton in Blender."""

import argparse
import os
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


def parse_arguments():
    args = sys.argv
    args = args[args.index("--") + 1 :] if "--" in args else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="Output .glb path")
    parser.add_argument("--preview", required=True, help="Output contact-sheet .png path")
    return parser.parse_args(args)


def make_material(name, color, roughness, texture_name=None, metallic=0.0):
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = color
    principled.inputs["Roughness"].default_value = roughness
    principled.inputs["Metallic"].default_value = metallic

    texture_path = os.path.join(TEXTURE_DIR, texture_name) if texture_name else None
    if texture_path and os.path.isfile(texture_path):
        image = bpy.data.images.load(texture_path, check_existing=True)
        image.pack()
        texture = material.node_tree.nodes.new("ShaderNodeTexImage")
        texture.image = image
        texture.interpolation = "Linear"
        material.node_tree.links.new(texture.outputs["Color"], principled.inputs["Base Color"])
        material.node_tree.nodes.active = texture
    return material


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


def make_carton(chamfer, top_material, cap_material):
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
        0: make_material("Front panel", PAPERBOARD_COLOR, 0.45, "front.png"),
        2: make_material("Right nutrition panel", PAPERBOARD_COLOR, 0.45, "nutrition.png"),
        4: make_material("Back panel", PAPERBOARD_COLOR, 0.45, "back.png"),
        6: make_material("Left story panel", PAPERBOARD_COLOR, 0.45, "story.png"),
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
        top_uvs,
    )

    # Fold-over triangles are small, inset facets on the top surface.
    fold_z = HEIGHT + 0.00015
    flap_color = make_material("Folded paperboard", (0.72, 0.075, 0.012, 1), 0.5)
    for name, points in (
        ("Front fold flap", [(-0.020, -0.024, fold_z), (0.020, -0.024, fold_z), (0, -0.006, fold_z)]),
        ("Back fold flap", [(-0.020, 0.024, fold_z), (0, 0.006, fold_z), (0.020, 0.024, fold_z)]),
    ):
        make_face(name, points, flap_color, [(0, 0), (1, 0), (0.5, 1)])

    top_material.diffuse_color = PAPERBOARD_COLOR
    make_cylinder("Cap collar", 0.0095, 0.0025, (0.008, 0.003, HEIGHT + 0.00125), cap_material, 48, 0.00045)
    cap_bottom = HEIGHT + 0.0025
    make_cylinder("Screw cap", 0.0076, 0.0105, (0.008, 0.003, cap_bottom + 0.00525), cap_material, 48, 0.0006)
    for ridge_index in range(7):
        z = cap_bottom + 0.002 + ridge_index * 0.00115
        make_torus("Cap grip ridge %02d" % ridge_index, 0.00755, 0.00022, (0.008, 0.003, z), cap_material)


def make_cylinder(name, radius, depth, location, material, vertices, bevel):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices,
        radius=radius,
        depth=depth,
        location=location,
    )
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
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
    obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    return obj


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
    point_camera(light, (0, 0, HEIGHT / 2))

    camera_data = bpy.data.cameras.new("Contact sheet camera")
    camera = bpy.data.objects.new("Contact sheet camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 0.17
    scene.camera = camera
    views = [
        ((0, -0.27, 0.075), (0, 0, HEIGHT / 2)),
        ((0.27, 0, 0.075), (0, 0, HEIGHT / 2)),
        ((0, 0.27, 0.075), (0, 0, HEIGHT / 2)),
        ((0, 0, 0.32), (0, 0, HEIGHT / 2)),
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
    chamfer = make_material("Orange chamfered edges", PAPERBOARD_COLOR, 0.45)
    top_material = make_material("Top panel", PAPERBOARD_COLOR, 0.45, "top.png")
    cap_material = make_material("Semi-gloss white plastic", WHITE, 0.24, "cap.png")
    make_carton(chamfer, top_material, cap_material)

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


if __name__ == "__main__":
    main()
