"""Round 12 iteration 36: diagnose proposal filters and native-test close intermediate camera poses.
Change only static marks and static body yaw; retain exact actor tracks,
fixed well, class, roll limit and all native gates.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base
import film_interaction_preflight_v25 as v25
RUN=46431967991
PRESERVE={**v25.PRESERVE,'sh23-1609':0}
UNRESOLVED={'sh30-2060'}

def candidates(t):
    key=t["key"];latest,_=v23.load(t,35);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==0 and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v36_preserved_seed"]={"source_iteration":35,"source_trial":0}
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    failed=set()
    for iteration in (21,22,23,24,25,26,27,28,29,30,31,32,33,34,35):
        prev,_=v23.load(t,iteration)
        for q in prev["trials"]:
            for field in ("rejected_task","task"):
                if q.get(field):failed.add(v23.signature(q[field]))
    # Iteration35 proved positive optical slack but had no shortlist
    # candidate. Start from its distinct unrendered measured proposals.
    seeds=[(35,q) for q in latest["trials"] if q["trial"] in (3,23,7,27) and (q.get("focal_precheck") or {}).get("best_readable_camera")]
    assert {q["trial"] for _,q in seeds}=={3,23,7,27}
    assert all(q["focal_precheck"]["readable_ratio"]>=1 for _,q in seeds)
    seen=set()
    for iteration,q in seeds:
        seed=q["rejected_task"];p=seed["stage"]["behaviour"]["composition"];c=q["focal_precheck"]["best_readable_camera"]
        h,l=p["pair"];side=int(p["static_fit_options"].get("camera_side",1))
        a=base.norm(tuple(p["interaction_axis"]));perp=base.norm(tuple(p["camera_axis"][:2]))
        hd,ld=v23.opening_angles(p)
        # New close-range optics and minute static variants. No previously
        # rejected camera is locked; all candidates undergo native checks.
        variants=[(0.,0.,0.,0.,0.,0.)]
        for ah,al in ((-1.,0.),(1.,0.),(2.,0.),(0.,-1.),(0.,1.),(1.,-1.)):
            variants.append((0.,0.,ah,al,0.,0.))
        for ds,stagger in ((-.003,-.004),(-.003,.004),(.004,-.008),(.004,.008)):
            variants.append((ds,stagger,0.,0.,0.,0.))
        off=float(c["offset_deg"]);roll=float(c["roll_deg"])
        grid=lambda v,ds,lo,hi:sorted({round(max(lo,min(hi,v+x)),4) for x in ds})
        for ds,stagger,ah,al,dh,dl in variants:
            # Start from the precise measured stage, preserve original yaw
            # except explicit small world-space yaw perturbations.
            u=copy.deepcopy(seed) if not any((ds,stagger,ah,al,dh,dl)) else base.refine_stage(t,seed,ds,dh,dl,(hd+ah,ld+al),[-32,-24,-16,-8,0,8,16,24,32])
            if u is None:continue
            if any((ds,stagger,ah,al,dh,dl)):
                pp=u["stage"]["behaviour"]["composition"];sc=u["stage"]["declared_scene"]
                hp=list(pp["marks"][h]);lp=list(pp["marks"][l])
                for j in range(2):
                    hp[j]-=perp[j]*stagger/2
                    lp[j]+=perp[j]*stagger/2
                newaxis=base.norm(tuple(lp[j]-hp[j] for j in range(2)))
                newperp=(-newaxis[1],newaxis[0])
                if sum(newperp[j]*perp[j] for j in range(2))<0:newperp=tuple(-v for v in newperp)
                pp.update(marks={h:hp,l:lp},interaction_axis=list(newaxis),camera_axis=[*newperp,0.])
                sc["standing"][h]["position"]=hp
                if l in sc["standing"]:sc["standing"][l]["position"]=lp
                else:sc["seat_marks"][l]["xyz"]=lp
                if pp.get("support"):
                    cid=pp["support"]["actor"];pp["support"].update(position=pp["marks"][cid][:2],evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
            for family in (("close","intermediate","measured") if not any((ds,stagger,ah,al,dh,dl)) else ("close",)):
                v=v23.optical_refit(u,c,p["interaction_mode"]);pp=v["stage"]["behaviour"]["composition"];o=pp["static_fit_options"]
                # Use the search-only diagnostic option; strict native well
                # rays, face/head gates, lens/shift limits and aggregate remain.
                if family=="close":
                    distances=[1.6,1.75,1.9,2.1,2.3]
                    elevations=[.30,.36,.42,.48,.54]
                    aims=[(0.,.15),(0.,.45),(0.,.75),(0.,1.05),(0.,1.35),(-.15,.75),(.15,.75)]
                elif family=="intermediate":
                    distances=[2.1,2.35,2.5,2.75,3.]
                    elevations=[.38,.44,.50,.56,.62]
                    aims=[(0.,.35),(0.,.65),(0.,.95),(0.,1.25),(-.2,.95),(.2,.95)]
                else:
                    distances=grid(float(c["distance"]),(-.12,0.,.12,.24),1.5,4.)
                    elevations=grid(float(c["elevation"]),(-.08,-.04,0.,.04,.08),.15,.8)
                    aims=[(0.,.4),(0.,.7),(0.,1.),(0.,1.3),(0.,1.6),(-.15,1.),(.15,1.)]
                o.update(camera_side=side,orthogonal_axis=True,partial_landmark_search=True,
                    offsets=grid(off,(-5,-3,-1.5,0.,1.5,3,5),-24,24),
                    distances=distances,elevations=elevations,
                    rolls=grid(roll,(-9,-6,-3,0.,3,6,9),-32,32),
                    static_aim_offsets=aims,head_center_y=[.25,.35,.45,.55,.65,.75])
                pp["staging_version"]=37
                pp["v36_stagger"]={"source_iteration":iteration,"source_trial":q["trial"],"delta":[ds,stagger,ah,al,dh,dl],"side":o["camera_side"],"family":family}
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
    proof=v23.ROOT/"iteration35";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==35 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v36_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert any(u["stage"]["behaviour"]["composition"]["v36_stagger"]["delta"][0]<0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v36_stagger"]["delta"][1]>0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v36_stagger"]["delta"][1]<0 for u in cs)
        print("R12_V36_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
