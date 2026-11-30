"""Round 12 iteration 23: new static search, same v22 acceptance implementation.

Only terminal, independently audited v22 evidence may seed this iteration.
No renderer/actor track changes. Never promote a rejected or inherited selection.
"""
import argparse,copy,hashlib,json,math,subprocess,sys,time
from pathlib import Path
import film_interaction_preflight_v22 as base

ROOT=Path("assets/saying_hi_review/round12_pilot/preflight")
RUN=46330749439

def load(t,iteration):
    root=ROOT/f"iteration{iteration}"/("composition-"+t["key"])
    return base.read(root/"selection.json"),root

def signature(u):
    s=u["stage"];p=s["behaviour"]["composition"]
    data={k:p.get(k) for k in ("marks","root_yaws","pair","interaction_axis","camera_axis","support","seat_staging","seat_foot_support","compact_seat","static_roll_deg","static_fit_options","exact_finalist_fit","swept_optics_fit","optical_seed_camera","fit_version","locked_camera")}
    if data["locked_camera"]:
        data["locked_camera"]={k:v for k,v in data["locked_camera"].items() if k in ("position","target","lens","shift_x","shift_y","roll_deg","azimuth_offset","readable_feasibility_max_lens_ratio")}
    data["declared_scene"]=s["declared_scene"]
    return json.dumps(data,sort_keys=True,separators=(",",":"))

def locked_check(u,t):
    b=u["stage"]["behaviour"];original=t["stage"]["behaviour"]
    assert b["actors"]==original["actors"]
    assert (u["start"],u["end"])==(t["start"],t["end"])
    for k in ("drift_px_per_frame","drift_sign","angle","principal"):
        assert b.get(k)==original.get(k),k
    for k in ("class","interaction_mode"):
        assert b["composition"][k]==original["composition"][k],k
    assert tuple(b["composition"].get("rim_center",[0.,0.,0.]))==tuple(original["composition"].get("rim_center",[0.,0.,0.])),"fixed well moved"

def optical_refit(seed,c,mode,wide_grid=False):
    u=copy.deepcopy(seed);p=u["stage"]["behaviour"]["composition"]
    p.pop("locked_camera",None)
    seed_camera=copy.deepcopy(c)
    if "lens" not in seed_camera:
        # The focal proof has a minimum-lens bound, not an actual rendered lens.
        seed_camera["lens"]=max(12.,min(220.,float(c.get("min_face_scale_lens",100.))))
    p.update(staging_version=24,exact_finalist_fit=True,swept_optics_fit=True,fit_version=7,
             complete_actor_mesh_qc=True,sequence_fit=True,optical_seed_camera=seed_camera)
    opts=p.setdefault("static_fit_options",{})
    off=float(c.get("offset_deg",c.get("azimuth_offset",0.)))
    pos=c.get("position");target=c.get("target")
    v=[float(pos[j])-float(target[j]) for j in range(3)] if pos and target else [0.,4.,1.]
    dist=float(c.get("distance",math.hypot(v[0],v[1])))
    elev=float(c.get("elevation",v[2]/max(.01,math.hypot(v[0],v[1]))))
    roll=float(c.get("roll_deg",0.))
    limit=19.5 if mode in ("profile","wide") else 32 if mode=="open_two" else 76
    def grid(v,ds,lo,hi):return sorted({round(max(lo,min(hi,v+d)),4) for d in ds})
    opts.update(orthogonal_axis=True,
        offsets=grid(off,(-6,-4,-2,-1,0,1,2,4,6),-limit,limit),
        distances=sorted(set(grid(dist,(-3.,-2.,-1.,-.5,0.,.5),2.,12.)+[6.,7.5,9.])),
        elevations=grid(elev,(-.15,-.08,-.04,0.,.04,.08,.15),-.18,.80),
        rolls=grid(roll,(-9,-5,-2,0,2,5,9),-32,32),
        head_center_y=[.38,.48,.58,.68,.78])
    if wide_grid and mode=="open_two":
        opts.update(offsets=sorted(set(opts["offsets"]+[-30,-24,-18,-12,0,12,18,24,30])),
                    rolls=sorted(set(opts["rolls"]+[-24,-12,0,12,24])))
    return u

