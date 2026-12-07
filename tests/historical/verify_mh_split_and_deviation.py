# -*- coding: utf-8 -*-
import Rhino, System, scriptcontext as sc, json, traceback
folder=r'D:\MANH HUNG\LINH TINH\CHATGPT'
path=folder+r'\MHBocVoronoi.py'
scope={'__name__':'mh_split_test','__file__':path}
with open(path,'rb') as f:
    exec(compile(f.read().decode('utf-8-sig'),path,'exec'),scope)
G=Rhino.Geometry
live=sc.doc
count_before=len(list(live.Objects))
report={}
try:
    with open(r'D:\MANH HUNG\LINH TINH\ISO RHINO BOC TACH\py\MHBocVoronoi.settings.json') as f:
        config=dict(scope['DEFAULTS']); config.update(json.load(f))
    source=live.Objects.FindId(System.Guid('16fea173-3cb3-44de-85d7-c671ac7c8abc'))
    assert source is not None
    tol=live.ModelAbsoluteTolerance
    b=source.Geometry.ToBrep() if isinstance(source.Geometry,G.Extrusion) else source.Geometry.DuplicateBrep()
    if b.Faces.Count!=5:
        b=scope['normalize_rhino_module'](b,config,tol)
    else:
        b,deviation=scope['rebuild_module'](b,config,tol)
    roles=scope['classify'](b,tol)
    cut,frame,halves=scope['automatic_cut'](b,roles,config,tol)
    def build(split):
        cfg=dict(config,TachDoiDay=split)
        result=scope['layout_set'](scope['build_set'](b,cfg,tol,cut,frame,halves),cfg)
        result.update(source=str(source.Id),code=str(config['BatDau']))
        return result,cfg
    whole,whole_config=build(False)
    split,split_config=build(True)
    report['piece_counts']=[len(whole['pieces']),len(split['pieces'])]
    floors=[p for p in split['pieces'] if p['role']=='DAY']
    floor=next(p for p in whole['pieces'] if p['role']=='DAY')
    assert len(whole['pieces'])==10 and len(split['pieces'])==11 and len(floors)==2
    assert sorted(p['half'] for p in floors)==[1,2]
    assert abs(sum(scope['area'](p['brep']) for p in floors)-scope['area'](floor['brep']))<tol
    for key in ('lines','holes'):
        actual=sum(c.GetLength() for p in floors for c in p[key])
        expected=sum(c.GetLength() for c in floor[key])
        assert abs(actual-expected)<tol*10,(key,actual,expected)
    report['bottom_area_preserved']=True
    report['marks_and_holes_preserved']=True
    report['whole_bottom_anchors']=len(floor['anchors'])
    # Real curved surface from yesterday: find a native Unroll result >1%.
    saved=Rhino.FileIO.File3dm.Read(r'C:\Users\Admin\Desktop\TEST 1.3dm')
    original=next(o.Geometry for o in saved.Objects if isinstance(o.Geometry,G.Brep) and o.Geometry.Faces.Count==6)
    face=original.Faces[0]
    centre=face.GetBoundingBox(True).Center
    approximate=None
    for normal in (G.Vector3d.XAxis,G.Vector3d.YAxis):
        try:
            candidates=scope['split_half'](face,G.Plane(centre,normal),tol)
        except:
            continue
        for i,half in enumerate(candidates):
            try:
                piece=scope['unroll_piece'](half,'TRONG',i+1,[],[],tol)
                if piece['approximate']:
                    approximate=piece
                    break
            except:
                pass
        if approximate is not None:
            report['deviation_test_source']='saved curved module'
            break
    if approximate is None:
        for height in (30.0,70.0,150.0,300.0):
            warped=G.Brep.CreateFromCornerPoints(
                G.Point3d(0,0,0),G.Point3d(200,0,0),
                G.Point3d(200,200,height),G.Point3d(0,200,0),tol)
            try:
                piece=scope['unroll_piece'](warped,'TRONG',1,[],[],tol)
                if piece['approximate']:
                    approximate=piece
                    report['deviation_test_source']='native warped-surface test'
                    break
            except:
                pass
    assert approximate is not None,'No distorted native Unroll result found'
    report['over_1_percent_continues']=approximate['unroll_area_error']*100.0
    for name,result,cfg in (('whole',whole,whole_config),('split',split,split_config),
                            ('approx',dict(pieces=[approximate],source='native-unroll-test',code='99'),config)):
        scratch=Rhino.RhinoDoc.CreateHeadless(None)
        try:
            scratch.ModelAbsoluteTolerance=tol
            scratch.ModelUnitSystem=live.ModelUnitSystem
            for layer_name in set(cfg[k] for k in ('LayerCat','LayerLine','LayerLo','LayerChu')):
                layer=Rhino.DocObjects.Layer(); layer.Name=layer_name; scratch.Layers.Add(layer)
            sc.doc=scratch
            ids=scope['commit']([result],cfg)
            report[name+'_objects']=len(ids)
            if name=='approx':
                labels=[scratch.Objects.FindId(oid).Geometry.PlainText for oid in ids
                        if isinstance(scratch.Objects.FindId(oid).Geometry,G.TextEntity)]
                assert any('~' in text and '%' in text for text in labels)
                report['approximate_labels']=list(labels)
                assert all(json.loads(scratch.Objects.FindId(oid).Attributes.GetUserString('MH_BOC_VORONOI'))['approximate'] for oid in ids)
            else:
                scratch.Write3dmFile(folder+'\\MH_bottom_'+name+'_1_15.3dm',Rhino.FileIO.FileWriteOptions())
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
with open(folder+r'\verify_mh_split_and_deviation.json','w') as f:
    json.dump(report,f)
print(report)
