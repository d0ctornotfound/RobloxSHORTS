"""Round 13 attempt 2: bounded geometry, measured calibration, then one gated pilot."""
import argparse,copy,gzip,itertools,json,math,os,shutil,subprocess,sys
from pathlib import Path
from film_timeline import read,write,sha,chunk,check_video
from film_interaction_preflight_v19 import assess,gate
from film_composition_preflight import motion_lock
from film_behaviour_round11 import pixel_metrics
from film_motion_calibration import projected_summary,projected_rank,pair_summary,aggregate_pass,decoded_rank
import film_round13_pilot as pilot

ORIGINAL=Path("assets/saying_hi_review/round13_pilot")
ROOT=ORIGINAL/"attempt2";CONFIG=Path("/tmp/r13-attempt2-config.json")
POLICY=Path("stories/saying_hi_round13_attempt2.json")
pilot.ROOT=ROOT;pilot.CONFIG=CONFIG
R12="928dd17b756321135e9acf790415bb6a849d38b1"
def unitkey(t):return pilot.unitkey(t)
def output(k,v):
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write(k+"="+(v if isinstance(v,str) else json.dumps(v,separators=(",",":")))+"\n")
def run(cmd):subprocess.run(cmd,check=True)
def original():
    p=read(POLICY);assert p["pilot_only"] and not p["full_film_render_authorized"]
    for name,key in (("preflight/matrix.json","baseline_matrix_sha256"),("interview.mp4","baseline_mp4_sha256"),("behaviour_qc.json","baseline_qc_sha256"),("SHA256SUMS","baseline_manifest_sha256"),("frame_sheet.png","baseline_sheet_sha256")):
        assert sha(ORIGINAL/name)==p[key],name
    audit=read(ORIGINAL/"independent/audit.json")
    assert audit["evidence_commit"]==p["baseline_evidence_commit"] and audit["frames"]==479 and audit["decoded"] and not audit["independent_native_release_pass"]
    ts=[json.loads(t["task"]) for t in read(ORIGINAL/"preflight/matrix.json")["include"]]
    _,base=pilot.baseline();assert len(ts)==len(base)==26
    assert [i for t in ts for i in range(t["start"],t["end"])]==list(range(1609,2088))
    for x,y in zip(ts,base):
        assert {k:v for k,v in x.items() if k!="stage"}=={k:v for k,v in y.items() if k!="stage"}
        assert x["stage"]["behaviour"]["actors"]==y["stage"]["behaviour"]["actors"] and x["stage"].get("actions")==y["stage"].get("actions")
    return p,ts
def candidates(p,ts):
    units=pilot.units(ts);out=[]
    for key,grid in p["targets"].items():
        seed=units[key]["stage"]["behaviour"]["camera_path"]
        for t,d in itertools.product(grid["truck"],grid["dolly"]):
            cid=key+"-t"+str(round(100*t))+"-d"+str(round(1000*d))
            out.append({"id":cid,"unit":key,"policy":{"truck_nominal_px_per_frame":t,"log_scale_rate_per_second":d,"direction":seed["direction"],"restraint":p["restraint"]}})
    assert len(out)==33
    return out
def plan():
    p,ts=original();c=pilot.config();motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    output("geometry",{"include":[{"candidate":x["id"]} for x in candidates(p,ts)]})
    output("chunks",{"include":[{"key":t["key"]} for t in ts]})
    output("map_url",c["map"]["url"]);output("map_blob",c["map"]["git_blob"])
