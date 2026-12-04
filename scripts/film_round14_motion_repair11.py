"""Round 14 post-decode motion repair. Five short units only; no gate relaxation."""
import copy,hashlib,itertools,json,math,os,shutil,subprocess,sys
from pathlib import Path
import numpy as np
import film_round14_attempt9 as prior
from film_timeline import read,write,sha,check_video
from film_behaviour_round11 import pixel_metrics
from film_interaction_preflight_v19 import assess,gate
from film_composition_preflight import motion_lock
from film_direction_pilot import tasks

OLD=Path("assets/saying_hi_review/round14_pilot/attempt9")
ROOT=OLD.parent/"attempt11_motion"
MATRIX=OLD/"preflight/matrix.json"
KEYS=("sh24-1657","sh30-1978","sh30-2006","sh30-2033","sh30-2060")
# Linear physical camera trajectories; no holds, duplication or pixel warps.
# Include A10 paths in the matrix whitelist, even when reusing their chunks.
A10={
 "sh24-1657":[(.26,0,0),(.4,0,0),(.5,0,0),(.26,.12,1)],
 "sh30-1978":[(.26,0,0),(.4,0,0),(.5,0,0),(.26,.12,1)],
 "sh30-2006":[(.26,0,0),(.4,0,0),(.5,0,0),(.26,.12,1)],
 "sh30-2033":[(.03,.08,1),(.06,.12,1),(.10,.16,1),(.26,0,0),(.4,0,0),(.5,0,0)],
 "sh30-2060":[(.5,0,0),(.4,.08,1),(.5,.12,1),(.4,.16,0)]}
PARAMS={
 "sh24-1657":[(.26,0,0),(.4,0,0),(.26,.08,1),(.5,0,0)],
 "sh30-1978":[],
 "sh30-2006":[(.26,0,0),(.4,0,0),(.26,.08,1),(.5,0,0)],
 "sh30-2033":[(.06,0,0),(.08,0,0),(.10,0,0),(.12,0,0),(.14,0,0),(.17,0,0),(.08,0,0),(.12,0,0)],
 "sh30-2060":[(.5,0,0),(.4,.08,1),(.5,.12,1),(.5,0,0)]}
REUSE_ARTIFACTS={
 "r14-motion-a10-sh30-1978-0":(15828893910,"60263a36e1ca0a133e92b8487ea081783b2efdf2d4ab2bfc649a35cf1e9cc71a","sh30-1978",0),
 "r14-motion-a10-sh30-1978-3":(15828823533,"88afb7cfd46003fe3279913613875ca62a5111b89e8a6fc685b67cdecb4fca3a","sh30-1978",3),
 "r14-motion-a10-sh30-2033-3":(15830905837,"99121ced3d2144effa509ecd1477fb53b6cbe392e0190c33b986ba232dd3deb2","sh30-2033",3),
 "r14-motion-a10-sh30-2033-4":(15831045287,"67db08dc7d7dff42a7291479abd0ad8c4dcfab14be39bb75e97e629c01fa9575","sh30-2033",4)}
A10_REPORTS=OLD.parent/"attempt10_motion/candidate_reports"
OLD_SHA="0db6c26a723e086139a3d95c6ec318b7332550dee0bf1a14c872d1f4d1be0b87"
old_paths=prior.paths
def policy(v):
    a,b,c=v
    return dict(truck_nominal_px_per_frame=a,log_scale_rate_per_second=b,direction=1,focal_share=c)
def paths(n):
    return old_paths(n)+([policy(x) for k in KEYS for x in PARAMS[k]+A10[k]] if n<36 else [])
prior.paths=paths
prior.ROOT=ROOT;prior.pilot.ROOT=ROOT

def original():
    assert sha(OLD/"interview.mp4")==OLD_SHA
    q=read(OLD/"behaviour_qc.json");assert not q["numerical_pass"]
    assert q["rendered_frames"]==479 and q["duplicate_source_pixel_hashes"]==0
    assert {x["key"] for x in q["round14_per_shot"] if not x["middle_third_pass"]}==set(KEYS)
    ts=[json.loads(e["task"]) for e in read(MATRIX)["include"]]
    assert len(ts)==26
    return q,ts
def key(t):return prior.pilot.unitkey(t)
def plan():
    subprocess.run(["sha256sum","-c",str(OLD/"SHA256SUMS")],check=True,stdout=subprocess.DEVNULL)
    q,ts=original();c=prior.pilot.config()
    jobs=[dict(key=k,variant=i) for k in KEYS for i in range(len(PARAMS[k]))]
    assert len(jobs)==20
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        for k,v in (("jobs",json.dumps({"include":jobs},separators=(",",":"))),("map_url",c["map"]["url"]),("map_blob",c["map"]["git_blob"])):
            f.write(k+"="+v+"\n")
