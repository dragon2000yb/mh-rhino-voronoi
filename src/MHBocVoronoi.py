# -*- coding: utf-8 -*-
"""MH Boc Voronoi 1.15.
Supports the original five-face module and split Rhino end strips.
Uses native Rhino geometry and Grasshopper OffsetCurveLoose.
"""
from __future__ import print_function
import math, os, json, System, Rhino, scriptcontext as sc

try:
    unicode
except NameError:
    unicode = str

G=Rhino.Geometry
VERSION='1.15'
KEY='MH_BocVoronoi_1_15_bottom'
SETTINGS=os.path.splitext(os.path.abspath(__file__))[0]+'.settings.json'
DEFAULTS=dict(BatDau=1,HauTo='A',DayRong=25.0,KhoetCachBien=15.0,
              BanKinhKhoet=10.0,LoCachBien=15.0,DuongKinhLo=5.0,ChiaLo=6,
              BoLoDau=True,ChuDai=7.0,ChuMat=20.0,ChuDay=30.0,
              TiLeChu=80.0,KheChiTiet=20.0,CachBo=100.0,SoCot=3,
              TaoDay=True,TaoLo=True,TaoLine=True,TaoChu=True,GiuSrf=False,
              DatRieng=False,LatDay=True,DanhDauNua=True,TachDoiDay=False,KheNhomTon=500.0,
              RebuildTruoc=True,RebuildDiem=300,RebuildBac=3,
              LayerCat='CAT',LayerLine='SOI',LayerLo='DIEM_CHAN',LayerChu='danh_dau')
ROLES=('DAI','LED','NGOAI','TRONG','TREN')


def settings_load():
    result=dict(DEFAULTS)
    sources=[]
    try:
        with open(SETTINGS,'r') as f:
            sources.append(json.load(f))
    except (IOError,ValueError):
        pass
    sources.append(sc.sticky.get(KEY,{}))
    for saved in sources:
        if not isinstance(saved,dict):
            continue
        for k,v in saved.items():
            if k not in DEFAULTS:
                continue
            try:
                default=DEFAULTS[k]
                if isinstance(default,bool):
                    result[k]=bool(v)
                elif isinstance(default,(int,float)):
                    num=float(v)
                    if not math.isnan(num) and not math.isinf(num) and 0<num<=1e8:
                        result[k]=int(num) if isinstance(default,int) else num
                else:
                    result[k]=unicode(v)
            except:
                pass
    result['KheNhomTon']=max(500.0,result['KheNhomTon'])
    return result


def settings_save(config):
    sc.sticky[KEY]=dict(config)
    try:
        temporary=SETTINGS+'.tmp'
        fields=[]
        for key in sorted(DEFAULTS):
            value=config[key]
            if not isinstance(DEFAULTS[key],(bool,int,float)):
                escaped=[]
                for ch in unicode(value):
                    n=ord(ch)
                    if n>65535:
                        n-=65536
                        escaped.append('\\u%04x\\u%04x'%(55296+(n>>10),56320+(n&1023)))
                    else:
                        escaped.append('\\u%04x'%n)
                encoded='"'+''.join(escaped)+'"'
            else:
                encoded=json.dumps(value)
            fields.append('  '+json.dumps(key)+': '+encoded)
        System.IO.File.WriteAllText(temporary,'{\n'+',\n'.join(fields)+'\n}')
        if System.IO.File.Exists(SETTINGS):
            System.IO.File.Replace(temporary,SETTINGS,None)
        else:
            System.IO.File.Move(temporary,SETTINGS)
    except:
        print(u'Chỉ nhớ thông số trong phiên Rhino; chưa lưu được file settings.')


def area(geometry):
    props=G.AreaMassProperties.Compute(geometry)
    if props is None:
        raise ValueError(u'Không tính được diện tích hình học.')
    return props.Area


def neighbours(brep,index):
    result=set()
    for ei in brep.Faces[index].AdjacentEdges():
        result.update(int(i) for i in brep.Edges[ei].AdjacentFaces())
    result.discard(index)
    return result


def naked_closed(brep,index):
    return [brep.Edges[i]
            for i in set(int(x) for x in brep.Faces[index].AdjacentEdges())
            if brep.Edges[i].IsClosed
            and brep.Edges[i].Valence==G.EdgeAdjacency.Naked]


def classify(brep,tol):
    if not brep.IsValid or brep.Faces.Count!=5:
        raise ValueError(u'Mẫu hiện tại cần polysurface 5 mặt dạng vòng như file Grasshopper.')

    ends=[f.FaceIndex for f in brep.Faces
          if naked_closed(brep,f.FaceIndex)
          and len(neighbours(brep,f.FaceIndex))==1]
    if len(ends)!=2:
        raise ValueError(u'Không nhận được hai đầu hở của chuỗi 5 mặt.')

    def strip_width(i):
        edges=[e for e in brep.Faces[i].DuplicateFace(False).Edges if e.IsClosed]
        if len(edges)!=2:
            raise ValueError(u'Dải mép không có hai vòng kín.')
        return area(brep.Faces[i])/max(
            sum(e.GetLength() for e in edges)/2.0,tol)

    cap=min(ends,key=strip_width)
    led=list(neighbours(brep,cap))[0]
    if not brep.Faces[led].IsPlanar(tol):
        raise ValueError(u'Mặt hắt LED cạnh dải nhỏ chưa phẳng như cấu trúc mẫu.')

    inner=list(neighbours(brep,led)-set([cap]))
    if len(inner)!=1:
        raise ValueError(u'Không nhận được mặt trong.')
    inner=inner[0]

    top=list(neighbours(brep,inner)-set([led]))
    if len(top)!=1:
        raise ValueError(u'Không nhận được mặt trên.')
    top=top[0]

    outer=list(neighbours(brep,top)-set([inner]))
    if len(outer)!=1 or not naked_closed(brep,outer[0]):
        raise ValueError(u'Không nhận được mặt ngoài và vòng biên đáy.')

    roles=dict(DAI=cap,LED=led,TRONG=inner,TREN=top,NGOAI=outer[0])
    if len(set(roles.values()))!=5:
        raise ValueError(u'Thứ tự mặt của khối không đúng cấu trúc mẫu.')
    return roles


def rebuild_parameters(config):
    count=int(config['RebuildDiem'])
    degree=int(config['RebuildBac'])
    if not 1<=degree<=11:
        raise ValueError(u'Bậc rebuild phải từ 1 đến 11.')
    if not max(4,degree+1)<=count<=2000:
        raise ValueError(u'Số điểm rebuild phải từ max(4, bậc+1) đến 2000.')
    return count,degree


def curve_deviation(first,second):
    maximum=0.0
    for a,b in ((first,second),(second,first)):
        for i in range(128):
            point=a.PointAtNormalizedLength(i/128.0)
            ok,t=b.ClosestPoint(point)
            if not ok:
                raise ValueError(u'Không đo được sai lệch biên rebuild.')
            maximum=max(maximum,point.DistanceTo(b.PointAt(t)))
    return maximum


def align_loft_curves(first,second):
    def score(reverse):
        total=0.0
        for i in range(32):
            t=i/32.0
            total+=first.PointAtNormalizedLength(t).DistanceTo(
                second.PointAtNormalizedLength(1-t if reverse else t))**2
        return total
    if score(True)<score(False):
        second.Reverse()


def rebuild_module(brep,config,tol):
    if not config['RebuildTruoc']:
        return brep,0.0
    count,degree=rebuild_parameters(config)
    roles=classify(brep,tol)
    faces={}
    edge_ids=set()

    for role,index in roles.items():
        closed=sorted(set(
            int(i) for i in brep.Faces[index].AdjacentEdges()
            if brep.Edges[i].IsClosed))
        if len(closed)!=2:
            raise ValueError(u'Mặt '+role+u' cần đúng hai vòng biên kín để dựng lại SRF.')
        faces[role]=closed
        edge_ids.update(closed)

    rebuilt={}
    maximum=0.0
    for index in sorted(edge_ids):
        source=brep.Edges[index].DuplicateCurve()
        curve=source.Rebuild(count,degree,True)
        if curve is None or not curve.IsValid or not curve.IsClosed:
            raise ValueError(u'Rebuild không tạo được vòng kín hợp lệ ở cạnh %s.'%index)
        planar,plane=source.TryGetPlane(tol)
        if planar and not curve.IsInPlane(plane,tol):
            raise ValueError(u'Biên phẳng bị lệch mặt phẳng sau rebuild.')
        maximum=max(maximum,curve_deviation(source,curve))
        rebuilt[index]=curve

    surfaces=[]
    for role in ROLES:
        first,second=[rebuilt[i].DuplicateCurve() for i in faces[role]]
        source_face=brep.Faces[roles[role]]
        if source_face.IsPlanar(tol):
            made=G.Brep.CreatePlanarBreps([first,second],tol)
        else:
            align_loft_curves(first,second)
            made=G.Brep.CreateFromLoft(
                [first,second],G.Point3d.Unset,G.Point3d.Unset,
                G.LoftType.Straight,False)
        if not made or len(made)!=1 or not made[0].IsValid or made[0].Faces.Count!=1:
            raise ValueError(u'Không dựng được một mặt SRF hợp lệ cho '+role+u' sau rebuild.')
        surfaces.append(made[0])

    joined=G.Brep.JoinBreps(surfaces,tol)
    if not joined or len(joined)!=1 or not joined[0].IsValid or joined[0].Faces.Count!=5:
        raise ValueError(u'Các SRF sau rebuild không ghép thành khối 5 mặt; có thể tắt Rebuild để dùng hình học gốc.')
    result=joined[0]
    classify(result,tol)
    if sum(1 for e in result.Edges if e.Valence==G.EdgeAdjacency.Naked)!=2:
        raise ValueError(u'Khối sau rebuild có cạnh hở thừa; kiểm tra lại thông số rebuild.')
    return result,maximum


