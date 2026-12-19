# -*- coding: utf-8 -*-
"""Công cụ Create Guide: click lên bề mặt Proxy Mesh để cắm Guide (giống Add Guide của XGen).

- Click: cắm một Guide mọc thẳng theo pháp tuyến bề mặt.
- Giữ chuột kéo: Guide trượt trên bề mặt, xoay theo pháp tuyến mới mà vẫn giữ dáng.
- Click vào gốc Guide có sẵn rồi kéo: dời Guide đó.
- Ctrl+Click vào gốc Guide: xoá Guide.
- Q (hoặc chọn tool khác): thoát.

Ngoài ra có rebuild số CV của Guide hoặc Curve thường đang chọn (kéo slider CVs).
"""
from __future__ import unicode_literals

import maya.cmds as cmds
import maya.api.OpenMaya as om2
import maya.api.OpenMayaUI as omui2

from SourceCode.Logic import guide_display


CONTEXT_NAME = 'MT_CreateGuideCtx'
# Icon hiện ở ô tool trên Toolbox và trong bảng Tool Settings
ICON_NAME = 'MT_CreateGuide.png'
GUIDE_GROUP = 'MT_HairGuides_GRP'
PICK_RADIUS_PX = 15
DEFAULT_LENGTH = 5.0
DEFAULT_CVS = 5
# Guide là curve degree 3 nên cần ít nhất 4 CV
MIN_CVS = 4

# Khoảng cách lùi điểm bắn tia với camera orthographic (camera ortho không có điểm mắt)
ORTHO_RAY_BACK = 1.0e5
RAY_MAX_PARAM = 1.0e7

_state = {
    'get_proxy_mesh': None,
    'mesh_fn': None,
    'guide': None,
    'offsets': [],
    'normal': None,
    'chunk_open': False,
}


# ---------------------------------------------------------------------------
# Đánh dấu Guide và đọc thiết lập
# ---------------------------------------------------------------------------

def mark_as_guide(transform):
    """Thêm thẻ Guide, tô màu và làm đậm shape của curve theo thiết lập."""
    if not cmds.attributeQuery("isHairFlowGuide", node=transform, exists=True):
        cmds.addAttr(transform, longName="isHairFlowGuide", attributeType='bool')
    cmds.setAttr(transform + ".isHairFlowGuide", True)

    shapes = cmds.listRelatives(transform, shapes=True, type='nurbsCurve', fullPath=True) or []
    for shape in shapes:
        guide_display.style_guide_shape(shape)


def get_guide_cvs():
    """Số CV của Guide mới và Curve Generate (thiết lập guideCVs, đổi bằng slider CVs khi
    không chọn curve nào hoặc trong bảng Tool Settings của Create Guide)."""
    try:
        cvs = guide_display.get_setting('guideCVs')
    except (KeyError, RuntimeError):
        cvs = DEFAULT_CVS
    return max(int(cvs), MIN_CVS)


def set_new_guide_cvs(value, skip=()):
    """Lưu số CV của Guide mới (và Curve Generate), cập nhật các slider đang mở.

    Slider CVs ở cửa sổ tool chỉ được cập nhật khi không chọn curve nào, vì lúc chọn
    curve nó hiện số CV của curve đó.
    """
    value = max(int(value), MIN_CVS)
    guide_display.set_setting('guideCVs', value)
    skip = tuple(skip)
    if selected_curves():
        skip += ('mt_guide_cvs',)
    guide_display.sync_controls('guideCVs', value, skip)
    return value


def _curve_length(shape):
    try:
        sel = om2.MSelectionList()
        sel.add(shape)
        return om2.MFnNurbsCurve(sel.getDagPath(0)).length()
    except Exception:
        return 0.0


