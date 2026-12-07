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
old=load_module('MHBocVoronoi5Mat_v26.py','before')
G=Rhino.Geometry
live=sc.doc
count_before=len(list(live.Objects))
report={}
try:
    with open(r'D:\MANH HUNG\LINH TINH\ISO RHINO BOC TACH\py\tron\MHBocVoronoi5Mat.settings.json') as f:
        config=dict(scope['DEFAULTS']); config.update(json.load(f))
    config.update(TaoDauNoi=True,TachDoiDay=True)
    tol=live.ModelAbsoluteTolerance
    obj=live.Objects.FindId(System.Guid('0f34650d-88f4-4212-9c99-05177b25bdd1'))
    assert obj is not None
    b=obj.Geometry.DuplicateBrep(); roles=scope['classify'](b,tol)
    cut,frame,halves=scope['automatic_cut'](b,roles,config,tol)
    result=scope['build_set'](b,config,tol,cut,frame,halves)
    try:
        old['build_set'](b,config,tol,cut,frame,halves)
        raise AssertionError('Expected version 2.6 missing-marker regression')
    except ValueError as error:
        assert '_join_head' in str(error)
        report['previous_failure_reproduced']=True
    baseline=result
    report['led_alignment']=[]
    for p in result['pieces']:
        assert '_join_head' in p['anchors'],(p['role'],p['half'])
        if p['role']=='LED':
            original=halves['LED'][p['half']-1]
            rings=scope['face_rings'](b,roles['LED'],tol)
            half,rails,dev=scope['rebuild_half'](original,rings,config,tol)
            guide=scope['shared_loop'](b,roles['LED'],roles['DAI'])
            def dist(rail):
                q=rail.PointAtNormalizedLength(.5); ok,t=guide.ClosestPoint(q)
                return q.DistanceTo(guide.PointAt(t))
            anchors=scope['half_anchors'](half,min(rails,key=dist),tol)
            targets=dict((k,scope['frame_point'](frame,q)) for k,q in anchors.items())
            error=max(p['anchors'][k].DistanceTo(q) for k,q in targets.items())
            assert error<tol*5,(p['half'],error)
            expected=half.DuplicateBrep()
            expected.Transform(G.Transform.PlaneToPlane(frame,G.Plane.WorldXY))
            box=expected.GetBoundingBox(True)
            expected.Transform(G.Transform.Translation(0,0,-box.Center.Z))
            curves=G.Curve.JoinCurves(p['brep'].DuplicateNakedEdgeCurves(True,True),tol)
            expected_curves=G.Curve.JoinCurves(expected.DuplicateNakedEdgeCurves(True,True),tol)
            deviation=max(min(scope['curve_deviation'](c,q) for q in expected_curves) for c in curves)
            assert deviation<tol*5,(p['half'],deviation)
            report['led_alignment'].append(dict(half=p['half'],anchor_error=error,border_deviation=deviation))
            assert not p.get('backside',False)
        else:
            before=next(q for q in baseline['pieces'] if q['role']==p['role'] and q['half']==p['half'])
            assert abs(scope['area'](p['brep'])-scope['area'](before['brep']))<tol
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
                scratch.Write3dmFile(folder+r'\MH_five_mat_marks_2_7.3dm',Rhino.FileIO.FileWriteOptions())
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
with open(folder+r'\verify_missing_head.json','w') as f:
    json.dump(report,f)
print(report)
