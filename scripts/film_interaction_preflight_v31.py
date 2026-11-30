"""Round 12 iteration 31: target-specific axial clearance and native-range perspective refinement.
Change only static marks and static body yaw; retain exact actor tracks,
fixed well, class, roll limit and all native gates.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base
import film_interaction_preflight_v25 as v25
RUN=46399611408
PRESERVE=v25.PRESERVE
UNRESOLVED=v25.UNRESOLVED

def candidates(t):
    key=t["key"];latest,_=v23.load(t,30);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==0 and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v31_preserved_seed"]={"source_iteration":30,"source_trial":0}
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    records=[];failed=set()
    for iteration in (21,22,23,24,25,26,27,28,29,30):
        prev,_=v23.load(t,iteration)
        for q in prev["trials"]:
            if q.get("rejected_task"):failed.add(v23.signature(q["rejected_task"]))
            if iteration in (30,) and (q.get("focal_precheck") or {}).get("best_readable_camera"):records.append((iteration,q))
    records.sort(key=lambda iq:-iq[1]["focal_precheck"]["readable_ratio"])
    families=set();seeds=[]
    for iteration,q in records:
        p=q["rejected_task"]["stage"]["behaviour"]["composition"]
        sig=json.dumps([p["marks"],p["root_yaws"],p.get("compact_seat"),p.get("support")],sort_keys=True)
        if sig in families:continue
        families.add(sig);seeds.append((iteration,q))
        if len(seeds)==2:break
    seen=set()
    for iteration,q in seeds:
        seed=q["rejected_task"];p=seed["stage"]["behaviour"]["composition"];c=q["focal_precheck"]["best_readable_camera"]
        h,l=p["pair"];side=int(p["static_fit_options"].get("camera_side",1))
        a=base.norm(tuple(p["interaction_axis"]));perp=base.norm(tuple(p["camera_axis"][:2]))
        hd,ld=v23.opening_angles(p)
        # Shot 23 improved at the negative axial edge of v30.
        # Shot 30D improved with positive lateral staggering and support
        # rise, but its best unconstrained lens was outside the native range.
        # Explore distinct new offsets around each measured native stage.
        variants=[]
        if key=="sh23-1609":
            for ds in (-.055,-.04,-.025,-.015,-.005):
                for stagger in (-.025,-.01,.01,.025):
                    variants.append((ds,stagger,0.,0.,0.,0.))
            for ds,stagger in ((-.025,-.015),(-.04,.015),(-.015,.025)):
                for dh,dl in ((-.015,0.),(.015,0.),(0.,-.015),(0.,.015)):
                    variants.append((ds,stagger,0.,0.,dh,dl))
            for ah,al in ((-2.,0.),(2.,0.),(0.,-2.),(0.,2.),(-1.,1.),(1.,-1.)):
                variants.append((-.03,.01,ah,al,0.,0.))
        else:
            for ds in (-.035,-.02,-.01,.01,.025):
                for stagger in (-.02,-.005,.02,.045):
                    variants.append((ds,stagger,0.,0.,0.,0.))
            for ds,stagger in ((-.015,.025),(.01,.035),(-.025,-.015)):
                for dh,dl in ((.015,0.),(-.015,0.),(0.,.015),(0.,-.015)):
                    variants.append((ds,stagger,0.,0.,dh,dl))
            for ah,al in ((-2.,0.),(2.,0.),(0.,-2.),(0.,2.),(-1.,1.),(1.,-1.)):
                variants.append((-.01,.03,ah,al,0.,0.))
        off=float(c["offset_deg"]);d=float(c["distance"]);e=float(c["elevation"]);roll=float(c["roll_deg"])
        grid=lambda v,ds,lo,hi:sorted({round(max(lo,min(hi,v+x)),4) for x in ds})
        for ds,stagger,ah,al,dh,dl in variants:
            # Start from the precise measured stage, preserve original yaw
            # except explicit small world-space yaw perturbations.
            u=base.refine_stage(t,seed,ds,dh,dl,(hd+ah,ld+al),[-32,-24,-16,-8,0,8,16,24,32])
            if u is None:continue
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
            u=v23.optical_refit(u,c,p["interaction_mode"]);pp=u["stage"]["behaviour"]["composition"];o=pp["static_fit_options"]
            o.update(camera_side=side,orthogonal_axis=True,
                offsets=grid(off,(-3,-1.5,0.,1.5,3),-32,32),
                distances=([3.,4.,5.,6.,7.] if key=='sh23-1609' else [5.,6.,7.,8.,9.]),
                elevations=grid(e,(-.12,-.06,0.,.06,.12),-.18,1.4),
                rolls=grid(roll,(-9,-4.5,0.,4.5,9),-32,32),
                static_aim_offsets=[(0.,.65),(0.,.95),(0.,1.25),(0.,1.55),(-.45,1.),(.45,1.)],
                head_center_y=[.40,.55,.70])
            pp["staging_version"]=32
            pp["v31_stagger"]={"source_iteration":iteration,"source_trial":q["trial"],"delta":[ds,stagger,ah,al,dh,dl],"side":side}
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
    proof=v23.ROOT/"iteration30";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==30 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v31_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert any(u["stage"]["behaviour"]["composition"]["v31_stagger"]["delta"][0]<0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v31_stagger"]["delta"][1]>0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v31_stagger"]["delta"][1]<0 for u in cs)
        print("R12_V31_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
