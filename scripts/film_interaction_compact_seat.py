"""Opt-in film-local static seating geometry for portrait dialogue.

The locked rig and articulation solver are imported unchanged. Only the static
lower-body support and root placement vary. The behaviour layer subsequently
applies the identical locked head/torso/arm keys, expressions and timing.
"""
import math

def compact_seat_actor(a,mark,policy):
    import bpy
    from mathutils import Vector
    from chapter1_articulation import Articulation
    from chapter1_round2 import neutral_feet,new_params,basic
    from clothing_articulation import ArticulatedClothes
    from character_motion_correction import rear_hip
    from render_demo import cube,material
    from r6_character import mesh_points

    body_yaw=math.radians(mark["yaw_deg"])
    swivel=float(policy["leg_swivel_deg"])
    bend=float(policy["knee_bend_deg"])
    assert abs(swivel)<=45 and 50<=bend<=115
    leg_yaw=body_yaw+math.radians(swivel)
    art=Articulation(a,legs=True,arms=False)
    cloth=ArticulatedClothes(a,art)
    # Use actual ground-planted lower-limb geometry, not a scaled proxy.
    feet=neutral_feet(a,art,leg_yaw)
    basic(a,new_params("sit",1,1.97),(0,0,0),body_yaw)
    art.rigid()
    art.planted(feet,leg_yaw,math.radians(bend))
    # Unlike the old foot-origin convention, a declared compact-seat mark
    # is the actual torso/root XY. The solved feet move with the actor.
    # This removes the hidden backward hip offset from the interaction axis.
    x,y,z=map(float,mark["xyz"])
    art.shift(Vector((x-a.root.location.x,y-a.root.location.y,z)))
    cloth.sync()
    bpy.context.view_layer.update()
    top,lo,hi=rear_hip(a)
    top=float(top)
    center=a.root.matrix_world@Vector(((lo.x+hi.x)/2,(lo.y+hi.y)/2+.05,0))
    # A real compact stone stool under the full rear-hip footprint, with
    # positive margins and a pedestal extending to the plaza ground.
    wh=(float(hi.x-lo.x+.20),float(hi.y-lo.y+.18))
    cid=a.root.name
    fixture=bpy.data.objects.get("seat "+cid)
    pedestal=bpy.data.objects.get("pedestal "+cid)
    if fixture is None:
        fixture=cube("seat "+cid,(center.x,center.y,top-.055),(wh[0],wh[1],.11),material("R12 compact seat timber",(.30,.15,.065)),bevel=.015)
    fixture.location=(center.x,center.y,top-.055)
    fixture.dimensions=(wh[0],wh[1],.11)
    fixture.rotation_euler.z=body_yaw
    fixture.hide_render=False
    assert top>.12
    if pedestal is None:
        pedestal=cube("pedestal "+cid,(center.x,center.y,(top-.11)/2),(.36,.34,top-.11),material("R12 compact seat limestone",(.58,.48,.34)),bevel=.01)
    pedestal.location=(center.x,center.y,(top-.11)/2)
    pedestal.dimensions=(.36,.34,top-.11)
    pedestal.rotation_euler.z=body_yaw
    pedestal.hide_render=False
    bpy.context.view_layer.update()
    lm=art.length_metrics()
    assert lm["max_segment_length_change"]<=.015 and lm["max_joint_gap"]<=.015,("compact seat joint continuity",lm)
    soles=[list(v) for v in art.soles()]
    assert max(abs(v[2]-z) for v in soles)<=.055,("compact seat foot support",soles,z)
    assert math.hypot(a.root.location.x-x,a.root.location.y-y)<=1e-5
    # All-frame expanded actor/seat/landmark clearance remains mandatory.
    metrics={"hip_z":top,"calibrated_seat_center":list(center),"seat_footprint":list(wh),
             "declared_top":top,"hip_minus_declared_top":0.,
             "foot_plane_gaps":[v[2] for v in soles],
             "compact_seat":{"body_yaw_deg":mark["yaw_deg"],"leg_swivel_deg":swivel,"knee_bend_deg":bend,
             "root_xy":[float(a.root.location.x),float(a.root.location.y)],"length_metrics":lm}}
    return art,cloth,metrics