def get_new_guide_length(root):
    """Độ dài cho Guide mới cắm tại root.

    Lấy theo Guide có sẵn có gốc gần root nhất, để Guide mới cùng cỡ với vùng
    xung quanh. Chưa có Guide nào thì lấy 15% đường chéo bounding box của Proxy.
    """
    nearest_length = None
    nearest_distance = None
    for guide in guide_display.all_guides():
        shape = _curve_shape(guide)
        if not shape:
            continue
        p = cmds.xform(shape + '.cv[0]', q=True, ws=True, t=True)
        distance = root.distanceTo(om2.MPoint(p[0], p[1], p[2]))
        if nearest_distance is None or distance < nearest_distance:
            length = _curve_length(shape)
            if length > 1e-4:
                nearest_distance = distance
                nearest_length = length
    if nearest_length is not None:
        return nearest_length

    getter = _state.get('get_proxy_mesh')
    proxy_shape = getter() if getter else None
    if proxy_shape:
        box = cmds.exactWorldBoundingBox(proxy_shape)
        diagonal = om2.MPoint(box[0], box[1], box[2]).distanceTo(om2.MPoint(box[3], box[4], box[5]))
        if diagonal > 1e-4:
            return diagonal * 0.15
    return DEFAULT_LENGTH


def _get_mesh_fn(getter=None):
    """Tạo MFnMesh từ Proxy Mesh hiện tại, không có Proxy thì trả về None.

    getter: hàm trả về shape của Proxy; bỏ trống thì dùng hàm đã nhận ở start_tool.
    """
    getter = getter or _state.get('get_proxy_mesh')
    proxy_shape = getter() if getter else None
    if not proxy_shape:
        return None
    try:
        selection = om2.MSelectionList()
        selection.add(proxy_shape)
        return om2.MFnMesh(selection.getDagPath(0))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Tia chuột và bắn tia vào Proxy
# ---------------------------------------------------------------------------

def _mouse_ray(world_pt):
    """Tạo tia đi qua vị trí chuột.

    world_pt là điểm draggerContext trả về (space='world', projection='viewPlane'):
    điểm này nằm trên mặt phẳng qua gốc toạ độ, vuông góc hướng nhìn, và nằm trên
    đường thẳng từ camera đi qua con trỏ. Bắn tia từ camera qua điểm đó thì không
    phụ thuộc toạ độ pixel, nên không bị lệch khi Windows scale màn hình.

    Trả về (src, direction, mouse_pt): mouse_pt là một điểm phía trước camera nằm
    trên tia, dùng để đổi sang toạ độ màn hình khi so với gốc các Guide.
    """
    view = omui2.M3dView.active3dView()
    cam_fn = om2.MFnCamera(view.getCamera())
    view_dir = cam_fn.viewDirection(om2.MSpace.kWorld).normal()
    world_pt = om2.MPoint(world_pt[0], world_pt[1], world_pt[2])

    if cam_fn.isOrtho():
        src = world_pt - view_dir * ORTHO_RAY_BACK
        return src, view_dir, world_pt

    eye = cam_fn.eyePoint(om2.MSpace.kWorld)
    direction = world_pt - eye
    if direction.length() < 1e-8:
        direction = om2.MVector(view_dir)
    direction.normalize()
    # Mặt phẳng qua gốc toạ độ có thể nằm sau camera, khi đó đảo lại cho tia đi về phía trước
    if direction * view_dir < 0:
        direction = -direction

    distance = max(cam_fn.centerOfInterest, 1.0)
    return eye, direction, eye + direction * distance


def _hit_proxy(mesh_fn, src, direction):
    """Bắn tia vào Proxy, trả về (điểm trúng, pháp tuyến) hoặc (None, None)."""
    try:
        result = mesh_fn.closestIntersection(
            om2.MFloatPoint(src.x, src.y, src.z),
            om2.MFloatVector(direction.x, direction.y, direction.z),
            om2.MSpace.kWorld,
            RAY_MAX_PARAM,
            False,
        )
    except Exception:
        return None, None

    if not result or len(result) < 3 or result[2] < 0:
        return None, None

    hit = om2.MPoint(result[0].x, result[0].y, result[0].z)
    try:
        normal = om2.MVector(mesh_fn.getClosestNormal(hit, om2.MSpace.kWorld)[0]).normal()
    except Exception:
        normal = -direction
    return hit, normal


