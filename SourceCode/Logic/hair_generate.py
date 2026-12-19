# -*- coding: utf-8 -*-
"""Sinh Curve theo Guide trên Proxy Mesh, mật độ quy định bằng Density Mask (giống XGen).

- Density Mask: một giá trị 0..1 cho mỗi đỉnh của Proxy, lưu trong attr doubleArray
  `mtDensityMask` trên shape của Proxy (lưu cùng scene). Tô bằng Paint Attributes Tool
  (Artisan) của Maya: trắng sinh nhiều, đen không sinh. Có thể nhập ảnh greyscale theo UV.
- Sinh Curve: gốc rải trên bề mặt theo mật độ của Mask (rải đều kiểu blue noise bằng
  cách loại bớt điểm, Yuksel 2015), dáng và độ dài nội suy từ các Guide gần nhất.
- Dáng Curve do node mtHairFollow (plugin Plugins/MT_HairFollow.py) tính, nên chỉnh Guide
  thì Curve đổi theo ngay; CV chỉnh tay trên từng Curve được Maya giữ dạng tweak.
"""
from __future__ import division
from __future__ import unicode_literals

import bisect
import ctypes
import heapq
import math
import os
import random

import maya.cmds as cmds
import maya.mel as mel
import maya.api.OpenMaya as om2

from SourceCode.Logic import guide_display


MASK_ATTR = 'mtDensityMask'
# Giá trị Mask khi mới tạo: đen (0), tô trắng chỗ muốn sinh Curve
MASK_DEFAULT = 0.0
# Group chứa Curve vừa sinh, đang xem thử (Generate lại thì bị thay), và tên sau khi Apply
PREVIEW_GROUP = 'GeneratedHair_Preview_GRP'
PREVIEW_ATTR = 'mtGeneratePreview'
GENERATED_GROUP = 'GeneratedHair_GRP#'
GENERATED_CURVE = 'hairCurve#'
UNDO_CHUNK = 'MT_GenerateCurves'
APPLY_CHUNK = 'MT_ApplyCurves'
REBIND_CHUNK = 'MT_RebindCurves'

# Số điểm ứng viên = CANDIDATE_RATIO x số Curve, rồi loại dần còn đúng số Curve
CANDIDATE_RATIO = 5
# Mật độ nhỏ nhất dùng khi tính bán kính loại điểm (tránh bán kính quá lớn ở vùng gần đen)
MIN_DENSITY = 0.05
# Số Guide gần nhất dùng để nội suy dáng Curve
GUIDE_NEIGHBORS = 4
# Khoảng đẩy CV ra khỏi Proxy, tính theo đường chéo bounding box của Proxy
COLLIDE_OFFSET_RATIO = 0.002
# Số CV tối thiểu của Curve (degree 3)
MIN_CVS = 4
# Plugin node tính dáng Curve theo Guide (SourceCode/Plugins/MT_HairFollow.py)
FOLLOW_PLUGIN = 'MT_HairFollow'
FOLLOW_NODE = 'mtHairFollow'
FOLLOW_NODE_NAME = 'hairFollow#'
# Attr message trên group Curve, nối tới node mtHairFollow của group
LINK_ATTR = 'mtHairFollowNode'
# Sóng và xoắn: (khoá thiết lập trong guide_display, attr trên node, hệ số đổi từ thiết lập
# sang attr; None là ô tick)
STYLE_ATTRS = (
    ('styleWaveAmp', 'waveAmplitude', 1.0),
    ('styleWaveCount', 'waveCount', 1.0),
    ('styleCurlRadius', 'curlRadius', 1.0),
    ('styleCurlTurns', 'curlTurns', 1.0),
    ('styleRandom', 'styleRandom', 0.01),
    ('styleRootFade', 'rootFade', 0.01),
    ('styleKeepLength', 'keepLength', None),
    ('styleClump', 'clumpAmount', 0.01),
    ('styleClumpCount', 'clumpCount', 1.0),
)
# Thông số được lưu lại giữa các lần dùng; các thông số khác Generate luôn lấy mặc định (0)
STYLE_SAVED_KEYS = ('styleKeepLength',)
STYLE_CHUNK = 'MT_CurveStyle'
# Mảng thông số sóng, xoắn, clump riêng từng Curve trên node (plugin 1.4): mỗi Curve STYLE_STRIDE
# phần tử theo thứ tự STYLE_ATTRS, giá trị âm là dùng attr chung của node
CURVE_STYLE_ATTR = 'curveStyles'
STYLE_STRIDE = len(STYLE_ATTRS)
STYLE_INHERIT = -1.0
# Số điểm mỗi chu kỳ sóng, mỗi vòng xoắn; trùng RANDOM_FREQUENCY của plugin; trần số điểm
SAMPLES_PER_WAVE = 6
SAMPLES_PER_TURN = 8
STYLE_RANDOM_FREQUENCY = 0.3
MAX_STYLE_SAMPLES = 200
# Thời điểm sửa file plugin lúc nạp; reload() giữ lại giá trị cũ để biết file đã đổi
_FOLLOW_STATE = globals().get('_FOLLOW_STATE', {'mtime': None})


class MaskMissing(RuntimeError):
    """Chưa có Density Mask (lần Generate mới, hoặc Mask vừa bị xoá sau khi Apply)."""


# ---------------------------------------------------------------------------
# Proxy
# ---------------------------------------------------------------------------

def _dag_path(node):
    selection = om2.MSelectionList()
    selection.add(node)
    return selection.getDagPath(0)


def _short_name(node):
    """Tên ngắn nhất không trùng của node (Artisan nhận tên dạng nodeType.node.attr)."""
    names = cmds.ls(node) or [node]
    return names[0]


def _diagonal(shape):
    box = cmds.exactWorldBoundingBox(shape)
    return om2.MPoint(box[0], box[1], box[2]).distanceTo(om2.MPoint(box[3], box[4], box[5]))


# ---------------------------------------------------------------------------
# Density Mask
# ---------------------------------------------------------------------------

def has_mask(shape):
    return bool(shape) and cmds.attributeQuery(MASK_ATTR, node=shape, exists=True)


def ensure_mask(shape, default=MASK_DEFAULT):
    """Tạo attr Mask trên shape của Proxy nếu chưa có, và giữ đúng số phần tử bằng số đỉnh.

    Trả về danh sách giá trị Mask hiện tại.
    """
    if not has_mask(shape):
        cmds.addAttr(shape, longName=MASK_ATTR, dataType='doubleArray')
    # Cho Paint Attributes Tool nhận attr này (chỉ cần khai báo một lần mỗi phiên Maya)
    cmds.makePaintable('mesh', MASK_ATTR, attrType='doubleArray')
    count = cmds.polyEvaluate(shape, vertex=True)
    values = list(cmds.getAttr(shape + '.' + MASK_ATTR) or [])
    if len(values) != count:
        if values:
            cmds.warning(u"Số đỉnh của Proxy đã đổi ({} -> {}), Mask được cắt hoặc thêm "
                         u"phần thiếu bằng màu đen.".format(len(values), count))
        values = (values + [default] * count)[:count]
        cmds.setAttr(shape + '.' + MASK_ATTR, values, type='doubleArray')
    return values


