# -*- coding: utf-8 -*-
"""Công cụ Grab: uốn dáng Guide hoặc Curve bằng brush, giống bút Grab của Sculpt.

- Đối tượng theo chế độ Guide: bật (Guide Mode ON) thì uốn Guide, tắt thì uốn Curve
  thường (Curve vẽ tay, Curve sinh từ Generate...). Đổi chế độ không cần thoát tool.
  Mọi mô tả "Guide" bên dưới áp dụng y hệt cho Curve thường khi tắt chế độ Guide.
  Curve thường đang để kiểu Template hoặc Reference thì brush bỏ qua.
  Curve sinh từ Generate có history (node mtHairFollow): CV dời bằng brush được Maya
  giữ dạng tweak, nên Curve vẫn bám Guide và giữ phần đã uốn.
- Vòng brush đi theo con trỏ trên viewport.
- Giữ chuột trái kéo: phần Guide nằm trong vòng brush đi theo con trỏ, càng gần
  tâm càng đi nhiều. Xét cả CV lẫn đường curve: đoạn curve nằm trong vòng thì
  các CV điều khiển đoạn đó bị kéo, dù bản thân CV nằm ngoài vòng. Điểm gốc
  (cv[0]) luôn đứng yên nên Guide không rời khỏi bề mặt Proxy.
- Giữ độ dài (thiết lập "grabKeepLength"): sau khi dời, từng đoạn giữa hai CV
  được kéo về đúng độ dài cũ, tính từ gốc ra ngọn.
- Không đâm vào Proxy (thiết lập "grabCollide"): CV bị kéo chìm vào Proxy được
  đẩy ra ngoài bề mặt.
- Phần Guide bị Proxy che (bắn tia từ camera thấy Proxy chắn trước) thì bỏ qua,
  để kéo tóc phía trước không làm xô lệch tóc phía sau; nhìn thấy là kéo được.
- Giữ Shift rồi kéo chuột trái (như Shift để Smooth của Sculpt): relax các CV
  trong vòng brush, CV trượt dọc theo Guide cho cách đều nhau mà giữ dáng; gốc và
  ngọn đứng yên. Bật "Giữ độ dài" thì sau mỗi lần relax kéo Guide về độ dài cũ.
  Mức smooth (thiết lập "grabSmooth", 0 đến 100%) lớn hơn 0 thì ngoài dàn đều còn làm
  mượt dáng: chỗ gãy, lượn nhỏ phẳng ra trước, tô lâu thì curve thẳng dần. Bật "Giữ độ
  dài" thì sợi giữ độ dài thật nên ngọn vươn ra, tắt thì ngọn đứng yên và sợi ngắn lại.
- Giữ Shift rồi kéo chuột giữa lên, xuống: tăng, giảm mức smooth.
- Phạm vi: không chọn Guide nào thì brush tác động mọi Guide đang hiện; đang chọn
  Guide (transform, shape, CV, group chứa Guide hoặc Guide ở chế độ Control Vertex)
  thì chỉ tác động các Guide đó.
- Ctrl + kéo chuột trái: bỏ chọn các Guide brush quét qua. Ctrl + Shift + kéo: chọn
  thêm Guide brush quét qua. Không cần thoát công cụ.
- Kéo chuột giữa: dời cả Guide trượt trên bề mặt Proxy (các Guide chạm vòng brush,
  trong phạm vi đang chọn). Gốc luôn bám bề mặt, dáng Guide xoay theo pháp tuyến
  mới như khi dời Guide bằng Create Guide.
- Ctrl + kéo chuột giữa: chỉ dời điểm gốc (cv[0]) trượt trên bề mặt Proxy, các CV còn
  lại đứng yên. Dùng cỡ vòng của bút quét chọn vì đó là vòng đang hiện khi giữ Ctrl.
  Có gốc nằm trong vòng thì chỉ dời các gốc đó, không có thì dời gốc của các Guide
  chạm vòng.
- Giữ phím B rồi kéo chuột trái sang ngang (như bút Sculpt của Maya): đổi cỡ brush.
  Bút quét chọn (Ctrl, Ctrl + Shift) có cỡ riêng: giữ Ctrl + B rồi kéo chuột trái.
- Mỗi lần kéo là một bước undo. Q (hoặc chọn tool khác): thoát.
"""
from __future__ import unicode_literals

import math

import maya.cmds as cmds
import maya.api.OpenMaya as om2
import maya.api.OpenMayaUI as omui2

from SourceCode.Logic import guide_display
from SourceCode.Logic import guide_tool

try:
    from PySide6 import QtCore, QtWidgets
    from shiboken6 import wrapInstance
except ImportError:
    try:
        from PySide2 import QtCore, QtWidgets
        from shiboken2 import wrapInstance
    except ImportError:
        QtCore = QtWidgets = wrapInstance = None


CONTEXT_NAME = 'MT_GrabGuideCtx'
# Icon hiện ở ô tool trên Toolbox và trong bảng Tool Settings
ICON_NAME = 'MT_GrabGuide.png'
MIN_RADIUS = 5.0
MAX_RADIUS = 1000.0
# Khoảng đẩy CV ra khỏi mặt Proxy, tính theo đường chéo bounding box của Proxy
COLLIDE_OFFSET_RATIO = 0.002
# Mỗi lần chuột di chuyển khi relax, CV ở tâm brush đi được phần này quãng đường
# tới vị trí cách đều (mép brush đi ít hơn theo falloff)
RELAX_STRENGTH = 0.3
# Độ mạnh của phép làm mượt ở mức smooth 100%. Lượn càng nhỏ thì phẳng càng nhanh.
SMOOTH_RATE = 0.6
# Mỗi lần chuột di chuyển, CV ở tâm brush đi được phần này quãng đường tới chỗ mượt
SMOOTH_STEP = 0.35
# Smooth có giữ độ dài mà CV bị Proxy đẩy ra: số lượt chỉnh lại độ dài tối đa
COLLIDE_PASSES = 4
# Giữ Shift + kéo chuột giữa: mỗi pixel đổi bao nhiêu phần trăm mức smooth
SMOOTH_PER_PIXEL = 0.5

# Giữ qua các lần reload để còn gỡ được event filter cũ
_grab = globals().get('_grab', {})
_grab.setdefault('filters', [])
_grab.setdefault('get_proxy_mesh', None)
_grab.setdefault('chunk_open', False)
_grab.setdefault('mode', None)
# Đang giữ phím B (đổi cỡ brush) và event filter bắt phím đó
_grab.setdefault('resize_key', False)
_grab.setdefault('key_filter', None)


# ---------------------------------------------------------------------------
# Thiết lập
# ---------------------------------------------------------------------------

# Bán kính của bút kéo/relax và bút quét chọn (Ctrl, Ctrl + Shift) lưu riêng
RADIUS_SETTINGS = {False: 'grabRadius', True: 'grabSelectRadius'}


def get_radius(select=False):
    """Bán kính brush (pixel). select=True: bút quét chọn Guide."""
    value = float(guide_display.get_setting(RADIUS_SETTINGS[bool(select)]))
    return min(max(value, MIN_RADIUS), MAX_RADIUS)


def set_radius(value, select=False):
    value = min(max(float(value), MIN_RADIUS), MAX_RADIUS)
    guide_display.set_setting(RADIUS_SETTINGS[bool(select)], value)
    return value


def get_smooth():
    """Mức smooth khi giữ Shift + kéo (phần trăm), 0 là chỉ dàn đều CV."""
    return min(max(float(guide_display.get_setting('grabSmooth')), 0.0), 100.0)


def set_smooth(value):
    value = min(max(float(value), 0.0), 100.0)
    guide_display.set_setting('grabSmooth', value)
    return value


def _smooth_label(value):
    """Chữ hiện cạnh vòng brush (plugin chỉ vẽ được chữ ASCII)."""
    return 'Smooth {0:d}%'.format(int(round(value)))


def _is_select_action(action):
    return action in ('select', 'deselect')


def _falloff(t):
    """Mức ảnh hưởng theo khoảng cách tới tâm brush (t = khoảng cách / bán kính)."""
    if t >= 1.0:
        return 0.0
    # Đảo ngược smoothstep: tâm 1, mép 0, chuyển mượt ở cả hai đầu
    return 1.0 - t * t * (3.0 - 2.0 * t)


# ---------------------------------------------------------------------------
# Toạ độ con trỏ
# ---------------------------------------------------------------------------

