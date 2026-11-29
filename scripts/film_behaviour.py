"""Story-agnostic, opt-in film-layer held-pose behaviour.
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
def validate(spec,n):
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
def apply(actors,spec,index,n,seconds,signature):
    import bpy
    validate(spec,n)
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
def camera(scene,cam,actors,spec,frame,state):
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
