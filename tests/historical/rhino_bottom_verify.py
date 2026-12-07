# -*- coding: utf-8 -*-
import Rhino, scriptcontext as sc, json, traceback
folder=r'D:\MANH HUNG\LINH TINH\CHATGPT'
scope={'__name__':'mh_verify','__file__':folder+r'\MHBocVoronoi5Mat.py'}
with open(scope['__file__'],'rb') as f:
    exec(compile(f.read().decode('utf-8-sig'),scope['__file__'],'exec'),scope)
report={}
try:
    with open(r'D:\MANH HUNG\LINH TINH\ISO RHINO BOC TACH\py\tron\MHBocVoronoi5Mat.settings.json') as f:
        config=dict(scope['DEFAULTS']); config.update(json.load(f))
    config['LayerLine']=config['LayerCat']
    tol=sc.doc.ModelAbsoluteTolerance
    sources=[o for o in sc.doc.Objects if isinstance(o.Geometry,Rhino.Geometry.Brep) and not o.Attributes.Name]
    modules=Rhino.Geometry.Brep.JoinBreps([o.Geometry.DuplicateBrep() for o in sources],tol)
    b=next(g for g in modules if g.Faces.Count==5)
    roles=scope['classify'](b,tol)
    cut,frame,halves=scope['automatic_cut'](b,roles,config,tol)
    full=scope['build_bottom_pieces'](b,roles,dict(config,TachDoiDay=False),tol,cut,frame,halves['_seams'])
    split=scope['build_bottom_pieces'](b,roles,dict(config,TachDoiDay=True),tol,cut,frame,halves['_seams'])
    report['floor_counts']=[len(full),len(split)]
    report['marks']=[len(p['lines']) for p in full+split]
    report['dividers']=[len(p['dividers']) for p in full+split]
    report['areas']=[sum(scope['area'](p['brep']) for p in parts) for parts in (full,split)]
    assert len(full)==1 and len(split)==2
    assert abs(report['areas'][0]-report['areas'][1])<tol
    assert all(p['lines'] and p['dividers'] for p in full+split)
    # Compare handedness to the installed 2.0 output.
    old={'__name__':'old','__file__':r'D:\MANH HUNG\LINH TINH\ISO RHINO BOC TACH\py\tron\MHBocVoronoi5Mat.py'}
    with open(old['__file__'],'rb') as f:
        exec(compile(f.read().decode('utf-8-sig'),old['__file__'],'exec'),old)
    bottom,lines,holes=old['make_bottom'](b,roles,config,tol)
    anchors,dividers=old['bottom_annotations'](b,roles,bottom,cut,config,tol)
    p=old['unroll_piece'](bottom,'DAY',0,lines,holes,tol,anchors)
    old['align_source_frame'](p,anchors,frame,tol)
    old['transform_piece'](p,Rhino.Geometry.Transform.Mirror(Rhino.Geometry.Point3d.Origin,Rhino.Geometry.Vector3d.XAxis))
    xf=Rhino.Geometry.Transform.PlaneToPlane(frame,Rhino.Geometry.Plane.WorldXY)
    transformed={}
    for key,point in anchors.items():
        q=Rhino.Geometry.Point3d(point); q.Transform(xf)
        if not config['LatDay']:
            q.Transform(Rhino.Geometry.Transform.Mirror(Rhino.Geometry.Point3d.Origin,Rhino.Geometry.Vector3d.XAxis))
        transformed[key]=q
    def signed(points):
        a,b,c=[points[k] for k in ('a','b','c')]
        return (b.X-a.X)*(c.Y-a.Y)-(b.Y-a.Y)*(c.X-a.X)
    report['opposite_to_old']=signed(p['anchors'])*signed(transformed)<0
    report['ok']=True
except:
    report['error']=repr(traceback.format_exc())
with open(folder+r'\rhino_bottom_verify.json','w') as f:
    json.dump(report,f)
print(report)
if report.get('ok'):
    scope['dialog'](config)
