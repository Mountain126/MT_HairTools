# -*- coding: utf-8 -*-
"""Plugin node mtHairFollow: Curve sinh ra từ Generate Curves bám theo Guide theo thời gian thực.

Mỗi lần Generate tạo một node mtHairFollow. Node giữ dữ liệu của từng Curve (gốc, pháp
tuyến tại gốc, hệ số độ dài, các Guide gần nhất và trọng số), nhận Guide (worldSpace) và
Proxy (worldMesh), rồi xuất curve vào `create` của từng curve shape:

    guideShape.worldSpace[0] -> mtHairFollow.inGuides[k]
    proxyShape.worldMesh[0]  -> mtHairFollow.inProxy
    mtHairFollow.outCurves[i] -> hairCurveShape.create

Chỉnh Guide thì các Curve gắn với Guide đó được tính lại ngay. Curve vẫn chỉnh riêng được:
dời CV của curve shape có input thì Maya lưu độ lệch vào controlPoints (tweak) và cộng
lên trên curve do node xuất ra, nên Guide đổi thì Curve vẫn giữ phần đã chỉnh tay.

Node chỉ tính lại những Curve có Guide vừa đổi (so dữ liệu với bản đã lưu trong bộ nhớ),
không dựa vào setDependentsDirty nên chạy đúng cả khi bật Evaluation Manager.

Số CV của từng Curve đổi riêng được qua mảng curveSamples (0 hoặc thiếu phần tử: dùng
sampleCount chung). Chỉ đổi curveSamples thì node chỉ tính lại các Curve có số CV vừa đổi.

Sóng và xoắn (bản 1.2): đường trộn từ Guide là trục giữa, node cộng thêm độ lệch lượn sóng
(waveAmplitude, waveCount) và quấn lò xo (curlRadius, curlTurns) quanh trục, theo hệ trục
trượt dọc curve nên Curve cong tới đâu sóng theo tới đó. Mỗi Curve lệch pha, biên độ, tần
số và mặt phẳng sóng một chút (styleRandom), lấy ngẫu nhiên theo toạ độ gốc nên mở lại
scene hay Duplicate vẫn ra đúng dáng cũ. keepLength co trục lại để sợi giữ độ dài thật.
Số điểm của Curve do phía Python tăng lên (curveSamples) cho đủ thể hiện sóng.

Thông số sóng, xoắn riêng từng Curve (bản 1.3): mảng curveStyles, mỗi Curve STYLE_STRIDE
phần tử theo thứ tự của STYLE_ORDER. Phần tử âm hoặc thiếu thì Curve dùng attr chung của
node. Node chỉ tính lại những Curve có thông số sau khi gộp thay đổi.

Clump (bản 1.4): Curve chụm thành lọn theo Guide có trọng số lớn nhất của nó. Các Curve cùng
Guide chính chia thành clumpCount lọn: 1 lọn thì chụm vào chính Guide, nhiều lọn thì mỗi
lọn chụm vào một Curve làm tâm (chọn bằng k-medoids trên gốc, bắt đầu từ Curve gần gốc
Guide nhất). Curve kéo về đường tâm theo
clumpAmount, gốc đứng yên, càng gần ngọn càng sát. Clump làm trên trục trước khi cộng
sóng, xoắn.
Dùng Python API 2.0, chạy được cả Python 2.7 lẫn 3.x.
"""
from __future__ import division

import math

import maya.api.OpenMaya as om


NODE_NAME = 'mtHairFollow'
# Dải typeId dùng nội bộ (0x00000 - 0x7ffff), MT_GuideDots dùng 0x0007F1A1
NODE_ID = 0x0007F1A2
VERSION = '1.4'

# Thông số sóng, xoắn, clump của mỗi Curve trong curveStyles (cùng thứ tự với attr chung)
STYLE_ORDER = ('waveAmplitude', 'waveCount', 'curlRadius', 'curlTurns', 'styleRandom',
               'rootFade', 'keepLength', 'clumpAmount', 'clumpCount')
STYLE_STRIDE = len(STYLE_ORDER)
# Vị trí thông số clump trong tuple style đã gộp
CLUMP_AMOUNT, CLUMP_COUNT = 7, 8
MAX_CLUMP_COUNT = 50
# Số vòng k-medoids khi chia lọn
CLUMP_ITERATIONS = 4

# Kiểm tra Curve chìm vào Proxy: số mẫu giữa hai điểm liền nhau và số lần nâng điểm tối đa
REFINE_SAMPLES = 4
REFINE_ITERATIONS = 4
# Tổng số mẫu kiểm tra trên cả curve khi curve có nhiều điểm (mỗi đoạn ít nhất 1 mẫu)
REFINE_BUDGET = 12

# Giữ độ dài khi có sóng, xoắn: trục co lại không ngắn hơn tỉ lệ này
MIN_AXIS_SCALE = 0.2
# Mức thay đổi tối đa theo styleRandom = 1: biên độ +-50%, tần số +-30%
RANDOM_AMPLITUDE = 0.5
RANDOM_FREQUENCY = 0.3


def maya_useNewAPI():
    """Báo cho Maya biết plugin dùng Python API 2.0."""
    pass


# ---------------------------------------------------------------------------
# Hình học
# ---------------------------------------------------------------------------

def _safe_orthogonal(direction, normal):
    """Thành phần của direction vuông góc với normal; suy biến thì lấy một trục bất kỳ."""
    vec = direction - normal * (direction * normal)
    if vec.length() < 1e-6:
        fallback = om.MVector(1, 0, 0)
        if abs(normal * fallback) > 0.99:
            fallback = om.MVector(0, 1, 0)
        vec = fallback - normal * (fallback * normal)
    return vec.normal()


