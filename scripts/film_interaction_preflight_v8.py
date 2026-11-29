"""Round 12 role-aware native still gate. Preserve all unsuccessful trials."""
import argparse,collections,copy,json,subprocess,shutil
from pathlib import Path
from film_timeline import read,write,sha
from film_composition_preflight import units,motion_lock
from film_direction_pilot import tasks
from film_interaction import stage_pair,stage_pair_v6,stage_pair_v7,stage_pair_v8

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
        oldroot=Path("assets/saying_hi_review/round12_pilot/preflight/iteration7")/("composition-"+t["key"])
        old=read(oldroot/"selection.json") if (oldroot/"selection.json").exists() else {"trials":[],"selected":None}
        sel=old.get("selected")
        # Retain a previous native proof only if it passed the full-frame gate.
        # Copy the immutable selected trial, including its hashes and manifest.
        if sel and sel["pass"] and sel.get("physical_clearance_all_frames") and (sel["mode"].endswith("single") or sel["landmark_recognition_proxy_pass"]):
            src=oldroot/f'trial-{sel["trial"]}'
            if src.exists():
                shutil.copytree(src,out/src.name,dirs_exist_ok=True)
                q=copy.deepcopy(sel);q["reused_from"]=str(src)
                write(out/"selection.json",{"key":t["key"],"trials":[q],"selected":q});return
        # Preserve previously successful physical placements as alternatives.
        # A new seated trial is preferred for geometrically infeasible pairs.
        prior=[x for x in old["trials"] if x.get("task") and x.get("physical_clearance_all_frames") and x.get("full_head_safe")]
        prior.sort(key=lambda x:(not x["framing_pass"],sum(v["external_max"] for v in x["faces"].values()),-min(x["own_face_visible_min"].values())))
        prior=prior[:2]
        for i in range(16+len(prior)):
            if i<16:
                u=stage_pair_v8(t,i)
            else:
                u=copy.deepcopy(prior[i-16]["task"]);pol=u["stage"]["behaviour"]["composition"];pol["trial"]=i
                pol.pop("locked_camera",None)
                pol["sequence_fit"]=True;pol["fit_version"]=7
            d=out/f"trial-{i}";d.mkdir(exist_ok=True)
            with (d/"render.log").open("w") as f:
                proc=subprocess.run(["timeout","--kill-after=20s","12m","blender","-b","--python-exit-code","1","--python","scripts/render_film_unit.py","--","--config",a.config,"--task",json.dumps(u),"--map",a.map,"--output",str(d),"--preflight"],stdout=f,stderr=subprocess.STDOUT)
            if proc.returncode or not (d/"manifest.json").exists():
                rejection=next((line.split("R12_PHYSICAL_REJECT ",1)[1] for line in (d/"render.log").read_text(errors="replace").splitlines() if line.startswith("R12_PHYSICAL_REJECT ")),None)
                focal=next((line.split("R12_FOCAL_REJECT ",1)[1] for line in (d/"render.log").read_text(errors="replace").splitlines() if line.startswith("R12_FOCAL_REJECT ")),None)
                trials.append({"trial":i,"error":"physical precheck failed" if rejection else "focal envelope infeasible" if focal else "native preflight failed","physical_precheck":json.loads(rejection) if rejection else None,"focal_precheck":json.loads(focal) if focal else None,"returncode":proc.returncode});continue
            m=read(d/"manifest.json");assert len(m["rows"])==t["end"]-t["start"] and len(m["rendered"])==3
            q=assess(m,u);q["still_sha256"]={x.name:sha(x) for x in d.glob("frame_*.png")};assert len(q["still_sha256"])==3
            q["task"]=m["task"];q["camera_fit"]=m["rows"][0]["composition"]["camera_fit"];trials.append(q)
            if q["pass"] and (q["landmark_recognition_proxy_pass"] or q["mode"].endswith("single")):break
        # A prior all-frame composition pass remains a valid exact candidate,
        # even when no landmark was visible. The aggregate 6/11 landmark gate
        # still decides release, and new passing landmark trials take priority.
        if sel and sel["pass"] and sel.get("physical_clearance_all_frames"):
            src=oldroot/f'trial-{sel["trial"]}';dest=out/"trial-98"
            if src.exists():
                shutil.copytree(src,dest,dirs_exist_ok=True)
                q=copy.deepcopy(sel);q.update(trial=98,reused_from=str(src))
                trials.append(q)
        valid=[x for x in trials if "task" in x]
        best=min(valid,key=lambda x:(not x["pass"],not x["framing_pass"],not x["landmark_recognition_proxy_pass"],not x.get("full_head_safe",False),not x.get("self_clear",False),sum(v["external_max"] for v in x["faces"].values()),-sum(s["screen"]["coverage"] for s in x["landmark_samples"]))) if valid else None
        if best is None and sel:
            # Preserve a valid prior failed selection as explicit fallback,
            # never count it as all-frame or as a new passing result.
            src=oldroot/f'trial-{sel["trial"]}';dest=out/"trial-99"
            if src.exists():
                shutil.copytree(src,dest,dirs_exist_ok=True)
                best=copy.deepcopy(sel);best.update(trial=99,reused_from=str(src),pass_=False,physical_clearance_all_frames=False)
                best["pass"]=False;best["framing_pass"]=False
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
