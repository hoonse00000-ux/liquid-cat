# Bake the full kitchen into lit atlases -> assets/kitchen_bake.blend + game/kitchen.glb
# usage: blender -b assets/kitchen_full.blend -P bake.py -- [size] [samples_floor] [samples_other] [groups,comma]
import bpy, bmesh, os, sys, math, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(HERE, 'bake'); os.makedirs(OUT, exist_ok=True)
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
SIZE = int(argv[0]) if len(argv) > 0 else 2048
S_FLOOR = int(argv[1]) if len(argv) > 1 else 128
S_OTHER = int(argv[2]) if len(argv) > 2 else 64
ONLY = argv[3].split(',') if len(argv) > 3 and argv[3] != 'all' else None
T0 = time.time()
def log(*a):
    print('[bake %6.1fs]' % (time.time() - T0), *a, flush=True)

sc = bpy.context.scene
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'
prefs.get_devices()
for d in prefs.devices:
    d.use = (d.type == 'OPTIX')
sc.render.engine = 'CYCLES'
sc.cycles.device = 'GPU'
sc.cycles.caustics_reflective = False
sc.cycles.caustics_refractive = False
sc.cycles.use_denoising = False
sc.cycles.max_bounces = 8
sc.cycles.diffuse_bounces = 4
sc.cycles.glossy_bounces = 3
sc.cycles.sample_clamp_indirect = 6.0

GROUPS = ['floor', 'walls', 'kitchen', 'furniture', 'props', 'rugs']
GNAME = {'floor': 'Floor', 'walls': 'Walls', 'kitchen': 'Kitchen', 'furniture': 'Furniture', 'props': 'Props', 'rugs': 'Rugs'}

# ---------------------------------------------------------------- 1. clean up
for ob in list(sc.objects):
    if ob.get('bake') == 'jarshell':
        bpy.data.objects.remove(ob, do_unlink=True)

bpy.ops.object.select_all(action='DESELECT')
convs = [ob for ob in sc.objects if ob.type in ('MESH', 'CURVE')]
for ob in convs:
    ob.hide_set(False)
    ob.select_set(True)
bpy.context.view_layer.objects.active = convs[0]
bpy.ops.object.convert(target='MESH')
bpy.ops.object.select_all(action='DESELECT')
log('converted', len(convs))

def members(g):
    if g == 'walls':
        return [o for o in sc.objects if o.type == 'MESH' and o.get('bake') in ('walls', 'foliage')]
    return [o for o in sc.objects if o.type == 'MESH' and o.get('bake') == g]

# drop hidden faces of wall boxes (outside / top / bottom) to save texels
X1, Y1, RH = 2.25, 2.75, 2.6
for ob in members('walls'):
    if not ob.name.startswith('Wall'):
        continue
    me = ob.data
    bm = bmesh.new(); bm.from_mesh(me)
    mw = ob.matrix_world
    kill = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        n = (mw.to_3x3() @ f.normal).normalized()
        if abs(c.y) > Y1 + 0.02 or abs(c.x) > X1 + 0.02:
            if not (abs(c.y) > Y1 + 0.1 or abs(c.x) > X1 + 0.1):
                continue  # reveal faces inside the wall thickness are kept
            kill.append(f)
        elif (n.z > 0.9 and c.z > RH - 0.01) or (n.z < -0.9 and c.z < 0.01):
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.to_mesh(me); bm.free()

ntri = 0
for ob in sc.objects:
    if ob.type == 'MESH':
        ntri += sum(len(p.vertices) - 2 for p in ob.data.polygons)
log('triangles after convert', ntri)

# ---------------------------------------------------------------- 1b. object coords -> attribute, join per group
for ob in sc.objects:
    if ob.type == 'MESH':
        me = ob.data
        if 'objco' in me.attributes:
            me.attributes.remove(me.attributes['objco'])
        a = me.attributes.new('objco', 'FLOAT_VECTOR', 'POINT')
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', co)
        a.data.foreach_set('vector', co)
