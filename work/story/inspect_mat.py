import bpy
for o in bpy.data.objects:
    if o.type == 'MESH':
        print("MODS", o.name, [(m.type, getattr(m, 'levels', None), getattr(m, 'render_levels', None)) for m in o.modifiers], "shapekeys", bool(o.data.shape_keys), "polys", len(o.data.polygons))
    if o.type == 'ARMATURE':
        ad = o.animation_data
        print("RIG", o.name, ad.action.name if ad and ad.action else None, len(o.pose.bones))
for a in bpy.data.actions:
    print("ACT", a.name, [s.identifier for s in a.slots] if hasattr(a, 'slots') else '-', a.use_fake_user)
for m in bpy.data.materials:
    if not m.use_nodes: continue
    print("MAT", m.name)
    for n in m.node_tree.nodes:
        vals = []
        for i in n.inputs:
            if i.is_linked or not hasattr(i, 'default_value'): continue
            v = i.default_value
            try: v = tuple(round(x, 3) for x in v)
            except TypeError: v = round(v, 3) if isinstance(v, float) else v
            if i.name in ('Base Color', 'Roughness', 'Transmission Weight', 'IOR', 'Subsurface Weight', 'Emission Color', 'Emission Strength', 'Coat Weight', 'Color', 'Strength', 'Alpha', 'Specular IOR Level', 'Fac', 'Density'):
                vals.append((i.name, v))
        print("   ", n.type, n.name, vals)
    for l in m.node_tree.links:
        print("    L", l.from_node.name, l.from_socket.name, "->", l.to_node.name, l.to_socket.name)
