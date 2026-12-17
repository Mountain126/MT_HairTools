# -*- coding: utf-8 -*-
"""Công cụ Grab Guide: uốn dáng Guide bằng brush, giống bút Grab của Sculpt.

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
- Giữ phím B rồi kéo chuột trái sang ngang (như bút Sculpt của Maya), hoặc kéo
  chuột giữa sang ngang: đổi cỡ brush.
- Mỗi lần kéo là một bước undo. Q (hoặc chọn tool khác): thoát.
"""
from __future__ import unicode_literals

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
MIN_RADIUS = 5.0
MAX_RADIUS = 1000.0
# Khoảng đẩy CV ra khỏi mặt Proxy, tính theo đường chéo bounding box của Proxy
COLLIDE_OFFSET_RATIO = 0.002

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

def get_radius():
    return min(max(float(guide_display.get_setting('grabRadius')), MIN_RADIUS), MAX_RADIUS)


def set_radius(value):
    value = min(max(float(value), MIN_RADIUS), MAX_RADIUS)
    guide_display.set_setting('grabRadius', value)
    return value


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


def _near_brush(screen_points, mx, my, radius):
    """Khung bao trên màn hình của các CV có chạm vòng brush không.

    Curve luôn nằm trong bao lồi của các CV, nên khung bao không chạm vòng brush
    thì cả curve cũng không chạm, bỏ qua sớm cho nhanh.
    """
    xs = [p[0] for p in screen_points]
    ys = [p[1] for p in screen_points]
    dx = max(min(xs) - mx, 0.0, mx - max(xs))
    dy = max(min(ys) - my, 0.0, my - max(ys))
    return dx * dx + dy * dy < radius * radius


def _collect_strands(view, mx, my, radius, mesh_fn):
    """Các Guide có CV hoặc đoạn curve nằm trong vòng brush và nhìn thấy được từ camera.

    Trả về (danh sách Guide kèm vị trí gốc và mức ảnh hưởng từng CV, điểm trên curve
    gần tâm brush nhất dùng làm độ sâu của mặt phẳng kéo).
    """
    cam_fn = om2.MFnCamera(view.getCamera())
    visible = _visibility_test(mesh_fn, cam_fn)
    strands = []
    best = (0.0, None)
    for guide in guide_display.all_guides():
        shape = guide_tool._curve_shape(guide)
        if not shape:
            continue
        try:
            sel = om2.MSelectionList()
            sel.add(shape)
            path = sel.getDagPath(0)
        except RuntimeError:
            continue
        if not path.isVisible():
            continue
        fn = om2.MFnNurbsCurve(path)
        points = [om2.MPoint(p) for p in fn.cvPositions(om2.MSpace.kWorld)]
        if len(points) < 2:
            continue
        screen = [guide_tool._to_screen(view, p) for p in points]
        if not _near_brush(screen, mx, my, radius):
            continue

        weights = [0.0] * len(points)
        # CV nằm ngay trong vòng brush (thấy rõ khi đang hiện chấm CV)
        for i in range(1, len(points)):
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
        weights[0] = 0.0
        if max(weights) <= 0.0:
            continue
        lengths = [0.0] + [points[i].distanceTo(points[i - 1]) for i in range(1, len(points))]
        strands.append({'guide': guide, 'shape': shape, 'orig': points,
                        'current': list(points), 'weights': weights, 'lengths': lengths})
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
    if _grab.get('mode') == 'grab':
        guide_display.end_preview()
    _grab['mode'] = None
    _grab['strands'] = []


def _begin_resize(view, mx, my):
    _grab['mode'] = 'resize'
    _grab['center'] = (mx, my)
    _grab['start_x'] = mx
    _grab['start_radius'] = get_radius()
    _grab['view'] = view
    _show_resize(view, get_radius())


def _show_resize(view, radius, label=True):
    """Vẽ lại ngay vòng brush ở tâm cố định khi đổi cỡ, kèm số bán kính (pixel)."""
    cx, cy = _grab['center']
    guide_display.show_brush(_camera_name(view), cx, cy, radius, view, force=True,
                             label='{0:d}'.format(int(round(radius))) if label else None)


