# -*- coding: utf-8 -*-
"""Plugin deformer mtGuideBind: Curve bất kỳ (ví dụ curve có card của tool khác như GS
CurveTools) bám theo Guide mà vẫn giữ nguyên dáng và số CV của nó.

Lúc gắn, phía Python lưu dáng nghỉ của từng Guide (restGuides: bậc, số CV, toạ độ thế giới
của các CV và các knot) và các Guide gần gốc Curve nhất cùng trọng số (bindGuides, bindWeights theo
chỉ số geometry của deformer):

    guideShape.worldSpace[0] -> mtGuideBind.inGuides[k]
    mtGuideBind.restGuides[k]   (doubleArray: bậc, số CV, x y z từng CV, knot, lúc gắn)
    mtGuideBind.bindGuides[i], bindWeights[i]   (i = chỉ số geometry của Curve)
    mtGuideBind.bindLengths[i]   (doubleArray, không bắt buộc: khoảng cách dọc trục chính của
                                  Curve từ gốc tới từng CV, toạ độ thế giới)

Mỗi CV của Curve ứng với một vị trí dọc Guide theo độ dài (CV cách gốc Curve một đoạn s thì
ứng với điểm cách gốc Guide một đoạn s lúc nghỉ, quá ngọn Guide thì dính theo ngọn). Có
bindLengths thì s đo dọc trục chính của Curve (Curve xoắn lò xo: s theo trục lò xo, không theo
độ dài sợi xoắn, nên cả lò xo uốn theo Guide); không có thì s đo dọc chính Curve. Ở mỗi
điểm mẫu, Guide có một hệ trục trượt dọc (rotation-minimizing frame). Lúc nghỉ, CV được ghi
bằng toạ độ trong hệ trục của Guide nghỉ; Guide đổi dáng thì CV đi theo hệ trục mới. Guide
dài ra thì vị trí dọc Guide giãn theo tỉ lệ. Nhiều Guide thì trộn theo trọng số. Guide chưa
đổi thì CV đứng yên đúng chỗ cũ.

Dùng deformer nên Maya tự lo shape gốc (Orig), undo, xoá history; node phía sau curve (mesh
card của tool khác) vẫn đọc curve như cũ nên card chạy theo.

Maya 2023 trở xuống không có MPxDeformerNode trong Python API 2.0, nên plugin này dùng API 1.0
(maya.OpenMaya, maya.OpenMayaMPx), chạy được Maya 2018 trở lên, cả Python 2.7 lẫn 3.x.
"""
from __future__ import division

import math

import maya.OpenMaya as om
import maya.OpenMayaMPx as ompx


NODE_NAME = 'mtGuideBind'
# Dải typeId dùng nội bộ: MT_GuideDots 0x0007F1A1, mtHairFollow 0x0007F1A2, mtHairCard 0x0007F1A3
NODE_ID = om.MTypeId(0x0007F1A4)
VERSION = '1.1'
# Số điểm lấy mẫu độ dài để đo độ dài Curve theo toạ độ thế giới
LENGTH_SAMPLES = 24
# Số điểm mẫu dọc mỗi Guide (hệ trục trượt)
REST_SAMPLES = 32


def _filter_attr(name):
    """Attr input, inputGeom, outputGeom, envelope của MPxGeometryFilter. Maya mới để ở thuộc
    tính của lớp, Maya cũ để trong ompx.cvar."""
    value = getattr(ompx.MPxGeometryFilter, name, None)
    if isinstance(value, om.MObject):
        return value
    for prefix in ('MPxGeometryFilter_', 'MPxDeformerNode_'):
        value = getattr(ompx.cvar, prefix + name, None)
        if value is not None:
            return value
    raise RuntimeError('Không tìm thấy attr %s của MPxGeometryFilter' % name)


# ---------------------------------------------------------------------------
# Toán vector trên tuple (x, y, z)
# ---------------------------------------------------------------------------

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(v, f):
    return (v[0] * f, v[1] * f, v[2] * f)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _normal(v):
    """Vector đơn vị, None nếu quá ngắn."""
    length = math.sqrt(_dot(v, v))
    if length < 1e-9:
        return None
    return (v[0] / length, v[1] / length, v[2] / length)


