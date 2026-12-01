"""Final Round 13 test: one monotone retiming, no spatial/optical search."""
import argparse,copy,gzip,json,math,os,shutil,subprocess,sys
from pathlib import Path
from film_timeline import read,write,sha,chunk,check_video
from film_interaction_preflight_v19 import assess,gate
from film_composition_preflight import motion_lock
from film_behaviour_round11 import pixel_metrics
from film_motion_calibration import projected_summary,pair_summary,aggregate_pass
from film_camera_motion import motion_seconds
import film_round13_attempt2 as a2
import film_round13_pilot as pilot

ORIGINAL=a2.ORIGINAL
ROOT=ORIGINAL/"attempt3";CONFIG=Path("/tmp/r13-attempt3-config.json")
POLICY=Path("stories/saying_hi_round13_attempt3.json")
pilot.ROOT=ROOT;pilot.CONFIG=CONFIG
unitkey=pilot.unitkey
output=a2.output
run=a2.run

def original():
    _,ts=a2.original();p=read(POLICY)
    assert p["final_attempt"] and p["pilot_only"] and not p["full_film_render_authorized"]
    assert sha(ORIGINAL/"attempt2/SHA256SUMS")==p["attempt2_manifest_sha256"]
    assert not read(ORIGINAL/"attempt2/geometry/geometry_report.json")["pass"]
    assert len(p["required_landmarks"])==9
    q=read(ORIGINAL/"behaviour_qc.json")
    assert {x["key"] for x in q["interaction_qc"] if x["landmark_recognition_proxy_pass"]}==set(p["required_landmarks"])
    return p,ts

def retimed(t,p):
    u=copy.deepcopy(t);b=u["stage"]["behaviour"];old=b["camera_path"]
    assert "restraint" not in old and "retime_preserve_sweep" not in old
    b["camera_path"]={**old,"restraint":p["restraint"],"retime_preserve_sweep":True}
    n=t["unit_end"]-t["unit_start"];times=[motion_seconds(i,n,b["camera_path"]) for i in range(n)]
    assert times==sorted(times) and math.isclose(times[0],motion_seconds(0,n,old),abs_tol=1e-12) and math.isclose(times[-1],motion_seconds(n-1,n,old),abs_tol=1e-12)
    return u

def plan():
    p,ts=original();c=pilot.config();motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    keys=list(dict.fromkeys(unitkey(t) for t in ts));assert len(keys)==11
    output("geometry",{"include":[{"key":k} for k in keys]})
    output("chunks",{"include":[{"key":t["key"]} for t in ts]})
    output("map_url",c["map"]["url"]);output("map_blob",c["map"]["git_blob"])