for m in bpy.data.materials:
    if not m.use_nodes:
        continue
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type == 'TEX_COORD' and n.outputs['Object'].is_linked:
            at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_type = 'GEOMETRY'; at.attribute_name = 'objco'
            for l in list(n.outputs['Object'].links):
                nt.links.new(at.outputs['Vector'], l.to_socket)
for g in GROUPS:
    objs = [o for o in members(g) if o.get('bake') != 'foliage']
    if g == 'floor' or len(objs) < 2:
        continue
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    j = bpy.context.view_layer.objects.active
    j.name = GNAME[g]; j.data.name = GNAME[g]
    log('pre-joined', g, len(objs), '->', j.name)
bpy.ops.object.select_all(action='DESELECT')

# ---------------------------------------------------------------- 2. UVs
def make_bake_uv(objs, g):
    for ob in objs:
        me = ob.data
        uv = me.uv_layers.get('BakeUV') or me.uv_layers.new(name='BakeUV')
        me.uv_layers.active = uv
        # keep the original as the render-active map for procedural shaders
        if 'UVMap' in me.uv_layers:
            me.uv_layers['UVMap'].active_render = True
    if g == 'floor':
        ob = objs[0]; me = ob.data
        uvl = me.uv_layers['BakeUV']
        for poly in me.polygons:
            for li in poly.loop_indices:
                co = ob.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                uvl.data[li].uv = (0.002 + 0.996 * (co.x + 2.25) / 4.5, 0.002 + 0.996 * (co.y + 2.75) / 5.5)
        return
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    margin = 0.0035 if g != 'props' else 0.004
    try:
        bpy.ops.uv.smart_project(angle_limit=math.radians(60), margin_method='FRACTION', island_margin=margin,
                                 area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    except TypeError:
        bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=margin)
    if g == 'props':
        # the cat bowl is seen right in front of the camera: give it ~3x texel density
        ob = objs[0]; me = ob.data
        bm = bmesh.from_edit_mesh(me)
        uvl = bm.loops.layers.uv['BakeUV']
        slots = [i for i, s in enumerate(ob.material_slots) if s.material and s.material.name.startswith(('M_BowlCeramic', 'M_CatMagnet'))]
        bslots = [i for i, s in enumerate(ob.material_slots) if s.material and s.material.name.startswith('M_BowlCeramic')]
        # smart_project folds one bowl island onto itself (outer wall over the bottom disc -> the cat face got
        # overwritten). Use the bowl's own lathe unwrap instead: one rectangle, unique by construction.
        luv = bm.loops.layers.uv['UVMap']
        rv, ru = [], []
        a3o = auv = 0.0
        for f in bm.faces:
            if f.material_index in bslots:
                for l in f.loops:
                    l2 = l.link_loop_next
                    du = abs(l[luv].uv.x - l2[luv].uv.x); dv = abs(l[luv].uv.y - l2[luv].uv.y)
                    d3 = (l.vert.co - l2.vert.co).length
                    if du < 1e-6 and dv > 1e-6:
                        rv.append(d3 / dv)
                    elif dv < 1e-6 and du > 1e-6:
                        ru.append(d3 / du)
            elif f.material_index not in slots:
                a3o += f.calc_area()
                uv = [l[uvl].uv for l in f.loops]
                for i in range(1, len(uv) - 1):
                    auv += abs((uv[i] - uv[0]).cross(uv[i + 1] - uv[0])) / 2
        k = math.sqrt(auv / max(a3o, 1e-9))           # smart_project UV units per metre
        su, sv = max(ru) * k, float(np.median(rv)) * k  # outer circumference, profile length
        DENS = 4.0  # bowl + cat magnet texel density relative to the rest (seen right in front of the camera)
        nb = 0
        for f in bm.faces:
            if f.material_index in bslots:
                nb += 1
                for l in f.loops:
                    l[uvl].uv = (l[luv].uv.x * su, l[luv].uv.y * sv)
            elif f.material_index not in slots:
                for l in f.loops:
                    l[uvl].uv = l[uvl].uv / DENS
        bmesh.update_edit_mesh(me)
        log('  bowl faces on lathe UV', nb, 'size m', round(su / k, 3), round(sv / k, 3), '| others shrunk 1/%g' % DENS)
    # headless there is no UV editor selection: without UV sync select pack_islands is CANCELLED (no-op)
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.mesh.select_all(action='SELECT')
    if g == 'props':
        t0 = time.time()
        r = bpy.ops.uv.pack_islands(udim_source='CLOSEST_UDIM', rotate=True, margin_method='FRACTION', margin=margin,
                                    shape_method=os.environ.get('KPACK_SHAPE', 'CONCAVE'))
        log('  pack_islands', r, round(time.time() - t0, 1), 's')
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    # safety: every bake UV must lie inside the 0-1 tile
    allu = []
    for ob in objs:
        a = np.empty(len(ob.data.loops) * 2, np.float32)
        ob.data.uv_layers['BakeUV'].data.foreach_get('uv', a)
        allu.append(a.reshape(-1, 2))
    allu = np.concatenate(allu)
    lo, hi = allu.min(axis=0), allu.max(axis=0)
    log('  BakeUV bounds', g, lo, hi)
    if lo.min() < -1e-4 or hi.max() > 1.0001:
        s = 0.998 / float((hi - lo).max())
        for ob in objs:
            uvd = ob.data.uv_layers['BakeUV'].data
            a = np.empty(len(uvd) * 2, np.float32); uvd.foreach_get('uv', a)
            a = ((a.reshape(-1, 2) - lo) * s + 0.001).ravel()
            uvd.foreach_set('uv', a)
        log('  BakeUV refit into 0-1 tile, scale', s)

