# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import maya.cmds as cmds
import maya.api.OpenMaya as om2
import math
import random
import sys
from SourceCode.Logic import MT_FlipCurves
if sys.version_info[0] < 3:
    reload(MT_FlipCurves)
else:
    __import__('importlib').reload(MT_FlipCurves)
# Reload theo thứ tự phụ thuộc: guide_tool dùng guide_display, guide_grab dùng cả hai,
# guide_tool_settings dùng cả ba
from SourceCode.Logic import guide_display
from SourceCode.Logic import guide_tool
from SourceCode.Logic import guide_grab
from SourceCode.Logic import guide_tool_settings
from SourceCode.Logic import hair_generate
from SourceCode.Logic import curve_duplicate
from SourceCode.Logic import curve_groom
from SourceCode.Logic import hair_fit
if sys.version_info[0] < 3:
    reload(guide_display)
    reload(guide_tool)
    reload(guide_grab)
    reload(guide_tool_settings)
    reload(hair_generate)
    reload(curve_duplicate)
    reload(curve_groom)
else:
    __import__('importlib').reload(guide_display)
    __import__('importlib').reload(guide_tool)
    __import__('importlib').reload(guide_grab)
    __import__('importlib').reload(guide_tool_settings)
    __import__('importlib').reload(hair_generate)
    __import__('importlib').reload(curve_duplicate)
    __import__('importlib').reload(curve_groom)

# ==========================================
# CÁC HÀM TOÁN HỌC & TIỆN ÍCH BỔ TRỢ
# ==========================================
def get_safe_orthogonal(tangent, normal):
    vec = tangent - (tangent * normal) * normal
    if vec.length() < 1e-4:
        fallback = om2.MVector(1, 0, 0)
        if abs(normal * fallback) > 0.99: 
            fallback = om2.MVector(0, 1, 0)
        vec = fallback - (fallback * normal) * normal
    return vec.normal()

def _iter_next(iterator):
    """Gọi next() cho iterator của API 2.0.
    Maya 2018 bắt buộc truyền một tham số (next(None)), Maya 2019 trở lên thì không nhận tham số nào."""
    try:
        iterator.next()
    except TypeError:
        iterator.next(None)

def get_proxy_mesh():
    proxy_list = cmds.ls('*.isHairCardProxy', objectsOnly=True)
    if not proxy_list:
        cmds.warning(u"Chưa có Proxy Mesh! Hãy chọn Mesh và bấm Set Proxy.")
        return None
    # Bỏ shape intermediate (shape gốc ẩn của mesh còn history), nếu không sẽ bắn tia
    # và snap vào shape không hiện trên viewport
    shapes = cmds.listRelatives(proxy_list[0], allDescendents=True, type='mesh',
                                fullPath=True, noIntermediate=True)
    return shapes[0] if shapes else None


# --- Helper cho hàm Voronoi Relax ---
def build_spatial_grid(points, cell_size):
    grid = {}
    for i, p in enumerate(points):
        cx, cy, cz = int(p.x/cell_size), int(p.y/cell_size), int(p.z/cell_size)
        if (cx,cy,cz) not in grid: grid[(cx,cy,cz)] = []
        grid[(cx,cy,cz)].append(i)
    return grid

def get_neighbors(p, points, grid, cell_size, radius):
    neighbors = []
    cx, cy, cz = int(p.x/cell_size), int(p.y/cell_size), int(p.z/cell_size)
    for dx in [-1, 0, 1]:
        for dy in [-1, 0, 1]:
            for dz in [-1, 0, 1]:
                cell = (cx+dx, cy+dy, cz+dz)
                if cell in grid:
                    for idx in grid[cell]:
                        if points[idx].distanceTo(p) <= radius:
                            neighbors.append(idx)
    return neighbors

# ==========================================
# CÁC HÀM TÍNH NĂNG CHÍNH
# ==========================================
def set_proxy(update_ui=None):
    sel = cmds.ls(selection=True, type='transform')
    if not sel: 
        return cmds.warning(u"Hãy chọn Mesh để làm Proxy.")
    
    old_proxies = cmds.ls('*.isHairCardProxy', objectsOnly=True)
    for obj in old_proxies:
        cmds.deleteAttr(obj + ".isHairCardProxy")
        
    if not cmds.attributeQuery("isHairCardProxy", node=sel[0], exists=True):
        cmds.addAttr(sel[0], longName="isHairCardProxy", attributeType='bool')
    cmds.setAttr(sel[0] + ".isHairCardProxy", True)
    
    if update_ui:
        update_ui()
    om2.MGlobal.displayInfo(u"Đã thiết lập {} làm Proxy Mesh.".format(sel[0]))

def clear_proxy(update_ui=None):
    # Quét toàn bộ scene để tìm các object đang được gắn thẻ Proxy
    proxies = cmds.ls('*.isHairCardProxy', objectsOnly=True)
    
    if not proxies:
        return om2.MGlobal.displayInfo(u"Hiện không có Proxy Mesh nào được thiết lập.")
        
    count = 0
    for obj in proxies:
        try:
            cmds.deleteAttr(obj + ".isHairCardProxy")
            count += 1
        except Exception:
            pass
            
    # Cập nhật lại giao diện (ô textField sẽ tự động trống)
    if update_ui:
        update_ui()
    
    om2.MGlobal.displayInfo(u"Đã gỡ bỏ Proxy Mesh thành công.")

def snap_curve():
    proxy_shape = get_proxy_mesh()
    if not proxy_shape: return
    
    raw_sel = cmds.ls(selection=True, long=True)
    if not raw_sel: return cmds.warning(u"Hãy chọn Curve hoặc các CVs để Snap.")
    
    valid_pairs = []
    for item in raw_sel:
        base_node = item.split(".")[0]
        transform_node = None
        shape_node = None
        
        if cmds.nodeType(base_node) == 'nurbsCurve':
            shape_node = base_node
            parents = cmds.listRelatives(base_node, parent=True, fullPath=True)
            if parents: transform_node = parents[0]
        else:
            shapes = cmds.listRelatives(base_node, shapes=True, type='nurbsCurve', fullPath=True)
            if shapes:
                transform_node = base_node
                shape_node = shapes[0]
                
        if transform_node and shape_node:
            valid_pairs.append((transform_node, shape_node))
            
    processed = set()
    unique_pairs = []
    for t_node, s_node in valid_pairs:
        if t_node not in processed:
            processed.add(t_node)
            unique_pairs.append((t_node, s_node))
            
    if not unique_pairs: return cmds.warning(u"Không tìm thấy NURBS Curve hợp lệ từ vùng chọn.")

    mesh_fn = om2.MFnMesh(om2.MSelectionList().add(proxy_shape).getDagPath(0))
    
    for trs, shp in unique_pairs:
        cvs = cmds.ls("{}.cv[*]".format(shp), flatten=True)
        if not cvs: continue
        
        pt0 = om2.MPoint(cmds.xform(cvs[0], query=True, worldSpace=True, translation=True))
        cp, _ = mesh_fn.getClosestPoint(pt0, om2.MSpace.kWorld)
        delta = om2.MVector(cp) - om2.MVector(pt0)
        
        for cv in cvs: cmds.xform(cv, translation=(delta.x, delta.y, delta.z), relative=True, worldSpace=True)
            
        new_pt0 = cmds.xform("{}.cv[0]".format(shp), query=True, worldSpace=True, translation=True)
        cmds.xform(trs, pivots=(new_pt0[0], new_pt0[1], new_pt0[2]), worldSpace=True)
        
    om2.MGlobal.displayInfo(u"Đã Snap toàn bộ Curve xuống Proxy cho {} curve(s).".format(len(unique_pairs)))