def _cursor(on_press):
    """Vị trí con trỏ trong viewport đang dùng: (view, tia src, hướng tia, x, y pixel)."""
    if on_press:
        world_pt = cmds.draggerContext(CONTEXT_NAME, query=True, anchorPoint=True)
    else:
        world_pt = cmds.draggerContext(CONTEXT_NAME, query=True, dragPoint=True)
    view = omui2.M3dView.active3dView()
    src, direction, mouse_pt = guide_tool._mouse_ray(world_pt)
    x, y, _ = guide_tool._to_screen(view, mouse_pt)
    return view, src, direction, x, y


def _camera_name(view):
    try:
        return view.getCamera().fullPathName()
    except RuntimeError:
        return ''


def _ray_plane(src, direction, plane_point, plane_normal):
    """Giao điểm của tia với mặt phẳng, None nếu tia song song với mặt phẳng."""
    denom = direction * plane_normal
    if abs(denom) < 1e-8:
        return None
    t = ((plane_point - src) * plane_normal) / denom
    return src + direction * t


# ---------------------------------------------------------------------------
# Chọn các CV chịu ảnh hưởng
# ---------------------------------------------------------------------------

# Số điểm lấy mẫu trên mỗi span của curve khi tìm đoạn curve nằm trong vòng brush
SAMPLES_PER_SPAN = 10
# Sai số khi xét điểm có bị Proxy che không, theo đường chéo bounding box của Proxy
# (điểm sát bề mặt như gốc Guide không bị tính là bị che)
OCCLUDE_TOLERANCE_RATIO = 0.005


def _full_knots(fn):
    """Dãy knot đầy đủ theo sách NURBS: Maya bỏ bớt knot ở hai đầu, thêm lại."""
    knots = list(fn.knots())
    return [knots[0]] + knots + [knots[-1]]


def _find_span(last_cv, degree, u, knots):
    """Chỉ số span chứa tham số u (thuật toán A2.1 của sách The NURBS Book)."""
    if u >= knots[last_cv + 1]:
        return last_cv
    if u <= knots[degree]:
        return degree
    low = degree
    high = last_cv + 1
    mid = (low + high) // 2
    while u < knots[mid] or u >= knots[mid + 1]:
        if u < knots[mid]:
            high = mid
        else:
            low = mid
        mid = (low + high) // 2
    return mid


def _basis(span, u, degree, knots):
    """Giá trị các hàm cơ sở khác 0 tại u (A2.2), ứng với CV span-degree .. span."""
    values = [1.0] + [0.0] * degree
    left = [0.0] * (degree + 1)
    right = [0.0] * (degree + 1)
    for j in range(1, degree + 1):
        left[j] = u - knots[span + 1 - j]
        right[j] = knots[span + j] - u
        saved = 0.0
        for r in range(j):
            denom = right[r + 1] + left[j - r]
            temp = values[r] / denom if denom != 0.0 else 0.0
            values[r] = saved + right[r + 1] * temp
            saved = left[j - r] * temp
        values[j] = saved
    return values


def _visibility_test(mesh_fn, cam_fn):
    """Hàm kiểm tra một điểm có nhìn thấy từ camera không (không bị Proxy che)."""
    if mesh_fn is None:
        return lambda point: True
    box = cmds.exactWorldBoundingBox(mesh_fn.fullPathName())
    diagonal = om2.MPoint(box[0], box[1], box[2]).distanceTo(om2.MPoint(box[3], box[4], box[5]))
    tolerance = diagonal * OCCLUDE_TOLERANCE_RATIO
    ortho = cam_fn.isOrtho()
    eye = cam_fn.eyePoint(om2.MSpace.kWorld)
    view_dir = cam_fn.viewDirection(om2.MSpace.kWorld).normal()
    try:
        accel = mesh_fn.autoUniformGridParams()
    except (AttributeError, RuntimeError):
        accel = None

    def visible(point):
        if ortho:
            src = point - view_dir * guide_tool.ORTHO_RAY_BACK
        else:
            src = eye
        direction = point - src
        distance = direction.length()
        if distance < 1e-8:
            return True
        direction = direction / distance
        args = (om2.MFloatPoint(src.x, src.y, src.z),
                om2.MFloatVector(direction.x, direction.y, direction.z),
                om2.MSpace.kWorld, distance, False)
        hit = None
        try:
            if accel is not None:
                try:
                    hit = mesh_fn.closestIntersection(*(args + (None, None, False, accel)))
                except TypeError:
                    # Bản Maya không nhận tham số accelParams: bắn tia không tăng tốc
                    hit = mesh_fn.closestIntersection(*args)
            else:
                hit = mesh_fn.closestIntersection(*args)
        except RuntimeError:
            return True
        if not hit or len(hit) < 3 or hit[2] < 0:
            return True
        return hit[1] >= distance - tolerance

    return visible


def _curve_weights(fn, view, mx, my, radius, visible, weights):
    """Ảnh hưởng truyền qua đường curve: lấy mẫu dọc curve, điểm nào nằm trong vòng
    brush (và không bị che) thì các CV điều khiển đoạn đó nhận ảnh hưởng theo hàm
    cơ sở B-spline, chuẩn hoá để CV chi phối mạnh nhất nhận đủ mức của điểm mẫu.

    Nhờ vậy đặt brush lên đoạn curve nằm giữa hai CV cách xa nhau vẫn kéo được.
    Trả về (mức ảnh hưởng, điểm trên curve) của điểm mẫu gần tâm brush nhất.
    """
    degree = fn.degree
    knots = _full_knots(fn)
    last_cv = len(weights) - 1
    start, end = fn.knotDomain
    count = max(2, fn.numSpans * SAMPLES_PER_SPAN + 1)
    best = (0.0, None)
    for k in range(count):
        u = start + (end - start) * k / float(count - 1)
        point = fn.getPointAtParam(u, om2.MSpace.kWorld)
        sx, sy, on_screen = guide_tool._to_screen(view, point)
        if not on_screen:
            continue
        sample_weight = _falloff((((sx - mx) ** 2 + (sy - my) ** 2) ** 0.5) / radius)
        if sample_weight <= 0.0 or not visible(point):
            continue
        span = _find_span(last_cv, degree, u, knots)
        values = _basis(span, u, degree, knots)
        peak = max(values)
        if peak <= 0.0:
            continue
        for j, value in enumerate(values):
            index = span - degree + j
            weight = sample_weight * value / peak
            if 0 <= index <= last_cv and weight > weights[index]:
                weights[index] = weight
        if sample_weight > best[0]:
            best = (sample_weight, om2.MPoint(point))
    return best


# ---------------------------------------------------------------------------
# Đối tượng của brush: Guide (bật chế độ Guide) hoặc Curve thường (tắt)
# ---------------------------------------------------------------------------

def curve_mode():
    """Đang uốn Curve thường (tắt chế độ Guide) thay vì Guide."""
    return not guide_display.editing_guides()


def target_label():
    if not guide_display.guide_mode_enabled():
        return 'Guide'
    return 'Curve' if curve_mode() else 'Guide'


def _filter_target_shapes(shapes):
    """Giữ các curve shape (bỏ intermediate) thuộc đối tượng của chế độ hiện tại."""
    shapes = cmds.ls(shapes, type='nurbsCurve', long=True, noIntermediate=True) or []
    if not shapes:
        return []
    guide_nodes = guide_display.guide_nodes()
    want_guides = not curve_mode()
    # Tạm bỏ Guide Mode: chọn gì uốn nấy (Guide lẫn Curve thường)
    any_kind = not guide_display.guide_mode_enabled()
    result = []
    seen = set()
    for shape in shapes:
        if shape in seen or (not any_kind and (shape in guide_nodes) != want_guides):
            continue
        seen.add(shape)
        result.append(shape)
    return result


def _all_target_shapes():
    if curve_mode():
        return guide_display.plain_curve_shapes()
    shapes = []
    for guide in guide_display.all_guides():
        shape = guide_display.curve_shape(guide)
        if shape:
            shapes.append(shape)
    return shapes


def _transform_of(shape):
    return shape.rsplit('|', 1)[0]


def _shapes_under(nodes):
    """Curve shape của các node: chính node là shape, shape con của transform, và mọi
    shape nằm dưới group."""
    nodes = [n for n in nodes if cmds.objExists(n)]
    if not nodes:
        return []
    shapes = cmds.ls(nodes, type='nurbsCurve', long=True) or []
    shapes += cmds.listRelatives(nodes, allDescendents=True, type='nurbsCurve',
                                 fullPath=True) or []
    return shapes