def _frame_matrix(x_axis, y_axis, origin):
    z_axis = (x_axis ^ y_axis).normal()
    return om.MMatrix([x_axis.x, x_axis.y, x_axis.z, 0.0,
                       y_axis.x, y_axis.y, y_axis.z, 0.0,
                       z_axis.x, z_axis.y, z_axis.z, 0.0,
                       origin.x, origin.y, origin.z, 1.0])


class _Surface(object):
    """Tra điểm gần nhất trên Proxy bằng MMeshIntersector.

    Dữ liệu worldMesh đã ở toạ độ thế giới nên dùng ma trận đơn vị. Mesh được chép ra
    vùng nhớ riêng vì dữ liệu trong datablock có thể bị giải phóng sau compute.
    """

    def __init__(self, mesh_obj):
        self.data = om.MFnMeshData().create()
        self.mesh = om.MFnMesh().copy(mesh_obj, self.data)
        self.intersector = om.MMeshIntersector()
        self.intersector.create(self.mesh, om.MMatrix())

    def closest(self, point):
        hit = self.intersector.getClosestPoint(point)
        normal = om.MVector(hit.normal)
        if normal.length() > 1e-12:
            normal.normalize()
        return om.MPoint(hit.point), normal


def _mesh_key(mesh_obj):
    """Khoá nhận biết Proxy đã đổi: số đỉnh, số face và tổng có trọng số của toạ độ."""
    fn = om.MFnMesh(mesh_obj)
    total = 0.0
    for index, p in enumerate(fn.getPoints()):
        total += (p.x + p.y * 1.31 + p.z * 1.73) * (1.0 + (index % 97) * 0.01)
    return (fn.numVertices, fn.numPolygons, round(total, 9))


def _curve_key(fn):
    """Khoá nhận biết Guide đã đổi: toạ độ mọi CV."""
    key = []
    for p in fn.cvPositions():
        key.extend((p.x, p.y, p.z))
    return tuple(key)


def _guide_sample(fn, surface, count):
    """Gốc, hướng tiếp tuyến và count điểm cách đều theo độ dài của Guide, trong hệ trục
    riêng của Guide (Y theo pháp tuyến Proxy tại gốc, X hướng về ngọn). 'world' là chính
    các điểm đó ở toạ độ thế giới (đường tâm khi Curve chụm vào Guide)."""
    length = fn.length()
    if length < 1e-6:
        return None
    root = fn.cvPosition(0)
    tip = fn.getPointAtParam(fn.findParamFromLength(length))
    if surface is not None:
        normal = surface.closest(root)[1]
    else:
        normal = om.MVector(0, 0, 0)
    if normal.length() < 1e-6:
        # Không có Proxy: lấy hướng đoạn đầu của Guide làm pháp tuyến
        normal = fn.getPointAtParam(fn.findParamFromLength(length * 0.05)) - root
        if normal.length() < 1e-9:
            normal = om.MVector(0, 1, 0)
        normal.normalize()
    x_axis = _safe_orthogonal(tip - root, normal)
    inverse = _frame_matrix(x_axis, normal, root).inverse()
    local = []
    world = []
    for k in range(count):
        fraction = k / float(count - 1)
        param = fn.findParamFromLength(length * fraction)
        point = fn.getPointAtParam(param)
        world.append(om.MPoint(point))
        local.append(om.MVector(point * inverse))
    return {'tangent': x_axis, 'local': local, 'world': world}


def _ep_curve(points):
    """Curve degree 3 đi qua các điểm (tham số đều: điểm k ở tham số k).

    Trả về (MFnNurbsCurve, data): phải giữ data còn sống, data bị thu hồi thì curve hỏng.
    """
    data = om.MFnNurbsCurveData().create()
    fn = om.MFnNurbsCurve()
    point_array = om.MPointArray()
    for p in points:
        point_array.append(p)
    fn.createWithEditPoints(point_array, 3, om.MFnNurbsCurve.kOpen, False, False, True, data)
    return fn, data


def _push_out(points, surface, offset):
    """Điểm sau gốc nằm trong Proxy thì đẩy ra ngoài bề mặt một khoảng offset.
    Trả về độ cao của từng điểm so với bề mặt (sau khi đẩy), gốc là 0."""
    heights = [0.0]
    for k in range(1, len(points)):
        closest, normal = surface.closest(points[k])
        height = (points[k] - closest) * normal
        if height < offset * 0.5:
            points[k] = closest + normal * offset
            height = offset
        heights.append(height)
    return heights


