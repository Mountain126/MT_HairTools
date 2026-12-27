# -*- coding: utf-8 -*-
"""Groom Modifiers cho mọi loại Curve: Guide, Curve thường, Curve Generate, Curve của GS CurveTools.

Curve Generate có sóng, xoắn, clump nằm trên node mtHairFollow (hair_generate.py). File này lo các
Curve còn lại: chỉ dời CV của chính Curve đó, không thêm history, không đổi thuộc tính nào khác.

- Chọn gì cũng nhận: Curve, CV, group, mesh card GS. Card của mục Card Layers bám một Curve gốc thì
  tác động lên Curve gốc, mọi lớp card chạy theo (pick()).
- Kéo lại được: dáng trước khi có sóng và thông số lưu trong attr ATTR của Curve, nên kéo ô về 0
  là Curve về dáng cũ. Curve bị chỉnh sau khi có sóng (Grab, Flip, đổi số CV...) thì phần chỉnh đó
  được chuyển sang dáng gốc (_recover()).
- Công thức sóng, xoắn, clump dùng chung với plugin MT_HairFollow nên cùng thông số thì cùng dáng.
  Riêng gốc (cv[0]) luôn đứng yên.
- Sóng cần nhiều CV hơn thì khi thả chuột số CV tự tăng. Curve có history không tăng được.
"""
from __future__ import division
from __future__ import unicode_literals

import math

import maya.api.OpenMaya as om2
import maya.cmds as cmds

from SourceCode.Logic import gs_card_layers
from SourceCode.Logic import guide_display
from SourceCode.Logic import guide_tool
from SourceCode.Logic import hair_card
from SourceCode.Logic import hair_fit
from SourceCode.Logic import hair_fit_core as core
from SourceCode.Logic import hair_generate
from SourceCode.Plugins import MT_HairFollow as strand


# Dữ liệu groom của một Curve (doubleArray trên transform), xem _save()
ATTR = 'mtGroom'
DATA_VERSION = 1.0
# Thứ tự thông số giống STYLE_ATTRS (và STYLE_ORDER của plugin)
STYLE_KEYS = tuple(attr for _, attr, _ in hair_generate.STYLE_ATTRS)
# Curve chụm vào đâu: chưa chia lọn, vào Guide gần nhất, vào Curve khác, chính nó là tâm lọn
LINK_NONE, LINK_GUIDE, LINK_CURVE, LINK_SELF = 0, 1, 2, 3
# Số đoạn của đường tâm lọn
CENTER_SPANS = 32


# ---------------------------------------------------------------------------
# Vùng chọn
# ---------------------------------------------------------------------------

def _shapes_of(item):
    """(curve shape của một node đang chọn, True nếu node là group chứa Curve)."""
    node = hair_fit._transform(item)
    if not node or not cmds.objectType(node, isAType='transform'):
        return [], False
    own = guide_display.curve_shape(node)
    if own:
        return [own], False
    shapes = hair_fit._shapes(node, 'nurbsCurve')
    if shapes:
        return shapes, True
    return [card.shape for card in gs_card_layers.cards_in([node])], False


def _driver(shape):
    """Curve gốc nếu shape là pathCurve của card đang bám Curve (mục Card Layers), không thì chính nó."""
    if gs_card_layers._is_layered(hair_fit._transform(shape)):
        return gs_card_layers._source_of(shape) or shape
    return shape


def pick():
    """Transform của mọi Curve trong vùng chọn, không phân biệt loại, mỗi Curve một lần."""
    out, seen = [], set()
    for item in gs_card_layers._selected_objects():
        for shape in _shapes_of(item)[0]:
            node = hair_fit._transform(_driver(shape))
            if node not in seen:
                seen.add(node)
                out.append(node)
    return out


def first_selected(limit=20):
    """(curve shape, True nếu đang chọn group chứa nó) của Curve chọn đầu tiên, None nếu không có.
    Chọn cụm card thì là Curve gốc của cụm, không tính là chọn group. Chỉ xét vài đối tượng đầu cho
    nhanh vì chạy mỗi lần đổi vùng chọn."""
    for item in gs_card_layers._selected_objects()[:limit]:
        shapes, group = _shapes_of(item)
        if shapes:
            driver = _driver(shapes[0])
            return driver, group and driver == shapes[0]
    return None


