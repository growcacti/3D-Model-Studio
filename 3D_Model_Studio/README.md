# 3D Model Studio — Version 1.7

A standalone, local desktop mesh editor for Linux and Windows. It is not a
Landscape Studio plugin and does not need the Landscape Studio database.
It can open, combine, reshape, recolor and export ordinary 3D model files.
Blender is used as a background geometry/import/export and rendering engine;
its desktop interface stays closed. The Python 3.14 interpreter does not
need Blender's bpy package.

## Version 1.7 — Draw, measure and reshape

Open **Practice_shapes.glb** with Open model to try the handles on six
objects. Choose Top for the outline, Front for height, or Side for depth.
Handles and Rulers are beneath Fit view. Turn either off to hide it.

- Choose **Object** and **Selection**. Exit Brush mode to use the handles.
- Drag a visible mesh to move it parallel to the screen. Drag a corner to
  scale the two visible dimensions proportionally. The opposite corner
  stays fixed. Drag the left or right square for width, or the upper or
  lower square for height. Depth along the viewing direction stays fixed.
- Shift-drag or drag empty space to orbit. Right-drag pans. The wheel zooms.
  Escape cancels a drag. Release to commit and wait for Blender to finish.
  Ctrl+Z and Ctrl+Y undo and redo. Fit view brings objects back into view.
- Resizing changes the mesh in the viewing plane, including attached mesh
  children. In an angled view this can skew the shape relative to its local
  axes. For precise axis changes use the preset views or Move > Scale.
  The handles use visible preview geometry and may be approximate on a
  large sampled model. The saved transform applies to the full mesh.

### Drawing

Select **Draw shapes / tubes** in the left panel or Add tab. Choose a tool,
then choose **2D flat** or **3D solid**, and **Sharp** or **Soft** edges.

- Freehand closes the outline on release. Polygon adds a corner with each
  click. Press Enter, right-click, or use Finish path when done. Draw a single
  simple outline without crossings or holes.
- Presets include rectangle, ellipse, triangle, diamond, pentagon, hexagon,
  octagon, star, heart, arrow, cross, trapezoid, leaf and crescent. Pull a
  handle or enter Width and Height and press Set width / height. To draw
  a replacement, drag in empty space. Undo recovers the previous outline.
- Tube draws an open centerline. Set the diameter for a capped round tube
  or a flat ribbon. Width and height refer to the span of the centerline.
  The length readout follows the path. Tight curves can intersect if the
  diameter is large. Start with a small diameter and gentle bends.
- Soft rounds the outline or smooths the path. Soft 3D solids also have
  beveled rims. The small oblique drawing is an approximate preview.
  Add to scene builds a mesh in Blender and places it beside existing
  models with the drawn offset. Flat meshes lie on the XY plane. Sketch
  points are converted to mesh geometry when added. Use the scene handles
  for further edits. Save 2D PNG captures the drawing within the current
  sketch canvas on a transparent background. Use Fit first if zoomed in.
- The separate 2D drawing and brushes window is still available under Add.

### Measuring

Set Measure in before opening a drawing. Choose meters, centimeters,
millimeters, feet or inches. One model unit is treated as one meter. Changing
units converts the displayed values without scaling the mesh. Files without
unit metadata may need calibration against a known dimension. Rulers follow
zoom and pan. Scene rulers and View size show distances projected onto the
screen plane. Use the orthographic presets to align them to world axes.
The original three numbers under Scene Objects are in model units.

## Version 1.6.1 — Connected parts correction

The Parts tab now counts all connected geometry groups in the actual mesh,
even when the viewport is displaying a sampled preview. For a single connected
solid (such as a 3D Doodle), the resize button becomes **Resize whole object**.
Confirm the requested scale, and the normal object transform is used. A scale
factor of 0.10 is 10% of the current size, 1.0 leaves size unchanged, and 1.10
is a ten-percent increase. Thinning a one-part mesh is safely rejected with
a short explanation. Disconnected pieces still resize around their own
centers, and thinning retains at least one connected group.