def get_mask(shape):
    """Giá trị Mask theo từng đỉnh, None nếu Proxy chưa có Mask."""
    if not has_mask(shape):
        return None
    values = list(cmds.getAttr(shape + '.' + MASK_ATTR) or [])
    count = cmds.polyEvaluate(shape, vertex=True)
    if len(values) != count:
        values = ensure_mask(shape)
    return values


def set_mask(shape, values):
    ensure_mask(shape)
    values = [min(max(float(v), 0.0), 1.0) for v in values]
    cmds.setAttr(shape + '.' + MASK_ATTR, values, type='doubleArray')


def fill_mask(shape, value):
    values = ensure_mask(shape)
    set_mask(shape, [value] * len(values))


def invert_mask(shape):
    values = ensure_mask(shape)
    set_mask(shape, [1.0 - v for v in values])


def smooth_mask(shape, strength=0.5):
    """Làm mềm Mask: mỗi đỉnh tiến về trung bình các đỉnh kề một phần strength."""
    values = ensure_mask(shape)
    it = om2.MItMeshVertex(_dag_path(shape))
    result = list(values)
    while not it.isDone():
        index = it.index()
        neighbors = it.getConnectedVertices()
        if len(neighbors):
            average = sum(values[n] for n in neighbors) / float(len(neighbors))
            result[index] = values[index] + (average - values[index]) * strength
        _iter_next(it)
    set_mask(shape, result)


def delete_mask(shape):
    if has_mask(shape):
        cmds.deleteAttr(shape + '.' + MASK_ATTR)


def _iter_next(iterator):
    """next() của iterator API 2.0: Maya 2018 bắt buộc một tham số, bản mới không nhận."""
    try:
        iterator.next()
    except TypeError:
        iterator.next(None)


def paint_mask(shape):
    """Chọn Proxy và bật Paint Attributes Tool đang tô attr Mask, hiện màu trắng đen.
    Không tự mở bảng Tool Settings: người dùng tự mở khi cần."""
    ensure_mask(shape)
    transform = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
    cmds.select(transform, replace=True)
    # artSetToolAndSelectAttr nằm trong file MEL này, Maya chưa nạp sẵn khi chưa mở menu Paint
    mel.eval('source "artAttrCreateMenuItems.mel";')
    mel.eval('artSetToolAndSelectAttr("artAttrCtx", "mesh.{}.{}");'.format(
        _short_name(shape), MASK_ATTR))
    ctx = cmds.currentCtx()
    if cmds.artAttrCtx(ctx, exists=True):
        try:
            # Hiện giá trị bằng màu trắng đen, giữ giá trị trong khoảng 0..1
            cmds.artAttrCtx(ctx, edit=True, colorfeedback=True, minvalue=0.0, maxvalue=1.0,
                            clamp='both', clamplower=0.0, clampupper=1.0)
        except (RuntimeError, TypeError):
            pass
    return ctx


# Đuôi file và kiểu ảnh của Artisan khi xuất Mask (Maya 2023: kiểu PNG báo lỗi khi xuất)
EXPORT_TYPES = (('.tif', 'TIFF'), ('.tiff', 'TIFF'), ('.jpg', 'JPEG'), ('.jpeg', 'JPEG'),
                ('.iff', 'IFF'))
EXPORT_SIZE = 2048


def export_mask_image(shape, path, size=EXPORT_SIZE):
    """Xuất Mask ra ảnh greyscale vuông size x size theo UV của Proxy (trắng 1, đen 0), cùng
    quy ước với import_mask_image nên nhập lại ra đúng Mask (sai lệch do ảnh 8 bit).

    Dùng Attribute Maps > Export của Paint Attributes Tool: tạm bật tool trên Proxy rồi trả
    lại tool và vùng chọn cũ. Đuôi file lạ thì đổi thành .tif. Trả về đường dẫn đã ghi.
    """
    if not has_mask(shape):
        raise RuntimeError(u"Proxy chưa có Density Mask để xuất.")
    if om2.MFnMesh(_dag_path(shape)).numUVs() == 0:
        raise RuntimeError(u"Proxy chưa có UV, không xuất ảnh Mask được.")
    root, ext = os.path.splitext(path)
    file_type = dict(EXPORT_TYPES).get(ext.lower())
    if file_type is None:
        path = root + '.tif' if ext.lower() in ('.png', '') else path + '.tif'
        file_type = 'TIFF'
    old_time = os.path.getmtime(path) if os.path.exists(path) else None

    selection = cmds.ls(selection=True, long=True) or []
    old_ctx = cmds.currentCtx()
    try:
        ctx = paint_mask(shape)
        if not cmds.artAttrCtx(ctx, exists=True):
            raise RuntimeError(u"Không bật được Paint Attributes Tool để xuất Mask.")
        cmds.artAttrCtx(ctx, edit=True, exportfiletype=file_type, exportfilemode='luminance',
                        exportfilesizex=int(size), exportfilesizey=int(size))
        cmds.artAttrCtx(ctx, edit=True, exportfilesave=path)
    finally:
        try:
            if old_ctx and old_ctx != cmds.currentCtx():
                cmds.setToolTo(old_ctx)
        except RuntimeError:
            pass
        if selection:
            cmds.select([s for s in selection if cmds.objExists(s.split('.')[0])], replace=True)
        else:
            cmds.select(clear=True)
    if not os.path.exists(path) or (old_time is not None and os.path.getmtime(path) == old_time):
        raise RuntimeError(u"Không ghi được ảnh Mask: {}".format(path))
    return path


# ---------------------------------------------------------------------------
# Nhập ảnh greyscale
# ---------------------------------------------------------------------------

def _read_image(path):
    """Đọc ảnh thành (rộng, cao, danh sách độ sáng 0..1). Hàng 0 là đáy ảnh (v = 0).

    Dùng MImage của Maya (đọc được png, jpg, tif, exr, iff, tga...). MImage luôn trả
    điểm ảnh dạng RGBA 8 bit, hàng đầu tiên ở đáy ảnh.
    """
    image = om2.MImage()
    image.readFromFile(path)
    width, height = image.getSize()
    data = bytearray(ctypes.string_at(image.pixels(), width * height * 4))
    luminance = [(0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2]) / 255.0
                 for i in range(0, len(data), 4)]
    return width, height, luminance


def _sample_image(width, height, pixels, u, v):
    """Lấy mẫu song tuyến tại toạ độ UV (ngoài 0..1 thì kẹp về mép)."""
    x = min(max(u, 0.0), 1.0) * width - 0.5
    y = min(max(v, 0.0), 1.0) * height - 0.5
    x0 = int(math.floor(x))
    y0 = int(math.floor(y))
    fx = x - x0
    fy = y - y0
    x0c = min(max(x0, 0), width - 1)
    x1c = min(max(x0 + 1, 0), width - 1)
    y0c = min(max(y0, 0), height - 1)
    y1c = min(max(y0 + 1, 0), height - 1)
    top = pixels[y0c * width + x0c] * (1.0 - fx) + pixels[y0c * width + x1c] * fx
    bottom = pixels[y1c * width + x0c] * (1.0 - fx) + pixels[y1c * width + x1c] * fx
    return top * (1.0 - fy) + bottom * fy


