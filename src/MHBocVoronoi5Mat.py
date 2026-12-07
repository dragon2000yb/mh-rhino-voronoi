# -*- coding: utf-8 -*-
"""MH Boc Voronoi 2.10: keep both top strips on the source marking side.
Supports the original five-face module and split Rhino end strips.
Bottom follows the projected outer and inner wall borders.
"""
from __future__ import print_function
import math, os, json, System, Rhino, scriptcontext as sc

try:
    unicode
except NameError:
    unicode = str

G=Rhino.Geometry
VERSION='2.10'
KEY='MH_BocVoronoi_5Mat_2_10'
SETTINGS=os.path.splitext(os.path.abspath(__file__))[0]+'.settings.json'
DEFAULTS=dict(BatDau=1,HauTo='A',KhoetCachBien=10.0,
              BanKinhKhoet=5.0,LoCachBien=10.0,DuongKinhLo=5.0,ChiaLo=6,
              ChuDai=7.0,ChuMat=20.0,ChuDay=30.0,
              TiLeChu=80.0,KheChiTiet=20.0,CachBo=100.0,SoCot=3,
              TaoLo=True,TaoKhoet=True,TaoChu=True,GiuSrf=False,
              DatRieng=False,LatDay=True,TachDoiDay=False,KheNhomTon=500.0,
              TaoDauNoi=True,DauNoiSize=3.0,DauNoiCachBien=6.0,
              RebuildTruoc=True,RebuildDiem=300,RebuildBac=3,ChoPhepGanDung=False,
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
    segments=[brep.Edges[i].DuplicateCurve()
              for i in set(int(x) for x in brep.Faces[index].AdjacentEdges())
              if brep.Edges[i].Valence==G.EdgeAdjacency.Naked]
    joined=G.Curve.JoinCurves(segments,sc.doc.ModelAbsoluteTolerance) if segments else []
    return [c for c in joined or [] if c.IsValid and c.IsClosed]


def face_rings(brep,index,tol):
    """Group physical borders by neighbour; exclude periodic surface seams."""
    groups={}
    for i in set(int(x) for x in brep.Faces[index].AdjacentEdges()):
        edge=brep.Edges[i]
        adjacent=set(int(j) for j in edge.AdjacentFaces())
        adjacent.discard(index)
        if edge.Valence==G.EdgeAdjacency.Naked:
            key=-1
        elif len(adjacent)==1:
            key=next(iter(adjacent))
        elif not adjacent:
            continue
        else:
            raise ValueError(u'Mặt có cạnh non-manifold.')
        groups.setdefault(key,[]).append(edge.DuplicateCurve())
    rings=[]
    for key in sorted(groups):
        joined=G.Curve.JoinCurves(groups[key],tol)
        if not joined or len(joined)!=1 or not joined[0].IsValid or not joined[0].IsClosed:
            raise ValueError(u'Biên mặt %s không nối thành một vòng kín.'%(index+1))
        rings.append(joined[0])
    return rings


def classify(brep,tol):
    if not brep.IsValid or brep.Faces.Count!=5:
        raise ValueError(u'Mẫu hiện tại cần polysurface 5 mặt dạng vòng như file Grasshopper.')

    ends=[f.FaceIndex for f in brep.Faces
          if naked_closed(brep,f.FaceIndex)
          and len(neighbours(brep,f.FaceIndex))==1]
    if len(ends)!=2:
        raise ValueError(u'Không nhận được hai đầu hở của chuỗi 5 mặt.')

    def strip_width(i):
        edges=face_rings(brep,i,tol)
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
    if not max(4,degree+1)<=count<=1000:
        raise ValueError(u'Số điểm rebuild phải từ max(4, bậc+1) đến 1000.')
    return count,degree


def curve_deviation(first,second):
    maximum=0.0
    for a,b in ((first,second),(second,first)):
        for i in range(129):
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








def loose_offset(curve,distance,inward,tol):
    if distance<=tol:
        raise ValueError(u'Khoảng cách lỗ phải lớn hơn tolerance bản vẽ.')
    planar,plane=curve.TryGetPlane(tol)
    if not planar or not curve.IsClosed:
        raise ValueError(u'Đường đặt lỗ cần vòng biên kín phẳng.')
    original=area(curve)
    for sign in (-1,1):
        values=curve.Offset(plane,sign*distance,tol,G.CurveOffsetCornerStyle.Sharp)
        if values and len(values)==1:
            result=values[0]
            if result.IsValid and result.IsClosed and ((area(result)<original)==inward):
                return result.DuplicateCurve()
    raise ValueError(u'Không tạo được đường đặt lỗ; giảm khoảng cách tới biên.')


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





def bottom_borders(brep,roles,tol):
    outer=naked_closed(brep,roles['NGOAI'])[0].DuplicateCurve()
    inner=shared_loop(brep,roles['TRONG'],roles['LED'])
    ok,plane=outer.TryGetPlane(tol)
    if not ok:
        raise ValueError(u'Mép dưới thành ngoài không xác định được mặt phẳng đáy.')
    projection=G.Transform.PlanarProjection(plane)
    for curve in (outer,inner):
        if not curve.Transform(projection) or not curve.IsValid or not curve.IsClosed:
            raise ValueError(u'Không chiếu được hai mép thành xuống mặt đáy.')
    relation=G.Curve.PlanarClosedCurveRelationship(outer,inner,plane,tol)
    if relation!=G.RegionContainment.BInsideA:
        raise ValueError(u'Mép thành trong chiếu xuống phải nằm trọn trong mép thành ngoài.')
    return outer,inner,plane


def make_bottom(brep,roles,config,tol):
    outer,inner,plane=bottom_borders(brep,roles,tol)
    borders=[outer,inner]
    relief=None
    if config['TaoKhoet']:
        if config['KhoetCachBien']<=config['BanKinhKhoet']+tol:
            raise ValueError(u'Tâm lỗ khoét cách biên phải lớn hơn bán kính lỗ cộng tolerance.')
        track=loose_offset(inner,config['KhoetCachBien'],False,tol)
        cp=G.Plane(plane)
        cp.Origin=track.PointAtStart
        relief=G.Circle(cp,config['BanKinhKhoet']).ToNurbsCurve()
        # Validate against the unperforated ring before making the relief cut.
        plain=G.Brep.CreatePlanarBreps(borders,tol)
        if not plain or len(plain)!=1:
            raise ValueError(u'Không tạo được đáy từ hai mép thành chiếu xuống.')
        check_curve(plain[0].Faces[0],relief,tol)
        borders.append(relief)
    surfaces=G.Brep.CreatePlanarBreps(borders,tol)
    if (not surfaces or len(surfaces)!=1 or not surfaces[0].IsValid
            or surfaces[0].Faces.Count!=1
            or surfaces[0].Faces[0].Loops.Count!=len(borders)):
        raise ValueError(u'Không tạo được mặt đáy kín; kiểm tra biên chiếu và lỗ khoét.')
    bottom=surfaces[0]
    holes=[]
    if config['TaoLo']:
        track=loose_offset(inner,config['LoCachBien'],False,tol)
        n=int(config['ChiaLo'])
        if not 2<=n<=500:
            raise ValueError(u'Số vị trí lỗ vít phải từ 2 đến 500.')
        skipped=0
        for i in range(n):
            cp=G.Plane(plane)
            cp.Origin=track.PointAtNormalizedLength(float(i)/n)
            hole=G.Circle(cp,config['DuongKinhLo']/2.0).ToNurbsCurve()
            if relief is not None:
                ok,circle=relief.TryGetCircle(tol)
                if ok and cp.Origin.DistanceTo(circle.Center)<=circle.Radius+config['DuongKinhLo']/2.0+tol:
                    skipped+=1
                    continue
            check_curve(bottom.Faces[0],hole,tol)
            for previous in holes:
                if G.Intersect.Intersection.CurveCurve(previous,hole,tol,tol).Count:
                    raise ValueError(u'Hai lỗ vít giao nhau; giảm đường kính hoặc số lỗ.')
            holes.append(hole)
        if not holes:
            raise ValueError(u'Không còn vị trí lỗ vít hợp lệ; chỉnh kích thước lỗ.')
        if skipped:
            print(u'Bỏ %s vị trí lỗ vít trùng lỗ khoét.'%skipped)
    return bottom,[],holes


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





def transform_piece(piece,xf):
    piece['brep'].Transform(xf)
    if 'layout_reference' in piece:
        piece['layout_reference'].Transform(xf)
    for c in (piece['lines']+piece['holes']
              +piece.get('dividers',[])+piece.get('cut_edges',[])
              +piece.get('end_cuts',[])):
        c.Transform(xf)
    for key,p in list(piece.get('anchors',{}).items()):
        p=G.Point3d(p)
        p.Transform(xf)
        piece['anchors'][key]=p


def unroll_piece(brep,role,half,lines,holes,tol,anchors=None,dividers=None,allow_approximate=False):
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
    if not result or len(result)!=1:
        raise ValueError(u'Trải mặt lỗi %s.%s: cần một mặt trải liên tục.'%(role,half))
    # A following curve crossing a joined face seam may be returned in pieces.
    # Regroup by Rhino's original input index, never by output count/order.
    following=lines+holes+dividers
    groups=[[] for c in following]
    for curve in curves:
        index=unroller.FollowingGeometryIndex(curve)
        if index<0 or index>=len(groups):
            raise ValueError(u'Mất mã đường đi theo khi trải %s.%s.'%(role,half))
        groups[index].append(curve)
    curves=[]
    for index,segments in enumerate(groups):
        joined=(G.Curve.JoinCurves(segments,tol) if len(segments)>1 else segments)
        if not joined or len(joined)!=1:
            raise ValueError(u'Đường đi theo %s bị mất hoặc đứt khi trải %s.%s.'
                             %(index+1,role,half))
        curve=joined[0]
        if (not curve.IsValid
                or abs(curve.GetLength()-sum(c.GetLength() for c in segments))>tol*max(1,len(segments))
                or following[index].IsClosed!=curve.IsClosed):
            raise ValueError(u'Ghép đường đi theo không đầy đủ khi trải %s.%s.'%(role,half))
        curves.append(curve)
    area_error=abs(area(result[0])-area(brep))/area(brep)
    if area_error>.01 and not allow_approximate:
        raise ValueError(u'%s.%s không thể trải chính xác: sai lệch diện tích %.3f%% vượt 1%%.'
                         %(role,half,abs(area(result[0])-area(brep))/area(brep)*100.0))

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
    missing=set(anchors)-set(mapped)
    if missing==set(['_join_head']) and dividers:
        # Rhino can drop an interior TextDot on a trimmed/rebuilt face.
        # Recover only the fabrication marker, using its original seam's index;
        # never invent the anchors that control orientation or cut geometry.
        source_head=anchors['_join_head']
        head_index=min(range(len(dividers)),key=lambda i:
                       dividers[i].PointAtNormalizedLength(.5).DistanceTo(source_head))
        following_index=len(lines)+len(holes)+head_index
        inset=source_head.DistanceTo(dividers[head_index].PointAtNormalizedLength(.5))
        mapped['_join_head']=join_head_anchor(result[0],curves[following_index],inset,tol)
    if set(mapped)!=set(anchors):
        raise ValueError(
            u'Mất điểm xác định chiều khi trải %s.%s (%s / %s).'
            %(role,half,','.join(mapped),','.join(anchors)))

    piece=dict(brep=result[0],role=role,half=half,
               lines=out_lines,holes=out_holes,dividers=out_dividers,
               anchors=mapped,source_area=area(brep),unroll_area_error=area_error,
               approximate=area_error>.01)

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
    segments=[e.DuplicateCurve() for e in brep.Edges
              if set(int(i) for i in e.AdjacentFaces())==set([first,second])]
    joined=G.Curve.JoinCurves(segments,sc.doc.ModelAbsoluteTolerance) if segments else []
    if not joined or len(joined)!=1 or not joined[0].IsValid or not joined[0].IsClosed:
        raise ValueError(u'Không nối được vòng biên giữa mặt %s và %s.'%(first+1,second+1))
    return joined[0]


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
            seams={}
            for role in ROLES:
                halves[role]=split_half(brep.Faces[roles[role]],cut_plane,tol)
                rings=face_rings(brep,roles[role],tol)
                seams[role]=half_end_cuts(halves[role][0],rings,tol)
                for curve in seams[role]:
                    if any(abs(cut_plane.DistanceTo(curve.PointAtNormalizedLength(i/64.0)))>tol*5
                           for i in range(65)):
                        raise ValueError(u'Cạnh chia %s không nằm trên mặt phẳng cắt chung.'%role)
            halves['_seams']=seams
            return cut_plane,frame,halves
        except ValueError as error:
            last_error=error

    raise ValueError(
        u'Không tìm được đường cắt dọc tạo hai phần liền trên cả năm mặt: '
        +unicode(last_error))


def split_with_curves(face,curves,plane,tol):
    isolated=face.DuplicateFace(False)
    split=isolated.Faces[0].Split(curves,tol)
    if split is None or split.Faces.Count<2:
        raise ValueError(u'Đường sinh chưa chia được mặt thành hai nửa.')
    sides=[[],[]]
    periodic=not face.IsPlanar(tol)
    limits=None
    if periodic:
        ns=face.UnderlyingSurface().ToNurbsSurface()
        along=0 if ns.Points.CountU>=ns.Points.CountV else 1
        parameters=[]
        for curve in curves:
            ok,u,v=face.UnderlyingSurface().ClosestPoint(curve.PointAtNormalizedLength(.5))
            if not ok:
                raise ValueError(u'Không nhận được tham số đường sinh chia mặt.')
            parameters.append(u if along==0 else v)
        limits=sorted(parameters)
    for fragment in split.Faces:
        part=fragment.DuplicateFace(False)
        centre=G.AreaMassProperties.Compute(part).Centroid
        if limits:
            point=interior_anchor(part,centre,tol)
            ok,u,v=face.UnderlyingSurface().ClosestPoint(point)
            parameter=u if along==0 else v
            side=0 if limits[0]<parameter<limits[1] else 1
        else:
            side=0 if plane.DistanceTo(centre)<0 else 1
        sides[side].append(part)
    halves=[]
    for parts in sides:
        # Rhino 9 can corrupt the trim edges of a holed planar face when
        # JoinBreps is called with just that one face. It is already joined.
        joined=([parts[0].DuplicateBrep()] if len(parts)==1
                else G.Brep.JoinBreps(parts,tol) if parts else None)
        if not joined or len(joined)!=1 or not joined[0].IsValid:
            raise ValueError(u'Mỗi phía đường sinh phải tạo một nửa liền.')
        halves.append(joined[0])
    halves.sort(key=lambda h:plane.DistanceTo(G.AreaMassProperties.Compute(h).Centroid))
    if abs(sum(area(h) for h in halves)-area(face))>area(face)*.0001:
        raise ValueError(u'Diện tích sau chia theo đường sinh không khớp.')
    return halves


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


def top_anchors(half,guide,frame,tol):
    # M may span multiple trimmed faces. The old first-face projection could
    # collapse both guide endpoints to the same point on that first face.
    arc=guide_arc(half,guide,tol)
    candidates=[]
    for face in half.Faces:
        meshes=G.Mesh.CreateFromBrep(face.DuplicateFace(False),G.MeshingParameters.FastRenderMesh)
        for mesh in meshes or []:
            for i in range(mesh.Faces.Count):
                p=half.ClosestPoint(G.Point3d(mesh.Faces.GetFaceCenter(i)))
                if p.IsValid and any(on_face(f,p,tol) for f in half.Faces):
                    candidates.append(p)
    if len(candidates)<3:
        raise ValueError(u'Không đủ điểm trong vật liệu để giữ chiều mặt M.')
    start,end=arc.PointAtStart,arc.PointAtEnd
    if end.DistanceTo(guide.PointAtStart)<start.DistanceTo(guide.PointAtStart):
        start,end=end,start
    a=min(candidates,key=lambda p:p.DistanceTo(start))
    pa=frame_point(frame,a)
    separated=[p for p in candidates if frame_point(frame,p).DistanceTo(pa)>tol*10]
    if not separated:
        raise ValueError(u'Các điểm giữ chiều mặt M bị trùng.')
    b=min(separated,key=lambda p:p.DistanceTo(end))
    pb=frame_point(frame,b)
    direction=pb-pa
    def triangle(p):
        v=frame_point(frame,p)-pa
        return abs(direction.X*v.Y-direction.Y*v.X)
    c=max(candidates,key=triangle)
    if triangle(c)<=tol*direction.Length*10:
        raise ValueError(u'Không xác định được chiều mặt M bằng ba điểm tách biệt.')
    return dict(a=G.Point3d(a),b=G.Point3d(b),c=G.Point3d(c))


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


def align_source_frame(piece,source,frame,tol,preserve_handedness=False):
    target=dict((key,frame_point(frame,p))
                for key,p in source.items() if key in ('a','b','c'))
    tx=target['b']-target['a']
    a=piece['anchors']['a']
    v=piece['anchors']['b']-a
    if preserve_handedness:
        # Two anchors fix rotation but cannot distinguish a reflected unroll.
        # The third anchor fixes the material side in the shared bottom frame.
        tc=target['c']-target['a']
        pc=piece['anchors']['c']-a
        target_side=tx.X*tc.Y-tx.Y*tc.X
        flat_side=v.X*pc.Y-v.Y*pc.X
        if min(abs(target_side),abs(flat_side))<=tol*max(tx.Length,v.Length):
            raise ValueError(u'Không xác định được chiều mặt %s bằng ba điểm tham chiếu.'%piece['role'])
        if target_side*flat_side<0:
            transform_piece(piece,G.Transform.Mirror(a,G.Vector3d(-v.Y,v.X,0)))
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


def clip_mark_to_face(face,curve,tol):
    parameters=[]
    for loop in face.Loops:
        events=G.Intersect.Intersection.CurveCurve(curve,loop.To3dCurve(),tol,tol)
        for event in events or []:
            parameters.append(event.ParameterA)
            if event.IsOverlap:
                parameters.append(event.OverlapA.T1)
    parts=curve.Split(sorted(set(parameters))) if parameters else [curve.DuplicateCurve()]
    kept=[]
    for part in parts or []:
        if part.GetLength()<=tol:
            continue
        p=part.PointAtNormalizedLength(.5)
        ok,u,v=face.ClosestPoint(p)
        if ok and p.DistanceTo(face.PointAt(u,v))<=tol*3 and face.IsPointOnFace(u,v)!=G.PointFaceRelation.Exterior:
            kept.append(part)
    return kept


def bottom_annotations(brep,roles,bottom,cut_plane,config,tol,seams):
    outer,inner,plane=bottom_borders(brep,roles,tol)
    points={}
    projection=G.Transform.PlanarProjection(plane)
    cap=naked_closed(brep,roles['DAI'])[0].DuplicateCurve()
    cap.Transform(projection)
    marks=clip_mark_to_face(bottom.Faces[0],cap,tol)
    # Intersect the same cut plane with the bottom plane. Both visible
    # divider segments are portions of this single infinite straight line.
    origin=plane.ClosestPoint(cut_plane.Origin)
    direction=G.Vector3d.CrossProduct(plane.Normal,cut_plane.Normal)
    if not direction.Unitize():
        raise ValueError(u'Mặt phẳng cắt phải xuyên qua mặt đáy.')
    size=max(bottom.GetBoundingBox(True).Diagonal.Length*4.0,1.0)
    line=G.LineCurve(origin-direction*size,origin+direction*size)
    dividers=clip_mark_to_face(bottom.Faces[0],line,tol)
    if len(dividers)<2:
        raise ValueError(u'Đường chia chung chưa đi qua hai phía của dải đáy.')
    return points,marks,dividers


def flat_bottom_piece(brep,half,lines,holes,dividers,frame,flip,tol):
    if not brep.IsValid:
        raise ValueError(u'Nửa đáy %s không hợp lệ sau khi chia; không xuất biên hở.'%half)
    piece=dict(brep=brep.DuplicateBrep(),role='DAY',half=half,
               lines=[c.DuplicateCurve() for c in lines],
               holes=[c.DuplicateCurve() for c in holes],
               dividers=[c.DuplicateCurve() for c in dividers],anchors={},
               source_area=area(brep),unroll_area_error=0.0,approximate=False)
    # Use a deterministic projection. The selected marking side is opposite
    # to the previous output; toggling the floor option reverses that side.
    transform_piece(piece,G.Transform.PlaneToPlane(frame,G.Plane.WorldXY))
    if not flip:
        transform_piece(piece,G.Transform.Mirror(G.Point3d.Origin,G.Vector3d.XAxis))
    border=G.Curve.JoinCurves(piece['brep'].DuplicateNakedEdgeCurves(True,True),tol)
    if not piece['brep'].IsValid or not border or any(not c.IsClosed for c in border):
        raise ValueError(u'Biên nửa đáy %s bị hở khi đặt lên XY.'%half)
    piece['backside']=bool(flip)
    return piece


def bottom_half_marks(bottom,cut_plane,frame,flip,tol,dividers):
    candidates=[[],[]]
    parts=split_with_curves(bottom.Faces[0],dividers,cut_plane,tol)
    for half,part in enumerate(parts):
        for mesh in G.Mesh.CreateFromBrep(part,G.MeshingParameters.FastRenderMesh) or []:
            for i in range(mesh.Faces.Count):
                p=part.ClosestPoint(G.Point3d(mesh.Faces.GetFaceCenter(i)))
                if on_face(part.Faces[0],p,tol):
                    candidates[half].append(p)
    marks={}
    transform=G.Transform.PlaneToPlane(frame,G.Plane.WorldXY)
    for i,points in enumerate(candidates):
        if not points:
            raise ValueError(u'Không tìm được vị trí đánh mã nửa đáy.')
        # Prefer points close to the dividing axis, then let the existing text
        # fitter shrink or reposition within the material as needed.
        points.sort(key=lambda p:abs(cut_plane.DistanceTo(p)))
        for j,p in enumerate(points[:100]):
            p=G.Point3d(p)
            p.Transform(transform)
            if not flip:
                p.Transform(G.Transform.Mirror(G.Point3d.Origin,G.Vector3d.XAxis))
            marks['h%s_%s'%(i+1,j)]=p
    return marks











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


def half_rails(half,rings,tol):
    rails=[]
    for ring in rings:
        matches=[]
        for edge in half.Edges:
            good=True
            for fraction in (.1,.3,.5,.7,.9):
                p=edge.PointAtNormalizedLength(fraction)
                ok,t=ring.ClosestPoint(p)
                if not ok or p.DistanceTo(ring.PointAt(t))>tol*5:
                    good=False
                    break
            if good:
                matches.append(edge.DuplicateCurve())
        joined=G.Curve.JoinCurves(matches,tol) if matches else []
        if not joined or len(joined)!=1 or joined[0].IsClosed:
            raise ValueError(u'Không nhận được hai biên mở của nửa mặt sau khi chia.')
        rails.append(joined[0])
    if len(rails)!=2:
        raise ValueError(u'Nửa mặt cần hai biên dọc để rebuild.')
    a,b=rails
    direct=a.PointAtStart.DistanceTo(b.PointAtStart)+a.PointAtEnd.DistanceTo(b.PointAtEnd)
    reverse=a.PointAtStart.DistanceTo(b.PointAtEnd)+a.PointAtEnd.DistanceTo(b.PointAtStart)
    if reverse<direct:
        b.Reverse()
    return rails


def half_end_cuts(half,rings,tol):
    edges=[]
    for edge in half.Edges:
        if edge.Valence!=G.EdgeAdjacency.Naked:
            continue
        p=edge.PointAtNormalizedLength(.5)
        on_ring=False
        for ring in rings:
            ok,t=ring.ClosestPoint(p)
            if ok and p.DistanceTo(ring.PointAt(t))<=tol*5:
                on_ring=True
                break
        if not on_ring:
            edges.append(edge.DuplicateCurve())
    cuts=G.Curve.JoinCurves(edges,tol) if edges else []
    if not cuts or len(cuts)!=2 or any(c.IsClosed for c in cuts):
        raise ValueError(u'Không nhận được hai giao tuyến chia nửa mặt.')
    return list(cuts)


def rebuild_half(half,rings,config,tol):
    rails=half_rails(half,rings,tol)
    if not config['RebuildTruoc']:
        return half.DuplicateBrep(),rails,0.0
    count,degree=rebuild_parameters(config)
    rebuilt=[]
    maximum=0.0
    for source in rails:
        curve=source.Rebuild(count,degree,True)
        if curve is None or not curve.IsValid or curve.IsClosed:
            raise ValueError(u'Rebuild không tạo được biên mở hợp lệ.')
        # Preserve split points exactly; adjacent parts share these seams.
        if not curve.SetStartPoint(source.PointAtStart) or not curve.SetEndPoint(source.PointAtEnd):
            raise ValueError(u'Không giữ được điểm chia khi rebuild.')
        maximum=max(maximum,curve_deviation(source,curve))
        rebuilt.append(curve)
    if maximum>max(tol*10,half.GetBoundingBox(True).Diagonal.Length*.0001):
        raise ValueError(u'Rebuild lệch biên %.4f; tăng số điểm rebuild.'%maximum)
    first,second=rebuilt
    if all(f.IsPlanar(tol) for f in half.Faces):
        boundary=G.Curve.JoinCurves([
            first,second,
            G.LineCurve(first.PointAtStart,second.PointAtStart),
            G.LineCurve(first.PointAtEnd,second.PointAtEnd)],tol)
        made=G.Brep.CreatePlanarBreps(boundary,tol) if boundary and len(boundary)==1 else None
    else:
        rebuilt_face=rebuild_trimmed_half(half,count,degree,tol)
        made=[rebuilt_face]
        rebuilt=half_rails(rebuilt_face,rings,tol)
        maximum=max(maximum,max(curve_deviation(a,b) for a,b in zip(rails,rebuilt)))
    if maximum>max(tol*10,half.GetBoundingBox(True).Diagonal.Length*.0001):
        raise ValueError(u'Rebuild nửa mặt lệch biên %.4f; tăng số điểm rebuild.'%maximum)
    if not made or len(made)!=1 or not made[0].IsValid:
        raise ValueError(u'Không dựng được nửa mặt từ hai biên rebuild.')
    if abs(area(made[0])-area(half))/area(half)>.01:
        raise ValueError(u'Dựng lại nửa mặt làm đổi diện tích quá 1%; tăng số điểm rebuild.')
    return made[0],rebuilt,maximum


def rebuild_trimmed_half(half,count,degree,tol):
    """Rebuild the split surface while preserving its original rulings and trims."""
    source=half.DuplicateBrep()
    source.Faces.ShrinkFaces()
    surfaces=[]
    for face in source.Faces:
        ns=face.UnderlyingSurface().ToNurbsSurface()
        if ns is None:
            raise ValueError(u'Không chuyển được nửa mặt sang NURBS để rebuild.')
        linear=[ns.Degree(i)==1 and (ns.Points.CountU if i==0 else ns.Points.CountV)==2 for i in (0,1)]
        if linear[1]:
            rebuilt=ns.Rebuild(degree,1,count,2)
        elif linear[0]:
            rebuilt=ns.Rebuild(1,degree,2,count)
        else:
            # Rebuild the short direction as straight rulings, with a shared
            # parameterization along the long direction of the source surface.
            along=0 if ns.Points.CountU>=ns.Points.CountV else 1
            rebuilt=(ns.Rebuild(degree,1,count,2) if along==0
                     else ns.Rebuild(1,degree,2,count))
        if rebuilt is None:
            raise ValueError(u'Rebuild nửa mặt NURBS thất bại.')
        borders=face.DuplicateFace(False).DuplicateNakedEdgeCurves(True,True)
        trimmed_parts=G.Brep.CutUpSurface(rebuilt,borders,True,tol)
        if not trimmed_parts:
            raise ValueError(u'Không khôi phục được biên cắt trên nửa mặt rebuild.')
        surfaces.extend(trimmed_parts)
    joined=G.Brep.JoinBreps(surfaces,tol)
    if not joined or len(joined)!=1 or not joined[0].IsValid:
        raise ValueError(u'Không ghép được các mặt rebuild trong cùng một nửa.')
    return joined[0]


def join_head_anchor(brep,cut,distance,tol):
    origin=cut.PointAtNormalizedLength(.5)
    ok,t=cut.ClosestPoint(origin)
    tangent=cut.TangentAt(t)
    directions=[]
    for face in brep.Faces:
        found,u,v=face.ClosestPoint(origin)
        if found and origin.DistanceTo(face.PointAt(u,v))<=tol*5:
            direction=G.Vector3d.CrossProduct(face.NormalAt(u,v),tangent)
            if direction.Unitize():
                directions.append(direction)
    for d in (distance,distance*1.5,distance*.75,distance*.5):
        for direction in directions:
            for sign in (1,-1):
                point=brep.ClosestPoint(origin+direction*(sign*d))
                if (point.IsValid and point.DistanceTo(origin)>tol*5
                        and point.DistanceTo(origin)<=d*2
                        and any(on_face(face,point,tol) for face in brep.Faces)):
                    return point
    raise ValueError(u'Không tìm được vị trí dấu + gần đầu nối; kiểm tra khoảng cách dấu.')


def join_mark_curves(piece,config,tol):
    anchor=piece['anchors'].get('_join_head')
    if anchor is None:
        raise ValueError(u'Thiếu điểm tham chiếu đầu nối cho '+piece['role'])
    size=float(config['DauNoiSize'])
    origin=G.Point3d(anchor.X,anchor.Y,0)
    obstacles=piece['holes']+piece['lines']+piece.get('dividers',[])
    offsets=[(0,0),(size,0),(-size,0),(0,size),(0,-size),
             (size,size),(size,-size),(-size,size),(-size,-size)]
    for factor in (1.0,.8,.6,.4):
        radius=size*factor/2.0
        for dx,dy in offsets:
            centre=origin+G.Vector3d(dx,dy,0)
            box=G.BoundingBox(centre-G.Vector3d(radius,radius,0),centre+G.Vector3d(radius,radius,0))
            if not bounds_fit(box,piece['brep'],tol,obstacles=obstacles):
                continue
            in_hole=False
            for hole in piece['holes']:
                ok,circle=hole.TryGetCircle(tol)
                if ok and centre.DistanceTo(circle.Center)<=circle.Radius+radius*math.sqrt(2)+tol:
                    in_hole=True
                    break
            if in_hole:
                continue
            piece['join_mark_center']=centre
            piece['join_mark_size']=size*factor
            return [G.LineCurve(centre-G.Vector3d(radius,0,0),centre+G.Vector3d(radius,0,0)),
                    G.LineCurve(centre-G.Vector3d(0,radius,0),centre+G.Vector3d(0,radius,0))]
    raise ValueError(u'Không đặt vừa dấu + trong '+piece['role']+u'; giảm kích thước dấu.')


def build_bottom_pieces(brep,roles,config,tol,cut_plane,frame,seams):
    bottom,lines,holes=make_bottom(brep,roles,config,tol)
    anchors,marks,dividers=bottom_annotations(
        brep,roles,bottom,cut_plane,config,tol,seams)
    # Preserve a known orientation of the horizontal source frame.
    outer,inner,base=bottom_borders(brep,roles,tol)
    bottom_frame=G.Plane(base.ClosestPoint(frame.Origin),frame.XAxis,frame.YAxis)
    bottom_halves=(split_with_curves(bottom.Faces[0],dividers,cut_plane,tol)
                   if config['TachDoiDay'] else [bottom])
    bottom_pieces=[]
    for i,part in enumerate(bottom_halves):
        face=part.Faces[0]
        part_lines=[c for mark in marks for c in clip_mark_to_face(face,mark,tol)]
        part_holes=[c for hole in holes for c in clip_mark_to_face(face,hole,tol)]
        part_dividers=[c for divider in dividers for c in clip_mark_to_face(face,divider,tol)]
        piece=flat_bottom_piece(
            part,i+1 if config['TachDoiDay'] else 0,
            part_lines,part_holes,part_dividers,bottom_frame,config['LatDay'],tol)
        if config['TaoDauNoi']:
            head=min(dividers,key=lambda c:G.Vector3d.Multiply(
                c.PointAtNormalizedLength(.5)-cut_plane.Origin,cut_plane.XAxis))
            point=join_head_anchor(part,head,config['DauNoiCachBien'],tol)
            point.Transform(G.Transform.PlaneToPlane(bottom_frame,G.Plane.WorldXY))
            if not config['LatDay']:
                point.Transform(G.Transform.Mirror(G.Point3d.Origin,G.Vector3d.XAxis))
            piece['anchors']['_join_head']=point
        bottom_pieces.append(piece)
    if not config['TachDoiDay'] and config['TaoChu']:
        bottom_pieces[0]['anchors'].update(bottom_half_marks(
            bottom,cut_plane,bottom_frame,config['LatDay'],tol,dividers))
    return bottom_pieces


def straighten_inner_ends(piece,tol):
    """Replace only the two flattened end seams with endpoint chords."""
    original=piece['brep']
    borders=G.Curve.JoinCurves(original.DuplicateNakedEdgeCurves(True,True),tol)
    if not borders or len(borders)!=1 or not borders[0].IsClosed:
        raise ValueError(u'Thành trong cần một biên kín để nắn hai đầu nối.')
    border=borders[0]
    cuts=piece['end_cuts']
    # Do not trim/rebuild an already straight end. Re-splitting at identical
    # end parameters can create degenerate spans at the closed curve's seam.
    straight=[G.LineCurve(c.PointAtStart,c.PointAtEnd) for c in cuts]
    if all(curve_deviation(a,b)<=max(1e-7,tol*1e-5) for a,b in zip(cuts,straight)):
        reference=piece['cut_edges'][0].PointAtNormalizedLength(.5)
        piece['layout_reference']=original.DuplicateBrep()
        piece['layout_cut_reference']=piece['cut_edges'][0].DuplicateCurve()
        piece['end_cuts']=straight
        piece['cut_edges']=[min(straight,key=lambda c:c.PointAtNormalizedLength(.5).DistanceTo(reference)).DuplicateCurve()]
        piece['straighten_max_deviation']=0.0
        piece['straighten_area_delta']=0.0
        piece['straightened_ends']=True
        return
    parameters=[]
    chords=[]
    for cut in cuts:
        points=[]
        for point in (cut.PointAtStart,cut.PointAtEnd):
            ok,t=border.ClosestPoint(point)
            if not ok or point.DistanceTo(border.PointAt(t))>tol*10:
                raise ValueError(u'Mất đầu mút cạnh nối thành trong trên biên trải.')
            parameters.append(t)
            points.append(border.PointAt(t))
        chords.append(G.LineCurve(points[0],points[1]))
    # Include the closed curve's own seam as an interval boundary. Splitting
    # only at the four end points can wrap an end together with a long rail
    # when an end point coincides with Domain.Min/Max.
    parameters=sorted(set([border.Domain.Min,border.Domain.Max]+parameters))
    epsilon=max(abs(border.Domain.Length)*1e-10,1e-10)
    segments=[]
    for a,b in zip(parameters,parameters[1:]):
        if b-a<=epsilon:
            continue
        segment=border.Trim(a,b)
        if segment is None:
            if (b-a<abs(border.Domain.Length)*.001
                    and border.PointAt(a).DistanceTo(border.PointAt(b))<tol*.1):
                continue
            raise ValueError(u'Không tách được đoạn biên thành trong tại %g / %g.'%(a,b))
        segments.append(segment)
    kept=[]
    for segment in segments or []:
        is_end=False
        for cut in cuts:
            matches=True
            for fraction in (.1,.5,.9):
                p=segment.PointAtNormalizedLength(fraction)
                ok,t=cut.ClosestPoint(p)
                if not ok or p.DistanceTo(cut.PointAt(t))>tol*10:
                    matches=False
                    break
            if matches:
                is_end=True
                break
        if not is_end:
            kept.append(segment)
    boundary=G.Curve.JoinCurves(kept+chords,tol)
    if not boundary or len(boundary)!=1 or not boundary[0].IsClosed:
        raise ValueError(u'Không khép kín được biên thành trong sau khi nắn đầu nối.')
    made=G.Brep.CreatePlanarBreps(boundary,tol)
    if not made or len(made)!=1 or not made[0].IsValid:
        raise ValueError(u'Không dựng được SRF thành trong có hai đầu nối thẳng.')
    reference=piece['cut_edges'][0].PointAtNormalizedLength(.5)
    piece['layout_reference']=original.DuplicateBrep()
    piece['layout_cut_reference']=piece['cut_edges'][0].DuplicateCurve()
    piece['straighten_max_deviation']=max(curve_deviation(a,b) for a,b in zip(cuts,chords))
    piece['straighten_area_delta']=area(made[0])-area(original)
    piece['brep']=made[0]
    piece['end_cuts']=chords
    piece['cut_edges']=[min(chords,key=lambda c:c.PointAtNormalizedLength(.5).DistanceTo(reference)).DuplicateCurve()]
    piece['unroll_area_error']=abs(area(made[0])-piece['source_area'])/piece['source_area']
    piece['approximate']=piece['unroll_area_error']>.01
    piece['straightened_ends']=True


def build_set(brep,config,tol,cut_plane,frame,source_halves):
    roles=classify(brep,tol)
    pieces=[]
    maximum=0.0
    for role in ROLES:
        halves=source_halves[role]
        rings=face_rings(brep,roles[role],tol)
        source_guide=(shared_loop(brep,roles['LED'],roles['DAI']) if role=='LED' else
                      shared_loop(brep,roles['TREN'],roles['NGOAI']) if role=='TREN' else None)
        for i,original_half in enumerate(halves):
            try:
                half,rails,deviation=rebuild_half(original_half,rings,config,tol)
            except Exception as error:
                raise ValueError(u'%s.%s: %s'%(role,i+1,error))
            maximum=max(maximum,deviation)
            guide=None
            if source_guide is not None:
                def distance(rail):
                    p=rail.PointAtNormalizedLength(.5)
                    ok,t=source_guide.ClosestPoint(p)
                    return p.DistanceTo(source_guide.PointAt(t)) if ok else 1e100
                guide=min(rails,key=distance)
            anchors=(top_anchors(half,guide,frame,tol) if role=='TREN' else
                     half_anchors(half,guide,tol) if guide is not None else {})
            cuts=half_end_cuts(half,rings,tol)
            if any(abs(cut_plane.DistanceTo(c.PointAtNormalizedLength(j/64.0)))>tol*5
                   for c in cuts for j in range(65)):
                raise ValueError(u'%s.%s: rebuild làm lệch mặt phẳng cắt chung.'%(role,i+1))
            cut=None
            if role in ('TRONG','NGOAI'):
                cut=max(cuts,key=lambda c:G.Vector3d.Multiply(
                    c.PointAtNormalizedLength(.5)-cut_plane.Origin,cut_plane.XAxis))
                anchors.update(
                    _cut_a=G.Point3d(cut.PointAtStart),
                    _cut_b=G.Point3d(cut.PointAtEnd),
                    _cut_m=G.Point3d(cut.PointAtNormalizedLength(.5)))
            if config['TaoDauNoi']:
                head=min(cuts,key=lambda c:G.Vector3d.Multiply(
                    c.PointAtNormalizedLength(.5)-cut_plane.Origin,cut_plane.XAxis))
                anchors['_join_head']=join_head_anchor(half,head,config['DauNoiCachBien'],tol)

            piece=unroll_piece(half,role,i+1,[],[],tol,anchors,cuts,
                               allow_approximate=config['ChoPhepGanDung'])
            flat_cuts=piece.pop('dividers')
            piece['end_cuts']=flat_cuts
            piece['original_source_area']=area(original_half)
            piece['rebuild_deviation']=deviation
            if cut is not None:
                reference=piece['anchors']['_cut_m']
                piece['cut_edges']=[min(flat_cuts,key=lambda c:c.PointAtNormalizedLength(.5).DistanceTo(reference)).DuplicateCurve()]
            if role=='TRONG':
                straighten_inner_ends(piece,tol)
                if piece['approximate'] and not config['ChoPhepGanDung']:
                    raise ValueError(u'Thành trong sau nắn đầu cần cho phép trải gần đúng.')
            if piece['approximate']:
                print(u'CẢNH BÁO: %s.%s trải gần đúng, lệch diện tích %.3f%%; kiểm tra trước khi cắt.'
                      %(role,i+1,piece['unroll_area_error']*100.0))
            piece['source_half_x']=frame_point(
                frame,G.AreaMassProperties.Compute(half).Centroid).X

            if guide is not None:
                align_source_frame(piece,anchors,frame,tol,preserve_handedness=role in ('LED','TREN'))
            if role=='LED':
                piece['backside']=False
            pieces.append(piece)

    pieces[0:0]=build_bottom_pieces(brep,roles,config,tol,cut_plane,frame,source_halves['_seams'])
    if config['RebuildTruoc']:
        print(u'Đã chia khối gốc, rebuild 10 nửa mặt rồi trải; sai lệch biên lấy mẫu lớn nhất %.4f.'%maximum)
    return dict(pieces=pieces,roles=roles,rebuild_deviation=maximum)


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
            box.Union(p.get('layout_reference',p['brep']).GetBoundingBox(True))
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
            position=0.0
            for p in group:
                transform_piece(p,G.Transform.Rotation(
                    math.pi/2,G.Vector3d.ZAxis,G.Point3d.Origin))
                box=p['brep'].GetBoundingBox(True)
                transform_piece(p,G.Transform.Translation(-box.Min.X,position-box.Min.Y,0))
                position+=box.Max.Y-box.Min.Y+gap

        if role in ('LED','TREN') and len(group)==2:
            a,b=group
            vector=a['anchors']['b']-a['anchors']['a']
            normal=G.Vector3d(vector.Y,-vector.X,0)
            ca=G.AreaMassProperties.Compute(a['brep']).Centroid
            cb=G.AreaMassProperties.Compute(b['brep']).Centroid
            if normal.Length<=sc.doc.ModelAbsoluteTolerance or not normal.Unitize():
                # A closed guide may return coincident endpoint anchors.
                normal=G.Vector3d(ca.X-cb.X,ca.Y-cb.Y,0)
                if normal.Length<=sc.doc.ModelAbsoluteTolerance or not normal.Unitize():
                    normal=G.Vector3d.XAxis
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
                # Conservative finite fallback: separate the full bounding boxes
                # along the same direction; no rotation, reflection or deformation.
                def interval(piece):
                    values=[G.Vector3d.Multiply(c-G.Point3d.Origin,normal)
                            for c in piece['brep'].GetBoundingBox(True).GetCorners()]
                    return min(values),max(values)
                amin,amax=interval(a)
                bmin,bmax=interval(b)
                clearance=max(gap,sc.doc.ModelAbsoluteTolerance*10)
                distance=max(0.0,bmax-amin+clearance)
                transform_piece(a,G.Transform.Translation(normal*distance/2.0))
                transform_piece(b,G.Transform.Translation(-normal*distance/2.0))
                if interval(a)[0]-interval(b)[1]<clearance-sc.doc.ModelAbsoluteTolerance:
                    raise ValueError(u'Không tách được khoảng cách hai nửa dải '+role)


        box=bounds(group)
        move=G.Transform.Translation(x-box.Min.X,-box.Min.Y,0)
        for p in group:
            transform_piece(p,move)
        x+=box.Max.X-box.Min.X+gap

    x+=config['KheNhomTon']-gap
    tol=sc.doc.ModelAbsoluteTolerance
    for role in ('TRONG','NGOAI'):
        group=[p for p in result['pieces'] if p['role']==role]
        reserved_width=None
        if role=='TRONG':
            reference_box=G.BoundingBox.Empty
            for p in group:
                ref=dict(brep=p['layout_reference'].DuplicateBrep(),
                         cut_edges=[p['layout_cut_reference'].DuplicateCurve()],
                         lines=[],holes=[],anchors={},half=p['half'])
                orient_cut_horizontal(ref,ref['half']==2,tol)
                edge=ref['cut_edges'][0]
                left=min(edge.PointAtStart.X,edge.PointAtEnd.X)
                box=ref['brep'].GetBoundingBox(True)
                dy=-box.Max.Y if ref['half']==1 else gap-box.Min.Y
                transform_piece(ref,G.Transform.Translation(-left,dy,0))
                reference_box.Union(ref['brep'].GetBoundingBox(True))
            reserved_width=reference_box.Max.X-reference_box.Min.X
        for p in group:
            orient_cut_horizontal(p,p['half']==2,tol)
            if role=='TRONG':
                transform_piece(p,G.Transform.Mirror(G.Point3d.Origin,G.Vector3d.XAxis))
                p['backside']=not p.get('backside',False)
            edge=p['cut_edges'][0]
            left=min(edge.PointAtStart.X,edge.PointAtEnd.X)
            box=p['brep'].GetBoundingBox(True)
            dy=-box.Max.Y if p['half']==1 else gap-box.Min.Y
            transform_piece(p,G.Transform.Translation(-left,dy,0))

        box=bounds(group)
        for p in group:
            transform_piece(p,G.Transform.Translation(
                x-box.Min.X,-box.Min.Y,0))
        x+=(reserved_width if reserved_width is not None else box.Max.X-box.Min.X)+gap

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
    letter=dict(DAY='D',DAI='V',LED='L',NGOAI='N',TRONG='T',TREN='M').get(role,'')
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
                          unroll_area_error=p.get('unroll_area_error',0.0),
                          rebuild_deviation=p.get('rebuild_deviation',0.0),
                          straightened_ends=p.get('straightened_ends',False),
                          straighten_max_deviation=p.get('straighten_max_deviation',0.0))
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
                    add_geometry(c,'LayerLine','BIEN_DAI_18')
                for c in p.get('dividers',[]):
                    add_geometry(c,'LayerLine','CHIA_NUA')
                for c in p['holes']:
                    add_geometry(c,'LayerLo','LO')
                if config['GiuSrf']:
                    add_geometry(p['brep'],'LayerCat','SRF')

                if config['TaoDauNoi']:
                    mark=join_mark_curves(p,config,tol)
                    mark_box=G.BoundingBox.Empty
                    for curve in mark:
                        add_geometry(curve,'LayerLine','DAU_NOI')
                        mark_box.Union(curve.GetBoundingBox(True))
                    mark_box.Inflate(1.0)
                    text_avoid.append(mark_box)

                if config['TaoChu']:
                    text_region[0]=None
                    if p['role']=='DAY' and p['half']==0:
                        for half in (1,2):
                            points=[v for k,v in sorted(p['anchors'].items()) if k.startswith('h%s_'%half)]
                            add_geometry(label_piece(
                                p,code+'.'+str(half)+config['HauTo'],config,tol,
                                preferred=points,height_override=config['ChuDai'],avoid=text_avoid),
                                'LayerChu','CHU_NUA_'+str(half))
                    add_geometry(
                        label_piece(p,label,config,tol,avoid=text_avoid),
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
            self.Title=u'MH — Bóc khối Voronoi 2.10'
            self.Resizable=False
            self.Padding=D.Padding(12)
            self.controls={}
            layout=F.DynamicLayout()
            layout.Spacing=D.Size(8,5)

            def number(label,key,digits=1):
                n=F.NumericStepper()
                n.MinValue=1 if digits==0 else .01
                n.MaxValue=(500 if key=='ChiaLo'
                            else 1000 if key=='RebuildDiem'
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
                Text=u'Chia khối gốc → rebuild từng nửa → trải mặt.\nĐáy phẳng lấy theo hai mép thành.'))
            number(u'STT bắt đầu','BatDau',0)
            t=F.TextBox(Text=config['HauTo'])
            self.controls['HauTo']=t
            layout.AddRow(F.Label(Text=u'Hậu tố mã'),t)

            check(u'Rebuild từng nửa sau khi chia khối gốc','RebuildTruoc')
            number(u'Số điểm điều khiển rebuild','RebuildDiem',0)
            number(u'Bậc đường biên rebuild','RebuildBac',0)
            check(u'Cho phép trải gần đúng (báo sai lệch khi vượt 1%)','ChoPhepGanDung')
            layout.AddRow(F.Label(Text=u'Đáy phẳng: chiếu mép dưới thành ngoài và thành trong.'))
            check(u'Tách đáy thành hai nửa theo điểm chia khối','TachDoiDay')
            check(u'Lật đáy D sang mặt đánh dấu để hàn','LatDay')
            check(u'Tạo lỗ khoét đáy','TaoKhoet')
            number(u'Tâm lỗ khoét cách biên trong','KhoetCachBien')
            number(u'Bán kính lỗ khoét đáy','BanKinhKhoet')
            check(u'Tạo lỗ vít','TaoLo')
            number(u'Lỗ vít cách biên trong đáy','LoCachBien')
            number(u'Đường kính lỗ vít','DuongKinhLo')
            number(u'Số đoạn chia vòng lỗ','ChiaLo',0)
            check(u'Đánh mã chi tiết','TaoChu')
            check(u'Dấu + tại một đầu nối mỗi chi tiết','TaoDauNoi')
            number(u'Rộng dấu +','DauNoiSize')
            number(u'Dấu + cách đầu nối','DauNoiCachBien')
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

            for key,label in (
                    ('LayerCat',u'Layer biên cắt'),
                    ('LayerLine',u'Layer nét đánh dấu'),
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
            scroll.Width=560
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
    go.SetCommandPrompt(u'Chọn khối Voronoi hoặc các mặt gốc đã tách; Enter xác nhận')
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


def join_selected_faces(objects,tol):
    # Join selected loose source faces in memory; preserve the Rhino document.
    loose=[o for o in objects if isinstance(o.Geometry,G.Brep) and o.Geometry.Faces.Count==1]
    if len(loose)<2:
        return objects
    joined=G.Brep.JoinBreps([o.Geometry.DuplicateBrep() for o in loose],tol)
    if not joined or any(b.Faces.Count!=5 for b in joined):
        return objects
    class ModuleInput(object):
        def __init__(self,geometry):
            self.Geometry=geometry
            self.Id=','.join(str(o.Id) for o in loose)
    print(u'Đã ghép các mặt được chọn thành %s khối trong bộ nhớ.'%len(joined))
    return [o for o in objects if o not in loose]+[ModuleInput(b) for b in joined]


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
    objects=join_selected_faces(objects,tol)
    for i,obj in enumerate(objects):
        Rhino.RhinoApp.SetCommandPrompt(
            u'Đang bóc khối {0}/{1}...'.format(i+1,len(objects)))
        if sc.escape_test(False):
            return
        try:
            brep=(obj.Geometry.ToBrep()
                  if isinstance(obj.Geometry,G.Extrusion)
                  else obj.Geometry.DuplicateBrep())

            # Classify and split the untouched source before rebuilding any curves.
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