def selected_target_shapes():
    """Shape của các Guide (hoặc Curve thường khi tắt chế độ Guide) đang chọn: chọn
    transform, shape, CV, group chứa chúng, hoặc đang ở chế độ Control Vertex (hilite)."""
    selection = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    for node in cmds.ls(hilite=True, long=True) or []:
        if node not in selection:
            selection.append(node)
    if not selection:
        return []
    return _filter_target_shapes(_shapes_under(selection))


def _user_locked(path):
    """Curve đang Template hoặc Reference/Template qua Drawing Override: không cho kéo."""
    try:
        fn = om2.MFnDependencyNode(path.node())
        if fn.findPlug('template', False).asBool():
            return True
        if fn.findPlug('overrideEnabled', False).asBool():
            return fn.findPlug('overrideDisplayType', False).asInt() != 0
    except RuntimeError:
        pass
    return False


def _entries(shapes=None):
    """Mục của các curve brush được xét (shapes: chỉ các shape này, None thì mọi đối tượng
    của chế độ hiện tại). Chỉ lấy curve đang hiện; Curve thường bị khoá thì bỏ.

    Mỗi mục là dict: guide (transform), shape, path. Vị trí CV trên màn hình được tính
    lần đầu cần tới rồi giữ lại cho cả lần kéo (camera không đổi khi đang kéo).
    """
    if shapes is None:
        shapes = _all_target_shapes()
    sel = om2.MSelectionList()
    names = []
    for shape in shapes:
        try:
            sel.add(shape)
            names.append(shape)
        except RuntimeError:
            pass
    check_lock = curve_mode() or not guide_display.guide_mode_enabled()
    entries = []
    for i in range(sel.length()):
        try:
            path = sel.getDagPath(i)
        except RuntimeError:
            continue
        if not path.isVisible():
            continue
        if check_lock and _user_locked(path):
            continue
        name = path.fullPathName()
        entries.append({'guide': _transform_of(name), 'shape': name, 'path': path})
    return entries


def _entry_screen(entry, view):
    """(điểm CV world, toạ độ màn hình, khung bao màn hình) của mục, tính một lần."""
    if 'points' not in entry:
        fn = om2.MFnNurbsCurve(entry['path'])
        points = [om2.MPoint(p) for p in fn.cvPositions(om2.MSpace.kWorld)]
        screen = [guide_tool._to_screen(view, p) for p in points]
        entry['points'] = points
        entry['screen'] = screen
        if screen:
            xs = [p[0] for p in screen]
            ys = [p[1] for p in screen]
            entry['box'] = (min(xs), max(xs), min(ys), max(ys))
        else:
            entry['box'] = None
    return entry['points'], entry['screen'], entry['box']


def _invalidate(entry):
    """Curve vừa bị dời CV: lần sau phải đọc lại vị trí."""
    for key in ('points', 'screen', 'box'):
        entry.pop(key, None)


def _box_near(box, mx, my, radius):
    """Khung bao trên màn hình của các CV có chạm vòng brush không.

    Curve luôn nằm trong bao lồi của các CV, nên khung bao không chạm vòng brush
    thì cả curve cũng không chạm, bỏ qua sớm cho nhanh.
    """
    if box is None:
        return False
    dx = max(box[0] - mx, 0.0, mx - box[1])
    dy = max(box[2] - my, 0.0, my - box[3])
    return dx * dx + dy * dy < radius * radius


def _collect_strands(view, mx, my, radius, mesh_fn, only=None, touch_root=False,
                     entries=None, skip=None):
    """Các curve có CV hoặc đoạn curve nằm trong vòng brush và nhìn thấy được từ camera.

    only: chỉ xét các shape này, None thì xét mọi đối tượng của chế độ hiện tại.
    entries: danh sách mục đã dựng sẵn cho cả lần kéo (nhanh hơn khi có nhiều Curve).
    skip: hàm nhận mục, trả về True thì bỏ qua mục đó.
    touch_root: True khi quét chọn, chạm vào gốc cũng tính (khi kéo thì gốc không tính
    vì gốc không bao giờ dời).

    Trả về (danh sách curve kèm vị trí gốc và mức ảnh hưởng từng CV, điểm trên curve
    gần tâm brush nhất dùng làm độ sâu của mặt phẳng kéo).
    """
    if entries is None:
        entries = _entries(only)
    cam_fn = om2.MFnCamera(view.getCamera())
    visible = _visibility_test(mesh_fn, cam_fn)
    strands = []
    best = (0.0, None)
    for entry in entries:
        if skip is not None and skip(entry):
            continue
        try:
            points, screen, box = _entry_screen(entry, view)
        except RuntimeError:
            # Curve đã bị xoá
            continue
        if len(points) < 2 or not _box_near(box, mx, my, radius):
            continue
        guide = entry['guide']
        shape = entry['shape']
        fn = om2.MFnNurbsCurve(entry['path'])
        points = list(points)

        weights = [0.0] * len(points)
        # CV nằm ngay trong vòng brush (thấy rõ khi đang hiện chấm CV)
        for i in range(0 if touch_root else 1, len(points)):
            sx, sy, on_screen = screen[i]
            if not on_screen:
                continue
            weight = _falloff((((sx - mx) ** 2 + (sy - my) ** 2) ** 0.5) / radius)
            if weight > 0.0 and visible(points[i]):
                weights[i] = weight
        # Đoạn curve nằm trong vòng brush
        sample = _curve_weights(fn, view, mx, my, radius, visible, weights)
        if sample[0] > best[0]:
            best = sample
        # Gốc luôn có mức ảnh hưởng 0 để không bao giờ rời khỏi chỗ cắm
        if not touch_root:
            weights[0] = 0.0
        if max(weights) <= 0.0:
            continue
        lengths = [0.0] + [points[i].distanceTo(points[i - 1]) for i in range(1, len(points))]
        strands.append({'guide': guide, 'shape': shape, 'orig': points,
                        'current': list(points), 'weights': weights, 'lengths': lengths,
                        'entry': entry})
    return strands, best[1]


def _grab_depth(strands, curve_point=None):
    """Độ sâu của mặt phẳng kéo: điểm trên curve gần tâm brush nhất; không có thì
    lấy CV chịu ảnh hưởng mạnh nhất."""
    if curve_point is not None:
        return curve_point
    best = None
    best_weight = -1.0
    for strand in strands:
        for point, weight in zip(strand['orig'], strand['weights']):
            if weight > best_weight:
                best, best_weight = point, weight
    return best


# ---------------------------------------------------------------------------
# Dời CV
# ---------------------------------------------------------------------------

def _push_out(mesh_fn, point, offset):
    """CV nằm trong Proxy thì đẩy ra ngoài bề mặt một khoảng offset."""
    try:
        closest, normal, _ = mesh_fn.getClosestPointAndNormal(point, om2.MSpace.kWorld)
    except RuntimeError:
        return point
    normal = om2.MVector(normal).normal()
    if (point - closest) * normal >= 0.0:
        return point
    return closest + normal * offset


def _solve_strand(strand, delta, keep_length, mesh_fn, offset):
    """Vị trí mới của các CV sau khi dời một khoảng delta theo mức ảnh hưởng."""
    orig = strand['orig']
    weights = strand['weights']
    lengths = strand['lengths']
    result = [orig[0]]
    for i in range(1, len(orig)):
        point = orig[i] + delta * weights[i]
        if keep_length:
            segment = point - result[i - 1]
            if segment.length() > 1e-8:
                point = result[i - 1] + segment.normal() * lengths[i]
            else:
                point = result[i - 1] + (orig[i] - orig[i - 1])
        if mesh_fn is not None and point.distanceTo(orig[i]) > 1e-6:
            point = _push_out(mesh_fn, point, offset)
        result.append(point)
    return result


def _apply_strand(strand, points):
    """Ghi vị trí CV vào Guide (có undo), chỉ ghi các CV thật sự đổi chỗ."""
    shape = strand['shape']
    current = strand['current']
    for i in range(1, len(points)):
        point = points[i]
        if point.distanceTo(current[i]) < 1e-7:
            continue
        cmds.xform('{0}.cv[{1}]'.format(shape, i), worldSpace=True,
                   translation=(point.x, point.y, point.z))
        current[i] = point


def _polyline_length(points):
    return sum(points[i].distanceTo(points[i - 1]) for i in range(1, len(points)))


