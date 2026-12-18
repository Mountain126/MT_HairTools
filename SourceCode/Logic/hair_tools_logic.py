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
if sys.version_info[0] < 3:
    reload(guide_display)
    reload(guide_tool)
    reload(guide_grab)
    reload(guide_tool_settings)
    reload(hair_generate)
else:
    __import__('importlib').reload(guide_display)
    __import__('importlib').reload(guide_tool)
    __import__('importlib').reload(guide_grab)
    __import__('importlib').reload(guide_tool_settings)
    __import__('importlib').reload(hair_generate)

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
    _ensure_guide_edit_mode()
    guide_tool_settings.install()
    guide_grab.start_tool(get_proxy_mesh)

def change_grab_radius(value, source='mt_grab_radius'):
    value = guide_grab.set_radius(value)
    guide_display.sync_controls('grabRadius', value, skip=(source,))

def change_grab_select_radius(value, source='mt_grab_select_radius'):
    value = guide_grab.set_radius(value, select=True)
    guide_display.sync_controls('grabSelectRadius', value, skip=(source,))

def is_rebuilding_guides():
    return guide_tool.is_rebuilding()

def set_grab_option(key, state, source=None):
    """key: 'grabKeepLength' hoặc 'grabCollide'. source: ô vừa bấm (không cần sửa lại)."""
    guide_display.set_setting(key, int(bool(state)))
    guide_display.sync_controls(key, bool(state), skip=(source,))

def set_guide_edit_mode(state):
    # Tắt chế độ Guide thì thoát luôn Create Guide và Grab Guide, không cho chỉnh Guide
    if not state:
        if guide_tool.exit_tool():
            om2.MGlobal.displayInfo(u"Đã thoát Create Guide.")
        if guide_grab.exit_tool():
            om2.MGlobal.displayInfo(u"Đã thoát Grab Guide.")
    guide_display.set_edit_guides(state)

def guide_edit_mode():
    return guide_display.editing_guides()

def rebuild_guides_drag(value):
    guide_tool.rebuild_drag(value)

def rebuild_guides_change(value):
    guide_tool.rebuild_change(value)

def selected_guide_cv_count():
    """Số CV của Guide chọn sau cùng; không chọn Guide nào hoặc đang kéo rebuild thì None."""
    if guide_tool.is_rebuilding():
        return None
    guides = guide_tool.selected_guides()
    return guide_tool.cv_count(guides[-1]) if guides else None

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

def clear_guides():
    for g in cmds.ls('*.isHairFlowGuide', objectsOnly=True):
        shapes = cmds.listRelatives(g, shapes=True, type='nurbsCurve', fullPath=True)
        if shapes:
            cmds.setAttr(shapes[0] + ".overrideEnabled", 0)
            # Bỏ màu RGB của Guide, nếu không curve bị khoá rồi mở khoá sẽ hiện lại màu Guide
            if cmds.attributeQuery("overrideRGBColors", node=shapes[0], exists=True):
                cmds.setAttr(shapes[0] + ".overrideRGBColors", 0)
            # Trả độ dày đường về mặc định (-1: theo thiết lập chung của Maya)
            if cmds.attributeQuery("lineWidth", node=shapes[0], exists=True):
                cmds.setAttr(shapes[0] + ".lineWidth", -1)
        cmds.deleteAttr(g + ".isHairFlowGuide")
    # Guide vừa bỏ thẻ thành curve thường: chế độ Guide đang bật thì khoá luôn
    guide_display.apply_curve_lock()
    guide_display.update()
    om2.MGlobal.displayInfo(u"Đã xoá Guides.")

def distribute_curves(iterations=15):
    proxy_shape = get_proxy_mesh()
    if not proxy_shape: return
    
    raw_sel = cmds.ls(selection=True, long=True)
    curves = []
    for obj in raw_sel:
        if cmds.nodeType(obj) == 'nurbsCurve':
            p = cmds.listRelatives(obj, parent=True, fullPath=True)
            if p: curves.append(p[0])
        elif cmds.nodeType(obj) == 'transform':
            if cmds.listRelatives(obj, shapes=True, type='nurbsCurve'): curves.append(obj)
            
    curves = list(set(curves))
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

    for i, crv in enumerate(curves):
        if not is_boundary[i]:
            orig_pos = om2.MPoint(cmds.xform("{}.cv[0]".format(crv), q=True, ws=True, t=True))
            delta = om2.MVector(roots[i]) - om2.MVector(orig_pos)
            if delta.length() > 0.0001:
                cmds.xform(crv, translation=(delta.x, delta.y, delta.z), relative=True, worldSpace=True)

    cmds.select(curves)
    om2.MGlobal.displayInfo(u"Đã phân bổ đồng đều các đường Curve")

