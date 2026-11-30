"""Round 12 iteration 35: intermediate-elevation native visibility and framing search.
Change only static marks and static body yaw; retain exact actor tracks,
fixed well, class, roll limit and all native gates.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base
import film_interaction_preflight_v25 as v25
RUN=46423838162
PRESERVE={**v25.PRESERVE,'sh23-1609':0}
UNRESOLVED={'sh30-2060'}

def candidates(t):
    key=t["key"];latest,_=v23.load(t,34);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==0 and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v35_preserved_seed"]={"source_iteration":34,"source_trial":0}
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    failed=set()
    for iteration in (21,22,23,24,25,26,27,28,29,30,31,32,33,34):
        prev,_=v23.load(t,iteration)
        for q in prev["trials"]:
            for field in ("rejected_task","task"):
                if q.get(field):failed.add(v23.signature(q[field]))
    previous,_=v23.load(t,33)
    seeds=[(33,q) for q in previous["trials"] if q.get("still_sha256") and q.get("task") and q.get("physical_clearance_all_frames") and not q.get("pass")]
    assert {q["trial"] for _,q in seeds}=={0,27}
    seen=set()
    for iteration,q in seeds:
        seed=q["task"];p=seed["stage"]["behaviour"]["composition"];c=q["camera_fit"]
        h,l=p["pair"];side=int(p["static_fit_options"].get("camera_side",1))
        a=base.norm(tuple(p["interaction_axis"]));perp=base.norm(tuple(p["camera_axis"][:2]))
        hd,ld=v23.opening_angles(p)
        # Bracket the measured native failure at high elevation and the
        # lower-angle focal conflict. Exact v33 physically clear stages
        # remain diagnostic seeds; all new camera grids are fresh.
        variants=[(0.,0.,0.,0.,0.,0.)]
        for ah,al in ((-2.,0.),(-1.,0.),(1.,0.),(2.,0.),(0.,-1.),(0.,1.),(1.,-1.),(1.,1.)):
            variants.append((0.,0.,ah,al,0.,0.))
        for ds,stagger in ((-.003,-.004),(-.003,.004),(.004,-.008),(.004,.008)):
            variants.append((ds,stagger,0.,0.,0.,0.))
        for dh,dl in ((.006,0.),(-.006,0.),(0.,.006),(0.,-.006)):
            variants.append((.003,0.,0.,0.,dh,dl))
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
            for family in (("transition_low","transition_mid","transition_high","near_intermediate") if not any((ds,stagger,ah,al,dh,dl)) else ("transition_mid",)):
                v=v23.optical_refit(u,c,p["interaction_mode"]);pp=v["stage"]["behaviour"]["composition"];o=pp["static_fit_options"]
                # Exclude extreme optical seed and its shift_y near -.65;
                # search new native cameras using unchanged ray gates.
                pp.pop("optical_seed_camera",None)
                if family=="transition_low":
                    distances=[2.25,2.5,2.75,3.,3.25]
                    elevations=[.38,.42,.46,.50,.54]
                    aims=[(0.,.65),(0.,.85),(0.,1.05),(0.,1.25),(-.15,.95),(.15,.95)]
                elif family=="transition_mid":
                    distances=[2.5,3.,3.5,4.]
                    elevations=[.48,.53,.58,.63,.68]
                    aims=[(0.,.85),(0.,1.05),(0.,1.25),(0.,1.45),(-.15,1.15),(.15,1.15)]
                elif family=="transition_high":
                    distances=[2.75,3.,3.25,3.5,4.]
                    elevations=[.62,.66,.70,.74,.78]
                    aims=[(0.,.9),(0.,1.15),(0.,1.4),(0.,1.65),(-.2,1.3),(.2,1.3)]
                else:
                    distances=[1.75,2.,2.25,2.5]
                    elevations=[.42,.50,.58,.66,.74]
                    aims=[(0.,.55),(0.,.85),(0.,1.15),(0.,1.45),(-.15,1.),(.15,1.)]
                o.update(camera_side=side,orthogonal_axis=True,
                    offsets=[-12,-8,-4,0,2.5,4.5,6.5,8,10,12,16],
                    distances=distances,elevations=elevations,
                    rolls=[-20,-16,-12,-9,-6,-3,0,6,12,20],
                    static_aim_offsets=aims,head_center_y=[.40,.48,.56,.64])
                pp["staging_version"]=36
                pp["v35_stagger"]={"source_iteration":iteration,"source_trial":q["trial"],"delta":[ds,stagger,ah,al,dh,dl],"side":o["camera_side"],"family":family}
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
    proof=v23.ROOT/"iteration34";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==34 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v35_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert any(u["stage"]["behaviour"]["composition"]["v35_stagger"]["delta"][0]<0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v35_stagger"]["delta"][1]>0 for u in cs)
            assert any(u["stage"]["behaviour"]["composition"]["v35_stagger"]["delta"][1]<0 for u in cs)
        print("R12_V35_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