def _relax_targets(points):
    """Vị trí cách đều của các CV: chia đường gấp khúc nối các CV thành các đoạn
    bằng nhau, gốc và ngọn giữ nguyên. Điểm mới nằm trên đường gấp khúc cũ nên
    Guide giữ được dáng."""
    count = len(points)
    targets = list(points)
    if count < 3:
        return targets
    cumulative = [0.0]
    for i in range(1, count):
        cumulative.append(cumulative[-1] + points[i].distanceTo(points[i - 1]))
    total = cumulative[-1]
    if total < 1e-8:
        return targets
    segment = 0
    for i in range(1, count - 1):
        distance = total * i / float(count - 1)
        while segment < count - 2 and cumulative[segment + 1] < distance:
            segment += 1
        length = cumulative[segment + 1] - cumulative[segment]
        t = (distance - cumulative[segment]) / length if length > 1e-12 else 0.0
        targets[i] = points[segment] + (points[segment + 1] - points[segment]) * t
    return targets


def _restore_length(points, length):
    """Co giãn đều mọi đoạn (giữ hướng từng đoạn, gốc đứng yên) cho đường gấp khúc
    về đúng độ dài length."""
    current = _polyline_length(points)
    if current < 1e-8 or abs(current - length) < 1e-9:
        return points
    scale = length / current
    result = [points[0]]
    for i in range(1, len(points)):
        result.append(result[i - 1] + (points[i] - points[i - 1]) * scale)
    return result


def _smooth_points(points, weights, smooth):
    """Làm mượt dáng: mỗi CV bị kéo về giữa hai CV bên cạnh, gốc và ngọn đứng yên.

    Giải một lần cho cả curve (hệ ba đường chéo) thay vì lặp nhiều vòng, nên mức nào
    cũng không bị rung. Mức kéo tính theo số CV để curve ít hay nhiều CV mượt đi nhanh
    như nhau. Mức smooth lấy bình phương để đoạn đầu của thanh kéo chỉnh được mịn.
    """
    count = len(points)
    if count < 3 or smooth <= 0.0:
        return list(points)
    rate = SMOOTH_RATE * (smooth / 100.0) ** 2 / (1.0 - math.cos(math.pi / (count - 1)))
    follow = [0.0]
    values = [om2.MVector(points[0])]
    for i in range(1, count - 1):
        pull = 0.5 * rate * min(max(weights[i], 0.0), 1.0)
        pivot = 1.0 + 2.0 * pull - pull * follow[i - 1]
        follow.append(pull / pivot)
        values.append((om2.MVector(points[i]) + values[i - 1] * pull) * (1.0 / pivot))
    result = list(points)
    for i in range(count - 2, 0, -1):
        result[i] = om2.MPoint(values[i] + om2.MVector(result[i + 1]) * follow[i])
    return result


def _length_rows(fn, count):
    """Hàm cơ sở tại các điểm mẫu dọc curve: danh sách (CV đầu tiên, các hệ số), để đo
    độ dài curve từ vị trí CV mà không phải ghi CV vào scene."""
    degree = fn.degree
    knots = _full_knots(fn)
    start, end = fn.knotDomain
    samples = max(2, fn.numSpans * SAMPLES_PER_SPAN + 1)
    rows = []
    for k in range(samples):
        u = start + (end - start) * k / float(samples - 1)
        span = _find_span(count - 1, degree, u, knots)
        rows.append((span - degree, _basis(span, u, degree, knots)))
    return rows


def _curve_length(rows, points):
    """Độ dài thật của curve (không phải của đường gấp khúc nối các CV)."""
    coords = [(p.x, p.y, p.z) for p in points]
    total = 0.0
    last = None
    for first, values in rows:
        x = y = z = 0.0
        for j, value in enumerate(values):
            px, py, pz = coords[first + j]
            x += px * value
            y += py * value
            z += pz * value
        if last is not None:
            total += ((x - last[0]) ** 2 + (y - last[1]) ** 2 + (z - last[2]) ** 2) ** 0.5
        last = (x, y, z)
    return total


def _keep_curve_length(strand, points):
    """Đưa curve về độ dài thật lúc bắt đầu tô: chỉ co giãn các đoạn trong vòng brush,
    phần ngoài vòng giữ nguyên dáng và dời theo.

    Phải đo độ dài thật của curve: đường gấp khúc nối CV của sợi đang lượn dài hơn sợi
    nhiều, giữ độ dài đường gấp khúc thì smooth xong sợi dài hẳn ra.
    """
    entry = strand['entry']
    if 'length_rows' not in entry:
        rows = _length_rows(om2.MFnNurbsCurve(entry['path']), len(points))
        entry['length_rows'] = rows
        entry['length'] = _curve_length(rows, strand['orig'])
    rows = entry['length_rows']
    weights = strand['weights']
    edges = [points[i] - points[i - 1] for i in range(1, len(points))]
    shares = [min(max(weights[i - 1], weights[i]), 1.0) for i in range(1, len(points))]
    reach = sum(edge.length() * share for edge, share in zip(edges, shares))
    current = _curve_length(rows, points)
    missing = entry['length'] - current
    if reach < 1e-8 or abs(missing) < 1e-9:
        return points

    def stretched(amount):
        result = [points[0]]
        for edge, share in zip(edges, shares):
            result.append(result[-1] + edge * (1.0 + amount * share))
        return result

    # Thử một lần rồi chỉnh theo tỉ lệ. Phần lệch rất nhỏ còn lại được bù ở bước sau vì
    # luôn so với độ dài lúc bắt đầu tô.
    first = min(max(missing / reach, -0.5), 1.0)
    gained = _curve_length(rows, stretched(first)) - current
    if gained * missing <= 0.0:
        return points
    return stretched(min(max(first * missing / gained, -0.5), 1.0))


def _surface_gap(mesh_fn, point):
    """(khoảng cách có dấu tới Proxy, điểm gần nhất, hướng ra ngoài), khoảng cách âm là
    nằm trong Proxy. None nếu không tính được."""
    try:
        closest, normal, _ = mesh_fn.getClosestPointAndNormal(point, om2.MSpace.kWorld)
    except RuntimeError:
        return None
    closest = om2.MPoint(closest)
    normal = om2.MVector(normal).normal()
    away = point - closest
    gap = away.length()
    if away * normal < 0.0:
        return -gap, closest, normal
    return gap, closest, (away / gap if gap > 1e-6 else normal)


def _keep_outside(points, orig, mesh_fn, offset, floors):
    """Giữ các CV vừa đổi chỗ không lún vào gần Proxy hơn trước (sửa thẳng vào points).

    Mỗi CV có mức sàn riêng: khoảng cách tới Proxy trước bước này, tối đa là offset. Dùng
    một mức cố định cho mọi CV (như _push_out) thì CV lún dần từ offset về 0 rồi bật ra,
    lặp mãi, nhìn như bị rung. floors: mức sàn đã tính của lần tô này, theo chỉ số CV.
    Trả về True nếu có CV phải dời đáng kể.
    """
    pushed = False
    for i in range(1, len(points)):
        if points[i].distanceTo(orig[i]) <= 1e-6:
            continue
        found = _surface_gap(mesh_fn, points[i])
        if found is None or found[0] >= offset:
            continue
        if i not in floors:
            before = _surface_gap(mesh_fn, orig[i])
            # CV vốn đã chìm trong Proxy thì đưa hẳn ra ngoài
            floors[i] = offset if before is None or before[0] < 0.0 else min(before[0], offset)
        gap, closest, away = found
        if gap < floors[i]:
            points[i] = closest + away * floors[i]
            pushed = pushed or floors[i] - gap > offset * 0.01
    return pushed


def _smooth_strand(strand, points, smooth, keep_length, mesh_fn, offset):
    """Một bước làm mượt dáng, tính tiếp từ points (CV đã dàn đều)."""
    targets = _smooth_points(points, strand['weights'], smooth)
    result = list(points)
    for i in range(1, len(points)):
        # Mỗi bước chỉ đi một phần tới chỗ mượt, mép brush đi ít hơn: brush lướt tới CV
        # nào thì CV đó bắt đầu dời từ từ chứ không nhảy một phát
        amount = SMOOTH_STEP * min(max(strand['weights'][i], 0.0), 1.0)
        result[i] = points[i] + (targets[i] - points[i]) * amount
    if keep_length:
        result = _keep_curve_length(strand, result)
    if mesh_fn is None:
        return result
    floors = {}
    pushed = _keep_outside(result, strand['orig'], mesh_fn, offset, floors)
    for _ in range(COLLIDE_PASSES):
        if not (pushed and keep_length):
            break
        # Đẩy ra khỏi Proxy làm sợi dài thêm: kéo về độ dài cũ rồi xét lại, không thì
        # tô nhiều lần trên tóc nằm sát đầu sợi sẽ dài dần
        result = _keep_curve_length(strand, result)
        pushed = _keep_outside(result, strand['orig'], mesh_fn, offset, floors)
    return result