def snap_cv0():
    proxy_shape = get_proxy_mesh()
    if not proxy_shape: return
    
    raw_sel = cmds.ls(selection=True, long=True)
    if not raw_sel: return cmds.warning(u"Hãy chọn Curve hoặc các CVs để Snap.")
    
    valid_pairs = []
    for item in raw_sel:
        base_node = item.split(".")[0]
        transform_node = None
        shape_node = None
        
        if cmds.nodeType(base_node) == 'nurbsCurve':
            shape_node = base_node
            parents = cmds.listRelatives(base_node, parent=True, fullPath=True)
            if parents: transform_node = parents[0]
        else:
            shapes = cmds.listRelatives(base_node, shapes=True, type='nurbsCurve', fullPath=True)
            if shapes:
                transform_node = base_node
                shape_node = shapes[0]
                
        if transform_node and shape_node:
            valid_pairs.append((transform_node, shape_node))
            
    processed = set()
    unique_pairs = []
    for t_node, s_node in valid_pairs:
        if t_node not in processed:
            processed.add(t_node)
            unique_pairs.append((t_node, s_node))
            
    if not unique_pairs: return cmds.warning(u"Không tìm thấy NURBS Curve hợp lệ từ vùng chọn.")

    mesh_fn = om2.MFnMesh(om2.MSelectionList().add(proxy_shape).getDagPath(0))
    
    for trs, shp in unique_pairs:
        cv0_name = "{}.cv[0]".format(shp)
        if not cmds.objExists(cv0_name): continue
        
        pt0 = om2.MPoint(cmds.xform(cv0_name, query=True, worldSpace=True, translation=True))
        cp, _ = mesh_fn.getClosestPoint(pt0, om2.MSpace.kWorld)
        delta = om2.MVector(cp) - om2.MVector(pt0)
        
        cmds.xform(cv0_name, translation=(delta.x, delta.y, delta.z), relative=True, worldSpace=True)
        new_pt0 = cmds.xform(cv0_name, query=True, worldSpace=True, translation=True)
        cmds.xform(trs, pivots=(new_pt0[0], new_pt0[1], new_pt0[2]), worldSpace=True)
        
    om2.MGlobal.displayInfo(u"Đã Snap điểm gốc cho {} curve(s).".format(len(unique_pairs)))

def _ensure_guide_edit_mode():
    """Tạo hoặc đặt Guide mới thì tự bật chế độ Guide (đang tắt thì Guide mới không chọn được)."""
    if not guide_display.editing_guides():
        guide_display.set_edit_guides(True)
        om2.MGlobal.displayInfo(u"Đã bật chế độ Guide.")

def set_guides():
    raw_sel = cmds.ls(selection=True, long=True)
    if not raw_sel: return cmds.warning(u"Hãy chọn các curve làm Guide.")
    count = 0
    all_nodes = cmds.listRelatives(raw_sel, allDescendents=True, fullPath=True) or []
    all_nodes.extend(raw_sel)
    for obj in all_nodes:
        if cmds.nodeType(obj) == 'nurbsCurve':
            parent = cmds.listRelatives(obj, parent=True, fullPath=True)[0]
            guide_tool.mark_as_guide(parent)
            count += 1
    # Bật chế độ Guide sau khi đánh dấu: bật trước thì curve đang chọn bị khoá và bỏ chọn
    _ensure_guide_edit_mode()
    om2.MGlobal.displayInfo(u"Đã thiết lập {} Guides.".format(count))

def create_guide():
    _ensure_guide_edit_mode()
    # Bảng Tool Settings riêng (double-click ô tool trên Toolbox). Cài trước khi đổi tool
    # vì lúc đổi tool Maya tự gọi defaultToolValues nếu Tool Settings đang mở
    guide_tool_settings.install()
    guide_tool.start_tool(get_proxy_mesh)

def grab_guide():
    # Không đổi chế độ Guide: bật thì uốn Guide, tắt thì uốn Curve thường
    guide_tool_settings.install()
    guide_grab.start_tool(get_proxy_mesh)

def duplicate_curves():
    """Duplicate các curve đang chọn, giữ thuộc tính: Guide vẫn là Guide, Curve Generate
    vẫn bám Guide (code ở curve_duplicate.py)."""
    copies, guides, follows, plains = curve_duplicate.duplicate_curves()
    if not copies:
        return cmds.warning(u"Hãy chọn Guide (Guide Mode ON) hoặc Curve (Guide Mode OFF) để duplicate.")
    parts = []
    if guides: parts.append(u"{} Guide".format(guides))
    if follows: parts.append(u"{} Curve bám Guide".format(follows))
    if plains: parts.append(u"{} Curve".format(plains))
    text = u"Đã duplicate " + u", ".join(parts) + u" (nằm đúng chỗ curve gốc, đang được chọn)"
    om2.MGlobal.displayInfo(text)
    try:
        cmds.inViewMessage(assistMessage=text, position='midCenter', fade=True, fadeStayTime=1500)
    except (RuntimeError, TypeError):
        pass

def change_grab_radius(value, source='mt_grab_radius'):
    value = guide_grab.set_radius(value)
    guide_display.sync_controls('grabRadius', value, skip=(source,))

def change_grab_select_radius(value, source='mt_grab_select_radius'):
    value = guide_grab.set_radius(value, select=True)
    guide_display.sync_controls('grabSelectRadius', value, skip=(source,))

def change_grab_smooth(value, source='mt_grab_smooth'):
    value = guide_grab.set_smooth(value)
    guide_display.sync_controls('grabSmooth', value, skip=(source,))

def is_rebuilding_guides():
    return guide_tool.is_rebuilding()

def set_grab_option(key, state, source=None):
    """key: 'grabKeepLength' hoặc 'grabCollide'. source: ô vừa bấm (không cần sửa lại)."""
    guide_display.set_setting(key, int(bool(state)))
    guide_display.sync_controls(key, bool(state), skip=(source,))

def set_guide_edit_mode(state):
    # Tắt chế độ Guide thì thoát luôn Create Guide. Grab vẫn giữ, chỉ đổi đối tượng:
    # bật chế độ Guide thì uốn Guide, tắt thì uốn Curve thường
    if not state:
        if guide_tool.exit_tool():
            om2.MGlobal.displayInfo(u"Đã thoát Create Guide.")
    guide_display.set_edit_guides(state)
    if guide_grab.is_tool_active():
        guide_grab.show_target_message()

def change_curve_color(color):
    guide_display.change_curve_color(color)

def change_curve_width(value):
    guide_display.change_curve_width(value)

def set_curve_style(state):
    guide_display.set_curve_style(state)

def set_curve_show_dots(state):
    guide_display.set_curve_show_dots(state)

def change_curve_dot_setting(key, value):
    guide_display.change_curve_dot_setting(key, value)

def guide_edit_mode():
    return guide_display.editing_guides()

def guide_mode_enabled():
    """Có dùng Guide Mode không (đang tạm bỏ thì Guide và Curve cùng chọn được)."""
    return guide_display.guide_mode_enabled()

def rebuild_guides_drag(value):
    guide_tool.rebuild_drag(value)

def rebuild_guides_change(value):
    guide_tool.rebuild_change(value)

