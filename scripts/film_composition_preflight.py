"""Composition-only preflight: iterate native stills plus all-frame geometry."""
import argparse,collections,copy,json,math,subprocess
from pathlib import Path
from film_timeline import read,write,sha
from film_direction_pilot import tasks

def units(c):
    seen=set();out=[]
    for t in tasks(c):
        key=(t["shot"],t["unit_start"],t["unit_end"])
        if key in seen:continue
        seen.add(key);out.append({**t,"key":f'{key[0]}-{key[1]}',"start":key[1],"end":key[2]})
    return out

def motion_lock(c,baseline):
    a,b=units(c),units(baseline);assert len(a)==len(b)==11
    for t,u in zip(a,b):
        assert (t["shot"],t["start"],t["end"])==(u["shot"],u["start"],u["end"])
        x,y=t["stage"]["behaviour"],u["stage"]["behaviour"]
        for k in ("model","calibration","camera_mode","drift_px_per_frame","drift_sign","cut_cue","cut_alignment"):assert x[k]==y[k],k
        assert x["actors"][x["principal"]]["action_tracks"]==y["actors"][y["principal"]]["action_tracks"]
        assert x["actors"][x["principal"]]["holds"][0]["expression"]==y["actors"][y["principal"]]["holds"][0]["expression"]
        assert all(a==y["actors"][k] for k,a in x["actors"].items() if k!=x["principal"])
        assert t["stage"]["direction"]["grade_fill"]==u["stage"]["direction"]["grade_fill"]
    assert c["grade_preset"]==baseline["grade_preset"]
    cl=[t["stage"]["behaviour"]["composition"]["class"] for t in a]
    assert all(x!=y for x,y in zip(cl,cl[1:])) and max(collections.Counter(cl).values())<=3
    return cl

def variant(t,trial,iteration=1):
    if iteration==2:return rim_variant(t,trial)
    if iteration==3:return clearance_variant(t,trial)
    if iteration==4:return screen_clearance_variant(t,trial)
    t=copy.deepcopy(t);st=t["stage"];b=st["behaviour"];p=b["composition"];cl=p["class"];i=p["ordinal"]
    ax_deg=[-18,16,-28,10,28,-10,22,-24,6,30,-12][i]+[0,12,-12,0][trial]
    rad=math.radians(ax_deg);ax=(math.sin(rad),-math.cos(rad));lat=(-ax[1],ax[0])
    p["camera_axis"]=[*ax,0];p["trial"]=trial
    sep,depth,hero_r,side=[(.66,.85,2.48,1),(.60,1.05,2.66,-1),(.78,.80,2.65,1),(.52,1.18,2.76,-1)][trial]
    if cl=="geography_wide":sep+=.04;hero_r+=.16
    if cl=="over_shoulder":sep+=.10;depth=-.16 if trial==0 else .45
    if cl=="reverse":side*=-1
    if cl=="side_profile":side*=(-1 if i%2 else 1)
    hero=[ax[j]*hero_r-side*lat[j]*sep/2 for j in range(2)]+[0]
    listener=[ax[j]*(hero_r-depth)+side*lat[j]*sep/2 for j in range(2)]+[0]
    lr=math.hypot(*listener[:2])
    if lr<1.86:listener[:2]=[v*1.86/lr for v in listener[:2]]
    yaw=math.degrees(math.atan2(ax[0],-ax[1]))
    hturn={"front_mcu":0,"side_profile":side*43,"over_shoulder":side*19,"geography_wide":side*18,"reverse":-side*25}[cl]
    lturn={"front_mcu":-side*23,"side_profile":-side*28,"over_shoulder":-side*42,"geography_wide":-side*20,"reverse":side*24}[cl]
    hero_id=b["principal"];lid=next(k for k,a in b["actors"].items() if a["state"]=="LISTENING")
    st["declared_scene"]["standing"][hero_id].update(position=hero,yaw_deg=yaw+hturn)
    if lid in st["declared_scene"]["standing"]:st["declared_scene"]["standing"][lid].update(position=listener,yaw_deg=yaw+lturn)
    else:st["declared_scene"].setdefault("seat_marks",{})[lid]={"xyz":listener,"yaw_deg":yaw+lturn}
    return t


