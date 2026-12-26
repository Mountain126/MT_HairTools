# -*- coding: utf-8 -*-
"""Hiển thị Guide: đường Guide đậm và chấm to ở các CV đang chọn.

- Đường Guide: đặt màu và lineWidth của shape theo thiết lập "guideColor",
  "width" (lưu trong scene).
- Chấm CV: khi Guide chuyển sang chế độ Control Vertex (chuột phải chọn Control
  Vertex, hoặc F8 với kiểu chọn CV), mọi CV của Guide hiện chấm to màu
  "dotColor", CV đang chọn đổi sang màu "dotSelColor". Chọn cả đường curve ở chế
  độ Object thì không hiện. Chấm do plugin Plugins/MT_GuideDots.py vẽ: một node
  locator ẩn đọc vùng chọn và hilite list mỗi lần viewport vẽ lại, nên kéo CV tới
  đâu chấm theo tới đó, cỡ chấm tính bằng pixel. Node phụ ẩn trong Outliner,
  không lưu vào file, không vào undo và không làm scene bị đánh dấu là chưa lưu.
- Chế độ Guide (thiết lập "editGuides"): tắt đi thì mọi Guide bị ẩn khỏi viewport
  (Drawing Override, overrideVisibility = 0), chỉ còn thấy Curve thường. Guide đang
  chọn hoặc đang ở chế độ Control Vertex bị bỏ ra, để khỏi chọn nhầm. Guide ẩn vẫn
  điều khiển Curve Generate như bình thường.
- Khi kéo slider Guide CVs, các Guide đang rebuild hiện chấm ở mọi CV (kể cả ở chế
  độ Object) để thấy ngay số CV, thả slider ra thì chấm tắt ngay.
- Curve thường (không phải Guide) có phần hiển thị riêng y như Guide: màu "curveColor",
  độ dày "curveWidth" (bật tắt bằng "curveStyle"), chấm CV "curveDotSize",
  "curveDotColor", "curveDotSelColor" (bật tắt bằng "curveShowDots").
"""
from __future__ import unicode_literals

import os

import maya.cmds as cmds
import maya.api.OpenMaya as om2


GUIDE_ATTR = 'isHairFlowGuide'
HELPER_TAG = 'MTGuideDot'

# Plugin vẽ chấm CV, nằm ở SourceCode/Plugins
PLUGIN_NAME = 'MT_GuideDots'
DOT_NODE_TYPE = 'mtGuideDots'

# Thiết lập người dùng, lưu bằng optionVar (tên = VAR_PREFIX + khoá)
VAR_PREFIX = 'MT_HairGuide_'
DEFAULTS = {
    'editGuides': 1,    # Chế độ Guide: bật thì chọn và chỉnh được Guide
    'width': 3.0,       # Độ dày đường Guide
    'guideColor': (1.0, 0.0, 0.0),  # Màu đường Guide, bộ 3 số RGB từ 0 đến 1
    'dotSize': 10.0,    # Cỡ chấm CV, tính bằng pixel
    'showDots': 1,      # Hiện chấm CV to khi Guide ở chế độ Control Vertex
    'dotColor': (1.0, 0.45, 0.0),   # Màu chấm CV chưa chọn
    'dotSelColor': (0.0, 1.0, 0.2), # Màu chấm CV đang chọn
    'grabRadius': 80.0,     # Bán kính brush của Grab Guide, tính bằng pixel
    'grabSelectRadius': 30.0,  # Bán kính brush khi giữ Ctrl / Ctrl + Shift để quét chọn Guide (pixel)
    'grabSmooth': 0.0,      # Giữ Shift + kéo: mức làm mượt dáng (phần trăm), 0 là chỉ dàn đều CV
    'guideCVs': 5,          # Ô CVs: số CV của Guide cắm mới và của Curve Generate
    'grabKeepLength': 1,    # Grab Guide giữ nguyên độ dài từng đoạn của Guide
    'grabCollide': 1,       # Grab Guide đẩy CV bị kéo chìm vào Proxy ra ngoài bề mặt
    'genCount': 200,        # Số Curve sinh ra mỗi lần bấm Generate Curves
    'genLengthRandom': 10.0,  # Độ dài Curve sinh ra thay đổi ngẫu nhiên +- bao nhiêu phần trăm
    # Sóng, xoắn, clump của Curve Generate (attr trên node mtHairFollow). Các giá trị số
    # không lưu lại: Generate luôn ra Curve thẳng theo Guide, cần thì kéo ô sau.
    'styleWaveAmp': 0.0,      # Biên độ sóng (đơn vị scene), 0 là tắt
    'styleWaveCount': 0.0,    # Số sóng trên cả Curve
    'styleCurlRadius': 0.0,   # Bán kính xoắn lò xo (đơn vị scene), 0 là tắt
    'styleCurlTurns': 0.0,    # Số vòng xoắn trên cả Curve
    'styleRandom': 0.0,       # Mỗi Curve lệch pha, biên độ, tần số bao nhiêu phần trăm
    'styleRootFade': 0.0,     # Đoạn gốc (phần trăm độ dài) sóng tăng dần từ 0
    'styleKeepLength': 1,     # Co trục để sợi giữ độ dài thật khi có sóng, xoắn (có lưu)
    'styleClump': 0.0,        # Mức chụm thành lọn (phần trăm), 0 là tắt
    'styleClumpCount': 1,     # Số lọn mỗi Guide
    # Fit To Hair Block (hair_fit.py), cm theo đầu cỡ người thật
    'fitBorder': 6.9,       # Quãng tóc phủ tới gốc: dưới mức này là lớp ngoài, trên là lớp trong
    'fitBlend': 4.2,        # Bề rộng vùng chuyển tiếp giữa hai lớp
    'fitCVs': 12,           # Curve ít CV hơn mức này được tăng lên trước khi căn chỉnh
    # Hiển thị Curve thường (không phải Guide)
    'curveStyle': 1,        # Áp màu và độ dày cho mọi Curve thường trong scene
    'curveColor': (0.25, 0.6, 1.0),  # Màu đường Curve thường
    'curveWidth': 1.0,      # Độ dày đường Curve thường
    'curveShowDots': 1,     # Hiện chấm CV to khi Curve thường ở chế độ Control Vertex
    'curveDotSize': 8.0,    # Cỡ chấm CV của Curve thường (pixel)
    'curveDotColor': (1.0, 0.85, 0.1),    # Màu chấm CV chưa chọn của Curve thường
    'curveDotSelColor': (0.0, 1.0, 0.2),  # Màu chấm CV đang chọn của Curve thường
}

