"""Independent exact-commit decode and evidence integrity verification."""
import argparse,subprocess,os
from pathlib import Path
from film_timeline import read,write,sha,check_video,run
p=argparse.ArgumentParser();p.add_argument("--config",required=True);p.add_argument("--evidence",required=True);a=p.parse_args()
c=read(a.config);o=Path(c["output_dir"]);q=read(o/"behaviour_qc.json")
assert subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()==a.evidence
assert not q["missing_chunks"] and q["rendered_frames"]==q["expected_frames"]
film=Path(q["clip"]);assert sha(film)==q["sha256"];check_video(film,q["expected_frames"])
run(["ffmpeg","-v","error","-i",str(film),"-f","null","-"])
for line in (o/"SHA256SUMS").read_text().splitlines():
    digest,path=line.split("  ",1);assert sha(path)==digest,path
d=o/"independent";d.mkdir(exist_ok=True);write(d/"audit.json",{"evidence_commit":a.evidence,"run_id":os.environ.get("GITHUB_RUN_ID"),"sha256":sha(film),"frames":q["expected_frames"],"duration_s":q["expected_frames"]/30,"qc_sha256":sha(o/"behaviour_qc.json"),"numerical_pass":q["numerical_pass"],"decoded":True,"visual_review_required":True})