def _perpendicular(t):
    """Một vector đơn vị vuông góc với t (theo trục thế giới ít cùng hướng với t nhất)."""
    axes = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    axis = min(axes, key=lambda a: abs(_dot(a, t)))
    return _normal(_cross(t, axis)) or (0.0, 1.0, 0.0)


def _rotate_between(v, a, b):
    """Quay v theo phép quay nhỏ nhất đưa vector đơn vị a về vector đơn vị b (Rodrigues)."""
    axis = _cross(a, b)
    s = math.sqrt(_dot(axis, axis))
    c = _dot(a, b)
    if s < 1e-9:
        if c > 0.0:
            return v
        # a và b ngược hướng: quay 180 độ quanh một trục vuông góc với a
        k = _perpendicular(a)
        d = _dot(k, v)
        return (2.0 * d * k[0] - v[0], 2.0 * d * k[1] - v[1], 2.0 * d * k[2] - v[2])
    k = (axis[0] / s, axis[1] / s, axis[2] / s)
    kv = _cross(k, v)
    d = _dot(k, v) * (1.0 - c)
    return (v[0] * c + kv[0] * s + k[0] * d,
            v[1] * c + kv[1] * s + k[1] * d,
            v[2] * c + kv[2] * s + k[2] * d)


def guide_frames(points, up_hint=None):
    """Hệ trục trượt dọc các điểm mẫu: [(gốc, tiếp tuyến, trục lên, trục ngang)], các trục
    trực chuẩn. up_hint: trục lên mong muốn ở điểm đầu (None thì tự chọn)."""
    count = len(points)
    tangents = []
    previous = (1.0, 0.0, 0.0)
    for k in range(count):
        a = points[max(k - 1, 0)]
        b = points[min(k + 1, count - 1)]
        t = _normal(_sub(b, a)) or previous
        tangents.append(t)
        previous = t
    up = None
    if up_hint is not None:
        up = _normal(_sub(up_hint, _scale(tangents[0], _dot(up_hint, tangents[0]))))
    if up is None:
        up = _perpendicular(tangents[0])
    frames = []
    for k in range(count):
        t = tangents[k]
        projected = _normal(_sub(up, _scale(t, _dot(up, t))))
        if projected is not None:
            up = projected
        side = _cross(t, up)
        frames.append((points[k], t, up, side))
    return frames


def _polyline_length(points):
    total = 0.0
    for k in range(1, len(points)):
        total += math.sqrt(_dot(_sub(points[k], points[k - 1]), _sub(points[k], points[k - 1])))
    return total


def _to_local(frame, p):
    origin, t, u, s = frame
    d = _sub(p, origin)
    return (_dot(d, t), _dot(d, u), _dot(d, s))


def sample_curve(fn, count):
    """count điểm cách đều theo độ dài của curve, None nếu curve quá ngắn. Dáng nghỉ và dáng
    hiện tại của Guide lấy mẫu cùng một cách nên Guide chưa đổi thì Curve đứng yên tuyệt đối."""
    length = fn.length()
    if length < 1e-9:
        return None
    points = []
    point = om.MPoint()
    for k in range(count):
        param = fn.findParamFromLength(length * k / float(count - 1))
        fn.getPointAtParam(param, point, om.MSpace.kObject)
        points.append((point.x, point.y, point.z))
    return points


def curve_from_values(values):
    """Dựng lại curve từ mảng [bậc, số CV, x y z của từng CV, các knot] (toạ độ thế giới).
    Trả về (MFnNurbsCurve, data) hoặc (None, None); phải giữ data còn sống."""
    if len(values) < 2:
        return None, None
    degree = int(round(values[0]))
    count = int(round(values[1]))
    knot_start = 2 + 3 * count
    knot_end = knot_start + count + degree - 1
    if degree < 1 or count <= degree or len(values) < knot_end:
        return None, None
    cvs = om.MPointArray()
    for k in range(count):
        j = 2 + 3 * k
        cvs.append(om.MPoint(values[j], values[j + 1], values[j + 2]))
    knots = om.MDoubleArray()
    for k in range(knot_start, knot_end):
        knots.append(values[k])
    data = om.MFnNurbsCurveData().create()
    fn = om.MFnNurbsCurve()
    try:
        fn.create(cvs, knots, degree, om.MFnNurbsCurve.kOpen, False, False, data)
    except RuntimeError:
        return None, None
    return fn, data


