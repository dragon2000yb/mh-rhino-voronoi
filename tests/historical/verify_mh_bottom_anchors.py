# -*- coding: utf-8 -*-
import Rhino, System, scriptcontext as sc, json, traceback
folder=r'D:\MANH HUNG\LINH TINH\CHATGPT'
path=folder+r'\MHBocVoronoi.py'
scope={'__name__':'mh_bottom_anchors_test','__file__':path}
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
    if source is None:
        source=next(o for o in live.Objects if str(o.Id).startswith('16fea173'))
    report['source']=str(source.Id)
    tol=live.ModelAbsoluteTolerance
    b=source.Geometry.ToBrep() if isinstance(source.Geometry,G.Extrusion) else source.Geometry.DuplicateBrep()
    if b.Faces.Count!=5:
        b=scope['normalize_rhino_module'](b,config,tol)
    else:
        b,deviation=scope['rebuild_module'](b,config,tol)
    roles=scope['classify'](b,tol)
    cut,frame,halves=scope['automatic_cut'](b,roles,config,tol)
    bottom,lines,holes=scope['make_bottom'](b,roles,config,tol)
    anchors,dividers=scope['bottom_annotations'](b,roles,bottom,cut,config,tol)
    anchors.update(scope['bottom_half_anchors'](bottom,cut,dividers,tol))
    report['input_anchor_count']=len(anchors)
    report['half_1_points']=sum(k.startswith('h1_') for k in anchors)
    report['half_2_points']=sum(k.startswith('h2_') for k in anchors)
    try:
        scope['unroll_piece'](bottom,'DAY',0,lines,holes,tol,anchors,dividers)
        report['old_unroll_succeeded']=True
    except Exception as error:
        report['old_unroll_error']=repr(error)[:200]
    fixed=scope['flatten_bottom'](bottom,lines,holes,anchors,dividers,frame,tol)
    assert set(fixed['anchors'])==set(anchors)
    report['preserved_anchor_count']=len(fixed['anchors'])
    report['max_anchor_error']=max(fixed['anchors'][k].DistanceTo(scope['frame_point'](frame,p)) for k,p in anchors.items())
    assert report['max_anchor_error']<tol
    assert len(fixed['lines'])==len(lines) and len(fixed['holes'])==len(holes) and len(fixed['dividers'])==len(dividers)
    assert abs(scope['area'](fixed['brep'])-scope['area'](bottom))<tol
    result=scope['layout_set'](scope['build_set'](b,config,tol,cut,frame,halves),config)
    result.update(source=str(source.Id),code=str(config['BatDau']))
    floor=next(p for p in result['pieces'] if p['role']=='DAY')
    assert set(floor['anchors'])==set(anchors)
    report['piece_count']=len(result['pieces'])
    scratch=Rhino.RhinoDoc.CreateHeadless(None)
    try:
        scratch.ModelAbsoluteTolerance=tol
        scratch.ModelUnitSystem=live.ModelUnitSystem
        for name in set(config[k] for k in ('LayerCat','LayerLine','LayerLo','LayerChu')):
            layer=Rhino.DocObjects.Layer(); layer.Name=name; scratch.Layers.Add(layer)
        sc.doc=scratch
        ids=scope['commit']([result],config)
        report['output_count']=len(ids)
        scratch.Write3dmFile(folder+r'\MH_bottom_fix_1_14.3dm',Rhino.FileIO.FileWriteOptions())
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
with open(folder+r'\verify_mh_bottom_anchors.json','w') as f:
    json.dump(report,f)
print(report)