def randomize_curves(rot_intensity=0.5, move_radius=0.1):
    proxy_shape = get_proxy_mesh()
    if not proxy_shape: return
    
    raw_sel = cmds.ls(selection=True, long=True)
    curves = list(set([cmds.listRelatives(c, p=True, f=True)[0] if cmds.nodeType(c)=='nurbsCurve' else c for c in raw_sel]))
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

def random_flip_uv():
    raw_sel = cmds.ls(selection=True, long=True)
    if not raw_sel: 
        return cmds.warning(u"Hãy chọn các Curve để Random Flip UV.")
    
    # 1. Lọc lấy danh sách các Curve hợp lệ từ vùng chọn
    curves = []
    for item in raw_sel:
        base_node = item.split(".")[0]
        if cmds.nodeType(base_node) == 'nurbsCurve':
            parents = cmds.listRelatives(base_node, parent=True, fullPath=True)
            if parents: curves.append(parents[0])
        else:
            shapes = cmds.listRelatives(base_node, shapes=True, type='nurbsCurve', fullPath=True)
            if shapes: curves.append(base_node)
            
    curves = list(set(curves))
    if not curves:
        return cmds.warning(u"Không tìm thấy NURBS Curve hợp lệ từ vùng chọn.")
        
    # 2. Lấy ngẫu nhiên 50% số lượng curve
    num_to_flip = len(curves) // 2
    if num_to_flip == 0 and len(curves) == 1:
        # Nếu người dùng chỉ chọn 1 sợi, random 50/50 cơ hội lật
        if random.random() > 0.5: num_to_flip = 1
        
    if num_to_flip == 0:
        return om2.MGlobal.displayInfo(u"Không có Mesh nào được lật (Xác suất 50%).")
        
    curves_to_flip = random.sample(curves, num_to_flip)
    
    # 3. Tìm các Mesh nằm chung Group (cùng cấp cha) với các Curve đã chọn
    meshes_to_flip = []
    for crv in curves_to_flip:
        parent_group = cmds.listRelatives(crv, parent=True, fullPath=True)
        if not parent_group: continue
        
        # Quét tất cả các anh em (siblings) trong cùng 1 Group cha
        siblings = cmds.listRelatives(parent_group[0], children=True, fullPath=True) or []
        for sib in siblings:
            if sib == crv: continue
            
            # Kiểm tra nếu sibling này là Transform chứa Mesh (geoCard)
            shapes = cmds.listRelatives(sib, shapes=True, type='mesh', fullPath=True)
            if shapes:
                # Chỉ lấy mesh hiển thị (Bỏ qua intermediate objects ẩn sinh ra do Lattice/Twist)
                for shp in shapes:
                    if not cmds.getAttr(shp + ".intermediateObject"):
                        meshes_to_flip.append(sib)
                        break
                        
    meshes_to_flip = list(set(meshes_to_flip))
    
    if not meshes_to_flip:
        return cmds.warning(u"Không tìm thấy Mesh (geoCard) nào chung Group với các Curve được chọn.")
        
    # 4. Thực hiện lật UV chiều ngang (Horizontal) tại tâm local
    for mesh in meshes_to_flip:
        try:
            # .map[*] nhắm vào toàn bộ UV, flipType=0 (Horizontal), local=True (Lật tại tâm của chính mảng UV đó)
            cmds.polyFlipUV(mesh + ".map[*]", flipType=0, local=True)
        except Exception as e:
            pass # Bỏ qua nếu mesh gặp lỗi lịch sử node
            
    om2.MGlobal.displayInfo(u"Đã Random Flip UV ngẫu nhiên 50% số lượng ({} Mesh được lật ngang).".format(len(meshes_to_flip)))
    cmds.select(raw_sel) # Trả lại vùng chọn ban đầu để thao tác tiếp

# ---- Density Mask và Generate Curves (code ở hair_generate.py) ----
def _mask_proxy():
    """Shape của Proxy để tô Mask, chưa Set Proxy thì cảnh báo và trả về None."""
    return get_proxy_mesh()

def paint_density_mask():
    shape = _mask_proxy()
    if not shape: return
    hair_generate.paint_mask(shape)
    om2.MGlobal.displayInfo(u"Tô Density Mask: Value 1 (trắng) sinh nhiều Curve, 0 (đen) không sinh. "
                            u"Đổi Value, Radius, Flood trong bảng Tool Settings.")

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

