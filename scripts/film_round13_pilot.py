"""Saying Hi Round 13 pilot coordinator. Camera-only; no full-film path."""
import argparse,copy,json,os,subprocess,sys
from pathlib import Path
from film_timeline import read,write,sha,chunk
from film_direction_pilot import tasks
from film_composition_preflight import motion_lock
from film_interaction_preflight_v19 import assess,gate

ROOT=Path("assets/saying_hi_review/round13_pilot")
POLICY=Path("stories/saying_hi_round13_camera.json")
BASE=Path("stories/saying_hi_round12_pilot.json")
CONFIG=Path("/tmp/round13-config.json")

def config():
    c=read(BASE)
    c["output_dir"]=str(ROOT)
    c["review_path"]=str(ROOT/"review_log.md")
    c["inventory_path"]=str(ROOT/"inventory.md")
    write(CONFIG,c);return c

def baseline():
    p=read(POLICY);assert p["pilot_only"] and not p["full_film_render_authorized"]
    assert p["gate_clarification"]["head_to_partner_min"]==.72 and p["gate_clarification"]["body_to_partner_min"]==.94
    assert p["gate_clarification"]["paired_profile_wide_face_to_camera_min"]==.12 and p["gate_clarification"]["focused_ots_single_face_to_camera_min"]==.35
    f=Path(p["baseline_matrix"]);assert sha(f)==p["baseline_matrix_sha256"]
    a=[json.loads(t["task"]) for t in read(f)["include"]]
    b=tasks(read(BASE));assert len(a)==len(b) and sum(t["end"]-t["start"] for t in a)==479
    assert [i for t in a for i in range(t["start"],t["end"])]==list(range(1609,2088))
    for x,y in zip(a,b):
        assert {k:v for k,v in x.items() if k!="stage"}=={k:v for k,v in y.items() if k!="stage"}
        assert x["stage"]["behaviour"]["actors"]==y["stage"]["behaviour"]["actors"]
        assert x["stage"].get("actions")==y["stage"].get("actions")
    return p,a

def unitkey(t):return f'{t["shot"]}-{t["unit_start"]}'
def units(a):return {unitkey(t):t for t in reversed(a)}
def motion_candidates(style,sign):
    pairs=[(.065,.42),(.04,.38),(.02,.32),(0.,.40),(0.,.26),(0.,.16)] if style=="push" else [(0.,.46),(0.,.36),(.025,.32),(0.,.25),(0.,.16),(0.,.12)]
    return [dict(log_scale_rate_per_second=r,truck_nominal_px_per_frame=v,direction=sign) for r,v in pairs]
def run(cmd):subprocess.run(cmd,check=True)
def plan():
    c=config();p,a=baseline();classes=motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    keys=list(dict.fromkeys(unitkey(t) for t in a));assert len(keys)==len(classes)==11
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        for name,value in (("units",json.dumps({"include":[{"key":k} for k in keys]},separators=(",",":"))),("chunks",json.dumps({"include":[{"key":t["key"]} for t in a]},separators=(",",":"))),("map_url",c["map"]["url"]),("map_blob",c["map"]["git_blob"])):
            f.write(name+"="+value+"\n")
