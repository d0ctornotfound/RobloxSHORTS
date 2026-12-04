"""Round 14: isolated camera-only pilot, original Round 12 gates and decoded QC."""
import argparse,copy,gzip,json,math,os,shutil,subprocess
from pathlib import Path
import film_round13_pilot as pilot
from film_timeline import read,write,sha
from film_behaviour_round11 import pixel_metrics

ORIGINAL=Path("assets/saying_hi_review/round13_pilot")
ROOT=Path("assets/saying_hi_review/round14_pilot/attempt2")
CONFIG=Path("/tmp/round14-config.json")
old_baseline=pilot.baseline
pilot.ROOT=ROOT
pilot.CONFIG=CONFIG

def baseline():
    p,base=old_baseline()
    pin=read("stories/saying_hi_round13_attempt2.json")
    for name,key in (("preflight/matrix.json","baseline_matrix_sha256"),("interview.mp4","baseline_mp4_sha256"),("behaviour_qc.json","baseline_qc_sha256"),("SHA256SUMS","baseline_manifest_sha256"),("frame_sheet.png","baseline_sheet_sha256")):
        assert sha(ORIGINAL/name)==pin[key],name
    ts=[json.loads(x["task"]) for x in read(ORIGINAL/"preflight/matrix.json")["include"]]
    assert len(ts)==len(base)==26
    assert [i for t in ts for i in range(t["start"],t["end"])]==list(range(1609,2088))
    for t,b in zip(ts,base):
        assert t["key"]==b["key"]
        assert t["stage"]["behaviour"]["actors"]==b["stage"]["behaviour"]["actors"]
        assert t["stage"].get("actions")==b["stage"].get("actions")
    return p,ts

pilot.baseline=baseline

def paths(n):
    # 13% over the actual first-to-last sample interval. At 1.2 seconds this is
    # approximately .105/s; a fixed .105/s overshoots on longer compositions.
    rate=math.log(1.13)/((n-1)/30) if n>=36 else 0.
    return [dict(log_scale_rate_per_second=rate,truck_nominal_px_per_frame=v,direction=1,focal_share=mix) for v in (.40,.26,.14) for mix in ((0.,1.) if rate else (0.,))]