def normalize_rhino_module(brep,config,tol):
    """Gom cac dai bi chia nho thanh module 5 mat."""
    if brep.Faces.Count==5:
        return brep
    if not brep.IsValid:
        raise ValueError(u'Khối đầu vào không hợp lệ.')
    if not config['RebuildTruoc']:
        raise ValueError(u'Khối nhiều mặt cần bật Rebuild trước khi trải.')

    count,degree=rebuild_parameters(config)
    end_faces=set()
    for edge in brep.Edges:
        if edge.Valence==G.EdgeAdjacency.Naked:
            end_faces.update(int(i) for i in edge.AdjacentFaces())
        elif edge.Valence==G.EdgeAdjacency.NonManifold:
            raise ValueError(u'Khối có cạnh non-manifold.')

    groups=[]
    pending=set(end_faces)
    while pending:
        seed=pending.pop()
        group=set([seed])
        stack=[seed]
        while stack:
            for j in neighbours(brep,stack.pop()) & pending:
                pending.remove(j)
                group.add(j)
                stack.append(j)
        groups.append(group)

    if len(groups)!=2:
        raise ValueError(u'Không nhận được hai dải đầu hở.')

    groups.extend(set([f.FaceIndex]) for f in brep.Faces
                  if f.FaceIndex not in end_faces)
    if len(groups)!=5:
        raise ValueError(u'Chưa gom được khối thành 5 dải chức năng.')

    owner={}
    for i,group in enumerate(groups):
        for j in group:
            owner[j]=i

    boundaries={}
    for edge in brep.Edges:
        adjacent=set(owner[int(j)] for j in edge.AdjacentFaces())
        if edge.Valence==G.EdgeAdjacency.Naked:
            key=(min(adjacent),-1)
        elif len(adjacent)==2:
            key=tuple(sorted(adjacent))
        else:
            continue
        boundaries.setdefault(key,[]).append(edge.DuplicateCurve())

    rings={}
    originals={}
    for key,segments in boundaries.items():
        joined=G.Curve.JoinCurves(segments,tol)
        if not joined or len(joined)!=1 or not joined[0].IsClosed:
            raise ValueError(u'Biên giữa các dải không tạo được một vòng kín.')
        source=joined[0]
        curve=source.Rebuild(count,degree,True)
        if curve is None or not curve.IsValid or not curve.IsClosed:
            raise ValueError(u'Không rebuild được vòng biên.')
        ok,plane=source.TryGetPlane(tol)
        if ok and not curve.IsInPlane(plane,tol):
            raise ValueError(u'Rebuild làm lệch mặt phẳng biên.')
        rings[key]=curve
        originals[key]=source

    # Giu nguyen mat cong da lien va hai bien chung.
    retained={}
    for i,group in enumerate(groups):
        if len(group)==1:
            index=next(iter(group))
            if not brep.Faces[index].IsPlanar(tol):
                retained[i]=brep.Faces[index].DuplicateFace(False)
                for key in rings:
                    if i in key:
                        rings[key]=originals[key].DuplicateCurve()

    # Giu tuong ung hai bien cua dai extrude.
    for i in range(len(groups)):
        keys=[key for key in sorted(rings) if i in key]
        if len(keys)!=2:
            continue
        a,b=keys
        delta=(originals[b].GetBoundingBox(True).Center -
               originals[a].GetBoundingBox(True).Center)
        shifted=originals[a].DuplicateCurve()
        xf=G.Transform.Translation(delta)
        shifted.Transform(xf)
        if curve_deviation(shifted,originals[b])<=tol:
            rings[b]=rings[a].DuplicateCurve()
            rings[b].Transform(xf)

    surfaces=[]
    for i,group in enumerate(groups):
        if i in retained:
            surfaces.append(retained[i])
            continue

        curves=[c.DuplicateCurve()
                for key,c in sorted(rings.items()) if i in key]
        if len(curves)!=2:
            raise ValueError(u'Mỗi dải phải có đúng hai vòng biên.')

        first,second=curves
        ok,plane=first.TryGetPlane(tol)
        if ok and second.IsInPlane(plane,tol):
            made=G.Brep.CreatePlanarBreps(curves,tol)
        else:
            ok,t=second.ClosestPoint(first.PointAtStart)
            if not ok or (
                    second.PointAtStart.DistanceTo(second.PointAt(t))>tol
                    and not second.ChangeClosedCurveSeam(t)):
                raise ValueError(u'Không căn được seam của hai vòng biên.')
            align_loft_curves(first,second)
            made=G.Brep.CreateFromLoft(
                [first,second],G.Point3d.Unset,G.Point3d.Unset,
                G.LoftType.Straight,False)

        if not made or len(made)!=1 or not made[0].IsValid:
            raise ValueError(u'Không dựng lại được dải từ vòng biên.')
        surfaces.append(made[0])

    joined=G.Brep.JoinBreps(surfaces,tol)
    if not joined or len(joined)!=1 or not joined[0].IsValid:
        raise ValueError(u'Không ghép được các dải sau chuẩn hóa.')

    maximum=max(curve_deviation(originals[k],rings[k]) for k in rings)
    result=joined[0]
    classify(result,tol)
    print(u'Chuẩn hóa %s mặt thành 5 mặt; sai lệch biên lấy mẫu: %.4f.'
          % (brep.Faces.Count,maximum))
    return result


def loose_offset(curve,distance,inward,tol):
    if distance<=tol:
        raise ValueError(u'Khoảng offset phải lớn hơn tolerance bản vẽ.')
    planar,plane=curve.TryGetPlane(tol)
    if not planar or not curve.IsClosed:
        raise ValueError(u'Offset cần vòng biên kín phẳng.')

    import ghpythonlib.components as ghc
    original=area(curve)
    for sign in (-1,1):
        value=ghc.OffsetCurveLoose(curve,sign*distance,plane)
        values=value if isinstance(value,(list,tuple)) else [value]
        if len(values)==1 and isinstance(values[0],G.Curve):
            result=values[0]
            if result.IsValid and result.IsClosed and ((area(result)<original)==inward):
                return result.DuplicateCurve()
    raise ValueError(u'Offset Loose lỗi hoặc biên quá hẹp; giảm thông số offset.')


def check_curve(face,curve,tol):
    for segment in curve.DuplicateSegments() or [curve]:
        for i in range(25):
            p=segment.PointAtNormalizedLength(i/24.0)
            ok,u,v=face.ClosestPoint(p)
            if (not ok or p.DistanceTo(face.PointAt(u,v))>3*tol
                    or face.IsPointOnFace(u,v)!=G.PointFaceRelation.Interior):
                raise ValueError(u'Lỗ hoặc line nằm ngoài dải đáy/đè vào biên; chỉnh lại khoảng cách.')
    for loop in face.Loops:
        if G.Intersect.Intersection.CurveCurve(curve,loop.To3dCurve(),tol,tol).Count:
            raise ValueError(u'Lỗ hoặc line giao với biên dải đáy.')


def bottom_edge_loop(brep,index,neighbour,tol):
    segments=[]
    for i in set(int(j) for j in brep.Faces[index].AdjacentEdges()):
        edge=brep.Edges[i]
        if neighbour is None:
            match=edge.Valence==G.EdgeAdjacency.Naked
        else:
            match=set(int(j) for j in edge.AdjacentFaces())==set([index,neighbour])
        if match:
            segments.append(edge.DuplicateCurve())
    joined=G.Curve.JoinCurves(segments,tol) if segments else []
    if not joined or len(joined)!=1 or not joined[0].IsValid or not joined[0].IsClosed:
        raise ValueError(u'Không nối được vòng biên kín để dựng đáy/đánh dấu dải 18 mm.')
    return joined[0]


def bottom_borders(brep,roles,tol):
    outer=bottom_edge_loop(brep,roles['NGOAI'],None,tol)
    inner=bottom_edge_loop(brep,roles['TRONG'],roles['LED'],tol)
    ok,plane=outer.TryGetPlane(tol)
    if not ok:
        raise ValueError(u'Mép dưới thành ngoài chưa xác định được mặt phẳng đáy.')
    projection=G.Transform.PlanarProjection(plane)
    for curve in (outer,inner):
        if not curve.Transform(projection) or not curve.IsValid or not curve.IsClosed:
            raise ValueError(u'Không chiếu được hai mép thành xuống mặt phẳng đáy.')
    if G.Curve.PlanarClosedCurveRelationship(outer,inner,plane,tol)!=G.RegionContainment.BInsideA:
        raise ValueError(u'Biên trong chiếu xuống phải nằm trọn trong biên ngoài đáy.')
    return outer,inner,plane