def rim_variant(t,trial):
    """Second pass: camera looks into square, actors shifted off landmark sightline.
    Four distinctly different physical placements, including far-rim foreground."""
    t=copy.deepcopy(t);st=t["stage"];b=st["behaviour"];p=b["composition"];cl=p["class"];i=p["ordinal"]
    deg=[-18,16,-28,10,28,-10,22,-24,6,30,-12][i]
    ax_deg=deg+[0,-12,12,0][trial]
    rad=math.radians(ax_deg);ax=(math.sin(rad),-math.cos(rad));lat=(-ax[1],ax[0])
    side=1 if (i+trial)%2==0 else -1
    # Camera on inward-facing side; pair placed tangent to, or beyond, the rim.
    # Hero and listener depth stagger leaves a clear wedge to the landmark.
    if trial in (0,1,2):
        lateral=[1.95,2.15,1.82][trial]*side
        along=[.38,-.25,.78][trial]
        sep=[.70,.78,.61][trial]
        depth=[1.0,1.25,.85][trial]
        hero=[ax[j]*along+lat[j]*lateral for j in range(2)]+[0]
        listener=[ax[j]*(along-depth)+lat[j]*(lateral-side*sep) for j in range(2)]+[0]
    else:
        lateral=.62*side;along=-1.95;sep=.72;depth=1.0
        hero=[ax[j]*along+lat[j]*lateral for j in range(2)]+[0]
        listener=[ax[j]*(along-depth)+lat[j]*(lateral-side*sep) for j in range(2)]+[0]
    # Keep entire root support outside stone rim.
    for pos in (hero,listener):
        rr=math.hypot(*pos[:2])
        if rr<1.95:pos[:2]=[v*1.95/rr for v in pos[:2]]
    yaw=math.degrees(math.atan2(ax[0],-ax[1]))
    hturn={"front_mcu":0,"side_profile":side*46,"over_shoulder":side*18,"geography_wide":side*14,"reverse":-side*26}[cl]
    lturn={"front_mcu":-side*24,"side_profile":-side*30,"over_shoulder":-side*40,"geography_wide":-side*15,"reverse":side*25}[cl]
    hero_id=b["principal"];lid=next(k for k,a in b["actors"].items() if a["state"]=="LISTENING")
    st["declared_scene"]["standing"][hero_id].update(position=hero,yaw_deg=yaw+hturn)
    if lid in st["declared_scene"]["standing"]:
        st["declared_scene"]["standing"][lid].update(position=listener,yaw_deg=yaw+lturn)
    else:st["declared_scene"].setdefault("seat_marks",{})[lid]={"xyz":listener,"yaw_deg":yaw+lturn}
    p.update(camera_axis=[*ax,0],trial=trial,iteration=2,elevations=[.10,.23,.38] if cl!="geography_wide" else [.22,.36,.48],landmark_side=-side)
    return t


