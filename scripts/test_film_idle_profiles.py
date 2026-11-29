"""Pure Python regression: preserve v1, bound v2, verify deterministic profile."""
import math,hashlib
from film_idle import values,PROFILE,PROFILES
a,b=PROFILES["calm_film_v1"],PROFILES["calm_film_v2"]
for key in ("torso_breath_rad","torso_sway_rad","head_breath_rad","head_sway_rad","head_glance_rad","background_pitch_rad","background_yaw_rad"):
    assert b[key]==a[key]/2
assert b["glance_interval_s"]==[5,9] and b["glance_duration_s"]==1.2
assert b["breath_hz"]==.18 and b["sway_hz"]==.10 and not b["continuous_background_oscillation"]
for cid in ("actor A","actor B"):
    seed=int.from_bytes(hashlib.sha256(cid.encode()).digest()[:8],"big");f=(seed%10000)/10000
    for i in range(600):
        t=i/30;interval=3+3*f;phase=(t+interval*((seed//10000)%10000)/10000)%interval
        p=math.sin(math.pi*phase/1.2)**2 if phase<1.2 else 0
        breath=math.sin(math.tau*(t*.25+f));sway=math.sin(math.tau*(t*.15+f));sign=1 if seed%2 else -1
        legacy=((.013*breath,.020*sway,.012*p),(-.015*breath,.014*sway,sign*.060*p-.020*sway))
        assert all(abs(x-y)<1e-12 for x0,y0 in zip(values(cid,t),legacy) for x,y in zip(x0,y0))
        legacy_bg=((0,0,0),(-.015*breath+.028*p,.014*sway,sign*.052*p))
        assert all(abs(x-y)<1e-12 for x0,y0 in zip(values(cid,t,True),legacy_bg) for x,y in zip(x0,y0))
        torso,head=values(cid,t,True,b)
        assert torso==(0,0,0) and abs(head[0])<=.0215 and abs(head[1])<=.007 and abs(head[2])<=.026
print("Idle profile regressions pass")