# Module dùng chung với plugin để truyền vị trí vòng brush (trùng BRUSH_STATE_KEY của plugin)
BRUSH_STATE_KEY = 'MT_GuideDots_state'
BRUSH_COLOR = (1.0, 1.0, 0.4)
# Màu vòng brush khi giữ Shift để relax CV của Guide
RELAX_BRUSH_COLOR = (0.3, 0.85, 1.0)
# Màu vòng brush khi giữ Ctrl + Shift (chọn thêm Guide) và Ctrl (bỏ chọn Guide)
SELECT_BRUSH_COLOR = (0.35, 1.0, 0.35)
DESELECT_BRUSH_COLOR = (1.0, 0.35, 0.35)
# Màu vòng brush khi kéo chuột giữa để dời Guide trên bề mặt Proxy
MOVE_BRUSH_COLOR = (1.0, 0.6, 0.2)

# Giữ qua các lần reload để còn gỡ được scriptJob và callback cũ.
# node: uuid của shape mtGuideDots đang dùng
# preview: số lần bật xem trước, để hẹn giờ tắt cũ không tắt nhầm lần kéo mới
_display = globals().get('_display', {'jobs': [], 'callbacks': [], 'node': None,
                                      'paused': False})
_display.setdefault('node', None)
_display.setdefault('preview', 0)
# Các Guide đang ở chế độ Control Vertex lúc rebuild gần nhất và kiểu chọn khi đó,
# để bật lại sau undo/redo
_display.setdefault('rebuild_hilite', [])
_display.setdefault('rebuild_types', {})
# Đang ở công cụ Grab Guide: giữ node vẽ dù tắt chấm CV, để còn vẽ vòng brush
_display.setdefault('brush_tool', False)
# Curve mới tạo khi đang bật chế độ Guide, chờ khoá (MObjectHandle) và cờ đã hẹn chạy khoá
_display.setdefault('new_curves', [])
_display.setdefault('lock_scheduled', False)

# Kiểu hiển thị khoá curve thường khi bật chế độ Guide: Reference, viewport không chọn được
LOCK_DISPLAY_TYPE = 2
# Giá trị mặc định của các ô Drawing Override: curve khoá xong mở lại mà mọi ô đều như
# mặc định thì tắt luôn overrideEnabled, trả curve về y như chưa từng bị khoá
_OVERRIDE_DEFAULTS = (('overrideDisplayType', 0), ('overrideLevelOfDetail', 0),
                      ('overrideShading', 1), ('overrideTexturing', 1),
                      ('overridePlayback', 1), ('overrideVisibility', 1),
                      ('overrideColor', 0), ('overrideRGBColors', 0))

# Kiểu chọn component của curve khi chuột phải chọn trên object (selectType -ocm)
_OCM_TYPES = ('controlVertex', 'editPoint', 'hull')

# Tên undo chunk của thao tác rebuild bằng slider Guide CVs (guide_tool dùng chung)
REBUILD_CHUNK = 'MT_RebuildGuide'

# Thời gian chấm còn hiện sau khi thả slider Guide CVs (mili giây).
# 0: tắt ngay khi thả (giữ lâu tạo cảm giác tool bị chậm)
PREVIEW_HOLD_MS = 0


# ---------------------------------------------------------------------------
# Thiết lập
# ---------------------------------------------------------------------------

def get_setting(key):
    var = VAR_PREFIX + key
    default = DEFAULTS[key]
    if not cmds.optionVar(exists=var):
        return default
    value = cmds.optionVar(query=var)
    if isinstance(default, tuple):
        value = list(value) if isinstance(value, (list, tuple)) else []
        return tuple(value) if len(value) == 3 else default
    return value


def set_setting(key, value):
    var = VAR_PREFIX + key
    if isinstance(DEFAULTS[key], tuple):
        # optionVar dạng mảng: ghi phần tử đầu rồi nối thêm các phần tử sau
        cmds.optionVar(floatValue=(var, float(value[0])))
        for channel in value[1:]:
            cmds.optionVar(floatValueAppend=(var, float(channel)))
    elif isinstance(DEFAULTS[key], float):
        cmds.optionVar(floatValue=(var, float(value)))
    else:
        cmds.optionVar(intValue=(var, int(value)))


# Ô điều khiển hiển thị cùng một thiết lập: ở cửa sổ MT_HairTools và ở bảng Tool
# Settings của Create Guide, Grab Guide. Đổi ở một nơi thì cập nhật nơi còn lại.
SETTING_CONTROLS = {
    'guideCVs': (('intSliderGrp', 'mt_guide_cvs'), ('intSliderGrp', 'mt_ts_guide_cvs')),
    'grabRadius': (('floatSliderGrp', 'mt_grab_radius'), ('floatSliderGrp', 'mt_ts_grab_radius')),
    'grabSelectRadius': (('floatSliderGrp', 'mt_grab_select_radius'),
                         ('floatSliderGrp', 'mt_ts_select_radius')),
    'grabSmooth': (('floatSliderGrp', 'mt_grab_smooth'), ('floatSliderGrp', 'mt_ts_grab_smooth')),
    'grabKeepLength': (('checkBox', 'mt_grab_keep_length'), ('checkBox', 'mt_ts_keep_length')),
    'grabCollide': (('checkBox', 'mt_grab_collide'), ('checkBox', 'mt_ts_collide')),
}


