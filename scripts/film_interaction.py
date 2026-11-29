"""Opt-in dialogue staging and landmark truth; no motion-track edits."""
import math,copy
def norm(v):
    n=math.hypot(*v);return tuple(x/n for x in v)
def rotate(v,d):
    a=math.radians(d);return (v[0]*math.cos(a)-v[1]*math.sin(a),v[0]*math.sin(a)+v[1]*math.cos(a))
def yaw(v):return math.degrees(math.atan2(v[0],-v[1]))
def stage_pair(task,trial):
    t=copy.deepcopy(task);s=t["stage"];b=s["behaviour"];p=b["composition"];i=p["ordinal"]
    h=b["principal"];l=next(k for k,a in b["actors"].items() if a["state"]=="LISTENING")
    # A declared location and pair axis, independent of the camera angle.
    # Adjacent shots in the same interview keep the same physical marks.
    mode=p["interaction_mode"];rad=rotate((0,-1),p["rim_azimuth_deg"]+[0,-8,8,0][trial]);axis=(-rad[1],rad[0])
    rr=[1.39,1.49,1.34,1.60][trial]
    sep=([1.50,1.72,1.86,1.35] if mode.endswith("single") else [.86,1.00,.76,1.13] if mode.startswith("ots") else [.78,.88,.68,.98])[trial]
    mid=tuple(v*rr for v in rad)
    hp=[mid[j]-axis[j]*sep/2 for j in range(2)]+[0]
    lp=[mid[j]+axis[j]*sep/2 for j in range(2)]+[0]
    # Modest theatrical open-out (15 degrees or less), never camera-facing address.
    open_deg=[16,18,17,18][trial]
    hv=norm(tuple(axis[j]*math.cos(math.radians(open_deg))+rad[j]*math.sin(math.radians(open_deg)) for j in range(2)))
    lv=norm(tuple(-axis[j]*math.cos(math.radians(open_deg))+rad[j]*math.sin(math.radians(open_deg)) for j in range(2)))
    sc=s["declared_scene"];sc["standing"][h].update(position=hp,yaw_deg=yaw(hv))
    if l in sc["standing"]:sc["standing"][l].update(position=lp,yaw_deg=yaw(lv))
    else:sc.setdefault("seat_marks",{})[l]={"xyz":lp,"yaw_deg":yaw(lv)}
    offset={"profile":0,"open_two":-13,"wide":0,"ots_listener":32,"ots_speaker":-32,"speaker_single":62,"listener_single":-62}[mode]
    ca=norm(tuple(rad[j]*math.cos(math.radians(offset))+axis[j]*math.sin(math.radians(offset)) for j in range(2)))
    p.update(trial=trial,interaction_axis=list(axis),camera_axis=[*ca,0],camera_offset_deg=offset,marks={h:hp,l:lp},root_yaws={h:yaw(hv),l:yaw(lv)},pair=[h,l],rim_center=[0,0,0],rim_radius=1.08)
    p.pop("locked_camera",None)
    return t