def measure_geometry(m,p,expect_key):
    t=m["task"];b=t["stage"]["behaviour"];s=b["composition"];h,l=s["pair"];mode=s["interaction_mode"];single=mode.endswith("single")
    focus=l if mode=="listener_single" else h
    required=[focus] if single else [h,l]
    readable=[focus] if single else [h] if mode=="ots_listener" else [l] if mode=="ots_speaker" else required
    minface=.24 if single else .18
    mindot=.35 if single or mode.startswith("ots") else .12
    minown=.80 if single else .72 if mode.startswith("ots") else .65
    rows=m["rows"];n=t["unit_end"]-t["unit_start"]
    assert [r["frame"] for r in rows]==list(range(t["unit_start"],t["unit_end"]))
    bounds=[r["interaction"]["head_bounds"][k]["bounds"] for r in rows for k in required]
    envelope=[max(x[1] for x in bounds)-min(x[0] for x in bounds),max(x[3] for x in bounds)-min(x[2] for x in bounds)]
    smallest=min(r["direction"]["actors"][k]["face_height"] for r in rows for k in required)
    focal=.95/max(envelope)*smallest/minface
    failures=[]
    def bad(frame,gate,actual,required,actor=None):
        failures.append({"frame":frame,"gate":gate,"actual":actual,"required":required,"actor":actor})
    for r in rows:
        f=r["frame"];inter=r["interaction"];d=r["direction"]["actors"]
        for k in required:
            v=d[k];ext=r["actor_qc"][k]["face_external"]
            if v["face_height"]<minface:bad(f,"face_height",v["face_height"],minface,k)
            if not v["face_safe"]:bad(f,"face_safe",False,True,k)
            if not inter["head_bounds"][k]["safe"]:bad(f,"full_head",inter["head_bounds"][k]["bounds"],"0.025..0.975",k)
            if ext["blocked"]:bad(f,"face_external",{"blocked":ext["blocked"],"blockers":ext.get("blockers",[])},0,k)
        for k in readable:
            own=r["actor_qc"][k]["face_all"]["visible_fraction"]
            if own<minown:bad(f,"focused_visibility",own,minown,k)
            if d[k]["face_facing_dot"]<mindot:bad(f,"camera_facing",d[k]["face_facing_dot"],mindot,k)
        for k,a in inter["actors"].items():
            for name,limit in (("head_to_partner_dot",.72),("body_to_partner_dot",.94)):
                if a[name]<limit:bad(f,name,a[name],limit,k)
        if not inter["pass"]:bad(f,"interaction_axis",inter["camera_axis_dot"],"original role gate")
        axis=inter["camera_axis_dot"]
        axis_ok=abs(axis)<=.35 if mode in ("profile","wide") else axis>=.38 if mode in ("ots_listener","speaker_single") else axis<=-.38 if mode in ("ots_speaker","listener_single") else abs(axis)<=.55
        if not axis_ok:bad(f,"camera_axis",axis,mode)
        if not single:
            a=[d[k]["face_height"] for k in required];ratio=min(a)/max(1e-8,max(a))
            if ratio<.67:bad(f,"paired_face_ratio",ratio,.67)
        else:
            other=l if focus==h else h
            if d[other]["face_safe"] and d[other]["face_height"]>=.08:bad(f,"single_other_in_frame",d[other]["face_height"],"<.08 or outside safe frame",other)
        if (s.get("support") or s.get("require_3d_facing")) and inter.get("head_to_partner_3d_min",0)<.72:bad(f,"3d_partner_facing",inter.get("head_to_partner_3d_min",0),.72)
        phys=inter["physical_clearance"]
        if not phys["pass"] or (s.get("complete_actor_mesh_qc") and not phys.get("complete_actor_mesh_inventory")):bad(f,"physical_clearance",phys,True)
        if inter.get("face_center_gap",0)<.30:bad(f,"face_center_gap",inter.get("face_center_gap",0),.30)
        if not r["composition"]["backdrop"]["pass"]:bad(f,"backdrop",False,True)
    if max(envelope)>.95:bad(None,"swept_head_envelope",max(envelope),.95)
    if focal<1:bad(None,"fresh_focal_ratio",focal,1.)
    for r in m["rendered"]:
        if r["near_black_percent"]>2:bad(r["frame"],"darkness",r["near_black_percent"],2.)
    # Recompute certificate at the original optical tuple. This only updates
    # evidence metadata; never moves the camera or changes lens/shift/roll.
    fit=copy.deepcopy(s["locked_camera"])
    fit.update(geometric_feasibility_max_lens_ratio=focal,readable_feasibility_max_lens_ratio=focal,sequence_samples=list(range(n)),sequence_fit_proof={"bad":copy.deepcopy(failures),"head_envelope":envelope,"min_face":smallest,"min_required_lens":fit["lens"]*minface/smallest,"max_safe_lens":fit["lens"]*.95/max(envelope),"focal_ratio":focal},round13_focal_certificate="exact native retimed swept bounds, fixed original spatial and optical path")
    # Assess with the freshly computed certificate, not the inherited one.
    for r in rows:r["composition"]["camera_fit"]=fit
    t["stage"]["behaviour"]["composition"]["locked_camera"]=fit
    q=assess(m,t)
    landmarks={x["frame"]:{"screen":x["screen"]["pass"],"pixels":x["pixels"].get("pass",False)} for x in q["landmark_samples"]}
    if expect_key in p["required_landmarks"]:
        for f,v in landmarks.items():
            if not all(v.values()):bad(f,"landmark",v,{"screen":True,"pixels":True})
        if len(landmarks)!=3:bad(None,"landmark_sample_count",len(landmarks),3)
    passed=q["pass"] and q["physical_clearance_all_frames"] and not failures and (expect_key not in p["required_landmarks"] or q["landmark_recognition_proxy_pass"])
    return q,fit,{"pass":bool(passed),"failures":failures,"head_envelope":envelope,"focal_ratio":focal,"landmarks":landmarks,"projected_motion":projected_summary([(i,r["behaviour"]["camera"]["static_probe_pixels"]) for i,r in enumerate(rows)],n,b["camera_path"])}