def sync_controls(key, value, skip=()):
    """Đưa giá trị thiết lập lên mọi ô điều khiển đang mở của nó, trừ các ô trong skip
    (ô người dùng đang kéo, sửa lại sẽ làm vướng tay)."""
    for kind, name in SETTING_CONTROLS.get(key, ()):
        if name in skip:
            continue
        command = getattr(cmds, kind)
        try:
            if command(name, exists=True):
                command(name, edit=True, value=value)
        except RuntimeError:
            pass


def icon_path(file_name):
    """Đường dẫn đầy đủ tới icon trong thư mục icons/ của tool (tính từ __file__)."""
    logic_dir = os.path.dirname(os.path.abspath(__file__))
    tool_dir = os.path.dirname(os.path.dirname(logic_dir))
    return os.path.join(tool_dir, 'icons', file_name).replace('\\', '/')


# ---------------------------------------------------------------------------
# Tiện ích chung
# ---------------------------------------------------------------------------

def _uuid(node):
    return (cmds.ls(node, uuid=True) or [None])[0] if node else None


def _from_uuid(uuid):
    return (cmds.ls(uuid, long=True) or [None])[0] if uuid else None


def curve_shape(transform):
    shapes = cmds.listRelatives(transform, shapes=True, type='nurbsCurve',
                                fullPath=True, noIntermediate=True) or []
    return shapes[0] if shapes else None


def guide_transform(node):
    """Trả về transform (long name) nếu node là Guide hoặc shape của Guide, không thì None."""
    if not node or not cmds.objExists(node):
        return None
    if cmds.objectType(node, isAType='shape'):
        parents = cmds.listRelatives(node, parent=True, fullPath=True) or []
        if not parents:
            return None
        node = parents[0]
    if cmds.objectType(node) != 'transform':
        return None
    if not cmds.attributeQuery(GUIDE_ATTR, node=node, exists=True):
        return None
    if not cmds.getAttr(node + '.' + GUIDE_ATTR):
        return None
    return cmds.ls(node, long=True)[0]


def all_guides():
    return cmds.ls('*.' + GUIDE_ATTR, objectsOnly=True, long=True) or []


def _no_undo(func):
    """Chạy func mà không ghi vào undo."""
    def wrapper(*args, **kwargs):
        undo_state = cmds.undoInfo(query=True, state=True)
        cmds.undoInfo(stateWithoutFlush=False)
        try:
            return func(*args, **kwargs)
        finally:
            cmds.undoInfo(stateWithoutFlush=undo_state)
    wrapper.__name__ = func.__name__
    wrapper.__doc__ = func.__doc__
    return wrapper


def _display_only(func):
    """Chạy func mà không ghi vào undo và giữ nguyên trạng thái đã lưu của scene."""
    def wrapper(*args, **kwargs):
        undo_state = cmds.undoInfo(query=True, state=True)
        modified = cmds.file(query=True, modified=True)
        cmds.undoInfo(stateWithoutFlush=False)
        try:
            return func(*args, **kwargs)
        finally:
            cmds.undoInfo(stateWithoutFlush=undo_state)
            if not modified:
                cmds.file(modified=False)
    wrapper.__name__ = func.__name__
    wrapper.__doc__ = func.__doc__
    return wrapper


# ---------------------------------------------------------------------------
# Độ đậm đường Guide
# ---------------------------------------------------------------------------

def _set_if_settable(plug, *values):
    if cmds.getAttr(plug, settable=True):
        cmds.setAttr(plug, *values)


def style_guide_shape(shape):
    """Đặt màu và độ dày đường Guide theo thiết lập.

    Bản Maya cũ không có lineWidth hoặc màu RGB tự chọn thì bỏ qua phần đó.
    """
    _set_if_settable(shape + '.overrideEnabled', 1)
    if cmds.attributeQuery('overrideRGBColors', node=shape, exists=True):
        color = get_setting('guideColor')
        _set_if_settable(shape + '.overrideRGBColors', 1)
        _set_if_settable(shape + '.overrideColorRGB', color[0], color[1], color[2])
    if cmds.attributeQuery('lineWidth', node=shape, exists=True):
        _set_if_settable(shape + '.lineWidth', get_setting('width'))
    # Tắt chế độ Guide: ẩn hẳn Guide (overrideVisibility = 0), chỉ còn thấy Curve thường.
    # Kiểu hiển thị luôn để Normal (0), trả lại cả Guide của bản cũ đang để Reference (2).
    _set_if_settable(shape + '.overrideDisplayType', 0)
    _set_if_settable(shape + '.overrideVisibility', 1 if editing_guides() else 0)


# Guide Mode (bật lại theo yêu cầu người dùng 2026-12-19): bật thì chỉ chọn, chỉnh được Guide,
# tắt thì ẩn Guide, chỉ chỉnh Curve thường. Đặt False để bỏ Guide Mode: Guide và Curve thường
# cùng hiện, cùng chọn được, chỗ nút Guide Mode thành Clear Guides.
GUIDE_MODE_ENABLED = True


def guide_mode_enabled():
    """Có dùng Guide Mode (khoá Curve thường hoặc ẩn Guide theo nút bật tắt) không."""
    return GUIDE_MODE_ENABLED


def editing_guides():
    """Chế độ Guide đang bật (chọn và chỉnh được Guide). Tạm bỏ Guide Mode thì Guide luôn
    chọn được."""
    if not GUIDE_MODE_ENABLED:
        return True
    return bool(get_setting('editGuides'))


def locking_curves():
    """Curve thường đang bị khoá (Guide Mode bật). Tạm bỏ Guide Mode thì không khoá."""
    return GUIDE_MODE_ENABLED and editing_guides()