def bottom_mark_lines(face,curve,tol,allow_empty=False):
    parameters=[]
    for loop in face.Loops:
        for event in G.Intersect.Intersection.CurveCurve(curve,loop.To3dCurve(),tol,tol) or []:
            parameters.append(event.ParameterA)
            if event.IsOverlap:
                parameters.append(event.OverlapA.T1)
    epsilon=max(abs(curve.Domain.Length)*1e-12,1e-12)
    parameters=sorted(set(t for t in parameters if curve.Domain.Min+epsilon<t<curve.Domain.Max-epsilon))
    parts=curve.Split(parameters) if parameters else [curve.DuplicateCurve()]
    lines=[]
    for part in parts or []:
        if part.GetLength()<=tol:
            continue
        p=part.PointAtNormalizedLength(.5)
        ok,u,v=face.ClosestPoint(p)
        if (ok and p.DistanceTo(face.PointAt(u,v))<=tol*3
                and face.IsPointOnFace(u,v)!=G.PointFaceRelation.Exterior):
            lines.append(part)
    if not lines and not allow_empty:
        raise ValueError(u'Biên dải 18 mm chiếu xuống không nằm trên phần vật liệu đáy.')
    return lines


def make_bottom(brep,roles,config,tol):
    outer,inner,plane=bottom_borders(brep,roles,tol)
    circle_track=loose_offset(inner,config['KhoetCachBien'],False,tol)
    circle_plane=G.Plane(plane)
    circle_plane.Origin=circle_track.PointAtStart
    relief=G.Circle(circle_plane,config['BanKinhKhoet']).ToNurbsCurve()

    surfaces=G.Brep.CreatePlanarBreps([outer,inner,relief],tol)
    if (not surfaces or len(surfaces)!=1
            or surfaces[0].Faces.Count!=1
            or surfaces[0].Faces[0].Loops.Count!=3):
        raise ValueError(u'Lỗ khoét đáy không nằm trọn trong dải; kiểm tra biên chiếu, khoảng cách và bán kính lỗ.')

    bottom=surfaces[0]
    lines=[]
    holes=[]
    if config['TaoLine']:
        line=bottom_edge_loop(brep,roles['DAI'],None,tol)
        line.Transform(G.Transform.PlanarProjection(plane))
        lines.extend(bottom_mark_lines(bottom.Faces[0],line,tol))

    if config['TaoLo']:
        track=loose_offset(inner,config['LoCachBien'],False,tol)
        n=int(config['ChiaLo'])
        if n<2 or n>500:
            raise ValueError(u'ChiaLo cần từ 2 đến 500.')
        for i in range(1 if config['BoLoDau'] else 0,n):
            p=track.PointAtNormalizedLength(float(i)/n)
            pplane=G.Plane(plane)
            pplane.Origin=p
            hole=G.Circle(pplane,config['DuongKinhLo']/2.0).ToNurbsCurve()
            check_curve(bottom.Faces[0],hole,tol)
            holes.append(hole)
    return bottom,lines,holes


def split_half(face,cut_plane,tol):
    one=face.DuplicateFace(False)
    size=max(one.GetBoundingBox(True).Diagonal.Length*4.0,1.0)
    cutter=G.PlaneSurface(
        cut_plane,G.Interval(-size,size),G.Interval(-size,size)).ToBrep()
    fragments=one.Split(cutter,tol)
    if not fragments or len(fragments)<2:
        raise ValueError(u'Đường chia chưa cắt qua hai phía của mặt; không tìm được hai nửa theo trục dài.')

    sides=[[],[]]
    for fragment in fragments:
        distances=[cut_plane.DistanceTo(v.Location) for v in fragment.Vertices]
        if distances and min(distances)<-tol*3 and max(distances)>tol*3:
            raise ValueError(u'Mặt còn đi qua hai phía sau khi cắt; kiểm tra đường chia.')
        centre=G.AreaMassProperties.Compute(fragment).Centroid
        sides[0 if cut_plane.DistanceTo(centre)<0 else 1].append(fragment)

    halves=[]
    for fragments in sides:
        if not fragments:
            raise ValueError(u'Đường chia không tạo đủ hai nửa.')
        joined=G.Brep.JoinBreps(fragments,tol)
        if not joined or len(joined)!=1:
            raise ValueError(u'Mỗi phía đường chia phải là một chi tiết liền; biên khối có vùng lõm hoặc tự giao.')
        halves.append(joined[0])

    if abs(sum(area(h) for h in halves)-area(one))>max(tol*10,area(one)*.0001):
        raise ValueError(u'Diện tích sau chia mặt không khớp.')
    return halves


def resize_led_strip(brep,roles,width,tol):
    led=brep.Faces[roles['LED']]
    shared=[brep.Edges[i] for i in set(int(x) for x in led.AdjacentEdges())
            if roles['DAI'] in brep.Edges[i].AdjacentFaces()
            and brep.Edges[i].IsClosed]
    if len(shared)!=1:
        raise ValueError(u'Không nhận được biên neo của dải nhỏ.')

    outer=shared[0].DuplicateCurve()
    planar,plane=outer.TryGetPlane(tol)
    if not planar or width<=tol:
        raise ValueError(u'Rộng dải nhỏ phải > 0 và biên neo phải phẳng.')

    original=area(outer)
    inner=None
    for sign in (-1,1):
        candidates=outer.Offset(plane,sign*width,tol,G.CurveOffsetCornerStyle.Sharp)
        if (candidates and len(candidates)==1
                and candidates[0].IsClosed
                and area(candidates[0])<original):
            inner=candidates[0]
            break
    if inner is None:
        raise ValueError(u'Không tạo được dải nhỏ theo độ rộng đã chọn; giảm độ rộng.')

    ok,t=inner.ClosestPoint(outer.PointAtStart)
    if not ok or not inner.ChangeClosedCurveSeam(t):
        raise ValueError(u'Không đặt được đầu nối của dải nhỏ.')

    surfaces=G.Brep.CreatePlanarBreps([outer,inner],tol)
    if (not surfaces or len(surfaces)!=1
            or surfaces[0].Faces.Count!=1
            or surfaces[0].Faces[0].Loops.Count!=2):
        raise ValueError(u'Dải nhỏ mới tự giao hoặc không tạo được vòng kín.')
    return surfaces[0]


def transform_piece(piece,xf):
    piece['brep'].Transform(xf)
    for c in (piece['lines']+piece['holes']
              +piece.get('dividers',[])+piece.get('cut_edges',[])):
        c.Transform(xf)
    for key,p in list(piece.get('anchors',{}).items()):
        p=G.Point3d(p)
        p.Transform(xf)
        piece['anchors'][key]=p


def unroll_piece(brep,role,half,lines,holes,tol,anchors=None,dividers=None):
    unroller=G.Unroller(brep)
    unroller.AbsoluteTolerance=tol
    unroller.RelativeTolerance=.0001
    unroller.ExplodeOutput=False
    anchors=anchors or {}
    dividers=dividers or []
    for c in lines+holes+dividers:
        unroller.AddFollowingGeometry(c)
    for key,point in anchors.items():
        unroller.AddFollowingGeometry(G.TextDot(key,point))

    result,curves,points,dots=unroller.PerformUnroll()
    if (not result or len(result)!=1
            or len(curves)!=len(lines)+len(holes)+len(dividers)):
        raise ValueError(u'Trải mặt lỗi hoặc mất đường đi theo.')
    area_error=abs(area(result[0])-area(brep))/area(brep)
    if area_error>.01:
        print(u'CẢNH BÁO: %s.%s trải gần đúng, sai lệch diện tích %.3f%%; vẫn xuất chi tiết.'
              %(role,half,area_error*100.0))

    out_lines=[]
    out_holes=[]
    out_dividers=[]
    radius=None
    if holes:
        ok,circle=holes[0].TryGetCircle(tol)
        if not ok:
            raise ValueError(u'Lỗ vít đầu vào không phải đường tròn.')
        radius=circle.Radius

    for curve in curves:
        ok,circle=curve.TryGetCircle(tol)
        if radius is not None and ok and abs(circle.Radius-radius)<=tol:
            out_holes.append(curve)
        elif dividers and not curve.IsClosed:
            out_dividers.append(curve)
        else:
            out_lines.append(curve)

    if (len(out_lines)!=len(lines) or len(out_holes)!=len(holes)
            or len(out_dividers)!=len(dividers)):
        raise ValueError(u'Không phân biệt được line và lỗ sau khi trải.')

    mapped=dict((d.Text,G.Point3d(d.Point)) for d in dots if d.Text in anchors)
    if set(mapped)!=set(anchors):
        raise ValueError(
            u'Mất điểm xác định chiều khi trải %s.%s (%s / %s).'
            %(role,half,','.join(mapped),','.join(anchors)))

    piece=dict(brep=result[0],role=role,half=half,
               lines=out_lines,holes=out_holes,dividers=out_dividers,
               anchors=mapped,source_area=area(brep),
               unroll_area_error=area_error,approximate=area_error>.01)

    edges=[e for e in result[0].Edges if not e.IsClosed]
    if edges:
        edge=max(edges,key=lambda e:e.GetLength())
        direction=edge.PointAtEnd-edge.PointAtStart
        if direction.Length>tol:
            angle=-math.atan2(direction.Y,direction.X)
            transform_piece(piece,G.Transform.Rotation(
                angle,G.Vector3d.ZAxis,G.Point3d.Origin))

    box=piece['brep'].GetBoundingBox(True)
    if box.Max.Z-box.Min.Z>tol*10:
        raise ValueError(u'Kết quả trải chưa phẳng.')
    transform_piece(piece,G.Transform.Translation(0,0,-box.Center.Z))
    return piece


