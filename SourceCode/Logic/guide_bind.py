# -*- coding: utf-8 -*-
"""Gắn Curve có sẵn (ví dụ curve có card của tool khác như GS CurveTools) vào Guide.

Curve được gắn bằng deformer mtGuideBind (plugin SourceCode/Plugins/MT_GuideBind.py): giữ
nguyên dáng, số CV và mọi thứ phía sau curve (mesh card của tool khác), chỉ cộng thêm chuyển
động của Guide. Mỗi Curve theo các Guide gần gốc (cv[0]) nhất, trọng số như Curve Generate.

- Bind: gắn các Curve đang chọn (chọn curve, mesh card hay group card đều được). Curve đã gắn
  thì gắn lại theo Guide hiện tại, giữ dáng đang thấy.
- Unbind: gỡ khỏi Guide, giữ dáng đang thấy.
- Snap To Guides: chọn 1 curve mẫu (curve, mesh card hay group card) rồi chọn các Guide; mỗi
  Guide nhận một bản sao của curve mẫu (kèm card), gốc trùng gốc Guide, trục chính kéo dài
  bằng Guide và uốn theo Guide, phần sóng, xoắn của curve mẫu giữ nguyên quanh trục mới. Bản
  sao được gắn luôn vào Guide đó. Curve mẫu giữ nguyên.
- Curve Generate đã bám Guide sẵn, và Guide, thì không gắn.

Trục chính của curve: đa thức bậc thấp (tối đa bậc 3) khớp bình phương tối thiểu với các CV
theo tỉ lệ độ dài, nên curve nằm nghiêng hay cong đều tìm được trục (Curve Warp của Maya, Curve
modifier của Blender, Bind của GS CurveTools thì bắt vật mẫu nằm dọc trục X, Y hoặc Z). Lò xo
từ khoảng một vòng trở lên thì trục là đường giữa lò xo. Độ lệch của CV so với trục tính trong
hệ trục trượt dọc trục (parallel transport) rồi gắn lại lên hệ trục trượt dọc Guide.
"""
from __future__ import division

import math
import os

import maya.api.OpenMaya as om2
import maya.cmds as cmds

from SourceCode.Logic import guide_display, hair_generate, hair_card, curve_duplicate


PLUGIN = 'MT_GuideBind'
NODE = 'mtGuideBind'
NODE_NAME = 'guideBind#'
BIND_CHUNK = 'MT_BindToGuides'
UNBIND_CHUNK = 'MT_UnbindFromGuides'
SNAP_CHUNK = 'MT_SnapToGuides'
LENGTHS_ATTR = 'bindLengths'
# Số điểm mẫu dọc trục chính và dọc Guide khi chuyển curve sang Guide
AXIS_SAMPLES = 200
# Đoạn gốc (tỉ lệ độ dài) mà độ lệch so với trục giảm dần về 0 để gốc curve trùng gốc Guide
ROOT_BLEND = 0.15

_PLUGIN_STATE = globals().get('_PLUGIN_STATE', {'mtime': None})


# ---------------------------------------------------------------------------
# Plugin
# ---------------------------------------------------------------------------

def _plugin_path():
    logic_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(logic_dir), 'Plugins', PLUGIN + '.py').replace('\\', '/')


def _plugin_loaded():
    try:
        return bool(cmds.pluginInfo(PLUGIN, query=True, loaded=True))
    except RuntimeError:
        return False