def _guide_nodes():
    """Tập tên đầy đủ của mọi transform Guide và shape của chúng."""
    guides = all_guides()
    nodes = set(guides)
    if guides:
        nodes.update(cmds.listRelatives(guides, shapes=True, fullPath=True) or [])
    return nodes


def guide_nodes():
    """Tập tên đầy đủ của mọi transform Guide và shape của chúng."""
    return _guide_nodes()


def _drop_guides_from_selection():
    """Bỏ Guide ra khỏi vùng chọn và hilite (thoát chế độ Control Vertex của Guide)."""
    nodes = _guide_nodes()
    if not nodes:
        return
    selection = cmds.ls(selection=True, long=True) or []
    keep = [item for item in selection if item.split('.')[0] not in nodes]
    if len(keep) != len(selection):
        if keep:
            cmds.select(keep, replace=True)
        else:
            cmds.select(clear=True)
    hilited = [n for n in cmds.ls(hilite=True, long=True) or [] if n in nodes]
    if hilited:
        cmds.hilite(hilited, unHilite=True)


def _restyle_all_guides():
    for guide in all_guides():
        shape = curve_shape(guide)
        if shape:
            style_guide_shape(shape)


# ---------------------------------------------------------------------------
# Khoá curve thường khi bật chế độ Guide
# ---------------------------------------------------------------------------

def _plain_curve_shapes(shapes=None):
    """Shape nurbsCurve không phải Guide (bỏ shape intermediate). shapes: chỉ xét các shape
    này, bỏ trống thì xét cả scene."""
    if shapes is None:
        shapes = cmds.ls(type='nurbsCurve', long=True, noIntermediate=True) or []
    else:
        shapes = cmds.ls(shapes, type='nurbsCurve', long=True, noIntermediate=True) or []
    if not shapes:
        return []
    guides = _guide_nodes()
    return [shape for shape in shapes if shape not in guides]


def _lock_curves(shapes):
    """Chuyển curve sang kiểu Reference. Curve đang Template hoặc Reference sẵn thì để nguyên."""
    for shape in shapes:
        try:
            if (cmds.getAttr(shape + '.overrideEnabled')
                    and cmds.getAttr(shape + '.overrideDisplayType') != 0):
                continue
            _set_if_settable(shape + '.overrideEnabled', 1)
            _set_if_settable(shape + '.overrideDisplayType', LOCK_DISPLAY_TYPE)
        except (RuntimeError, ValueError):
            pass


def _unlock_curves(shapes):
    """Trả curve kiểu Reference về Normal; các ô override khác đều mặc định thì tắt override."""
    for shape in shapes:
        try:
            if not cmds.getAttr(shape + '.overrideEnabled'):
                continue
            if cmds.getAttr(shape + '.overrideDisplayType') != LOCK_DISPLAY_TYPE:
                continue
            _set_if_settable(shape + '.overrideDisplayType', 0)
            if all(not cmds.attributeQuery(attr, node=shape, exists=True)
                   or cmds.getAttr(shape + '.' + attr) == value
                   for attr, value in _OVERRIDE_DEFAULTS):
                _set_if_settable(shape + '.overrideEnabled', 0)
        except (RuntimeError, ValueError):
            pass


def _drop_plain_curves_from_selection():
    """Bỏ curve thường (và CV của chúng) ra khỏi vùng chọn và hilite."""
    selection = cmds.ls(selection=True, long=True) or []
    hilited = cmds.ls(hilite=True, long=True) or []
    if not selection and not hilited:
        return
    nodes = set(item.split('.')[0] for item in selection + hilited)
    plain = set()
    for node in nodes:
        if not cmds.objExists(node):
            continue
        if cmds.objectType(node, isType='nurbsCurve'):
            if _plain_curve_shapes([node]):
                plain.add(node)
        elif cmds.objectType(node, isType='transform'):
            shapes = cmds.listRelatives(node, shapes=True, fullPath=True) or []
            # Chỉ bỏ transform mà mọi shape đều là curve thường (group, mesh thì giữ)
            if shapes and len(_plain_curve_shapes(shapes)) == len(shapes):
                plain.add(node)
    if not plain:
        return
    keep = [item for item in selection if item.split('.')[0] not in plain]
    if len(keep) != len(selection):
        if keep:
            cmds.select(keep, replace=True)
        else:
            cmds.select(clear=True)
    unhilite = [node for node in hilited if node in plain]
    if unhilite:
        cmds.hilite(unhilite, unHilite=True)


@_no_undo
def apply_curve_lock(shapes=None):
    """Khoá (chế độ Guide bật) hoặc mở khoá (tắt) curve thường. shapes: chỉ các shape này."""
    targets = _plain_curve_shapes(shapes)
    if locking_curves():
        _lock_curves(targets)
        _drop_plain_curves_from_selection()
    else:
        _unlock_curves(targets)


def _on_curve_added(node, *_args):
    """Có curve mới (vẽ tay, duplicate, Generate...): hẹn khoá sau khi lệnh tạo chạy xong."""
    _display['new_curves'].append(om2.MObjectHandle(node))
    if not _display['lock_scheduled']:
        _display['lock_scheduled'] = True
        cmds.evalDeferred(_lock_new_curves)


def _lock_new_curves():
    """Curve mới tạo: áp kiểu hiển thị Curve thường, khoá nếu đang bật chế độ Guide."""
    _display['lock_scheduled'] = False
    handles = _display['new_curves']
    _display['new_curves'] = []
    shapes = []
    for handle in handles:
        if handle.isValid() and handle.isAlive():
            try:
                shapes.append(om2.MFnDagNode(handle.object()).fullPathName())
            except RuntimeError:
                pass
    shapes = [s for s in shapes if s and cmds.objExists(s)]
    if not shapes:
        return
    # Ctrl+D một Guide giữ thẻ Guide nhưng Maya không chép lineWidth: áp lại kiểu Guide
    guides = _guide_nodes()
    guide_shapes = [s for s in shapes if s in guides]
    if guide_shapes:
        _restyle_guide_shapes(guide_shapes)
    apply_curve_style(shapes)
    if locking_curves():
        apply_curve_lock(shapes)