def preflight(key,out,repair=False,bounded=False):
    c=config();policy,a=baseline();t=copy.deepcopy(units(a)[key]);t["key"]=key;t["start"]=t["unit_start"];t["end"]=t["unit_end"]
    b=t["stage"]["behaviour"];p=b["composition"];seed=p.pop("locked_camera")
    p["round13_camera_seed"]=seed
    p["round13_search"]=copy.deepcopy(policy["search"])
    style=policy["shot_styles"][key]
    p["round13_search"].update(prefer_push=style=="push",motion_candidates=motion_candidates(style,b["drift_sign"]))
    p["sequence_fit"]=True
    out.mkdir(parents=True,exist_ok=True)
    if repair:
        assert key in policy["targeted_repair"]["targets"]
        p["round13_search"].update(targeted_repair=True,require_landmark=key in policy["targeted_repair"]["require_landmark"])
        os.environ["R13_CAMERA_DIAGNOSTICS"]=str(out/"native_finalists.jsonl")
    if bounded:
        assert repair and key==policy["bounded_focal_repair"]["key"]
        p["round13_search"]["bounded_focal_region"]=policy["bounded_focal_repair"]["region"]
    write(out/"input_task.json",t)
    with (out/"render.log").open("w") as log:
        subprocess.run(["timeout","--kill-after=20s","42m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",str(CONFIG),"--task",json.dumps(t),"--map","/tmp/film-map.gltf","--output",str(out),"--preflight"],stdout=log,stderr=subprocess.STDOUT,check=True)
    m=read(out/"manifest.json");assert m["preflight_only"] and m["engine"]=="EEVEE" and not m["denoising"] and m["render_sampling_hz"]==30
    assert [r["frame"] for r in m["rows"]]==list(range(t["start"],t["end"]))
    assert [r["frame"] for r in m["rendered"]]==[t["start"],(t["start"]+t["end"])//2,t["end"]-1]
    q=assess(m,m["task"])
    q["camera_fit"]=m["rows"][0]["composition"]["camera_fit"]
    q["camera_path"]=m["task"]["stage"]["behaviour"]["camera_path"]
    q["still_sha256"]={f.name:sha(f) for f in sorted(out.glob("frame_*.png"))}
    assert len(q["still_sha256"])==3
    write(out/"selection.json",q)
    if repair:
        assert q["pass"] and q["landmark_recognition_proxy_pass"], "targeted candidate fails unchanged native acceptance or landmark restoration"
def selected_task(base,m):
    # Whitelist camera-only fields. All other data comes byte-for-byte
    # from the pinned iteration-36 task, not the search renderer.
    t=copy.deepcopy(base);b=t["stage"]["behaviour"];p=b["composition"]
    b2=m["task"]["stage"]["behaviour"];p2=b2["composition"]
    assert b["actors"]==b2["actors"] and t["stage"].get("actions")==m["task"]["stage"].get("actions")
    assert all(p[k]==p2[k] for k in ("pair","marks","root_yaws","interaction_axis","interaction_mode","class"))
    b["camera_path"]=b2["camera_path"]
    p["locked_camera"]=p2["locked_camera"];p["static_roll_deg"]=p2["static_roll_deg"]
    assert p["locked_camera"]==m["rows"][0]["composition"]["camera_fit"]
    assert p["locked_camera"]["round13_focal_certificate"].startswith("exact native")
    return t

def gate_run(inputs):
    c=config();policy,a=baseline();keys=list(dict.fromkeys(unitkey(t) for t in a))
    dest=ROOT/"preflight";dest.mkdir(parents=True,exist_ok=True)
    from PIL import Image,ImageDraw
    sheet=Image.new("RGB",(6*180,6*342),(25,25,25));draw=ImageDraw.Draw(sheet)
    qs=[];chosen={};failed={}
    for i,k in enumerate(keys):
        d=inputs/("r13-preflight-"+k)
        if not (d/"selection.json").is_file():
            failed[k]="no completed native selection"
            if (d/"render.log").is_file():
                (dest/(k+".log")).write_text((d/"render.log").read_text(errors="replace")[-24000:])
            continue
        q=read(d/"selection.json");m=read(d/"manifest.json")
        # Reassess actual geometry, rather than trusting summary flags.
        v=assess(m,m["task"])
        assert all(q[x]==v[x] for x in v)
        for j,(name,digest) in enumerate(q["still_sha256"].items()):
            f=d/name;assert sha(f)==digest
            im=Image.open(f).convert("RGB");assert im.size==(540,960)
            n=i*3+j;x=n%6*180;y=n//6*342;sheet.paste(im.resize((180,320)),(x,y));draw.text((x+3,y+322),k+" "+name[6:11],fill="white")
        qs.append(q);chosen[k]=m
        if not q["pass"] or not q["physical_clearance_all_frames"]:failed[k]="native composition gate failed"
    classes=motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    g=gate(qs,classes);g["all_individual_pass"]=len(qs)==11 and all(q["pass"] for q in qs)
    success=all(g.values()) and not failed
    report={"run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["GITHUB_SHA"],"pass":success,"gates":g,"failed":failed,"selections":qs,"full_film_render_authorized":False}
    write(dest/"composition_preflight.json",report);sheet.save(dest/"frame_sheet.png")
    if success:
        matrix={"include":[{"key":t["key"],"task":json.dumps(selected_task(t,chosen[unitkey(t)]),separators=(",",":"))} for t in a]}
        write(dest/"matrix.json",matrix)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("pass="+str(success).lower()+"\n")
    print("ROUND13_PREFLIGHT",success,g,failed,flush=True)
def task_from(key,matrix):
    return next(json.loads(t["task"]) for t in read(matrix)["include"] if t["key"]==key)
def smoke(matrix,out):
    c=config();t=task_from("sh25-1677",matrix);t["end"]=t["start"]+1
    out.mkdir(parents=True,exist_ok=True)
    run(["timeout","--kill-after=20s","11m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",str(CONFIG),"--task",json.dumps(t),"--map","/tmp/film-map.gltf","--output",str(out)])
    m=read(out/"manifest.json");assert len(m["rows"])==len(m["rendered"])==1
    from PIL import Image
    assert Image.open(out/"frame_01677.png").size==(540,960)
    assert m["engine"]=="EEVEE" and not m["denoising"] and m["render_sampling_hz"]==30
    row=m["rows"][0];p=t["stage"]["behaviour"]["composition"];h,l=p["pair"]
    faces={k:row["direction"]["actors"][k]["face_height"] for k in (h,l)}
    assert min(faces.values())>=.18 and min(faces.values())/max(faces.values())>=.67
    assert row["direction"]["actors"][h]["face_facing_dot"]>=.35
    assert row["interaction"]["pass"] and all(v["safe"] for v in row["interaction"]["head_bounds"].values())
    assert row["interaction"]["physical_clearance"]["pass"] and row["composition"]["backdrop"]["pass"]
    assert all(row["actor_qc"][k]["face_external"]["blocked"]==0 for k in (h,l))
    assert row["actor_qc"][h]["face_all"]["visible_fraction"]>=.72
    assert row["composition"]["camera_fit"]["readable_feasibility_max_lens_ratio"]>=1.
    assert m["rendered"][0]["near_black_percent"]<=2
    write(out/"smoke_qc.json",{"pass":True,"run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["GITHUB_SHA"],"frame":1677,"face_heights":faces,"camera_face_dots":{k:row["direction"]["actors"][k]["face_facing_dot"] for k in (h,l)},"focal_ratio":row["composition"]["camera_fit"]["readable_feasibility_max_lens_ratio"],"physical_clearance":True,"render":m["rendered"][0]})
def native(key,matrix,out):
    c=config();t=task_from(key,matrix);assert t["stage"]["behaviour"]["camera_path"]
    chunk(c,t,str(CONFIG),out,"/tmp/film-map.gltf")
def assemble(chunks,matrix):
    c=config();_,a=baseline();ROOT.mkdir(parents=True,exist_ok=True)
    for t in a:
        d=chunks/t["key"];m=read(d/"manifest.json");expected=task_from(t["key"],matrix)
        assert m["task"]["stage"]["behaviour"]["camera_path"]==expected["stage"]["behaviour"]["camera_path"]
        assert m["task"]["stage"]["behaviour"]["composition"]["locked_camera"]==expected["stage"]["behaviour"]["composition"]["locked_camera"]
        assert m["task"]["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
        assert m["task"]["stage"].get("actions")==t["stage"].get("actions")
    run([sys.executable,"scripts/film_behaviour_round12.py","--config",str(CONFIG),"assemble","--chunks",str(chunks)])
    q=read(ROOT/"behaviour_qc.json")
    assert q["rendered_frames"]==479 and not q["missing_chunks"]
    q["round"]=13;q["gate_definition"]="unchanged Round 12 assessment, clarification A"
    q["calibration_gates"]["near_still"]=q["decoded_motion"]["near_still_target_pass"]
    q["calibration_gates"]["global_large_shift"]=q["decoded_motion"]["global_shift_gt_1px_target_pass"]
    q["calibration_gates"]["all_individual_compositions"]=len(q["interaction_qc"])==11 and all(x["pass"] for x in q["interaction_qc"])
    q["calibration_gates"]["distinct_native_pixels"]=q["duplicate_source_pixel_hashes"]==0
    q["numerical_pass"]=all(q["calibration_gates"].values())
    q["camera_paths"]={unitkey(t):task_from(t["key"],matrix)["stage"]["behaviour"]["camera_path"] for t in a}
    write(ROOT/"behaviour_qc.json",q)
    (ROOT/"SHA256SUMS").write_text("".join(sha(f)+"  "+str(f)+"\n" for f in sorted(ROOT.rglob("*")) if f.is_file() and f!=ROOT/"SHA256SUMS" and "independent" not in f.relative_to(ROOT).parts))
def main():
    p=argparse.ArgumentParser();p.add_argument("command",choices=["plan","preflight","gate","smoke","native","assemble","config"]);p.add_argument("--key");p.add_argument("--output",type=Path);p.add_argument("--inputs",type=Path);p.add_argument("--matrix",type=Path);a=p.parse_args()
    if a.command=="plan":plan()
    elif a.command=="preflight":preflight(a.key,a.output)
    elif a.command=="gate":gate_run(a.inputs)
    elif a.command=="smoke":smoke(a.matrix,a.output)
    elif a.command=="native":native(a.key,a.matrix,a.output)
    elif a.command=="assemble":assemble(a.inputs,a.matrix)
    else:config()
if __name__=="__main__":main()
