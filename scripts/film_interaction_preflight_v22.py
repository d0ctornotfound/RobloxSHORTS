"""Round 12 iteration 22 role-aware native still gate. Fresh renders only; preserve all unsuccessful trials."""
import argparse,collections,copy,json,subprocess,shutil,math
from pathlib import Path
from film_timeline import read,write,sha
from film_composition_preflight import units,motion_lock
from film_direction_pilot import tasks
from film_interaction import stage_pair,stage_pair_v6,stage_pair_v7,stage_pair_v8,stage_pair_v9,rotate,norm,yaw

def assess(m,t,require_three=True):
    rows=m["rows"];b=t["stage"]["behaviour"];p=b["composition"];h,l=p["pair"];mode=p["interaction_mode"];single=mode.endswith("single")
    focus=l if mode=="listener_single" else h
    def face(k,minimum):
        q=[r["direction"]["actors"][k] for r in rows];e=[r["actor_qc"][k]["face_external"] for r in rows]
        return {"min_height":min(x["face_height"] for x in q),"safe":all(x["face_safe"] for x in q),"external_max":max(x["blocked"] for x in e),"pass":all(x["face_safe"] and x["face_height"]>=minimum for x in q) and all(x["blocked"]==0 for x in e)}
    faces={h:face(h,.24 if single and focus==h else .18),l:face(l,.24 if focus==l and single else .18)}
    required=[focus] if single else [h,l]
    full_head=all(r["interaction"]["head_bounds"][k]["safe"] for r in rows for k in required)
    axis=all(r["interaction"]["pass"] for r in rows);a=[r["interaction"]["camera_axis_dot"] for r in rows]
    camera_pass=all(abs(x)<=.35 for x in a) if mode in ("profile","wide") else all(x>=.38 for x in a) if mode in ("ots_listener","speaker_single") else all(x<=-.38 for x in a) if mode in ("ots_speaker","listener_single") else all(abs(x)<=.55 for x in a)
    ratio=min(min(r["direction"]["actors"][h]["face_height"],r["direction"]["actors"][l]["face_height"])/max(1e-8,r["direction"]["actors"][h]["face_height"],r["direction"]["actors"][l]["face_height"]) for r in rows)
    if single:
        other=l if focus==h else h
        framing=faces[focus]["pass"] and all(r["direction"]["actors"][other]["face_height"]<.08 or not r["direction"]["actors"][other]["face_safe"] for r in rows)
        framing=framing and all(r["direction"]["actors"][focus]["face_facing_dot"]>=.35 for r in rows)
    else:
        framing=all(q["pass"] for q in faces.values()) and ratio>=.67
        if mode.startswith("ots"):
            far=h if mode=="ots_listener" else l
            framing=framing and all(r["direction"]["actors"][far]["face_facing_dot"]>=.35 for r in rows)
    readable=[focus] if single else ([h] if mode=="ots_listener" else [l] if mode=="ots_speaker" else [h,l])
    own_min={k:min(r["actor_qc"][k]["face_all"]["visible_fraction"] for r in rows) for k in readable}
    own_threshold=.80 if single else .72 if mode.startswith("ots") else .65
    self_clear=all(v>=own_threshold for v in own_min.values())
    camera_face_min={k:min(r["direction"]["actors"][k]["face_facing_dot"] for r in rows) for k in readable}
    camera_face_threshold=.35 if single or mode.startswith("ots") else .12
    camera_face_clear=all(v>=camera_face_threshold for v in camera_face_min.values())
    physical=[r["interaction"]["physical_clearance"] for r in rows if "physical_clearance" in r["interaction"]]
    min_gap=min(r["interaction"].get("face_center_gap",0.) for r in rows)
    physical_ok=len(physical)>=3 and all(x["pass"] for x in physical) and min_gap>=.30 if p.get("landmark_profile")=="draw_well_v2" else False
    all_physical=len(physical)==len(rows) and physical_ok
    if p.get("complete_actor_mesh_qc"):
        physical_ok=physical_ok and all(q.get("complete_actor_mesh_inventory",False) for q in physical)
        all_physical=all_physical and physical_ok
    partner3d=min((r["interaction"].get("head_to_partner_3d_min",1.) for r in rows),default=0.)
    if p.get("fit_version")==7:physical_ok=physical_ok and all_physical
    if p.get("support") or p.get("require_3d_facing"):axis=axis and partner3d>=.72
    if p.get("seat_staging"):
        sid=p["seat_staging"]["actor"];ground=p["seat_staging"]["declared_ground_z"]
        seat_rows=[dict(r["geometry"].get("static_seating",[])).get(sid,{}) for r in rows]
        physical_ok=physical_ok and all(len(q.get("foot_plane_gaps",[]))==2 and max(abs(z-ground) for z in q["foot_plane_gaps"])<=.055 for q in seat_rows)
        all_physical=all_physical and physical_ok
    framing=framing and full_head and self_clear and camera_face_clear and physical_ok
    samples=[{"frame":r["frame"],"screen":r["interaction"]["landmark_screen"]} for r in rows if "landmark_screen" in r["interaction"]]
    pix={r["frame"]:r.get("landmark_pixels",{}) for r in m["rendered"]}
    for s in samples:s["pixels"]=pix.get(s["frame"],{})
    recognized=len(samples)==3 and all(s["screen"]["pass"] and s["pixels"].get("pass",False) for s in samples)
    darkness=max(r["near_black_percent"] for r in m["rendered"])
    backdrop=all(r["composition"]["backdrop"]["pass"] for r in rows)
    readable_focal_ratio=m["rows"][0]["composition"]["camera_fit"].get("readable_feasibility_max_lens_ratio",0.)
    readable_focal_pass=single or readable_focal_ratio>=1.0
    return {"key":t.get("key"),"mode":mode,"class":p["class"],"trial":p["trial"],"frames":len(rows),"faces":faces,"face_ratio_min":ratio,"framing_pass":framing,"full_head_safe":full_head,"own_face_visible_min":own_min,"own_face_visible_threshold":own_threshold,"self_clear":self_clear,"camera_face_min":camera_face_min,"camera_face_threshold":camera_face_threshold,"camera_face_clear":camera_face_clear,"physical_clearance_pass":physical_ok,"physical_clearance_all_frames":all_physical,"head_to_partner_3d_min":partner3d,"face_center_gap_min":min_gap,"physical_clearance_samples":physical,"legacy_narrator_24_percent":faces[h]["min_height"]>=.24,"axis_pass":axis,"min_head_to_partner":min(x["head_to_partner_dot"] for r in rows for x in r["interaction"]["actors"].values()),"min_body_to_partner":min(x["body_to_partner_dot"] for r in rows for x in r["interaction"]["actors"].values()),"camera_axis_dot_range":[min(a),max(a)],"camera_axis_pass":camera_pass,"landmark_samples":[{"frame":s["frame"],"screen":{k:v for k,v in s["screen"].items() if k!="sample_pixels"},"pixels":s["pixels"]} for s in samples],"landmark_recognition_proxy_pass":recognized,"backdrop_pass":backdrop,"max_near_black":darkness,"readable_focal_feasibility_ratio":readable_focal_ratio,"readable_focal_pass":readable_focal_pass,"pass":axis and camera_pass and framing and backdrop and darkness<=2 and readable_focal_pass and (mode!="wide" or recognized)}
def gate(chosen,classes):
    wide=[q for q in chosen if q["mode"]=="wide"]
    paired=[q for q in chosen if not q["mode"].endswith("single")]
    g={"all_11":len(chosen)==11,"angle_rotation":all(a!=b for a,b in zip(classes,classes[1:])) and max(collections.Counter(classes).values())<=3,"interaction_axis":all(q["axis_pass"] and q["camera_axis_pass"] for q in chosen),"role_appropriate_framing":all(q["framing_pass"] for q in chosen),"paired_listener_scale":len(paired)==9 and all(min(x["min_height"] for x in q["faces"].values())>=.18 and q["face_ratio_min"]>=.67 for q in paired),"well_majority":sum(q["landmark_recognition_proxy_pass"] for q in chosen)>=6,"wides_well":len(wide)==2 and all(q["landmark_recognition_proxy_pass"] for q in wide),"square_backdrop":all(q["backdrop_pass"] for q in chosen),"darkness":all(q["max_near_black"]<=2 for q in chosen),"physical_clearance":all(q["physical_clearance_pass"] for q in chosen),"physical_clearance_all_frames":all(q.get("physical_clearance_all_frames",False) for q in chosen),"camera_face_readability":all(q["camera_face_clear"] for q in chosen),"readable_focal_feasibility":all(q["readable_focal_pass"] for q in chosen)}
    # A null selection is not a composition pass. Require all eleven
    # for the block-wide booleans, not just every member of a partial list.
    for k in ("interaction_axis","role_appropriate_framing","square_backdrop","darkness","physical_clearance","physical_clearance_all_frames","camera_face_readability","readable_focal_feasibility"):
        g[k]=g["all_11"] and g[k]
    g["full_head_framing"]=g["all_11"] and all(q["full_head_safe"] for q in chosen)
    return g


