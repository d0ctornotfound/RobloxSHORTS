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
    mode=p["interaction_mode"];rad=rotate((0,-1),p["rim_azimuth_deg"]+[0,-12,12,0][trial]);axis=(-rad[1],rad[0])
    # Mirror the single/OTS staging to expose the unobstructed side of a locked gesture.
    # Keep the first three compositions on the same screen-direction side.
    if trial in (1,3) and (i>=3 and mode!="wide"):axis=tuple(-v for v in axis)
    rr=[1.92,2.06,1.78,2.17][trial]
    sep=([1.70,1.85,1.55,1.95] if mode.endswith("single") else [1.04,1.22,1.38,1.50] if mode.startswith("ots") else [.70,.85,1.00,1.15] if mode=="wide" else [.96,1.08,1.20,1.32])[trial]
    mid=tuple(v*rr for v in rad)
    hp=[mid[j]-axis[j]*sep/2 for j in range(2)]+[0]
    lp=[mid[j]+axis[j]*sep/2 for j in range(2)]+[0]
    # Modest theatrical open-out (15 degrees or less), never camera-facing address.
    open_deg=[18,19,16,19][trial]
    hv=norm(tuple(axis[j]*math.cos(math.radians(open_deg))+rad[j]*math.sin(math.radians(open_deg)) for j in range(2)))
    lv=norm(tuple(-axis[j]*math.cos(math.radians(open_deg))+rad[j]*math.sin(math.radians(open_deg)) for j in range(2)))
    sc=s["declared_scene"];sc["standing"][h].update(position=hp,yaw_deg=yaw(hv))
    if l in sc["standing"]:sc["standing"][l].update(position=lp,yaw_deg=yaw(lv))
    else:sc.setdefault("seat_marks",{})[l]={"xyz":lp,"yaw_deg":yaw(lv)}
    offset={"profile":0,"open_two":-13,"wide":15,"ots_listener":32,"ots_speaker":-32,"speaker_single":62,"listener_single":-62}[mode]
    ca=norm(tuple(rad[j]*math.cos(math.radians(offset))+axis[j]*math.sin(math.radians(offset)) for j in range(2)))
    p.update(landmark_profile="draw_well_v2",sequence_fit=True,trial=trial,interaction_axis=list(axis),camera_axis=[*ca,0],camera_offset_deg=offset,marks={h:hp,l:lp},root_yaws={h:yaw(hv),l:yaw(lv)},pair=[h,l],rim_center=[0,0,0],rim_radius=1.3824)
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
    if policy.get("landmark_profile")=="draw_well_v2":
        # One continuous, larger draw well across the entire opted-in block.
        # Higher coping exposes the opening behind performers; rope/bucket
        # identify the purpose of the spindle rather than a mere railing.
        rope=material("well hemp rope",(.30,.22,.12))
        bpy.ops.mesh.primitive_cylinder_add(vertices=12,radius=.018,depth=.36,location=(0,0,1.30));ob=bpy.context.object;ob.name="R12 well structure rope";ob.parent=root;ob.data.materials.append(rope)
        ring("R12 well structure hanging bucket",.14,.105,.99,1.15,[wood],24)
        bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=.14,depth=.035,location=(0,0,.99));ob=bpy.context.object;ob.name="R12 well structure bucket base";ob.parent=root;ob.data.materials.append(wood)
        root.scale=(1.28,1.28,1.38)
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
    gap=(face_normal(actors[h])[0]-face_normal(actors[l])[0]).length
    return {"actors":out,"face_center_gap":float(gap),"camera_axis_dot":float(c.normalized().dot(ax)),"pass":all(x["head_to_partner_dot"]>=.72 and x["body_to_partner_dot"]>=.94 for x in out.values())}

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

