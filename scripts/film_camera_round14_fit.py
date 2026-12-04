"""Story-agnostic swept camera search with exact native acceptance.
All actors, geometry and performance are supplied by caller. No gate changes.
Analytic projection proposes; native ray and full-frame replay decide.
"""
import math,json,os
from pathlib import Path
import numpy as np

def fit(scene,cam,actors,spec,frame,sample_pose,n):
    import bpy
    from mathutils import Vector
    from film_interaction import head_points, head_bounds, axis_measure, landmark_screen
    from film_direction import face_points, face_facing
    from library_camera import project
    from film_composition import backdrop
    from film_behaviour import camera_calibrated
    from saying_hi_correction import meshes, object_visibility
    p=spec["composition"]; h,l=p["pair"]; mode=p["interaction_mode"]
    single=mode.endswith("single"); focus=l if mode in ("listener_single","ots_speaker") else h
    other=l if focus==h else h
    required=[focus] if single else [h,l]
    readable=[focus] if single or mode.startswith("ots") else required
    min_face=.24 if single else .18
    dot_min=.35 if single or mode.startswith("ots") else .12
    own_min=.80 if single else .72 if mode.startswith("ots") else .65
    seed=p["round13_camera_seed"]; opts=p["round13_search"]; axis=np.asarray((*p["interaction_axis"],0.),float)
    axis/=np.linalg.norm(axis); mid=np.mean([p["marks"][h],p["marks"][l]],axis=0)
    z=np.array((0.,0.,1.))
    def unit(x):return x/max(1e-10,np.linalg.norm(x))
    def sector(pos):
        a=pos-mid;a[2]=0;v=float(unit(a)@axis)
        return abs(v)<=.35 if mode in ("profile","wide") else abs(v)<=.55 if mode=="open_two" else v>=.38 if mode in ("ots_listener","speaker_single") else v<=-.38
    saved=(cam.data.lens,cam.data.shift_x,cam.data.shift_y)
    def rect(sx,sy):
        cam.data.lens=50.;cam.data.shift_x=sx;cam.data.shift_y=sy
        vf=cam.data.view_frame(scene=scene)
        return np.array([min(v.x/-v.z for v in vf),max(v.x/-v.z for v in vf),min(v.y/-v.z for v in vf),max(v.y/-v.z for v in vf)])
    rr=rect(0,0); w=rr[1]-rr[0]; hh=rr[3]-rr[2]
    centre=np.array((-rr[0]/w,-rr[2]/hh));gain=np.array((1/(50*w),1/(50*hh)))
    shift_gain=np.array((-(rect(.1,0)[0]-rr[0])/w/.1,-(rect(0,.1)[2]-rr[2])/hh/.1))
    cam.data.lens,cam.data.shift_x,cam.data.shift_y=saved
    assert np.all(np.abs(shift_gain)>.1)
    poses=[]
    for j in range(n):
        sample_pose(j)
        heads={k:np.asarray([tuple(v) for v in head_points(actors[k])],float) for k in required}
        faces={k:np.asarray([tuple(v) for v in face_points(actors[k])],float) for k in (h,l)}
        normals={k:unit(np.cross(v[1]-v[0],v[3]-v[0])) for k,v in faces.items()}
        poses.append((heads,faces,normals))
    sample_pose(0)
    aim0=np.mean([np.mean(poses[n//2][1][k],axis=0) for k in required],axis=0)
    seedpos=np.array(seed["position"]); seedaim=np.array(seed["target"])
    def path(pos,aim,lens,j,policy):
        # Same physical law as film_camera_motion.camera_path.
        t=motion_seconds(j,n,policy); d=pos-aim; dist=np.linalg.norm(d); lat=unit(np.cross(z,d))
        delta=lat*float(policy["direction"])*float(policy["truck_nominal_px_per_frame"])*30*t*dist*float(cam.data.sensor_width)/lens/180
        rate=float(policy["log_scale_rate_per_second"]); mix=float(policy.get("focal_share",0.))
        return aim+unit(d)*dist*math.exp(-rate*(1-mix)*t)+delta,aim+delta,lens*math.exp(rate*mix*t)
    def optical(pos,aim,roll,lens,policy,indices):
        lo=np.full(2,np.inf);hi=np.full(2,-np.inf);small=1e9;ratio=1.;fd=1.;others=[]
        th=math.radians(roll);cs=math.cos(th);sn=math.sin(th)
        for j in indices:
            heads,faces,normals=poses[j];origin,target,actual_lens=path(pos,aim,lens,j,policy)
            if not sector(origin):return None
            f=unit(target-origin);r=unit(np.cross(f,z));u=np.cross(r,f)
            right=cs*r+sn*u;up=-sn*r+cs*u
            def proj(v):
                q=v-origin;d=q@f
                if np.min(d)<=.01:return None
                return np.column_stack(((q@right)/d,(q@up)/d))*gain*actual_lens+centre
            scales=[]
            for k in required:
                b=proj(heads[k]);a=proj(faces[k])
                if b is None or a is None:return None
                lo=np.minimum(lo,b.min(axis=0));hi=np.maximum(hi,b.max(axis=0))
                scales.append(float(np.ptp(a[:,1])))
            small=min(small,min(scales));ratio=min(ratio,min(scales)/max(1e-8,max(scales)))
            for k in readable:fd=min(fd,float(normals[k]@unit(origin-faces[k].mean(axis=0))))
            if single:
                ob=proj(faces[other])
                if ob is not None:others.append((ob.min(axis=0),ob.max(axis=0)))
        if small<=0:return None
        span=hi-lo; upper=.95/max(span); lower=min_face/small
        return dict(lo=lo,hi=hi,small=small,ratio=ratio,fd=fd,others=others,focal_ratio=float(upper/lower))
    coarse=sorted(set(round((n-1)*x) for x in (0,.18,.36,.5,.65,.82,1)))
    policies=opts["motion_candidates"]
    repair=bool(opts.get("targeted_repair")); require_well=bool(opts.get("require_landmark"))
    focal_region=opts.get("bounded_focal_region")
    calibrated=opts.get("calibrated_motion")
    from film_camera_motion import motion_seconds,active_interval
    evidence=Path(os.environ["R13_CAMERA_DIAGNOSTICS"]) if os.environ.get("R13_CAMERA_DIAGNOSTICS") else None
    def archive(phase,records):
        if evidence is None:return
        evidence.parent.mkdir(parents=True,exist_ok=True)
        with evidence.open("a") as f:
            for candidate,record in records:f.write(json.dumps({"phase":phase,"camera":candidate,"measurements":record},sort_keys=True)+"\n")
    # Pose-independent camera positions, not actor mark changes. Near-eye
    # candidates compete against smaller changes around the last valid view.
    candidates=[]
    def add(pos,aim,roll):
        # Round 14 exclusively: level roll and camera at actual face height.
        if abs(roll)>3:return
        if np.linalg.norm(pos-aim)<.3 or not sector(pos):return
        candidates.append((np.asarray(pos),np.asarray(aim),float(roll)))
    radial=seedpos-mid;radial[2]=0;radial=unit(radial)
    for yaw in opts["seed_yaw_offsets"]:
        a=math.radians(yaw); rot=np.array(((math.cos(a),-math.sin(a)),(math.sin(a),math.cos(a))))
        for fac in opts["seed_distance_factors"]:
            pos=seedpos.copy();pos[:2]=mid[:2]+fac*(rot@(seedpos[:2]-mid[:2]))
            for zfac in opts["seed_height_factors"]:
                pos[2]=aim0[2]+zfac*(seedpos[2]-aim0[2])
                for roll in (0.,-3.,3.):
                    add(pos.copy(),aim0.copy(),roll)
                    if yaw==0 and fac==1 and zfac==1:add(pos.copy(),seedaim.copy(),roll)
    perp=np.array((axis[1],-axis[0],0.))
    if perp@radial<0:perp=-perp
    offsets=(-20,-15,-8,0,8,15,20) if mode in ("profile","wide") else (-33,-25,-15,0,15,25,33) if mode=="open_two" else tuple((1 if mode in ("ots_listener","speaker_single") else -1)*a for a in (23,30,40,50,60,70,80,87))
    for side in (1,-1):
        for angle in offsets:
            a=math.radians(angle);v=side*perp*math.cos(a)+axis*math.sin(a)
            for dist in opts["distances"]:
                for elev in opts["elevations"]:
                    pos=mid+v*dist;pos[2]=aim0[2]+elev*dist
                    for roll in (0.,-3.,3.):
                        add(pos,aim0,roll)
    for roll in (0.,-3.,3.):add(seedpos,seedaim,roll)
    if opts.get("round14_targeted_retry"):
        # Decouple camera aim from physical viewpoint: the previous search
        # always pointed at face center, missing feasible perspective offsets.
        variant=opts["round14_targeted_retry"]
        base_candidates=list(candidates);candidates.clear()
        if variant=="local":
            for yaw in (0,-3,3,-8,8,-15,15,-25,25):
                th=math.radians(yaw);rot=np.array(((math.cos(th),-math.sin(th)),(math.sin(th),math.cos(th))))
                for fac in (.65,.85,1.,1.2,1.5):
                    pos=seedpos.copy();pos[:2]=mid[:2]+fac*(rot@(seedpos[:2]-mid[:2]))
                    for dz in (-.8,-.35,0.,.35,.8):
                        pos[2]=seedpos[2]+dz
                        aim=seedaim.copy();aim[:2]=mid[:2]+rot@(seedaim[:2]-mid[:2])
                        for roll in (0.,-3.,3.):
                            add(pos.copy(),aim.copy(),roll)
                        for az in (-.45,.45):
                            aim2=aim.copy();aim2[2]+=az;add(pos.copy(),aim2,0.)
        else:
            # One central aim plus two independently offset aims, not four
            # nearly identical optical shifts at each physical viewpoint.
            for pos,aim,roll in base_candidates:
                add(pos,aim,roll)
                if roll==0:
                    span=np.linalg.norm(pos-aim)
                    for dz in (-.10,.10):
                        aim2=aim.copy();aim2[2]+=dz*span;add(pos,aim2,roll)
    if opts.get("round14_native_frontier"):
        # Re-explore measured native near-passes in world position and aim.
        for source in opts.get("native_frontier_seeds",[]):
            pp=np.array(source[0]);aa=np.array(source[1]);rr=float(source[2])
            for dz in (-.25,-.10,0.,.10,.25):
                for dx in (-.12,0.,.12):
                    for dy in (-.12,0.,.12):
                        pos=pp+np.array((dx,dy,dz))
                        for shiftz in (-.18,0.,.18):
                            for roll in (rr,0.,-3.,3.):
                                add(pos.copy(),aa+np.array((0.,0.,shiftz)),roll)
    seen=set();ranked=[];best_reject=0.;reject_counts={k:0 for k in ("ratio","face_height","camera_facing","paired_ratio")}
    def solve(pos,aim,roll,policy,indices,initial):
        lens=float(initial)
        for _ in range(5):
            q=optical(pos,aim,roll,lens,policy,indices)
            if q is None:return None
            updated=max(12.,min(300.,lens*(min_face+.00035)/q["small"]))
            if abs(updated-lens)<.02:break
            lens=updated
        q=optical(pos,aim,roll,lens,policy,indices)
        if q is None:return None
        return lens,q
    def aesthetic(pos,aim,roll,lens,policy):
        elevation=abs(float(pos[2]-aim0[2]))/max(.1,np.linalg.norm(pos[:2]-aim0[:2]))
        # Soft priorities only, never substitutes for native gates.
        return abs(roll)*.04+elevation*1.6+.12*np.linalg.norm(pos-seedpos)/max(.1,np.linalg.norm(seedpos-seedaim))+max(0,lens-110)/300+abs(policy["truck_nominal_px_per_frame"]-.40)*.6+(0.04 if opts.get("round14_targeted_retry") and n>=36 and policy["log_scale_rate_per_second"]<math.log(1.13)*30/(n-1)-1e-9 else 0.)
    frontier=[]
    shift_caps=np.array(opts.get("round14_shift_caps",[.45,.65]),float)
    assert np.all(shift_caps>0) and np.all(shift_caps<=1.5)
    def shift_bounds(m):
        lim=np.abs(shift_gain)*shift_caps;lo=np.maximum(.02515-m["lo"],-lim);hi=np.minimum(.97485-m["hi"],lim)
        return lo,hi
    def deficit(m):
        lo,hi=shift_bounds(m)
        shift_def=float(np.maximum(0,lo-hi).sum()) if opts.get("round14_shift_aware") else 0.
        return (max(0.,1.0005-m["focal_ratio"])*3+max(0.,dot_min-m["fd"])*3+max(0.,min_face-m["small"])*8+(0 if single else max(0.,.67-m["ratio"])*3)+shift_def*4)
    direct_replay=opts.get("round14_direct_landmark_replay",[])
    for pos,aim,roll in ([] if focal_region or calibrated or direct_replay else candidates):
        ident=tuple(np.round(np.r_[pos,aim,roll],4))
        if ident in seen:continue
        seen.add(ident)
        if opts.get("round14_frontier_repair") and len(seen)%256==0:print("R14_PROGRESS optical viewpoints",len(seen),"feasible",len(ranked),flush=True)
        for policy in policies:
            q=solve(pos,aim,roll,policy,coarse,seed["lens"])
            if q is None:continue
            lens,m=q;best_reject=max(best_reject,m["focal_ratio"])
            flags={"ratio":m["focal_ratio"]<1.0005,"face_height":m["small"]<min_face,"camera_facing":m["fd"]<dot_min,"paired_ratio":not single and m["ratio"]<.67}
            for k,v in flags.items():reject_counts[k]+=int(v)
            if opts.get("round14_frontier_repair"):frontier.append((deficit(m),pos,aim,roll,policy,lens,m))
            if any(flags.values()):continue
            ranked.append((aesthetic(pos,aim,roll,lens,policy),pos,aim,roll,policy,lens,m))
    if opts.get("round14_frontier_repair"):
        # Joint deficit, not best marginal focal ratio. Refine a fixed number
        # of diverse near-feasible cameras in independent position and aim axes.
        frontier.sort(key=lambda x:x[0]);starts=[];families0=set()
        for v in frontier:
            _,pos,aim,roll,policy,_,_=v
            k=tuple(np.round(np.r_[pos,aim],0))+(policy["focal_share"],policy["truck_nominal_px_per_frame"])
            if k in families0:continue
            families0.add(k);starts.append(v)
            if len(starts)>=(24 if opts.get("round14_native_frontier") else 16):break
        evaluated=0
        for start in starts:
            best=start
            refine_indices=range(n) if opts.get("round14_exact_frontier") else coarse
            if opts.get("round14_exact_frontier"):
                _,pp,aa,rr,pol,ll,_=start
                initial=solve(pp,aa,rr,pol,refine_indices,ll)
                if initial is None:continue
                ll,mm=initial;best=(deficit(mm),pp,aa,rr,pol,ll,mm)
            for factor in (1.,.4,.15):
                for _ in range(2):
                    score,pos,aim,roll,policy,lens,m=best
                    span=max(.5,np.linalg.norm(pos-aim));lat=unit(np.cross(z,pos-aim))
                    deltas=[(d*span*.10*factor,np.zeros(3),0.) for d in np.vstack((np.eye(3),-np.eye(3)))]
                    deltas += [(np.zeros(3),d*span*.12*factor,0.) for d in (lat,-lat,z,-z)]
                    deltas += [(np.zeros(3),np.zeros(3),r*factor) for r in (-3.,3.)]
                    choices=[best]
                    for dp,da,dr in deltas:
                        pp=pos+dp;aa=aim+da;rr=float(np.clip(roll+dr,-3,3))
                        if not sector(pp) or np.linalg.norm(pp-aa)<.3:continue
                        q=solve(pp,aa,rr,policy,refine_indices,lens);evaluated+=1
                        if q is None:continue
                        ll,mm=q;dd=deficit(mm);best_reject=max(best_reject,mm["focal_ratio"])
                        candidate=(dd,pp,aa,rr,policy,ll,mm);choices.append(candidate)
                        if dd==0:ranked.append((aesthetic(pp,aa,rr,ll,policy),pp,aa,rr,policy,ll,mm))
                    best=min(choices,key=lambda x:x[0])
            archive("r14a4_joint_frontier",[(dict(position=best[1].tolist(),target=best[2].tolist(),roll_deg=best[3],path=best[4]),dict(joint_deficit=best[0],focal_ratio=best[6]["focal_ratio"],face_dot=best[6]["fd"],face_height=best[6]["small"],paired_ratio=best[6]["ratio"]))])
        print("R14_PROGRESS joint refinement",evaluated,"starts",len(starts),"feasible",len(ranked),flush=True)
    ranked.sort(key=lambda x:x[0])
    buckets={}
    for item in ranked:
        _,pos,aim,roll,policy,lens,_=item;v=pos-mid
        key=(round(math.degrees(math.atan2(v[1],v[0]))/15),round(math.degrees(math.atan2(pos[2]-aim0[2],max(.01,np.linalg.norm(pos[:2]-aim0[:2]))))/10),round(np.linalg.norm(v[:2])/3),policy.get("focal_share",0.))
        buckets.setdefault(key,[]).append(item)
    ranked=[g[i] for i in range(max(map(len,buckets.values()),default=0)) for g in buckets.values() if i<len(g)]
    # Preserve the exact initial shortlist for deterministic diagnostic replay.
    # Keep diverse physical families and test exact all-frame optical bounds.
    finalists=[];families=set()
    landmark_rank=bool(opts.get("round14_landmark_projection"))
    well_features={}
    if landmark_rank:
        for label in ("rim","opening","shaft"):
            pts=[tuple(o.matrix_world@Vector(v)) for o in meshes(bpy.data.objects[p["landmark_object"]]) if label in o.name.lower() for v in o.bound_box]
            if not pts:raise RuntimeError("missing landmark projection feature "+label)
            well_features[label]=np.array(pts,float)
    def well_projection(pos,aim,roll,lens,policy,delta):
        if not landmark_rank:return 0.
        score=0.
        th=math.radians(roll);cs=math.cos(th);sn=math.sin(th)
        for j in (0,n//2,n-1):
            origin,target,actual_lens=path(pos,aim,lens,j,policy);f=unit(target-origin);r=unit(np.cross(f,z));u=np.cross(r,f);right=cs*r+sn*u;up=-sn*r+cs*u
            boxes=[]
            for pts in well_features.values():
                q=pts-origin;depth=q@f
                if np.min(depth)<=.01:score+=4.;continue
                xy=np.column_stack(((q@right)/depth,(q@up)/depth))*gain*actual_lens+centre+delta
                lo=xy.min(axis=0);hi=xy.max(axis=0);clo=np.maximum(lo,[.12,.10]);chi=np.minimum(hi,[.88,.90]);area=np.prod(np.maximum(0,chi-clo));whole=np.prod(np.maximum(1e-8,hi-lo));score+=max(0.,.7-area/whole)+max(0.,.006-area)*20.;boxes.append((lo,hi))
            if boxes:
                lo=np.maximum(np.min([x[0] for x in boxes],axis=0),0);hi=np.minimum(np.max([x[1] for x in boxes],axis=0),1);extent=np.maximum(0,hi-lo);score+=max(0,.26-extent[0])*4+max(0,.12-extent[1])*4
        return float(score)
    exact_reject={"solve":0,"optics":0,"shift":0,"single_other":0}
    for a,pos,aim,roll,policy,lens,_ in ranked:
        family=tuple(np.round(np.r_[pos,aim,roll],1))+(policy["log_scale_rate_per_second"],policy["truck_nominal_px_per_frame"],policy.get("focal_share",0.))
        if family in families:continue
        families.add(family)
        result=solve(pos,aim,roll,policy,range(n),lens)
        if result is None:exact_reject["solve"]+=1;continue
        lens,m=result
        if m["focal_ratio"]<1.0001 or m["small"]<min_face or m["fd"]<dot_min or (not single and m["ratio"]<.67):exact_reject["optics"]+=1;continue
        lo,hi=shift_bounds(m) if opts.get("round14_shift_aware") else (.02515-m["lo"],.97485-m["hi"])
        if np.any(lo>hi):exact_reject["shift"]+=1;continue
        pref=np.array((seed.get("shift_x",0),seed.get("shift_y",0)))*shift_gain
        if landmark_rank:
            choices=[np.array((x,y)) for x in np.linspace(lo[0],hi[0],3) for y in np.linspace(lo[1],hi[1],3)]+[np.clip(pref,lo,hi)]
            if opts.get("round14_shift_aware"):
                choices=[d for d in choices if not single or not any(np.all(b0+d>=.025) and np.all(b1+d<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"])]
                choices=sorted(choices,key=lambda d:well_projection(pos,aim,roll,lens,policy,d))[:4]
            else:choices=sorted(choices,key=lambda d:well_projection(pos,aim,roll,lens,policy,d))[:2]
        else:choices=[np.clip(pref,lo,hi),(lo+hi)/2] if opts.get("round14_targeted_retry") else [np.clip(pref,lo,hi),(lo+hi)/2,np.array(((lo[0]+hi[0])/2,hi[1])),np.array(((lo[0]+hi[0])/2,lo[1]))]
        for delta in choices:
            sx,sy=delta/shift_gain
            if abs(sx)>shift_caps[0]+1e-10 or abs(sy)>shift_caps[1]+1e-10:continue
            if single and any(np.all(b0+delta>=.025) and np.all(b1+delta<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"]):continue
            finalists.append(dict(position=pos.tolist(),target=aim.tolist(),lens=float(lens),azimuth_offset=float(seed["azimuth_offset"]),shift_x=float(sx),shift_y=float(sy),roll_deg=float(roll),path=policy,aesthetic=float(a),analytic_focal_ratio=float(m["focal_ratio"]),well_projection_deficit=well_projection(pos,aim,roll,lens,policy,delta)))
        if len(finalists)>=(1024 if landmark_rank and opts.get("round14_shift_aware") else 768 if landmark_rank else 256 if opts.get("round14_native_frontier") else 192 if opts.get("round14_targeted_retry") else 144):break
    if landmark_rank:
        finalists.sort(key=lambda c:(c["well_projection_deficit"],c["aesthetic"]))
        if opts.get("round14_shift_aware"):
            # Preserve physical viewpoint diversity instead of filling the
            # ray budget with shifts from the same geometry.
            bb={}
            for c in finalists:
                k=tuple(np.round(c["position"],1));bb.setdefault(k,[]).append(c)
            finalists=[g[i] for i in range(max(map(len,bb.values()),default=0)) for g in bb.values() if i<len(g)][:256]
        else:finalists=finalists[:192]
    print("R14_PROGRESS exact rejection counts",exact_reject,flush=True)
    print("R13_OPTICAL_SEARCH",len(seen),len(ranked),len(finalists),"best_sample_ratio",best_reject,flush=True)
    archive("round14_retry_optical_summary",[(dict(candidate_count=len(seen),ranked_count=len(ranked),finalist_count=len(finalists)),dict(best_focal_ratio=best_reject,rejection_counts=reject_counts,exact_rejection_counts=exact_reject))])
    if not finalists and not focal_region and not calibrated and not direct_replay:raise RuntimeError("no fresh swept optical candidate")
    def place(c,j):
        p["static_roll_deg"]=c["roll_deg"];spec["camera_path"]=c["path"]
        cam.data.shift_x=c["shift_x"];cam.data.shift_y=c["shift_y"]
        state=dict(position=Vector(c["position"]),target=Vector(c["target"]),lens=c["lens"],selected_angle=c["azimuth_offset"],probes=[])
        camera_calibrated(scene,cam,actors,spec,frame,state,j,n)
    physical_cache={}
    def check(c,indices):
        lo=np.full(2,np.inf);hi=np.full(2,-np.inf);small=1.;well=0;coverage=0.;minown=1.;bad=[];details=[];projected=[];landmarks=[]
        for j in indices:
            sample_pose(j);place(c,j)
            if calibrated:
                from bpy_extras.object_utils import world_to_camera_view
                from film_interaction import physical_clearance,partner_facing_3d
                pts=[world_to_camera_view(scene,cam,Vector((x,y,z))) for x in (-1.2,0,1.2) for y in (-1.2,0,1.2) for z in (.25,.85)]
                projected.append((j,[[v.x*180,v.y*320,v.z] for v in pts]))
                if j not in physical_cache:
                    physical_cache[j]=(physical_clearance(actors,p),partner_facing_3d(actors,p) if p.get("support") or p.get("require_3d_facing") else 1.)
                phys,partner=physical_cache[j]
                if not phys["pass"] or (p.get("complete_actor_mesh_qc") and not phys.get("complete_actor_mesh_inventory")) or partner<.72:bad.append((j,"physical_or_3d_facing"))
            b=head_bounds(scene,cam,actors,p);a=axis_measure(actors,cam,p)
            if not a["pass"] or not sector(np.asarray(cam.location)):bad.append((j,"axis"))
            if not all(b[k]["safe"] for k in required):bad.append((j,"head"))
            for k in required:
                v=b[k]["bounds"];lo=np.minimum(lo,[v[0],v[2]]);hi=np.maximum(hi,[v[1],v[3]])
            faces={k:project(scene,cam,face_points(actors[k])) for k in (h,l)}
            heights={k:max(0,min(1,v[3])-max(0,v[2])) for k,v in faces.items()}
            small=min(small,min(heights[k] for k in required))
            if min(heights[k] for k in required)<min_face:bad.append((j,"face_scale"))
            if not single and min(heights.values())/max(1e-8,max(heights.values()))<.67:bad.append((j,"face_ratio"))
            if single:
                v=faces[other]
                if v[4]>0 and .025<=v[0]<=v[1]<=.975 and .025<=v[2]<=v[3]<=.975 and heights[other]>=.08:bad.append((j,"single_other"))
            for k in required:
                q=object_visibility(scene,cam,[actors[k].face],7,meshes(actors[k].root))
                detail={"index":j,"actor":k,"camera_position":list(cam.location),"external":q,"face_height":heights[k],"camera_face_dot":float(face_facing(actors[k],cam))}
                if not q["safe"] or q["blocked"]:bad.append((j,"face_external"))
                if k in readable:
                    v=object_visibility(scene,cam,[actors[k].face],7);own=v["visible_fraction"];minown=min(minown,own)
                    detail.update(own=v,own_threshold=own_min,dot_threshold=dot_min)
                    if own<own_min or detail["camera_face_dot"]<dot_min:bad.append((j,"readability"))
                if repair:details.append(detail)
            if not backdrop(scene,cam,p)["pass"]:bad.append((j,"backdrop"))
            if j in (0,n//2,n-1):
                lm=landmark_screen(scene,cam,p);well+=int(lm["pass"]);coverage+=lm["coverage"]
                if opts.get("round14_native_landmark_refine"):landmarks.append({k:v for k,v in lm.items() if k!="sample_pixels"})
        max_lens=c["lens"]*.95/max(1e-8,float(max(hi-lo)));min_lens=c["lens"]*min_face/max(1e-8,small)
        focal=max_lens/min_lens
        if (not single or calibrated) and focal<1.:bad.append((-1,"focal"))
        if calibrated and max(hi-lo)>.95:bad.append((-1,"head_envelope"))
        if calibrated:
            from film_motion_calibration import projected_summary
            projection=projected_summary(projected,n,c["path"])
        else:projection=None
        if mode=="wide" and well!=3:bad.append((-1,"wide_landmark"))
        return dict(bad=bad,well=well,well_coverage=coverage,min_own=minown,min_face=small,head_envelope=(hi-lo).tolist(),min_required_lens=min_lens,max_safe_lens=max_lens,focal_ratio=focal,details=details,landmarks=landmarks,**({"projected_motion":projection} if calibrated else {}))
    if direct_replay and opts.get("round14_motion_replay"):
        # Keep the accepted physical viewpoint and roll. Fresh exact swept
        # certificate for each candidate linear path; bounded lens/shift repair.
        source=direct_replay[0];pol=policies[0]
        pos=np.array(source["position"]);aim=np.array(source["target"]);roll=source["roll_deg"]
        old=np.array([source["shift_x"],source["shift_y"]])*shift_gain
        count=0
        for lf in (1.,.995,1.005,.985,1.015,.97,1.03):
            lens=source["lens"]*lf;m=optical(pos,aim,roll,lens,pol,range(n))
            if m is None or m["focal_ratio"]<1.0001 or m["small"]<min_face or m["fd"]<dot_min or (not single and m["ratio"]<.67):continue
            lo,hi=shift_bounds(m)
            if np.any(lo>hi):continue
            for delta in (np.clip(old,lo,hi),np.clip(old+np.array([.01,0]),lo,hi),np.clip(old-np.array([.01,0]),lo,hi),np.clip(old+np.array([0,.01]),lo,hi),np.clip(old-np.array([0,.01]),lo,hi),(lo+hi)/2):
                if single and any(np.all(b0+delta>=.025) and np.all(b1+delta<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"]):continue
                sx,sy=delta/shift_gain
                c=dict(position=pos.tolist(),target=aim.tolist(),roll_deg=roll,lens=float(lens),shift_x=float(sx),shift_y=float(sy),path=pol,azimuth_offset=source["azimuth_offset"],analytic_focal_ratio=float(m["focal_ratio"]))
                q=check(c,[0,n//2,n-1]);count+=1;archive("r14a10_motion_replay",[(c,q)])
                if q["bad"] or (require_well and q["well"]!=3):continue
                exact=check(c,range(n));archive("all_frame_native_finalist",[(c,exact)])
                if exact["bad"] or (require_well and exact["well"]!=3):continue
                exact.pop("details",None);place(c,0);sample_pose(0)
                chosen=dict(c);chosen.pop("path")
                chosen.update(geometric_feasibility_max_lens_ratio=exact["focal_ratio"],readable_feasibility_max_lens_ratio=exact["focal_ratio"],sequence_samples=list(range(n)),sequence_fit_proof=exact,round13_candidate_count=count,round13_focal_certificate="exact native Round 14 measured motion candidate")
                return chosen
        raise RuntimeError("no bounded exact native certificate for this linear path")
    if direct_replay and opts.get("round14_coordinate_repair"):
        # A9: jointly optimize physical viewpoint, aim, focal length and shift
        # using archived native near-passes. No alteration to acceptance.
        budget=600;count=0;seen_native=set();accepted=None
        def native_score(q):
            terms=[]
            for lm in q["landmarks"]:
                counts=lm["feature_counts"]
                d=sum(max(0.,1-v/t) for v,t in ((lm["coverage"],.033),(lm["width"],.26),(lm["height"],.12),(counts["rim"],5),(counts["opening"],4),(counts["shaft"],8)))
                terms.append(d+max(0.,.725-lm["central_fraction"])*5)
            return 2*len(q["bad"])+max(terms,default=100.)+sum(terms)*.5+max(0.,own_min-q["min_own"])*5
        def trial(c):
            nonlocal count,accepted
            if count>=budget:return None
            policy=c["path"];pos=np.asarray(c["position"]);aim=np.asarray(c["target"])
            ident=tuple(np.round(np.r_[pos,aim,c["roll_deg"],c["lens"],c["shift_x"],c["shift_y"]],6))+(policy["focal_share"],policy["log_scale_rate_per_second"],policy["truck_nominal_px_per_frame"],policy["direction"])
            if ident in seen_native:return None
            seen_native.add(ident);count+=1
            q=check(c,[0,n//2,n-1]);archive("r14a9_native_coordinate",[(c,q)])
            if count%24==0:print("R14_PROGRESS coordinate native trials",count,"of",budget,flush=True)
            if not q["bad"] and q["well"]==3:
                exact=check(c,range(n));archive("all_frame_native_finalist",[(c,exact)])
                if not exact["bad"] and exact["well"]==3:accepted=(c,exact)
            return q
        def proposal(c,pos,aim,roll,policy,lens,shift_delta):
            if not sector(pos) or abs(roll)>3 or np.linalg.norm(pos-aim)<.3:return None
            old_m=optical(np.asarray(c["position"]),np.asarray(c["target"]),c["roll_deg"],c["lens"],c["path"],range(n))
            m=optical(pos,aim,roll,lens,policy,range(n))
            def valid(mm):
                return mm is not None and mm["focal_ratio"]>=1.0001 and mm["small"]>=min_face and mm["fd"]>=dot_min and (single or mm["ratio"]>=.67)
            if not valid(m):
                r=solve(pos,aim,roll,policy,range(n),lens)
                if r is None:return None
                lens,m=r
            if not valid(m):return None
            lo,hi=shift_bounds(m)
            if np.any(lo>hi):return None
            d=np.array([c["shift_x"],c["shift_y"]])*shift_gain
            if old_m is not None:d+=(old_m["lo"]+old_m["hi"]-m["lo"]-m["hi"])/2
            d=np.clip(d+shift_delta,lo,hi)
            if single and any(np.all(b0+d>=.025) and np.all(b1+d<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"]):return None
            sx,sy=d/shift_gain
            return dict(c,position=pos.tolist(),target=aim.tolist(),roll_deg=float(roll),path=policy,lens=float(lens),shift_x=float(sx),shift_y=float(sy),analytic_focal_ratio=float(m["focal_ratio"]),aesthetic=float(aesthetic(pos,aim,roll,lens,policy)))
        # Interleave independent starts rather than spending the entire budget
        # on the first source camera. Each sweep keeps the best measured state.
        states=[]
        for source in direct_replay:
            if source["path"] not in policies:continue
            q=trial(source)
            if q is not None:states.append((source,q))
            if accepted:break
        sizes=(.13,.065,.028,.012) if opts["round14_targeted_retry"]=="broad" else (.045,.022,.010,.004)
        for step in sizes:
            if accepted or count>=budget:break
            for idx,(c,q) in enumerate(states):
                if accepted or count>=budget:break
                pos=np.asarray(c["position"]);aim=np.asarray(c["target"]);roll=c["roll_deg"];pol=c["path"];lens=c["lens"]
                span=np.linalg.norm(pos-aim);rad=unit(pos-aim);lat=unit(np.cross(z,rad))
                axes=[rad,-rad,lat,-lat,z,-z]
                zero=np.zeros(2);cands=[]
                for d in axes:
                    pp=pos+d*span*step
                    ll=lens*np.linalg.norm(pp-aim)/span
                    cands.append((pp,aim,roll,pol,ll,zero))
                    cands.append((pp,aim+d*span*step,roll,pol,lens,zero))
                for d in (lat,-lat,z,-z):
                    cands.append((pos,aim+d*span*step,roll,pol,lens,zero))
                for d in (np.array([1.,0]),np.array([-1.,0]),np.array([0.,1]),np.array([0.,-1])):
                    cands.append((pos,aim,roll,pol,lens,d*step*.5))
                for sign in (-1,1):
                    cands.append((pos,aim,float(np.clip(roll+sign*min(3.,step*20),-3,3)),pol,lens,zero))
                    cands.append((pos,aim,roll,pol,lens*(1+sign*step*.4),zero))
                for pp in policies:
                    if pp["direction"]==pol["direction"] and pp["focal_share"]==pol["focal_share"] and pp["log_scale_rate_per_second"]==pol["log_scale_rate_per_second"] and pp!=pol:
                        cands.append((pos,aim,roll,pp,lens,zero))
                best=(c,q)
                for args in cands:
                    if count>=budget or accepted:break
                    cand=proposal(c,*args)
                    if cand is None:continue
                    v=trial(cand)
                    if v is not None and native_score(v)<native_score(best[1]):best=(cand,v)
                states[idx]=best
                print("R14_PROGRESS coordinate start",idx,"step",step,"score",native_score(best[1]),"well",best[1]["well"],"trials",count,flush=True)
        if accepted:
            c,exact=accepted;exact.pop("details",None);place(c,0);sample_pose(0)
            chosen=dict(c);chosen.pop("path");chosen.pop("aesthetic",None)
            chosen.update(geometric_feasibility_max_lens_ratio=exact["focal_ratio"],readable_feasibility_max_lens_ratio=exact["focal_ratio"],sequence_samples=list(range(n)),sequence_fit_proof=exact,round13_candidate_count=count,round13_focal_certificate="exact native Round 14 joint viewpoint landmark recovery")
            return chosen
        print("R14_PROGRESS coordinate recovery exhausted",count,flush=True)
        raise RuntimeError("no joint viewpoint passes full native landmark gates")
    if direct_replay:
        count=0;seen_replay=set();budget=480
        for source in direct_replay:
            pos=np.array(source["position"]);aim=np.array(source["target"]);roll=float(source["roll_deg"]);policy=source["path"]
            assert abs(roll)<=3 and policy in policies
            for lf in (1.,1.005,1.015,1.03,.995,.985,1.05):
                lens=source["lens"]*lf;m=optical(pos,aim,roll,lens,policy,range(n))
                if m is None or m["focal_ratio"]<1.0001 or m["small"]<min_face or m["fd"]<dot_min or (not single and m["ratio"]<.67):continue
                lo,hi=shift_bounds(m)
                if np.any(lo>hi):continue
                old=np.array([source["shift_x"],source["shift_y"]])*shift_gain
                ds=[np.clip(old+np.array([dx,dy]),lo,hi) for dx in (0.,-.01,.01,-.025,.025,-.05,.05,-.09,.09) for dy in (0.,-.01,.01,-.025,.025,-.05,.05,-.09,.09)]
                ds += [np.array([x,y]) for x in np.linspace(lo[0],hi[0],7) for y in np.linspace(lo[1],hi[1],7)]
                ds.sort(key=lambda d:float(np.linalg.norm(d-np.clip(old,lo,hi))))
                for delta in ds:
                    if count>=budget:break
                    if single and any(np.all(b0+delta>=.025) and np.all(b1+delta<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"]):continue
                    sx,sy=delta/shift_gain;ident=tuple(np.round(np.r_[pos,aim,roll,lens,sx,sy],6))+(policy["focal_share"],policy["truck_nominal_px_per_frame"])
                    if ident in seen_replay:continue
                    seen_replay.add(ident);cand=dict(source,lens=float(lens),shift_x=float(sx),shift_y=float(sy),analytic_focal_ratio=float(m["focal_ratio"]))
                    q=check(cand,[0,n//2,n-1]);count+=1;archive("r14a8_direct_shift_ray",[(cand,q)])
                    if count%24==0:print("R14_PROGRESS direct native shift trials",count,"of",budget,flush=True)
                    if q["bad"] or q["well"]!=3:continue
                    exact=check(cand,range(n));archive("all_frame_native_finalist",[(cand,exact)])
                    if exact["bad"] or exact["well"]!=3:continue
                    exact.pop("details",None);place(cand,0);sample_pose(0)
                    chosen=dict(cand);chosen.pop("path");chosen.pop("aesthetic",None)
                    chosen.update(geometric_feasibility_max_lens_ratio=exact["focal_ratio"],readable_feasibility_max_lens_ratio=exact["focal_ratio"],sequence_samples=list(range(n)),sequence_fit_proof=exact,round13_candidate_count=count,round13_focal_certificate="exact native Round 14 landmark shift replay, continuous camera path")
                    print("R14_PROGRESS direct landmark accepted",count,flush=True)
                    return chosen
                if count>=budget:break
            if count>=budget:break
        print("R14_PROGRESS direct landmark trials exhausted",count,flush=True)
        raise RuntimeError("no direct shift replay passes full native landmark gates")
    if calibrated:
        # Exactly one declared amplitude pair per job. Preserve central
        # geometry and roll; sample the existing and fresh safe focal interval.
        from film_motion_calibration import projected_rank
        policy=policies[0];assert len(policies)==1 and policy.get("restraint")
        prior_roll=float(seed.get("roll_deg",0.))
        prior_shift=np.array([seed.get("shift_x",0.),seed.get("shift_y",0.)])*shift_gain
        solved=solve(seedpos,seedaim,prior_roll,policy,range(n),seed["lens"])
        candidates2=[];seen2=set()
        if solved:
            low,m=solved
            hi=min(220.,low*.95/max(1e-8,float(max(m["hi"]-m["lo"]))))
            if hi>=low:
                lenses=[float(seed["lens"]),low,(low+hi)/2,low+.8*(hi-low)]
                for lens in lenses:
                    m=optical(seedpos,seedaim,prior_roll,lens,policy,range(n))
                    if m is None or m["small"]<min_face or m["fd"]<dot_min or m["focal_ratio"]<1 or (not single and m["ratio"]<.67):continue
                    lo=.02515-m["lo"];hi2=.97485-m["hi"]
                    if np.any(lo>hi2):continue
                    for delta in (np.clip(prior_shift,lo,hi2),(lo+hi2)/2):
                        sx,sy=delta/shift_gain
                        if abs(sx)>.45 or abs(sy)>.65:continue
                        ident=tuple(round(float(x),6) for x in (lens,sx,sy))
                        if ident in seen2:continue
                        seen2.add(ident)
                        candidates2.append(dict(position=seedpos.tolist(),target=seedaim.tolist(),lens=float(lens),azimuth_offset=float(seed["azimuth_offset"]),shift_x=float(sx),shift_y=float(sy),roll_deg=prior_roll,path=policy,analytic_focal_ratio=float(m["focal_ratio"])))
        exacts=[]
        for candidate in candidates2:
            q=check(candidate,range(n));exacts.append((candidate,q))
            archive("calibrated_all_frame_geometry",[(candidate,q)])
        # Strict geometry and landmark screen acceptance precede motion ranking.
        good2=[(c,q) for c,q in exacts if not q["bad"] and q["well"]==3 and q["projected_motion"]["active_median_px"] is not None]
        print("CALIBRATED_MOTION_CANDIDATES",len(candidates2),len(good2),flush=True)
        if not good2:raise RuntimeError("no fresh calibrated candidate passes exact geometry and landmark screen gates")
        chosen,exact=min(good2,key=lambda cq:projected_rank(cq[1]["projected_motion"],calibrated["active_projected_band"]))
        exact.pop("details",None)
        place(chosen,0);sample_pose(0)
        fit=dict(chosen);fit.pop("path")
        fit.update(geometric_feasibility_max_lens_ratio=exact["focal_ratio"],readable_feasibility_max_lens_ratio=exact["focal_ratio"],sequence_samples=list(range(n)),sequence_fit_proof=exact,round13_candidate_count=len(candidates2),round13_focal_certificate="exact native calibrated swept bounds at fixed physical trajectory, re-centered focal interval")
        return fit
    # Bounded landmark recovery explores the focal interval, not just its
    # minimum face-height endpoint. The historical reference is a proposal.
    # Its original optical shifts and lens are evaluated as a joint tuple.
    if focal_region:
        variants=[(0.,1.,0.)]+[(float(y),float(d),float(zoff)) for y in focal_region["yaw_deg"] for d in focal_region["distance_factors"] for zoff in focal_region["elevation_deltas"] if (y,d,zoff)!=(0.,1.,0.)]
        region_paths=[dict(log_scale_rate_per_second=float(a),truck_nominal_px_per_frame=float(b),direction=int(s)*int(policies[0]["direction"])) for a,b,s in focal_region["motion"]]
        prior_roll=float(seed.get("roll_deg",0.)); prior_shift=np.array([seed.get("shift_x",0.),seed.get("shift_y",0.)])*shift_gain
        groups=[]; proposed=0; dedup=set()
        for yaw,fac,dz in variants:
            th=math.radians(yaw);rot=np.array(((math.cos(th),-math.sin(th)),(math.sin(th),math.cos(th))))
            pos=seedpos.copy();pos[:2]=mid[:2]+fac*(rot@(seedpos[:2]-mid[:2]));pos[2]+=dz
            aim=seedaim.copy();aim[:2]=mid[:2]+rot@(seedaim[:2]-mid[:2])
            if not sector(pos):continue
            group=[]
            for policy in region_paths:
                solved=solve(pos,aim,prior_roll,policy,range(n),seed["lens"])
                if solved is None:continue
                low,m=solved
                hi=min(220.,low*.95/max(1e-8,float(max(m["hi"]-m["lo"]))))
                if hi<low:continue
                # Exact original focal length is attempted first, followed by
                # the lower endpoint and interior samples of this interval.
                lenses=list(dict.fromkeys([float(seed["lens"])]+[float(low+(hi-low)*v) for v in focal_region["lens_fractions"]]))
                for lens in lenses:
                    m=optical(pos,aim,prior_roll,lens,policy,range(n));proposed+=1
                    if m is None or m["small"]<min_face or m["fd"]<dot_min or m["focal_ratio"]<1. or (not single and m["ratio"]<.67):continue
                    lo=.02515-m["lo"];hi2=.97485-m["hi"]
                    if np.any(lo>hi2):continue
                    clip=np.clip(prior_shift,lo,hi2)
                    shifts=[prior_shift,clip,np.array([clip[0],lo[1]]),np.array([clip[0],hi2[1]]),(lo+hi2)/2]
                    for delta in shifts:
                        if np.any(delta<lo-1e-9) or np.any(delta>hi2+1e-9):continue
                        sx,sy=delta/shift_gain
                        if abs(sx)>.45 or abs(sy)>.65:continue
                        ident=tuple(np.round(np.r_[pos,aim,prior_roll,lens,sx,sy],6))+(policy["log_scale_rate_per_second"],policy["truck_nominal_px_per_frame"],policy["direction"])
                        if ident in dedup:continue
                        dedup.add(ident)
                        group.append(dict(position=pos.tolist(),target=aim.tolist(),lens=lens,azimuth_offset=float(seed["azimuth_offset"]+yaw),shift_x=float(sx),shift_y=float(sy),roll_deg=prior_roll,path=policy,aesthetic=float(aesthetic(pos,aim,prior_roll,lens,policy)),analytic_focal_ratio=float(m["focal_ratio"])))
            if group:groups.append(group)
        # Reserve a substantial budget for the exact R12 position, then
        # round-robin remaining physical families. Record every tested ray.
        cap=int(focal_region["max_native_candidates"]);first=min(int(focal_region["reference_budget"]),len(groups[0])) if groups else 0
        finalists=groups[0][:first] if groups else []
        rest=[groups[0][first:]]+groups[1:] if groups else []
        for depth in range(max((len(g) for g in rest),default=0)):
            for g in rest:
                if depth<len(g):finalists.append(g[depth])
                if len(finalists)>=cap:break
            if len(finalists)>=cap:break
        print("R13_BOUNDED_FOCAL_REGION",len(variants),proposed,len(dedup),len(finalists),flush=True)
        if not finalists:raise RuntimeError("bounded focal region has no optical candidates")
    # Search sample rays first, then exact native rays for best fresh candidates.
    samples=sorted(set(coarse+[n//2]));tested=[]
    for native_i,c in enumerate(finalists):
        if opts.get("round14_frontier_repair") and native_i%16==0:print("R14_PROGRESS native candidates",native_i,"of",len(finalists),flush=True)
        if opts.get("round14_targeted_retry"):
            early=check(c,[0,n//2,n-1]);archive("r14a3_endpoint_midpoint",[(c,early)])
            if early["bad"]:tested.append((c,early));continue
        q=check(c,samples);tested.append((c,q));archive("round14_retry_sampled_native",[(c,q)])
    if opts.get("round14_native_landmark_refine") and require_well and not any(not q["bad"] and q["well"]==3 for _,q in tested):
        # Optimize exact ray-feature deficits, not apparent well coverage alone.
        def native_score(q):
            d=0.
            for lm in q["landmarks"]:
                counts=lm["feature_counts"]
                d+=sum(max(0.,1-v/t) for v,t in ((lm["coverage"],.055 if mode=="wide" else .033),(lm["width"],.26),(lm["height"],.12),(lm["central_fraction"],.70),(counts["rim"],5),(counts["opening"],4),(counts["shaft"],8)))
            return len(q["bad"])*.7+d+(3-q["well"])*.5
        chosen_starts=[];used=set()
        for c,q in sorted(tested,key=lambda x:native_score(x[1])):
            k=tuple(np.round(c["position"],1))
            if k in used:continue
            used.add(k);chosen_starts.append((c,q))
            if len(chosen_starts)>=6:break
        refinements=0
        for c,q in chosen_starts:
            best=(c,q)
            for factor in (1.,.35):
                c,q=best;pos=np.array(c["position"]);aim=np.array(c["target"]);roll=c["roll_deg"];policy=c["path"];span=np.linalg.norm(pos-aim)
                proposals=[(pos+dp,aim,roll) for dp in np.vstack((np.eye(3),-np.eye(3)))*span*.055*factor]
                proposals += [(pos,aim+da,roll) for da in np.vstack((np.eye(3),-np.eye(3)))*span*.045*factor]
                proposals += [(pos,aim,float(np.clip(roll+dr,-3,3))) for dr in (-2*factor,2*factor)]
                for pp,aa,rr in proposals:
                    if not sector(pp):continue
                    result=solve(pp,aa,rr,policy,range(n),c["lens"])
                    if result is None:continue
                    lens,m=result
                    if m["focal_ratio"]<1.0001 or m["small"]<min_face or m["fd"]<dot_min or (not single and m["ratio"]<.67):continue
                    lo,hi=shift_bounds(m)
                    if np.any(lo>hi):continue
                    old=np.array([c["shift_x"],c["shift_y"]])*shift_gain
                    ds=[np.clip(old,lo,hi),(lo+hi)/2,np.array(((lo[0]+hi[0])/2,lo[1])),np.array(((lo[0]+hi[0])/2,hi[1]))]
                    for delta in ds:
                        if single and any(np.all(b0+delta>=.025) and np.all(b1+delta<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"]):continue
                        sx,sy=delta/shift_gain
                        cand=dict(c,position=pp.tolist(),target=aa.tolist(),roll_deg=rr,lens=float(lens),shift_x=float(sx),shift_y=float(sy),aesthetic=float(aesthetic(pp,aa,rr,lens,policy)),analytic_focal_ratio=float(m["focal_ratio"]))
                        r=check(cand,[0,n//2,n-1]);refinements+=1;archive("r14a7_native_landmark_refine",[(cand,r)])
                        if native_score(r)<native_score(best[1]):best=(cand,r)
                        if not r["bad"] and r["well"]==3:
                            v=check(cand,samples);tested.append((cand,v));archive("r14a7_native_landmark_sampled",[(cand,v)])
                    if refinements>=360:break
                if refinements>=360:break
            if refinements>=360:break
        print("R14_PROGRESS native landmark refinements",refinements,flush=True)
    if focal_region:
        archive("bounded_focal_region",tested)
        print("R13_BOUNDED_FOCAL_RESULTS",len(tested),sum(not q["bad"] for _,q in tested),sum(q["well"]==3 for _,q in tested),sum(not q["bad"] and q["well"]==3 for _,q in tested),flush=True)
    if repair and not focal_region:
        archive("original_shortlist_replay",tested)
        # The original aesthetic-first cap admits four optical shifts per
        # nearly identical viewpoint. Recover actual line of sight by reserving
        # a seed-centred physical family before spending the ray budget.
        # A previous valid geometry is only a proposal: motion and certificates
        # are recalculated, and all native gates are re-executed.
        extra=[]; seen_extra=set()
        seed_roll=float(seed.get("roll_deg",0.)); seed_delta=seedpos-mid
        variants=[(0.,1.,0.,0.),(-3.,1.,0.,0.),(3.,1.,0.,0.),(-6.,1.,0.,0.),(6.,1.,0.,0.),(0.,1.,.12,0.),(0.,1.,-.12,0.),(0.,1.,.28,0.),(0.,1.,-.28,0.),(0.,1.08,0.,0.),(0.,.93,0.,0.)]
        variants += [(yaw,fac,dz,dr) for yaw in (-12.,-8.,8.,12.) for fac in (1.,1.12) for dz in (-.25,0.,.25) for dr in (0.,-seed_roll*.35)]
        # Low-to-moderate motion in both directions; prefer greater motion
        # only among feasible, landmark-aware solutions. Never inherit old path.
        sign=float(policies[0]["direction"])
        paths=[dict(log_scale_rate_per_second=rate,truck_nominal_px_per_frame=truck,direction=s*sign) for rate,truck,s in ((0.,.25,1),(0.,.38,1),(.025,.25,1),(0.,.16,1),(0.,.12,1),(0.,.25,-1),(.015,.16,-1))]
        for yaw,fac,dz,dr in variants:
            th=math.radians(yaw); rot=np.array(((math.cos(th),-math.sin(th)),(math.sin(th),math.cos(th))))
            pos=seedpos.copy();pos[:2]=mid[:2]+fac*(rot@seed_delta[:2]);pos[2]+=dz
            aim=seedaim.copy();aim[:2]=mid[:2]+rot@(seedaim[:2]-mid[:2]);roll=seed_roll+dr
            if not sector(pos):continue
            for policy in paths:
                result=solve(pos,aim,roll,policy,range(n),seed["lens"])
                if result is None:continue
                lens,m=result
                if m["focal_ratio"]<1.0001 or m["small"]<min_face or m["fd"]<dot_min or (not single and m["ratio"]<.67):continue
                lo=.02515-m["lo"];hi=.97485-m["hi"]
                if np.any(lo>hi):continue
                pref=np.array((seed.get("shift_x",0),seed.get("shift_y",0)))*shift_gain
                # Shift to the measured prior landmark framing first; then
                # sample the actual feasible vertical/horizontal intervals.
                centre_shift=(lo+hi)/2
                shifts=[np.clip(pref,lo,hi),np.array((np.clip(pref[0],lo[0],hi[0]),lo[1])),np.array((np.clip(pref[0],lo[0],hi[0]),hi[1])),centre_shift]
                for delta in shifts:
                    sx,sy=delta/shift_gain
                    if abs(sx)>.45 or abs(sy)>.65:continue
                    if single and any(np.all(b0+delta>=.025) and np.all(b1+delta<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"]):continue
                    ident=tuple(np.round(np.r_[pos,aim,roll,lens,sx,sy],5))+(policy["log_scale_rate_per_second"],policy["truck_nominal_px_per_frame"],policy["direction"])
                    if ident in seen_extra:continue
                    seen_extra.add(ident)
                    extra.append(dict(position=pos.tolist(),target=aim.tolist(),lens=float(lens),azimuth_offset=float(seed["azimuth_offset"]+yaw),shift_x=float(sx),shift_y=float(sy),roll_deg=float(roll),path=policy,aesthetic=float(aesthetic(pos,aim,roll,lens,policy)),analytic_focal_ratio=float(m["focal_ratio"])))
                # Bound optical refinement without exhausting the entire ray
                # budget at the same position/aim. Later variants get slots.
        # Stratify by position and roll, then round-robin paths/shift choices.
        buckets={}
        for c in extra:
            k=tuple(np.round(np.r_[c["position"],c["roll_deg"]],3));buckets.setdefault(k,[]).append(c)
        diverse=[]
        for depth in range(max((len(v) for v in buckets.values()),default=0)):
            for group in buckets.values():
                if depth<len(group):diverse.append(group[depth])
            if len(diverse)>=144:break
        extra=diverse[:144]
        # Also retain a bounded broad-position sample from the original
        # analytic pool, using only one shift per physical family.
        broad=[]; families=set()
        for a,pos,aim,roll,policy,lens,_ in ranked:
            family=tuple(np.round(np.r_[pos,roll],1))
            if family in families:continue
            families.add(family)
            result=solve(pos,aim,roll,policy,range(n),lens)
            if result is None:continue
            lens,m=result
            if m["focal_ratio"]<1.0001 or m["small"]<min_face or m["fd"]<dot_min or (not single and m["ratio"]<.67):continue
            lo=.02515-m["lo"];hi=.97485-m["hi"]
            if np.any(lo>hi):continue
            delta=(lo+hi)/2;sx,sy=delta/shift_gain
            if abs(sx)>.45 or abs(sy)>.65:continue
            if single and any(np.all(b0+delta>=.025) and np.all(b1+delta<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"]):continue
            broad.append(dict(position=pos.tolist(),target=aim.tolist(),lens=float(lens),azimuth_offset=float(seed["azimuth_offset"]),shift_x=float(sx),shift_y=float(sy),roll_deg=float(roll),path=policy,aesthetic=float(a),analytic_focal_ratio=float(m["focal_ratio"])))
            if len(broad)>=48:break
        repair_tested=[]
        for c in extra+broad:
            q=check(c,samples);repair_tested.append((c,q))
        archive("targeted_candidate_rays",repair_tested)
        tested+=repair_tested
        print("R13_TARGETED_RAY_SEARCH",len(extra),len(broad),sum(not q["bad"] for _,q in repair_tested),flush=True)
    good=[(c,q) for c,q in tested if not q["bad"] and (not require_well or q["well"]==3)]
    # Prioritize actual landmark eligibility without forcing all non-wide views.
    good.sort(key=lambda x:(x[1]["well"]!=3,x[0]["aesthetic"],-x[1]["well_coverage"]))
    for c,q in good[:(48 if opts.get("round14_targeted_retry") else 24)]:
        exact=check(c,range(n))
        archive("all_frame_native_finalist",[(c,exact)])
        print("R13_NATIVE_FINALIST",c["lens"],c["roll_deg"],c["path"],"bad",len(exact["bad"]),"well",exact["well"],"focal",exact["focal_ratio"],flush=True)
        if exact["bad"] or (require_well and exact["well"]!=3):continue
        # Per-ray diagnostics are preserved separately, not repeated in every frame.
        exact.pop("details",None)
        place(c,0);sample_pose(0)
        chosen=dict(c);chosen.pop("path");chosen.pop("aesthetic")
        chosen.update(geometric_feasibility_max_lens_ratio=exact["focal_ratio"],readable_feasibility_max_lens_ratio=exact["focal_ratio"],sequence_samples=list(range(n)),sequence_fit_proof=exact,round13_candidate_count=len(finalists),round13_focal_certificate="exact native Round 14 swept bounds, level roll, continuous dolly/truck")
        return chosen
    print("R13_NATIVE_REJECTS",[(c["lens"],len(q["bad"]),q["bad"][:3],q["well"]) for c,q in tested],flush=True)
    raise RuntimeError("no fresh candidate passes native swept camera gates")