def opening_angles(p):
    a=base.norm(tuple(p["interaction_axis"]));perp=base.norm(tuple(p["camera_axis"][:2]))
    def f(k,sign):
        th=math.radians(p["root_yaws"][k]);v=(math.sin(th),-math.cos(th))
        return math.degrees(math.atan2(sum(v[j]*perp[j] for j in range(2)),sum(sign*v[j]*a[j] for j in range(2))))
    h,l=p["pair"];return f(h,1),f(l,-1)

def boundary_variants(t,q):
    seed=q["rejected_task"];p=seed["stage"]["behaviour"]["composition"];mode=p["interaction_mode"]
    c=q["focal_precheck"]["best_readable_camera"];h,l=p["pair"]
    hd,ld=opening_angles(p)
    # Signed openings remain within the existing .94 body-facing constraint.
    side=p.get("static_fit_options",{}).get("camera_side",1)
    clamp=lambda x:max(-19.8,min(19.8,x))
    # Fit actual measured seeds first, then independent static yaw and support
    # level adjustments around the collision boundary rather than coupled sweeps.
    u=optical_refit(seed,c,mode,mode=="open_two")
    u["stage"]["behaviour"]["composition"]["v23_boundary"]={"source_trial":q["trial"],"source_ratio":q["focal_precheck"]["readable_ratio"],"variant":"camera-only"}
    yield u
    if mode.endswith("single"):return
    combos=[
      (0.,0.,0.,side*3.,side*3.),(0.,0.,0.,side*5.,side*5.),
      (0.,0.,0.,side*3.,0.),(0.,0.,0.,0.,side*3.),
      (-.015,0.,0.,side*3.,side*3.),(-.030,0.,0.,side*3.,side*3.),
      (-.025,.06,0.,side*3.,side*3.),(-.025,0.,-.06,side*3.,side*3.),
      (-.025,0.,.06,side*3.,side*3.),(-.025,-.06,0.,side*3.,side*3.),
      (0.,.10,0.,side*5.,side*3.),(0.,0.,-.10,side*3.,side*5.),
      (0.,0.,.10,side*5.,side*3.),(0.,-.10,0.,side*3.,side*5.),
      (.035,0.,0.,side*5.,side*5.),(.035,.10,0.,side*5.,side*5.),
      (-.01,0.,-.03,-side*2.,side*4.),(-.01,0.,.03,side*4.,-side*2.)]
    for ds,dh,dl,ah,al in combos:
        u=base.refine_stage(t,seed,ds,dh,dl,(clamp(hd+ah),clamp(ld+al)),[0,-6,6,-12,12,-18,18,-24,24,-30,30])
        if u is None:continue
        pp=u["stage"]["behaviour"]["composition"]
        if pp.get("support"):pp["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
        u=optical_refit(u,c,mode)
        pp=u["stage"]["behaviour"]["composition"]
        pp["v23_boundary"]={"source_trial":q["trial"],"source_ratio":q["focal_precheck"]["readable_ratio"],"variant":[ds,dh,dl,ah,al]}
        yield u

def candidates(t):
    latest,root=load(t,22);prior,pr=load(t,21);older,orr=load(t,20)
    selected=latest.get("selected");seen=set()
    failed={signature(q["rejected_task"]) for q in latest["trials"] if q.get("rejected_task")}
    def propose(u):
        locked_check(u,t);sig=signature(u)
        if sig in seen or sig in failed:return False
        seen.add(sig);return True
    if selected:
        assert selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"]);p["v23_preserved_seed"]={"source_iteration":22,"source_trial":selected["trial"]}
        if propose(u):yield u
        if selected["landmark_recognition_proxy_pass"]:return
    # Prioritize complete measured fresh geometry. Every refit goes through
    # new native renders and the exact unmodified v22 gate.
    rendered=[q for q in latest["trials"] if q.get("task") and q.get("physical_clearance_all_frames") and q.get("axis_pass") and q.get("camera_axis_pass") and q.get("camera_fit")]
    priority={"sh29-1934":{21:0},"sh24-1657":{11:0,12:1}}.get(t["key"],{})
    rendered.sort(key=lambda q:(priority.get(q["trial"],100),not q["landmark_recognition_proxy_pass"],not q["full_head_safe"],-q.get("readable_focal_feasibility_ratio",0.)))
    families=set();rendered_stages=set()
    for q in rendered:
        p=q["task"]["stage"]["behaviour"]["composition"];sig=json.dumps([p["marks"],p["root_yaws"],q["camera_fit"]["position"]],sort_keys=True)
        if sig in families:continue
        families.add(sig)
        u=optical_refit(q["task"],q["camera_fit"],q["mode"])
        u["stage"]["behaviour"]["composition"]["v23_rendered_seed"]={"source_iteration":22,"source_trial":q["trial"]}
        if propose(u):yield u
        # A well-positive native candidate just outside full-head safety
        # needs a new geometry search, not an unchanged focal recenter.
        # In particular v22 sh24 trials 11/12 share one near-feasible stage.
        stage_sig=json.dumps([p["marks"],p["root_yaws"],p.get("support")],sort_keys=True)
        if (not q["full_head_safe"] and q["landmark_recognition_proxy_pass"]
            and not q["mode"].endswith("single") and stage_sig not in rendered_stages
            and len(rendered_stages)<2):
            rendered_stages.add(stage_sig)
            hd,ld=opening_angles(p);side=p.get("static_fit_options",{}).get("camera_side",1)
            clamp=lambda x:max(-19.8,min(19.8,x))
            for ds,dh,dl,ah,al in ((-.005,0.,0.,0.,0.),(-.012,0.,0.,0.,0.),
                (-.02,0.,0.,side*.5,side*.5),(0.,0.,-.015,side*.5,0.),
                (0.,0.,.015,0.,side*.5),(-.01,.02,0.,side*.5,side*.5),
                (0.,0.,0.,side*1.,side*1.),(0.,0.,0.,-side*.5,-side*.5)):
                v=base.refine_stage(t,q["task"],ds,dh,dl,(clamp(hd+ah),clamp(ld+al)),[0,-6,6,-12,12,-18,18])
                if v is None:continue
                pp=v["stage"]["behaviour"]["composition"]
                if pp.get("support"):pp["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
                v=optical_refit(v,q["camera_fit"],q["mode"])
                v["stage"]["behaviour"]["composition"]["v23_native_boundary"]={"source_iteration":22,"source_trial":q["trial"],"variant":[ds,dh,dl,ah,al]}
                if propose(v):yield v
        if len(families)>=4:break
    frontier=[q for q in latest["trials"] if q.get("rejected_task") and (q.get("focal_precheck") or {}).get("best_readable_camera")]
    frontier.sort(key=lambda q:-q["focal_precheck"]["readable_ratio"])
    families=set()
    for q in frontier:
        p=q["rejected_task"]["stage"]["behaviour"]["composition"];sig=json.dumps([p["marks"],p["root_yaws"],p.get("support")],sort_keys=True)
        if sig in families:continue
        families.add(sig)
        for u in boundary_variants(t,q):
            if propose(u):yield u
        if len(families)>=2:break
    # Existing measured landmark and physical frontier remains available, but
    # no identical previously rejected v22 task may be retried as a shortcut.
    for u in base.v20_candidates(t,latest,prior,(root,pr)):
        if len(seen)>=100:break
        if propose(u):yield u
    for u in base.v22_unique_candidates(t,prior,older,(pr,orr)):
        if len(seen)>=112:break
        if propose(u):yield u

def main():
    # The aggregate gate implementation, including report and native matrix
    # generation, is literally the same imported code used by iteration 22.
    if "gate" in sys.argv[1:]:
        return base.main()
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","preflight"])
    p.add_argument("--config",required=True);p.add_argument("--task");p.add_argument("--map");p.add_argument("--out",default="preflight")
    a=p.parse_args();c=base.read(a.config)
    base.motion_lock(c,base.read("stories/saying_hi_round10_pilot.json"))
    old=base.units(base.read("stories/saying_hi_round11_pilot.json"));new=base.units(c)
    for x,y in zip(old,new):assert x["stage"]["behaviour"]["actors"]==y["stage"]["behaviour"]["actors"]
    if a.mode=="plan":
        proof=ROOT/"iteration22";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
        assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==22 and audit["all_archive_tree_exact_match"] and audit["numeric_gate_pass"]==report["pass"]
        for t in new:
            cs=list(candidates(t));assert cs,t["key"]
            q,_=load(t,22)
            if q.get("selected"):
                assert cs[0]["stage"]["behaviour"]["composition"]["v23_preserved_seed"]["source_trial"]==q["selected"]["trial"]
            if t["key"]=="sh29-1934" and not q.get("selected"):
                assert any(u["stage"]["behaviour"]["composition"].get("v23_rendered_seed",{}).get("source_trial")==21 for u in cs),"measured v22 shot29 trial21 seed missing"
                print("R12_V23_SH29_TRIAL21_SEED_VALIDATED",file=sys.stderr)
            if t["key"]=="sh24-1657" and not q.get("selected"):
                assert any(u["stage"]["behaviour"]["composition"].get("v23_rendered_seed",{}).get("source_trial") in (11,12) for u in cs),"measured v22 shot24 boundary missing"
                print("R12_V23_SH24_NATIVE_BOUNDARY_VALIDATED",file=sys.stderr)
            if t["key"]=="sh30-2060" and not q.get("selected"):
                assert any(u["stage"]["behaviour"]["composition"].get("v23_boundary",{}).get("source_trial")==18 for u in cs)
            print("R12_V23_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
        print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")));return
    t=json.loads(a.task);out=Path(a.out);out.mkdir(parents=True,exist_ok=True);trials=[]
    for i,u in enumerate(candidates(t)):
        pol=u["stage"]["behaviour"]["composition"];pol.update(trial=i,complete_actor_mesh_qc=True,fit_version=7);locked_check(u,t)
        d=out/f"trial-{i}";d.mkdir(exist_ok=True);start=time.monotonic()
        print("R12_V23_TRIAL_START",t["key"],i,flush=True)
        with (d/"render.log").open("w") as f:
            proc=subprocess.run(["timeout","--kill-after=20s","12m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",a.config,"--task",json.dumps(u),"--map",a.map,"--output",str(d),"--preflight"],stdout=f,stderr=subprocess.STDOUT)
        if proc.returncode or not (d/"manifest.json").exists():
            lines=(d/"render.log").read_text(errors="replace").splitlines()
            rejection=next((s.split("R12_PHYSICAL_REJECT ",1)[1] for s in lines if s.startswith("R12_PHYSICAL_REJECT ")),None)
            focal=next((s.split("R12_FOCAL_REJECT ",1)[1] for s in lines if s.startswith("R12_FOCAL_REJECT ")),None)
            q={"trial":i,"rejected_task":u,"error":"physical precheck failed" if rejection else "focal envelope infeasible" if focal else "native preflight failed","physical_precheck":json.loads(rejection) if rejection else None,"focal_precheck":json.loads(focal) if focal else None,"returncode":proc.returncode}
            trials.append(q);print("R12_V23_TRIAL_END",t["key"],i,q["error"],round(time.monotonic()-start,2),flush=True);continue
        m=base.read(d/"manifest.json");assert len(m["rows"])==t["end"]-t["start"] and len(m["rendered"])==3
        q=base.assess(m,u);q["still_sha256"]={x.name:base.sha(x) for x in d.glob("frame_*.png")};assert len(q["still_sha256"])==3
        q["task"]=m["task"];q["camera_fit"]=m["rows"][0]["composition"]["camera_fit"];trials.append(q)
        print("R12_V23_TRIAL_END",t["key"],i,"pass",q["pass"],"well",q["landmark_recognition_proxy_pass"],round(time.monotonic()-start,2),flush=True)
        if q["pass"] and q["landmark_recognition_proxy_pass"]:break
    passing=[x for x in trials if x.get("task") and x.get("pass") and x.get("physical_clearance_all_frames") and not x.get("reused_from") and x.get("trial")!=99]
    best=min(passing,key=lambda x:(not x["framing_pass"],not x["landmark_recognition_proxy_pass"],not x.get("full_head_safe",False),not x.get("self_clear",False),abs(x.get("camera_fit",{}).get("roll_deg") or 0)>15,abs(x.get("camera_fit",{}).get("roll_deg") or 0),sum(v["external_max"] for v in x["faces"].values()),-sum(s["screen"]["coverage"] for s in x["landmark_samples"]))) if passing else None
    base.write(out/"selection.json",{"key":t["key"],"render_source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"trials":trials,"selected":best})

if __name__=="__main__":main()