def local_stage(t,seed,trial,variant):
    """Independent mark/yaw/height variables around measured viable edges.
    Upper-body behaviour, motion keys, cut times and camera drift are unchanged."""
    u=copy.deepcopy(seed if seed is not None else stage_pair_v9(t,0))
    s=u["stage"];p=s["behaviour"]["composition"];sc=s["declared_scene"]
    h,l=p["pair"];mode=p["interaction_mode"]
    p.update(trial=trial,staging_version=10,complete_actor_mesh_qc=True,fit_version=7,sequence_fit=True)
    p.pop("locked_camera",None)
    key=t["key"]
    if mode.endswith("single"):return u
    # Camera-only trial of the closest complete-mesh candidate: a positive
    # azimuth rotation toward the narrator increases narrator face-facing dot.
    if variant[0]=="camera":
        deg,source=variant[1:]
        fit=copy.deepcopy(source)
        mid=[(p["marks"][h][k]+p["marks"][l][k])/2 for k in range(3)]
        for k in ("position","target"):
            v=fit[k];w=rotate((v[0]-mid[0],v[1]-mid[1]),deg)
            fit[k]=[w[0]+mid[0],w[1]+mid[1],v[2]]
        fit["azimuth_offset"]=fit.get("azimuth_offset",0)+deg
        fit.pop("sequence_fit_proof",None)
        p["locked_camera"]=fit
        p["static_camera_azimuth_delta_deg"]=deg
        return u
    # Explicitly decouple yaw, radius, separation, seating level and roll.
    # Round 9 coupled these variables, missing the close clearance boundary.
    _,sep,level,turn,axis_delta,roll,standing=variant
    mid=[(p["marks"][h][k]+p["marks"][l][k])/2 for k in range(3)]
    rad=norm(tuple(mid[:2]));mid=[v*max(2.53,math.hypot(*mid[:2])) for v in rad]
    axis=rotate(tuple(p["interaction_axis"]),axis_delta)
    perp=(-axis[1],axis[0])
    if sum(a*b for a,b in zip(perp,rad))<0:perp=tuple(-v for v in perp)
    hd,ld=turn
    hv=norm(tuple(axis[k]*math.cos(math.radians(hd))+perp[k]*math.sin(math.radians(hd)) for k in range(2)))
    lv=norm(tuple(-axis[k]*math.cos(math.radians(ld))+perp[k]*math.sin(math.radians(ld)) for k in range(2)))
    hp=[mid[k]-axis[k]*sep/2 for k in range(2)]+[0.]
    lp=[mid[k]+axis[k]*sep/2 for k in range(2)]+[level]
    sc["standing"][h].update(position=hp,yaw_deg=yaw(hv))
    p.pop("seat_staging",None);p.pop("seat_foot_support",None);p["support"]=None
    # Original seated characters remain seated. Only previously standing
    # listeners can use the alternate supported standing family.
    if standing and l in t["stage"]["declared_scene"]["standing"]:
        sc["seated"]=[k for k in sc["seated"] if k!=l]
        sc.get("seat_marks",{}).pop(l,None)
        sc["standing"][l]={"position":lp,"yaw_deg":yaw(lv),"expression":"neutral"}
        if level:p["support"]={"actor":l,"top_z":level,"position":lp[:2],"dimensions":[.98,.96,level]}
    else:
        sc["standing"].pop(l,None)
        if l not in sc["seated"]:sc["seated"].append(l)
        sc.setdefault("seat_marks",{})[l]={"xyz":lp,"yaw_deg":yaw(lv)}
        p["seat_staging"]={"actor":l,"static_leg_adapter":True,"declared_ground_z":level}
        if level:p["seat_foot_support"]={"actor":l,"top_z":level}
    p.update(marks={h:hp,l:lp},root_yaws={h:yaw(hv),l:yaw(lv)},interaction_axis=list(axis),camera_axis=[*perp,0.],require_3d_facing=True,static_roll_deg=roll)
    if mode=="wide":
        # Both wide shots preserve the prior rim/camera family and search
        # small static azimuth adjustments first, with remaining legal angles.
        offsets=[-5,-3,-1,1,3,5,8,12,16,19,-10,-15,-19]
    elif mode=="profile":offsets=[-19,-16,-12,-8,-4,0,4,8,12,16,19]
    elif mode=="open_two":offsets=[-32,-28,-24,-18,-12,-6,0,6,12,18,24,28,32]
    else:
        sign=1 if mode=="ots_listener" else -1
        offsets=[sign*x for x in (24,28,34,40,48,56,64,70,76)]
    p["static_fit_options"]={"orthogonal_axis":True,"offsets":offsets,
        "distances":[2.2,3.0,4.0,5.5,7.4,8.5,9.5],
        "elevations":[-.18,-.08,.04,.16,.28,.40,.52,.60,.66,.72,.80]}
    return u

def joint_camera(u):
    """Search static azimuth, distance, elevation, lens and roll jointly.
    All existing exact all-frame and native still gates remain unchanged."""
    p=u["stage"]["behaviour"]["composition"];mode=p["interaction_mode"]
    p.update(staging_version=12,fit_version=7,complete_actor_mesh_qc=True,sequence_fit=True)
    p.pop("locked_camera",None)
    p["static_roll_deg"]=0.
    offsets=list(range(-18,19,6)) if mode in ("profile","wide") else list(range(-30,31,10)) if mode=="open_two" else ([30,40,50,60,70] if mode in ("ots_listener","speaker_single") else [-30,-40,-50,-60,-70])
    p["static_fit_options"]={"orthogonal_axis":True,"offsets":offsets,
        "distances":[2.5,4.,6.,8.,9.5],
        "elevations":[-.12,.0,.16,.32,.48,.64,.76],
        "rolls":[0,-10,10,-20,20,-28,28,-32,32]}
    return u


def orbit_pair(seed,params,camera):
    """Move the actor pair around the fixed world well and refine static optics.
    The well/rim stays at its declared world origin; only actor marks and axes move."""
    angle,radial_delta,axis_shift,sep_delta,yaw_h,yaw_l=params
    u=copy.deepcopy(seed);s=u["stage"];p=s["behaviour"]["composition"];sc=s["declared_scene"]
    h,l=p["pair"];wc=p.get("rim_center",[0.,0.,0.])
    assert len(wc)>=2 and abs(float(wc[0]))<1e-8 and abs(float(wc[1]))<1e-8, "Round 22 expects the fixed well at world origin"
    old_axis=tuple(p["interaction_axis"][:2]);old_camera=tuple(p["camera_axis"][:2])
    new_axis=rotate(old_axis,angle);new_camera=rotate(old_camera,angle)
    marks={};yaws={}
    for cid,sign,turn in ((h,-1.,yaw_h),(l,1.,yaw_l)):
        pos=list(p["marks"][cid]);xy=rotate((pos[0]-wc[0],pos[1]-wc[1]),angle)
        radius=math.hypot(*xy);radial=norm(xy)
        xy=[wc[j]+radial[j]*(radius+radial_delta)+new_axis[j]*axis_shift+sign*new_axis[j]*sep_delta/2 for j in range(2)]
        pos=[xy[0],xy[1],pos[2]]
        yd=float(p["root_yaws"][cid])+angle+turn
        marks[cid]=pos;yaws[cid]=yd
        if cid in sc.get("standing",{}):sc["standing"][cid].update(position=pos,yaw_deg=yd)
        else:sc.setdefault("seat_marks",{})[cid].update(xyz=pos,yaw_deg=yd)
    p.update(marks=marks,root_yaws=yaws,interaction_axis=list(new_axis),camera_axis=[*new_camera,0.])
    if p.get("support") and p["support"].get("actor") in marks:
        p["support"]["position"]=marks[p["support"]["actor"]][:2]
        # Invalidate any inherited support certificate after moving the actor;
        # the fresh all-frame mesh preflight must recompute it from geometry.
        for k in ("swept_sole_support","sole_margin","swept_sole_samples","swept_sole_bounds"):
            p["support"].pop(k,None)
    p.pop("locked_camera",None)
    p.update(staging_version=23,fit_version=7,complete_actor_mesh_qc=True,sequence_fit=True,
             exact_finalist_fit=True,swept_optics_fit=True,optical_seed_camera=copy.deepcopy(camera))
    p["v22_pair_orbit"]={"angle_deg":angle,"radial_delta":radial_delta,"axis_shift":axis_shift,
                         "separation_delta":sep_delta,"yaw_delta":[yaw_h,yaw_l],"well_world_center":list(wc[:3])}
    joint_camera(u)
    p["staging_version"]=23
    mode=p["interaction_mode"];limit=19.5 if mode in ("profile","wide") else 32 if mode=="open_two" else 76
    off=float(camera.get("offset_deg",camera.get("azimuth_offset",0.)))
    pos=camera.get("position");target=camera.get("target")
    if pos and target:
        vec=[float(pos[j])-float(target[j]) for j in range(3)]
        dist=float(camera.get("distance",math.sqrt(sum(v*v for v in vec))))
        elev=float(camera.get("elevation",math.atan2(vec[2],math.hypot(vec[0],vec[1]))))
    else:
        dist=float(camera.get("distance",4.));elev=float(camera.get("elevation",.20))
    roll=float(camera.get("roll_deg",0.))
    opts=p["static_fit_options"]
    opts.update(
        offsets=sorted({round(max(-limit,min(limit,off+d)),3) for d in (-4,-2,-1,0,1,2,4)}),
        distances=sorted({round(max(2.,dist+d),3) for d in (-.50,-.25,0.,.25,.50)}),
        elevations=sorted({round(max(-.20,min(.76,elev+d)),3) for d in (-.08,-.04,-.02,0.,.02,.04,.08)}),
        rolls=sorted({round(max(-32.,min(32.,roll+d)),3) for d in (-6,-3,-1,0,1,3,6)}),
        head_center_y=[.36,.48,.60,.70,.78])
    return u

def refine_stage(t,seed,ds,dh,dl,turn,rolls,shift=(0.,0.)):
    """Perturb actual measured staging boundaries, never the local gesture
    tracks. Both actors must remain physically supported in every frame."""
    u=copy.deepcopy(seed);s=u["stage"];p=s["behaviour"]["composition"];sc=s["declared_scene"]
    h,l=p["pair"];axis=p["interaction_axis"];perp=p["camera_axis"][:2]
    # Adjust separation symmetrically; keep the real landmark fixed.
    hp=list(p["marks"][h]);lp=list(p["marks"][l])
    for j in range(2):
        hp[j]=hp[j]-axis[j]*ds/2+shift[j]
        lp[j]=lp[j]+axis[j]*ds/2+shift[j]
    hp[2]=max(0.,hp[2]+dh);lp[2]=max(0.,lp[2]+dl)
    # Existing standing support geometry is used only on one actor;
    # a seated actor uses its own calibrated hip and foot support.
    if l in sc["standing"] and hp[2] and lp[2]:return None
    hd,ld=turn
    ca,sa=math.cos(math.radians(hd)),math.sin(math.radians(hd))
    cb,sb=math.cos(math.radians(ld)),math.sin(math.radians(ld))
    hv=norm(tuple(ca*axis[j]+sa*perp[j] for j in range(2)))
    lv=norm(tuple(-cb*axis[j]+sb*perp[j] for j in range(2)))
    sc["standing"][h].update(position=hp,yaw_deg=yaw(hv))
    p.pop("seat_foot_support",None);p["support"]=None
    if l in sc["standing"]:
        sc["standing"][l].update(position=lp,yaw_deg=yaw(lv))
        p.pop("seat_staging",None);p.pop("compact_seat",None)
    else:
        sc["seat_marks"][l].update(xyz=lp,yaw_deg=yaw(lv))
        p["seat_staging"]={"actor":l,"static_leg_adapter":True,"declared_ground_z":lp[2]}
        if lp[2]:p["seat_foot_support"]={"actor":l,"top_z":lp[2]}
    for cid,pos in ((h,hp),(l,lp)):
        if cid in sc["standing"] and pos[2]>0:
            p["support"]={"actor":cid,"top_z":pos[2],"position":pos[:2],
                          "dimensions":[.98,.96,pos[2]],"evaluated_sole_support":True}
    old_side=p.get("static_fit_options",{}).get("camera_side",1)
    p.update(marks={h:hp,l:lp},root_yaws={h:yaw(hv),l:yaw(lv)},require_3d_facing=True)
    u=joint_camera(u);p["staging_version"]=13
    # A large Dutch tilt is not a solution to ordinary dialogue staging.
    p["static_fit_options"].update(rolls=rolls,camera_side=old_side,
                                  elevations=[-.20,-.10,0.,.10,.22,.36,.50,.64,.76])
    mode=p["interaction_mode"]
    if mode in ("profile","wide"):p["static_fit_options"]["offsets"]=[-19,-16,-12,-8,-4,0,4,8,12,16,19]
    elif mode=="open_two":p["static_fit_options"]["offsets"]=[-32,-28,-24,-16,-8,0,8,16,24,28,32]
    p["v13_refinement"]={"separation_delta":ds,"speaker_level_delta":dh,"listener_level_delta":dl,"open_out":list(turn)}
    return u