def _begin_grab(view, src, direction, mx, my):
    mesh_fn = guide_tool._get_mesh_fn(_grab.get('get_proxy_mesh'))
    radius = get_radius()
    guide_display.show_brush(_camera_name(view), mx, my, radius, view)
    strands, curve_point = _collect_strands(view, mx, my, radius, mesh_fn)
    if not strands:
        return
    cam_fn = om2.MFnCamera(view.getCamera())
    plane_normal = cam_fn.viewDirection(om2.MSpace.kWorld).normal()
    plane_point = _grab_depth(strands, curve_point)
    start = _ray_plane(src, direction, plane_point, plane_normal)
    if start is None:
        return

    offset = 0.0
    if mesh_fn is not None and guide_display.get_setting('grabCollide'):
        box = cmds.exactWorldBoundingBox(mesh_fn.fullPathName())
        diagonal = om2.MPoint(box[0], box[1], box[2]).distanceTo(om2.MPoint(box[3], box[4], box[5]))
        offset = diagonal * COLLIDE_OFFSET_RATIO
    else:
        mesh_fn = None

    _grab.update({
        'mode': 'grab',
        'strands': strands,
        'mesh_fn': mesh_fn,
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


def _press(button, view, src, direction, mx, my):
    """Giữ B + chuột trái (như bút Sculpt của Maya) hoặc chuột giữa: đổi cỡ brush.
    Chuột trái: kéo Guide."""
    if button == 2 or (button == 1 and _grab.get('resize_key')):
        _begin_resize(view, mx, my)
    elif button == 1:
        _begin_grab(view, src, direction, mx, my)


def _on_press():
    try:
        _end_stroke()
        button = cmds.draggerContext(CONTEXT_NAME, query=True, button=True)
        view, src, direction, mx, my = _cursor(True)
        _press(button, view, src, direction, mx, my)
    except Exception as error:
        cmds.warning("Lỗi Grab Guide: {0}".format(error))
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
        else:
            _drag_grab(view, src, direction, mx, my)
    except Exception as error:
        cmds.warning("Lỗi khi kéo Grab Guide: {0}".format(error))


def _on_release():
    if _grab.get('mode') == 'resize':
        if _grab.get('radius'):
            value = set_radius(_grab['radius'])
            if cmds.floatSliderGrp('mt_grab_radius', exists=True):
                cmds.floatSliderGrp('mt_grab_radius', edit=True, value=value)
            _grab['radius'] = None
        # Thả chuột thì bỏ số bán kính, vòng brush vẫn ở chỗ cũ
        try:
            _show_resize(_grab['view'], get_radius(), label=False)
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
            guide_display.show_brush(_camera_name(view), x, y, get_radius(), view)

    class _ResizeKeyFilter(QtCore.QObject):
        """Bắt phím B của cả ứng dụng: giữ B thì kéo chuột trái để đổi cỡ brush.

        Phím B bị chặn lại (không chạy hotkey B của Maya) trong lúc dùng Grab Guide,
        trừ khi đang gõ chữ vào ô nhập hoặc có giữ Ctrl, Shift, Alt.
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
                if kind not in self.KEY_EVENTS or event.key() != QtCore.Qt.Key_B:
                    return False
                if kind == QtCore.QEvent.KeyRelease:
                    if not event.isAutoRepeat():
                        _grab['resize_key'] = False
                    return False
                if event.modifiers() != QtCore.Qt.NoModifier or _typing():
                    return False
                if kind == QtCore.QEvent.ShortcutOverride:
                    # Nhận trước để Maya không coi B là phím tắt
                    event.accept()
                    return True
                _grab['resize_key'] = True
                return True
            except Exception:
                return False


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
        name=CONTEXT_NAME,
    )
    cmds.setToolTo(CONTEXT_NAME)
    try:
        cmds.inViewMessage(
            assistMessage="Kéo chuột trái để uốn Guide, gốc giữ nguyên - giữ B + kéo chuột trái sang ngang để đổi cỡ brush - Q để thoát",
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
