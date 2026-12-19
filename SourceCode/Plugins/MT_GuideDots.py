# -*- coding: utf-8 -*-
"""Plugin vẽ chấm CV to cho Guide khi đang chỉnh CV (MT_HairTools).

Node locator "mtGuideDots" không có hình riêng. Mỗi lần viewport vẽ lại, nó tìm
các Guide (transform có attr isHairFlowGuide bật) đang hiện CV: chỉ khi đang chọn
kiểu Control Vertex (attr cvMode do guide_display.py đặt), Guide nằm trong hilite
list hoặc đang có CV được chọn. Ngoài ra các Guide ghi trong attr previewGuides
(Guide đang được rebuild bằng slider Guide CVs) luôn hiện chấm ở mọi CV, kể cả ở
chế độ Object, để thấy ngay số CV thay đổi khi kéo. Mọi CV của các Guide đó
được vẽ thành chấm màu dotColor, CV đang chọn vẽ màu dotSelColor. Khi bật Soft
Selection, các CV nằm trong vùng ảnh hưởng có màu chuyển dần từ dotColor sang
dotSelColor theo mức ảnh hưởng (trọng số của rich selection). Chấm có cỡ
tính bằng pixel nên luôn to như nhau dù zoom xa hay gần, kéo CV tới đâu chấm
theo tới đó.

Curve thường (không phải Guide) cũng được vẽ chấm y như vậy nhưng dùng cỡ và màu riêng
(curveDotSize, curveDotColor, curveDotSelColor), bật tắt riêng bằng curveDrawDots.

Node còn vẽ vòng brush của công cụ Grab Guide. Vị trí vòng đổi liên tục theo con
trỏ nên không ghi vào attr (sẽ vào undo và làm scene bị đánh dấu chưa lưu) mà đọc
từ một module dùng chung đăng ký trong sys.modules (xem brush_state).

Plugin được guide_display.py nạp theo đường dẫn tính từ __file__, không cần cài.
"""
import sys
import types

import maya.api.OpenMaya as om
import maya.api.OpenMayaRender as omr
import maya.api.OpenMayaUI as omui


def maya_useNewAPI():
    """Báo cho Maya biết plugin dùng Python API 2.0."""
    pass


NODE_NAME = 'mtGuideDots'
# Dải 0x00000 - 0x7FFFF dành cho plugin dùng nội bộ, không cần đăng ký với Autodesk
NODE_ID = om.MTypeId(0x0007F1A1)
DRAW_CLASSIFICATION = 'drawdb/geometry/mtGuideDots'
DRAW_REGISTRANT_ID = 'MTGuideDotsOverride'
# Số mức màu chuyển dần của Soft Selection: CV cùng mức vẽ chung một lần cho nhanh
SOFT_LEVELS = 16
GUIDE_ATTR = 'isHairFlowGuide'
# Tên module dùng chung giữ trạng thái vòng brush (guide_display.py dùng cùng tên)
BRUSH_STATE_KEY = 'MT_GuideDots_state'


def brush_state():
    """Module dùng chung, thuộc tính brush là None (ẩn) hoặc dict:
    camera (đường dẫn camera shape của viewport cần vẽ), x, y (pixel, gốc ở góc
    dưới trái viewport), radius (pixel), color (bộ 3 số RGB).
    """
    module = sys.modules.get(BRUSH_STATE_KEY)
    if module is None:
        module = types.ModuleType(str(BRUSH_STATE_KEY))
        module.brush = None
        sys.modules[BRUSH_STATE_KEY] = module
    return module


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------