def fit_outside(points, surface, offset, iterations=REFINE_ITERATIONS):
    """Dựng curve đi qua points, giữ cả đoạn giữa các điểm nằm ngoài Proxy.

    Lấy mẫu từng đoạn giữa hai điểm; mẫu nào chìm thì nâng hai điểm hai đầu đoạn (trừ gốc)
    theo pháp tuyến, chia theo vị trí mẫu trong đoạn, rồi dựng lại.
    Chỉ kiểm tra đoạn có đầu mút cách bề mặt chưa tới độ dài đoạn (đoạn ở xa không thể
    chìm), curve càng nhiều điểm thì mỗi đoạn lấy càng ít mẫu (tổng khoảng REFINE_BUDGET).
    Trả về MObject dữ liệu curve (MFnNurbsCurveData).
    """
    points = list(points)
    if surface is None:
        return _ep_curve(points)[1]
    heights = _push_out(points, surface, offset)
    spans = len(points) - 1
    samples = min(REFINE_SAMPLES, max(1, int(math.ceil(REFINE_BUDGET / float(max(spans, 1))))))
    # Điểm chỉ bị nâng lên (ra xa bề mặt) nên đoạn đã xa từ đầu thì không phải xét lại
    check = [span for span in range(spans)
             if min(heights[span], heights[span + 1])
             < (points[span + 1] - points[span]).length() + offset]
    fn, data = _ep_curve(points)
    for _ in range(iterations):
        if not check:
            break
        lifts = [om.MVector(0, 0, 0) for _ in points]
        moved = False
        for span in check:
            for j in range(1, samples + 1):
                t = j / float(samples + 1)
                sample = fn.getPointAtParam(span + t, om.MSpace.kObject)
                closest, normal = surface.closest(sample)
                depth = offset * 0.5 - (sample - closest) * normal
                if depth <= 0.0:
                    continue
                moved = True
                # Gốc phải nằm yên trên bề mặt: đoạn đầu dồn hết cho điểm thứ hai
                share = (1.0 - t, t) if span > 0 else (0.0, 1.0)
                for index, part in ((span, share[0]), (span + 1, share[1])):
                    lift = normal * (depth * part * 1.5)
                    if lift.length() > lifts[index].length():
                        lifts[index] = lift
        if not moved:
            break
        for index in range(1, len(points)):
            points[index] += lifts[index]
        fn, data = _ep_curve(points)
    return data


def strand_points(root, normal, binds, guides, count, scale):
    """Các điểm (world) của một Curve mọc tại root, dáng trộn từ các Guide đã gắn.

    binds: danh sách (chỉ số Guide, trọng số). guides: {chỉ số Guide: {số điểm: mẫu}}.
    Guide không còn (bị xoá, chưa nối) thì bỏ qua và chia lại trọng số cho các Guide còn
    lại. Không còn Guide nào thì trả về None.
    """
    tangent = om.MVector(0, 0, 0)
    local = [om.MVector(0, 0, 0) for _ in range(count)]
    total = 0.0
    for index, weight in binds:
        guide = guides.get(index, {}).get(count)
        if guide is None or weight <= 0.0:
            continue
        total += weight
        tangent += guide['tangent'] * weight
        guide_local = guide['local']
        for k in range(count):
            local[k] += guide_local[k] * weight
    if total <= 0.0:
        return None
    factor = scale / total
    matrix = _frame_matrix(_safe_orthogonal(tangent, normal), normal, root)
    return [om.MPoint(vec * factor) * matrix for vec in local]


def straight_points(root, normal, length, count):
    step = length / float(count - 1)
    return [root + normal * (step * k) for k in range(count)]


# ---------------------------------------------------------------------------
# Sóng và xoắn
# ---------------------------------------------------------------------------

def _hash01(point, salt):
    """Số giả ngẫu nhiên 0..1 cố định theo toạ độ gốc (cùng gốc thì cùng số, mọi phiên bản)."""
    value = math.sin(point.x * 12.9898 + point.y * 78.233 + point.z * 37.719
                     + salt * 17.131) * 43758.5453
    return value - math.floor(value)


def _smoothstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


def _perpendicular(vec, tangent):
    """Thành phần của vec vuông góc với tangent, None nếu gần như song song."""
    result = vec - tangent * (vec * tangent)
    if result.length() < 0.1 * max(vec.length(), 1e-9):
        return None
    return result.normal()


def strand_frames(points, normal):
    """Tiếp tuyến và hai trục u, v vuông góc với nó tại từng điểm.

    u bắt đầu theo pháp tuyến Proxy (gốc mọc gần theo pháp tuyến thì lấy hướng về ngọn),
    rồi trượt dọc curve (parallel transport) nên không bị lật ở đoạn cong.
    """
    count = len(points)
    tangents = []
    for k in range(count):
        vec = points[min(k + 1, count - 1)] - points[max(k - 1, 0)]
        if vec.length() < 1e-9:
            vec = om.MVector(tangents[-1]) if tangents else om.MVector(normal)
        tangents.append(vec.normal())
    u = None
    for candidate in (normal, points[-1] - points[0], om.MVector(1, 0, 0), om.MVector(0, 1, 0)):
        u = _perpendicular(om.MVector(candidate), tangents[0])
        if u is not None:
            break
    us, vs = [], []
    for k in range(count):
        if k:
            u = _perpendicular(u, tangents[k])
            if u is None:
                u = us[-1]
        us.append(u)
        vs.append((tangents[k] ^ u).normal())
    return tangents, us, vs


def _axis_scale(axis_steps, offset_steps, length):
    """Hệ số co trục s để đường sau khi cộng sóng dài đúng length.

    Độ dài đoạn k: |s * a_k + b_k| = sqrt(s²|a|² + 2s(a.b) + |b|²), giải bằng Newton.
    """
    terms = [(a * a, a * b, b * b) for a, b in zip(axis_steps, offset_steps)]

    def total(s):
        return sum(math.sqrt(max(s * s * aa + 2.0 * s * ab + bb, 0.0)) for aa, ab, bb in terms)

    if total(MIN_AXIS_SCALE) >= length:
        return MIN_AXIS_SCALE
    s = 1.0
    for _ in range(8):
        value, slope = 0.0, 0.0
        for aa, ab, bb in terms:
            d = math.sqrt(max(s * s * aa + 2.0 * s * ab + bb, 1e-18))
            value += d
            slope += (s * aa + ab) / d
        if slope <= 1e-12:
            break
        step = (value - length) / slope
        s = min(1.0, max(MIN_AXIS_SCALE, s - step))
        if abs(step) < 1e-6:
            break
    return s