def build_landmark(policy):
    """A real hollow stone shaft, separate cap ring, inner lining and recessed water.
    Hide the prior native fountain ONLY in this opted-in scene; retain source objects."""
    import bpy
    from mathutils import Vector
    from render_demo import material,cube,empty
    native=bpy.data.objects[policy["source_landmark"]]
    for ob in native.children_recursive:
        if ob.type=="MESH":ob.hide_render=True;ob.hide_set(True)
    root=empty(policy["landmark_object"],(0,0,0));root.parent=bpy.data.objects[policy["scenery_root"]]
    stone=[material("well masonry "+str(i),c) for i,c in enumerate(((.40,.32,.23),(.52,.43,.31),(.62,.52,.38),(.46,.39,.30)))]
    cap=material("well pale coping",(.72,.62,.45));inside=material("well inner stone",(.21,.17,.12));water=material("well recessed water",(.07,.19,.20));wood=material("well spindle oak",(.35,.17,.065))
    def ring(name,ro,ri,z0,z1,mats,segments=48):
        vs=[];fs=[]
        for z,r in ((z0,ro),(z0,ri),(z1,ro),(z1,ri)):
            vs.extend((r*math.cos(math.tau*k/segments),r*math.sin(math.tau*k/segments),z) for k in range(segments))
        for k in range(segments):
            j=(k+1)%segments;n=segments
            fs.extend(((k,j,2*n+j,2*n+k),(n+j,n+k,3*n+k,3*n+j),(2*n+k,2*n+j,3*n+j,3*n+k),(j,k,n+k,n+j)))
        me=bpy.data.meshes.new(name);me.from_pydata(vs,[],fs);me.update();ob=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(ob);ob.parent=root
        for m in mats:me.materials.append(m)
        for i,f in enumerate(me.polygons):f.material_index=(i//4+i%4)%len(mats)
        return ob
    for i in range(4):ring("R12 well shaft course "+str(i),1.0,.75,.035+i*.205,.22+i*.205,stone)
    ring("R12 well opening inner lining",.751,.71,.20,.90,[inside])
    ring("R12 well rim coping",1.08,.70,.86,1.02,[cap])
    bpy.ops.mesh.primitive_cylinder_add(vertices=64,radius=.71,depth=.035,location=(0,0,.31));ob=bpy.context.object;ob.name="R12 well opening recessed water";ob.parent=root;ob.data.materials.append(water)
    # Two short masonry piers and timber spindle visually identify a draw well.
    for x in (-.88,.88):cube("R12 well structure upright",(x,0,1.26),(.17,.19,.49),wood,root,bevel=.025)
    cube("R12 well structure spindle",(0,0,1.49),(1.92,.13,.13),wood,root,bevel=.02)
    bpy.context.view_layer.update()
    return root

def face_normal(actor):
    from film_direction import face_points,center
    p=face_points(actor);return center(p),(p[1]-p[0]).cross(p[3]-p[0]).normalized()

def head_points(actor):
    from mathutils import Vector
    from r6_character import mesh_points
    # Use evaluated skinned head plus rigid hair/headwear/glasses bound to head.
    objs=[actor.head]+[o for o in actor.accessories if o.parent_type=="BONE" and o.parent_bone==actor.bones["head"].name]
    pts=[]
    for ob in objs:
        if ob.hide_render:continue
        if ob==actor.head:pts.extend(mesh_points(ob))
        else:pts.extend(ob.matrix_world@Vector(v) for v in ob.bound_box)
    return pts

def head_bounds(scene,cam,actors,policy):
    from library_camera import project
    out={}
    for k in policy["pair"]:
        b=project(scene,cam,head_points(actors[k]))
        out[k]={"bounds":list(b),"safe":bool(b[4]>0 and .025<=b[0]<=b[1]<=.975 and .025<=b[2]<=b[3]<=.975)}
    return out

def axis_measure(actors,cam,policy):
    from mathutils import Vector
    h,l=policy["pair"];out={}
    for k,other in ((h,l),(l,h)):
        c,n=face_normal(actors[k]);d,_=face_normal(actors[other]);a=d-c;a.z=0;n.z=0
        head=float(n.normalized().dot(a.normalized()))
        v=Vector((math.sin(math.radians(policy["root_yaws"][k])),-math.cos(math.radians(policy["root_yaws"][k])),0))
        axis=Vector(policy["marks"][other])-Vector(policy["marks"][k]);axis.z=0
        out[k]={"head_to_partner_dot":head,"body_to_partner_dot":float(v.dot(axis.normalized()))}
    ax=Vector((*policy["interaction_axis"],0));mid=(Vector(policy["marks"][h])+Vector(policy["marks"][l]))/2
    c=cam.location-mid;c.z=0
    return {"actors":out,"camera_axis_dot":float(c.normalized().dot(ax)),"pass":all(x["head_to_partner_dot"]>=.72 and x["body_to_partner_dot"]>=.94 for x in out.values())}

def landmark_screen(scene,cam,policy,grid=(32,48)):
    """First visible surface per central camera pixel ray, not landmark bounds."""
    import bpy
    from mathutils import Vector
    f=cam.data.view_frame(scene=scene);x0=min(v.x/-v.z for v in f);x1=max(v.x/-v.z for v in f);y0=min(v.y/-v.z for v in f);y1=max(v.y/-v.z for v in f)
    deps=bpy.context.evaluated_depsgraph_get();hits={k:[] for k in ("rim","opening","shaft","structure")}
    nx,ny=grid
    for i in range(nx):
        for j in range(ny):
            x=(i+.5)/nx;y=(j+.5)/ny
            d=(cam.matrix_world.to_3x3()@Vector((x0+(x1-x0)*x,y0+(y1-y0)*y,-1))).normalized();origin=cam.location.copy()
            for _ in range(8):
                ok,pt,_,_,ob,_=scene.ray_cast(deps,origin,d,distance=100)
                if not ok:break
                ob=ob.original
                if ob.hide_render:origin=pt+d*.003;continue
                label=ob.name.lower()
                if label.startswith("r12 well "):
                    for k in hits:
                        if label.startswith("r12 well "+k):hits[k].append([x,y]);break
                break
    pts=[p for v in hits.values() for p in v];count=len(pts);coverage=count/(nx*ny)
    w=max((p[0] for p in pts),default=0)-min((p[0] for p in pts),default=0);h=max((p[1] for p in pts),default=0)-min((p[1] for p in pts),default=0)
    central=sum(.12<=p[0]<=.88 and .10<=p[1]<=.90 for p in pts)/max(1,count)
    wide=policy["interaction_mode"]=="wide"
    # Feature identity + actual unoccluded silhouette + centrality; not semantic approval.
    ok=coverage>=(.055 if wide else .033) and w>=.26 and h>=.12 and central>=.70 and len(hits["rim"])>=5 and len(hits["opening"])>=4 and len(hits["shaft"])>=8
    return {"pass":ok,"coverage":coverage,"width":w,"height":h,"central_fraction":central,"feature_counts":{k:len(v) for k,v in hits.items()},"sample_pixels":hits,"grid":list(grid)}

def pixel_check(pix,record):
    """Cross-check the actual RGB still at the feature rays. A mask is not a
    visual verdict; the supervisor must inspect the actual image."""
    import numpy as np
    h,w=pix.shape[:2];colors={}
    for k,pts in record["sample_pixels"].items():
        if pts:colors[k]=np.mean([pix[min(h-1,int((1-y)*h)),min(w-1,int(x*w))].astype(float) for x,y in pts],axis=0).tolist()
    rim=colors.get("rim");opening=colors.get("opening")
    contrast=float(np.linalg.norm(np.array(rim)-np.array(opening))) if rim is not None and opening is not None else 0.
    return {"pass":bool(record["pass"] and contrast>=18),"rim_opening_rgb_distance":contrast,"feature_rgb_means":colors}

def fit(scene,cam,actors,spec,frame):
    """Fit the whole evaluated head envelope, not just the inward-facing decal.
    Exact projection at a fixed lens followed by perspective-linear focal
    scaling enables a wider search without changing motion or camera drift."""
    import bpy
    from mathutils import Vector
    from film_direction import face_points,center,face_facing
    from library_camera import project
    from saying_hi_correction import meshes,object_visibility
    from film_composition import backdrop
    p=spec["composition"];h,l=p["pair"];mode=p["interaction_mode"];single=mode.endswith("single")
    focus=l if mode in ("listener_single","ots_speaker") else h
    other=l if focus==h else h;required=[focus] if single else [h,l]
    readable=[focus] if single or mode.startswith("ots") else required
    f={k:face_points(actors[k]) for k in (h,l)};heads={k:head_points(actors[k]) for k in (h,l)}
    c={k:center(f[k]) for k in (h,l)}
    hc={k:Vector([(min(v[j] for v in heads[k])+max(v[j] for v in heads[k]))/2 for j in range(3)]) for k in (h,l)}
    target0=(c[focus]+hc[focus])/2 if single else (hc[h]+hc[l])/2
    well=bpy.data.objects[p["landmark_object"]]
    wm=meshes(well);wp=[o.matrix_world@Vector(v) for o in wm for v in o.bound_box]
    opening=[o.matrix_world@Vector(v) for o in wm if "opening" in o.name.lower() or "rim" in o.name.lower() for v in o.bound_box]
    base=Vector(p["camera_axis"]);axis=Vector((*p["interaction_axis"],0));mid=(Vector(p["marks"][h])+Vector(p["marks"][l]))/2
    def zoom(b,factor):
        return tuple(.5+(x-.5)*factor for x in b[:4])+(b[4],)
    def size(b):return b[3]-b[2]
    def crop(b,m=.055):
        return max(0,m-b[0])+max(0,b[1]-1+m)+max(0,m-b[2])+max(0,b[3]-1+m)
    def visible(b):
        return max(0,min(1,b[1])-max(0,b[0]))*max(0,min(1,b[3])-max(0,b[2]))
    def axis_deficit(a):
        if mode in ("profile","wide"):return max(0,abs(a)-.33)
        if mode=="open_two":return max(0,abs(a)-.53)
        return max(0,.40-a*(1 if mode in ("ots_listener","speaker_single") else -1))
    candidates=[]
    offs=(-30,-20,-10,0,10,20,30) if single else (-16,-8,0,8,16)
    elevs=(.10,.24,.40,.55,.70) if single else (.10,.24,.40,.55,.70)
    for off in offs:
        v=Vector((*rotate((base.x,base.y),off),0));right=Vector((-v.y,v.x,0))
        for dist in (2.7,3.6,4.8,6.2):
            for elev in elevs:
                for drop in ((.06,.18,.30) if single else (.20,.38,.56)):
                    for side in (-.30,-.15,0,.15,.30):
                        target=target0-Vector((0,0,drop))+right*side
                        pos=target+v*dist+Vector((0,0,elev*dist))
                        cp=pos-mid;cp.z=0;ad=axis_deficit(float(cp.normalized().dot(axis)))
                        if ad>.10:continue
                        frame(scene,cam,pos,target,35)
                        fb={k:project(scene,cam,f[k]) for k in (h,l)}
                        hb={k:project(scene,cam,heads[k]) for k in (h,l)}
                        if any(fb[k][4]<=0 or size(fb[k])<=0 for k in required):continue
                        w0=project(scene,cam,wp);op0=project(scene,cam,opening)
                        denom=min(size(fb[k]) for k in required)
                        for want in ((.262,.280,.310,.340) if single else (.194,.204,.216,.232)):
                            fac=want/denom;lens=35*fac
                            if not 12<=lens<=125:continue
                            bb={k:zoom(fb[k],fac) for k in (h,l)}
                            hh={k:zoom(hb[k],fac) for k in (h,l)}
                            hs=sum(crop(hh[k]) for k in required)
                            fs=sum(crop(bb[k]) for k in required)
                            ratio=min(size(bb[h]),size(bb[l]))/max(size(bb[h]),size(bb[l]))
                            scale_def=max(0,.70-ratio) if not single else 0
                            w=zoom(w0,fac);op=zoom(op0,fac)
                            well_def=max(0,.15-visible(w))+max(0,.025-visible(op))
                            other_pen=0
                            if single:
                                other_pen=visible(hh[other])/max(1e-8,(hh[other][1]-hh[other][0])*size(hh[other]))
                            else:
                                a,z=hh[h],hh[l]
                                other_pen=max(0,min(a[1],z[1])-max(a[0],z[0]))*max(0,min(a[3],z[3])-max(a[2],z[2]))
                            facing=sum(max(0,(.40 if single or mode.startswith("ots") else .13)-face_facing(actors[k],cam)) for k in readable)
                            # No scale reduction to buy a head-safe shot. Search
                            # physical marks and aim first, then use actual rays.
                            penalty=2500*hs+1200*fs+1500*ad+400*scale_def+250*other_pen+250*facing+100*well_def
                            candidates.append((penalty+abs(off)*.015,pos.copy(),target.copy(),lens,off))
    if not candidates:raise ValueError("no interaction camera candidates")
    seen=set();short=[]
    for cand in sorted(candidates,key=lambda x:x[0]):
        _,pos,target,lens,off=cand;key=(off,round((pos-target).length,1),round(pos.z,1),round(target.z,1),round(lens,0))
        if key in seen:continue
        seen.add(key);short.append(cand)
        if len(short)>=48:break
    best=None
    for score,pos,target,lens,off in short:
        frame(scene,cam,pos,target,lens)
        ext={k:object_visibility(scene,cam,[actors[k].face],7,meshes(actors[k].root)) for k in required}
        own={k:object_visibility(scene,cam,[actors[k].face],7) for k in readable}
        headq=head_bounds(scene,cam,actors,p)
        bg=backdrop(scene,cam,p);lm=landmark_screen(scene,cam,p)
        bb={k:project(scene,cam,f[k]) for k in (h,l)}
        scale_ok=all(size(bb[k])>=(.24 if single else .18) for k in required)
        ratio=min(size(bb[h]),size(bb[l]))/max(size(bb[h]),size(bb[l]))
        ownmin=.80 if single else .72 if mode.startswith("ots") else .65
        # Role-appropriate full-head, scale, external and own-occlusion
        # requirements are prioritized ahead of landmark fit.
        rank=(not bg["pass"],sum(not headq[k]["safe"] for k in required),not scale_ok or (not single and ratio<.67),sum(not x["safe"] or x["blocked"]!=0 for x in ext.values()),sum(x["visible_fraction"]<ownmin for x in own.values()),score+75*(not lm["pass"])-35*lm["coverage"]-8*sum(x["visible_fraction"] for x in own.values()))
        if best is None or rank<best[0]:best=(rank,pos,target,lens,off)
    rank,pos,target,lens,off=best
    probes=[Vector((x,y,z)) for x in (-1.2,0,1.2) for y in (-1.2,0,1.2) for z in (.25,.85)]
    f={"position":list(pos),"target":list(target),"lens":lens,"azimuth_offset":off,"score":list(rank)}
    return dict(position=pos,target=target,lens=lens,selected_angle=off,probes=probes,composition_fit=f)