def _hit_at_cursor(mesh_fn, on_press):
    """Lấy vị trí chuột từ draggerContext rồi bắn tia vào Proxy.

    on_press=True đọc anchorPoint (lúc bấm), False đọc dragPoint (lúc kéo).
    Cả hai luôn trả về 3 số (x, y, z).
    """
    if on_press:
        world_pt = cmds.draggerContext(CONTEXT_NAME, query=True, anchorPoint=True)
    else:
        world_pt = cmds.draggerContext(CONTEXT_NAME, query=True, dragPoint=True)
    src, direction, mouse_pt = _mouse_ray(world_pt)
    hit, normal = _hit_proxy(mesh_fn, src, direction)
    return hit, normal, mouse_pt


# ---------------------------------------------------------------------------
# Tìm Guide gần con trỏ
# ---------------------------------------------------------------------------

def _curve_shape(transform):
    shapes = cmds.listRelatives(transform, shapes=True, type='nurbsCurve',
                                fullPath=True, noIntermediate=True) or []
    return shapes[0] if shapes else None


def _to_screen(view, point):
    """Đổi điểm world sang toạ độ màn hình của viewport, trả về (x, y, không_bị_clip)."""
    result = view.worldToView(point)
    return float(result[0]), float(result[1]), bool(result[2]) if len(result) > 2 else True


def _find_guide_near(mouse_pt):
    """Tìm Guide có gốc gần con trỏ nhất trong bán kính PICK_RADIUS_PX pixel."""
    view = omui2.M3dView.active3dView()
    mx, my, _ = _to_screen(view, mouse_pt)

    nearest = None
    nearest_distance = PICK_RADIUS_PX
    for guide in cmds.ls('*.isHairFlowGuide', objectsOnly=True, long=True) or []:
        shape = _curve_shape(guide)
        if not shape:
            continue
        try:
            p = cmds.xform(shape + '.cv[0]', q=True, ws=True, t=True)
            gx, gy, visible = _to_screen(view, om2.MPoint(p[0], p[1], p[2]))
        except Exception:
            continue
        if not visible:
            continue
        distance = ((gx - mx) ** 2 + (gy - my) ** 2) ** 0.5
        if distance <= nearest_distance:
            nearest = guide
            nearest_distance = distance
    return nearest


# ---------------------------------------------------------------------------
# Tạo và dời Guide
# ---------------------------------------------------------------------------

def _build_straight_points(root, normal, length, cvs):
    points = []
    for i in range(cvs):
        point = root + normal * (length * i / float(cvs - 1))
        points.append((point.x, point.y, point.z))
    return points


def _create_guide(root, normal):
    # Tính độ dài trước khi tạo curve để Guide mới không tự lấy chính nó làm Guide gần nhất
    length = get_new_guide_length(root)
    cvs = get_guide_cvs()
    points = _build_straight_points(root, normal, length, cvs)
    crv = cmds.curve(d=3, p=points, name='hairGuide#')

    if cmds.objExists(GUIDE_GROUP):
        group = GUIDE_GROUP
    else:
        group = cmds.group(empty=True, name=GUIDE_GROUP)
    crv = cmds.parent(crv, group)[0]
    crv = cmds.ls(crv, long=True)[0]
    cmds.xform(crv, pivots=(root.x, root.y, root.z), worldSpace=True)
    mark_as_guide(crv)
    return crv


def _cv_offsets(guide, root):
    """Vector từ gốc tới từng CV của Guide (toạ độ world)."""
    shape = _curve_shape(guide)
    offsets = []
    if not shape:
        return offsets
    for cv in cmds.ls(shape + '.cv[*]', flatten=True) or []:
        p = cmds.xform(cv, q=True, ws=True, t=True)
        offsets.append(om2.MPoint(p[0], p[1], p[2]) - root)
    return offsets