def selected_curve_cv_count():
    """Số CV của curve chọn sau cùng (Guide khi bật Guide Mode, Curve thường khi tắt);
    không chọn curve nào hoặc đang kéo rebuild thì None."""
    if guide_tool.is_rebuilding():
        return None
    curve = guide_tool.last_selected_curve()
    return guide_tool.cv_count(curve) if curve else None

def change_guide_width(value):
    guide_display.change_width(value)

def change_guide_dot_size(value):
    guide_display.change_dot_size(value)

def change_guide_dot_color(color):
    guide_display.change_dot_color(color)

def change_guide_dot_sel_color(color):
    guide_display.change_dot_sel_color(color)

def change_guide_color(color):
    guide_display.change_guide_color(color)

def set_guide_show_dots(state):
    guide_display.set_show_dots(state)

def get_guide_display_setting(key):
    return guide_display.get_setting(key)

def start_guide_display():
    guide_display.start()
    # Nạp sẵn plugin Curve bám Guide (kèm autoload) để mở scene có Curve đã Generate là chạy
    try:
        hair_generate.load_follow_plugin()
    except RuntimeError as e:
        cmds.warning(u"{}".format(e))

def clear_guides():
    for g in cmds.ls('*.isHairFlowGuide', objectsOnly=True):
        shapes = cmds.listRelatives(g, shapes=True, type='nurbsCurve', fullPath=True)
        if shapes:
            # Guide đang bị ẩn (Guide Mode tắt) thì hiện lại, nếu không lúc áp kiểu Curve
            # thường bật overrideEnabled lên thì curve vẫn bị ẩn
            for attr, value in (("overrideVisibility", 1), ("overrideDisplayType", 0)):
                if cmds.getAttr(shapes[0] + "." + attr, settable=True):
                    cmds.setAttr(shapes[0] + "." + attr, value)
            cmds.setAttr(shapes[0] + ".overrideEnabled", 0)
            # Bỏ màu RGB của Guide, nếu không curve bị khoá rồi mở khoá sẽ hiện lại màu Guide
            if cmds.attributeQuery("overrideRGBColors", node=shapes[0], exists=True):
                cmds.setAttr(shapes[0] + ".overrideRGBColors", 0)
            # Trả độ dày đường về mặc định (-1: theo thiết lập chung của Maya)
            if cmds.attributeQuery("lineWidth", node=shapes[0], exists=True):
                cmds.setAttr(shapes[0] + ".lineWidth", -1)
        cmds.deleteAttr(g + ".isHairFlowGuide")
    # Guide vừa bỏ thẻ thành curve thường: áp kiểu hiển thị Curve, chế độ Guide đang bật
    # thì khoá luôn
    guide_display.apply_curve_style()
    guide_display.apply_curve_lock()
    guide_display.update()
    om2.MGlobal.displayInfo(u"Đã xoá Guides.")

def distribute_curves(iterations=15):
    """Giãn đều gốc các Curve đang chọn trên Proxy, nhận mọi loại Curve (curve_groom.pick())."""
    proxy_shape = get_proxy_mesh()
    if not proxy_shape: return
    
    curves = curve_groom.pick()
    num_curves = len(curves)
    if num_curves < 3: return cmds.warning(u"Hãy chọn ít nhất 3 curve để giãn cách.")

    sel_list = om2.MSelectionList()
    sel_list.add(proxy_shape)
    mesh_fn = om2.MFnMesh(sel_list.getDagPath(0))

    roots = [om2.MPoint(cmds.xform("{}.cv[0]".format(c), q=True, ws=True, t=True)) for c in curves]

    avg_spacing = 0.0
    for p in roots:
        dists = [p.distanceTo(roots[j]) for j in range(num_curves) if roots[j] != p]
        dists.sort()
        avg_spacing += sum(dists[:4]) / 4.0 if dists else 0.0
    avg_spacing /= num_curves

    cell_size = avg_spacing * 3.0
    root_grid = build_spatial_grid(roots, cell_size)

    raw_samples = []
    visited_voxels = set()
    sample_res = avg_spacing * 0.35 

    for p in roots:
        normal, _ = mesh_fn.getClosestNormal(p, om2.MSpace.kWorld)
        N = om2.MVector(normal).normal()
        up = om2.MVector(0, 1, 0)
        if abs(N * up) > 0.99: up = om2.MVector(1, 0, 0)
        tx = (up ^ N).normal()
        ty = (N ^ tx).normal()
        
        steps = [-1.5, -1.0, -0.5, 0, 0.5, 1.0, 1.5]
        for dx in steps:
            for dy in steps:
                test_p = p + tx*(dx*avg_spacing) + ty*(dy*avg_spacing)
                cp, _ = mesh_fn.getClosestPoint(om2.MPoint(test_p), om2.MSpace.kWorld)
                
                vx, vy, vz = int(cp.x/sample_res), int(cp.y/sample_res), int(cp.z/sample_res)
                if (vx, vy, vz) not in visited_voxels:
                    visited_voxels.add((vx, vy, vz))
                    raw_samples.append(om2.MPoint(cp))

    valid_samples = []
    for S in raw_samples:
        neighbors = get_neighbors(S, roots, root_grid, cell_size, avg_spacing * 2.5)
        if len(neighbors) < 3: continue
        
        normal, _ = mesh_fn.getClosestNormal(S, om2.MSpace.kWorld)
        N = om2.MVector(normal).normal()
        up = om2.MVector(0, 1, 0)
        if abs(N * up) > 0.99: up = om2.MVector(1, 0, 0)
        tx = (up ^ N).normal()
        ty = (N ^ tx).normal()
        
        angles = []
        for n_idx in neighbors:
            v = om2.MVector(roots[n_idx]) - om2.MVector(S)
            angles.append(math.atan2(v * ty, v * tx))
        
        angles.sort()
        max_gap = 2 * math.pi - (angles[-1] - angles[0])
        for k in range(1, len(angles)):
            gap = angles[k] - angles[k-1]
            if gap > max_gap: max_gap = gap
            
        if max_gap <= math.radians(170): 
            valid_samples.append(S)

    is_boundary = [False] * num_curves
    for i, root in enumerate(roots):
        neighbors = get_neighbors(root, roots, root_grid, cell_size, avg_spacing * 2.5)
        if len(neighbors) < 3:
            is_boundary[i] = True
            continue
        
        normal, _ = mesh_fn.getClosestNormal(root, om2.MSpace.kWorld)
        N = om2.MVector(normal).normal()
        up = om2.MVector(0, 1, 0)
        if abs(N * up) > 0.99: up = om2.MVector(1, 0, 0)
        tx = (up ^ N).normal()
        ty = (N ^ tx).normal()
        
        angles = []
        for n_idx in neighbors:
            if n_idx == i: continue
            v = om2.MVector(roots[n_idx]) - om2.MVector(root)
            angles.append(math.atan2(v * ty, v * tx))
            
        angles.sort()
        max_gap = 2 * math.pi - (angles[-1] - angles[0])
        for k in range(1, len(angles)):
            gap = angles[k] - angles[k-1]
            if gap > max_gap: max_gap = gap
            
        if max_gap > math.radians(150):
            is_boundary[i] = True

    for _ in range(iterations):
        root_grid = build_spatial_grid(roots, cell_size)
        centroids = {i: om2.MVector(0,0,0) for i in range(num_curves)}
        counts = {i: 0 for i in range(num_curves)}
        
        for S in valid_samples:
            neighbors = get_neighbors(S, roots, root_grid, cell_size, avg_spacing * 3.0)
            if not neighbors: continue
            
            min_d, closest_i = float('inf'), -1
            for n_idx in neighbors:
                d = S.distanceTo(roots[n_idx])
                if d < min_d:
                    min_d, closest_i = d, n_idx
            
            if closest_i != -1:
                centroids[closest_i] += om2.MVector(S)
                counts[closest_i] += 1
                
        for i in range(num_curves):
            if not is_boundary[i] and counts[i] > 0:
                avg_p = centroids[i] / counts[i]
                cp, _ = mesh_fn.getClosestPoint(om2.MPoint(avg_p), om2.MSpace.kWorld)
                roots[i] = om2.MPoint(cp)

    cmds.undoInfo(openChunk=True, chunkName='MT_DistributeCurves')
    try:
        for i, crv in enumerate(curves):
            if not is_boundary[i]:
                orig_pos = om2.MPoint(cmds.xform("{}.cv[0]".format(crv), q=True, ws=True, t=True))
                delta = om2.MVector(roots[i]) - om2.MVector(orig_pos)
                if delta.length() > 0.0001:
                    cmds.xform(crv, translation=(delta.x, delta.y, delta.z), relative=True, worldSpace=True)
        cmds.select(curves)
    finally:
        cmds.undoInfo(closeChunk=True)
    om2.MGlobal.displayInfo(u"Đã phân bổ đồng đều các đường Curve")

