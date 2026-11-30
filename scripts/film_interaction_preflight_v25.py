"""Round 12 iteration 25: transfer measured successful seated-pair staging.
Only static scene placement is transferred. Target shot's actor tracks,
expressions, class, well and timing remain untouched. Same native gates.
"""
import copy,sys,json,math
import film_interaction_preflight_v23 as v23
import film_interaction_preflight_v22 as base
RUN=46358734051
PRESERVE={k:0 for k in ("sh24-1657","sh25-1677","sh26-1745","sh27-1807","sh28-1883","sh29-1934","sh30-1978","sh30-2006","sh30-2033")}
UNRESOLVED={"sh23-1609","sh30-2060"}
DONORS=("sh24-1657","sh26-1745","sh30-2006")

def transplant(t,seed,donor):
    u=copy.deepcopy(seed);s=u["stage"];p=s["behaviour"]["composition"];sc=s["declared_scene"]
    d=donor["task"]["stage"];dp=d["behaviour"]["composition"];ds=d["declared_scene"]
    h,l=p["pair"];dh,dl=dp["pair"]
    assert h==dh=="narrator" and l in sc["seated"] and dl in ds["seated"]
    for key in ("interaction_axis","camera_axis","rim_azimuth_deg"):
        p[key]=copy.deepcopy(dp[key])
    p["marks"]={h:copy.deepcopy(dp["marks"][dh]),l:copy.deepcopy(dp["marks"][dl])}
    p["root_yaws"]={h:dp["root_yaws"][dh],l:dp["root_yaws"][dl]}
    sc["standing"][h].update(position=copy.deepcopy(p["marks"][h]),yaw_deg=p["root_yaws"][h])
    sc["seat_marks"][l].update(xyz=copy.deepcopy(p["marks"][l]),yaw_deg=p["root_yaws"][l])
    p["compact_seat"]={l:copy.deepcopy(dp["compact_seat"][dl])}
    p["seat_staging"]={"actor":l,"static_leg_adapter":True,"declared_ground_z":p["marks"][l][2]}
    p.pop("seat_foot_support",None);p.pop("support",None);p.pop("locked_camera",None)
    if p["marks"][l][2]:p["seat_foot_support"]={"actor":l,"top_z":p["marks"][l][2]}
    z=p["marks"][h][2]
    if z:p["support"]={"actor":h,"top_z":z,"position":p["marks"][h][:2],"dimensions":[.98,.96,z],"evaluated_sole_support":True,"swept_sole_support":True,"sole_margin":.10}
    p["static_fit_options"]=copy.deepcopy(dp["static_fit_options"])
    p["static_roll_deg"]=dp.get("static_roll_deg",0.)
    return u

def fit(u,c,side):
    u=v23.optical_refit(u,c,"open_two",True)
    p=u["stage"]["behaviour"]["composition"];o=p["static_fit_options"]
    o.update(camera_side=side,orthogonal_axis=True,offsets=[-30,-24,-18,-12,-6,0,6,12,18,24,30],distances=[3.,5.,7.5,9.,11.],
             elevations=[.20,.40,.60,.75,.85,.95,1.05],rolls=[-32,-24,-16,-8,0,8,16,24,32],head_center_y=[.4,.55,.7])
    p["staging_version"]=26
    return u