def preflight(key,out):
    pilot.config();p,ts=baseline()
    t=copy.deepcopy(pilot.units(ts)[key])
    t.update(key=key,start=t["unit_start"],end=t["unit_end"])
    b=t["stage"]["behaviour"];s=b["composition"];seed=s.pop("locked_camera")
    s["round13_camera_seed"]=seed
    opts=copy.deepcopy(p["search"])
    opts.update(round14_camera_only=True,seed_yaw_offsets=[0,-6,6,-15,15,-25,25],
                seed_distance_factors=[1,.8,1.25,1.6],
                seed_height_factors=[0,.35,.65,1],
                distances=[2.5,4,6,8,11,14],
                elevations=[0,.10,-.10,.20,.35,.50,.65,.80,1.0],
                motion_candidates=paths(t["end"]-t["start"]),prefer_push=True,
                require_landmark=s["interaction_mode"]=="wide")
    s["round13_search"]=opts;s["sequence_fit"]=True;s["static_roll_deg"]=0.
    out.mkdir(parents=True,exist_ok=True);write(out/"input_task.json",t)
    os.environ["R13_CAMERA_DIAGNOSTICS"]=str(out/"native_finalists.jsonl")
    with (out/"render.log").open("w") as log:
        subprocess.run(["timeout","--kill-after=20s","42m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",str(CONFIG),"--task",json.dumps(t),"--map","/tmp/film-map.gltf","--output",str(out),"--preflight"],stdout=log,stderr=subprocess.STDOUT,check=False)
    if not (out/"manifest.json").is_file():
        print((out/"render.log").read_text(errors="replace")[-12000:],flush=True)
        raise RuntimeError("preflight did not produce native manifest; see archived render log")
    m=read(out/"manifest.json")
    assert m["preflight_only"] and m["engine"]=="EEVEE" and m["denoising"] is False and m["render_sampling_hz"]==30
    assert [r["frame"] for r in m["rows"]]==list(range(t["start"],t["end"]))
    assert [r["frame"] for r in m["rendered"]]==[t["start"],(t["start"]+t["end"])//2,t["end"]-1]
    q=pilot.assess(m,m["task"])
    q["camera_fit"]=m["rows"][0]["composition"]["camera_fit"]
    q["camera_path"]=m["task"]["stage"]["behaviour"]["camera_path"]
    q["still_sha256"]={f.name:sha(f) for f in sorted(out.glob("frame_*.png"))}
    assert len(q["still_sha256"])==3
    fit=q["camera_fit"];assert abs(fit["roll_deg"])<=3 and q["camera_path"] in paths(t["end"]-t["start"])
    assert not fit["sequence_fit_proof"]["bad"]
    write(out/"selection.json",q)

def manifest():
    (ROOT/"SHA256SUMS").write_text("".join(sha(f)+"  "+str(f)+"\n" for f in sorted(ROOT.rglob("*")) if f.is_file() and f!=ROOT/"SHA256SUMS"))

def gate_run(inputs):
    # Existing gate expects its original artifact prefix; adapt locally only.
    for d in sorted(inputs.glob("r14-preflight-*")):
        d.rename(inputs/("r13-preflight-"+d.name.split("r14-preflight-",1)[1]))
    pilot.gate_run(inputs)
    # Preserve failed as well as passing selections, diagnostics, stills and
    # complete native manifests. Compress JSON, never rewrite prior evidence.
    dest=ROOT/"preflight"/"evidence";dest.mkdir(parents=True,exist_ok=True)
    for d in sorted(inputs.glob("r13-preflight-*")):
        o=dest/d.name.replace("r13-","r14-",1);o.mkdir(exist_ok=True)
        for f in d.iterdir():
            if not f.is_file():continue
            if f.name in ("manifest.json","native_finalists.jsonl","render.log"):
                with f.open("rb") as src,gzip.GzipFile(filename=str(o/(f.name+".gz")),mode="wb",mtime=0) as dst:shutil.copyfileobj(src,dst)
            elif f.suffix in (".json",".png"):shutil.copy2(f,o/f.name)
    report=read(ROOT/"preflight/composition_preflight.json")
    if report["pass"]:
        locked(ROOT/"preflight/matrix.json")
    manifest()

def locked(matrix):
    _,ts=baseline();entries=read(matrix)["include"];assert len(entries)==len(ts)==26
    for t,e in zip(ts,entries):
        u=json.loads(e["task"]);assert e["key"]==t["key"]==u["key"]
        v=copy.deepcopy(u);b=v["stage"]["behaviour"];s=b["composition"];old=t["stage"]["behaviour"]
        assert b["camera_path"] in paths(t["unit_end"]-t["unit_start"])
        assert abs(s["static_roll_deg"])<=3 and not s["locked_camera"]["sequence_fit_proof"]["bad"]
        b["camera_path"]=old["camera_path"]
        for k in ("locked_camera","static_roll_deg"):
            if k in old["composition"]:s[k]=old["composition"][k]
            else:s.pop(k,None)
        assert v==t,("noncamera mutation",t["key"])

def smoke(matrix,out):
    locked(matrix);pilot.smoke(matrix,out)
    q=read(out/"smoke_qc.json");q["matrix_sha256"]=sha(matrix);write(out/"smoke_qc.json",q)

def native(key,matrix,out):
    locked(matrix);pilot.native(key,matrix,out)

def assemble(inputs,matrix):
    import numpy as np
    locked(matrix);pilot.assemble(inputs,matrix)
    q=read(ROOT/"behaviour_qc.json")
    q["round"]=14;q["attempt"]=2;q["baseline_matrix_sha256"]=sha(ORIGINAL/"preflight/matrix.json")
    q["visual_review_required"]=True;q["owner_approval"]=False
    q["full_film_render_authorized"]=False
    q["decoded_motion"]=pixel_metrics(ROOT/"interview.mp4",q["shots"],1609,479,return_pair_samples=True)
    groups={}
    for e in read(matrix)["include"]:
        t=json.loads(e["task"]);k=pilot.unitkey(t);m=read(inputs/t["key"]/"manifest.json")
        g=groups.setdefault(k,{"task":t,"rows":[]});g["rows"].extend(m["rows"])
    assert len(groups)==len(q["shots"])==11
    per=[]
    for seg in q["shots"]:
        k=f'{seg["shot"]}-{seg["start"]}';g=groups[k];t=g["task"];rows=g["rows"]
        b=t["stage"]["behaviour"];p=b["composition"];fit=p["locked_camera"];path=b["camera_path"]
        n=len(rows);assert n==seg["end"]-seg["start"]
        pair=seg["decoded_pair_samples"];d=np.asarray(pair["diff"]);sh=np.asarray(pair["shift"])
        thirds=np.array_split(np.arange(n-1),3)
        thirds_q=[{"pairs":len(ix),"frame_diff":float(d[ix].mean()),"drift_median_px":float(np.median(sh[ix]))} for ix in thirds]
        h,l=p["pair"];mode=p["interaction_mode"];required=[l if mode=="listener_single" else h] if mode.endswith("single") else [h,l]
        scales=np.array([[r["interaction"]["head_bounds"][a]["bounds"][3]-r["interaction"]["head_bounds"][a]["bounds"][2] for a in required] for r in rows])
        log_scale=np.log(np.median(scales,axis=1));seconds=np.arange(n)/30
        slope,intercept=np.polyfit(seconds,log_scale,1);pred=slope*seconds+intercept
        denom=float(np.sum((log_scale-log_scale.mean())**2))
        changes={a:100*float(np.median(scales[-3:,i])/np.median(scales[:3,i])-1) for i,a in enumerate(required)}
        pos=np.array(fit["position"]);aim=np.array(fit["target"])
        pitch=math.degrees(math.atan2(float(pos[2]-aim[2]),float(np.linalg.norm(pos[:2]-aim[:2]))))
        x={"key":k,"frames":n,"duration_seconds":n/30,"mean_frame_difference":float(d.mean()),
           "drift_median_px":float(np.median(sh)),"thirds":dict(zip(("first","middle","last"),thirds_q)),
           "middle_third_pass":thirds_q[1]["drift_median_px"]>=.1,
           "native_dolly_log_rate_per_second":path["log_scale_rate_per_second"]*(1-path.get("focal_share",0.)),
           "native_focal_log_rate_per_second":path["log_scale_rate_per_second"]*path.get("focal_share",0.),
           "native_focus_plane_scale_progression_pct":100*math.expm1(path["log_scale_rate_per_second"]*(n-1)/30),
           "observed_head_scale_progression_pct_by_actor":changes,
           "observed_head_scale_log_rate":float(slope),"observed_head_scale_log_linear_r2":1-float(np.sum((log_scale-pred)**2))/denom if denom>1e-12 else None,
           "head_height_median_pct":100*float(np.median(scales)),"head_height_median_pct_by_actor":{a:100*float(np.median(scales[:,i])) for i,a in enumerate(required)},
           "roll_deg":fit["roll_deg"],"optical_pitch_deg":pitch,"truck_screen_direction":path["direction"],
           "motion_policy":path,"push_in_required":n>=36}
        per.append(x)
    assert sum(x["frames"] for x in per)==479
    q["round14_per_shot"]=per
    q["round14_direction_reversals"]=sum(a["truck_screen_direction"]!=b["truck_screen_direction"] for a,b in zip(per,per[1:]))
    q["round14_measurement_notes"]={"thirds":"Split within-shot adjacent frame pairs into three consecutive groups; exact original decoded phase correlation, 180x320.","scale":"Actual evaluated projected head bounds, median first/last three frames per actor; pose motion can affect scale. Native focus-plane scale is a separate camera-law quantity.","direction":"Authored camera-right truck in each local screen coordinate; no authored reversals. Decoded phase correlation is magnitude only.","head_size":"20–23% is typical, not a new hard composition gate; original single/paired minimum face sizes remain.","rate":"13% end-to-end takes precedence over fixed .105/s on longer shots."}
    q["calibration_gates"].update(round14_middle_thirds=all(x["middle_third_pass"] for x in per),
         round14_roll=all(abs(x["roll_deg"])<=3 for x in per),
         round14_native_push=all(not x["push_in_required"] or abs(x["native_focus_plane_scale_progression_pct"]-13)<1e-8 for x in per),
         round14_direction=q["round14_direction_reversals"]==0)
    q["numerical_pass"]=all(q["calibration_gates"].values())
    write(ROOT/"behaviour_qc.json",q)
    manifest()

def main():
    a=argparse.ArgumentParser();a.add_argument("command",choices=["plan","preflight","gate","smoke","native","assemble","config","manifest"]);a.add_argument("--key");a.add_argument("--output",type=Path);a.add_argument("--inputs",type=Path);a.add_argument("--matrix",type=Path);v=a.parse_args()
    if v.command=="plan":pilot.plan()
    elif v.command=="preflight":preflight(v.key,v.output)
    elif v.command=="gate":gate_run(v.inputs)
    elif v.command=="smoke":smoke(v.matrix,v.output)
    elif v.command=="native":native(v.key,v.matrix,v.output)
    elif v.command=="assemble":assemble(v.inputs,v.matrix)
    elif v.command=="config":pilot.config()
    else:manifest()
if __name__=="__main__":main()
