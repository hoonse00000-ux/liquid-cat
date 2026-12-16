import bpy, sys
print("VERSION", bpy.app.version_string)
eng = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
print("ENGINES", eng)
# metaball radius probe
mb = bpy.data.metaballs.new("P")
mb.resolution = 0.02
mb.render_resolution = 0.02
mb.threshold = 0.6
el = mb.elements.new()
el.co = (0, 0, 0)
el.radius = 1.0
el.stiffness = 2.0
ob = bpy.data.objects.new("P", mb)
bpy.context.scene.collection.objects.link(ob)
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
me = ev.to_mesh()
xs = [v.co.x for v in me.vertices]
print("SINGLE BALL r=1 extent", min(xs), max(xs), len(me.vertices))
ev.to_mesh_clear()
el.type = 'ELLIPSOID'
el.size_x = 2.0; el.size_y = 1.0; el.size_z = 0.5
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
me = ev.to_mesh()
for i, a in enumerate("xyz"):
    c = [v.co[i] for v in me.vertices]
    print("ELLIPSOID", a, min(c), max(c))
ev.to_mesh_clear()
# GLTF exporter props
props = bpy.ops.export_scene.gltf.get_rna_type().properties
print("GLTF has anim mode", 'export_animation_mode' in props, [p.identifier for p in props if 'anim' in p.identifier or 'slide' in p.identifier])
