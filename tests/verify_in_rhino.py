# -*- coding: utf-8 -*-
"""Run with Rhino RunPythonScript; select one or more five-face source modules."""
from __future__ import print_function
import os, json, traceback
import Rhino, scriptcontext as sc
G=Rhino.Geometry
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH=os.path.join(ROOT,'src','MHBocVoronoi5Mat.py')
scope={'__name__':'mh_verification','__file__':PATH}
with open(PATH,'rb') as handle:
    exec(compile(handle.read().decode('utf-8-sig'),PATH,'exec'),scope)
config=dict(scope['DEFAULTS'])
for settings in (os.path.join(ROOT,'config','MHBocVoronoi5Mat.settings.example.json'),
                 os.path.join(ROOT,'src','MHBocVoronoi5Mat.settings.json')):
    if os.path.isfile(settings):
        with open(settings,'r') as handle: config.update(json.load(handle))
# Isolate assertions on the caller's explicit source selection.
live=sc.doc
tol=live.ModelAbsoluteTolerance
before_count=live.Objects.Count
report={'version':scope['VERSION'],'checks':[]}
get=Rhino.Input.Custom.GetObject()
get.SetCommandPrompt(u'Chon khoi goc 5 mat de kiem tra; khong thay doi mo hinh')
get.GeometryFilter=Rhino.DocObjects.ObjectType.Surface|Rhino.DocObjects.ObjectType.PolysrfFilter
get.SubObjectSelect=False
get.GetMultiple(1,0)
if get.CommandResult()==Rhino.Commands.Result.Success:
    native_align=scope['align_source_frame']
    def signed(points):
        v=points['b']-points['a']; w=points['c']-points['a']
        return v.X*w.Y-v.Y*w.X
    for index in range(get.ObjectCount):
        obj=get.Object(index).Object()
        row={'source':str(obj.Id),'top_handedness':[]}
        report['checks'].append(row)
        try:
            def checked_align(piece,source,frame,tol,preserve_handedness=False):
                native_align(piece,source,frame,tol,preserve_handedness)
                if piece['role']=='TREN':
                    projected=dict((k,scope['frame_point'](frame,source[k])) for k in ('a','b','c'))
                    expected=signed(projected); actual=signed(piece['anchors'])
                    assert expected*actual>0,'M marking side differs from source'
                    row['top_handedness'].append({'half':piece['half'],'ok':True})
            scope['align_source_frame']=checked_align
            source=obj.Geometry.DuplicateBrep()
            roles=scope['classify'](source,tol)
            cut,frame,halves=scope['automatic_cut'](source,roles,config,tol)
            result=scope['build_set'](source,config,tol,cut,frame,halves)
            expected_count=12 if config['TachDoiDay'] else 11
            assert len(result['pieces'])==expected_count,'Unexpected number of parts'
            result=scope['layout_set'](result,config)
            for piece in result['pieces']:
                assert piece['brep'].IsValid,(piece['role'],piece['half'],'invalid')
                borders=G.Curve.JoinCurves(piece['brep'].DuplicateNakedEdgeCurves(True,True),tol)
                assert borders and all(c.IsClosed for c in borders),'Open border'
                if config['TaoDauNoi']:
                    marks=scope['join_mark_curves'](piece,config,tol)
                    assert len(marks)==2,'Expected one cross with two arms'
                    for line in marks:
                        for j in range(9):
                            point=line.PointAtNormalizedLength(j/8.0)
                            assert any(scope['on_face'](face,point,tol) for face in piece['brep'].Faces),'Marker outside material'
            for role in ('LED','TREN'):
                pair=[piece for piece in result['pieces'] if piece['role']==role]
                loops=[max(G.Curve.JoinCurves(p['brep'].DuplicateNakedEdgeCurves(True,True),tol),key=scope['area']) for p in pair]
                assert G.Curve.PlanarClosedCurveRelationship(loops[0],loops[1],G.Plane.WorldXY,tol)==G.RegionContainment.Disjoint,'Overlapping strips'
            row.update(ok=True,pieces=len(result['pieces']),maximum_area_error=max(p['unroll_area_error'] for p in result['pieces']))
        except Exception:
            row.update(ok=False,error=traceback.format_exc())
        finally:
            scope['align_source_frame']=native_align
    report['model_object_count_unchanged']=live.Objects.Count==before_count
    report['ok']=report['model_object_count_unchanged'] and all(row.get('ok',False) for row in report['checks'])
    output=os.path.join(ROOT,'tests','results')
    if not os.path.isdir(output):os.makedirs(output)
    with open(os.path.join(output,'verification.json'),'w') as handle:json.dump(report,handle,indent=2)
    print(json.dumps(report,indent=2))
else:
    print('Verification cancelled; no source geometry changed.')