def load_plugin():
    """Nạp plugin mtGuideBind và bật autoload. File plugin đã sửa thì nạp lại nếu scene chưa
    có node (scene còn node thì báo phải mở scene mới)."""
    path = _plugin_path()
    if not os.path.isfile(path):
        raise RuntimeError(u"Không tìm thấy plugin: {}".format(path))
    mtime = os.path.getmtime(path)
    if _plugin_loaded():
        loaded = cmds.pluginInfo(PLUGIN, query=True, path=True) or ''
        same = os.path.normcase(os.path.abspath(loaded)) == os.path.normcase(os.path.abspath(path))
        if same and _PLUGIN_STATE.get('mtime') in (None, mtime):
            _PLUGIN_STATE['mtime'] = mtime
            return
        if cmds.ls(type=NODE):
            cmds.warning(u"Plugin {} đã đổi nhưng scene còn Curve đã gắn nên vẫn chạy bản cũ. "
                         u"Mở scene mới để nạp bản mới.".format(PLUGIN))
            _PLUGIN_STATE['mtime'] = mtime
            return
        try:
            cmds.unloadPlugin(PLUGIN, force=True)
        except RuntimeError:
            cmds.warning(u"Chưa gỡ được plugin {} cũ, hãy khởi động lại Maya.".format(PLUGIN))
            return
    cmds.loadPlugin(path, quiet=True)
    _PLUGIN_STATE['mtime'] = mtime
    try:
        cmds.pluginInfo(path, edit=True, autoload=True)
    except RuntimeError:
        pass


# ---------------------------------------------------------------------------
# Tra cứu
# ---------------------------------------------------------------------------

def _long(node):
    found = cmds.ls(node, long=True) if node else None
    return found[0] if found else None


def bind_node(shape):
    """Node mtGuideBind đang deform curve shape, không có thì None."""
    if not _plugin_loaded() or not cmds.objExists(shape):
        return None
    nodes = cmds.ls(cmds.listHistory(shape, pruneDagObjects=True) or [], type=NODE) or []
    return nodes[0] if nodes else None


def _is_generate(shape):
    """Curve Generate (create nối từ node mtHairFollow): đã bám Guide sẵn."""
    try:
        return bool(cmds.listConnections(shape + '.create', source=True, destination=False,
                                         type=hair_generate.FOLLOW_NODE))
    except (RuntimeError, ValueError):
        return False


def _curves_near_mesh(mesh):
    """Curve tạo ra mesh card của tool khác: curve nằm cùng group với mesh (kiểu
    gsCard1 > pathCurve1, geoCard1), không có thì curve trong history của mesh."""
    transform = cmds.listRelatives(mesh, parent=True, fullPath=True) or []
    parent = cmds.listRelatives(transform, parent=True, fullPath=True) if transform else None
    if parent:
        siblings = cmds.listRelatives(parent[0], children=True, fullPath=True,
                                      type='transform') or []
        found = cmds.listRelatives(siblings, shapes=True, type='nurbsCurve', fullPath=True,
                                   noIntermediate=True) if siblings else None
        if found:
            return found
    history = cmds.listHistory(mesh) or []
    return cmds.ls(history, type='nurbsCurve', long=True, noIntermediate=True) or []


def selected_curve_shapes(items=None):
    """(shape gắn được, số curve bỏ qua vì là Guide hoặc Curve Generate) trong vùng chọn
    (hoặc trong items). Nhận curve, CV, mesh card và group (lấy mọi curve, mesh card bên trong)."""
    if items is None:
        items = set(cmds.ls(selection=True, long=True, objectsOnly=True) or [])
        items.update(cmds.ls(hilite=True, long=True) or [])
    if not items:
        return [], 0
    items = list(items)
    curves = set(cmds.ls(items, type='nurbsCurve', long=True, noIntermediate=True) or [])
    curves.update(cmds.listRelatives(items, allDescendents=True, type='nurbsCurve',
                                     fullPath=True, noIntermediate=True) or [])
    meshes = set(cmds.ls(items, type='mesh', long=True, noIntermediate=True) or [])
    meshes.update(cmds.listRelatives(items, allDescendents=True, type='mesh',
                                     fullPath=True, noIntermediate=True) or [])
    for mesh in meshes:
        curves.update(_long(c) for c in _curves_near_mesh(mesh))
    curves.discard(None)
    result, skipped = [], 0
    plain = set(guide_display.plain_curve_shapes(list(curves)))
    for shape in sorted(curves):
        if shape not in plain or _is_generate(shape):
            skipped += 1
            continue
        result.append(shape)
    return result, skipped