def _relax_strand(strand, strength, keep_length, mesh_fn, offset, smooth=0.0):
    """Vị trí mới của các CV sau một bước relax theo mức ảnh hưởng của brush.
    smooth: mức làm mượt dáng (phần trăm), 0 thì chỉ dàn đều CV."""
    orig = strand['orig']
    weights = strand['weights']
    targets = _relax_targets(orig)
    result = [orig[0]]
    for i in range(1, len(orig)):
        amount = min(max(weights[i] * strength, 0.0), 1.0)
        result.append(orig[i] + (targets[i] - orig[i]) * amount)
    if smooth > 0.0:
        return _smooth_strand(strand, result, smooth, keep_length, mesh_fn, offset)
    if keep_length:
        result = _restore_length(result, _polyline_length(orig))
    if mesh_fn is not None:
        for i in range(1, len(result)):
            if result[i].distanceTo(orig[i]) > 1e-6:
                result[i] = _push_out(mesh_fn, result[i], offset)
    return result


# ---------------------------------------------------------------------------
# Callback của draggerContext
# ---------------------------------------------------------------------------

def _close_chunk():
    if _grab['chunk_open']:
        try:
            cmds.undoInfo(closeChunk=True)
        except RuntimeError:
            pass
        _grab['chunk_open'] = False


def _end_stroke():
    _close_chunk()
    if _grab.get('mode') in ('grab', 'relax', 'move'):
        guide_display.end_preview()
    _grab['mode'] = None
    _grab['strands'] = []
    _grab['relax_guides'] = []
    _grab['entries'] = []


def _begin_resize(view, mx, my, action='grab'):
    """Đổi cỡ brush. Đang giữ Ctrl (hoặc Ctrl + Shift) thì đổi cỡ bút quét chọn,
    không thì đổi cỡ bút kéo/relax."""
    select = _is_select_action(action)
    _grab['mode'] = 'resize'
    _grab['resize_select'] = select
    _grab['resize_color'] = _action_color(action)
    _grab['center'] = (mx, my)
    _grab['start_x'] = mx
    _grab['start_radius'] = get_radius(select)
    _grab['view'] = view
    _show_resize(view, get_radius(select))


def _show_resize(view, radius, label=True):
    """Vẽ lại ngay vòng brush ở tâm cố định khi đổi cỡ, kèm số bán kính (pixel)."""
    cx, cy = _grab['center']
    guide_display.show_brush(_camera_name(view), cx, cy, radius, view, force=True,
                             label='{0:d}'.format(int(round(radius))) if label else None,
                             color=_grab.get('resize_color'))


def _begin_smooth_drag(view, mx, my):
    """Giữ Shift + chuột giữa: kéo lên, xuống để tăng, giảm mức smooth."""
    _grab.update({
        'mode': 'smooth',
        'view': view,
        'center': (mx, my),
        'last_y': my,
        'smooth': get_smooth(),
    })
    _show_smooth(view, _grab['smooth'])


def _drag_smooth(view, my):
    # Cộng dồn từng đoạn: kéo quá 0 hay 100 rồi kéo ngược lại thì số đổi ngay
    value = _grab['smooth'] + (my - _grab['last_y']) * SMOOTH_PER_PIXEL
    _grab['smooth'] = min(max(value, 0.0), 100.0)
    _grab['last_y'] = my
    _show_smooth(view, _grab['smooth'])


def _show_smooth(view, value):
    """Vẽ lại ngay vòng brush ở chỗ bấm chuột, kèm mức smooth đang chỉnh."""
    cx, cy = _grab['center']
    guide_display.show_brush(_camera_name(view), cx, cy, get_radius(), view, force=True,
                             label=_smooth_label(value), color=_action_color('relax'))


def _end_smooth_drag():
    """Thả chuột: lưu mức smooth, cập nhật các ô, vòng brush về kiểu của phím còn giữ."""
    guide_display.sync_controls('grabSmooth', set_smooth(_grab['smooth']))
    mods = cmds.getModifiers()
    action = _action(bool(mods & 1), bool(mods & 4))
    cx, cy = _grab['center']
    view = _grab['view']
    guide_display.show_brush(_camera_name(view), cx, cy, get_radius(_is_select_action(action)),
                             view, force=True, label=_action_label(action),
                             color=_action_color(action))


# ---------------------------------------------------------------------------
# Phạm vi tác động và quét chọn Guide (hoặc Curve thường khi tắt chế độ Guide)
# ---------------------------------------------------------------------------

def _brush_scope():
    """Các curve shape brush được phép kéo: đang chọn Guide (Curve) thì chỉ các curve
    đó, không chọn thì None (mọi đối tượng đang hiện của chế độ hiện tại)."""
    return selected_target_shapes() or None


def _targets_hilited():
    """Đang có đối tượng ở chế độ Control Vertex (nằm trong hilite list)."""
    hilited = cmds.ls(hilite=True, long=True) or []
    return bool(hilited and _filter_target_shapes(_shapes_under(hilited)))


def _select_guides(guides, use_hilite):
    """Chọn thêm Guide (Curve). Đang chỉnh CV thì đưa vào hilite list để curve mới
    cũng ở chế độ Control Vertex, không thì chọn transform."""
    if not guides:
        return
    if use_hilite:
        cmds.hilite(guides)
    else:
        cmds.select(guides, add=True)


def _deselect_guides(guides):
    """Bỏ chọn Guide (Curve): bỏ transform, shape, CV khỏi vùng chọn và hilite list.

    Group chứa curve đang được chọn thì đổi thành chọn từng curve trong group, trừ
    các curve bị bỏ chọn.
    """
    if not guides:
        return
    removing = set(guides)
    nodes = set(guides)
    nodes.update(cmds.listRelatives(list(guides), shapes=True, fullPath=True) or [])
    selection = cmds.ls(selection=True, long=True) or []
    # Transform có curve shape thuộc đối tượng ngay bên dưới (không phải group)
    bases = list(set(item.split('.')[0] for item in selection if '.' not in item))
    direct = set()
    if bases:
        children = cmds.listRelatives(bases, shapes=True, fullPath=True) or []
        direct = set(_transform_of(s) for s in _filter_target_shapes(children))
    keep = []
    changed = False
    for item in selection:
        base = item.split('.')[0]
        if base in nodes:
            changed = True
            continue
        if '.' not in item and base not in direct:
            inside = [_transform_of(s) for s in _filter_target_shapes(_shapes_under([base]))]
            if removing.intersection(inside):
                keep_set = set(keep)
                for node in inside:
                    if node not in removing and node not in keep_set:
                        keep.append(node)
                        keep_set.add(node)
                changed = True
                continue
        keep.append(item)
    if changed:
        if keep:
            cmds.select(keep, replace=True)
        else:
            cmds.select(clear=True)
    hilited = [n for n in cmds.ls(hilite=True, long=True) or [] if n in nodes]
    if hilited:
        cmds.hilite(hilited, unHilite=True)


def _begin_sweep(view, mx, my, add):
    """Ctrl + kéo: bỏ chọn curve brush quét qua. Ctrl + Shift + kéo: chọn thêm.
    Cả lần quét là 1 bước undo."""
    scope_shapes = selected_target_shapes()
    scope = set(_transform_of(s) for s in scope_shapes)
    _grab.update({
        'mode': 'select' if add else 'deselect',
        'proxy_fn': guide_tool._get_mesh_fn(_grab.get('get_proxy_mesh')),
        'use_hilite': _targets_hilited(),
        'sweep_scope': scope,
        # Chọn thêm thì xét mọi curve, bỏ chọn thì chỉ xét các curve đang chọn
        'entries': _entries(None if add else scope_shapes),
    })
    cmds.undoInfo(openChunk=True, chunkName='MT_GuideSelect')
    _grab['chunk_open'] = True
    _sweep_step(view, mx, my)


def _sweep_step(view, mx, my):
    """Một bước quét chọn tại (mx, my). Trả về các curve vừa đổi trạng thái chọn."""
    add = _grab['mode'] == 'select'
    radius = get_radius(select=True)
    guide_display.show_brush(_camera_name(view), mx, my, radius, view,
                             color=_action_color(_grab['mode']))
    scope = _grab['sweep_scope']
    if not add and not scope:
        return []
    if add:
        skip = lambda entry: entry['guide'] in scope
    else:
        skip = lambda entry: entry['guide'] not in scope
    strands, _ = _collect_strands(view, mx, my, radius, _grab.get('proxy_fn'),
                                  touch_root=True, entries=_grab['entries'], skip=skip)
    changed = []
    for strand in strands:
        if strand['guide'] not in changed:
            changed.append(strand['guide'])
    if add:
        _select_guides(changed, _grab['use_hilite'])
        scope.update(changed)
    else:
        _deselect_guides(changed)
        scope.difference_update(changed)
    return changed


