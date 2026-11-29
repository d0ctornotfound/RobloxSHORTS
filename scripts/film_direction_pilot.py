"""Select, assemble and permanently publish only the authorized director pilot.
The full-film lane is not invoked and cannot be released by this program.
"""
import argparse,json,os,subprocess,hashlib
from pathlib import Path
from shutil import copytree,copy2
from film_timeline import compile_tasks,read,write,check_video,sha,run
from film_qc import flow_report, evaluate

def tasks(c):
    ids={s for g in c["pilot_groups"] for s in g["shots"]}
    result=[t for t in compile_tasks(c) if t["shot"] in ids]
    assert result and all("reuse" not in t for t in result)
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("--config",required=True);p.add_argument("command",choices=["matrix","assemble"]);p.add_argument("--chunks",default="/tmp/film-chunks");a=p.parse_args();c=read(a.config);ts=tasks(c)
    if a.command=="matrix":
        print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in ts]},separators=(",",":")));return
    out=Path(c["output_dir"]);out.mkdir(parents=True,exist_ok=True);chunks=Path(a.chunks)
    if chunks.exists():copytree(chunks,out/"chunks",dirs_exist_ok=True)
    plan=read(c["plan"]);baseline=Path(c["pilot_baseline"]) if c.get("pilot_baseline") else None
    group_baselines=c.get("pilot_group_baselines",{})
    before_label=c.get("pilot_before_label","round5");after_label=c.get("pilot_after_label","round6")
    if c.get("pilot_baseline_sha256"):assert sha(baseline)==c["pilot_baseline_sha256"]
    report={"run_id":os.environ.get("GITHUB_RUN_ID"),"source_commit":os.environ.get("GITHUB_SHA"),"baseline":group_baselines if group_baselines else str(baseline),"groups":{},"visual_review_required":True,"full_render_authorized":False}
    for group in c["pilot_groups"]:
        name=group["name"];selected=[t for t in ts if t["shot"] in group["shots"]];rows={};clips=[];missing=[];quality={}
        for t in selected:
            d=chunks/t["key"]
            if not (d/"clip.mp4").exists() or not (d/"manifest.json").exists():missing.append(t["key"]);continue
            m=read(d/"manifest.json");n=t["end"]-t["start"];check_video(d/"clip.mp4",n)
            assert [x["frame"] for x in m["rendered"]]==list(range(t["start"],t["end"]))
            assert m["engine"]=="EEVEE" and m["denoising"] is False and m["render_sampling_hz"]==30
            rows.setdefault(t["shot"],[]).extend(m["rows"]);clips.append(d/"clip.mp4")
        g={"missing_chunks":missing,"shots":{}}
        source=group_baselines.get(name)
        before=Path(source["path"]) if source else baseline
        before_start=selected[0]["start"] if source else 0
        if source:
            assert sha(before)==source["sha256"]
            check_video(before,selected[-1]["end"]-before_start)
        for sid in group["shots"]:
            st=next(s for s in plan["shots"] if s["id"]==sid);start=round(st["edit_in"]*30);end=round(st["edit_out"]*30)
            rs=rows.get(sid,[]);flow=flow_report(rs,expected_frames=end-start)
            shot_tasks=[t for t in selected if t["shot"]==sid]
            manifests=[read(chunks/t["key"]/"manifest.json") for t in shot_tasks if (chunks/t["key"]/"manifest.json").is_file()]
            dark=max((r["near_black_percent"] for m in manifests for r in m["rendered"]),default=None)
            walks=[m["extra"]["walk"] for m in manifests if m.get("extra",{}).get("walk",{}).get("complete_unit")]
            gait_ok=all(w["metrics"]["pass"] and w["metrics"]["backward_frames"]==0 and w["metrics"]["stance_velocity_rms"]<=.03 and w["final_contact_error"]<=.05 and (w["final_plant"] if w.get("end_mode","stop")=="stop" else w.get("end_mode")=="moving_cut" and w.get("last_support") in (0,1) and w.get("last_forward_speed",0)>0) for w in walks) if walks else None
            face_blocks={cid:max(x["actor_qc"][cid]["face_external"]["blocked"] for x in rs if cid in x["actor_qc"]) for cid in sorted({cid for x in rs for cid in x["actor_qc"]})}
            g["shots"][sid]={"start":start,"end":end,"direction":flow,"external_face_ray_blocks_max":face_blocks,"native_near_black_max_percent":dark,"walk_evidence":walks,"gait_gate":gait_ok}
            if c.get("idle_profile"):g["shots"][sid]["geometry_measurements"]=evaluate(rs,c.get("qc_rules",{}).get(sid,[]))
            if before is not None and before.is_file():
                for label,k in (("first",start),("middle",(start+end)//2),("last",end-1)):
                    path=out/f"{sid}_{before_label}_{label}.png"
                    run(["ffmpeg","-y","-v","error","-i",str(before),"-vf",f"select=eq(n\\,{k-before_start})","-frames:v","1",str(path)])
        if not missing:
            concat=out/(name+"_concat.txt");concat.write_text("".join("file '"+str(p.resolve())+"'\n" for p in clips))
            start=selected[0]["start"];end=selected[-1]["end"];film=out/(name+".mp4")
            run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-ss",str(start/30),"-i",plan["narration_audio"],"-map","0:v:0","-map","1:a:0","-t",str((end-start)/30),"-c:v","libx264","-crf","18","-pix_fmt","yuv420p","-c:a","aac",str(film)])
            check_video(film,end-start);g.update({"clip":str(film),"frames":end-start,"sha256":sha(film)})
            for sid,q in g["shots"].items():
                for label,k in (("first",q["start"]),("middle",(q["start"]+q["end"])//2),("last",q["end"]-1)):
                    run(["ffmpeg","-y","-v","error","-i",str(film),"-vf",f"select=eq(n\\,{k-start})","-frames:v","1",str(out/f"{sid}_{after_label}_{label}.png")])
        if c.get("idle_profile") and not missing:
            for sid in group["shots"]:
                for label in ("first","middle","last"):
                    run(["ffmpeg","-y","-v","error","-i",str(out/f"{sid}_{before_label}_{label}.png"),"-i",str(out/f"{sid}_{after_label}_{label}.png"),"-filter_complex","hstack=inputs=2","-frames:v","1",str(out/f"{sid}_pair_{label}.png")])
        report["groups"][name]=g
    report["numerical_pass"]=all(not g["missing_chunks"] and all(s["direction"]["status"]=="numeric_pass" and all(v==0 for v in s["external_face_ray_blocks_max"].values()) and s["native_near_black_max_percent"] is not None and s["native_near_black_max_percent"]<=2 and s["gait_gate"] is not False for s in g["shots"].values()) for g in report["groups"].values())
    if c.get("idle_profile")=="calm_film_v2":
        from film_idle import PROFILES
        a,b=PROFILES["calm_film_v1"],PROFILES["calm_film_v2"]
        fields=[("Torso breathing","torso_breath_rad"),("Torso sway","torso_sway_rad"),("Head breathing","head_breath_rad"),("Head sway","head_sway_rad"),("Head glance","head_glance_rad"),("Background pitch","background_pitch_rad"),("Background yaw","background_yaw_rad")]
        import math
        table=["# Applied idle profile — Round 7b","", "| Parameter | Round 7 v1 | Round 7b v2 |","|---|---:|---:|"]
        table += [f"| {label} (degrees) | {math.degrees(a[key]):.3f} | {math.degrees(b[key]):.3f} |" for label,key in fields]
        table += ["| Breathing (Hz) | 0.25 | 0.18 |","| Sway (Hz) | 0.15 | 0.10 |","| Glance intervals (s) | 3–6 | 5–9 |","| Glance duration (s) | 1.2 | 1.2 |","| Continuous background oscillation | Off | Off |","","Configured component amplitudes, not combined observed rotation. Blinking and authored action tracks unchanged. Seated/contact idle head-only; active performers receive no overlay."]
        (out/"idle_profile.md").write_text("\n".join(table)+"\n")
        write(out/"idle_profiles.json",{"before":a,"after":b})
    write(out/"pilot_qc.json",report)
    with Path(c["review_path"]).open("a") as f:
        f.write("\n## "+after_label.title()+" direction pilot run "+str(report["run_id"])+"\n")
        if c.get("idle_profile"):
            f.write("Action-only metrics (active transitions only; intentional stillness excluded):\n")
            for g in report["groups"].values():
                for sid,q in g["shots"].items():
                    d=q["direction"];p=d.get("actors",{}).get(d.get("principal")) or {};f.write(f"- {sid}: coverage={p.get('action_coverage')}, longest freeze s={p.get('longest_action_freeze_s')}, states={p.get('state_frames')}, profile={d.get('idle_profile')}\n")
        f.write("Pilot numerical pass: "+str(report["numerical_pass"])+". Actual visual/playback inspection still mandatory; full-film pass not authorized. Evidence: "+str(out/"pilot_qc.json")+"\n")
    paths=[p for p in sorted(out.rglob("*")) if p.is_file() and p.name!="SHA256SUMS"]
    (out/"SHA256SUMS").write_text("".join(sha(p)+"  "+str(p)+"\n" for p in paths))
    with Path(c["inventory_path"]).open("a") as f:f.write("\n"+after_label.title()+" pilot evidence:\n"+"\n".join(str(p) for p in paths+[out/"SHA256SUMS"])+"\n")
if __name__=="__main__":main()
