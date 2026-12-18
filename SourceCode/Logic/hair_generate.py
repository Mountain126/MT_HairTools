# -*- coding: utf-8 -*-
"""Sinh Curve theo Guide trên Proxy Mesh, mật độ quy định bằng Density Mask (giống XGen).

- Density Mask: một giá trị 0..1 cho mỗi đỉnh của Proxy, lưu trong attr doubleArray
  `mtDensityMask` trên shape của Proxy (lưu cùng scene). Tô bằng Paint Attributes Tool
  (Artisan) của Maya: trắng sinh nhiều, đen không sinh. Có thể nhập ảnh greyscale theo UV.
- Sinh Curve: gốc rải trên bề mặt theo mật độ của Mask (rải đều kiểu blue noise bằng
  cách loại bớt điểm, Yuksel 2015), dáng và độ dài nội suy từ các Guide gần nhất.
"""
from __future__ import division
from __future__ import unicode_literals

import bisect
import ctypes
import heapq
import math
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

# Số điểm ứng viên = CANDIDATE_RATIO x số Curve, rồi loại dần còn đúng số Curve
CANDIDATE_RATIO = 5
# Mật độ nhỏ nhất dùng khi tính bán kính loại điểm (tránh bán kính quá lớn ở vùng gần đen)
MIN_DENSITY = 0.05
# Số Guide gần nhất dùng để nội suy dáng Curve
GUIDE_NEIGHBORS = 4
# Khoảng đẩy CV ra khỏi Proxy, tính theo đường chéo bounding box của Proxy
COLLIDE_OFFSET_RATIO = 0.002
# Kiểm tra Curve chìm vào Proxy: số mẫu giữa hai điểm liền nhau và số lần nâng điểm tối đa
REFINE_SAMPLES = 4
REFINE_ITERATIONS = 4
# Số CV tối thiểu của Curve (degree 3)
MIN_CVS = 4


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
    """Chọn Proxy và mở Paint Attributes Tool đang tô attr Mask, hiện màu trắng đen."""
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
    # Mở bảng Tool Settings để đổi Value (1 trắng, 0 đen), Radius, Flood
    try:
        cmds.toolPropertyWindow()
    except RuntimeError:
        pass
    return ctx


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
# Nội suy dáng theo Guide
# ---------------------------------------------------------------------------

def _safe_orthogonal(direction, normal):
    """Thành phần của direction vuông góc với normal; suy biến thì lấy một trục bất kỳ."""
    vec = direction - normal * (direction * normal)
    if vec.length() < 1e-6:
        fallback = om2.MVector(1, 0, 0)
        if abs(normal * fallback) > 0.99:
            fallback = om2.MVector(0, 1, 0)
        vec = fallback - normal * (fallback * normal)
    return vec.normal()


def _frame_matrix(x_axis, y_axis, origin):
    z_axis = (x_axis ^ y_axis).normal()
    return om2.MMatrix([x_axis.x, x_axis.y, x_axis.z, 0.0,
                        y_axis.x, y_axis.y, y_axis.z, 0.0,
                        z_axis.x, z_axis.y, z_axis.z, 0.0,
                        origin.x, origin.y, origin.z, 1.0])


class _ProxySurface(object):
    """Tra điểm gần nhất trên Proxy nhanh bằng MMeshIntersector."""

    def __init__(self, shape):
        dag_path = _dag_path(shape)
        self.matrix = dag_path.inclusiveMatrix()
        # Pháp tuyến đổi sang world bằng ma trận nghịch đảo chuyển vị (đúng cả khi scale lệch)
        self.normal_matrix = self.matrix.inverse().transpose()
        self.intersector = om2.MMeshIntersector()
        self.intersector.create(dag_path.node(), self.matrix)

    def closest(self, point):
        """(điểm gần nhất, pháp tuyến) trong world space.

        point là world space; MMeshIntersector trả kết quả theo object space của mesh.
        """
        hit = self.intersector.getClosestPoint(point)
        world_point = om2.MPoint(hit.point) * self.matrix
        world_normal = om2.MVector(hit.normal) * self.normal_matrix
        return world_point, world_normal.normal()


