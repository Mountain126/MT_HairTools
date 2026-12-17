# -*- coding: utf-8 -*-
"""Công cụ Create Guide: click lên bề mặt Proxy Mesh để cắm Guide (giống Add Guide của XGen).

- Click: cắm một Guide mọc thẳng theo pháp tuyến bề mặt.
- Giữ chuột kéo: Guide trượt trên bề mặt, xoay theo pháp tuyến mới mà vẫn giữ dáng.
- Click vào gốc Guide có sẵn rồi kéo: dời Guide đó.
- Ctrl+Click vào gốc Guide: xoá Guide.
- Q (hoặc chọn tool khác): thoát.
"""
from __future__ import unicode_literals

import maya.cmds as cmds
import maya.api.OpenMaya as om2
import maya.api.OpenMayaUI as omui2


CONTEXT_NAME = 'MT_CreateGuideCtx'
GUIDE_GROUP = 'MT_HairGuides_GRP'
PICK_RADIUS_PX = 15
DEFAULT_LENGTH = 5.0
DEFAULT_CVS = 5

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
    """Thêm thẻ Guide và tô đỏ shape của curve."""
    if not cmds.attributeQuery("isHairFlowGuide", node=transform, exists=True):
        cmds.addAttr(transform, longName="isHairFlowGuide", attributeType='bool')
    cmds.setAttr(transform + ".isHairFlowGuide", True)

    shapes = cmds.listRelatives(transform, shapes=True, type='nurbsCurve', fullPath=True) or []
    for shape in shapes:
        cmds.setAttr(shape + ".overrideEnabled", 1)
        cmds.setAttr(shape + ".overrideRGBColors", 1)
        cmds.setAttr(shape + ".overrideColorRGB", 1.0, 0.0, 0.0)
        try:
            # Bản Maya cũ không có attr lineWidth
            cmds.setAttr(shape + '.lineWidth', 2)
        except Exception:
            pass


def get_guide_settings():
    """Đọc độ dài và số CV của Guide từ giao diện, không có giao diện thì dùng mặc định."""
    length = DEFAULT_LENGTH
    cvs = DEFAULT_CVS
    if cmds.floatSliderGrp('mt_guide_len', exists=True):
        length = cmds.floatSliderGrp('mt_guide_len', q=True, v=True)
    if cmds.intSliderGrp('mt_guide_cvs', exists=True):
        cvs = cmds.intSliderGrp('mt_guide_cvs', q=True, v=True)
    return max(length, 0.001), max(int(cvs), 2)


def _get_mesh_fn():
    """Tạo MFnMesh từ Proxy Mesh hiện tại, không có Proxy thì trả về None."""
    getter = _state.get('get_proxy_mesh')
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
    length, cvs = get_guide_settings()
    points = _build_straight_points(root, normal, length, cvs)
    crv = cmds.curve(d=3 if cvs >= 4 else 1, p=points, name='hairGuide#')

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
        name=CONTEXT_NAME,
    )
    cmds.setToolTo(CONTEXT_NAME)
    try:
        cmds.inViewMessage(
            assistMessage=u"Click lên Proxy để cắm Guide - kéo để dời - Ctrl+Click để xoá - Q để thoát",
            position='topCenter',
            fade=True,
        )
    except Exception:
        pass
