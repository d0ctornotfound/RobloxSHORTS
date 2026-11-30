"""Story-agnostic film-layer behaviour; continuous_v2 supersedes held poses.
No chapter code is changed. Exact frame indices are the sequencing clock.
"""
import math, hashlib
STATES=("PERFORMING","LISTENING","BACKGROUND")
FPS=30
# Upper-body posture overlays; the adapter MUST provide calibrated seat support.
# Arms use the existing rigid R6 shoulder solver (no fabricated elbow IK).
POSES={
 "stand_neutral": {"head":[0,0,0],"torso":[0,0,0]},
 "stand_explain": {"head":[.06,0,-.06],"torso":[.025,0,0],"arms":{"0":[.26,-.83,-.35]}},
 "stand_question": {"head":[-.06,0,.09],"torso":[0,0,0],"arms":{"0":[.28,-.82,-.42]}},
 "stand_reflect": {"head":[.12,0,-.04],"torso":[.02,0,0],"arms":{"0":[.15,-.55,-.82]}},
 "seated_attentive": {"seated":True,"head":[0,0,0],"torso":[0,0,0]},
 "seated_slumped": {"seated":True,"head":[.13,0,0],"torso":[.13,0,0]},
 "seated_leaning": {"seated":True,"head":[-.06,0,.05],"torso":[.10,0,0]},
 "seated_cheek_on_hand": {"seated":True,"requires_contact":"cheek","head":[.04,0,.13],"torso":[.06,0,0],"arms":{"0":[.30,-.55,.72]}},
 "seated_writing": {"seated":True,"requires_contact":"writing_surface","head":[.18,0,0],"torso":[.08,0,0],"arms":{"0":[.12,-.75,-.50]}}
}
ANGLES={
 "front_mcu":{"azimuth_deg":0,"face_height":.32,"drop":.25},
 "side_profile":{"azimuth_deg":55,"face_height":.30,"drop":.23},
 "over_shoulder":{"azimuth_deg":-32,"face_height":.32,"drop":.24},
 "geography_wide":{"azimuth_deg":0,"face_height":.15,"drop":.45}
}
def validate_held(spec,n):
    if not 1<=n:raise ValueError("empty behaviour segment")
    actors=spec["actors"]; angles=spec["angle_set"]; chosen=spec["angle"]
    if chosen not in angles or any(x not in ANGLES for x in angles):raise ValueError("undeclared angle")
    if not spec.get("cut_cue"):raise ValueError("missing narration cut cue")
    for cid,a in actors.items():
        state=a["state"]; holds=a["holds"]
        if state not in STATES or not holds or holds[0]["start"]!=0:raise ValueError("bad actor state "+cid)
        if state!="PERFORMING" and len(holds)>2:raise ValueError("more than one pointed reaction "+cid)
        if state!="PERFORMING" and len(holds)==2 and not holds[1].get("cue"):raise ValueError("unmotivated reaction "+cid)
        for i,h in enumerate(holds):
            end=holds[i+1]["start"] if i+1<len(holds) else n
            if not 0<=h["start"]<end<=n:raise ValueError("invalid hold")
            if state=="PERFORMING" and not 15<=end-h["start"]<=90:raise ValueError("performer hold outside 0.5–3s")
            q=POSES[h["pose"]]
            if q.get("seated") and not a.get("seat_supported"):raise ValueError("seated posture needs measured support")
            if q.get("requires_contact") and not a.get("contact_verified"):raise ValueError("posture requires adapter contact proof")
            if not h.get("expression"):raise ValueError("missing expression")
    if actors[spec["principal"]]["state"]!="PERFORMING":raise ValueError("principal must perform")
def hold_at(holds,index):
    return next(h for h in reversed(holds) if h["start"]<=index)