@_no_undo
def _restyle_guide_shapes(shapes):
    for shape in shapes:
        style_guide_shape(shape)


# ---------------------------------------------------------------------------
# Hiển thị Curve thường: màu và độ dày đường
# ---------------------------------------------------------------------------

def plain_curve_shapes(shapes=None):
    """Shape nurbsCurve không phải Guide (bỏ shape intermediate), shapes: chỉ xét các shape này."""
    return _plain_curve_shapes(shapes)


def plain_curve_transform(node):
    """Transform (long name) nếu node là Curve thường hoặc shape của nó (mọi shape curve
    của transform đều không phải Guide), không thì None."""
    if not node or not cmds.objExists(node):
        return None
    if cmds.objectType(node, isAType='shape'):
        if not cmds.objectType(node, isType='nurbsCurve'):
            return None
        parents = cmds.listRelatives(node, parent=True, fullPath=True) or []
        if not parents:
            return None
        node = parents[0]
    if cmds.objectType(node) != 'transform' or guide_transform(node):
        return None
    shapes = cmds.listRelatives(node, shapes=True, type='nurbsCurve', fullPath=True,
                                noIntermediate=True) or []
    if not shapes:
        return None
    return cmds.ls(node, long=True)[0]


def _plug(fn, name):
    try:
        return fn.findPlug(name, False)
    except RuntimeError:
        return None


def _set_plug(plug, value):
    """Ghi giá trị vào plug nếu ghi được (không bị khoá, không bị nối, ví dụ display layer)."""
    if plug is None or plug.isLocked:
        return
    # isDestination có ở API 2.0 bản mới, bản cũ dùng isConnected (chặt hơn một chút)
    connected = getattr(plug, 'isDestination', None)
    if connected is None:
        connected = plug.isConnected
    if connected:
        return
    try:
        if isinstance(value, bool):
            plug.setBool(value)
        else:
            plug.setFloat(value)
    except RuntimeError:
        pass


def _style_plain(shapes, on):
    """Áp (on=True) hoặc bỏ (on=False) màu và độ dày của Curve thường.

    Dùng API để nhanh khi có hàng nghìn Curve; không vào undo như phần hiển thị Guide.
    Bỏ thì về như mặc định của Maya (không còn màu riêng, độ dày theo Preferences), các ô
    override khác đều mặc định thì tắt luôn overrideEnabled.
    """
    if not shapes:
        return
    sel = om2.MSelectionList()
    for shape in shapes:
        try:
            sel.add(shape)
        except RuntimeError:
            pass
    color = get_setting('curveColor')
    width = float(get_setting('curveWidth'))
    for i in range(sel.length()):
        try:
            fn = om2.MFnDependencyNode(sel.getDependNode(i))
        except RuntimeError:
            continue
        rgb = _plug(fn, 'overrideColorRGB')
        if on:
            _set_plug(_plug(fn, 'overrideEnabled'), True)
            if rgb is not None:
                _set_plug(_plug(fn, 'overrideRGBColors'), True)
                for k in range(3):
                    _set_plug(rgb.child(k), float(color[k]))
            _set_plug(_plug(fn, 'lineWidth'), width)
        else:
            if rgb is not None:
                _set_plug(_plug(fn, 'overrideRGBColors'), False)
            _set_plug(_plug(fn, 'lineWidth'), -1.0)
            enabled = _plug(fn, 'overrideEnabled')
            if enabled is None or not enabled.asBool():
                continue
            defaults = True
            for attr, value in _OVERRIDE_DEFAULTS:
                plug = _plug(fn, attr)
                if plug is not None and plug.asInt() != value:
                    defaults = False
                    break
            if defaults:
                _set_plug(enabled, False)


def apply_curve_style(shapes=None):
    """Áp hoặc bỏ kiểu hiển thị Curve thường theo thiết lập "curveStyle".
    shapes: chỉ các shape này, bỏ trống thì mọi Curve thường trong scene."""
    _style_plain(_plain_curve_shapes(shapes), bool(get_setting('curveStyle')))


def set_curve_style(state):
    set_setting('curveStyle', int(bool(state)))
    apply_curve_style()


def change_curve_color(color):
    set_setting('curveColor', color)
    apply_curve_style()


def change_curve_width(value):
    set_setting('curveWidth', value)
    apply_curve_style()


@_no_undo
def change_width(value):
    """Lưu độ dày mới và áp ngay lên mọi Guide trong scene."""
    set_setting('width', value)
    _restyle_all_guides()


@_no_undo
def _apply_edit_mode():
    _restyle_all_guides()
    if not editing_guides():
        _drop_guides_from_selection()
    apply_curve_lock()


def set_edit_guides(state):
    """Bật/tắt chế độ Guide và áp ngay lên mọi Guide trong scene."""
    set_setting('editGuides', int(bool(state)))
    _apply_edit_mode()
    update()


@_no_undo
def change_guide_color(color):
    """Lưu màu mới và áp ngay lên mọi Guide trong scene."""
    set_setting('guideColor', color)
    _restyle_all_guides()


# ---------------------------------------------------------------------------
# Plugin vẽ chấm CV
# ---------------------------------------------------------------------------

def _plugin_path():
    logic_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(os.path.dirname(logic_dir), 'Plugins', PLUGIN_NAME + '.py')
    return path.replace('\\', '/')


def _plugin_loaded():
    try:
        return bool(cmds.pluginInfo(PLUGIN_NAME, query=True, loaded=True))
    except RuntimeError:
        return False


