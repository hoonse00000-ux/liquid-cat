import bpy, mathutils
sc = bpy.context.scene
print("SCENE", sc.name, sc.render.engine, sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage)
vs = sc.view_settings
print("CM", sc.display_settings.display_device, vs.view_transform, vs.look, vs.exposure, vs.gamma, sc.sequencer_colorspace_settings.name)
cy = sc.cycles
print("CYCLES", cy.samples, cy.use_denoising, cy.device, getattr(cy,'denoiser',None), cy.max_bounces, cy.transmission_bounces, cy.glossy_bounces, cy.caustics_reflective, cy.caustics_refractive, cy.blur_glossy)
print("CAM", sc.camera.name if sc.camera else None)
w = sc.world
print("WORLD", w.name if w else None)
if w and w.use_nodes:
    for n in w.node_tree.nodes:
        print("  WN", n.type, n.name, [(i.name, tuple(i.default_value) if hasattr(i.default_value,'__len__') else i.default_value) for i in n.inputs if hasattr(i,'default_value')])
for c in bpy.data.collections:
    print("COLL", c.name, len(c.objects), [ch.name for ch in c.children])
for o in sorted(sc.objects, key=lambda o: o.name):
    bb = [o.matrix_world @ mathutils.Vector(b) for b in o.bound_box] if o.type == 'MESH' else None
    ext = ""
    if bb:
        mn = [min(v[i] for v in bb) for i in range(3)]
        mx = [max(v[i] for v in bb) for i in range(3)]
        ext = "bb min(%.2f,%.2f,%.2f) max(%.2f,%.2f,%.2f)" % (*mn, *mx)
    extra = ""
    if o.type == 'LIGHT':
        L = o.data
        extra = "light %s E=%.2f col=%s ang=%s size=%s" % (L.type, L.energy, tuple(round(x,3) for x in L.color), getattr(L,'angle',None), getattr(L,'size',None))
        extra += " rot=%s" % (tuple(round(x,3) for x in o.rotation_euler),)
    if o.type == 'CAMERA':
        C = o.data
        extra = "cam lens=%.1f sensor=%.1f dof=%s fstop=%.2f focus=%.2f clip=%.3f rot=%s" % (C.lens, C.sensor_width, C.dof.use_dof, C.dof.aperture_fstop, C.dof.focus_distance, C.clip_start, tuple(round(x,3) for x in o.rotation_euler))
    mats = [s.material.name for s in o.material_slots if s.material] if o.type=='MESH' else []
    print("OBJ %-28s %-8s loc(%.2f,%.2f,%.2f) %s %s %s hide_r=%s" % (o.name, o.type, *o.location, ext, extra, mats[:4], o.hide_render))
for m in bpy.data.materials:
    print("MAT", m.name, m.users)
for a in bpy.data.actions:
    print("ACT", a.name, tuple(a.frame_range))
