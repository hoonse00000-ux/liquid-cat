import bpy
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
def test(kind, size=(1, 1, 1), rad=0.2, sx=None):
    mb = bpy.data.metaballs.new('m'); mb.resolution = 0.003; mb.render_resolution = 0.003; mb.threshold = 0.6
    ob = bpy.data.objects.new('m', mb); bpy.context.scene.collection.objects.link(ob)
    e = mb.elements.new(type=kind); e.radius = rad; e.stiffness = 2.0
    if kind == 'ELLIPSOID':
        e.size_x, e.size_y, e.size_z = size
    if kind == 'CAPSULE':
        e.size_x = sx
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    print(kind, size, rad, 'half extents', (max(xs)-min(xs))/2/rad, (max(ys)-min(ys))/2/rad, (max(zs)-min(zs))/2/rad)
    bpy.data.objects.remove(ob)
test('BALL')
test('ELLIPSOID', (1, 0.5, 0.25))
test('ELLIPSOID', (0.6, 1, 0.4))
test('CAPSULE', sx=0.1)
