"""Story-agnostic swept camera search with exact native acceptance.
All actors, geometry and performance are supplied by caller. No gate changes.
Analytic projection proposes; native ray and full-frame replay decide.
"""
import math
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
        t=(j-(n-1)/2)/30; d=pos-aim; dist=np.linalg.norm(d); lat=unit(np.cross(z,d))
        delta=lat*float(policy["direction"])*float(policy["truck_nominal_px_per_frame"])*30*t*dist*float(cam.data.sensor_width)/lens/180
        return aim+unit(d)*dist*math.exp(-float(policy["log_scale_rate_per_second"])*t)+delta,aim+delta
    def optical(pos,aim,roll,lens,policy,indices):
        lo=np.full(2,np.inf);hi=np.full(2,-np.inf);small=1e9;ratio=1.;fd=1.;others=[]
        th=math.radians(roll);cs=math.cos(th);sn=math.sin(th)
        for j in indices:
            heads,faces,normals=poses[j];origin,target=path(pos,aim,lens,j,policy)
            if not sector(origin):return None
            f=unit(target-origin);r=unit(np.cross(f,z));u=np.cross(r,f)
            right=cs*r+sn*u;up=-sn*r+cs*u
            def proj(v):
                q=v-origin;d=q@f
                if np.min(d)<=.01:return None
                return np.column_stack(((q@right)/d,(q@up)/d))*gain*lens+centre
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
    # Pose-independent camera positions, not actor mark changes. Near-eye
    # candidates compete against smaller changes around the last valid view.
    candidates=[]
    def add(pos,aim,roll):
        if np.linalg.norm(pos-aim)<.3 or not sector(pos):return
        candidates.append((np.asarray(pos),np.asarray(aim),float(roll)))
    radial=seedpos-mid;radial[2]=0;radial=unit(radial)
    for yaw in opts["seed_yaw_offsets"]:
        a=math.radians(yaw); rot=np.array(((math.cos(a),-math.sin(a)),(math.sin(a),math.cos(a))))
        for fac in opts["seed_distance_factors"]:
            pos=seedpos.copy();pos[:2]=mid[:2]+fac*(rot@(seedpos[:2]-mid[:2]))
            for zfac in opts["seed_height_factors"]:
                pos[2]=aim0[2]+zfac*(seedpos[2]-aim0[2])
                for roll in dict.fromkeys((0.,float(seed.get("roll_deg",0)),float(seed.get("roll_deg",0))*.5)):
                    add(pos.copy(),aim0.copy(),roll)
                    if yaw==0 and fac==1 and zfac==1:add(pos.copy(),seedaim.copy(),roll)
    perp=np.array((axis[1],-axis[0],0.))
    if perp@radial<0:perp=-perp
    offsets=(-18,-10,0,10,18) if mode in ("profile","wide") else (-28,-14,0,14,28) if mode=="open_two" else tuple((1 if mode in ("ots_listener","speaker_single") else -1)*a for a in (28,40,52,65,76))
    for angle in offsets:
        a=math.radians(angle);v=perp*math.cos(a)+axis*math.sin(a)
        for dist in opts["distances"]:
            for elev in opts["elevations"]:
                pos=mid+v*dist;pos[2]=aim0[2]+elev*dist
                for roll in (0.,-6.,6.,float(seed.get("roll_deg",0))):
                    add(pos,aim0,roll)
    seen=set();ranked=[];best_reject=0.
    def solve(pos,aim,roll,policy,indices,initial):
        lens=float(initial)
        for _ in range(5):
            q=optical(pos,aim,roll,lens,policy,indices)
            if q is None:return None
            updated=max(12.,min(220.,lens*(min_face+.0012)/q["small"]))
            if abs(updated-lens)<.02:break
            lens=updated
        q=optical(pos,aim,roll,lens,policy,indices)
        if q is None:return None
        return lens,q
    def aesthetic(pos,aim,roll,lens,policy):
        elevation=abs(float(pos[2]-aim0[2]))/max(.1,np.linalg.norm(pos[:2]-aim0[:2]))
        # Soft priorities only, never substitutes for native gates.
        return abs(roll)*.023+max(0,elevation-.24)*1.35+max(0,lens-75)/100+max(0,.21-policy["truck_nominal_px_per_frame"])*2+(.15 if policy["log_scale_rate_per_second"]==0 and opts["prefer_push"] else 0)
    for pos,aim,roll in candidates:
        ident=tuple(np.round(np.r_[pos,aim,roll],4))
        if ident in seen:continue
        seen.add(ident)
        for policy in policies:
            q=solve(pos,aim,roll,policy,coarse,seed["lens"])
            if q is None:continue
            lens,m=q;best_reject=max(best_reject,m["focal_ratio"])
            if m["focal_ratio"]<1.0005 or m["small"]<min_face or m["fd"]<dot_min or (not single and m["ratio"]<.67):continue
            ranked.append((aesthetic(pos,aim,roll,lens,policy),pos,aim,roll,policy,lens,m))
    ranked.sort(key=lambda x:x[0])
    # Keep diverse physical families and test exact all-frame optical bounds.
    finalists=[];families=set()
    for a,pos,aim,roll,policy,lens,_ in ranked:
        family=tuple(np.round(np.r_[pos,roll],1))+(policy["log_scale_rate_per_second"],policy["truck_nominal_px_per_frame"])
        if family in families:continue
        families.add(family)
        result=solve(pos,aim,roll,policy,range(n),lens)
        if result is None:continue
        lens,m=result
        if m["focal_ratio"]<1.0001 or m["small"]<min_face or m["fd"]<dot_min or (not single and m["ratio"]<.67):continue
        lo=.02515-m["lo"];hi=.97485-m["hi"]
        if np.any(lo>hi):continue
        pref=np.array((seed.get("shift_x",0),seed.get("shift_y",0)))*shift_gain if np.linalg.norm(aim-seedaim)<.05 else np.zeros(2)
        choices=[np.clip(pref,lo,hi),(lo+hi)/2,np.array(((lo[0]+hi[0])/2,hi[1])),np.array(((lo[0]+hi[0])/2,lo[1]))]
        for delta in choices:
            sx,sy=delta/shift_gain
            if abs(sx)>.45 or abs(sy)>.65:continue
            if single and any(np.all(b0+delta>=.025) and np.all(b1+delta<=.975) and b1[1]-b0[1]>=.08 for b0,b1 in m["others"]):continue
            finalists.append(dict(position=pos.tolist(),target=aim.tolist(),lens=float(lens),azimuth_offset=float(seed["azimuth_offset"]),shift_x=float(sx),shift_y=float(sy),roll_deg=float(roll),path=policy,aesthetic=float(a),analytic_focal_ratio=float(m["focal_ratio"])))
        if len(finalists)>=48:break
    print("R13_OPTICAL_SEARCH",len(seen),len(ranked),len(finalists),"best_sample_ratio",best_reject,flush=True)
    if not finalists:raise RuntimeError("no fresh swept optical candidate")
    def place(c,j):
        p["static_roll_deg"]=c["roll_deg"];spec["camera_path"]=c["path"]
        cam.data.shift_x=c["shift_x"];cam.data.shift_y=c["shift_y"]
        state=dict(position=Vector(c["position"]),target=Vector(c["target"]),lens=c["lens"],selected_angle=c["azimuth_offset"],probes=[])
        camera_calibrated(scene,cam,actors,spec,frame,state,j,n)
    def check(c,indices):
        lo=np.full(2,np.inf);hi=np.full(2,-np.inf);small=1.;well=0;coverage=0.;minown=1.;bad=[]
        for j in indices:
            sample_pose(j);place(c,j)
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
                if not q["safe"] or q["blocked"]:bad.append((j,"face_external"))
            for k in readable:
                own=object_visibility(scene,cam,[actors[k].face],7)["visible_fraction"];minown=min(minown,own)
                if own<own_min or face_facing(actors[k],cam)<dot_min:bad.append((j,"readability"))
            if not backdrop(scene,cam,p)["pass"]:bad.append((j,"backdrop"))
            if j in (0,n//2,n-1):
                lm=landmark_screen(scene,cam,p);well+=int(lm["pass"]);coverage+=lm["coverage"]
        max_lens=c["lens"]*.95/max(1e-8,float(max(hi-lo)));min_lens=c["lens"]*min_face/max(1e-8,small)
        focal=max_lens/min_lens
        if not single and focal<1.:bad.append((-1,"focal"))
        if mode=="wide" and well!=3:bad.append((-1,"wide_landmark"))
        return dict(bad=bad,well=well,well_coverage=coverage,min_own=minown,min_face=small,head_envelope=(hi-lo).tolist(),min_required_lens=min_lens,max_safe_lens=max_lens,focal_ratio=focal)
    # Search sample rays first, then exact native rays for best fresh candidates.
    samples=sorted(set(coarse+[n//2]));tested=[]
    for c in finalists:
        q=check(c,samples);tested.append((c,q))
    good=[(c,q) for c,q in tested if not q["bad"]]
    # Prioritize actual landmark eligibility without forcing all non-wide views.
    good.sort(key=lambda x:(x[1]["well"]!=3,x[0]["aesthetic"],-x[1]["well_coverage"]))
    for c,q in good[:16]:
        exact=check(c,range(n))
        print("R13_NATIVE_FINALIST",c["lens"],c["roll_deg"],c["path"],"bad",len(exact["bad"]),"well",exact["well"],"focal",exact["focal_ratio"],flush=True)
        if exact["bad"]:continue
        place(c,0);sample_pose(0)
        chosen=dict(c);chosen.pop("path");chosen.pop("aesthetic")
        chosen.update(geometric_feasibility_max_lens_ratio=exact["focal_ratio"],readable_feasibility_max_lens_ratio=exact["focal_ratio"],sequence_samples=list(range(n)),sequence_fit_proof=exact,round13_candidate_count=len(finalists),round13_focal_certificate="exact native swept bounds at fixed physical trajectory, re-centered focal interval")
        return chosen
    print("R13_NATIVE_REJECTS",[(c["lens"],len(q["bad"]),q["bad"][:3],q["well"]) for c,q in tested],flush=True)
    raise RuntimeError("no fresh candidate passes native swept camera gates")
