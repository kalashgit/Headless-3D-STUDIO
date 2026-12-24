# Carton artwork textures

Place optional, print-ready PNG artwork here. The Blender builder loads matching
files automatically and uses the orange paperboard or white plastic color when
a file is absent:

- `front.png`
- `back.png`
- `nutrition.png`
- `story.png`
- `top.png`
- `cap.png`

The four side images map to the front, back, left (story), and right (nutrition)
panels respectively. The side panel art should be about 49:115 (0.426:1);
`top.png` should be square. Keep `cap.png` as a screw-cap side wrap at about
4.54:1. The cap's top/bottom and collar use plain white plastic to avoid
stretching that wrap artwork across a disk.

Optional PBR maps are `normal.png`, `roughness.png`, and `metallic.png` for
paperboard, plus `cap-normal.png`, `cap-roughness.png`, and `cap-metallic.png`
for the screw cap. Normal maps use tangent-space OpenGL convention; scalar maps
are loaded as non-color data. Textures larger than 2048 pixels on either side
are downscaled proportionally before packing into the GLB.