def v18_candidates(t,old,older):
    b=t["stage"]["behaviour"];mode=b["composition"]["interaction_mode"];h=b["principal"]
    # Prefer a genuine previously passing composition with a natural
    # horizon. Shot 25's V12 32-degree tilt did not improve well recognition.
    valid=[q for r in (old,older) for q in r.get("trials",[]) if q.get("task") and q.get("pass") and q.get("physical_clearance_all_frames") and q.get("trial")!=99 and not q.get("reused_from")]
    valid.sort(key=lambda q:(not q["landmark_recognition_proxy_pass"],abs(q["camera_fit"].get("roll_deg") or 0)>15,abs(q["camera_fit"].get("roll_deg") or 0)))
    if valid:
        q=valid[0];u=copy.deepcopy(q["task"]);p=u["stage"]["behaviour"]["composition"]
        p.update(trial=0,complete_actor_mesh_qc=True,fit_version=7,locked_camera=copy.deepcopy(q["camera_fit"]))
        yield u
        if mode.endswith("single"):return
        if mode.startswith("ots"):
            # Always try fresh landmark-oriented rotations for OTS shots,
            # even when the previous archive's proxy passed: the current
            # render is the authority for this iteration's selected frames.
            if q.get("pass"):
                # Rotate the already measured clear pair as a rigid static
                # staging arrangement so the actual well is behind the far
                # actor rather than off-camera. Relative poses/spacing
                # remain exact; fresh physical and native QC is mandatory.
                for angle in (-60.,60.,-45.,45.,-30.,30.,-18.,18.,-12.,12.):
                    v=copy.deepcopy(q["task"]);st=v["stage"];pol=st["behaviour"]["composition"];sc=st["declared_scene"]
                    a,b=pol["pair"];mid=[(pol["marks"][a][j]+pol["marks"][b][j])/2 for j in range(2)]
                    radial=norm(tuple(mid));outward=rotate(radial,angle)
                    desired=outward if mode=="ots_listener" else tuple(-x for x in outward)
                    axis=pol["interaction_axis"]
                    deg=math.degrees(math.atan2(desired[1],desired[0])-math.atan2(axis[1],axis[0]))
                    centre=[x*max(2.85,math.hypot(*mid)) for x in radial]
                    def move(pos):
                        xy=rotate(tuple(pos[j]-mid[j] for j in range(2)),deg)
                        return [xy[j]+centre[j] for j in range(2)]+list(pos[2:])
                    for cid in (a,b):
                        pos=move(pol["marks"][cid]);yaw_deg=pol["root_yaws"][cid]+deg
                        pol["marks"][cid]=pos;pol["root_yaws"][cid]=yaw_deg
                        if cid in sc["standing"]:sc["standing"][cid].update(position=pos,yaw_deg=yaw_deg)
                        else:sc["seat_marks"][cid].update(xyz=pos,yaw_deg=yaw_deg)
                    if pol.get("support"):
                        pol["support"]["position"]=move(pol["support"]["position"])[:2]
                    pol["interaction_axis"]=list(desired)
                    pol["camera_axis"]=[*rotate(tuple(pol["camera_axis"][:2]),deg),0.]
                    v=joint_camera(v);pol["staging_version"]=13
                    pol["static_fit_options"].update(rolls=[0,-6,6,-12,12],distances=[2.5,4.,6.,8.],elevations=[.0,.12,.24,.40,.58,.72],offsets=([35,48,60,70,76] if mode=="ots_listener" else [-35,-48,-60,-70,-76]))
                    yield v
            return
    if mode.endswith("single"):
        for i in range(3):yield stage_pair_v9(t,i)
        return
    # Select measured V12 collision-boundary or focal-boundary candidates.
    # Reject any stale fallback certificate; rejected tasks only supply geometry.
    def rank(q):
        if q.get("focal_precheck"):
            return (0,-q["focal_precheck"].get("readable_ratio",0))
        if q.get("physical_precheck"):
            rows=q["physical_precheck"]
            bad=max(x["inter_actor"]+x["actor_well"]+x.get("seat_support",{}).get("other_actor_seat_triangle_pairs",0) for x in rows)
            return (1,bad+10000*sum(not x["axis_pass"] or x["head3d"]<.72 or x["gap"]<.30 for x in rows))
        return (2,0)
    rejected=sorted([q for r in (old,older) for q in r.get("trials",[]) if q.get("rejected_task") and (q.get("physical_precheck") or q.get("focal_precheck"))],key=rank)
    clear=[q for r in (old,older) for q in r.get("trials",[]) if q.get("task") and q.get("physical_clearance_all_frames") and q.get("trial")!=99 and not q.get("reused_from")]
    clear.sort(key=lambda q:(not q["landmark_recognition_proxy_pass"],
        sum(max(0,.18-v["min_height"]) for v in q["faces"].values())*2+
        sum(max(0,.12-v) for v in q["camera_face_min"].values())+
        .025*(not q["full_head_safe"])))
    # Derive a static pair-centre correction from the actual support
    # polygon recorded by the failed physical preflight. This is a placement
    # correction only; the action curves and timing remain untouched.
    support_shift=(0.,0.)
    for rec in rejected:
        rt=rec.get("rejected_task");pp=rec.get("physical_precheck")
        if not rt or not pp:continue
        pol=rt["stage"]["behaviour"]["composition"];scene=rt["stage"]["declared_scene"]
        h0,l0=pol["pair"]
        if h0 not in scene.get("standing",{}) or l0 not in scene.get("standing",{}):continue
        rows=pp if isinstance(pp,list) else [pp]
        bounds=next((x.get("seat_support",{}).get("standing_support_bounds") for x in rows if x.get("seat_support",{}).get("standing_support_bounds")),None)
        if not bounds:continue
        span_x=bounds["max"][0]-bounds["min"][0];span_y=bounds["max"][1]-bounds["min"][1]
        if max(span_x,span_y)>1.5:continue
        mid=[(pol["marks"][h0][j]+pol["marks"][l0][j])/2 for j in range(2)]
        centre=[(bounds["min"][j]+bounds["max"][j])/2 for j in range(2)]
        support_shift=(centre[0]-mid[0],centre[1]-mid[1]);break
    seeds=[];seen=set()
    for q in rejected[:4]+clear[:3]:
        seed=q.get("rejected_task",q.get("task"));p=seed["stage"]["behaviour"]["composition"]
        k=json.dumps([p["marks"],p["root_yaws"],p.get("compact_seat"),p.get("static_fit_options",{}).get("camera_side",1)],sort_keys=True)
        if k in seen:continue
        seen.add(k);seeds.append(seed)
        if len(seeds)>=3:break
    if not seeds:seeds=[stage_pair_v9(t,0)]
    # Iteration 14: dense physical-boundary search. Do not carry a failed
    # fallback forward. Expand relative spacing and depth as well as height,
    # then re-fit camera against the actual physical well for every trial.
    dense=[
        (.08,0,0,(19.8,19.8)),(.14,0,0,(19.8,19.8)),(.22,0,0,(19.8,19.8)),
        (-.08,0,0,(19.8,19.8)),(-.14,0,0,(19.8,19.8)),
        (.04,.16,0,(19.8,19.8)),(.04,0,.16,(19.8,19.8)),
        (-.04,.24,0,(19.8,19.8)),(-.04,0,.24,(19.8,19.8)),
        (-.08,.36,0,(19.8,19.8)),(-.08,0,.36,(19.8,19.8)),
        (.02,.32,.16,(14,19.8)),(.02,.16,.32,(19.8,14)),
        (-.10,.42,.18,(14,19.8)),(-.10,.18,.42,(19.8,14)),
        (.12,.28,.28,(19.8,19.8)),(-.12,.28,.28,(19.8,19.8)),
        (.18,.40,.40,(19.8,19.8)),(-.18,.40,.40,(19.8,19.8)),
        # Larger but still support-tested separation changes for residual
        # body/seat triangle intersections and focal-envelope edge cases.
        (.28,0,0,(19.8,19.8)),(.36,0,0,(19.8,19.8)),
        (.44,0,0,(19.8,19.8)),(-.20,0,0,(19.8,19.8)),
        (.28,.18,0,(14,19.8)),(.28,0,.18,(19.8,14)),
        (.36,.28,0,(14,19.8)),(.36,0,.28,(19.8,14)),
        (.52,0,0,(19.8,19.8)),(.60,0,0,(19.8,19.8)),
        (.68,0,0,(19.8,19.8)),
        # Tighten actors back onto the measured well-rim support polygon;
        # elevation/yaw are tested separately to clear the swept meshes.
        (-.32,0,0,(19.8,19.8)),(-.44,0,0,(19.8,19.8)),
        (-.56,0,0,(19.8,19.8)),(-.68,0,0,(19.8,19.8)),
        (-.56,.24,0,(14,19.8)),(-.56,0,.24,(19.8,14)),
        (-.68,.32,0,(14,19.8)),(-.68,0,.32,(19.8,14)),
    ]
    # Diagonal blocking with a physical vertical difference is distinct
    # from tilting the camera excessively. Test both directions and fine
    # separation changes at the already measured mesh-clearance boundary.
    near=[
        (.035,0,0,(19.8,19.8)),
        (.075,0,0,(19.8,19.8)),
        (-.06,.16,0,(19.8,19.8)),
        (-.06,0,.20,(19.8,19.8)),
        (-.10,.28,0,(19.8,19.8)),
        (-.10,0,.35,(19.8,19.8)),
        (-.14,.40,0,(19.8,19.8)),
        (-.14,0,.48,(19.8,19.8)),
        (-.04,0,.12,(14,19.8)),
        (-.04,.12,0,(19.8,14)),
        (.025,.20,0,(19.8,19.8)),
        (.025,0,.20,(19.8,19.8)),
    ]
    # Use both coarse and near-boundary perturbations; every result is
    # rerendered with full physical and camera-envelope checks.
    expanded=dense+near
    for i,seed in enumerate(seeds):
        for ds,dh,dl,turn in (expanded if i==0 else expanded[::2]):
            u=refine_stage(t,seed,ds,dh,dl,turn,[0,-6,6,-12,12,-18,18],support_shift)
            if u is not None:yield u
    # Decouple actor yaw from the spacing sweep for shots whose face-read
    # envelope, rather than mesh clearance, remains limiting.
    yaw_sweeps=[(0,0),(5,5),(10,10),(30,30),(35,35),(40,40),(10,30),(30,10)] if mode in ("profile","wide","open_two") else [(0,0),(10,10),(30,30),(40,40)]
    for seed in seeds[:2]:
        for turn in yaw_sweeps:
            u=refine_stage(t,seed,0,0,0,turn,[0,-6,6,-12,12],support_shift)
            if u is not None:yield u


