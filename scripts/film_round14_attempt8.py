"""Round 14: isolated camera-only pilot, original Round 12 gates and decoded QC."""
import argparse,copy,gzip,json,math,os,shutil,subprocess
from pathlib import Path
import film_round13_pilot as pilot
from film_timeline import read,write,sha
from film_behaviour_round11 import pixel_metrics

ORIGINAL=Path("assets/saying_hi_review/round13_pilot")
ROOT=Path("assets/saying_hi_review/round14_pilot/attempt8")
CONFIG=Path("/tmp/round14-config.json")
PREVIOUS=Path("assets/saying_hi_review/round14_pilot/attempt3")
REUSED=("sh23-1609","sh25-1677","sh27-1807","sh28-1883","sh30-1978","sh30-2006","sh30-2033","sh30-2060")
REPAIR=()
ARTIFACT3_KEY="sh29-1934"
ARTIFACT3_SELECTION_SHA="4cffabb79cbf7f1bd0a856ed2879d7ac6babc2a0309f0ea025f0969a1c658122"
ARTIFACT3_MANIFEST_SHA="ab808e1063ebb28e9a3c11044a7584a3a562cfea82973c1f66096b3e99f347f8"
ARTIFACT2_KEY="sh26-1745"
ARTIFACT2_SELECTION_SHA="d65c347a3fb30d2d3cdf5ecf70e820e23f6bc1832ef70e6030986decb52a2a19"
ARTIFACT2_MANIFEST_SHA="17a15c5c318c6179aad6f746ea8125bd8886edd1023af4881a3e89eb780c7d6d"
ARTIFACT_KEY="sh24-1657"
ARTIFACT_SELECTION_SHA="715aef7713df3ff98e634b0fd9cc58010ebfceb8ce90ae2de2266627d8eeaef9"
ARTIFACT_MANIFEST_SHA="4efa05df5e62c14f1383edaf73c6f7d8cf266fda632cd023c5a14ec0e7f77cb2"
LANDMARK=("sh27-1807","sh30-2033","sh30-1978")
# Measured near-native or optical frontier cameras from Attempt 4 artifacts.
SEEDS={"sh29-1934":[[[0.534745,-8.0662995825971,6.154625],[0.496151,-2.785342,4.778503751837867],-1.65],[[0.414745,-8.070625507758074,6.154625],[0.496151,-2.785342,4.794861248074805],-0.3],[[1.2102970621698108,-17.42710252216313,12.004625231027603],[0.49615078046917915,-2.785342276096344,4.845815292638317],-3]],"sh25-1677":[[[0.970590306626522,-12.768601477470707,6.224888458848],[-0.34362163161858916,-2.869904935359955,2.2248884588479996],3]],"sh27-1807":[[[0.093529757,-6.8469516740000005,4.996576478],[0.689268287,-2.833242148,1.967255495],0]],"sh30-1978":[[[5.216970826350574,-11.713409017486324,6.004511177539825],[0.9295920245349407,-2.9337615966796875,2.0045111775398254],3],[[3.028757415200249,-7.034376105469599,4.166980955175232],[0.9295920245349407,-2.9337615966796875,1.4859863534768967],0]],"sh30-2033":[[[4.813594229,0.116354061,1.094303894],[-1.362553656,-1.790441751,1.19559358],0]],"sh30-2060":[[[-0.4809006164851961,-0.8310841952636014,4.13971432409132],[1.0623084716498852,-2.612086921930313,4.193875527381897],0]]}
DIRECT_REPLAY={"sh27-1807":[{"aesthetic":1.3585328630543438,"analytic_focal_ratio":1.0205600762077016,"azimuth_offset":-70,"lens":142.97791762381723,"path":{"direction":1,"focal_share":1,"log_scale_rate_per_second":0.04888705308969964,"truck_nominal_px_per_frame":0.1},"position":[0.093529757,-7.1314910243975165,4.996576478],"roll_deg":0,"shift_x":-0.25866159103476793,"shift_y":0.4125842347109006,"target":[0.7742739260143825,-2.833242148,1.7872554950000001]},{"aesthetic":1.3712622185024461,"analytic_focal_ratio":1.0288199838266054,"azimuth_offset":-70,"lens":143.09899490120563,"path":{"direction":1,"focal_share":0,"log_scale_rate_per_second":0.04888705308969964,"truck_nominal_px_per_frame":0.1},"position":[-0.00254681057969762,-7.072429679887842,4.996576478481292],"roll_deg":0,"shift_x":-0.20064719293317945,"shift_y":0.1676190539737383,"target":[0.6892682872712612,-2.8332421481609344,2.1472554951906204]}],"sh30-2033":[{"aesthetic":0.5979242480876469,"analytic_focal_ratio":1.2576813802283882,"azimuth_offset":-31,"lens":182.49580973847452,"path":{"direction":1,"focal_share":0,"log_scale_rate_per_second":0,"truck_nominal_px_per_frame":0.4},"position":[4.6935942289999995,0.34410726554545723,1.2205318170809756],"roll_deg":0,"shift_x":0.21084759314429105,"shift_y":0.28559506765020193,"target":[-1.362553656,-1.790441751,1.01559358]},{"aesthetic":0.5630285963948927,"analytic_focal_ratio":1.2625068764800422,"azimuth_offset":-31,"lens":169.9172261765545,"path":{"direction":1,"focal_share":0,"log_scale_rate_per_second":0,"truck_nominal_px_per_frame":0.4},"position":[4.343918572096139,0.116354061,1.2283112686397901],"roll_deg":0,"shift_x":0.21016140764012017,"shift_y":0.2916076241157594,"target":[-1.362553656,-1.790441751,1.01559358]}]}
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
    rates=[rate,math.log(1.12)*30/(n-1)] if n>=36 else [0.]
    return [dict(log_scale_rate_per_second=r,truck_nominal_px_per_frame=v,direction=1,focal_share=mix) for r in rates for v in (.40,.26,.14,.10) for mix in ((0.,.5,1.) if r else (0.,))]

