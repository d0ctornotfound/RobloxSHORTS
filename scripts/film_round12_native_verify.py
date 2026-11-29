"""Independent exact-commit integrity and recomputed decoded motion QC."""
import argparse,json,subprocess,sys,math
from pathlib import Path
from film_timeline import read,write,sha,check_video
from film_behaviour_round11 import pixel_metrics
from film_direction_pilot import tasks
def main():
    p=argparse.ArgumentParser();p.add_argument("--config",required=True);p.add_argument("--evidence",required=True);a=p.parse_args()
    subprocess.run([sys.executable,"scripts/film_behaviour_verify.py","--config",a.config,"--evidence",a.evidence],check=True)
    c=read(a.config);o=Path(c["output_dir"]);q=read(o/"behaviour_qc.json");film=Path(q["clip"])
    assert q["expected_frames"]==q["rendered_frames"]==479
    assert q["start_frame"]==1609 and q["end_frame"]==2088
    recomputed=pixel_metrics(film,q["shots"],q["start_frame"],479)
    for k in ("mean_frame_difference","global_phase_correlation_shift_median_px","near_still_fraction","global_shift_gt_1px_fraction"):
        assert math.isclose(recomputed[k],q["decoded_motion"][k],abs_tol=1e-8),k
    assert recomputed["cut_match_count"]==q["decoded_motion"]["cut_match_count"]
    source_hashes=[];source_frame_names=[];all_frame_physical=True
    for t in tasks(c):
        d=o/"chunks"/t["key"];m=read(d/"manifest.json")
        assert m["engine"]=="EEVEE" and m["denoising"] is False and m["render_sampling_hz"]==30
        assert m["task"]["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
        assert m["task"]["stage"].get("actions")==t["stage"].get("actions")
        h=read(d/"source_hashes.json");assert len(h)==t["end"]-t["start"]
        source_hashes.extend(h.values());source_frame_names.extend(h.keys())
        all_frame_physical=all_frame_physical and all(r["interaction"]["physical_clearance"]["pass"] for r in m["rows"])
    expected_names={f"frame_{i:05d}.png" for i in range(1609,2088)}
    assert len(source_frame_names)==len(set(source_frame_names))==479 and set(source_frame_names)==expected_names
    assert len(source_hashes)==479
    streams=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(film)]))["streams"]
    assert any(x["codec_type"]=="audio" for x in streams)
    audit=read(o/"independent"/"audit.json")
    assert q["native_source_frame_count"]==len(source_frame_names) and q["distinct_native_frame_names"]==len(set(source_frame_names))==479
    assert q["calibration_gates"]["distinct_native_frames"] is True
    assert q["calibration_gates"]["physical_clearance_all_frames"]==all_frame_physical
    release_pass=bool(q["numerical_pass"] and all(q["calibration_gates"].values()) and all_frame_physical and len(set(source_frame_names))==479)
    audit.update(recomputed_decoded_motion=recomputed,native_source_hash_count=len(source_hashes),distinct_native_frame_names=len(set(source_frame_names)),duplicate_source_pixel_hashes=len(source_hashes)-len(set(source_hashes)),all_frame_physical_clearance=all_frame_physical,temporary_narration_audio_present=True,full_film_render_authorized=False,independent_native_release_pass=release_pass)
    write(o/"independent"/"audit.json",audit)
if __name__=="__main__":main()
