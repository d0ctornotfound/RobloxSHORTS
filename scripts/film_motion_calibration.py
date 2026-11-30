"""Story-agnostic projection and measured-pair calibration helpers."""
import math,statistics
from film_camera_motion import active_interval

def projected_summary(projected,n,policy):
    all_values=[];active=[];rest=[]
    for (i,a),(j,b) in zip(projected,projected[1:]):
        if j!=i+1:continue
        vals=[math.hypot(x[0]-y[0],x[1]-y[1]) for x,y in zip(a,b) if x[2]>0 and y[2]>0 and 0<=x[0]<=180 and 0<=x[1]<=320 and 0<=y[0]<=180 and 0<=y[1]<=320]
        if not vals:continue
        v=statistics.median(vals);all_values.append(v)
        (active if active_interval(j,n,policy) else rest).append(v)
    return {"active_median_px":statistics.median(active) if active else None,"all_median_px":statistics.median(all_values) if all_values else None,"restraint_median_px":statistics.median(rest) if rest else None,"active_pairs":len(active),"restraint_pairs":len(rest),"all_pairs":len(all_values),"resolution":[180,320]}

def band_distance(x,band):
    return max(band[0]-x,0.,x-band[1])

def projected_rank(q,band):
    v=q["active_median_px"]
    if v is None:return (1,float("inf"),float("inf"))
    return (int(band_distance(v,band)>0),band_distance(v,band),abs(v-sum(band)/2))

def pair_summary(diff,shift):
    assert len(diff)==len(shift) and diff
    return {"pairs":len(diff),"mean_frame_difference":statistics.mean(diff),"median_shift_px":statistics.median(shift),"near_still_fraction":sum(x<.5 for x in diff)/len(diff),"global_shift_gt_1px_fraction":sum(x>1 for x in shift)/len(shift)}

def aggregate_pass(q):
    return 3<=q["mean_frame_difference"]<=6 and .1<=q["median_shift_px"]<=.5 and .02<=q["near_still_fraction"]<=.15 and q["global_shift_gt_1px_fraction"]<=.23

def decoded_rank(q,targets):
    return sum(band_distance(q[k],targets[k])/(targets[k][1]-targets[k][0]) for k in targets)