def apply_held(actors,spec,index,n,seconds,signature):
    import bpy
    validate_held(spec,n)
    if set(actors)!=set(spec["actors"]):raise ValueError("every staged actor must have a behaviour state")
    out={}
    for cid,actor in actors.items():
        a=spec["actors"][cid]; h=hold_at(a["holds"],index); q=POSES[h["pose"]]
        # Absolute authored pose, not interpolation. Same value at every sample.
        for bone in ("head","torso"):
            actor.set_bone(bone,tuple(h.get(bone,q.get(bone,[0,0,0]))))
        arms={**q.get("arms",{}),**h.get("arms",{})}
        for arm,v in arms.items():actor.aim_arm(int(arm),tuple(v))
        actor.pose(h["expression"])
        bpy.context.view_layer.update()
        out[cid]={"state":a["state"],"hold_start":h["start"],"pose_name":h["pose"],"expression":h["expression"],"cue":h.get("cue"),"base_pose":signature(actor),"breath_rad":0.0}
        # Blink is existing Chapter 2 overlay. Default breath zero; opt-in tiny
        # background/listener breathing only, no sway, no autonomous glances.
        amp=float(a.get("breath_rad",0))
        cap=.0065 if a["state"]=="BACKGROUND" else .001 if a["state"]=="LISTENING" else 0
        if not 0<=amp<=cap:raise ValueError("breath cap exceeded")
        if amp and not a.get("seat_supported") and not a.get("contact_verified"):
            phase=int(hashlib.sha256(cid.encode()).hexdigest()[:8],16)/2**32
            from mathutils import Euler
            bone=actor.bones["torso"]
            angle=amp*math.sin(math.tau*(seconds*.18+phase))
            bone.matrix_basis=bone.matrix_basis@Euler((angle,0,0)).to_matrix().to_4x4()
            out[cid]["breath_rad"]=angle
    bpy.context.view_layer.update()
    for cid,actor in actors.items():out[cid]["render_pose"]=signature(actor)
    return out
def camera_held(scene,cam,actors,spec,frame,state):
    from mathutils import Vector
    from film_direction import face_points,center
    from library_camera import project
    if not state:
        a=ANGLES[spec["angle"]]; hero=actors[spec["principal"]]
        pts=face_points(hero);target=center(pts)
        target.z-=a["drop"]
        axis=Vector(spec["camera_axis"]);theta=math.radians(a["azimuth_deg"])
        axis=Vector((axis.x*math.cos(theta)-axis.y*math.sin(theta),axis.x*math.sin(theta)+axis.y*math.cos(theta),spec.get("camera_elevation",.10))).normalized()
        target+=Vector(spec.get("target_offset",[0,0,0]))
        pos=target+axis*spec.get("distance",3.8);lens=35
        frame(scene,cam,pos,target,lens)
        bounds=project(scene,cam,pts);height=bounds[3]-bounds[2]
        if height<=0 or bounds[4]<=0:raise ValueError("principal behind camera")
        lens=max(12,min(100,lens*a["face_height"]/height))
        state.update(position=pos.copy(),target=target.copy(),lens=lens)
    frame(scene,cam,state["position"],state["target"],state["lens"])
    return {"angle":spec["angle"],"matrix":[float(x) for row in cam.matrix_world for x in row],"lens":float(cam.data.lens)}

