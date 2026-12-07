# -*- coding: utf-8 -*-
import Rhino, scriptcontext as sc, json, math, traceback
folder=r'D:\MANH HUNG\LINH TINH\CHATGPT'
path=folder+r'\MHBocVoronoi.py'
scope={'__name__':'mh_bottom_test','__file__':path}
with open(path,'rb') as f:
    exec(compile(f.read().decode('utf-8-sig'),path,'exec'),scope)
G=Rhino.Geometry
report={'cases':[]}
count_before=len(list(sc.doc.Objects))
try:
    tol=.001
    def circle(radius,z):
        return G.Circle(G.Plane(G.Point3d(0,0,z),G.Vector3d.ZAxis),radius).ToNurbsCurve()
    def loft(a,b):
        return G.Brep.CreateFromLoft([a,b],G.Point3d.Unset,G.Point3d.Unset,G.LoftType.Straight,False)[0]
    faces=[loft(circle(120,0),circle(120,18)),
           G.Brep.CreatePlanarBreps([circle(120,18),circle(100,18)],tol)[0],
           loft(circle(100,18),circle(100,100)),
           G.Brep.CreatePlanarBreps([circle(150,100),circle(100,100)],tol)[0],
           loft(circle(150,100),circle(150,0))]
    b=G.Brep.JoinBreps(faces,tol)[0]
    assert b.IsValid and b.Faces.Count==5
    roles=scope['classify'](b,tol)
    config=dict(scope['DEFAULTS'],BanKinhKhoet=5.0,KhoetCachBien=10.0,
                LoCachBien=10.0,DayRong=30.0,TaoLine=True,TaoLo=True)
    expected_area=math.pi*(150**2-100**2-5**2)
    for width in (10.0,30.0,60.0):
        cfg=dict(config,DayRong=width,LineCachBien=999.0)
        bottom,lines,holes=scope['make_bottom'](b,roles,cfg,tol)
        assert bottom.IsValid and abs(scope['area'](bottom)-expected_area)<.01
        assert len(lines)==1 and len(holes)==5
        assert scope['curve_deviation'](lines[0],circle(120,0))<tol
        outer,inner,plane=scope['bottom_borders'](b,roles,tol)
        assert scope['curve_deviation'](outer,circle(150,0))<tol
        assert scope['curve_deviation'](inner,circle(100,0))<tol
        piece=scope['unroll_piece'](bottom,'DAY',0,lines,holes,tol)
        assert len(piece['lines'])==1 and len(piece['holes'])==5
        report['cases'].append(dict(width=width,area=scope['area'](bottom),marks=len(lines),holes=len(holes)))
    bottom,lines,holes=scope['make_bottom'](b,roles,dict(config,TaoLine=False,TaoLo=False),tol)
    assert not lines and not holes and abs(scope['area'](bottom)-expected_area)<.01
    report['toggles']=True
    bottom,lines,holes=scope['make_bottom'](b,roles,dict(config,KhoetCachBien=20.0,TaoLo=False),tol)
    assert lines and any(not c.IsClosed for c in lines)
    piece=scope['unroll_piece'](bottom,'DAY',0,lines,holes,tol)
    assert len(piece['lines'])==len(lines)
    for line in lines:
        for i in range(1,32):
            assert scope['on_face'](bottom.Faces[0],line.PointAtNormalizedLength(i/32.0),tol)
    report['mark_clips_at_relief']=True
    xf=G.Transform.Rotation(math.radians(31),G.Vector3d.XAxis,G.Point3d.Origin)
    moved=b.DuplicateBrep(); moved.Transform(xf)
    moved.Transform(G.Transform.Translation(500,600,200))
    bottom,lines,holes=scope['make_bottom'](moved,scope['classify'](moved,tol),config,tol)
    assert abs(scope['area'](bottom)-expected_area)<.01 and len(lines)==1
    scope['unroll_piece'](bottom,'DAY',0,lines,holes,tol)
    report['tilted_module']=True
    assert len(list(sc.doc.Objects))==count_before
    report['active_model_unchanged']=True
    report['ok']=True
except:
    report['error']=repr(traceback.format_exc())
with open(folder+r'\verify_mh_bottom_update.json','w') as f:
    json.dump(report,f)
print(report)