def _set_guide_cvs(guide, root, offsets, quat):
    """Đặt lại các CV: gốc ở root, dáng cũ xoay theo quat."""
    shape = _curve_shape(guide)
    if not shape:
        return
    for i, offset in enumerate(offsets):
        point = root + offset.rotateBy(quat)
        cmds.xform('{0}.cv[{1}]'.format(shape, i), worldSpace=True,
                   translation=(point.x, point.y, point.z))
    cmds.xform(guide, pivots=(root.x, root.y, root.z), worldSpace=True)


# ---------------------------------------------------------------------------
# Callback của draggerContext
# ---------------------------------------------------------------------------

def _close_chunk():
    if _state['chunk_open']:
        try:
            cmds.undoInfo(closeChunk=True)
        except Exception:
            pass
        _state['chunk_open'] = False


def _reset_drag():
    _state['guide'] = None
    _state['offsets'] = []
    _state['normal'] = None


def _on_press():
    if cmds.draggerContext(CONTEXT_NAME, query=True, button=True) != 1:
        return

    try:
        mesh_fn = _get_mesh_fn()
        if mesh_fn is None:
            cmds.warning(u"Chưa có Proxy Mesh! Hãy chọn Mesh và bấm Set Proxy.")
            return
        _state['mesh_fn'] = mesh_fn

        cmds.undoInfo(openChunk=True)
        _state['chunk_open'] = True

        hit, normal, mouse_pt = _hit_at_cursor(mesh_fn, True)
        modifier = cmds.draggerContext(CONTEXT_NAME, query=True, modifier=True)
        guide = _find_guide_near(mouse_pt)

        if modifier == 'ctrl':
            if guide:
                cmds.delete(guide)
                cmds.select(clear=True)
            return

        if guide:
            # Dời Guide có sẵn: giữ dáng, lấy pháp tuyến Proxy tại gốc hiện tại làm mốc xoay
            p = cmds.xform(_curve_shape(guide) + '.cv[0]', q=True, ws=True, t=True)
            root = om2.MPoint(p[0], p[1], p[2])
            normal = om2.MVector(mesh_fn.getClosestNormal(root, om2.MSpace.kWorld)[0]).normal()
        else:
            if hit is None:
                # Click hụt Proxy: không làm gì
                return
            guide = _create_guide(hit, normal)
            root = hit

        _state['guide'] = guide
        _state['offsets'] = _cv_offsets(guide, root)
        _state['normal'] = normal
        cmds.select(guide, replace=True)
    except Exception as error:
        cmds.warning(u"Lỗi Create Guide: {0}".format(error))
        _reset_drag()
        _close_chunk()


def _on_drag():
    if cmds.draggerContext(CONTEXT_NAME, query=True, button=True) != 1:
        return
    guide = _state['guide']
    mesh_fn = _state['mesh_fn']
    if not guide or mesh_fn is None or not cmds.objExists(guide):
        return
    try:
        hit, normal, _ = _hit_at_cursor(mesh_fn, False)
        if hit is None:
            return
        quat = om2.MQuaternion(_state['normal'], normal)
        _set_guide_cvs(guide, hit, _state['offsets'], quat)
        cmds.refresh(currentView=True, force=True)
    except Exception as error:
        cmds.warning(u"Lỗi khi kéo Guide: {0}".format(error))


def _on_release():
    _reset_drag()
    _close_chunk()


def _on_finalize():
    _reset_drag()
    _close_chunk()