def shared_loop(brep,first,second):
    matches=[brep.Edges[i]
             for i in set(int(x) for x in brep.Faces[first].AdjacentEdges())
             if second in brep.Edges[i].AdjacentFaces()
             and brep.Edges[i].IsClosed]
    if len(matches)!=1:
        raise ValueError(u'Không nhận được vòng nối giữa hai mặt.')
    return matches[0].DuplicateCurve()


def polygon_area_2d(points):
    if len(points)<3:
        return 0.0
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in
                   zip(points,points[1:]+points[:1])))*.5


def balanced_axis_2d(points,direction):
    dx,dy=direction
    nx,ny=dy,-dx
    coords=[(x*nx+y*ny,x*dx+y*dy) for x,y in points]
    lo=min(x for x,y in coords)
    hi=max(x for x,y in coords)
    target=polygon_area_2d(coords)*.5

    for unused in range(48):
        mid=(lo+hi)*.5
        clipped=[]
        for a,b in zip(coords,coords[1:]+coords[:1]):
            inside_a=a[0]<=mid
            inside_b=b[0]<=mid
            if inside_a:
                clipped.append(a)
            if inside_a!=inside_b:
                t=(mid-a[0])/(b[0]-a[0])
                clipped.append((mid,a[1]+t*(b[1]-a[1])))
        if polygon_area_2d(clipped)<target:
            lo=mid
        else:
            hi=mid

    offset=(lo+hi)*.5
    along=(min(y for x,y in coords)+max(y for x,y in coords))*.5
    return (nx*offset+dx*along,ny*offset+dy*along)


def long_axis_2d(points):
    unique=sorted(set(points))
    if len(unique)<3:
        raise ValueError(u'Không đủ điểm để tìm trục dài.')

    def cross(o,a,b):
        return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])

    lower=[]
    upper=[]
    for point in unique:
        while len(lower)>=2 and cross(lower[-2],lower[-1],point)<=0:
            lower.pop()
        lower.append(point)
    for point in reversed(unique):
        while len(upper)>=2 and cross(upper[-2],upper[-1],point)<=0:
            upper.pop()
        upper.append(point)

    hull=lower[:-1]+upper[:-1]
    best=None
    for a,b in zip(hull,hull[1:]+hull[:1]):
        ux,uy=b[0]-a[0],b[1]-a[1]
        length=math.hypot(ux,uy)
        if length==0:
            continue
        ux/=length
        uy/=length
        xs=[x*ux+y*uy for x,y in hull]
        ys=[-x*uy+y*ux for x,y in hull]
        width=max(xs)-min(xs)
        height=max(ys)-min(ys)
        score=width*height
        direction=(ux,uy) if width>=height else (-uy,ux)
        if best is None or score<best[0]:
            best=(score,direction)

    if best is None or best[0]<=0:
        raise ValueError(u'Biên khối bị suy biến.')
    dx,dy=best[1]
    if dy<0 or (abs(dy)<1e-12 and dx<0):
        dx,dy=-dx,-dy
    return dx,dy


def automatic_cut(brep,roles,config,tol):
    outer=naked_closed(brep,roles['NGOAI'])[0]
    ok,base=outer.TryGetPlane(tol)
    if not ok:
        raise ValueError(u'Biên đáy chưa phẳng.')

    normal=G.Vector3d(base.Normal)
    components=[normal.X,normal.Y,normal.Z]
    if components[max(range(3),key=lambda i:abs(components[i]))]<0:
        normal=-normal
    base=G.Plane(outer.PointAtStart,normal)

    samples=[]
    for i in range(512):
        v=outer.PointAtNormalizedLength(float(i)/512)-base.Origin
        samples.append((G.Vector3d.Multiply(v,base.XAxis),
                        G.Vector3d.Multiply(v,base.YAxis)))
    dx,dy=long_axis_2d(samples)

    sources=dict((role,brep.Faces[roles[role]])
                 for role in ('TREN','TRONG','NGOAI'))
    sources['LED']=resize_led_strip(
        brep,roles,config['DayRong'],tol).Faces[0].DuplicateFace(False)
    last_error=None

    for degrees in (0,2,-2,5,-5,10,-10):
        angle=math.radians(degrees)
        c=math.cos(angle)
        sn=math.sin(angle)
        direction_2d=(dx*c-dy*sn,dx*sn+dy*c)
        x,y=balanced_axis_2d(samples,direction_2d)
        origin=base.PointAt(x,y)
        direction=base.XAxis*direction_2d[0]+base.YAxis*direction_2d[1]
        cut_plane=G.Plane(origin,direction,normal)
        frame=G.Plane(origin,cut_plane.Normal,direction)
        try:
            halves={}
            for role in ('TREN','LED','TRONG','NGOAI'):
                face=sources[role].Faces[0] if role=='LED' else sources[role]
                halves[role]=split_half(face,cut_plane,tol)
            return cut_plane,frame,halves
        except ValueError as error:
            last_error=error

    raise ValueError(
        u'Không tìm được đường cắt dọc tạo hai phần liền trên cả bốn mặt: '
        +unicode(last_error))


def frame_point(frame,p):
    v=p-frame.Origin
    return G.Point3d(G.Vector3d.Multiply(v,frame.XAxis),
                     G.Vector3d.Multiply(v,frame.YAxis),0)


def guide_arc(half,guide,tol):
    matches=[]
    for e in half.Edges:
        if e.IsClosed:
            continue
        good=True
        for t in (.15,.5,.85):
            p=e.PointAtNormalizedLength(t)
            ok,u=guide.ClosestPoint(p)
            if not ok or p.DistanceTo(guide.PointAt(u))>tol*8:
                good=False
                break
        if good:
            matches.append(e)
    if not matches:
        raise ValueError(u'Mất cạnh tham chiếu của nửa khối.')
    return max(matches,key=lambda e:e.GetLength())


def half_anchors(half,guide,tol):
    arc=guide_arc(half,guide,tol)
    a,b=arc.PointAtStart,arc.PointAtEnd
    if b.DistanceTo(guide.PointAtStart)<a.DistanceTo(guide.PointAtStart):
        a,b=b,a
    return dict((key,interior_anchor(half,p,tol))
                for key,p in dict(
                    a=a,b=b,c=arc.PointAtNormalizedLength(.5)).items())


def interior_anchor(brep,p,tol):
    face=brep.Faces[0]
    centre=G.AreaMassProperties.Compute(brep).Centroid
    for fraction in (.001,.005,.02,.05,.1,.2,.5):
        q=brep.ClosestPoint(p+(centre-p)*fraction)
        if on_face(face,q,tol):
            return q

    meshes=G.Mesh.CreateFromBrep(brep,G.MeshingParameters.FastRenderMesh)
    candidates=[]
    for mesh in meshes or []:
        for i in range(mesh.Faces.Count):
            q=brep.ClosestPoint(G.Point3d(mesh.Faces.GetFaceCenter(i)))
            if on_face(face,q,tol):
                candidates.append(q)
    if candidates:
        return min(candidates,key=lambda q:q.DistanceTo(p))
    raise ValueError(u'Không tìm được điểm giữ chiều trong vật liệu.')


def align_source_frame(piece,source,frame,tol):
    target=dict((key,frame_point(frame,p))
                for key,p in source.items() if key in ('a','b','c'))
    tx=target['b']-target['a']
    a=piece['anchors']['a']
    v=piece['anchors']['b']-a
    angle=math.atan2(tx.Y,tx.X)-math.atan2(v.Y,v.X)
    transform_piece(piece,G.Transform.Rotation(angle,G.Vector3d.ZAxis,a))
    transform_piece(piece,G.Transform.Translation(
        target['a']-piece['anchors']['a']))


def on_face(face,p,tol):
    ok,u,v=face.ClosestPoint(p)
    return (ok and p.DistanceTo(face.PointAt(u,v))<=tol*3
            and face.IsPointOnFace(u,v)==G.PointFaceRelation.Interior)


def bottom_annotations(brep,roles,bottom,cut_plane,config,tol):
    outer=naked_closed(brep,roles['NGOAI'])[0].DuplicateCurve()
    points=dict((key,interior_anchor(bottom,p,tol)) for key,p in
                dict(a=outer.PointAtStart,
                     b=outer.PointAtNormalizedLength(.5),
                     c=outer.PointAtNormalizedLength(.25)).items())
    dividers=[]
    if config['DanhDauNua']:
        centre=cut_plane.Origin
        direction=cut_plane.XAxis
        size=max(bottom.GetBoundingBox(True).Diagonal.Length*4.0,1.0)
        line=G.LineCurve(centre-direction*size,centre+direction*size)
        parameters=[line.Domain.Min,line.Domain.Max]
        for loop in bottom.Faces[0].Loops:
            hits=G.Intersect.Intersection.CurveCurve(
                line,loop.To3dCurve(),tol,tol)
            for hit in hits:
                if hit.IsPoint:
                    parameters.append(hit.ParameterA)
                elif hit.IsOverlap:
                    parameters.extend((hit.OverlapA.Min,hit.OverlapA.Max))

        parameters=sorted(set(parameters))
        intervals=[]
        for a,b in zip(parameters,parameters[1:]):
            if line.PointAt(a).DistanceTo(line.PointAt(b))<=tol:
                continue
            if on_face(bottom.Faces[0],line.PointAt((a+b)*.5),tol):
                if (intervals and line.PointAt(a).DistanceTo(
                        line.PointAt(intervals[-1][1]))<=tol):
                    intervals[-1]=(intervals[-1][0],b)
                else:
                    intervals.append((a,b))

        selected=[intervals[0],intervals[-1]] if len(intervals)>=2 else intervals
        dividers=[G.LineCurve(line.PointAt(a),line.PointAt(b))
                  for a,b in selected]
        if len(dividers)!=2:
            print(u'Lưu ý: đáy chỉ có %s vị trí đặt vạch hợp lệ trên đường chia; vẫn tiếp tục bóc.'
                  %len(dividers))
    return points,dividers


