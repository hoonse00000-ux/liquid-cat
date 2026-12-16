import json,struct,sys
for fn in sys.argv[1:]:
    b=open(fn,'rb').read()
    l=struct.unpack('<I',b[12:16])[0]
    j=json.loads(b[20:20+l])
    print('=====',fn)
    print('nodes:')
    for i,n in enumerate(j['nodes']):
        d={k:n[k] for k in n if k in('mesh','skin','translation','rotation','scale','children')}
        if 'children' in d and len(d['children'])>6: d['children']=str(len(d['children']))+' children'
        print(' ',i,n.get('name'),d)
    print('meshes:')
    for m in j['meshes']:
        prims=[]
        for p in m['primitives']:
            acc=j['accessors'][p['indices']] if 'indices' in p else None
            prims.append((j['materials'][p['material']]['name'] if 'material' in p else None, acc['count']//3 if acc else None, list(p['attributes'].keys())))
        print(' ',m['name'],prims)
    print('materials:')
    for m in j['materials']:
        print(' ',json.dumps(m)[:300])
    print('images:',[ (im.get('name'),im.get('mimeType')) for im in j.get('images',[])])
    for a in j.get('animations',[]):
        mx=0
        for s in a['samplers']:
            acc=j['accessors'][s['input']]
            mx=max(mx,acc['max'][0])
        print(' anim',a['name'],round(mx,3),len(a['channels']))
    print('skins:',[(s.get('name'),len(s['joints'])) for s in j.get('skins',[])])
    print('extensionsUsed',j.get('extensionsUsed'))
