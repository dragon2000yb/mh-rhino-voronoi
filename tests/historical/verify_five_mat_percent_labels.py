# -*- coding: utf-8 -*-
import Rhino, scriptcontext as sc, json, traceback
folder=r'D:\MANH HUNG\LINH TINH\CHATGPT'
path=folder+r'\MHBocVoronoi5Mat.py'
scope={'__name__':'percent_label_test','__file__':path}
with open(path,'rb') as f:
    exec(compile(f.read().decode('utf-8-sig'),path,'exec'),scope)
G=Rhino.Geometry
live=sc.doc
report={}
try:
    config=dict(scope['DEFAULTS'],TaoDauNoi=False)
    tol=live.ModelAbsoluteTolerance
    piece=None
    for height in (30.0,70.0,150.0,300.0):
        warped=G.Brep.CreateFromCornerPoints(G.Point3d(0,0,0),G.Point3d(200,0,0),
                    G.Point3d(200,200,height),G.Point3d(0,200,0),tol)
        candidate=scope['unroll_piece'](warped,'TRONG',1,[],[],tol,allow_approximate=True)
        if candidate['approximate']:
            piece=candidate
            break
    assert piece is not None
    scratch=Rhino.RhinoDoc.CreateHeadless(None)
    try:
        scratch.ModelAbsoluteTolerance=tol
        for name in set(config[k] for k in ('LayerCat','LayerLine','LayerLo','LayerChu')):
            layer=Rhino.DocObjects.Layer(); layer.Name=name; scratch.Layers.Add(layer)
        sc.doc=scratch
        ids=scope['commit']([dict(pieces=[piece],code='9',source='percent-label-test')],config)
        labels=[scratch.Objects.FindId(oid).Geometry.PlainText for oid in ids
                if isinstance(scratch.Objects.FindId(oid).Geometry,G.TextEntity)]
        assert labels and all('%' not in text and '~' not in text for text in labels)
        assert all(json.loads(scratch.Objects.FindId(oid).Attributes.GetUserString('MH_BOC_VORONOI'))['approximate'] for oid in ids)
        report.update(ok=True,area_error_percent=piece['unroll_area_error']*100.0,labels=list(labels))
    finally:
        sc.doc=live
        scratch.Dispose()
except:
    report['error']=repr(traceback.format_exc())
finally:
    sc.doc=live
with open(folder+r'\verify_five_mat_percent_labels.json','w') as f:
    json.dump(report,f)
print(report)
