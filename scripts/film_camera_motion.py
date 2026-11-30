"""Opt-in camera trajectories. No character or story identifiers."""
import math

def camera_path(position,target,lens,sensor_width,index,n,policy):
    """Absolute trajectory centered on the fitted pose; stable across chunks.
    World-space dolly + truck, not artificial image jitter. The caller must
    validate the complete swept head/face/landmark envelope and decoded video.
    Rates are candidate inputs, not a claim of measured image displacement.
    """
    from mathutils import Vector
    if n<1 or not 0<=index<n:raise ValueError("invalid camera sample")
    seconds=(index-(n-1)/2)/30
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
    return target+axis*(distance*math.exp(-rate*seconds))+offset,target+offset,lens
