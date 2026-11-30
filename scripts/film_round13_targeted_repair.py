"""Isolated Round 13 repair preflight; never renders the 479-frame pilot."""
import argparse,collections,copy,json,os,shutil,subprocess
from pathlib import Path
from film_timeline import read,write,sha
from film_round13_pilot import ROOT, POLICY, baseline, config, preflight, unitkey, selected_task
from film_composition_preflight import motion_lock
from film_interaction_preflight_v19 import assess,gate

DEST=ROOT/"preflight"/"repair1"
ORIGINAL=ROOT/"preflight"/"composition_preflight.json"

def diagnostics(path):
    phases=collections.Counter();blockers=collections.Counter();readability=collections.defaultdict(list);examples=[]
    if not path.exists():return {"available":False}
    for line in path.open():
        r=json.loads(line);phase=r["phase"];phases[phase]+=1
        if phase!="original_shortlist_replay":continue
        c=r["camera"];m=r["measurements"]
        fails=[]
        for d in m["details"]:
            k=d["actor"];e=d["external"];own=d.get("own")
            for b in e["blockers"]:
                blockers[(k,b)]+=1
            if own is not None:
                readability[k].append((own["visible_fraction"],d["camera_face_dot"]))
            bad_external=not e["safe"] or e["blocked"]>0
            bad_own=own is not None and own["visible_fraction"]<d["own_threshold"]
            bad_dot=own is not None and d["camera_face_dot"]<d["dot_threshold"]
            if bad_external or bad_own or bad_dot:
                fails.append({"frame_index":d["index"],"actor":k,"external_blocked":e["blocked"],"external_samples":e["samples"],"external_safe":e["safe"],"external_blockers":e["blockers"],"own_visible":own["visible_fraction"] if own is not None else None,"own_blockers":own["blockers"] if own is not None else [],"camera_face_dot":d["camera_face_dot"],"own_failed":bad_own,"dot_failed":bad_dot})
        examples.append({"camera":c,"bad_count":len(m["bad"]),"well_samples":m["well"],"failures":fails})
    return {"available":True,"phase_counts":dict(phases),"external_blocker_observations":[{"actor":k,"object":b,"observations":v} for (k,b),v in blockers.most_common()],"focused_readability_ranges":{k:{"own_min":min(x[0] for x in v),"own_max":max(x[0] for x in v),"camera_dot_min":min(x[1] for x in v),"camera_dot_max":max(x[1] for x in v)} for k,v in readability.items()},"original_finalists":examples}

def merge(inputs):
    c=config();p,a=baseline();repair=p["targeted_repair"];source=repair["source_evidence_commit"]
    assert subprocess.check_output(["git","show",source+":"+str(ORIGINAL)])==ORIGINAL.read_bytes()
    prior=read(ORIGINAL);assert prior["run_id"]==str(repair["source_run"]) and not prior["pass"]
    old={q["key"]:q for q in prior["selections"]};chosen=dict(old);targets=repair["targets"];new={};fail={};summaries={}
    DEST.mkdir(parents=True,exist_ok=True)
    for k in targets:
        d=inputs/("r13-target-"+k);out=DEST/k
        if not d.exists():fail[k]="target job produced no archive";continue
        shutil.copytree(d,out,dirs_exist_ok=True)
        summaries[k]=diagnostics(out/"native_finalists.jsonl")
        if not (out/"selection.json").is_file():
            fail[k]="no fresh native selection";continue
        q=read(out/"selection.json");m=read(out/"manifest.json");v=assess(m,m["task"])
        assert all(q[x]==v[x] for x in v)
        assert len(q["still_sha256"])==3 and all(sha(out/n)==h for n,h in q["still_sha256"].items())
        if not q["pass"] or not q["landmark_recognition_proxy_pass"]:
            fail[k]="native gates or landmark restoration failed";continue
        chosen[k]=q;new[k]=m
    keys=list(dict.fromkeys(unitkey(t) for t in a))
    qs=[chosen[k] for k in keys if k in chosen]
    classes=motion_lock(c,read("stories/saying_hi_round10_pilot.json"))
    g=gate(qs,classes);g["all_individual_pass"]=len(qs)==11 and all(q["pass"] for q in qs)
    report={"run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["GITHUB_SHA"],"original_evidence_commit":source,"targets":targets,"fresh_passes":list(new),"failed":fail,"gates":g,"aggregate_pass":all(g.values()),"targeted_repair_pass":not fail and len(new)==len(targets) and all(g.values()),"well_count":sum(q["landmark_recognition_proxy_pass"] for q in qs),"selections":[{k:v for k,v in q.items() if k!="physical_clearance_samples"} for q in qs],"preserved_selections":[k for k in old if k not in new],"full_film_render_authorized":False,"native_pilot_launched":False}
    write(DEST/"repair_report.json",report);write(DEST/"diagnosis.json",summaries)
    # If every gate passes, stage the exact camera-only matrix for later
    # authorization; this workflow has no render jobs or dispatch step.
    if report["targeted_repair_pass"]:
        ts=[]
        for t in a:
            k=unitkey(t)
            if k in new:u=selected_task(t,new[k])
            else:
                q=chosen[k];u=copy.deepcopy(t);b=u["stage"]["behaviour"];b["camera_path"]=q["camera_path"];b["composition"]["locked_camera"]=q["camera_fit"];b["composition"]["static_roll_deg"]=q["camera_fit"]["roll_deg"]
            ts.append({"key":t["key"],"task":json.dumps(u,separators=(",",":"))})
        write(DEST/"matrix.json",{"include":ts})
    (DEST/"SHA256SUMS").write_text("".join(sha(f)+"  "+str(f)+"\n" for f in sorted(DEST.rglob("*")) if f.is_file() and f.name!="SHA256SUMS"))
    print("R13_TARGETED_REPAIR",report["targeted_repair_pass"],g,fail,flush=True)

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("command",choices=["one","merge"]);ap.add_argument("--key");ap.add_argument("--output",type=Path);ap.add_argument("--inputs",type=Path);a=ap.parse_args()
    if a.command=="one":preflight(a.key,a.output,repair=True)
    else:merge(a.inputs)
