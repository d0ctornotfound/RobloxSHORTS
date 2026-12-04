"""Opt-in camera trajectories. No character or story identifiers."""
import math

def motion_seconds(index,n,policy):
    """Shared chunk-stable integrated velocity law; quiet windows are authored, not inferred from output pixels."""
    if n<=1:return 0.
    u=index/(n-1)
    pulse=policy.get("velocity_pulse")
    if pulse is not None:
        if policy.get("restraint") is not None:raise ValueError("ambiguous camera velocity laws")
        a,b,c,d=map(float,pulse);floor=float(policy.get("velocity_floor",0.))
        if not 0<=a<b<c<d<=1 or not 0<=floor<=1:raise ValueError("invalid bounded velocity pulse")
        # Integral of smoothstep up, constant peak, smoothstep down.
        # Speed is continuous, nonnegative, and never above nominal peak;
        # no endpoint normalization or artificial pixel motion.
        def integral(x):
            if x<=a:return 0.
            if x<b:
                v=(x-a)/(b-a);return (b-a)*(v**3-.5*v**4)
            first=.5*(b-a)
            if x<=c:return first+x-b
            base=first+c-b
            if x<d:
                v=(x-c)/(d-c);return base+(d-c)*(v-v**3+.5*v**4)
            return base+.5*(d-c)
        def travel(x):return floor*x+(1-floor)*integral(x)
        return (travel(u)-travel(.5))*(n-1)/30
    window=policy.get("restraint")
    if window is None:return (index-(n-1)/2)/30
    a,b,c,d=map(float,window)
    if not 0<=a<b<c<d<=1:raise ValueError("invalid restraint window")
    def integral(x):
        if x<=a:return x
        if x<b:
            v=(x-a)/(b-a);return a+(b-a)*(v-v**3+.5*v**4)
        base=a+.5*(b-a)
        if x<=c:return base
        if x<d:
            v=(x-c)/(d-c);return base+(d-c)*(v**3-.5*v**4)
        return base+.5*(d-c)+(x-d)
    if policy.get("retime_preserve_sweep"):
        # Normalize cumulative travel to the original continuous sweep.
        # Both endpoints, all geometric parameters and direction are fixed.
        # Intermediate pose timing changes; a new swept certificate is mandatory.
        return (integral(u)/integral(1.)-.5)*(n-1)/30
    return (integral(u)-integral(.5))*(n-1)/30

def active_interval(index,n,policy):
    """Pair index is its ending frame; active excludes both smooth ramps and hold."""
    p=policy.get("velocity_pulse")
    if p is not None:return index/(n-1)<=p[2] and (index-1)/(n-1)>=p[1]
    w=policy.get("restraint")
    return w is None or (index/(n-1)<=w[0] or (index-1)/(n-1)>=w[3])

def camera_path(position,target,lens,sensor_width,index,n,policy):
    """Absolute trajectory centered on the fitted pose; stable across chunks.
    World-space dolly + truck, not artificial image jitter. The caller must
    validate the complete swept head/face/landmark envelope and decoded video.
    Rates are candidate inputs, not a claim of measured image displacement.
    """
    from mathutils import Vector
    if n<1 or not 0<=index<n:raise ValueError("invalid camera sample")
    seconds=motion_seconds(index,n,policy)
    axis=(position-target).normalized()
    lateral=Vector((-axis.y,axis.x,0)).normalized()
    distance=(position-target).length
    rate=float(policy.get("log_scale_rate_per_second",0.0))
    truck=float(policy.get("truck_nominal_px_per_frame",0.0))
    sign=float(policy.get("direction",1))
    if abs(rate)>.16 or not 0<=truck<=.5 or sign not in (-1,1):
        raise ValueError("unbounded camera path")
    # Horizontal image span at the reference focus plane; a proxy only.
    offset=lateral*(sign*truck*30*seconds*distance*sensor_width/lens/180)
    # Truck camera and aim together; dolly changes perspective, not lens.
    mix=float(policy.get("focal_share",0.))
    if not 0<=mix<=1:raise ValueError("invalid focal share")
    return target+axis*(distance*math.exp(-rate*(1-mix)*seconds))+offset,target+offset,lens*math.exp(rate*mix*seconds)
