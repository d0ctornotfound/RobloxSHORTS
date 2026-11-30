"""Round 11 pilot only: native action contrast and decoded motion metrics."""
import argparse, json, os, subprocess, math
from pathlib import Path
from shutil import copytree
from film_timeline import read,write,check_video,sha,run
from film_direction_pilot import tasks
from film_behaviour import validate
import statistics
def delta(a,b):return max((abs(x-y) for x,y in zip(a,b)),default=0)
def flat(v):return [x for p in v for x in p]
def legacy_metrics(rows,stage,start,end):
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
def metrics(rows,stage,start,end):
    out=legacy_metrics(rows,stage,start,end)
    if len(rows)!=end-start:return out
    b=stage["behaviour"];n=end-start
    for cid,a in out["actors"].items():
        rr=[r["behaviour"]["actors"][cid] for r in rows]
        dif=[delta(flat(y["render_pose"]),flat(x["render_pose"])) for x,y in zip(rr,rr[1:])]
        a["mean_world_delta_per_frame"]=sum(dif)/max(1,len(dif))
        a["active_interval_fraction"]=sum(x>1e-4 for x in dif)/max(1,len(dif))
        if a["state"]=="PERFORMING":
            a["pass"]=a["active_interval_fraction"]>=.90
        else:
            a["pass"]=a["pointed_reactions"]<=1 and a["max_breath_rad"]<=.001 and a["unexpected_moving_intervals"]==0
            # Faint explicitly allowed breathing is measured separately, not counted as an authored reaction.
            if a["max_breath_rad"]>0:
                a["pass"]=a["pointed_reactions"]<=1 and a["max_breath_rad"]<=.001 and all(d<=.003 or x["hold_start"]!=y["hold_start"] for d,x,y in zip(dif,rr,rr[1:]))
    p=out["actors"][b["principal"]]["mean_world_delta_per_frame"]
    l=max((a["mean_world_delta_per_frame"] for a in out["actors"].values() if a["state"]!="PERFORMING"),default=0)
    out["performer_listener_world_motion_ratio"]=p/max(l,1e-8)
    out["contrast_pass"]=p>l and out["performer_listener_world_motion_ratio"]>=3
    out["speaker_mcu_pass"]=.24<=out["speaker_face_height_min"] and out["speaker_face_height_max"]<=.60
    out["listener_external_ray_blocks_max"]=max((r["actor_qc"][cid]["face_external"]["blocked"] for r in rows for cid,a in b["actors"].items() if a["state"]=="LISTENING"),default=0)
    cams=[r["behaviour"]["camera"] for r in rows]
    shifts=[]
    for x,y in zip(cams,cams[1:]):
        vals=[math.hypot(a[0]-b[0],a[1]-b[1]) for a,b in zip(x["static_probe_pixels"],y["static_probe_pixels"]) if a[2]>0 and b[2]>0 and 0<=a[0]<=180 and 0<=a[1]<=320 and 0<=b[0]<=180 and 0<=b[1]<=320]
        if vals:shifts.append(statistics.median(vals))
    out["camera_only_static_probe_shifts_px"]=shifts
    out["camera_only_static_probe_median_px"]=statistics.median(shifts) if shifts else None
    out["composition_class"]=b["composition"]["class"]
    out["composition_pose"]=b["actors"][b["principal"]]["composition_pose"]
    out["backdrop_pass_all"]=all(r["composition"]["backdrop"]["pass"] for r in rows)
    out["forbidden_backdrop_objects"]=sorted({x for r in rows for x in r["composition"]["backdrop"]["forbidden_objects"]})
    out["wide_identifiable"]=out["composition_class"]!="geography_wide" or out["well_visible_frames"]==n
    out["pass"]=all(a["pass"] for a in out["actors"].values()) and out["contrast_pass"] and out["speaker_mcu_pass"] and out["speaker_face_safe_all"] and out["speaker_external_ray_blocks_max"]==0 and out["listener_face_safe_all"] and out["listener_external_ray_blocks_max"]==0 and out["well_visible_frames"]==n and out["camera_matrix_max_delta"]>1e-6
    return out