class GuideDotsNode(omui.MPxLocatorNode):
    aDotSize = None
    aDotColor = None
    aDotSelColor = None
    aCvMode = None
    aPreview = None
    aDrawDots = None
    aCurveDrawDots = None
    aCurveDotSize = None
    aCurveDotColor = None
    aCurveDotSelColor = None

    def __init__(self):
        omui.MPxLocatorNode.__init__(self)

    @staticmethod
    def creator():
        return GuideDotsNode()

    @staticmethod
    def initialize():
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aDotSize = numeric.create('dotSize', 'dsz', om.MFnNumericData.kFloat, 10.0)
        numeric.setMin(1.0)
        numeric.keyable = False

        # Màu CV chưa chọn
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aDotColor = numeric.createColor('dotColor', 'dcl')
        numeric.default = (1.0, 0.45, 0.0)
        numeric.keyable = False

        # Màu CV đang chọn
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aDotSelColor = numeric.createColor('dotSelColor', 'dsc')
        numeric.default = (0.0, 1.0, 0.2)
        numeric.keyable = False

        # Đang chọn kiểu Control Vertex thì mới vẽ chấm
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aCvMode = numeric.create('cvMode', 'cvm', om.MFnNumericData.kBoolean, True)
        numeric.keyable = False

        # Đường dẫn đầy đủ của các Guide đang rebuild, cách nhau bằng dấu cách
        typed = om.MFnTypedAttribute()
        GuideDotsNode.aPreview = typed.create('previewGuides', 'pvg', om.MFnData.kString)
        typed.keyable = False

        # Tắt chấm CV nhưng node vẫn còn để vẽ vòng brush của Grab Guide
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aDrawDots = numeric.create('drawDots', 'ddt', om.MFnNumericData.kBoolean, True)
        numeric.keyable = False

        # Chấm CV của Curve thường: bật tắt, cỡ và màu riêng
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aCurveDrawDots = numeric.create('curveDrawDots', 'cdd',
                                                      om.MFnNumericData.kBoolean, False)
        numeric.keyable = False
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aCurveDotSize = numeric.create('curveDotSize', 'cds',
                                                     om.MFnNumericData.kFloat, 8.0)
        numeric.setMin(1.0)
        numeric.keyable = False
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aCurveDotColor = numeric.createColor('curveDotColor', 'cdc')
        numeric.default = (1.0, 0.85, 0.1)
        numeric.keyable = False
        numeric = om.MFnNumericAttribute()
        GuideDotsNode.aCurveDotSelColor = numeric.createColor('curveDotSelColor', 'csc')
        numeric.default = (0.0, 1.0, 0.2)
        numeric.keyable = False

        for attr in (GuideDotsNode.aDotSize, GuideDotsNode.aDotColor,
                     GuideDotsNode.aDotSelColor, GuideDotsNode.aCvMode, GuideDotsNode.aPreview,
                     GuideDotsNode.aDrawDots, GuideDotsNode.aCurveDrawDots,
                     GuideDotsNode.aCurveDotSize, GuideDotsNode.aCurveDotColor,
                     GuideDotsNode.aCurveDotSelColor):
            om.MPxNode.addAttribute(attr)

    def isBounded(self):
        # Chấm nằm ở bất kỳ đâu trong scene, không cho viewport loại bỏ node theo khung bao
        return False


# ---------------------------------------------------------------------------
# Lấy vị trí CV của Guide
# ---------------------------------------------------------------------------

def _curve_shape_path(path):
    """MDagPath của curve shape (không phải intermediate) từ path transform hoặc shape."""
    path = om.MDagPath(path)
    if path.apiType() == om.MFn.kNurbsCurve:
        return path
    if path.apiType() != om.MFn.kTransform:
        return None
    for i in range(path.childCount()):
        child = path.child(i)
        if child.apiType() != om.MFn.kNurbsCurve:
            continue
        if om.MFnDagNode(child).isIntermediateObject:
            continue
        shape = om.MDagPath(path)
        shape.push(child)
        return shape
    return None


def _is_guide(shape_path):
    """shape_path (MDagPath của curve shape) có thuộc một Guide không."""
    transform = om.MDagPath(shape_path)
    transform.pop()
    fn = om.MFnDependencyNode(transform.node())
    if not fn.hasAttribute(GUIDE_ATTR):
        return False
    try:
        return fn.findPlug(GUIDE_ATTR, False).asBool()
    except RuntimeError:
        return False


def _kind(shape, want):
    """Loại của curve shape ('guide' hoặc 'curve') nếu loại đó đang được vẽ, không thì None.

    want: tập các loại đang vẽ chấm.
    """
    kind = 'guide' if _is_guide(shape) else 'curve'
    return kind if kind in want else None


