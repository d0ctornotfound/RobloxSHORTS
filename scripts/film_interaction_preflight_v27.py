"""Round 12 iteration 27: independently vary static camera aim and lens
shift on the best physically clear measured target-specific stages.
No pose, staging, motion or gate changes for any candidate.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base
import film_interaction_preflight_v25 as v25

RUN=46368078198
PRESERVE=v25.PRESERVE
UNRESOLVED=v25.UNRESOLVED

def candidates(t):
    key=t["key"];latest,_=v23.load(t,26);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==0 and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v27_preserved_seed"]={"source_iteration":26,"source_trial":0}
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    records=[]
    failed=set()
    for iteration in (21,22,23,24,25,26):
        prev,_=v23.load(t,iteration)
        for q in prev["trials"]:
            if q.get("rejected_task"):failed.add(v23.signature(q["rejected_task"]))
            if (q.get("focal_precheck") or {}).get("best_readable_camera"):records.append((iteration,q))
    records.sort(key=lambda iq:-iq[1]["focal_precheck"]["readable_ratio"])
    families=set();best=[]
    for iteration,q in records:
        p=q["rejected_task"]["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("compact_seat"),p.get("support")],sort_keys=True)
        if sig in families:continue
        families.add(sig);best.append((iteration,q))
        if len(best)==6:break
    seen=set()
    for iteration,q in best:
        seed=q["rejected_task"];p=seed["stage"]["behaviour"]["composition"];c=q["focal_precheck"]["best_readable_camera"]
        original_side=int(p["static_fit_options"].get("camera_side",1));off=float(c["offset_deg"])
        d=float(c["distance"]);e=float(c["elevation"]);roll=float(c["roll_deg"])
        def grid(v,delta,lo,hi):return sorted({round(max(lo,min(hi,v+x)),4) for x in delta})
        for side in (original_side,-original_side):
            for kind in ("local","near","far"):
                u=v23.optical_refit(seed,c,p["interaction_mode"])
                pp=u["stage"]["behaviour"]["composition"];o=pp["static_fit_options"]
                o.update(camera_side=side,orthogonal_axis=True,head_center_y=[.4,.55,.70])
                if kind=="local":
                    o.update(offsets=grid(off,(-3,-1.5,-.5,0,.5,1.5,3),-32,32),distances=grid(d,(-1.,0.,1.),2.,12.),
                        elevations=grid(e,(-.08,-.03,0.,.03,.08),-.25,1.4),rolls=grid(roll,(-6,-3,0,3,6),-32,32))
                elif kind=="near":
                    o.update(offsets=[-28,-20,-12,-8,-4,0,4,8,12,20,28],distances=[2.5,3.5,4.5,5.5],elevations=[.1,.35,.6,.85,1.1],
                        rolls=[-32,-24,-16,-8,0,8,16,24,32])
                else:
                    o.update(offsets=[-24,-16,-9,-5,0,5,9,16,24],distances=[6.,8.,10.,12.],elevations=[.35,.6,.85,1.1,1.35],
                        rolls=[-32,-24,-16,-8,0,8,16,24,32])
                # Split aiming families into modest grids. The same exact
                # native projection, sampled mesh and all-frame gate remain.
                for aims in ([(0.,-.6),(0.,-.3),(0.,.3),(0.,.6)],
                             [(-.6,0.),(-.3,0.),(.3,0.),(.6,0.)],
                             [(-.5,-.4),(-.5,.4),(.5,-.4),(.5,.4)]):
                    v=copy.deepcopy(u);vp=v["stage"]["behaviour"]["composition"]
                    vp["static_fit_options"]["static_aim_offsets"]=aims
                    vp["staging_version"]=28
                    vp["v27_aim"]={"source_iteration":iteration,"source_trial":q["trial"],"side":side,"kind":kind,"aims":aims}
                    v23.locked_check(v,t);sig=v23.signature(v)
                    if sig in seen or sig in failed:continue
                    seen.add(sig);yield v

def main():
    # Unmodified assessment and native gate; v23's execution runner is reused
    # only for preflight. This iteration's plan independently validates source.
    if "gate" in sys.argv[1:]:return base.main()
    if "plan" not in sys.argv[1:]:
        v23.candidates=candidates
        return v23.main()
    import argparse
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan"]);p.add_argument("--config",required=True);a=p.parse_args()
    c=base.read(a.config);base.motion_lock(c,base.read("stories/saying_hi_round10_pilot.json"))
    old=base.units(base.read("stories/saying_hi_round11_pilot.json"));new=base.units(c)
    proof=v23.ROOT/"iteration26";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==26 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v27_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert any(u["stage"]["behaviour"]["composition"]["v27_aim"]["side"]==1 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v27_aim"]["side"]==-1 for u in cs)
        print("R12_V27_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
