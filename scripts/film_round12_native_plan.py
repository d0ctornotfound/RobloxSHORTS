"""Fail-closed launch plan for a visually accepted Round 12 pilot only."""
import json,os,subprocess
from pathlib import Path
from film_timeline import read,sha
from film_direction_pilot import tasks
from film_composition_preflight import motion_lock

ROOT=Path("assets/saying_hi_review/round12_pilot")
CONFIG=Path("stories/saying_hi_round12_pilot.json")

def main():
    a=read(ROOT/"native_authorization.json")
    assert a["pilot_only"] is True and a["reviewed_stills"]==33
    # The user explicitly authorized the review pilot upon 11/11 numeric
    # passes. This is not final semantic visual approval.
    assert a["visual_review_pass"] is True or (a.get("numeric_gate_review_pilot_authorized") is True and a.get("final_visual_approval") is False and a.get("full_film_render_authorized") is False)
    iteration=int(a["iteration"]);assert iteration>=7
    path=ROOT/"preflight"/f"iteration{iteration}"
    report=path/"composition_preflight.json";matrix=path/"matrix.json"
    assert sha(report)==a["report_sha256"] and sha(matrix)==a["matrix_sha256"]
    evidence=a["evidence_commit"]
    subprocess.run(["git","fetch","--no-tags","--depth=1","origin",evidence],check=True)
    for f in (report,matrix,path/"frame_sheet.png"):
        assert subprocess.check_output(["git","show",f"{evidence}:{f}"])==f.read_bytes()
    changed=subprocess.check_output(["git","diff","--name-only",evidence,"HEAD","--","scripts","stories"],text=True).splitlines()
    assert not set(changed)-{"scripts/film_round12_native_plan.py","scripts/film_round12_native_verify.py"},changed
    archive=read(path/"independent_archive_audit.json")
    assert archive["evidence_commit"]==evidence and archive["numeric_gate_pass"] is True
    assert archive["verified_stills"]==33 and not archive["unselected_compositions"] and not archive["fallback_without_all_frame_clearance"]
    q=read(report);assert q["pass"] and all(q["gates"].values())
    # A new search may have been committed during the preflight run. Native
    # chunks must replay the exact checked-out renderer that made the stills,
    # not simply the later publication tree or the workflow trigger commit.
    assert iteration>=20 and archive.get("all_archive_tree_exact_match") is True
    render_source=q["render_source_commit"]
    assert archive.get("render_source_commit")==render_source
    assert len(render_source)==40 and all(c in "0123456789abcdef" for c in render_source)
    assert all(x.get("render_source_commit")==render_source for x in q["selections"])
    subprocess.run(["git","fetch","--no-tags","--depth=1","origin",render_source],check=True)
    # Authoritative timing, motion and locked chapter sources must agree.
    assert not subprocess.check_output(["git","diff","--name-only",render_source,evidence,"--","stories"],text=True).strip()

    chosen=[x["selected"] for x in q["selections"]];assert len(chosen)==11 and all(s["pass"] and s["full_head_safe"] and s["physical_clearance_all_frames"] for s in chosen)
    assert all(s.get("trial")!=99 and not s.get("reused_from") for s in chosen)
    assert sum(s["landmark_recognition_proxy_pass"] for s in chosen)>=6 and sum(s["mode"]=="wide" and s["landmark_recognition_proxy_pass"] for s in chosen)==2
    assert all(s["mode"].endswith("single") or s["camera_fit"]["readable_feasibility_max_lens_ratio"]>=1.0 for s in chosen)
    by={s["key"]:s for s in chosen};assert len(by)==11
    for s in chosen:
        assert len(s["still_sha256"])==3
        for name,h in s["still_sha256"].items():
            f=path/("composition-"+s["key"])/("trial-"+str(s["trial"]))/name
            assert sha(f)==h
            assert subprocess.check_output(["git","show",f"{evidence}:{f}"])==f.read_bytes()
    c=read(CONFIG);motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    expected=tasks(c);m=read(matrix);actual=[json.loads(x["task"]) for x in m["include"]]
    assert len(actual)==len(expected) and sum(t["end"]-t["start"] for t in actual)==479
    assert actual[0]["start"]==1609 and actual[-1]["end"]==2088
    assert {t["shot"] for t in actual}=={"sh%02d"%i for i in range(23,31)}
    for t,e in zip(actual,expected):
        assert {k:v for k,v in t.items() if k!="stage"}=={k:v for k,v in e.items() if k!="stage"}
        s=by[f'{t["shot"]}-{t["unit_start"]}'];st=t["stage"];locked=st["behaviour"]["composition"]["locked_camera"]
        assert locked==s["camera_fit"] and st["behaviour"]["actors"]==e["stage"]["behaviour"]["actors"]
        assert st.get("actions")==e["stage"].get("actions")
        for k in ("model","calibration","drift_px_per_frame","drift_sign","camera_mode","cut_cue","cut_alignment","angle"):
            assert st["behaviour"].get(k)==e["stage"]["behaviour"].get(k)
    assert all(x["key"]==t["key"] for x,t in zip(m["include"],actual))
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        f.write("matrix="+json.dumps(m,separators=(",",":"))+"\n")
        f.write("render_source="+render_source+"\n")
        f.write("out="+c["output_dir"]+"\n")
        f.write("map_url="+c["map"]["url"]+"\n")
        f.write("map_blob="+c["map"]["git_blob"]+"\n")
    print("Verified 33 exact stills, 11 passing compositions, 479 authorized native frames.")
if __name__=="__main__":main()
