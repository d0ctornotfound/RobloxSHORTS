"""Reuse locked Round 11 motion measurements; replace role/landmark gates
with native Round 12 feature and interaction QC. Old reports stay reproducible."""
import sys,os,math
from pathlib import Path
from film_timeline import read,write,sha
from film_direction_pilot import tasks
from film_composition_preflight import motion_lock
from film_interaction_preflight_v19 import assess,gate
import film_behaviour_round11 as prior

def main():
    prior.main()
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--config",required=True);p.add_argument("command",choices=["matrix","assemble"]);p.add_argument("--chunks",default="/tmp/film-chunks");a=p.parse_args()
    if a.command!="assemble":return
    c=read(a.config);out=Path(c["output_dir"]);report=read(out/"behaviour_qc.json")
    if report["missing_chunks"]:return
    groups={};source_hashes=[];source_frame_names=[]
    for t in tasks(c):
        d=Path(a.chunks)/t["key"];source_manifest=read(d/"source_hashes.json");source_hashes.extend(source_manifest.values());source_frame_names.extend(source_manifest.keys())
        m=read(d/"manifest.json");k=(t["shot"],t["unit_start"],t["unit_end"])
        g=groups.setdefault(k,{"task":m["task"],"rows":[],"rendered":[]});g["rows"].extend(m["rows"]);g["rendered"].extend(m["rendered"])
    q=[assess(g,g["task"]) for g in groups.values()]
    classes=motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    report["round11_legacy_geometry_gates"]=report["calibration_gates"]
    active={k:report["calibration_gates"][k] for k in ("frame_diff","global_shift","listener_budget","cut_count","pose_variety","darkness")}
    active.update(gate(q,classes))
    expected_names={f"frame_{i:05d}.png" for i in range(1609,2088)}
    report["native_source_frame_count"]=len(source_frame_names);report["distinct_native_frame_names"]=len(set(source_frame_names));report["duplicate_source_pixel_hashes"]=len(source_hashes)-len(set(source_hashes))
    active["distinct_native_frames"]=len(source_frame_names)==len(set(source_frame_names))==479 and set(source_frame_names)==expected_names
    report["calibration_gates"]=active;report["interaction_qc"]=q;report["numerical_pass"]=all(active.values());report["semantic_visual_review_required"]=True
    write(out/"behaviour_qc.json",report)
    # Replace only this new round's generated manifest; previous rounds untouched.
    paths=[x for x in sorted(out.rglob("*")) if x.is_file() and x.name!="SHA256SUMS"]
    (out/"SHA256SUMS").write_text("".join(sha(x)+"  "+str(x)+"\n" for x in paths))
    with Path(c["review_path"]).open("a") as f:f.write("\nRound 12 native interaction pilot "+str(report["run_id"])+": numerical pass "+str(report["numerical_pass"])+". Actual visual approval still required; see "+str(out/"behaviour_qc.json")+".\n")
if __name__=="__main__":main()