def generate_curves(count=None, cvs=None, length_random=None):
    """Sinh Curve theo Density Mask và Guide. Bỏ trống tham số thì dùng thiết lập đã lưu."""
    shape = get_proxy_mesh()
    if not shape: return
    if count is None: count = guide_display.get_setting('genCount')
    if cvs is None: cvs = guide_display.get_setting('genCVs')
    if length_random is None: length_random = guide_display.get_setting('genLengthRandom')
    try:
        # Chế độ Guide bật thì Curve thường bị khoá, không chọn Curve mới
        group, curves, replaced = hair_generate.generate(
            shape, count, cvs, length_random / 100.0,
            select=not guide_display.editing_guides())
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
               u"Hãy tô Mask (Paint Mask hoặc Import Image) vùng cần sinh Curve trước khi Generate.")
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

def set_generate_setting(key, value):
    guide_display.set_setting(key, value)

def align_and_deform_curves(match_shape=True, preserve_len=False, blend=2.0, min_lift=15.0):
    raw_sel = cmds.ls(selection=True, long=True)
    if not raw_sel: return cmds.warning(u"Không có curve mục tiêu nào được chọn.")
    
    curves = []
    all_nodes = cmds.listRelatives(raw_sel, allDescendents=True, fullPath=True) or []
    all_nodes.extend(raw_sel)
    for obj in all_nodes:
        if cmds.nodeType(obj) == 'nurbsCurve':
            parent = cmds.listRelatives(obj, parent=True, fullPath=True)[0]
            if not cmds.attributeQuery("isHairFlowGuide", node=parent, exists=True): curves.append(parent)
    curves = list(set(curves))
    if not curves: return
    try: cmds.makeIdentity(curves, apply=True, t=1, r=1, s=1, n=0)
    except: pass

    proxy_shape = get_proxy_mesh()
    if not proxy_shape: return
    mesh_fn = om2.MFnMesh(om2.MSelectionList().add(proxy_shape).getDagPath(0))

    guides = cmds.ls('*.isHairFlowGuide', objectsOnly=True)
    if not guides: return cmds.warning(u"Chưa có Guide nào được thiết lập!")

    guide_data = []
    for g in guides:
        g_fn = om2.MFnNurbsCurve(om2.MSelectionList().add(cmds.listRelatives(g, shapes=True, fullPath=True)[0]).getDagPath(0))
        p_start, p_end = g_fn.findParamFromLength(0.0), g_fn.findParamFromLength(g_fn.length())
        pt0 = g_fn.getPointAtParam(p_start, om2.MSpace.kWorld)
        normal, _ = mesh_fn.getClosestNormal(pt0, om2.MSpace.kWorld)
        Y_axis = normal.normal()
        X_axis = get_safe_orthogonal((om2.MVector(g_fn.getPointAtParam(p_end, om2.MSpace.kWorld)) - om2.MVector(pt0)).normal(), Y_axis)
        Z_axis = (X_axis ^ Y_axis).normal()
        g_matrix = om2.MMatrix([X_axis.x, X_axis.y, X_axis.z, 0.0, Y_axis.x, Y_axis.y, Y_axis.z, 0.0, Z_axis.x, Z_axis.y, Z_axis.z, 0.0, pt0.x, pt0.y, pt0.z, 1.0])
        guide_data.append({'fn': g_fn, 'pt0': pt0, 'tangent': X_axis, 'inv_mat': g_matrix.inverse()})

    for crv in curves:
        cvs = cmds.ls("{}.cv[*]".format(crv), flatten=True)
        num_cvs = len(cvs)
        if num_cvs < 2: continue
        pt0 = om2.MPoint(cmds.xform(cvs[0], query=True, ws=True, t=True))
        normal, _ = mesh_fn.getClosestNormal(pt0, om2.MSpace.kWorld)
        target_Y = normal.normal()

        guide_dists = sorted([(pt0.distanceTo(gd['pt0']), gd) for gd in guide_data], key=lambda x: x[0])[:3]
        total_w = sum(1.0 / (math.pow(d, blend) + 1e-5) for d, _ in guide_dists)
        blend_X = om2.MVector(0,0,0)
        for d, gd in guide_dists: blend_X += gd['tangent'] * ((1.0 / (math.pow(d, blend) + 1e-5)) / total_w)
            
        target_X, target_Z = get_safe_orthogonal(blend_X, target_Y), (get_safe_orthogonal(blend_X, target_Y) ^ target_Y).normal()

        if match_shape:
            target_mat = om2.MMatrix([target_X.x, target_X.y, target_X.z, 0.0, target_Y.x, target_Y.y, target_Y.z, 0.0, target_Z.x, target_Z.y, target_Z.z, 0.0, pt0.x, pt0.y, pt0.z, 1.0])
            orig_pts = [om2.MPoint(cmds.xform(cv, q=True, ws=True, t=True)) for cv in cvs]
            orig_len = sum(orig_pts[i-1].distanceTo(orig_pts[i]) for i in range(1, num_cvs))
            blended_local_pts = [om2.MPoint(0,0,0)]
            
            for cv_idx in range(1, num_cvs):
                t, blend_vec = cv_idx / float(num_cvs - 1), om2.MVector(0,0,0)
                for d, gd in guide_dists:
                    param = gd['fn'].findParamFromLength(gd['fn'].length() * t)
                    blend_vec += om2.MVector(gd['fn'].getPointAtParam(param, om2.MSpace.kWorld) * gd['inv_mat']) * ((1.0 / (math.pow(d, blend) + 1e-5)) / total_w)
                blended_local_pts.append(om2.MPoint(blend_vec))

            scale_factor = (orig_len / sum(blended_local_pts[i-1].distanceTo(blended_local_pts[i]) for i in range(1, num_cvs))) if preserve_len else 1.0
            for i in range(1, num_cvs):
                blended_local_pts[i].x *= scale_factor; blended_local_pts[i].y *= scale_factor; blended_local_pts[i].z *= scale_factor
                world_pt = blended_local_pts[i] * target_mat
                cmds.xform(cvs[i], ws=True, t=(world_pt.x, world_pt.y, world_pt.z))
        else:
            pts = [om2.MPoint(cmds.xform(cv, q=True, ws=True, t=True)) for cv in cvs]
            v_sum = om2.MVector(0,0,0)
            for i in range(1, num_cvs): v_sum += om2.MVector(pts[i]) - om2.MVector(pt0)
                
            current_X = get_safe_orthogonal((v_sum / (num_cvs - 1)).normal(), target_Y)
            align_quat = om2.MQuaternion()
            if target_X.length() > 1e-4 and current_X.length() > 1e-4:
                dot_val = max(min(current_X * target_X, 1.0), -1.0)
                if math.acos(dot_val) > 1e-4: align_quat = om2.MQuaternion(math.acos(dot_val), (current_X ^ target_X).normal())
            for i in range(1, num_cvs): cmds.xform(cvs[i], ws=True, t=(pt0.x+((om2.MVector(pts[i]) - om2.MVector(pt0)).rotateBy(align_quat)).x, pt0.y+((om2.MVector(pts[i]) - om2.MVector(pt0)).rotateBy(align_quat)).y, pt0.z+((om2.MVector(pts[i]) - om2.MVector(pt0)).rotateBy(align_quat)).z))

            pts = [om2.MPoint(cmds.xform(cv, q=True, ws=True, t=True)) for cv in cvs]
            v_sum = om2.MVector(0,0,0)
            for i in range(1, num_cvs): v_sum += om2.MVector(pts[i]) - om2.MVector(pt0)
                
            final_dir = (v_sum / (num_cvs - 1)).normal()
            dot_product = max(min(final_dir * target_Y, 1.0), -1.0)
            if math.asin(dot_product) < math.radians(min_lift):
                axis = final_dir ^ target_Y
                if axis.length() < 1e-5: axis = (om2.MVector(1,0,0) if abs(target_Y * om2.MVector(1,0,0)) < 0.99 else om2.MVector(0,1,0) ^ target_Y).normal()
                else: axis.normalize()
                lift_quat = om2.MQuaternion(math.radians(min_lift) - math.asin(dot_product), axis)
                for i in range(1, num_cvs): cmds.xform(cvs[i], ws=True, t=(pt0.x+((om2.MVector(pts[i]) - om2.MVector(pt0)).rotateBy(lift_quat)).x, pt0.y+((om2.MVector(pts[i]) - om2.MVector(pt0)).rotateBy(lift_quat)).y, pt0.z+((om2.MVector(pts[i]) - om2.MVector(pt0)).rotateBy(lift_quat)).z))
    
    om2.MGlobal.displayInfo(u"Hoàn tất Deform & Align.")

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