def styled_points(points, normal, style):
    """Cộng sóng và xoắn lên các điểm của Curve (points[0] là gốc, giữ nguyên).

    style: (biên độ sóng, số sóng, bán kính xoắn, số vòng, độ ngẫu nhiên 0..1,
    đoạn gốc không lượn 0..1, giữ độ dài). Biên độ và bán kính tính bằng đơn vị scene,
    số sóng và số vòng tính trên cả Curve.
    """
    wave_amp, wave_count, curl_radius, curl_turns, randomness, fade, keep = style[:7]
    if (wave_amp <= 0.0 or wave_count <= 0.0) and (curl_radius <= 0.0 or curl_turns <= 0.0):
        return points
    count = len(points)
    if count < 3:
        return points
    root = points[0]
    axis_steps = [points[k + 1] - points[k] for k in range(count - 1)]
    lengths = [0.0]
    for step in axis_steps:
        lengths.append(lengths[-1] + step.length())
    length = lengths[-1]
    if length < 1e-9:
        return points
    _, us, vs = strand_frames(points, normal)

    # Mỗi Curve một bộ số ngẫu nhiên riêng, theo toạ độ gốc
    amp_scale = 1.0 + randomness * RANDOM_AMPLITUDE * (2.0 * _hash01(root, 1) - 1.0)
    freq_scale = 1.0 + randomness * RANDOM_FREQUENCY * (2.0 * _hash01(root, 2) - 1.0)
    phase = 2.0 * math.pi * randomness * _hash01(root, 3)
    # Mặt phẳng sóng: mặc định sang ngang (v, song song bề mặt), ngẫu nhiên xoay quanh trục
    angle = 0.5 * math.pi + math.pi * randomness * (_hash01(root, 4) - 0.5)
    wave_on = wave_amp > 0.0 and wave_count > 0.0
    curl_on = curl_radius > 0.0 and curl_turns > 0.0

    offsets = []
    for k in range(count):
        t = lengths[k] / length
        weight = _smoothstep(t / fade) if fade > 1e-6 else 1.0
        offset = om.MVector(0, 0, 0)
        if weight > 0.0 and wave_on:
            a = 2.0 * math.pi * wave_count * freq_scale * t + phase
            direction = us[k] * math.cos(angle) + vs[k] * math.sin(angle)
            offset += direction * (wave_amp * amp_scale * weight * math.sin(a))
        if weight > 0.0 and curl_on:
            a = 2.0 * math.pi * curl_turns * freq_scale * t + phase
            offset += (us[k] * math.cos(a) + vs[k] * math.sin(a)) * (
                curl_radius * amp_scale * weight)
        offsets.append(offset)

    scale = 1.0
    if keep:
        offset_steps = [offsets[k + 1] - offsets[k] for k in range(count - 1)]
        scale = _axis_scale(axis_steps, offset_steps, length)
    return [root + (points[k] - root) * scale + offsets[k] for k in range(count)]


# ---------------------------------------------------------------------------
# Clump: chụm Curve thành lọn
# ---------------------------------------------------------------------------

def clump_weight(t, amount):
    """Mức kéo về đường tâm tại vị trí t (0 gốc, 1 ngọn): 0 ở gốc, tăng nhanh rồi chậm dần
    (2t - t²) nên lọn khép lại sớm, ngọn sát nhau."""
    t = min(1.0, max(0.0, t))
    return amount * (2.0 * t - t * t)


def clumped_points(points, center, amount):
    """Kéo các điểm của Curve về đường tâm center (cùng số điểm, gốc giữ nguyên)."""
    count = len(points)
    if amount <= 0.0 or center is None or len(center) != count or count < 2:
        return points
    result = [points[0]]
    for k in range(1, count):
        weight = clump_weight(k / float(count - 1), amount)
        result.append(points[k] + (center[k] - points[k]) * weight)
    return result


def clump_groups(seed, roots, count):
    """Chia các gốc Curve của một Guide thành count lọn.

    seed: gốc Guide. roots: danh sách (chỉ số Curve, MPoint gốc).
    count = 1: cả nhóm chụm vào Guide (tâm None). count >= 2: tâm mỗi lọn là gốc của một
    Curve trong nhóm; tâm đầu là Curve gần gốc Guide nhất, các tâm sau là điểm xa nhất,
    rồi vài vòng k-medoids (dời tâm về Curve gần trọng tâm lọn nhất) cho lọn đều nhau.
    Trả về (danh sách tâm: None là Guide, còn lại là chỉ số Curve; {chỉ số Curve: số lọn}).
    """
    if count <= 1 or len(roots) < 2:
        return [None], dict((index, 0) for index, _ in roots)
    first = min(roots, key=lambda item: item[1].distanceTo(seed))
    leaders = [first[0]]
    positions = [first[1]]
    while len(leaders) < count:
        best, best_distance = None, 1e-9
        for index, point in roots:
            distance = min(point.distanceTo(p) for p in positions)
            if distance > best_distance:
                best, best_distance = (index, point), distance
        if best is None:
            break
        leaders.append(best[0])
        positions.append(best[1])

    def assign():
        result = {}
        for index, point in roots:
            result[index] = min(range(len(positions)),
                                key=lambda c: point.distanceTo(positions[c]))
        return result

    groups = assign()
    for _ in range(CLUMP_ITERATIONS):
        moved = False
        for c in range(len(leaders)):
            members = [(index, point) for index, point in roots if groups[index] == c]
            if not members:
                continue
            mean = om.MVector(0, 0, 0)
            for _, point in members:
                mean += om.MVector(point)
            mean = om.MPoint(mean / float(len(members)))
            index, point = min(members, key=lambda item: item[1].distanceTo(mean))
            if index != leaders[c]:
                leaders[c] = index
                positions[c] = point
                moved = True
        if not moved:
            break
        groups = assign()
    return leaders, groups


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------

