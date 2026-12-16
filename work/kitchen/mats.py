# Procedural materials for the kitchen
import bpy, math
from lib import NB, hexc, simple_mat

def mat_floor():
    m = bpy.data.materials.new('M_FloorWood')
    b = NB(m)
    tc = b.n('ShaderNodeTexCoord')
    sep = b.n('ShaderNodeSeparateXYZ'); b.link(tc.outputs['Object'], sep.inputs[0])
    X, Y = sep.outputs[0], sep.outputs[1]
    W, L = 0.17, 1.30
    rowf = b.math('DIVIDE', Y, W)
    row = b.math('FLOOR', rowf)
    wn1 = b.n('ShaderNodeTexWhiteNoise', noise_dimensions='1D')
    b.link(row, b.inp(wn1, 'W'))
    off = b.math('MULTIPLY', b.out(wn1, 'Value'), L)
    xs = b.math('ADD', X, off)
    colf = b.math('DIVIDE', xs, L)
    coli = b.math('FLOOR', colf)
    u = b.math('FRACT', colf)
    v = b.math('FRACT', rowf)
    comb = b.n('ShaderNodeCombineXYZ'); b.link(row, comb.inputs[0]); b.link(coli, comb.inputs[1])
    wn2 = b.n('ShaderNodeTexWhiteNoise', noise_dimensions='3D'); b.link(comb.outputs[0], b.inp(wn2, 'Vector'))
    pid = b.out(wn2, 'Value')
    # seam distance (m)
    du = b.math('MULTIPLY', b.math('MINIMUM', u, b.math('SUBTRACT', 1.0, u)), L)
    dv = b.math('MULTIPLY', b.math('MINIMUM', v, b.math('SUBTRACT', 1.0, v)), W)
    d = b.math('MINIMUM', du, dv)
    mr = b.n('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP')
    b.link(d, mr.inputs['Value']); mr.inputs['From Min'].default_value = 0.0005; mr.inputs['From Max'].default_value = 0.0022
    mr.inputs['To Min'].default_value = 1.0; mr.inputs['To Max'].default_value = 0.0
    seam = mr.outputs['Result']
    # grain coords
    gy = b.math('ADD', Y, b.math('MULTIPLY', pid, 3.7))
    gz = b.math('MULTIPLY', pid, 11.0)
    gc = b.n('ShaderNodeCombineXYZ'); b.link(xs, gc.inputs[0]); b.link(gy, gc.inputs[1]); b.link(gz, gc.inputs[2])
    wave = b.n('ShaderNodeTexWave', wave_type='BANDS', bands_direction='Y')
    b.link(gc.outputs[0], wave.inputs['Vector'])
    b.set(wave, 'Scale', 9.0); b.set(wave, 'Distortion', 2.5); b.set(wave, 'Detail', 2.0); b.set(wave, 'Detail Scale', 1.5)
    # low freq stretched noise along planks
    mp = b.n('ShaderNodeMapping'); b.link(gc.outputs[0], mp.inputs['Vector']); mp.inputs['Scale'].default_value = (0.6, 6.0, 1.0)
    nz = b.n('ShaderNodeTexNoise'); b.link(mp.outputs[0], nz.inputs['Vector']); b.set(nz, 'Scale', 4.0); b.set(nz, 'Detail', 4.0)
    tone = b.mix(pid, hexc('#cf8a42'), hexc('#b56f31'))
    tone2 = b.mix(b.math('MULTIPLY', b.out(nz, 'Fac'), 0.7), tone, hexc('#dc9c52'))
    gr = b.math('POWER', b.out(wave, 'Fac'), 2.2)
    grain = b.mix(b.math('MULTIPLY', gr, 0.30), tone2, hexc('#a5642e'))
    col = b.mix(b.math('MULTIPLY', seam, 0.9), grain, hexc('#4a2a14'))
    rough = b.math('ADD', 0.14, b.math('MULTIPLY', b.out(nz, 'Fac'), 0.12))
    rough = b.math('ADD', rough, b.math('MULTIPLY', seam, 0.5))
    bump = b.n('ShaderNodeBump'); b.set(bump, 'Strength', 0.45); b.set(bump, 'Distance', 0.0012)
    b.link(b.math('SUBTRACT', 1.0, seam), bump.inputs['Height'])
    p = b.principled(color=col, rough=rough, coat=0.65, coat_rough=0.03, spec=0.5, normal=bump.outputs['Normal'])
    b.output(p.outputs[0])
    m.diffuse_color = hexc('#d0904f')
    return m