def split_label_candidates(samples,cut_plane,focus,tol):
    result={1:[],2:[]}
    for point in samples:
        distance=cut_plane.DistanceTo(point)
        if abs(distance)<=tol:
            continue
        result[1 if distance<0 else 2].append(point)
    for half in (1,2):
        result[half].sort(key=lambda p:p.DistanceTo(focus))
    return result


def bottom_half_anchors(bottom,cut_plane,dividers,tol):
    samples=[]
    for mesh in G.Mesh.CreateFromBrep(
            bottom,G.MeshingParameters.FastRenderMesh) or []:
        for i in range(mesh.Faces.Count):
            point=bottom.ClosestPoint(G.Point3d(mesh.Faces.GetFaceCenter(i)))
            if any(on_face(f,point,tol) for f in bottom.Faces):
                samples.append(point)

    loops=sorted([loop.To3dCurve() for loop in bottom.Faces[0].Loops],
                 key=area,reverse=True)
    if len(loops)>=2:
        outer,inner=loops[:2]
        for i in range(256):
            a=outer.PointAtNormalizedLength(i/256.0)
            ok,t=inner.ClosestPoint(a)
            if not ok:
                continue
            b=inner.PointAt(t)
            for fraction in (.5,.35,.65):
                point=a+(b-a)*fraction
                if any(on_face(f,point,tol) for f in bottom.Faces):
                    samples.append(point)

    for face in bottom.Faces:
        du,dv=face.Domain(0),face.Domain(1)
        for i in range(1,32):
            for j in range(1,32):
                u,v=du.ParameterAt(i/32.0),dv.ParameterAt(j/32.0)
                if face.IsPointOnFace(u,v)==G.PointFaceRelation.Interior:
                    samples.append(face.PointAt(u,v))

    focus=(min(dividers,key=lambda c:G.Vector3d.Multiply(
        c.PointAtNormalizedLength(.5)-cut_plane.Origin,
        cut_plane.XAxis)).PointAtNormalizedLength(.5)
        if dividers else bottom.GetBoundingBox(True).Center)

    halves=split_label_candidates(samples,cut_plane,focus,tol)
    points={}
    for half in (1,2):
        if not halves[half]:
            raise ValueError(u'Không tìm được vị trí mã .%s trên đáy.'%half)
        for i,point in enumerate(halves[half][:512]):
            points['h%s_%s'%(half,i)]=point
    return points


def bottom_label_region(piece,points):
    if not piece.get('dividers'):
        return None
    edge=piece['dividers'][0]
    a,b=edge.PointAtStart,edge.PointAtEnd
    v=b-a

    def cross(p):
        w=p-a
        return v.X*w.Y-v.Y*w.X

    point=max(points,key=lambda p:abs(cross(p)))
    return a,b,1 if cross(point)>0 else -1


def select_cut_chain(curves,cut_plane,tol):
    candidates=[]
    for curve in curves:
        if curve.GetLength()<=tol:
            continue
        if all(abs(cut_plane.DistanceTo(
                curve.PointAtNormalizedLength(i/16.0)))<=tol
               for i in range(17)):
            candidates.append(curve.DuplicateCurve())

    joined=G.Curve.JoinCurves(candidates,tol) if candidates else []
    chains=[c for c in joined or [] if not c.IsClosed and c.GetLength()>tol]
    if not chains:
        return None
    return max(chains,key=lambda c:G.Vector3d.Multiply(
        c.PointAtNormalizedLength(.5)-cut_plane.Origin,cut_plane.XAxis))


def cut_layout_guide(half,cut_plane,tol):
    epsilon=max(tol*20,half.GetBoundingBox(True).Diagonal.Length*1e-8)
    curves=half.DuplicateNakedEdgeCurves(True,True) or []
    guide=select_cut_chain(curves,cut_plane,epsilon)
    if guide is None:
        curves=[trim.To3dCurve() for face in half.Faces
                for loop in face.Loops for trim in loop.Trims]
        guide=select_cut_chain(curves,cut_plane,epsilon)
    if guide is None:
        raise ValueError(
            u'Không nhận được biên giao với mặt phẳng cắt để căn T/N (tol=%g).'
            %epsilon)
    return guide


def flatten_bottom(bottom,lines,holes,anchors,dividers,frame,tol):
    """Map the planar floor and every annotation with one rigid transform."""
    if not bottom.IsValid or any(not f.IsPlanar(tol) for f in bottom.Faces):
        raise ValueError(u'Mặt đáy phải phẳng và hợp lệ trước khi đặt lên XY.')
    piece=dict(brep=bottom.DuplicateBrep(),role='DAY',half=0,
               lines=[c.DuplicateCurve() for c in lines],
               holes=[c.DuplicateCurve() for c in holes],
               dividers=[c.DuplicateCurve() for c in dividers],
               anchors=dict((key,G.Point3d(p)) for key,p in anchors.items()),
               source_area=area(bottom),unroll_area_error=0.0,approximate=False)
    transform_piece(piece,G.Transform.PlaneToPlane(frame,G.Plane.WorldXY))
    box=piece['brep'].GetBoundingBox(True)
    if max(abs(box.Min.Z),abs(box.Max.Z))>tol*10:
        raise ValueError(u'Mặt phẳng đặt đáy chưa trùng với mặt đáy của khối.')
    transform_piece(piece,G.Transform.Translation(0,0,-box.Center.Z))
    if abs(area(piece['brep'])-piece['source_area'])>max(tol*tol,piece['source_area']*1e-8):
        raise ValueError(u'Diện tích đáy thay đổi khi đặt lên XY.')
    return piece


def build_set(brep,config,tol,cut_plane,frame,source_halves):
    roles=classify(brep,tol)
    pieces=[unroll_piece(
        brep.Faces[roles['DAI']].DuplicateFace(False),
        'DAI',0,[],[],tol)]

    for role in ('TREN','LED','TRONG','NGOAI'):
        halves=source_halves[role]
        guide=(shared_loop(brep,roles['LED'],roles['DAI']) if role=='LED' else
               shared_loop(brep,roles['TREN'],roles['NGOAI']) if role=='TREN' else None)

        for i,half in enumerate(halves):
            anchors=half_anchors(half,guide,tol) if guide is not None else {}
            cut=None
            if role in ('TRONG','NGOAI'):
                cut=cut_layout_guide(half,cut_plane,tol)
                anchors.update(
                    _cut_a=G.Point3d(cut.PointAtStart),
                    _cut_b=G.Point3d(cut.PointAtEnd),
                    _cut_m=G.Point3d(cut.PointAtNormalizedLength(.5)))

            piece=unroll_piece(half,role,i+1,[],[],tol,anchors)
            if cut is not None:
                piece['cut_edges']=[G.LineCurve(
                    piece['anchors']['_cut_a'],piece['anchors']['_cut_b'])]
            piece['source_half_x']=frame_point(
                frame,G.AreaMassProperties.Compute(half).Centroid).X

            if guide is not None:
                align_source_frame(piece,anchors,frame,tol)
            if role=='LED' and config['LatDay']:
                transform_piece(piece,G.Transform.Mirror(
                    G.Point3d.Origin,G.Vector3d.XAxis))
                piece['backside']=True
            pieces.append(piece)

    if config['TaoDay']:
        bottom,lines,holes=make_bottom(brep,roles,config,tol)
        anchors,dividers=bottom_annotations(
            brep,roles,bottom,cut_plane,config,tol)
        if config['DanhDauNua'] and config['TaoChu']:
            anchors.update(bottom_half_anchors(
                bottom,cut_plane,dividers,tol))
        parts=split_half(bottom.Faces[0],cut_plane,tol) if config['TachDoiDay'] else [bottom]
        floor_pieces=[]
        for i,part in enumerate(parts):
            if config['TachDoiDay']:
                part_lines=[c for line in lines for c in bottom_mark_lines(part.Faces[0],line,tol,True)]
                part_holes=[c for hole in holes for c in bottom_mark_lines(part.Faces[0],hole,tol,True)]
                part_dividers=[c for divider in dividers for c in bottom_mark_lines(part.Faces[0],divider,tol,True)]
                part_anchors=dict((k,p) for k,p in anchors.items() if k in ('a','b','c')
                                  or any(on_face(f,p,tol) for f in part.Faces))
            else:
                part_lines,part_holes,part_dividers,part_anchors=lines,holes,dividers,anchors
            piece=flatten_bottom(part,part_lines,part_holes,part_anchors,part_dividers,frame,tol)
            piece['half']=i+1 if config['TachDoiDay'] else 0
            align_source_frame(piece,part_anchors,frame,tol)
            if config['LatDay']:
                transform_piece(piece,G.Transform.Mirror(
                    G.Point3d.Origin,G.Vector3d.XAxis))
            piece['backside']=bool(config['LatDay'])
            floor_pieces.append(piece)
        pieces[0:0]=floor_pieces

    return dict(pieces=pieces,roles=roles)


