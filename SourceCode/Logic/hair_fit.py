# -*- coding: utf-8 -*-
"""Fit To Hair Block: căn chỉnh Curve theo khối tóc mẫu, chạy hoàn toàn bằng script trong Maya.

File này lo phần scene: chọn mesh và Curve, giữ Curve sửa tay, ghi dáng mới, Undo. Phần tính
toán nằm ở hair_fit_core.py, không cần cài thêm thư viện nào.

- Lựa chọn của người dùng lưu bằng attr trên chính node (giống Proxy và Guide) nên theo scene:
  Hair Block, Head Mesh (bỏ trống thì dùng Proxy Mesh), Part Line, nhóm Curve (bỏ trống thì
  mọi Curve Generate) và các Curve giữ nguyên.
- Curve Generate có history: controlPoints là độ lệch cộng thêm vào dáng của node, nên phải
  cộng phần chênh chứ không đặt thẳng vị trí. Cách này đúng cả với Curve không có history, và
  Curve vẫn bám Guide sau khi căn chỉnh.
- Mỗi lần căn chỉnh là một bước Undo. Phần tính lâu chạy trước khi sửa scene, nên bấm Esc
  giữa chừng thì scene chưa thay đổi gì.
"""
from __future__ import division, unicode_literals

import maya.cmds as cmds
import maya.mel as mel
import maya.api.OpenMaya as om2

from SourceCode.Logic import guide_display
from SourceCode.Logic import guide_tool
from SourceCode.Logic import hair_generate
from SourceCode.Logic import hair_fit_core as core


PROXY_ATTR = 'isHairCardProxy'
KEEP_ATTR = 'isHairFitKeep'
# controlPoints ngay sau lần căn chỉnh gần nhất: khác đi nghĩa là Curve đã được sửa tay
SHAPE_ATTR = 'hairFitShape'
# Các lựa chọn lưu trong scene: tên vai trò và attr đánh dấu
ROLES = {'block': 'isHairFitBlock', 'head': 'isHairFitHead', 'part': 'isHairFitPart',
         'curves': 'isHairFitCurves'}

UNDO_CHUNK = 'MT_FitToBlock'
# Gốc cách da đầu quá mức này (cm, đầu chuẩn) thì không phải Curve mọc trên đầu này
MAX_ROOT_GAP = 3.0

Cancelled = core.Cancelled

# Kết quả tính giữ lại để kéo thanh ranh giới rồi bấm lại chỉ mất vài giây
_cache = {'surface_key': None, 'frame': None, 'surface': None, 'head': None,
          'flow_key': None, 'flow': None}
# Curve theo nhóm (uuid) của lần căn chỉnh gần nhất, cho menu Select
_last = {}


def clear_cache():
    for key in _cache:
        _cache[key] = None
    _last.clear()


# ---------------------------------------------------------------------------
# Lựa chọn lưu trong scene
# ---------------------------------------------------------------------------

def _long(node):
    return (cmds.ls(node, long=True) or [None])[0]


def _tagged(attr):
    return [n for n in cmds.ls('*.' + attr, objectsOnly=True, long=True, recursive=True) or []
            if cmds.getAttr(n + '.' + attr)]


def _tag(node, attr, state):
    exists = cmds.attributeQuery(attr, node=node, exists=True)
    if state:
        if not exists:
            cmds.addAttr(node, longName=attr, attributeType='bool')
        cmds.setAttr(node + '.' + attr, True)
    elif exists:
        cmds.deleteAttr(node + '.' + attr)


def _transform(node):
    """Transform của node (nhận cả shape và component)."""
    node = _long(node.split('.')[0])
    if node and cmds.objectType(node, isAType='shape'):
        node = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
    return node


def _shapes(node, kind):
    """Shape loại kind trong node (kể cả trong group), bỏ shape gốc ẩn của history."""
    return cmds.listRelatives(node, allDescendents=True, type=kind, fullPath=True,
                              noIntermediate=True) or []


def role_nodes(role):
    return _tagged(ROLES[role])


