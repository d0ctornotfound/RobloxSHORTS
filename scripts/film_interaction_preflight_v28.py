"""Round 12 iteration 28: joint clearance-boundary staging and off-axis
optics. Existing static supports, seat articulation, actor motion and
strict native acceptance remain unchanged. No failed selection reuse.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base
import film_interaction_preflight_v25 as v25
RUN=46374412609
PRESERVE=v25.PRESERVE
UNRESOLVED=v25.UNRESOLVED

def candidates(t):
    key=t["key"];latest,_=v23.load(t,27);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==0 and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v28_preserved_seed"]={"source_iteration":27,"source_trial":0}
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    frontier=sorted([q for q in latest["trials"] if (q.get("focal_precheck") or {}).get("best_readable_camera")],key=lambda q:-q["focal_precheck"]["readable_ratio"])
    assert frontier
    # Distinct physical families, not multiple optical grids of one stage.
    seen_families=set();seeds=[]
    for q in frontier:
        p=q["rejected_task"]["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("compact_seat"),p.get("support")],sort_keys=True)
        if sig in seen_families:continue
        seen_families.add(sig);seeds.append(q)
        if len(seeds)==3:break
    failed=set()
    for iteration in (21,22,23,24,25,26,27):
        prev,_=v23.load(t,iteration)
        failed.update(v23.signature(q["rejected_task"]) for q in prev["trials"] if q.get("rejected_task"))
    seen=set()
    for q in seeds:
        seed=q["rejected_task"];p=seed["stage"]["behaviour"]["composition"];c=q["focal_precheck"]["best_readable_camera"]
        h,l=p["pair"];side=int(p["static_fit_options"].get("camera_side",1))
        hd,ld=v23.opening_angles(p)
        # Signed openings measured relative to the camera side. Explore
        # asymmetric yaw allocation rather than moving both faces together.
        clamp=lambda x:max(-19.8,min(19.8,x))
        variants=[]
        for delta in (0.04,0.00,-.025,-.055):
            for dz in (.035,.08,.14,-.04):
                # Shifts in listener vs standing support height are independent.
                variants.extend([(delta,0.,dz,3.,0.),(delta,0.,dz,0.,3.)])
        variants.extend([(-.035,.04,.08,2.,-2.),(-.035,-.04,.06,-2.,2.),
                         (.02,-.06,.12,4.,-1.),(.02,.06,-.07,-1.,4.),
                         (-.015,0.,.04,5.,-3.),(-.015,0.,.04,-3.,5.),
                         (.06,-.04,.18,3.,3.),(.08,0.,.20,3.,3.),
                         (0.,0.,.0,5.,-4.),(0.,0.,.0,-4.,5.)])
        off=float(c["offset_deg"]);d=float(c["distance"]);e=float(c["elevation"]);roll=float(c["roll_deg"])
        grid=lambda v,ds,lo,hi:sorted({round(max(lo,min(hi,v+x)),4) for x in ds})
        for ds,dh,dl,ah,al in variants:
            u=base.refine_stage(t,seed,ds,dh,dl,(clamp(hd+side*ah),clamp(ld+side*al)),[-32,-24,-16,-8,0,8,16,24,32])
            if u is None:continue
            pp=u["stage"]["behaviour"]["composition"]
            if pp.get("support"):pp["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
            u=v23.optical_refit(u,c,p["interaction_mode"]);pp=u["stage"]["behaviour"]["composition"];o=pp["static_fit_options"]
            # Search useful focal lengths first rather than relying on
            # the far-camera ratio at lens lengths above the native cap.
            o.update(camera_side=side,orthogonal_axis=True,
                offsets=grid(off,(-5,-2.5,0,2.5,5),-32,32),
                distances=sorted(set(grid(d,(-2.,-1.,0.),2.5,12.)+[4.5,6.,7.5])),
                elevations=grid(e,(-.14,-.07,0,.07,.14),-.18,1.4),
                rolls=grid(roll,(-8,-4,0,4,8),-32,32),
                static_aim_offsets=[(0.,0.),(0.,-.6),(0.,.6),(0.,1.0),(-.35,.5),(.35,.5)],
                head_center_y=[.40,.55,.70])
            pp["staging_version"]=29
            pp["v28_joint"]={"source_iteration":27,"source_trial":q["trial"],"delta":[ds,dh,dl,ah,al],"side":side}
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
    proof=v23.ROOT/"iteration27";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==27 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v28_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert any(u["stage"]["behaviour"]["composition"]["v28_joint"]["delta"][0]<0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v28_joint"]["delta"][2]>0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v28_joint"]["delta"][3]!=u["stage"]["behaviour"]["composition"]["v28_joint"]["delta"][4] for u in cs)
        print("R12_V28_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
