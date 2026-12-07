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
old=load_module('MHBocVoronoi5Mat_v28.py','before')
G=Rhino.Geometry
live=sc.doc
count_before=len(list(live.Objects))
report={}
try:
    with open(r'D:\MANH HUNG\LINH TINH\ISO RHINO BOC TACH\py\tron\MHBocVoronoi5Mat.settings.json') as f:
        config=dict(scope['DEFAULTS']); config.update(json.load(f))
    config.update(TaoDauNoi=True,TachDoiDay=True)
    tol=live.ModelAbsoluteTolerance
    obj=live.Objects.FindId(System.Guid('a0178c88-3b24-4e45-ba85-cd90c89fa1e5'))
    assert obj is not None
    b=obj.Geometry.DuplicateBrep(); roles=scope['classify'](b,tol)
    cut,frame,halves=scope['automatic_cut'](b,roles,config,tol)
    result=scope['build_set'](b,config,tol,cut,frame,halves)
    try:
        old['build_set'](b,config,tol,cut,frame,halves)
        raise AssertionError('Expected previous split following-curve failure')
    except ValueError as error:
        assert u'Trải mặt lỗi hoặc mất đường đi theo' in str(error)
        report['previous_failure_reproduced']=True
    for p in result['pieces']:
        if p['role']!='DAY':
            assert len(p['end_cuts'])==2,(p['role'],p['half'])
            assert all(c.IsValid and c.GetLength()>tol for c in p['end_cuts'])
    before=dict(((p['role'],p['half']),scope['area'](p['brep'])) for p in result['pieces'])
    result=scope['layout_set'](result,config)
    report['strip_pairs_disjoint']=[]
    for role in ('LED','TREN'):
        pair=[p for p in result['pieces'] if p['role']==role]
        loops=[max(G.Curve.JoinCurves(p['brep'].DuplicateNakedEdgeCurves(True,True),tol),key=scope['area']) for p in pair]
        relationship=G.Curve.PlanarClosedCurveRelationship(loops[0],loops[1],G.Plane.WorldXY,tol)
        assert relationship==G.RegionContainment.Disjoint,(role,str(relationship))
        report['strip_pairs_disjoint'].append(role)
    for p in result['pieces']:
        assert abs(scope['area'](p['brep'])-before[(p['role'],p['half'])])<tol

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
                scratch.Write3dmFile(folder+r'\MH_five_mat_marks_2_9.3dm',Rhino.FileIO.FileWriteOptions())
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
    import sys
    tb=sys.exc_info()[2]
    while tb.tb_next: tb=tb.tb_next
    local=tb.tb_frame.f_locals
    report['layout_debug']=dict((k,str(local.get(k))) for k in ('role','normal','vector','relationship','trial'))
    report['error']=repr(traceback.format_exc())
finally:
    sc.doc=live
with open(folder+r'\verify_26_fix.json','w') as f:
    json.dump(report,f)
print(report)