def endpoint_error(m,ts,key):
    units=[t for t in ts if unitkey(t)==key]
    old=[]
    for t,i in ((units[0],0),(units[-1],-1)):
        old.append(read(ORIGINAL/"chunks"/t["key"]/"manifest.json")["rows"][i]["behaviour"]["camera"])
    new=[m["rows"][i]["behaviour"]["camera"] for i in (0,-1)]
    return [max(abs(x-y) for x,y in zip(a["matrix"],b["matrix"])) for a,b in zip(old,new)], [abs(a["lens"]-b["lens"]) for a,b in zip(old,new)]

def geometry(key,d):
    p,ts=original();pilot.config();t=retimed(pilot.units(ts)[key],p);t["start"]=t["unit_start"];t["end"]=t["unit_end"];t["key"]=key
    d.mkdir(parents=True,exist_ok=True);write(d/"input_task.json",t)
    with (d/"render.log").open("w") as log:
        proc=subprocess.run(["timeout","--kill-after=20s","42m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",str(CONFIG),"--task",json.dumps(t),"--map","/tmp/film-map.gltf","--output",str(d),"--preflight"],stdout=log,stderr=subprocess.STDOUT)
    result={"key":key,"pass":False,"exit_code":proc.returncode}
    if proc.returncode:result["error_tail"]=(d/"render.log").read_text(errors="replace")[-5000:]
    else:
        m=read(d/"manifest.json");assert m["task"]==t and m["preflight_only"] and m["engine"]=="EEVEE" and not m["denoising"] and m["render_sampling_hz"]==30
        ep,le=endpoint_error(m,ts,key);q,fit,g=measure_geometry(m,p,key)
        result.update(g,endpoint_matrix_max_delta=ep,endpoint_lens_delta=le,selection={k:v for k,v in q.items() if k!="physical_clearance_samples"},fresh_fit=fit,still_sha256={f.name:sha(f) for f in sorted(d.glob("frame_*.png"))})
        if max(ep+le)>1e-6:result["pass"]=False;result["failures"].append({"gate":"same_endpoints","actual":ep+le,"required":1e-6})
    write(d/"candidate_report.json",result)
    print("A3_GEOMETRY",key,result["pass"],result.get("failures",[]),flush=True)