# ---------------------------------------------------------------- 3. bake helpers
def set_targets(objs, img):
    mats = set()
    for ob in objs:
        for s in ob.material_slots:
            if s.material:
                mats.add(s.material)
    for m in mats:
        nt = m.node_tree
        n = nt.nodes.get('BAKE_TARGET')
        if n is None:
            n = nt.nodes.new('ShaderNodeTexImage'); n.name = 'BAKE_TARGET'; n.location = (-600, -600)
        n.image = img
        for x in nt.nodes:
            x.select = False
        n.select = True
        nt.nodes.active = n

def new_img(name, size):
    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])
    im = bpy.data.images.new(name, size, size, alpha=False, float_buffer=True)
    im.colorspace_settings.name = 'Linear Rec.709'
    return im

def do_bake(objs, typ, passes, samples, img, clear=True):
    set_targets(objs, img)
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    sc.cycles.samples = samples
    rb = sc.render.bake
    rb.use_pass_direct = 'DIRECT' in passes
    rb.use_pass_indirect = 'INDIRECT' in passes
    rb.use_pass_color = 'COLOR' in passes
    rb.margin = 10
    rb.margin_type = 'EXTEND'
    rb.use_clear = clear
    rb.target = 'IMAGE_TEXTURES'
    t = time.time()
    bpy.ops.object.bake(type=typ, pass_filter=set(passes), use_clear=clear, margin=10, margin_type='EXTEND', target='IMAGE_TEXTURES')
    log('  baked', typ, passes, samples, img.name, '%.1fs' % (time.time() - t))

def img_np(img):
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)

