# -*- coding: utf-8 -*-
import Rhino, scriptcontext as sc, json, traceback
G=Rhino.Geometry
path=r'D:\MANH HUNG\LINH TINH\CHATGPT\MHBocVoronoi5Mat.py'
s={'__name__':'test','__file__':path}
with open(path,'rb') as f: exec(compile(f.read().decode('utf-8-sig'),path,'exec'),s)
report={}
try:
    rect=G.Rectangle3d(G.Plane.WorldXY,1000,100).ToNurbsCurve()
    brep=G.Brep.CreatePlanarBreps(rect,sc.doc.ModelAbsoluteTolerance)[0]
    pieces=[dict(brep=brep.DuplicateBrep(),role='TREN',half=i,anchors=dict(a=G.Point3d.Origin,b=G.Point3d.Origin),lines=[],holes=[]) for i in (1,2)]
    cfg=dict(s['DEFAULTS'],KheChiTiet=.01)
    s['layout_set'](dict(pieces=pieces),cfg)
    boxes=[p['brep'].GetBoundingBox(True) for p in pieces]
    separation=max(boxes[0].Min.X-boxes[1].Max.X,boxes[1].Min.X-boxes[0].Max.X)
    assert separation>=max(.01,sc.doc.ModelAbsoluteTolerance*10)-sc.doc.ModelAbsoluteTolerance
    report=dict(ok=True,separation=separation)
except:
    report['error']=traceback.format_exc()
with open(r'D:\MANH HUNG\LINH TINH\CHATGPT\verify_layout_fallback.json','w') as f: json.dump(report,f)
