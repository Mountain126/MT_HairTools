# -*- coding: utf-8 -*-
"""Fit To Hair Block: căn chỉnh Curve theo khối tóc mẫu, chạy hoàn toàn bằng script trong Maya.

File này lo phần scene: chọn mesh và Curve, giữ Curve sửa tay, ghi dáng mới, Undo. Phần tính
toán nằm ở hair_fit_core.py, không cần cài thêm thư viện nào.

- Căn chỉnh được Guide, Curve Generate, Curve vẽ tay và Curve của tool khác (ví dụ Curve
  điều khiển card của GS CurveTools). Đang chọn Curve nào thì chỉ căn Curve đó; không chọn gì
  thì nhóm Curve đã gán, hoặc mọi Curve Generate. Guide và Curve của tool khác không bao giờ
  tự bị sửa nếu người dùng không chọn hoặc không gán.
- Lựa chọn của người dùng lưu bằng attr trên chính node (giống Proxy và Guide) nên theo scene:
  Hair Block, Head Mesh (bỏ trống thì dùng Proxy Mesh), Part Line và Flow Curves (gợi ý chiều
  chảy, không có cũng được), nhóm Curve (bỏ trống thì mọi Curve Generate), các Curve giữ nguyên.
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
# Chiều dài Curve trước khi căn (cm, đầu chuẩn): tóc xoăn giữ chiều dài này, căn lại nhiều lần không bị co
SIZE_ATTR = 'hairFitLength'
# Các lựa chọn lưu trong scene: tên vai trò và attr đánh dấu
ROLES = {'block': 'isHairFitBlock', 'head': 'isHairFitHead', 'part': 'isHairFitPart',
         'flow': 'isHairFitFlow', 'curves': 'isHairFitCurves'}

UNDO_CHUNK = 'MT_FitToBlock'
# Gốc cách da đầu quá mức này (cm, đầu chuẩn) thì không phải Curve mọc trên đầu này
MAX_ROOT_GAP = 3.0
# Gốc xa da đầu nhưng cách mặt khối tóc trong mức này (cm) thì vẫn căn được (card xếp ở mặt ngoài)
MAX_BLOCK_GAP = 1.5

# Lý do một Curve không căn chỉnh được
REASONS = {
    'closed': "Curve khép kín",
    'multi': "nhiều Curve chung một transform",
    'few': "Curve có history mà chỉ có 2, 3 CV",
    'locked': "CV bị khoá hoặc đang nối với node khác",
    'empty': "Curve trống",
}

Cancelled = core.Cancelled

# Kết quả tính giữ lại để kéo thanh ranh giới rồi bấm lại chỉ mất vài giây
_cache = {'surface_key': None, 'frame': None, 'surface': None, 'head': None,
          'solver_key': None, 'solver': None, 'flow_key': None, 'flow': None}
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
            'flow': "Hãy chọn các Curve chỉ hướng (vẽ từ gốc ra ngọn) rồi bấm Set.",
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


def _flow_shapes():
    """Shape của các Curve chỉ hướng (Flow Curves)."""
    return [s for node in role_nodes('flow') for s in _shapes(node, 'nurbsCurve')]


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


def _is_generate(shape):
    return bool(cmds.listConnections(shape + '.create', source=True, destination=False,
                                     type=hair_generate.FOLLOW_NODE))


def _blocked(node):
    """Khoá trong REASONS nếu Curve của transform node không căn chỉnh được, không thì None."""
    shapes = cmds.listRelatives(node, shapes=True, type='nurbsCurve', fullPath=True,
                                noIntermediate=True) or []
    if len(shapes) > 1:
        return 'multi'
    shape = shapes[0] if shapes else guide_display.curve_shape(node)
    try:
        fn = _curve_fn(shape)
        if fn.form != om2.MFnNurbsCurve.kOpen:
            return 'closed'
        if fn.numCVs < 4 and guide_tool._history_source(shape):
            return 'few'
    except (RuntimeError, TypeError):
        # Curve trống (node bám Guide chưa nạp plugin)
        return 'empty'
    plug = shape + '.controlPoints'
    if cmds.getAttr(plug, lock=True) or cmds.listConnections(plug, source=True, destination=False):
        return 'locked'
    return None


def _curve_of_mesh(shape):
    """Curve điều khiển mesh card: Curve duy nhất nằm chung group với mesh (kiểu gsCard1 >
    pathCurve1, geoCard1), không có thì Curve gần nhất trong history của mesh."""
    group = cmds.listRelatives(_transform(shape), parent=True, fullPath=True)
    found = _shapes(group[0], 'nurbsCurve') if group else []
    if len(found) == 1:
        return found[0]
    history = cmds.ls(cmds.listHistory(shape) or [], long=True, type='nurbsCurve',
                      noIntermediate=True) or []
    return history[0] if history else None


def _picked_shapes():
    """(mọi curve shape trong vùng chọn, các transform được chọn đích danh). Nhận Curve, CV,
    group và mesh card; mesh khối tóc, mesh đầu, đường rẽ ngôi và Curve chỉ hướng thì bỏ qua."""
    setup = set(role_nodes('block') + role_nodes('head') + role_nodes('part') + proxy_nodes())
    setup.update(_transform(s) for s in _flow_shapes())
    shapes, direct = [], set()
    items = (cmds.ls(selection=True, long=True, objectsOnly=True) or []) + (cmds.ls(hilite=True, long=True) or [])
    for item in items:
        node = _transform(item)
        if not node or node in setup or not cmds.objectType(node, isAType='transform'):
            continue
        found = [s for s in _shapes(node, 'nurbsCurve') if _transform(s) not in setup]
        if found:
            if guide_display.curve_shape(node):
                direct.add(node)
        else:
            for mesh in _shapes(node, 'mesh'):
                curve = None if _transform(mesh) in setup else _curve_of_mesh(mesh)
                if curve:
                    found.append(curve)
                    direct.add(_transform(curve))
        shapes += found
    return shapes, direct


def pick(selected=None):
    """Các Curve sẽ căn chỉnh.

    selected: True là vùng chọn, False là nhóm Curve đã gán (chưa gán thì mọi Curve Generate),
    None là tự chọn: vùng chọn nếu trong đó có Curve, không thì như False.
    Trả về dict: 'nodes' (transform), 'direct' (các transform được chọn đích danh), 'selected',
    'skipped' ({khoá trong REASONS: danh sách transform}).
    """
    shapes, direct = [], set()
    if selected is not False:
        shapes, direct = _picked_shapes()
        selected = bool(shapes) or bool(selected)
    if not selected:
        group = role_nodes('curves')
        for node in group:
            shapes += _shapes(node, 'nurbsCurve')
        if group:
            # Nhóm lẫn cả Guide thì không đụng tới Guide; nhóm chỉ có Guide là người dùng cố ý
            plain = [s for s in shapes if not guide_display.guide_transform(s)]
            shapes = plain or shapes
        else:
            for node in cmds.ls(type=hair_generate.FOLLOW_NODE) or []:
                shapes += cmds.ls(cmds.listConnections(node + '.outCurves', source=False, destination=True,
                                                       shapes=True) or [], long=True, type='nurbsCurve')
    hints = set(role_nodes('part') + [_transform(s) for s in _flow_shapes()])
    out, skipped, seen = [], {}, set()
    for shape in shapes:
        node = _transform(shape)
        if node in seen or node in hints:
            continue
        seen.add(node)
        reason = _blocked(node)
        if reason:
            skipped.setdefault(reason, []).append(node)
        else:
            out.append(node)
    return {'nodes': out, 'direct': direct, 'selected': selected, 'skipped': skipped}


def target_curves(selected=None):
    return pick(selected)['nodes']


def skipped_text(skipped):
    """Câu liệt kê các Curve không căn chỉnh được và lý do, rỗng nếu không có."""
    return ", ".join("{} {}".format(len(nodes), REASONS[key]) for key, nodes in sorted(skipped.items()))


def kept_curves():
    return _tagged(KEEP_ATTR)


def set_keep(state):
    """Đánh dấu (hoặc bỏ dấu) giữ nguyên cho các Curve đang chọn. Trả về số Curve."""
    nodes = target_curves(True)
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
        elif _is_generate(shape):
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


def _part_points(shape, samples=25):
    fn = _curve_fn(shape)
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
            frame, surface, skull = core.build((points, normals, triangles),
                                               (head_points, head_triangles), z_up, tick)
        except ValueError as error:
            raise RuntimeError("{}".format(error))
        _cache.update(surface_key=key, frame=frame, surface=surface, head=skull)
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
    """Kiểm tra đủ mesh, trả về (block, head)."""
    block = role_nodes('block')
    if not block:
        raise RuntimeError("Chưa có Hair Block: chọn mesh khối tóc mẫu rồi bấm Set.")
    head = role_nodes('head') or proxy_nodes()
    if not head:
        raise RuntimeError("Chưa có Head Mesh: chọn mesh đầu rồi bấm Set, hoặc Set Proxy Mesh ở mục 1.")
    return block, head


def fit_curves(selected=None, keep=(), border=None, blend=None, cvs=None):
    """Căn chỉnh Curve theo khối tóc mẫu.

    selected: xem pick(). keep: transform của các Curve giữ nguyên thêm cho lần này. border,
    blend, cvs: bỏ trống thì dùng thiết lập đã lưu. Trả về dict các danh sách transform:
    'outer', 'middle', 'inner' (đã căn chỉnh, theo lớp), 'kept', 'missing' (không tìm được
    đường), 'far' (gốc quá xa đầu), 'stuck' (Curve không nhận dáng mới), 'sunk' (còn chìm vào
    đầu), 'flipped' (vẽ ngược chiều), 'followers' (Curve Generate đổi theo Guide vừa căn);
    thêm 'skipped' và 'selected' của pick(). Bấm Esc thì raise Cancelled, scene chưa đổi.
    """
    border = guide_display.get_setting('fitBorder') if border is None else border
    blend = guide_display.get_setting('fitBlend') if blend is None else blend
    cvs = guide_display.get_setting('fitCVs') if cvs is None else cvs
    # curve_groom dùng lại hàm của file này nên chỉ import khi chạy
    from SourceCode.Logic import curve_groom
    block, head = check_setup()
    picked = pick(selected)
    nodes = picked['nodes']
    if not nodes:
        why = skipped_text(picked['skipped'])
        raise RuntimeError(
            "Không căn chỉnh được: {}.".format(why) if why else
            "Hãy chọn Curve cần căn chỉnh." if picked['selected'] else
            "Không có Curve nào để căn chỉnh: chọn Curve (Guide, Curve thường, Curve của card), "
            "Generate Curves hoặc Set nhóm Curve trước.")
    keep = set(cmds.ls(list(keep), long=True)) if keep else set()
    keep.update(kept_curves())
    todo = [n for n in nodes if n not in keep]
    kept = [n for n in nodes if n in keep]
    if not todo:
        raise RuntimeError(
            "Curve đang chọn đều được giữ nguyên: bỏ chọn để căn cả nhóm, hoặc bấm Release Selected "
            "để căn lại chính Curve này." if picked['selected'] else
            "Mọi Curve đều đang được giữ nguyên, không còn Curve nào để căn chỉnh.")
    # Căn riêng vài Curve thì tránh nằm trùng lên các Curve cùng loại đã căn chỉnh trước đó
    taken = list(kept)
    if picked['selected']:
        guides = set(bool(guide_display.guide_transform(n)) for n in todo)
        used = set(nodes)
        taken += [n for n in _tagged(SHAPE_ATTR) if n not in used and not _blocked(n)
                  and bool(guide_display.guide_transform(n)) in guides]

    progress = _Progress()
    try:
        frame, surface, skull = _load_surface(block, head, progress.part(0.0, 0.4))
        plans = _plan(frame, surface, skull, todo, taken, border, blend, progress)
    finally:
        progress.end()

    result = dict((key, []) for key in ('outer', 'middle', 'inner', 'missing', 'far', 'stuck', 'sunk',
                                        'flipped'))
    result['kept'] = kept
    done = []
    selection = cmds.ls(selection=True, long=True) or []
    cmds.undoInfo(openChunk=True, chunkName=UNDO_CHUNK)
    try:
        _raise_cvs([p['node'] for p in plans if p['path']], cvs)
        # Guide trước: Curve Generate đổi theo Guide rồi mới tính phần chênh của nó
        for plan in sorted(plans, key=lambda p: not guide_display.guide_transform(p['node'])):
            node = plan['node']
            if not plan['path']:
                result[plan['fail']].append(node)
                continue
            size = _wanted_size(node, frame)
            state = _write(node, frame, skull, plan['path'], plan['flip'])
            if state == 'stuck':
                result['stuck'].append(node)
                continue
            _keep_size(node, size)
            # Dáng mới thay hẳn dáng cũ: sóng, xoắn, clump đã lưu trên Curve không còn đúng nữa
            curve_groom.forget(node)
            done.append(node)
            weight = plan['weight']
            result['outer' if weight <= 0.02 else 'inner' if weight >= 0.9 else 'middle'].append(node)
            if plan['flip']:
                result['flipped'].append(node)
            if state == 'sunk':
                result['sunk'].append(node)
        selection = [s for s in selection if cmds.objExists(s)]
        if selection:
            cmds.select(selection, replace=True)
        else:
            cmds.select(clear=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    result['followers'] = _followers(done)
    _last.clear()
    for key, items in result.items():
        _last[key] = [cmds.ls(n, uuid=True)[0] for n in items]
    result['skipped'] = picked['skipped']
    result['selected'] = picked['selected']
    return result


def _followers(done):
    """Các Curve Generate bám những Guide vừa căn chỉnh (không tính Curve vừa căn chỉnh)."""
    guides = [guide_display.curve_shape(n) for n in done if guide_display.guide_transform(n)]
    index = {}
    for guide in guides:
        for plug in cmds.listConnections(guide, source=False, destination=True, plugs=True,
                                         type=hair_generate.FOLLOW_NODE) or []:
            node, attr = plug.split('.', 1)
            if attr.startswith('inGuides['):
                index.setdefault(node, set()).add(int(attr[9:].split(']')[0]))
    skip = set(done)
    out = []
    for node, ids in index.items():
        stride = max(1, cmds.getAttr(node + '.bindCount'))
        binds = cmds.getAttr(node + '.bindGuides') or []
        weights = cmds.getAttr(node + '.bindWeights') or []
        hit = set(k // stride for k, (g, w) in enumerate(zip(binds, weights)) if g in ids and w > 1e-4)
        links = cmds.listConnections(node + '.outCurves', source=False, destination=True, plugs=True,
                                     connections=True, shapes=True) or []
        for source, target in zip(links[0::2], links[1::2]):
            if int(source.split('[')[1].split(']')[0]) in hit:
                curve = _transform(target)
                if curve and curve not in skip:
                    out.append(curve)
    return out


def _root_end(shape, frame, skull):
    """(gốc ở toạ độ đầu chuẩn, True nếu Curve vẽ ngược chiều: gốc nằm ở CV cuối).

    Guide và Curve Generate luôn có gốc ở CV đầu. Curve khác: gốc là đầu nằm sát da đầu, và
    phải cao hơn đầu kia, vì ngọn tóc dài cũng hay chạm vào cổ.
    """
    cvs = _world_cvs(shape)
    first, last = frame.to_ref(cvs[0]), frame.to_ref(cvs[-1])
    if guide_display.guide_transform(shape) or _is_generate(shape):
        return first, False
    a, b = skull.closest(first)[0], skull.closest(last)[0]
    rise = last[1] - first[1]
    flip = (a > 0.5 and b < a - 0.5 and rise > 0.0) or (b < 0.5 and rise > 3.0)
    return (last, True) if flip else (first, False)


def _wanted_size(node, frame):
    """Chiều dài người dùng muốn (cm, đầu chuẩn): chiều dài trước lần căn đầu tiên, hoặc chiều dài
    hiện tại nếu Curve chưa căn hay đã được sửa tay sau đó."""
    if cmds.attributeQuery(SIZE_ATTR, node=node, exists=True) and not hand_edited([node]):
        return cmds.getAttr(node + '.' + SIZE_ATTR)
    return round(core._arc([frame.to_ref(p) for p in _sample(guide_display.curve_shape(node))])[-1], 1)


def _solver(frame, surface, skull, tick):
    """Solver cho đường rẽ ngôi và các Curve chỉ hướng đang gán (không có cũng được). Giữ lại giữa
    các lần chạy: căn từng Curve một không phải tìm lại chiều chảy và các lọn phía dưới."""
    part = [frame.to_ref(p) for node in role_nodes('part')[:1]
            for p in _part_points(_shapes(node, 'nurbsCurve')[0])]
    if part and min(p[0] * p[0] + p[2] * p[2] for p in part) > 144.0:
        raise RuntimeError("Part Line không nằm trên đầu: hãy vẽ Curve dọc đường rẽ ngôi của khối tóc, "
                           "hoặc bấm x để bỏ gán (không bắt buộc phải có).")
    hints = [[frame.to_ref(p) for p in _sample(shape)] for shape in _flow_shapes()]
    key = (part, hints)
    if _cache['solver_key'] != key:
        solver = core.Solver(surface, skull, part, hints, tick)
        _cache.update(solver_key=key, solver=solver, flow_key=None)
    return _cache['solver']


def _plan(frame, surface, skull, todo, kept, border, blend, progress):
    """Tính dáng mới, chưa sửa gì trong scene. Trả về danh sách dict: 'node', 'path' (đường đi từ
    gốc, None nếu không căn được), 'weight' (mức lớp trong), 'flip' (vẽ ngược chiều), 'fail'."""
    solver = _solver(frame, surface, skull, progress.part(0.4, 0.6))
    plans, near = [], []
    for node in todo:
        root, flip = _root_end(guide_display.curve_shape(node), frame, skull)
        gap = skull.closest(root)[0]
        plan = {'node': node, 'path': None, 'weight': 0.0, 'flip': flip, 'fail': 'missing', 'root': root}
        if abs(gap) <= MAX_ROOT_GAP or (gap > 0.0 and surface.ball(root, MAX_BLOCK_GAP)):
            near.append(plan)
        else:
            plan['fail'] = 'far'
        plans.append(plan)
    if not near:
        return plans
    roots = [p['root'] for p in near]
    # Curve giữ nguyên hoặc đã căn chỉnh: Curve mới tránh nằm trùng lên
    taken = [[frame.to_ref(p) for p in _sample(guide_display.curve_shape(n))] for n in kept]
    key = tuple(tuple(round(v, 4) for v in p) for group in [roots] + taken for p in group)
    sizes = None
    if solver.uses_size():
        sizes = [_wanted_size(p['node'], frame) for p in near]
        key = (key, tuple(sizes))
    if _cache['flow_key'] != key:
        paths, infos = solver.flow_paths(roots, taken, progress.part(0.6, 0.85), sizes)
        tick = progress.part(0.85, 0.92)
        covers = []
        for i, info in enumerate(infos):
            tick(i / len(infos))
            covers.append(solver.cover(info) * (1.0 - solver.raised(roots[i], info[2])))
        _cache.update(flow_key=key, flow=(paths, infos, covers))
    paths, infos, covers = _cache['flow']
    tick = progress.part(0.92, 1.0)
    for i, plan in enumerate(near):
        tick(i / len(near))
        if paths[i] is not None:
            plan['path'], plan['weight'] = solver.layered(paths[i], covers[i], infos[i], border, blend)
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
    """Tăng số CV cho Curve có ít hơn count, để đủ uốn theo lọn. Curve Generate vẫn bám Guide,
    Curve của card vẫn nối với card. Curve có history khác thì giữ số CV đang có."""
    sources = {}
    for node in nodes:
        shape = guide_display.curve_shape(node)
        # Curve Bezier đổi số CV sẽ mất kiểu Bezier, để nguyên
        if _curve_fn(shape).numCVs < count and cmds.nodeType(shape) == 'nurbsCurve':
            data = guide_tool._snapshot(node)
            if data:
                sources[node] = data
    if sources:
        guide_tool.rebuild_guides(sources, count)


def _write(node, frame, skull, path, flip=False):
    """Ghi dáng mới vào controlPoints, gốc giữ nguyên. flip: gốc là CV cuối, chiều Curve giữ
    nguyên. Trả về 'ok', 'sunk' (còn chìm vào đầu) hoặc 'stuck' (Curve không nhận dáng mới,
    ví dụ deformer ghi đè; khi đó CV được trả về như cũ)."""
    shape = guide_display.curve_shape(node)
    cmds.getAttr(shape + '.spans')  # ép Curve tính xong trước khi ghi
    dag = _dag(shape)
    fn = om2.MFnNurbsCurve(dag)
    count = fn.numCVs
    knots = list(fn.knots())
    if flip:
        knots = [knots[0] + knots[-1] - k for k in reversed(knots)]
    spline = core.Spline(count, fn.degree, knots)
    goal = core.fit_path(skull, spline, path)
    inverse = dag.inclusiveMatrixInverse()
    target = [om2.MPoint(*frame.to_scene(p)) * inverse for p in goal]
    if flip:
        target.reverse()
    root = count - 1 if flip else 0
    # setAttr nhận đơn vị đang đặt trong Maya, API trả về cm
    unit = om2.MDistance(1.0, om2.MDistance.kCentimeters).asUnits(om2.MDistance.uiUnit())
    limit = 1e-3 * max(1.0, max(om2.MVector(p - target[root]).length() for p in target))
    old = _control_points(shape, count)
    values = list(old)
    left = None
    # Curve không có deformer thì một lượt là đúng; có deformer thì bù phần lệch thêm vài lượt
    for _ in range(12):
        now = _curve_fn(shape).cvPositions(om2.MSpace.kObject)
        gaps = [target[i] - now[i] if i != root else om2.MVector() for i in range(count)]
        size = max(g.length() for g in gaps)
        if size <= limit or (left is not None and size > 0.9 * left):
            left = size
            break
        left = size
        for i, g in enumerate(gaps):
            if i != root:
                v = values[i]
                values[i] = v = (v[0] + g.x * unit, v[1] + g.y * unit, v[2] + g.z * unit)
                cmds.setAttr('{}.controlPoints[{}]'.format(shape, i), v[0], v[1], v[2], type='double3')
        cmds.getAttr(shape + '.spans')
    if left > limit:
        for i, v in enumerate(old):
            cmds.setAttr('{}.controlPoints[{}]'.format(shape, i), v[0], v[1], v[2], type='double3')
        return 'stuck'
    try:
        if not cmds.attributeQuery(SHAPE_ATTR, node=node, exists=True):
            cmds.addAttr(node, longName=SHAPE_ATTR, dataType='doubleArray', hidden=True)
        cmds.setAttr(node + '.' + SHAPE_ATTR, [c for v in values for c in v], type='doubleArray')
    except RuntimeError:
        pass  # node bị khoá không thêm attr được: chỉ mất phần nhận ra Curve sửa tay
    line = spline.points(goal, 100)
    return 'sunk' if core.depth_of(skull, line) < 0.0 else 'ok'


def _keep_size(node, size):
    try:
        if not cmds.attributeQuery(SIZE_ATTR, node=node, exists=True):
            cmds.addAttr(node, longName=SIZE_ATTR, attributeType='double', hidden=True)
        cmds.setAttr(node + '.' + SIZE_ATTR, size)
    except RuntimeError:
        pass  # node bị khoá: lần sau lấy chiều dài đang có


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