Expected invalid operation messages from the background Blender worker are
shown as readable instructions instead of the entire traceback. Failed
operations do not change the current scene or add an undo entry. Regression
test: python3 tests/parts_test.py. All 1.6 surface-paint tools remain included.

## Version 1.6 — Artistic 3D surface paint

Paint directly on the visible surface of a selected 3D mesh, not on a
separate 2D image or a sticker. The new strokes project into the existing
UV surface texture as you drag, and appear in the Materials viewport.
When you release the mouse, the paint is committed to Blender as a packed
image on the mesh's material. Rotating, scaling, moving and reopening the
model preserves the artwork. GLB and BLEND keep the packed textures.

### How to paint
1. Open a model or add a Cube, Sphere, or other primitive.
2. Select the **Brushes** tab and turn on Enable mouse brush.
3. Choose **Paintbrush**, **Crayon**, **Pixel Pen**, **Calligraphy**,
   **Oil Paint**, or **Airbrush** from the same brush list as sculpt tools.
4. Choose Brush color; Radius controls the screen-space size and Strength
   controls paint opacity per dab. Art brushes use live feedback automatically.
5. Left-drag on the visible surface. You can see the painted texture while
   dragging even on a coarse mesh, rather than relying on vertex density.
6. Release to commit a stroke. Wait for the short background Blender save
   to finish before starting another. Ctrl+Z reverses the committed stroke;
   Esc cancels the in-progress stroke. Shift+drag orbits as usual.
7. Export GLB or BLEND when done. If you change only the surface finish,
   choose Keep existing in the Color tab to preserve the artwork. Applying
   a different base texture replaces the painted image.

The brush target can be Selected mesh, or All meshes (click any visible
mesh to paint; each individual stroke stays on the mesh where it started).
The near-surface restriction always applies to artistic brushes: they do
not paint through the model. Change views to reach other sides.

### Brush styles
- Paintbrush: a soft-edged round pigment stamp.
- Crayon: randomized dry, grainy coverage fixed to UV texels.
- Pixel Pen: hard, block-shaped marks.
- Calligraphy: thin angled elliptical nib.
- Oil Paint: ridged, layered color with light/dark bristle bands.
- Airbrush: a softly fading spray gradient.

These are simulated color/texture effects. Oil paint does not build physical
3D thickness or a bump map; the original sculpture tools still change geometry.

### UVs and existing textures
Standard primitives have UV layouts. When first clicking a compatible solid
mesh without UVs, Studio prepares a layout automatically; after it finishes,
click again to paint. You may also use Prepare UVs for selected solid mesh.
Existing UV maps are preserved. Direct sRGB image textures are copied and
painted, keeping the source image and other objects unmodified; material
roughness and metal values and original image alpha stay intact. Source
textures larger than the painting mask retain their original dimensions.
The painting mask is up to 1024 pixels along its longest side; smaller
source images are enlarged to provide space for finer brush marks.

All artwork is stored on the actual material, so brushes function on simple
solid and direct UV-image Principled materials, not arbitrary procedural,
vertex-color, non-color or complex linked shader networks. The existing
Vertex paint and Face paint tools remain available. UV overlaps and mirrored
islands can repeat paint on both faces, so use non-overlapping UVs for unique
artwork. Triangles with UV coordinates outside the main 0–1 tile are skipped.
The painting view uses Studio's existing sampled geometry on very dense meshes.
Zoom in and orbit to reach small or thin details. Hard stencil boundaries
and UV seams can show small discontinuities at low viewport/texture resolution.

No new Python packages are needed if Version 1.5 is already installed
with Pillow and NumPy. An actual viewport demonstration is included as
LIVE_SURFACE_PAINT_EXAMPLE.png.

## Version 1.5 — Live material viewport