def orient_cut_horizontal(piece,above,tol):
    edge=piece['cut_edges'][0]
    vector=edge.PointAtEnd-edge.PointAtStart
    if vector.Length<=tol:
        raise ValueError(u'Cạnh cắt T/N quá ngắn.')
    angle=-math.atan2(vector.Y,vector.X)
    transform_piece(piece,G.Transform.Rotation(
        angle,G.Vector3d.ZAxis,G.Point3d.Origin))
    edge=piece['cut_edges'][0]
    middle=edge.PointAtNormalizedLength(.5)
    centre=G.AreaMassProperties.Compute(piece['brep']).Centroid
    if (centre.Y>middle.Y)!=above:
        transform_piece(piece,G.Transform.Rotation(
            math.pi,G.Vector3d.ZAxis,G.Point3d.Origin))


def layout_set(result,config):
    gap=config['KheChiTiet']
    x=0

    def bounds(pieces):
        box=G.BoundingBox.Empty
        for p in pieces:
            box.Union(p['brep'].GetBoundingBox(True))
        return box

    for role in ('DAI','DAY','LED','TREN'):
        group=[p for p in result['pieces'] if p['role']==role]
        if not group:
            continue

        if role=='DAY' and len(group)==2:
            for p in group:
                centre=G.AreaMassProperties.Compute(p['brep']).Centroid
                transform_piece(p,G.Transform.Translation(gap/2.0 if centre.X>0 else -gap/2.0,0,0))

        if role=='DAI':
            for p in group:
                transform_piece(p,G.Transform.Rotation(
                    math.pi/2,G.Vector3d.ZAxis,G.Point3d.Origin))

        if role in ('LED','TREN') and len(group)==2:
            a,b=group
            vector=a['anchors']['b']-a['anchors']['a']
            normal=G.Vector3d(vector.Y,-vector.X,0)
            normal.Unitize()
            ca=G.AreaMassProperties.Compute(a['brep']).Centroid
            cb=G.AreaMassProperties.Compute(b['brep']).Centroid
            if G.Vector3d.Multiply(ca-cb,normal)<0:
                normal=-normal

            transform_piece(a,G.Transform.Translation(normal*gap/2.0))
            transform_piece(b,G.Transform.Translation(-normal*gap/2.0))
            for trial in range(40):
                loops_a=G.Curve.JoinCurves(
                    a['brep'].DuplicateNakedEdgeCurves(True,True),
                    sc.doc.ModelAbsoluteTolerance)
                loops_b=G.Curve.JoinCurves(
                    b['brep'].DuplicateNakedEdgeCurves(True,True),
                    sc.doc.ModelAbsoluteTolerance)
                relationship=G.Curve.PlanarClosedCurveRelationship(
                    max(loops_a,key=area),max(loops_b,key=area),
                    G.Plane.WorldXY,sc.doc.ModelAbsoluteTolerance)
                if relationship==G.RegionContainment.Disjoint:
                    break
                transform_piece(a,G.Transform.Translation(normal*gap/2.0))
                transform_piece(b,G.Transform.Translation(-normal*gap/2.0))
            else:
                raise ValueError(u'Hai nửa dải chồng nhau khi xếp.')

        box=bounds(group)
        move=G.Transform.Translation(x-box.Min.X,-box.Min.Y,0)
        for p in group:
            transform_piece(p,move)
        x+=box.Max.X-box.Min.X+gap

    x+=config['KheNhomTon']-gap
    tol=sc.doc.ModelAbsoluteTolerance
    for role in ('TRONG','NGOAI'):
        group=[p for p in result['pieces'] if p['role']==role]
        for p in group:
            orient_cut_horizontal(p,p['half']==2,tol)
            edge=p['cut_edges'][0]
            left=min(edge.PointAtStart.X,edge.PointAtEnd.X)
            box=p['brep'].GetBoundingBox(True)
            dy=-box.Max.Y if p['half']==1 else gap-box.Min.Y
            transform_piece(p,G.Transform.Translation(-left,dy,0))

        box=bounds(group)
        for p in group:
            transform_piece(p,G.Transform.Translation(
                x-box.Min.X,-box.Min.Y,0))
        x+=box.Max.X-box.Min.X+gap

    box=G.BoundingBox.Empty
    for p in result['pieces']:
        box.Union(p['brep'].GetBoundingBox(True))
    result['box']=box
    return result


def move_set(result,point):
    b=result['box']
    xf=G.Transform.Translation(point.X-b.Min.X,point.Y-b.Max.Y,-b.Min.Z)
    for p in result['pieces']:
        transform_piece(p,xf)
    result['box'].Transform(xf)


def text_geometry(label,height,point,angle=0.0):
    style=sc.doc.DimStyles.Current
    text=G.TextEntity()

    # Gan style cha truoc khi dat cac gia tri ghi de.
    text.ParentDimensionStyle=style
    text.DimensionStyleId=style.Id
    text.DimensionScale=1.0
    text.TextHeight=float(height)

    c,sn=math.cos(angle),math.sin(angle)
    text.PlainText=label
    text.Plane=G.Plane(
        point,G.Vector3d(c,sn,0),G.Vector3d(-sn,c,0))
    text.Justification=G.TextJustification.MiddleCenter
    return text


def text_bounds(text):
    style=text.GetDimensionStyle(sc.doc.DimStyles.Current)
    curves=text.CreateCurves(style,False,1.0,0.0)
    if not curves:
        raise ValueError(u'Không đo được chữ; kiểm tra font hiện tại.')
    box=G.BoundingBox.Empty
    for curve in curves:
        box.Union(curve.GetBoundingBox(True))
    if not box.IsValid:
        raise ValueError(u'Đường bao chữ không hợp lệ.')
    box.Transform(G.Transform.Translation(text.Plane.Origin-box.Center))
    return box


def text_fits(text,brep,tol,avoid=None,obstacles=None,region=None):
    return bounds_fit(text_bounds(text),brep,tol,avoid,obstacles,region)


def bounds_fit(box,brep,tol,avoid=None,obstacles=None,region=None):
    margin=max(2.0,tol*10.0)
    box=G.BoundingBox(box.Min,box.Max)
    box.Inflate(margin)

    for other in avoid or []:
        if (min(box.Max.X,other.Max.X)-max(box.Min.X,other.Min.X)>0
                and min(box.Max.Y,other.Max.Y)-max(box.Min.Y,other.Min.Y)>0):
            return False

    points=[G.Point3d(box.Min.X,box.Min.Y,0),
            G.Point3d(box.Max.X,box.Min.Y,0),
            G.Point3d(box.Max.X,box.Max.Y,0),
            G.Point3d(box.Min.X,box.Max.Y,0)]
    for a,b in zip(points,points[1:]+points[:1]):
        for i in range(5):
            p=a+(b-a)*(i/4.0)
            if not any(on_face(face,p,tol) for face in brep.Faces):
                return False

    rectangle=G.PolylineCurve(points+points[:1])
    for boundary in brep.DuplicateNakedEdgeCurves(True,True):
        if G.Intersect.Intersection.CurveCurve(
                rectangle,boundary,tol,tol).Count:
            return False
        p=boundary.PointAtStart
        if box.Min.X<=p.X<=box.Max.X and box.Min.Y<=p.Y<=box.Max.Y:
            return False

    for c in obstacles or []:
        if G.Intersect.Intersection.CurveCurve(rectangle,c,tol,tol).Count:
            return False
        p=c.PointAtStart
        if box.Min.X<=p.X<=box.Max.X and box.Min.Y<=p.Y<=box.Max.Y:
            return False

    if region is not None:
        a,b,sign=region
        v=b-a
        for point in points:
            w=point-a
            if sign*(v.X*w.Y-v.Y*w.X)<=tol*max(v.Length,1.0):
                return False
    return True


def find_text_fit(prototypes,candidates,factor,piece,tol,avoid,region):
    obstacles=piece['holes']+piece.get('dividers',[])
    for degrees,actual in prototypes:
        scaled=G.BoundingBox(actual.Min,actual.Max)
        scaled.Transform(G.Transform.Scale(actual.Center,factor))
        for target in candidates:
            proposed=G.BoundingBox(scaled.Min,scaled.Max)
            proposed.Transform(G.Transform.Translation(target-scaled.Center))
            if bounds_fit(proposed,piece['brep'],tol,avoid,obstacles,region):
                return degrees,target
    return None