def fit_sequence(scene,cam,actors,spec,frame,sample_pose,n):
    """Multi-pose static fit; exact locked drift is replayed for shortlist checks.
    No motion keys, pose bases, timing or drift settings are changed."""
    import numpy as np
    import bpy
    from mathutils import Vector
    from film_direction import face_points,face_facing
    from library_camera import project
    from saying_hi_correction import meshes,object_visibility
    from film_composition import backdrop
    from film_behaviour import camera_calibrated
    p=spec["composition"];h,l=p["pair"];mode=p["interaction_mode"];single=mode.endswith("single")
    focus=l if mode in ("listener_single","ots_speaker") else h
    other=l if focus==h else h
    required=[focus] if single else [h,l]
    readable=[focus] if single or mode.startswith("ots") else required
    own_min=.80 if single else .72 if mode.startswith("ots") else .65
    idx=sorted(set(round((n-1)*v) for v in (0,.18,.36,.48,.62,.82,1)))
    # Exact evaluated vertices at sampled gesture poses, not a front-facing proxy.
    snaps=[]
    for j in idx:
        sample_pose(j)
        snaps.append({k:{"face":np.asarray([tuple(v) for v in face_points(actors[k])]),"head":np.asarray([tuple(v) for v in head_points(actors[k])])} for k in (h,l)})
    sample_pose(0)
    hc={k:np.concatenate([s[k]["head"] for s in snaps]) for k in (h,l)}
    target0=np.mean([(v.min(axis=0)+v.max(axis=0))/2 for k,v in hc.items() if k in required],axis=0)
    well=bpy.data.objects[p["landmark_object"]];wm=meshes(well)
    wp=np.asarray([tuple(o.matrix_world@Vector(v)) for o in wm for v in o.bound_box])
    op=np.asarray([tuple(o.matrix_world@Vector(v)) for o in wm if "opening" in o.name.lower() or "rim" in o.name.lower() for v in o.bound_box])
    base=p["camera_axis"][:2];axis=np.asarray((*p["interaction_axis"],0))
    mid=np.mean([p["marks"][h],p["marks"][l]],axis=0)
    # Horizontal sensor fit: exact perspective projection, vectorized.
    sw=float(cam.data.sensor_width);aspect=scene.render.resolution_x/scene.render.resolution_y
    if cam.data.sensor_fit=="VERTICAL":sw=float(cam.data.sensor_height)*aspect
    def view(points,pos,right,up,forward):
        a=points-pos;d=a@forward
        if np.min(d)<=.01:return None
        return np.column_stack(((a@right)/d,(a@up)/d))
    def bounds(v,lens):
        q=v*np.asarray((lens/sw,lens/sw*aspect))+.5
        return np.array((q[:,0].min(),q[:,0].max(),q[:,1].min(),q[:,1].max()))
    def area(b):
        return max(0,min(1,b[1])-max(0,b[0]))*max(0,min(1,b[3])-max(0,b[2]))
    def crop(b,m=.045):return max(0,m-b[0])+max(0,b[1]-1+m)+max(0,m-b[2])+max(0,b[3]-1+m)
    def axis_deficit(a):
        if mode in ("profile","wide"):return max(0,abs(a)-.33)
        if mode=="open_two":return max(0,abs(a)-.53)
        return max(0,.40-a*(1 if mode in ("ots_listener","speaker_single") else -1))
    candidates=[]
    offs=(-32,-24,-16,-8,0,8,16,24,32) if single else (-20,-12,-6,0,6,12,20)
    for off in offs:
        v=np.asarray((*rotate(base,off),0.));lat=np.asarray((-v[1],v[0],0.))
        for dist in (2.4,3.2,4.3,5.7):
            for elev in (.02,.14,.27,.40,.54,.68):
                for drop in ((-.10,.04,.18,.32) if single else (.06,.24,.42,.60,.78)):
                    for side in (-.32,-.16,0,.16,.32):
                        target=target0+lat*side-np.asarray((0,0,drop))
                        pos=target+v*dist+np.asarray((0,0,elev*dist))
                        cp=pos-mid;cp[2]=0;ad=axis_deficit(float(cp@axis/np.linalg.norm(cp)))
                        if ad>.025:continue
                        forward=target-pos;forward/=np.linalg.norm(forward)
                        right=np.cross(forward,np.asarray((0,0,1.)));right/=np.linalg.norm(right);up=np.cross(right,forward)
                        hv={k:view(hc[k],pos,right,up,forward) for k in (h,l)}
                        fv={k:[view(s[k]["face"],pos,right,up,forward) for s in snaps] for k in (h,l)}
                        if any(hv[k] is None or any(q is None for q in fv[k]) for k in required):continue
                        unit={k:[float(np.ptp(q[:,1]))*aspect/sw for q in fv[k]] for k in required}
                        denom=min(min(v) for v in unit.values())
                        if denom<=1e-8:continue
                        wv=view(wp,pos,right,up,forward);ov=view(op,pos,right,up,forward)
                        if wv is None or ov is None:continue
                        for want in ((.249,.260,.278,.300) if single else (.184,.190,.200,.215)):
                            lens=want/denom
                            if not 12<=lens<=125:continue
                            hb={k:bounds(hv[k],lens) for k in required}
                            hs=sum(crop(b) for b in hb.values())
                            fb={k:[bounds(q,lens) for q in fv[k]] for k in required}
                            fs=sum(max(crop(b) for b in vs) for vs in fb.values())
                            ratio=1 if single else min(min(a,b)/max(a,b) for a,b in zip(unit[h],unit[l]))
                            scale_def=max(0,.70-ratio)
                            other_pen=0
                            if single and hv[other] is not None:
                                oh= bounds(hv[other],lens);other_pen=area(oh)/max(1e-8,(oh[1]-oh[0])*(oh[3]-oh[2]))
                            if not single:
                                a,z=hb[h],hb[l];other_pen=max(0,min(a[1],z[1])-max(a[0],z[0]))*max(0,min(a[3],z[3])-max(a[2],z[2]))
                            w=bounds(wv,lens);o=bounds(ov,lens)
                            well_def=max(0,.20-area(w))+max(0,.05-area(o))
                            # A central opening can be above or below the heads; prefer its
                            # visible region rather than camera elevation for its own sake.
                            well_def+=.25*max(0,abs((o[0]+o[1])/2-.5)-.28)
                            facing=0
                            for k in readable:
                                for s in snaps:
                                    f=s[k]["face"];normal=np.cross(f[1]-f[0],f[3]-f[0]);normal/=np.linalg.norm(normal)
                                    to=pos-f.mean(axis=0);to/=np.linalg.norm(to)
                                    facing=max(facing,max(0,(.42 if single or mode.startswith("ots") else .15)-float(normal@to)))
                            score=5000*hs+2000*fs+2500*ad+500*scale_def+300*other_pen+300*facing+200*well_def
                            candidates.append((score,tuple(pos),tuple(target),float(lens),off,elev,dist))
    if not candidates:raise RuntimeError("no multi-pose camera candidates")
    # Diverse shortlist: retain different elevations/azimuths before filling
    # from lowest envelope errors. Real evaluated ray visibility breaks ties.
    ordered=sorted(candidates,key=lambda x:x[0]);short=[];seen=set();chosen=set()
    # Broaden the shortlist by actual opening visibility, not merely the
    # projected well bounding box. These rays are a search heuristic only.
    if p.get("landmark_profile")=="draw_well_v2" and not single:
        sample_pose(idx[len(idx)//2]);seen_land=set();land=[]
        for c in ordered:
            _,pos,target,lens,off,elev,dist=c
            k=(off,elev,dist,round(target[2],1))
            if k in seen_land:continue
            seen_land.add(k)
            frame(scene,cam,Vector(pos),Vector(target),lens)
            lm=landmark_screen(scene,cam,p,grid=(16,24));ft=lm["feature_counts"]
            # Keep a strong envelope penalty; prioritize a real opening/rim.
            ls=c[0]+100*(ft["opening"]==0)+45*(ft["rim"]==0)+30*(ft["shaft"]==0)-min(20,ft["opening"])*2-20*lm["coverage"]
            land.append((ls,c))
            if len(land)>=84:break
        for _,c in sorted(land,key=lambda x:x[0])[:20]:
            short.append(c);chosen.add(c)
        sample_pose(0)
    for c in ordered:
        key=(c[4],c[5])
        if key in seen or c in chosen:continue
        seen.add(key);short.append(c);chosen.add(c)
        if len(short)>=36:break
    for c in ordered:
        if c in chosen:continue
        short.append(c)
        if len(short)>=48:break
    probes=[Vector((x,y,z)) for x in (-1.2,0,1.2) for y in (-1.2,0,1.2) for z in (.25,.85)]
    records=[{"candidate":c,"bad_head":0,"bad_face":0,"bad_axis":0,"min_own":1.,"max_external":0,"min_scale":1.,"min_ratio":1.,"bad_backdrop":0,"min_camera_face_dot":1.,"well_pass":0,"well_coverage":0.} for c in short]
    def place(c,j):
        _,pos,target,lens,off,_,_=c
        state=dict(position=Vector(pos),target=Vector(target),lens=lens,selected_angle=off,probes=probes)
        camera_calibrated(scene,cam,actors,spec,frame,state,j,n)
    # Evaluate all candidate cameras at the same deterministic sample poses.
    for j in idx:
        sample_pose(j)
        for r in records:
            place(r["candidate"],j)
            heads=head_bounds(scene,cam,actors,p)
            r["bad_head"]+=sum(not heads[k]["safe"] for k in required)
            a=axis_measure(actors,cam,p);r["bad_axis"]+=not a["pass"] or axis_deficit(a["camera_axis_dot"])>.025
            q={k:object_visibility(scene,cam,[actors[k].face],7,meshes(actors[k].root)) for k in required}
            own={k:object_visibility(scene,cam,[actors[k].face],7) for k in readable}
            r["max_external"]=max(r["max_external"],max(x["blocked"] for x in q.values()))
            r["min_own"]=min(r["min_own"],min(x["visible_fraction"] for x in own.values()))
            r["min_camera_face_dot"]=min(r["min_camera_face_dot"],min(face_facing(actors[k],cam) for k in readable))
            heights={k:project(scene,cam,face_points(actors[k])) for k in (h,l)}
            heights={k:max(0,b[3]-b[2]) for k,b in heights.items()}
            r["min_scale"]=min(r["min_scale"],min(heights[k] for k in required))
            r["bad_face"]+=sum(not x["safe"] for x in q.values())
            if not single:r["min_ratio"]=min(r["min_ratio"],min(heights.values())/max(1e-8,max(heights.values())))
            if single and heads[other]["safe"]:r["bad_face"]+=1
            if j==idx[len(idx)//2]:
                r["bad_backdrop"]+=not backdrop(scene,cam,p)["pass"]
                lm=landmark_screen(scene,cam,p);r["well_pass"]+=lm["pass"];r["well_coverage"]+=lm["coverage"]
    def quality(r):
        return (bool(r["bad_backdrop"]),bool(r["bad_axis"]),bool(r["bad_head"]),bool(r["bad_face"]),r["min_scale"]<(.24 if single else .18),r["min_ratio"]<.67 if not single else False,r["max_external"]>0,r["min_own"]<own_min,r["min_camera_face_dot"]<(.35 if single or mode.startswith("ots") else .12))
    def rank(r):
        return (sum(quality(r)),quality(r),r["bad_head"]+r["bad_face"],r["max_external"],max(0,own_min-r["min_own"]),-r["well_pass"],-r["well_coverage"],r["candidate"][0])
    finalists=sorted(records,key=rank)[:12]
    # Actual feature visibility at the same three frames as the preflight stills.
    for j in sorted(set((0,n-1))):
        sample_pose(j)
        for r in finalists:
            place(r["candidate"],j)
            lm=landmark_screen(scene,cam,p);r["well_pass"]+=lm["pass"];r["well_coverage"]+=lm["coverage"]
    def final_rank(r):
        return (sum(quality(r)),quality(r),r["bad_head"]+r["bad_face"],r["max_external"],max(0,own_min-r["min_own"]),-r["well_pass"],-r["well_coverage"],r["candidate"][0])
    best=min(finalists,key=final_rank);_,pos,target,lens,off,_,_=best["candidate"]
    sample_pose(0)
    proof={k:v for k,v in best.items() if k!="candidate"}
    return {"position":list(pos),"target":list(target),"lens":lens,"azimuth_offset":off,"sequence_samples":idx,"sequence_fit_proof":proof}

def physical_clearance(actors,policy):
    """Actual inter-actor and landmark mesh overlap at native still samples."""
    import bpy
    from saying_hi_correction import collision_pairs,meshes
    h,l=policy["pair"]
    if policy.get("complete_actor_mesh_qc"):
        return complete_physical_clearance(actors,policy)
    a,b=actors[h],actors[l]
    pairs,details=collision_pairs([a],meshes(b.root))
    wp,wd=collision_pairs([a,b],meshes(bpy.data.objects[policy["landmark_object"]]))
    result={"inter_actor_triangle_pairs":pairs,"actor_well_triangle_pairs":wp,"inter_actor_details":details,"actor_well_details":wd,"pass":pairs==0 and wp==0}
    if policy.get("seat_staging"):
        # Intended seat/sole contact is not treated as a collision. The
        # other actor must clear the actual seat, pedestal and foot platform.
        from character_motion_correction import rear_hip
        from r6_character import mesh_points
        sid=policy["seat_staging"]["actor"];seated=actors[sid];other=actors[h if sid==l else l]
        seat=bpy.data.objects.get("seat "+sid);ped=bpy.data.objects.get("pedestal "+sid)
        foot=bpy.data.objects.get("Piazza cobblestone seated foot step")
        step=bpy.data.objects.get("Piazza cobblestone interview step")
        fixtures=[o for q in (seat,ped,foot) if q for o in meshes(q)]
        fp,fd=collision_pairs([other],fixtures)
        sp,sd=collision_pairs([seated],meshes(step)) if step else (0,[])
        seat_top=max(v.z for v in mesh_points(seat)) if seat else None
        hip=float(rear_hip(seated)[0])
        seat_error=abs(hip-seat_top) if seat_top is not None else None
        support_ok=seat_error is not None and seat_error<=.055
        result.update(other_actor_seat_triangle_pairs=fp,seated_actor_other_step_triangle_pairs=sp,seat_fixture_details=fd+sd,seat_hip_to_top_error=seat_error,seat_support_pass=support_ok)
        result["pass"]=result["pass"] and fp==0 and sp==0 and support_ok
    return result


def stage_pair_v6(task,trial,prior=None):
    t=stage_pair(task,trial%4) if prior is None else copy.deepcopy(prior)
    s=t["stage"];b=s["behaviour"];p=b["composition"];h,l=p["pair"];mode=p["interaction_mode"];ordinal=p["ordinal"]
    p.update(trial=trial,fit_version=6,sequence_fit=True)
    p.pop("locked_camera",None)
    if prior is not None:return t
    rad=rotate((0,-1),p["rim_azimuth_deg"]+[0,-12,12,0,-18,18][trial%6]);axis=(-rad[1],rad[0])
    if trial%2 and ordinal>=3 and mode!="wide":axis=tuple(-v for v in axis)
    if mode=="wide":seps=[.70,.85,1.00,.78,.92,1.10]
    elif mode.startswith("ots"):seps=[1.48,1.65,1.80,1.42,1.70,1.55]
    elif mode=="profile":seps=[.98,1.20,1.35,1.10,1.45,1.55]
    elif mode.endswith("single"):seps=[1.9,2.1,2.3,1.85,2.2,2.4]
    else:seps=[1.45,1.65,1.85,1.25,1.55,1.95]
    sep=seps[trial%6];rr=[2.42,2.58,2.78,2.42,2.60,2.83][trial%6]
    mid=tuple(v*rr for v in rad)
    hp=[mid[j]-axis[j]*sep/2 for j in range(2)]+[0]
    lp=[mid[j]+axis[j]*sep/2 for j in range(2)]+[0]
    hd,ld=[(19,19),(10,19),(19,12),(19,19),(14,19),(19,16)][trial%6]
    hv=norm(tuple(axis[j]*math.cos(math.radians(hd))+rad[j]*math.sin(math.radians(hd)) for j in range(2)))
    lv=norm(tuple(-axis[j]*math.cos(math.radians(ld))+rad[j]*math.sin(math.radians(ld)) for j in range(2)))
    sc=s["declared_scene"];sc["standing"][h].update(position=hp,yaw_deg=yaw(hv))
    if l in sc["standing"]:sc["standing"][l].update(position=lp,yaw_deg=yaw(lv))
    else:sc.setdefault("seat_marks",{})[l]={"xyz":lp,"yaw_deg":yaw(lv)}
    off={"profile":0,"open_two":-20,"wide":0,"ots_listener":55,"ots_speaker":-55,"speaker_single":62,"listener_single":-62}[mode]
    ca=norm(tuple(rad[j]*math.cos(math.radians(off))+axis[j]*math.sin(math.radians(off)) for j in range(2)))
    p.update(interaction_axis=list(axis),camera_axis=[*ca,0],camera_offset_deg=off,marks={h:hp,l:lp},root_yaws={h:yaw(hv),l:yaw(lv)})
    return t

def fit_sequence_v6(scene,cam,actors,spec,frame,sample_pose,n):
    """Multi-pose static fit; exact locked drift is replayed for shortlist checks.
    No motion keys, pose bases, timing or drift settings are changed."""
    import numpy as np
    import bpy
    from mathutils import Vector
    from film_direction import face_points,face_facing
    from library_camera import project
    from saying_hi_correction import meshes,object_visibility
    from film_composition import backdrop
    from film_behaviour import camera_calibrated
    p=spec["composition"];h,l=p["pair"];mode=p["interaction_mode"];single=mode.endswith("single")
    focus=l if mode in ("listener_single","ots_speaker") else h
    other=l if focus==h else h
    required=[focus] if single else [h,l]
    readable=[focus] if single or mode.startswith("ots") else required
    own_min=.80 if single else .72 if mode.startswith("ots") else .65
    idx=sorted(set(round((n-1)*v) for v in (0,.18,.36,.48,.62,.82,1)))
    # Reject proven intersection before spending time on an impossible camera.
    proof=[]
    for j in sorted(set((0,n//2,n-1))):
        sample_pose(j);q=physical_clearance(actors,p);a=axis_measure(actors,cam,p)
        proof.append({"index":j,"inter_actor":q["inter_actor_triangle_pairs"],"actor_well":q["actor_well_triangle_pairs"],"gap":a["face_center_gap"],"axis_pass":a["pass"]})
    if any(x["inter_actor"] or x["actor_well"] or x["gap"]<.30 or not x["axis_pass"] for x in proof):
        import json
        print("R12_PHYSICAL_REJECT "+json.dumps(proof),flush=True)
        raise RuntimeError("static marks fail physical or reciprocal-facing precheck")
    # Exact evaluated vertices at sampled gesture poses, not a front-facing proxy.
    snaps=[]
    for j in idx:
        sample_pose(j)
        snaps.append({k:{"face":np.asarray([tuple(v) for v in face_points(actors[k])]),"head":np.asarray([tuple(v) for v in head_points(actors[k])])} for k in (h,l)})
    sample_pose(0)
    hc={k:np.concatenate([s[k]["head"] for s in snaps]) for k in (h,l)}
    target0=np.mean([(v.min(axis=0)+v.max(axis=0))/2 for k,v in hc.items() if k in required],axis=0)
    well=bpy.data.objects[p["landmark_object"]];wm=meshes(well)
    wp=np.asarray([tuple(o.matrix_world@Vector(v)) for o in wm for v in o.bound_box])
    op=np.asarray([tuple(o.matrix_world@Vector(v)) for o in wm if "opening" in o.name.lower() or "rim" in o.name.lower() for v in o.bound_box])
    base=p["camera_axis"][:2];axis=np.asarray((*p["interaction_axis"],0))
    mid=np.mean([p["marks"][h],p["marks"][l]],axis=0)
    # Horizontal sensor fit: exact perspective projection, vectorized.
    sw=float(cam.data.sensor_width);aspect=scene.render.resolution_x/scene.render.resolution_y
    if cam.data.sensor_fit=="VERTICAL":sw=float(cam.data.sensor_height)*aspect
    def view(points,pos,right,up,forward):
        a=points-pos;d=a@forward
        if np.min(d)<=.01:return None
        return np.column_stack(((a@right)/d,(a@up)/d))
    def bounds(v,lens):
        q=v*np.asarray((lens/sw,lens/sw*aspect))+.5
        return np.array((q[:,0].min(),q[:,0].max(),q[:,1].min(),q[:,1].max()))
    def area(b):
        return max(0,min(1,b[1])-max(0,b[0]))*max(0,min(1,b[3])-max(0,b[2]))
    def crop(b,m=.045):return max(0,m-b[0])+max(0,b[1]-1+m)+max(0,m-b[2])+max(0,b[3]-1+m)
    def axis_deficit(a):
        if mode in ("profile","wide"):return max(0,abs(a)-.33)
        if mode=="open_two":return max(0,abs(a)-.53)
        return max(0,.40-a*(1 if mode in ("ots_listener","speaker_single") else -1))
    candidates=[];best_feas=0.
    radial=mid.copy();radial[2]=0;radial/=np.linalg.norm(radial)
    if mode in ("profile","wide"):offs=(-19,-15,-10,-5,0,5,10,15,19)
    elif mode=="open_two":offs=(-32,-26,-18,-10,0,10,18,26,32)
    else:
        sign=1 if mode in ("ots_listener","speaker_single") else -1
        offs=tuple(sign*x for x in (25,32,40,48,56,64,70,76))
    for off in offs:
        v=radial*math.cos(math.radians(off))+axis*math.sin(math.radians(off));lat=np.asarray((-v[1],v[0],0.))
        for dist in (2.7,3.8,5.2,7.2,9.5):
            for elev in (-.08,.02,.10,.18,.27,.38,.50,.63):
                for drop in (0.,):
                    for cy in (.40,.50,.60,.68):
                        side=0.
                        target=target0+lat*side-np.asarray((0,0,drop))
                        pos=mid+v*dist+np.asarray((0,0,target[2]+elev*dist))
                        cp=pos-mid;cp[2]=0;ad=axis_deficit(float(cp@axis/np.linalg.norm(cp)))
                        if ad>.025:continue
                        forward=target-pos;forward/=np.linalg.norm(forward)
                        right=np.cross(forward,np.asarray((0,0,1.)));right/=np.linalg.norm(right);up=np.cross(right,forward)
                        hv={k:view(hc[k],pos,right,up,forward) for k in (h,l)}
                        fv={k:[view(s[k]["face"],pos,right,up,forward) for s in snaps] for k in (h,l)}
                        if any(hv[k] is None or any(q is None for q in fv[k]) for k in required):continue
                        unit={k:[float(np.ptp(q[:,1]))*aspect/sw for q in fv[k]] for k in required}
                        denom=min(min(v) for v in unit.values())
                        if denom<=1e-8:continue
                        union=np.concatenate([hv[k] for k in required])
                        ub=bounds(union,1.)
                        maxlens=min(.93/max(ub[1]-ub[0],1e-8),.93/max(ub[3]-ub[2],1e-8))
                        minlens=(.24 if single else .18)/denom
                        best_feas=max(best_feas,maxlens/minlens)
                        wv=view(wp,pos,right,up,forward);ov=view(op,pos,right,up,forward)
                        if wv is None or ov is None:continue
                        for want in ((.244,.252,.270,.290) if single else (.1815,.184,.190,.200)):
                            lens=want/denom
                            if not 12<=lens<=220:continue
                            ub=bounds(union,lens)
                            sx=(ub[0]+ub[1])/2-.5;sy=((ub[2]+ub[3])/2-cy)/aspect
                            if abs(sx)>.45 or abs(sy)>.65:continue
                            shift=np.asarray((sx,sx,sy*aspect,sy*aspect))
                            hb={k:bounds(hv[k],lens)-shift for k in required}
                            hs=sum(crop(b) for b in hb.values())
                            fb={k:[bounds(q,lens)-shift for q in fv[k]] for k in required}
                            fs=sum(max(crop(b) for b in vs) for vs in fb.values())
                            ratio=1 if single else min(min(a,b)/max(a,b) for a,b in zip(unit[h],unit[l]))
                            scale_def=max(0,.70-ratio)
                            other_pen=0
                            if single and hv[other] is not None:
                                oh= bounds(hv[other],lens)-shift;other_pen=area(oh)/max(1e-8,(oh[1]-oh[0])*(oh[3]-oh[2]))
                            if not single:
                                a,z=hb[h],hb[l];other_pen=max(0,min(a[1],z[1])-max(a[0],z[0]))*max(0,min(a[3],z[3])-max(a[2],z[2]))
                            w=bounds(wv,lens)-shift;o=bounds(ov,lens)-shift
                            well_def=max(0,.20-area(w))+max(0,.05-area(o))
                            # A central opening can be above or below the heads; prefer its
                            # visible region rather than camera elevation for its own sake.
                            well_def+=.25*max(0,abs((o[0]+o[1])/2-.5)-.28)
                            facing=0
                            for k in readable:
                                for s in snaps:
                                    f=s[k]["face"];normal=np.cross(f[1]-f[0],f[3]-f[0]);normal/=np.linalg.norm(normal)
                                    to=pos-f.mean(axis=0);to/=np.linalg.norm(to)
                                    facing=max(facing,max(0,(.42 if single or mode.startswith("ots") else .15)-float(normal@to)))
                            score=6000*hs+3000*fs+2500*ad+500*scale_def+500*other_pen+500*facing+160*well_def+15*abs(sx)+6*abs(sy)
                            candidates.append((score,tuple(pos),tuple(target),float(lens),off,elev,dist,float(sx),float(sy),cy))
    if not candidates:raise RuntimeError("no multi-pose camera candidates")
    print("R12_ENVELOPE_FEASIBILITY",best_feas,flush=True)
    # Diverse shortlist: retain different elevations/azimuths before filling
    # from lowest envelope errors. Real evaluated ray visibility breaks ties.
    ordered=sorted(candidates,key=lambda x:x[0]);short=[];seen=set();chosen=set()
    # Broaden the shortlist by actual opening visibility, not merely the
    # projected well bounding box. These rays are a search heuristic only.
    if p.get("landmark_profile")=="draw_well_v2" and not single:
        sample_pose(idx[len(idx)//2]);seen_land=set();land=[]
        for c in ordered:
            _,pos,target,lens,off,elev,dist,sx,sy,cy=c
            k=(off,elev,dist,cy)
            if k in seen_land:continue
            seen_land.add(k)
            cam.data.shift_x=sx;cam.data.shift_y=sy
            frame(scene,cam,Vector(pos),Vector(target),lens)
            lm=landmark_screen(scene,cam,p,grid=(16,24));ft=lm["feature_counts"]
            # Keep a strong envelope penalty; prioritize a real opening/rim.
            ls=c[0]+100*(ft["opening"]==0)+45*(ft["rim"]==0)+30*(ft["shaft"]==0)-min(20,ft["opening"])*2-20*lm["coverage"]
            land.append((ls,c))
            if len(land)>=84:break
        for _,c in sorted(land,key=lambda x:x[0])[:20]:
            short.append(c);chosen.add(c)
        sample_pose(0)
    for c in ordered:
        key=(c[4],c[5],c[9])
        if key in seen or c in chosen:continue
        seen.add(key);short.append(c);chosen.add(c)
        if len(short)>=36:break
    for c in ordered:
        if c in chosen:continue
        short.append(c)
        if len(short)>=48:break
    probes=[Vector((x,y,z)) for x in (-1.2,0,1.2) for y in (-1.2,0,1.2) for z in (.25,.85)]
    records=[{"candidate":c,"bad_head":0,"bad_face":0,"bad_axis":0,"min_own":1.,"max_external":0,"min_scale":1.,"min_ratio":1.,"bad_backdrop":0,"min_camera_face_dot":1.,"well_pass":0,"well_coverage":0.} for c in short]
    def place(c,j):
        _,pos,target,lens,off,_,_,sx,sy,_=c
        cam.data.shift_x=sx;cam.data.shift_y=sy
        state=dict(position=Vector(pos),target=Vector(target),lens=lens,selected_angle=off,probes=probes)
        camera_calibrated(scene,cam,actors,spec,frame,state,j,n)
    # Evaluate all candidate cameras at the same deterministic sample poses.
    for j in idx:
        sample_pose(j)
        for r in records:
            place(r["candidate"],j)
            heads=head_bounds(scene,cam,actors,p)
            r["bad_head"]+=sum(not heads[k]["safe"] for k in required)
            a=axis_measure(actors,cam,p);r["bad_axis"]+=not a["pass"] or axis_deficit(a["camera_axis_dot"])>.025
            q={k:object_visibility(scene,cam,[actors[k].face],7,meshes(actors[k].root)) for k in required}
            own={k:object_visibility(scene,cam,[actors[k].face],7) for k in readable}
            r["max_external"]=max(r["max_external"],max(x["blocked"] for x in q.values()))
            r["min_own"]=min(r["min_own"],min(x["visible_fraction"] for x in own.values()))
            r["min_camera_face_dot"]=min(r["min_camera_face_dot"],min(face_facing(actors[k],cam) for k in readable))
            heights={k:project(scene,cam,face_points(actors[k])) for k in (h,l)}
            heights={k:max(0,b[3]-b[2]) for k,b in heights.items()}
            r["min_scale"]=min(r["min_scale"],min(heights[k] for k in required))
            r["bad_face"]+=sum(not x["safe"] for x in q.values())
            if not single:r["min_ratio"]=min(r["min_ratio"],min(heights.values())/max(1e-8,max(heights.values())))
            if single and heads[other]["safe"]:r["bad_face"]+=1
            if j==idx[len(idx)//2]:
                r["bad_backdrop"]+=not backdrop(scene,cam,p)["pass"]
                lm=landmark_screen(scene,cam,p);r["well_pass"]+=lm["pass"];r["well_coverage"]+=lm["coverage"]
    def quality(r):
        return (bool(r["bad_backdrop"]),bool(r["bad_axis"]),bool(r["bad_head"]),bool(r["bad_face"]),r["min_scale"]<(.24 if single else .18),r["min_ratio"]<.67 if not single else False,r["max_external"]>0,r["min_own"]<own_min,r["min_camera_face_dot"]<(.35 if single or mode.startswith("ots") else .12))
    def rank(r):
        return (sum(quality(r)),quality(r),r["bad_head"]+r["bad_face"],r["max_external"],max(0,own_min-r["min_own"]),-r["well_pass"],-r["well_coverage"],r["candidate"][0])
    finalists=sorted(records,key=rank)[:12]
    # Actual feature visibility at the same three frames as the preflight stills.
    for j in sorted(set((0,n-1))):
        sample_pose(j)
        for r in finalists:
            place(r["candidate"],j)
            lm=landmark_screen(scene,cam,p);r["well_pass"]+=lm["pass"];r["well_coverage"]+=lm["coverage"]
    def final_rank(r):
        return (sum(quality(r)),quality(r),r["bad_head"]+r["bad_face"],r["max_external"],max(0,own_min-r["min_own"]),-r["well_pass"],-r["well_coverage"],r["candidate"][0])
    best=min(finalists,key=final_rank);_,pos,target,lens,off,_,_,sx,sy,_=best["candidate"]
    sample_pose(0)
    proof={k:v for k,v in best.items() if k!="candidate"}
    return {"position":list(pos),"target":list(target),"lens":lens,"azimuth_offset":off,"shift_x":sx,"shift_y":sy,"geometric_feasibility_max_lens_ratio":best_feas,"sequence_samples":idx,"sequence_fit_proof":proof}


def stage_pair_v7(task,trial,prior=None):
    """Static role-specific marks, unchanged local gesture tracks.
    Raised marks are supported by visible stone steps; no floating actors."""
    t=stage_pair_v6(task,trial%6) if prior is None else copy.deepcopy(prior)
    s=t["stage"];p=s["behaviour"]["composition"];h,l=p["pair"];mode=p["interaction_mode"];ordinal=p["ordinal"]
    p.update(trial=trial,fit_version=7,sequence_fit=True,static_roll_deg=0.,support=None)
    p.pop("locked_camera",None)
    if prior is not None:return t
    # Fine search near the physically feasible bounds, not a new motion profile.
    j=trial%12
    rad=rotate((0,-1),p["rim_azimuth_deg"]+[0,0,-8,8,0,0,-12,12,0,-8,8,0][j])
    axis=(-rad[1],rad[0])
    if ordinal>=3 and mode!="wide" and j in (3,7,10):axis=tuple(-v for v in axis)
    raised=None;z=0.
    if mode=="wide":
        sep=[.60,.64,.68,.72,.76,.80,.56,.62,.66,.70,.74,.78][j]
        rr=[2.45,2.60,2.50,2.60,2.45,2.65,2.75,2.65,2.40,2.75,2.55,2.70][j]
    elif mode.startswith("ots"):
        sep=[1.25,1.38,1.48,1.55,1.32,1.42,1.52,1.62,1.35,1.45,1.55,1.65][j]
        rr=[2.45,2.55,2.65,2.75]*3;rr=rr[j]
        raised=h if mode=="ots_listener" else l
        z=[.28,.38,.48,.58,.36,.46,.56,.38,.22,.32,.42,.52][j]
    else:
        # Fine ground-level marks followed by supported staggered marks.
        sep=([.98,1.04,1.10,1.16,1.02,1.10,1.18,1.24,1.08,1.16,1.24,1.32] if mode=="profile" else [1.18,1.26,1.34,1.42,1.10,1.18,1.26,1.34,1.18,1.26,1.34,1.42])[j]
        rr=[2.42,2.50,2.58,2.65]*3;rr=rr[j]
        if j>=4:
            raised=h if ordinal<=2 or j<8 else l
            z=[0,0,0,0,.26,.34,.42,.50,.24,.32,.40,.48][j]
    mid=tuple(v*rr for v in rad)
    hp=[mid[k]-axis[k]*sep/2 for k in range(2)]+[z if raised==h else 0.]
    lp=[mid[k]+axis[k]*sep/2 for k in range(2)]+[z if raised==l else 0.]
    hd,ld=[(19.8,19.8),(18,19.8),(19.8,16),(19.8,19.8),(19.8,19.8),(17,19.8),(19.8,19.8),(19.8,17),(19.8,19.8),(19,18),(18,19.8),(19.8,19.8)][j]
    hv=norm(tuple(axis[k]*math.cos(math.radians(hd))+rad[k]*math.sin(math.radians(hd)) for k in range(2)))
    lv=norm(tuple(-axis[k]*math.cos(math.radians(ld))+rad[k]*math.sin(math.radians(ld)) for k in range(2)))
    sc=s["declared_scene"];sc["standing"][h].update(position=hp,yaw_deg=yaw(hv))
    if l in sc["standing"]:sc["standing"][l].update(position=lp,yaw_deg=yaw(lv))
    else:sc.setdefault("seat_marks",{})[l]={"xyz":lp,"yaw_deg":yaw(lv)}
    off={"profile":0,"open_two":-10,"wide":0,"ots_listener":48,"ots_speaker":-48,"speaker_single":62,"listener_single":-62}[mode]
    ca=norm(tuple(rad[k]*math.cos(math.radians(off))+axis[k]*math.sin(math.radians(off)) for k in range(2)))
    p.update(interaction_axis=list(axis),camera_axis=[*ca,0],camera_offset_deg=off,marks={h:hp,l:lp},root_yaws={h:yaw(hv),l:yaw(lv)})
    if raised:
        mark=hp if raised==h else lp
        p["support"]={"actor":raised,"top_z":z,"position":mark[:2],"dimensions":[.98,.96,z]}
        sign=1 if raised==h else -1
        tangent=(-rad[1],rad[0]);sign*=sum(a*b for a,b in zip(axis,tangent))
        # Small static Dutch angles only on a subset; no dynamic roll.
        p["static_roll_deg"]=sign*([0,0,0,0,0,8,12,12,0,8,12,12][j])
    return t

def evaluated_standing_sole_vertices(actor):
    """Full evaluated low-sole vertex footprint for both locked leg groups."""
    from r6_character import mesh_points,dominant_group
    v=mesh_points(actor.body);feet=[]
    for b in actor.legs:
        ids=[i.index for i in actor.body.data.vertices if dominant_group(actor.body,i)==b.name]
        assert ids
        low=min(v[i].z for i in ids)
        feet.append([v[i] for i in ids if v[i].z<=low+.025])
    assert len(feet)==2 and all(feet)
    return feet

def build_interaction_support(policy,actors=None,sole_points=None):
    if not policy.get("support"):return
    import bpy
    from render_demo import cube,material
    q=policy["support"];x,y=q["position"];z=q["top_z"]
    mat=material("R12 plaza step stone",(.52,.46,.35))
    root=bpy.data.objects[policy["scenery_root"]]
    dims=tuple(q["dimensions"])
    if q.get("evaluated_sole_support"):
        assert actors is not None and z>0
        feet=evaluated_standing_sole_vertices(actors[q["actor"]])
        err=max(abs(min(v.z for v in foot)-z) for foot in feet)
        assert err<=.055,("standing foot plane error",err,z)
        # Fit the physical platform to the full measured sole footprints.
        pts=list(sole_points) if sole_points is not None else [v for foot in feet for v in foot]
        if q.get("swept_sole_support"):
            assert sole_points is not None and pts,"swept support requires complete unit pose envelope"
        # Locked leg trajectories can translate between sampled poses. Size
        # the fixed stone tread for the evaluated sole envelope plus margin;
        # all later samples still prove contact and zero actor/fixture overlap.
        margin=float(q.get("sole_margin",.22))
        assert .08<=margin<=.28
        lo=[min(v[k] for v in pts)-margin for k in range(2)]
        hi=[max(v[k] for v in pts)+margin for k in range(2)]
        x,y=[(lo[k]+hi[k])/2 for k in range(2)]
        dims=(hi[0]-lo[0],hi[1]-lo[1],z)
        if q.get("swept_sole_support"):
            q["swept_sole_bounds"]={"min":lo,"max":hi,"margin":margin}
    cube("Piazza cobblestone interview step",(x,y,z/2),dims,mat,root,bevel=.015 if q.get("evaluated_sole_support") else .025)
    bpy.context.view_layer.update()

def partner_facing_3d(actors,policy):
    h,l=policy["pair"];c,a=face_normal(actors[h]);d,b=face_normal(actors[l]);v=(d-c).normalized()
    return min(float(a.normalized().dot(v)),float(b.normalized().dot(-v)))

def fit_sequence_v7(scene,cam,actors,spec,frame,sample_pose,n):
    """Multi-pose static fit; exact locked drift is replayed for shortlist checks.
    No motion keys, pose bases, timing or drift settings are changed."""
    import numpy as np
    import bpy
    from mathutils import Vector
    from film_direction import face_points,face_facing
    from library_camera import project
    from saying_hi_correction import meshes,object_visibility
    from film_composition import backdrop
    from film_behaviour import camera_calibrated
    p=spec["composition"];h,l=p["pair"];mode=p["interaction_mode"];single=mode.endswith("single")
    focus=l if mode in ("listener_single","ots_speaker") else h
    other=l if focus==h else h
    required=[focus] if single else [h,l]
    readable=[focus] if single or mode.startswith("ots") else required
    own_min=.80 if single else .72 if mode.startswith("ots") else .65
    idx=sorted(set(round((n-1)*v) for v in (0,.18,.36,.48,.62,.82,1)))
    # Reject proven intersection before spending time on an impossible camera.
    proof=[]
    for j in idx:
        sample_pose(j);q=physical_clearance(actors,p);a=axis_measure(actors,cam,p)
        proof.append({"index":j,"inter_actor":q["inter_actor_triangle_pairs"],"actor_well":q["actor_well_triangle_pairs"],"gap":a["face_center_gap"],"axis_pass":a["pass"],"head3d":partner_facing_3d(actors,p) if p.get("support") or p.get("require_3d_facing") else 1.,"physical_pass":q["pass"],"seat_support":{k:v for k,v in q.items() if k.startswith("seat") or k.startswith("other_actor_seat") or k.startswith("standing_support") or k.startswith("standing_sole")},"collision_details":{"inter_actor":q.get("inter_actor_details",[]),"actor_well":q.get("actor_well_details",[]),"fixtures":q.get("seat_fixture_details",[])}})
    if any(x["inter_actor"] or x["actor_well"] or not x.get("physical_pass",True) or x["gap"]<.30 or not x["axis_pass"] or x["head3d"]<.72 for x in proof):
        import json
        print("R12_PHYSICAL_REJECT "+json.dumps(proof),flush=True)
        raise RuntimeError("static marks fail physical or reciprocal-facing precheck")
    # Exact evaluated vertices at sampled gesture poses, not a front-facing proxy.
    snaps=[]
    for j in idx:
        sample_pose(j)
        snaps.append({k:{"face":np.asarray([tuple(v) for v in face_points(actors[k])]),"head":np.asarray([tuple(v) for v in head_points(actors[k])])} for k in (h,l)})
    sample_pose(0)
    hc={k:np.concatenate([s[k]["head"] for s in snaps]) for k in (h,l)}
    target0=np.mean([(v.min(axis=0)+v.max(axis=0))/2 for k,v in hc.items() if k in required],axis=0)
    well=bpy.data.objects[p["landmark_object"]];wm=meshes(well)
    wp=np.asarray([tuple(o.matrix_world@Vector(v)) for o in wm for v in o.bound_box])
    op=np.asarray([tuple(o.matrix_world@Vector(v)) for o in wm if "opening" in o.name.lower() or "rim" in o.name.lower() for v in o.bound_box])
    base=p["camera_axis"][:2];axis=np.asarray((*p["interaction_axis"],0))
    mid=np.mean([p["marks"][h],p["marks"][l]],axis=0)
    # Horizontal sensor fit: exact perspective projection, vectorized.
    sw=float(cam.data.sensor_width);aspect=scene.render.resolution_x/scene.render.resolution_y
    if cam.data.sensor_fit=="VERTICAL":sw=float(cam.data.sensor_height)*aspect
    def view(points,pos,right,up,forward):
        a=points-pos;d=a@forward
        if np.min(d)<=.01:return None
        return np.column_stack(((a@right)/d,(a@up)/d))
    def bounds(v,lens):
        q=v*np.asarray((lens/sw,lens/sw*aspect))+.5
        return np.array((q[:,0].min(),q[:,0].max(),q[:,1].min(),q[:,1].max()))
    def area(b):
        return max(0,min(1,b[1])-max(0,b[0]))*max(0,min(1,b[3])-max(0,b[2]))
    def crop(b,m=.045):return max(0,m-b[0])+max(0,b[1]-1+m)+max(0,m-b[2])+max(0,b[3]-1+m)
    def axis_deficit(a):
        if mode in ("profile","wide"):return max(0,abs(a)-.33)
        if mode=="open_two":return max(0,abs(a)-.53)
        return max(0,.40-a*(1 if mode in ("ots_listener","speaker_single") else -1))
    candidates=[];best_feas=0.;best_readable_feas=0.;best_readable_proof=None
    focal_frontier=[];focal_seen=set()
    roll_options=p.get("static_fit_options",{}).get("rolls",[p.get("static_roll_deg",0.)])
    assert roll_options and all(abs(float(r))<=32 for r in roll_options)
    dynamic_roll="rolls" in p.get("static_fit_options",{})
    exact_finalists=bool(p.get("exact_finalist_fit"))
    radial=mid.copy();radial[2]=0;radial/=np.linalg.norm(radial)
    if mode in ("profile","wide"):offs=(-19,-15,-10,-5,0,5,10,15,19)
    elif mode=="open_two":offs=(-32,-26,-18,-10,0,10,18,26,32)
    else:
        sign=1 if mode in ("ots_listener","speaker_single") else -1
        offs=tuple(sign*x for x in (25,32,40,48,56,64,70,76))
    # V10 uses a genuinely orthogonal interaction-axis camera basis.
    # The static camera search is refined around the measured failed azimuth,
    # never by changing motion keys or widening the permitted axis sector.
    opts=p.get("static_fit_options",{})
    # Search-only diagnostic option: the existing strict aggregate well
    # gate and per-shot native rays are unchanged. A partial well bounding
    # box must not reject otherwise valid open-two camera proposals.
    partial_landmark_search=bool(opts.get("partial_landmark_search",False))
    if partial_landmark_search:
        assert mode=="open_two" and {h,l}=={"narrator","ivy"}
    search_counts={"focal_interval":0,"well_projection_incomplete":0,"lens_reject":0,"shift_reject":0,"admitted":0}
    if opts.get("orthogonal_axis"):
        perp=np.asarray((axis[1],-axis[0],0.))
        if perp@radial<0:perp=-perp
        radial=perp/np.linalg.norm(perp)
    # Optional inward camera looks across the same physical well; no
    # landmark movement or visibility threshold changes.
    side=int(opts.get("camera_side",1));assert side in (-1,1)
    radial*=side
    offs=tuple(opts.get("offsets",offs))
    for off in offs:
        v=radial*math.cos(math.radians(off))+axis*math.sin(math.radians(off));lat=np.asarray((-v[1],v[0],0.))
        for dist in opts.get("distances",(2.2,3.0,4.0,5.5,7.4,9.5)):
            for elev in opts.get("elevations",(-.12,-.04,.04,.12,.20,.30,.42,.54,.66)):
                # Optional static off-axis optical aiming. Camera position is
                # held fixed for each orbit/elevation; aim and lens shift are
                # separately fitted. Default zero offset is identical to v7.
                for lateral_aim,vertical_aim in opts.get("static_aim_offsets",((0.,0.),)):
                    target=target0+lat*float(lateral_aim)+np.asarray((0.,0.,float(vertical_aim)))
                    pos=mid+v*dist+np.asarray((0,0,target0[2]+elev*dist))
                    cp=pos-mid;cp[2]=0;ad=axis_deficit(float(cp@axis/np.linalg.norm(cp)))
                    if ad>.025:continue
                    forward=target-pos;forward/=np.linalg.norm(forward)
                    right=np.cross(forward,np.asarray((0,0,1.)));right/=np.linalg.norm(right);up=np.cross(right,forward)
                    base_right,base_up=right,up
                    for roll_deg in roll_options:
                        roll=math.radians(roll_deg)
                        right,up=math.cos(roll)*base_right+math.sin(roll)*base_up,-math.sin(roll)*base_right+math.cos(roll)*base_up
                        hv={k:view(hc[k],pos,right,up,forward) for k in (h,l)}
                        fv={k:[view(s[k]["face"],pos,right,up,forward) for s in snaps] for k in (h,l)}
                        if any(hv[k] is None or any(q is None for q in fv[k]) for k in required):continue
                        unit={k:[float(np.ptp(q[:,1]))*aspect/sw for q in fv[k]] for k in required}
                        denom=min(min(v) for v in unit.values())
                        if denom<=1e-8:continue
                        union=np.concatenate([hv[k] for k in required])
                        ub=bounds(union,1.)
                        maxlens=min(.945/max(ub[1]-ub[0],1e-8),.945/max(ub[3]-ub[2],1e-8))
                        minlens=(.24 if single else .18)/denom
                        best_feas=max(best_feas,maxlens/minlens)
                        min_dot=1.
                        for k in readable:
                            for snap in snaps:
                                face=snap[k]["face"];normal=np.cross(face[1]-face[0],face[3]-face[0]);normal/=np.linalg.norm(normal)
                                toward=pos-face.mean(axis=0);toward/=np.linalg.norm(toward)
                                min_dot=min(min_dot,float(normal@toward))
                        if min_dot>=(.35 if single or mode.startswith("ots") else .12):
                            feasible_ratio=maxlens/minlens
                            if feasible_ratio>best_readable_feas:
                                best_readable_feas=feasible_ratio
                                if exact_finalists:
                                    best_readable_proof={"offset_deg":off,"distance":dist,"elevation":elev,"roll_deg":roll_deg,"position":list(map(float,pos)),"target":list(map(float,target)),"max_head_safe_lens":float(maxlens),"min_face_scale_lens":float(minlens),"limiting_axis":"horizontal" if ub[1]-ub[0]>=ub[3]-ub[2] else "vertical","union_width_at_min_face_lens":float((ub[1]-ub[0])*minlens),"union_height_at_min_face_lens":float((ub[3]-ub[2])*minlens),"min_camera_face_dot":float(min_dot),"per_actor_min_face_height_at_min_lens":{k:float(min(v)*minlens) for k,v in unit.items()}}
                        if maxlens/minlens<1.0:continue
                        search_counts["focal_interval"]+=1
                        wv=view(wp,pos,right,up,forward);ov=view(op,pos,right,up,forward)
                        if wv is None or ov is None:
                            search_counts["well_projection_incomplete"]+=1
                            if not partial_landmark_search:continue
                            # Conservative zero bounding-box credit for
                            # an incomplete projection. Native landmark_screen
                            # still measures real visible feature rays below.
                        for want in ((.244,.250,.265,.285) if single else (.1808,.182,.185,.191,.200)):
                            lens=want/denom
                            if not 12<=lens<=220 or lens>maxlens*1.025:
                                search_counts["lens_reject"]+=1;continue
                            for cy in opts.get("head_center_y",(.42,.52,.62,.70)):
                                ub=bounds(union,lens)
                                sx=(ub[0]+ub[1])/2-.5;sy=((ub[2]+ub[3])/2-cy)/aspect
                                if abs(sx)>.45 or abs(sy)>.65:
                                    search_counts["shift_reject"]+=1;continue
                                shift=np.asarray((sx,sx,sy*aspect,sy*aspect))
                                hb={k:bounds(hv[k],lens)-shift for k in required}
                                hs=sum(crop(b) for b in hb.values())
                                fb={k:[bounds(q,lens)-shift for q in fv[k]] for k in required}
                                fs=sum(max(crop(b) for b in vs) for vs in fb.values())
                                ratio=1 if single else min(min(a,b)/max(a,b) for a,b in zip(unit[h],unit[l]))
                                scale_def=max(0,.70-ratio)
                                other_pen=0
                                if single and hv[other] is not None:
                                    oh= bounds(hv[other],lens)-shift;other_pen=area(oh)/max(1e-8,(oh[1]-oh[0])*(oh[3]-oh[2]))
                                if not single:
                                    a,z=hb[h],hb[l];other_pen=max(0,min(a[1],z[1])-max(a[0],z[0]))*max(0,min(a[3],z[3])-max(a[2],z[2]))
                                w=bounds(wv,lens)-shift if wv is not None else np.zeros(4);o=bounds(ov,lens)-shift if ov is not None else np.zeros(4)
                                well_def=max(0,.20-area(w))+max(0,.05-area(o))
                                # A central opening can be above or below the heads; prefer its
                                # visible region rather than camera elevation for its own sake.
                                well_def+=.25*max(0,abs((o[0]+o[1])/2-.5)-.28)
                                facing=max(0,(.42 if single or mode.startswith("ots") else .15)-min_dot)
                                score=6000*hs+3000*fs+2500*ad+500*scale_def+850*other_pen+2800*facing+1200*well_def+15*abs(sx)+6*abs(sy)+(0.45*abs(roll_deg) if dynamic_roll else 0.)
                                candidate=(score,tuple(pos),tuple(target),float(lens),off,elev,dist,float(sx),float(sy),cy,float(roll_deg))
                                candidates.append(candidate);search_counts["admitted"]+=1
                                # Reserve distinct high-slack optical families independently
                                # of the landmark-weighted shortlist. A theoretical global
                                # feasible ratio is not enough if that camera is never tested.
                                if exact_finalists and min_dot>=(.35 if single or mode.startswith("ots") else .12):
                                    family=(off,elev,dist,roll_deg,cy)
                                    if family not in focal_seen:
                                        focal_seen.add(family)
                                        focal_frontier.append((maxlens/minlens,hs,fs,candidate))
    if partial_landmark_search:
        import json
        print("R12_PROPOSAL_FILTER_COUNTS "+json.dumps(search_counts),flush=True)
    if not candidates or (not single and best_readable_feas<1.0):
        import json
        proof={"max_ratio":best_feas,"readable_ratio":best_readable_feas,"required_readable_ratio":1.0}
        if exact_finalists:
            proof["best_readable_camera"]=best_readable_proof
            proof["world_head_envelopes"]={k:{"min":v.min(axis=0).tolist(),"max":v.max(axis=0).tolist()} for k,v in hc.items()}
            proof["sampled_face_centres"]=[{k:s[k]["face"].mean(axis=0).tolist() for k in (h,l)} for s in snaps]
        print("R12_FOCAL_REJECT "+json.dumps(proof),flush=True)
        raise RuntimeError("no readable head-safe focal envelope at the required 1.0 ratio")
    print("R12_ENVELOPE_FEASIBILITY",best_feas,flush=True)
    # Diverse shortlist: retain different elevations/azimuths before filling
    # from lowest envelope errors. Real evaluated ray visibility breaks ties.
    ordered=sorted(candidates,key=lambda x:x[0]);short=[];seen=set();chosen=set()
    # Broaden the shortlist by actual opening visibility, not merely the
    # projected well bounding box. These rays are a search heuristic only.
    if p.get("landmark_profile")=="draw_well_v2" and (not single or p.get("swept_optics_fit")):
        sample_pose(idx[len(idx)//2]);seen_land=set();land=[]
        ray_order=ordered
        if exact_finalists:
            diverse=[];families=set()
            for c in ordered:
                family=(c[5],c[9],c[4])
                if family not in families:
                    families.add(family);diverse.append(c)
            ray_order=diverse+ordered
        for c in ray_order:
            _,pos,target,lens,off,elev,dist,sx,sy,cy,roll_deg=c
            k=(off,elev,dist,cy,roll_deg)
            if k in seen_land:continue
            seen_land.add(k)
            if dynamic_roll:p["static_roll_deg"]=roll_deg
            cam.data.shift_x=sx;cam.data.shift_y=sy
            frame(scene,cam,Vector(pos),Vector(target),lens)
            lm=landmark_screen(scene,cam,p,grid=(16,24));ft=lm["feature_counts"]
            # Keep a strong envelope penalty; prioritize a real opening/rim.
            ls=c[0]+100*(ft["opening"]==0)+45*(ft["rim"]==0)+30*(ft["shaft"]==0)-min(20,ft["opening"])*2-20*lm["coverage"]
            if exact_finalists:
                # Coarse rays rank only; native 32x48 and RGB gates are unchanged.
                ls=c[0]+500*max(0,.70-lm["central_fraction"])+180*(ft["shaft"]<2)+160*(ft["opening"]<1)+100*(ft["rim"]<2)+150*max(0,.12-lm["height"])+100*max(0,.26-lm["width"])-40*lm["coverage"]
            land.append((ls,c))
            if len(land)>=(180 if exact_finalists else 112):break
        for _,c in sorted(land,key=lambda x:x[0])[:(32 if exact_finalists else 24)]:
            short.append(c);chosen.add(c)
        sample_pose(0)
    if exact_finalists:
        # Highest static focal feasibility and safe projected envelopes first.
        # Reserve both well-oriented and head-safe optical alternatives.
        families=set()
        for _,_,_,c in sorted(focal_frontier,key=lambda z:(z[1]>0,z[2]>0,-z[0],z[1]+z[2],z[3][0])):
            key=(c[4],c[5],c[6],c[10])
            if key in families or c in chosen:continue
            families.add(key);short.append(c);chosen.add(c)
            if len(families)>=16:break
    for c in ordered:
        key=(c[4],c[5],c[9],c[10])
        if key in seen or c in chosen:continue
        seen.add(key);short.append(c);chosen.add(c)
        if len(short)>=50:break
    for c in ordered:
        if c in chosen:continue
        short.append(c)
        if len(short)>=64:break
    if p.get("swept_optics_fit"):
        from film_interaction_swept_optics import fit as swept_optics
        # New static camera proposals are generated using all evaluated
        # locked frames and the unchanged drift formula. They are not
        # selected by the projection model; the native ray gates below
        # and the eventual all-frame rendered QC remain authoritative.
        refined=swept_optics(scene,cam,actors,spec,sample_pose,n,short,p.get("optical_seed_camera"),frame=frame)
        if refined:short=list(dict.fromkeys(refined+short))[:64]
    probes=[Vector((x,y,z)) for x in (-1.2,0,1.2) for y in (-1.2,0,1.2) for z in (.25,.85)]
    records=[{"candidate":c,"bad_head":0,"bad_face":0,"bad_axis":0,"min_own":1.,"max_external":0,"min_scale":1.,"min_ratio":1.,"bad_backdrop":0,"min_camera_face_dot":1.,"well_pass":0,"well_coverage":0.} for c in short]
    def place(c,j):
        _,pos,target,lens,off,_,_,sx,sy,_,roll_deg=c
        if dynamic_roll:p["static_roll_deg"]=roll_deg
        cam.data.shift_x=sx;cam.data.shift_y=sy
        state=dict(position=Vector(pos),target=Vector(target),lens=lens,selected_angle=off,probes=probes)
        camera_calibrated(scene,cam,actors,spec,frame,state,j,n)
    def feature_ratio(lm):
        f=lm["feature_counts"]
        return min(lm["central_fraction"]/.70,lm["coverage"]/(.055 if mode=="wide" else .033),lm["width"]/.26,lm["height"]/.12,f["rim"]/5,f["opening"]/4,f["shaft"]/8)
    # Evaluate all candidate cameras at the same deterministic sample poses.
    for j in idx:
        sample_pose(j)
        for r in records:
            place(r["candidate"],j)
            heads=head_bounds(scene,cam,actors,p)
            r["bad_head"]+=sum(not heads[k]["safe"] for k in required)
            a=axis_measure(actors,cam,p);r["bad_axis"]+=not a["pass"] or axis_deficit(a["camera_axis_dot"])>.025
            q={k:object_visibility(scene,cam,[actors[k].face],7,meshes(actors[k].root)) for k in required}
            own={k:object_visibility(scene,cam,[actors[k].face],7) for k in readable}
            r["max_external"]=max(r["max_external"],max(x["blocked"] for x in q.values()))
            r["min_own"]=min(r["min_own"],min(x["visible_fraction"] for x in own.values()))
            r["min_camera_face_dot"]=min(r["min_camera_face_dot"],min(face_facing(actors[k],cam) for k in readable))
            heights={k:project(scene,cam,face_points(actors[k])) for k in (h,l)}
            heights={k:max(0,b[3]-b[2]) for k,b in heights.items()}
            r["min_scale"]=min(r["min_scale"],min(heights[k] for k in required))
            r["bad_face"]+=sum(not x["safe"] for x in q.values())
            if not single:r["min_ratio"]=min(r["min_ratio"],min(heights.values())/max(1e-8,max(heights.values())))
            if single and heads[other]["safe"]:r["bad_face"]+=1
            if j==idx[len(idx)//2]:
                r["bad_backdrop"]+=not backdrop(scene,cam,p)["pass"]
                lm=landmark_screen(scene,cam,p);r["well_pass"]+=lm["pass"];r["well_coverage"]+=lm["coverage"];r["well_feature_min"]=min(r.get("well_feature_min",10.),feature_ratio(lm))
    def quality(r):
        return (bool(r["bad_backdrop"]),bool(r["bad_axis"]),bool(r["bad_head"]),bool(r["bad_face"]),r["min_scale"]<(.24 if single else .18),r["min_ratio"]<.67 if not single else False,r["max_external"]>0,r["min_own"]<own_min,r["min_camera_face_dot"]<(.35 if single or mode.startswith("ots") else .12))
    def rank(r):
        return (sum(quality(r)),quality(r),r["bad_head"]+r["bad_face"],r["max_external"],max(0,own_min-r["min_own"]),-r["well_pass"],-r.get("well_feature_min",0.) if p.get("swept_optics_fit") else 0.,-r["well_coverage"],r["candidate"][0])
    finalists=sorted(records,key=rank)[:(16 if exact_finalists else 12)]
    # Actual feature visibility at the same three frames as the preflight stills.
    for j in sorted(set((0,n-1))):
        sample_pose(j)
        for r in finalists:
            place(r["candidate"],j)
            lm=landmark_screen(scene,cam,p);r["well_pass"]+=lm["pass"];r["well_coverage"]+=lm["coverage"];r["well_feature_min"]=min(r.get("well_feature_min",10.),feature_ratio(lm))
    def final_rank(r):
        return (sum(quality(r)),quality(r),r["bad_head"]+r["bad_face"],r["max_external"],max(0,own_min-r["min_own"]),-r["well_pass"],-r.get("well_feature_min",0.) if p.get("swept_optics_fit") else 0.,-r["well_coverage"],r["candidate"][0])
    if exact_finalists:
        # Replay strongest finalist cameras on every locked pose before choosing.
        exact=[]
        for q in sorted(finalists,key=final_rank)[:(8 if mode in ("profile","open_two","wide") else 6)]:
            exact.append({"candidate":q["candidate"],"bad_head":0,"bad_face":0,"bad_axis":0,"min_own":1.,"max_external":0,"min_scale":1.,"min_ratio":1.,"bad_backdrop":0,"min_camera_face_dot":1.,"well_pass":0,"well_coverage":0.})
        for j in range(n):
            sample_pose(j)
            for r in exact:
                place(r["candidate"],j)
                heads=head_bounds(scene,cam,actors,p)
                r["bad_head"]+=sum(not heads[k]["safe"] for k in required)
                a=axis_measure(actors,cam,p)
                ca=a["camera_axis_dot"]
                axis_ok=abs(ca)<=.35 if mode in ("profile","wide") else abs(ca)<=.55 if mode=="open_two" else ca>=.38 if mode in ("ots_listener","speaker_single") else ca<=-.38
                r["bad_axis"]+=not a["pass"] or not axis_ok
                q={k:object_visibility(scene,cam,[actors[k].face],7,meshes(actors[k].root)) for k in required}
                own={k:object_visibility(scene,cam,[actors[k].face],7) for k in readable}
                r["max_external"]=max(r["max_external"],max(x["blocked"] for x in q.values()))
                r["min_own"]=min(r["min_own"],min(x["visible_fraction"] for x in own.values()))
                r["min_camera_face_dot"]=min(r["min_camera_face_dot"],min(face_facing(actors[k],cam) for k in readable))
                heights={k:project(scene,cam,face_points(actors[k])) for k in (h,l)}
                r["bad_face"]+=sum(not x["safe"] for x in q.values())
                if single:
                    ob=heights[other];r["bad_face"]+=bool(ob[4]>0 and .025<=ob[0]<=ob[1]<=.975 and .025<=ob[2]<=ob[3]<=.975 and ob[3]-ob[2]>=.08)
                heights={k:max(0,b[3]-b[2]) for k,b in heights.items()}
                r["min_scale"]=min(r["min_scale"],min(heights[k] for k in required))
                if not single:r["min_ratio"]=min(r["min_ratio"],min(heights.values())/max(1e-8,max(heights.values())))
                r["bad_backdrop"]+=not backdrop(scene,cam,p)["pass"]
                if j in (0,n//2,n-1):
                    lm=landmark_screen(scene,cam,p);r["well_pass"]+=lm["pass"];r["well_coverage"]+=lm["coverage"];r["well_feature_min"]=min(r.get("well_feature_min",10.),feature_ratio(lm))
        finalists=exact
    best=min(finalists,key=final_rank);_,pos,target,lens,off,_,_,sx,sy,_,roll_deg=best["candidate"]
    if dynamic_roll:p["static_roll_deg"]=roll_deg
    sample_pose(0)
    proof={k:v for k,v in best.items() if k!="candidate"}
    return {"position":list(pos),"target":list(target),"lens":lens,"azimuth_offset":off,"shift_x":sx,"shift_y":sy,"geometric_feasibility_max_lens_ratio":best_feas,"readable_feasibility_max_lens_ratio":best_readable_feas,"roll_deg":p.get("static_roll_deg",0.),"sequence_samples":idx,"sequence_fit_proof":proof}



def stage_pair_v8(task,trial):
    """Static sit/stand interview geometry. Existing seat adapter is used
    without editing rig, actor action keys, expression cues or pose bases.
    Staging at two physical levels separates the full head/arm envelopes."""
    t=stage_pair_v7(task,trial%12)
    s=t["stage"];p=s["behaviour"]["composition"];h,l=p["pair"];mode=p["interaction_mode"];ordinal=p["ordinal"]
    j=trial%16
    p.update(trial=trial,fit_version=7,sequence_fit=True,staging_version=8,static_roll_deg=0.,support=None,require_3d_facing=True)
    p.pop("locked_camera",None)
    if mode.endswith("single"):return t
    sc=s["declared_scene"]
    # The listener is seated using the already validated static leg/seat
    # geometry. The unchanged behaviour layer still owns the upper body.
    # In the first interview (23–25), the same seat family is available
    # across all three compositions.
    if l in sc["standing"]:sc["standing"].pop(l)
    if l not in sc["seated"]:sc["seated"].append(l)
    rad=rotate((0,-1),p["rim_azimuth_deg"]+[0,0,0,0,-8,8,-12,12,0,0,-8,8,-12,12,0,0][j]);axis=(-rad[1],rad[0])
    if ordinal>=3 and j in (5,7,9,11,13,15) and mode!="wide":axis=tuple(-v for v in axis)
    sep=[.60,.68,.76,.84,.68,.78,.90,1.02,.72,.82,.92,1.04,.78,.90,1.02,1.14][j]
    rr=[2.42,2.50,2.58,2.66,2.42,2.55,2.65,2.76,2.45,2.55,2.65,2.76,2.45,2.58,2.70,2.82][j]
    if mode.startswith("ots"):
        sep+=.18
    if mode=="wide":
        sep-=.04
    # Different levels change the physical swept volumes, not actor scale.
    # Only a few variants use a raised narrator, with a real plaza step.
    nz=[0,0,0,0,0,0,0,0,.12,.18,.24,.30,.18,.24,.30,.36][j]
    lz=[0,0,0,0,.12,.12,.18,.18,0,0,0,0,.12,.12,.18,.18][j]
    if mode=="wide":nz=0.;lz=0.
    mid=tuple(v*rr for v in rad)
    hp=[mid[k]-axis[k]*sep/2 for k in range(2)]+[nz]
    lp=[mid[k]+axis[k]*sep/2 for k in range(2)]+[lz]
    # Offset the two shoulder envelopes using asymmetric open-outs. Body
    # facing still must clear .94 and evaluated head facing .72.
    hd,ld=[(19.8,19.8),(12,19.8),(19.8,12),(19.8,19.8),(19.8,5),(5,19.8),(19.8,-6),(-6,19.8),(19.8,19.8),(15,19.8),(19.8,15),(19.8,19.8),(19.8,5),(5,19.8),(19.8,-6),(-6,19.8)][j]
    hv=norm(tuple(axis[k]*math.cos(math.radians(hd))+rad[k]*math.sin(math.radians(hd)) for k in range(2)))
    lv=norm(tuple(-axis[k]*math.cos(math.radians(ld))+rad[k]*math.sin(math.radians(ld)) for k in range(2)))
    sc["standing"][h].update(position=hp,yaw_deg=yaw(hv))
    sc.setdefault("seat_marks",{})[l]={"xyz":lp,"yaw_deg":yaw(lv)}
    off={"profile":0,"open_two":-10,"wide":0,"ots_listener":48,"ots_speaker":-48}[mode]
    ca=norm(tuple(rad[k]*math.cos(math.radians(off))+axis[k]*math.sin(math.radians(off)) for k in range(2)))
    p.update(interaction_axis=list(axis),camera_axis=[*ca,0],camera_offset_deg=off,marks={h:hp,l:lp},root_yaws={h:yaw(hv),l:yaw(lv)},seat_staging={"actor":l,"static_leg_adapter":True,"declared_ground_z":lz})
    if nz:
        p["support"]={"actor":h,"top_z":nz,"position":hp[:2],"dimensions":[.98,.96,nz]}
    # Seat sole support is explicit when the seat is on a raised plaza level.
    if lz:p["seat_foot_support"]={"actor":l,"top_z":lz}
    return t


def build_seated_foot_support(policy,actors,static_seating=None):
    if not policy.get("seat_foot_support"):return
    import bpy
    from render_demo import cube,material
    q=policy["seat_foot_support"];z=q["top_z"]
    # These are the exact lower-limb meshes and sole positions returned
    # by the seat solver, not a name match against unrelated leg meshes.
    m=dict(static_seating or []).get(q["actor"],{})
    soles=m.get("sole_world",[]);footprints=m.get("sole_footprints_world",[])
    if len(soles)!=2 or len(footprints)!=2:
        raise RuntimeError("missing calibrated seat solver sole geometry")
    if max(abs(v[2]-z) for v in soles)>.055:
        raise RuntimeError("raised seat sole plane not supported: "+str(soles)+" expected "+str(z))
    lo=[min(v[0][k] for v in footprints) for k in range(2)]
    hi=[max(v[1][k] for v in footprints) for k in range(2)]
    root=bpy.data.objects[policy["scenery_root"]];mat=material("R12 plaza seat step stone",(.52,.46,.35))
    cube("Piazza cobblestone seated foot step",((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,z/2),(hi[0]-lo[0]+.06,hi[1]-lo[1]+.06,z),mat,root,bevel=.01)
    bpy.context.view_layer.update()

def complete_physical_clearance(actors,policy):
    import bpy
    from r6_character import mesh_points,bounds
    from saying_hi_correction import meshes,tree_for_object
    from character_motion_correction import rear_hip
    h,l=policy["pair"]
    # Articulation creates independently transformed meshes, not necessarily
    # children of actor.root. Include the complete registered mesh inventory.
    def inventory(a):
        return list(dict.fromkeys(o for o in meshes(a.root)+list(a.meshes)+list(a.accessories) if o.type=="MESH" and not o.hide_render and len(o.data.polygons)))
    objects={k:inventory(actors[k]) for k in (h,l)}
    cache={};trees={}
    def box(o):
        if o not in cache:cache[o]=bounds(mesh_points(o))
        return cache[o]
    def tree(o):
        if o not in trees:trees[o]=tree_for_object(o)
        return trees[o]
    def overlap(a,b):
        n=0;details=[]
        for x in a:
            lo,hi=box(x)
            for y in b:
                flo,fhi=box(y)
                if any(hi[j]<flo[j] or fhi[j]<lo[j] for j in range(3)):continue
                v=len(tree(x).overlap(tree(y)))
                if v:n+=v;details.append([x.name,y.name,v])
        return n,details
    pairs,details=overlap(objects[h],objects[l])
    wm=meshes(bpy.data.objects[policy["landmark_object"]])
    wp,wd=overlap(objects[h]+objects[l],wm)
    out={"complete_actor_mesh_inventory":True,"actor_mesh_counts":{k:len(v) for k,v in objects.items()},"detached_actor_mesh_counts":{k:sum(o not in meshes(actors[k].root) for o in v) for k,v in objects.items()},"inter_actor_triangle_pairs":pairs,"actor_well_triangle_pairs":wp,"inter_actor_details":details,"actor_well_details":wd,"pass":pairs==0 and wp==0}
    sid=policy.get("seat_staging",{}).get("actor")
    if sid:
        other=h if sid==l else l
        seat=bpy.data.objects.get("seat "+sid);ped=bpy.data.objects.get("pedestal "+sid)
        foot=bpy.data.objects.get("Piazza cobblestone seated foot step")
        step=bpy.data.objects.get("Piazza cobblestone interview step")
        fixtures=[o for q in (seat,ped,foot) if q for o in meshes(q)]
        fp,fd=overlap(objects[other],fixtures)
        sp,sd=overlap(objects[sid],meshes(step)) if step else (0,[])
        seat_top=max(v.z for v in mesh_points(seat)) if seat else None
        hip=float(rear_hip(actors[sid])[0])
        err=abs(hip-seat_top) if seat_top is not None else None
        support_ok=err is not None and err<=.055
        out.update(other_actor_seat_triangle_pairs=fp,seated_actor_other_step_triangle_pairs=sp,seat_fixture_details=fd+sd,seat_hip_to_top_error=err,seat_support_pass=support_ok)
        out["pass"]=out["pass"] and fp==0 and sp==0 and support_ok
    q=policy.get("support")
    if q and q.get("evaluated_sole_support"):
        cid=q["actor"];other=l if cid==h else h
        step=bpy.data.objects.get("Piazza cobblestone interview step")
        assert step is not None
        lo,hi=box(step);feet=evaluated_standing_sole_vertices(actors[cid])
        foot_error=max(abs(min(v.z for v in foot)-hi.z) for foot in feet)
        inset=.02
        foot_inside=all(lo.x+inset<=v.x<=hi.x-inset and lo.y+inset<=v.y<=hi.y-inset for foot in feet for v in foot)
        sole_outside=max(0.,max(max(lo.x+inset-v.x,v.x-(hi.x-inset),lo.y+inset-v.y,v.y-(hi.y-inset)) for foot in feet for v in foot))
        other_pairs,other_details=overlap(objects[other],meshes(step))
        well_pairs,well_details=overlap(meshes(step),wm)
        # Check physical steps against other seat fixtures as well.
        fixture_objects=[]
        if sid:
            for name in ("seat "+sid,"pedestal "+sid,"Piazza cobblestone seated foot step"):
                obj=bpy.data.objects.get(name)
                if obj:fixture_objects+=meshes(obj)
        fixture_pairs,fixture_details=overlap(meshes(step),fixture_objects)
        support_ok=foot_error<=.055 and foot_inside and other_pairs==0 and well_pairs==0 and fixture_pairs==0
        out.update(standing_support_pass=support_ok,standing_sole_error=foot_error,standing_sole_inside=foot_inside,
                   standing_sole_outside_xy_max=sole_outside,standing_support_margin=policy["support"].get("sole_margin",.22),
                   standing_support_bounds={"min":list(lo),"max":list(hi)},standing_support_other_actor_pairs=other_pairs,standing_support_well_pairs=well_pairs,
                   standing_support_fixture_pairs=fixture_pairs,standing_support_details=other_details+well_details+fixture_details)
        out["pass"]=out["pass"] and support_ok
    return out

def stage_pair_v9(task,trial):
    """Supported static height/depth stagger; no gesture-track alterations."""
    t=stage_pair_v8(task,trial%16)
    sc=t["stage"]["declared_scene"];p=t["stage"]["behaviour"]["composition"];h,l=p["pair"];mode=p["interaction_mode"]
    p.update(trial=trial,staging_version=9,complete_actor_mesh_qc=True,static_roll_deg=0.,support=None,require_3d_facing=True)
    p.pop("locked_camera",None);p.pop("seat_foot_support",None)
    j=trial%24
    if mode.endswith("single"):return t
    # Ground-level narrator, raised listener seat; alternate seat orientation
    # and separation on physical marks rather than modifying the pose bases.
    # Supported raised seat shortens the vertical face-center discrepancy and
    # lets the locked arm sweep pass at a different height from the listener.
    base_sep=([.65,.78,.92,1.06,1.18,1.32] if mode in ("profile","wide") else [.92,1.06,1.20,1.32,1.44,1.56])
    sep=base_sep[j%6];level=[.18,.32,.46,.58][j//6]
    if mode.startswith("ots"):sep+=.12
    rad=rotate((0,-1),p["rim_azimuth_deg"]+[-12,0,12,0,-8,8][j%6])
    axis=(-rad[1],rad[0])
    if j//6 in (1,3) and p["ordinal"]>=3 and mode!="wide":axis=tuple(-v for v in axis)
    rr=2.60+[0,.08,.15,.22,.30,.38][j%6]
    mid=tuple(v*rr for v in rad)
    hp=[mid[k]-axis[k]*sep/2 for k in range(2)]+[0.]
    lp=[mid[k]+axis[k]*sep/2 for k in range(2)]+[level]
    hd,ld=[(19.8,19.8),(12,19.8),(19.8,12),(19.8,0),(0,19.8),(16,16)][j%6]
    hv=norm(tuple(axis[k]*math.cos(math.radians(hd))+rad[k]*math.sin(math.radians(hd)) for k in range(2)))
    lv=norm(tuple(-axis[k]*math.cos(math.radians(ld))+rad[k]*math.sin(math.radians(ld)) for k in range(2)))
    sc["standing"][h].update(position=hp,yaw_deg=yaw(hv))
    sc["seat_marks"][l]={"xyz":lp,"yaw_deg":yaw(lv)}
    off={"profile":0,"open_two":-10,"wide":0,"ots_listener":48,"ots_speaker":-48}[mode]
    ca=norm(tuple(rad[k]*math.cos(math.radians(off))+axis[k]*math.sin(math.radians(off)) for k in range(2)))
    p.update(interaction_axis=list(axis),camera_axis=[*ca,0],camera_offset_deg=off,marks={h:hp,l:lp},root_yaws={h:yaw(hv),l:yaw(lv)},seat_staging={"actor":l,"static_leg_adapter":True,"declared_ground_z":level},seat_foot_support={"actor":l,"top_z":level})
    # The static roll is an optional composition choice, bounded as in v7.
    if j//6>=2:
        tangent=(-rad[1],rad[0]);sign=sum(a*b for a,b in zip(axis,tangent))
        p["static_roll_deg"]=sign*([0,8,12,0,8,12][j%6])
    return t
