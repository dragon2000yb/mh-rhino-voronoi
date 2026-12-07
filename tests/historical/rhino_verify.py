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
    config['BanKinhKhoet']=5.0
    config['RebuildTruoc']=True
    config['ChoPhepGanDung']=True
    config['TachDoiDay']=False
    tol=sc.doc.ModelAbsoluteTolerance
    source=sc.doc.Objects.FindId(System.Guid('45672a19-abea-4ecd-822b-661521a710f8')) if False else None
    candidates=[o for o in sc.doc.Objects if isinstance(o.Geometry,Rhino.Geometry.Brep) and o.Geometry.Faces.Count==5]
    if candidates:
        source=candidates[0]
        b=source.Geometry.DuplicateBrep()
        report['source']='live five-face module'
    else:
        surfaces=[o for o in sc.doc.Objects if isinstance(o.Geometry,Rhino.Geometry.Brep) and not o.Attributes.Name]
        joined=Rhino.Geometry.Brep.JoinBreps([o.Geometry.DuplicateBrep() for o in surfaces],tol)
        modules=[g for g in joined or [] if g.Faces.Count==5]
        if modules:
            source=surfaces[0]
            b=modules[0]
            report['source']='joined live unnamed source surfaces'
        else:
            saved=Rhino.FileIO.File3dm.Read(sc.doc.Path)
            source=next(o for o in saved.Objects if isinstance(o.Geometry,Rhino.Geometry.Brep) and o.Geometry.Faces.Count==6)
            original=source.Geometry
            extra=[f.FaceIndex for f in original.Faces if f.IsPlanar(tol) and len(scope['neighbours'](original,f.FaceIndex))==1]
            assert len(extra)==1
            b=Rhino.Geometry.Brep.JoinBreps([f.DuplicateFace(False) for f in original.Faces if f.FaceIndex!=extra[0]],tol)[0]
            report['source']='saved six-face module with extra end flange omitted in test'
    report['roles']=scope['classify'](b,tol)
    cut,frame,halves=scope['automatic_cut'](b,report['roles'],config,tol)
    report['split']=True
    report['seams']={role:[c.IsLinear(tol*5) for c in cuts] for role,cuts in halves['_seams'].items()}
    report['common_plane_max_error']=max(abs(cut.DistanceTo(c.PointAtNormalizedLength(i/64.0))) for cuts in halves['_seams'].values() for c in cuts for i in range(65))
    assert report['common_plane_max_error']<=tol*5
    report['bottom_variants']=[]
    for relief,screws in ((False,False),(False,True),(True,False),(True,True)):
        variant=dict(config,TaoKhoet=relief,TaoLo=screws)
        bottom,lines,holes=scope['make_bottom'](b,report['roles'],variant,tol)
        assert bottom.IsValid and len(lines)==0
        assert bottom.Faces[0].Loops.Count==(3 if relief else 2)
        assert len(holes)==(5 if relief else 6) if screws else len(holes)==0
        report['bottom_variants'].append(dict(relief=relief,screws=screws,holes=len(holes)))
    def clone_piece(p):
        result=dict(p)
        result['brep']=p['brep'].DuplicateBrep()
        if 'layout_reference' in p:
            result['layout_reference']=p['layout_reference'].DuplicateBrep()
        for key in ('lines','holes','dividers','cut_edges','end_cuts'):
            if key in p:
                result[key]=[c.DuplicateCurve() for c in p[key]]
        result['anchors']={k:Rhino.Geometry.Point3d(v) for k,v in p['anchors'].items()}
        result.pop('label_candidates',None)
        return result
    built=scope['build_set'](b,config,tol,cut,frame,halves)
    body_pieces=[clone_piece(p) for p in built['pieces'] if p['role']!='DAY']
    result=scope['layout_set'](built,config)
    old={'__name__':'mh_baseline','__file__':folder+r'\MHBocVoronoi5Mat_v22.py'}
    with open(old['__file__'],'rb') as f:
        exec(compile(f.read().decode('utf-8-sig'),old['__file__'],'exec'),old)
    baseline=old['layout_set'](old['build_set'](b,config,tol,cut,frame,halves),config)
    report['unchanged_parts_max_deviation']=0.0
    for part in result['pieces']:
        before=next(p for p in baseline['pieces'] if p['role']==part['role'] and p['half']==part['half'])
        if part['role']=='TRONG':
            assert all(c.IsLinear(tol) for c in part['end_cuts'])
            assert part.get('backside',False)!=before.get('backside',False)
            assert abs(scope['area'](part['brep'])-scope['area'](before['brep']))>0
            continue
        for key in ('brep','lines','holes','dividers'):
            if key=='brep':
                a=Rhino.Geometry.Curve.JoinCurves(part['brep'].DuplicateNakedEdgeCurves(True,True),tol)
                bs=Rhino.Geometry.Curve.JoinCurves(before['brep'].DuplicateNakedEdgeCurves(True,True),tol)
            else:
                a,bs=part.get(key,[]),before.get(key,[])
            assert len(a)==len(bs)
            for curve in a:
                deviation=min(scope['curve_deviation'](curve,c) for c in bs)
                report['unchanged_parts_max_deviation']=max(report['unchanged_parts_max_deviation'],deviation)
                assert deviation<tol
    report['rebuild']=result['rebuild_deviation']
    report['pieces']=[dict(role=p['role'],half=p['half'],area=scope['area'](p['brep']),source_area=p['source_area'],original_area=p.get('original_source_area'),rebuild_deviation=p.get('rebuild_deviation'),hole_count=len(p['holes'])) for p in result['pieces']]
    result.update(source=str(source.Id),code='1')
    labels=[scope['piece_label']('1',p['role'],p['half'],'A') for p in result['pieces']]
    assert len(set(labels))==len(labels)
    report['labels']=labels
    for piece in result['pieces']:
        borders=Rhino.Geometry.Curve.JoinCurves(piece['brep'].DuplicateNakedEdgeCurves(True,True),tol)
        assert borders and all(c.IsClosed and c.IsValid for c in borders)
        box=piece['brep'].GetBoundingBox(True)
        assert abs(box.Min.Z)<=tol and abs(box.Max.Z)<=tol
    report['flat_end_cuts']=[dict(role=p['role'],half=p['half'],straight=[c.IsLinear(tol*10) for c in p.get('end_cuts',[])]) for p in result['pieces']]
    report['max_cut_deviation']=max(scope['curve_deviation'](c,Rhino.Geometry.LineCurve(c.PointAtStart,c.PointAtEnd)) for p in result['pieces'] for c in p.get('end_cuts',[]))
    floor=next(p for p in result['pieces'] if p['role']=='DAY')
    dividers=floor['dividers']
    assert len(dividers)>=2
    origin=dividers[0].PointAtStart
    direction=dividers[0].PointAtEnd-origin
    direction.Unitize()
    report['floor_divider_collinearity_error']=max(Rhino.Geometry.Vector3d.CrossProduct(c.PointAtNormalizedLength(i/32.0)-origin,direction).Length for c in dividers for i in range(33))
    assert report['floor_divider_collinearity_error']<tol
    # Full output verification in an isolated document, without changing the model.
    live=sc.doc
    scratch=Rhino.RhinoDoc.CreateHeadless(None)
    try:
        scratch.ModelAbsoluteTolerance=tol
        scratch.ModelUnitSystem=live.ModelUnitSystem
        for name in set(config[k] for k in ('LayerCat','LayerLine','LayerLo','LayerChu')):
            layer=Rhino.DocObjects.Layer()
            layer.Name=name
            scratch.Layers.Add(layer)
        sc.doc=scratch
        ids=scope['commit']([result],config)
        report['output_count']=len(ids)
        scratch.Write3dmFile(folder+r'\MH_verified_2_3.3dm',Rhino.FileIO.FileWriteOptions())
        split_config=dict(config,TachDoiDay=True)
        floors=scope['build_bottom_pieces'](b,report['roles'],split_config,tol,cut,frame,halves['_seams'])
        assert len(floors)==2
        split_result=scope['layout_set'](dict(pieces=floors+body_pieces,roles=report['roles']),split_config)
        split_result.update(source=str(source.Id),code='1')
        split_doc=Rhino.RhinoDoc.CreateHeadless(None)
        try:
            split_doc.ModelAbsoluteTolerance=tol
            split_doc.ModelUnitSystem=live.ModelUnitSystem
            for name in set(config[k] for k in ('LayerCat','LayerLine','LayerLo','LayerChu')):
                layer=Rhino.DocObjects.Layer(); layer.Name=name; split_doc.Layers.Add(layer)
            sc.doc=split_doc
            split_ids=scope['commit']([split_result],split_config)
            report['split_floor_pieces']=len(split_result['pieces'])
            report['split_floor_objects']=len(split_ids)
            report['split_floor_area_error']=abs(sum(scope['area'](p['brep']) for p in floors)-scope['area'](result['pieces'][0]['brep']))
            split_doc.Write3dmFile(folder+r'\MH_verified_split_2_3.3dm',Rhino.FileIO.FileWriteOptions())
        finally:
            sc.doc=scratch
            split_doc.Dispose()
    finally:
        sc.doc=live
        scratch.Dispose()
    report['ok']=True
except:
    report['error']=repr(traceback.format_exc())
with open(folder+r'\rhino_verify.json','w') as f:
    json.dump(report,f)
print(report)