def plan():
    _,ts=baseline();c=pilot.config()
    from film_composition_preflight import motion_lock
    motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    assert set(pilot.units(ts))==set(REUSED)|{ARTIFACT_KEY,ARTIFACT2_KEY,ARTIFACT3_KEY}
    assert not read(PREVIOUS/"preflight/composition_preflight.json")["pass"]
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        for name,value in (("units",{"include":[{"key":k,"variant":v} for k in REPAIR for v in ("local","broad")]+[{"key":k,"variant":"broad"} for k in LANDMARK]}),("chunks",{"include":[{"key":t["key"]} for t in ts]}),("map_url",c["map"]["url"]),("map_blob",c["map"]["git_blob"])):
            f.write(name+"="+(value if isinstance(value,str) else json.dumps(value,separators=(",",":")))+"\n")

def preflight(key,out,variant):
    assert key in REPAIR+LANDMARK and variant in ("local","broad")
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
                require_landmark=s["interaction_mode"]=="wide" or key in LANDMARK)
    opts["round14_targeted_retry"]=variant
    opts["round14_frontier_repair"]=True
    opts["round14_native_frontier"]=True
    opts["round14_shift_aware"]=True
    opts["round14_native_landmark_refine"]=True
    # Wider proposal-only shift range for the last optical bottleneck;
    # exact all-frame framing and visibility acceptance remain unchanged.
    opts["round14_shift_caps"]=[1.25,1.25] if key=="sh29-1934" else [.45,.65]
    opts["round14_exact_frontier"]=key=="sh29-1934"
    opts["round14_landmark_projection"]=key in LANDMARK or key in REPAIR
    opts["native_frontier_seeds"]=SEEDS.get(key,[])
    # Bound search per runner: local concentrates on the R13 pose; broad
    # explores new sightlines and independently offset aims.
    opts["motion_candidates"]=[x for x in paths(t["end"]-t["start"]) if x["truck_nominal_px_per_frame"] in ((.14,.26) if variant=="local" else (.10,.40)) and x["focal_share"] in ((.5,1.) if variant=="local" else (0.,1.))]
    if variant=="broad":
        opts.update(seed_yaw_offsets=[0,-12,12],seed_distance_factors=[1,.8,1.3],seed_height_factors=[0,.5,1],distances=[2,3.5,6,10,15],elevations=[-.2,0,.2,.4,.65,.9,1.2])
    if key in DIRECT_REPLAY:
        opts["round14_direct_landmark_replay"]=DIRECT_REPLAY[key]
        opts["motion_candidates"]=paths(t["end"]-t["start"])
        opts["round14_shift_caps"]=[1.25,1.25]
    s["round13_search"]=opts;s["sequence_fit"]=True;s["static_roll_deg"]=0.
    out.mkdir(parents=True,exist_ok=True);write(out/"input_task.json",t)
    os.environ["R13_CAMERA_DIAGNOSTICS"]=str(out/"native_finalists.jsonl")
    print("R14_PROGRESS search started",key,variant,flush=True)
    with (out/"render.log").open("w") as log:
        proc=subprocess.Popen(["timeout","--kill-after=20s","42m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",str(CONFIG),"--task",json.dumps(t),"--map","/tmp/film-map.gltf","--output",str(out),"--preflight"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
        for line in proc.stdout:
            log.write(line);log.flush()
            if any(tag in line for tag in ("R14_PROGRESS","R13_OPTICAL_SEARCH","R13_NATIVE_FINALIST","Traceback","RuntimeError","Error:")):print(line.rstrip(),flush=True)
        status=proc.wait()
    write(out/"exit_status.json",{"exit_code":status,"timeout":status in (124,137)})
    print("R14_PROGRESS search exit",status,flush=True)
    if status!=0 or not (out/"manifest.json").is_file():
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
    # Reconstruct the eight already-passing native manifests from the pinned
    # Attempt 3 commit. Reassess them with exactly the same original gate.
    subprocess.run(["sha256sum","-c",str(PREVIOUS/"SHA256SUMS")],check=True)
    provenance={};archive_root=ROOT/"candidate_evidence";archive_root.mkdir(parents=True,exist_ok=True)
    for key in REUSED:
        old=PREVIOUS/"preflight/evidence"/("r14-preflight-"+key)
        d=inputs/("r13-preflight-"+key);d.mkdir(parents=True,exist_ok=True)
        for f in old.iterdir():
            if f.name.endswith(".gz"):
                with gzip.open(f,"rb") as src,(d/f.name[:-3]).open("wb") as dst:shutil.copyfileobj(src,dst)
            else:shutil.copy2(f,d/f.name)
        assert read(d/"selection.json")["pass"];provenance[key]={"reused_attempt3":True,"selection_sha256":sha(d/"selection.json")}
    # Recover the successful Attempt 5 artifact directly; bind its exact bytes
    # even if the prior run has not finished publishing its evidence.
    d=inputs/("r14-attempt5-"+ARTIFACT_KEY);q=read(d/"selection.json");m=read(d/"manifest.json")
    assert sha(d/"selection.json")==ARTIFACT_SELECTION_SHA and sha(d/"manifest.json")==ARTIFACT_MANIFEST_SHA
    assert q["pass"] and q["landmark_recognition_proxy_pass"]
    v=pilot.assess(m,m["task"]);assert all(q[k]==v[k] for k in v)
    shutil.copytree(d,inputs/("r13-preflight-"+ARTIFACT_KEY));provenance[ARTIFACT_KEY]={"source_run":47267346167,"artifact_id":15810043202,"selection_sha256":ARTIFACT_SELECTION_SHA}
    d=inputs/("r14-attempt6-"+ARTIFACT2_KEY);q=read(d/"selection.json");m=read(d/"manifest.json")
    assert sha(d/"selection.json")==ARTIFACT2_SELECTION_SHA and sha(d/"manifest.json")==ARTIFACT2_MANIFEST_SHA
    assert q["pass"] and q["landmark_recognition_proxy_pass"]
    v=pilot.assess(m,m["task"]);assert all(q[k]==v[k] for k in v)
    shutil.copytree(d,inputs/("r13-preflight-"+ARTIFACT2_KEY));provenance[ARTIFACT2_KEY]={"source_run":47270597323,"artifact_id":15811947234,"selection_sha256":ARTIFACT2_SELECTION_SHA}
    d=inputs/("r14-attempt7-"+ARTIFACT3_KEY);q=read(d/"selection.json");m=read(d/"manifest.json")
    assert sha(d/"selection.json")==ARTIFACT3_SELECTION_SHA and sha(d/"manifest.json")==ARTIFACT3_MANIFEST_SHA
    assert q["pass"] and q["landmark_recognition_proxy_pass"]
    v=pilot.assess(m,m["task"]);assert all(q[k]==v[k] for k in v)
    shutil.copytree(d,inputs/("r13-preflight-"+ARTIFACT3_KEY));provenance[ARTIFACT3_KEY]={"source_run":47274097359,"artifact_id":15813922825,"selection_sha256":ARTIFACT3_SELECTION_SHA}
    upgraded=False
    for key in LANDMARK:
        choices=[]
        for variant in ("local","broad"):
            d=inputs/("r14-preflight-"+key+"-"+variant)
            if not d.is_dir():continue
            o=archive_root/(key+"-"+variant);o.mkdir(exist_ok=True)
            for f in d.iterdir():
                if not f.is_file():continue
                if f.name in ("manifest.json","native_finalists.jsonl","render.log"):
                    with f.open("rb") as src,gzip.GzipFile(filename=str(o/(f.name+".gz")),mode="wb",mtime=0) as dst:shutil.copyfileobj(src,dst)
                else:shutil.copy2(f,o/f.name)
            if not (d/"selection.json").is_file():continue
            q=read(d/"selection.json");m=read(d/"manifest.json");v=pilot.assess(m,m["task"])
            assert all(q[k]==v[k] for k in v)
            if not q["pass"] or (key in LANDMARK and not q["landmark_recognition_proxy_pass"]):continue
            f=q["camera_fit"];p=f["position"];a=f["target"];pitch=abs(math.degrees(math.atan2(p[2]-a[2],math.hypot(p[0]-a[0],p[1]-a[1]))))
            rank=(not q["landmark_recognition_proxy_pass"],pitch,abs(f["roll_deg"]),-q["camera_path"]["truck_nominal_px_per_frame"])
            choices.append((rank,variant,d))
        if choices and not upgraded:
            upgraded=True
            _,variant,d=min(choices);target=inputs/("r13-preflight-"+key)
            if target.exists():shutil.rmtree(target)
            shutil.copytree(d,target);provenance[key]={"reused_attempt3":False,"variant":variant,"selection_sha256":sha(d/"selection.json")}
        elif choices:provenance[key]["landmark_upgrade_available_not_needed"]=True
        else:provenance[key]["landmark_upgrade_failed"]=True
    write(ROOT/"selection_provenance.json",provenance)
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
    q["round"]=14;q["attempt"]=8;q["baseline_matrix_sha256"]=sha(ORIGINAL/"preflight/matrix.json")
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
    q["round14_measurement_notes"]={"thirds":"Split within-shot adjacent frame pairs into three consecutive groups; exact original decoded phase correlation, 180x320.","scale":"Actual evaluated projected head bounds, median first/last three frames per actor; pose motion can affect scale. Native focus-plane scale is a separate camera-law quantity.","direction":"Authored camera-right truck in each local screen coordinate; no authored reversals. Decoded phase correlation is magnitude only.","head_size":"20–23% is typical, not a new hard composition gate; original single/paired minimum face sizes remain.","rate":"12–13% end-to-end target for this bounded approximate-13% search; fixed .105/s would overshoot on longer shots."}
    q["calibration_gates"].update(round14_middle_thirds=all(x["middle_third_pass"] for x in per),
         round14_roll=all(abs(x["roll_deg"])<=3 for x in per),
         round14_native_push=all(not x["push_in_required"] or 12-1e-8<=x["native_focus_plane_scale_progression_pct"]<=13+1e-8 for x in per),
         round14_direction=q["round14_direction_reversals"]==0)
    q["numerical_pass"]=all(q["calibration_gates"].values())
    write(ROOT/"behaviour_qc.json",q)
    manifest()

def main():
    a=argparse.ArgumentParser();a.add_argument("command",choices=["plan","preflight","gate","smoke","native","assemble","config","manifest"]);a.add_argument("--key");a.add_argument("--variant",choices=["local","broad"]);a.add_argument("--output",type=Path);a.add_argument("--inputs",type=Path);a.add_argument("--matrix",type=Path);v=a.parse_args()
    if v.command=="plan":plan()
    elif v.command=="preflight":preflight(v.key,v.output,v.variant)
    elif v.command=="gate":gate_run(v.inputs)
    elif v.command=="smoke":smoke(v.matrix,v.output)
    elif v.command=="native":native(v.key,v.matrix,v.output)
    elif v.command=="assemble":assemble(v.inputs,v.matrix)
    elif v.command=="config":pilot.config()
    else:manifest()
if __name__=="__main__":main()