def guide_samples(surface, sample_count):
    """Dữ liệu các Guide: gốc, hướng tiếp tuyến và sample_count điểm cách đều theo độ dài
    (trong hệ trục riêng của Guide: Y theo pháp tuyến Proxy, X hướng về ngọn)."""
    data = []
    for guide in guide_display.all_guides():
        shape = guide_display.curve_shape(guide)
        if not shape:
            continue
        try:
            fn = om2.MFnNurbsCurve(_dag_path(shape))
        except RuntimeError:
            continue
        length = fn.length()
        if length < 1e-6:
            continue
        root = fn.cvPosition(0, om2.MSpace.kWorld)
        _, normal = surface.closest(root)
        tip = fn.getPointAtParam(fn.findParamFromLength(length), om2.MSpace.kWorld)
        x_axis = _safe_orthogonal(tip - root, normal)
        inverse = _frame_matrix(x_axis, normal, root).inverse()
        local = []
        for k in range(sample_count):
            fraction = k / float(sample_count - 1)
            param = fn.findParamFromLength(length * fraction)
            local.append(om2.MVector(fn.getPointAtParam(param, om2.MSpace.kWorld) * inverse))
        data.append({'root': om2.MPoint(root), 'tangent': x_axis, 'local': local})
    return data


def _guide_weights(root, guides):
    """Trọng số các Guide gần nhất (Shepard có bán kính: trọng số về 0 khi Guide rời
    nhóm gần nhất, nên dáng Curve chuyển mượt giữa các vùng)."""
    distances = sorted((root.distanceTo(g['root']), index) for index, g in enumerate(guides))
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


def interpolate_points(root, normal, guides, sample_count, length_scale=1.0):
    """Các điểm (world) của một Curve mọc tại root, dáng trộn từ các Guide gần nhất."""
    weights = _guide_weights(root, guides)
    tangent = om2.MVector(0, 0, 0)
    local = [om2.MVector(0, 0, 0) for _ in range(sample_count)]
    for index, weight in weights:
        guide = guides[index]
        tangent += guide['tangent'] * weight
        for k in range(sample_count):
            local[k] += guide['local'][k] * weight
    matrix = _frame_matrix(_safe_orthogonal(tangent, normal), normal, root)
    return [om2.MPoint(vec * length_scale) * matrix for vec in local]


def _push_out(points, surface, offset):
    """Điểm sau gốc nằm trong Proxy thì đẩy ra ngoài bề mặt một khoảng offset."""
    for k in range(1, len(points)):
        closest, normal = surface.closest(points[k])
        if (points[k] - closest) * normal < offset * 0.5:
            points[k] = closest + normal * offset


def _ep_curve(points):
    """Curve degree 3 đi qua các điểm (tham số đều: điểm k ở tham số k), tạo trong bộ nhớ.

    Trả về (MFnNurbsCurve, data): phải giữ data còn sống, data bị thu hồi thì curve hỏng.
    """
    data = om2.MFnNurbsCurveData().create()
    fn = om2.MFnNurbsCurve()
    point_array = om2.MPointArray()
    for p in points:
        point_array.append(p)
    fn.createWithEditPoints(point_array, 3, om2.MFnNurbsCurve.kOpen, False, False, True, data)
    return fn, data


def fit_outside(points, surface, offset, iterations=REFINE_ITERATIONS):
    """Dựng curve đi qua points, giữ cả đoạn giữa các điểm nằm ngoài Proxy.

    Lấy mẫu từng đoạn giữa hai điểm; mẫu nào chìm thì nâng hai điểm hai đầu đoạn (trừ gốc)
    theo pháp tuyến, chia theo vị trí mẫu trong đoạn, rồi dựng lại. Trả về (CV, knot).
    """
    points = list(points)
    _push_out(points, surface, offset)
    fn, data = _ep_curve(points)
    for _ in range(iterations):
        lifts = [om2.MVector(0, 0, 0) for _ in points]
        moved = False
        for span in range(len(points) - 1):
            for j in range(1, REFINE_SAMPLES + 1):
                t = j / float(REFINE_SAMPLES + 1)
                sample = fn.getPointAtParam(span + t, om2.MSpace.kObject)
                closest, normal = surface.closest(sample)
                depth = offset * 0.5 - (sample - closest) * normal
                if depth <= 0.0:
                    continue
                moved = True
                # Gốc phải nằm yên trên bề mặt: đoạn đầu dồn hết cho điểm thứ hai
                share = (1.0 - t, t) if span > 0 else (0.0, 1.0)
                for index, part in ((span, share[0]), (span + 1, share[1])):
                    lift = normal * (depth * part * 1.5)
                    if lift.length() > lifts[index].length():
                        lifts[index] = lift
        if not moved:
            break
        for index in range(1, len(points)):
            points[index] += lifts[index]
        fn, data = _ep_curve(points)
    return [(p.x, p.y, p.z) for p in fn.cvPositions(om2.MSpace.kObject)], list(fn.knots())