def clearance_variant(t,trial):
    """Preserve successful rim staging; solve the listener's projected clearance
    in the selected camera basis, not in world-axis guesses."""
    prior=read("assets/saying_hi_review/round11_pilot/preflight/iteration2/composition_preflight.json")
    q=next(s["selected"] for s in prior["selections"] if s["key"]==t["key"])
    t=copy.deepcopy(q["task"]);st=t["stage"];b=st["behaviour"];p=b["composition"]
    p.update(iteration=3,trial=trial);p.pop("locked_camera",None)
    f=q["camera_fit"];cam=f["position"];target=f["target"]
    dx,dy=cam[0]-target[0],cam[1]-target[1];dd=math.hypot(dx,dy)
    ax=(dx/dd,dy/dd);lat=(-ax[1],ax[0])
    hid=b["principal"];lid=next(k for k,a in b["actors"].items() if a["state"]=="LISTENING")
    hero=st["declared_scene"]["standing"][hid]["position"]
    rec=st["declared_scene"]["standing"].get(lid)
    old=rec["position"] if rec else st["declared_scene"]["seat_marks"][lid]["xyz"]
    side=1 if sum((old[j]-hero[j])*lat[j] for j in range(2))>=0 else -1
    # More depth makes the secondary face smaller; lateral offsets keep
    # its silhouette beside, rather than behind, the narrator's head.
    sep,depth=[(.94,1.50),(1.10,1.85),(.80,2.15),(1.05,2.45)][trial]
    pos=[hero[j]+side*lat[j]*sep-ax[j]*depth for j in range(2)]+[0]
    rr=math.hypot(*pos[:2])
    if rr<1.95:pos[:2]=[v*1.95/rr for v in pos[:2]]
    yaw=math.degrees(math.atan2(ax[0],-ax[1]))-side*12
    if rec:rec.update(position=pos,yaw_deg=yaw)
    else:st["declared_scene"]["seat_marks"][lid]={"xyz":pos,"yaw_deg":yaw}
    p["camera_axis"]=[*ax,0];p["elevations"]=[.06,.16,.27,.38]
    return t


def screen_clearance_variant(t,trial):
    """Use measured full-beat screen envelopes, with the last camera as a
    fixed baseline. Adjust only static composition and listener placement.
    Four rendered trials per affected composition; no motion track changes."""
    base=Path("assets/saying_hi_review/round11_pilot/preflight/iteration3")
    prior=read(base/"composition_preflight.json")
    q=next(s["selected"] for s in prior["selections"] if s["key"]==t["key"])
    t=copy.deepcopy(q["task"]);st=t["stage"];b=st["behaviour"];p=b["composition"]
    m=read(base/("composition-"+q["key"])/("trial-"+str(q["trial"]))/"manifest.json")
    f=copy.deepcopy(q["camera_fit"]);cam=f["position"];target=f["target"]
    hid=b["principal"];lid=next(k for k,a in b["actors"].items() if a["state"]=="LISTENING")
    rows=m["rows"];row=rows[0];mat=row["behaviour"]["camera"]["matrix"]
    # Use camera basis from measured native first frame (row-major matrix).
    right=[mat[0],mat[4],mat[8]];forward=[-mat[2],-mat[6],-mat[10]]
    origin=[mat[3],mat[7],mat[11]]
    # Face quad is the final four points of the evaluated pose signature.
    face=row["direction"]["actors"][lid]["pose"][-4:]
    center=[sum(v[j] for v in face)/4 for j in range(3)]
    ground_forward=[forward[0],forward[1],0];gn=math.hypot(*ground_forward[:2]);ground_forward=[v/gn for v in ground_forward]
    dot=lambda a,b:sum(x*y for x,y in zip(a,b))
    hb=[r["actor_qc"][hid]["face_external"]["bounds"] for r in rows]
    lb=[r["actor_qc"][lid]["face_external"]["bounds"] for r in rows]
    hmin=min(x[0] for x in hb);hmax=max(x[1] for x in hb)
    lcenter=(min(x[0] for x in lb)+max(x[1] for x in lb))/2
    # Reserve margin for the observed moving face and brim. A slightly higher
    # static focal length repairs the seated-wide scale without retiming drift.
    key=q["key"]
    if key=="sh26-1745":
        dz,desired,shift,zoom=[(.12,.20,.020,1.025),(.35,.21,.025,1.035),(.52,.19,.030,1.025),(.75,.20,.025,1.045)][trial]
    elif key=="sh23-1609":
        dz,desired,shift,zoom=[(.45,.73,0,1),(.75,.76,.012,1),(.95,.70,0,1),(1.25,.73,.018,1)][trial]
    elif key=="sh25-1677":
        dz,desired,shift,zoom=[(1.00,.84,.060,1),(1.45,.85,.070,1),(1.85,.84,.075,1),(2.20,.85,.080,1)][trial]
    else:
        dz,desired,shift,zoom=[(.35,.83,.012,1),(.65,.84,.020,1),(.95,.84,.022,1),(1.20,.85,.025,1)][trial]
    # Horizontal camera shift is a static aim offset in the base fit. The
    # original Round 10 per-frame drift and all gesture/idle tracks are retained.
    fx=f["lens"]/36.0
    d=math.sqrt(sum((a-b)**2 for a,b in zip(cam,target)))
    f["target"]=[target[j]+right[j]*d*shift/fx for j in range(3)]
    f["lens"]*=zoom
    rel=[center[j]-origin[j]+ground_forward[j]*dz for j in range(3)]
    z=dot(rel,forward)
    wanted=(desired+shift-.5)*z/(fx*zoom)
    dx=wanted-dot(rel,right)
    rec=st["declared_scene"]["standing"].get(lid)
    old=rec["position"] if rec else st["declared_scene"]["seat_marks"][lid]["xyz"]
    pos=[old[j]+ground_forward[j]*dz+right[j]*dx for j in range(2)]+[old[2]]
    rr=math.hypot(*pos[:2])
    if rr<1.95:pos[:2]=[v*1.95/rr for v in pos[:2]]
    if rec:rec["position"]=pos
    else:st["declared_scene"]["seat_marks"][lid]["xyz"]=pos
    p.update(iteration=4,trial=trial,locked_camera=f,screen_envelope_source={"iteration":3,"speaker_x":[hmin,hmax],"listener_x_center":lcenter,"depth_offset":dz,"target_x":desired,"aim_shift":shift,"lens_factor":zoom})
    return t