def _load_plugin():
    """Nạp plugin vẽ chấm nếu chưa nạp. Trả về False nếu không nạp được."""
    if _plugin_loaded():
        return True
    path = _plugin_path()
    if not os.path.isfile(path):
        cmds.warning("Không tìm thấy plugin vẽ chấm CV: " + path)
        return False
    try:
        cmds.loadPlugin(path, quiet=True)
    except RuntimeError as error:
        cmds.warning("Không nạp được plugin vẽ chấm CV: {0}".format(error))
        return False
    # Node phụ không lưu vào file nên scene không cần ghi "requires" plugin này
    try:
        cmds.pluginInfo(PLUGIN_NAME, edit=True, writeRequires=False)
    except (RuntimeError, TypeError):
        pass
    return _plugin_loaded()


def _reload_plugin():
    """Gỡ plugin cũ để lần nạp sau dùng code mới (khi cập nhật tool mà chưa tắt Maya)."""
    if not _plugin_loaded():
        return
    try:
        cmds.unloadPlugin(PLUGIN_NAME, force=True)
    except RuntimeError:
        pass


def _set_do_not_write(nodes):
    """Đánh dấu node không được ghi vào file khi lưu scene."""
    sel = om2.MSelectionList()
    for node in nodes:
        sel.add(node)
    for i in range(sel.length()):
        try:
            om2.MFnDependencyNode(sel.getDependNode(i)).setDoNotWrite(True)
        except (AttributeError, RuntimeError):
            pass


def _is_helper(item):
    """item (node hoặc component) có phải node phụ vẽ chấm CV không."""
    return HELPER_TAG in item.split('.')[0].split('|')[-1]


def _style_node(shape):
    cmds.setAttr(shape + '.dotSize', float(get_setting('dotSize')))
    for key in ('dotColor', 'dotSelColor'):
        color = get_setting(key)
        cmds.setAttr(shape + '.' + key, color[0], color[1], color[2])
    # Chấm CV của Curve thường (plugin bản cũ chưa có các attr này thì bỏ qua)
    if cmds.attributeQuery('curveDotSize', node=shape, exists=True):
        cmds.setAttr(shape + '.curveDotSize', float(get_setting('curveDotSize')))
        for key in ('curveDotColor', 'curveDotSelColor'):
            color = get_setting(key)
            cmds.setAttr(shape + '.' + key, color[0], color[1], color[2])


def _cv_mode():
    """Kiểu chọn hiện tại có phải Control Vertex không.

    Chế độ Component (F8) dùng mặt nạ chọn chung; còn chuột phải chọn Control
    Vertex trên một object thì Maya dùng mặt nạ riêng của chế độ object-component.
    """
    try:
        if cmds.selectMode(query=True, component=True):
            return bool(cmds.selectType(query=True, controlVertex=True))
        return bool(cmds.selectType(query=True, objectComponent=True, controlVertex=True))
    except (RuntimeError, TypeError):
        return True


def _dot_node():
    """Shape mtGuideDots đang dùng, None nếu chưa có."""
    shape = _from_uuid(_display['node'])
    if shape:
        return shape
    _display['node'] = None
    # Node còn sót lại từ lần chạy trước (ví dụ sau khi reload module)
    if _plugin_loaded():
        existing = cmds.ls(type=DOT_NODE_TYPE, long=True) or []
        if existing:
            _display['node'] = _uuid(existing[0])
            return existing[0]
    return None


def _ensure_node():
    shape = _dot_node()
    if shape:
        return shape
    if not _load_plugin():
        return None
    transform = cmds.createNode('transform', name=HELPER_TAG, skipSelect=True)
    shape = cmds.createNode(DOT_NODE_TYPE, name=HELPER_TAG + 'Shape', parent=transform,
                            skipSelect=True)
    shape = cmds.ls(shape, long=True)[0]
    # Attribute này không có ở các bản Maya cũ
    if cmds.attributeQuery('hiddenInOutliner', node=transform, exists=True):
        cmds.setAttr(transform + '.hiddenInOutliner', 1)
    _set_do_not_write([transform, shape])
    _style_node(shape)
    _display['node'] = _uuid(shape)
    return shape


def _delete_nodes():
    """Xoá node vẽ chấm, kể cả node phụ của bản cũ (cube nhỏ, curveInfo) còn sót."""
    _display['node'] = None
    nodes = []
    if _plugin_loaded():
        for shape in cmds.ls(type=DOT_NODE_TYPE, long=True) or []:
            nodes.extend(cmds.listRelatives(shape, parent=True, fullPath=True) or [shape])
    nodes += cmds.ls('*' + HELPER_TAG + '*', long=True,
                     type=['transform', 'curveInfo', 'polyCube']) or []
    nodes = [n for n in set(nodes) if cmds.objExists(n)]
    if nodes:
        cmds.delete(nodes)


# ---------------------------------------------------------------------------
# Chấm CV
# ---------------------------------------------------------------------------

@_display_only
def update(*_args):
    """Giữ node vẽ chấm đúng theo thiết lập; chấm tự đọc vùng chọn khi viewport vẽ lại."""
    if _display['paused']:
        return
    try:
        # Lỡ quét chọn trúng node phụ thì bỏ nó ra khỏi vùng chọn
        selection = cmds.ls(selection=True, long=True) or []
        keep = [item for item in selection if not _is_helper(item)]
        if len(keep) != len(selection):
            if keep:
                cmds.select(keep, replace=True)
            else:
                cmds.select(clear=True)
        # Tắt chế độ Guide mà vẫn chọn được Guide (qua Outliner...) thì bỏ ra
        if not editing_guides():
            _drop_guides_from_selection()
        elif locking_curves():
            # Bật chế độ Guide thì không chọn được curve thường (qua Outliner...)
            _drop_plain_curves_from_selection()

        show_dots = bool(get_setting('showDots'))
        curve_dots = bool(get_setting('curveShowDots'))
        if show_dots or curve_dots or _display['brush_tool']:
            shape = _ensure_node()
            if shape:
                cv_mode = _cv_mode()
                if cmds.getAttr(shape + '.cvMode') != cv_mode:
                    cmds.setAttr(shape + '.cvMode', cv_mode)
                for attr, value in (('drawDots', show_dots), ('curveDrawDots', curve_dots)):
                    if (cmds.attributeQuery(attr, node=shape, exists=True)
                            and cmds.getAttr(shape + '.' + attr) != value):
                        cmds.setAttr(shape + '.' + attr, value)
        elif _dot_node():
            _delete_nodes()
    except Exception as error:
        cmds.warning("Lỗi hiển thị chấm CV của Guide: {0}".format(error))


