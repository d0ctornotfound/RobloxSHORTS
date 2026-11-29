"""Round 12 role-aware native still gate. Preserve all unsuccessful trials."""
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
    return {"key":t.get("key"),"mode":mode,"class":p["class"],"trial":p["trial"],"frames":len(rows),"faces":faces,"face_ratio_min":ratio,"framing_pass":framing,"full_head_safe":full_head,"own_face_visible_min":own_min,"own_face_visible_threshold":own_threshold,"self_clear":self_clear,"camera_face_min":camera_face_min,"camera_face_threshold":camera_face_threshold,"camera_face_clear":camera_face_clear,"physical_clearance_pass":physical_ok,"physical_clearance_all_frames":all_physical,"head_to_partner_3d_min":partner3d,"face_center_gap_min":min_gap,"physical_clearance_samples":physical,"legacy_narrator_24_percent":faces[h]["min_height"]>=.24,"axis_pass":axis,"min_head_to_partner":min(x["head_to_partner_dot"] for r in rows for x in r["interaction"]["actors"].values()),"min_body_to_partner":min(x["body_to_partner_dot"] for r in rows for x in r["interaction"]["actors"].values()),"camera_axis_dot_range":[min(a),max(a)],"camera_axis_pass":camera_pass,"landmark_samples":[{"frame":s["frame"],"screen":{k:v for k,v in s["screen"].items() if k!="sample_pixels"},"pixels":s["pixels"]} for s in samples],"landmark_recognition_proxy_pass":recognized,"backdrop_pass":backdrop,"max_near_black":darkness,"pass":axis and camera_pass and framing and backdrop and darkness<=2 and (mode!="wide" or recognized)}
def gate(chosen,classes):
    wide=[q for q in chosen if q["mode"]=="wide"]
    paired=[q for q in chosen if not q["mode"].endswith("single")]
    g={"all_11":len(chosen)==11,"angle_rotation":all(a!=b for a,b in zip(classes,classes[1:])) and max(collections.Counter(classes).values())<=3,"interaction_axis":all(q["axis_pass"] and q["camera_axis_pass"] for q in chosen),"role_appropriate_framing":all(q["framing_pass"] for q in chosen),"paired_listener_scale":len(paired)==9 and all(min(x["min_height"] for x in q["faces"].values())>=.18 and q["face_ratio_min"]>=.67 for q in paired),"well_majority":sum(q["landmark_recognition_proxy_pass"] for q in chosen)>=6,"wides_well":len(wide)==2 and all(q["landmark_recognition_proxy_pass"] for q in wide),"square_backdrop":all(q["backdrop_pass"] for q in chosen),"darkness":all(q["max_near_black"]<=2 for q in chosen),"physical_clearance":all(q["physical_clearance_pass"] for q in chosen),"physical_clearance_all_frames":all(q.get("physical_clearance_all_frames",False) for q in chosen),"camera_face_readability":all(q["camera_face_clear"] for q in chosen)}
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