def import_mask_image(shape, path):
    """Đổi ảnh greyscale thành Mask theo UV của Proxy (trắng 1, đen 0).

    Đỉnh nằm trên đường seam có nhiều UV thì lấy trung bình. Đỉnh không có UV giữ giá
    trị cũ. Trả về số đỉnh đã nhận giá trị từ ảnh.
    """
    mesh_fn = om2.MFnMesh(_dag_path(shape))
    if mesh_fn.numUVs() == 0:
        raise RuntimeError(u"Proxy chưa có UV, không nhập ảnh Mask được.")
    width, height, pixels = _read_image(path)
    if width == 0 or height == 0:
        raise RuntimeError(u"Không đọc được ảnh: {}".format(path))

    us, vs = mesh_fn.getUVs()
    uv_counts, uv_ids = mesh_fn.getAssignedUVs()
    vertex_counts, vertex_ids = mesh_fn.getVertices()
    values = ensure_mask(shape)
    total = [0.0] * len(values)
    hits = [0] * len(values)
    # Duyệt từng face-vertex: face không có UV thì uv_counts của face đó là 0
    offset_v = 0
    offset_uv = 0
    for face in range(len(vertex_counts)):
        count = vertex_counts[face]
        if uv_counts[face] == count:
            for k in range(count):
                vertex = vertex_ids[offset_v + k]
                uv = uv_ids[offset_uv + k]
                total[vertex] += _sample_image(width, height, pixels, us[uv], vs[uv])
                hits[vertex] += 1
        offset_v += count
        offset_uv += uv_counts[face]

    for vertex in range(len(values)):
        if hits[vertex]:
            values[vertex] = total[vertex] / hits[vertex]
    set_mask(shape, values)
    return sum(1 for h in hits if h)


# ---------------------------------------------------------------------------
# Rải gốc Curve
# ---------------------------------------------------------------------------

def selected_proxy_faces(shape):
    """Chỉ số các face của Proxy đang chọn, None nếu không chọn face nào của Proxy."""
    proxy_path = _dag_path(shape)
    faces = set()
    selection = om2.MGlobal.getActiveSelectionList()
    for i in range(selection.length()):
        try:
            dag_path, component = selection.getComponent(i)
        except (RuntimeError, TypeError):
            continue
        if component.isNull() or component.apiType() != om2.MFn.kMeshPolygonComponent:
            continue
        try:
            dag_path.extendToShape()
        except RuntimeError:
            continue
        if dag_path.fullPathName() != proxy_path.fullPathName():
            continue
        faces.update(om2.MFnSingleIndexedComponent(component).getElements())
    return faces or None


def _triangles(mesh_fn, mask, faces=None):
    """Danh sách tam giác có mật độ > 0: (chỉ số 3 đỉnh, diện tích, mật độ 3 đỉnh)."""
    points = mesh_fn.getPoints(om2.MSpace.kWorld)
    tri_counts, tri_vertices = mesh_fn.getTriangles()
    result = []
    offset = 0
    for face in range(len(tri_counts)):
        count = tri_counts[face] * 3
        if faces is None or face in faces:
            for k in range(offset, offset + count, 3):
                a, b, c = tri_vertices[k], tri_vertices[k + 1], tri_vertices[k + 2]
                densities = (mask[a], mask[b], mask[c]) if mask is not None else (1.0, 1.0, 1.0)
                if max(densities) <= 0.0:
                    continue
                pa, pb, pc = points[a], points[b], points[c]
                area = 0.5 * ((pb - pa) ^ (pc - pa)).length()
                if area > 1e-12:
                    result.append(((a, b, c), area, densities))
        offset += count
    return points, result


def _sample_candidates(points, triangles, total):
    """Rải total điểm ngẫu nhiên: xác suất theo diện tích x mật độ (nội suy trong tam giác).

    Trả về danh sách (toạ độ (x, y, z), mật độ, chỉ số tam giác, (u, v, w)).
    """
    cumulative = []
    running = 0.0
    for _, area, densities in triangles:
        running += area * max(densities)
        cumulative.append(running)
    candidates = []
    if running <= 0.0:
        return candidates
    rand = random.random
    attempts = 0
    max_attempts = total * 200
    while len(candidates) < total and attempts < max_attempts:
        attempts += 1
        index = bisect.bisect_left(cumulative, rand() * running)
        index = min(index, len(triangles) - 1)
        (a, b, c), _, (da, db, dc) = triangles[index]
        r1 = math.sqrt(rand())
        r2 = rand()
        u = 1.0 - r1
        v = r1 * (1.0 - r2)
        w = r1 * r2
        density = u * da + v * db + w * dc
        # Loại bớt theo mật độ tại chính điểm đó để mật độ chuyển mượt trong tam giác
        if rand() * max(da, db, dc) > density:
            continue
        pa, pb, pc = points[a], points[b], points[c]
        position = (u * pa.x + v * pb.x + w * pc.x,
                    u * pa.y + v * pb.y + w * pc.y,
                    u * pa.z + v * pb.z + w * pc.z)
        candidates.append((position, density, index, (u, v, w)))
    return candidates


def _effective_area(triangles):
    """Tích phân mật độ trên bề mặt: tổng diện tích x mật độ trung bình của tam giác."""
    return sum(area * (densities[0] + densities[1] + densities[2]) / 3.0
               for _, area, densities in triangles)