The main editing canvas now displays UV-mapped image textures, stickers
(with transparent pixels), and studio-like roughness/metallic highlights.
It updates while you orbit, pan, zoom, select, transform and sculpt. No separate
render or Blender render subprocess is started by moving the camera. Geometry
and material edits still commit to the background Blender scene as before;
the live viewport updates automatically as soon as the edit finishes.

### How to use the new viewport
- **Materials** (the default): per-pixel image texture mapping, depth-tested
  geometry and interactive material lighting. Works without a GPU.
- **Fast solid:** simplified geometry and colors, useful for very large models
  or if NumPy is not installed.
- **Studio / Warm side / Front light / Texture only:** change the interactive
  lighting; Texture only is unlit, useful for checking artwork and decals.
- **Speed / Balanced / High:** change viewport resolution. Balanced and Speed
  reduce resolution during drags and restore it on release. High prioritizes
  detail. The full model and exported image resolution are not altered.
- **Tint selection:** turn off the small selection color overlay to inspect
  original materials; selection and the Scene Objects list still work.

In Color > Surface finish & texture, selecting a Finish with **Preview finish
before applying** checked instantly compares finishes on the current mesh
(or all meshes if selected by scope), without saving a change. Click Apply
surface to commit, or Esc to cancel the temporary preview. Choose a texture
and Apply surface to see its actual image in the main Materials viewport.
The temporary finish preview is not exported until applied.

The material viewport is a lightweight software rasterizer, not Cycles.
It supports directly connected UV color image textures and numeric Principled
roughness/metallic values, including the Studio texture presets and supported
imported textures. Procedural shader networks, linked roughness/metallic maps,
normal/bump/displacement maps, scene lights, physically accurate reflections,
and complex overlapping transparency are not simulated. Image preview data
is limited to 1024 pixels on its longest side; the original source images
remain embedded in the actual Blender scene. Huge meshes are still sampled
as in earlier releases. Use the optional Render preview or Blender when exact
lighting and all advanced imported shader effects are necessary.

Install Pillow and NumPy in the same Python environment to enable Materials:
    .venv/bin/python -m pip install -r requirements.txt
NumPy is new in 1.5. Fast solid mode still works without it; the program
does not require PyOpenGL, a separate GPU driver or pip-installed bpy.

See LIVE_MATERIALS_EXAMPLE.png for output from the actual live rasterizer.

## Version 1.4 — Creative tools

This update adds original creative tools to the existing standalone editor.
Your imported models, transform tools, connected-part editing, live sculpting,
history, Blender detection and supported export formats remain available.

### Create objects (Add tab)
- Choose Cube, Sphere, Cylinder, Cone, Plane, Torus, Icosphere or Disk,
  set Size and click Add to scene. Set the color first in the Color tab.
- **Raised 3D text:** type lettering, choose size, depth and bevel; optionally
  load a TrueType/OpenType font from disk. Stand it upright or lay it flat.
  Text becomes a real mesh so you can transform, recolor and export it.
  The wording is not editable after conversion; Undo and recreate to change it.
- **Draw shapes / tubes** — draw a single continuous outline in the separate drawing
  canvas. Bring the endpoint back near the green start point or use Close
  outline & make 3D to join them automatically. Set overall size and extrusion
  depth. The result is a solid editable mesh; holes and self-crossing outlines
  are not supported. Use the Move tab to rotate it from its XY ground plane.

### Stickers & artwork (Add tab)
1. Select a mesh in Scene Objects and orbit to the surface to decorate.
2. Click Wrap image onto selected mesh and choose a PNG/JPG/WebP/BMP image.
   A transparent PNG works especially well. Enter the image width in model units.
3. Click the visible surface of the selected mesh. The tool projects a fine
   UV-mapped mesh onto the surface along the current view, clipping at edges.
   Press Esc to cancel placement. Rotate/zoom before arming the sticker.
4. The resulting Wrapped sticker is a separate selectable mesh parented to
   its target. Object-level move/rotate/scale of the target carries the sticker.
   Undo removes it; Delete removes the selected sticker. Sculpting/deforming
   the underlying mesh does not reproject an existing sticker; recreate it.
   Projection works on the near side, not all the way around an object.
   Deep seams, extremely rough shapes and silhouette edges may show gaps.