def randomize_curves(rot_intensity=0.5, move_radius=0.1):
    """Xoay, dời ngẫu nhiên các Curve đang chọn, nhận mọi loại Curve. Cả lần chạy là một bước undo."""
    cmds.undoInfo(openChunk=True, chunkName='MT_RandomizeCurves')
    try:
        _randomize_curves(rot_intensity, move_radius)
    finally:
        cmds.undoInfo(closeChunk=True)

def _randomize_curves(rot_intensity, move_radius):
    proxy_shape = get_proxy_mesh()
    if not proxy_shape: return
    
    curves = curve_groom.pick()
    if not curves: return cmds.warning(u"Hãy chọn Curves để Randomize.")
    
    mesh_fn = om2.MFnMesh(om2.MSelectionList().add(proxy_shape).getDagPath(0))
    
    max_yaw = 40.0 * rot_intensity
    max_pitch = 20.0 * rot_intensity
    
    for crv in curves:
        cvs = cmds.ls("{}.cv[*]".format(crv), flatten=True)
        if len(cvs) < 2: continue
        
        pt0 = om2.MPoint(cmds.xform(cvs[0], query=True, worldSpace=True, translation=True))
        normal, _ = mesh_fn.getClosestNormal(pt0, om2.MSpace.kWorld)
        N = om2.MVector(normal).normal()
        
        if move_radius > 0.001:
            up = om2.MVector(0, 1, 0)
            if abs(N * up) > 0.99: up = om2.MVector(1, 0, 0)
            tx = (up ^ N).normal()
            ty = (N ^ tx).normal()
            
            r = random.uniform(0, move_radius)
            theta = random.uniform(0, 2 * math.pi)
            offset = tx * (r * math.cos(theta)) + ty * (r * math.sin(theta))
            test_p = pt0 + offset
            
            cp, _ = mesh_fn.getClosestPoint(om2.MPoint(test_p), om2.MSpace.kWorld)
            delta_move = om2.MVector(cp) - om2.MVector(pt0)
            
            for cv in cvs:
                cmds.xform(cv, translation=(delta_move.x, delta_move.y, delta_move.z), relative=True, worldSpace=True)
                
            pt0 = om2.MPoint(cmds.xform(cvs[0], query=True, worldSpace=True, translation=True))
            normal, _ = mesh_fn.getClosestNormal(pt0, om2.MSpace.kWorld)
            N = om2.MVector(normal).normal()

        if rot_intensity > 0.001:
            yaw = math.radians(random.uniform(-max_yaw, max_yaw))
            pitch = math.radians(random.uniform(-max_pitch, max_pitch))
            
            v_sum = om2.MVector(0,0,0)
            for i in range(1, len(cvs)):
                v_sum += om2.MVector(cmds.xform(cvs[i], q=True, ws=True, t=True)) - om2.MVector(pt0)
                
            cur_dir = (v_sum / (len(cvs)-1)).normal()
            
            right = get_safe_orthogonal(cur_dir, N)
            quat = om2.MQuaternion(pitch, right) * om2.MQuaternion(yaw, N)
            
            for i in range(1, len(cvs)):
                v = (om2.MVector(cmds.xform(cvs[i], q=True, ws=True, t=True)) - om2.MVector(pt0)).rotateBy(quat)
                cmds.xform(cvs[i], worldSpace=True, translation=(pt0.x+v.x, pt0.y+v.y, pt0.z+v.z))
                
        # --- BỔ SUNG: CẬP NHẬT PIVOT ---
        # Sau khi hoàn tất cả lệnh Move và Rotate, lấy lại vị trí cuối cùng của cv[0]
        final_pt0 = cmds.xform(cvs[0], query=True, worldSpace=True, translation=True)
        # Gắn Pivot của Transform node về toạ độ của final_pt0
        cmds.xform(crv, pivots=(final_pt0[0], final_pt0[1], final_pt0[2]), worldSpace=True)
                
    om2.MGlobal.displayInfo(u"Đã Random Transform Curves (Move: {}, Rot: {})".format(move_radius, rot_intensity))

# ---- Density Mask và Generate Curves (code ở hair_generate.py) ----
def _mask_proxy():
    """Shape của Proxy để tô Mask, chưa Set Proxy thì cảnh báo và trả về None."""
    return get_proxy_mesh()

def paint_density_mask():
    shape = _mask_proxy()
    if not shape: return
    hair_generate.paint_mask(shape)
    om2.MGlobal.displayInfo(u"Tô Density Mask: Value 1 (trắng) sinh nhiều Curve, 0 (đen) không sinh. "
                            u"Cần đổi Value, Radius, Flood thì mở Tool Settings (nhấp đúp icon tool trên Toolbox).")

def _refresh_mask_display():
    """Đang mở Paint Attributes Tool thì vẽ lại màu Mask sau khi sửa bằng nút."""
    ctx = cmds.currentCtx()
    if cmds.artAttrCtx(ctx, exists=True):
        cmds.setToolTo(ctx)
    cmds.refresh()

def fill_density_mask(value):
    shape = _mask_proxy()
    if not shape: return
    hair_generate.fill_mask(shape, value)
    _refresh_mask_display()

def invert_density_mask():
    shape = _mask_proxy()
    if not shape: return
    hair_generate.invert_mask(shape)
    _refresh_mask_display()

def smooth_density_mask():
    shape = _mask_proxy()
    if not shape: return
    hair_generate.smooth_mask(shape)
    _refresh_mask_display()

def delete_density_mask():
    shape = _mask_proxy()
    if not shape: return
    if not hair_generate.has_mask(shape):
        return om2.MGlobal.displayInfo(u"Proxy chưa có Density Mask.")
    answer = cmds.confirmDialog(title="Delete Mask", message=u"Xoá Density Mask đã tô trên Proxy?",
                                button=["Delete", "Cancel"], defaultButton="Cancel",
                                cancelButton="Cancel", dismissString="Cancel")
    if answer != "Delete": return
    if cmds.artAttrCtx(cmds.currentCtx(), exists=True):
        cmds.setToolTo('selectSuperContext')
    hair_generate.delete_mask(shape)
    om2.MGlobal.displayInfo(u"Đã xoá Density Mask.")

