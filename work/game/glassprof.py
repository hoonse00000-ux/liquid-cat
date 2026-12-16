import json,struct,sys,math
fn=sys.argv[1]
b=open(fn,'rb').read()
l=struct.unpack('<I',b[12:16])[0]
j=json.loads(b[20:20+l])
bin0=20+l+8
def acc_data(ai):
    a=j['accessors'][ai]; bv=j['bufferViews'][a['bufferView']]
    off=bin0+bv.get('byteOffset',0)+a.get('byteOffset',0)
    n=a['count']; stride=bv.get('byteStride',12)
    return [struct.unpack_from('<3f',b,off+i*stride) for i in range(n)]
for mi,m in enumerate(j['meshes']):
    a=j['accessors'][m['primitives'][0]['attributes']['POSITION']]
    print(m['name'],'min',[round(x,4) for x in a['min']],'max',[round(x,4) for x in a['max']])
# glass profile
gi=[i for i,m in enumerate(j['meshes']) if m['name']=='GlassCup'][0]
pts=acc_data(j['meshes'][gi]['primitives'][0]['attributes']['POSITION'])
ys=sorted(set(round(p[1],4) for p in pts))
for y in ys:
    rs=[math.hypot(p[0],p[2]) for p in pts if abs(p[1]-y)<1e-4]
    print('y',y,'r',round(min(rs),4),round(max(rs),4),len(rs))