def pixel_metrics(film,segments,start,n,return_pair_samples=False):
    import numpy as np
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(film),"-an","-vf","scale=180:320:flags=area,format=gray","-f","rawvideo","-"])
    f=np.frombuffer(raw,dtype=np.uint8).reshape((-1,320,180)).astype(np.float32)
    assert len(f)==n
    window=np.outer(np.hanning(320),np.hanning(180))
    def shift(a,b):
        a=(a-a.mean())*window;b=(b-b.mean())*window
        x=np.fft.rfft2(a);y=np.fft.rfft2(b);cross=x*np.conj(y);cross/=np.maximum(np.abs(cross),1e-9)
        z=np.fft.irfft2(cross,s=a.shape);iy,ix=np.unravel_index(np.argmax(z),z.shape)
        def sub(v0,v1,v2):
            den=v0-2*v1+v2
            return float(np.clip(.5*(v0-v2)/den,-.5,.5)) if abs(den)>1e-12 else 0.
        dy=(iy if iy<=160 else iy-320)+sub(z[(iy-1)%320,ix],z[iy,ix],z[(iy+1)%320,ix])
        dx=(ix if ix<=90 else ix-180)+sub(z[iy,(ix-1)%180],z[iy,ix],z[iy,(ix+1)%180])
        return float(np.hypot(dx,dy))
    all_diff=[];all_shift=[]
    for q in segments:
        a,b=q["start"]-start,q["end"]-start
        d=np.abs(f[a+1:b]-f[a:b-1]).mean(axis=(1,2));sh=[shift(x,y) for x,y in zip(f[a:b-1],f[a+1:b])]
        q["decoded_motion"]={"mean_frame_difference":float(d.mean()),"near_still_fraction_lt_0_5":float((d<.5).mean()),"global_shift_median_px":float(np.median(sh)),"global_shift_gt_1px_fraction":float(np.mean(np.array(sh)>1)),"within_shot_pairs":len(d)}
        if return_pair_samples:q["decoded_pair_samples"]={"diff":d.tolist(),"shift":sh}
        all_diff.extend(d.tolist());all_shift.extend(sh)
    d=np.array(all_diff);sh=np.array(all_shift)
    cuts=[q["start"]-start for q in segments[1:]]
    boundary=np.abs(f[1:]-f[:-1]).mean(axis=(1,2));detected=sorted((np.argsort(boundary)[-len(cuts):]+1).tolist())
    return {"resolution":[180,320],"grayscale":"ffmpeg area scale, gray","cuts_excluded":True,"within_shot_pairs":len(d),"mean_frame_difference":float(d.mean()),"near_still_threshold":.5,"near_still_fraction":float((d<.5).mean()),"global_phase_correlation_shift_median_px":float(np.median(sh)),"global_shift_gt_1px_fraction":float((sh>1).mean()),"frame_difference_target_pass":3<=float(d.mean())<=6,"camera_shift_target_pass":.1<=float(np.median(sh))<=.5,"global_shift_gt_1px_target_pass":float((sh>1).mean())<=.23,"near_still_target_pass":.02<=float((d<.5).mean())<=.15,"expected_cut_indices":cuts,"largest_pixel_changes_indices":detected,"cut_match_count":len(set(cuts)&set(detected)),"limitation":"Global phase correlation is a camera-shift proxy contaminated by moving foreground; actor contrast uses evaluated world-space landmarks independent of camera."}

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
        m=read(d/"manifest.json");stages[key]=m["task"]["stage"];n=t["end"]-t["start"];check_video(d/"clip.mp4",n)
        assert m["engine"]=="EEVEE" and m["denoising"] is False and m["render_sampling_hz"]==30 and [x["frame"] for x in m["rendered"]]==list(range(t["start"],t["end"]))
        assert len(read(d/"source_hashes.json"))==n
        rows.setdefault(key,[]).extend(m["rows"]);clips.append(d/"clip.mp4");dark.extend(x["near_black_percent"] for x in m["rendered"])
    segments=[{"shot":k[0],**metrics(rows.get(k,[]),s,k[1],k[2])} for k,s in stages.items()]
    start,end=ts[0]["start"],ts[-1]["end"];n=end-start
    report={"run_id":os.environ.get("GITHUB_RUN_ID"),"source_commit":os.environ.get("GITHUB_SHA"),"missing_chunks":missing,"start_frame":start,"end_frame":end,"expected_frames":n,"rendered_frames":sum(len(x) for x in rows.values()),"shots":segments,"cut_count":len(segments)-1,"mean_shot_seconds":n/30/len(segments),"sentence_onset_cuts":sum(x["alignment"]=="sentence_onset" for x in segments[1:]),"provisional_internal_cuts":sum(x["alignment"]!="sentence_onset" for x in segments),"background_actor_samples":sum(len(rows.get(k,[]))*sum(a["state"]=="BACKGROUND" for a in s["behaviour"]["actors"].values()) for k,s in stages.items()),"native_near_black_max_percent":max(dark,default=None),"visual_review_required":True,"full_render_authorized":False}
    report["numerical_pass"]=not missing and all(x["pass"] for x in segments) and max(dark,default=100)<=2
    if not missing:
        concat=out/"concat.txt";concat.write_text("".join("file '"+str(x.resolve())+"'\n" for x in clips));film=out/"interview.mp4";plan=read(c["plan"])
        run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-ss",str(start/30),"-i",plan["narration_audio"],"-map","0:v:0","-map","1:a:0","-t",str(n/30),"-c:v","libx264","-crf","18","-pix_fmt","yuv420p","-c:a","aac",str(film)])
        check_video(film,n);report.update(clip=str(film),sha256=sha(film))
        report["decoded_motion"]=pixel_metrics(film,segments,start,n)
        # Round 11 block-level explicit supervisor gates, no silent substitution.
        pairs=sum(x["frames"]-1 for x in segments)
        performer=[(x["frames"]-1,a) for x in segments for a in x["actors"].values() if a["state"]=="PERFORMING"]
        listener=[(x["frames"]-1,a) for x in segments for a in x["actors"].values() if a["state"]=="LISTENING"]
        avg=lambda data,key:sum(n*a[key] for n,a in data)/max(1,sum(n for n,a in data))
        pm=avg(performer,"mean_world_delta_per_frame");lm=avg(listener,"mean_world_delta_per_frame")
        camera_only=[v for x in segments for v in x["camera_only_static_probe_shifts_px"]]
        speaker_good=sum(x["speaker_mcu_pass"] and x["speaker_face_safe_all"] and x["speaker_external_ray_blocks_max"]==0 for x in segments)
        listener_good=sum(x["listener_face_safe_all"] and x["listener_external_ray_blocks_max"]==0 for x in segments)
        well=sum(x["well_visible_frames"] for x in segments)
        reactions=sum(a["pointed_reactions"] for _,a in listener)
        pa=avg(performer,"active_interval_fraction");la=avg(listener,"active_interval_fraction")
        report["calibration_summary"]={"performer_active_fraction":pa,"listener_active_fraction":la,"performer_mean_world_delta":pm,"listener_mean_world_delta":lm,"performer_listener_motion_ratio":pm/max(lm,1e-8),"pointed_reactions":reactions,"speaker_mcu_and_safe_compositions":speaker_good,"speaker_mcu_compositions":sum(x["speaker_mcu_pass"] for x in segments),"listener_safe_and_external_clear_compositions":listener_good,"well_visible_frames":well,"well_visible_fraction":well/n,"camera_only_static_probe_median_px":statistics.median(camera_only) if camera_only else None,"camera_only_measured_pairs":len(camera_only),"camera_only_method":"Same stationary world probes projected with evaluated camera transform, only probes visible in both frames; independent of performer motion. Global decoded phase correlation remains reference-comparable.","per_composition_all_gates_pass":sum(x["pass"] for x in segments)}
        m=report["decoded_motion"]
        gates={"frame_diff":m["frame_difference_target_pass"],"near_still":m["near_still_target_pass"],"global_shift":m["camera_shift_target_pass"],"global_large_shift":m["global_shift_gt_1px_target_pass"],"performer_active":pa>=.90,"contrast":pm/max(lm,1e-8)>=3 and all(x["contrast_pass"] for x in segments),"listener_budget":la<=.01 and reactions==3 and all(a["pass"] for _,a in listener),"speaker_scale_safe":speaker_good>=10 and all(x["speaker_mcu_pass"] for x in segments),"listener_occlusion":listener_good>=9,"well_majority":well>n/2,"darkness":max(dark,default=100)<=2,"cut_count":m["cut_match_count"]==10}
        report["round10_diagnostic_gates"]=gates
        from collections import Counter
        cls=[x["composition_class"] for x in segments];poses=[x["composition_pose"] for x in segments]
        active_gates={"frame_diff":m["frame_difference_target_pass"],"global_shift":m["camera_shift_target_pass"],"listener_budget":gates["listener_budget"],"cut_count":gates["cut_count"],"speaker_scale_safe":speaker_good>=9 and all(x["speaker_mcu_pass"] for x in segments),"listener_occlusion":listener_good>=9,"well_majority":well>n/2,"wide_identifiable":all(x["wide_identifiable"] for x in segments),"square_backdrop":all(x["backdrop_pass_all"] for x in segments),"angle_rotation":all(a!=b for a,b in zip(cls,cls[1:])) and max(Counter(cls).values())<=3,"pose_variety":len(set(poses))>=5,"darkness":gates["darkness"]}
        report["composition_classes"]=cls;report["pose_variants"]=poses;report["calibration_gates"]=active_gates
        report["numerical_pass"]=all(active_gates.values())
        from PIL import Image,ImageDraw
        sheet=Image.new("RGB",(5*216,math.ceil(len(segments)*3/5)*410),(28,28,28));draw=ImageDraw.Draw(sheet)
        for i,s in enumerate(segments):
            for j,k in enumerate((s["start"],(s["start"]+s["end"])//2,s["end"]-1)):
                path=out/f"{s['shot']}_{k}.png";run(["ffmpeg","-y","-v","error","-i",str(film),"-vf",f"select=eq(n\\,{k-start})","-frames:v","1",str(path)])
                im=Image.open(path).convert("RGB").resize((216,384));idx=i*3+j;xx=idx%5*216;yy=idx//5*410;sheet.paste(im,(xx,yy));draw.text((xx+4,yy+386),f"{s['shot']} / {k/30:.2f}s",fill="white")
        sheet.save(out/"frame_sheet.png")
    write(out/"behaviour_qc.json",report)
    with Path(c["review_path"]).open("a") as f:f.write("\nRound 11 native behaviour pilot run "+str(report["run_id"])+": "+str(report["numerical_pass"])+". Measured report: "+str(out/"behaviour_qc.json")+". Supervisor playback required. No full render.\n")
    paths=[x for x in sorted(out.rglob("*")) if x.is_file() and x.name!="SHA256SUMS"];(out/"SHA256SUMS").write_text("".join(sha(x)+"  "+str(x)+"\n" for x in paths))
    with Path(c["inventory_path"]).open("a") as f:f.write("\nRound 11 pilot evidence:\n"+"\n".join(str(x) for x in paths+[out/"SHA256SUMS"])+"\n")
if __name__=="__main__":main()
