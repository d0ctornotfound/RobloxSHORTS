"""Round 12 iteration 24: resolve only the two unselected paired shots.
Fresh native reproduction of the nine selected stages. No acceptance changes.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base

RUN=46343298899
PRESERVE={"sh24-1657":12,"sh25-1677":20,"sh26-1745":0,"sh27-1807":0,
          "sh28-1883":0,"sh29-1934":35,"sh30-1978":0,"sh30-2006":0,"sh30-2033":1}
UNRESOLVED={"sh23-1609","sh30-2060"}

def expanded(seed,c,mode,kind):
    u=v23.optical_refit(seed,c,mode)
    p=u["stage"]["behaviour"]["composition"];o=p["static_fit_options"]
    # Earlier winners at .8 elevation were boundary-limited. Test genuinely
    # new oblique geometry, including lower and nearer camera positions.
    off=float(c.get("offset_deg",c.get("azimuth_offset",0.)))
    limit=19.5 if mode in ("profile","wide") else 32.
    clip=lambda x:max(-limit,min(limit,x))
    o["offsets"]=sorted({round(clip(off+x),3) for x in (-12,-8,-4,-2,0,2,4,8,12)}|{-limit,0.,limit})
    if kind=="high":
        o.update(distances=[4.,5.5,7.,8.5,10.],elevations=[.79,.86,.94,1.04,1.16,1.30],
                 rolls=sorted({-32.,-24.,-16.,-8.,0.,8.,16.,24.,32.,float(c.get("roll_deg",0.))}))
    else:
        o.update(distances=[2.,2.5,3.25,4.,5.,6.5],elevations=[-.12,0.,.12,.28,.45,.62,.8],
                 rolls=[-32.,-24.,-16.,-8.,0.,8.,16.,24.,32.])
    o["head_center_y"]=[.40,.55,.70]
    p["staging_version"]=25
    return u

def candidates(t):
    key=t["key"];latest,root=v23.load(t,23);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==PRESERVE[key] and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        # Existing v23 plan assertion requires this field; its provenance is
        # explicitly iteration 23, not a reused rejected fallback.
        p["v23_preserved_seed"]={"source_iteration":23,"source_trial":selected["trial"]}
        p["v24_preserved_seed"]=copy.deepcopy(p["v23_preserved_seed"])
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    failed=set()
    for iteration in (21,22,23):
        old,_=v23.load(t,iteration)
        for q in old["trials"]:
            if q.get("rejected_task"):failed.add(v23.signature(q["rejected_task"]))
    seen=set()
    def unique(u):
        v23.locked_check(u,t);sig=v23.signature(u)
        if sig in failed or sig in seen:return False
        seen.add(sig);return True
    frontier=sorted([q for q in latest["trials"] if (q.get("focal_precheck") or {}).get("best_readable_camera")],key=lambda q:-q["focal_precheck"]["readable_ratio"])
    assert frontier
    families=set();best=[]
    for q in frontier:
        p=q["rejected_task"]["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("support")],sort_keys=True)
        if sig in families:continue
        families.add(sig);best.append(q)
        if len(best)==3:break
    for q in best:
        seed=q["rejected_task"];p=seed["stage"]["behaviour"]["composition"];mode=p["interaction_mode"];c=q["focal_precheck"]["best_readable_camera"]
        for kind in ("high","near"):
            u=expanded(seed,c,mode,kind)
            u["stage"]["behaviour"]["composition"]["v24_frontier"]={"source_iteration":23,"source_trial":q["trial"],"kind":kind,"ratio":q["focal_precheck"]["readable_ratio"]}
            if unique(u):yield u
    # Recover collision-rejected stages by increasing physical separation
    # slightly while independently tuning vertical support and yaw. Exact
    # evaluated mesh/ray tests retain authority over every proposal.
    for q in best[:2]:
        seed=q["rejected_task"];p=seed["stage"]["behaviour"]["composition"];mode=p["interaction_mode"];c=q["focal_precheck"]["best_readable_camera"]
        hd,ld=v23.opening_angles(p);side=p.get("static_fit_options",{}).get("camera_side",1)
        clamp=lambda x:max(-19.8,min(19.8,x))
        variants=[]
        for ds in (.015,.045,.08,.12):
            for dh,dl,ah,al in ((.10,0.,2.,2.),(0.,-.10,2.,2.),(.16,0.,0.,0.),(0.,-.16,0.,0.),
                                  (.06,0.,-2.,2.),(0.,-.06,2.,-2.),(.0,0.,-5.,-5.)):
                variants.append((ds,dh,dl,side*ah,side*al))
        for ds,dh,dl,ah,al in variants:
            u=base.refine_stage(t,seed,ds,dh,dl,(clamp(hd+ah),clamp(ld+al)),[-32,-24,-16,-8,0,8,16,24,32])
            if u is None:continue
            pp=u["stage"]["behaviour"]["composition"]
            if pp.get("support"):pp["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
            u=expanded(u,c,mode,"high")
            u["stage"]["behaviour"]["composition"]["v24_frontier"]={"source_iteration":23,"source_trial":q["trial"],"kind":"collision-recovery","delta":[ds,dh,dl,ah,al]}
            if unique(u):yield u
        # Opposite signed openings / relative levels and nearer cameras are
        # an independent perspective family, not the same grid re-run.
        for ds,dh,dl,ah,al in ((.025,.08,0.,-6.,-6.),(.04,0.,-.08,-6.,-6.),
                                (.055,.12,0.,-3.,-5.),(.055,0.,-.12,-5.,-3.),
                                (.025,0.,.03,-4.,2.),(.025,.03,0.,2.,-4.),
                                (0.,.025,0.,0.,0.),(0.,0.,-.025,0.,0.)):
            u=base.refine_stage(t,seed,ds,dh,dl,(clamp(hd+side*ah),clamp(ld+side*al)),[-32,-24,-16,-8,0,8,16,24,32])
            if u is None:continue
            pp=u["stage"]["behaviour"]["composition"]
            if pp.get("support"):pp["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
            u=expanded(u,c,mode,"near")
            u["stage"]["behaviour"]["composition"]["v24_frontier"]={"source_iteration":23,"source_trial":q["trial"],"kind":"near-stage","delta":[ds,dh,dl,ah,al]}
            if unique(u):yield u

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
    proof=v23.ROOT/"iteration23";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==23 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v24_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert any(u["stage"]["behaviour"]["composition"].get("v24_frontier",{}).get("kind")=="high" for u in cs)
            assert any(u["stage"]["behaviour"]["composition"].get("v24_frontier",{}).get("kind")=="near" for u in cs)
        print("R12_V24_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