def mat_tiles(name='M_Tile', size=0.15, c1='#f4efe8', c2='#ece5dc', grout='#d8d0c6'):
    m = bpy.data.materials.new(name)
    b = NB(m)
    uv = b.n('ShaderNodeUVMap', uv_map='UVMap')
    br = b.n('ShaderNodeTexBrick', offset=0.0, offset_frequency=1, squash=1.0, squash_frequency=1)
    b.link(uv.outputs[0], br.inputs['Vector'])
    b.set(br, 'Scale', 1.0); b.set(br, 'Mortar Size', 0.0035); b.set(br, 'Mortar Smooth', 0.7)
    b.set(br, 'Bias', 0.0); b.set(br, 'Brick Width', size); b.set(br, 'Row Height', size)
    b.set(br, 'Color1', hexc(c1)); b.set(br, 'Color2', hexc(c2)); b.set(br, 'Mortar', hexc(grout))
    fac = b.out(br, 'Fac')
    rough = b.math('ADD', 0.16, b.math('MULTIPLY', fac, 0.5))
    bump = b.n('ShaderNodeBump'); bump.invert = True
    b.set(bump, 'Strength', 0.35); b.set(bump, 'Distance', 0.002)
    b.link(fac, bump.inputs['Height'])
    p = b.principled(color=b.out(br, 'Color'), rough=rough, spec=0.5, normal=bump.outputs['Normal'])
    b.output(p.outputs[0])
    m.diffuse_color = hexc(c1)
    return m

def mat_gingham(name, s, red='#cf4a4a', white='#f6eee6', axes='XY', rough=0.85, sheen=0.6, fuzz=True):
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.n('ShaderNodeTexCoord')
    sep = b.n('ShaderNodeSeparateXYZ'); b.link(tc.outputs['Object'], sep.inputs[0])
    A = sep.outputs['XYZ'.index(axes[0])]
    B = sep.outputs['XYZ'.index(axes[1])]
    k = 2 * math.pi / s
    def stripe(c):
        sn = b.math('SINE', b.math('MULTIPLY', c, k))
        return b.math('ADD', b.math('MULTIPLY', sn, 3.0), 0.5, clamp=True)
    f = b.math('MULTIPLY', b.math('ADD', stripe(A), stripe(B)), 0.5)
    col = b.mix(f, hexc(white), hexc(red))
    if fuzz:
        nz = b.n('ShaderNodeTexNoise'); b.link(tc.outputs['Object'], nz.inputs['Vector'])
        b.set(nz, 'Scale', 260.0); b.set(nz, 'Detail', 2.0)
        col = b.mix(b.math('MULTIPLY', b.out(nz, 'Fac'), 0.25), col, hexc('#7a3030'), blend='MULTIPLY')
        bump = b.n('ShaderNodeBump'); b.set(bump, 'Strength', 0.25); b.set(bump, 'Distance', 0.001)
        b.link(b.out(nz, 'Fac'), bump.inputs['Height'])
        p = b.principled(color=col, rough=rough, sheen=sheen, normal=bump.outputs['Normal'])
    else:
        p = b.principled(color=col, rough=rough, sheen=sheen)
    b.output(p.outputs[0])
    m.diffuse_color = hexc(red)
    return m

def mat_wood(name, light='#d9a066', dark='#b07640', axis='Z', scale=22.0, rough=0.38, coat=0.25):
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.n('ShaderNodeTexCoord')
    wv = b.n('ShaderNodeTexWave', wave_type='RINGS', rings_direction=axis)
    b.link(tc.outputs['Object'], wv.inputs['Vector'])
    b.set(wv, 'Scale', scale); b.set(wv, 'Distortion', 2.0); b.set(wv, 'Detail', 2.0); b.set(wv, 'Detail Scale', 1.5)
    nz = b.n('ShaderNodeTexNoise'); b.link(tc.outputs['Object'], nz.inputs['Vector'])
    b.set(nz, 'Scale', 3.0); b.set(nz, 'Detail', 3.0)
    g = b.math('POWER', b.out(wv, 'Fac'), 2.0)
    col = b.mix(b.math('MULTIPLY', g, 0.35), hexc(light), hexc(dark))
    col = b.mix(b.math('MULTIPLY', b.out(nz, 'Fac'), 0.35), col, hexc('#e6b47a'))
    bump = b.n('ShaderNodeBump'); b.set(bump, 'Strength', 0.08); b.set(bump, 'Distance', 0.001)
    b.link(g, bump.inputs['Height'])
    p = b.principled(color=col, rough=rough, coat=coat, coat_rough=0.12, normal=bump.outputs['Normal'])
    b.output(p.outputs[0])
    m.diffuse_color = hexc(light)
    return m

def mat_ceramic_decal(name, img):
    m = bpy.data.materials.new(name)
    b = NB(m)
    uv = b.n('ShaderNodeUVMap', uv_map='DecalUV')
    it = b.n('ShaderNodeTexImage'); it.image = img; it.extension = 'CLIP'; it.interpolation = 'Cubic'
    b.link(uv.outputs[0], it.inputs['Vector'])
    col = b.mix(b.out(it, 'Alpha'), hexc('#f5f2ee'), b.out(it, 'Color'))
    p = b.principled(color=col, rough=0.12, coat=0.4, coat_rough=0.05, spec=0.5)
    b.output(p.outputs[0])
    m.diffuse_color = hexc('#f5f2ee')
    return m