def v12_candidates(t,old,older):
    b=t["stage"]["behaviour"];p=b["composition"];mode=p["interaction_mode"]
    h=b["principal"];l=next(k for k,a in b["actors"].items() if a["state"]=="LISTENING")
    def valid(record):
        return [x for x in record.get("trials",[]) if x.get("task") and x.get("physical_clearance_all_frames") and x.get("trial")!=99]
    latest=valid(old);previous=valid(older)
    latest.sort(key=lambda q:(not q["pass"],not q["landmark_recognition_proxy_pass"],not q["full_head_safe"]))
    backup_well=mode.startswith("ots") and t["key"] in ("sh25-1677","sh30-1978")
    # A valid passing selection may be replayed exactly, never treat a failed
    # fallback as a candidate pass. Recheck every native frame and still.
    if latest and latest[0]["pass"]:
        q=latest[0];u=copy.deepcopy(q["task"]);pol=u["stage"]["behaviour"]["composition"]
        pol.update(trial=0,complete_actor_mesh_qc=True,fit_version=7,locked_camera=copy.deepcopy(q["camera_fit"]))
        yield u
        if backup_well and not q["landmark_recognition_proxy_pass"]:
            # Preserve the exact passing candidate; test one new camera fit
            # as an optional aggregate well-count improvement.
            yield joint_camera(copy.deepcopy(q["task"]))
            return
        if mode.endswith("single") or mode.startswith("ots") or q["landmark_recognition_proxy_pass"]:return
    if mode.endswith("single"):
        for i in range(3):yield stage_pair_v9(t,i)
        return
    def deficit(q):
        return (not q["pass"],not q["landmark_recognition_proxy_pass"],
                sum(max(0,.18-v["min_height"]) for v in q["faces"].values())*2+
                sum(max(0,.12-v) for v in q["camera_face_min"].values())+
                .025*(not q["full_head_safe"])+.025*(not q["self_clear"]))
    clear=sorted(latest+previous,key=deficit)
    # Use complete-mesh collision-free stages as the start of NEW joint
    # camera fits. No reuse of failing cameras/certificates.
    unique=set()
    for q in clear:
        u=copy.deepcopy(q["task"]);pol=u["stage"]["behaviour"]["composition"]
        key=json.dumps([pol["marks"],pol["root_yaws"],pol.get("seat_staging"),pol.get("compact_seat")],sort_keys=True)
        if key in unique:continue
        unique.add(key)
        yield joint_camera(u)
        if len(unique)>=2:break
    # V11's true root-centred placements .65-.91m caused torso, garment
    # and head intersection even with the compact lower-body solver.
    # Expand actual torso separation, vary static height, and test the
    # mirror orientation to clear the locked asymmetric arm envelopes.
    rejected=[q for q in old.get("trials",[]) if q.get("rejected_task") and q.get("physical_precheck")]
    rejected.sort(key=lambda q:(max(x["inter_actor"]+x["actor_well"]+x["seat_support"].get("other_actor_seat_triangle_pairs",0) for x in q["physical_precheck"]),-min(x["head3d"] for x in q["physical_precheck"])))
    ref=(rejected[0]["rejected_task"] if rejected else clear[0]["task"] if clear else (old.get("selected") or older.get("selected") or {}).get("task"))
    if ref is None:ref=stage_pair_v9(t,0)
    families=[
        # actual root separation, knee bend, ground elevation, swivel,
        # body open-outs, pair mirror, landmark radial/axis adjustment
        (1.02,70,0.,35,(19.8,19.8),False,0),
        (1.14,70,0.,35,(19.8,19.8),False,0),
        (1.26,70,0.,35,(19.8,19.8),False,0),
        (1.38,70,0.,35,(19.8,19.8),False,0),
        (1.02,70,0.,35,(19.8,19.8),True,0),
        (1.14,70,0.,35,(19.8,19.8),True,0),
        (1.26,70,0.,35,(19.8,19.8),True,0),
        (1.38,70,0.,35,(19.8,19.8),True,0),
        (1.10,55,0.,45,(19.8,19.8),False,-8),
        (1.22,55,0.,45,(19.8,19.8),True,8),
        (1.34,55,0.,45,(19.8,19.8),False,8),
        (1.46,55,0.,45,(19.8,19.8),True,-8),
        (1.10,90,0.,45,(19.8,19.8),False,0),
        (1.22,90,.12,45,(19.8,19.8),True,0),
        (1.34,90,0.,45,(19.8,19.8),True,0),
        (1.46,90,.12,45,(19.8,19.8),False,0),
        (1.22,70,.12,-35,(12,19.8),False,-10),
        (1.22,70,.12,-35,(19.8,12),True,10),
        (1.34,70,.0,-35,(19.8,19.8),False,10),
        (1.34,70,.0,-35,(19.8,19.8),True,-10),
    ]
    for sep,bend,ground,swivel,turn,mirror,delta in families:
        seed=copy.deepcopy(ref);pol=seed["stage"]["behaviour"]["composition"]
        if mirror:pol["interaction_axis"]=[-v for v in pol["interaction_axis"]]
        u=local_stage(t,seed,0,("marks",sep,ground,turn,delta,0,False))
        pol=u["stage"]["behaviour"]["composition"]
        leg_forward=(math.sin(math.radians(pol["root_yaws"][l])),-math.cos(math.radians(pol["root_yaws"][l])))
        perp=pol["camera_axis"][:2]
        sgn=1 if sum(a*b for a,b in zip(rotate(leg_forward,45),perp))>=sum(a*b for a,b in zip(rotate(leg_forward,-45),perp)) else -1
        pol["compact_seat"]={l:{"leg_swivel_deg":sgn*swivel,"knee_bend_deg":bend}}
        pol["require_3d_facing"]=True
        pol["v12_root_separation"]=sep;pol["v12_mirrored"]=mirror
        yield joint_camera(u)
    # Across-well view: the existing well is foreground instead of behind
    # the two performers. Reorient both static body marks toward that
    # camera side while still facing the partner and using real clearance.
    if mode in ("wide","profile","open_two"):
        for sep,bend,mirror in ((1.10,70,False),(1.22,70,True),(1.34,70,False),(1.34,90,True),(1.46,90,False)):
            seed=copy.deepcopy(ref);pol=seed["stage"]["behaviour"]["composition"]
            if mirror:pol["interaction_axis"]=[-v for v in pol["interaction_axis"]]
            u=local_stage(t,seed,0,("marks",sep,0.,(19.8,19.8),0,0,False))
            st=u["stage"];pol=st["behaviour"]["composition"];sc=st["declared_scene"]
            axis=pol["interaction_axis"];perp=[-v for v in pol["camera_axis"][:2]]
            ca=math.cos(math.radians(19.8));sa=math.sin(math.radians(19.8))
            hv=norm(tuple(ca*axis[j]+sa*perp[j] for j in range(2)))
            lv=norm(tuple(-ca*axis[j]+sa*perp[j] for j in range(2)))
            sc["standing"][h]["yaw_deg"]=yaw(hv);sc["seat_marks"][l]["yaw_deg"]=yaw(lv)
            pol.update(root_yaws={h:yaw(hv),l:yaw(lv)},camera_axis=[*perp,0.],require_3d_facing=True)
            sgn=1 if sum(a*b for a,b in zip(rotate(lv,45),perp))>=sum(a*b for a,b in zip(rotate(lv,-45),perp)) else -1
            pol["compact_seat"]={l:{"leg_swivel_deg":sgn*35,"knee_bend_deg":bend}}
            pol["v12_root_separation"]=sep;pol["v12_mirrored"]=mirror
            u=joint_camera(u);pol["static_fit_options"]["camera_side"]=-1
            yield u
    # Non-seated characters may keep original standing stance; actual marks
    # still vary, and these are fresh physical/camera trials.
    if l in t["stage"]["declared_scene"]["standing"]:
        for sep,mirror,delta in ((1.12,False,0),(1.24,False,0),(1.36,False,-8),(1.12,True,0),(1.24,True,0),(1.36,True,8)):
            seed=copy.deepcopy(ref);pol=seed["stage"]["behaviour"]["composition"]
            if mirror:pol["interaction_axis"]=[-v for v in pol["interaction_axis"]]
            u=local_stage(t,seed,0,("marks",sep,0.,(19.8,19.8),delta,0,True))
            pol=u["stage"]["behaviour"]["composition"];pol.pop("compact_seat",None)
            pol["v12_root_separation"]=sep;pol["v12_mirrored"]=mirror
            yield joint_camera(u)