def _add_preview(shapes, preview, want):
    """Thêm các curve đang rebuild hoặc đang bị kéo (preview: chuỗi đường dẫn cách nhau
    bằng dấu cách), luôn hiện chấm ở mọi CV."""
    for name in preview.split():
        try:
            sel = om.MSelectionList()
            sel.add(name)
            shape = _curve_shape_path(sel.getDagPath(0))
        except RuntimeError:
            continue
        if shape is None:
            continue
        kind = _kind(shape, want)
        if kind:
            _entry(shapes, shape, kind)


def _entry(shapes, shape, kind='guide'):
    """Mục của một shape: [MDagPath, tập CV đang chọn, {CV: mức ảnh hưởng Soft Selection},
    loại ('guide' hoặc 'curve')]."""
    return shapes.setdefault(shape.fullPathName(), [shape, set(), {}, kind])


def _add_soft_weights(shapes, want):
    """Ghi mức ảnh hưởng Soft Selection của các CV (Soft Selection tắt thì bỏ qua)."""
    try:
        rich = om.MGlobal.getRichSelection(False).getSelection()
    except RuntimeError:
        # Không có rich selection (Soft Selection tắt)
        return
    for i in range(rich.length()):
        try:
            path, component = rich.getComponent(i)
        except RuntimeError:
            continue
        if component.isNull() or component.apiType() != om.MFn.kCurveCVComponent:
            continue
        fn = om.MFnSingleIndexedComponent(component)
        if not fn.hasWeights:
            continue
        shape = _curve_shape_path(path)
        if shape is None:
            continue
        kind = _kind(shape, want)
        if not kind:
            continue
        weights = _entry(shapes, shape, kind)[2]
        for k, index in enumerate(fn.getElements()):
            influence = fn.weight(k).influence
            if influence > weights.get(index, 0.0):
                weights[index] = influence


def cv_points(cv_mode, preview='', guides=True, curves=False):
    """Toạ độ CV của các curve đang hiện CV, chia theo loại rồi theo màu.

    Trả về {'guide': bộ điểm, 'curve': bộ điểm}, mỗi bộ điểm là
    (CV chưa chọn, CV đang chọn, {mức 1..SOFT_LEVELS-1: CV trong vùng Soft Selection}).
    cv_mode: đang chọn kiểu Control Vertex; khi đó curve nằm trong hilite list
    (chuột phải chọn Control Vertex, F8) hoặc đang có CV được chọn thì hiện CV.
    preview: các curve đang rebuild hoặc đang bị kéo, luôn hiện CV.
    guides, curves: có vẽ chấm cho Guide, cho Curve thường không.
    """
    want = set()
    if guides:
        want.add('guide')
    if curves:
        want.add('curve')
    shapes = {}
    if want and preview:
        _add_preview(shapes, preview, want)
    if want and cv_mode:
        selection = om.MGlobal.getActiveSelectionList()
        for i in range(selection.length()):
            try:
                path, component = selection.getComponent(i)
            except RuntimeError:
                continue
            if component.isNull() or component.apiType() != om.MFn.kCurveCVComponent:
                continue
            shape = _curve_shape_path(path)
            if shape is None:
                continue
            kind = _kind(shape, want)
            if kind:
                _entry(shapes, shape, kind)[1].update(
                    om.MFnSingleIndexedComponent(component).getElements())

        hilite = om.MGlobal.getHiliteList()
        for i in range(hilite.length()):
            try:
                shape = _curve_shape_path(hilite.getDagPath(i))
            except RuntimeError:
                continue
            if shape is None:
                continue
            kind = _kind(shape, want)
            if kind:
                _entry(shapes, shape, kind)

        _add_soft_weights(shapes, want)
    return {'guide': _collect_points(shapes, 'guide'), 'curve': _collect_points(shapes, 'curve')}


def guide_cv_points(cv_mode, preview=''):
    """Toạ độ CV của các Guide đang hiện CV (xem cv_points)."""
    return cv_points(cv_mode, preview)['guide']