def candidate(k,i,out):
    q,ts=original();c=prior.pilot.config();out.mkdir(parents=True,exist_ok=True)
    base=[t for t in ts if key(t)==k];assert base
    u=copy.deepcopy(base[0]);u.update(key=k,start=u["unit_start"],end=u["unit_end"])
    b=u["stage"]["behaviour"];p=b["composition"];seed=p.pop("locked_camera")
    pol=policy(PARAMS[k][i]);b["camera_path"]=pol
    if k=="sh30-2033" and i>=3:
        # Alternate all-frame and rendered-landmark accepted A9 viewpoint.
        seed=read(OLD/"candidate_evidence/sh30-2033-local/selection.json")["camera_fit"]
    p["round13_camera_seed"]=seed
    opts=dict(round14_camera_only=True,seed_yaw_offsets=[0,-12,12],seed_distance_factors=[1,.8,1.3],seed_height_factors=[0,.5,1],distances=[2,3.5,6,10,15],elevations=[-.2,0,.2,.4,.65,.9,1.2],motion_candidates=[pol],require_landmark=k in ("sh24-1657","sh30-2006","sh30-2033"),round14_shift_caps=[1.25,1.25],round14_native_landmark_refine=True)
    if k=="sh30-2033" and i<6:
        # Test whether a different certified landmark view and slower linear
        # truck can satisfy the joint drift and near-still requirement.
        opts.update(round14_direct_landmark_replay=[seed],round14_motion_replay=True)
    else:
        # A10 fixed-view proposals exhausted; vary physical viewpoint and aim,
        # preserving roles, roll bound, path direction and every native gate.
        opts.update(round14_targeted_retry="local" if i%2==0 else "broad",round14_frontier_repair=True,round14_shift_aware=True,round14_native_frontier=True,round14_exact_frontier=True,round14_landmark_projection=opts["require_landmark"])
        opts["native_frontier_seeds"]=[[seed["position"],seed["target"],seed["roll_deg"]]]
    p["round13_search"]=opts
    p["sequence_fit"]=True
    d=out/"preflight";d.mkdir();os.environ["R13_CAMERA_DIAGNOSTICS"]=str(d/"native_finalists.jsonl")
    with (d/"render.log").open("w") as log:
        subprocess.run(["timeout","--kill-after=20s","35m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",str(prior.CONFIG),"--task",json.dumps(u),"--map","/tmp/film-map.gltf","--output",str(d),"--preflight"],stdout=log,stderr=subprocess.STDOUT,check=True)
    m=read(d/"manifest.json");a=assess(m,m["task"])
    assert a["pass"] and a["physical_clearance_all_frames"]
    assert not p["round13_search"]["require_landmark"] or a["landmark_recognition_proxy_pass"]
    write(d/"selection.json",a)
    chosen=[prior.pilot.selected_task(t,m) for t in base]
    chunks=out/"chunks";chunks.mkdir()
    for t in chosen:
        prior.pilot.chunk(c,t,str(prior.CONFIG),chunks/t["key"],"/tmp/film-map.gltf")
    rows=[];rendered=[]
    for t in chosen:
        m=read(chunks/t["key"]/"manifest.json");rows+=m["rows"];rendered+=m["rendered"]
    native=assess({"rows":rows,"rendered":rendered},chosen[0])
    assert native["pass"] and native["physical_clearance_all_frames"]
    assert not p["round13_search"]["require_landmark"] or native["landmark_recognition_proxy_pass"]
    concat=out/"concat.txt";concat.write_text("".join("file '"+str((chunks/t["key"]/"clip.mp4").resolve())+"'\n" for t in chosen))
    clip=out/"calibration.mp4"
    subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-an","-c:v","libx264","-crf","18","-pix_fmt","yuv420p",str(clip)],check=True)
    n=u["end"]-u["start"];check_video(clip,n)
    # pixel_metrics expects at least two segments for cut selection; its
    # aggregate cut statistic is irrelevant in isolated unit calibration.
    seg=[{"start":u["start"],"end":u["end"]}]
    met=pixel_metrics(clip,seg,u["start"],n,return_pair_samples=True)
    pair=seg[0]["decoded_pair_samples"];mid=float(np.median(np.array_split(pair["shift"],3)[1]))
    write(out/"candidate.json",dict(key=k,variant=i,policy=pol,tasks=chosen,native=native,metrics=met,pairs=pair,middle=mid,pass_middle=mid>=.1))
    print("MOTION_CANDIDATE",k,i,mid,met["near_still_fraction"],flush=True)