def start_tool(get_proxy_mesh):
    """Tạo draggerContext và chuyển Maya sang chế độ cắm Guide."""
    _state['get_proxy_mesh'] = get_proxy_mesh
    if not get_proxy_mesh():
        return

    # Tạo lại context mỗi lần để callback trỏ vào code mới nhất sau khi reload
    if cmds.draggerContext(CONTEXT_NAME, exists=True):
        cmds.deleteUI(CONTEXT_NAME)

    cmds.draggerContext(
        CONTEXT_NAME,
        pressCommand=_on_press,
        dragCommand=_on_drag,
        releaseCommand=_on_release,
        finalize=_on_finalize,
        space='world',
        projection='viewPlane',
        cursor='crossHair',
        image1=guide_display.icon_path(ICON_NAME),
        name=CONTEXT_NAME,
    )
    cmds.setToolTo(CONTEXT_NAME)
    guide_display.ensure_started()
    try:
        cmds.inViewMessage(
            assistMessage=u"Click lên Proxy để cắm Guide - kéo để dời - Ctrl+Click để xoá - Q để thoát",
            position='topCenter',
            fade=True,
        )
    except Exception:
        pass


def is_tool_active():
    """True nếu Maya đang ở lệnh Create Guide."""
    try:
        return cmds.currentCtx() == CONTEXT_NAME
    except RuntimeError:
        return False


def exit_tool():
    """Thoát lệnh Create Guide, trở về tool Select (giống bấm Q). Trả về True nếu đã thoát."""
    if not is_tool_active():
        return False
    # setToolTo gọi finalize của context nên bước undo đang mở được đóng lại
    cmds.setToolTo('selectSuperContext')
    return True


# ---------------------------------------------------------------------------
# Rebuild số CV (ô CVs): dùng cho Guide lẫn Curve thường
# ---------------------------------------------------------------------------

# sources: {long name transform: dữ liệu chụp lúc bắt đầu kéo slider}
#   Guide và Curve thường: (cvs, knots, degree) của curve_data()
#   Curve Generate (bám Guide qua node mtHairFollow): dict, xem _follow_source()
_rebuild = globals().get('_rebuild', {'sources': None, 'skipped': 0})

FOLLOW_NODE = 'mtHairFollow'
FOLLOW_SAMPLES_ATTR = 'curveSamples'


def selected_guides():
    """Các Guide đang chọn: chọn transform, shape, CV của Guide, chọn group chứa Guide,
    hoặc Guide đang ở chế độ Control Vertex (nằm trong hilite list) dù chưa chọn CV nào.

    Tắt chế độ Guide thì không có Guide nào được tính là đang chọn (không chỉnh được).
    """
    if not guide_display.editing_guides():
        return []
    return _selected_transforms(guide_display.guide_transform)


def selected_curves():
    """Các curve mà ô CVs (và Grab) tác động, theo chế độ Guide giống Grab: bật thì các
    Guide đang chọn, tắt thì các Curve thường đang chọn (Curve Generate, Curve vẽ tay).
    Nhận chọn transform, shape, CV, group chứa curve hoặc curve đang ở chế độ Control Vertex.
    """
    return _selected_transforms(_target_transform())


def _any_curve_transform(node):
    return guide_display.guide_transform(node) or guide_display.plain_curve_transform(node)


def _target_transform():
    """Hàm lọc curve đối tượng: tạm bỏ Guide Mode thì cả Guide lẫn Curve thường, còn không
    thì theo Guide Mode."""
    if not guide_display.guide_mode_enabled():
        return _any_curve_transform
    if guide_display.editing_guides():
        return guide_display.guide_transform
    return guide_display.plain_curve_transform


def last_selected_curve():
    """Curve chọn sau cùng theo chế độ Guide (như selected_curves), không có thì None.

    Dừng ngay ở curve đầu tiên tìm được tính từ cuối vùng chọn, nên chọn cả nghìn Curve
    vẫn nhanh (gọi mỗi lần đổi vùng chọn để slider CVs hiện số CV).
    """
    to_transform = _target_transform()
    selection = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    selection += cmds.ls(hilite=True, long=True) or []
    for node in reversed(selection):
        transform = to_transform(node)
        if transform:
            return transform
    for node in reversed(selection):
        for child in cmds.listRelatives(node, allDescendents=True, fullPath=True,
                                        type='transform') or []:
            transform = to_transform(child)
            if transform:
                return transform
    return None