def add_text_mark(text,attrs,piece,tol,avoid=None,region=None):
    label=text.PlainText
    ceiling=text.TextHeight
    candidates=piece.get('label_candidates',{}).get(
        label,[G.Point3d(text.Plane.Origin)])
    oid=sc.doc.Objects.AddText(text,attrs)
    if oid==System.Guid.Empty:
        raise ValueError(u'Không ghi được Text.')

    prototypes=[]
    try:
        plan=None
        factor=1.0
        for degrees in (0,90,45,-45,15,-15,30,-30,60,-60,75,-75):
            current=text_geometry(
                label,ceiling,candidates[0],math.radians(degrees))
            if not sc.doc.Objects.Replace(oid,current):
                raise ValueError(u'Không cập nhật được Text.')
            actual=sc.doc.Objects.FindId(oid).Geometry.GetBoundingBox(True)
            if not actual.IsValid:
                raise ValueError(u'Không đo được Text trong bản vẽ.')
            prototypes.append((degrees,actual))
            plan=find_text_fit(
                prototypes[-1:],candidates,1.0,piece,tol,avoid,region)
            if plan is not None:
                break

        if plan is None:
            upper=1.0
            for trial in (.8,.6,.4,.2,.1,.05):
                plan=find_text_fit(
                    prototypes,candidates,trial,piece,tol,avoid,region)
                if plan is not None:
                    factor=trial
                    for unused in range(7):
                        middle=(factor+upper)*.5
                        improved=find_text_fit(
                            prototypes,candidates,middle,piece,tol,avoid,region)
                        if improved is None:
                            upper=middle
                        else:
                            factor=middle
                            plan=improved
                    break
                upper=trial

        if plan is None:
            raise ValueError(u'Không tìm được vị trí mã '+label+u' sau khi thử scale và xoay chữ.')

        degrees,target=plan
        for unused in range(3):
            placed=text_geometry(
                label,ceiling*factor,target,math.radians(degrees))
            if not sc.doc.Objects.Replace(oid,placed):
                raise ValueError(u'Không đặt được Text.')
            actual=sc.doc.Objects.FindId(oid).Geometry.GetBoundingBox(True)
            placed.Transform(G.Transform.Translation(target-actual.Center))
            if not sc.doc.Objects.Replace(oid,placed):
                raise ValueError(u'Không căn được Text.')
            actual=sc.doc.Objects.FindId(oid).Geometry.GetBoundingBox(True)
            if bounds_fit(actual,piece['brep'],tol,avoid,
                          piece['holes']+piece.get('dividers',[]),region):
                return oid,actual
            factor*=.98

        raise ValueError(u'Không xác nhận được vị trí Text '+label+u' sau khi scale.')
    except:
        sc.doc.Objects.Delete(oid,True)
        raise


def label_piece(piece,label,config,tol,preferred=None,
                height_override=None,avoid=None,region=None):
    b=piece['brep']
    face=b.Faces[0]
    candidates=[G.AreaMassProperties.Compute(b).Centroid]
    du,dv=face.Domain(0),face.Domain(1)
    for u in (.5,.4,.6,.3,.7,.2,.8):
        for v in (.5,.4,.6,.3,.7,.2,.8):
            uu,vv=du.ParameterAt(u),dv.ParameterAt(v)
            if face.IsPointOnFace(uu,vv)==G.PointFaceRelation.Interior:
                candidates.append(face.PointAt(uu,vv))

    if piece['role'] in ('LED','TREN'):
        edges=sorted(b.Edges,key=lambda e:e.GetLength(),reverse=True)
        if len(edges)>=2:
            for fraction in (.5,.4,.6,.3,.7,.2,.8,.1,.9,.05,.95):
                a=edges[0].PointAtNormalizedLength(fraction)
                ok,t=edges[1].ClosestPoint(a)
                if not ok:
                    continue
                midpoint=(a+edges[1].PointAt(t))/2.0
                ok,u,v=face.ClosestPoint(midpoint)
                if ok and face.IsPointOnFace(u,v)==G.PointFaceRelation.Interior:
                    candidates.append(face.PointAt(u,v))

    meshes=G.Mesh.CreateFromBrep(b,G.MeshingParameters.FastRenderMesh)
    material=[]
    for mesh in meshes or []:
        for i in range(mesh.Faces.Count):
            p=b.ClosestPoint(G.Point3d(mesh.Faces.GetFaceCenter(i)))
            if any(on_face(f,p,tol) for f in b.Faces):
                material.append(p)

    centre=b.GetBoundingBox(True).Center
    material.sort(key=lambda p:p.DistanceTo(centre))
    candidates.extend(material[:200])
    if preferred is not None:
        candidates=list(preferred)

    height=(height_override if height_override is not None
            else config['ChuDay'] if piece['role']=='DAY'
            else config['ChuMat'] if piece['role'] in ('TRONG','NGOAI')
            else config['ChuDai'])
    height*=config['TiLeChu']/100.0
    if not candidates:
        raise ValueError(u'Không có vị trí đặt mã '+label)

    piece.setdefault('label_candidates',{})[label]=[
        G.Point3d(p) for p in candidates]
    return text_geometry(label,height,candidates[0])


def layer_indices(config):
    result={}
    for key in ('LayerCat','LayerLine','LayerLo','LayerChu'):
        layer=sc.doc.Layers.FindByFullPath(config[key],-1)
        if layer<0:
            raise ValueError(u'Không có layer '+config[key]+u'; chọn lại layer xuất.')
        item=sc.doc.Layers[layer]
        if item.IsLocked or not item.IsVisible:
            raise ValueError(u'Layer đang ẩn/khóa: '+config[key])
        result[key]=layer
    return result


def output_attributes(layer,name,metadata):
    a=Rhino.DocObjects.ObjectAttributes()
    a.LayerIndex=layer
    a.Name=name
    a.SetUserString('MH_BOC_VORONOI',json.dumps(metadata,ensure_ascii=True))
    return a


def piece_label(code,role,half,suffix):
    letter=dict(DAY='D',NGOAI='N',TRONG='T',TREN='M').get(role,'')
    return code+(('.'+str(half)) if half else '')+letter+suffix


def commit(results,config):
    layers=layer_indices(config)
    tol=sc.doc.ModelAbsoluteTolerance
    added=[]
    groups=[]
    undo=sc.doc.BeginUndoRecord('MHBocVoronoi')
    try:
        for result in results:
            ids=[]
            code=result['code']
            for p in result['pieces']:
                part_ids=[]
                label=piece_label(code,p['role'],p['half'],config['HauTo'])
                meta=dict(version=VERSION,source=result['source'],code=code,
                          role=p['role'],half=p['half'],
                          backside=p.get('backside',False),
                          approximate=p.get('approximate',False),
                          unroll_area_error=p.get('unroll_area_error',0.0))
                text_avoid=[]
                text_region=[None]

                def add_geometry(geometry,key,kind):
                    if isinstance(geometry,(list,tuple)):
                        for curve in geometry:
                            add_geometry(curve,key,kind)
                        return
                    a=output_attributes(
                        layers[key],label+'_'+p['role']+'_'+kind,
                        dict(meta,kind=kind))
                    if isinstance(geometry,G.TextEntity):
                        oid,box=add_text_mark(
                            geometry,a,p,tol,text_avoid,text_region[0])
                        box.Inflate(.5)
                        text_avoid.append(box)
                    elif isinstance(geometry,G.Curve):
                        oid=sc.doc.Objects.AddCurve(geometry,a)
                    else:
                        oid=sc.doc.Objects.AddBrep(geometry,a)
                    if oid==System.Guid.Empty:
                        raise RuntimeError(u'Không ghi được chi tiết '+label)
                    added.append(oid)
                    ids.append(oid)
                    part_ids.append(oid)

                border=G.Curve.JoinCurves(
                    p['brep'].DuplicateNakedEdgeCurves(True,True),tol)
                if not border or any(not c.IsClosed for c in border):
                    raise ValueError(u'Biên cắt chưa kín: '+label)

                for c in border:
                    add_geometry(c,'LayerCat','CAT')
                for c in p['lines']:
                    add_geometry(c,'LayerLine','LINE')
                for c in p.get('dividers',[]):
                    add_geometry(c,'LayerLine','CHIA_NUA')
                for c in p['holes']:
                    add_geometry(c,'LayerLo','LO')
                if config['GiuSrf']:
                    add_geometry(p['brep'],'LayerCat','SRF')

                if config['TaoChu']:
                    if p['role']=='DAY' and p['half']==0 and config['DanhDauNua']:
                        for half in (1,2):
                            keys=sorted(
                                (k for k in p['anchors']
                                 if k.startswith('h%s_'%half)),
                                key=lambda k:int(k.split('_')[1]))
                            points=[p['anchors'][k] for k in keys]
                            if not points:
                                raise ValueError(u'Thiếu điểm đặt mã hai phía đáy.')
                            text_region[0]=bottom_label_region(p,points)
                            auxiliary=code+'.'+str(half)+config['HauTo']
                            text=label_piece(
                                p,auxiliary,config,tol,points,
                                config['ChuDai'],text_avoid,text_region[0])
                            add_geometry(text,'LayerChu','CHU_NUA_'+str(half))
                    text_region[0]=None
                    display_label=(label+u' ~%.2f%%'%(p['unroll_area_error']*100.0)
                                   if p.get('approximate') else label)
                    add_geometry(
                        label_piece(p,display_label,config,tol,avoid=text_avoid),
                        'LayerChu','CHU')

                child=sc.doc.Groups.Add()
                groups.append(child)
                sc.doc.Groups.AddToGroup(child,part_ids)

            index=sc.doc.Groups.Add()
            groups.append(index)
            sc.doc.Groups.AddToGroup(index,ids)

        print(u'Đã bóc {0} khối / {1} chi tiết. Khối gốc giữ nguyên. Undo hoàn tác.'
              .format(len(results),sum(len(r['pieces']) for r in results)))
    except:
        for oid in added:
            sc.doc.Objects.Delete(oid,True)
        for index in groups:
            sc.doc.Groups.Delete(index)
        raise
    finally:
        if undo:
            sc.doc.EndUndoRecord(undo)
        sc.doc.Views.Redraw()
    return added


