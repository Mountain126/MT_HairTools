# -*- coding: utf-8 -*-
"""Phần tính toán của Fit To Hair Block: tìm dáng mới cho Curve theo khối tóc mẫu.

Chỉ dùng Python thuần và maya.api.OpenMaya (tìm điểm gần nhất, bắn tia), không cần numpy
hay scipy, không đọc và không sửa gì trong scene. Phần làm việc với scene ở hair_fit.py.

Ba nguyên tắc:
1. Gốc quyết định hướng: chiếu gốc lên mặt khối tóc, lấy hướng chảy của lọn ngay tại đó rồi
   bám đúng lọn đó tới ngọn. Không ghép Curve với lọn trên toàn đầu, vì ghép kiểu đó kéo
   Curve sang lọn không mọc từ gốc của nó.
2. Phân lớp theo quãng tóc phủ từ phía đường rẽ ngôi xuống tới gốc: ngắn là lớp ngoài (lên
   mặt khối tóc sớm), dài là lớp trong, ở giữa thì pha dần.
3. Lớp trong rời da đầu từ từ, nằm dưới lớp ngoài, vẫn uốn theo lọn.

Mọi toạ độ ở đây là "đầu chuẩn": trục Y hướng lên, gốc toạ độ ở đỉnh đầu, đơn vị cm trên cái
đầu đã dùng để rút ra các ngưỡng. Class Frame đổi qua lại với toạ độ scene, nên đầu to nhỏ,
scene Y-up hay Z-up, mặt quay hướng nào cũng dùng chung được một bộ ngưỡng.
"""
from __future__ import division, unicode_literals

import math
import random

import maya.api.OpenMaya as om2


# Bề ngang sọ (cm) của đầu chuẩn, đo ở lát cắt dưới đỉnh đầu SLAB cm
REF_WIDTH = 13.35
SLAB = (5.0, 5.75, 6.5)

# Độ cao so với đỉnh đầu (cm) của đầu chuẩn
Y_CROWN = -4.93       # trên mức này là vùng đỉnh, tóc nằm ngang
Y_PART = -2.93        # đường rẽ ngôi nằm trên mức này
Y_HIGH_ROOT = -8.9    # gốc trên mức này thì Curve không được quá ngắn
Y_LOW_LINE = -5.9     # lọn bắt đầu lộ ra dưới mức này là lọn của lớp dưới
Y_TEMPLE = -7.9       # gốc trên mức này nằm trên rãnh thì lấy hướng lọn bên cạnh
Y_TIP = -18.4         # lọn dừng thấp hơn mức này coi như đã tới ngọn

CELL = 0.2            # cỡ ô gom điểm trên mặt khối tóc (cm)
STEP = 0.2            # bước lần theo lọn (cm)
MAX_LINE = 38.0       # lọn dài nhất được lần theo (cm)
SEEDS = 16            # số đường thử cho mỗi gốc
LOW_LINES = 2200      # số điểm thử khi tìm các lọn lộ ra ở phía dưới


class Cancelled(Exception):
    """Người dùng bấm Esc."""


def _no_tick(_fraction):
    pass


# ---------------------------------------------------------------------------
# Vector (tuple 3 số)
# ---------------------------------------------------------------------------

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _len(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _dist(a, b):
    x = a[0] - b[0]
    y = a[1] - b[1]
    z = a[2] - b[2]
    return math.sqrt(x * x + y * y + z * z)


def _unit(a):
    k = 1.0 / (math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]) + 1e-12)
    return (a[0] * k, a[1] * k, a[2] * k)


def _flat(a, n):
    """Phần của a nằm trong mặt phẳng vuông góc n, dài 1."""
    return _unit(_add(a, n, -_dot(a, n)))


def _tangents(n):
    """Hai vector đơn vị vuông góc nhau và vuông góc n."""
    ax, ay, az = abs(n[0]), abs(n[1]), abs(n[2])
    if ax <= ay and ax <= az:
        u = (0.0, n[2], -n[1])
    elif ay <= az:
        u = (-n[2], 0.0, n[0])
    else:
        u = (n[1], -n[0], 0.0)
    u = _unit(u)
    return u, _cross(n, u)


def _main_axis(a, b, c):
    """Ma trận đối xứng [[a, b], [b, c]]: góc của trục lớn và độ rõ hướng (0 tới 1)."""
    half = 0.5 * (a - c)
    r = math.sqrt(half * half + b * b)
    return 0.5 * math.atan2(b, half), r / (0.5 * (a + c) + 1e-12)


def _ramp(x, a, b):
    """0 ở a, 1 ở b, chuyển mềm ở giữa."""
    t = min(max((x - a) / max(b - a, 1e-6), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


# ---------------------------------------------------------------------------
# Đường gấp khúc và curve B-spline
# ---------------------------------------------------------------------------

def _arc(points):
    total = 0.0
    out = [0.0]
    for a, b in zip(points[:-1], points[1:]):
        total += _dist(a, b)
        out.append(total)
    return out


def resample(points, step=0.1, least=20):
    """Chia lại đường thành các điểm cách đều khoảng step."""
    arc = _arc(points)
    count = max(least, int(arc[-1] / step))
    out = []
    j = 0
    last = len(points) - 2
    for i in range(count):
        s = arc[-1] * i / (count - 1)
        while j < last and arc[j + 1] < s:
            j += 1
        t = (s - arc[j]) / (arc[j + 1] - arc[j] + 1e-12)
        a, b = points[j], points[j + 1]
        t = min(max(t, 0.0), 1.0)
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t))
    return out


def _kernel(sigma):
    size = max(1, int(4.0 * sigma + 0.5))
    w = [math.exp(-0.5 * (i / sigma) ** 2) for i in range(-size, size + 1)]
    total = sum(w)
    return size, [v / total for v in w]


def _blur(values, sigma):
    """Làm mượt dãy số, hai đầu lặp lại giá trị cuối."""
    size, w = _kernel(sigma)
    ext = [values[0]] * size + list(values) + [values[-1]] * size
    span = range(len(w))
    return [sum([ext[i + k] * w[k] for k in span]) for i in range(len(values))]


def _blur3(points, sigma):
    return list(zip(*[_blur([p[k] for p in points], sigma) for k in range(3)]))


def _smooth_line(points, sigma=3.0):
    """Làm mượt đường mà không kéo co hai đầu (lật đối xứng qua điểm đầu, điểm cuối)."""
    size = min(int(3 * sigma), len(points) - 1)
    head = [_add(_add(points[0], points[0]), points[i], -1.0) for i in range(size, 0, -1)]
    tail = [_add(_add(points[-1], points[-1]), points[-1 - i], -1.0) for i in range(1, size + 1)]
    return _blur3(head + list(points) + tail, sigma)[size:size + len(points)]