def assess(m,t):
    rows=m["rows"];b=t["stage"]["behaviour"];p=b["principal"];lid=next(k for k,a in b["actors"].items() if a["state"]=="LISTENING")
    assert len(rows)==t["end"]-t["start"] and len(m["rendered"])==3
    def good(cid):return all(r["direction"]["actors"][cid]["face_safe"] and r["actor_qc"][cid]["face_external"]["blocked"]==0 for r in rows)
    h=min(r["direction"]["actors"][p]["face_height"] for r in rows);sp=good(p) and h>=.24;li=good(lid)
    well=sum(r["direction"]["landmarks"]["well"]["pass"] for r in rows)
    bg=all(r["composition"]["backdrop"]["pass"] for r in rows)
    wide=b["composition"]["class"]=="geography_wide"
    dark=max(r["near_black_percent"] for r in m["rendered"])
    return {"key":t["key"],"trial":b["composition"]["trial"],"class":b["composition"]["class"],"pose":b["actors"][p]["composition_pose"],"frames":len(rows),"speaker_safe":sp,"speaker_min_height":h,"listener_safe":li,"speaker_external_max":max(r["actor_qc"][p]["face_external"]["blocked"] for r in rows),"listener_external_max":max(r["actor_qc"][lid]["face_external"]["blocked"] for r in rows),"well_frames":well,"backdrop_pass":bg,"forbidden_objects":sorted({x for r in rows for x in r["composition"]["backdrop"]["forbidden_objects"]}),"square_objects":sorted({x for r in rows for x in r["composition"]["backdrop"]["square_objects"]}),"unknown_objects":sorted({x for r in rows for x in r["composition"]["backdrop"]["unknown_objects"]}),"wide_identifiable":not wide or well==len(rows),"max_near_black":dark,"still_sha256":{}}