def _collect_points(shapes, kind):
    normal = om.MPointArray()
    selected = om.MPointArray()
    soft = {}
    for shape, picked, weights, entry_kind in shapes.values():
        if entry_kind != kind:
            continue
        try:
            positions = om.MFnNurbsCurve(shape).cvPositions(om.MSpace.kWorld)
        except RuntimeError:
            continue
        for index in range(len(positions)):
            if index in picked:
                selected.append(positions[index])
                continue
            level = int(round(weights.get(index, 0.0) * SOFT_LEVELS))
            if level <= 0:
                normal.append(positions[index])
            elif level >= SOFT_LEVELS:
                selected.append(positions[index])
            else:
                soft.setdefault(level, om.MPointArray()).append(positions[index])
    return normal, selected, soft


def _blend(color_a, color_b, t):
    return om.MColor((color_a.r + (color_b.r - color_a.r) * t,
                      color_a.g + (color_b.g - color_a.g) * t,
                      color_a.b + (color_b.b - color_a.b) * t))


# ---------------------------------------------------------------------------
# Vẽ trong Viewport 2.0
# ---------------------------------------------------------------------------

def _plug_color(plug):
    return om.MColor((plug.child(0).asFloat(), plug.child(1).asFloat(), plug.child(2).asFloat()))


def _empty_points():
    return om.MPointArray(), om.MPointArray(), {}


class GuideDotsData(om.MUserData):
    def __init__(self):
        # Từ Maya 2022 tham số deleteAfterUse bị bỏ dần, bản cũ thì bắt buộc phải có
        try:
            om.MUserData.__init__(self, False)
        except TypeError:
            om.MUserData.__init__(self)
        # Mỗi nhóm: (bộ điểm (chưa chọn, đang chọn, soft), cỡ chấm, màu, màu CV đang chọn).
        # Vẽ nhóm Curve thường trước, nhóm Guide sau để chấm Guide nằm trên
        self.groups = []
        # (x, y, bán kính, MColor) của vòng brush, None nếu không vẽ
        self.brush = None


def _brush_for_camera(camera_path):
    """Vòng brush cần vẽ trong viewport của camera_path, None nếu không có."""
    brush = brush_state().brush
    if not brush:
        return None
    try:
        if camera_path.fullPathName() != brush.get('camera'):
            return None
        color = brush.get('color') or (1.0, 1.0, 0.4)
        return (float(brush['x']), float(brush['y']), float(brush['radius']),
                om.MColor((color[0], color[1], color[2])), brush.get('label'))
    except (KeyError, TypeError, ValueError, RuntimeError):
        return None