def denoise(img, path_exr):
    sc.use_nodes = True
    nt = sc.node_tree
    nt.nodes.clear()
    ni = nt.nodes.new('CompositorNodeImage'); ni.image = img
    nd = nt.nodes.new('CompositorNodeDenoise')
    try:
        nd.use_hdr = True; nd.prefilter = 'ACCURATE'
    except Exception:
        pass
    no = nt.nodes.new('CompositorNodeComposite')
    nt.links.new(ni.outputs['Image'], nd.inputs['Image'])
    nt.links.new(nd.outputs['Image'], no.inputs['Image'])
    r = sc.render
    keep = (r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath)
    r.engine = 'BLENDER_WORKBENCH'
    r.resolution_x, r.resolution_y = img.size
    r.resolution_percentage = 100
    r.image_settings.file_format = 'OPEN_EXR'
    r.image_settings.color_depth = '32'
    r.image_settings.color_mode = 'RGB'
    r.filepath = path_exr
    hidden = []
    for ob in sc.objects:
        if not ob.hide_render:
            ob.hide_render = True; hidden.append(ob)
    bpy.ops.render.render(write_still=True)
    for ob in hidden:
        ob.hide_render = False
    r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath = keep
    sc.use_nodes = False
    out = bpy.data.images.load(path_exr, check_existing=False)
    return out

def save_display_jpeg(rgb, name, path):
    h, w, _ = rgb.shape
    im = bpy.data.images.new(name, w, h, alpha=False, float_buffer=True)
    im.colorspace_settings.name = 'Linear Rec.709'
    rgba = np.concatenate([rgb, np.ones((h, w, 1), np.float32)], axis=2)
    im.pixels.foreach_set(rgba.ravel())
    s = sc.render.image_settings
    s.file_format = 'JPEG'; s.quality = 90; s.color_mode = 'RGB'
    im.save_render(path, scene=sc)
    bpy.data.images.remove(im)

# ---------------------------------------------------------------- 4. bake each group
results = {}
for g in GROUPS:
    if ONLY and g not in ONLY:
        continue
    objs = members(g)
    if not objs:
        continue
    log('group', g, len(objs), 'objects')
    make_bake_uv(objs, g)
    bake_objs = [o for o in objs if o.get('bake') != 'foliage']
    emit_objs = [o for o in objs if o.get('bake') == 'foliage']
    smp = S_FLOOR if g == 'floor' else S_OTHER
    irr = new_img('Irr_' + g, SIZE)
    do_bake(bake_objs, 'DIFFUSE', {'DIRECT', 'INDIRECT'}, smp, irr)
    alb = new_img('Alb_' + g, SIZE)
    do_bake(bake_objs, 'DIFFUSE', {'COLOR'}, 4, alb)
    emit = None
    if emit_objs:
        emit = new_img('Emit_' + g, SIZE)
        do_bake(emit_objs, 'EMIT', set(), 4, emit)
    dn = denoise(irr, os.path.join(OUT, 'irr_%s_dn.exr' % g))
    a_irr = img_np(dn)[..., :3]
    a_alb = img_np(alb)[..., :3]
    rgb = a_irr * a_alb
    if emit is not None:
        e = img_np(emit)[..., :3]
        rgb = rgb + e
    jpg = os.path.join(OUT, 'K_%s.jpg' % GNAME[g])
    save_display_jpeg(rgb.astype(np.float32), 'tmp_' + g, jpg)
    results[g] = jpg
    log('  wrote', jpg)
    bpy.data.images.remove(dn)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'bake_progress.blend'), compress=False)

log('bakes done', results)

if ONLY == ['props']:
    ob = bpy.data.objects['Props']
    me = ob.data
    for nm in [u.name for u in me.uv_layers if u.name != 'BakeUV']:
        me.uv_layers.remove(me.uv_layers[nm])
    me.uv_layers['BakeUV'].name = 'UVMap'
    if 'objco' in me.attributes:
        me.attributes.remove(me.attributes['objco'])
    me.materials.clear()
    for k in list(ob.keys()):
        del ob[k]
    bpy.data.libraries.write(os.path.join(HERE, 'props_new.blend'), {ob}, fake_user=True)
    log('wrote props_new.blend')

