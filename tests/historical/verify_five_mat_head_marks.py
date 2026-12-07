# -*- coding: utf-8 -*-
import Rhino, System, scriptcontext as sc, json, traceback
folder=r'D:\MANH HUNG\LINH TINH\CHATGPT'
def load_module(filename,name):
    path=folder+'\\'+filename
    scope={'__name__':name,'__file__':path}
    with open(path,'rb') as f:
        exec(compile(f.read().decode('utf-8-sig'),path,'exec'),scope)
    return scope
scope=load_module('MHBocVoronoi5Mat.py','new')
old=load_module('MHBocVoronoi5Mat_v24.py','before')
G=Rhino.Geometry
live=sc.doc
count_before=len(list(live.Objects))
report={}
try:
    with open(r'D:\MANH HUNG\LINH TINH\ISO RHINO BOC TACH\py\tron\MHBocVoronoi5Mat.settings.json') as f:
        config=dict(scope['DEFAULTS']); config.update(json.load(f))
    config.update(TaoDauNoi=True,TachDoiDay=True)
    tol=live.ModelAbsoluteTolerance
    obj=live.Objects.FindId(System.Guid('99a52694-f7c5-47c2-a4dc-1a5f5247afb0'))
    assert obj is not None
    b=obj.Geometry.DuplicateBrep(); roles=scope['classify'](b,tol)
    cut,frame,halves=scope['automatic_cut'](b,roles,config,tol)
    result=scope['build_set'](b,config,tol,cut,frame,halves)
    baseline=old['build_set'](b,dict(config,LatLED=True),tol,cut,frame,halves)
    report['led_unflipped_max_deviation']=0.0
    for p in result['pieces']:
        assert '_join_head' in p['anchors'],(p['role'],p['half'])
        if p['role']=='LED':
            before=next(q for q in baseline['pieces'] if q['role']=='LED' and q['half']==p['half'])
            expected=before['brep'].DuplicateBrep()
            expected.Transform(G.Transform.Mirror(G.Point3d.Origin,G.Vector3d.XAxis))
            a=G.Curve.JoinCurves(p['brep'].DuplicateNakedEdgeCurves(True,True),tol)
            bs=G.Curve.JoinCurves(expected.DuplicateNakedEdgeCurves(True,True),tol)
            for c in a:
                d=min(scope['curve_deviation'](c,q) for q in bs)
                report['led_unflipped_max_deviation']=max(report['led_unflipped_max_deviation'],d)
                assert d<tol
            assert not p.get('backside',False)
    result=scope['layout_set'](result,config)
    result.update(source=str(obj.Id),code='1')
    report['piece_count']=len(result['pieces'])
    report['approximate_count']=sum(p.get('approximate',False) for p in result['pieces'])
    for p in result['pieces']:
        mark=scope['join_mark_curves'](p,config,tol)
        assert len(mark)==2 and all(isinstance(c,G.LineCurve) for c in mark)
        for line in mark:
            for i in range(9):
                assert any(scope['on_face'](face,line.PointAtNormalizedLength(i/8.0),tol) for face in p['brep'].Faces)
    whole=scope['build_bottom_pieces'](b,roles,dict(config,TachDoiDay=False),tol,cut,frame,halves['_seams'])
    assert len(whole)==1 and len(scope['join_mark_curves'](whole[0],config,tol))==2
    report['whole_bottom_one_cross']=True
    report['exports']={}
    for enabled in (True,False):
        cfg=dict(config,TaoDauNoi=enabled)
        scratch=Rhino.RhinoDoc.CreateHeadless(None)
        try:
            scratch.ModelAbsoluteTolerance=tol; scratch.ModelUnitSystem=live.ModelUnitSystem
            for name in set(cfg[k] for k in ('LayerCat','LayerLine','LayerLo','LayerChu')):
                layer=Rhino.DocObjects.Layer(); layer.Name=name; scratch.Layers.Add(layer)
            sc.doc=scratch
            added=scope['commit']([result],cfg)
            marks={}; labels=[]
            for oid in added:
                item=scratch.Objects.FindId(oid)
                meta=json.loads(item.Attributes.GetUserString('MH_BOC_VORONOI'))
                if meta['kind']=='DAU_NOI':
                    key=meta['role']+'.'+str(meta['half'])
                    marks[key]=marks.get(key,0)+1
                    assert scratch.Layers[item.Attributes.LayerIndex].FullPath==cfg['LayerLine']
                if isinstance(item.Geometry,G.TextEntity):
                    labels.append(item.Geometry.PlainText)
                    assert '%' not in item.Geometry.PlainText and '~' not in item.Geometry.PlainText
            if enabled:
                assert len(marks)==len(result['pieces']) and all(n==2 for n in marks.values())
                scratch.Write3dmFile(folder+r'\MH_five_mat_marks_2_5.3dm',Rhino.FileIO.FileWriteOptions())
            else:
                assert not marks
            report['exports'][str(enabled)]=dict(crosses=len(marks),objects=len(added),labels=list(labels))
        finally:
            sc.doc=live
            scratch.Dispose()
    assert len(list(live.Objects))==count_before
    report['model_unchanged']=True
    report['ok']=True
except:
    report['error']=repr(traceback.format_exc())
finally:
    sc.doc=live
with open(folder+r'\verify_five_mat_head_marks.json','w') as f:
    json.dump(report,f)
print(report)