def _typed_attr(name, short, kind, storable=True, output=False):
    fn = om.MFnTypedAttribute()
    attr = fn.create(name, short, kind)
    fn.storable = storable
    if output:
        fn.writable = False
        fn.storable = False
    return fn, attr


def _num_attr(name, short, kind, default):
    fn = om.MFnNumericAttribute()
    attr = fn.create(name, short, kind, default)
    fn.storable = True
    fn.keyable = False
    return attr


def _array_data(block, attr, kind):
    """Đọc doubleArray hoặc intArray thành list; chưa có giá trị thì trả về list rỗng."""
    try:
        obj = block.inputValue(attr).data()
        if obj.isNull():
            return []
        if kind == 'int':
            return list(om.MFnIntArrayData(obj).array())
        return list(om.MFnDoubleArrayData(obj).array())
    except RuntimeError:
        return []


class HairFollowNode(om.MPxNode):
    """Nội suy dáng Curve từ các Guide đã gắn, xuất một curve cho mỗi Curve sinh ra."""

    aInProxy = None
    aInGuides = None
    aRootPoints = None
    aRootNormals = None
    aLengthScales = None
    aBindGuides = None
    aBindWeights = None
    aBindCount = None
    aSampleCount = None
    aCollide = None
    aOffset = None
    aDefaultLength = None
    aCurveSamples = None
    aWaveAmplitude = None
    aWaveCount = None
    aCurlRadius = None
    aCurlTurns = None
    aStyleRandom = None
    aRootFade = None
    aKeepLength = None
    aClumpAmount = None
    aClumpCount = None
    aCurveStyles = None
    aOutCurves = None

    def __init__(self):
        om.MPxNode.__init__(self)
        self._reset_cache()

    def _reset_cache(self):
        # Dữ liệu Curve lần trước (để biết khi nào phải tính lại toàn bộ)
        self._data = None
        # Guide gắn với từng Curve và chiều ngược lại: Guide -> các Curve dùng nó
        self._binds = []
        self._users = {}
        self._proxy_key = None
        self._surface = None
        # Số điểm của từng Curve (đã tính từ curveSamples và sampleCount)
        self._counts = []
        # Mỗi Guide: khoá CV và dữ liệu mẫu đã tính theo từng số điểm {số điểm: mẫu}
        self._guide_keys = {}
        self._guides = {}
        # Dữ liệu curve đã xuất của từng Curve (MObject MFnNurbsCurveData)
        self._curves = []
        # Thông số sóng và xoắn đã gộp của từng Curve, cùng attr chung và mảng curveStyles
        # lần trước (không đổi thì khỏi gộp lại)
        self._styles = []
        self._style_source = None
        # Clump: Guide chính của từng Curve, bảng chia lọn {(Guide, số lọn): (tâm, lọn của
        # từng Curve)}, tâm lọn của từng Curve (None, ('g', Guide) hoặc ('c', Curve)) và
        # chiều ngược lại: Curve làm tâm -> các Curve chụm vào nó
        self._dominant = []
        self._clump_tables = {}
        self._centers = []
        self._members = {}
        # Trục (chưa chụm, chưa sóng) đã tính trong lần compute này {(Curve, số điểm): điểm}
        self._axis_cache = {}
        self._default_length = 1.0

    _SERIAL = getattr(om.MPxNode, 'kGloballySerial', None)
    if _SERIAL is not None:
        # Node giữ bộ nhớ đệm Python nên không cho Maya chạy song song
        def schedulingType(self):
            return HairFollowNode._SERIAL

    @staticmethod
    def creator():
        return HairFollowNode()

    @staticmethod
    def initialize():
        cls = HairFollowNode
        k_double = om.MFnNumericData.kDouble

        _, cls.aInProxy = _typed_attr('inProxy', 'ipx', om.MFnData.kMesh, storable=False)
        fn, cls.aInGuides = _typed_attr('inGuides', 'igd', om.MFnData.kNurbsCurve,
                                        storable=False)
        fn.array = True

        # Dữ liệu từng Curve, lưu cùng scene: toạ độ và pháp tuyến phẳng (x, y, z liên tiếp)
        _, cls.aRootPoints = _typed_attr('rootPoints', 'rpt', om.MFnData.kDoubleArray)
        _, cls.aRootNormals = _typed_attr('rootNormals', 'rnm', om.MFnData.kDoubleArray)
        _, cls.aLengthScales = _typed_attr('lengthScales', 'lsc', om.MFnData.kDoubleArray)
        # bindCount Guide cho mỗi Curve: chỉ số trong inGuides (-1 là trống) và trọng số
        _, cls.aBindGuides = _typed_attr('bindGuides', 'bgd', om.MFnData.kIntArray)
        _, cls.aBindWeights = _typed_attr('bindWeights', 'bwt', om.MFnData.kDoubleArray)
        cls.aBindCount = _num_attr('bindCount', 'bct', om.MFnNumericData.kInt, 4)
        # Số điểm curve đi qua (số CV = sampleCount + 2)
        cls.aSampleCount = _num_attr('sampleCount', 'smc', om.MFnNumericData.kInt, 4)
        cls.aCollide = _num_attr('collide', 'col', om.MFnNumericData.kBoolean, True)
        cls.aOffset = _num_attr('collideOffset', 'cof', k_double, 0.01)
        # Độ dài Curve mọc thẳng khi không có Guide nào
        cls.aDefaultLength = _num_attr('defaultLength', 'dfl', k_double, 1.0)
        # Số điểm riêng của từng Curve (đổi số CV từng Curve), 0 hoặc thiếu: dùng sampleCount
        _, cls.aCurveSamples = _typed_attr('curveSamples', 'csm', om.MFnData.kIntArray)

        # Sóng và xoắn: biên độ, bán kính theo đơn vị scene; số sóng, số vòng trên cả Curve;
        # độ ngẫu nhiên và đoạn gốc không lượn từ 0 tới 1
        # Mặc định mọi thông số là 0: Curve thẳng theo Guide như khi chưa có sóng, xoắn
        cls.aWaveAmplitude = _num_attr('waveAmplitude', 'wva', k_double, 0.0)
        cls.aWaveCount = _num_attr('waveCount', 'wvc', k_double, 0.0)
        cls.aCurlRadius = _num_attr('curlRadius', 'clr', k_double, 0.0)
        cls.aCurlTurns = _num_attr('curlTurns', 'clt', k_double, 0.0)
        cls.aStyleRandom = _num_attr('styleRandom', 'srd', k_double, 0.0)
        cls.aRootFade = _num_attr('rootFade', 'rfd', k_double, 0.0)
        cls.aKeepLength = _num_attr('keepLength', 'kpl', om.MFnNumericData.kBoolean, True)
        # Clump: mức chụm 0..1, số lọn mỗi Guide
        cls.aClumpAmount = _num_attr('clumpAmount', 'cma', k_double, 0.0)
        cls.aClumpCount = _num_attr('clumpCount', 'cmc', k_double, 1.0)
        # Thông số riêng từng Curve: STYLE_STRIDE phần tử mỗi Curve, âm là dùng attr chung
        _, cls.aCurveStyles = _typed_attr('curveStyles', 'cst', om.MFnData.kDoubleArray)

        fn, cls.aOutCurves = _typed_attr('outCurves', 'ocv', om.MFnData.kNurbsCurve,
                                         output=True)
        fn.array = True
        fn.usesArrayDataBuilder = True

        inputs = [cls.aInProxy, cls.aInGuides, cls.aRootPoints, cls.aRootNormals,
                  cls.aLengthScales, cls.aBindGuides, cls.aBindWeights, cls.aBindCount,
                  cls.aSampleCount, cls.aCollide, cls.aOffset, cls.aDefaultLength,
                  cls.aCurveSamples, cls.aWaveAmplitude, cls.aWaveCount, cls.aCurlRadius,
                  cls.aCurlTurns, cls.aStyleRandom, cls.aRootFade, cls.aKeepLength,
                  cls.aClumpAmount, cls.aClumpCount, cls.aCurveStyles]
        for attr in inputs + [cls.aOutCurves]:
            om.MPxNode.addAttribute(attr)
        for attr in inputs:
            om.MPxNode.attributeAffects(attr, cls.aOutCurves)

    # ---- Đọc đầu vào ----

    def _read_data(self, block):
        cls = HairFollowNode
        return (
            _array_data(block, cls.aRootPoints, 'double'),
            _array_data(block, cls.aRootNormals, 'double'),
            _array_data(block, cls.aLengthScales, 'double'),
            _array_data(block, cls.aBindGuides, 'int'),
            _array_data(block, cls.aBindWeights, 'double'),
            max(1, block.inputValue(cls.aBindCount).asInt()),
            max(2, block.inputValue(cls.aSampleCount).asInt()),
            block.inputValue(cls.aCollide).asBool(),
            block.inputValue(cls.aOffset).asDouble(),
            block.inputValue(cls.aDefaultLength).asDouble(),
        )

    def _read_style(self, block):
        """Thông số sóng, xoắn, clump chung của node (chưa kẹp giá trị)."""
        cls = HairFollowNode
        return (
            block.inputValue(cls.aWaveAmplitude).asDouble(),
            block.inputValue(cls.aWaveCount).asDouble(),
            block.inputValue(cls.aCurlRadius).asDouble(),
            block.inputValue(cls.aCurlTurns).asDouble(),
            block.inputValue(cls.aStyleRandom).asDouble(),
            block.inputValue(cls.aRootFade).asDouble(),
            1.0 if block.inputValue(cls.aKeepLength).asBool() else 0.0,
            block.inputValue(cls.aClumpAmount).asDouble(),
            block.inputValue(cls.aClumpCount).asDouble(),
        )

    @staticmethod
    def _clamp_style(values):
        """Kẹp thông số về miền hợp lệ. 7 phần tử đầu dùng cho styled_points, 2 phần tử
        sau là clump (mức chụm, số lọn nguyên)."""
        def unit(v):
            return min(1.0, max(0.0, v))
        return (max(0.0, values[0]), max(0.0, values[1]), max(0.0, values[2]),
                max(0.0, values[3]), unit(values[4]), unit(values[5]), values[6] > 0.5,
                unit(values[7]), min(MAX_CLUMP_COUNT, max(1, int(round(values[8])))))

    def _read_styles(self, block, count):
        """Thông số đã gộp của từng Curve: phần tử curveStyles không âm thì dùng, không thì
        lấy attr chung. Trả về tập Curve có thông số đổi so với lần trước."""
        base = self._read_style(block)
        per_curve = _array_data(block, HairFollowNode.aCurveStyles, 'double')
        source = (base, per_curve, count)
        if source == self._style_source:
            return set()
        self._style_source = source
        shared = self._clamp_style(base)
        styles = []
        for i in range(count):
            start = i * STYLE_STRIDE
            entry = per_curve[start:start + STYLE_STRIDE]
            if not entry or all(v < 0.0 for v in entry):
                styles.append(shared)
                continue
            values = [entry[k] if k < len(entry) and entry[k] >= 0.0 else base[k]
                      for k in range(STYLE_STRIDE)]
            styles.append(self._clamp_style(values))
        old = self._styles
        self._styles = styles
        return set(i for i in range(count) if i >= len(old) or old[i] != styles[i])

    def _read_counts(self, block, sample_count, count):
        """Số điểm của từng Curve: curveSamples nếu có (tối thiểu 2), không thì sampleCount."""
        samples = _array_data(block, HairFollowNode.aCurveSamples, 'int')
        return [max(2, samples[i]) if i < len(samples) and samples[i] > 0 else sample_count
                for i in range(count)]

    def _apply_data(self, data):
        """Dựng lại danh sách Curve và bảng Guide -> Curve từ dữ liệu đã lưu."""
        points, normals, scales, bind_ids, bind_weights, stride = data[:6]
        count = len(points) // 3
        self._roots = []
        self._normals = []
        self._scales = []
        self._binds = []
        self._users = {}
        for i in range(count):
            self._roots.append(om.MPoint(points[i * 3], points[i * 3 + 1], points[i * 3 + 2]))
            if len(normals) >= (i + 1) * 3:
                normal = om.MVector(normals[i * 3], normals[i * 3 + 1], normals[i * 3 + 2])
            else:
                normal = om.MVector(0, 1, 0)
            if normal.length() < 1e-9:
                normal = om.MVector(0, 1, 0)
            self._normals.append(normal.normal())
            self._scales.append(scales[i] if i < len(scales) else 1.0)
            binds = []
            for k in range(stride):
                j = i * stride + k
                if j >= len(bind_ids) or j >= len(bind_weights) or bind_ids[j] < 0:
                    continue
                binds.append((bind_ids[j], bind_weights[j]))
                self._users.setdefault(bind_ids[j], set()).add(i)
            self._binds.append(binds)
        self._curves = [None] * count
        # Guide chính (trọng số lớn nhất) của từng Curve, gom Curve theo Guide chính
        self._dominant = []
        self._groups = {}
        for i, binds in enumerate(self._binds):
            dominant = max(binds, key=lambda item: item[1])[0] if binds else None
            self._dominant.append(dominant)
            if dominant is not None:
                self._groups.setdefault(dominant, []).append((i, self._roots[i]))
        self._clump_tables = {}
        self._centers = [None] * count
        self._members = {}

    def _read_proxy(self, block):
        """Cập nhật Proxy. Trả về True nếu Proxy đổi so với lần trước."""
        try:
            mesh = block.inputValue(HairFollowNode.aInProxy).asMesh()
        except RuntimeError:
            mesh = om.MObject()
        if mesh.isNull():
            changed = self._proxy_key is not None
            self._proxy_key = None
            self._surface = None
            return changed
        key = _mesh_key(mesh)
        if key == self._proxy_key and self._surface is not None:
            return False
        self._proxy_key = key
        try:
            self._surface = _Surface(mesh)
        except RuntimeError:
            self._surface = None
        return True

    def _read_guides(self, block, counts, force):
        """Lấy mẫu lại các Guide đã đổi, theo mọi số điểm trong counts.

        Guide không đổi nhưng thiếu mẫu của một số điểm mới (vừa đổi số CV của Curve) thì
        chỉ lấy thêm mẫu đó, không tính là Guide đã đổi. Trả về tập chỉ số Guide đã đổi,
        mất hoặc mới nối.
        """
        cls = HairFollowNode
        changed = set()
        seen = set()
        array_plug = om.MPlug(self.thisMObject(), cls.aInGuides)
        array = block.inputArrayValue(cls.aInGuides)
        for i in range(len(array)):
            array.jumpToPhysicalElement(i)
            index = array.elementLogicalIndex()
            # Guide bị xoá thì mất kết nối nhưng phần tử có thể còn dữ liệu cũ
            if not array_plug.elementByLogicalIndex(index).isConnected:
                continue
            try:
                obj = array.inputValue().asNurbsCurve()
            except RuntimeError:
                continue
            if obj.isNull():
                continue
            fn = om.MFnNurbsCurve(obj)
            key = _curve_key(fn)
            seen.add(index)
            same = not force and self._guide_keys.get(index) == key and index in self._guides
            if same:
                cached = self._guides[index]
                missing = [c for c in counts if c not in cached]
                for c in missing:
                    cached[c] = _guide_sample(fn, self._surface, c)
                continue
            self._guide_keys[index] = key
            samples = {}
            if fn.length() >= 1e-6:
                for c in counts:
                    samples[c] = _guide_sample(fn, self._surface, c)
            if samples:
                self._guides[index] = samples
            else:
                self._guides.pop(index, None)
            changed.add(index)
        for index in list(self._guide_keys):
            if index not in seen:
                del self._guide_keys[index]
                self._guides.pop(index, None)
                changed.add(index)
        return changed

    # ---- Tính Curve ----

    def _axis_points(self, i, count):
        """Trục của Curve i với count điểm: dáng trộn từ Guide (chưa chụm, chưa sóng).
        Không còn Guide nào thì mọc thẳng. Lưu lại trong lần compute này."""
        key = (i, count)
        cached = self._axis_cache.get(key)
        if cached is not None:
            return cached
        root, normal, scale = self._roots[i], self._normals[i], self._scales[i]
        points = None
        if self._binds[i]:
            points = strand_points(root, normal, self._binds[i], self._guides, count, scale)
        if points is None:
            points = straight_points(root, normal, self._default_length * scale, count)
        self._axis_cache[key] = points
        return points

    def _center_points(self, center, count):
        """Đường tâm lọn với count điểm: chính Guide ('g', chỉ số) hoặc trục của một Curve
        ('c', chỉ số). None nếu Guide không còn."""
        kind, index = center
        if kind == 'g':
            sample = self._guides.get(index, {}).get(count)
            return sample['world'] if sample else None
        return self._axis_points(index, count)

    def _update_clumps(self, changed_guides):
        """Tính lại tâm lọn của từng Curve. Trả về tập Curve có tâm lọn đổi.

        Bảng chia lọn của Guide vừa đổi (gốc Guide có thể đã dời) được tính lại.
        """
        for key in [k for k in self._clump_tables if k[0] in changed_guides]:
            del self._clump_tables[key]
        count = len(self._curves)
        centers = [None] * count
        members = {}
        for i in range(count):
            style = self._styles[i] if i < len(self._styles) else None
            guide = self._dominant[i] if i < len(self._dominant) else None
            if style is None or guide is None or style[CLUMP_AMOUNT] <= 0.0:
                continue
            key = (guide, style[CLUMP_COUNT])
            table = self._clump_tables.get(key)
            if table is None:
                samples = self._guides.get(guide)
                if not samples:
                    continue
                seed = next(iter(samples.values()))['world'][0]
                table = clump_groups(seed, self._groups.get(guide, []), style[CLUMP_COUNT])
                self._clump_tables[key] = table
            leaders, groups = table
            leader = leaders[groups.get(i, 0)]
            if leader is None:
                centers[i] = ('g', guide)
            elif leader != i:
                centers[i] = ('c', leader)
                members.setdefault(leader, set()).add(i)
        old = self._centers
        self._centers = centers
        self._members = members
        return set(i for i in range(count) if i >= len(old) or old[i] != centers[i])

    def _build_curve(self, i, collide, offset):
        sample_count = self._counts[i]
        points = self._axis_cache.get((i, sample_count))
        if points is None and self._binds[i]:
            points = strand_points(self._roots[i], self._normals[i], self._binds[i],
                                   self._guides, sample_count, self._scales[i])
            if points is None and self._curves[i] is not None:
                # Mọi Guide đã gắn đều không còn: giữ nguyên dáng đang có
                return self._curves[i]
            if points is not None:
                self._axis_cache[(i, sample_count)] = points
        if points is None:
            points = self._axis_points(i, sample_count)
        center = self._centers[i] if i < len(self._centers) else None
        if center is not None:
            points = clumped_points(points, self._center_points(center, sample_count),
                                    self._styles[i][CLUMP_AMOUNT])
        if i < len(self._styles):
            points = styled_points(points, self._normals[i], self._styles[i])
        surface = self._surface if collide else None
        try:
            return fit_outside(points, surface, offset)
        except RuntimeError:
            return _ep_curve(points)[1]

    def compute(self, plug, block):
        cls = HairFollowNode
        if plug.attribute() != cls.aOutCurves:
            return None

        data = self._read_data(block)
        sample_count, collide, offset, default_length = data[6:10]
        self._default_length = default_length
        self._axis_cache = {}
        rebuild_all = data != self._data
        if rebuild_all:
            self._apply_data(data)
            self._data = data
        counts = self._read_counts(block, sample_count, len(self._curves))
        # Curve vừa đổi số CV (chỉ đổi curveSamples thì không phải tính lại toàn bộ)
        recount = set(i for i, c in enumerate(counts)
                      if i >= len(self._counts) or self._counts[i] != c)
        self._counts = counts
        if self._read_proxy(block):
            rebuild_all = True
        changed = self._read_guides(block, set(counts), rebuild_all)
        # Đổi sóng, xoắn, clump: chỉ dựng lại Curve có thông số đổi, không lấy mẫu lại Guide
        restyled = self._read_styles(block, len(self._curves))
        # Tâm lọn: chỉ tính lại khi có thể đổi (dữ liệu, thông số hoặc Guide đổi)
        reclumped = set()
        if rebuild_all or restyled or (changed and self._clump_tables) or \
                (changed and any(s[CLUMP_AMOUNT] > 0.0 for s in self._styles)):
            reclumped = self._update_clumps(changed)

        if rebuild_all:
            dirty = range(len(self._curves))
        else:
            dirty = recount | restyled | reclumped
            for index in changed:
                users = self._users.get(index, ())
                dirty.update(users)
                # Curve làm tâm lọn đổi dáng thì các Curve chụm vào nó cũng phải tính lại
                for user in users:
                    dirty.update(self._members.get(user, ()))
        for i in dirty:
            self._curves[i] = self._build_curve(i, collide, offset)
        self._axis_cache = {}

        out = block.outputArrayValue(cls.aOutCurves)
        builder = out.builder()
        for i, curve in enumerate(self._curves):
            if curve is None:
                continue
            builder.addElement(i).setMObject(curve)
        out.set(builder)
        out.setAllClean()
        block.setClean(plug)
        return None


def initializePlugin(obj):
    plugin = om.MFnPlugin(obj, 'MT_HairTools', VERSION, 'Any')
    plugin.registerNode(NODE_NAME, om.MTypeId(NODE_ID), HairFollowNode.creator,
                        HairFollowNode.initialize, om.MPxNode.kDependNode)


def uninitializePlugin(obj):
    plugin = om.MFnPlugin(obj)
    plugin.deregisterNode(om.MTypeId(NODE_ID))