def mat_glass(name='M_Glass', ior=1.5, rough=0.0, tint='#ffffff'):
    m = bpy.data.materials.new(name)
    b = NB(m)
    p = b.principled(color=hexc(tint), rough=rough, trans=1.0, ior=ior, spec=0.5)
    b.output(p.outputs[0])
    m.diffuse_color = (0.9, 0.95, 1.0, 0.3)
    return m

def mat_window_glass(name='M_WindowGlass'):
    m = bpy.data.materials.new(name)
    b = NB(m)
    tr = b.n('ShaderNodeBsdfTransparent')
    gl = b.n('ShaderNodeBsdfGlossy'); b.set(gl, 'Roughness', 0.02)
    mx = b.n('ShaderNodeMixShader'); mx.inputs[0].default_value = 0.08
    b.link(tr.outputs[0], mx.inputs[1]); b.link(gl.outputs[0], mx.inputs[2])
    b.output(mx.outputs[0])
    m.blend_method = 'BLEND' if hasattr(m, 'blend_method') else None
    return m

def mat_leaf(name, c1='#3f7a26', c2='#a9c94a', scale=9.0, trans=0.35):
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.n('ShaderNodeTexCoord')
    nz = b.n('ShaderNodeTexNoise'); b.link(tc.outputs['Object'], nz.inputs['Vector'])
    b.set(nz, 'Scale', scale); b.set(nz, 'Detail', 5.0); b.set(nz, 'Distortion', 2.0)
    mr = b.n('ShaderNodeMapRange'); b.link(b.out(nz, 'Fac'), mr.inputs['Value'])
    mr.inputs['From Min'].default_value = 0.45; mr.inputs['From Max'].default_value = 0.7
    col = b.mix(mr.outputs['Result'], hexc(c1), hexc(c2))
    p = b.principled(color=col, rough=0.4, spec=0.45, coat=0.2, coat_rough=0.2)
    tl = b.n('ShaderNodeBsdfTranslucent'); b.link(col, tl.inputs['Color'])
    mx = b.n('ShaderNodeMixShader'); mx.inputs[0].default_value = trans
    b.link(p.outputs[0], mx.inputs[1]); b.link(tl.outputs[0], mx.inputs[2])
    b.output(mx.outputs[0])
    m.diffuse_color = hexc(c1)
    return m

def mat_foliage(name='M_Foliage', strength=4.0):
    """Sunlit garden seen through the window: emissive procedural leaves."""
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.n('ShaderNodeTexCoord')
    vo = b.n('ShaderNodeTexVoronoi', feature='F1', distance='EUCLIDEAN')
    b.link(tc.outputs['Object'], vo.inputs['Vector']); b.set(vo, 'Scale', 9.0); b.set(vo, 'Randomness', 1.0)
    vo2 = b.n('ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE')
    b.link(tc.outputs['Object'], vo2.inputs['Vector']); b.set(vo2, 'Scale', 9.0)
    nz = b.n('ShaderNodeTexNoise'); b.link(tc.outputs['Object'], nz.inputs['Vector'])
    b.set(nz, 'Scale', 1.6); b.set(nz, 'Detail', 6.0)
    edge = b.n('ShaderNodeMapRange'); b.link(b.out(vo2, 'Distance'), edge.inputs['Value'])
    edge.inputs['From Min'].default_value = 0.0; edge.inputs['From Max'].default_value = 0.12
    leafcol = b.mix(b.out(vo, 'Color', 'RGBA'), hexc('#7aa83a'), hexc('#e2e878'))
    leafcol = b.mix(b.math('MULTIPLY', b.math('SUBTRACT', 1.0, edge.outputs['Result']), 0.6), leafcol, hexc('#4d7a28'))
    gaps = b.n('ShaderNodeMapRange'); b.link(b.out(nz, 'Fac'), gaps.inputs['Value'])
    gaps.inputs['From Min'].default_value = 0.50; gaps.inputs['From Max'].default_value = 0.60
    col = b.mix(gaps.outputs['Result'], leafcol, hexc('#fff0b8'))
    em = b.n('ShaderNodeEmission'); b.link(col, em.inputs['Color']); b.set(em, 'Strength', strength)
    b.output(em.outputs[0])
    m.diffuse_color = hexc('#7fae3a')
    return m

def mat_paint(name, hexcol, rough=0.45, coat=0.0):
    return simple_mat(name, hexc(hexcol), rough=rough, coat=coat)

def mat_puddle(name='M_Puddle', gloss=0.22):
    m = bpy.data.materials.new(name)
    b = NB(m)
    tr = b.n('ShaderNodeBsdfTransparent'); b.set(tr, 'Color', (0.97, 0.96, 0.94, 1.0))
    gl = b.n('ShaderNodeBsdfGlossy'); b.set(gl, 'Roughness', 0.01)
    mx = b.n('ShaderNodeMixShader'); mx.inputs[0].default_value = gloss
    b.link(tr.outputs[0], mx.inputs[1]); b.link(gl.outputs[0], mx.inputs[2])
    b.output(mx.outputs[0])
    m.diffuse_color = (0.8, 0.85, 0.9, 0.3)
    return m