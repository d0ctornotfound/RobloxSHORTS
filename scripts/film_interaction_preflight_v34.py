"""Round 12 iteration 34: low-angle native self-visibility and full-head correction.
Change only static marks and static body yaw; retain exact actor tracks,
fixed well, class, roll limit and all native gates.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base
import film_interaction_preflight_v25 as v25
RUN=46418624220
PRESERVE={**v25.PRESERVE,'sh23-1609':0}
UNRESOLVED={'sh30-2060'}

def candidates(t):
    key=t["key"];latest,_=v23.load(t,33);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==0 and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v34_preserved_seed"]={"source_iteration":33,"source_trial":0}
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    failed=set()
    for iteration in (21,22,23,24,25,26,27,28,29,30,31,32,33):
        prev,_=v23.load(t,iteration)
        for q in prev["trials"]:
            for field in ("rejected_task","task"):
                if q.get(field):failed.add(v23.signature(q[field]))
    seeds=[(33,q) for q in latest["trials"] if q.get("still_sha256") and q.get("task") and q.get("physical_clearance_all_frames") and not q.get("pass")]
    assert {q["trial"] for _,q in seeds}=={0,27}
    seen=set()
    for iteration,q in seeds:
        seed=q["task"];p=seed["stage"]["behaviour"]["composition"];c=q["camera_fit"]
        h,l=p["pair"];side=int(p["static_fit_options"].get("camera_side",1))
        a=base.norm(tuple(p["interaction_axis"]));perp=base.norm(tuple(p["camera_axis"][:2]))
        hd,ld=v23.opening_angles(p)
        # Native failed stills show severe down-angle, excessive pavement,
        # lateral clipping and narrator self-occlusion. Search eye-level
        # optics, not further increases in theoretical focal slack.
        variants=[(0.,0.,0.,0.,0.,0.)]
        for ah,al in ((-3.,0.),(-2.,0.),(-1.,0.),(1.,0.),(2.,0.),(3.,0.),(-2.,1.),(2.,-1.),(-1.,-1.),(1.,1.)):
            variants.append((0.,0.,ah,al,0.,0.))
        for ds,stagger in ((-.003,-.004),(-.003,.004),(.004,-.008),(.004,.008),(.01,-.008),(.01,.008)):
            variants.append((ds,stagger,0.,0.,0.,0.))
        for dh,dl in ((.008,0.),(-.008,0.),(0.,.008),(0.,-.008)):
            variants.append((.004,0.,0.,0.,dh,dl))
        off=float(c["azimuth_offset"]);roll=float(c["roll_deg"])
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
            for family in (("eye","low","moderate","opposite") if not any((ds,stagger,ah,al,dh,dl)) else ("eye",)):
                v=v23.optical_refit(u,c,p["interaction_mode"]);pp=v["stage"]["behaviour"]["composition"];o=pp["static_fit_options"]
                # Do not seed the optimizer with the failed extreme camera
                # tilt/shift. New static eye-height positions only.
                pp.pop("optical_seed_camera",None)
                if family=="eye":
                    distances=[2.,2.5,3.,3.5,4.,4.5]
                    elevations=[-.15,-.05,.05,.15,.25]
                    aims=[(0.,-.3),(0.,0.),(0.,.3),(-.2,.15),(.2,.15)]
                elif family=="low":
                    distances=[1.75,2.,2.25,2.5,2.75]
                    elevations=[-.25,-.15,-.05,.05]
                    aims=[(0.,-.45),(0.,-.15),(0.,.15),(-.3,0.),(.3,0.)]
                elif family=="moderate":
                    distances=[2.5,3.,3.5,4.,4.5,5.]
                    elevations=[.15,.25,.35,.45,.55]
                    aims=[(0.,0.),(0.,.35),(0.,.7),(0.,1.05),(-.25,.5),(.25,.5)]
                else:
                    distances=[2.,2.75,3.5,4.25]
                    elevations=[-.12,0.,.12,.24,.36]
                    aims=[(0.,-.25),(0.,.1),(0.,.45),(-.25,.1),(.25,.1)]
                o.update(camera_side=(-side if family=="opposite" else side),orthogonal_axis=True,
                    offsets=[-24,-16,-8,-4,0,4,8,16,24],
                    distances=distances,elevations=elevations,
                    rolls=[-24,-16,-8,0,8,16,24],
                    static_aim_offsets=aims,head_center_y=[.42,.52,.62,.72])
                pp["staging_version"]=35
                pp["v34_stagger"]={"source_iteration":iteration,"source_trial":q["trial"],"delta":[ds,stagger,ah,al,dh,dl],"side":o["camera_side"],"family":family}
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
    proof=v23.ROOT/"iteration33";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==33 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v34_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert any(u["stage"]["behaviour"]["composition"]["v34_stagger"]["delta"][0]<0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v34_stagger"]["delta"][1]>0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v34_stagger"]["delta"][1]<0 for u in cs)
        print("R12_V34_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
