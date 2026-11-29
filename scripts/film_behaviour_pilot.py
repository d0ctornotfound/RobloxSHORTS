"""Round 8 pilot only. Measure native held poses, cut timing and camera stability."""
import argparse, json, os, subprocess, math
from pathlib import Path
from shutil import copytree
from film_timeline import read,write,check_video,sha,run
from film_direction_pilot import tasks
from film_behaviour import validate
def delta(a,b):return max((abs(x-y) for x,y in zip(a,b)),default=0)
def flat(v):return [x for p in v for x in p]
def metrics(rows,stage,start,end):
    b=stage["behaviour"];n=end-start;validate(b,n)
    out={"start":start,"end":end,"frames":len(rows),"angle":b["angle"],"cut_cue":b["cut_cue"],"alignment":b["cut_alignment"],"actors":{}}
    if len(rows)!=n:return {**out,"pass":False,"missing_frames":n-len(rows)}
    assert [r["frame"] for r in rows]==list(range(start,end))
    cams=[r["behaviour"]["camera"] for r in rows]
    out["camera_matrix_max_delta"]=max(delta(x["matrix"],cams[0]["matrix"]) for x in cams)
    out["camera_lens_max_delta"]=max(abs(x["lens"]-cams[0]["lens"]) for x in cams)
    for cid,a in b["actors"].items():
        rr=[r["behaviour"]["actors"][cid] for r in rows]
        runs=[];within=0;motion=0;unexpected=0
        for i,x in enumerate(rr):
            if i==0 or x["hold_start"]!=rr[i-1]["hold_start"]:
                runs.append({"start_frame":start+i,"frames":1,"pose":x["pose_name"],"expression":x["expression"],"cue":x["cue"]})
            else:runs[-1]["frames"]+=1
            if i:
                d=delta(flat(x["render_pose"]),flat(rr[i-1]["render_pose"]))
                motion+=d>1e-4
                if x["hold_start"]==rr[i-1]["hold_start"]:
                    within=max(within,d);unexpected+=d>1e-4
        for h in runs:h["seconds"]=h["frames"]/30
        q={"state":a["state"],"holds":runs,"within_hold_max_world_delta":within,"unexpected_moving_intervals":unexpected,"moving_intervals":motion,"pointed_reactions":len(runs)-1 if a["state"]!="PERFORMING" else None,"max_breath_rad":max(abs(x["breath_rad"]) for x in rr)}
        q["pass"]=unexpected==0 and (all(15<=h["frames"]<=90 for h in runs) if a["state"]=="PERFORMING" else len(runs)<=2)
        out["actors"][cid]=q
    principal=b["principal"];f=[r["direction"]["actors"][principal] for r in rows]
    out["speaker_face_height_min"]=min(x["face_height"] for x in f)
    out["speaker_face_height_max"]=max(x["face_height"] for x in f)
    out["speaker_face_safe_all"]=all(x["face_safe"] for x in f)
    out["speaker_facing_min"]=min(x["face_facing_dot"] for x in f)
    out["speaker_external_ray_blocks_max"]=max(r["actor_qc"][principal]["face_external"]["blocked"] for r in rows)
    out["listener_face_safe_all"]=all(r["direction"]["actors"][cid]["face_safe"] for r in rows for cid,a in b["actors"].items() if a["state"]=="LISTENING")
    out["well_visible_frames"]=sum(bool(r["direction"]["landmarks"]["well"]["pass"]) for r in rows)
    out["speaker_mcu_pass"]=b["angle"]=="geography_wide" or (.24<=out["speaker_face_height_min"] and out["speaker_face_height_max"]<=.60)
    out["pass"]=all(q["pass"] for q in out["actors"].values()) and out["camera_matrix_max_delta"]<=1e-6 and out["camera_lens_max_delta"]<=1e-6 and out["speaker_face_safe_all"] and out["speaker_mcu_pass"] and out["speaker_external_ray_blocks_max"]==0 and out["listener_face_safe_all"] and out["well_visible_frames"]==n
    return out