def import_density_mask(path=None):
    shape = _mask_proxy()
    if not shape: return
    if not path:
        files = cmds.fileDialog2(fileMode=1, caption="Import Density Mask (greyscale)",
                                 fileFilter="Images (*.png *.jpg *.jpeg *.tif *.tiff *.exr *.tga *.bmp *.iff);;All Files (*.*)")
        if not files: return
        path = files[0]
    try:
        count = hair_generate.import_mask_image(shape, path)
    except RuntimeError as e:
        return cmds.warning(u"{}".format(e))
    _refresh_mask_display()
    om2.MGlobal.displayInfo(u"Đã nhập ảnh vào Density Mask ({} đỉnh). Có thể bấm Paint Mask để tô thêm.".format(count))

def export_density_mask(path=None, size=None):
    """Xuất Density Mask ra ảnh greyscale theo UV của Proxy (nhập lại được bằng Mask Tools > Import Mask)."""
    shape = _mask_proxy()
    if not shape: return
    if not hair_generate.has_mask(shape):
        return cmds.warning(u"Proxy chưa có Density Mask để xuất. Bấm Paint Mask hoặc Mask Tools > Import Mask trước.")
    if not path:
        files = cmds.fileDialog2(fileMode=0, caption="Export Density Mask (greyscale)",
                                 fileFilter="TIFF (*.tif);;JPEG (*.jpg);;Maya IFF (*.iff)")
        if not files: return
        path = files[0]
    if size is None:
        answer = cmds.confirmDialog(title="Export Mask", message=u"Kích thước ảnh (số điểm ảnh mỗi cạnh):",
                                    button=["1024", "2048", "4096", "Huỷ"], defaultButton="2048",
                                    cancelButton="Huỷ", dismissString="Huỷ")
        if answer not in ("1024", "2048", "4096"): return
        size = int(answer)
    try:
        path = hair_generate.export_mask_image(shape, path, size)
    except RuntimeError as e:
        return cmds.warning(u"{}".format(e))
    om2.MGlobal.displayInfo(u"Đã xuất Density Mask ra ảnh {0}x{0}: {1}".format(size, path))

def generate_curves(count=None, cvs=None, length_random=None):
    """Sinh Curve theo Density Mask và Guide. Bỏ trống tham số thì dùng thiết lập đã lưu."""
    shape = get_proxy_mesh()
    if not shape: return
    if count is None: count = guide_display.get_setting('genCount')
    # Số CV dùng chung ô CVs (cũng là số CV của Guide cắm mới)
    if cvs is None: cvs = guide_display.get_setting('guideCVs')
    if length_random is None: length_random = guide_display.get_setting('genLengthRandom')
    try:
        # Chế độ Guide bật thì Curve thường bị khoá, không chọn Curve mới
        group, curves, replaced = hair_generate.generate(
            shape, count, cvs, length_random / 100.0,
            select=not guide_display.editing_guides(),
            style=hair_generate.style_from_settings())
    except hair_generate.MaskMissing:
        return _warn_mask_missing()
    except RuntimeError as e:
        return cmds.warning(u"{}".format(e))
    if curves:
        note = u" (thay {} Curve xem thử cũ)".format(replaced) if replaced else u""
        om2.MGlobal.displayInfo(u"Đã sinh {} Curve xem thử vào {}{}. Bấm Apply để giữ lại.".format(
            len(curves), group, note))

def _warn_mask_missing():
    """Generate khi chưa có Mask: báo rõ đây là lần Generate mới, mời tô Mask."""
    message = (u"Chưa có Density Mask trên Proxy.\n\n"
               u"Mỗi lần Apply xong, Mask được xoá để bắt đầu một lần Generate mới\n"
               u"(tránh Generate lại sinh thêm Curve thừa chồng lên Curve đã Apply).\n\n"
               u"Hãy tô Mask (Paint Mask hoặc Mask Tools > Import Mask) vùng cần sinh Curve trước khi Generate.")
    cmds.warning(u"Chưa có Density Mask: hãy tô Mask trước khi Generate.")
    if cmds.about(batch=True):
        return
    answer = cmds.confirmDialog(title=u"Generate Curves", message=message, icon='warning',
                                button=[u"Paint Mask", u"Cancel"], defaultButton=u"Paint Mask",
                                cancelButton=u"Cancel", dismissString=u"Cancel")
    if answer == u"Paint Mask":
        paint_density_mask()

def apply_generated_curves():
    """Giữ hẳn các Curve đang xem thử và xoá Density Mask."""
    groups, count = hair_generate.apply_preview(get_proxy_mesh())
    if not groups:
        return cmds.warning(u"Chưa có Curve nào đang chờ Apply: hãy Generate Curves trước.")
    text = u"Đã Apply {} Curve vào {}. Density Mask đã được xoá, lần Generate sau cần tô Mask mới.".format(
        count, u", ".join(cmds.ls(groups)))
    om2.MGlobal.displayInfo(text)
    try:
        cmds.inViewMessage(assistMessage=u"Đã Apply {} Curve - Mask đã xoá".format(count),
                           position='midCenter', fade=True, fadeStayTime=1500)
    except (RuntimeError, TypeError):
        pass

def discard_generated_curves():
    """Xoá các Curve đang xem thử (chưa Apply), giữ nguyên Mask."""
    cmds.undoInfo(openChunk=True, chunkName='MT_DiscardCurves')
    try:
        count = hair_generate.discard_preview()
    finally:
        cmds.undoInfo(closeChunk=True)
    if not count:
        return om2.MGlobal.displayInfo(u"Không có Curve xem thử nào.")
    om2.MGlobal.displayInfo(u"Đã xoá {} Curve xem thử.".format(count))

def rebind_generated_curves():
    """Gắn lại Curve Generate với các Guide hiện có (sau khi thêm, dời gốc hoặc xoá Guide).

    Đang chọn Curve Generate (hoặc group của chúng) thì chỉ gắn lại các lần Generate đó,
    không chọn thì mọi Curve Generate trong scene.
    """
    if not cmds.ls(type=hair_generate.FOLLOW_NODE):
        return cmds.warning(u"Chưa có Curve Generate nào bám Guide trong scene.")
    nodes = hair_generate.selected_follow_nodes() or None
    scope = u"các Curve đang chọn" if nodes else u"mọi Curve Generate"
    edited, changed, guide_count = hair_generate.rebind(nodes)
    if not guide_count:
        return cmds.warning(u"Chưa có Guide nào để gắn Curve vào.")
    if not changed:
        text = u"Rebind ({}): không Curve nào cần đổi Guide.".format(scope)
    else:
        text = u"Rebind ({}): {} Curve gắn lại theo {} Guide.".format(scope, changed, guide_count)
    om2.MGlobal.displayInfo(text)
    try:
        cmds.inViewMessage(assistMessage=text, position='midCenter', fade=True, fadeStayTime=1500)
    except (RuntimeError, TypeError):
        pass

def set_generate_setting(key, value):
    guide_display.set_setting(key, value)

# Ô sóng, xoắn đang kéo: undo chunk đang mở, nơi đang đổi của Curve Generate [(node, chỉ số Curve
# hoặc None)], mảng curveStyles của từng node (đọc một lần khi bắt đầu kéo), lần kéo trên các Curve
# còn lại (curve_groom.Session) và kết quả chia vùng chọn (curve_groom.targets())
_STYLE_DRAG = {'chunk': False, 'targets': None, 'arrays': {}, 'session': None, 'picked': None}