# Round 9: keyframed actions, not a procedural idle loop. Legacy Round 8
# configs continue to decode with the original implementation.
def validate(spec,n):
    if spec.get("model")!="continuous_v2":return validate_held(spec,n)
    if n<2 or not spec.get("cut_cue") or spec["angle"] not in spec["angle_set"]:raise ValueError("invalid continuous beat")
    if spec["actors"][spec["principal"]]["state"]!="PERFORMING":raise ValueError("principal must perform")
    for cid,a in spec["actors"].items():
        state=a["state"]; holds=a["holds"]
        if state not in STATES or not holds or holds[0]["start"]!=0:raise ValueError("bad actor "+cid)
        if state!="PERFORMING" and (len(holds)>2 or (len(holds)==2 and not holds[1].get("cue"))):raise ValueError("unmotivated reaction "+cid)
        for h in holds:
            if not 0<=h["start"]<n or h["pose"] not in POSES or not h.get("expression"):raise ValueError("bad pose")
            q=POSES[h["pose"]]
            if q.get("seated") and not a.get("seat_supported"):raise ValueError("seat support missing")
            if q.get("requires_contact") and not a.get("contact_verified"):raise ValueError("contact missing")
        if state=="PERFORMING":
            tracks=a.get("action_tracks",{})
            if not a.get("action_cue") or not tracks or not {"head","torso","arm0"}<=set(tracks):raise ValueError("performer needs purposeful motion "+cid)
            for k,keys in tracks.items():
                if k not in ("head","torso","arm0","arm1") or len(keys)<3 or keys[0][0]!=0 or keys[-1][0]!=1 or any(x[0]>=y[0] for x,y in zip(keys,keys[1:])):raise ValueError("invalid action keys "+k)
                if all(x[1]==keys[0][1] for x in keys):raise ValueError("frozen track "+k)
        elif a.get("action_tracks"):raise ValueError("listener/background ambient action")
    if spec.get("camera_mode","drift")=="locked" and not spec.get("lock_reason"):raise ValueError("unmotivated locked camera")

def action_at(keys,u):
    for (lo,a),(hi,b) in zip(keys,keys[1:]):
        if u<=hi:
            w=max(0,min(1,(u-lo)/(hi-lo)));w=w*w*(3-2*w)
            return tuple(x+(y-x)*w for x,y in zip(a,b))
    return tuple(keys[-1][1])

def apply(actors,spec,index,n,seconds,signature):
    if spec.get("model")!="continuous_v2":return apply_held(actors,spec,index,n,seconds,signature)
    import bpy
    validate(spec,n)
    if set(actors)!=set(spec["actors"]):raise ValueError("undeclared actor")
    u=index/max(1,n-1);out={}
    if spec.get("calibration")=="round10":
        # Slow the middle restraint region without a zero-velocity plateau.
        u=action_at([[0,[0]],[.40,[.48]],[.55,[.50]],[1,[1]]],u)[0]
    for cid,actor in actors.items():
        a=spec["actors"][cid];h=hold_at(a["holds"],index);q=POSES[h["pose"]];tracks=a.get("action_tracks",{})
        for bone in ("head","torso"):
            base=h.get(bone,q.get(bone,[0,0,0]))
            actor.set_bone(bone,tuple(x+y for x,y in zip(base,action_at(tracks[bone],u))) if bone in tracks else tuple(base))
        arms={**q.get("arms",{}),**h.get("arms",{})}
        for arm,v in arms.items():
            name="arm"+str(arm);aim=action_at(tracks[name],u) if name in tracks else tuple(v)
            if name in tracks and name in a.get("composition_arm_base",{}):
                from mathutils import Vector
                rot=Vector(tracks[name][0][1]).normalized().rotation_difference(Vector(a["composition_arm_base"][name]).normalized())
                aim=rot@Vector(aim)
            actor.aim_arm(int(arm),aim)
        actor.pose(h["expression"])
        bpy.context.view_layer.update()
        out[cid]={"state":a["state"],"hold_start":h["start"],"pose_name":h["pose"],"expression":h["expression"],"cue":h.get("cue"),"action_cue":a.get("action_cue"),"base_pose":signature(actor),"breath_rad":0.0}
        amp=float(a.get("breath_rad",0));cap=.001 if a["state"]=="LISTENING" else 0
        if not 0<=amp<=cap:raise ValueError("ambient motion cap exceeded")
        if amp and not a.get("seat_supported") and not a.get("contact_verified"):
            from mathutils import Euler
            phase=int(hashlib.sha256(cid.encode()).hexdigest()[:8],16)/2**32
            angle=amp*math.sin(math.tau*(seconds*.18+phase))
            bone=actor.bones["torso"];bone.matrix_basis=bone.matrix_basis@Euler((angle,0,0)).to_matrix().to_4x4()
            out[cid]["breath_rad"]=angle
    bpy.context.view_layer.update()
    for cid,actor in actors.items():out[cid]["render_pose"]=signature(actor)
    return out