def _drag_sweep(view, mx, my):
    if _sweep_step(view, mx, my):
        cmds.refresh(currentView=True, force=True)


# ---------------------------------------------------------------------------
# Chuột giữa: dời Guide (giữ Ctrl: chỉ điểm gốc) trượt trên bề mặt Proxy
# ---------------------------------------------------------------------------

def _surface_point(mesh_fn, src, direction, plane_point, plane_normal):
    """Điểm trên Proxy dưới con trỏ. Tia hụt Proxy thì lấy điểm trên Proxy gần nhất
    với chỗ tia cắt mặt phẳng (qua plane_point, vuông góc hướng nhìn), để kéo ra
    ngoài viền Proxy Guide vẫn trượt theo chứ không đứng khựng lại."""
    hit, _ = guide_tool._hit_proxy(mesh_fn, src, direction)
    if hit is not None:
        return hit
    point = _ray_plane(src, direction, plane_point, plane_normal)
    if point is None:
        return None
    try:
        return om2.MPoint(mesh_fn.getClosestPoint(point, om2.MSpace.kWorld)[0])
    except RuntimeError:
        return None


def _roots_in_brush(strands, view, mx, my, radius, mesh_fn):
    """Các Guide có điểm gốc nằm trong vòng brush và không bị Proxy che."""
    visible = _visibility_test(mesh_fn, om2.MFnCamera(view.getCamera()))
    result = []
    for strand in strands:
        x, y, on_screen = strand['entry']['screen'][0]
        if on_screen and (x - mx) ** 2 + (y - my) ** 2 < radius * radius \
                and visible(strand['orig'][0]):
            result.append(strand)
    return result


def _begin_move(view, src, direction, mx, my, root_only=False):
    """Bấm chuột giữa: lấy các Guide chạm vòng brush (trong phạm vi đang chọn), chụp
    dáng của từng Guide so với gốc. Cả lần kéo là 1 bước undo.

    root_only (giữ Ctrl): chỉ dời điểm gốc, các CV khác đứng yên. Brush thường chạm cả
    những Guide chỉ đi ngang qua, nên ưu tiên các Guide có gốc nằm trong vòng.
    """
    mesh_fn = guide_tool._get_mesh_fn(_grab.get('get_proxy_mesh'))
    if mesh_fn is None:
        return
    # Giữ Ctrl thì vòng đang hiện là vòng của bút quét chọn: dùng đúng cỡ đó
    radius = get_radius(select=root_only)
    guide_display.show_brush(_camera_name(view), mx, my, radius, view,
                             color=guide_display.MOVE_BRUSH_COLOR)
    strands, _ = _collect_strands(view, mx, my, radius, mesh_fn,
                                  only=_brush_scope(), touch_root=True)
    if root_only:
        strands = _roots_in_brush(strands, view, mx, my, radius, mesh_fn) or strands
    if not strands:
        return
    cam_fn = om2.MFnCamera(view.getCamera())
    plane_normal = cam_fn.viewDirection(om2.MSpace.kWorld).normal()
    anchor = _surface_point(mesh_fn, src, direction, strands[0]['orig'][0], plane_normal)
    if anchor is None:
        return
    for strand in strands:
        root = strand['orig'][0]
        try:
            normal = om2.MVector(mesh_fn.getClosestNormal(root, om2.MSpace.kWorld)[0]).normal()
        except RuntimeError:
            normal = -plane_normal
        strand['root'] = root
        strand['normal'] = normal
        # Các CV sẽ dời, tính từ gốc
        moving = strand['orig'][:1] if root_only else strand['orig']
        strand['offsets'] = [p - root for p in moving]
    collide_fn, offset = _collide_setup(mesh_fn)
    _grab.update({
        'mode': 'move',
        'root_only': root_only,
        'strands': strands,
        'proxy_fn': mesh_fn,
        'mesh_fn': collide_fn,
        'offset': offset,
        'last': anchor,
        'plane_normal': plane_normal,
    })
    guide_display.set_preview([s['guide'] for s in strands])
    cmds.undoInfo(openChunk=True, chunkName='MT_MoveRoot' if root_only else 'MT_MoveGuide')
    _grab['chunk_open'] = True


def _move_strand(strand, step, mesh_fn, collide_fn, offset):
    """Dời gốc Guide thêm một đoạn step rồi đưa gốc về điểm gần nhất trên Proxy; dáng
    Guide xoay từ pháp tuyến lúc bấm sang pháp tuyến ở chỗ mới. Trả về vị trí mới của
    các CV có trong strand['offsets'] (chỉ dời gốc thì chỉ có cv[0])."""
    target = strand['root'] + step
    try:
        closest, normal, _ = mesh_fn.getClosestPointAndNormal(target, om2.MSpace.kWorld)
    except RuntimeError:
        return None
    root = om2.MPoint(closest)
    normal = om2.MVector(normal).normal()
    quat = om2.MQuaternion(strand['normal'], normal)
    points = [root]
    for offset_vec in strand['offsets'][1:]:
        point = root + offset_vec.rotateBy(quat)
        if collide_fn is not None:
            point = _push_out(collide_fn, point, offset)
        points.append(point)
    strand['root'] = root
    return points


def _drag_move(view, src, direction, mx, my):
    guide_display.show_brush(_camera_name(view), mx, my, get_radius(select=_grab['root_only']),
                             view, color=guide_display.MOVE_BRUSH_COLOR)
    mesh_fn = _grab['proxy_fn']
    current = _surface_point(mesh_fn, src, direction, _grab['last'], _grab['plane_normal'])
    if current is None:
        return
    # Dời từng chút theo con trỏ trên bề mặt: trên mặt cong (đầu) gốc vẫn bám sát Proxy
    step = current - _grab['last']
    if step.length() < 1e-9:
        return
    _grab['last'] = current
    for strand in _grab['strands']:
        shape = strand['shape']
        if not cmds.objExists(shape):
            continue
        points = _move_strand(strand, step, mesh_fn, _grab['mesh_fn'], _grab['offset'])
        if points is None:
            continue
        for i, point in enumerate(points):
            cmds.xform('{0}.cv[{1}]'.format(shape, i), worldSpace=True,
                       translation=(point.x, point.y, point.z))
        root = points[0]
        cmds.xform(strand['guide'], pivots=(root.x, root.y, root.z), worldSpace=True)
    cmds.refresh(currentView=True, force=True)


def _collide_setup(mesh_fn):
    """(mesh dùng để đẩy CV ra khỏi Proxy, khoảng đẩy); tắt "Không đâm vào Proxy"
    hoặc chưa có Proxy thì mesh là None."""
    if mesh_fn is None or not guide_display.get_setting('grabCollide'):
        return None, 0.0
    box = cmds.exactWorldBoundingBox(mesh_fn.fullPathName())
    diagonal = om2.MPoint(box[0], box[1], box[2]).distanceTo(om2.MPoint(box[3], box[4], box[5]))
    return mesh_fn, diagonal * COLLIDE_OFFSET_RATIO


def _begin_relax(view, mx, my):
    """Giữ Shift + chuột trái: relax (và smooth nếu mức smooth lớn hơn 0) CV trong vòng
    brush, cả lần kéo là 1 bước undo."""
    mesh_fn = guide_tool._get_mesh_fn(_grab.get('get_proxy_mesh'))
    collide_fn, offset = _collide_setup(mesh_fn)
    _grab.update({
        'mode': 'relax',
        'proxy_fn': mesh_fn,
        'mesh_fn': collide_fn,
        'offset': offset,
        'keep_length': bool(guide_display.get_setting('grabKeepLength')),
        'smooth': get_smooth(),
        'relax_guides': [],
        'entries': _entries(_brush_scope()),
    })
    cmds.undoInfo(openChunk=True, chunkName='MT_RelaxGuide')
    _grab['chunk_open'] = True
    _relax_step(view, mx, my)