def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","preflight","gate"]);p.add_argument("--config",required=True);p.add_argument("--task");p.add_argument("--map");p.add_argument("--out",default="preflight");p.add_argument("--inputs");a=p.parse_args();c=read(a.config)
    classes=motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    # In addition to Round 10 track comparison, preserve the full Round 11
    # rotated pose bases, actor dictionaries and exact cut/timing/grade settings.
    old=units(read("stories/saying_hi_round11_pilot.json"));new=units(c)
    for x,y in zip(old,new):
        assert x["stage"]["behaviour"]["actors"]==y["stage"]["behaviour"]["actors"]
    if a.mode=="plan":
        print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")));return
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    if a.mode=="preflight":
        t=json.loads(a.task);trials=[]
        oldroot=Path("assets/saying_hi_review/round12_pilot/preflight/iteration11")/("composition-"+t["key"])
        olderroot=Path("assets/saying_hi_review/round12_pilot/preflight/iteration10")/("composition-"+t["key"])
        old=read(oldroot/"selection.json") if (oldroot/"selection.json").exists() else {"trials":[],"selected":None}
        older=read(olderroot/"selection.json") if (olderroot/"selection.json").exists() else {"trials":[],"selected":None}
        sel=old.get("selected")
        for i,u in enumerate(v12_candidates(t,old,older)):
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
            if q["pass"] and (q["landmark_recognition_proxy_pass"] or q["mode"].endswith("single") or (q["mode"].startswith("ots") and t["key"] not in ("sh25-1677","sh30-1978"))):break
        valid=[x for x in trials if "task" in x]
        best=min(valid,key=lambda x:(not x["pass"],not x["framing_pass"],not x["landmark_recognition_proxy_pass"],not x.get("full_head_safe",False),not x.get("self_clear",False),sum(v["external_max"] for v in x["faces"].values()),-sum(s["screen"]["coverage"] for s in x["landmark_samples"]))) if valid else None
        if best is None and sel:
            # Preserve a valid prior failed selection as explicit fallback,
            # never count it as all-frame or as a new passing result.
            src=oldroot/f'trial-{sel["trial"]}';dest=out/"trial-99"
            if src.exists():
                shutil.copytree(src,dest,dirs_exist_ok=True)
                best=copy.deepcopy(sel);best.update(trial=99,reused_from=str(src),pass_=False,physical_clearance_all_frames=False)
                best["pass"]=False;best["framing_pass"]=False;best["physical_clearance_pass"]=False
                trials.append(best)
        write(out/"selection.json",{"key":t["key"],"trials":trials,"selected":best});return
    sel=[read(x) for x in sorted(Path(a.inputs).glob("*/selection.json"))];chosen=[x["selected"] for x in sel if x["selected"] is not None];g=gate(chosen,classes)
    report={"pass":all(g.values()),"gates":g,"selections":sel,"motion_lock":True,"semantic_visual_review_required":True,"well_proxy_pass_compositions":sum(q["landmark_recognition_proxy_pass"] for q in chosen)}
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
