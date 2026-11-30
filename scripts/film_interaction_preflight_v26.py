"""Round 12 iteration 26: compact lower-body support search on measured
physically clear target-specific stages. No transferred actor tracks.
Existing static seat adapter and original strict native acceptance only.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base
import film_interaction_preflight_v25 as v25

RUN=46364480782
PRESERVE=v25.PRESERVE
UNRESOLVED=v25.UNRESOLVED

def candidates(t):
    key=t["key"];latest,_=v23.load(t,25);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==0 and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v26_preserved_seed"]={"source_iteration":25,"source_trial":0}
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    old,_=v23.load(t,24)
    frontier=sorted([q for q in old["trials"] if (q.get("focal_precheck") or {}).get("best_readable_camera")],key=lambda q:-q["focal_precheck"]["readable_ratio"])
    assert frontier
    failed=set()
    for iteration in (21,22,23,24,25):
        prev,_=v23.load(t,iteration)
        failed.update(v23.signature(q["rejected_task"]) for q in prev["trials"] if q.get("rejected_task"))
    families=set();best=[]
    for q in frontier:
        p=q["rejected_task"]["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("compact_seat")],sort_keys=True)
        if sig in families:continue
        families.add(sig);best.append(q)
        if len(best)==2:break
    seen=set()
    for q in best:
        seed=q["rejected_task"];p=seed["stage"]["behaviour"]["composition"];h,l=p["pair"]
        oldseat=p["compact_seat"][l];sw=float(oldseat["leg_swivel_deg"]);bend=float(oldseat["knee_bend_deg"])
        hd,ld=v23.opening_angles(p);side=p.get("static_fit_options",{}).get("camera_side",1);c=q["focal_precheck"]["best_readable_camera"]
        clamp=lambda x:max(-19.8,min(19.8,x))
        # The physically clear reference already supports both actors.
        # Vary static leg geometry within the existing adapter's validated
        # parameter domain, and re-test actual mesh/sole contacts.
        seats=[(sw,65),(sw,75),(sw,105),(sw,115),
               (45 if sw>=0 else -45,75),(45 if sw>=0 else -45,105),
               (25 if sw>=0 else -25,105),(0,100),
               (-45 if sw>=0 else 45,90),(-45 if sw>=0 else 45,105)]
        variants=[(0.,0.,0.,0.,0.),(-.05,0.,0.,0.,0.),(-.10,0.,0.,0.,0.),
                  (-.16,0.,0.,0.,0.),(-.08,0.,.07,0.,0.),
                  (-.08,0.,-.07,0.,0.),(-.10,.06,0.,side*2.,-side*2.)]
        for swivel,knee in seats:
            for ds,dh,dl,ah,al in variants:
                u=base.refine_stage(t,seed,ds,dh,dl,(clamp(hd+ah),clamp(ld+al)),[-32,-24,-16,-8,0,8,16,24,32])
                if u is None:continue
                pp=u["stage"]["behaviour"]["composition"]
                pp["compact_seat"][l]={"leg_swivel_deg":swivel,"knee_bend_deg":knee}
                if pp.get("support"):pp["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
                u=v25.fit(u,c,side);pp=u["stage"]["behaviour"]["composition"]
                o=pp["static_fit_options"];o.update(distances=[4.,6.,8.,10.,12.],elevations=[.40,.60,.80,.94,1.08],offsets=[-30,-24,-16,-8,0,8,16,24,30])
                pp["staging_version"]=27
                pp["v26_seat"]={"source_iteration":24,"source_trial":q["trial"],"seat":[swivel,knee],"delta":[ds,dh,dl,ah,al]}
                v23.locked_check(u,t);sig=v23.signature(u)
                if sig in seen or sig in failed:continue
                seen.add(sig);yield u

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
    proof=v23.ROOT/"iteration25";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==25 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v26_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert any(u["stage"]["behaviour"]["composition"]["v26_seat"]["delta"][0]<0 for u in cs)
            assert len({tuple(u["stage"]["behaviour"]["composition"]["v26_seat"]["seat"]) for u in cs})>=5
        print("R12_V26_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