def main():
    a=argparse.ArgumentParser();a.add_argument("--config",required=True);a.add_argument("command",choices=["matrix","assemble"]);a.add_argument("--chunks",default="/tmp/film-chunks");v=a.parse_args();c=read(v.config);ts=tasks(c)
    assert {t["shot"] for t in ts}=={"sh%02d"%i for i in range(23,31)}
    for t in ts:validate(t["stage"]["behaviour"],t["unit_end"]-t["unit_start"])
    if v.command=="matrix":
        print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in ts]},separators=(",",":")));return
    out=Path(c["output_dir"]);out.mkdir(parents=True,exist_ok=True);chunks=Path(v.chunks);copytree(chunks,out/"chunks",dirs_exist_ok=True)
    rows={};stages={};clips=[];missing=[];dark=[]
    for t in ts:
        d=chunks/t["key"]; key=(t["shot"],t["unit_start"],t["unit_end"]);stages[key]=t["stage"]
        if not (d/"clip.mp4").is_file() or not (d/"manifest.json").is_file():missing.append(t["key"]);continue
        m=read(d/"manifest.json");n=t["end"]-t["start"];check_video(d/"clip.mp4",n)
        assert m["engine"]=="EEVEE" and m["denoising"] is False and m["render_sampling_hz"]==30 and [x["frame"] for x in m["rendered"]]==list(range(t["start"],t["end"]))
        assert len(read(d/"source_hashes.json"))==n
        rows.setdefault(key,[]).extend(m["rows"]);clips.append(d/"clip.mp4");dark.extend(x["near_black_percent"] for x in m["rendered"])
    segments=[{"shot":k[0],**metrics(rows.get(k,[]),s,k[1],k[2])} for k,s in stages.items()]
    start,end=ts[0]["start"],ts[-1]["end"];n=end-start
    report={"run_id":os.environ.get("GITHUB_RUN_ID"),"source_commit":os.environ.get("GITHUB_SHA"),"missing_chunks":missing,"start_frame":start,"end_frame":end,"expected_frames":n,"rendered_frames":sum(len(x) for x in rows.values()),"shots":segments,"cut_count":len(segments)-1,"mean_shot_seconds":n/30/len(segments),"sentence_onset_cuts":sum(x["alignment"]=="sentence_onset" for x in segments),"provisional_internal_cuts":sum(x["alignment"]!="sentence_onset" for x in segments),"background_actor_samples":sum(len(rows.get(k,[]))*sum(a["state"]=="BACKGROUND" for a in s["behaviour"]["actors"].values()) for k,s in stages.items()),"native_near_black_max_percent":max(dark,default=None),"visual_review_required":True,"full_render_authorized":False}
    report["numerical_pass"]=not missing and all(x["pass"] for x in segments) and max(dark,default=100)<=2
    if not missing:
        concat=out/"concat.txt";concat.write_text("".join("file '"+str(x.resolve())+"'\n" for x in clips));film=out/"interview.mp4";plan=read(c["plan"])
        run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-ss",str(start/30),"-i",plan["narration_audio"],"-map","0:v:0","-map","1:a:0","-t",str(n/30),"-c:v","libx264","-crf","18","-pix_fmt","yuv420p","-c:a","aac",str(film)])
        check_video(film,n);report.update(clip=str(film),sha256=sha(film))
        from PIL import Image,ImageDraw
        sheet=Image.new("RGB",(5*216,math.ceil(len(segments)*3/5)*410),(28,28,28));draw=ImageDraw.Draw(sheet)
        for i,s in enumerate(segments):
            for j,k in enumerate((s["start"],(s["start"]+s["end"])//2,s["end"]-1)):
                path=out/f"{s['shot']}_{k}.png";run(["ffmpeg","-y","-v","error","-i",str(film),"-vf",f"select=eq(n\\,{k-start})","-frames:v","1",str(path)])
                im=Image.open(path).convert("RGB").resize((216,384));idx=i*3+j;xx=idx%5*216;yy=idx//5*410;sheet.paste(im,(xx,yy));draw.text((xx+4,yy+386),f"{s['shot']} / {k/30:.2f}s",fill="white")
        sheet.save(out/"frame_sheet.png")
    write(out/"behaviour_qc.json",report)
    with Path(c["review_path"]).open("a") as f:f.write("\nRound 8 native behaviour pilot run "+str(report["run_id"])+": "+str(report["numerical_pass"])+". Measured report: "+str(out/"behaviour_qc.json")+". Supervisor playback required. No full render.\n")
    paths=[x for x in sorted(out.rglob("*")) if x.is_file() and x.name!="SHA256SUMS"];(out/"SHA256SUMS").write_text("".join(sha(x)+"  "+str(x)+"\n" for x in paths))
    with Path(c["inventory_path"]).open("a") as f:f.write("\nRound 8 pilot evidence:\n"+"\n".join(str(x) for x in paths+[out/"SHA256SUMS"])+"\n")
if __name__=="__main__":main()