def select(inputs):
    q,ts=original();ROOT.mkdir(parents=True,exist_ok=True)
    audit=ROOT/"candidate_reports";audit.mkdir(exist_ok=True)
    by={k:[] for k in KEYS}
    for name,(artifact,digest,k,v) in REUSE_ARTIFACTS.items():
        d=inputs/name
        expected=A10_REPORTS/("r14-motion-"+k+"-"+str(v))/"candidate.json"
        assert sha(d/"candidate.json")==sha(expected),(name,"reused candidate report hash")
    for d in sorted(inputs.iterdir()):
        if not d.is_dir():continue
        dest=audit/d.name;dest.mkdir(exist_ok=True)
        for f in (d/"candidate.json",d/"preflight/selection.json",d/"preflight/render.log",d/"preflight/native_finalists.jsonl"):
            if f.is_file():shutil.copy2(f,dest/f.name)
        if (d/"candidate.json").is_file():
            v=read(d/"candidate.json");v["directory"]=str(d);v["source_attempt"]=10 if d.name.startswith("r14-motion-a10-") else 11;by[v["key"]].append(v)
    feasible={k:[v for v in by[k] if v["pass_middle"] and v["native"]["pass"]] for k in KEYS}
    base_pairs=[s["decoded_pair_samples"] for s in q["shots"] if s["shot"]+"-"+str(s["start"]) not in KEYS]
    base_d=[x for p in base_pairs for x in p["diff"]];base_s=[x for p in base_pairs for x in p["shift"]]
    best=None;closest=None
    for combo in itertools.product(*(feasible[k] for k in KEYS)):
        d=np.array(base_d+[x for v in combo for x in v["pairs"]["diff"]]);s=np.array(base_s+[x for v in combo for x in v["pairs"]["shift"]])
        assert len(d)==len(s)==468
        near=float(np.mean(d<.5));diff=float(d.mean());drift=float(np.median(s));large=float(np.mean(s>1))
        score=(max(0,.02-near)+max(0,near-.15),abs(diff-3.5),abs(drift-.2))
        stats=dict(mean_frame_difference=diff,median_drift=drift,near_still_fraction=near,large_shift_fraction=large)
        if closest is None or score<closest[0]:closest=(score,combo,stats)
        if 3<=diff<=6 and .1<=drift<=.5 and .02<=near<=.15 and large<=.23:
            if best is None or score<best[0]:best=(score,combo,stats)
    summary=dict(candidate_counts={k:len(by[k]) for k in KEYS},middle_pass_counts={k:len(feasible[k]) for k in KEYS},near_still_pairs_by_candidate={k:[{"attempt":v["source_attempt"],"variant":v["variant"],"middle":v["middle"],"near_pairs":sum(x<.5 for x in v["pairs"]["diff"])} for v in by[k]] for k in KEYS},predicted_pass=best is not None,closest_prediction=closest[2] if closest else None)
    write(ROOT/"motion_candidate_summary.json",summary)
    if best is None:
        print("NO_COMBINATION_PASSES",json.dumps(summary),flush=True);return False
    _,combo,stats=best;write(ROOT/"selected_motion.json",{"selection":[{"key":v["key"],"variant":v["variant"],"source_attempt":v["source_attempt"],"middle":v["middle"]} for v in combo],"isolated_clip_prediction":stats})
    replacements={t["key"]:(t,Path(v["directory"])/"chunks"/t["key"]) for v in combo for t in v["tasks"]}
    matrix={"include":[]};chunks=Path("/tmp/r14-motion-chunks");chunks.mkdir(exist_ok=True)
    for t in ts:
        k=t["key"];u,d=replacements.get(k,(t,OLD/"chunks"/k))
        shutil.copytree(d,chunks/k)
        matrix["include"].append({"key":k,"task":json.dumps(u,separators=(",",":"))})
    pre=ROOT/"preflight";pre.mkdir(exist_ok=True)
    write(pre/"matrix.json",matrix);prior.locked(pre/"matrix.json")
    prior.assemble(chunks,pre/"matrix.json")
    r=read(ROOT/"behaviour_qc.json");r["attempt"]=11;write(ROOT/"behaviour_qc.json",r);prior.manifest()
    print("ROUND14_MOTION_FINAL",json.dumps(r["calibration_gates"]),flush=True)
    return True

if __name__=="__main__":
    cmd=sys.argv[1]
    if cmd=="plan":plan()
    elif cmd=="candidate":candidate(sys.argv[2],int(sys.argv[3]),Path(sys.argv[4]))
    elif cmd=="select":
        success=select(Path(sys.argv[2]))
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("assembled="+str(success).lower()+"\n")
    elif cmd=="config":prior.pilot.config()
    elif cmd=="manifest":prior.manifest()