def straight_points(root, normal, length, sample_count):
    step = length / float(sample_count - 1)
    return [root + normal * (step * k) for k in range(sample_count)]


# ---------------------------------------------------------------------------
# Sinh Curve
# ---------------------------------------------------------------------------

def generate(shape, count, cvs, length_random=0.0, default_length=None, seed=None,
             select=True):
    """Sinh Curve trên Proxy theo Mask và Guide.

    - Đang chọn face của Proxy: chỉ sinh trên các face đó (vẫn nhân với Mask nếu có).
    - Không chọn face: cần có Mask, sinh trên mọi chỗ Mask khác đen.
    - Chưa có Guide: Curve mọc thẳng theo pháp tuyến, dài default_length.

    cvs: số CV của mỗi Curve (curve dựng bằng edit point nên có cvs - 2 điểm đi qua).
    length_random: độ dài ngẫu nhiên trong khoảng +-length_random (0..1).
    Curve sinh ra nằm trong group xem thử: Generate lại thì group xem thử cũ bị xoá
    (cùng bước undo), chỉ Apply mới giữ lại hẳn.
    select: chọn các Curve mới sau khi sinh.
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

    roots = scatter_roots(shape, count, use_mask=True, faces=faces, seed=seed)
    if not roots:
        raise RuntimeError(u"Không có vùng nào để sinh Curve (Mask đen trên các Face đã chọn).")

    sample_count = cvs - 2
    surface = _ProxySurface(shape)
    offset = _diagonal(shape) * COLLIDE_OFFSET_RATIO
    guides = guide_samples(surface, sample_count)
    if not guides:
        cmds.warning(u"Chưa có Guide: Curve mọc thẳng theo pháp tuyến của Proxy.")
        if default_length is None:
            default_length = _diagonal(shape) * 0.15

    curves = []
    replaced = 0
    progress = _Progress(len(roots))
    cmds.undoInfo(openChunk=True, chunkName=UNDO_CHUNK)
    try:
        replaced = discard_preview()
        for root, normal in roots:
            scale = 1.0 + random.uniform(-length_random, length_random) if length_random else 1.0
            if guides:
                points = interpolate_points(root, normal, guides, sample_count, scale)
            else:
                points = straight_points(root, normal, default_length * scale, sample_count)
            # Cả đường Curve (không chỉ các điểm) nằm ngoài Proxy
            cv_points, knots = fit_outside(points, surface, offset)
            curve = cmds.curve(degree=3, point=cv_points, knot=knots, name=GENERATED_CURVE)
            cmds.xform(curve, worldSpace=True, pivots=(root.x, root.y, root.z))
            curves.append(curve)
            if progress.step():
                break
        group = None
        if curves:
            group = cmds.group(empty=True, name=PREVIEW_GROUP)
            cmds.addAttr(group, longName=PREVIEW_ATTR, attributeType='bool')
            cmds.setAttr(group + '.' + PREVIEW_ATTR, True)
            curves = cmds.parent(curves, group)
            if select:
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
    """Xoá các Curve đang xem thử, trả về số Curve đã xoá."""
    groups = preview_groups()
    if not groups:
        return 0
    count = len(_curves_in(groups))
    cmds.delete(groups)
    return count


def apply_preview(shape):
    """Giữ hẳn các Curve đang xem thử và xoá Density Mask (lần Generate sau là lần mới,
    phải tô Mask lại). Trả về (danh sách group đã Apply, số Curve)."""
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
