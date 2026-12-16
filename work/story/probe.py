import bpy
sc=bpy.context.scene; sc.use_nodes=True; nt=sc.node_tree
for t in ('CompositorNodeGlare','CompositorNodeBlur','CompositorNodeEllipseMask','CompositorNodeLensdist','CompositorNodeColorBalance','CompositorNodeHueSat'):
    n=nt.nodes.new(t)
    print('NODE',t,'IN',[i.name for i in n.inputs],'PROPS',[p.identifier for p in n.bl_rna.properties if p.identifier not in bpy.types.CompositorNode.bl_rna.properties])
    if t=='CompositorNodeGlare': print('GLARE TYPES',[e.identifier for e in n.bl_rna.properties['glare_type'].enum_items])