@_display_only
def clear():
    """Xoá node vẽ chấm CV."""
    _delete_nodes()


@_display_only
def change_dot_size(value):
    set_setting('dotSize', value)
    shape = _dot_node()
    if shape:
        cmds.setAttr(shape + '.dotSize', float(value))


@_display_only
def change_dot_color(color):
    """Màu chấm CV chưa chọn."""
    set_setting('dotColor', color)
    shape = _dot_node()
    if shape:
        _style_node(shape)


@_display_only
def change_dot_sel_color(color):
    """Màu chấm CV đang chọn."""
    set_setting('dotSelColor', color)
    shape = _dot_node()
    if shape:
        _style_node(shape)


@_display_only
def _write_preview(guides):
    shape = _dot_node()
    if shape:
        value = ' '.join(guides)
        if cmds.getAttr(shape + '.previewGuides') != value:
            cmds.setAttr(shape + '.previewGuides', value, type='string')


def set_preview(guides):
    """Hiện chấm ở mọi CV của các Guide đang rebuild (đường dẫn đầy đủ)."""
    _display['preview'] += 1
    _write_preview(list(guides or []))


def _single_shot(delay_ms, func):
    """Gọi func sau delay_ms mili giây; không có Qt thì gọi ngay. Trả về False nếu gọi ngay."""
    try:
        try:
            from PySide6 import QtCore
        except ImportError:
            from PySide2 import QtCore
    except ImportError:
        func()
        return False
    QtCore.QTimer.singleShot(int(delay_ms), func)
    return True


def end_preview(delay_ms=PREVIEW_HOLD_MS):
    """Tắt chấm xem trước sau delay_ms; nếu trong lúc chờ lại kéo slider thì bỏ qua."""
    token = _display['preview']

    def finish():
        if _display['preview'] != token:
            return
        try:
            _write_preview([])
        except Exception:
            # Node đã mất (mở scene khác...) thì thôi
            pass

    if delay_ms <= 0:
        finish()
    else:
        _single_shot(delay_ms, finish)


def capture_hilite_types():
    """Kiểu chọn component đang bật trên object được hilite (chuột phải chọn Control Vertex...)."""
    types = {}
    for flag in _OCM_TYPES:
        try:
            types[flag] = bool(cmds.selectType(query=True, objectComponent=True, **{flag: True}))
        except (RuntimeError, TypeError):
            pass
    return types


def restore_hilite(nodes, types):
    """Bật lại hilite và kiểu chọn component sau khi thay hình curve.

    curve -replace làm Maya bỏ Guide khỏi hilite và tắt luôn kiểu chọn Control
    Vertex, chỉ bật lại hilite thì Guide vẫn không hiện CV.
    """
    nodes = [n for n in nodes or [] if cmds.objExists(n)]
    if not nodes:
        return
    current = cmds.ls(hilite=True, long=True) or []
    missing = [n for n in nodes if n not in current]
    if missing:
        cmds.hilite(missing)
    if not any(types.values()):
        return
    lost = [flag for flag, on in types.items()
            if on and not cmds.selectType(query=True, objectComponent=True, **{flag: True})]
    if lost:
        cmds.selectType(objectComponent=True, allComponents=False)
        for flag, on in types.items():
            if on:
                cmds.selectType(objectComponent=True, **{flag: True})


def remember_rebuild_hilite(nodes, types=None):
    _display['rebuild_hilite'] = list(nodes or [])
    _display['rebuild_types'] = dict(types or {})


@_no_undo
def _restore_rebuild_hilite(done_name):
    """Undo/redo một lần rebuild làm Guide rơi khỏi chế độ Control Vertex: bật lại.

    done_name: tên thao tác vừa được undo (redoName) hoặc vừa được redo (undoName).
    Không ghi vào undo, nếu không Maya sẽ xoá hết danh sách redo.
    """
    if done_name != REBUILD_CHUNK:
        return
    restore_hilite(_display['rebuild_hilite'], _display['rebuild_types'])


def _undo_job(*_args):
    _restore_rebuild_hilite(cmds.undoInfo(query=True, redoName=True))
    update()


def _redo_job(*_args):
    _restore_rebuild_hilite(cmds.undoInfo(query=True, undoName=True))
    update()


def set_show_dots(state):
    set_setting('showDots', int(bool(state)))
    update()


def set_curve_show_dots(state):
    """Bật/tắt chấm CV của Curve thường."""
    set_setting('curveShowDots', int(bool(state)))
    update()


@_display_only
def change_curve_dot_setting(key, value):
    """key: 'curveDotSize', 'curveDotColor' hoặc 'curveDotSelColor'."""
    set_setting(key, value)
    shape = _dot_node()
    if shape:
        _style_node(shape)


# ---------------------------------------------------------------------------
# Vòng brush của Grab Guide
# ---------------------------------------------------------------------------

def _brush_module():
    """Module dùng chung với plugin (plugin tạo trước hay sau đều được)."""
    import sys
    import types
    module = sys.modules.get(BRUSH_STATE_KEY)
    if module is None:
        module = types.ModuleType(str(BRUSH_STATE_KEY))
        module.brush = None
        sys.modules[BRUSH_STATE_KEY] = module
    return module


