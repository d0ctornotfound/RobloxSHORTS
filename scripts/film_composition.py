"""Story-agnostic composition fit; caller supplies location, landmark and allowed camera sector."""
import math,re
def names(ob):
    out=[]
    while ob is not None:
        out.append(ob.name);ob=ob.parent
    return " / ".join(out)

def backdrop(scene,cam,policy):
    import bpy
    from mathutils import Vector
    f=cam.data.view_frame(scene=scene)
    xlo=min(v.x/-v.z for v in f);xhi=max(v.x/-v.z for v in f)
    ylo=min(v.y/-v.z for v in f);yhi=max(v.y/-v.z for v in f)
    allowed=re.compile(policy["square_tags"],re.I);forbid=re.compile(policy["forbidden_tags"],re.I)
    native=policy["scenery_root"];landmark=policy["landmark_object"].lower()
    deps=bpy.context.evaluated_depsgraph_get();hits=[];bad=[];good=[];unknown=[]
    for x in (.08,.27,.50,.73,.92):
        for y in (.12,.32,.52,.72,.88):
            d=(cam.matrix_world.to_3x3()@Vector((xlo+(xhi-xlo)*x,ylo+(yhi-ylo)*y,-1))).normalized()
            origin=cam.location.copy()
            for _ in range(35):
                hit,p,_,_,ob,_=scene.ray_cast(deps,origin,d,distance=150)
                if not hit:break
                ob=ob.original;label=names(ob)
                if not ob.hide_render and native.lower() in label.lower():
                    hits.append(label)
                    if landmark in label.lower():good.append(label)
                    elif forbid.search(label):bad.append(label)
                    elif allowed.search(label):good.append(label)
                    else:unknown.append(label)
                    break
                origin=p+d*.003
    return {"pass":not bad and len(good)>=3,"square_hits":len(good),"forbidden_hits":len(bad),"unknown_hits":len(unknown),"native_hits":len(hits),"square_objects":sorted(set(good)),"forbidden_objects":sorted(set(bad)),"unknown_objects":sorted(set(unknown)),"rays":25}

def fit(scene,cam,actors,spec,frame):
    import bpy
    from mathutils import Vector
    from film_direction import face_points,center
    from library_camera import project
    from saying_hi_correction import object_visibility,meshes
    p=spec["composition"];hero=actors[spec["principal"]]
    aa=[hero]+[a for k,a in actors.items() if k!=spec["principal"] and spec["actors"][k]["state"]=="LISTENING"]
    probes=[Vector((x,y,z)) for x in (-1.2,0,1.2) for y in (-1.2,0,1.2) for z in (.25,.85)]
    if p.get("locked_camera"):
        f=p["locked_camera"]
        return dict(position=Vector(f["position"]),target=Vector(f["target"]),lens=f["lens"],selected_angle=f["azimuth_offset"],probes=probes,composition_fit=f)
    if p.get("interaction_mode"):
        from film_interaction import fit as interaction_fit
        return interaction_fit(scene,cam,actors,spec,frame)
    faces=[face_points(a) for a in aa];mid=center([x for q in faces for x in q])
    hp=faces[0];ax=Vector(p["camera_axis"]);ax.z=0;ax.normalize()
    well=bpy.data.objects.get(p["landmark_object"]);wm=meshes(well) if well else []
    if not wm:raise ValueError("missing declared landmark")
    wp=[o.matrix_world@Vector(v) for o in wm for v in o.bound_box]
    candidates=[]
    third=p.get("iteration")==3
    second=p.get("iteration") in (2,3)
    for off in ((0,-5,5,-10,10,-16,16) if third else (0,-6,6,-12,12)):
        th=math.radians(off);v=Vector((ax.x*math.cos(th)-ax.y*math.sin(th),ax.x*math.sin(th)+ax.y*math.cos(th),0));lat=Vector((-v.y,v.x,0))
        for dist in ((3.0,3.8,4.6) if third else (3.5,4.8,6.0) if second else (2.6,3.6,4.8)):
            for elev in p["elevations"]:
                for drop in ((.20,.35,.50,.65) if second else (.06,.17,.30,.43)):
                    for side in ((-.40,-.25,-.12,0,.12,.25,.40) if third else (-.22,-.11,0,.11,.22) if second else (-.10,0,.10)):
                        target=mid-Vector((0,0,drop))+lat*side
                        pos=target+v*dist+Vector((0,0,elev*dist))
                        frame(scene,cam,pos,target,35)
                        h=project(scene,cam,hp);hh=h[3]-h[2]
                        if h[4]<=0 or hh<=0:continue
                        for desired in ((.268,.280) if third else (.275,.288) if second else (.252,.265)):
                            lens=35*desired/hh
                            if not 12<=lens<=180:continue
                            frame(scene,cam,pos,target,lens)
                            bb=[project(scene,cam,f) for f in faces]
                            crop=sum(max(0,.055-b[0])+max(0,b[1]-.945)+max(0,.055-b[2])+max(0,b[3]-.945) for b in bb)
                            if any(b[4]<=0 for b in bb):crop+=10
                            overlap=sum(max(0,min(bb[0][1],b[1])-max(bb[0][0],b[0]))*max(0,min(bb[0][3],b[3])-max(bb[0][2],b[2])) for b in bb[1:])
                            w=project(scene,cam,wp);ww=max(0,min(1,w[1])-max(0,w[0]));wh=max(0,min(1,w[3])-max(0,w[2]))
                            deficit=max(0,.12-ww)+max(0,.10-wh)
                            score=(900*crop+1200*overlap+15*deficit if third else 300*crop+120*overlap+20*deficit)+abs(off)*.012+abs(desired-.255)
                            candidates.append((score,pos.copy(),target.copy(),lens,off))
    if not candidates:raise ValueError("no composition candidates")
    seen=set();short=[]
    for c in sorted(candidates,key=lambda z:z[0]):
        k=(c[4],round((c[1]-c[2]).length,1),round(c[2].z,1),round(c[1].z,1))
        if k in seen:continue
        seen.add(k);short.append(c)
        if len(short)>=(64 if third else 48 if second else 32):break
    best=None
    for score,pos,target,lens,off in short:
        frame(scene,cam,pos,target,lens)
        fv=[object_visibility(scene,cam,[a.face],7,meshes(a.root)) for a in aa]
        w=object_visibility(scene,cam,wm,5);b=w["bounds"];ww=max(0,min(1,b[1])-max(0,b[0]));wh=max(0,min(1,b[3])-max(0,b[2]))
        wp=w["samples"]>0 and w["visible_fraction"]>=.25 and ww>=.06 and wh>=.04
        bg=backdrop(scene,cam,p)
        rank=(not bg["pass"],sum(not x["safe"] or x["blocked"]!=0 for x in fv),not wp,sum(x["blocked"] for x in fv),-w["visible_fraction"],score) if second else (not bg["pass"],sum(not x["safe"] or x["blocked"]!=0 for x in fv),not wp,sum(x["blocked"] for x in fv),score)
        if best is None or rank<best[0]:best=(rank,pos,target,lens,off,fv,w,bg)
    rank,pos,target,lens,off,fv,w,bg=best
    return dict(position=pos,target=target,lens=lens,selected_angle=off,probes=probes,composition_fit={"score":list(rank),"position":list(pos),"target":list(target),"lens":lens,"azimuth_offset":off,"entry_faces":fv,"entry_landmark":w,"entry_backdrop":bg})