5. Add flat image creates a separate upright, transparent image plane.

### 2D drawing & brushes (Add tab)
Open 2D drawing & brushes. Draw on the checkerboard (transparent) canvas,
adjust size and opacity, and choose the color. Paintbrush is a rounded brush;
Crayon is grainy, Pixel Pen snaps to a block grid, Calligraphy uses an angled
nib, Oil Paint has ridged, layered strokes, and Eraser removes alpha.
The brush styles are simulated raster effects, not physical paint simulation.
Undo/Redo and Clear affect this drawing. Canvas size changes the pixel dimensions (32–2048 px per side), centering existing artwork and cropping it if smaller. Open image imports an image as a
base or overlay. Save PNG exports the transparent drawing, Add as 2D artwork
makes it a scene mesh, and Wrap on mesh uses the selected scene mesh as a
sticker target. Artwork is cropped to its nontransparent bounds when added.

### Surface finish and textures (Color tab)
Select one object (or set Apply to All meshes) in Object mode. Select Matte,
Glossy, Satin, Polished metal or Dull metal. Choose Keep existing to retain the
current base color/image, or choose Marble, Wood, Stone, Brushed metal,
Checkerboard or Custom image. Then click Apply surface. Texture presets are
generated locally, image based, and packed into the scene; imported UVs are
retained or a UV layout is generated if needed. Applying a new texture assigns
a new material across the mesh. Finish alone preserves existing base links.
The Materials viewport introduced in Version 1.5 displays UV image textures and approximated surface lighting directly. Use Render preview only for final lighting and complex shader effects.
GLB and BLEND are recommended for materials, embedded textures and stickers.
STL has geometry only; other formats may not retain all material features.

### Canvas settings and shortcuts
Settings > Viewport background changes the background and remembers it.
The Grid switch, zoom, pan and preset views remain available.
Ctrl+N: new scene; Ctrl+O: open; Ctrl+S: export; Ctrl+Z/Y: undo/redo;
Ctrl+D: duplicate selection; F5: full render preview; Esc: cancel sticker or brush.
Drawing window Ctrl+Z/Y: undo/redo drawing; Esc: close drawing window.

## Requirements

- Blender 4.x installed as an application (tested with Blender 4.3.2).
- Python 3 with Tkinter (tested with Python 3.12; designed for Python 3.14).
- Pillow and NumPy (for the interactive material viewport; Fast solid works with Pillow alone).
- A graphical desktop. An ordinary CPU is enough for the interactive proxy;
  detailed Blender rendering may take longer for large files.
- No network access is needed after Python, Pillow, NumPy and Blender are installed.

### MX Linux / other desktop Linux

Extract the ZIP to its own permanent folder. Open a terminal there.

If Pillow and NumPy are already installed for your chosen interpreter:

    python3.14 model_studio.py

If it is missing, create a separate virtual environment instead of changing
system Python:

    python3.14 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python model_studio.py

Or run ./start_linux.sh (it prefers the local .venv, then python3.14, then
python3). You can also make the script executable in your file manager.
If Tkinter is missing from a distribution Python, install its corresponding
Tkinter package (often python3-tk). A custom-built Python must itself have
Tk support; a pip package does not supply it.

At startup, 3D Model Studio validates the previously saved Blender program
by running its version command. If the saved setting is wrong (for example,
a GLB file) or the executable has moved, it searches PATH, standard system
locations and common portable folders such as Downloads, Desktop, Applications
and /opt. A working detected Blender 4.x or newer is saved automatically.

Use Settings > Auto-detect Blender to search again. Settings > Blender
information shows the detected version and executable location.
If Blender is installed in an unusual folder, choose Settings > Locate Blender
manually, then select the actual program (for example /usr/bin/blender or
the blender binary in your extracted folder). An invalid selection never
replaces a working setting. To open a GLB, use Open model instead.
Only native executable installations and compatible launchers are supported;
Flatpak-only or other sandboxed installations are not automatically configured.

