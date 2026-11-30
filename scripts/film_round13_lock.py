"""Lock exactly the already-passed Round 13 compositions, never search again."""
import copy,json,os,subprocess
from pathlib import Path
from film_round13_pilot import ROOT,baseline,config,unitkey,selected_task
from film_timeline import read,write,sha
from film_composition_preflight import motion_lock
from film_interaction_preflight_v19 import assess,gate

PRE=ROOT/"preflight"
R12="928dd17b756321135e9acf790415bb6a849d38b1"
ORIGINAL="5130362488cbb526be61dea4eebd1c03c516e742"
REPAIR="84d5819adfcadbecabdb363234498a0f2896d138"
BOUNDED="7d6ac670e7c22cc57a2f8260df3d6f1ad939247f"
def pin(path,commit):
    assert subprocess.check_output(["git","show",commit+":"+str(path)])==path.read_bytes(),str(path)
def fresh(folder,commit):
    from PIL import Image
    for name in ("selection.json","manifest.json"):pin(folder/name,commit)
    q=read(folder/"selection.json");m=read(folder/"manifest.json")
    assert m["preflight_only"] and m["engine"]=="EEVEE" and m["denoising"] is False and m["render_sampling_hz"]==30
    t=m["task"];assert [r["frame"] for r in m["rows"]]==list(range(t["unit_start"],t["unit_end"]))
    v=assess(m,t);assert all(q[k]==v[k] for k in v)
    assert q["pass"] and q["landmark_recognition_proxy_pass"] and q["physical_clearance_all_frames"]
    assert len(q["still_sha256"])==3
    for name,digest in q["still_sha256"].items():
        p=folder/name;pin(p,commit);assert sha(p)==digest and Image.open(p).size==(540,960)
    return q,m

def main():
    pin(Path("scripts/film_interaction_preflight_v19.py"),R12)
    p,a=baseline();c=config()
    original=PRE/"composition_preflight.json";repair=PRE/"repair1/repair_report.json";bounded=PRE/"shot25_bounded/bounded_report.json"
    for path,commit in ((original,ORIGINAL),(repair,REPAIR),(bounded,BOUNDED)):pin(path,commit)
    o,r,b=map(read,(original,repair,bounded))
    assert o["run_id"]=="46516475426" and r["run_id"]=="46520811585" and b["run_id"]=="46526583072"
    assert r["aggregate_pass"] and r["well_count"]==8 and not r["targeted_repair_pass"]
    assert b["aggregate_pass"] and b["individual_landmark_repair_pass"] and b["well_count"]==9 and b["search_exit_code"]==0
    old={q["key"]:q for q in o["selections"]}
    prior={q["key"]:q for q in r["selections"]}
    selected={};manifests={};sources={}
    fresh_keys=["sh27-1807","sh30-1978","sh30-2033","sh25-1677"]
    for k in fresh_keys:
        folder=PRE/"shot25_bounded" if k=="sh25-1677" else PRE/"repair1"/k
        commit=BOUNDED if k=="sh25-1677" else REPAIR
        q,m=fresh(folder,commit)
        expected=b["measured_new_selection"] if k=="sh25-1677" else prior[k]
        assert all(q[x]==y for x,y in expected.items())
        selected[k]=q;manifests[k]=m;sources[k]={"commit":commit,"path":str(folder/"selection.json"),"manifest_reassessed":True}
    keys=list(dict.fromkeys(unitkey(t) for t in a))
    for k in keys:
        if k in selected:continue
        q=old[k];assert all(q[x]==y for x,y in prior[k].items())
        assert q["pass"] and q["physical_clearance_all_frames"]
        selected[k]=q;sources[k]={"commit":ORIGINAL,"path":str(original),"previous_native_gate_reassessment":True}
    qs=[selected[k] for k in keys]
    g=gate(qs,motion_lock(c,read("stories/saying_hi_round10_pilot.json")))
    g["all_individual_pass"]=len(qs)==11 and all(q["pass"] for q in qs)
    assert all(g.values()) and sum(q["landmark_recognition_proxy_pass"] for q in qs)==9
    assert set(keys)==set(b["locked_other_ten"])|{"sh25-1677"}
    ts=[]
    for t in a:
        k=unitkey(t);q=selected[k]
        if k in manifests:u=selected_task(t,manifests[k])
        else:
            u=copy.deepcopy(t);s=u["stage"]["behaviour"];s["camera_path"]=q["camera_path"];s["composition"]["locked_camera"]=q["camera_fit"];s["composition"]["static_roll_deg"]=q["camera_fit"]["roll_deg"]
        s=u["stage"]["behaviour"];assert s["camera_path"]==q["camera_path"] and s["composition"]["locked_camera"]==q["camera_fit"]
        assert q["camera_fit"]["round13_focal_certificate"].startswith("exact native") and not q["camera_fit"]["sequence_fit_proof"]["bad"]
        # Restore only the three authorized camera fields; everything else
        # must compare equal to the exact pinned R12 task.
        check=copy.deepcopy(u);v=check["stage"]["behaviour"];base=t["stage"]["behaviour"]
        v.pop("camera_path");v["composition"]["locked_camera"]=base["composition"]["locked_camera"]
        if "static_roll_deg" in base["composition"]:v["composition"]["static_roll_deg"]=base["composition"]["static_roll_deg"]
        else:v["composition"].pop("static_roll_deg",None)
        assert check==t,k
        ts.append({"key":t["key"],"task":json.dumps(u,separators=(",",":"))})
    assert len(ts)==26
    matrix=PRE/"matrix.json";write(matrix,{"include":ts})
    report={"run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["GITHUB_SHA"],"pass":True,"gates":g,"well_count":9,"wide_well_count":2,"shot25_individual_repair_pass":True,"sources":sources,"matrix_sha256":sha(matrix),"chunks":26,"frames":479,"frame_start":1609,"frame_end_exclusive":2088,"full_film_render_authorized":False,"native_smoke_required":True,"selections":[{k:v for k,v in q.items() if k!="physical_clearance_samples"} for q in qs]}
    write(PRE/"locked_camera_report.json",report)
    print("R13_LOCKED_GATE",g,"matrix",sha(matrix),flush=True)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("pass=true\n")
if __name__=="__main__":main()