def _style_value(key, value):
    """Trả về (attr trên node, giá trị theo đơn vị của node) của một ô sóng, xoắn, clump.
    Chỉ lưu thiết lập với khoá trong STYLE_SAVED_KEYS (ô tick Giữ độ dài); các ô số không
    lưu để Generate luôn ra Curve thẳng."""
    if key in hair_generate.STYLE_SAVED_KEYS:
        guide_display.set_setting(key, value)
    for k, attr, factor in hair_generate.STYLE_ATTRS:
        if k == key:
            return attr, (bool(value) if factor is None else float(value) * factor)
    raise KeyError(key)

def _begin_style(attr):
    """Bắt đầu một lần kéo: tìm mọi Curve cần đổi (Guide, Curve thường, Curve Generate, Curve của
    GS đang chọn). Không chọn Curve nào thì mọi Curve Generate trong scene."""
    picked = curve_groom.targets()
    _STYLE_DRAG['picked'] = picked
    if picked['follow'] or not (picked['curves'] or picked['skipped']):
        _STYLE_DRAG['targets'] = _style_targets(picked['follow'])
    else:
        _STYLE_DRAG['targets'] = []
    _STYLE_DRAG['session'] = curve_groom.Session(picked['curves'], attr) if picked['curves'] else None
    _STYLE_DRAG['arrays'] = {}

def _open_style_chunk():
    if not _STYLE_DRAG['chunk']:
        cmds.undoInfo(openChunk=True, chunkName=hair_generate.STYLE_CHUNK)
        _STYLE_DRAG['chunk'] = True

def _style_targets(selected):
    """Nơi cần đổi sóng, xoắn, clump của Curve Generate: selected, rỗng thì mọi Curve Generate.
    Bỏ node của plugin cũ (chưa có đủ attr) và báo một lần."""
    targets = []
    old = 0
    for node, indices in hair_generate.style_targets(selected):
        if hair_generate.has_curve_styles(node):
            targets.append((node, indices))
        else:
            old += 1
    if old:
        cmds.warning(u"Bỏ qua {} lần Generate tạo bằng plugin cũ: mở lại scene (hoặc khởi động "
                     u"lại Maya) để dùng sóng, xoắn, clump.".format(old))
    return targets

def _write_style_targets(targets, attr, node_value):
    """Ghi một thông số sóng, xoắn lên mọi nơi đang đổi (dùng lại mảng curveStyles đã đọc)."""
    arrays = _STYLE_DRAG['arrays']
    for node, indices in targets:
        if not cmds.objExists(node):
            continue
        arrays[node] = hair_generate.write_style(node, indices, attr, node_value,
                                                 arrays.get(node))

def curve_style_drag(key, value):
    """Đang kéo ô sóng, xoắn: đổi dáng ngay (chưa tăng số CV), gom cả lần kéo vào một undo."""
    attr, node_value = _style_value(key, value)
    if _STYLE_DRAG['targets'] is None:
        _begin_style(attr)
    if not _STYLE_DRAG['targets'] and not _STYLE_DRAG['session']:
        return
    _open_style_chunk()
    _write_style_targets(_STYLE_DRAG['targets'], attr, node_value)
    if _STYLE_DRAG['session']:
        _STYLE_DRAG['session'].apply(node_value)

def curve_style_change(key, value):
    """Thả ô sóng, xoắn (hoặc gõ số, bấm ô tick): ghi lần cuối, tăng số CV cho đủ thể hiện
    sóng rồi đóng undo. Đổi mọi loại Curve đang chọn, không chọn thì mọi Curve Generate."""
    attr, node_value = _style_value(key, value)
    result = {'raised': 0, 'short': 0, 'alone': 0}
    try:
        if _STYLE_DRAG['targets'] is None:
            _begin_style(attr)
        targets, session = _STYLE_DRAG['targets'], _STYLE_DRAG['session']
        picked = _STYLE_DRAG['picked']
        if targets or session:
            _open_style_chunk()
            selection = cmds.ls(selection=True, long=True) or []
            if session:
                result = session.finish(node_value)
            _write_style_targets(targets, attr, node_value)
            for node, indices in targets:
                if cmds.objExists(node):
                    result['raised'] += hair_generate.ensure_style_samples(node, indices)
            if result['raised']:
                # Đổi số CV có thể làm mất CV đang chọn: chọn lại như cũ nếu được
                guide_tool._restore_selection(selection, [])
    finally:
        _STYLE_DRAG.update(targets=None, arrays={}, session=None, picked=None)
        if _STYLE_DRAG['chunk']:
            _STYLE_DRAG['chunk'] = False
            cmds.undoInfo(closeChunk=True)
    _report_style(key, picked, bool(targets or session), result)

def _report_style(key, picked, touched, result):
    """Báo kết quả sau khi thả ô: số Curve được tăng CV và những Curve không đổi được, kèm lý do."""
    if result['raised']:
        om2.MGlobal.displayInfo(u"Tăng số CV của {} Curve để thể hiện đủ sóng, xoắn.".format(result['raised']))
    notes = []
    if picked['skipped']:
        notes.append(u"bỏ qua {}".format(hair_fit.skipped_text(picked['skipped'])))
    if picked['drivers']:
        notes.append(u"giữ nguyên {} Guide vì Curve Generate đang chọn cùng đã bám Guide đó (muốn đổi "
                     u"Guide thì chỉ chọn Guide)".format(len(picked['drivers'])))
    if result['short']:
        notes.append(u"{} Curve có history hoặc là Bezier nên không tự tăng số CV, sóng có thể bị gãy "
                     u"(Delete History rồi kéo lại)".format(result['short']))
    if result['alone']:
        notes.append(u"{} Curve chưa chụm được: Clump cần Guide trong scene, hoặc chọn từ 2 Curve "
                     u"(2 Guide) trở lên".format(result['alone']))
    if not touched and not notes and key not in hair_generate.STYLE_SAVED_KEYS:
        notes.append(u"hãy chọn Curve cần chỉnh (Guide, Curve thường, Curve của GS), scene chưa có "
                     u"Curve Generate")
    if notes:
        cmds.warning(u"Groom Modifiers: {}.".format(u"; ".join(notes)))

def curve_style_values():
    """{khoá thiết lập: giá trị} để hiện lên các ô sóng, xoắn, clump: của Curve chọn đầu tiên, loại
    nào cũng được (chọn group Curve Generate thì thông số chung của lần Generate đó). Không chọn thì
    thông số chung của lần Generate mới nhất trong scene, chưa có thì giá trị mặc định (0)."""
    first = curve_groom.first_selected()
    values = None
    if first:
        shape, group = first
        link = hair_generate._follow_link(shape)
        if link:
            node, index = link
            if group or not hair_generate.has_curve_styles(node):
                index = None
            values = hair_generate.settings_from_node(node, index)
        else:
            values = curve_groom.settings(hair_fit._transform(shape))
    else:
        nodes = [n for n in cmds.ls(type=hair_generate.FOLLOW_NODE) or []
                 if hair_generate.has_style_attrs(n)]
        if nodes:
            values = hair_generate.settings_from_node(nodes[-1])
    if values is None:
        values = hair_generate.style_settings()
    return values

ALIGN_CHUNK = 'MT_AlignToGuides'