def set_role(role):
    """Gán vùng chọn cho một vai trò. Trả về danh sách node đã gán, báo lỗi bằng RuntimeError."""
    kind = 'mesh' if role in ('block', 'head') else 'nurbsCurve'
    nodes = []
    for item in cmds.ls(selection=True, long=True) or []:
        node = _transform(item)
        if node and node not in nodes and _shapes(node, kind):
            nodes.append(node)
    if role == 'part':
        nodes = [n for n in nodes if len(_shapes(n, kind)) == 1][:1]
    if not nodes:
        raise RuntimeError({
            'block': "Hãy chọn mesh khối tóc mẫu (Hair Block) rồi bấm Set.",
            'head': "Hãy chọn mesh đầu rồi bấm Set.",
            'part': "Hãy chọn một Curve vẽ dọc đường rẽ ngôi rồi bấm Set.",
            'curves': "Hãy chọn group chứa Curve (hoặc các Curve) rồi bấm Set."}[role])
    cmds.undoInfo(openChunk=True, chunkName='MT_FitSetup')
    try:
        for node in role_nodes(role):
            _tag(node, ROLES[role], False)
        for node in nodes:
            _tag(node, ROLES[role], True)
    finally:
        cmds.undoInfo(closeChunk=True)
    return nodes


def clear_role(role):
    cmds.undoInfo(openChunk=True, chunkName='MT_FitSetup')
    try:
        for node in role_nodes(role):
            _tag(node, ROLES[role], False)
    finally:
        cmds.undoInfo(closeChunk=True)


def proxy_nodes():
    return _tagged(PROXY_ATTR)


# ---------------------------------------------------------------------------
# Curve
# ---------------------------------------------------------------------------

def _dag(node):
    sel = om2.MSelectionList()
    sel.add(node)
    return sel.getDagPath(0)


def _curve_fn(shape):
    return om2.MFnNurbsCurve(_dag(shape))


def _usable(shape):
    """Curve thường, hở, đủ CV; không phải Guide và không phải đường rẽ ngôi."""
    node = _transform(shape)
    if guide_display.guide_transform(node):
        return False
    if cmds.attributeQuery(ROLES['part'], node=node, exists=True):
        return False
    try:
        fn = _curve_fn(shape)
        return fn.form == om2.MFnNurbsCurve.kOpen and fn.numCVs >= 4 and fn.degree <= 3
    except RuntimeError:
        # Curve trống (node bám Guide chưa nạp plugin)
        return False


def target_curves(selected_only=False):
    """Transform của các Curve cần căn chỉnh: Curve đang chọn, hoặc trong nhóm đã gán, hoặc
    mọi Curve Generate khi chưa gán nhóm nào."""
    if selected_only:
        nodes = set(_transform(n) for n in (cmds.ls(selection=True, long=True, objectsOnly=True) or [])
                    + (cmds.ls(hilite=True, long=True) or []))
        nodes.discard(None)
    else:
        nodes = role_nodes('curves')
    shapes = []
    if nodes:
        for node in nodes:
            shapes += _shapes(node, 'nurbsCurve')
    elif not selected_only:
        for node in cmds.ls(type=hair_generate.FOLLOW_NODE) or []:
            shapes += cmds.ls(cmds.listConnections(node + '.outCurves', source=False, destination=True,
                                                   shapes=True) or [], long=True, type='nurbsCurve')
    out = []
    seen = set()
    for shape in shapes:
        node = _transform(shape)
        if node not in seen and _usable(shape):
            seen.add(node)
            out.append(node)
    return out


def kept_curves():
    return _tagged(KEEP_ATTR)


def set_keep(state):
    """Đánh dấu (hoặc bỏ dấu) giữ nguyên cho các Curve đang chọn. Trả về số Curve."""
    nodes = target_curves(selected_only=True)
    cmds.undoInfo(openChunk=True, chunkName='MT_FitKeep')
    try:
        for node in nodes:
            _tag(node, KEEP_ATTR, state)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(nodes)


def _control_points(shape, count):
    """[(x, y, z)] của controlPoints: độ lệch của Curve có history, vị trí của Curve không có."""
    values = cmds.getAttr('{}.controlPoints[0:{}]'.format(shape, count - 1)) or []
    values = [tuple(v) for v in values]
    return values + [(0.0, 0.0, 0.0)] * (count - len(values))


