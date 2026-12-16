# Uncanny shrink effect for shot 5: emissive rings around the cat, floor ripples, sparkles, a soft glow light.
import bpy, math, random
from mathutils import Vector


def emit_mat(name, color, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*color, 1.0); em.inputs['Strength'].default_value = strength
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    return m


def ring(sc, name, center, radius, minor, mat, tilt=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=minor, major_segments=128, minor_segments=8,
                                     location=center, rotation=tilt)
    o = bpy.context.active_object; o.name = name
    o.data.materials.append(mat)
    o.visible_shadow = False
    for p in o.data.polygons: p.use_smooth = True
    return o


def build(cfg, sc):
    cx, cy = cfg['center']
    s = cfg.get('scale', 1.0)          # size of the effect (cat height-ish units)
    random.seed(cfg.get('seed', 7))
    gold = emit_mat('FX_Gold', (1.0, 0.82, 0.45), cfg.get('gold_strength', 12.0))
    violet = emit_mat('FX_Violet', (0.62, 0.45, 1.0), cfg.get('violet_strength', 14.0))
    pale = emit_mat('FX_Pale', (1.0, 0.92, 0.85), cfg.get('spark_strength', 30.0))
    # rings hugging the cat at several heights, slightly tilted (wobbling)
    for i, (h, r, mat, tx, ty) in enumerate(cfg.get('rings', [])):
        ring(sc, 'FX_Ring%d' % i, (cx, cy, h * s), r * s, cfg.get('minor', 0.0018), [gold, violet][mat],
             (math.radians(tx), math.radians(ty), 0))
    # floor ripples
    for i, (r, mat) in enumerate(cfg.get('ripples', [])):
        o = ring(sc, 'FX_Ripple%d' % i, (cx, cy, cfg.get('ripple_z', 0.0015)), r * s, cfg.get('ripple_minor', 0.0012), [gold, violet][mat])
        o.scale.z = 0.3
    # sparkles in a loose spiral column
    n = cfg.get('sparks', 60)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(0, 0, -5))
    proto = bpy.context.active_object; proto.name = 'FX_SparkProto'
    for i in range(n):
        a = random.uniform(0, 2 * math.pi)
        rr = random.uniform(cfg.get('spark_rmin', 0.6), cfg.get('spark_rmax', 1.5)) * s * 0.5
        h = random.uniform(0.02, cfg.get('spark_h', 1.3)) * s
        o = proto.copy(); o.data = proto.data.copy(); sc.collection.objects.link(o)
        o.name = 'FX_Spark%d' % i
        o.location = (cx + rr * math.cos(a), cy + rr * math.sin(a), h)
        k = random.uniform(0.0015, 0.004) * cfg.get('spark_size', 1.0)
        o.scale = (k, k, k)
        o.data.materials.append(random.choice([gold, violet, pale, pale]))
        o.visible_shadow = False
    bpy.data.objects.remove(proto)
    # soft glow light at the cat's core
    if cfg.get('glow', 0) > 0:
        ld = bpy.data.lights.new('FX_Glow', 'POINT'); ld.energy = cfg['glow']; ld.color = cfg.get('glow_color', (0.85, 0.65, 1.0))
        ld.shadow_soft_size = 0.05
        lo = bpy.data.objects.new('FX_Glow', ld); sc.collection.objects.link(lo)
        lo.location = (cx, cy, 0.5 * s)
