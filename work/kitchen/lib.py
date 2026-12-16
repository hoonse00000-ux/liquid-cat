# Shared helpers for the kitchen build (Blender 4.5)
import bpy, bmesh, math, random
from mathutils import Vector, Matrix, Euler

def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def hexc(h, a=1.0):
    h = h.lstrip('#')
    return (lin(int(h[0:2], 16) / 255), lin(int(h[2:4], 16) / 255), lin(int(h[4:6], 16) / 255), a)

COLS = {}
def col(name):
    if name not in COLS:
        if name in bpy.data.collections:
            COLS[name] = bpy.data.collections[name]
        else:
            c = bpy.data.collections.new(name)
            bpy.context.scene.collection.children.link(c)
            COLS[name] = c
    return COLS[name]

def finish(ob, cname, mat=None, group=None, smooth=True):
    col(cname).objects.link(ob)
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for m in mat:
                ob.data.materials.append(m)
        else:
            ob.data.materials.append(mat)
    if smooth and ob.type == 'MESH':
        for p in ob.data.polygons:
            p.use_smooth = True
    ob['bake'] = group or cname
    return ob

def mesh_from_bm(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me

def add_bevel(ob, w, segs=3, harden=True, angle=40):
    m = ob.modifiers.new('Bevel', 'BEVEL')
    m.width = w
    m.segments = segs
    m.limit_method = 'ANGLE'
    m.angle_limit = math.radians(angle)
    m.harden_normals = harden
    return m

def box(name, size, loc, mat, cname, bevel=0.01, segs=3, rot=(0, 0, 0), group=None, center_z=False):
    sx, sy, sz = size
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z = v.co.z * sz + (0 if center_z else sz / 2)
    ob = bpy.data.objects.new(name, mesh_from_bm(name, bm))
    ob.location = loc
    ob.rotation_euler = rot
    finish(ob, cname, mat, group)
    if bevel > 0:
        add_bevel(ob, min(bevel, 0.45 * min(size)), segs)
    return ob

def lathe(name, prof, segs, mat, cname, loc=(0, 0, 0), rot=(0, 0, 0), group=None):
    """Revolve profile [(r,z),...] around Z. Profile order: start at bottom centre,
    go outwards/up the outside, over the lip, down the inside. Normals follow."""
    bm = bmesh.new()
    rings = []
    vinfo = {}
    for k, (r, z) in enumerate(prof):
        if r <= 1e-7:
            v = bm.verts.new((0, 0, z)); rings.append([v]); vinfo[v] = (k, -1)
        else:
            ring = []
            for i in range(segs):
                a = 2 * math.pi * i / segs
                v = bm.verts.new((r * math.cos(a), r * math.sin(a), z))
                vinfo[v] = (k, i)
                ring.append(v)
            rings.append(ring)
    L = [0.0]
    for k in range(1, len(prof)):
        L.append(L[-1] + math.hypot(prof[k][0] - prof[k - 1][0], prof[k][1] - prof[k - 1][1]))
    tot = L[-1] or 1.0
    uvl = bm.loops.layers.uv.new('UVMap')
    for k in range(len(rings) - 1):
        A, B = rings[k], rings[k + 1]
        if len(A) == 1 and len(B) == 1:
            continue
        for i in range(segs):
            j = (i + 1) % segs
            if len(A) == 1:
                vs = (A[0], B[j], B[i])
            elif len(B) == 1:
                vs = (A[i], A[j], B[0])
            else:
                vs = (A[i], A[j], B[j], B[i])
            try:
                f = bm.faces.new(vs)
            except ValueError:
                continue
            for lp in f.loops:
                kk, ii = vinfo[lp.vert]
                if ii < 0:
                    u = (i + 0.5) / segs
                else:
                    u = ii / segs
                    if i == segs - 1 and ii == 0:
                        u = 1.0
                lp[uvl].uv = (u, L[kk] / tot)
    ob = bpy.data.objects.new(name, mesh_from_bm(name, bm))
    ob.location = loc
    ob.rotation_euler = rot
    finish(ob, cname, mat, group)
    return ob

def tube(name, pts, radius, mat, cname, group=None, res=6, bevel_res=2, nurbs=True):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    cu.resolution_u = res
    cu.use_fill_caps = True
    sp = cu.splines.new('NURBS' if nurbs else 'POLY')
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
    if nurbs:
        sp.use_endpoint_u = True
        sp.order_u = min(4, len(pts))
    ob = bpy.data.objects.new(name, cu)
    col(cname).objects.link(ob)
    if mat is not None:
        cu.materials.append(mat)
    ob['bake'] = group or cname
    return ob

def uv_box(ob, scale=1.0, name='UVMap', world=True):
    me = ob.data
    uvl = me.uv_layers.get(name) or me.uv_layers.new(name=name)
    mw = ob.matrix_world if world else Matrix.Identity(4)
    n3 = mw.to_3x3().inverted().transposed()
    verts = me.vertices
    loops = me.loops
    for poly in me.polygons:
        n = n3 @ poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in poly.loop_indices:
            co = mw @ verts[loops[li].vertex_index].co
            if ax == 0:
                u, v = (co.y if n.x < 0 else -co.y), co.z
            elif ax == 1:
                u, v = (co.x if n.y > 0 else -co.x), co.z
            else:
                u, v = co.x, co.y
            uvl.data[li].uv = (u * scale, v * scale)
    return uvl

def frame_from_axes(x, y, z, loc):
    m = Matrix((
        (x[0], y[0], z[0], loc[0]),
        (x[1], y[1], z[1], loc[1]),
        (x[2], y[2], z[2], loc[2]),
        (0, 0, 0, 1)))
    return m

# ---------------------------------------------------------------- node helpers
class NB:
    """Tiny node-builder for shader trees."""
    def __init__(self, mat):
        self.mat = mat
        mat.use_nodes = True
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        self.x = 0

    def n(self, typ, **props):
        node = self.nt.nodes.new(typ)
        node.location = (self.x, 0)
        self.x += 180
        for k, v in props.items():
            setattr(node, k, v)
        return node

    def link(self, a, b):
        self.nt.links.new(a, b)

    def inp(self, node, name, typ=None):
        for s in node.inputs:
            if s.name == name and (typ is None or s.type == typ) and s.enabled:
                return s
        for s in node.inputs:
            if s.name == name and (typ is None or s.type == typ):
                return s
        raise KeyError(name)

    def out(self, node, name, typ=None):
        for s in node.outputs:
            if s.name == name and (typ is None or s.type == typ) and s.enabled:
                return s
        for s in node.outputs:
            if s.name == name and (typ is None or s.type == typ):
                return s
        raise KeyError(name)

    def set(self, node, name, val, typ=None):
        self.inp(node, name, typ).default_value = val

    def math(self, op, a=None, b=None, clamp=False):
        m = self.n('ShaderNodeMath', operation=op)
        m.use_clamp = clamp
        for idx, v in ((0, a), (1, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[idx].default_value = v
            else:
                self.link(v, m.inputs[idx])
        return m.outputs[0]

    def mix(self, fac, a, b, blend='MIX'):
        m = self.n('ShaderNodeMix', data_type='RGBA', blend_type=blend)
        fs = self.inp(m, 'Factor', 'VALUE')
        if isinstance(fac, (int, float)):
            fs.default_value = fac
        else:
            self.link(fac, fs)
        for nm, v in (('A', a), ('B', b)):
            s = self.inp(m, nm, 'RGBA')
            if isinstance(v, (tuple, list)):
                s.default_value = v
            else:
                self.link(v, s)
        return self.out(m, 'Result', 'RGBA')

    def principled(self, **kw):
        p = self.n('ShaderNodeBsdfPrincipled')
        names = {
            'color': 'Base Color', 'rough': 'Roughness', 'metal': 'Metallic', 'ior': 'IOR',
            'alpha': 'Alpha', 'trans': 'Transmission Weight', 'coat': 'Coat Weight',
            'coat_rough': 'Coat Roughness', 'spec': 'Specular IOR Level', 'sheen': 'Sheen Weight',
            'sheen_rough': 'Sheen Roughness', 'sss': 'Subsurface Weight', 'emit': 'Emission Color',
            'emit_str': 'Emission Strength', 'normal': 'Normal', 'aniso': 'Anisotropic',
            'sss_radius': 'Subsurface Radius', 'sss_scale': 'Subsurface Scale',
        }
        for k, v in kw.items():
            s = self.inp(p, names[k])
            if isinstance(v, (int, float, tuple, list)):
                s.default_value = v
            else:
                self.link(v, s)
        return p

    def output(self, shader_socket):
        o = self.n('ShaderNodeOutputMaterial')
        self.link(shader_socket, o.inputs['Surface'])
        return o


def simple_mat(name, color, rough=0.5, metal=0.0, coat=0.0, coat_rough=0.03, spec=0.5, sheen=0.0, trans=0.0, ior=1.45):
    m = bpy.data.materials.new(name)
    b = NB(m)
    p = b.principled(color=color, rough=rough, metal=metal, coat=coat, coat_rough=coat_rough, spec=spec, sheen=sheen, trans=trans, ior=ior)
    b.output(p.outputs[0])
    m.diffuse_color = color
    return m