def _relax_step(view, mx, my):
    """Một bước relax tại vị trí brush (mx, my). Trả về số Guide bị relax."""
    radius = get_radius()
    guide_display.show_brush(_camera_name(view), mx, my, radius, view,
                             label=_smooth_label(_grab['smooth']),
                             color=guide_display.RELAX_BRUSH_COLOR)
    strands, _ = _collect_strands(view, mx, my, radius, _grab.get('proxy_fn'),
                                  entries=_grab['entries'])
    touched = _grab.setdefault('relax_guides', [])
    added = False
    for strand in strands:
        points = _relax_strand(strand, RELAX_STRENGTH, _grab['keep_length'],
                               _grab['mesh_fn'], _grab['offset'], _grab['smooth'])
        _apply_strand(strand, points)
        _invalidate(strand['entry'])
        if strand['guide'] not in touched:
            touched.append(strand['guide'])
            added = True
    if added:
        # Hiện chấm ở mọi CV của các Guide đã relax trong lần kéo này
        guide_display.set_preview(touched)
    return len(strands)


def _drag_relax(view, mx, my):
    _relax_step(view, mx, my)
    cmds.refresh(currentView=True, force=True)


def _begin_grab(view, src, direction, mx, my):
    mesh_fn = guide_tool._get_mesh_fn(_grab.get('get_proxy_mesh'))
    radius = get_radius()
    guide_display.show_brush(_camera_name(view), mx, my, radius, view)
    strands, curve_point = _collect_strands(view, mx, my, radius, mesh_fn, only=_brush_scope())
    if not strands:
        return
    cam_fn = om2.MFnCamera(view.getCamera())
    plane_normal = cam_fn.viewDirection(om2.MSpace.kWorld).normal()
    plane_point = _grab_depth(strands, curve_point)
    start = _ray_plane(src, direction, plane_point, plane_normal)
    if start is None:
        return

    collide_fn, offset = _collide_setup(mesh_fn)

    _grab.update({
        'mode': 'grab',
        'strands': strands,
        'mesh_fn': collide_fn,
        'offset': offset,
        'keep_length': bool(guide_display.get_setting('grabKeepLength')),
        'plane_point': plane_point,
        'plane_normal': plane_normal,
        'start': start,
    })
    # Hiện chấm ở mọi CV của các Guide đang bị kéo
    guide_display.set_preview([s['guide'] for s in strands])
    cmds.undoInfo(openChunk=True, chunkName='MT_GrabGuide')
    _grab['chunk_open'] = True


def _action(shift, ctrl):
    """Việc của chuột trái theo phím đang giữ."""
    if ctrl and shift:
        return 'select'
    if ctrl:
        return 'deselect'
    if shift:
        return 'relax'
    return 'grab'


def _action_color(action):
    return {
        'relax': guide_display.RELAX_BRUSH_COLOR,
        'select': guide_display.SELECT_BRUSH_COLOR,
        'deselect': guide_display.DESELECT_BRUSH_COLOR,
    }.get(action, guide_display.BRUSH_COLOR)


def _action_label(action):
    """Chữ cạnh vòng brush: giữ Shift thì hiện mức smooth, còn lại không có chữ."""
    return _smooth_label(get_smooth()) if action == 'relax' else None


def _press(button, view, src, direction, mx, my, action='grab'):
    """Giữ B + chuột trái (như bút Sculpt của Maya): đổi cỡ brush. Chuột giữa: dời
    Guide trên bề mặt Proxy; Ctrl + chuột giữa: chỉ dời điểm gốc; Shift + chuột giữa: đổi
    mức smooth. Chuột trái: kéo Guide; Shift: relax, smooth CV; Ctrl: bỏ chọn; Ctrl +
    Shift: chọn thêm."""
    if button == 2 and action == 'relax':
        _begin_smooth_drag(view, mx, my)
    elif button == 2:
        # 'deselect' là đang giữ riêng Ctrl
        _begin_move(view, src, direction, mx, my, root_only=action == 'deselect')
    elif button == 1 and _grab.get('resize_key'):
        _begin_resize(view, mx, my, action)
    elif button != 1:
        return
    elif action == 'relax':
        _begin_relax(view, mx, my)
    elif action in ('select', 'deselect'):
        _begin_sweep(view, mx, my, action == 'select')
    else:
        _begin_grab(view, src, direction, mx, my)


def _on_press():
    try:
        _end_stroke()
        button = cmds.draggerContext(CONTEXT_NAME, query=True, button=True)
        # getModifiers: Shift = 1, Ctrl = 4 (đọc thẳng bàn phím, nhận cả Ctrl + Shift)
        mods = cmds.getModifiers()
        action = _action(bool(mods & 1), bool(mods & 4))
        view, src, direction, mx, my = _cursor(True)
        _press(button, view, src, direction, mx, my, action)
    except Exception as error:
        cmds.warning("Lỗi Grab: {0}".format(error))
        _end_stroke()


def _drag_resize(view, mx):
    radius = min(max(_grab['start_radius'] + (mx - _grab['start_x']), MIN_RADIUS), MAX_RADIUS)
    _grab['radius'] = radius
    _show_resize(view, radius)


def _drag_grab(view, src, direction, mx, my):
    guide_display.show_brush(_camera_name(view), mx, my, get_radius(), view)
    current = _ray_plane(src, direction, _grab['plane_point'], _grab['plane_normal'])
    if current is None:
        return
    delta = current - _grab['start']
    for strand in _grab['strands']:
        if not cmds.objExists(strand['shape']):
            continue
        points = _solve_strand(strand, delta, _grab['keep_length'],
                               _grab['mesh_fn'], _grab['offset'])
        _apply_strand(strand, points)
    cmds.refresh(currentView=True, force=True)


def _on_drag():
    mode = _grab.get('mode')
    if not mode:
        return
    try:
        view, src, direction, mx, my = _cursor(False)
        if mode == 'resize':
            _drag_resize(view, mx)
        elif mode == 'smooth':
            _drag_smooth(view, my)
        elif mode == 'relax':
            _drag_relax(view, mx, my)
        elif mode in ('select', 'deselect'):
            _drag_sweep(view, mx, my)
        elif mode == 'move':
            _drag_move(view, src, direction, mx, my)
        else:
            _drag_grab(view, src, direction, mx, my)
    except Exception as error:
        cmds.warning("Lỗi khi kéo Grab: {0}".format(error))


def _on_release():
    if _grab.get('mode') == 'resize':
        select = _grab.get('resize_select', False)
        if _grab.get('radius'):
            value = set_radius(_grab['radius'], select)
            # Cập nhật slider ở cửa sổ tool và ở bảng Tool Settings
            guide_display.sync_controls(RADIUS_SETTINGS[bool(select)], value)
            _grab['radius'] = None
        # Thả chuột thì bỏ số bán kính, vòng brush vẫn ở chỗ cũ
        try:
            _show_resize(_grab['view'], get_radius(select), label=False)
        except (KeyError, RuntimeError):
            pass
    elif _grab.get('mode') == 'smooth':
        try:
            _end_smooth_drag()
        except (KeyError, RuntimeError):
            pass
    _end_stroke()


def _on_init():
    guide_display.set_brush_tool(True)
    _install_hover()


def _on_finalize():
    _end_stroke()
    _remove_hover()
    guide_display.set_brush_tool(False)


# ---------------------------------------------------------------------------
# Vòng brush đi theo con trỏ khi chưa bấm chuột
# ---------------------------------------------------------------------------