def uniform_knots(count, degree=3):
    """Knot kẹp hai đầu, cách đều, theo cách ghi của Maya (count + degree - 1 giá trị)."""
    spans = count - degree
    return [0.0] * degree + [float(i) for i in range(1, spans)] + [float(spans)] * degree


class Spline(object):
    """Hàm cơ sở B-spline của một curve hở, dùng đúng knot của curve trong Maya."""

    def __init__(self, count, degree=3, knots=None):
        self.count = count
        self.degree = degree
        knots = list(knots) if knots else uniform_knots(count, degree)
        self.knots = [knots[0]] + knots + [knots[-1]]
        self.start = self.knots[degree]
        self.end = self.knots[count]

    def basis(self, u):
        """(chỉ số CV đầu tiên, degree + 1 trọng số) tại u trong đoạn 0 tới 1."""
        d, k = self.degree, self.knots
        t = self.start + (self.end - self.start) * min(max(u, 0.0), 1.0)
        lo, hi = d, self.count - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if k[mid] <= t:
                lo = mid
            else:
                hi = mid - 1
        n = [1.0]
        for j in range(1, d + 1):
            saved = 0.0
            row = []
            for r in range(j):
                right = k[lo + r + 1] - t
                left = t - k[lo + 1 - j + r]
                term = n[r] / (right + left) if right + left > 1e-12 else 0.0
                row.append(saved + right * term)
                saved = left * term
            row.append(saved)
            n = row
        return lo - d, n

    def table(self, samples):
        return [self.basis(i / (samples - 1.0)) for i in range(samples)]

    def points(self, cvs, samples=120):
        return self.points_from(cvs, self.table(samples))

    @staticmethod
    def points_from(cvs, table):
        out = []
        for first, w in table:
            x = y = z = 0.0
            for k, v in enumerate(w):
                c = cvs[first + k]
                x += c[0] * v
                y += c[1] * v
                z += c[2] * v
            out.append((x, y, z))
        return out

    def fit(self, points, rounds=4):
        """CV để curve đi sát đường points, giữ đúng điểm đầu và điểm cuối."""
        points = list(points)
        n = self.count
        arc = _arc(points)
        ts = [a / (arc[-1] + 1e-12) for a in arc]
        dense = self.table(400)
        cvs = None
        for step in range(rounds):
            size = n - 2
            mat = [[0.0] * size for _ in range(size)]
            rhs = [[0.0, 0.0, 0.0] for _ in range(size)]
            for p, t in zip(points, ts):
                first, w = self.basis(t)
                rest = p
                inner = []
                for k, v in enumerate(w):
                    i = first + k
                    if i == 0:
                        rest = _add(rest, points[0], -v)
                    elif i == n - 1:
                        rest = _add(rest, points[-1], -v)
                    else:
                        inner.append((i - 1, v))
                for i, v in inner:
                    row = mat[i]
                    for j, q in inner:
                        row[j] += v * q
                    r = rhs[i]
                    r[0] += v * rest[0]
                    r[1] += v * rest[1]
                    r[2] += v * rest[2]
            cvs = [points[0]] + _solve(mat, rhs, self.degree) + [points[-1]]
            if step == rounds - 1:
                break
            # Chỉnh lại tham số: mỗi điểm lấy vị trí gần nhất trên curve vừa khớp, chỉ đi tới
            line = self.points_from(cvs, dense)
            j = 0
            top = len(line) - 1
            for i in range(1, len(points) - 1):
                p = points[i]
                best = _dist(p, line[j])
                k = j
                while k < top and k < j + 30:
                    k += 1
                    d = _dist(p, line[k])
                    if d < best:
                        best = d
                        j = k
                ts[i] = j / float(top)
        return cvs


def _solve(mat, rhs, band):
    """Giải hệ đối xứng dạng dải (ma trận của bài toán bình phương tối thiểu)."""
    n = len(mat)
    for i in range(n):
        mat[i][i] += 1e-9
    for i in range(n):
        pivot = mat[i][i]
        for r in range(i + 1, min(n, i + band + 1)):
            f = mat[r][i] / pivot
            if not f:
                continue
            for c in range(i, min(n, i + band + 1)):
                mat[r][c] -= f * mat[i][c]
            for k in range(3):
                rhs[r][k] -= f * rhs[i][k]
    out = [None] * n
    for i in range(n - 1, -1, -1):
        v = list(rhs[i])
        for c in range(i + 1, min(n, i + band + 1)):
            for k in range(3):
                v[k] -= mat[i][c] * out[c][k]
        out[i] = (v[0] / mat[i][i], v[1] / mat[i][i], v[2] / mat[i][i])
    return out


# ---------------------------------------------------------------------------
# Lưới tra điểm lân cận
# ---------------------------------------------------------------------------