def dialog(config):
    import Eto.Forms as F
    import Eto.Drawing as D

    class Options(F.Dialog[bool]):
        def __init__(self):
            self.Title=u'MH — Bóc khối Voronoi 1.15'
            self.Resizable=False
            self.Padding=D.Padding(12)
            self.controls={}
            layout=F.DynamicLayout()
            layout.Spacing=D.Size(8,5)

            def number(label,key,digits=1):
                n=F.NumericStepper()
                n.MinValue=1 if digits==0 else .01
                n.MaxValue=(500 if key=='ChiaLo'
                            else 2000 if key=='RebuildDiem'
                            else 11 if key=='RebuildBac'
                            else 1e6)
                n.DecimalPlaces=digits
                n.Value=float(config[key])
                n.Width=150
                self.controls[key]=n
                layout.AddRow(F.Label(Text=label),n)

            def check(label,key):
                c=F.CheckBox(Text=label,Checked=config[key])
                self.controls[key]=c
                layout.AddRow(c)

            layout.AddRow(F.Label(
                Text=u'Tự cắt theo trục dài; mã .1 / .2 thống nhất cho bốn mặt.'))
            number(u'STT bắt đầu','BatDau',0)
            t=F.TextBox(Text=config['HauTo'])
            self.controls['HauTo']=t
            layout.AddRow(F.Label(Text=u'Hậu tố mã'),t)

            check(u'Rebuild biên và dựng lại SRF trước khi trải','RebuildTruoc')
            number(u'Số điểm điều khiển rebuild','RebuildDiem',0)
            number(u'Bậc đường biên rebuild','RebuildBac',0)
            check(u'Tạo dải đáy','TaoDay')
            check(u'Chia đáy thành 2 nửa','TachDoiDay')
            layout.AddRow(F.Label(Text=u'Sai lệch diện tích >1%: vẫn trải.\nGhi phần trăm sai lệch trên mã chi tiết.'))
            number(u'Rộng dải hắt LED','DayRong')
            layout.AddRow(F.Label(Text=u'Đáy lấy theo hai mép thành ngoài/trong chiếu xuống.'))
            number(u'Tâm lỗ khoét cách biên trong','KhoetCachBien')
            number(u'Bán kính lỗ khoét đáy','BanKinhKhoet')
            check(u'Tạo lỗ vít','TaoLo')
            number(u'Lỗ vít cách biên trong đáy','LoCachBien')
            number(u'Đường kính lỗ vít','DuongKinhLo')
            number(u'Số đoạn chia vòng lỗ','ChiaLo',0)
            check(u'Bỏ lỗ vít tại lỗ khoét lớn (như GH)','BoLoDau')
            check(u'Đánh dấu biên dải đứng 18 mm trên đáy','TaoLine')
            check(u'Đánh mã chi tiết','TaoChu')
            number(u'Cỡ chữ dải nhỏ','ChuDai')
            number(u'Cỡ chữ mặt trong/ngoài','ChuMat')
            number(u'Cỡ chữ đáy','ChuDay')
            number(u'Tỷ lệ cỡ chữ (%)','TiLeChu')
            number(u'Khe giữa các chi tiết','KheChiTiet')
            number(u'Khoảng cách giữa các bộ','CachBo')
            number(u'Khe giữa nhóm tôn mỏng / dày','KheNhomTon')
            number(u'Số bộ mỗi hàng','SoCot',0)
            check(u'Đặt điểm riêng cho từng bộ','DatRieng')
            check(u'Giữ thêm mặt trải để kiểm tra','GiuSrf')
            check(u'Lật đáy + dải LED 25 mm để hàn mặt sau','LatDay')
            check(u'Hai vạch chia + hai mã .1 / .2 trên đáy','DanhDauNua')

            for key,label in (
                    ('LayerCat',u'Layer biên cắt'),
                    ('LayerLine',u'Layer line'),
                    ('LayerLo',u'Layer lỗ'),
                    ('LayerChu',u'Layer chữ')):
                box=F.DropDown()
                names=[l.FullPath for l in sc.doc.Layers if not l.IsDeleted]
                box.DataStore=names
                box.SelectedIndex=names.index(config[key]) if config[key] in names else 0
                box.Width=150
                self.controls[key]=(box,names)
                layout.AddRow(F.Label(Text=label),box)

            start=F.Button(Text=u'Chọn khối và bóc')
            cancel=F.Button(Text=u'Hủy')
            start.Width=230
            cancel.Width=90
            start.Click+=lambda sender,event:self.Close(True)
            cancel.Click+=lambda sender,event:self.Close(False)
            self.DefaultButton=start
            self.AbortButton=cancel

            scroll=F.Scrollable()
            scroll.Content=layout
            scroll.Width=460
            scroll.Height=650
            buttons=F.DynamicLayout()
            buttons.Spacing=D.Size(8,5)
            buttons.AddRow(start,cancel)
            container=F.DynamicLayout()
            container.Spacing=D.Size(8,10)
            container.AddRow(scroll)
            container.AddRow(buttons)
            self.Content=container

        def values(self):
            result=dict(config)
            for key,control in self.controls.items():
                if isinstance(control,tuple):
                    box,names=control
                    result[key]=names[box.SelectedIndex]
                elif isinstance(DEFAULTS[key],bool):
                    result[key]=bool(control.Checked)
                elif isinstance(DEFAULTS[key],int):
                    result[key]=int(control.Value)
                elif isinstance(DEFAULTS[key],float):
                    result[key]=float(control.Value)
                else:
                    result[key]=control.Text
            if result['RebuildTruoc']:
                rebuild_parameters(result)
            if not 0<result['TiLeChu']<=100:
                raise ValueError(u'Tỷ lệ chữ cần từ 1 đến 100%.')
            return result

    form=Options()
    if not form.ShowModal(Rhino.UI.RhinoEtoApp.MainWindow):
        return None
    return form.values()


def pick_blocks():
    go=Rhino.Input.Custom.GetObject()
    go.SetCommandPrompt(u'Chọn một hoặc nhiều khối Voronoi; Enter xác nhận')
    go.GeometryFilter=(
        Rhino.DocObjects.ObjectType.Surface
        |Rhino.DocObjects.ObjectType.PolysrfFilter
        |Rhino.DocObjects.ObjectType.Extrusion)
    go.GroupSelect=False
    go.SubObjectSelect=False
    go.EnablePreSelect(True,True)
    try:
        if go.GetMultiple(1,0)!=Rhino.Input.GetResult.Object:
            return None
        return [go.Object(i).Object() for i in range(go.ObjectCount)]
    finally:
        go.Dispose()


def get_point(prompt):
    gp=Rhino.Input.Custom.GetPoint()
    gp.SetCommandPrompt(prompt)
    gp.ConstrainToConstructionPlane(False)
    try:
        if gp.Get()!=Rhino.Input.GetResult.Point:
            return None
        p=gp.Point()
        return G.Point3d(p.X,p.Y,0)
    finally:
        gp.Dispose()


def main():
    config=dialog(settings_load())
    if config is None:
        return
    settings_save(config)
    layer_indices(config)
    objects=pick_blocks()
    if not objects:
        return

    results=[]
    errors=[]
    tol=sc.doc.ModelAbsoluteTolerance
    for i,obj in enumerate(objects):
        Rhino.RhinoApp.SetCommandPrompt(
            u'Đang bóc khối {0}/{1}...'.format(i+1,len(objects)))
        if sc.escape_test(False):
            return
        try:
            brep=(obj.Geometry.ToBrep()
                  if isinstance(obj.Geometry,G.Extrusion)
                  else obj.Geometry.DuplicateBrep())

            # Khong rebuild lan hai sau khi chuan hoa khoi nhieu mat.
            if brep.Faces.Count!=5:
                brep=normalize_rhino_module(brep,config,tol)
                deviation=None
            else:
                brep,deviation=rebuild_module(brep,config,tol)

            if config['RebuildTruoc'] and deviation is not None:
                print(u'Khối {0}: rebuild {1}/{2}; sai lệch biên lấy mẫu lớn nhất {3:.4f} đơn vị bản vẽ.'
                      .format(i+1,config['RebuildDiem'],
                              config['RebuildBac'],deviation))

            roles=classify(brep,tol)
            cut_plane,frame,halves=automatic_cut(brep,roles,config,tol)
            result=layout_set(
                build_set(brep,config,tol,cut_plane,frame,halves),config)
            result.update(source=str(obj.Id),code=str(config['BatDau']+i))
            results.append(result)
        except Exception as error:
            errors.append(u'Khối {0} ({1}): {2}'.format(i+1,obj.Id,error))
        Rhino.RhinoApp.Wait()

    for error in errors:
        print(error)
    if not results:
        raise ValueError(u'Không có khối phù hợp để bóc; xem dòng lệnh.')

    if config['DatRieng']:
        for result in results:
            p=get_point(
                u'Đặt góc trên trái bộ '+result['code']+config['HauTo'])
            if p is None:
                return
            move_set(result,p)
    else:
        origin=get_point(u'Đặt góc trên trái cụm bóc (World XY)')
        if origin is None:
            return
        columns=max(1,int(config['SoCot']))
        width=max(
            r['box'].Max.X-r['box'].Min.X for r in results)+config['CachBo']
        height=max(
            r['box'].Max.Y-r['box'].Min.Y for r in results)+config['CachBo']
        for i,result in enumerate(results):
            move_set(result,G.Point3d(
                origin.X+(i%columns)*width,
                origin.Y-(i//columns)*height,0))

    commit(results,config)
    if errors:
        print(u'Đã bỏ qua {0} khối lỗi; các khối hợp lệ vẫn được bóc.'
              .format(len(errors)))


if __name__=='__main__':
    try:
        main()
    except Exception as error:
        print(u'MHBocVoronoi: {0}'.format(error))
