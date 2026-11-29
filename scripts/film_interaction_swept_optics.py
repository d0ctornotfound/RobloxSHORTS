"""Search-only, drift-aware static camera fit using evaluated locked poses.

The renderer, camera drift and acceptance tests are not changed. An analytic
proposal must still survive the existing native all-frame ray/geometry tests.
"""
import math
import numpy as np

def fit(scene,cam,actors,spec,sample_pose,n,candidates,seed=None,frame=None):
    from film_interaction import head_points
    from film_direction import face_points
    from film_behaviour import action_at
    p=spec["composition"];h,l=p["pair"];mode=p["interaction_mode"];single=mode.endswith("single")
    focus=l if mode in ("listener_single","ots_speaker") else h
    required=[focus] if single else [h,l]
    readable=[focus] if single or mode.startswith("ots") else required
    min_face=.24 if single else .18
    dot_limit=.35 if single or mode.startswith("ots") else .12
    margin=.025
    ax=np.asarray((*p["interaction_axis"],0.),float)
    mid=np.mean([p["marks"][h],p["marks"][l]],axis=0)
    saved=(cam.data.lens,cam.data.shift_x,cam.data.shift_y)
    def optical_rect(sx,sy):
        cam.data.lens=50.;cam.data.shift_x=sx;cam.data.shift_y=sy
        vf=cam.data.view_frame(scene=scene)
        return np.asarray((min(v.x/-v.z for v in vf),max(v.x/-v.z for v in vf),min(v.y/-v.z for v in vf),max(v.y/-v.z for v in vf)))
    rect=optical_rect(0.,0.);width=rect[1]-rect[0];height=rect[3]-rect[2]
    assert width>0 and height>0
    xshift=-(optical_rect(.1,0.)[0]-rect[0])/width/.1
    yshift=-(optical_rect(0.,.1)[2]-rect[2])/height/.1
    cam.data.lens,cam.data.shift_x,cam.data.shift_y=saved
    assert abs(xshift)>.1 and abs(yshift)>.1
    centre=np.array((-rect[0]/width,-rect[2]/height))
    gain=np.array((1./(50.*width),1./(50.*height)))
    # Cache the actual evaluated world-space head and face points once per
    # locked frame. No animation is reauthored or resampled.
    poses=[]
    for j in range(n):
        sample_pose(j)
        heads={k:np.asarray([tuple(v) for v in head_points(actors[k])],dtype=float) for k in required}
        faces={k:np.asarray([tuple(v) for v in face_points(actors[k])],dtype=float) for k in (h,l)}
        normals={}
        for k,v in faces.items():
            a=np.cross(v[1]-v[0],v[3]-v[0]);normals[k]=a/max(1e-10,np.linalg.norm(a))
        poses.append((heads,faces,normals))
    sample_pose(0)
    phases=np.array([action_at([[0,[0]],[.40,[.48]],[.55,[.50]],[1,[1]]],j/max(1,n-1))[0]-.5 for j in range(n)])
    zaxis=np.array((0.,0.,1.))
    def measure(c,lens,indices):
        _,position,target,_,off,elev,dist,sx,sy,cy,roll=c
        pos=np.asarray(position);aim=np.asarray(target);direction=pos-aim;span=np.linalg.norm(direction)
        lat=np.cross(zaxis,direction);lat/=max(1e-10,np.linalg.norm(lat))
        travel=float(spec.get("drift_px_per_frame",.18))*max(1,n-1)*span*float(cam.data.sensor_width)/lens/180*float(spec.get("drift_sign",1))
        th=math.radians(roll);cs=math.cos(th);sn=math.sin(th)
        lo=np.full(2,np.inf);hi=np.full(2,-np.inf);smallest=1e9;ratio=1.;fd=1.
        for j in indices:
            heads,faces,normals=poses[j];delta=lat*travel*phases[j]
            origin=pos+delta*.15;targetj=aim+delta
            forward=targetj-origin;forward/=max(1e-10,np.linalg.norm(forward))
            right=np.cross(forward,zaxis);right/=max(1e-10,np.linalg.norm(right));up=np.cross(right,forward)
            r=cs*right+sn*up;u=-sn*right+cs*up
            sector=origin-mid;sector[2]=0.;sector/=max(1e-10,np.linalg.norm(sector));a=float(sector@ax)
            if not (abs(a)<=.35 if mode in ("wide","profile") else abs(a)<=.55 if mode=="open_two" else a>=.38 if mode in ("ots_listener","speaker_single") else a<=-.38):return None
            def project(v):
                w=v-origin;depth=w@forward
                if np.min(depth)<=.01:return None
                return np.column_stack(((w@r)/depth,(w@u)/depth))*gain*lens+centre
            for k,v in heads.items():
                b=project(v)
                if b is None:return None
                lo=np.minimum(lo,b.min(axis=0));hi=np.maximum(hi,b.max(axis=0))
            scales={}
            for k in required:
                b=project(faces[k])
                if b is None:return None
                scales[k]=float(np.ptp(b[:,1]))
            smallest=min(smallest,min(scales.values()))
            if not single:ratio=min(ratio,min(scales.values())/max(1e-9,max(scales.values())))
            for k in readable:
                toward=origin-faces[k].mean(axis=0);toward/=max(1e-10,np.linalg.norm(toward))
                fd=min(fd,float(normals[k]@toward))
        span=hi-lo
        if smallest<=0 or np.min(span)<=0:return None
        return {"lo":lo,"hi":hi,"min_face":smallest,"ratio":ratio,"face_dot":fd,
                "lens_ratio":float((1-2*margin)/np.max(span)*smallest/min_face)}
    def solve(c,indices):
        lens=float(c[3]);best=None
        for _ in range(4):
            q=measure(c,lens,indices)
            if q is None:return None
            rank=min(q["lens_ratio"],q["face_dot"]/dot_limit,1. if single else q["ratio"]/.67)
            if best is None or rank>best[0]:best=(rank,lens,q)
            # Near the smallest admissible focal length; keep all physical
            # and framing gates unchanged. Recompute drift at each lens.
            updated=max(12.,min(220.,lens*(min_face+.00025)/q["min_face"]))
            if abs(updated-lens)<.015:break
            lens=updated
        if best is None:return None
        # The best measured ratio may be from a larger lens. Explicitly
        # project the minimum-scale focal length again before proposing it.
        q=measure(c,lens,indices)
        if q is None:return None
        rank=min(q["lens_ratio"],q["face_dot"]/dot_limit,1. if single else q["ratio"]/.67)
        return rank,lens,q
    pool=list(candidates);seen=set()
    # Refine around real previous optical measurements, not failed selections.
    if seed:
        pos=np.asarray(seed["position"],float);target=np.asarray(seed["target"],float)
        d=pos-mid
        for yaw in (0.,-2.,2.,-4.,4.,-7.,7.):
            a=math.radians(yaw);rot=np.array(((math.cos(a),-math.sin(a)),(math.sin(a),math.cos(a))))
            xy=mid[:2]+rot@d[:2]
            for dz in (0.,-.05,.05,-.12,.12):
                q=pos.copy();q[:2]=xy;q[2]+=dz*np.linalg.norm(d[:2])
                for roll in (seed.get("roll_deg",0.),0.,-6.,6.,-12.,12.):
                    pool.append((1e4,tuple(q),tuple(target),float(seed["lens"]),float(seed.get("azimuth_offset",0.))+yaw,0.,float(np.linalg.norm(d[:2])),float(seed.get("shift_x",0.)),float(seed.get("shift_y",0.)),.5,float(roll)))
    unique=[]
    for c in pool:
        key=(tuple(round(v,5) for v in c[1]),tuple(round(v,5) for v in c[2]),round(c[10],4))
        if key in seen:continue
        seen.add(key);unique.append(c)
    sample=sorted(set(round((n-1)*v) for v in (0,.18,.36,.48,.62,.82,1)))
    ranked=[]
    for c in unique:
        q=solve(c,sample)
        if q:ranked.append((q[0],c,q[1]))
    ranked.sort(key=lambda x:-x[0])
    result=[];best_ratio=0.
    for _,c,lens in ranked[:32]:
        c=(*c[:3],lens,*c[4:]);q=solve(c,range(n))
        if q is None:continue
        quality,lens,m=q;best_ratio=max(best_ratio,m["lens_ratio"])
        if quality<1. or m["min_face"]<min_face:continue
        lo=margin+.00015-m["lo"];hi=1-margin-.00015-m["hi"]
        if np.any(lo>hi):continue
        # One near prior framing, one centred, and two vertical alternatives.
        prev=np.array((c[7]*xshift,c[8]*yshift))
        choices=[np.clip(prev,lo,hi),(lo+hi)/2,np.array(((lo[0]+hi[0])/2,lo[1])),np.array(((lo[0]+hi[0])/2,hi[1]))]
        for d in choices:
            sx=float(d[0]/xshift);sy=float(d[1]/yshift)
            if abs(sx)>.45 or abs(sy)>.65:continue
            result.append((quality,(c[0],c[1],c[2],float(lens),c[4],c[5],c[6],sx,sy,c[9],c[10])))
    result.sort(key=lambda q:-q[0])
    out=[];seen=set()
    for _,c in result:
        if c in seen:continue
        seen.add(c);out.append(c)
        if len(out)>=24:break
    # A search model is not the renderer. Compare its predicted bounds
    # against the actual Blender camera, including the locked pan, roll,
    # sensor fit and optical offsets. Fail closed on model disagreement:
    # discard the analytic proposals, retain the original native shortlist.
    if out and frame is not None:
        from mathutils import Vector
        from film_behaviour import camera_calibrated
        from library_camera import project as native_project
        c=out[0];lens=float(c[3])
        source=measure(c,lens,sample)
        oldroll=p.get("static_roll_deg")
        oldcam=(cam.location.copy(),cam.rotation_euler.copy(),cam.data.lens,cam.data.shift_x,cam.data.shift_y)
        try:
            p["static_roll_deg"]=c[10];cam.data.shift_x=c[7];cam.data.shift_y=c[8]
            state=dict(position=Vector(c[1]),target=Vector(c[2]),lens=lens,selected_angle=c[4],probes=[])
            lo=np.full(2,np.inf);hi=np.full(2,-np.inf);smallest=1e9
            for j in sample:
                sample_pose(j)
                camera_calibrated(scene,cam,actors,spec,frame,state,j,n)
                for k in required:
                    b=native_project(scene,cam,head_points(actors[k]))
                    lo=np.minimum(lo,[b[0],b[2]]);hi=np.maximum(hi,[b[1],b[3]])
                    f=native_project(scene,cam,face_points(actors[k]))
                    smallest=min(smallest,f[3]-f[2])
            shift=np.array((c[7]*xshift,c[8]*yshift))
            if source is None:err=float("inf")
            else:err=max(float(np.max(np.abs(source["lo"]+shift-lo))),float(np.max(np.abs(source["hi"]+shift-hi))),abs(source["min_face"]-smallest))
            print("R12_SWEPT_OPTICS_NATIVE_CALIBRATION",err,flush=True)
            if not np.isfinite(err) or err>0.0001:
                print("R12_SWEPT_OPTICS_DISCARDED: native projection disagrees with proposal model",flush=True)
                out=[]
        finally:
            if oldroll is None:p.pop("static_roll_deg",None)
            else:p["static_roll_deg"]=oldroll
            cam.location,cam.rotation_euler,cam.data.lens,cam.data.shift_x,cam.data.shift_y=oldcam
            import bpy
            bpy.context.view_layer.update()
            sample_pose(0)
    print("R12_SWEPT_OPTICS_PROPOSALS",len(out),"best_drift_aware_ratio",best_ratio,flush=True)
    return out
