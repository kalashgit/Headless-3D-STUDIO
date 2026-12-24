# Blender carton pipeline instructions

Use `scripts/build_sok_carton.py` to generate the SOK 250 ml carton. Run it
through Blender's background Python mode:

```sh
sudo apt-get install blender python3-numpy python3-pil
blender --background --factory-startup --python-exit-code 1 \
  --python scripts/build_sok_carton.py -- \
  --out public/models/sok-carton.glb \
  --preview renders/contact-sheet.png
```

Optional panel artwork belongs in `assets/textures/`; see that directory's
README for filenames and panel mapping. The builder must remain usable without
any artwork files. Keep the GLB and preview paths configurable through the
script's CLI arguments.