def candidates(t):
    key=t["key"];latest,root=v23.load(t,24);selected=latest.get("selected")
    if key in PRESERVE:
        assert selected and selected["trial"]==0 and selected["pass"] and selected["physical_clearance_all_frames"]
        u=copy.deepcopy(selected["task"]);p=u["stage"]["behaviour"]["composition"]
        p["locked_camera"]=copy.deepcopy(selected["camera_fit"])
        p["v25_preserved_seed"]={"source_iteration":24,"source_trial":0}
        v23.locked_check(u,t);yield u;return
    assert key in UNRESOLVED and selected is None
    frontier=sorted([q for q in latest["trials"] if (q.get("focal_precheck") or {}).get("best_readable_camera")],key=lambda q:-q["focal_precheck"]["readable_ratio"])
    seed=frontier[0]["rejected_task"]
    failed=set()
    for iteration in (21,22,23,24):
        old,_=v23.load(t,iteration)
        failed.update(v23.signature(q["rejected_task"]) for q in old["trials"] if q.get("rejected_task"))
    seen=set()
    # Start with exactly the measured successful seated placements, then
    # explore only small separation, support height and yaw changes.
    variants=[(0.,0.,0.,0.,0.),(.03,0.,0.,0.,0.),(-.025,0.,0.,0.,0.),(.06,0.,0.,0.,0.),
      (0.,0.,.07,0.,0.),(0.,0.,-.07,0.,0.),(0.,0.,.14,0.,0.),(0.,0.,-.14,0.,0.),
      (.025,0.,.06,3.,3.),(.025,0.,-.06,3.,3.),(.025,0.,.06,-3.,-3.),(.025,0.,-.06,-3.,-3.),
      (0.,0.,0.,3.,0.),(0.,0.,0.,0.,3.),(0.,0.,0.,-3.,0.),(0.,0.,0.,0.,-3.),
      (.04,.06,0.,2.,2.),(.04,-.06,0.,-2.,-2.)]
    clamp=lambda x:max(-19.8,min(19.8,x))
    for donor_key in DONORS:
        dr=base.read(v23.ROOT/"iteration24"/("composition-"+donor_key)/"selection.json")["selected"]
        assert dr and dr["pass"] and dr["physical_clearance_all_frames"]
        transplanted=transplant(t,seed,dr);p=transplanted["stage"]["behaviour"]["composition"]
        hd,ld=v23.opening_angles(p);side=p["static_fit_options"].get("camera_side",1);c=dr["camera_fit"]
        for ds,dh,dl,ah,al in variants:
            if not any((ds,dh,dl,ah,al)):u=copy.deepcopy(transplanted)
            else:u=base.refine_stage(t,transplanted,ds,dh,dl,(clamp(hd+side*ah),clamp(ld+side*al)),[-32,-24,-16,-8,0,8,16,24,32])
            if u is None:continue
            pp=u["stage"]["behaviour"]["composition"]
            if pp.get("support"):pp["support"].update(evaluated_sole_support=True,swept_sole_support=True,sole_margin=.10)
            u=fit(u,c,side)
            pp=u["stage"]["behaviour"]["composition"]
            pp["v25_donor"]={"key":donor_key,"source_iteration":24,"source_trial":0,"delta":[ds,dh,dl,ah,al]}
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
    proof=v23.ROOT/"iteration24";report=base.read(proof/"composition_preflight.json");audit=base.read(proof/"independent_archive_audit.json")
    assert not report["pass"] and audit["run_id"]==RUN and audit["iteration"]==24 and audit["all_archive_tree_exact_match"] and not audit["numeric_gate_pass"]
    assert {x["key"] for x in new}==set(PRESERVE)|UNRESOLVED
    for x,t in zip(old,new):assert x["stage"]["behaviour"]["actors"]==t["stage"]["behaviour"]["actors"]
    for t in new:
        cs=list(candidates(t));assert cs,t["key"]
        if t["key"] in PRESERVE:
            assert len(cs)==1 and cs[0]["stage"]["behaviour"]["composition"]["v25_preserved_seed"]["source_trial"]==PRESERVE[t["key"]]
        else:
            assert {u["stage"]["behaviour"]["composition"]["v25_donor"]["key"] for u in cs}==set(DONORS)
        print("R12_V25_GENERATOR_VALIDATED",t["key"],len(cs),file=sys.stderr)
    print(json.dumps({"include":[{"key":t["key"],"task":json.dumps(t,separators=(",",":"))} for t in new]},separators=(",",":")))

if __name__=="__main__":main()