def camera(scene,cam,actors,spec,frame,state,index=0,n=1):
    if spec.get("model")!="continuous_v2":return camera_held(scene,cam,actors,spec,frame,state)
    import bpy
    from mathutils import Vector
    from film_direction import face_points,center
    from library_camera import project
    from saying_hi_correction import object_visibility,meshes
    if spec.get("calibration")=="round10":return camera_calibrated(scene,cam,actors,spec,frame,state,index,n)
    if not state:
        hero=actors[spec["principal"]];hp=face_points(hero);others=[a for k,a in actors.items() if k!=spec["principal"] and spec["actors"][k]["state"]=="LISTENING"]
        faces=[hp]+[face_points(a) for a in others];allpts=[p for group in faces for p in group]
        mid=center(allpts);axis=Vector(spec["camera_axis"]);axis.z=0;axis.normalize()
        angle={"front_mcu":0,"side_profile":35,"over_shoulder":-30,"geography_wide":0}[spec["angle"]]
        well=bpy.data.objects.get("Piazza fountain");wm=meshes(well) if well else []
        # Search geometry first, then actual face/landmark rays for a bounded
        # shortlist. Deterministic first-frame solution reused by every chunk.
        candidates=[]
        for deg in (angle,angle-12,angle+12,angle-24,angle+24,0):
            th=math.radians(deg);v=Vector((axis.x*math.cos(th)-axis.y*math.sin(th),axis.x*math.sin(th)+axis.y*math.cos(th),0))
            for dist in (2.2,2.8,3.5,4.3):
                for drop in (.06,.20,.34):
                    for desired in (.275,.30,.33):
                        target=mid-Vector((0,0,drop));pos=target+v*dist+Vector((0,0,.13*dist))
                        frame(scene,cam,pos,target,35)
                        b=project(scene,cam,hp);height=b[3]-b[2]
                        if b[4]<=0 or height<=0:continue
                        lens=max(12,min(180,35*desired/height))
                        frame(scene,cam,pos,target,lens)
                        bb=[project(scene,cam,p) for p in faces]
                        # Use generous 6% entry margin to leave room for action/drift.
                        crop=sum(max(0,.06-x[0])+max(0,x[1]-.94)+max(0,.06-x[2])+max(0,x[3]-.94) for x in bb)
                        if any(x[4]<=0 for x in bb):crop+=10
                        faceh=bb[0][3]-bb[0][2]
                        score=100*crop+20*max(0,.27-faceh)+abs(deg-angle)*.006+abs(desired-.30)
                        candidates.append((score,pos.copy(),target.copy(),lens,deg))
        if not candidates:raise ValueError("no camera projection candidates")
        shortlist=sorted(candidates,key=lambda x:x[0])[:20]
        best=None
        for score,pos,target,lens,deg in shortlist:
            frame(scene,cam,pos,target,lens)
            fv=[object_visibility(scene,cam,[a.face],5) for a in [hero]+others]
            w=object_visibility(scene,cam,wm,5) if wm else None
            if w:
                b=w["bounds"];width=max(0,min(1,b[1])-max(0,b[0]));height=max(0,min(1,b[3])-max(0,b[2]))
                wp=w["visible_fraction"]>=.25 and width>=.06 and height>=.04
            else:wp=False
            rank=(sum(int(x["blocked"]) for x in fv),not wp,score)
            if best is None or rank<best[0]:best=(rank,pos,target,lens,deg)
        _,pos,target,lens,deg=best
        state.update(position=pos.copy(),target=target.copy(),lens=lens,selected_angle=deg)
    # Monotonic authored pan over the beat, no shake or frame-wise refitting.
    u=index/max(1,n-1);pos=state["position"].copy();target=state["target"].copy();lens=state["lens"]
    if spec.get("camera_mode","drift")!="locked":
        axis=(pos-target).normalized();lateral=Vector((-axis.y,axis.x,0)).normalized()
        # 0.25 px/frame at 180 px width, expressed through horizontal FOV.
        span=(pos-target).length*cam.data.sensor_width/lens
        travel=float(spec.get("drift_px_per_frame",.28))*max(1,n-1)*span/180
        sign=float(spec.get("drift_sign",1))
        target+=lateral*travel*sign*(u-.5)
        pos+=lateral*travel*.15*sign*(u-.5)
    frame(scene,cam,pos,target,lens)
    return {"angle":spec["angle"],"selected_azimuth_deg":state["selected_angle"],"matrix":[float(x) for row in cam.matrix_world for x in row],"lens":float(cam.data.lens),"mode":spec.get("camera_mode","drift")}