def _selected_transforms(to_transform):
    selection = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    for node in cmds.ls(hilite=True, long=True) or []:
        if node not in selection:
            selection.append(node)
    if not selection:
        return []
    nodes = list(selection)
    nodes += cmds.listRelatives(selection, allDescendents=True, fullPath=True,
                                type='transform') or []
    result = []
    seen = set()
    for node in nodes:
        transform = to_transform(node)
        if transform and transform not in seen:
            seen.add(transform)
            result.append(transform)
    return result


def curve_data(guide):
    """Đọc CV (object space), knot và degree của curve; curve khép kín thì trả về None."""
    shape = _curve_shape(guide)
    if not shape:
        return None
    sel = om2.MSelectionList()
    sel.add(shape)
    fn = om2.MFnNurbsCurve(sel.getDagPath(0))
    if fn.form != om2.MFnNurbsCurve.kOpen:
        return None
    cvs = [(p.x, p.y, p.z) for p in fn.cvPositions(om2.MSpace.kObject)]
    return cvs, list(fn.knots()), fn.degree


def cv_count(guide):
    shape = _curve_shape(guide)
    if not shape:
        return None
    return len(cmds.ls(shape + '.cv[*]', flatten=True) or [])


def _history_source(shape):
    """Plug nguồn nối vào create của curve shape (curve có history), không có thì None."""
    sources = cmds.listConnections(shape + '.create', source=True, destination=False,
                                   plugs=True) or []
    return sources[0] if sources else None


def _read_tweaks(shape, count=None):
    """{chỉ số CV: (x, y, z)} của các tweak khác 0 (phần chỉnh tay trên curve có history).

    count: số CV của curve. Mảng controlPoints có thể còn phần tử ở chỉ số vượt quá số CV
    (sau khi giảm số CV), Maya đọc chúng ra giá trị của CV cuối nên phải bỏ qua.
    """
    tweaks = {}
    for index in cmds.getAttr(shape + '.controlPoints', multiIndices=True) or []:
        if count is not None and index >= count:
            continue
        value = cmds.getAttr('{}.controlPoints[{}]'.format(shape, index))
        if not value:
            continue
        value = tuple(value[0])
        if any(abs(v) > 1e-9 for v in value):
            tweaks[index] = value
    return tweaks


def _follow_source(transform, shape, plug):
    """Dữ liệu chụp của Curve Generate: node, chỉ số Curve trong node, số CV, tweak.

    Trả về None nếu plug không đến từ outCurves của node mtHairFollow có curveSamples
    (plugin cũ chưa có attr này: cần mở scene mới để nạp plugin mới).
    """
    node, attr = plug.split('.', 1)
    if cmds.nodeType(node) != FOLLOW_NODE or not attr.startswith('outCurves['):
        return None
    if not cmds.attributeQuery(FOLLOW_SAMPLES_ATTR, node=node, exists=True):
        return None
    try:
        index = int(attr[len('outCurves['):].split(']')[0])
    except ValueError:
        return None
    count = cv_count(transform)
    return {'node': node, 'index': index, 'shape': shape,
            'count': count, 'tweaks': _read_tweaks(shape, count),
            'tweak_indices': cmds.getAttr(shape + '.controlPoints', multiIndices=True) or []}


def _snapshot(transform):
    """Dữ liệu gốc để rebuild transform, None nếu không rebuild được."""
    shape = _curve_shape(transform)
    if not shape:
        return None
    plug = _history_source(shape)
    if plug:
        return _follow_source(transform, shape, plug)
    return curve_data(transform)