def _refresh_view(view, force=False):
    """Vẽ lại viewport.

    force=False: hẹn vẽ lại khi Maya rảnh (dùng khi di chuột, không chặn chờ).
    force=True: vẽ lại ngay. Đang giữ chuột kéo trong draggerContext thì Maya
    không rảnh, chỉ hẹn thì phải tới lúc thả chuột viewport mới vẽ lại.
    """
    if view is None:
        return
    if not force:
        try:
            view.scheduleRefresh()
            return
        except AttributeError:
            # Bản Maya cũ không có scheduleRefresh
            pass
    try:
        view.refresh(False, True)
    except RuntimeError:
        pass


def show_brush(camera, x, y, radius, view=None, force=False, label=None, color=None):
    """Vẽ vòng brush tâm (x, y) pixel, bán kính radius pixel trong viewport của camera.

    label: chữ hiện cạnh vòng brush (ví dụ bán kính khi đang đổi cỡ), None thì không hiện.
    color: màu vòng (r, g, b), None thì dùng BRUSH_COLOR.
    """
    _brush_module().brush = {'camera': camera, 'x': float(x), 'y': float(y),
                             'radius': float(radius), 'color': color or BRUSH_COLOR,
                             'label': label}
    _refresh_view(view, force)


def set_brush_color(color=None, view=None, radius=None, label=None):
    """Đổi màu vòng brush đang hiện (giữ nguyên chỗ), None thì về BRUSH_COLOR.
    radius: đổi luôn bán kính (pixel), None thì giữ cỡ cũ. label: chữ cạnh vòng brush,
    None thì bỏ chữ."""
    module = _brush_module()
    if module.brush is None:
        return
    color = color or BRUSH_COLOR
    same_radius = radius is None or abs(module.brush.get('radius', 0.0) - float(radius)) < 1e-6
    if tuple(module.brush.get('color') or ()) == tuple(color) and same_radius \
            and module.brush.get('label') == label:
        return
    module.brush['color'] = color
    module.brush['label'] = label
    if radius is not None:
        module.brush['radius'] = float(radius)
    if view is None:
        try:
            import maya.api.OpenMayaUI as omui2
            view = omui2.M3dView.active3dView()
        except RuntimeError:
            view = None
    _refresh_view(view)


def hide_brush(view=None):
    module = _brush_module()
    if module.brush is None:
        return
    module.brush = None
    if view is None:
        try:
            import maya.api.OpenMayaUI as omui2
            view = omui2.M3dView.active3dView()
        except RuntimeError:
            view = None
    _refresh_view(view)


def set_brush_tool(state):
    """Vào/ra công cụ Grab Guide: giữ hoặc bỏ node vẽ vòng brush."""
    _display['brush_tool'] = bool(state)
    if not state:
        hide_brush()
    update()


def pause(state):
    """Tạm dừng cập nhật (khi rebuild hàng loạt), bỏ tạm dừng thì cập nhật lại ngay."""
    _display['paused'] = bool(state)
    if not state:
        update()


# ---------------------------------------------------------------------------
# Theo dõi vùng chọn
# ---------------------------------------------------------------------------

@_display_only
def _after_open(*_args):
    # Scene lưu kiểu hiển thị của Guide theo lúc lưu, áp lại theo chế độ Guide hiện tại
    _restyle_all_guides()
    # Curve mở từ file đã được tính ở đây, bỏ danh sách curve mới của lúc nạp file
    _display['new_curves'] = []
    apply_curve_style()
    apply_curve_lock()


def _before_save(*_args):
    # Gỡ node phụ trước khi lưu cho chắc, dù nó đã được đánh dấu không lưu
    clear()


def stop():
    for job in _display['jobs']:
        if cmds.scriptJob(exists=job):
            cmds.scriptJob(kill=job, force=True)
    _display['jobs'] = []
    for callback in _display['callbacks']:
        try:
            om2.MMessage.removeCallback(callback)
        except RuntimeError:
            pass
    _display['callbacks'] = []
    clear()


def ensure_started():
    """Bật theo dõi vùng chọn nếu chưa bật."""
    if not any(cmds.scriptJob(exists=job) for job in _display['jobs']):
        start()
    else:
        update()


def start():
    """Bật theo dõi vùng chọn, chạy suốt phiên Maya kể cả khi đóng cửa sổ tool.

    Mỗi lần mở cửa sổ tool, plugin được nạp lại để dùng code mới nhất.
    """
    stop()
    _reload_plugin()
    _display['paused'] = False
    # Vùng chọn hoặc kiểu chọn (Object, Component, Control Vertex...) đổi thì cập nhật
    _display['jobs'] = []
    for event in ('SelectionChanged', 'SelectModeChanged', 'SelectTypeChanged'):
        try:
            _display['jobs'].append(cmds.scriptJob(event=(event, update)))
        except RuntimeError:
            # Bản Maya không có event này
            pass
    _display['jobs'].append(cmds.scriptJob(event=('Undo', _undo_job)))
    _display['jobs'].append(cmds.scriptJob(event=('Redo', _redo_job)))
    msg = om2.MSceneMessage
    _display['callbacks'] = [
        msg.addCallback(msg.kBeforeSave, _before_save),
        msg.addCallback(msg.kAfterSave, lambda *_: update()),
        msg.addCallback(msg.kAfterOpen, _after_open),
        # Curve mới tạo khi đang bật chế độ Guide cũng bị khoá
        om2.MDGMessage.addNodeAddedCallback(_on_curve_added, 'nurbsCurve'),
    ]
    _display['new_curves'] = []
    _display['lock_scheduled'] = False
    apply_curve_style()
    # Áp lại kiểu Guide (hiện lại Guide đang bị ẩn khi tạm bỏ Guide Mode) và khoá, mở khoá curve
    _apply_edit_mode()
    update()