def targets():
    """Chia vùng chọn theo cách ghi sóng, xoắn, clump. Trả về dict:

    'follow': {node mtHairFollow: tập chỉ số Curve} của Curve Generate, 'curves': transform của các
    Curve còn lại, 'skipped': {lý do: transform} như hair_fit.pick(), 'drivers': Guide bỏ qua vì
    Curve Generate cùng được chọn đang bám nó (sóng sẽ bị cộng hai lần).
    """
    follow, curves, skipped = {}, [], {}
    for node in pick():
        shape = guide_display.curve_shape(node)
        link = hair_generate._follow_link(shape)
        if link:
            follow.setdefault(link[0], set()).add(link[1])
            continue
        reason = hair_fit._blocked(node)
        if reason:
            skipped.setdefault(reason, []).append(node)
        else:
            curves.append(node)
    driving = set()
    if curves:
        for node, indices in follow.items():
            driving.update(_guides_of(node, indices))
    return {'follow': follow, 'curves': [c for c in curves if c not in driving], 'skipped': skipped,
            'drivers': [c for c in curves if c in driving]}


def _bindings(node):
    """[(chỉ số Curve, transform Guide)] đang có ảnh hưởng trong node mtHairFollow."""
    guides = dict((index, hair_fit._transform(shape)) for index, (_, shape)
                  in hair_generate._guide_connections(node).items() if shape)
    stride = max(1, cmds.getAttr(node + '.bindCount'))
    ids = cmds.getAttr(node + '.bindGuides') or []
    weights = cmds.getAttr(node + '.bindWeights') or []
    return [(k // stride, guides[g]) for k, (g, w) in enumerate(zip(ids, weights))
            if w > 1e-4 and g in guides]


def _guides_of(node, indices):
    return set(guide for index, guide in _bindings(node) if index in indices)


# ---------------------------------------------------------------------------
# Dữ liệu lưu trên Curve
# ---------------------------------------------------------------------------

def _flat(points):
    return [v for p in points for v in (p.x, p.y, p.z)]


def _vectors(values):
    return [om2.MVector(values[i], values[i + 1], values[i + 2]) for i in range(0, len(values), 3)]


def _save(node, data):
    """Ghi dữ liệu groom: phiên bản, degree, số CV, kiểu lọn, số điểm tâm lọn, hệ số co trục, chiều
    xoắn (-1 là đã lật gương), thông số, điểm gieo ngẫu nhiên, pháp tuyến ở gốc, knot, CV của dáng gốc (base), của trục đã chụm mà chưa có sóng (axis),
    của dáng sau cùng (shape), đường tâm lọn. Toạ độ theo object space."""
    values = [DATA_VERSION, data['degree'], len(data['base']), data['link'], len(data['center']),
              data['scale'], data['hand']]
    values += [float(data['style'][key]) for key in STYLE_KEYS]
    values += _flat([data['seed'], data['normal']]) + list(data['knots'])
    for key in ('base', 'axis', 'shape', 'center'):
        values += _flat(data[key])
    if not cmds.attributeQuery(ATTR, node=node, exists=True):
        cmds.addAttr(node, longName=ATTR, dataType='doubleArray', hidden=True)
    cmds.setAttr(node + '.' + ATTR, values, type='doubleArray')


def read(node):
    """Dữ liệu groom của Curve (xem _save()), None nếu Curve chưa có sóng, xoắn, clump."""
    if not cmds.attributeQuery(ATTR, node=node, exists=True):
        return None
    values = list(cmds.getAttr(node + '.' + ATTR) or [])
    if len(values) < 7 or values[0] != DATA_VERSION:
        return None
    degree, count, link, middle = [int(v) for v in values[1:5]]
    sizes = (7, len(STYLE_KEYS), 6, count + degree - 1, 3 * count, 3 * count, 3 * count, 3 * middle)
    if len(values) != sum(sizes):
        return None
    parts, start = [], 0
    for size in sizes:
        parts.append(values[start:start + size])
        start += size
    seed, normal = _vectors(parts[2])
    return {'degree': degree, 'link': link, 'scale': values[5], 'hand': values[6],
            'style': dict(zip(STYLE_KEYS, parts[1])), 'seed': seed, 'normal': normal,
            'knots': parts[3], 'base': _vectors(parts[4]),
            'axis': _vectors(parts[5]), 'shape': _vectors(parts[6]), 'center': _vectors(parts[7])}


def forget(node):
    """Bỏ dữ liệu groom, dáng đang thấy thành dáng gốc. Gọi khi Curve được thay bằng dáng khác hẳn."""
    if cmds.attributeQuery(ATTR, node=node, exists=True):
        cmds.deleteAttr(node + '.' + ATTR)


def settings(node):
    """{khoá thiết lập: giá trị} để hiện lên các ô, None nếu Curve chưa có sóng, xoắn, clump."""
    data = read(node)
    if not data:
        return None
    return dict((key, data['style'][attr] / (factor or 1.0))
                for key, attr, factor in hair_generate.STYLE_ATTRS)


# ---------------------------------------------------------------------------
# Hình học
# ---------------------------------------------------------------------------

class _Basis(object):
    """Đổi qua lại giữa CV và các điểm trên curve, mỗi CV một điểm (điểm Greville). Nhờ vậy độ dời
    tính trên đường curve đổi được thành độ dời CV, đúng với mọi degree và knot."""

    def __init__(self, count, degree, knots):
        self.count, self.degree, self.knots = count, degree, list(knots)
        self.spline = core.Spline(count, degree, knots)
        k, span = self.spline.knots, self.spline.end - self.spline.start
        self.params = [(sum(k[j + 1:j + degree + 1]) / degree - self.spline.start) / span
                       for j in range(count)]
        self.table = [self.spline.basis(u) for u in self.params]
        # Ma trận dải hẹp, khử một lần dùng cho mọi Curve chung knot
        rows = []
        for first, weights in self.table:
            row = [0.0] * count
            row[first:first + len(weights)] = weights
            rows.append(row)
        self.steps = []
        for i in range(count):
            for r in range(i + 1, min(count, i + degree + 1)):
                factor = rows[r][i] / rows[i][i]
                if factor:
                    self.steps.append((r, i, factor))
                    for c in range(i, min(count, i + 2 * degree + 1)):
                        rows[r][c] -= factor * rows[i][c]
        self.rows = rows

    def points(self, cvs, table=None):
        out = []
        for first, weights in table or self.table:
            total = om2.MVector()
            for k, w in enumerate(weights):
                total += om2.MVector(cvs[first + k]) * w
            out.append(total)
        return out

    def solve(self, points):
        """CV của curve đi qua points tại các điểm Greville."""
        out = [om2.MVector(p) for p in points]
        for r, i, factor in self.steps:
            out[r] -= out[i] * factor
        for i in range(self.count - 1, -1, -1):
            row = self.rows[i]
            for c in range(i + 1, min(self.count, i + 2 * self.degree + 1)):
                if row[c]:
                    out[i] -= out[c] * row[c]
            out[i] = out[i] / row[i]
        return out


def _curve(cvs, basis):
    """(MFnNurbsCurve, data) dựng trong bộ nhớ. Phải giữ data còn sống khi dùng curve."""
    data = om2.MFnNurbsCurveData().create()
    fn = om2.MFnNurbsCurve()
    fn.create([om2.MPoint(p) for p in cvs], basis.knots, basis.degree, om2.MFnNurbsCurve.kOpen,
              False, False, data)
    return fn, data


def _along(cvs, basis, fractions):
    """Vị trí u (0 tới 1) trên curve ứng với các tỉ lệ độ dài."""
    fn, _keep = _curve(cvs, basis)
    total = fn.length()
    start, span = basis.spline.start, basis.spline.end - basis.spline.start
    return [min(1.0, max(0.0, (fn.findParamFromLength(total * f) - start) / span)) for f in fractions]


def _polyline(cvs, basis):
    """Đường tâm lọn: các điểm cách đều theo độ dài."""
    places = _along(cvs, basis, [k / float(CENTER_SPANS) for k in range(CENTER_SPANS + 1)])
    return basis.points(cvs, [basis.spline.basis(u) for u in places])


def _on_polyline(points, t):
    place = min(1.0, max(0.0, t)) * (len(points) - 1)
    i = min(int(place), len(points) - 2)
    return points[i] + (points[i + 1] - points[i]) * (place - i)


def _turn(vec, rows):
    return rows[0] * vec.x + rows[1] * vec.y + rows[2] * vec.z


def _nearest_turn(source, target, weights, guess, bias):
    """Phép quay (kể cả lật gương) đưa các vector source sát target nhất, dạng 3 hàng ma trận.
    guess, bias: hướng dùng khi dữ liệu không đủ xác định, ví dụ sóng nằm gọn trong một mặt phẳng."""
    rows = [om2.MVector(), om2.MVector(), om2.MVector()]
    for v, t, w in zip(source, target, weights):
        t = t * w
        rows = [rows[0] + t * v.x, rows[1] + t * v.y, rows[2] + t * v.z]
    size = math.sqrt(sum(r * r for r in rows))
    if size < 1e-12:
        return guess
    rows = [r / size + g * bias for r, g in zip(rows, guess)]
    # Phân rã cực bằng lặp Newton: trung bình ma trận với nghịch đảo chuyển vị của nó
    for _ in range(60):
        other = [rows[1] ^ rows[2], rows[2] ^ rows[0], rows[0] ^ rows[1]]
        det = rows[0] * other[0]
        if abs(det) < 1e-60:
            return guess
        other = [r / det for r in other]
        gain = (sum(r * r for r in other) / sum(r * r for r in rows)) ** 0.25
        new = [(r * gain + o / gain) * 0.5 for r, o in zip(rows, other)]
        moved = max((n - r).length() for n, r in zip(new, rows))
        rows = new
        if moved < 1e-12:
            break
    return rows


def _bends(points):
    """Độ gấp tại từng điểm (sai phân bậc hai): gần như chỉ còn gợn sóng, bỏ được dáng uốn chung."""
    inner = [a - b * 2.0 + c for a, b, c in zip(points, points[1:], points[2:])]
    return [inner[0]] + inner + [inner[-1]]


def _walk(points):
    return sum((b - a).length() for a, b in zip(points, points[1:]))


def _refit(data, current, basis):
    """(base, axis, shape) đã lưu, đổi sang số CV (knot) đang có của Curve."""
    old = _Basis(len(data['base']), data['degree'], data['knots'])
    fn, _keep = _curve(current, basis)
    total = fn.length() or 1.0
    start, span = basis.spline.start, basis.spline.end - basis.spline.start
    places = _along(data['shape'], old, [fn.findLengthFromParam(start + span * u) / total
                                         for u in basis.params])
    table = [old.spline.basis(u) for u in places]
    return [basis.solve(old.points(cvs, table)) for cvs in (data['base'], data['axis'], data['shape'])]


def _recover(data, current, basis, history):
    """Đổi data (xem read()) cho khớp với dáng đang thấy của Curve.

    Curve chưa bị sửa từ lần groom trước thì giữ nguyên. Bị dời, xoay, lật, co giãn cả curve thì dáng
    gốc biến đổi y như vậy. Bị uốn một phần thì làm ngược công thức groom: bỏ sóng (đã xoay theo đúng
    chỗ uốn), giãn trục về độ dài thật rồi bỏ phần chụm. Nhờ vậy kéo ô tiếp thì dáng không bị nhảy.
    Curve bị sửa thì tâm lọn đi theo nó, không còn chụm theo Guide lúc trước nữa.
    """
    base, axis, shape = data['base'], data['axis'], data['shape']
    count = len(current)
    if len(base) != count:
        if history:
            # Độ dời là tweak nằm theo chỉ số CV, curve nguồn đổi số CV thì tweak không đi theo
            shift = [s - b for s, b in zip(shape, base)][:count]
            shift += [om2.MVector()] * (count - len(shift))
            data['base'] = [c - s for c, s in zip(current, shift)]
            return
        base, axis, shape = _refit(data, current, basis)
        data['base'] = base
    size = max(max((p - shape[0]).length() for p in shape), 1e-6)
    if max((c - s).length() for c, s in zip(current, shape)) < 1e-5 * size:
        return
    if data['link'] == LINK_GUIDE:
        data['link'] = LINK_CURVE
    a, b = om2.MVector(), om2.MVector()
    for s, c in zip(shape, current):
        a += s / count
        b += c / count
    unit = [om2.MVector(1, 0, 0), om2.MVector(0, 1, 0), om2.MVector(0, 0, 1)]
    turn = _nearest_turn([s - a for s in shape], [c - b for c in current], [1.0] * count, unit, 1e-8)
    spread = sum((s - a) * (s - a) for s in shape) or 1.0
    scale = sum(_turn(s - a, turn) * (c - b) for s, c in zip(shape, current)) / spread

    def moved(point):
        return b + _turn(point - a, turn) * scale

    if max((moved(s) - c).length() for s, c in zip(shape, current)) < 1e-3 * size:
        data['base'] = [moved(p) for p in base]
        data['center'] = [moved(p) for p in data['center']]
        data['normal'] = _turn(data['normal'], turn)
        # Biên độ đi theo cỡ curve, ô hiện đúng mức sóng đang thấy
        for key in ('waveAmplitude', 'curlRadius'):
            data['style'][key] *= scale
        if turn[0] * (turn[1] ^ turn[2]) < 0.0:
            data['hand'] = -data['hand']
        return
    waves = [p - (shape[0] + (q - shape[0]) * data['scale']) for p, q in zip(shape, axis)]
    turns = [unit] * count
    if count > 3 and max(w.length() for w in waves) > 1e-6 * size:
        old, new = _bends(shape), _bends(current)
        width = max(2.0, 0.08 * count)
        for k in range(count):
            low, high = max(0, int(k - 3 * width)), min(count, int(k + 3 * width) + 1)
            weights = [math.exp(-0.5 * ((i - k) / width) ** 2) for i in range(low, high)]
            turns[k] = _nearest_turn(old[low:high], new[low:high], weights, unit, 0.02)
    data['normal'] = _turn(data['normal'], turns[0])
    scale = data['scale']
    if scale <= strand.MIN_AXIS_SCALE + 1e-6:
        # Sóng quá dày so với độ dài, trục đã co hết mức nên không làm ngược được: trừ thẳng độ dời
        fresh = [c - _turn(p - q, t) for c, p, q, t in zip(current, shape, base, turns)]
    else:
        lines = [c - _turn(w, t) for c, w, t in zip(current, waves, turns)]
        if scale < 1.0:
            # Giữ độ dài: sợi dài bằng trục khi chưa co, nên hệ số co đo được ngay trên dáng đang thấy
            scale = _walk(basis.points(lines)) / max(_walk(basis.points(current)), 1e-9)
            scale = min(1.0, max(strand.MIN_AXIS_SCALE, scale))
        fresh = [current[0] + (p - current[0]) / scale - _turn(q - o, t)
                 for p, q, o, t in zip(lines, axis, base, turns)]
    if data['center']:
        places = [int(round(k * (count - 1) / float(CENTER_SPANS))) for k in range(CENTER_SPANS + 1)]
        data['center'] = [new + _turn(c - old, turns[k]) for c, old, new, k in zip(
            data['center'], _polyline(base, basis), _polyline(fresh, basis), places)]
    data['base'] = fresh


# ---------------------------------------------------------------------------
# Một lần kéo ô
# ---------------------------------------------------------------------------

class _Item(object):
    """Một Curve đang được groom: dáng gốc, thông số, lọn của nó."""

    def __init__(self, node, session):
        self.node, self.session = node, session
        self.shape = guide_display.curve_shape(node)
        self.history = bool(guide_tool._history_source(self.shape))
        self.is_guide = bool(guide_display.guide_transform(node))
        self.load()
        data = read(node)
        current = self.positions()
        # Transform có scale âm cũng là lật gương
        mirror = -1.0 if self.matrix.det3x3() < 0.0 else 1.0
        if data:
            _recover(data, current, self.basis, self.history)
            self.style, self.seed, self.link = data['style'], data['seed'], data['link']
            self.center = [om2.MVector(om2.MPoint(p) * self.matrix) for p in data['center']]
            self.set_base(data['base'])
            self.normal = (data['normal'] * self.matrix).normal()
            self.hand = data['hand'] * mirror
        else:
            self.style = dict((k, float(v)) for k, v in hair_generate.style_from_settings().items())
            self.link, self.center, self.hand = LINK_NONE, [], 1.0
            self.set_base(current)
            # Hướng sóng và độ ngẫu nhiên lấy theo gốc lúc groom lần đầu rồi đi theo Curve, dời hay
            # xoay Curve thì sóng không nhảy
            root = om2.MPoint(self.points[0])
            self.seed = om2.MVector(root)
            self.normal = session.surface.closest(root)[1] if session.surface \
                else (self.points[1] - self.points[0]).normal()
        self.mirror = mirror

    def load(self):
        """Đọc lại curve trong scene (số CV, knot có thể vừa đổi)."""
        cmds.getAttr(self.shape + '.spans')
        self.dag = hair_fit._dag(self.shape)
        fn = om2.MFnNurbsCurve(self.dag)
        self.matrix = self.dag.inclusiveMatrix()
        self.inverse = self.dag.inclusiveMatrixInverse()
        self.basis = self.session.basis(fn.numCVs, fn.degree, fn.knots())

    def positions(self):
        return [om2.MVector(p) for p in om2.MFnNurbsCurve(self.dag).cvPositions(om2.MSpace.kObject)]

    def set_base(self, base):
        self.base = base
        self.world = [om2.MVector(om2.MPoint(p) * self.matrix) for p in base]
        self.points = self.basis.points(self.world)
        walked = [0.0]
        for a, b in zip(self.points, self.points[1:]):
            walked.append(walked[-1] + (b - a).length())
        self.fractions = [w / (walked[-1] or 1.0) for w in walked]
        self.heights = [self.height(p)[0] for p in self.points] if self.session.surface else None

    def height(self, point):
        closest, normal = self.session.surface.closest(om2.MPoint(point))
        return (om2.MPoint(point) - closest) * normal, normal

    def values(self):
        return strand.HairFollowNode._clamp_style([self.style[key] for key in STYLE_KEYS])

    def samples(self):
        """Số điểm cần có để thể hiện đủ sóng, xoắn, 0 nếu không cần thêm."""
        return hair_generate.style_samples(self.style)

    def goal(self):
        """CV (object space) của dáng gốc cộng clump, sóng, xoắn theo thông số đang có."""
        style = self.values()
        self.axis, self.scale = self.base, 1.0
        points = self.points
        amount = style[strand.CLUMP_AMOUNT]
        if amount > 0.0 and self.center and self.link in (LINK_GUIDE, LINK_CURVE):
            points = [p + (_on_polyline(self.center, t) - p) * strand.clump_weight(t, amount)
                      for p, t in zip(points, self.fractions)]
            self.axis = self.moved_cvs(points)
        # Curve đã lật gương thì tính sóng trong gương rồi lật lại, để chiều xoắn không đổi
        def flip(vec):
            return om2.MVector(vec.x * self.hand, vec.y, vec.z)

        shifted = [om2.MPoint(self.seed + flip(p - points[0])) for p in points]
        # Lấy sóng khi chưa co trục (giữ độ dài tắt), rồi co trục riêng để còn làm ngược lại được
        styled = strand.styled_points(shifted, flip(self.normal), style[:6] + (False,))
        waves = [flip(a - b) for a, b in zip(styled, shifted)]
        if style[6] and max(w.length() for w in waves) > 1e-9:
            steps = [b - a for a, b in zip(points, points[1:])]
            self.scale = strand._axis_scale(steps, [b - a for a, b in zip(waves, waves[1:])],
                                            sum(step.length() for step in steps))
        points = [points[0] + (p - points[0]) * self.scale + w for p, w in zip(points, waves)]
        points[0] = self.points[0]
        if max((p - q).length() for p, q in zip(points, self.points)) < 1e-9:
            return self.base
        if self.heights:
            self.lift(points)
        return self.moved_cvs(points)

    def moved_cvs(self, points):
        """CV (object space) để curve đi qua points (toạ độ thế giới) thay cho self.points."""
        moves = self.basis.solve([p - q for p, q in zip(points, self.points)])
        return [p + m * self.inverse for p, m in zip(self.base, moves)]

    def lift(self, points):
        """Điểm bị sóng, clump đẩy chìm vào Proxy thì nâng lại, không cao hơn chỗ cũ của nó."""
        offset = self.session.offset
        for k in range(1, len(points)):
            moved = (points[k] - self.points[k]).length()
            if moved < 1e-9:
                continue
            height, normal = self.height(points[k])
            missing = min(offset, self.heights[k]) - height
            # Dời một đoạn d thì độ cao giảm nhiều nhất là d. Hơn mức đó là đo nhầm ở mép Proxy hở
            if 0.0 < missing <= 1.01 * moved:
                points[k] = points[k] + normal * missing

    def write(self, cvs):
        """Dời CV tới cvs. Curve có history thì controlPoints là độ lệch nên chỉ cộng phần chênh."""
        unit = self.session.unit
        plug = '{}.controlPoints[0:{}]'.format(self.shape, len(cvs) - 1)
        if self.history:
            old = _vectors([v for point in cmds.getAttr(plug) for v in point])
            cvs = [o + (c - n) * unit for o, c, n in zip(old, cvs, self.positions())]
        else:
            cvs = [c * unit for c in cvs]
        cmds.setAttr(plug, *_flat(cvs))

    def raised(self, count):
        """Dữ liệu (cvs, knots, degree) của dáng gốc dựng lại với count CV cách đều."""
        basis = self.session.basis(count, 3, core.uniform_knots(count, 3))
        table = [self.basis.spline.basis(u) for u in _along(self.base, self.basis, basis.params)]
        return basis.solve(self.basis.points(self.base, table)), basis

    def save(self):
        style = self.style
        if not any(style[key] for key in STYLE_KEYS if key not in ('keepLength', 'clumpCount')) \
                and style['clumpCount'] <= 1.0:
            forget(self.node)
            return
        if style['clumpAmount'] <= 0.0:
            # Tắt clump thì lần bật sau chia lọn lại từ đầu
            self.link, self.center = LINK_NONE, []
        center = [om2.MVector(om2.MPoint(p) * self.inverse) for p in self.center]
        _save(self.node, {'degree': self.basis.degree, 'knots': self.basis.knots, 'base': self.base,
                          'axis': self.axis, 'shape': self.positions(), 'scale': self.scale,
                          'style': style, 'seed': self.seed, 'hand': self.hand * self.mirror,
                          'normal': self.normal * self.inverse, 'link': self.link, 'center': center})


class Session(object):
    """Một lần kéo ô (từ lúc bấm tới lúc thả) trên các Curve không phải Curve Generate."""

    def __init__(self, nodes, attr):
        self.attr = attr
        self.bases, self.lines, self.guides = {}, {}, None
        # Số lọn của lần chia gần nhất trong lúc kéo, chưa đổi thì khỏi chia lại
        self.divided = None
        self.unit = om2.MDistance(1.0, om2.MDistance.kCentimeters).asUnits(om2.MDistance.uiUnit())
        self.surface, self.offset = None, 0.0
        proxy = hair_card._proxy_shape() if nodes else None
        if proxy:
            plug = om2.MFnDependencyNode(hair_fit._dag(proxy).node()).findPlug('worldMesh', False)
            self.surface = strand._Surface(plug.elementByLogicalIndex(0).asMObject())
            self.offset = hair_generate._diagonal(proxy) * hair_generate.COLLIDE_OFFSET_RATIO
        self.items = [_Item(node, self) for node in nodes]
        if attr == 'clumpAmount':
            # Guide có thể đã đổi dáng từ lần chụm trước. Kéo ô khác thì giữ tâm lọn cũ cho khỏi nhảy
            for item in self.items:
                if item.link == LINK_GUIDE:
                    self.follow_guide(item)

    def basis(self, count, degree, knots):
        key = (count, degree, tuple(knots))
        if key not in self.bases:
            self.bases[key] = _Basis(count, degree, knots)
        return self.bases[key]

    # ---- Clump ----

    def nearest_guide(self, item):
        """(shape, gốc) của Guide gần gốc Curve nhất, None nếu scene chưa có Guide."""
        if self.guides is None:
            self.guides = hair_generate._guide_roots()
        root = om2.MPoint(item.points[0])
        return min(self.guides, key=lambda g: g[1].distanceTo(root)) if self.guides else None

    def guide_line(self, shape):
        if shape not in self.lines:
            fn = om2.MFnNurbsCurve(hair_fit._dag(shape))
            basis = self.basis(fn.numCVs, fn.degree, fn.knots())
            self.lines[shape] = _polyline([om2.MVector(p) for p in fn.cvPositions(om2.MSpace.kWorld)],
                                          basis)
        return self.lines[shape]

    def follow_guide(self, item):
        """Lọn chụm vào Guide: lấy dáng Guide lúc này (Guide có thể đã đổi từ lần trước)."""
        guide = self.nearest_guide(item)
        if guide:
            item.link, item.center = LINK_GUIDE, self.guide_line(guide[0])

    def split(self, items):
        """Chia lọn như Curve Generate: các Curve cùng Guide gần nhất là một nhóm, mỗi nhóm chia
        thành clumpCount lọn. Guide với nhau, hoặc scene không có Guide, thì cả nhóm đang chọn chụm
        vào Curve ở giữa."""
        groups = {}
        for index, item in enumerate(items):
            guide = None if item.is_guide else self.nearest_guide(item)
            key = (guide[0] if guide else item.is_guide, item.values()[strand.CLUMP_COUNT])
            groups.setdefault(key, (guide, []))[1].append((index, om2.MPoint(item.points[0])))
        for (_, count), (guide, roots) in groups.items():
            middle = om2.MVector()
            for _, root in roots:
                middle += om2.MVector(root)
            seed = guide[1] if guide else om2.MPoint(middle / len(roots))
            leaders, labels = strand.clump_groups(seed, roots, count)
            if leaders == [None] and not guide:
                leaders = [min(roots, key=lambda r: r[1].distanceTo(seed))[0]]
            for index, _ in roots:
                item, leader = items[index], leaders[labels[index]]
                if leader is None:
                    self.follow_guide(item)
                elif len(roots) < 2:
                    item.link, item.center = LINK_NONE, []
                elif leader == index:
                    item.link, item.center = LINK_SELF, []
                else:
                    item.link = LINK_CURVE
                    item.center = _polyline(items[leader].world, items[leader].basis)

    # ---- Kéo và thả ----

    def apply(self, value):
        """Đang kéo: đổi dáng mọi Curve theo giá trị mới của thông số."""
        for item in self.items:
            item.style[self.attr] = float(value)
        if self.attr == 'clumpCount' and self.divided != int(round(value)):
            self.divided = int(round(value))
            self.split(self.items)
        elif self.attr == 'clumpAmount' and value > 0.0 and not self.divided:
            # Curve đã có lọn thì ở nguyên lọn cũ, chỉ chia lọn cho Curve mới
            self.divided = True
            self.split([item for item in self.items if item.link == LINK_NONE])
        for item in self.items:
            item.write(item.goal())

    def finish(self, value):
        """Thả chuột: tăng số CV cho đủ thể hiện sóng rồi lưu dữ liệu lên Curve. Trả về dict số Curve:
        'raised' (đã tăng CV), 'short' (thiếu CV nhưng có history nên không tăng được), 'alone'
        (Clump không có Guide hay Curve nào để chụm vào)."""
        self.apply(value)
        wanted, short = {}, 0
        for item in self.items:
            need = item.samples() + 2
            if need <= max(item.basis.count, 2):
                continue
            if item.history or cmds.nodeType(item.shape) != 'nurbsCurve':
                short += 1
            else:
                wanted.setdefault(need, []).append(item)
        raised = 0
        for need, items in sorted(wanted.items()):
            raised += len(items)
            self.raise_cvs(items, need)
        for item in self.items:
            item.save()
        raised += self.raise_followers()
        alone = sum(1 for item in self.items if item.link == LINK_NONE) \
            if self.attr == 'clumpAmount' and value > 0.0 else 0
        return {'raised': raised, 'short': short, 'alone': alone}

    def raise_cvs(self, items, count):
        sources, bases = {}, {}
        for item in items:
            base, basis = item.raised(count)
            bases[item.node] = base
            sources[item.node] = ([(p.x, p.y, p.z) for p in (v * self.unit for v in base)],
                                  basis.knots, basis.degree)
        guide_tool.rebuild_guides(sources, count)
        for item in items:
            item.load()
            item.set_base(bases[item.node])
            item.write(item.goal())
            gs_card_layers.spread_offsets(item.shape)

    def raise_followers(self):
        """Curve Generate bám Guide vừa có sóng: tăng số CV của chúng cho đủ theo dáng Guide."""
        need = dict((item.node, item.samples()) for item in self.items
                    if item.is_guide and item.samples())
        total = 0
        for node in (cmds.ls(type=hair_generate.FOLLOW_NODE) or []) if need else []:
            extra = {}
            for index, guide in _bindings(node):
                if guide in need:
                    extra[index] = max(extra.get(index, 0), need[guide])
            if extra:
                total += hair_generate.ensure_style_samples(node, sorted(extra), extra)
        return total