class GuideDotsOverride(omr.MPxDrawOverride):
    def __init__(self, obj):
        # isAlwaysDirty = True: viewport vẽ lại là đọc lại vùng chọn và vị trí CV
        omr.MPxDrawOverride.__init__(self, obj, None, True)

    @staticmethod
    def creator(obj):
        return GuideDotsOverride(obj)

    def supportedDrawAPIs(self):
        return omr.MRenderer.kAllDevices

    def isBounded(self, obj_path, camera_path):
        return False

    def boundingBox(self, obj_path, camera_path):
        return om.MBoundingBox()

    def hasUIDrawables(self):
        return True

    def prepareForDraw(self, obj_path, camera_path, frame_context, old_data):
        data = old_data if isinstance(old_data, GuideDotsData) else GuideDotsData()
        node = obj_path.node()
        # Đang chọn kiểu khác (Edit Point, Hull...) thì Maya không hiện CV nên chỉ
        # vẽ chấm cho curve đang rebuild hoặc đang bị kéo
        cv_mode = om.MPlug(node, GuideDotsNode.aCvMode).asBool()
        preview = om.MPlug(node, GuideDotsNode.aPreview).asString()
        guides = om.MPlug(node, GuideDotsNode.aDrawDots).asBool()
        curves = om.MPlug(node, GuideDotsNode.aCurveDrawDots).asBool()
        if guides or curves:
            points = cv_points(cv_mode, preview, guides, curves)
        else:
            points = {'guide': _empty_points(), 'curve': _empty_points()}
        data.groups = [
            (points['curve'], om.MPlug(node, GuideDotsNode.aCurveDotSize).asFloat(),
             _plug_color(om.MPlug(node, GuideDotsNode.aCurveDotColor)),
             _plug_color(om.MPlug(node, GuideDotsNode.aCurveDotSelColor))),
            (points['guide'], om.MPlug(node, GuideDotsNode.aDotSize).asFloat(),
             _plug_color(om.MPlug(node, GuideDotsNode.aDotColor)),
             _plug_color(om.MPlug(node, GuideDotsNode.aDotSelColor))),
        ]
        data.brush = _brush_for_camera(camera_path)
        return data

    def addUIDrawables(self, obj_path, draw_manager, frame_context, data):
        if not isinstance(data, GuideDotsData):
            return
        if data.brush is not None:
            self._draw_brush(draw_manager, data.brush)
        groups = [g for g in data.groups if len(g[0][0]) or len(g[0][1]) or g[0][2]]
        if not groups:
            return
        # Không cho click chọn trúng chấm (bản Maya cũ không có tham số này)
        try:
            draw_manager.beginDrawable(omr.MUIDrawManager.kNonSelectable)
        except (TypeError, AttributeError):
            draw_manager.beginDrawable()
        # Vẽ xuyên qua mesh để chấm không bị bề mặt Proxy che
        xray = hasattr(draw_manager, 'beginDrawInXray')
        if xray:
            draw_manager.beginDrawInXray()
        for (normal, selected, soft), size, color, sel_color in groups:
            draw_manager.setPointSize(size)
            # Vẽ từ CV chưa chọn tới CV đang chọn để chấm có ảnh hưởng mạnh nằm đè lên trên
            layers = [(normal, color)]
            for level in sorted(soft):
                layers.append((soft[level], _blend(color, sel_color, float(level) / SOFT_LEVELS)))
            layers.append((selected, sel_color))
            for points, layer_color in layers:
                if len(points):
                    draw_manager.setColor(layer_color)
                    draw_manager.points(points, False)
        if xray:
            draw_manager.endDrawInXray()
        draw_manager.endDrawable()

    @staticmethod
    def _draw_brush(draw_manager, brush):
        """Vẽ vòng brush 2D (toạ độ pixel của viewport) kèm chấm nhỏ ở tâm,
        có label thì viết chữ (bán kính khi đang đổi cỡ) ngay trên vòng."""
        x, y, radius, color, label = brush
        try:
            draw_manager.beginDrawable(omr.MUIDrawManager.kNonSelectable)
        except (TypeError, AttributeError):
            draw_manager.beginDrawable()
        draw_manager.setColor(color)
        draw_manager.setLineWidth(2.0)
        draw_manager.circle2d(om.MPoint(x, y), radius, False)
        # Chấm tâm vẽ bằng circle2d nhỏ tô kín, vì points() nhận toạ độ world
        draw_manager.circle2d(om.MPoint(x, y), 2.0, True)
        if label:
            try:
                draw_manager.setFontSize(14)
            except (AttributeError, TypeError):
                pass
            draw_manager.text2d(om.MPoint(x, y + radius + 8.0), str(label),
                                omr.MUIDrawManager.kCenter)
        draw_manager.endDrawable()


# ---------------------------------------------------------------------------
# Đăng ký plugin
# ---------------------------------------------------------------------------

def initializePlugin(obj):
    plugin = om.MFnPlugin(obj, 'MT_HairTools', '1.0', 'Any')
    plugin.registerNode(NODE_NAME, NODE_ID, GuideDotsNode.creator, GuideDotsNode.initialize,
                        om.MPxNode.kLocatorNode, DRAW_CLASSIFICATION)
    omr.MDrawRegistry.registerDrawOverrideCreator(DRAW_CLASSIFICATION, DRAW_REGISTRANT_ID,
                                                  GuideDotsOverride.creator)


def uninitializePlugin(obj):
    plugin = om.MFnPlugin(obj)
    omr.MDrawRegistry.deregisterDrawOverrideCreator(DRAW_CLASSIFICATION, DRAW_REGISTRANT_ID)
    plugin.deregisterNode(NODE_ID)
