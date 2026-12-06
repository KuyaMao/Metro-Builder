# Renders impostor views of a Poly Haven geometry-nodes tree: 8 azimuths x 2 elevations, RGBA, centred on the tree. IMP_BARE=1 renders the bare (leafless) version for winter. Usage: python3 render_impostor_gn.py -- <blend> <outdir> <object> <res> <samples>
import bpy, sys, math, os, mathutils
a=sys.argv[sys.argv.index('--')+1:]
blend,out,obj_name,res,samples=a[0],a[1],a[2],int(a[3]),int(a[4]);only=a[5] if len(a)>5 else None
bpy.ops.wm.open_mainfile(filepath=blend)

# IMP_BARE=1: leaves become fully transparent, so the same views show the bare tree (used for winter)
if os.environ.get('IMP_BARE')=='1':
    for m in bpy.data.materials:
        if m.name.endswith('_leaves'):
            m.use_nodes=True;nt=m.node_tree;nt.nodes.clear();o=nt.nodes.new('ShaderNodeOutputMaterial');t=nt.nodes.new('ShaderNodeBsdfTransparent');nt.links.new(t.outputs[0],o.inputs[0])
    bpy.context.scene.cycles.transparent_max_bounces=256;bpy.context.scene.cycles.max_bounces=max(bpy.context.scene.cycles.max_bounces,256)   # dense crowns: many see-through layers, else they render black
sc=bpy.context.scene
for o in list(sc.objects):
    if o.name!=obj_name:o.hide_render=True
tree=sc.objects[obj_name];tree.hide_render=False
dg=bpy.context.evaluated_depsgraph_get();ev=tree.evaluated_get(dg)
# bounds of the evaluated geometry (with geometry-node instances)
mn=mathutils.Vector((1e9,)*3);mx=mathutils.Vector((-1e9,)*3)
import numpy as np
for inst in dg.object_instances:
    own=(inst.is_instance and inst.parent and inst.parent.original==tree) or (not inst.is_instance and inst.object.original==tree)
    if own and inst.object.type in('MESH','CURVE','POINTCLOUD','VOLUME') or (own and inst.object.type=='EMPTY'):
        if inst.object.type=='MESH' and len(inst.object.data.vertices)>0 and len(inst.object.data.vertices)<400000:
            co=np.empty(len(inst.object.data.vertices)*3,dtype=np.float32);inst.object.data.vertices.foreach_get('co',co);co=co.reshape(-1,3)
            M=np.array(inst.matrix_world);w=co@M[:3,:3].T+M[:3,3];mn=mathutils.Vector(np.minimum(mn,w.min(0)));mx=mathutils.Vector(np.maximum(mx,w.max(0)));continue
        for c in inst.object.bound_box:
            v=inst.matrix_world@mathutils.Vector(c);mn=mathutils.Vector(map(min,mn,v));mx=mathutils.Vector(map(max,mx,v))
cx,cy=(mn.x+mx.x)/2,(mn.y+mx.y)/2
# footprint centre = trunk base: use the lowest 5% of geometry centre if possible
rad=max(mx.x-cx,cx-mn.x,mx.y-cy,cy-mn.y)*1.0;H=mx.z-min(0,mn.z);size=max(2*rad,H)*1.04
ctr=mathutils.Vector((cx,cy,mn.z+H/2))
print('IMP',obj_name,'height',round(H,3),'frame',round(size,3),'base',round(mn.z,3),'centre',round(cx,2),round(cy,2),flush=True)
sc.render.engine='CYCLES';sc.cycles.device='CPU';sc.cycles.samples=samples;sc.cycles.use_denoising=True
sc.render.resolution_percentage=100;sc.render.film_transparent=True;sc.render.resolution_x=sc.render.resolution_y=res;sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGBA'
sc.view_settings.view_transform='Standard'
w=bpy.data.worlds.new('w');sc.world=w;w.use_nodes=True;w.node_tree.nodes['Background'].inputs[0].default_value=(0.75,0.8,0.9,1);w.node_tree.nodes['Background'].inputs[1].default_value=1.0
sun=bpy.data.objects.new('sun',bpy.data.lights.new('sun','SUN'));sun.data.energy=2.2;sun.data.angle=math.radians(25);sc.collection.objects.link(sun)
sun.rotation_euler=(math.radians(25),0,math.radians(30))
cam=bpy.data.objects.new('cam',bpy.data.cameras.new('cam'));sc.collection.objects.link(cam);sc.camera=cam
cam.data.type='ORTHO';cam.data.ortho_scale=size;cam.data.clip_end=size*10
for ei,el in enumerate((20,55)):
    for ai in range(8):
        if only and f'{ei}_{ai}'!=only:continue
        az=ai*2*math.pi/8
        d=mathutils.Vector((math.cos(math.radians(el))*math.sin(az),-math.cos(math.radians(el))*math.cos(az),math.sin(math.radians(el))))
        cam.location=ctr+d*size*3;cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
        sc.render.filepath=os.path.join(out,f'v{ei}_{ai}.png');bpy.ops.render.render(write_still=True);print('done',ei,ai,flush=True)