# ---------------------------------------------------------------- 5. join + game materials
def game_mat(name, jpg):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    tex = nt.nodes.new('ShaderNodeTexImage')
    im = bpy.data.images.load(jpg, check_existing=True)
    im.colorspace_settings.name = 'sRGB'
    tex.image = im
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    p.inputs['Roughness'].default_value = 1.0
    p.inputs['Metallic'].default_value = 0.0
    try:
        p.inputs['Specular IOR Level'].default_value = 0.0
    except Exception:
        pass
    o = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(tex.outputs['Color'], p.inputs['Base Color'])
    nt.links.new(p.outputs[0], o.inputs['Surface'])
    return m

if not ONLY:
    for g in GROUPS:
        objs = members(g)
        jpg = os.path.join(OUT, 'K_%s.jpg' % GNAME[g])
        if not objs or not os.path.exists(jpg):
            continue
        bpy.ops.object.select_all(action='DESELECT')
        for ob in objs:
            ob.select_set(True)
        main = objs[0]
        for o in objs:
            if o.name == GNAME[g]:
                main = o
        bpy.context.view_layer.objects.active = main
        if len(objs) > 1:
            bpy.ops.object.join()
        ob = bpy.context.view_layer.objects.active
        ob.name = GNAME[g]
        ob.data.name = GNAME[g]
        me = ob.data
        for nm in [u.name for u in me.uv_layers if u.name != 'BakeUV']:
            me.uv_layers.remove(me.uv_layers[nm])
        me.uv_layers['BakeUV'].name = 'UVMap'
        if 'objco' in me.attributes:
            me.attributes.remove(me.attributes['objco'])
        me.materials.clear()
        me.materials.append(game_mat('K_' + GNAME[g], jpg))
        for k in list(ob.keys()):
            del ob[k]
        log('joined', ob.name, len(me.polygons), 'faces')

    # glass objects: simple transparent placeholder material (the game replaces it)
    gm = bpy.data.materials.new('GlassPlaceholder')
    gm.use_nodes = True
    p = gm.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = (0.9, 0.95, 1.0, 1.0)
    p.inputs['Alpha'].default_value = 0.25
    p.inputs['Roughness'].default_value = 0.05
    try:
        gm.surface_render_method = 'BLENDED'
    except Exception:
        pass
    for ob in sc.objects:
        if ob.type == 'MESH' and ob.name.startswith('Glass'):
            ob.data.materials.clear(); ob.data.materials.append(gm)
            for nm in [u.name for u in ob.data.uv_layers][1:]:
                ob.data.uv_layers.remove(ob.data.uv_layers[nm])
            for k in list(ob.keys()):
                del ob[k]

    # remove anything else that is not exported
    keep = set(GNAME.values()) | {o.name for o in sc.objects if o.name.startswith('Glass')}
    for ob in list(sc.objects):
        if ob.type == 'MESH' and ob.name not in keep:
            log('removing stray mesh', ob.name)
            bpy.data.objects.remove(ob, do_unlink=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True)

    ntri = 0
    for ob in sc.objects:
        if ob.type == 'MESH':
            ob.data.calc_loop_triangles()
            ntri += len(ob.data.loop_triangles)
    log('final triangles', ntri)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, 'assets', 'kitchen_bake.blend'), compress=True)

    # export
    bpy.ops.object.select_all(action='DESELECT')
    for ob in sc.objects:
        if ob.type == 'MESH':
            ob.select_set(True)
    props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    kw = dict(filepath=os.path.join(ROOT, 'game', 'kitchen.glb'), export_format='GLB', use_selection=True,
              export_apply=True, export_cameras=False, export_lights=False, export_texcoords=True, export_normals=True,
              export_materials='EXPORT', export_yup=True)
    opt = dict(export_image_format='JPEG', export_draco_mesh_compression_enable=False, export_jpeg_quality=88,
               export_image_quality=88, export_extras=False, export_animations=False, export_tangents=False,
               export_vertex_color='NONE', export_all_vertex_colors=False)
    for k, v in opt.items():
        if k in props:
            kw[k] = v
    bpy.ops.export_scene.gltf(**kw)
    log('exported', kw['filepath'], os.path.getsize(kw['filepath']) / 1e6, 'MB')
log('ALL DONE')