def geometry_gate(inputs):
    from PIL import Image
    p,ts=original();c=pilot.config();dest=ROOT/"geometry";dest.mkdir(parents=True,exist_ok=True)
    reports=[];qs=[];fits={};errors=[]
    for key in dict.fromkeys(unitkey(t) for t in ts):
        d=inputs/("a3-geometry-"+key);o=dest/key;o.mkdir(exist_ok=True)
        if not (d/"candidate_report.json").exists():errors.append(key+": missing evidence");continue
        report=read(d/"candidate_report.json");reports.append(report)
        for name in ("candidate_report.json","input_task.json","render.log"):
            if (d/name).exists():shutil.copy2(d/name,o/name)
        if (d/"manifest.json").exists():
            with (d/"manifest.json").open("rb") as src,gzip.GzipFile(filename=str(o/"manifest.json.gz"),mode="wb",mtime=0) as dst:shutil.copyfileobj(src,dst)
        for name,digest in report.get("still_sha256",{}).items():
            assert sha(d/name)==digest and Image.open(d/name).size==(540,960);shutil.copy2(d/name,o/name)
        if not report["pass"]:errors.append(key+": geometry or landmark rejection");continue
        m=read(d/"manifest.json");q,fit,g=measure_geometry(m,p,key)
        assert g["pass"] and fit==report["fresh_fit"] and max(report["endpoint_matrix_max_delta"]+report["endpoint_lens_delta"])<=1e-6
        qs.append(q);fits[key]=fit
    gates=gate(qs,motion_lock(c,read("stories/saying_hi_round10_pilot.json")))
    preserved={q["key"] for q in qs if q["landmark_recognition_proxy_pass"]}
    passed=not errors and len(qs)==11 and all(gates.values()) and set(p["required_landmarks"])<=preserved
    report={"run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["GITHUB_SHA"],"pass":passed,"reports":reports,"errors":errors,"gates":gates,"well_count":len(preserved),"required_landmarks_preserved":set(p["required_landmarks"])<=preserved,"attempt1_and_2_preserved":True,"stop_reason":None if passed else "At least one re-timed composition failed unchanged geometry/landmark gates. No calibration or pilot authorized."}
    write(dest/"geometry_report.json",report)
    if passed:
        a=[]
        for t in ts:
            u=retimed(t,p);u["stage"]["behaviour"]["composition"]["locked_camera"]=fits[unitkey(t)]
            a.append({"key":t["key"],"task":json.dumps(u,separators=(",",":"))})
        write(dest/"calibration_matrix.json",{"include":a})
    output("pass",str(passed).lower())
    print("A3_GEOMETRY_GATE",passed,errors,flush=True)

def check_matrix(matrix,locked=False):
    p,ts=original();m=read(matrix)
    assert len(m["include"])==26
    for t,x in zip(ts,m["include"]):
        u=json.loads(x["task"]);expected=retimed(t,p);assert t["key"]==x["key"]==u["key"]
        old=expected["stage"]["behaviour"]["composition"]["locked_camera"];new=u["stage"]["behaviour"]["composition"]["locked_camera"]
        mutable={"geometric_feasibility_max_lens_ratio","readable_feasibility_max_lens_ratio","sequence_samples","sequence_fit_proof","round13_focal_certificate"}
        assert {k:v for k,v in new.items() if k not in mutable}=={k:v for k,v in old.items() if k not in mutable}
        expected["stage"]["behaviour"]["composition"]["locked_camera"]=new
        assert u==expected and new["round13_focal_certificate"].startswith("exact native retimed")
    if locked:
        q=read(ROOT/"calibration/calibration_report.json");assert q["pass"] and sha(matrix)==q["matrix_sha256"]
    return m

def calibration_chunk(key,matrix,d):
    check_matrix(matrix);c=pilot.config();chunk(c,pilot.task_from(key,matrix),str(CONFIG),d,"/tmp/film-map.gltf")

def calibration_gate(inputs):
    p,ts=original();c=pilot.config();dest=ROOT/"calibration";dest.mkdir(parents=True,exist_ok=True)
    gr=read(ROOT/"geometry/geometry_report.json");assert gr["pass"]
    matrix=ROOT/"geometry/calibration_matrix.json";check_matrix(matrix)
    measurements=[];errors=[];all_paths=[];all_d=[];all_s=[];qs=[]
    for key in dict.fromkeys(unitkey(t) for t in ts):
        try:
            rows=[];renders=[];paths=[];mt=None
            for t in (t for t in ts if unitkey(t)==key):
                d=inputs/("a3-cal-"+t["key"]);m=read(d/"manifest.json")
                assert m["task"]==pilot.task_from(t["key"],matrix) and m["engine"]=="EEVEE" and not m["denoising"] and m["render_sampling_hz"]==30
                assert [r["frame"] for r in m["rows"]]==list(range(t["start"],t["end"]))
                assert len(read(d/"source_hashes.json"))==t["end"]-t["start"]
                rows+=m["rows"];renders+=m["rendered"];mt=mt or m["task"]
                o=dest/key/"chunks"/t["key"];shutil.copytree(d,o,dirs_exist_ok=True);paths.append(o/"clip.mp4")
            m={"task":mt,"rows":rows,"rendered":renders};q,fit,g=measure_geometry(m,p,key);q["key"]=key
            qs.append(q)
            clip=dest/key/"calibration.mp4";a2.concat(paths,clip)
            start,end=mt["unit_start"],mt["unit_end"];check_video(clip,end-start)
            seg=[{"start":start,"end":end}];pixel_metrics(clip,seg,start,end-start,return_pair_samples=True)
            pairs=seg[0]["decoded_pair_samples"];motion=pair_summary(pairs["diff"],pairs["shift"])
            record={"key":key,"geometry":g,"decoded_motion":motion,"pair_samples":pairs,"clip":str(clip),"sha256":sha(clip)}
            write(dest/key/"measurement.json",record);measurements.append(record)
            all_paths+=paths;all_d+=pairs["diff"];all_s+=pairs["shift"]
            if not g["pass"]:errors.append(key+": native calibration geometry failure")
        except Exception as exc:errors.append(key+": "+repr(exc))
    pooled=None;aggregate=None;passed=False
    if len(measurements)==11 and len(all_d)==468 and not errors:
        pooled=pair_summary(all_d,all_s)
        proxy=dest/"aggregate_projection.mp4"
        a2.concat(all_paths,proxy,read(c["plan"])["narration_audio"]);check_video(proxy,479)
        segments=copy.deepcopy(read(ORIGINAL/"behaviour_qc.json")["shots"])
        aggregate=pixel_metrics(proxy,segments,1609,479,return_pair_samples=True)
        gates=gate(qs,motion_lock(c,read("stories/saying_hi_round10_pilot.json")))
        passed=aggregate_pass(pooled) and all(aggregate[k] for k in ("frame_difference_target_pass","camera_shift_target_pass","near_still_target_pass","global_shift_gt_1px_target_pass")) and aggregate["cut_match_count"]==10 and all(gates.values()) and set(p["required_landmarks"])<={q["key"] for q in qs if q["landmark_recognition_proxy_pass"]}
    report={"run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["GITHUB_SHA"],"pass":bool(passed),"measurements":measurements,"pooled":pooled,"aggregate_projection":aggregate,"errors":errors,"stop_reason":None if passed else "Measured calibration incomplete, geometry/landmark failure, or decoded aggregate outside unchanged bands. Round 13 closes; no pilot authorized.","projection_is_not_final_pilot":True}
    if passed:
        shutil.copy2(matrix,ROOT/"locked_matrix.json");report["matrix_sha256"]=sha(ROOT/"locked_matrix.json")
    write(dest/"calibration_report.json",report);output("pass",str(bool(passed)).lower())
    print("A3_CALIBRATION_GATE",passed,pooled,aggregate,errors,flush=True)

def smoke(matrix,out):
    check_matrix(matrix,True);pilot.smoke(matrix,out);m=read(out/"manifest.json");q=read(out/"smoke_qc.json")
    assert m["rows"][0]["interaction"]["landmark_screen"]["pass"] and m["rendered"][0]["landmark_pixels"]["pass"]
    q.update(landmark_screen_pass=True,landmark_pixels_pass=True,matrix_sha256=sha(matrix));write(out/"smoke_qc.json",q)
def native(key,matrix,out):
    check_matrix(matrix,True);pilot.native(key,matrix,out)
def assemble(inputs,matrix):
    p,ts=original();check_matrix(matrix,True);pilot.assemble(inputs,matrix)
    q=read(ROOT/"behaviour_qc.json");q["attempt"]=3
    q["calibration_gates"]["preserved_original_landmarks"]=set(p["required_landmarks"])<={x["key"] for x in q["interaction_qc"] if x["landmark_recognition_proxy_pass"]}
    # Independently assess the actual native rows, including the swept envelope/focal and endpoints.
    details={}
    for key in dict.fromkeys(unitkey(t) for t in ts):
        rows=[];renders=[];mt=None
        for t in (t for t in ts if unitkey(t)==key):
            m=read(inputs/t["key"]/"manifest.json");rows+=m["rows"];renders+=m["rendered"];mt=mt or m["task"]
        m={"task":mt,"rows":rows,"rendered":renders};ep,le=endpoint_error(m,ts,key);_,_,g=measure_geometry(m,p,key)
        g.update(endpoint_matrix_max_delta=ep,endpoint_lens_delta=le);g["pass"]=g["pass"] and max(ep+le)<=1e-6;details[key]=g
    q["retimed_geometry"]=details;q["calibration_gates"]["retimed_exact_swept_geometry"]=all(x["pass"] for x in details.values())
    q["numerical_pass"]=all(q["calibration_gates"].values());write(ROOT/"behaviour_qc.json",q);manifest()

def manifest():
    # Geometry/calibration terminal evidence has an independent checksum list;
    # reserve the final pilot SHA256SUMS name for a real native pilot.
    name="SHA256SUMS" if (ROOT/"interview.mp4").exists() else "evidence_SHA256SUMS"
    (ROOT/name).write_text("".join(sha(f)+"  "+str(f)+"\n" for f in sorted(ROOT.rglob("*")) if f.is_file() and f.name not in ("SHA256SUMS","evidence_SHA256SUMS") and "independent" not in f.relative_to(ROOT).parts and f.name!="terminal_report.json"))
def main():
    a=argparse.ArgumentParser();a.add_argument("command",choices=["plan","geometry","geometry-gate","calibration-chunk","calibration-gate","smoke","native","assemble","config","manifest"]);a.add_argument("--key");a.add_argument("--output",type=Path);a.add_argument("--inputs",type=Path);a.add_argument("--matrix",type=Path);v=a.parse_args()
    if v.command=="plan":plan()
    elif v.command=="geometry":geometry(v.key,v.output)
    elif v.command=="geometry-gate":geometry_gate(v.inputs)
    elif v.command=="calibration-chunk":calibration_chunk(v.key,v.matrix,v.output)
    elif v.command=="calibration-gate":calibration_gate(v.inputs)
    elif v.command=="smoke":smoke(v.matrix,v.output)
    elif v.command=="native":native(v.key,v.matrix,v.output)
    elif v.command=="assemble":assemble(v.inputs,v.matrix)
    elif v.command=="config":pilot.config()
    else:manifest()
if __name__=="__main__":main()