class _Rest(object):
    """Dáng nghỉ của một Guide: hệ trục ở các điểm mẫu, độ dài, trục đầu."""

    def __init__(self, key, points, version):
        self.key = key
        self.count = len(points)
        self.frames = guide_frames(points)
        self.length = _polyline_length(points)
        self.tangent = self.frames[0][1]
        self.up = self.frames[0][2]
        self.version = version


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------

class GuideBindNode(ompx.MPxDeformerNode):
    aInGuides = om.MObject()
    aRestGuides = om.MObject()
    aBindGuides = om.MObject()
    aBindWeights = om.MObject()
    aBindLengths = om.MObject()

    def __init__(self):
        ompx.MPxDeformerNode.__init__(self)
        # Bộ nhớ đệm: dáng nghỉ và dáng hiện tại của từng Guide, dữ liệu gắn của từng Curve
        self._rest = {}
        self._current = {}
        self._locals = {}
        self._outputs = {}
        self._version = 0

    def _next_version(self):
        self._version += 1
        return self._version

    def _rest_of(self, block, index):
        handle = block.inputArrayValue(GuideBindNode.aRestGuides)
        try:
            handle.jumpToElement(index)
        except RuntimeError:
            return None
        data = handle.inputValue().data()
        if data.isNull():
            return None
        array = om.MFnDoubleArrayData(data).array()
        size = array.length()
        if size < 2:
            return None
        # Khoá rút gọn (dáng nghỉ chỉ đổi khi gắn lại): đọc cả mảng ở mỗi Curve thì chậm
        key = (size, array[0], array[1], array[2], array[3], array[4], array[size // 2],
               array[size - 4], array[size - 3], array[size - 2])
        cached = self._rest.get(index)
        if cached is not None and cached.key == key:
            return cached
        values = [array[k] for k in range(size)]
        fn, curve_data = curve_from_values(values)
        points = sample_curve(fn, REST_SAMPLES) if fn is not None else None
        if points is None:
            return None
        rest = _Rest(key, points, self._next_version())
        self._rest[index] = rest
        return rest

    def _current_of(self, block, index, rest):
        """Hệ trục hiện tại của Guide index (cùng số điểm mẫu với dáng nghỉ) và phiên bản.
        Guide đã gỡ kết nối (bị xoá) thì None: Curve đứng yên theo Guide đó."""
        plug = om.MPlug(self.thisMObject(), GuideBindNode.aInGuides)
        if not plug.elementByLogicalIndex(index).isConnected():
            return None
        handle = block.inputArrayValue(GuideBindNode.aInGuides)
        try:
            handle.jumpToElement(index)
        except RuntimeError:
            return None
        data = handle.inputValue().asNurbsCurveTransformed()
        if data.isNull():
            return None
        fn = om.MFnNurbsCurve(data)
        cvs = om.MPointArray()
        fn.getCVs(cvs, om.MSpace.kObject)
        key = (rest.version, tuple((cvs[k].x, cvs[k].y, cvs[k].z) for k in range(cvs.length())))
        cached = self._current.get(index)
        if cached is not None and cached[0] == key:
            return cached[1], cached[2]
        points = sample_curve(fn, rest.count)
        if points is None:
            return None
        tangent = guide_frames(points[:2])[0][1]
        frames = guide_frames(points, _rotate_between(rest.up, rest.tangent, tangent))
        version = self._next_version()
        self._current[index] = (key, frames, version)
        return frames, version

    def _binds(self, block, multi_index):
        """[(chỉ số Guide, trọng số)] của geometry multi_index."""
        result = []
        ids_handle = block.inputArrayValue(GuideBindNode.aBindGuides)
        weights_handle = block.inputArrayValue(GuideBindNode.aBindWeights)
        try:
            ids_handle.jumpToElement(multi_index)
            weights_handle.jumpToElement(multi_index)
        except RuntimeError:
            return result
        ids_data = ids_handle.inputValue().data()
        weights_data = weights_handle.inputValue().data()
        if ids_data.isNull() or weights_data.isNull():
            return result
        ids = om.MFnIntArrayData(ids_data).array()
        weights = om.MFnDoubleArrayData(weights_data).array()
        for k in range(min(ids.length(), weights.length())):
            if ids[k] >= 0 and weights[k] > 0.0:
                result.append((ids[k], weights[k]))
        return result

    @staticmethod
    def _bind_lengths(block, multi_index, count):
        """bindLengths của geometry multi_index (tuple đủ count phần tử), không có thì None."""
        handle = block.inputArrayValue(GuideBindNode.aBindLengths)
        try:
            handle.jumpToElement(multi_index)
        except RuntimeError:
            return None
        data = handle.inputValue().data()
        if data.isNull():
            return None
        array = om.MFnDoubleArrayData(data).array()
        if array.length() != count:
            return None
        return tuple(array[k] for k in range(count))

    @staticmethod
    def _cv_lengths(block, multi_index, matrix, count):
        """Khoảng cách dọc Curve (toạ độ thế giới) từ gốc tới từng CV, theo tham số Greville."""
        handle = block.outputArrayValue(_filter_attr('input'))
        handle.jumpToElement(multi_index)
        geometry = handle.outputValue().child(_filter_attr('inputGeom')).asNurbsCurve()
        fn = om.MFnNurbsCurve(geometry)
        length = fn.length()
        degree = fn.degree()
        knots = om.MDoubleArray()
        fn.getKnots(knots)
        if length < 1e-9 or fn.numCVs() != count or knots.length() < count + degree - 1:
            return [k / float(max(count - 1, 1)) for k in range(count)], 1.0
        # Độ dài thế giới đo bằng đường gấp khúc qua các điểm mẫu (Curve có thể bị scale)
        world = []
        point = om.MPoint()
        for k in range(LENGTH_SAMPLES):
            param = fn.findParamFromLength(length * k / float(LENGTH_SAMPLES - 1))
            fn.getPointAtParam(param, point, om.MSpace.kObject)
            p = point * matrix
            world.append((p.x, p.y, p.z))
        world_length = _polyline_length(world)
        start, end = knots[0], knots[knots.length() - 1]
        fractions = []
        for k in range(count):
            param = sum(knots[k + j] for j in range(degree)) / float(degree)
            param = min(max(param, start), end)
            fractions.append(fn.findLengthFromParam(param) / length)
        return fractions, world_length

    def deform(self, block, iterator, matrix, multi_index):
        envelope = block.inputValue(_filter_attr('envelope')).asFloat()
        if envelope <= 0.0:
            return
        binds = self._binds(block, multi_index)
        if not binds:
            return
        guides = []
        for index, weight in binds:
            rest = self._rest_of(block, index)
            if rest is None:
                continue
            current = self._current_of(block, index, rest)
            guides.append((index, weight, rest, current))
        if not guides:
            return

        points = om.MPointArray()
        iterator.allPositions(points, om.MSpace.kObject)
        count = points.length()
        if count == 0:
            return
        matrix_key = tuple(matrix(r, c) for r in range(4) for c in range(4))
        point_key = tuple((points[k].x, points[k].y, points[k].z) for k in range(count))
        lengths = self._bind_lengths(block, multi_index, count)
        bind_key = (point_key, matrix_key, lengths,
                    tuple((g[0], g[1], g[2].version) for g in guides))
        cached = self._locals.get(multi_index)
        if cached is None or cached[0] != bind_key:
            world = []
            for k in range(count):
                p = points[k] * matrix
                world.append((p.x, p.y, p.z))
            if lengths is not None:
                fractions, curve_length = lengths, 1.0
            else:
                fractions, curve_length = self._cv_lengths(block, multi_index, matrix, count)
            locals_ = []
            for _, _, rest, _ in guides:
                per_cv = []
                last = rest.count - 1
                for k in range(count):
                    # Vị trí dọc Guide nghỉ theo độ dài thật, quá ngọn thì dính theo ngọn
                    if rest.length > 1e-9:
                        f = min(max(fractions[k] * curve_length / rest.length, 0.0), 1.0)
                    else:
                        f = 0.0
                    x = f * last
                    i = min(int(x), last - 1)
                    a = x - i
                    per_cv.append((i, a, _to_local(rest.frames[i], world[k]),
                                   _to_local(rest.frames[i + 1], world[k])))
                locals_.append(per_cv)
            cached = (bind_key, world, locals_)
            self._locals[multi_index] = cached
            self._outputs.pop(multi_index, None)
        _, world, locals_ = cached

        out_key = (bind_key, envelope, tuple(g[3][1] if g[3] else None for g in guides))
        output = self._outputs.get(multi_index)
        if output is None or output[0] != out_key:
            total = sum(g[1] for g in guides)
            if total <= 0.0:
                return
            inverse = matrix.inverse()
            result = om.MPointArray()
            result.setLength(count)
            for k in range(count):
                x = y = z = 0.0
                for g, (index, weight, rest, current) in enumerate(guides):
                    w = weight / total
                    if current is None:
                        # Guide đã mất: theo Guide đó thì CV đứng yên
                        p = world[k]
                        x += p[0] * w
                        y += p[1] * w
                        z += p[2] * w
                        continue
                    frames = current[0]
                    i, a, l1, l2 = locals_[g][k]
                    o, t, u, s = frames[i]
                    x1 = o[0] + t[0] * l1[0] + u[0] * l1[1] + s[0] * l1[2]
                    y1 = o[1] + t[1] * l1[0] + u[1] * l1[1] + s[1] * l1[2]
                    z1 = o[2] + t[2] * l1[0] + u[2] * l1[1] + s[2] * l1[2]
                    o, t, u, s = frames[i + 1]
                    x2 = o[0] + t[0] * l2[0] + u[0] * l2[1] + s[0] * l2[2]
                    y2 = o[1] + t[1] * l2[0] + u[1] * l2[1] + s[1] * l2[2]
                    z2 = o[2] + t[2] * l2[0] + u[2] * l2[1] + s[2] * l2[2]
                    x += (x1 + (x2 - x1) * a) * w
                    y += (y1 + (y2 - y1) * a) * w
                    z += (z1 + (z2 - z1) * a) * w
                if envelope < 1.0:
                    p = world[k]
                    x = p[0] + (x - p[0]) * envelope
                    y = p[1] + (y - p[1]) * envelope
                    z = p[2] + (z - p[2]) * envelope
                result.set(om.MPoint(x, y, z) * inverse, k)
            output = (out_key, result)
            self._outputs[multi_index] = output
        iterator.setAllPositions(output[1], om.MSpace.kObject)


def _creator():
    return ompx.asMPxPtr(GuideBindNode())


def _typed_array(long_name, short_name, data_type):
    fn = om.MFnTypedAttribute()
    attr = fn.create(long_name, short_name, data_type)
    fn.setArray(True)
    fn.setUsesArrayDataBuilder(True)
    return fn, attr


def _initialize():
    cls = GuideBindNode
    fn, cls.aInGuides = _typed_array('inGuides', 'igd', om.MFnData.kNurbsCurve)
    fn.setStorable(False)
    fn.setDisconnectBehavior(om.MFnAttribute.kDelete)
    _, cls.aRestGuides = _typed_array('restGuides', 'rgd', om.MFnData.kDoubleArray)
    _, cls.aBindGuides = _typed_array('bindGuides', 'bgd', om.MFnData.kIntArray)
    _, cls.aBindWeights = _typed_array('bindWeights', 'bwt', om.MFnData.kDoubleArray)
    _, cls.aBindLengths = _typed_array('bindLengths', 'blg', om.MFnData.kDoubleArray)
    output = _filter_attr('outputGeom')
    for attr in (cls.aInGuides, cls.aRestGuides, cls.aBindGuides, cls.aBindWeights,
                 cls.aBindLengths):
        cls.addAttribute(attr)
        cls.attributeAffects(attr, output)


def initializePlugin(obj):
    plugin = ompx.MFnPlugin(obj, 'MT_HairTools', VERSION, 'Any')
    plugin.registerNode(NODE_NAME, NODE_ID, _creator, _initialize,
                        ompx.MPxNode.kDeformerNode)


def uninitializePlugin(obj):
    plugin = ompx.MFnPlugin(obj)
    plugin.deregisterNode(NODE_ID)