def _resample_tweaks(tweaks, old_count, new_count):
    """Tweak cho new_count CV, nội suy tuyến tính theo vị trí tương đối dọc curve.
    Cùng số CV thì trả về đúng tweak cũ."""
    if new_count == old_count:
        return dict(tweaks)
    result = {}
    for j in range(new_count):
        f = j * (old_count - 1) / float(new_count - 1)
        i0 = min(int(f), old_count - 2)
        t = f - i0
        a = tweaks.get(i0, (0.0, 0.0, 0.0))
        b = tweaks.get(i0 + 1, (0.0, 0.0, 0.0))
        value = tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
        if any(abs(v) > 1e-9 for v in value):
            result[j] = value
    return result


def _rebuild_follow(items, count):
    """Đổi số CV các Curve Generate: ghi curveSamples của node (mỗi node một lần ghi),
    rồi đặt lại tweak theo số CV mới. items: danh sách dict của _follow_source()."""
    by_node = {}
    for item in items:
        by_node.setdefault(item['node'], []).append(item)
    for node, node_items in by_node.items():
        if not cmds.objExists(node):
            continue
        samples = list(cmds.getAttr(node + '.' + FOLLOW_SAMPLES_ATTR) or [])
        size = max(item['index'] for item in node_items) + 1
        if len(samples) < size:
            samples.extend([0] * (size - len(samples)))
        for item in node_items:
            samples[item['index']] = count - 2
        cmds.setAttr(node + '.' + FOLLOW_SAMPLES_ATTR, samples, type='Int32Array')
    for item in items:
        shape = item['shape']
        if not item['tweaks'] or not cmds.objExists(shape):
            continue
        # Ép shape tính lại theo số CV mới trước khi ghi tweak: ghi vào chỉ số vượt quá
        # số CV đang có thì Maya ghi nhầm sang CV cuối
        cmds.getAttr(shape + '.spans')
        tweaks = _resample_tweaks(item['tweaks'], item['count'], count)
        current = cmds.getAttr(shape + '.controlPoints', multiIndices=True) or []
        for index in sorted(set(current) | set(item['tweak_indices']), reverse=True):
            if index >= count:
                cmds.removeMultiInstance('{}.controlPoints[{}]'.format(shape, index), b=True)
        for index in range(count):
            value = tweaks.get(index, (0.0, 0.0, 0.0))
            cmds.setAttr('{}.controlPoints[{}]'.format(shape, index), value[0], value[1],
                         value[2], type='double3')


def rebuild_guide(guide, count, source=None):
    """Rebuild curve (Guide hoặc Curve thường không có history) về đúng count CV
    (degree 3), giữ nguyên gốc và ngọn.

    Luôn rebuild từ source (bản gốc chụp lúc bắt đầu kéo slider) nên kéo qua lại
    không làm curve méo dần, kéo về đúng số CV ban đầu thì curve trở lại như cũ.
    Shape được thay hình dạng tại chỗ (curve -replace) nên thẻ Guide, màu và độ
    dày vẫn giữ nguyên.
    """
    source = source or curve_data(guide)
    if not source:
        return False
    cvs, knots, degree = source
    count = max(MIN_CVS, int(count))
    if count == len(cvs):
        new_cvs, new_knots, new_degree = cvs, knots, degree
    else:
        # Dựng curve tạm từ bản gốc rồi rebuild nó, không đụng vào curve thật
        temp = cmds.curve(point=cvs, knot=knots, degree=degree)
        try:
            cmds.rebuildCurve(temp, constructionHistory=False, replaceOriginal=True,
                              rebuildType=0, endKnots=1, keepRange=0,
                              keepEndPoints=True, keepTangents=False,
                              keepControlPoints=False, spans=count - 3, degree=3)
            result = curve_data(temp)
        finally:
            cmds.delete(temp)
        if not result:
            return False
        new_cvs, new_knots, new_degree = result
    cmds.curve(guide, replace=True, point=new_cvs, knot=new_knots, degree=new_degree)
    return True


