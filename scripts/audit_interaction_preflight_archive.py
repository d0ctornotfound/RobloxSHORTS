"""Independent preflight archive-to-immutable-tree audit. No renderer execution."""
import argparse,hashlib,json,subprocess
from pathlib import Path

def git(*args):
    return subprocess.check_output(["git",*args])
def digest(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--download-dir",required=True);p.add_argument("--evidence-commit",required=True)
    p.add_argument("--source-commit",required=True);p.add_argument("--run",required=True,type=int)
    p.add_argument("--iteration",required=True,type=int);p.add_argument("--artifacts",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    root=Path(a.download_dir);base=f"assets/saying_hi_review/round12_pilot/preflight/iteration{a.iteration}"
    artifacts={x["name"]:x["id"] for x in json.loads(Path(a.artifacts).read_text())["artifacts"]}
    files=[];chosen=[];unselected=[];stills=0
    def check(path,artifact,rel):
        b=path.read_bytes();commitpath=f"{base}/{rel}"
        actual=git("rev-parse",f"{a.evidence_commit}:{commitpath}").decode().strip()
        assert actual==blob(b),(commitpath,actual,blob(b))
        files.append({"path":rel,"git_blob_sha1":actual,"artifact_id":artifacts[artifact]})
        return b
    gate=root/"composition-gate-report"
    report=json.loads(check(gate/"composition_preflight.json","composition-gate-report","composition_preflight.json"))
    check(gate/"frame_sheet.png","composition-gate-report","frame_sheet.png")
    for s in report["selections"]:
        key=s["key"];name="composition-"+key;folder=root/name
        actual=json.loads(check(folder/"selection.json",name,name+"/selection.json"))
        assert actual==s,(key,"gate and selection differ")
        q=s["selected"]
        if not q:
            unselected.append(key)
            continue
        chosen.append(q);trial="trial-"+str(q["trial"])
        assert len(q["still_sha256"])==3
        for filename,h in sorted(q["still_sha256"].items()):
            b=check(folder/trial/filename,name,f"{name}/{trial}/{filename}")
            assert digest(b)==h,(key,filename,"sha256 mismatch")
            stills+=1
    assert len(report["selections"])==11 and stills==3*len(chosen)
    render_source=report.get("render_source_commit")
    if a.iteration>=20:
        assert isinstance(render_source,str) and len(render_source)==40
        assert all(s.get("render_source_commit")==render_source for s in report["selections"])
        # The recorded source is distinct from the workflow trigger SHA.
        subprocess.run(["git","fetch","--no-tags","--depth=1","origin",render_source],check=True)
        assert git("rev-parse",render_source).decode().strip()==render_source
    assert not report["pass"] or (len(chosen)==11 and not unselected and stills==33)
    if report["pass"]:check(gate/"matrix.json","composition-gate-report","matrix.json")
    metrics={k:sum(bool(x[k]) for x in chosen) for k in ("axis_pass","camera_axis_pass","full_head_safe","framing_pass","physical_clearance_pass","physical_clearance_all_frames","landmark_recognition_proxy_pass","backdrop_pass","camera_face_clear")}
    metrics["wide_landmark"]=sum(x["mode"]=="wide" and x["landmark_recognition_proxy_pass"] for x in chosen)
    metrics["readable_focal_pass"]=sum(bool(x.get("readable_focal_pass",x["mode"].endswith("single") or x.get("camera_fit",{}).get("readable_feasibility_max_lens_ratio",0.)>=1.0)) for x in chosen)
    focal_ratios=[x.get("readable_focal_feasibility_ratio",x.get("camera_fit",{}).get("readable_feasibility_max_lens_ratio",0.)) for x in chosen if not x["mode"].endswith("single")]
    metrics["min_readable_focal_ratio"]=min(focal_ratios,default=None)
    metrics["min_head_dot"]=min((x["min_head_to_partner"] for x in chosen),default=None)
    metrics["min_body_dot"]=min((x["min_body_to_partner"] for x in chosen),default=None)
    metrics["max_near_black_percent"]=max((x["max_near_black"] for x in chosen),default=None)
    # In addition to the selected-evidence audit, independently compare every
    # published trial file (including rejected attempts and manifests) against
    # the exact publication tree, not the mutable checkout. No renderer runs.
    tree={}
    for entry in git("ls-tree","-r","-z",a.evidence_commit,"--",base).split(b"\0"):
        if not entry:continue
        meta,name=entry.split(b"\t",1);mode,kind,sha1=meta.decode().split()
        assert kind=="blob" and name.decode().startswith(base+"/")
        tree[name.decode()[len(base)+1:]]=sha1
    all_files={}
    total_bytes=0
    for s in report["selections"]:
        name="composition-"+s["key"]
        for f in sorted((root/name).rglob("*")):
            if not f.is_file():continue
            rel=f.relative_to(root).as_posix()
            b=f.read_bytes()
            assert tree.get(rel)==blob(b),(rel,"archive vs publication tree mismatch")
            all_files[rel]=(digest(b),len(b));total_bytes+=len(b)
    for name in ("composition_preflight.json","frame_sheet.png","matrix.json"):
        f=gate/name
        if not f.exists():continue
        b=f.read_bytes();assert tree.get(name)==blob(b),(name,"gate archive mismatch")
        all_files[name]=(digest(b),len(b));total_bytes+=len(b)
    assert set(all_files)==set(tree),("archive/tree file inventory mismatch",sorted(set(all_files)-set(tree)),sorted(set(tree)-set(all_files)))
    aggregate=digest("".join(f"{all_files[k][0]} {all_files[k][1]} {k}\n" for k in sorted(all_files)).encode())
    out={"iteration":a.iteration,"run_id":a.run,"trigger_source_commit":a.source_commit,
      "all_archive_files_verified":len(all_files),"all_archive_bytes_verified":total_bytes,
      "all_archive_inventory_sha256":aggregate,"all_archive_tree_exact_match":True,
      "render_source_commit":render_source,
      "evidence_commit":a.evidence_commit,"verification":"Separate runner downloaded terminal workflow archives; computed SHA-256 for every selected native PNG and git blob SHA-1 for all selected files plus gate report and sheet, matched against immutable publication tree.",
      "verified_files":len(files),"verified_stills":stills,"metrics":metrics,"gates":report["gates"],
      "passing_compositions":[x["key"] for x in chosen if x["pass"]],
      "unselected_compositions":unselected,
      "fallback_without_all_frame_clearance":[x["key"] for x in chosen if not x["physical_clearance_all_frames"]],
      "native_pilot_authorized":False,"numeric_gate_pass":report["pass"],
      "visual_review":"Not asserted by checksum audit; actual native sheet requires separate visual review.",
      "files":files}
    Path(a.output).write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps({k:v for k,v in out.items() if k!="files"},indent=2))
if __name__=="__main__":main()