def hand_edited(nodes):
    """Các Curve có phần chỉnh tay chưa được đánh dấu giữ nguyên.

    Đã căn chỉnh lần nào thì so với dáng ghi lại lúc đó. Chưa căn chỉnh thì Curve Generate có độ
    lệch khác 0 là đã bị sửa; Curve không có history thì không biết được, bỏ qua.
    """
    out = []
    for node in nodes:
        if cmds.attributeQuery(KEEP_ATTR, node=node, exists=True):
            continue
        shape = guide_display.curve_shape(node)
        count = _curve_fn(shape).numCVs
        if cmds.attributeQuery(SHAPE_ATTR, node=node, exists=True):
            old = cmds.getAttr(node + '.' + SHAPE_ATTR) or []
        elif cmds.listConnections(shape + '.create', source=True, destination=False):
            old = [0.0] * (3 * count)
        else:
            continue
        now = [v for p in _control_points(shape, count) for v in p]
        if len(old) != len(now) or max(abs(a - b) for a, b in zip(old, now)) > 1e-3:
            out.append(node)
    return out


# ---------------------------------------------------------------------------
# Đọc dữ liệu
# ---------------------------------------------------------------------------

def _mesh_arrays(nodes, normals=False):
    """(điểm, pháp tuyến, chỉ số tam giác) ở toạ độ world của mọi mesh trong nodes, gộp lại."""
    points, vectors, triangles = [], [], []
    seen = set()
    for node in nodes:
        for shape in _shapes(node, 'mesh'):
            if shape in seen:
                continue
            seen.add(shape)
            fn = om2.MFnMesh(_dag(shape))
            base = len(points)
            points += [(p.x, p.y, p.z) for p in fn.getPoints(om2.MSpace.kWorld)]
            triangles += [base + i for i in fn.getTriangles()[1]]
            if normals:
                vectors += [(n.x, n.y, n.z) for n in fn.getVertexNormals(False, om2.MSpace.kWorld)]
    return points, vectors, triangles


def _finger(points):
    """Dấu vân tay của mesh, để biết mesh có đổi từ lần tính trước không."""
    return len(points), hash(tuple(points))


def _part_points(node, samples=25):
    fn = _curve_fn(_shapes(node, 'nurbsCurve')[0])
    a, b = fn.knotDomain
    out = []
    for i in range(samples):
        p = fn.getPointAtParam(a + (b - a) * i / (samples - 1.0), om2.MSpace.kWorld)
        out.append((p.x, p.y, p.z))
    return out


def _world_cvs(shape):
    return [(p.x, p.y, p.z) for p in _curve_fn(shape).cvPositions(om2.MSpace.kWorld)]


def _load_surface(block, head, tick):
    """(Frame, Surface, Head) của khối tóc và đầu, dùng lại nếu hai mesh không đổi."""
    head_points, _, head_triangles = _mesh_arrays(head)
    points, normals, triangles = _mesh_arrays(block, normals=True)
    z_up = cmds.upAxis(query=True, axis=True) == 'z'
    key = (_finger(points), len(triangles), _finger(head_points), z_up)
    if _cache['surface_key'] != key:
        clear_cache()
        try:
            frame, solver = core.build((points, normals, triangles), (head_points, head_triangles),
                                       [(0.0, 0.0, 0.0), (0.0, 0.0, 0.0)], z_up, tick)
        except ValueError as error:
            raise RuntimeError("{}".format(error))
        _cache.update(surface_key=key, frame=frame, surface=solver.surface, head=solver.head)
    return _cache['frame'], _cache['surface'], _cache['head']


# ---------------------------------------------------------------------------
# Căn chỉnh
# ---------------------------------------------------------------------------

class _Progress(object):
    """Thanh tiến trình chính của Maya, bấm Esc để dừng."""

    def __init__(self):
        self.bar = None
        self.value = 0
        if cmds.about(batch=True):
            return
        try:
            self.bar = mel.eval('$tmp = $gMainProgressBar')
            cmds.progressBar(self.bar, edit=True, beginProgress=True, isInterruptable=True,
                             status="Đang căn chỉnh Curve (Esc để dừng)...", maxValue=100)
        except RuntimeError:
            self.bar = None

    def part(self, start, end):
        """Hàm báo tiến độ (0 tới 1) cho một chặng nằm từ start tới end của cả thanh."""
        def tick(fraction):
            if not self.bar:
                return
            value = int(100 * (start + (end - start) * min(max(fraction, 0.0), 1.0)))
            if value != self.value:
                self.value = value
                cmds.progressBar(self.bar, edit=True, progress=value)
            if cmds.progressBar(self.bar, query=True, isCancelled=True):
                raise Cancelled()
        return tick

    def end(self):
        if self.bar:
            cmds.progressBar(self.bar, edit=True, endProgress=True)