def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","preflight","gate"]);p.add_argument("--config",required=True);p.add_argument("--task");p.add_argument("--map");p.add_argument("--out",default="preflight");p.add_argument("--inputs");p.add_argument("--iteration",type=int,default=1);a=p.parse_args();c=read(a.config)
    cl=motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    if a.mode=="plan":
        print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in units(c)]},separators=(",",":")));return
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    if a.mode=="preflight":
        t=json.loads(a.task);trials=[]
        if a.iteration in (3,4):
            prior=read(f"assets/saying_hi_review/round11_pilot/preflight/iteration{a.iteration-1}/composition_preflight.json")
            old=next(x for x in prior["selections"] if x["key"]==t["key"])
            if old["selected"]["speaker_safe"] and old["selected"]["listener_safe"] and old["selected"]["speaker_min_height"]>=.24:
                write(out/"selection.json",old);return
        for i in range(4):
            u=variant(t,i,a.iteration);d=out/f"trial-{i}";d.mkdir(exist_ok=True)
            with (d/"render.log").open("w") as f:
                proc=subprocess.run(["timeout","--kill-after=20s","12m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",a.config,"--task",json.dumps(u),"--map",a.map,"--output",str(d),"--preflight"],stdout=f,stderr=subprocess.STDOUT)
            if proc.returncode or not (d/"manifest.json").exists():
                trials.append({"trial":i,"error":"native preflight failed","returncode":proc.returncode});continue
            m=read(d/"manifest.json");q=assess(m,u)
            q["still_sha256"]={x.name:sha(x) for x in d.glob("frame_*.png")}
            assert len(q["still_sha256"])==3
            q["task"]=u;q["camera_fit"]=m["rows"][0]["composition"]["camera_fit"]
            trials.append(q)
            if q["speaker_safe"] and q["listener_safe"] and q["backdrop_pass"] and q["wide_identifiable"] and q["well_frames"]==q["frames"] and q["max_near_black"]<=2:break
        valid=[q for q in trials if "task" in q]
        def rank(q):return (not q["backdrop_pass"],not q["wide_identifiable"],q["speaker_min_height"]<.24,-(int(q["speaker_safe"])+int(q["listener_safe"])),q["max_near_black"]>2,-q["well_frames"],q["listener_external_max"],q["speaker_external_max"])
        best=min(valid,key=rank) if valid else None
        write(out/"selection.json",{"key":t["key"],"trials":trials,"selected":best});return
    sel=[read(x) for x in sorted(Path(a.inputs).glob("*/selection.json"))];chosen=[x["selected"] for x in sel if x["selected"] is not None]
    speaker=sum(x["speaker_safe"] for x in chosen);listener=sum(x["listener_safe"] for x in chosen);well=sum(x["well_frames"] for x in chosen)
    gate={"composition_count":len(chosen),"angles":cl,"speaker_pass":speaker,"listener_pass":listener,"well_frames":well,"total_frames":479,"all_backdrops_square":len(chosen)==11 and all(x["backdrop_pass"] for x in chosen),"all_wides_identifiable":len(chosen)==11 and all(x["wide_identifiable"] for x in chosen),"all_stills_darkness_pass":len(chosen)==11 and all(x["max_near_black"]<=2 for x in chosen),"all_mcu_scale":len(chosen)==11 and all(x["speaker_min_height"]>=.24 for x in chosen),"selections":sel}
    gate["pass"]=len(chosen)==11 and speaker>=9 and listener>=9 and well>479/2 and gate["all_backdrops_square"] and gate["all_wides_identifiable"] and gate["all_stills_darkness_pass"] and gate["all_mcu_scale"]
    write(out/"composition_preflight.json",gate)
    if not gate["pass"]:return
    by={q["key"]:q for q in chosen};matrix=[]
    for t in tasks(c):
        q=by[f'{t["shot"]}-{t["unit_start"]}'];st=copy.deepcopy(q["task"]["stage"]);st["behaviour"]["composition"]["locked_camera"]=q["camera_fit"]
        t={**t,"stage":st};matrix.append({"key":t["key"],"task":json.dumps(t,separators=(",",":"))})
    write(out/"matrix.json",{"include":matrix})
if __name__=="__main__":main()