def v19_candidates(t,old,older):
    """Measured full-sole correction, camera-side alternatives and rim blocking.
    Failed tasks are only staging seeds; every selection is a fresh native render."""
    mode=t["stage"]["behaviour"]["composition"]["interaction_mode"]
    records=[q for r in (old,older) for q in r.get("trials",[]) if q.get("trial")!=99 and not q.get("reused_from")]
    passing=[q for q in records if q.get("task") and q.get("pass") and q.get("physical_clearance_all_frames")]
    passing.sort(key=lambda q:(not q["landmark_recognition_proxy_pass"],abs(q["camera_fit"].get("roll_deg") or 0)))
    if passing:
        q=passing[0];v=copy.deepcopy(q["task"]);p=v["stage"]["behaviour"]["composition"]
        p.update(complete_actor_mesh_qc=True,fit_version=7,locked_camera=copy.deepcopy(q["camera_fit"]))
        yield v
        if mode.endswith("single"):return
    elif mode.endswith("single"):
        yield from v18_candidates(t,old,older)
        return
    def opt_support(u):
        p=u["stage"]["behaviour"]["composition"]
        if p.get("support"):
            p["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
        return u
    def clean_seed(u):
        u=copy.deepcopy(u);p=u["stage"]["behaviour"]["composition"]
        p.pop("locked_camera",None)
        p.update(fit_version=7,complete_actor_mesh_qc=True,sequence_fit=True,staging_version=19)
        return opt_support(u)
    def retarget(u,side,delta=0.,ds=0.,dh=0.,dl=0.,turn=(19.8,19.8)):
        u=copy.deepcopy(u);p=u["stage"]["behaviour"]["composition"];h,l=p["pair"]
        axis=norm(tuple(p["interaction_axis"]));mid=[(p["marks"][h][j]+p["marks"][l][j])/2 for j in range(2)]
        radial=norm(tuple(mid));perp=(-axis[1],axis[0])
        if sum(a*b for a,b in zip(perp,radial))<0:perp=tuple(-a for a in perp)
        p["camera_axis"]=[*perp,0.]
        v=refine_stage(t,u,ds,dh,dl,tuple(side*x for x in turn),[0,-6,6,-12,12,-18,18],tuple(x*delta for x in radial))
        if v is None:return None
        p=v["stage"]["behaviour"]["composition"];p["staging_version"]=19
        p["static_fit_options"].update(camera_side=side,distances=[3.,5.,7.4,9.5],elevations=[-.10,0.,.12,.24,.36,.48,.60,.72,.80])
        p["v19_static_variant"]={"side":side,"rim_delta":delta,"spacing_delta":ds,"standing_height_delta":dh,"listener_height_delta":dl,"open_out":list(turn)}
        return opt_support(v)
    # The preceding measured rejection had no intersections; support
    # containment failed solely because the initial-pose tread did not
    # contain the later sole envelope. Build a fixed real tread using every
    # locked frame, then recheck ALL geometry/face/camera gates unchanged.
    support=[]
    for q in records:
        if not q.get("rejected_task") or not q.get("physical_precheck"):continue
        rows=q["physical_precheck"]
        if not all(z["axis_pass"] and z["head3d"]>=.72 and z["gap"]>=.30 and z["inter_actor"]==0 and z["actor_well"]==0 for z in rows):continue
        bad=[z.get("seat_support",{}) for z in rows if not z.get("physical_pass",True)]
        if not bad or not all(z.get("standing_sole_outside_xy_max",0)>0 and z.get("standing_support_other_actor_pairs",0)==0 and z.get("standing_support_well_pairs",0)==0 and z.get("standing_support_fixture_pairs",0)==0 and z.get("seat_support_pass",True) for z in bad):continue
        support.append(q)
    support.sort(key=lambda q:max(z.get("seat_support",{}).get("standing_sole_outside_xy_max",0) for z in q["physical_precheck"]))
    physical=sorted([q for q in records if q.get("rejected_task") and q.get("physical_precheck") and all(z.get("inter_actor")==0 and z.get("actor_well")==0 and z.get("gap",0)>=.30 and z.get("head3d",0)>=.55 for z in q["physical_precheck"])],key=lambda q:(max(z.get("seat_support",{}).get("standing_support_fixture_pairs",0) for z in q["physical_precheck"]),-min(z.get("head3d",0) for z in q["physical_precheck"])))
    focal=sorted([q for q in records if q.get("rejected_task") and q.get("focal_precheck")],key=lambda q:-q["focal_precheck"].get("readable_ratio",0))
    rendered=[q for q in records if q.get("task") and q.get("physical_clearance_all_frames")]
    rendered.sort(key=lambda q:(not q.get("framing_pass"),not q.get("full_head_safe"),-q.get("readable_focal_feasibility_ratio",0)))
    seeds=[];seen=set()
    for q in support[:6]+physical[:8]+rendered[:4]+focal[:6]:
        u=q.get("rejected_task",q.get("task"));p=u["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("support"),p.get("seat_staging")],sort_keys=True)
        if sig in seen:continue
        seen.add(sig);seeds.append((u,q in support))
        if len(seeds)>=7:break
    # Physically refit the near-boundary treads without moving either actor.
    for u,was_support in seeds:
        if was_support:yield clean_seed(u)
    # For the two wides, V17's inward telephoto fits saw the rim and opening
    # but no shaft and low centrality. Try the opposite camera side with
    # reciprocal open-out, and independent radial marks, preserving the
    # same physical well and the exact angle-class gate.
    if mode in ("wide","open_two","profile"):
        prioritized=[q.get("task") for q in rendered[:2]]+[u for u,_ in seeds[:3]]
        for u in prioritized:
            for side,delta,ds,dh,dl,turn in [
                (1,-.20,0.,0.,0.,(19.8,19.8)),(1,-.40,0.,0.,0.,(19.8,19.8)),
                (1,0.,-.045,0.,0.,(19.8,19.8)),(-1,.20,-.045,0.,0.,(19.8,19.8)),
                (1,-.12,-.08,.12,0.,(19.8,19.8)),(-1,.10,-.08,.16,0.,(19.8,19.8)),
                (1,-.20,-.12,0.,.16,(14.,19.8)),(-1,.15,-.12,0.,.20,(19.8,14.)),
                (1,-.20,-.10,.24,0.,(14.,19.8)),(1,.10,.05,0.,.08,(19.8,19.8))]:
                v=retarget(u,side,delta,ds,dh,dl,turn)
                if v is not None:yield v
    # OTS well centrality remained the dominant non-wide miss in iteration 18.
    # Re-orbit the already measured collision-clear pair by a quarter turn and
    # test the opposite orthogonal camera side. Every result is re-rendered.
    if mode.startswith("ots"):
        def rotate_ots(seed,angle,side):
            v=copy.deepcopy(seed);st=v["stage"];p=st["behaviour"]["composition"];sc=st["declared_scene"]
            a,b=p["pair"];mid=[(p["marks"][a][j]+p["marks"][b][j])/2 for j in range(2)]
            radial=norm(tuple(mid));outward=rotate(radial,angle)
            desired=outward if mode=="ots_listener" else tuple(-x for x in outward)
            axis=p["interaction_axis"]
            deg=math.degrees(math.atan2(desired[1],desired[0])-math.atan2(axis[1],axis[0]))
            centre=[x*max(2.85,math.hypot(*mid)) for x in radial]
            def move(pos):
                xy=rotate(tuple(pos[j]-mid[j] for j in range(2)),deg)
                return [xy[j]+centre[j] for j in range(2)]+list(pos[2:])
            for cid in (a,b):
                pos=move(p["marks"][cid]);yaw_deg=p["root_yaws"][cid]+deg
                p["marks"][cid]=pos;p["root_yaws"][cid]=yaw_deg
                if cid in sc["standing"]:sc["standing"][cid].update(position=pos,yaw_deg=yaw_deg)
                else:sc["seat_marks"][cid].update(xyz=pos,yaw_deg=yaw_deg)
            if p.get("support"):p["support"]["position"]=move(p["support"]["position"])[:2]
            p["interaction_axis"]=list(desired);p["camera_axis"]=[*rotate(tuple(p["camera_axis"][:2]),deg),0.]
            v=joint_camera(v);p=v["stage"]["behaviour"]["composition"];p["staging_version"]=20
            sign=1 if mode=="ots_listener" else -1
            p["static_fit_options"].update(camera_side=side,offsets=[sign*x for x in (25,35,45,55,65,75,85,95)],distances=[2.5,4.,6.,8.,9.5],elevations=[-.10,0.,.12,.24,.36,.48,.64,.76],rolls=[0,-6,6,-12,12])
            p["ots_v20_variant"]={"pair_orbit_deg":angle,"camera_side":side}
            return opt_support(v)
        def well_potential(q):
            ss=q.get("landmark_samples",[])
            if len(ss)!=3:return -1.
            return min(min(x["screen"]["coverage"]/.20,x["screen"]["central_fraction"]/.70) for x in ss)
        sources=sorted(rendered,key=lambda q:(-well_potential(q),not q.get("framing_pass"),not q.get("full_head_safe")))[:2]
        for q in sources:
            for angle,side in [(-90.,-1),(90.,-1),(-90.,1),(90.,1)]:
                yield rotate_ots(q["task"],angle,side)
    # Existing legal OTS orbit family and remaining fresh stages, bounded
    # to avoid repeating the previous dense search with unchanged seeds.
    for i,u in enumerate(v18_candidates(t,old,older)):
        if i>=12:break
        yield opt_support(u)


def v20_candidates(t,old,older,roots):
    """Exact all-frame head envelope and independent yaw/height boundary search.
    A previously rejected trial supplies measurements, never a selection."""
    mode=t["stage"]["behaviour"]["composition"]["interaction_mode"]
    records=[(q,root) for report,root in zip((old,older),roots) for q in report.get("trials",[]) if q.get("trial")!=99 and not q.get("reused_from")]
    valid=[(q,root) for q,root in records if q.get("task") and q.get("pass") and q.get("physical_clearance_all_frames")]
    valid.sort(key=lambda qr:(not qr[0]["landmark_recognition_proxy_pass"],abs(qr[0]["camera_fit"].get("roll_deg") or 0)))
    def configure(v,side=None):
        p=v["stage"]["behaviour"]["composition"]
        p.update(staging_version=21,exact_finalist_fit=True,fit_version=7,complete_actor_mesh_qc=True,sequence_fit=True)
        p.pop("locked_camera",None)
        opts=p.setdefault("static_fit_options",{})
        opts.update(orthogonal_axis=True,head_center_y=[.32,.38,.44,.52,.60,.68,.74,.78,.82],distances=[2.5,4.,6.,8.,9.5],elevations=[-.08,0.,.10,.20,.32,.44,.56,.68,.80],rolls=[0,-6,6,-12,12,-18,18])
        if side is not None:opts["camera_side"]=side
        if p.get("support"):
            p["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
        return v
    if valid:
        q=valid[0][0];v=copy.deepcopy(q["task"]);p=v["stage"]["behaviour"]["composition"]
        p.update(locked_camera=copy.deepcopy(q["camera_fit"]),complete_actor_mesh_qc=True,fit_version=7)
        yield v
        if q["landmark_recognition_proxy_pass"]:return
    def well_rank(q):
        ss=q.get("landmark_samples",[])
        if len(ss)!=3:return -10.
        return min(min(x["screen"]["central_fraction"]/.70,1.)+min(x["screen"]["feature_counts"]["shaft"]/8,1.)+min(x["screen"]["feature_counts"]["opening"]/4,1.)+min(x["screen"]["feature_counts"]["rim"]/5,1.)+min(x["screen"]["coverage"]/(.055 if mode=="wide" else .033),1.) for x in ss)
    rendered=[(q,root) for q,root in records if q.get("task") and q.get("physical_clearance_all_frames") and q.get("axis_pass") and q.get("camera_axis_pass")]
    rendered.sort(key=lambda qr:(not qr[0].get("framing_pass"),-well_rank(qr[0]),-qr[0].get("readable_focal_feasibility_ratio",0)))
    # Exact screen-space optical shift: use the entire previous native
    # head envelope plus the actual feature ray positions, not a guessed
    # aim. All modified cameras are rendered anew and assessed independently.
    shifted=[]
    for q,root in rendered:
        path=root/("trial-"+str(q["trial"]))/"manifest.json"
        if not path.exists():continue
        m=read(path);p=q["task"]["stage"]["behaviour"]["composition"];h,l=p["pair"]
        required=[l if mode=="listener_single" else h] if mode.endswith("single") else [h,l]
        bounds=[r["interaction"]["head_bounds"][k]["bounds"] for r in m["rows"] for k in required]
        if not bounds or any(b[4]<=0 for b in bounds):continue
        x0,x1,y0,y1=min(b[0] for b in bounds),max(b[1] for b in bounds),min(b[2] for b in bounds),max(b[3] for b in bounds)
        # .025 is still the final margin. Reserve .0005 for drift arithmetic.
        xlo,xhi=.0255-x0,.9745-x1;ylo,yhi=.0255-y0,.9745-y1
        if xlo>xhi or ylo>yhi:continue
        samples=[r["interaction"]["landmark_screen"]["sample_pixels"] for r in m["rows"] if "landmark_screen" in r["interaction"]]
        if len(samples)!=3:continue
        def grid(lo,hi):
            return sorted(set([lo,hi,(lo+hi)/2,min(hi,max(lo,0.))]+[lo+(hi-lo)*i/8 for i in range(1,8)]))
        def score(dx,dy):
            scores=[]
            for s in samples:
                fs={k:[(x+dx,y+dy) for x,y in pts if 0<=x+dx<=1 and 0<=y+dy<=1] for k,pts in s.items()}
                pts=[v for vs in fs.values() for v in vs]
                central=sum(.12<=x<=.88 and .10<=y<=.90 for x,y in pts)/max(1,len(pts))
                width=max((x for x,y in pts),default=0)-min((x for x,y in pts),default=0)
                height=max((y for x,y in pts),default=0)-min((y for x,y in pts),default=0)
                scores.append(min(central/.70,len(fs["shaft"])/8,len(fs["opening"])/4,len(fs["rim"])/5,len(pts)/(1536*(.055 if mode=="wide" else .033)),width/.26,height/.12))
            return min(scores)
        ranked=sorted([(score(dx,dy),dx,dy) for dx in grid(xlo,xhi) for dy in grid(ylo,yhi) if abs(dx)+abs(dy)>.003],reverse=True)
        for predicted,dx,dy in ranked[:2]:
            v=copy.deepcopy(q["task"]);pol=v["stage"]["behaviour"]["composition"];fit=copy.deepcopy(q["camera_fit"])
            fit["shift_x"]=fit.get("shift_x",0.)-dx;fit["shift_y"]=fit.get("shift_y",0.)-dy/(540/960)
            if abs(fit["shift_x"])>.45 or abs(fit["shift_y"])>.65:continue
            fit.pop("sequence_fit_proof",None)
            pol.update(locked_camera=fit,staging_version=21,v20_optical_shift={"screen_dx":dx,"screen_dy":dy,"source_trial":q["trial"],"source_head_bounds":[x0,x1,y0,y1]})
            shifted.append((predicted,q["framing_pass"],v))
    # Rank across ALL rendered source trials by the weakest projected feature
    # gate, not the unshifted centrality. A prediction never approves a still.
    ordered_shifts=sorted(shifted,key=lambda x:(x[0],x[1]),reverse=True)[:8]
    for predicted,_,v in ordered_shifts:
        if predicted>=1.:yield v
    # A rigid relative-stage/camera orbit keeps the actual face envelopes,
    # camera-axis angle, relative pose tracks and focal feasibility intact.
    # The physical well is NOT rotated or moved: its image moves sideways
    # as the actors/camera rotate together around the actors' midpoint.
    # Existing wide shots had zero shaft rays because the well sat directly
    # in front of the pair. Test oblique orientations before refitting.
    if mode=="wide" or mode.startswith("ots"):
        wide_seeds=[q for q,_ in rendered if q.get("readable_focal_pass") and q.get("physical_clearance_all_frames")]
        wide_seeds.sort(key=lambda q:(not q.get("full_head_safe"),not q.get("framing_pass"),-well_rank(q),-q.get("readable_focal_feasibility_ratio",0)))
        used=set()
        for q in wide_seeds:
            source=q["task"];p0=source["stage"]["behaviour"]["composition"]
            sig=json.dumps([p0["marks"],p0["root_yaws"],q["camera_fit"]["position"]],sort_keys=True)
            if sig in used:continue
            used.add(sig)
            variants=[(180.,0.,0.),(150.,0.,0.),(-150.,0.,0.),(105.,0.,0.),(-105.,0.,0.),(-26.,0.,0.),(26.,0.,0.),(-16.,0.,0.),(16.,0.,0.)] if mode=="wide" else [(0.,-.15,0.),(0.,-.30,0.),(-12.,0.,0.),(12.,0.,0.),(-22.,-.12,0.),(22.,-.12,0.),(0.,0.,-.15),(0.,0.,.15)]
            for deg,radial_delta,lateral_delta in variants:
                v=copy.deepcopy(source);st=v["stage"];p=st["behaviour"]["composition"];sc=st["declared_scene"]
                h,l=p["pair"];mid=[(p["marks"][h][j]+p["marks"][l][j])/2 for j in range(2)]
                radial=norm(tuple(mid));lateral=(-radial[1],radial[0])
                delta=[radial_delta*radial[j]+lateral_delta*lateral[j] for j in range(2)]
                def move(pos):
                    xy=rotate((pos[0]-mid[0],pos[1]-mid[1]),deg)
                    return [xy[j]+mid[j]+delta[j] for j in range(2)]+list(pos[2:])
                for cid in (h,l):
                    xyz=move(p["marks"][cid]);y=p["root_yaws"][cid]+deg
                    p["marks"][cid]=xyz;p["root_yaws"][cid]=y
                    if cid in sc["standing"]:sc["standing"][cid].update(position=xyz,yaw_deg=y)
                    else:sc["seat_marks"][cid].update(xyz=xyz,yaw_deg=y)
                p["interaction_axis"]=list(rotate(tuple(p["interaction_axis"]),deg))
                p["camera_axis"]=[*rotate(tuple(p["camera_axis"][:2]),deg),0.]
                if p.get("support"):
                    p["support"]["position"]=move(p["support"]["position"])[:2]
                    p["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
                fit=copy.deepcopy(q["camera_fit"])
                fit.update(position=move(fit["position"]),target=move(fit["target"]))
                fit.pop("sequence_fit_proof",None)
                p.update(locked_camera=fit,staging_version=21,complete_actor_mesh_qc=True,fit_version=7,
                         v20_relative_orbit={"source_trial":q["trial"],"degrees":deg,"radial_delta":radial_delta,"lateral_delta":lateral_delta,"fixed_world_landmark":True})
                yield v
                if mode=="wide" and abs(deg)>=100.:
                    # The iteration 19 inward camera is at 7–9 world units
                    # elevation and shows the well opening but never its
                    # external shaft. Preserve the actor-relative staging
                    # under a rigid orbit, then search a lower outward view.
                    # This also avoids accepting an overhead view merely
                    # because the projected face rectangle is large enough.
                    u=copy.deepcopy(v);pp=u["stage"]["behaviour"]["composition"]
                    aa=norm(tuple(pp["interaction_axis"]))
                    rr=norm(tuple((pp["marks"][h][j]+pp["marks"][l][j])/2 for j in range(2)))
                    pr=(-aa[1],aa[0])
                    if sum(x*y for x,y in zip(pr,rr))<0:pr=tuple(-x for x in pr)
                    cc=[fit["position"][j]-(pp["marks"][h][j]+pp["marks"][l][j])/2 for j in range(2)]
                    side=1 if sum(x*y for x,y in zip(pr,cc))>=0 else -1
                    u=configure(u,side);pp=u["stage"]["behaviour"]["composition"]
                    pp["static_fit_options"].update(elevations=[-.12,-.04,.04,.12,.20,.28,.36,.44],distances=[3.,5.,7.5,9.5,12.],offsets=[-19.5,-16,-12,-8,-4,0,4,8,12,16,19.5])
                    pp["v20_lower_outward_camera"]=True
                    yield u
            if len(used)>=2:break
    for predicted,_,v in ordered_shifts:
        if predicted<1.:yield v
    # Retry actual collision-free rendered staging with improved camera search.
    seen=set()
    for q,_ in rendered[:3]:
        v=copy.deepcopy(q["task"]);p=v["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"]],sort_keys=True)
        if sig in seen:continue
        seen.add(sig)
        yield configure(v,p.get("static_fit_options",{}).get("camera_side",1))
    if mode.endswith("single"):
        # Singles remain singles; a landmark may improve the block majority.
        if valid:
            v=copy.deepcopy(valid[0][0]["task"])
            yield configure(joint_camera(v),-1)
        else:
            yield from v19_candidates(t,old,older)
        return
    # Narrow facing-only frontier: an actual zero-intersection supported
    # stage with head dot .716 or .710 needs a local correction, not a
    # wholesale reset to a 10- or 12-degree pose. Keep measured yaw and
    # sample tiny signed offsets (root staging only, no local motion).
    facing_frontier=[q for q,_ in records if q.get("rejected_task") and q.get("physical_precheck") and all(z.get("inter_actor")==0 and z.get("actor_well")==0 and z.get("gap",0)>=.30 and z.get("physical_pass") and z.get("axis_pass") for z in q["physical_precheck"]) and .68<=min(z["head3d"] for z in q["physical_precheck"])<.72]
    facing_frontier.sort(key=lambda q:-min(z["head3d"] for z in q["physical_precheck"]))
    facing_seen=set()
    for q in facing_frontier:
        seed=copy.deepcopy(q["rejected_task"]);p=seed["stage"]["behaviour"]["composition"];h,l=p["pair"]
        axis=norm(tuple(p["interaction_axis"]));mid=[(p["marks"][h][j]+p["marks"][l][j])/2 for j in range(2)]
        rad=norm(tuple(mid));perp=(-axis[1],axis[0])
        if sum(a*b for a,b in zip(perp,rad))<0:perp=tuple(-v for v in perp)
        p["camera_axis"]=[*perp,0.]
        side=p.get("static_fit_options",{}).get("camera_side",1)
        def yaw_open(cid,sign):
            th=math.radians(p["root_yaws"][cid]);v=(math.sin(th),-math.cos(th))
            return math.degrees(math.atan2(sum(v[j]*perp[j] for j in range(2)),sum(sign*v[j]*axis[j] for j in range(2))))
        hd,ld=yaw_open(h,1),yaw_open(l,-1)
        sig=json.dumps([p["marks"],p["root_yaws"],side],sort_keys=True)
        if sig in facing_seen:continue
        facing_seen.add(sig)
        for ds,dh,dl,ah,al in [(0.,0.,0.,-side*1.,0.),(0.,0.,0.,0.,-side*1.),(0.,0.,0.,-side*2.,-side*2.),(0.,0.,0.,-side*4.,0.),(0.,0.,0.,0.,-side*4.),(0.,0.,-.025,0.,0.),(0.,0.,.025,0.,0.),(-.035,0.,0.,-side*2.,-side*2.),(-.07,0.,-.025,-side*3.,-side*1.),(-.07,0.,.025,-side*1.,-side*3.)]:
            angles=(max(-19.8,min(19.8,hd+ah)),max(-19.8,min(19.8,ld+al)))
            u=refine_stage(t,seed,ds,dh,dl,angles,[0,-6,6,-12,12,-18,18,-24,24,-30,30])
            if u is None:continue
            u=configure(u,side);pol=u["stage"]["behaviour"]["composition"]
            pol["static_fit_options"]["rolls"]=[0,-6,6,-12,12,-18,18,-24,24,-30,30]
            if mode in ("profile","wide"):pol["static_fit_options"]["offsets"]=[-19.5,-18,-14,-10,-5,0,5,10,14,18,19.5]
            pol["v20_facing_frontier"]={"source_trial":q["trial"],"source_min_dot":min(z["head3d"] for z in q["physical_precheck"]),"spacing_delta":ds,"height_delta":[dh,dl],"yaw_delta":[ah,al]}
            yield u
        if len(facing_seen)>=1:break
    # Focal-rejected stages have already cleared the seven-pose physical
    # and facing precheck. Preserve those measured marks as distinct seeds:
    # do not let the physical-rejection seed list crowd out the best focal
    # frontier. Re-render each new static candidate with unchanged gates.
    frontier=sorted([q for q,_ in records if q.get("rejected_task") and q.get("focal_precheck")],key=lambda q:-q["focal_precheck"].get("readable_ratio",0))
    frontier_seen=set()
    for q in frontier:
        seed=copy.deepcopy(q["rejected_task"]);p=seed["stage"]["behaviour"]["composition"];h,l=p["pair"]
        axis=norm(tuple(p["interaction_axis"]));mid=[(p["marks"][h][j]+p["marks"][l][j])/2 for j in range(2)]
        radial=norm(tuple(mid));perp=(-axis[1],axis[0])
        if sum(a*b for a,b in zip(perp,radial))<0:perp=tuple(-v for v in perp)
        p["camera_axis"]=[*perp,0.]
        side=p.get("static_fit_options",{}).get("camera_side",1)
        def turn(cid,sign):
            th=math.radians(p["root_yaws"][cid]);v=(math.sin(th),-math.cos(th))
            return math.degrees(math.atan2(sum(v[j]*perp[j] for j in range(2)),sum(sign*v[j]*axis[j] for j in range(2))))
        hd,ld=turn(h,1),turn(l,-1)
        sig=json.dumps([p["marks"],p["root_yaws"],side],sort_keys=True)
        if sig in frontier_seen:continue
        frontier_seen.add(sig)
        # Search the actual physical-to-focal boundary from the previously
        # cleared stage. Expanded static roll options were already legal in
        # v18; preference remains for the smallest roll among valid cameras.
        for ds,dh,dl,ah,al in [(0.,0.,0.,0.,0.),(-.04,0.,0.,0.,0.),(-.08,0.,0.,0.,0.),(-.12,0.,0.,0.,0.),(-.10,0.,-.04,0.,0.),(-.10,0.,.04,0.,0.),(-.10,0.,0.,-side*2.,-side*2.),(-.06,0.,-.06,-side*4.,0.),(-.06,0.,.06,0.,-side*4.)]:
            angles=(max(-19.8,min(19.8,hd+ah)),max(-19.8,min(19.8,ld+al)))
            u=refine_stage(t,seed,ds,dh,dl,angles,[0,-6,6,-12,12,-18,18,-24,24,-30,30])
            if u is None:continue
            u=configure(u,side);pol=u["stage"]["behaviour"]["composition"]
            opt=pol["static_fit_options"]
            opt.update(rolls=[0,-6,6,-12,12,-18,18,-24,24,-30,30],distances=[2.,3.,4.5,6.5,9.5,12.],elevations=[-.18,-.08,0.,.10,.20,.32,.44,.56,.68,.80])
            if mode in ("profile","wide"):opt["offsets"]=[-19.5,-18,-14,-10,-5,0,5,10,14,18,19.5]
            elif mode=="open_two":opt["offsets"]=[-32,-29,-24,-16,-8,0,8,16,24,29,32]
            pol["v20_focal_frontier"]={"source_trial":q["trial"],"source_ratio":q["focal_precheck"]["readable_ratio"],"spacing_delta":ds,"height_delta":[dh,dl],"yaw_delta":[ah,al]}
            yield u
        if len(frontier_seen)>=2:break
    # A small residual mesh intersection is a *rejected* measurement, not
    # a valid composition. Try independent, sub-decimetre changes around
    # near-clear poses before the wider zero-collision seed sweep.
    boundary=[q for q,_ in records if q.get("rejected_task") and q.get("physical_precheck") and all(z.get("actor_well")==0 and z.get("gap",0)>=.30 and z.get("head3d",0)>=.72 for z in q["physical_precheck"]) and 0<max(z["inter_actor"] for z in q["physical_precheck"])<=250]
    boundary.sort(key=lambda q:(sum(z["inter_actor"]>0 for z in q["physical_precheck"]),max(z["inter_actor"] for z in q["physical_precheck"])))
    boundary_seen=set()
    for q in boundary[:3]:
        seed=copy.deepcopy(q["rejected_task"]);p=seed["stage"]["behaviour"]["composition"];h,l=p["pair"]
        axis=norm(tuple(p["interaction_axis"]));mid=[(p["marks"][h][j]+p["marks"][l][j])/2 for j in range(2)]
        rad=norm(tuple(mid));perp=(-axis[1],axis[0])
        if sum(a*b for a,b in zip(perp,rad))<0:perp=tuple(-v for v in perp)
        p["camera_axis"]=[*perp,0.]
        side=p.get("static_fit_options",{}).get("camera_side",1)
        def open_angle(cid,sign):
            th=math.radians(p["root_yaws"][cid]);v=(math.sin(th),-math.cos(th))
            return math.degrees(math.atan2(sum(v[j]*perp[j] for j in range(2)),sum(sign*v[j]*axis[j] for j in range(2))))
        hd,ld=open_angle(h,1),open_angle(l,-1)
        sig=json.dumps([p["marks"],p["root_yaws"]],sort_keys=True)
        if sig in boundary_seen:continue
        boundary_seen.add(sig)
        for ds,dh,dl,ah,al in [(.02,0.,0.,0.,0.),(.04,0.,0.,0.,0.),(.06,0.,0.,0.,0.),(.02,.025,0.,0.,0.),(.02,-.025,0.,0.,0.),(.02,0.,.025,0.,0.),(.02,0.,-.025,0.,0.),(0.,0.,0.,-side*4.,0.),(0.,0.,0.,0.,-side*4.),(.02,0.,0.,-side*4.,-side*4.)]:
            turns=(max(-19.8,min(19.8,hd+ah)),max(-19.8,min(19.8,ld+al)))
            u=refine_stage(t,seed,ds,dh,dl,turns,[0,-6,6,-12,12,-18,18])
            if u is not None:yield configure(u,side)
    physical=[q for q,_ in records if q.get("rejected_task") and q.get("physical_precheck") and all(z.get("inter_actor")==0 and z.get("actor_well")==0 and z.get("gap",0)>=.30 for z in q["physical_precheck"])]
    physical.sort(key=lambda q:(not all(z.get("physical_pass",False) for z in q["physical_precheck"]),abs(min(z["head3d"] for z in q["physical_precheck"])-.72)))
    focal=sorted([q for q,_ in records if q.get("rejected_task") and q.get("focal_precheck")],key=lambda q:-q["focal_precheck"].get("readable_ratio",0))
    seeds=[];seen=set()
    for q in physical[:8]+focal[:5]:
        v=q["rejected_task"];p=v["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("support")],sort_keys=True)
        if sig in seen:continue
        seen.add(sig);seeds.append(v)
        if len(seeds)>=4:break
    # Boundary candidates change relative height, yaw and spacing separately.
    # Keeping modest body yaw <=19.8 degrees preserves the .94 body-dot gate.
    for i,seed in enumerate(seeds):
        p=seed["stage"]["behaviour"]["composition"];h,l=p["pair"];axis=norm(tuple(p["interaction_axis"]))
        mid=[(p["marks"][h][j]+p["marks"][l][j])/2 for j in range(2)];rad=norm(tuple(mid));perp=(-axis[1],axis[0])
        if sum(a*b for a,b in zip(perp,rad))<0:perp=tuple(-v for v in perp)
        seed=copy.deepcopy(seed);seed["stage"]["behaviour"]["composition"]["camera_axis"]=[*perp,0.]
        side=p.get("static_fit_options",{}).get("camera_side",1)
        variants=[(0.,0.,-.04,12.,16.),(0.,0.,-.08,16.,12.),(0.,0.,-.12,16.,16.),(-.025,0.,-.04,12.,19.8),(-.05,0.,-.06,16.,16.),(.025,0.,-.08,10.,19.8),(0.,0.,0.,10.,10.),(0.,0.,0.,14.,14.),(-.025,0.,0.,14.,19.8),(0.,0.,-.04,19.8,10.)]
        for ds,dh,dl,hd,ld in (variants if i<2 else variants[::3]):
            u=refine_stage(t,seed,ds,dh,dl,(side*hd,side*ld),[0,-6,6,-12,12,-18,18])
            if u is not None:yield configure(u,side)
    # The v19 orbit family remains available, but fresh exact camera fits
    # and the measured local boundary have priority.
    for i,v in enumerate(v19_candidates(t,old,older)):
        if i>=8:break
        if not v["stage"]["behaviour"]["composition"].get("locked_camera"):
            yield configure(v,v["stage"]["behaviour"]["composition"].get("static_fit_options",{}).get("camera_side",1))


def v21_candidates(t,old,older,roots):
    """Use the terminal iteration 20 frontier. A failed stage may seed
    a new camera search, never a reused selection."""
    selected=old.get("selected")
    if selected and selected.get("pass") and selected.get("physical_clearance_all_frames"):
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v22_preserved_seed"]={"source_iteration":21,"source_trial":selected["trial"]}
        yield u
        if selected.get("landmark_recognition_proxy_pass"):
            return
    # The terminal v20 shot 24 frontier reached .99396 readable focal
    # feasibility and .715126 collision-free reciprocal facing on distinct
    # rejected stages. Search the measured sub-grid boundary first.
    near=[q for q in old.get("trials",[]) if q.get("rejected_task") and q.get("focal_precheck") and q["focal_precheck"].get("best_readable_camera") and .94<=q["focal_precheck"]["readable_ratio"]<1.]
    near.sort(key=lambda q:-q["focal_precheck"]["readable_ratio"])
    seen_focal=set()
    for q in near:
        u=copy.deepcopy(q["rejected_task"]);p=u["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("support")],sort_keys=True)
        if sig in seen_focal:continue
        seen_focal.add(sig);proof=q["focal_precheck"];c=proof["best_readable_camera"]
        off=c["offset_deg"];e=c["elevation"];d=c["distance"];roll=c["roll_deg"]
        mode=p["interaction_mode"];limit=19.5 if mode in ("profile","wide") else 32 if mode=="open_two" else 76
        p.pop("locked_camera",None)
        p.update(staging_version=22,exact_finalist_fit=True,swept_optics_fit=True,fit_version=7,complete_actor_mesh_qc=True,sequence_fit=True)
        p["static_fit_options"].update(offsets=sorted({round(max(-limit,min(limit,off+x)),3) for x in (-4,-2,-1,-.5,0,.5,1,2,4)}),
            distances=sorted({round(max(2.,d+x),3) for x in (-1.,-.5,0.,.5,1.)}),
            elevations=sorted({round(e+x,3) for x in (-.06,-.03,-.015,0.,.015,.03,.06)}),
            rolls=sorted({max(-30,min(30,roll+x)) for x in (-6,-3,-1,0,1,3,6)}),
            head_center_y=[.38,.48,.58,.68,.78])
        p["v21_measured_focal_boundary"]={"source_trial":q["trial"],"source_ratio":proof["readable_ratio"],"source_camera":c}
        yield u
        if len(seen_focal)>=3:break
    facing=[q for q in old.get("trials",[]) if q.get("rejected_task") and q.get("physical_precheck") and all(z.get("physical_pass") and z.get("axis_pass") and z.get("inter_actor")==0 and z.get("actor_well")==0 and z.get("gap",0)>=.30 for z in q["physical_precheck"]) and .705<=min(z["head3d"] for z in q["physical_precheck"])<.72]
    facing.sort(key=lambda q:-min(z["head3d"] for z in q["physical_precheck"]))
    if facing:
        q=facing[0];seed=copy.deepcopy(q["rejected_task"]);p=seed["stage"]["behaviour"]["composition"];h,l=p["pair"]
        ax=norm(tuple(p["interaction_axis"]));pr=norm(tuple(p["camera_axis"][:2]))
        def turn(cid,sign):
            th=math.radians(p["root_yaws"][cid]);v=(math.sin(th),-math.cos(th))
            return math.degrees(math.atan2(sum(v[j]*pr[j] for j in range(2)),sum(sign*v[j]*ax[j] for j in range(2))))
        hd,ld=turn(h,1),turn(l,-1)
        # A sub-degree turn toward the actual other actor or a small level
        # adjustment is a new static stage, never a change to gesture keys.
        for ds,dh,dl,ah,al in [(0,0,0,.5,0),(0,0,0,1.,0),(0,0,0,0,.5),(0,0,0,0,1.),(0,0,-.01,0,0),(0,0,-.02,0,0),(-.015,0,-.01,0,0),(0,.015,0,0,0)]:
            angles=(math.copysign(max(0.,abs(hd)-ah),hd),math.copysign(max(0.,abs(ld)-al),ld))
            u=refine_stage(t,seed,ds,dh,dl,angles,[0,-6,6,-12,12,-18,18])
            if u is None:continue
            pol=u["stage"]["behaviour"]["composition"]
            pol.update(staging_version=22,exact_finalist_fit=True,swept_optics_fit=True,fit_version=7,complete_actor_mesh_qc=True,sequence_fit=True)
            if pol.get("support"):pol["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
            pol["v21_measured_facing_boundary"]={"source_trial":q["trial"],"source_dot":min(z["head3d"] for z in q["physical_precheck"]),"deltas":[ds,dh,dl,ah,al]}
            yield u
    records=[(q,root,iteration) for iteration,(report,root) in zip((21,20),zip((old,older),roots))
             for q in report.get("trials",[]) if q.get("task") and q.get("trial")!=99 and not q.get("reused_from")
             and q.get("physical_clearance_all_frames") and q.get("axis_pass") and q.get("camera_axis_pass") and q.get("camera_fit")]
    def well_feature_score(q):
        samples=q.get("landmark_samples",[])
        if len(samples)!=3:return 0.
        wide=q.get("mode")=="wide";coverage=.055 if wide else .033
        scores=[]
        for sample in samples:
            z=sample.get("screen",{});f=z.get("feature_counts",{})
            scores.append(min(z.get("central_fraction",0.)/.70,z.get("coverage",0.)/coverage,
                z.get("width",0.)/.26,z.get("height",0.)/.12,
                f.get("rim",0)/5,f.get("opening",0)/4,f.get("shaft",0)/8))
        return min(scores)
    optical=[]
    for q,root,source_iteration in records:
        path=root/("trial-"+str(q["trial"]))/"manifest.json"
        if not path.exists():continue
        m=read(path);p=q["task"]["stage"]["behaviour"]["composition"];mode=p["interaction_mode"];h,l=p["pair"]
        required=[l if mode=="listener_single" else h] if mode.endswith("single") else [h,l]
        b=[r["interaction"]["head_bounds"][k]["bounds"] for r in m["rows"] for k in required]
        if not b or any(x[4]<=0 for x in b):continue
        width=max(x[1] for x in b)-min(x[0] for x in b);height=max(x[3] for x in b)-min(x[2] for x in b)
        face=min(q["faces"][k]["min_height"] for k in required)
        need=.24 if mode.endswith("single") else .18
        slack=.95/max(width,height,1e-9)*face/need
        if slack<.85:continue
        optical.append((slack,well_feature_score(q),q["landmark_recognition_proxy_pass"],q,source_iteration))
    # Prioritize the explicitly requested shot-29 seed; otherwise use the
    # strongest actually rendered rim/opening/shaft + centrality score,
    # not merely a predicted centrality or a boolean pass bit. All proposals
    # still receive fresh native Blender renders and the unchanged gates.
    seen=set()
    for slack,feature_score,well,q,source_iteration in sorted(optical,key=lambda x:(x[4]==20 and x[3].get("key")=="sh29-1934" and x[3].get("trial")==3,x[4]==21 and x[3].get("key")=="sh29-1934" and x[3].get("trial")==10,x[4]==20 and x[3].get("key")=="sh25-1677" and x[3].get("trial") in (1,2),x[1],x[2],x[0]),reverse=True):
        u=copy.deepcopy(q["task"]);p=u["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("seat_staging"),p.get("support",{}),q["camera_fit"]["position"]],sort_keys=True)
        if sig in seen:continue
        seen.add(sig)
        p.pop("locked_camera",None)
        p.update(staging_version=22,exact_finalist_fit=True,swept_optics_fit=True,fit_version=7,complete_actor_mesh_qc=True,sequence_fit=True,optical_seed_camera=copy.deepcopy(q["camera_fit"]))
        opts=p.setdefault("static_fit_options",{})
        opts.update(orthogonal_axis=True,head_center_y=[.36,.48,.60,.70,.78],distances=[2.5,4.,6.,8.,10.,12.],elevations=[-.08,.04,.16,.28,.40,.52,.64,.76],rolls=[0,-6,6,-12,12,-18,18])
        p["swept_optics_source"]={"trial":q["trial"],"previous_envelope_feasibility":slack}
        p["v21_well_seed_source_trial"]=q["trial"]
        p["v21_well_seed_source_iteration"]=source_iteration
        p["v21_well_seed_feature_score"]=feature_score
        if q.get("key")=="sh29-1934" and q.get("trial")==3 and source_iteration==20:
            p["v21_sh29_trial3_seed_priority"]=True
        if q.get("key")=="sh29-1934" and q.get("trial")==10 and source_iteration==21:
            p["v22_sh29_trial10_seed_priority"]=True
            # Measured corrected-21 seed: focal 1.017786, 14/44 unsafe head frames,
            # one external face-ray hit. A fresh fit must pass both checks.
            opts.update(offsets=[6,8,9,10,11,12,14],distances=[8.,9.,10.,11.,12.],elevations=[.52,.60,.64,.68,.72,.76],rolls=[-12,-9,-7,-6,-5,-3,0])
        yield u
        if source_iteration==20 and ((t["key"]=="sh29-1934" and q.get("trial")==3) or (t["key"]=="sh25-1677" and q.get("trial") in (1,2))):
            # Move the pair around the fixed well and shift its centre relative
            # to the interaction axis. Every variant gets a new full native render.
            orbit_variants=[
                (1.25,0.,0.,0.,0.,0.),(-1.25,0.,0.,0.,0.,0.),
                (0.,.05,0.,0.,0.,0.),(0.,-.05,0.,0.,0.,0.),
                (0.,0.,.05,0.,0.,0.),(0.,0.,-.05,0.,0.,0.),
                (0.,0.,0.,.06,0.,0.),(0.,0.,0.,-.06,0.,0.),
                (0.,0.,0.,0.,.5,0.),(0.,0.,0.,0.,-.5,0.)
            ]
            for params in orbit_variants:
                yield orbit_pair(u,params,q["camera_fit"])
        if len(seen)>=3:break
    # Continue measured physical/focal/landmark frontier search from the
    # latest archives, with exactly the same acceptance rules.
    yield from v20_candidates(t,old,older,roots)

def v22_unique_candidates(t,old,older,roots):
    """Reject duplicated search inputs, never a previously failed candidate's
    native result. Every emitted stage still needs a new Blender render."""
    seen=set()
    for u in v21_candidates(t,old,older,roots):
        b=u["stage"]["behaviour"];p=b["composition"];original=t["stage"]["behaviour"]
        assert b["actors"]==original["actors"], "locked actor motion changed"
        assert p["interaction_mode"]==original["composition"]["interaction_mode"]
        assert p["class"]==original["composition"]["class"]
        assert (u["start"],u["end"])==(t["start"],t["end"])
        for k in ("drift_px_per_frame","drift_sign","angle","principal"):
            assert b.get(k)==original.get(k), "locked "+k+" changed"
        signature={k:p.get(k) for k in ("marks","root_yaws","pair","interaction_axis","camera_axis","support","seat_staging","seat_foot_support","compact_seat","static_roll_deg","static_fit_options","exact_finalist_fit","swept_optics_fit","optical_seed_camera","fit_version","locked_camera")}
        # Diagnostic metadata cannot turn a duplicate into a new stage.
        if signature["locked_camera"]:
            signature["locked_camera"]={k:v for k,v in signature["locked_camera"].items() if k in ("position","target","lens","shift_x","shift_y","roll_deg","azimuth_offset","readable_feasibility_max_lens_ratio")}
        signature["declared_scene"]=u["stage"]["declared_scene"]
        sig=json.dumps(signature,sort_keys=True,separators=(",",":"))
        if sig in seen:continue
        seen.add(sig)
        yield u

def v22_inputs(t):
    roots=[Path("assets/saying_hi_review/round12_pilot/preflight")/i/("composition-"+t["key"]) for i in ("iteration21","iteration20")]
    reports=[read(r/"selection.json") if (r/"selection.json").exists() else {"trials":[],"selected":None} for r in roots]
    return reports[0],reports[1],roots

def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","preflight","gate"]);p.add_argument("--config",required=True);p.add_argument("--task");p.add_argument("--map");p.add_argument("--out",default="preflight");p.add_argument("--inputs");a=p.parse_args();c=read(a.config)
    classes=motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    # In addition to Round 10 track comparison, preserve the full Round 11
    # rotated pose bases, actor dictionaries and exact cut/timing/grade settings.
    old=units(read("stories/saying_hi_round11_pilot.json"));new=units(c)
    for x,y in zip(old,new):
        assert x["stage"]["behaviour"]["actors"]==y["stage"]["behaviour"]["actors"]
    if a.mode=="plan":
        # Iteration 21 must be terminally published and independently audited.
        proof=Path("assets/saying_hi_review/round12_pilot/preflight/iteration21")
        report=read(proof/"composition_preflight.json")
        audit=read(proof/"independent_archive_audit.json")
        assert report.get("pass") is False, "Iteration 21 passed; stop for visual approval"
        assert audit.get("iteration")==21 and audit.get("run_id")==46306188908
        assert audit.get("all_archive_tree_exact_match") and audit.get("all_archive_files_verified",0)>0
        assert audit.get("numeric_gate_pass")==report.get("pass")
        # Exercise the actual candidate generator with committed predecessor
        # manifests before expensive Blender jobs begin, while keeping stdout
        # exclusively the workflow matrix.
        import sys
        for t in new:
            old,older,roots=v22_inputs(t)
            if (roots[0]/"selection.json").exists():
                candidates=list(v22_unique_candidates(t,old,older,roots))
                count=len(candidates)
                assert count>0, "empty candidate generator "+t["key"]
                expected={"sh26-1745":14,"sh27-1807":0,"sh30-2006":11}
                if t["key"] in expected:
                    q=old.get("selected")
                    assert q and q.get("trial")==expected[t["key"]] and q.get("pass") and q.get("physical_clearance_all_frames") and q.get("landmark_recognition_proxy_pass"), "confirmed iteration 21 local-pass seed changed: "+t["key"]
                    assert candidates[0]["stage"]["behaviour"]["composition"].get("v22_preserved_seed")=={"source_iteration":21,"source_trial":expected[t["key"]]}, "iteration 21 seed not first: "+t["key"]
                if t["key"]=="sh29-1934":
                    assert any(x["stage"]["behaviour"]["composition"].get("v21_sh29_trial3_seed_priority") and x["stage"]["behaviour"]["composition"].get("v21_well_seed_source_iteration")==20 for x in candidates), "shot 29 iteration 20 trial 3 optical seed was not emitted"
                    assert any(x["stage"]["behaviour"]["composition"].get("v22_sh29_trial10_seed_priority") for x in candidates), "corrected iteration 21 shot 29 trial 10 optical seed was not emitted"
                    print("R12_V22_SH29_TRIAL10_SEED_VALIDATED",file=sys.stderr)
                    print("R12_V21_SH29_TRIAL3_SEED_VALIDATED",file=sys.stderr)
                if t["key"]=="sh25-1677":
                    assert any(x["stage"]["behaviour"]["composition"].get("v21_well_seed_source_iteration")==20 and x["stage"]["behaviour"]["composition"].get("v21_well_seed_source_trial") in (1,2) for x in candidates), "shot 25 iteration 20 strongest measured well-feature seed was not emitted"
                    print("R12_V21_SH25_FEATURE_SEED_VALIDATED",file=sys.stderr)
                print("R12_V21_GENERATOR_VALIDATED",t["key"],count,file=sys.stderr)
        print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")));return
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    if a.mode=="preflight":
        t=json.loads(a.task);trials=[]
        latestroot=Path("assets/saying_hi_review/round12_pilot/preflight/iteration21")/("composition-"+t["key"])
        oldroot=Path("assets/saying_hi_review/round12_pilot/preflight/iteration20")/("composition-"+t["key"])
        latest=read(latestroot/"selection.json") if (latestroot/"selection.json").exists() else {"trials":[],"selected":None}
        old=read(oldroot/"selection.json") if (oldroot/"selection.json").exists() else {"trials":[],"selected":None}
        sel=latest.get("selected")
        for i,u in enumerate(v22_unique_candidates(t,latest,old,(latestroot,oldroot))):
            pol=u["stage"]["behaviour"]["composition"]
            pol.update(trial=i,complete_actor_mesh_qc=True,fit_version=7)
            assert u["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
            d=out/f"trial-{i}";d.mkdir(exist_ok=True)
            with (d/"render.log").open("w") as f:
                proc=subprocess.run(["timeout","--kill-after=20s","12m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",a.config,"--task",json.dumps(u),"--map",a.map,"--output",str(d),"--preflight"],stdout=f,stderr=subprocess.STDOUT)
            if proc.returncode or not (d/"manifest.json").exists():
                rejection=next((line.split("R12_PHYSICAL_REJECT ",1)[1] for line in (d/"render.log").read_text(errors="replace").splitlines() if line.startswith("R12_PHYSICAL_REJECT ")),None)
                focal=next((line.split("R12_FOCAL_REJECT ",1)[1] for line in (d/"render.log").read_text(errors="replace").splitlines() if line.startswith("R12_FOCAL_REJECT ")),None)
                trials.append({"trial":i,"rejected_task":u,"error":"physical precheck failed" if rejection else "focal envelope infeasible" if focal else "native preflight failed","physical_precheck":json.loads(rejection) if rejection else None,"focal_precheck":json.loads(focal) if focal else None,"returncode":proc.returncode});continue
            m=read(d/"manifest.json");assert len(m["rows"])==t["end"]-t["start"] and len(m["rendered"])==3
            q=assess(m,u);q["still_sha256"]={x.name:sha(x) for x in d.glob("frame_*.png")};assert len(q["still_sha256"])==3
            q["task"]=m["task"];q["camera_fit"]=m["rows"][0]["composition"]["camera_fit"];trials.append(q)
            if q["pass"] and q["landmark_recognition_proxy_pass"]:break
        valid=[x for x in trials if "task" in x]
        # A selected composition must be a fresh, fully passing candidate.
        # Preserve failed attempts in trials for diagnosis, but never promote
        # a failed candidate or prior fallback into selection.json selected.
        passing=[x for x in valid if x.get("pass") and x.get("physical_clearance_all_frames") and not x.get("reused_from") and x.get("trial")!=99]
        best=min(passing,key=lambda x:(not x["framing_pass"],not x["landmark_recognition_proxy_pass"],not x.get("full_head_safe",False),not x.get("self_clear",False),abs(x.get("camera_fit",{}).get("roll_deg") or 0)>15,abs(x.get("camera_fit",{}).get("roll_deg") or 0),sum(v["external_max"] for v in x["faces"].values()),-sum(s["screen"]["coverage"] for s in x["landmark_samples"]))) if passing else None
        # Fail closed: do not copy a previously rejected selection into a new
        # iteration. A missing fresh candidate stays null and the gate fails.
        write(out/"selection.json",{"key":t["key"],"render_source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"trials":trials,"selected":best});return
    sel=[read(x) for x in sorted(Path(a.inputs).glob("*/selection.json"))];chosen=[x["selected"] for x in sel if x["selected"] is not None];g=gate(chosen,classes)
    source_commits={s.get("render_source_commit") for s in sel}
    assert len(sel)==11 and len(source_commits)==1 and None not in source_commits,("mixed or missing renderer source",source_commits)
    render_source=next(iter(source_commits))
    assert len(render_source)==40 and all(c in "0123456789abcdef" for c in render_source)
    report={"pass":all(g.values()),"gates":g,"selections":sel,"render_source_commit":render_source,"motion_lock":True,"semantic_visual_review_required":True,"well_proxy_pass_compositions":sum(q["landmark_recognition_proxy_pass"] for q in chosen)}
    report["gate_counts"]={
        "reciprocal_facing":{"passed":sum(q["axis_pass"] for q in chosen),"required":11},
        "full_head_framing":{"passed":sum(q["full_head_safe"] for q in chosen),"required":11},
        "role_appropriate_framing":{"passed":sum(q["framing_pass"] for q in chosen),"required":11},
        "recognizable_well":{"passed":sum(q["landmark_recognition_proxy_pass"] for q in chosen),"required":6,"total":11},
        "wide_well":{"passed":sum(q["mode"]=="wide" and q["landmark_recognition_proxy_pass"] for q in chosen),"required":2},
        "all_frame_physical_clearance":{"passed":sum(q.get("physical_clearance_all_frames",False) for q in chosen),"required":11},
        "failed_fallback":{"count":sum(q.get("trial")==99 or bool(q.get("reused_from")) or not q["pass"] for q in chosen),"allowed":0}
    }
    write(out/"composition_preflight.json",report)
    # Exact selected stills form a separate sheet, including failed selections.
    from PIL import Image,ImageDraw
    sheet=Image.new("RGB",(648,410*max(1,len(chosen))),(28,28,28));draw=ImageDraw.Draw(sheet)
    for i,q in enumerate(chosen):
        d=Path(a.inputs)/("composition-"+q["key"])/("trial-"+str(q["trial"]))
        for j,path in enumerate(sorted(d.glob("frame_*.png"))):
            sheet.paste(Image.open(path).convert("RGB").resize((216,384)),(j*216,i*410))
            draw.text((j*216+3,i*410+386),q["key"]+" "+q["mode"],fill="white")
    sheet.save(out/"frame_sheet.png")
    if not report["pass"]:return
    by={q["key"]:q for q in chosen};matrix=[]
    for t in tasks(c):
        q=by[f'{t["shot"]}-{t["unit_start"]}'];st=copy.deepcopy(q["task"]["stage"]);st["behaviour"]["composition"]["locked_camera"]=q["camera_fit"]
        t={**t,"stage":st};matrix.append({"key":t["key"],"task":json.dumps(t,separators=(",",":"))})
    write(out/"matrix.json",{"include":matrix})
if __name__=="__main__":main()