### Windows

Install Python, with Tkinter enabled, and Blender 4.x. In the program folder:

    py -3 -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe model_studio.py

Or double-click start_windows.bat after installing the dependencies.
The application searches the usual Blender installation directory, and
Settings > Locate Blender manually can select blender.exe if it is installed elsewhere.

## Quick start

The first launch shows a small sample scene. Click Open model for your GLB
or New to start a blank scene. The sample is also available from File.

- Open model: load GLB, glTF, OBJ, STL, PLY or a Blender .blend project.
- Merge: import another GLB/glTF/OBJ/STL/PLY into the current scene.
- Scene Objects: click an object in the list or click its visible surface.
- Shift-drag the left mouse button to orbit, scroll to zoom, middle/right drag
  to pan. Angled, Top, Front and Side show standard viewpoints.
- Fit view resets the zoom and pan.
- Grid toggles the preview grid (never included in exported geometry).
- Adjust the divider between panels if more editing space is needed.
- The right-hand tabs can scroll vertically using their scrollbar.
- Save / export writes a new GLB, glTF (separate files), OBJ, STL, PLY or .blend.
  Export a new filename so your original remains untouched.
- Export PNG renders a square top, front, side, angled or current-angle
  view at 512, 768, 1024 or 2048 pixels. Transparent background is optional.
- Render preview opens a full-detail 768x768 Blender image. Use this to
  inspect real materials, textures and foliage before exporting.

The interactive viewport is a FAST geometry proxy, not a photorealistic
GPU engine. On very dense meshes it samples a bounded number of triangles
for responsiveness. The full model is retained in the background.
Actual texture/material appearance and geometry are used for the final
render and full-resolution export. Zooming in helps select individual parts.
The full-detail render is a still image, not an interactive viewport.

## Select and edit

Choose Object for a whole mesh. To reshape a disconnected part inside a
mesh (such as a leaf), choose Connected part, then click a visible face
in the 3D viewport. The clicked face is highlighted. Connected geometry
is identified by shared vertex indices. This is not a semantic object
recognizer: seams may divide a leaf or one connected surface may include
an entire model. If parts behave unexpectedly, use Undo.

Apply to: Selection edits the clicked object or component.
Apply to: All meshes operates on the whole scene (not connected parts).

### Move tab
- Move: X/Y/Z offsets in Blender model units.
- Rotate: X/Y/Z in degrees.
- Scale: multipliers. For example 1.2, 1, 1 makes the X dimension 20%
  larger. 1 means unchanged; negative scale mirrors.
- Center/Base pivot: choose the bounding-box center or bottom center.
- Center selection, Place on ground and Mirror X are quick actions.

### Shape tab
- Bend: curve existing vertices along an axis (degrees).
- Twist: rotate cross-sections progressively (degrees).
- Taper: gradually vary cross-section width (percent at the far end).
- The quick proportions buttons expand or shrink one axis by 10%.
  Operations reshape the selected existing geometry; they do not create
  more resolution or replace a leaf with a new species.

### Color tab
- Choose color: select a solid RGB color from the picker.
- Paint selection: assign a new material to the selected object or
  connected component.
- Recolor material slot: choose a material on one selected mesh and
  replace it with the selected solid material.
  Both tools intentionally replace the painted area's old material;
  original textures remain on unpainted faces. This is solid material
  editing, not freehand texture painting.

### Brushes tab — live preview in 1.2

Click **Brushes** on the right, or check **Brush** above the viewport.
The tab activates the mouse brush.

1. Choose a brush type. Move the mouse across the model: the circle
   shows the radius in screen pixels. Adjust Radius and Strength with
   their sliders.
2. Choose All meshes (brush hits the nearest mesh under the pointer)
   or Selected mesh (select an object in the list first; other objects
   do not block the selected target).
