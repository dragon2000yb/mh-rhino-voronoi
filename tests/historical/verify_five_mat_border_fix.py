# -*- coding: utf-8 -*-
import Rhino, System, scriptcontext as sc, json, traceback
folder=r'D:\MANH HUNG\LINH TINH\CHATGPT'
def load_module(filename,name):
    path=folder+'\\'+filename
    scope={'__name__':name,'__file__':path}
    with open(path,'rb') as f:
        exec(compile(f.read().decode('utf-8-sig'),path,'exec'),scope)
    return scope
scope=load_module('MHBocVoronoi5Mat.py','fixed')
old=load_module('MHBocVoronoi5Mat_v23.py','before')
G=Rhino.Geometry
live=sc.doc
count_before=len(list(live.Objects))
report={'cases':[]}
try:
    with open(r'D:\MANH HUNG\LINH TINH\ISO RHINO BOC TACH\py\tron\MHBocVoronoi5Mat.settings.json') as f:
        config=dict(scope['DEFAULTS']); config.update(json.load(f))
    with open(folder+r'\diagnose_five_mat_border.json') as f:
        ids=[item['id'] for item in json.load(f)['cases']]
    tol=live.ModelAbsoluteTolerance
    first=None
    for oid in ids:
        obj=live.Objects.FindId(System.Guid(oid))
        b=obj.Geometry.DuplicateBrep()
        roles=scope['classify'](b,tol)
        cut,frame,halves=scope['automatic_cut'](b,roles,config,tol)
        floors=scope['build_bottom_pieces'](b,roles,dict(config,TachDoiDay=True),tol,cut,frame,halves['_seams'])
        whole=scope['build_bottom_pieces'](b,roles,dict(config,TachDoiDay=False),tol,cut,frame,halves['_seams'])
        before=old['build_bottom_pieces'](b,roles,dict(config,TachDoiDay=True),tol,cut,frame,halves['_seams'])
        item=dict(id=oid,old_invalid=sum(not p['brep'].IsValid for p in before),floor_count=len(floors))
        assert len(floors)==2
        for p in floors:
            border=G.Curve.JoinCurves(p['brep'].DuplicateNakedEdgeCurves(True,True),tol)
            assert p['brep'].IsValid and border and all(c.IsValid and c.IsClosed for c in border)
            assert p['lines'] and p['dividers']
        item['area_error']=abs(sum(scope['area'](p['brep']) for p in floors)-scope['area'](whole[0]['brep']))
        assert item['area_error']<tol
        for key in ('lines','holes'):
            difference=abs(sum(c.GetLength() for p in floors for c in p[key])-sum(c.GetLength() for c in whole[0][key]))
            assert difference<tol*10,(oid,key,difference)
        report['cases'].append(item)
        if first is None:
            first=(obj,b,roles,cut,frame,halves)
    assert any(c['old_invalid'] for c in report['cases'])
    report['full_sources']=[]
    first_result=None
    for oid in ids:
        obj=live.Objects.FindId(System.Guid(oid))
        b=obj.Geometry.DuplicateBrep(); roles=scope['classify'](b,tol)
        cut,frame,halves=scope['automatic_cut'](b,roles,config,tol)
        result=scope['layout_set'](scope['build_set'](b,config,tol,cut,frame,halves),config)
        result.update(source=str(obj.Id),code=str(config['BatDau']))
        scope['move_set'](result,b.GetBoundingBox(True).Min)
        for p in result['pieces']:
            border=G.Curve.JoinCurves(p['brep'].DuplicateNakedEdgeCurves(True,True),tol)
            assert p['brep'].IsValid and border and all(c.IsClosed for c in border),(oid,p['role'],p['half'])
        report['full_sources'].append(oid)
        if first_result is None:
            first_result=result
    result=first_result
    scratch=Rhino.RhinoDoc.CreateHeadless(None)
    try:
        scratch.ModelAbsoluteTolerance=tol
        scratch.ModelUnitSystem=live.ModelUnitSystem
        for name in set(config[k] for k in ('LayerCat','LayerLine','LayerLo','LayerChu')):
            layer=Rhino.DocObjects.Layer(); layer.Name=name; scratch.Layers.Add(layer)
        sc.doc=scratch
        added=scope['commit']([result],config)
        report['piece_count']=len(result['pieces'])
        report['output_count']=len(added)
        scratch.Write3dmFile(folder+r'\MH_five_mat_border_fix_2_4.3dm',Rhino.FileIO.FileWriteOptions())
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
with open(folder+r'\verify_five_mat_border_fix.json','w') as f:
    json.dump(report,f)
print(report)