def geometry(cid,d):
    p,ts=original();pilot.config();x=next(x for x in candidates(p,ts) if x["id"]==cid)
    t=copy.deepcopy(pilot.units(ts)[x["unit"]]);t["start"]=t["unit_start"];t["end"]=t["unit_end"];t["key"]=x["unit"]
    b=t["stage"]["behaviour"];s=b["composition"];seed=s.pop("locked_camera")
    s["round13_camera_seed"]=seed;s["round13_search"]=copy.deepcopy(read(pilot.POLICY)["search"])
    s["round13_search"].update(motion_candidates=[x["policy"]],prefer_push=False,require_landmark=True,calibrated_motion={"active_projected_band":p["projected_active_band"]})
    s["sequence_fit"]=True
    d.mkdir(parents=True,exist_ok=True);write(d/"input_task.json",t)
    os.environ["R13_CAMERA_DIAGNOSTICS"]=str(d/"exact_geometry.jsonl")
    with (d/"render.log").open("w") as log:
        proc=subprocess.run(["timeout","--kill-after=20s","42m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",str(CONFIG),"--task",json.dumps(t),"--map","/tmp/film-map.gltf","--output",str(d),"--preflight"],stdout=log,stderr=subprocess.STDOUT)
    report={**x,"exit_code":proc.returncode,"status":"error","pass":False}
    if proc.returncode:
        log=(d/"render.log").read_text(errors="replace")
        report["status"]="rejected" if "no fresh calibrated candidate passes exact geometry and landmark screen gates" in log else "error"
        report["error_tail"]=log[-4000:]
    else:
        m=read(d/"manifest.json");assert m["preflight_only"] and m["engine"]=="EEVEE" and m["denoising"] is False and m["render_sampling_hz"]==30
        assert [r["frame"] for r in m["rows"]]==list(range(t["start"],t["end"]))
        q=assess(m,m["task"]);fit=m["rows"][0]["composition"]["camera_fit"];proof=fit["sequence_fit_proof"]
        q["camera_fit"]=fit;q["camera_path"]=m["task"]["stage"]["behaviour"]["camera_path"];assert q["camera_path"]==x["policy"]
        q["projected_motion"]=projected_summary([(i,r["behaviour"]["camera"]["static_probe_pixels"]) for i,r in enumerate(m["rows"])],len(m["rows"]),x["policy"])
        assert q["projected_motion"]["active_pairs"]>0
        q["still_sha256"]={f.name:sha(f) for f in sorted(d.glob("frame_*.png"))}
        assert len(q["still_sha256"])==3
        passed=q["pass"] and q["physical_clearance_all_frames"] and q["landmark_recognition_proxy_pass"] and max(proof["head_envelope"])<=.95 and proof["focal_ratio"]>=1 and not proof["bad"]
        report.update(status="passed" if passed else "rejected",pass_=bool(passed),selection={k:v for k,v in q.items() if k!="physical_clearance_samples"})
        report["pass"]=bool(passed);report.pop("pass_")
        write(d/"selection.json",q)
    write(d/"candidate_report.json",report)
    print("A2_GEOMETRY",cid,report["status"],flush=True)