def camera_calibrated(scene,cam,actors,spec,frame,state,index,n):
    """Calibrate the existing per-beat camera fit with margin and rim visibility.
    Static world probes isolate camera movement from actor performance."""
    import bpy
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view
    from film_direction import face_points,center,pose_signature
    from library_camera import project
    from saying_hi_correction import object_visibility,meshes
    from r6_character import mesh_points
    if not state and spec.get("composition"):
        from film_composition import fit
        state.update(fit(scene,cam,actors,spec,frame))
    if not state:
        hero=actors[spec["principal"]];others=[a for k,a in actors.items() if k!=spec["principal"] and spec["actors"][k]["state"]=="LISTENING"]
        aa=[hero]+others
        # Evaluate actual pose envelopes at five beat samples. Restore the
        # first sample before ray checks; final per-frame QC is authoritative.
        envelopes=[[] for a in aa]
        for ix in sorted(set(round((n-1)*v) for v in (0,.25,.5,.75,1))):
            apply(actors,spec,ix,n,ix/30,pose_signature)
            for j,a in enumerate(aa):envelopes[j].extend(face_points(a))
        apply(actors,spec,0,n,0,pose_signature)
        hp=face_points(hero);mid=center([p for group in envelopes for p in group])
        axis=Vector(spec["camera_axis"]);axis.z=0;axis.normalize()
        angle=float(spec.get("angle_azimuth",{"front_mcu":0,"side_profile":35,"over_shoulder":-30,"geography_wide":0}[spec["angle"]]))
        well=bpy.data.objects.get(spec.get("landmark_object","Piazza fountain"));wm=meshes(well) if well else []
        # Bounding boxes for search, exact ray sampling for finalists.
        wp=[o.matrix_world@Vector(v) for o in wm for v in o.bound_box]
        if not wp:raise ValueError("missing rim landmark")
        candidates=[]
        for deg in (angle,angle-8,angle+8,angle-16,angle+16):
            th=math.radians(deg);v=Vector((axis.x*math.cos(th)-axis.y*math.sin(th),axis.x*math.sin(th)+axis.y*math.cos(th),0))
            lat=Vector((-v.y,v.x,0))
            for dist in (3.0,4.2,5.4):
                for drop in (.16,.30,.44):
                    for side in (-.08,0,.08):
                        target=mid-Vector((0,0,drop))+lat*side
                        pos=target+v*dist+Vector((0,0,.11*dist))
                        frame(scene,cam,pos,target,35)
                        b=project(scene,cam,hp);height=b[3]-b[2]
                        if b[4]<=0 or height<=0:continue
                        for desired in (.267,.285):
                            lens=max(12,min(180,35*desired/height))
                            frame(scene,cam,pos,target,lens)
                            bb=[project(scene,cam,p) for p in envelopes]
                            crop=sum(max(0,.045-x[0])+max(0,x[1]-.955)+max(0,.045-x[2])+max(0,x[3]-.955) for x in bb)
                            if any(x[4]<=0 for x in bb):crop+=10
                            hb=project(scene,cam,hp);faceh=hb[3]-hb[2]
                            # Overlap of projected face envelopes discourages
                            # placing the listener directly behind the hero.
                            overlap=0
                            for x in bb[1:]:
                                overlap+=max(0,min(bb[0][1],x[1])-max(bb[0][0],x[0]))*max(0,min(bb[0][3],x[3])-max(bb[0][2],x[2]))
                            w=project(scene,cam,wp);ww=max(0,min(1,w[1])-max(0,w[0]));wh=max(0,min(1,w[3])-max(0,w[2]))
                            deficit=max(0,.12-ww)+max(0,.08-wh)
                            score=150*crop+100*overlap+40*max(0,.26-faceh)+12*deficit+abs(deg-angle)*.008+abs(desired-.275)
                            candidates.append((score,pos.copy(),target.copy(),lens,deg))
        if not candidates:raise ValueError("no calibrated camera candidates")
        # Retain a varied shortlist rather than 20 nearly identical lenses.
        shortlist=[];seen=set()
        for c in sorted(candidates,key=lambda x:x[0]):
            key=(c[4],round((c[1]-c[2]).length,1),round(c[2].z,1))
            if key in seen:continue
            seen.add(key);shortlist.append(c)
            if len(shortlist)>=28:break
        best=None
        for score,pos,target,lens,deg in shortlist:
            frame(scene,cam,pos,target,lens)
            fv=[object_visibility(scene,cam,[a.face],5,meshes(a.root)) for a in aa]
            w=object_visibility(scene,cam,wm,5)
            b=w["bounds"];ww=max(0,min(1,b[1])-max(0,b[0]));wh=max(0,min(1,b[3])-max(0,b[2]))
            wp_ok=w["samples"]>0 and w["visible_fraction"]>=.25 and ww>=.06 and wh>=.04
            ray=sum(x["blocked"] for x in fv)
            rank=score+ray*.8+(0 if wp_ok else 4)+sum(4 for x in fv if not x["safe"])
            if best is None or rank<best[0]:best=(rank,pos,target,lens,deg)
        _,pos,target,lens,deg=best
        # Use fixed landmark points, not actor or prop positions.
        probes=[Vector((x,y,z)) for x in (-1.2,0,1.2) for y in (-1.2,0,1.2) for z in (.25,.85)]
        state.update(position=pos.copy(),target=target.copy(),lens=lens,selected_angle=deg,probes=probes)
    u=index/max(1,n-1);pos=state["position"].copy();target=state["target"].copy();lens=state["lens"]
    axis=(pos-target).normalized();lat=Vector((-axis.y,axis.x,0)).normalized()
    # Deliberate gentle ease during restraint region, otherwise linear pan.
    phase=action_at([[0,[0]],[.40,[.48]],[.55,[.50]],[1,[1]]],u)[0]
    span=(pos-target).length*cam.data.sensor_width/lens
    travel=float(spec.get("drift_px_per_frame",.18))*max(1,n-1)*span/180
    sign=float(spec.get("drift_sign",1))
    target+=lat*travel*sign*(phase-.5);pos+=lat*travel*.15*sign*(phase-.5)
    if spec.get("camera_path"):
        from film_camera_motion import camera_path
        pos,target,lens=camera_path(state["position"].copy(),state["target"].copy(),state["lens"],cam.data.sensor_width,index,n,spec["camera_path"])
    frame(scene,cam,pos,target,lens)
    projected=[world_to_camera_view(scene,cam,p) for p in state["probes"]]
    return {"angle":spec["angle"],"selected_azimuth_deg":state["selected_angle"],"matrix":[float(x) for row in cam.matrix_world for x in row],"lens":float(cam.data.lens),"mode":"truck_dolly" if spec.get("camera_path") else "drift","static_probe_pixels":[[float(v.x*180),float(v.y*320),float(v.z)] for v in projected]}