def bound_shapes():
    """Mọi curve shape đang gắn Guide."""
    if not _plugin_loaded():
        return []
    shapes = []
    for node in cmds.ls(type=NODE) or []:
        for shape in cmds.deformer(node, query=True, geometry=True) or []:
            name = _long(shape)
            if name and name not in shapes:
                shapes.append(name)
    return shapes


# ---------------------------------------------------------------------------
# Trục chính của curve và chuyển curve sang Guide
# ---------------------------------------------------------------------------

def _length_fractions(points):
    """Tỉ lệ độ dài (0..1) dọc đường gấp khúc qua các điểm."""
    lengths = [0.0]
    for k in range(1, len(points)):
        lengths.append(lengths[-1] + points[k].distanceTo(points[k - 1]))
    total = lengths[-1]
    if total < 1e-9:
        return [k / float(max(len(points) - 1, 1)) for k in range(len(points))]
    return [l / total for l in lengths]


def _solve(matrix, rhs):
    """Giải hệ tuyến tính nhỏ (khử Gauss, chọn trụ), rhs là danh sách vector 3 thành phần.
    Trả về danh sách nghiệm hoặc None nếu suy biến."""
    size = len(matrix)
    a = [list(matrix[r]) + list(rhs[r]) for r in range(size)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(size):
            if r != col:
                f = a[r][col] / a[col][col]
                for c in range(col, size + 3):
                    a[r][c] -= f * a[col][c]
    return [[a[r][size + c] / a[r][r] for c in range(3)] for r in range(size)]


class _Axis(object):
    """Trục chính của curve: đa thức A(t) bậc thấp khớp với các CV theo tỉ lệ độ dài t, cộng
    phần nắn ở đoạn gốc để trục đi qua CV gốc (độ lệch ở gốc bằng 0)."""

    def __init__(self, points):
        self.points = points
        self.ts = _length_fractions(points)
        degree = max(1, min(3, len(points) - 2))
        size = degree + 1
        matrix = [[sum(t ** (a + b) for t in self.ts) for b in range(size)] for a in range(size)]
        rhs = [[sum((t ** a) * p[c] for t, p in zip(self.ts, points)) for c in range(3)]
               for a in range(size)]
        self.coeffs = _solve(matrix, rhs)
        if self.coeffs is None:
            # Suy biến (CV trùng nhau...): trục thẳng từ gốc tới ngọn
            root, tip = points[0], points[-1]
            self.coeffs = [[root.x, root.y, root.z],
                           [tip.x - root.x, tip.y - root.y, tip.z - root.z]]
        start = self._raw(0.0)
        self.root_shift = om2.MVector(points[0]) - om2.MVector(start)

    def _raw(self, t):
        v = [0.0, 0.0, 0.0]
        for a, coeff in enumerate(self.coeffs):
            f = t ** a
            for c in range(3):
                v[c] += coeff[c] * f
        return om2.MPoint(v[0], v[1], v[2])

    def point(self, t):
        """Điểm trên trục tại tỉ lệ t, đoạn gốc được nắn dần về CV gốc."""
        x = min(t / ROOT_BLEND, 1.0) if ROOT_BLEND > 0.0 else 1.0
        fade = 1.0 - x * x * (3.0 - 2.0 * x)
        return self._raw(t) + self.root_shift * fade

    def samples(self):
        """(điểm mẫu dọc trục, độ dài cộng dồn tại từng điểm)."""
        points = [self.point(j / float(AXIS_SAMPLES - 1)) for j in range(AXIS_SAMPLES)]
        lengths = [0.0]
        for j in range(1, AXIS_SAMPLES):
            lengths.append(lengths[-1] + points[j].distanceTo(points[j - 1]))
        return points, lengths


def _lookup(values, t):
    """(chỉ số i, phần lẻ a) để nội suy giữa values[i] và values[i + 1] tại tỉ lệ t."""
    x = min(max(t, 0.0), 1.0) * (len(values) - 1)
    i = min(int(x), len(values) - 2)
    return i, x - i


def axis_lengths(points):
    """Khoảng cách dọc trục chính từ gốc tới từng CV (cho bindLengths của plugin)."""
    if len(points) < 2:
        return [0.0] * len(points)
    axis = _Axis(points)
    _, lengths = axis.samples()
    result = []
    for t in axis.ts:
        i, a = _lookup(lengths, t)
        result.append(lengths[i] + (lengths[i + 1] - lengths[i]) * a)
    return result


def _any_perpendicular(t):
    axes = (om2.MVector(1, 0, 0), om2.MVector(0, 1, 0), om2.MVector(0, 0, 1))
    axis = min(axes, key=lambda v: abs(v * t))
    return (t ^ axis).normal()


def _transport(points, up=None):
    """Hệ trục trượt dọc các điểm: [(tiếp tuyến T, trục lên U, trục ngang S = T x U)].
    up: trục lên mong muốn ở điểm đầu (None thì tự chọn)."""
    count = len(points)
    tangents = []
    previous = om2.MVector(1, 0, 0)
    for k in range(count):
        vec = points[min(k + 1, count - 1)] - points[max(k - 1, 0)]
        tangent = vec.normal() if vec.length() > 1e-12 else previous
        tangents.append(tangent)
        previous = tangent
    u = None
    if up is not None:
        projected = up - tangents[0] * (up * tangents[0])
        if projected.length() > 1e-6:
            u = projected.normal()
    if u is None:
        u = _any_perpendicular(tangents[0])
    frames = []
    for tangent in tangents:
        projected = u - tangent * (u * tangent)
        if projected.length() > 1e-9:
            u = projected.normal()
        frames.append((tangent, u, (tangent ^ u).normal()))
    return frames


def _frame_at(frames, i, a):
    """Hệ trục nội suy giữa frames[i] và frames[i + 1], trực chuẩn lại."""
    t0, u0, _ = frames[i]
    t1, u1, _ = frames[i + 1]
    tangent = (t0 * (1.0 - a) + t1 * a).normal()
    u = u0 * (1.0 - a) + u1 * a
    u = (u - tangent * (u * tangent)).normal()
    return tangent, u, (tangent ^ u).normal()


def _guide_up(points, proxy):
    """Trục lên ở gốc Guide sao cho trục ngang S nằm song song bề mặt Proxy, vuông góc với
    hướng sợi: S = (gốc -> ngọn) x pháp tuyến. Guide mọc theo pháp tuyến nên không dùng thẳng
    pháp tuyến làm trục lên (suy biến). Không có Proxy thì None (tự chọn)."""
    if not proxy:
        return None
    try:
        normal = om2.MVector(om2.MFnMesh(_dag_path(proxy)).getClosestNormal(
            points[0], om2.MSpace.kWorld)[0]).normal()
    except RuntimeError:
        return None
    chord = points[-1] - points[0]
    tangent = points[min(1, len(points) - 1)] - points[0]
    if chord.length() < 1e-9 or tangent.length() < 1e-9:
        return None
    side = chord.normal() ^ normal
    if side.length() < 1e-3:
        return None
    tangent = tangent.normal()
    side = side - tangent * (side * tangent)
    if side.length() < 1e-6:
        return None
    # S = T x U nên U = S x T
    return (side.normal() ^ tangent).normal()


def _guide_samples(shape):
    """Điểm mẫu cách đều theo độ dài dọc Guide (toạ độ thế giới)."""
    fn = om2.MFnNurbsCurve(_dag_path(shape))
    length = fn.length()
    if length < 1e-9:
        return None
    return [fn.getPointAtParam(fn.findParamFromLength(length * j / float(AXIS_SAMPLES - 1)),
                               om2.MSpace.kWorld)
            for j in range(AXIS_SAMPLES)]


def transfer_points(points, guide_points, up=None):
    """Chuyển các CV (toạ độ thế giới) sang Guide: gốc trùng gốc Guide, trục chính kéo dài bằng
    Guide và uốn theo Guide, độ lệch so với trục giữ nguyên độ lớn.

    Hướng lệch chính của curve (mặt phẳng sóng) đặt theo trục ngang S của Guide (song song bề
    mặt khi có up từ _guide_up). Trả về (CV mới, khoảng cách dọc Guide của từng CV)."""
    axis = _Axis(points)
    axis_points, axis_lengths_ = axis.samples()
    total = axis_lengths_[-1]
    source_frames = _transport(axis_points)
    offsets, positions = [], []
    for k, p in enumerate(points):
        t = axis.ts[k]
        i, a = _lookup(axis_points, t)
        tangent, u, side = _frame_at(source_frames, i, a)
        offset = p - axis.point(t)
        offsets.append((offset * tangent, offset * u, offset * side))
        length = axis_lengths_[i] + (axis_lengths_[i + 1] - axis_lengths_[i]) * a
        positions.append(length / total if total > 1e-9 else axis.ts[k])

    # Hướng lệch chính (phân tích thành phần chính trên mặt U, S) quay về trục S
    cuu = sum(o[1] * o[1] for o in offsets)
    css = sum(o[2] * o[2] for o in offsets)
    cus = sum(o[1] * o[2] for o in offsets)
    angle = 0.5 * math.atan2(2.0 * cus, cuu - css)
    c, s = math.cos(angle), math.sin(angle)
    # Trục mới: S' = c.U + s.S (hướng lệch chính), U' = s.U - c.S (để S' = T x U')
    offsets = [(o[0], s * o[1] - c * o[2], c * o[1] + s * o[2]) for o in offsets]

    guide_lengths = [0.0]
    for j in range(1, len(guide_points)):
        guide_lengths.append(guide_lengths[-1] + guide_points[j].distanceTo(guide_points[j - 1]))
    guide_frames = _transport(guide_points, up)
    result, lengths = [], []
    for k, (ot, ou, os_) in enumerate(offsets):
        i, a = _lookup(guide_points, positions[k])
        base = guide_points[i] + (guide_points[i + 1] - guide_points[i]) * a
        tangent, u, side = _frame_at(guide_frames, i, a)
        result.append(base + tangent * ot + u * ou + side * os_)
        lengths.append(guide_lengths[i] + (guide_lengths[i + 1] - guide_lengths[i]) * a)
    result[0] = om2.MPoint(guide_points[0])
    return result, lengths


# ---------------------------------------------------------------------------
# Gắn, gỡ
# ---------------------------------------------------------------------------

def _curve_shape(node):
    """Shape curve (tên dài, bỏ intermediate) của node là transform hoặc shape, không có thì None."""
    if not node or not cmds.objExists(node):
        return None
    if cmds.objectType(node, isType='nurbsCurve'):
        return _long(node)
    shapes = cmds.listRelatives(node, shapes=True, type='nurbsCurve', fullPath=True,
                                noIntermediate=True) or []
    return shapes[0] if shapes else None


def _dag_path(node):
    selection = om2.MSelectionList()
    selection.add(node)
    return selection.getDagPath(0)


def _rest_values(shape):
    """Dáng nghỉ của Guide cho restGuides: [bậc, số CV, x y z từng CV (thế giới), các knot].
    Plugin dựng lại curve từ mảng này và lấy mẫu giống hệt dáng hiện tại của Guide."""
    fn = om2.MFnNurbsCurve(_dag_path(shape))
    values = [float(fn.degree), float(fn.numCVs)]
    for p in fn.cvPositions(om2.MSpace.kWorld):
        values.extend((p.x, p.y, p.z))
    values.extend(fn.knots())
    return values


def _world_cvs(shape):
    fn = om2.MFnNurbsCurve(_dag_path(shape))
    return [om2.MPoint(p) for p in fn.cvPositions(om2.MSpace.kWorld)]


def _root(shape):
    return om2.MFnNurbsCurve(_dag_path(shape)).cvPosition(0, om2.MSpace.kWorld)


def _set_world_cvs(shape, points):
    """Đặt lại vị trí CV (có undo) theo toạ độ thế giới."""
    for k, p in enumerate(points):
        cmds.xform('{}.cv[{}]'.format(shape, k), worldSpace=True, translation=(p.x, p.y, p.z))


def _unbind(shapes):
    """Gỡ deformer khỏi các curve, giữ dáng đang thấy. Node không còn curve nào thì xoá."""
    saved = []
    by_node = {}
    for shape in shapes:
        node = bind_node(shape)
        if not node:
            continue
        saved.append((shape, _world_cvs(shape)))
        by_node.setdefault(node, []).append(shape)
    for node, members in by_node.items():
        cmds.deformer(node, edit=True, remove=True, geometry=members)
        if cmds.objExists(node) and not cmds.deformer(node, query=True, geometry=True):
            cmds.delete(node)
    for shape, points in saved:
        _set_world_cvs(shape, points)
    return len(saved)


def _create_node(shapes, binds, guides, lengths=None):
    """Một node mtGuideBind cho các curve shapes. binds: [(chỉ số Guide, trọng số)] của từng
    curve theo danh sách guides. lengths: khoảng cách dọc trục chính của từng CV, mỗi curve
    một danh sách (bỏ qua nếu plugin đang nạp là bản cũ chưa có bindLengths)."""
    used = sorted(set(index for pairs in binds for index, _ in pairs))
    local = dict((index, k) for k, index in enumerate(used))
    node = cmds.deformer(shapes, type=NODE, name=NODE_NAME)[0]
    for index in used:
        guide_shape = guides[index][0]
        k = local[index]
        cmds.setAttr('{}.restGuides[{}]'.format(node, k), _rest_values(guide_shape),
                     type='doubleArray')
        cmds.connectAttr(guide_shape + '.worldSpace[0]', '{}.inGuides[{}]'.format(node, k))
    geometry = [_long(g) for g in cmds.deformer(node, query=True, geometry=True) or []]
    indices = cmds.deformer(node, query=True, geometryIndices=True) or []
    index_of = dict(zip(geometry, indices))
    has_lengths = cmds.attributeQuery(LENGTHS_ATTR, node=node, exists=True)
    for n, (shape, pairs) in enumerate(zip(shapes, binds)):
        i = index_of.get(shape)
        if i is None:
            continue
        cmds.setAttr('{}.bindGuides[{}]'.format(node, i), [local[g] for g, _ in pairs],
                     type='Int32Array')
        cmds.setAttr('{}.bindWeights[{}]'.format(node, i), [w for _, w in pairs],
                     type='doubleArray')
        if lengths is not None and has_lengths:
            cmds.setAttr('{}.{}[{}]'.format(node, LENGTHS_ATTR, i), lengths[n],
                         type='doubleArray')
    return node


def _has_lengths_attr():
    """Plugin đang nạp đã có bindLengths chưa (scene còn node bản cũ thì vẫn chạy bản cũ)."""
    try:
        return LENGTHS_ATTR in (cmds.attributeInfo(all=True, type=NODE) or [])
    except RuntimeError:
        return False


def bind(shapes):
    """Gắn các curve shape vào Guide gần gốc nhất. Curve đã gắn thì gỡ (giữ dáng) rồi gắn lại.

    Curve chia nhóm theo Guide có trọng số lớn nhất, mỗi nhóm một node: kéo một Guide thì
    Maya chỉ tính lại các node có nối Guide đó, không phải mọi curve đã gắn.
    Trả về danh sách node mtGuideBind mới."""
    load_plugin()
    guides = hair_generate._guide_roots()
    if not guides:
        raise RuntimeError(u"Scene chưa có Guide. Tạo Guide ở tab Curves trước.")
    shapes = [_curve_shape(s) for s in shapes]
    shapes = [s for s in shapes if s]
    if not shapes:
        return []
    _unbind([s for s in shapes if bind_node(s)])
    groups = {}
    for shape in shapes:
        pairs = hair_generate._guide_weights(_root(shape), guides)
        main = max(pairs, key=lambda pair: pair[1])[0]
        groups.setdefault(main, ([], [], []))
        groups[main][0].append(shape)
        groups[main][1].append(pairs)
        groups[main][2].append(axis_lengths(_world_cvs(shape)))
    return [_create_node(members, binds, guides, lengths)
            for members, binds, lengths in groups.values()]


def bind_selected():
    """Gắn các curve đang chọn. Trả về (số curve đã gắn, số curve bỏ qua)."""
    shapes, skipped = selected_curve_shapes()
    if not shapes:
        return 0, skipped
    cmds.undoInfo(openChunk=True, chunkName=BIND_CHUNK)
    try:
        bind(shapes)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(shapes), skipped


def unbind_selected():
    """Gỡ các curve đang chọn khỏi Guide, giữ dáng. Không chọn gì thì gỡ mọi curve.
    Trả về số curve đã gỡ."""
    if not _plugin_loaded():
        return 0
    if cmds.ls(selection=True):
        shapes, _ = selected_curve_shapes()
    else:
        shapes = bound_shapes()
    shapes = [s for s in shapes if bind_node(s)]
    if not shapes:
        return 0
    cmds.undoInfo(openChunk=True, chunkName=UNBIND_CHUNK)
    try:
        return _unbind(shapes)
    finally:
        cmds.undoInfo(closeChunk=True)


# ---------------------------------------------------------------------------
# Snap To Guides: nhân bản curve mẫu lên từng Guide
# ---------------------------------------------------------------------------

def _guides_in(items):
    """Transform Guide trong items (kể cả Guide nằm trong group được chọn), giữ thứ tự."""
    result = []
    for item in items:
        found = [guide_display.guide_transform(item)]
        if not found[0] and cmds.objectType(item) == 'transform':
            found = [guide_display.guide_transform(c) for c in
                     cmds.listRelatives(item, allDescendents=True, type='transform',
                                        fullPath=True) or []]
        for guide in found:
            if guide and guide not in result:
                result.append(guide)
    return result


def _foreign_card_group(shape):
    """Group card của tool khác chứa curve (kiểu gsCard1 > pathCurve1, geoCard1): group cha
    của curve có mesh mà history có curve này. Không có thì None."""
    transform = cmds.listRelatives(shape, parent=True, fullPath=True) or []
    group = cmds.listRelatives(transform, parent=True, fullPath=True) if transform else None
    if not group:
        return None
    meshes = cmds.listRelatives(group[0], allDescendents=True, type='mesh', fullPath=True,
                                noIntermediate=True) or []
    for mesh in meshes:
        history = cmds.ls(cmds.listHistory(mesh) or [], type='nurbsCurve', long=True) or []
        if shape in history:
            return group[0]
    return None


def _outside_upstream(group):
    """Node DAG nằm ngoài group mà mesh trong group lấy dữ liệu từ đó (duplicate kèm upstream
    sẽ nhân cả chúng ra ngoài group)."""
    inside = set(cmds.listRelatives(group, allDescendents=True, fullPath=True) or [])
    inside.add(group)
    meshes = cmds.listRelatives(group, allDescendents=True, type='mesh', fullPath=True,
                                noIntermediate=True) or []
    outside = []
    for node in cmds.ls(cmds.listHistory(meshes) or [], dagObjects=True, long=True) or []:
        if node not in inside and node not in outside:
            outside.append(node)
    return outside


def _source_kind(shape):
    """Cách nhân bản curve mẫu: ('card', None) card của MT_HairCard, ('group', group) card của
    tool khác, ('curve', None) curve thường. Báo lỗi nếu không nhân bản được."""
    if hair_card.node_of_curve(shape):
        return 'card', None
    group = _foreign_card_group(shape)
    if group:
        outside = _outside_upstream(group)
        if outside:
            raise RuntimeError(u"Card của curve mẫu lấy dữ liệu từ node nằm ngoài group {} ({}): "
                               u"nhân bản sẽ nhân cả các node đó.".format(
                                   group.split('|')[-1], ', '.join(n.split('|')[-1] for n in outside[:3])))
        return 'group', group
    return 'curve', None


def _duplicate_source(shape, kind, group):
    """Một bản sao của curve mẫu (kèm card). Trả về (node trên cùng của bản sao, curve shape)."""
    if kind == 'group':
        new_group = cmds.ls(cmds.duplicate(group, upstreamNodes=True, returnRootsOnly=True)[0],
                            long=True)[0]
        relative = shape[len(group):]
        new_shape = new_group + relative
        if not cmds.objExists(new_shape):
            raise RuntimeError(u"Không tìm thấy curve trong bản sao của {}.".format(group))
        return new_group, _long(new_shape)
    transform = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
    new_transform, new_shape = curve_duplicate._duplicate_transform(transform)
    if kind == 'card':
        moved = hair_card.duplicate_card(shape, new_shape)
        if moved:
            new_transform = _long(moved)
            new_shape = _curve_shape(new_transform)
            group_of = cmds.listRelatives(new_transform, parent=True, fullPath=True) or []
            return (group_of[0] if group_of else new_transform), new_shape
    return new_transform, new_shape


def snap_to_guides(shape, guides):
    """Nhân bản curve mẫu shape lên từng Guide trong guides (transform hoặc shape): gốc trùng
    gốc Guide, trục chính dài bằng Guide và uốn theo Guide, giữ sóng, xoắn; bản sao gắn luôn
    vào Guide đó. Trả về danh sách node trên cùng của các bản sao."""
    load_plugin()
    if not _has_lengths_attr():
        raise RuntimeError(u"Plugin {} đang chạy bản cũ vì scene còn curve đã gắn. Lưu scene, "
                           u"mở scene mới rồi mở lại để nạp bản mới.".format(PLUGIN))
    shape = _curve_shape(shape)
    if not shape:
        raise RuntimeError(u"Không tìm thấy curve mẫu.")
    if bind_node(shape):
        raise RuntimeError(u"Curve mẫu đang gắn Guide: bấm Unbind cho curve mẫu trước.")
    kind, group = _source_kind(shape)
    points = _world_cvs(shape)
    if len(points) < 2:
        raise RuntimeError(u"Curve mẫu quá ít CV.")
    proxy = hair_card._proxy_shape()
    results = []
    for guide in guides:
        guide_shape = _curve_shape(guide)
        if not guide_shape:
            continue
        samples = _guide_samples(guide_shape)
        if samples is None:
            continue
        top, new_shape = _duplicate_source(shape, kind, group)
        new_points, lengths = transfer_points(points, samples, _guide_up(samples, proxy))
        _set_world_cvs(new_shape, new_points)
        _create_node([new_shape], [[(0, 1.0)]], [(guide_shape, samples[0])], [lengths])
        results.append(top)
    return results


def snap_selected():
    """Snap To Guides theo vùng chọn: 1 curve mẫu (curve, mesh card hay group card) và các
    Guide. Trả về danh sách bản sao; báo lỗi RuntimeError khi vùng chọn không đúng."""
    items = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    guides = _guides_in(items)
    guide_set = set(guides)
    others = [i for i in items if i not in guide_set and not _guides_in([i])]
    shapes, _ = selected_curve_shapes(others)
    if not guides:
        raise RuntimeError(u"Chọn 1 curve mẫu rồi chọn thêm các Guide cần nhận curve.")
    if not shapes:
        raise RuntimeError(u"Chưa chọn curve mẫu (curve, mesh card hoặc group card; không "
                           u"dùng Curve Generate).")
    if len(shapes) > 1:
        raise RuntimeError(u"Chỉ chọn 1 curve mẫu (đang chọn {}).".format(len(shapes)))
    cmds.undoInfo(openChunk=True, chunkName=SNAP_CHUNK)
    try:
        results = snap_to_guides(shapes[0], guides)
        if results:
            cmds.select(results, replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    return results