3. Click or hold left mouse and drag across a surface. With **Live changes
   while dragging** checked (the default), the shaded model visibly
   deforms or changes color as you move the mouse. The live preview stays
   visible while release applies the stroke to the full-resolution model
   in background Blender. Wait for the status to say done before starting
   another stroke. Press Esc before release to cancel; Undo/Redo operate
   per committed stroke. Uncheck Live changes to use the older circle
   trail on a slow computer.
4. Hold Shift and drag left mouse to orbit without editing. Mouse wheel
   zooms; right or middle drag pans. The radius scales with zoom.
   Uncheck Brush or switch to a different tab to return to ordinary
   click selection and drag orbit.

| Brush | Effect |
|---|---|
| Inflate | Push nearby vertices toward the visible surface normal. |
| Deflate | Push nearby vertices inward. |
| Smooth | Blend nearby vertices toward their neighbors. |
| Flatten | Move nearby vertices toward the first local tangent plane of each dab. |
| Grab | Drag the geometry near the START of the stroke in the screen plane. |
| Vertex paint | Blend the brush color into local mesh vertex/corner colors. Strength acts as opacity. |
| Face paint | Paint entire touched faces using a solid material. Radius controls coverage; strength does not change the solid swatch. |

**Limit to near surface** is on by default. It restricts the brush to
nearby geometry in front of or near the ray hit and avoids many
back-facing vertices. It is an approximate local filter, not a full
visibility test; thin leaves and very close parallel surfaces may
still be affected together. Turn it off only when you want a deeper
brush. Work on one selected mesh to avoid neighboring mesh objects.

**Vertex paint** makes soft colored transitions on sufficiently dense
solid meshes. Select Brush color, then stroke the area. Color is stored
as a real mesh color attribute, exported with GLB as COLOR_0, not merely
a mark on a screenshot. The material base color is driven by that
attribute. Existing direct vertex colors and ordinary solid material
colors are recognized. If the object's material uses a texture or
other linked base color, choose Face paint instead; vertex paint
rejects these meshes rather than silently replacing their textures.

**Face paint** is useful on textured or low-poly models. It assigns a
solid material to nearby touched faces, leaving their original materials
and textures on unpainted faces. A face may be larger than the brush.
This is surface material painting, not a UV-image painting brush.

**Subdivide selected mesh** splits existing edges/faces once, giving a
coarse model more editable vertices. Select one mesh in the list before
clicking this button. It preserves the general mesh shape, but changes
topology. Very dense meshes and shape-key models are not subdivided by
this tool. Save a copy first. Sculpt brushes deform existing vertices;
they do not automatically add new topology or remesh the model.

Tip: for a leaf, select its mesh, zoom in, choose Grab with a small
radius, and drag its tip to curve it. Use Inflate/Deflate for smaller
shape adjustments, Smooth for local bumps. For a flower, choose Vertex
paint with a small radius and your desired color.

The viewport is still a fast shaded approximation; the actual brush
targets full mesh geometry by ray intersection, not just the sampled
preview triangles. Live changes are calculated from the lightweight proxy,
so the final result can differ slightly, particularly on dense, sampled
meshes, thin foliage, or complex materials. Smooth uses sampled triangle
neighbors in the live preview and real mesh edges at commit. Live frame
rate depends on mesh complexity and CPU speed. Large models require
more processing time per stroke.
Use Render preview for true materials and textures.

### Add tab
- Add a cube, sphere, cylinder, cone, plane or torus at the chosen size.
- New primitives are placed beside existing meshes, on the ground.
- Merge another model to combine assets. Imported geometry keeps its
  imported position; use Move to arrange it.

### Parts tab (useful for plants and other disconnected geometry)
Choose Object, Apply to Selection, then select a mesh containing
multiple separate pieces.
- Resize each separate part changes each component about its own center.
  Apply a factor on all axes or only X/Y/Z.
- Thin separate parts removes a deterministic random percentage of
  disconnected components. The operation does not recognize botanical
  features; use only on a mesh you intentionally want to thin.