class Grid(object):
    def __init__(self, cell):
        self.cell = cell
        self.data = {}

    def add(self, point, item):
        c = self.cell
        key = (int(point[0] // c), int(point[1] // c), int(point[2] // c))
        self.data.setdefault(key, []).append(item)

    def near(self, point, radius):
        """Các phần tử nằm trong những ô chạm khối lập phương quanh point (chưa lọc khoảng cách)."""
        c = self.cell
        get = self.data.get
        out = []
        ys = range(int((point[1] - radius) // c), int((point[1] + radius) // c) + 1)
        zs = range(int((point[2] - radius) // c), int((point[2] + radius) // c) + 1)
        for x in range(int((point[0] - radius) // c), int((point[0] + radius) // c) + 1):
            for y in ys:
                for z in zs:
                    found = get((x, y, z))
                    if found:
                        out += found
        return out


# ---------------------------------------------------------------------------
# Quy đổi về đầu chuẩn
# ---------------------------------------------------------------------------

class Frame(object):
    """Đổi toạ độ scene (cm) sang đầu chuẩn và ngược lại, đo từ mesh đầu."""

    def __init__(self, points, triangles, z_up=False):
        self.z_up = z_up
        pts = [self._turn(p) for p in points]
        top = max(p[1] for p in pts)
        width = max(p[0] for p in pts) - min(p[0] for p in pts)
        edges = set()
        for i in range(0, len(triangles), 3):
            a, b, c = triangles[i], triangles[i + 1], triangles[i + 2]
            edges.add((a, b) if a < b else (b, a))
            edges.add((b, c) if b < c else (c, b))
            edges.add((c, a) if c < a else (a, c))
        scale = width / 18.0
        box = None
        for _ in range(30):
            box = self._slab(pts, edges, top, scale) or box
            if box is None:
                break
            new = box[0] / REF_WIDTH
            if new < 1e-6:
                break
            done = abs(new - scale) < 1e-4 * scale
            scale = new
            if done:
                break
        if box is None or scale < 1e-6:
            raise ValueError("Không đo được kích thước đầu từ Head Mesh.")
        self.scale = scale
        self.origin = (box[1], top, box[2])

    @staticmethod
    def _slab(pts, edges, top, scale):
        """(bề ngang sọ, tâm x, tâm z) của lát cắt ngang sọ. Sọ dài từ trước ra sau hơn là bề
        ngang, nên bề ngang là bề hẹp nhất khi xoay thước đo: không cần biết mặt quay hướng nào."""
        lo = top - SLAB[-1] * scale
        hi = top - SLAB[0] * scale
        planes = [top - s * scale for s in SLAB]
        cut = []
        for i, j in edges:
            a, b = pts[i], pts[j]
            if (a[1] < lo and b[1] < lo) or (a[1] > hi and b[1] > hi):
                continue
            for y in planes:
                if (a[1] - y) * (b[1] - y) < 0:
                    t = (y - a[1]) / (b[1] - a[1])
                    cut.append((a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t))
        if not cut:
            return None
        best = None
        for step in range(36):
            c, s = math.cos(math.pi * step / 36), math.sin(math.pi * step / 36)
            across = [p[0] * c + p[1] * s for p in cut]
            wide = max(across) - min(across)
            if best is None or wide < best[0]:
                along = [p[1] * c - p[0] * s for p in cut]
                u, v = 0.5 * (max(across) + min(across)), 0.5 * (max(along) + min(along))
                best = (wide, u * c - v * s, u * s + v * c)
        return best

    def _turn(self, p):
        return (p[0], p[2], -p[1]) if self.z_up else (p[0], p[1], p[2])

    def to_ref(self, p):
        p = self._turn(p)
        o, s = self.origin, self.scale
        return ((p[0] - o[0]) / s, (p[1] - o[1]) / s, (p[2] - o[2]) / s)

    def to_scene(self, p):
        o, s = self.origin, self.scale
        p = (p[0] * s + o[0], p[1] * s + o[1], p[2] * s + o[2])
        return (p[0], -p[2], p[1]) if self.z_up else p


def _mesh_data(points, triangles):
    """Mesh tạm chỉ nằm trong bộ nhớ, không tạo node nào trong scene."""
    data = om2.MFnMeshData().create()
    fn = om2.MFnMesh()
    fn.create(om2.MPointArray([om2.MPoint(*p) for p in points]),
              om2.MIntArray([3] * (len(triangles) // 3)), om2.MIntArray(triangles), parent=data)
    return data, fn


class Head(object):
    """Da đầu: khoảng cách có dấu và pháp tuyến."""

    def __init__(self, points, triangles):
        self.data, self.fn = _mesh_data(points, triangles)
        self.mesh = om2.MMeshIntersector()
        self.mesh.create(self.data, om2.MMatrix())

    def closest(self, p):
        """(khoảng cách có dấu, hướng ra khỏi da đầu) tại p; âm là nằm trong đầu."""
        hit = self.mesh.getClosestPoint(om2.MPoint(p[0], p[1], p[2]), 1e6)
        q, n = hit.point, hit.normal
        x, y, z = p[0] - q.x, p[1] - q.y, p[2] - q.z
        d = math.sqrt(x * x + y * y + z * z)
        sign = 1.0 if x * n.x + y * n.y + z * n.z >= 0 else -1.0
        if d < 0.05:
            return sign * d, (n.x, n.y, n.z)
        k = sign / d
        return sign * d, (x * k, y * k, z * k)

    def normal(self, p, radius=0.5):
        """Pháp tuyến da đầu quanh p, lấy trung bình cho đỡ phụ thuộc từng mặt."""
        out = (0.0, 0.0, 0.0)
        for o in ((0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            hit = self.mesh.getClosestPoint(om2.MPoint(p[0] + o[0] * radius, p[1] + o[1] * radius,
                                                       p[2] + o[2] * radius), 1e6)
            out = (out[0] + hit.normal.x, out[1] + hit.normal.y, out[2] + hit.normal.z)
        return _unit(out)


# ---------------------------------------------------------------------------
# Mặt ngoài khối tóc và hướng chảy của lọn
# ---------------------------------------------------------------------------

def _debris(count, triangles):
    """Đánh dấu đỉnh thuộc các mảnh vụn rời (rất ít đỉnh so với cả khối)."""
    parent = list(range(count))
    for i in range(0, len(triangles), 3):
        a = triangles[i]
        for b in (triangles[i + 1], triangles[i + 2]):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            while parent[b] != b:
                parent[b] = parent[parent[b]]
                b = parent[b]
            if a != b:
                parent[b] = a
    size = {}
    root = [0] * count
    for i in range(count):
        a = i
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        root[i] = a
        size[a] = size.get(a, 0) + 1
    least = min(200, 0.002 * count)
    bad = [size[r] < least for r in root]
    # Khối tóc ghép từ toàn mảnh nhỏ thì giữ hết
    return None if sum(bad) > 0.5 * count else bad


def _directions(count):
    """Các hướng nhìn trải đều, bỏ hướng nhìn từ dưới lên."""
    out = []
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(count):
        y = 1.0 - 2.0 * (i + 0.5) / count
        r = math.sqrt(1.0 - y * y)
        if y > -0.7:
            out.append((r * math.cos(i * golden), y, r * math.sin(i * golden)))
    random.Random(1).shuffle(out)
    return out


class Surface(object):
    """Mặt ngoài khối tóc dạng các điểm mẫu cách nhau khoảng CELL.

    P: vị trí, N: pháp tuyến, D: hướng lọn (chưa có chiều), C: độ rõ hướng, R: dương là sống
    lọn, âm là rãnh giữa hai lọn, G: điểm dùng được để dẫn Curve.
    """

    def __init__(self, points, normals, triangles, head, tick=_no_tick):
        self.head = head
        samples = self._gather(points, normals, triangles)
        tick(0.15)
        self._keep_outer(samples, points, triangles, tick)
        if len(self.P) < 100:
            raise ValueError("Không tìm được mặt ngoài của Hair Block, hãy kiểm tra lại mesh.")
        tick(0.45)
        self._flow(tick)
        self._mark_good()
        tick(1.0)

    @staticmethod
    def _gather(points, normals, triangles):
        """Gom đỉnh vào các ô CELL, mỗi ô tách riêng những mặt quay về hướng khác nhau.
        Trả về list [số đỉnh, tổng vị trí x3, tổng pháp tuyến x3, tổng tích pháp tuyến x6]."""
        bad = _debris(len(points), triangles)
        cells = {}
        out = []

        def put(p, n):
            key = (int(p[0] // CELL), int(p[1] // CELL), int(p[2] // CELL))
            here = cells.get(key)
            if here is None:
                here = cells[key] = []
            nx, ny, nz = n
            for s in here:
                if (s[4] * nx + s[5] * ny + s[6] * nz) > 0.5 * s[0]:
                    break
            else:
                s = [0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
                here.append(s)
                out.append(s)
            s[0] += 1
            s[1] += p[0]
            s[2] += p[1]
            s[3] += p[2]
            s[4] += nx
            s[5] += ny
            s[6] += nz
            s[7] += nx * nx
            s[8] += nx * ny
            s[9] += nx * nz
            s[10] += ny * ny
            s[11] += ny * nz
            s[12] += nz * nz

        for i in range(len(points)):
            if bad is None or not bad[i]:
                put(points[i], normals[i])
        # Khối tóc ít mặt: chấm thêm điểm trên các tam giác lớn hơn ô
        limit = (1.5 * CELL) ** 2
        for i in range(0, len(triangles), 3):
            a, b, c = triangles[i], triangles[i + 1], triangles[i + 2]
            if bad is not None and bad[a]:
                continue
            pa, pb, pc = points[a], points[b], points[c]
            x, y, z = pa[0] - pb[0], pa[1] - pb[1], pa[2] - pb[2]
            far = x * x + y * y + z * z
            x, y, z = pc[0] - pb[0], pc[1] - pb[1], pc[2] - pb[2]
            far = max(far, x * x + y * y + z * z)
            x, y, z = pa[0] - pc[0], pa[1] - pc[1], pa[2] - pc[2]
            far = max(far, x * x + y * y + z * z)
            if far <= limit:
                continue
            n = min(200, int(math.sqrt(far) / CELL) + 1)
            na, nb, nc = normals[a], normals[b], normals[c]
            for j in range(n):
                for k in range(n - j):
                    u = (j + 1 / 3.0) / n
                    v = (k + 1 / 3.0) / n
                    w = 1.0 - u - v
                    put((pa[0] * w + pb[0] * u + pc[0] * v, pa[1] * w + pb[1] * u + pc[1] * v,
                         pa[2] * w + pb[2] * u + pc[2] * v),
                        _unit((na[0] * w + nb[0] * u + nc[0] * v, na[1] * w + nb[1] * u + nc[1] * v,
                               na[2] * w + nb[2] * u + nc[2] * v)))
        return out

    def _keep_outer(self, samples, points, triangles, tick):
        """Giữ các điểm nhìn thấy được từ bên ngoài, bỏ mặt trong áp vào đầu và lọn bị che."""
        # Giữ cả data: mất tham chiếu tới nó thì fn trỏ vào vùng nhớ đã giải phóng, Maya văng
        data, fn = _mesh_data(points, triangles)
        accel = fn.autoUniformGridParams()
        space = om2.MSpace.kObject
        views = _directions(48)
        self.P, self.N, self.T, self.S = [], [], [], []
        cast = fn.anyIntersection
        fp, fv = om2.MFloatPoint, om2.MFloatVector
        views = [(d, fv(*d)) for d in views]
        total = len(samples)
        # Mesh bị đảo pháp tuyến: bắn thử dọc pháp tuyến ở một số điểm, đa số thoát ra ngoài
        # khi bắn ngược thì lật lại
        votes = 0
        for s in samples[::max(1, total // 400)]:
            n = _unit((s[4], s[5], s[6]))
            for k in (1.0, -1.0):
                hit = cast(fp(s[1] / s[0] + n[0] * 0.04 * k, s[2] / s[0] + n[1] * 0.04 * k,
                              s[3] / s[0] + n[2] * 0.04 * k),
                           fv(n[0] * k, n[1] * k, n[2] * k), space, 1000.0, False, accelParams=accel)
                if not hit or hit[2] < 0:
                    votes += k
        flip = -1.0 if votes < 0 else 1.0
        for index, s in enumerate(samples):
            if index % 4000 == 0:
                tick(0.15 + 0.3 * index / total)
            k = 1.0 / s[0]
            p = (s[1] * k, s[2] * k, s[3] * k)
            n = _unit((s[4] * flip, s[5] * flip, s[6] * flip))
            sd, out = self.head.closest(p)
            if abs(sd) < 3.0 and _dot(out, n) * (1.0 if sd >= 0 else -1.0) < -0.3:
                continue
            origin = fp(p[0] + n[0] * 0.04, p[1] + n[1] * 0.04, p[2] + n[2] * 0.04)
            tries = 0
            seen = False
            for d, vec in views:
                if d[0] * n[0] + d[1] * n[1] + d[2] * n[2] < 0.2:
                    continue
                hit = cast(origin, vec, space, 1000.0, False, accelParams=accel)
                if not hit or hit[2] < 0:
                    seen = True
                    break
                tries += 1
                if tries == 12:
                    break
            if seen:
                self.P.append(p)
                self.N.append(n)
                self.T.append([v * k for v in s[7:]])
                self.S.append(sd)

    def _flow(self, tick):
        """Hướng lọn: dọc theo lọn thì pháp tuyến ít đổi nhất. Sau đó làm mượt với các điểm
        xung quanh, điểm nào hướng rõ thì nặng hơn."""
        P, N, T = self.P, self.N, self.T
        count = len(P)
        self.grid = Grid(CELL)
        self.wide = Grid(1.0)
        for i, p in enumerate(P):
            self.grid.add(p, i)
            self.wide.add(p, i)
        exp = math.exp
        frames = [_tangents(n) for n in N]
        angle = [0.0] * count
        coh = [0.0] * count
        ridge = [0.0] * count
        around = [None] * count
        for i in range(count):
            if i % 4000 == 0:
                tick(0.45 + 0.35 * i / count)
            px, py, pz = P[i]
            nx, ny, nz = N[i]
            u, v = frames[i]
            m = [0.0] * 6
            ids = []
            ws = []
            sx = sy = sz = 0.0
            c = 0
            for j in self.grid.near(P[i], 0.5):
                q = P[j]
                x, y, z = q[0] - px, q[1] - py, q[2] - pz
                d2 = x * x + y * y + z * z
                if d2 > 0.4:
                    continue
                sx += x
                sy += y
                sz += z
                c += 1
                nj = N[j]
                facing = nx * nj[0] + ny * nj[1] + nz * nj[2]
                if facing < 0.2:
                    continue
                if j != i:
                    ids.append(j)
                    ws.append(exp(-d2 / 0.09))
                if d2 < 0.2:
                    w = exp(-d2 / 0.0484)
                    t = T[j]
                    m[0] += t[0] * w
                    m[1] += t[1] * w
                    m[2] += t[2] * w
                    m[3] += t[3] * w
                    m[4] += t[4] * w
                    m[5] += t[5] * w
            ridge[i] = -(sx * nx + sy * ny + sz * nz) / c
            mu = (m[0] * u[0] + m[1] * u[1] + m[2] * u[2], m[1] * u[0] + m[3] * u[1] + m[4] * u[2],
                  m[2] * u[0] + m[4] * u[1] + m[5] * u[2])
            mv = (m[0] * v[0] + m[1] * v[1] + m[2] * v[2], m[1] * v[0] + m[3] * v[1] + m[4] * v[2],
                  m[2] * v[0] + m[4] * v[1] + m[5] * v[2])
            a, k = _main_axis(_dot(u, mu), _dot(u, mv), _dot(v, mv))
            # Trục lớn là hướng pháp tuyến đổi nhiều nhất, lọn chạy vuông góc với nó
            angle[i] = a + 0.5 * math.pi
            coh[i] = k
            around[i] = (ids, ws)

        def vectors():
            out = []
            for (u, v), a in zip(frames, angle):
                x, y = math.cos(a), math.sin(a)
                out.append((u[0] * x + v[0] * y, u[1] * x + v[1] * y, u[2] * x + v[2] * y))
            return out

        D = vectors()
        for step in range(3):
            new = [0.0] * count
            for i in range(count):
                u, v = frames[i]
                ux, uy, uz = u
                vx, vy, vz = v
                d = D[i]
                k = coh[i]
                x = d[0] * ux + d[1] * uy + d[2] * uz
                y = d[0] * vx + d[1] * vy + d[2] * vz
                a, b, c = k * x * x, k * x * y, k * y * y
                ids, ws = around[i]
                for j, w in zip(ids, ws):
                    d = D[j]
                    w *= coh[j]
                    x = d[0] * ux + d[1] * uy + d[2] * uz
                    y = d[0] * vx + d[1] * vy + d[2] * vz
                    a += w * x * x
                    b += w * x * y
                    c += w * y * y
                angle[i], new[i] = _main_axis(a, b, c)
            coh = new
            D = vectors()
            tick(0.8 + 0.06 * (step + 1))
        self.D, self.C, self.R = D, coh, ridge
        self.T = None

    def _mark_good(self):
        """Điểm dùng được: nằm ngoài da đầu và quay ra ngoài."""
        self.G = []
        for p, n, sd in zip(self.P, self.N, self.S):
            r = math.sqrt(p[0] * p[0] + p[2] * p[2]) + 1e-9
            self.G.append(sd > 0.3 and (p[1] > Y_CROWN or (n[0] * p[0] + n[2] * p[2]) / r > -0.1))

    # ---------- tra cứu ----------

    def ball(self, center, radius):
        """[(khoảng cách, chỉ số)] các điểm dùng được trong bán kính radius."""
        P, G = self.P, self.G
        cx, cy, cz = center
        r2 = radius * radius
        out = []
        for i in (self.grid if radius < 1.0 else self.wide).near(center, radius):
            if G[i]:
                p = P[i]
                x, y, z = p[0] - cx, p[1] - cy, p[2] - cz
                d2 = x * x + y * y + z * z
                if d2 <= r2:
                    out.append((d2, i))
        return out

    def nearest(self, center):
        for radius in (0.4, 1.0, 2.5, 6.0, 15.0, 40.0):
            found = self.ball(center, radius)
            if found:
                return min(found)[1]
        return 0

    def usable(self, p):
        """Điểm mẫu gần p nhất có dùng được để dẫn Curve không."""
        P = self.P
        ids = self.grid.near(p, 0.3)
        return bool(ids) and self.G[min(ids, key=lambda i: _dist(P[i], p))]

    def sample(self, p, heading, facing):
        """Điểm trên mặt, hướng chảy (cùng chiều heading), pháp tuyến tại p; None nếu hết mặt."""
        P, N, D = self.P, self.N, self.D
        px, py, pz = p
        hx, hy, hz = heading
        near = 1e9
        tw = cx = cy = cz = nx = ny = nz = fx = fy = fz = 0.0
        exp = math.exp
        for i in self.grid.near(p, 0.2):
            q = P[i]
            x, y, z = q[0] - px, q[1] - py, q[2] - pz
            d2 = x * x + y * y + z * z
            if d2 < near:
                near = d2
            if d2 > 0.12:
                continue
            w = exp(-d2 / 0.02) + 1e-9
            n = N[i]
            if facing is not None:
                k = n[0] * facing[0] + n[1] * facing[1] + n[2] * facing[2]
                w *= k if k > 1e-6 else 1e-6
            tw += w
            cx += q[0] * w
            cy += q[1] * w
            cz += q[2] * w
            nx += n[0] * w
            ny += n[1] * w
            nz += n[2] * w
            d = D[i]
            if d[0] * hx + d[1] * hy + d[2] * hz < 0:
                w = -w
            fx += d[0] * w
            fy += d[1] * w
            fz += d[2] * w
        if near > 0.0676 or tw <= 0.0:
            return None
        n = _unit((nx, ny, nz))
        k = 1.0 / tw
        off = (px - cx * k) * n[0] + (py - cy * k) * n[1] + (pz - cz * k) * n[2]
        return (px - n[0] * off, py - n[1] * off, pz - n[2] * off), _flat((fx, fy, fz), n), n


# ---------------------------------------------------------------------------
# Lần đường theo lọn
# ---------------------------------------------------------------------------

class Line(object):
    """Một đường chạy trên mặt khối tóc: các điểm cách nhau STEP và pháp tuyến tại đó.
    jump: tổng quãng phải nhảy qua chỗ bị lọn khác che, seed: chỉ số điểm mẫu xuất phát."""

    def __init__(self, points, normals, seed=-1):
        self.p = points
        self.n = normals
        self.jump = 0.0
        self.seed = seed

    def length(self):
        return (len(self.p) - 1) * STEP


class Solver(object):
    """Tìm dáng Curve theo gốc trên một khối tóc và một đường rẽ ngôi."""

    def __init__(self, surface, head, part):
        self.surface = surface
        self.head = head
        self.part = [(p[0], p[2]) for p in part]
        self._low = None

    # ---------- đường rẽ ngôi ----------

    def part_vector(self, p):
        """(x, z, khoảng cách): vector ngang từ đường rẽ ngôi tới điểm."""
        best = None
        for a, b in zip(self.part[:-1], self.part[1:]):
            x, z = b[0] - a[0], b[1] - a[1]
            t = ((p[0] - a[0]) * x + (p[2] - a[1]) * z) / (x * x + z * z + 1e-12)
            t = min(max(t, 0.0), 1.0)
            dx, dz = p[0] - a[0] - x * t, p[2] - a[1] - z * t
            d = math.sqrt(dx * dx + dz * dz)
            if best is None or d < best[2]:
                best = (dx, dz, d)
        return best

    def away(self, p):
        """Hướng tóc nên chảy: ra xa đường rẽ và xuống dưới, càng xa đường rẽ càng dốc."""
        x, z, d = self.part_vector(p)
        return _unit((x, -max(1.0 if p[1] > Y_CROWN else 6.0, (d - 2.5) * 2.0), z))

    # ---------- lần theo lọn ----------

    def trace(self, start, heading, stop=False, seed=-1):
        """Đi từ start theo heading, bám hướng lọn. stop: dừng khi tới đường rẽ ngôi."""
        sample = self.surface.sample
        got = sample(start, heading, None)
        if got is None:
            return Line([start], [self.surface.N[self.surface.nearest(start)]], seed)
        p, d, n = got
        points, normals = [p], [n]
        for step in range(int(MAX_LINE / STEP)):
            got = sample((p[0] + d[0] * STEP, p[1] + d[1] * STEP, p[2] + d[2] * STEP), d, n)
            if got is None:
                break
            q, f, m = got
            moved = _dist(q, p)
            if (_dot(f, d) < 0.72 or _dot(m, n) < 0.25 or moved > 2.0 * STEP or moved < 0.4 * STEP):
                break
            if step > 4 and _dot(f, _unit(_sub(points[-1], points[-3]))) < 0.72:
                break
            if stop and q[1] > Y_PART and self.part_vector(q)[2] < 0.45:
                break
            d = _unit((0.15 * d[0] + 0.85 * f[0], 0.15 * d[1] + 0.85 * f[1], 0.15 * d[2] + 0.85 * f[2]))
            p, n = q, m
            points.append(p)
            normals.append(n)
        return Line(points, normals, seed)

    def extend(self, line, rounds=3):
        """Đường dừng vì bị lọn khác đè lên: tìm phần lọn cùng hướng ở phía trước rồi đi tiếp."""
        s = self.surface
        for _ in range(rounds):
            pts = line.p
            if len(pts) < 13 or pts[-1][1] < Y_TIP:
                break
            end, d, n = pts[-1], _unit(_sub(pts[-1], pts[-5])), line.n[-1]
            best = None
            found = 0
            for _, i in s.ball(_add(end, d, 1.4), 1.6):
                w = _sub(s.P[i], end)
                along = _dot(w, d)
                if along < 0.25:
                    continue
                side = _len(_add(w, d, -along))
                if (side > 0.15 + 0.25 * along or s.C[i] < 0.8 or abs(_dot(s.D[i], d)) < 0.8
                        or _dot(s.N[i], n) < 0.4):
                    continue
                found += 1
                if best is None or along + 2.0 * side < best[0]:
                    best = (along + 2.0 * side, i)
            if found < 3:
                break
            i = best[1]
            f = s.D[i]
            more = self.trace(s.P[i], f if _dot(f, d) > 0 else (-f[0], -f[1], -f[2]))
            if len(more.p) < 6:
                break
            gap = _dist(more.p[0], end)
            count = max(1, int(gap / STEP))
            bridge = [_add(end, _sub(more.p[0], end), k / float(count)) for k in range(1, count)]
            new = Line(pts + bridge + more.p, line.n + [n] * len(bridge) + more.n, line.seed)
            new.jump = line.jump + gap
            line = new
        return line

    # ---------- phân tích gốc ----------

    def project(self, root):
        """Từ gốc: (điểm mặt ngoài ngay phía trên, hướng chảy tại đó, bề dày tóc phủ, pháp tuyến da đầu)."""
        s = self.surface
        n = self.head.normal(root)
        above = []
        for _, i in s.ball(_add(root, n, 3.1), 3.5):
            w = _sub(s.P[i], root)
            h = _dot(w, n)
            if 0.2 < h < 6.0:
                above.append((_len(_add(w, n, -h)), h, i))
        pick = []
        for radius in (0.25, 0.5, 0.9, 1.6):
            pick = [(h, i) for side, h, i in above if side < radius]
            if pick:
                break
        if not pick:
            i = s.nearest(root)
            pick = [(_dot(_sub(s.P[i], root), n), i)]
        pick.sort(reverse=True)
        top = pick[:max(1, len(pick) // 5)]
        k = 1.0 / len(top)
        c = s.nearest(tuple(sum(s.P[i][a] for _, i in top) * k for a in range(3)))
        start, nc = s.P[c], s.N[c]
        u, v = _tangents(nc)
        a = b = d = 0.0
        for _, i in s.ball(start, 0.8):
            if _dot(s.N[i], nc) > 0.3:
                x, y = _dot(s.D[i], u), _dot(s.D[i], v)
                a += s.C[i] * x * x
                b += s.C[i] * x * y
                d += s.C[i] * y * y
        turn = _main_axis(a, b, d)[0]
        f = _add((u[0] * math.cos(turn), u[1] * math.cos(turn), u[2] * math.cos(turn)), v, math.sin(turn))
        g = _flat(self.away(root), nc)
        if _dot(f, g) < 0:
            f = (-f[0], -f[1], -f[2])
        if root[1] > Y_TEMPLE and _dot(f, g) < 0.5:
            # Gốc nằm trên rãnh rẽ hoặc kẽ hai lọn: lấy hướng của lọn đi ra xa đường rẽ
            total = (0.0, 0.0, 0.0)
            found = 0
            for _, i in s.ball(start, 1.4):
                k = _dot(s.D[i], g)
                if abs(k) > 0.65 and s.C[i] > 0.8 and _dot(s.N[i], nc) > 0.3:
                    total = _add(total, s.D[i], 1.0 if k > 0 else -1.0)
                    found += 1
            f = _unit(total) if found > 6 else g
        return start, f, pick[0][0], n

    def seeds(self, center, flow, radius, align, count, rng=None):
        """Các điểm quanh center có hướng lọn gần với flow."""
        s = self.surface
        found = [i for _, i in sorted(s.ball(center, radius))
                 if abs(_dot(s.D[i], flow)) > align and s.C[i] > 0.8]
        if len(found) > count:
            if rng is None:
                step = len(found) // count
                found = found[::step][:count]
            else:
                found = rng.sample(found, count)
        return found

    def _aligned(self, i, flow):
        d = self.surface.D[i]
        return d if _dot(d, flow) >= 0 else (-d[0], -d[1], -d[2])

    def cover(self, info):
        """Quãng tóc phủ từ phía đường rẽ ngôi xuống tới gốc (cm). Gốc bị phủ dày thì ít nhất 12."""
        start, flow, height, _ = info
        lengths = []
        for i in self.seeds(start, flow, 0.7, 0.85, 12):
            d = self._aligned(i, flow)
            lengths.append(len(self.trace(self.surface.P[i], (-d[0], -d[1], -d[2]), stop=True).p) * STEP)
        value = 0.0
        if lengths:
            lengths.sort()
            value = lengths[int(0.75 * (len(lengths) - 1) + 0.5)]
        return max(value, 12.0) if height > 2.6 else value

    def low_lines(self, tick=_no_tick):
        """Các lọn lộ ra ở phía dưới, dùng cho gốc bị tóc phủ dày."""
        if self._low is not None:
            return self._low
        s = self.surface
        pool = [i for i in range(len(s.P)) if s.G[i] and s.R[i] > 0.02 and s.C[i] > 0.9]
        rng = random.Random(3)
        if len(pool) > LOW_LINES:
            pool = rng.sample(pool, LOW_LINES)
        out = []
        for k, i in enumerate(pool):
            if k % 50 == 0:
                tick(k / float(len(pool)))
            d = self._aligned(i, self.away(s.P[i]))
            up = self.trace(s.P[i], (-d[0], -d[1], -d[2]), stop=True)
            if up.p[-1][1] > Y_LOW_LINE:
                continue
            down = self.trace(s.P[i], d)
            line = Line(up.p[::-1] + down.p[1:], up.n[::-1] + down.n[1:], i)
            if line.length() < 5.5 or line.p[0][1] >= Y_LOW_LINE:
                continue
            if max(range(len(line.p)), key=lambda j: line.p[j][1]) > 0.3 * len(line.p):
                continue
            good = [s.usable(p) for p in line.p[::4]]
            if sum(good) > 0.9 * len(good):
                out.append(line)
        self._low = out
        return out

    # ---------- chọn đường cho từng gốc ----------

    @staticmethod
    def _kink(points):
        """Độ gãy của đường, 0 là trơn (bỏ qua 1.5 cm cuối ở ngọn)."""
        if len(points) < 20:
            return 0.0
        chord = [_unit(_sub(points[i + 3], points[i])) for i in range(len(points) - 10)]
        if len(chord) < 6:
            return 0.0
        return max(0.0, 0.75 - min(_dot(a, b) for a, b in zip(chord[:-4], chord[4:])))

    def _candidates(self, root, info, rng):
        start, flow, _, _ = info
        ids = self.seeds(start, flow, 0.8, 0.85, SEEDS, rng)
        if len(ids) < 5:
            ids = self.seeds(start, flow, 1.6, 0.75, SEEDS, rng)
        lines = [self.extend(self.trace(self.surface.P[i], self._aligned(i, flow), seed=i)) for i in ids]
        if root[1] > -9.93 and not any(line.length() >= 8.0 for line in lines):
            # Chưa có đường đủ dài: tìm rộng hơn
            ids = self.seeds(start, flow, 2.0, 0.6, 2 * SEEDS, rng)
            lines += [self.extend(self.trace(self.surface.P[i], self._aligned(i, flow), seed=i)) for i in ids]
        return lines

    def flow_paths(self, roots, taken=(), tick=_no_tick):
        """Dáng bám mặt ngoài cho mọi gốc.

        taken: các đường đã có sẵn (Curve giữ nguyên), Curve mới tránh nằm trùng lên.
        Trả về (danh sách đường hoặc None, danh sách thông tin gốc của project).
        """
        s = self.surface
        infos = []
        for k, root in enumerate(roots):
            tick(0.1 * k / len(roots))
            infos.append(self.project(root))
        low = []
        if any(info[2] > 2.3 for info in infos):
            low = self.low_lines(lambda f: tick(0.1 + 0.4 * f))
        used = Grid(0.2)
        for line in taken:
            for p in resample(line, STEP, 2):
                used.add(p, p)

        def overlap(points):
            if len(points) <= 10:
                return 1.0
            hits = total = 0
            for p in points[5::3]:
                total += 1
                for q in used.near(p, 0.17):
                    if _dist(p, q) < 0.17:
                        hits += 1
                        break
            return hits / float(total)

        paths = [None] * len(roots)
        order = sorted(range(len(roots)), key=lambda i: infos[i][2])
        for k, i in enumerate(order):
            tick(0.5 + 0.5 * k / len(order))
            root = roots[i]
            start, flow, height, n = infos[i]
            rng = random.Random(i)

            def base(line):
                size = line.length()
                return (min(size, 22.0) * 0.35 - 12.0 * self._kink(line.p) - 9.0 * overlap(line.p)
                        - (6.0 if root[1] > Y_HIGH_ROOT and size < 11.0 else 0.0))

            best = None
            for line in self._candidates(root, infos[i], rng):
                if line.length() < 3.0:
                    continue
                score = (base(line) - _dist(line.p[0], start) * 2.5 - max(height - 2.4, 0.0) * 3.0
                         + s.R[line.seed] * 4.0 - 7.0 * max(0.0, line.jump - 0.4))
                if best is None or score > best[0]:
                    best = (score, line, False)
            if height > 2.3:
                for line in low:
                    v = _sub(line.p[0], root)
                    d = _len(v)
                    if d > 4.0:
                        continue
                    up = _dot(v, n)
                    side = _add(v, n, -up)
                    lateral = _len(side)
                    if up < 0.1 or (lateral > 0.8 and _dot(side, flow) < 0.8 * lateral):
                        continue
                    if _dot(_unit(_sub(line.p[4], line.p[0])), flow) < 0.5:
                        continue
                    score = base(line) - d
                    if best is None or score > best[0]:
                        best = (score, line, True)
            if best is None:
                continue
            for p in best[1].p:
                used.add(p, p)
            paths[i] = self._join_root(root, infos[i], best[1], best[2])
        tick(1.0)
        return paths, infos

    def _join_root(self, root, info, line, exposed):
        """Nối gốc trên da đầu với đường trên mặt khối tóc, đẩy khỏi da đầu và tai."""
        _, flow, height, n = info
        skip = 0
        if not exposed:
            skip = min(int(min(max(height * 0.9, 1.0), 2.4) / STEP), len(line.p) - 13)
            skip = max(skip, 0)
        body = [_add(p, m, 0.05) for p, m in zip(line.p[skip:], line.n[skip:])]
        body = _smooth_line(resample(body, 0.1), 3.0)
        first = body[0]
        size = _dist(first, root)
        a = _unit((n[0] * 0.55 + flow[0] * 0.85, n[1] * 0.55 + flow[1] * 0.85, n[2] * 0.55 + flow[2] * 0.85))
        b = _unit(_sub(body[5], first))
        lead = []
        count = max(4, int(size / 0.1))
        for i in range(count - 1):
            t = i / (count - 1.0)
            t2, t3 = t * t, t * t * t
            h0, h1 = 2 * t3 - 3 * t2 + 1, (t3 - 2 * t2 + t) * size
            h2, h3 = 3 * t2 - 2 * t3, (t3 - t2) * size
            p = tuple(root[k] * h0 + a[k] * h1 + first[k] * h2 + b[k] * h3 for k in range(3))
            sd, out = self.head.closest(p)
            if sd < 0.12:
                p = _add(p, out, (0.12 - sd) * min(1.0, i / 3.0))
            lead.append(p)
        path = lead + body
        # Làm mượt chỗ nối giữa đoạn gốc và lọn
        end = min(len(path) - 1, len(lead) + 30)
        w = [min(max((end - i) / 15.0, 0.0), 1.0) for i in range(end)]
        for _ in range(60):
            old = path[:end + 1]
            for i in range(1, end):
                p, q, r = old[i - 1], old[i], old[i + 1]
                k = 0.25 * w[i]
                path[i] = (q[0] + k * (p[0] - 2 * q[0] + r[0]), q[1] + k * (p[1] - 2 * q[1] + r[1]),
                           q[2] + k * (p[2] - 2 * q[2] + r[2]))
        return self.clear_head(path, 0.15, 0.02, root)

    def clear_head(self, path, gap, rise, root, rounds=3):
        """Đẩy đường ra khỏi da đầu và tai: cách ít nhất gap, tăng dần rise mỗi điểm từ gốc."""
        for _ in range(rounds):
            low = False
            out = []
            for i, p in enumerate(path):
                sd, n = self.head.closest(p)
                need = min(gap, i * rise) - sd
                if need > 0.0:
                    p = _add(p, n, need)
                if i >= 5 and sd < 0.1:
                    low = True
                out.append(p)
            out[0] = root
            if low:
                soft = _blur3(out, 3.0)
                out = [root] + soft[1:-1] + [out[-1]]
            path = out
            if not low:
                break
        return path

    # ---------- lớp trong ----------

    def lower(self, path, weight, bend):
        """Hạ đường xuống gần da đầu theo mức weight (0 tới 1): đi sát da đầu ở đoạn đầu rồi
        tách ra dần. Đường chảy ngang giữ nguyên, chỉ đổi độ cao so với da đầu."""
        root = path[0]
        base = resample(path, STEP)
        size = len(base)
        probe = [self.head.closest(p) for p in base]
        height = [max(sd, 0.0) for sd, _ in probe]
        soft = _blur3([n for _, n in probe], 5.0)
        # Gốc nằm cao hơn da đầu thì đi tiếp từ độ cao đó, không cắm xuống da đầu
        lift = height[0] if height[0] > 0.3 else 0.0
        # Trên đỉnh hạ theo pháp tuyến; từ ngang tai trở xuống kéo ngang về trục đầu, vì điểm
        # gần nhất trên đầu nhảy lung tung quanh tai và gáy
        push = []
        for p, n in zip(base, soft):
            k = _ramp(p[1], -8.93, -2.93)
            n = _unit(n)
            q = _unit((p[0], 0.0, p[2] + AXIS_BACK))
            push.append(_unit((n[0] * k + q[0] * (1 - k), n[1] * k + q[1] * (1 - k), n[2] * k + q[2] * (1 - k))))
        arc = _arc(base)
        out = base
        for _ in range(4):
            goal = []
            for h, b in zip(height, arc):
                near = lift + 1.1 * (1.0 - math.exp(-b / 1.7)) + 0.08 * b + bend * max(0.0, b - 5.0) ** 2
                below = h * (0.6 + 0.33 * _ramp(b / arc[-1], 0.4, 0.75))
                goal.append(h + weight * (min(below, near) - h))
            move = [0.0] * size
            for i in range(size):
                p, d, t = base[i], push[i], goal[i]
                m = 0.0
                for _ in range(10):
                    sd = self.head.closest((p[0] - d[0] * m, p[1] - d[1] * m, p[2] - d[2] * m))[0]
                    step = (sd - t) * 0.75
                    m = max(m + step, 0.0)
                    if abs(step) < 0.01:
                        break
                move[i] = m
            move = _blur(move, 4.0)
            out = [_add(p, d, -m) for p, d, m in zip(base, push, move)]
            shift = _sub(root, out[0])
            out = [_add(p, shift, math.exp(-b)) for p, b in zip(out, _arc(out))]
            arc = _arc(out)
        for _ in range(3):
            out = resample(out, 0.1)
            soft = _blur3(out, 5.0)
            mixed = []
            for i, (p, q) in enumerate(zip(out, soft)):
                k = min(1.0, i / 8.0)
                p = (p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k, p[2] + (q[2] - p[2]) * k)
                sd, n = self.head.closest(p)
                need = min(0.3, i * 0.02) - sd
                mixed.append(_add(p, n, need) if need > 0.0 else p)
            mixed[0] = root
            out = mixed
        return out

    def raised(self, root, height):
        """Gốc nằm ở đâu trong bề dày tóc: 0 là sát da đầu, 1 là đã ở mặt ngoài khối tóc.
        Curve Generate và Guide luôn có gốc trên da đầu; Curve vẽ tay, Curve của card thì không."""
        gap = self.head.closest(root)[0]
        if gap < 0.3:
            return 0.0
        return _ramp(gap / (gap + max(height, 0.0)), 0.35, 0.75)

    def layered(self, path, cover, height, border, blend):
        """Đường cuối cùng sau khi xếp lớp và mức lớp trong (0 là lớp ngoài, 1 là lớp trong)."""
        weight = _ramp(cover, border - 0.5 * blend, border + 0.5 * blend)
        if weight <= 0.02:
            return path, 0.0
        return self.lower(path, weight, 0.05 - 0.02 * _ramp(height, 2.0, 3.5)), weight

    def fit(self, spline, path):
        """CV cho đường path; chỗ nào curve khớp xong còn chìm vào đầu thì đẩy ra rồi khớp lại."""
        path = list(path)
        table = spline.table(80)
        cvs = spline.fit(path)
        for step in range(6):
            line = spline.points_from(cvs, table)
            arc = _arc(line)
            total = arc[-1]
            pushes = []
            for p, a in zip(line, arc):
                if a < 0.6:
                    continue
                sd, n = self.head.closest(p)
                if sd < 0.08:
                    pushes.append((a / total, _add((0.0, 0.0, 0.0), n, 0.18 + 0.06 * step - sd)))
            if not pushes:
                break
            ts = _arc(path)
            wide = 1.0 / total
            moved = [path[0]]
            for p, a in zip(path[1:], ts[1:]):
                t = a / ts[-1]
                best, amount = 0.0, None
                for u, v in pushes:
                    k = math.exp(-((t - u) / wide) ** 2)
                    if k * _len(v) > best:
                        best, amount = k * _len(v), (v[0] * k, v[1] * k, v[2] * k)
                moved.append(_add(p, amount) if amount else p)
            path = moved
            cvs = spline.fit(path)
        return cvs

    @staticmethod
    def depth_of(head, points):
        """Khoảng cách nhỏ nhất tới da đầu (bỏ 0.6 cm đầu), âm là chìm vào đầu."""
        return min([head.closest(p)[0] for p, a in zip(points, _arc(points)) if a > 0.6] or [0.0])


# Trục đầu lệch ra sau tâm lát cắt sọ bao nhiêu (cm). Để 0 thì không cần biết mặt quay hướng nào
AXIS_BACK = 0.0


def build(block, head, part, z_up=False, tick=_no_tick):
    """Dựng Solver từ dữ liệu mesh ở toạ độ scene.

    block: (điểm, pháp tuyến đỉnh, chỉ số tam giác), head: (điểm, chỉ số tam giác),
    part: các điểm dọc đường rẽ ngôi. Trả về (Frame, Solver).
    """
    frame = Frame(head[0], head[1], z_up)
    skull = Head([frame.to_ref(p) for p in head[0]], head[1])
    points = [frame.to_ref(p) for p in block[0]]
    normals = block[1]
    if z_up:
        normals = [(n[0], n[2], -n[1]) for n in normals]
    surface = Surface(points, normals, block[2], skull, tick)
    return frame, Solver(surface, skull, [frame.to_ref(p) for p in part])