def _solve_linear(matrix, rhs):
    """Giải hệ phương trình tuyến tính nhỏ matrix * x = rhs (rhs nhiều cột) bằng khử Gauss.
    Trả về None nếu hệ suy biến."""
    n = len(matrix)
    cols = len(rhs[0])
    a = [list(matrix[i]) + list(rhs[i]) for i in range(n)]
    for i in range(n):
        pivot = max(range(i, n), key=lambda r: abs(a[r][i]))
        if abs(a[pivot][i]) < 1e-12:
            return None
        a[i], a[pivot] = a[pivot], a[i]
        for r in range(n):
            if r != i:
                f = a[r][i] / a[i][i]
                for c in range(i, n + cols):
                    a[r][c] -= f * a[i][c]
    return [[a[i][n + c] / a[i][i] for c in range(cols)] for i in range(n)]

def _length_fractions(points):
    """(tỉ lệ độ dài cộng dồn 0..1 tại từng điểm, tổng độ dài) của đường gấp khúc."""
    lengths = [0.0]
    for k in range(1, len(points)):
        lengths.append(lengths[-1] + points[k - 1].distanceTo(points[k]))
    total = lengths[-1]
    if total < 1e-9:
        count = max(len(points) - 1, 1)
        return [k / float(count) for k in range(len(points))], 0.0
    return [l / total for l in lengths], total

def _fit_main_axis(points, ts):
    """Hướng chính (trục) của curve: đường bậc thấp p(t) = gốc + c1.t + c2.t² + c3.t³ khớp
    bình phương tối thiểu với các CV theo tỉ lệ độ dài t.

    Sóng, xoắn từ khoảng một vòng trở lên bị lọc khỏi trục; dáng uốn chung (cong, chữ S)
    vẫn nằm trong trục. Curve ít CV thì hạ bậc cho khỏi suy biến.
    """
    root = points[0]
    degree = max(1, min(3, len(points) - 2))
    matrix = [[sum(t ** (a + b + 2) for t in ts) for b in range(degree)] for a in range(degree)]
    rhs = [[sum((t ** (a + 1)) * (p[c] - root[c]) for t, p in zip(ts, points)) for c in range(3)]
           for a in range(degree)]
    coeffs = _solve_linear(matrix, rhs)
    if coeffs is None:
        return [om2.MPoint(p) for p in points]
    axis = []
    for t in ts:
        v = [0.0, 0.0, 0.0]
        for a in range(degree):
            f = t ** (a + 1)
            for c in range(3):
                v[c] += coeffs[a][c] * f
        axis.append(om2.MPoint(root.x + v[0], root.y + v[1], root.z + v[2]))
    return axis

def _perpendicular(vec, tangent):
    """Thành phần của vec vuông góc với tangent (đã chuẩn hoá), None nếu gần như song song."""
    result = vec - tangent * (vec * tangent)
    if result.length() < 0.1 * max(vec.length(), 1e-9):
        return None
    return result.normal()

def _transport_frames(points, normal):
    """Tiếp tuyến T và hai trục U, V vuông góc tại từng điểm của trục.

    U bắt đầu theo pháp tuyến Proxy tại gốc rồi trượt dọc trục (parallel transport), giống
    node mtHairFollow, nên chi tiết gắn theo hệ trục này không bị lật ở đoạn cong.
    """
    count = len(points)
    tangents = []
    for k in range(count):
        vec = points[min(k + 1, count - 1)] - points[max(k - 1, 0)]
        if vec.length() < 1e-9:
            vec = om2.MVector(tangents[-1]) if tangents else om2.MVector(normal)
        tangents.append(vec.normal())
    u = None
    for candidate in (normal, points[-1] - points[0], om2.MVector(1, 0, 0), om2.MVector(0, 1, 0)):
        u = _perpendicular(om2.MVector(candidate), tangents[0])
        if u is not None:
            break
    us, vs = [], []
    for k in range(count):
        if k:
            u = _perpendicular(u, tangents[k])
            if u is None:
                u = us[-1]
        us.append(u)
        vs.append((tangents[k] ^ u).normal())
    return tangents, us, vs

def _deform_keep_detail(pts, target_mat, target_Y, guide_dists, weights, preserve_len):
    """Uốn hướng chính của curve theo dáng Guide, giữ sóng, xoắn của curve.

    Tách curve thành trục chính (_fit_main_axis) và độ lệch của từng CV so với trục, tính
    trong hệ trục trượt dọc trục. Trục mới lấy dáng trộn từ các Guide gần nhất (dài theo
    Guide, hoặc dài bằng trục cũ khi preserve_len), rồi gắn lại độ lệch theo hệ trục mới.
    Trả về vị trí mới của các CV (CV gốc giữ nguyên).
    """
    ts, _ = _length_fractions(pts)
    axis = _fit_main_axis(pts, ts)
    local = []
    for t in ts:
        vec = om2.MVector(0, 0, 0)
        for (d, gd), w in zip(guide_dists, weights):
            param = gd['fn'].findParamFromLength(gd['fn'].length() * t)
            vec += om2.MVector(gd['fn'].getPointAtParam(param) * gd['inv_mat']) * w
        local.append(vec)
    scale = 1.0
    if preserve_len:
        _, axis_len = _length_fractions(axis)
        _, guide_len = _length_fractions([om2.MPoint(v) for v in local])
        if guide_len > 1e-9:
            scale = axis_len / guide_len
    new_axis = [om2.MPoint(v * scale) * target_mat for v in local]
    old_t, old_u, old_v = _transport_frames(axis, target_Y)
    new_t, new_u, new_v = _transport_frames(new_axis, target_Y)
    result = [om2.MPoint(pts[0])]
    for k in range(1, len(pts)):
        offset = pts[k] - axis[k]
        result.append(new_axis[k]
                      + new_t[k] * (offset * old_t[k])
                      + new_u[k] * (offset * old_u[k])
                      + new_v[k] * (offset * old_v[k]))
    return result

def _rotate_to_direction(cvs, pt0, target_X, target_Y, min_lift):
    """Chỉ xoay cả curve quanh gốc cho hướng trung bình trùng hướng Guide, rồi nâng lên
    tối thiểu min_lift độ so với bề mặt. Giữ nguyên dáng curve."""
    num_cvs = len(cvs)
    pts = [om2.MPoint(cmds.xform(cv, q=True, ws=True, t=True)) for cv in cvs]
    v_sum = om2.MVector(0, 0, 0)
    for i in range(1, num_cvs):
        v_sum += pts[i] - pt0
    current_X = get_safe_orthogonal((v_sum / (num_cvs - 1)).normal(), target_Y)
    align_quat = om2.MQuaternion()
    if target_X.length() > 1e-4 and current_X.length() > 1e-4:
        dot_val = max(min(current_X * target_X, 1.0), -1.0)
        if math.acos(dot_val) > 1e-4:
            align_quat = om2.MQuaternion(math.acos(dot_val), (current_X ^ target_X).normal())
    for i in range(1, num_cvs):
        p = pt0 + (pts[i] - pt0).rotateBy(align_quat)
        cmds.xform(cvs[i], ws=True, t=(p.x, p.y, p.z))

    pts = [om2.MPoint(cmds.xform(cv, q=True, ws=True, t=True)) for cv in cvs]
    v_sum = om2.MVector(0, 0, 0)
    for i in range(1, num_cvs):
        v_sum += pts[i] - pt0
    final_dir = (v_sum / (num_cvs - 1)).normal()
    dot_product = max(min(final_dir * target_Y, 1.0), -1.0)
    if math.asin(dot_product) < math.radians(min_lift):
        axis = final_dir ^ target_Y
        if axis.length() < 1e-5:
            axis = (om2.MVector(1, 0, 0) if abs(target_Y * om2.MVector(1, 0, 0)) < 0.99
                    else om2.MVector(0, 1, 0) ^ target_Y).normal()
        else:
            axis.normalize()
        lift_quat = om2.MQuaternion(math.radians(min_lift) - math.asin(dot_product), axis)
        for i in range(1, num_cvs):
            p = pt0 + (pts[i] - pt0).rotateBy(lift_quat)
            cmds.xform(cvs[i], ws=True, t=(p.x, p.y, p.z))