- For a single leaf, use Connected part mode and Move or Shape tools.
- Duplicate selection duplicates entire meshes or one connected
  component and asks how far along X to offset the copy.
- Delete selection removes the selected whole mesh or connected part.

### Example: Landscape Studio fairy duster
1. Open pink_fairy_duster.glb from Phoenix_3D_Assets/GLB.
2. Select one of the Leaflets mesh groups from the object list.
3. Parts > Resize each separate part, factor 1.10 = 10% larger.
   Repeat on other leaflet color groups if appropriate.
4. To recolor blooms, select Flowers or Flower highlights and paint.
5. For a specific leaf or flower component, zoom in and use Connected part.
6. Render preview to inspect the result. Then Save / export with a new
   GLB filename. Export PNG > Top > transparent to make map artwork.
7. In Landscape Studio, associate the new GLB and PNG using its plant
   model manager. No integration or shared database is required.

## Undo, data and limitations

Each successful geometry operation creates a temporary Blender snapshot.
Undo/Redo keep the most recent 12 edits plus the current snapshot during
the session. The original file is never modified by an edit. Opening a
new scene or closing after export clears temporary history. Save your
work explicitly before closing; there is no autosaved recovery file.
Background failures leave the preceding snapshot available.

GLB is the recommended delivery format for textured models. A glTF export produces a companion BIN and may write texture files. OBJ produces
a companion MTL and may write texture files. STL is geometry-only and PLY
does not preserve all glTF material features. Keep the source GLB/BLEND
and export a copy.
This version focuses on static mesh geometry. It includes mouse sculpting
and surface/vertex-color painting, but not rig/animation editing, dynamic
topology, UV image painting, or professional retopology. Complex animations, modifiers and special materials may not
round-trip between formats; the preview does not evaluate all modifiers.
For complex rigged or animated models, use full Blender and keep backups.
Very dense assets can take several seconds or longer per edit and
consume temporary disk space. The program does not identify leaves or
flowers automatically in arbitrary GLB files.

## Testing

- GUI launched in a Linux virtual display.
- Demo, scale, color, primitive addition, undo/redo, connected-part
  duplication/deletion, component scaling, GLB export/reimport and PNG
  render exercised through Tkinter with Blender 4.3.2.
- Opened the full-detail pink fairy duster plant (355,860 triangles) and
  resized all disconnected parts of one leaflet mesh.
- Larger/smaller GUI layouts checked.
- Bend, twist, taper, material-slot color replacement, glTF, OBJ, STL and PLY export passed background tests.
- Viewport mouse click selection was also checked.
- Version 1.1: all seven brush types, subdivision, vertex color export
  and reimport in GLB, textured face painting, missed-stroke handling,
  and mouse brush stroke / undo / redo / Shift-orbit tested.
- Version 1.2: checked visible pre-release changes for all seven brushes,
  committed vertex painting, live Grab cancel, undo/redo and Shift-orbit
  through the GUI and proxy tests.
- Version 1.3: tested wrong saved GLB path recovery, rejecting invalid
  files and wrong Blender versions, portable discovery, manual setting
  preservation, automatic detection and actual sample scene creation.
- Windows and Python 3.14 were not available for direct testing.

### Developer smoke test

From the program folder, run `python3 tests/smoke_test.py` (or use your
local virtual environment). Set BLENDER to the executable if it is not on
PATH. The test creates a separate temporary scene, checks texture, finish,
text, doodle, wrapped/flat image and GLB export; it never touches your files.
Version 1.5 was tested in headless Blender 4.3.2, Pillow and NumPy. Run python3 tests/material_viewport_test.py to check UV mapping, alpha/picking, finish display, orbiting and live row changes without Blender. A graphical
desktop is still required for the Tkinter program itself.


### Surface painting test
Run python3 tests/surface_paint_test.py from the program folder (with
Blender 4.x and the required Python packages). It exercises all six live
artistic brushes, UV projection, texture commits, GLB reopen, automatic
UV preparation and a full-resolution source texture.