def geometry_gate(inputs):
    from PIL import Image
    p,ts=original();c=pilot.config();dest=ROOT/"geometry";dest.mkdir(parents=True,exist_ok=True)
    reports=[];valid={};errors=[]
    for x in candidates(p,ts):
        cid=x["id"];d=inputs/("a2-geometry-"+cid);o=dest/cid;o.mkdir(exist_ok=True)
        if not (d/"candidate_report.json").is_file():
            errors.append(cid+": missing candidate evidence");reports.append({**x,"status":"error","pass":False});continue
        report=read(d/"candidate_report.json");assert all(report[k]==v for k,v in x.items())
        reports.append(report)
        for name in ("candidate_report.json","input_task.json","render.log","exact_geometry.jsonl","selection.json"):
            if (d/name).is_file():shutil.copy2(d/name,o/name)
        if (d/"manifest.json").is_file():
            with (d/"manifest.json").open("rb") as src,gzip.GzipFile(filename=str(o/"manifest.json.gz"),mode="wb",mtime=0) as dst:shutil.copyfileobj(src,dst)
        if report["status"]=="error":errors.append(cid+": "+report.get("error_tail","error"))
        if not report["pass"]:continue
        q=read(d/"selection.json");m=read(d/"manifest.json");v=assess(m,m["task"]);assert all(q[k]==v[k] for k in v)
        assert v["pass"] and v["physical_clearance_all_frames"] and v["landmark_recognition_proxy_pass"]
        assert max(q["camera_fit"]["sequence_fit_proof"]["head_envelope"])<=.95 and q["readable_focal_feasibility_ratio"]>=1
        for name,digest in q["still_sha256"].items():
            assert sha(d/name)==digest and Image.open(d/name).size==(540,960);shutil.copy2(d/name,o/name)
        valid[cid]=(x,q,m)
    finalists={};cal=[];taskmap={}
    for key in p["targets"]:
        ranked=sorted((z for z in valid.values() if z[0]["unit"]==key),key=lambda z:projected_rank(z[1]["projected_motion"],p["projected_active_band"]))
        chosen=ranked[:p["finalists_per_composition"]];finalists[key]=[z[0]["id"] for z in chosen]
        if not chosen:errors.append(key+": no exact geometry + 3/3 landmark passing candidate")
        for x,q,m in chosen:
            cid=x["id"]
            for t in ts:
                if unitkey(t)!=key:continue
                u=pilot.selected_task(t,m);assert u["stage"]["behaviour"]["camera_path"]==x["policy"]
                cal.append({"candidate":cid,"key":t["key"]});taskmap[cid+"/"+t["key"]]=u
    passed=not errors and all(finalists.values())
    write(dest/"geometry_report.json",{"run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["GITHUB_SHA"],"pass":passed,"candidate_count":33,"reports":reports,"errors":errors,"finalists":finalists,"finalist_cap_per_unit":p["finalists_per_composition"],"ranking":"after exact geometry and actual landmark pixels; closest active projected median to 0.20–0.35; proxy not release acceptance","original_attempt_preserved":True})
    write(dest/"calibration_tasks.json",taskmap)
    output("pass",str(passed).lower());output("calibration",{"include":cal if passed else []})
    print("A2_GEOMETRY_GATE",passed,"finalists",finalists,"errors",errors,flush=True)

def calibration_chunk(cid,key,tasks,d):
    p,_=original();c=pilot.config();t=read(tasks)[cid+"/"+key]
    assert unitkey(t) in p["targets"]
    chunk(c,t,str(CONFIG),d,"/tmp/film-map.gltf")

def concat(clips,out,audio=None):
    out.parent.mkdir(parents=True,exist_ok=True)
    f=out.with_suffix(".concat.txt");f.write_text("".join("file '"+str(x.resolve())+"'\n" for x in clips))
    cmd=["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(f)]
    if audio:cmd+=["-ss",str(1609/30),"-i",audio,"-map","0:v:0","-map","1:a:0","-t",str(479/30)]
    else:cmd+=["-an"]
    cmd+=["-c:v","libx264","-crf","18","-pix_fmt","yuv420p"]
    if audio:cmd+=["-c:a","aac"]
    run(cmd+[str(out)])
    f.unlink()

def calibrated_geometry(m):
    q=assess(m,m["task"]);fit=m["rows"][0]["composition"]["camera_fit"]
    b=m["task"]["stage"]["behaviour"];p=b["composition"];h,l=p["pair"]
    required=([l] if p["interaction_mode"]=="listener_single" else [h]) if p["interaction_mode"].endswith("single") else [h,l]
    bounds=[r["interaction"]["head_bounds"][k]["bounds"] for r in m["rows"] for k in required]
    envelope=max(max(x[1] for x in bounds)-min(x[0] for x in bounds),max(x[3] for x in bounds)-min(x[2] for x in bounds))
    minimum=.24 if len(required)==1 else .18
    minface=min(q["faces"][k]["min_height"] for k in required)
    focal=.95/envelope*minface/minimum
    return q,{"head_envelope":envelope,"focal_ratio_recomputed":focal,"pass":q["pass"] and q["physical_clearance_all_frames"] and q["landmark_recognition_proxy_pass"] and envelope<=.95 and focal>=1 and fit["readable_feasibility_max_lens_ratio"]>=1}

def calibration_gate(inputs):
    p,ts=original();c=pilot.config();dest=ROOT/"calibration";dest.mkdir(parents=True,exist_ok=True)
    gr=read(ROOT/"geometry/geometry_report.json");assert gr["pass"]
    taskmap=read(ROOT/"geometry/calibration_tasks.json")
    baseline_q=read(ORIGINAL/"behaviour_qc.json");base_segments=copy.deepcopy(baseline_q["shots"])
    base_motion=pixel_metrics(ORIGINAL/"interview.mp4",base_segments,1609,479,return_pair_samples=True)
    assert all(math.isclose(base_motion[k],baseline_q["decoded_motion"][k],abs_tol=1e-8) for k in ("mean_frame_difference","global_phase_correlation_shift_median_px","near_still_fraction"))
    bases={f'{x["shot"]}-{x["start"]}':x["decoded_pair_samples"] for x in base_segments}
    write(dest/"baseline_pair_samples.json",bases)
    measured={};errors=[];choices={}
    for unit,ids in gr["finalists"].items():
        choices[unit]=[]
        for cid in ids:
            try:
                chunks=[t for t in ts if unitkey(t)==unit];out=dest/cid;out.mkdir(exist_ok=True)
                paths=[];rows=[];renders=[];manifest_task=None
                for t in chunks:
                    k=t["key"];d=inputs/("a2-cal-"+cid+"-"+k)
                    expected=taskmap[cid+"/"+k];m=read(d/"manifest.json");assert m["task"]==expected and m["engine"]=="EEVEE" and not m["denoising"] and m["render_sampling_hz"]==30
                    assert [z["frame"] for z in m["rows"]]==list(range(t["start"],t["end"]))
                    assert len(read(d/"source_hashes.json"))==t["end"]-t["start"]
                    rows+=m["rows"];renders+=m["rendered"];manifest_task=manifest_task or m["task"]
                    o=out/"chunks"/k;shutil.copytree(d,o,dirs_exist_ok=True);paths.append(o/"clip.mp4")
                full={"task":manifest_task,"rows":rows,"rendered":renders}
                q,geo=calibrated_geometry(full)
                clip=out/"calibration.mp4";concat(paths,clip);n=chunks[0]["unit_end"]-chunks[0]["unit_start"];check_video(clip,n)
                seg=[{"start":chunks[0]["unit_start"],"end":chunks[0]["unit_end"]}]
                pix=pixel_metrics(clip,seg,seg[0]["start"],n,return_pair_samples=True);pairs=seg[0]["decoded_pair_samples"]
                motion=pair_summary(pairs["diff"],pairs["shift"])
                active=projected_summary([(i,r["behaviour"]["camera"]["static_probe_pixels"]) for i,r in enumerate(rows)],n,manifest_task["stage"]["behaviour"]["camera_path"])
                result={"id":cid,"unit":unit,"policy":manifest_task["stage"]["behaviour"]["camera_path"],"clip":str(clip),"sha256":sha(clip),"frames":n,"projected_motion":active,"decoded_motion":motion,"decoded_pair_samples":pairs,"geometry":geo,"composition":{k:v for k,v in q.items() if k!="physical_clearance_samples"},"mean_diff_band_pass":3<=motion["mean_frame_difference"]<=6,"shift_band_pass":.1<=motion["median_shift_px"]<=.5}
                write(out/"measurement.json",result);measured[cid]=result
                if geo["pass"]:choices[unit].append(cid)
                else:errors.append(cid+": calibration native composition or landmark failure")
            except Exception as exc:
                errors.append(cid+": "+repr(exc))
    # Missing calibration results are a blocker; geometry-valid but native
    # rejected candidates are documented, never selected.
    complete=len(measured)==sum(len(v) for v in gr["finalists"].values())
    trials=[];hybrids=[];winner=None;matrix=None;finalq=None
    if complete and all(choices.values()):
        units=list(choices)
        for ids in itertools.product(*(choices[u] for u in units)):
            selection=dict(zip(units,ids));d=[];s=[]
            for u,base in bases.items():
                pair=measured[selection[u]]["decoded_pair_samples"] if u in selection else base
                d+=pair["diff"];s+=pair["shift"]
            assert len(d)==468
            pooled=pair_summary(d,s)
            rank=sum(decoded_rank(measured[cid]["decoded_motion"],p["decoded_preferred"]) for cid in ids)
            trials.append({"selection":selection,"pooled":pooled,"pass":aggregate_pass(pooled),"rank":rank})
        for trial in sorted((t for t in trials if t["pass"]),key=lambda t:t["rank"]):
            selected=trial["selection"];paths=[];new=[]
            for t in ts:
                unit=unitkey(t);k=t["key"]
                if unit in selected:
                    cid=selected[unit];paths.append(dest/cid/"chunks"/k/"clip.mp4");new.append(taskmap[cid+"/"+k])
                else:paths.append(ORIGINAL/"chunks"/k/"clip.mp4");new.append(t)
            qmap={x["key"]:x for x in baseline_q["interaction_qc"]}
            for unit,cid in selected.items():qmap[unit]=measured[cid]["composition"]
            qs=[qmap[u] for u in dict.fromkeys(unitkey(t) for t in ts)]
            g=gate(qs,motion_lock(c,read("stories/saying_hi_round10_pilot.json")));g["all_individual_pass"]=len(qs)==11 and all(q["pass"] for q in qs)
            assert all(g.values()) and sum(q["landmark_recognition_proxy_pass"] for q in qs)==9
            proxy=dest/"hybrid_projection.mp4"
            concat(paths,proxy,read(c["plan"])["narration_audio"]);check_video(proxy,479)
            seg=copy.deepcopy(base_segments);pix=pixel_metrics(proxy,seg,1609,479)
            passed=all(pix[k] for k in ("frame_difference_target_pass","camera_shift_target_pass","near_still_target_pass","global_shift_gt_1px_target_pass")) and pix["cut_match_count"]==10
            hybrids.append({"selection":selected,"decoded_motion":pix,"pass":passed,"sha256":sha(proxy)})
            if passed:
                winner=selected;matrix={"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]};finalq={"gates":g,"well_count":9,"wides":2};break
            proxy.unlink()
    report={"run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["GITHUB_SHA"],"pass":winner is not None,"calibration_complete":complete,"errors":errors,"measurements":{k:{x:y for x,y in v.items() if x!="decoded_pair_samples"} for k,v in measured.items()},"pooled_combinations":trials,"hybrid_projections":hybrids,"selected":winner,"composition_gate":finalq,"native_pilot_launched":False,"attempt1_preserved":True,"hybrid_note":"Re-encoded original unchanged native chunks plus calibrated candidate chunks, not a new native pilot."}
    if winner:
        assert matrix is not None
        write(ROOT/"locked_matrix.json",matrix);report["matrix_sha256"]=sha(ROOT/"locked_matrix.json")
    else:report["stop_reason"]="No fully measured, geometry-valid combination met all decoded bands in both pooled pairs and same-codec hybrid, or calibration incomplete."
    write(dest/"calibration_report.json",report)
    output("pass",str(winner is not None).lower())
    print("A2_CALIBRATION_GATE",report["pass"],"selected",winner,"errors",errors,flush=True)

def locked(matrix):
    p,ts=original();m=read(matrix);report=read(ROOT/"calibration/calibration_report.json")
    assert report["pass"] and sha(matrix)==report["matrix_sha256"]
    assert len(m["include"])==26
    for t,x in zip(ts,m["include"]):
        u=json.loads(x["task"]);assert x["key"]==t["key"]==u["key"]
        if unitkey(t) not in p["targets"]:assert t==u
        else:
            v=copy.deepcopy(u);a=v["stage"]["behaviour"];b=t["stage"]["behaviour"]
            a["camera_path"]=b["camera_path"];a["composition"]["locked_camera"]=b["composition"]["locked_camera"]
            a["composition"]["static_roll_deg"]=b["composition"]["static_roll_deg"];assert v==t
    return m
def smoke(matrix,out):
    locked(matrix);pilot.smoke(matrix,out);m=read(out/"manifest.json");q=read(out/"smoke_qc.json")
    assert m["rows"][0]["interaction"]["landmark_screen"]["pass"] and m["rendered"][0]["landmark_pixels"]["pass"]
    q.update(landmark_screen_pass=True,landmark_pixels_pass=True,matrix_sha256=sha(matrix));write(out/"smoke_qc.json",q)
    print("A2_SMOKE",q,flush=True)
def native(key,matrix,out):
    locked(matrix);pilot.native(key,matrix,out)
def assemble(inputs,matrix):
    locked(matrix);pilot.assemble(inputs,matrix)
    q=read(ROOT/"behaviour_qc.json");q["attempt"]=2;q["attempt1_evidence_commit"]=read(POLICY)["baseline_evidence_commit"]
    q["calibration_report"]=str(ROOT/"calibration/calibration_report.json")
    q["calibration_gates"]["preserved_nine_landmarks"]=sum(x["landmark_recognition_proxy_pass"] for x in q["interaction_qc"])==9
    q["numerical_pass"]=all(q["calibration_gates"].values())
    write(ROOT/"behaviour_qc.json",q);manifest()
def manifest():
    (ROOT/"SHA256SUMS").write_text("".join(sha(f)+"  "+str(f)+"\n" for f in sorted(ROOT.rglob("*")) if f.is_file() and f!=ROOT/"SHA256SUMS" and "independent" not in f.relative_to(ROOT).parts))
def main():
    a=argparse.ArgumentParser();a.add_argument("command",choices=["plan","geometry","geometry-gate","calibration-chunk","calibration-gate","smoke","native","assemble","config","manifest"]);a.add_argument("--candidate");a.add_argument("--key");a.add_argument("--output",type=Path);a.add_argument("--inputs",type=Path);a.add_argument("--matrix",type=Path);v=a.parse_args()
    if v.command=="plan":plan()
    elif v.command=="geometry":geometry(v.candidate,v.output)
    elif v.command=="geometry-gate":geometry_gate(v.inputs)
    elif v.command=="calibration-chunk":calibration_chunk(v.candidate,v.key,v.matrix,v.output)
    elif v.command=="calibration-gate":calibration_gate(v.inputs)
    elif v.command=="smoke":smoke(v.matrix,v.output)
    elif v.command=="native":native(v.key,v.matrix,v.output)
    elif v.command=="assemble":assemble(v.inputs,v.matrix)
    elif v.command=="config":pilot.config()
    else:manifest()
if __name__=="__main__":main()