def _restore_selection(selection, guides):
    """Chọn lại như cũ; CV đã chọn có thể không còn sau khi đổi số CV thì chọn curve."""
    try:
        if selection:
            cmds.select(selection, replace=True)
        else:
            cmds.select(clear=True)
    except (RuntimeError, ValueError):
        existing = [g for g in guides if cmds.objExists(g)]
        if existing:
            cmds.select(existing, replace=True)
        else:
            cmds.select(clear=True)


def rebuild_guides(sources, count):
    """Rebuild nhiều curve từ dữ liệu gốc và giữ nguyên vùng chọn."""
    count = max(MIN_CVS, int(count))
    selection = cmds.ls(selection=True, long=True) or []
    # Curve đang ở chế độ Control Vertex: thay hình curve làm mất hilite và kiểu chọn
    # Control Vertex, phải bật lại cả hai
    hilite = cmds.ls(hilite=True, long=True) or []
    hilite_types = guide_display.capture_hilite_types() if hilite else {}
    guide_display.pause(True)
    try:
        follow = []
        for guide, data in (sources or {}).items():
            if isinstance(data, dict):
                follow.append(data)
            elif cmds.objExists(guide):
                rebuild_guide(guide, count, data)
        if follow:
            _rebuild_follow(follow, count)
        _restore_selection(selection, list((sources or {}).keys()))
        guide_display.restore_hilite(hilite, hilite_types)
    finally:
        guide_display.pause(False)


def is_rebuilding():
    return _rebuild['sources'] is not None


def _begin_rebuild():
    """Chụp dữ liệu gốc của các curve đang chọn, mở undo chunk. False nếu không có curve nào.

    Curve có history khác (không phải Curve Generate) thì bỏ qua, số curve bỏ qua ghi vào
    _rebuild['skipped'] để báo khi thả slider.
    """
    if _rebuild['sources'] is not None:
        return True
    sources = {}
    skipped = 0
    for transform in selected_curves():
        data = _snapshot(transform)
        if data:
            sources[transform] = data
        else:
            skipped += 1
    _rebuild['skipped'] = skipped
    if not sources:
        _warn_skipped()
        return False
    # Curve đang ở chế độ Control Vertex: nhớ lại để undo/redo bật lại chế độ này
    hilite = cmds.ls(hilite=True, long=True) or []
    guide_display.remember_rebuild_hilite(
        [g for g in sources if g in hilite],
        guide_display.capture_hilite_types() if hilite else {})
    cmds.undoInfo(openChunk=True, chunkName=guide_display.REBUILD_CHUNK)
    _rebuild['sources'] = sources
    return True


def _warn_skipped():
    skipped = _rebuild.get('skipped', 0)
    _rebuild['skipped'] = 0
    if skipped:
        cmds.warning(u"Bỏ qua {} curve có history (không phải Curve Generate) hoặc khép kín: "
                     u"Delete History rồi đổi CVs lại. Curve Generate từ scene cũ cần mở "
                     u"lại scene để nạp plugin mới.".format(skipped))


def rebuild_drag(value):
    """Đang kéo slider CVs: rebuild ngay các curve đang chọn và hiện chấm ở mọi CV.
    Không chọn curve nào thì đổi số CV của Guide cắm mới và Curve Generate."""
    if _begin_rebuild():
        rebuild_guides(_rebuild['sources'], value)
        guide_display.set_preview(_rebuild['sources'].keys())
    else:
        set_new_guide_cvs(value, skip=('mt_guide_cvs',))


def rebuild_change(value):
    """Thả slider (hoặc gõ số): rebuild lần cuối rồi đóng undo chunk."""
    if not _begin_rebuild():
        set_new_guide_cvs(value, skip=('mt_guide_cvs',))
        return
    try:
        rebuild_guides(_rebuild['sources'], value)
        # Gõ số vào ô thì không qua rebuild_drag, nên bật chấm ở đây rồi hẹn giờ tắt
        guide_display.set_preview(_rebuild['sources'].keys())
    finally:
        _rebuild['sources'] = None
        cmds.undoInfo(closeChunk=True)
    _warn_skipped()
    guide_display.end_preview()