def check_setup():
    """Kiểm tra đủ mesh và đường rẽ ngôi, trả về (block, head, part)."""
    block = role_nodes('block')
    if not block:
        raise RuntimeError("Chưa có Hair Block: chọn mesh khối tóc mẫu rồi bấm Set.")
    head = role_nodes('head') or proxy_nodes()
    if not head:
        raise RuntimeError("Chưa có Head Mesh: chọn mesh đầu rồi bấm Set, hoặc Set Proxy Mesh ở mục 1.")
    part = role_nodes('part')
    if not part:
        raise RuntimeError("Chưa có Part Line: vẽ một Curve dọc đường rẽ ngôi, chọn nó rồi bấm Set.")
    return block, head, part[0]


def fit_curves(selected_only=False, keep=(), border=None, blend=None, cvs=None):
    """Căn chỉnh Curve theo khối tóc mẫu.

    keep: transform của các Curve giữ nguyên thêm cho lần này. border, blend, cvs: bỏ trống
    thì dùng thiết lập đã lưu. Trả về dict {'outer', 'middle', 'inner', 'kept', 'missing',
    'sunk': danh sách transform}. Người dùng bấm Esc thì raise Cancelled, scene chưa đổi.
    """
    border = guide_display.get_setting('fitBorder') if border is None else border
    blend = guide_display.get_setting('fitBlend') if blend is None else blend
    cvs = guide_display.get_setting('fitCVs') if cvs is None else cvs
    block, head, part = check_setup()
    nodes = target_curves(selected_only)
    if not nodes:
        raise RuntimeError("Hãy chọn Curve cần căn chỉnh (Guide không tính)." if selected_only else
                           "Không có Curve nào để căn chỉnh: Generate Curves trước, hoặc Set nhóm Curve.")
    keep = set(cmds.ls(list(keep), long=True)) if keep else set()
    keep.update(kept_curves())
    todo = [n for n in nodes if n not in keep]
    kept = [n for n in nodes if n in keep]
    if not todo:
        raise RuntimeError("Mọi Curve đều đang được giữ nguyên, không còn Curve nào để căn chỉnh.")

    progress = _Progress()
    try:
        frame, surface, skull = _load_surface(block, head, progress.part(0.0, 0.5))
        plans = _plan(frame, surface, skull, part, todo, kept, border, blend, progress)
    finally:
        progress.end()

    result = {'outer': [], 'middle': [], 'inner': [], 'kept': kept, 'missing': [], 'sunk': []}
    selection = cmds.ls(selection=True, long=True) or []
    cmds.undoInfo(openChunk=True, chunkName=UNDO_CHUNK)
    try:
        _raise_cvs([n for n, path, _ in plans if path], cvs)
        for node, path, weight in plans:
            if not path:
                result['missing'].append(node)
                continue
            sunk = _write(node, frame, skull, surface, path)
            result['outer' if weight <= 0.02 else 'inner' if weight >= 0.9 else 'middle'].append(node)
            if sunk:
                result['sunk'].append(node)
        selection = [s for s in selection if cmds.objExists(s)]
        if selection:
            cmds.select(selection, replace=True)
        else:
            cmds.select(clear=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    _last.clear()
    for key, items in result.items():
        _last[key] = [cmds.ls(n, uuid=True)[0] for n in items]
    return result


def _plan(frame, surface, skull, part, todo, kept, border, blend, progress):
    """Tính dáng mới, chưa sửa gì trong scene: danh sách (transform, đường hoặc None, mức lớp trong)."""
    line = [frame.to_ref(p) for p in _part_points(part)]
    if min(p[0] * p[0] + p[2] * p[2] for p in line) > 144.0:
        raise RuntimeError("Part Line không nằm trên đầu: hãy vẽ Curve dọc đường rẽ ngôi của khối tóc.")
    solver = core.Solver(surface, skull, line)
    roots = [frame.to_ref(_world_cvs(guide_display.curve_shape(n))[0]) for n in todo]
    # Curve giữ nguyên: Curve mới tránh nằm trùng lên
    taken = [[frame.to_ref(p) for p in _sample(guide_display.curve_shape(n))] for n in kept]
    key = tuple(tuple(round(v, 4) for v in p) for group in [line, roots] + taken for p in group)
    if _cache['flow_key'] != key:
        paths, infos = solver.flow_paths(roots, taken, progress.part(0.5, 0.85))
        tick = progress.part(0.85, 0.92)
        covers = []
        for i, info in enumerate(infos):
            tick(i / len(infos))
            covers.append(solver.cover(info))
        _cache.update(flow_key=key, flow=(paths, infos, covers))
    paths, infos, covers = _cache['flow']
    tick = progress.part(0.92, 1.0)
    plans = []
    for i, node in enumerate(todo):
        tick(i / len(todo))
        if paths[i] is None or abs(skull.closest(roots[i])[0]) > MAX_ROOT_GAP:
            plans.append((node, None, 0.0))
            continue
        path, weight = solver.layered(paths[i], covers[i], infos[i][2], border, blend)
        plans.append((node, path, weight))
    return plans


def _sample(shape, count=60):
    fn = _curve_fn(shape)
    a, b = fn.knotDomain
    out = []
    for i in range(count):
        p = fn.getPointAtParam(a + (b - a) * i / (count - 1.0), om2.MSpace.kWorld)
        out.append((p.x, p.y, p.z))
    return out


def _raise_cvs(nodes, count):
    """Tăng số CV cho Curve có ít hơn count, để đủ uốn theo lọn. Curve Generate vẫn bám Guide."""
    sources = {}
    for node in nodes:
        if _curve_fn(guide_display.curve_shape(node)).numCVs < count:
            data = guide_tool._snapshot(node)
            if data:
                sources[node] = data
    if sources:
        guide_tool.rebuild_guides(sources, count)


def _write(node, frame, skull, surface, path):
    """Ghi dáng mới vào controlPoints, gốc giữ nguyên. Trả về True nếu Curve còn chìm vào đầu."""
    shape = guide_display.curve_shape(node)
    cmds.getAttr(shape + '.spans')  # ép Curve tính xong trước khi ghi
    dag = _dag(shape)
    fn = om2.MFnNurbsCurve(dag)
    spline = core.Spline(fn.numCVs, fn.degree, list(fn.knots()))
    goal = core.Solver(surface, skull, [(0, 0, 0), (0, 0, 0)]).fit(spline, path)
    inverse = dag.inclusiveMatrixInverse()
    now = fn.cvPositions(om2.MSpace.kObject)
    # setAttr nhận đơn vị đang đặt trong Maya, API trả về cm
    unit = om2.MDistance(1.0, om2.MDistance.kCentimeters).asUnits(om2.MDistance.uiUnit())
    values = _control_points(shape, fn.numCVs)
    for i in range(1, len(goal)):
        p = om2.MPoint(*frame.to_scene(goal[i])) * inverse
        v = values[i]
        v = (v[0] + (p.x - now[i].x) * unit, v[1] + (p.y - now[i].y) * unit,
             v[2] + (p.z - now[i].z) * unit)
        cmds.setAttr('{}.controlPoints[{}]'.format(shape, i), v[0], v[1], v[2], type='double3')
        values[i] = v
    if not cmds.attributeQuery(SHAPE_ATTR, node=node, exists=True):
        cmds.addAttr(node, longName=SHAPE_ATTR, dataType='doubleArray', hidden=True)
    flat = [c for v in values for c in v]
    cmds.setAttr(node + '.' + SHAPE_ATTR, flat, type='doubleArray')
    line = spline.points(goal, 100)
    return core.Solver.depth_of(skull, line) < 0.0


def select_last(key):
    """Chọn các Curve của một nhóm trong lần căn chỉnh gần nhất. Trả về số Curve, None nếu chưa có."""
    if key not in _last:
        return None
    nodes = cmds.ls(_last[key], long=True) if _last[key] else []
    if nodes:
        cmds.select(nodes, replace=True)
    else:
        cmds.select(clear=True)
    return len(nodes)