def _guide_frames(mesh_fn, guides):
    """Dáng và hệ trục gốc của từng Guide. Dáng là bản chép theo toạ độ thế giới, nên Guide đang
    được căn cùng lúc không làm lệch các Curve căn sau nó."""
    result = []
    for guide in guides:
        shape = guide_display.curve_shape(guide)
        if not shape: continue
        fn = om2.MFnNurbsCurve(om2.MSelectionList().add(shape).getDagPath(0))
        data = om2.MFnNurbsCurveData().create()
        g_fn = om2.MFnNurbsCurve()
        g_fn.create(fn.cvPositions(om2.MSpace.kWorld), fn.knots(), fn.degree, fn.form, False, False, data)
        if g_fn.length() < 1e-6: continue
        pt0 = g_fn.getPointAtParam(g_fn.findParamFromLength(0.0))
        tip = g_fn.getPointAtParam(g_fn.findParamFromLength(g_fn.length()))
        normal, _ = mesh_fn.getClosestNormal(pt0, om2.MSpace.kWorld)
        Y_axis = normal.normal()
        X_axis = get_safe_orthogonal((om2.MVector(tip) - om2.MVector(pt0)).normal(), Y_axis)
        Z_axis = (X_axis ^ Y_axis).normal()
        g_matrix = om2.MMatrix([X_axis.x, X_axis.y, X_axis.z, 0.0, Y_axis.x, Y_axis.y, Y_axis.z, 0.0, Z_axis.x, Z_axis.y, Z_axis.z, 0.0, pt0.x, pt0.y, pt0.z, 1.0])
        # Phải giữ data cùng fn, data bị thu hồi thì curve hỏng
        result.append({'node': guide, 'fn': g_fn, 'data': data, 'pt0': pt0, 'tangent': X_axis, 'inv_mat': g_matrix.inverse()})
    return result

def align_and_deform_curves(match_shape=True, preserve_len=False, blend=2.0, min_lift=15.0):
    """Định hướng lại các Curve đang chọn theo các Guide gần gốc nhất, nhận mọi loại Curve.

    match_shape: uốn hướng chính của Curve theo dáng Guide, giữ sóng, xoắn của Curve
    (_deform_keep_detail); tắt thì chỉ xoay cả Curve quanh gốc (_rotate_to_direction).
    preserve_len: trục mới dài bằng trục cũ thay vì dài theo Guide.
    Curve Generate vẫn bám Guide, phần căn thêm được lưu như chỉnh tay. Guide đang chọn thì căn theo
    các Guide không chọn, chọn hết mọi Guide thì mỗi Guide căn theo các Guide còn lại.
    Cả lần chạy là một bước undo.
    """
    curves = curve_groom.pick()
    if not curves: return cmds.warning(u"Không có curve mục tiêu nào được chọn.")
    skipped = {}
    for crv in curves:
        reason = hair_fit._blocked(crv)
        if reason: skipped.setdefault(reason, []).append(crv)
    if skipped:
        cmds.warning(u"Bỏ qua {}.".format(hair_fit.skipped_text(skipped)))
        curves = [c for c in curves if not any(c in nodes for nodes in skipped.values())]
    if not curves: return

    proxy_shape = get_proxy_mesh()
    if not proxy_shape: return
    mesh_fn = om2.MFnMesh(om2.MSelectionList().add(proxy_shape).getDagPath(0))

    guides = guide_display.all_guides()
    if not guides: return cmds.warning(u"Chưa có Guide nào được thiết lập!")
    guide_data = _guide_frames(mesh_fn, [g for g in guides if g not in curves] or guides)
    curves = [c for c in curves if any(gd['node'] != c for gd in guide_data)]
    if not curves: return cmds.warning(u"Không còn Guide nào khác để căn theo.")
    # Guide trước: Curve Generate đổi theo Guide rồi mới tính phần căn thêm của nó
    curves.sort(key=lambda c: not guide_display.guide_transform(c))

    cmds.undoInfo(openChunk=True, chunkName=ALIGN_CHUNK)
    try:
        # Curve có history không Freeze được, và cũng không cần: CV đọc, ghi theo toạ độ thế giới
        free = [c for c in curves if not guide_display.guide_transform(c)
                and not guide_tool._history_source(guide_display.curve_shape(c))]
        try:
            if free: cmds.makeIdentity(free, apply=True, t=1, r=1, s=1, n=0)
        except Exception: pass
        for crv in curves:
            cvs = cmds.ls("{}.cv[*]".format(crv), flatten=True)
            num_cvs = len(cvs)
            if num_cvs < 2: continue
            pt0 = om2.MPoint(cmds.xform(cvs[0], query=True, ws=True, t=True))
            normal, _ = mesh_fn.getClosestNormal(pt0, om2.MSpace.kWorld)
            target_Y = normal.normal()

            guide_dists = sorted([(pt0.distanceTo(gd['pt0']), gd) for gd in guide_data if gd['node'] != crv], key=lambda x: x[0])[:3]
            raw_weights = [1.0 / (math.pow(d, blend) + 1e-5) for d, _ in guide_dists]
            total_w = sum(raw_weights)
            weights = [w / total_w for w in raw_weights]
            blend_X = om2.MVector(0, 0, 0)
            for (d, gd), w in zip(guide_dists, weights): blend_X += gd['tangent'] * w

            target_X = get_safe_orthogonal(blend_X, target_Y)
            target_Z = (target_X ^ target_Y).normal()

            if match_shape:
                target_mat = om2.MMatrix([target_X.x, target_X.y, target_X.z, 0.0, target_Y.x, target_Y.y, target_Y.z, 0.0, target_Z.x, target_Z.y, target_Z.z, 0.0, pt0.x, pt0.y, pt0.z, 1.0])
                pts = [om2.MPoint(cmds.xform(cv, q=True, ws=True, t=True)) for cv in cvs]
                new_pts = _deform_keep_detail(pts, target_mat, target_Y, guide_dists, weights, preserve_len)
                for i in range(1, num_cvs):
                    p = new_pts[i]
                    cmds.xform(cvs[i], ws=True, t=(p.x, p.y, p.z))
            else:
                _rotate_to_direction(cvs, pt0, target_X, target_Y, min_lift)
    finally:
        cmds.undoInfo(closeChunk=True)

    om2.MGlobal.displayInfo(u"Hoàn tất Align To Guides ({} Curve).".format(len(curves)))

# ==========================================
# GIAO DIỆN CHÍNH (UI)
# ==========================================



def flip_keep_form(axes):
    if sys.version_info[0] < 3:
        reload(MT_FlipCurves)
    else:
        __import__('importlib').reload(MT_FlipCurves)
    MT_FlipCurves.swing_flip_curves(axes)


def mirror_curves(axes):
    if sys.version_info[0] < 3:
        reload(MT_FlipCurves)
    else:
        __import__('importlib').reload(MT_FlipCurves)
    MT_FlipCurves.mirror_curves(axes)
