# -*- coding: utf-8 -*-
import Rhino, System, scriptcontext as sc, json, traceback, math
folder=r'D:\MANH HUNG\LINH TINH\CHATGPT'
def load(filename,name):
    path=folder+'\\'+filename;scope={'__name__':name,'__file__':path}
    with open(path,'rb') as f: exec(compile(f.read().decode('utf-8-sig'),path,'exec'),scope)
    return scope
s=load('MHBocVoronoi5Mat.py','new');old=load('MHBocVoronoi5Mat_v29.py','old')
G=Rhino.Geometry;live=sc.doc;count=len(list(live.Objects));tol=live.ModelAbsoluteTolerance
report=dict(variants=[])
def side(anchors):
    v=anchors['b']-anchors['a'];w=anchors['c']-anchors['a'];return v.X*w.Y-v.Y*w.X
try:
    with open(r'D:\MANH HUNG\LINH TINH\ISO RHINO BOC TACH\py\tron\MHBocVoronoi5Mat.settings.json') as f:
        cfg=dict(s['DEFAULTS']);cfg.update(json.load(f))
    cfg.update(TaoDauNoi=True,TachDoiDay=True,GiuSrf=True)
    sid='5361071a-4920-43a5-a0ae-2f2526e77455'
    source=live.Objects.FindId(System.Guid(sid)).Geometry.DuplicateBrep()
    native_align=s['align_source_frame']
    current=[]
    def checked_align(piece,anchors,frame,tol,preserve_handedness=False):
        target=dict((k,s['frame_point'](frame,anchors[k])) for k in ('a','b','c'))
        before=side(piece['anchors']);expected=side(target)
        native_align(piece,anchors,frame,tol,preserve_handedness)
        if piece['role']=='TREN':
            after=side(piece['anchors'])
            assert expected*after>0,(piece['half'],expected,before,after)
            current.append(dict(half=piece['half'],source_side=expected,before=before,after=after,corrected=before*after<0))
    s['align_source_frame']=checked_align
    for variant in range(8):
        b=source.DuplicateBrep()
        b.Transform(G.Transform.Rotation((variant%4)*.63,G.Vector3d.ZAxis,b.GetBoundingBox(True).Center))
        if variant>=4: b.Flip()
        roles=s['classify'](b,tol);cut,frame,halves=s['automatic_cut'](b,roles,cfg,tol)
        if variant==0:
            result=s['build_set'](b,cfg,tol,cut,frame,halves)
            baseline=old['build_set'](b,cfg,tol,cut,frame,halves)
            for p in result['pieces']:
                q=next(x for x in baseline['pieces'] if x['role']==p['role'] and x['half']==p['half'])
                assert abs(s['area'](p['brep'])-old['area'](q['brep']))<tol
                if p['role']!='TREN':
                    ac=G.AreaMassProperties.Compute(p['brep']).Centroid
                    bc=G.AreaMassProperties.Compute(q['brep']).Centroid
                    assert ac.DistanceTo(bc)<tol
                    assert set(p['anchors'])==set(q['anchors'])
                    assert all(p['anchors'][k].DistanceTo(q['anchors'][k])<tol for k in p['anchors'])
            report['other_roles_unchanged']=True
            report['original_halves']=list(current)
            current[:]=[]
            full=result
        else:
            s['ROLES']=('TREN',)
            original_bottom=s['build_bottom_pieces'];s['build_bottom_pieces']=lambda *args:[]
            try: result=s['build_set'](b,cfg,tol,cut,frame,halves)
            finally: s['build_bottom_pieces']=original_bottom
        report['variants'].append(dict(variant=variant,checks=list(current)))
        current[:]=[]
    result=s['layout_set'](full,cfg);result.update(source=sid,code='41')
    for p in result['pieces']:
        marks=s['join_mark_curves'](p,cfg,tol)
        assert len(marks)==2
        for c in marks:
            assert all(any(s['on_face'](face,c.PointAtNormalizedLength(j/8.0),tol) for face in p['brep'].Faces) for j in range(9))
    for role in ('LED','TREN'):
        pair=[p for p in result['pieces'] if p['role']==role]
        loops=[max(G.Curve.JoinCurves(p['brep'].DuplicateNakedEdgeCurves(True,True),tol),key=s['area']) for p in pair]
        assert G.Curve.PlanarClosedCurveRelationship(loops[0],loops[1],G.Plane.WorldXY,tol)==G.RegionContainment.Disjoint
    scratch=Rhino.RhinoDoc.CreateHeadless(None)
    try:
        scratch.ModelAbsoluteTolerance=tol;scratch.ModelUnitSystem=live.ModelUnitSystem
        for name in set(cfg[k] for k in ('LayerCat','LayerLine','LayerLo','LayerChu')):
            layer=Rhino.DocObjects.Layer();layer.Name=name;scratch.Layers.Add(layer)
        sc.doc=scratch;added=s['commit']([result],cfg)
        scratch.Write3dmFile(folder+r'\MH_top_orientation_2_10.3dm',Rhino.FileIO.FileWriteOptions())
        report['exported_objects']=len(added)
    finally:
        sc.doc=live;scratch.Dispose()
    report['piece_count']=len(result['pieces'])
    assert len(list(live.Objects))==count
    report['model_unchanged']=True;report['ok']=True
except: report['error']=traceback.format_exc()
finally:sc.doc=live
with open(folder+r'\verify_M_orientation.json','w') as f:json.dump(report,f)