def _eliminate(candidates, count, area):
    """Loại dần điểm đông đúc nhất cho tới khi còn count điểm (Weighted Sample Elimination).

    Bán kính ảnh hưởng của cặp điểm co giãn theo mật độ: vùng mật độ thấp các gốc
    cách xa hơn, theo tỉ lệ 1 / căn bậc hai của mật độ.
    Trả về danh sách chỉ số các điểm giữ lại.
    """
    n = len(candidates)
    if n <= count:
        return list(range(n))
    r_max = math.sqrt(area / (2.0 * math.sqrt(3.0) * count))
    if r_max <= 0.0:
        return random.sample(range(n), count)

    positions = [c[0] for c in candidates]
    densities = [max(c[1], MIN_DENSITY) for c in candidates]
    # Bán kính dò của từng điểm: đủ lớn để bắt mọi cặp có bán kính ảnh hưởng chạm tới
    query = [2.0 * math.sqrt(2.0) * r_max / math.sqrt(d) for d in densities]
    cell = sorted(query)[n // 2]

    grid = {}
    keys = []
    for i, (x, y, z) in enumerate(positions):
        key = (int(math.floor(x / cell)), int(math.floor(y / cell)), int(math.floor(z / cell)))
        keys.append(key)
        grid.setdefault(key, []).append(i)

    neighbors = [[] for _ in range(n)]
    weights = [0.0] * n
    for i in range(n):
        xi, yi, zi = positions[i]
        di = densities[i]
        span = int(math.ceil(query[i] / cell))
        kx, ky, kz = keys[i]
        for gx in range(kx - span, kx + span + 1):
            for gy in range(ky - span, ky + span + 1):
                for gz in range(kz - span, kz + span + 1):
                    bucket = grid.get((gx, gy, gz))
                    if not bucket:
                        continue
                    for j in bucket:
                        if j <= i:
                            continue
                        xj, yj, zj = positions[j]
                        d2 = (xi - xj) ** 2 + (yi - yj) ** 2 + (zi - zj) ** 2
                        reach = 2.0 * r_max / math.sqrt((di + densities[j]) * 0.5)
                        if d2 >= reach * reach:
                            continue
                        weight = (1.0 - math.sqrt(d2) / reach) ** 8
                        neighbors[i].append((j, weight))
                        neighbors[j].append((i, weight))
                        weights[i] += weight
                        weights[j] += weight

    # Heap lấy điểm có trọng số lớn nhất; mục cũ bị bỏ qua nhờ số phiên bản
    version = [0] * n
    heap = [(-weights[i], 0, i) for i in range(n)]
    heapq.heapify(heap)
    alive = [True] * n
    remaining = n
    while remaining > count and heap:
        _, ver, i = heapq.heappop(heap)
        if not alive[i] or ver != version[i]:
            continue
        alive[i] = False
        remaining -= 1
        for j, weight in neighbors[i]:
            if alive[j]:
                weights[j] -= weight
                version[j] += 1
                heapq.heappush(heap, (-weights[j], version[j], j))
    return [i for i in range(n) if alive[i]]


def scatter_roots(shape, count, use_mask=True, faces=None, seed=None):
    """Rải count gốc trên Proxy. Trả về danh sách (điểm gốc MPoint, pháp tuyến MVector).

    use_mask: dùng Density Mask (Proxy chưa có Mask thì coi như trắng toàn bộ).
    faces: chỉ rải trên các face này (None: mọi face).
    """
    if seed is not None:
        random.seed(seed)
    mesh_fn = om2.MFnMesh(_dag_path(shape))
    mask = get_mask(shape) if use_mask else None
    points, triangles = _triangles(mesh_fn, mask, faces)
    if not triangles:
        return []
    candidates = _sample_candidates(points, triangles, count * CANDIDATE_RATIO)
    keep = _eliminate(candidates, count, _effective_area(triangles))

    normals = mesh_fn.getVertexNormals(False, om2.MSpace.kWorld)
    roots = []
    for i in keep:
        position, _, tri_index, (u, v, w) = candidates[i]
        a, b, c = triangles[tri_index][0]
        normal = (om2.MVector(normals[a]) * u + om2.MVector(normals[b]) * v
                  + om2.MVector(normals[c]) * w)
        if normal.length() < 1e-8:
            normal = (points[b] - points[a]) ^ (points[c] - points[a])
        roots.append((om2.MPoint(position[0], position[1], position[2]), normal.normal()))
    return roots


# ---------------------------------------------------------------------------
# Node mtHairFollow: Curve bám theo Guide theo thời gian thực
# ---------------------------------------------------------------------------

def _follow_plugin_path():
    logic_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(os.path.dirname(logic_dir), 'Plugins', FOLLOW_PLUGIN + '.py')
    return path.replace('\\', '/')


def _follow_plugin_loaded():
    try:
        return bool(cmds.pluginInfo(FOLLOW_PLUGIN, query=True, loaded=True))
    except RuntimeError:
        return False


def load_follow_plugin():
    """Nạp plugin node mtHairFollow và bật autoload để mở lại scene có node này.

    Plugin đang nạp từ file khác, hoặc file đã sửa kể từ lần nạp trước, thì gỡ ra nạp lại
    (chỉ làm được khi scene chưa có node mtHairFollow, không thì báo dùng bản cũ).
    """
    path = _follow_plugin_path()
    if not os.path.isfile(path):
        raise RuntimeError(u"Không tìm thấy plugin: {}".format(path))
    mtime = os.path.getmtime(path)
    if _follow_plugin_loaded():
        loaded = cmds.pluginInfo(FOLLOW_PLUGIN, query=True, path=True) or ''
        same = os.path.normcase(os.path.abspath(loaded)) == os.path.normcase(os.path.abspath(path))
        if same and _FOLLOW_STATE.get('mtime') in (None, mtime):
            _FOLLOW_STATE['mtime'] = mtime
            return
        if cmds.ls(type=FOLLOW_NODE):
            cmds.warning(u"Plugin {} đã đổi nhưng scene còn node {} nên vẫn chạy bản cũ. "
                         u"Mở scene mới để nạp bản mới.".format(FOLLOW_PLUGIN, FOLLOW_NODE))
            _FOLLOW_STATE['mtime'] = mtime
            return
        try:
            cmds.unloadPlugin(FOLLOW_PLUGIN, force=True)
        except RuntimeError:
            cmds.warning(u"Chưa gỡ được plugin {} cũ, hãy khởi động lại Maya.".format(FOLLOW_PLUGIN))
            return
    cmds.loadPlugin(path, quiet=True)
    _FOLLOW_STATE['mtime'] = mtime
    try:
        # Maya nạp plugin này mỗi lần khởi động, nên mở scene có node mtHairFollow là chạy
        cmds.pluginInfo(path, edit=True, autoload=True)
    except RuntimeError:
        pass


def follow_nodes(groups):
    """Các node mtHairFollow gắn với các group Curve."""
    nodes = []
    for group in groups:
        if not cmds.attributeQuery(LINK_ATTR, node=group, exists=True):
            continue
        nodes.extend(cmds.listConnections(group + '.' + LINK_ATTR, source=True,
                                          destination=False) or [])
    return list(set(nodes))


def _guide_roots():
    """[(shape của Guide, gốc MPoint)] của mọi Guide dùng được."""
    result = []
    for guide in guide_display.all_guides():
        shape = guide_display.curve_shape(guide)
        if not shape:
            continue
        try:
            fn = om2.MFnNurbsCurve(_dag_path(shape))
        except RuntimeError:
            continue
        if fn.length() < 1e-6:
            continue
        result.append((shape, fn.cvPosition(0, om2.MSpace.kWorld)))
    return result


def _guide_weights(root, guides):
    """Trọng số các Guide gần nhất (Shepard có bán kính: trọng số về 0 khi Guide rời
    nhóm gần nhất, nên dáng Curve chuyển mượt giữa các vùng).

    guides: danh sách (shape, gốc). Trả về [(chỉ số Guide, trọng số đã chuẩn hoá)].
    """
    distances = sorted((root.distanceTo(g[1]), index) for index, g in enumerate(guides))
    if distances[0][0] < 1e-6:
        return [(distances[0][1], 1.0)]
    if len(distances) <= GUIDE_NEIGHBORS:
        pairs = [(index, 1.0 / (d * d)) for d, index in distances]
    else:
        reach = distances[GUIDE_NEIGHBORS][0]
        pairs = []
        for d, index in distances[:GUIDE_NEIGHBORS]:
            weight = max(reach - d, 0.0) / (reach * d)
            pairs.append((index, weight * weight))
        if sum(w for _, w in pairs) <= 0.0:
            pairs = [(distances[0][1], 1.0)]
    total = sum(w for _, w in pairs)
    return [(index, w / total) for index, w in pairs]


def _bind_arrays(root_points, guides):
    """Mảng bindGuides và bindWeights (GUIDE_NEIGHBORS phần tử mỗi Curve, -1 là trống)
    cho các gốc root_points (MPoint), theo danh sách Guide (shape, gốc)."""
    bind_ids, bind_weights = [], []
    for root in root_points:
        binds = _guide_weights(root, guides) if guides else []
        for k in range(GUIDE_NEIGHBORS):
            if k < len(binds):
                bind_ids.append(binds[k][0])
                bind_weights.append(binds[k][1])
            else:
                bind_ids.append(-1)
                bind_weights.append(0.0)
    return bind_ids, bind_weights


def _create_follow_node(shape, roots, scales, guides, sample_count, default_length):
    """Tạo node mtHairFollow chứa dữ liệu các Curve, nối Proxy và Guide vào node."""
    points, normals = [], []
    for root, normal in roots:
        points.extend((root.x, root.y, root.z))
        normals.extend((normal.x, normal.y, normal.z))
    bind_ids, bind_weights = _bind_arrays([root for root, _ in roots], guides)

    node = cmds.createNode(FOLLOW_NODE, name=FOLLOW_NODE_NAME, skipSelect=True)
    cmds.setAttr(node + '.rootPoints', points, type='doubleArray')
    cmds.setAttr(node + '.rootNormals', normals, type='doubleArray')
    cmds.setAttr(node + '.lengthScales', scales, type='doubleArray')
    cmds.setAttr(node + '.bindGuides', bind_ids, type='Int32Array')
    cmds.setAttr(node + '.bindWeights', bind_weights, type='doubleArray')
    cmds.setAttr(node + '.bindCount', GUIDE_NEIGHBORS)
    cmds.setAttr(node + '.sampleCount', sample_count)
    cmds.setAttr(node + '.collideOffset', _diagonal(shape) * COLLIDE_OFFSET_RATIO)
    cmds.setAttr(node + '.defaultLength', default_length)
    cmds.connectAttr(shape + '.worldMesh[0]', node + '.inProxy')
    for index, (guide_shape, _) in enumerate(guides):
        cmds.connectAttr(guide_shape + '.worldSpace[0]', '{}.inGuides[{}]'.format(node, index))
    return node


# ---------------------------------------------------------------------------
# Rebind: gắn lại Curve đã sinh với các Guide hiện có
# ---------------------------------------------------------------------------

def _long_name(node):
    found = cmds.ls(node, long=True) if node else None
    return found[0] if found else None


def selected_follow_nodes():
    """Các node mtHairFollow của Curve Generate (hoặc group của chúng) đang chọn.

    Nhận cả transform, shape, CV và đối tượng đang hilite. Vùng chọn không có Curve
    Generate nào (ví dụ chỉ chọn Guide) thì trả về danh sách rỗng.
    """
    items = set(cmds.ls(selection=True, long=True, objectsOnly=True) or [])
    items.update(cmds.ls(hilite=True, long=True) or [])
    if not items:
        return []
    items = list(items)
    shapes = set(cmds.ls(items, type='nurbsCurve', long=True) or [])
    shapes.update(cmds.listRelatives(items, allDescendents=True, type='nurbsCurve',
                                     fullPath=True) or [])
    nodes = set()
    for shape in shapes:
        nodes.update(cmds.listConnections(shape + '.create', source=True, destination=False,
                                          type=FOLLOW_NODE) or [])
    return sorted(nodes)


def _guide_connections(node):
    """{chỉ số trong inGuides: (plug nguồn, shape Guide dạng tên dài)} đang nối vào node."""
    result = {}
    pairs = cmds.listConnections(node + '.inGuides', source=True, destination=False,
                                 plugs=True, connections=True) or []
    for k in range(0, len(pairs) - 1, 2):
        own, source = pairs[k], pairs[k + 1]
        try:
            index = int(own.rsplit('[', 1)[1].rstrip(']'))
        except (IndexError, ValueError):
            continue
        result[index] = (source, _long_name(source.split('.')[0]))
    return result


def _binds_by_shape(bind_ids, bind_weights, shapes, count):
    """Mỗi Curve một frozenset (shape Guide, trọng số làm tròn) để so bind cũ với bind mới."""
    result = []
    for i in range(count):
        items = []
        for k in range(GUIDE_NEIGHBORS):
            j = i * GUIDE_NEIGHBORS + k
            if j >= len(bind_ids) or j >= len(bind_weights) or bind_ids[j] < 0:
                continue
            items.append((shapes.get(bind_ids[j]), round(bind_weights[j], 6)))
        result.append(frozenset(items))
    return result


def rebind(nodes=None):
    """Gắn lại Curve Generate với các Guide hiện có trong scene.

    Dùng sau khi thêm Guide (Guide thêm sau Generate chưa ảnh hưởng tới Curve), dời gốc
    Guide hoặc xoá Guide: trọng số của từng Curve được tính lại theo các Guide gần gốc nhất
    ở thời điểm này, inGuides của node được nối lại từ đầu. Curve ở xa các Guide vừa đổi
    vẫn gắn với các Guide cũ, trọng số như cũ nên dáng không đổi. Phần chỉnh tay (tweak)
    trên từng Curve vẫn được giữ.

    nodes: các node mtHairFollow cần gắn lại; None là mọi node trong scene.
    Node không có Curve nào đổi Guide thì để nguyên. Cả lần chạy là một bước undo.
    Trả về (số node đã sửa, số Curve đổi Guide, số Guide).
    """
    if nodes is None:
        nodes = cmds.ls(type=FOLLOW_NODE) or []
    nodes = [n for n in nodes if cmds.objExists(n) and cmds.nodeType(n) == FOLLOW_NODE]
    guides = _guide_roots()
    if not nodes or not guides:
        return 0, 0, len(guides)
    new_shapes = dict((index, _long_name(shape)) for index, (shape, _) in enumerate(guides))

    edited = 0
    changed_total = 0
    cmds.undoInfo(openChunk=True, chunkName=REBIND_CHUNK)
    try:
        for node in nodes:
            points = cmds.getAttr(node + '.rootPoints') or []
            roots = [om2.MPoint(points[i], points[i + 1], points[i + 2])
                     for i in range(0, len(points) - 2, 3)]
            if not roots:
                continue
            old = _guide_connections(node)
            old_ids = cmds.getAttr(node + '.bindGuides') or []
            old_weights = cmds.getAttr(node + '.bindWeights') or []
            # Node tạo ở bản khác có thể dùng số Guide mỗi Curve khác GUIDE_NEIGHBORS
            if cmds.getAttr(node + '.bindCount') != GUIDE_NEIGHBORS:
                old_ids, old_weights = [], []
            bind_ids, bind_weights = _bind_arrays(roots, guides)
            before = _binds_by_shape(old_ids, old_weights,
                                     dict((k, v[1]) for k, v in old.items()), len(roots))
            after = _binds_by_shape(bind_ids, bind_weights, new_shapes, len(roots))
            changed = sum(1 for a, b in zip(before, after) if a != b)
            if not changed:
                continue

            for index, (source, _) in old.items():
                cmds.disconnectAttr(source, '{}.inGuides[{}]'.format(node, index))
            for index in cmds.getAttr(node + '.inGuides', multiIndices=True) or []:
                cmds.removeMultiInstance('{}.inGuides[{}]'.format(node, index), b=True)
            cmds.setAttr(node + '.bindGuides', bind_ids, type='Int32Array')
            cmds.setAttr(node + '.bindWeights', bind_weights, type='doubleArray')
            cmds.setAttr(node + '.bindCount', GUIDE_NEIGHBORS)
            for index, (guide_shape, _) in enumerate(guides):
                cmds.connectAttr(guide_shape + '.worldSpace[0]',
                                 '{}.inGuides[{}]'.format(node, index))
            edited += 1
            changed_total += changed
    finally:
        cmds.undoInfo(closeChunk=True)
    return edited, changed_total, len(guides)


# ---------------------------------------------------------------------------
# Sóng và xoắn: thông số trên node mtHairFollow, Curve vẫn bám Guide
# ---------------------------------------------------------------------------

def style_settings():
    """{khoá thiết lập: giá trị} cho lần Generate mới: giá trị mặc định (0, Curve thẳng),
    riêng các khoá trong STYLE_SAVED_KEYS lấy thiết lập đã lưu."""
    return dict((key, guide_display.get_setting(key) if key in STYLE_SAVED_KEYS
                 else guide_display.DEFAULTS[key]) for key, _, _ in STYLE_ATTRS)


def style_from_settings():
    """{attr: giá trị} sóng, xoắn, clump ghi lên node khi Generate (xem style_settings)."""
    settings = style_settings()
    values = {}
    for key, attr, factor in STYLE_ATTRS:
        value = settings[key]
        values[attr] = bool(value) if factor is None else float(value) * factor
    return values


def settings_from_node(node, index=None):
    """{khoá thiết lập: giá trị} của node, hoặc của Curve thứ index trong node (đã gộp
    thông số riêng với thông số chung). None nếu node chưa có attr sóng (plugin cũ)."""
    if not has_style_attrs(node):
        return None
    if index is None:
        values = node_style(node)
    else:
        values = curve_style(node, index)
    result = {}
    for key, attr, factor in STYLE_ATTRS:
        value = values[attr]
        result[key] = int(bool(value)) if factor is None else float(value) / factor
    return result


def has_style_attrs(node):
    """Node có đủ attr sóng, xoắn, clump (plugin 1.4 trở lên; node của bản cũ thì phải mở
    lại scene sau khi nạp plugin mới)."""
    return bool(node) and cmds.objExists(node) and cmds.attributeQuery(
        STYLE_ATTRS[-1][1], node=node, exists=True)


def has_curve_styles(node):
    """Node có mảng thông số riêng từng Curve đúng định dạng hiện tại (plugin 1.4 trở lên:
    bản 1.3 có mảng nhưng mỗi Curve chỉ 7 phần tử)."""
    return has_style_attrs(node) and cmds.attributeQuery(
        CURVE_STYLE_ATTR, node=node, exists=True)


def node_style(node):
    """{attr: giá trị} sóng, xoắn chung của node (ô tick đổi thành 1.0 hoặc 0.0)."""
    return dict((attr, float(cmds.getAttr(node + '.' + attr))) for _, attr, _ in STYLE_ATTRS)


def curve_styles_array(node):
    """Mảng curveStyles của node (list), node chưa có attr thì trả về list rỗng."""
    if not has_curve_styles(node):
        return []
    return list(cmds.getAttr(node + '.' + CURVE_STYLE_ATTR) or [])


def curve_style(node, index, base=None, styles=None):
    """{attr: giá trị} sóng, xoắn của Curve thứ index: giá trị riêng (không âm) nếu có,
    không thì giá trị chung của node. base, styles: truyền vào khi gọi cho nhiều Curve."""
    if base is None:
        base = node_style(node)
    if styles is None:
        styles = curve_styles_array(node)
    start = index * STYLE_STRIDE
    entry = styles[start:start + STYLE_STRIDE]
    result = {}
    for k, (_, attr, _) in enumerate(STYLE_ATTRS):
        if k < len(entry) and entry[k] >= 0.0:
            result[attr] = entry[k]
        else:
            result[attr] = base[attr]
    return result


def write_style(node, indices, attr, value, styles=None):
    """Đổi một thông số sóng, xoắn trên node.

    indices None: đổi attr chung của node và bỏ giá trị riêng của thông số này ở mọi Curve
    (cả node theo giá trị mới). indices là danh sách chỉ số Curve: chỉ ghi giá trị riêng
    cho các Curve đó. styles: mảng curveStyles đang có (đọc sẵn khi kéo ô cho nhanh).
    Trả về mảng curveStyles sau khi ghi để dùng cho bước kéo sau.
    """
    k = [a for _, a, _ in STYLE_ATTRS].index(attr)
    if styles is None:
        styles = curve_styles_array(node)
    plug = node + '.' + CURVE_STYLE_ATTR
    if indices is None:
        set_node_style(node, {attr: value})
        if any(styles[j] >= 0.0 for j in range(k, len(styles), STYLE_STRIDE)):
            for j in range(k, len(styles), STYLE_STRIDE):
                styles[j] = STYLE_INHERIT
            if all(v < 0.0 for v in styles):
                styles = []
            cmds.setAttr(plug, styles, type='doubleArray')
        return styles
    if not indices:
        return styles
    size = (max(indices) + 1) * STYLE_STRIDE
    if len(styles) < size:
        styles.extend([STYLE_INHERIT] * (size - len(styles)))
    number = float(value)
    changed = False
    for index in indices:
        j = index * STYLE_STRIDE + k
        if styles[j] != number:
            styles[j] = number
            changed = True
    if changed:
        cmds.setAttr(plug, styles, type='doubleArray')
    return styles


def curve_count(node):
    """Số Curve của node (theo rootPoints)."""
    return len(cmds.getAttr(node + '.rootPoints') or []) // 3


def style_samples(values):
    """Số điểm tối thiểu mỗi Curve để thể hiện đủ sóng và xoắn (0: không cần thêm).

    Mỗi chu kỳ sóng cần khoảng SAMPLES_PER_WAVE điểm, mỗi vòng xoắn SAMPLES_PER_TURN điểm,
    tính cả phần tần số tăng do độ ngẫu nhiên, thêm 2 điểm cho đoạn gốc.
    """
    per = 0.0
    if values.get('waveAmplitude', 0.0) > 0.0:
        per = max(per, values.get('waveCount', 0.0) * SAMPLES_PER_WAVE)
    if values.get('curlRadius', 0.0) > 0.0:
        per = max(per, values.get('curlTurns', 0.0) * SAMPLES_PER_TURN)
    if per <= 0.0:
        return 0
    per *= 1.0 + STYLE_RANDOM_FREQUENCY * values.get('styleRandom', 0.0)
    return min(int(math.ceil(per)) + 2, MAX_STYLE_SAMPLES)


def set_node_style(node, values):
    """Ghi thông số sóng, xoắn lên node (bỏ qua attr bị khoá hoặc bị nối)."""
    for attr, value in values.items():
        plug = node + '.' + attr
        if not cmds.attributeQuery(attr, node=node, exists=True):
            continue
        if not cmds.getAttr(plug, settable=True):
            continue
        if cmds.getAttr(plug) != value:
            cmds.setAttr(plug, value)


def _curve_shapes_by_index(node):
    """{chỉ số trong outCurves: shape Curve (tên dài)} của node."""
    result = {}
    pairs = cmds.listConnections(node + '.outCurves', source=False, destination=True,
                                 plugs=True, connections=True, shapes=True) or []
    for k in range(0, len(pairs) - 1, 2):
        own, target = pairs[k], pairs[k + 1]
        try:
            index = int(own.rsplit('[', 1)[1].rstrip(']'))
        except (IndexError, ValueError):
            continue
        shape = _long_name(target.split('.')[0])
        if shape:
            result[index] = shape
    return result


def ensure_style_samples(node, indices=None):
    """Tăng số điểm các Curve của node lên đủ thể hiện sóng, xoắn của từng Curve (không giảm).

    indices: chỉ xét các Curve này, None là mọi Curve của node. Ghi curveSamples từng Curve
    và đặt lại tweak theo số CV mới như ô CVs, nên phần chỉnh tay vẫn giữ. Trả về số Curve
    đã tăng số CV.
    """
    from SourceCode.Logic import guide_tool
    if not cmds.attributeQuery(guide_tool.FOLLOW_SAMPLES_ATTR, node=node, exists=True):
        return 0
    base = node_style(node)
    styles = curve_styles_array(node)
    shared_needed = style_samples(base)
    if not shared_needed and not any(v >= 0.0 for v in styles):
        return 0
    default = max(2, cmds.getAttr(node + '.sampleCount'))
    samples = list(cmds.getAttr(node + '.' + guide_tool.FOLLOW_SAMPLES_ATTR) or [])
    shapes = _curve_shapes_by_index(node)
    if indices is None:
        indices = sorted(shapes)
    # Gom theo số điểm cần có để mỗi nhóm ghi curveSamples một lần
    groups = {}
    for index in indices:
        shape = shapes.get(index)
        if not shape:
            continue
        start = index * STYLE_STRIDE
        if any(v >= 0.0 for v in styles[start:start + STYLE_STRIDE]):
            needed = style_samples(curve_style(node, index, base, styles))
        else:
            needed = shared_needed
        if not needed:
            continue
        current = samples[index] if index < len(samples) and samples[index] > 0 else default
        if current >= needed:
            continue
        count = current + 2
        tweak_indices = cmds.getAttr(shape + '.controlPoints', multiIndices=True) or []
        groups.setdefault(needed, []).append({
            'node': node, 'index': index, 'shape': shape, 'count': count,
            'tweaks': guide_tool._read_tweaks(shape, count) if tweak_indices else {},
            'tweak_indices': tweak_indices})
    total = 0
    for needed, items in sorted(groups.items()):
        guide_tool._rebuild_follow(items, needed + 2)
        total += len(items)
    return total


def _follow_link(shape):
    """(node mtHairFollow, chỉ số Curve trong node) nếu shape là Curve Generate, không thì None."""
    plugs = cmds.listConnections(shape + '.create', source=True, destination=False,
                                 plugs=True) or []
    for plug in plugs:
        node, attr = plug.split('.', 1)
        if not attr.startswith('outCurves[') or cmds.nodeType(node) != FOLLOW_NODE:
            continue
        try:
            return node, int(attr[len('outCurves['):].split(']')[0])
        except ValueError:
            continue
    return None


def selected_follow_curves():
    """{node mtHairFollow: tập chỉ số Curve} của các Curve Generate đang chọn.

    Nhận transform, shape, CV, group chứa Curve và đối tượng đang hilite. Vùng chọn không có
    Curve Generate nào thì trả về dict rỗng.
    """
    items = set(cmds.ls(selection=True, long=True, objectsOnly=True) or [])
    items.update(cmds.ls(hilite=True, long=True) or [])
    if not items:
        return {}
    items = list(items)
    shapes = set(cmds.ls(items, type='nurbsCurve', long=True) or [])
    shapes.update(cmds.listRelatives(items, allDescendents=True, type='nurbsCurve',
                                     fullPath=True) or [])
    result = {}
    for shape in shapes:
        link = _follow_link(shape)
        if link:
            result.setdefault(link[0], set()).add(link[1])
    return result


def style_targets():
    """Nơi ô sóng, xoắn tác động: danh sách (node mtHairFollow, chỉ số Curve hoặc None).

    Đang chọn Curve Generate: chỉ các Curve đó (chọn đủ mọi Curve của một node thì tính
    là cả node, None). Không chọn Curve Generate nào: mọi node trong scene, cả node.
    """
    selected = selected_follow_curves()
    if not selected:
        return [(node, None) for node in cmds.ls(type=FOLLOW_NODE) or []]
    targets = []
    for node in sorted(selected):
        if not cmds.objExists(node):
            continue
        indices = sorted(selected[node])
        if len(indices) >= curve_count(node):
            indices = None
        targets.append((node, indices))
    return targets


def first_selected_follow_curve(limit=20):
    """(node mtHairFollow, chỉ số Curve) của Curve Generate chọn đầu tiên, không có thì None.
    Chọn group thì chỉ số là None (thông số chung của node). Chỉ xét vài đối tượng đầu
    cho nhanh."""
    items = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    for item in items[:limit]:
        group = False
        if cmds.objectType(item, isType='nurbsCurve'):
            shapes = [item]
        else:
            shapes = cmds.listRelatives(item, shapes=True, type='nurbsCurve',
                                        fullPath=True) or []
            if not shapes:
                # Chọn group: lấy curve đầu tiên bên trong
                group = True
                shapes = (cmds.listRelatives(item, allDescendents=True, type='nurbsCurve',
                                             fullPath=True) or [])[:1]
        for shape in shapes:
            link = _follow_link(shape)
            if link:
                return (link[0], None) if group else link
    return None


# ---------------------------------------------------------------------------
# Sinh Curve
# ---------------------------------------------------------------------------

def generate(shape, count, cvs, length_random=0.0, default_length=None, seed=None,
             select=True, style=None):
    """Sinh Curve trên Proxy theo Mask và Guide.

    - Đang chọn face của Proxy: chỉ sinh trên các face đó (vẫn nhân với Mask nếu có).
    - Không chọn face: cần có Mask, sinh trên mọi chỗ Mask khác đen.
    - Chưa có Guide: Curve mọc thẳng theo pháp tuyến, dài default_length.

    Dáng Curve do node mtHairFollow tính từ các Guide gần nhất, nên chỉnh Guide thì Curve
    đổi theo ngay (cả sau khi Apply). Dời CV của từng Curve thì Maya giữ độ lệch đó (tweak)
    cộng lên dáng theo Guide. Delete History trên Curve thì Curve tách khỏi Guide.

    cvs: số CV của mỗi Curve (curve dựng bằng edit point nên có cvs - 2 điểm đi qua).
    length_random: độ dài ngẫu nhiên trong khoảng +-length_random (0..1).
    Curve sinh ra nằm trong group xem thử: Generate lại thì group xem thử cũ bị xoá
    (cùng bước undo), chỉ Apply mới giữ lại hẳn.
    select: chọn các Curve mới sau khi sinh.
    style: {attr: giá trị} sóng, xoắn ghi lên node (style_from_settings()); có sóng thì số
    điểm mỗi Curve tăng lên đủ thể hiện sóng (style_samples), không giảm dưới cvs.
    Trả về (group, danh sách Curve, số Curve xem thử cũ đã bị thay).
    """
    count = int(count)
    cvs = max(int(cvs), MIN_CVS)
    if count < 1:
        raise RuntimeError(u"Số Curve phải lớn hơn 0.")

    faces = selected_proxy_faces(shape)
    if faces is None and not has_mask(shape):
        raise MaskMissing(u"Chưa có Density Mask.")
    if faces is None and max(get_mask(shape) or [0.0]) <= 0.0:
        raise RuntimeError(u"Density Mask đang đen toàn bộ: hãy tô trắng vùng cần sinh Curve.")

    load_follow_plugin()
    roots = scatter_roots(shape, count, use_mask=True, faces=faces, seed=seed)
    if not roots:
        raise RuntimeError(u"Không có vùng nào để sinh Curve (Mask đen trên các Face đã chọn).")

    guides = _guide_roots()
    if not guides:
        cmds.warning(u"Chưa có Guide: Curve mọc thẳng theo pháp tuyến của Proxy.")
    if default_length is None:
        default_length = _diagonal(shape) * 0.15
    scales = [1.0 + random.uniform(-length_random, length_random) if length_random else 1.0
              for _ in roots]

    curves = []
    replaced = 0
    group = None
    progress = _Progress(len(roots))
    cmds.undoInfo(openChunk=True, chunkName=UNDO_CHUNK)
    try:
        replaced = discard_preview()
        sample_count = max(cvs - 2, style_samples(style) if style else 0)
        node = _create_follow_node(shape, roots, scales, guides, sample_count, default_length)
        if style:
            if has_style_attrs(node):
                set_node_style(node, style)
            else:
                cmds.warning(u"Plugin {} đang chạy bản cũ chưa có sóng, xoắn: mở scene mới "
                             u"hoặc khởi động lại Maya.".format(FOLLOW_PLUGIN))
        group = cmds.createNode('transform', name=PREVIEW_GROUP, skipSelect=True)
        cmds.addAttr(group, longName=PREVIEW_ATTR, attributeType='bool')
        cmds.setAttr(group + '.' + PREVIEW_ATTR, True)
        cmds.addAttr(group, longName=LINK_ATTR, attributeType='message')
        cmds.connectAttr(node + '.message', group + '.' + LINK_ATTR)
        group = cmds.ls(group, long=True)[0]
        for index, (root, _) in enumerate(roots):
            curve = cmds.createNode('transform', name=GENERATED_CURVE, parent=group,
                                    skipSelect=True)
            curve_shape = cmds.createNode('nurbsCurve', name=curve.split('|')[-1] + 'Shape',
                                          parent=curve, skipSelect=True)
            cmds.connectAttr('{}.outCurves[{}]'.format(node, index), curve_shape + '.create')
            cmds.xform(curve, worldSpace=True, pivots=(root.x, root.y, root.z))
            curves.append(curve)
            if progress.step():
                break
        if select and curves:
            cmds.select(curves, replace=True)
        else:
            cmds.select(clear=True)
    finally:
        progress.end()
        cmds.undoInfo(closeChunk=True)
    return group, curves, replaced


def preview_groups():
    """Các group Curve đang xem thử (chưa Apply)."""
    groups = cmds.ls('*.' + PREVIEW_ATTR, objectsOnly=True, long=True, recursive=True) or []
    return [g for g in groups if cmds.getAttr(g + '.' + PREVIEW_ATTR)]


def _curves_in(groups):
    shapes = cmds.listRelatives(groups, allDescendents=True, type='nurbsCurve',
                                fullPath=True) or []
    return list(set(cmds.listRelatives(shapes, parent=True, fullPath=True) or []))


def discard_preview():
    """Xoá các Curve đang xem thử cùng node mtHairFollow của chúng, trả về số Curve đã xoá."""
    groups = preview_groups()
    if not groups:
        return 0
    count = len(_curves_in(groups))
    nodes = follow_nodes(groups)
    cmds.delete(groups)
    nodes = [n for n in nodes if cmds.objExists(n)]
    if nodes:
        cmds.delete(nodes)
    return count


def apply_preview(shape):
    """Giữ hẳn các Curve đang xem thử và xoá Density Mask (lần Generate sau là lần mới,
    phải tô Mask lại). Curve đã Apply vẫn bám theo Guide. Trả về (danh sách group đã Apply,
    số Curve)."""
    groups = preview_groups()
    if not groups:
        return [], 0
    count = len(_curves_in(groups))
    applied = []
    cmds.undoInfo(openChunk=True, chunkName=APPLY_CHUNK)
    try:
        # Đang tô Mask thì thoát tool tô trước khi xoá attr đang được tô
        ctx = cmds.currentCtx()
        if cmds.artAttrCtx(ctx, exists=True):
            cmds.setToolTo('selectSuperContext')
        for group in groups:
            cmds.deleteAttr(group + '.' + PREVIEW_ATTR)
            applied.append(cmds.rename(group, GENERATED_GROUP))
        if shape:
            delete_mask(shape)
    finally:
        cmds.undoInfo(closeChunk=True)
    return applied, count


class _Progress(object):
    """Thanh tiến trình chính của Maya, bấm Esc để dừng giữa chừng."""

    def __init__(self, total):
        self.bar = None
        self.count = 0
        if cmds.about(batch=True):
            return
        try:
            self.bar = mel.eval('$tmp = $gMainProgressBar')
            cmds.progressBar(self.bar, edit=True, beginProgress=True, isInterruptable=True,
                             status=u"Đang sinh Curve...", maxValue=max(total, 1))
        except RuntimeError:
            self.bar = None

    def step(self):
        """Tăng một bước, trả về True nếu người dùng bấm Esc."""
        self.count += 1
        if not self.bar or self.count % 20:
            return False
        cmds.progressBar(self.bar, edit=True, step=20)
        return cmds.progressBar(self.bar, query=True, isCancelled=True)

    def end(self):
        if self.bar:
            cmds.progressBar(self.bar, edit=True, endProgress=True)