if QtCore is not None:
    class _HoverFilter(QtCore.QObject):
        """Bắt sự kiện di chuột trên một viewport để vẽ vòng brush theo con trỏ."""

        def __init__(self, panel, widget):
            QtCore.QObject.__init__(self)
            self.panel = panel
            self.widget = widget

        def eventFilter(self, obj, event):
            try:
                kind = event.type()
                if kind == QtCore.QEvent.MouseMove:
                    # Đang bấm chuột thì draggerContext tự vẽ vòng brush
                    if event.buttons() == QtCore.Qt.NoButton:
                        self._show(event)
                elif kind == QtCore.QEvent.Leave:
                    guide_display.hide_brush()
            except Exception:
                pass
            return False

        def _show(self, event):
            view = omui2.M3dView.getM3dViewFromModelPanel(self.panel)
            pos = event.position() if hasattr(event, 'position') else event.pos()
            # Qt tính theo pixel logic, viewport của Maya tính theo pixel thật của màn
            # hình (khác nhau khi Windows phóng to giao diện), gốc ở góc dưới trái
            try:
                ratio = float(self.widget.devicePixelRatioF())
            except AttributeError:
                ratio = 1.0
            x = pos.x() * ratio
            y = view.portHeight() - pos.y() * ratio
            action = _hover_action(event.modifiers())
            guide_display.show_brush(_camera_name(view), x, y,
                                     get_radius(_is_select_action(action)), view,
                                     label=_action_label(action),
                                     color=_action_color(action))

    class _ResizeKeyFilter(QtCore.QObject):
        """Bắt phím B của cả ứng dụng: giữ B thì kéo chuột trái để đổi cỡ brush.

        Phím B bị chặn lại (không chạy hotkey B của Maya) trong lúc dùng Grab Guide,
        trừ khi đang gõ chữ vào ô nhập hoặc có giữ Alt. Giữ thêm Ctrl (hoặc Ctrl + Shift)
        thì đổi cỡ bút quét chọn; nhận B dù nhấn trước hay sau Ctrl vì việc nào được
        đổi cỡ chỉ xét lúc bấm chuột.
        """

        KEY_EVENTS = (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                      QtCore.QEvent.KeyRelease)

        def eventFilter(self, obj, event):
            try:
                kind = event.type()
                if kind == QtCore.QEvent.ApplicationDeactivate:
                    # Chuyển sang cửa sổ khác lúc đang giữ B thì sẽ không nhận được lúc nhả
                    _grab['resize_key'] = False
                    return False
                if kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease) \
                        and event.key() in (QtCore.Qt.Key_Shift, QtCore.Qt.Key_Control):
                    # Nhấn/nhả Shift, Ctrl khi chưa kéo: đổi màu vòng brush ngay, không chờ
                    # di chuột. Trạng thái của chính phím vừa nhấn lấy theo loại sự kiện vì
                    # Qt đảo cờ của phím đó trong event.modifiers().
                    if not _grab.get('mode') and not event.isAutoRepeat():
                        shift, ctrl = _modifier_flags(event.modifiers())
                        pressed = kind == QtCore.QEvent.KeyPress
                        if event.key() == QtCore.Qt.Key_Shift:
                            shift = pressed
                        else:
                            ctrl = pressed
                        action = _action(shift, ctrl)
                        guide_display.set_brush_color(_action_color(action),
                                                      radius=get_radius(_is_select_action(action)),
                                                      label=_action_label(action))
                    return False
                if kind not in self.KEY_EVENTS or event.key() != QtCore.Qt.Key_B:
                    return False
                if kind == QtCore.QEvent.KeyRelease:
                    if not event.isAutoRepeat():
                        _grab['resize_key'] = False
                    return False
                if _has_alt(event.modifiers()) or _typing():
                    return False
                if kind == QtCore.QEvent.ShortcutOverride:
                    # Nhận trước để Maya không coi B là phím tắt
                    event.accept()
                    return True
                _grab['resize_key'] = True
                return True
            except Exception:
                return False


def _modifier_flags(modifiers):
    """(đang giữ Shift, đang giữ Ctrl) từ cờ phím của Qt."""
    try:
        return (bool(modifiers & QtCore.Qt.ShiftModifier),
                bool(modifiers & QtCore.Qt.ControlModifier))
    except TypeError:
        return False, False


def _has_alt(modifiers):
    try:
        return bool(modifiers & (QtCore.Qt.AltModifier | QtCore.Qt.MetaModifier))
    except TypeError:
        return False


def _hover_action(modifiers):
    """Việc của chuột trái theo phím đang giữ khi rê chuột (quyết định màu và cỡ vòng)."""
    shift, ctrl = _modifier_flags(modifiers)
    return _action(shift, ctrl)


def _hover_color(modifiers):
    """Màu vòng brush theo phím đang giữ: vàng kéo, xanh lơ relax, đỏ bỏ chọn, xanh lá chọn thêm."""
    return _action_color(_hover_action(modifiers))


def _typing():
    """Đang gõ chữ vào một ô nhập (Script Editor, ô đổi tên...)."""
    focus = QtWidgets.QApplication.focusWidget()
    return isinstance(focus, (QtWidgets.QLineEdit, QtWidgets.QTextEdit,
                              QtWidgets.QPlainTextEdit, QtWidgets.QAbstractSpinBox))


def _install_hover():
    _remove_hover()
    if QtCore is None:
        return
    app = QtWidgets.QApplication.instance()
    if app is not None:
        key_filter = _ResizeKeyFilter()
        app.installEventFilter(key_filter)
        _grab['key_filter'] = (app, key_filter)
    for panel in cmds.getPanel(type='modelPanel') or []:
        try:
            view = omui2.M3dView.getM3dViewFromModelPanel(panel)
            widget = wrapInstance(int(view.widget()), QtWidgets.QWidget)
        except Exception:
            continue
        hover = _HoverFilter(panel, widget)
        tracking = widget.hasMouseTracking()
        widget.setMouseTracking(True)
        widget.installEventFilter(hover)
        _grab['filters'].append((widget, hover, tracking))


def _remove_hover():
    _grab['resize_key'] = False
    key_filter = _grab.get('key_filter')
    if key_filter:
        try:
            key_filter[0].removeEventFilter(key_filter[1])
        except Exception:
            pass
        _grab['key_filter'] = None
    for widget, hover, tracking in _grab['filters']:
        try:
            widget.removeEventFilter(hover)
            widget.setMouseTracking(tracking)
        except Exception:
            # Viewport đã bị đóng
            pass
    _grab['filters'] = []


# ---------------------------------------------------------------------------
# Vào và thoát công cụ
# ---------------------------------------------------------------------------

def start_tool(get_proxy_mesh):
    """Tạo draggerContext và chuyển Maya sang công cụ Grab Guide."""
    _grab['get_proxy_mesh'] = get_proxy_mesh
    if not get_proxy_mesh():
        return
    guide_display.ensure_started()

    # Tạo lại context mỗi lần để callback trỏ vào code mới nhất sau khi reload
    if cmds.draggerContext(CONTEXT_NAME, exists=True):
        if cmds.currentCtx() == CONTEXT_NAME:
            cmds.setToolTo('selectSuperContext')
        cmds.deleteUI(CONTEXT_NAME)

    cmds.draggerContext(
        CONTEXT_NAME,
        pressCommand=_on_press,
        dragCommand=_on_drag,
        releaseCommand=_on_release,
        initialize=_on_init,
        finalize=_on_finalize,
        space='world',
        projection='viewPlane',
        cursor='crossHair',
        image1=guide_display.icon_path(ICON_NAME),
        name=CONTEXT_NAME,
    )
    cmds.setToolTo(CONTEXT_NAME)
    show_target_message()


def show_target_message():
    """Báo đối tượng đang uốn (Guide hay Curve) và các phím của tool."""
    label = target_label()
    if not guide_display.guide_mode_enabled():
        try:
            cmds.inViewMessage(
                assistMessage=("Grab: không chọn gì thì uốn Guide, đang chọn thì uốn đúng các curve đang chọn "
                               "(Guide hay Curve) - Shift + kéo: relax, smooth - Shift + chuột giữa kéo lên xuống: mức smooth - Ctrl + kéo: bỏ chọn - "
                               "Ctrl + Shift + kéo: chọn thêm - chuột giữa: dời trên Proxy - "
                               "Ctrl + chuột giữa: chỉ dời gốc - "
                               "giữ B + kéo ngang: cỡ brush (Ctrl + B: cỡ bút chọn) - Q để thoát"),
                position='topCenter',
                fade=True,
            )
        except Exception:
            pass
        return
    try:
        cmds.inViewMessage(
            assistMessage=("Grab: đang uốn {0} (Guide Mode {1}) - kéo chuột trái: uốn {0} (đang chọn thì chỉ uốn {0} đó) - "
                           "Shift + kéo: relax, smooth - Shift + chuột giữa kéo lên xuống: mức smooth - "
                           "Ctrl + kéo: bỏ chọn - Ctrl + Shift + kéo: chọn thêm - "
                           "chuột giữa: dời {0} trên Proxy - Ctrl + chuột giữa: chỉ dời gốc - "
                           "giữ B + kéo ngang: cỡ brush (Ctrl + B: cỡ bút chọn) - "
                           "Q để thoát").format(label, 'OFF' if curve_mode() else 'ON'),
            position='topCenter',
            fade=True,
        )
    except Exception:
        pass


def is_tool_active():
    try:
        return cmds.currentCtx() == CONTEXT_NAME
    except RuntimeError:
        return False


def exit_tool():
    """Thoát Grab Guide, trở về tool Select. Trả về True nếu đã thoát."""
    if not is_tool_active():
        return False
    cmds.setToolTo('selectSuperContext')
    return True
