# -*- coding: utf-8 -*-
"""Plugin node mtHairCard: dựng hair card bám theo một curve.

Mỗi card là một node mtHairCard nối giữa curve và mesh card:

    curveShape.worldSpace[0]   -> mtHairCard.inCurve
    proxyShape.worldMesh[0]    -> mtHairCard.inProxy      (không bắt buộc)
    templateShape.outMesh      -> mtHairCard.inTemplate   (không bắt buộc)
    mtHairCard.outMesh         -> cardShape.inMesh

Curve đổi (kéo CV, Curve Generate đổi theo Guide) thì card dựng lại ngay.

Hai kiểu card:
- Plane tự dựng (không nối inTemplate): rows x columns ô, độ rộng nội suy qua 3 mốc gốc,
  giữa, ngọn, khum bề ngang (bend), UV theo uMin..uMax, vMin..vMax.
- Uốn mesh thẻ mẫu (có nối inTemplate): giữ nguyên topology và UV của mesh mẫu. Mẫu được
  phép nằm nghiêng, cong, xoắn ở bất kỳ đâu (ví dụ mảnh extract từ card có sẵn): node tự
  duỗi mẫu theo sống thẻ của nó (template_coords). Vị trí dọc thẻ lấy theo trục UV chạy dọc
  thẻ, không có thì theo hướng dài (phân tích thành phần chính). Gốc tóc: đầu gần pivot của
  mẫu nếu pivot nằm gần một đầu (nối transform.rotatePivot -> templatePivot), không thì đầu
  có V cao (giống plane tự dựng), không có UV thì đầu gần gốc toạ độ của mẫu. Mặt trước
  của mẫu (theo pháp tuyến các mặt) quay ra ngoài da đầu, mẫu không bị lật gương. Mẫu được
  kéo dài theo curve. Bề ngang giữ đúng bề ngang thật của mẫu nhân widthScale (từ 1.1):
  width, widthRoot, widthMid, widthTip chỉ áp cho plane tự dựng, vì mẫu đã có dáng riêng.

Hướng bề ngang ở gốc: có Proxy thì card nằm áp theo bề mặt (bề ngang vuông góc với pháp
tuyến Proxy tại gốc), không có thì theo hệ trục cố định. Dọc curve dùng rotation-minimizing
frame nên card không bị lật ở đoạn cong. roll xoay cả card, twist xoắn dần về ngọn.

Card nhiều lớp (từ 1.1): widthScale nhân thêm độ rộng, rollJitter cộng thêm vào roll,
keep chỉ dựng phần đầu curve (tỉ lệ độ dài), layerOffset đẩy card ra ngoài da đầu (tăng dần
từ 0 ở gốc tới đủ ở offsetRamp độ dài; offsetRamp 0 thì không đổi suốt chiều dài, các thẻ
song song), sideOffset dời ngang (tỉ lệ theo độ rộng card). Từ 1.2 hai độ dời đi theo hệ
trục đã xoay roll (đưa về -90..90 độ) và twist chung nên cả chồng thẻ xoay, xoắn cùng nhau;
twist tính theo độ dài cả curve (nhân keep) để các thẻ dài ngắn khác nhau xoắn khớp nhau.
Dựng ra toạ độ thế giới: transform của mesh card phải là đơn vị, không kế thừa transform.
Dùng Python API 2.0, chạy được cả Python 2.7 lẫn 3.x.
"""
from __future__ import division

import math

import maya.api.OpenMaya as om


NODE_NAME = 'mtHairCard'
# Dải typeId dùng nội bộ: MT_GuideDots 0x0007F1A1, MT_HairFollow 0x0007F1A2
NODE_ID = 0x0007F1A3
VERSION = '1.2'

# (tên attr, tên ngắn, kiểu, mặc định, min cứng hoặc None)
PARAMS = (
    ('width', 'w', 'float', 1.0, 0.0),
    ('widthRoot', 'wr', 'float', 0.6, 0.0),
    ('widthMid', 'wm', 'float', 1.0, 0.0),
    ('widthTip', 'wt', 'float', 0.4, 0.0),
    ('roll', 'rl', 'float', 0.0, None),
    ('twist', 'tw', 'float', 0.0, None),
    ('bend', 'bd', 'float', 0.0, None),
    ('lift', 'lf', 'float', 0.0, None),
    ('columns', 'col', 'int', 2, 1),
    ('rows', 'row', 'int', 12, 1),
    ('uMin', 'un', 'float', 0.0, None),
    ('uMax', 'ux', 'float', 1.0, None),
    ('vMin', 'vn', 'float', 0.0, None),
    ('vMax', 'vx', 'float', 1.0, None),
    # Từ 1.1: thông số riêng của card nhiều lớp
    ('widthScale', 'wsc', 'float', 1.0, 0.0),
    ('rollJitter', 'rlj', 'float', 0.0, None),
    ('keep', 'kp', 'float', 1.0, 0.01),
    ('layerOffset', 'lyo', 'float', 0.0, None),
    ('sideOffset', 'sdo', 'float', 0.0, None),
    ('offsetRamp', 'ofr', 'float', 0.18, 0.0),
)

# Số điểm lấy mẫu trên curve tối thiểu, và số điểm mỗi hàng card
MIN_SAMPLES = 24
SAMPLES_PER_ROW = 2


def maya_useNewAPI():
    """Báo cho Maya biết plugin dùng Python API 2.0."""
    pass


# ---------------------------------------------------------------------------
# Hình học (MPoint, MVector)
# ---------------------------------------------------------------------------

def _smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def _start_side(tangent):
    """Bề ngang ở gốc khi không có Proxy: xoay hệ trục chuẩn (tiếp tuyến -Y, bề ngang +X)
    theo góc ngắn nhất tới tiếp tuyến thật, liên tục khi kéo CV."""
    base = om.MVector(0.0, -1.0, 0.0)
    side = om.MVector(1.0, 0.0, 0.0)
    c = base * tangent
    if c < -0.999999:
        return side
    axis = base ^ tangent
    k = (axis * side) / (1.0 + c)
    out = side * c + (axis ^ side) + axis * k
    if out.length() < 1e-9:
        return side
    return out.normal()


def _orthogonal(side, tangent, fallback):
    vec = side - tangent * (side * tangent)
    if vec.length() < 1e-9:
        return fallback
    return vec.normal()


def build_frames(points, start_side=None, surface_normals=None):
    """Tiếp tuyến và bề ngang dọc polyline (rotation-minimizing frame, double reflection).

    start_side: bề ngang mong muốn ở gốc (sẽ chiếu cho vuông góc tiếp tuyến), None thì
    dùng _start_side.
    surface_normals: pháp tuyến Proxy tại điểm gần nhất của từng điểm, có thì mỗi bước kéo
    bề ngang về hướng tiếp tuyến x pháp tuyến (nằm trên bề mặt), để card áp theo da suốt
    chiều dài thay vì trôi theo độ xoắn của curve. Đoạn curve gần song song pháp tuyến (dựng
    lên khỏi da) thì giữ hệ trục trượt như cũ.
    """
    count = len(points)
    tangents = []
    last = None
    for i in range(count):
        vec = points[min(i + 1, count - 1)] - points[max(i - 1, 0)]
        tangent = vec.normal() if vec.length() > 1e-12 else last
        tangents.append(tangent)
        last = tangent
    first = next((t for t in tangents if t is not None), om.MVector(0.0, -1.0, 0.0))
    tangents = [t if t is not None else first for t in tangents]

    side = None
    if start_side is not None:
        side = _orthogonal(start_side, tangents[0], None)
    if side is None:
        side = _start_side(tangents[0])
    sides = [side]
    for i in range(count - 1):
        side, t0, t1 = om.MVector(sides[-1]), om.MVector(tangents[i]), tangents[i + 1]
        v1 = points[i + 1] - points[i]
        c1 = v1 * v1
        if c1 > 1e-18:
            side = side - v1 * (2.0 * (v1 * side) / c1)
            t0 = t0 - v1 * (2.0 * (v1 * t0) / c1)
            v2 = t1 - t0
            c2 = v2 * v2
            if c2 > 1e-18:
                side = side - v2 * (2.0 * (v2 * side) / c2)
        side = _orthogonal(side, t1, sides[-1])
        if surface_normals is not None and surface_normals[i + 1] is not None:
            desired = t1 ^ surface_normals[i + 1]
            size = desired.length()
            weight = _smooth((size - 0.2) / 0.4)
            if weight > 0.0:
                desired = desired / size
                # Không kéo khi hướng mong muốn ngược hẳn (tránh lật card giữa chừng)
                if desired * side > 0.0:
                    side = _orthogonal(side * (1.0 - weight) + desired * weight, t1, side)
        sides.append(side)
    return tangents, sides


class _Path(object):
    """Polyline lấy mẫu trên curve kèm hệ trục, tra vị trí và hệ trục theo tỉ lệ độ dài."""

    def __init__(self, points, start_side, surface_normals=None):
        self.points = points
        self.tangents, self.sides = build_frames(points, start_side, surface_normals)
        self.lengths = [0.0]
        for i in range(1, len(points)):
            self.lengths.append(self.lengths[-1] + points[i].distanceTo(points[i - 1]))
        self.total = self.lengths[-1]

    def frame(self, t):
        """(vị trí, tiếp tuyến, bề ngang, pháp tuyến card) tại tỉ lệ độ dài t (0 gốc, 1 ngọn).
        t ngoài 0..1 thì kéo dài theo tiếp tuyến ở hai đầu."""
        points, lengths = self.points, self.lengths
        last = len(points) - 1
        if t <= 0.0 or self.total < 1e-12:
            seg, f = 0, 0.0
            extra = t * self.total if t < 0.0 else 0.0
        elif t >= 1.0:
            seg, f = last - 1, 1.0
            extra = (t - 1.0) * self.total
        else:
            target = self.total * t
            lo, hi = 0, last
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if lengths[mid] <= target:
                    lo = mid
                else:
                    hi = mid
            seg = lo
            span = lengths[seg + 1] - lengths[seg]
            f = (target - lengths[seg]) / span if span > 1e-12 else 0.0
            extra = 0.0
        seg = max(0, min(seg, last - 1))
        p0, p1 = points[seg], points[seg + 1]
        pos = p0 + (p1 - p0) * f
        tan = self.tangents[seg] * (1.0 - f) + self.tangents[seg + 1] * f
        tan = tan.normal() if tan.length() > 1e-12 else self.tangents[seg]
        side = self.sides[seg] * (1.0 - f) + self.sides[seg + 1] * f
        side = _orthogonal(side, tan, self.sides[seg])
        if extra:
            pos = pos + tan * extra
        return pos, tan, side, tan ^ side


def _rotated_axes(side, normal, angle_deg):
    """Bề ngang và pháp tuyến card sau khi xoay quanh tiếp tuyến một góc (độ)."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    return side * ca + normal * sa, normal * ca - side * sa


def twist_angle(t, p):
    """Góc twist tại t (tỉ lệ độ dài card). Từ 1.2 twist tính theo độ dài cả curve: card
    chỉ dựng phần đầu curve (keep < 1) thì xoắn ít hơn tương ứng, nên các thẻ nhiều lớp dài
    ngắn khác nhau vẫn xoắn khớp nhau tại cùng một điểm trên curve. Card có keep 1 như cũ."""
    return p['twist'] * t * min(1.0, max(0.01, p['keep']))


def _wrap_half(angle_deg):
    """Đưa góc về khoảng -90..90 độ: mặt card xoay 180 độ vẫn nằm trên cùng mặt phẳng."""
    return (angle_deg + 90.0) % 180.0 - 90.0


def card_offset(t, side, normal, p, base=None):
    """Độ dời của card nhiều lớp tại t: dời ngang theo bề ngang (sideOffset tính theo tỉ lệ
    độ rộng card: base x widthScale, base mặc định là width, card theo mẫu thì là bề ngang
    của mẫu; nên đổi độ rộng thì khoảng cách giữa các card đổi theo),
    đẩy ra ngoài da đầu (ngược pháp tuyến card, pháp tuyến card hướng vào trong), tăng dần từ
    gốc khi offsetRamp > 0, không đổi suốt chiều dài khi offsetRamp = 0.
    Từ 1.2: hai độ dời đi theo hệ trục đã xoay roll (đưa về -90..90 độ, để roll 180 không
    đẩy chồng thẻ vào trong da) và twist chung, không gồm rollJitter riêng từng thẻ. Nhờ vậy
    cả chồng thẻ xoay, xoắn cùng nhau như một khối, các tầng luôn chồng lên nhau."""
    if not p['layerOffset'] and not p['sideOffset']:
        return om.MVector()
    ramp = p['offsetRamp']
    grow = _smooth(t / ramp) if ramp > 1e-6 else 1.0
    shift = p['sideOffset'] * (p['width'] if base is None else base) * p['widthScale']
    x_axis, z_axis = _rotated_axes(side, normal, _wrap_half(p['roll']) + twist_angle(t, p))
    return x_axis * shift - z_axis * (p['layerOffset'] * grow)


def card_width(t, p):
    """Độ rộng thật tại t."""
    return p['width'] * p['widthScale'] * width_scale(t, p)


def width_scale(t, p):
    """Hệ số độ rộng tại t, nội suy mượt qua 3 mốc gốc, giữa, ngọn."""
    if t < 0.5:
        return p['widthRoot'] + (p['widthMid'] - p['widthRoot']) * _smooth(t * 2.0)
    return p['widthMid'] + (p['widthTip'] - p['widthMid']) * _smooth(t * 2.0 - 1.0)


def build_plane(path, p):
    """Plane rows x columns theo path. Trả về (điểm, số đỉnh mỗi mặt, chỉ số đỉnh, us, vs)."""
    cols = max(1, int(p['columns']))
    rows = max(1, int(p['rows']))
    bend = math.radians(p['bend'])
    verts, us, vs = [], [], []
    for r in range(rows + 1):
        t = r / float(rows)
        pos, _, side, normal = path.frame(t)
        x_axis, z_axis = _rotated_axes(side, normal, p['roll'] + p['rollJitter'] + twist_angle(t, p))
        # Pháp tuyến card hướng vào trong da đầu: lift dương đẩy card ra ngoài
        pos = pos + card_offset(t, side, normal, p) - z_axis * p['lift']
        width = card_width(t, p)
        for c in range(cols + 1):
            u = c / float(cols)
            # u tăng ngược bề ngang: nhìn từ ngoài vào (mặt trước) UV không bị lật gương
            if abs(bend) < 1e-4:
                x, z = (0.5 - u) * width, 0.0
            else:
                # Uốn bề ngang thành cung tròn, giữ nguyên độ rộng thật
                radius = width / bend
                x = radius * math.sin((0.5 - u) * bend)
                z = radius * (math.cos((u - 0.5) * bend) - 1.0)
            verts.append(pos + x_axis * x + z_axis * z)
            us.append(p['uMin'] + (p['uMax'] - p['uMin']) * u)
            vs.append(p['vMax'] + (p['vMin'] - p['vMax']) * t)
    counts, connects = [], []
    stride = cols + 1
    for r in range(rows):
        for c in range(cols):
            i = r * stride + c
            counts.append(4)
            connects.extend((i, i + stride, i + stride + 1, i + 1))
    return verts, counts, connects, us, vs


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b, s=1.0):
    return (a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a, fallback=None):
    size = math.sqrt(_dot(a, a))
    if size < 1e-12:
        return fallback
    return (a[0] / size, a[1] / size, a[2] / size)


def _mean(points):
    count = float(max(1, len(points)))
    return (sum(p[0] for p in points) / count, sum(p[1] for p in points) / count,
            sum(p[2] for p in points) / count)


def _any_perpendicular(vec):
    other = (1.0, 0.0, 0.0) if abs(vec[0]) < 0.9 else (0.0, 1.0, 0.0)
    return _unit(_cross(vec, other), (0.0, 0.0, 1.0))


def _principal_axis(points, center):
    """Hướng trải dài nhất của đám điểm (vector riêng lớn nhất của ma trận hiệp phương sai,
    tính bằng power iteration). Không phụ thuộc trục X, Y, Z của mẫu."""
    cov = [[0.0] * 3 for _ in range(3)]
    for point in points:
        d = _sub(point, center)
        for i in range(3):
            for j in range(3):
                cov[i][j] += d[i] * d[j]
    start = max(range(3), key=lambda k: cov[k][k])
    vec = [0.0, 0.0, 0.0]
    vec[start] = 1.0
    vec = tuple(vec)
    for _ in range(60):
        nxt = tuple(cov[i][0] * vec[0] + cov[i][1] * vec[1] + cov[i][2] * vec[2] for i in range(3))
        nxt = _unit(nxt)
        if nxt is None:
            break
        vec = nxt
    return vec


def vertex_uv(count, counts, connects, us, vs, uv_counts, uv_ids):
    """(U, V) trung bình của từng đỉnh theo UV gán cho các góc mặt, (None, None) nếu mẫu không
    có UV. Đỉnh không có UV mang giá trị None."""
    if not vs or not uv_counts:
        return None, None
    su, sv, nums = [0.0] * count, [0.0] * count, [0] * count
    pos = uv_pos = 0
    for face, size in enumerate(counts):
        uv_size = uv_counts[face] if face < len(uv_counts) else 0
        if uv_size == size:
            for k in range(size):
                vid = connects[pos + k]
                uid = uv_ids[uv_pos + k]
                su[vid] += us[uid]
                sv[vid] += vs[uid]
                nums[vid] += 1
        pos += size
        uv_pos += uv_size
    return ([su[i] / nums[i] if nums[i] else None for i in range(count)],
            [sv[i] / nums[i] if nums[i] else None for i in range(count)])


def _correlation(xs, ys):
    """Hệ số tương quan của các cặp (x, y) bỏ qua y None, None nếu không tính được."""
    pairs = [(x, y) for x, y in zip(xs, ys) if y is not None]
    if len(pairs) < 3 or len(pairs) < len(xs):
        return None
    mx = sum(a for a, _ in pairs) / len(pairs)
    my = sum(b for _, b in pairs) / len(pairs)
    cov = sum((a - mx) * (b - my) for a, b in pairs)
    vx = sum((a - mx) ** 2 for a, _ in pairs)
    vy = sum((b - my) ** 2 for _, b in pairs)
    if vx < 1e-18 or vy < 1e-18:
        return None
    return cov / math.sqrt(vx * vy)


def _root_at_high(points, s, s_min, s_max, vvals, pivot, v_along=True):
    """Gốc tóc nằm ở đầu s lớn (True) hay đầu s nhỏ (False) của mẫu.

    Lần lượt: pivot nằm gần một đầu (trong 35% chiều dài) thì đầu đó là gốc; không thì theo
    UV (V cao ở gốc, giống plane tự dựng); không có UV thì đầu gần gốc toạ độ của mẫu."""
    span = max(s_max - s_min, 1e-9)
    low = [points[i] for i in range(len(points)) if s[i] <= s_min + 0.05 * span]
    high = [points[i] for i in range(len(points)) if s[i] >= s_max - 0.05 * span]
    low_c, high_c = _mean(low), _mean(high)
    if pivot is not None:
        d_low = math.sqrt(_dot(_sub(pivot, low_c), _sub(pivot, low_c)))
        d_high = math.sqrt(_dot(_sub(pivot, high_c), _sub(pivot, high_c)))
        if min(d_low, d_high) < 0.35 * span:
            return d_high < d_low
    if vvals is not None and v_along:
        corr = _correlation(s, vvals)
        if corr is not None and abs(corr) > 0.3:
            return corr > 0.0
    return _dot(high_c, high_c) < _dot(low_c, low_c)


def template_coords(points, counts, connects, uvals=None, vvals=None, pivot=None):
    """Duỗi thẳng mesh mẫu theo sống thẻ của chính nó, trả về (danh sách (t, x, z) mỗi đỉnh,
    bề ngang). t: vị trí dọc thẻ 0 (gốc) .. 1 (ngọn) theo độ dài sống thẻ, x: lệch ngang,
    z: lệch theo mặt trước (pháp tuyến các mặt).

    Mẫu được phép nằm nghiêng, cong, xoắn ở bất kỳ đâu (ví dụ mảnh extract từ card có sẵn):
    hướng dài lấy theo phân tích thành phần chính, sống thẻ là đường nối tâm các lát cắt dọc
    hướng đó, hệ trục mỗi lát lấy theo pháp tuyến các mặt trong lát. Phép biến đổi giữ chiều:
    ngang = hướng ngọn x mặt trước, nên thẻ không bị lật gương.

    Có UV chạy dọc thẻ (U hoặc V tương quan chặt với hướng dài, như mọi card tóc) thì vị trí
    dọc thẻ lấy theo UV đó: mỗi hàng đỉnh có cùng t, hàng gốc nằm đúng gốc dù mẫu cong, xoắn.
    Không có thì cắt lát vuông góc hướng dài."""
    count = len(points)
    center = _mean(points)
    axis = _principal_axis(points, center)
    s = [_dot(_sub(p, center), axis) for p in points]
    s_min, s_max = min(s), max(s)
    # Trục UV chạy dọc thẻ (tương quan với hướng dài trên 0.9), 'v' hoặc 'u'
    along = None
    corr_u = _correlation(s, uvals) if uvals is not None else None
    corr_v = _correlation(s, vvals) if vvals is not None else None
    if corr_v is not None and abs(corr_v) > 0.9 and (corr_u is None or abs(corr_v) >= abs(corr_u)):
        along = 'v'
    elif corr_u is not None and abs(corr_u) > 0.9:
        along = 'u'
    if _root_at_high(points, s, s_min, s_max, vvals, pivot, along != 'u'):
        axis = (-axis[0], -axis[1], -axis[2])
        s = [-v for v in s]
        s_min, s_max = -s_max, -s_min
    span = max(s_max - s_min, 1e-9)

    exact = None
    if along:
        raw_uv = uvals if along == 'u' else vvals
        sign = 1.0 if _correlation(s, raw_uv) > 0.0 else -1.0
        vals = [v * sign for v in raw_uv]
        lo, hi = min(vals), max(vals)
        if hi - lo > 1e-9:
            exact = [(v - lo) / (hi - lo) for v in vals]

    if exact is not None:
        # Sống thẻ: tâm từng hàng đỉnh (cùng t theo UV), gốc trước
        rows = {}
        for i, value in enumerate(exact):
            rows.setdefault(round(value, 4), []).append(i)
        if len(rows) > 64:
            rows = {}
            for i, value in enumerate(exact):
                rows.setdefault(round(value * 63) / 63.0, []).append(i)
        keys = sorted(rows)
        spine = [_mean([points[i] for i in rows[k]]) for k in keys]
        spine_t = [sum(exact[i] for i in rows[k]) / len(rows[k]) for k in keys]
    else:
        # Sống thẻ: tâm các lát cắt dọc hướng dài, gốc trước
        slices = max(4, min(32, count // 3))
        sums = [[0.0, 0.0, 0.0, 0] for _ in range(slices)]
        for point, value in zip(points, s):
            k = min(slices - 1, int((value - s_min) / span * slices))
            entry = sums[k]
            entry[0] += point[0]
            entry[1] += point[1]
            entry[2] += point[2]
            entry[3] += 1
        spine = [(e[0] / e[3], e[1] / e[3], e[2] / e[3]) for e in sums if e[3]]
        spine_t = None
    if len(spine) < 2:
        spine = [_add(center, axis, s_min), _add(center, axis, s_max)]
        spine_t = [0.0, 1.0] if spine_t is not None else None
    if len(spine) > 2 and spine_t is None:
        # Làm mượt một lượt, giữ hai đầu
        spine = [spine[0]] + [_add(_add(spine[i - 1], spine[i + 1]), spine[i], 2.0)
                              for i in range(1, len(spine) - 1)] + [spine[-1]]
        spine = [spine[0]] + [(p[0] / 4.0, p[1] / 4.0, p[2] / 4.0) for p in spine[1:-1]] + [spine[-1]]
    last = len(spine) - 1
    tangents = []
    for i in range(len(spine)):
        tangents.append(_unit(_sub(spine[min(i + 1, last)], spine[max(i - 1, 0)]), axis))
    lengths = [0.0]
    for i in range(1, len(spine)):
        d = _sub(spine[i], spine[i - 1])
        lengths.append(lengths[-1] + math.sqrt(_dot(d, d)))

    # Mặt trước từng lát: tổng pháp tuyến (Newell) các mặt gần lát đó
    normals = [(0.0, 0.0, 0.0)] * len(spine)
    start = 0
    for size in counts:
        ids = connects[start:start + size]
        start += size
        nx = ny = nz = 0.0
        for i in range(size):
            pa, pb = points[ids[i]], points[ids[(i + 1) % size]]
            nx += (pa[1] - pb[1]) * (pa[2] + pb[2])
            ny += (pa[2] - pb[2]) * (pa[0] + pb[0])
            nz += (pa[0] - pb[0]) * (pa[1] + pb[1])
        if spine_t is not None:
            face_t = sum(exact[i] for i in ids) / float(max(1, size))
            k = min(range(len(spine)), key=lambda j: abs(spine_t[j] - face_t))
        else:
            centroid = _mean([points[i] for i in ids])
            k = min(range(len(spine)), key=lambda j: _dot(_sub(centroid, spine[j]), _sub(centroid, spine[j])))
        normals[k] = _add(normals[k], (nx, ny, nz))
    fronts = [None] * len(spine)
    for i, normal in enumerate(normals):
        tan = tangents[i]
        fronts[i] = _unit(_sub(normal, _add((0.0, 0.0, 0.0), tan, _dot(normal, tan))))
    known = [i for i, f in enumerate(fronts) if f is not None]
    if not known:
        fronts = [_any_perpendicular(t) for t in tangents]
    else:
        for i in range(len(fronts)):
            if fronts[i] is None:
                near = min(known, key=lambda j: abs(j - i))
                f, tan = fronts[near], tangents[i]
                fronts[i] = _unit(_sub(f, _add((0.0, 0.0, 0.0), tan, _dot(f, tan))),
                                  _any_perpendicular(tan))

    if spine_t is not None:
        # Vị trí dọc thẻ theo UV: nội suy sống thẻ và hệ trục tại đúng t của đỉnh
        coords, xs = [], []
        for i, point in enumerate(points):
            value = exact[i]
            k = 0
            while k < last - 1 and spine_t[k + 1] < value:
                k += 1
            gap = spine_t[k + 1] - spine_t[k]
            w = min(1.0, max(0.0, (value - spine_t[k]) / gap)) if gap > 1e-12 else 0.0
            foot = _add(_add((0.0, 0.0, 0.0), spine[k], 1.0 - w), spine[k + 1], w)
            tan = _unit(_add(_add((0.0, 0.0, 0.0), tangents[k], 1.0 - w), tangents[k + 1], w), tangents[k])
            front = _add(_add((0.0, 0.0, 0.0), fronts[k], 1.0 - w), fronts[k + 1], w)
            front = _unit(_sub(front, _add((0.0, 0.0, 0.0), tan, _dot(front, tan))), fronts[k])
            rel = _sub(point, foot)
            x = _dot(rel, _cross(tan, front))
            coords.append((value, x, _dot(rel, front)))
            xs.append(x)
        x_mid = (min(xs) + max(xs)) * 0.5
        return ([(c[0], c[1] - x_mid, c[2]) for c in coords],
                max(max(xs) - min(xs), 1e-9))

    # Chiếu từng đỉnh lên sống thẻ
    raw = []
    for point in points:
        best = None
        for k in range(last):
            d = _sub(spine[k + 1], spine[k])
            dd = _dot(d, d)
            u = _dot(_sub(point, spine[k]), d) / dd if dd > 1e-18 else 0.0
            lo = -1e9 if k == 0 else 0.0
            hi = 1e9 if k == last - 1 else 1.0
            u = min(hi, max(lo, u))
            foot = _add(spine[k], d, u)
            rel = _sub(point, foot)
            dist = _dot(rel, rel)
            if best is None or dist < best[0]:
                best = (dist, k, u, foot, rel)
        _, k, u, foot, rel = best
        w = min(1.0, max(0.0, u))
        tan = _unit(_add(_add((0.0, 0.0, 0.0), tangents[k], 1.0 - w), tangents[k + 1], w), tangents[k])
        front = _add(_add((0.0, 0.0, 0.0), fronts[k], 1.0 - w), fronts[k + 1], w)
        front = _unit(_sub(front, _add((0.0, 0.0, 0.0), tan, _dot(front, tan))), fronts[k])
        across = _cross(tan, front)
        seg = lengths[k + 1] - lengths[k]
        raw.append((lengths[k] + u * seg, _dot(rel, across), _dot(rel, front)))
    a_min = min(r[0] for r in raw)
    a_max = max(r[0] for r in raw)
    x_min = min(r[1] for r in raw)
    x_max = max(r[1] for r in raw)
    x_mid = (x_min + x_max) * 0.5
    total = max(a_max - a_min, 1e-9)
    coords = [((r[0] - a_min) / total, r[1] - x_mid, r[2]) for r in raw]
    return coords, max(x_max - x_min, 1e-9)


def deform_template(path, coords, width, p):
    """Uốn mẫu đã duỗi (template_coords) theo path: dọc thẻ -> tiếp tuyến, ngang -> bề ngang,
    mặt trước -> ra ngoài da đầu (ngược pháp tuyến card). Bề ngang giữ đúng kích thước thật
    của mẫu nhân widthScale (không dùng width và hệ số gốc, giữa, ngọn). width: bề ngang
    mẫu, dùng cho sideOffset. Trả về điểm mới (cùng thứ tự đỉnh)."""
    scale = p['widthScale']
    result = []
    for t, x, out in coords:
        pos, _, side, normal = path.frame(t)
        tc = min(1.0, max(0.0, t))
        x_axis, z_axis = _rotated_axes(side, normal, p['roll'] + p['rollJitter'] + twist_angle(tc, p))
        # z_axis là pháp tuyến card (hướng vào trong): mặt trước và lift đi ngược lại
        z = -(out * scale + p['lift'])
        result.append(pos + card_offset(tc, side, normal, p, width) + x_axis * (x * scale) + z_axis * z)
    return result


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------

class HairCardNode(om.MPxNode):
    """Nhận curve (toạ độ thế giới), Proxy và mesh mẫu không bắt buộc, xuất mesh card."""

    aInCurve = None
    aInProxy = None
    aInTemplate = None
    aTemplatePivot = None
    aOutMesh = None
    aParams = {}

    def __init__(self):
        om.MPxNode.__init__(self)
        # Proxy đã dựng MMeshIntersector, theo khoá số đỉnh và vài toạ độ
        self._proxy_key = None
        self._intersector = None
        self._proxy_data = None
        # Mẫu đã duỗi (template_coords), theo khoá số đỉnh, vài toạ độ và pivot
        self._template_key = None
        self._template_cache = None

    @staticmethod
    def creator():
        return HairCardNode()

    @staticmethod
    def initialize():
        cls = HairCardNode
        typed = om.MFnTypedAttribute()
        cls.aInCurve = typed.create('inCurve', 'icv', om.MFnData.kNurbsCurve)
        typed.storable = False
        typed = om.MFnTypedAttribute()
        cls.aInProxy = typed.create('inProxy', 'ipx', om.MFnData.kMesh)
        typed.storable = False
        typed = om.MFnTypedAttribute()
        cls.aInTemplate = typed.create('inTemplate', 'itp', om.MFnData.kMesh)
        typed.storable = False
        typed = om.MFnTypedAttribute()
        cls.aOutMesh = typed.create('outMesh', 'om', om.MFnData.kMesh)
        typed.writable = False
        typed.storable = False
        # Pivot của mẫu (nối từ transform.rotatePivot, cùng hệ toạ độ với đỉnh của mẫu)
        num = om.MFnNumericAttribute()
        children = [num.create('templatePivot' + k, 'tpv' + k.lower(), om.MFnNumericData.kDouble, 0.0)
                    for k in 'XYZ']
        num = om.MFnNumericAttribute()
        cls.aTemplatePivot = num.create('templatePivot', 'tpv', children[0], children[1], children[2])
        num.storable = True
        num.keyable = False
        for attr in (cls.aInCurve, cls.aInProxy, cls.aInTemplate, cls.aTemplatePivot, cls.aOutMesh):
            om.MPxNode.addAttribute(attr)

        cls.aParams = {}
        for name, short, kind, default, hard_min in PARAMS:
            num = om.MFnNumericAttribute()
            api_type = om.MFnNumericData.kInt if kind == 'int' else om.MFnNumericData.kDouble
            attr = num.create(name, short, api_type, default)
            num.keyable = False
            num.storable = True
            if hard_min is not None:
                num.setMin(hard_min)
            om.MPxNode.addAttribute(attr)
            cls.aParams[name] = (attr, kind)

        for attr in [cls.aInCurve, cls.aInProxy, cls.aInTemplate, cls.aTemplatePivot] + \
                [a for a, _ in cls.aParams.values()]:
            om.MPxNode.attributeAffects(attr, cls.aOutMesh)

    # ---- Đầu vào ----

    def _connected_mesh(self, block, attr):
        """Mesh ở attr đầu vào, None nếu không nối. Gỡ kết nối thì datablock vẫn giữ giá trị
        cuối, nên phải kiểm tra plug còn nối hay không."""
        if not om.MPlug(self.thisMObject(), attr).isConnected:
            return None
        try:
            mesh = block.inputValue(attr).asMesh()
        except RuntimeError:
            return None
        return None if mesh.isNull() else mesh

    def _proxy_normals(self, block, points):
        """Pháp tuyến Proxy tại điểm gần nhất của từng điểm (phần tử None nếu suy biến), None
        nếu không nối Proxy."""
        mesh = self._connected_mesh(block, HairCardNode.aInProxy)
        if mesh is None:
            self._proxy_key = None
            self._intersector = None
            return None
        fn = om.MFnMesh(mesh)
        count = fn.numVertices
        key = [count, fn.numPolygons]
        for index in range(0, count, max(1, count // 16)):
            p = fn.getPoint(index)
            key.extend((p.x, p.y, p.z))
        key = tuple(key)
        if key != self._proxy_key or self._intersector is None:
            self._proxy_data = om.MFnMeshData().create()
            copy = om.MFnMesh().copy(mesh, self._proxy_data)
            self._intersector = om.MMeshIntersector()
            self._intersector.create(copy, om.MMatrix())
            self._proxy_key = key
        out = []
        for point in points:
            normal = om.MVector(self._intersector.getClosestPoint(point).normal)
            out.append(normal.normal() if normal.length() > 1e-9 else None)
        return out

    def _template_pivot(self, block):
        """Pivot của mẫu, None nếu không nối (khi đó gốc là đầu gần gốc toạ độ của mẫu)."""
        if not om.MPlug(self.thisMObject(), HairCardNode.aTemplatePivot).isConnected:
            return None
        return list(block.inputValue(HairCardNode.aTemplatePivot).asDouble3())

    def _template_data(self, block):
        """(điểm, counts, connects, us, vs, uv_counts, uv_ids) của mesh mẫu, None nếu không có."""
        mesh = self._connected_mesh(block, HairCardNode.aInTemplate)
        if mesh is None:
            return None
        fn = om.MFnMesh(mesh)
        if fn.numVertices < 3:
            return None
        counts, connects = fn.getVertices()
        us, vs = fn.getUVs()
        uv_counts, uv_ids = fn.getAssignedUVs()
        return (list(fn.getPoints()), list(counts), list(connects), list(us), list(vs),
                list(uv_counts), list(uv_ids))

    def _template_coords(self, template, pivot):
        """Mẫu đã duỗi, tính lại khi mẫu hoặc pivot đổi."""
        points = template[0]
        count = len(points)
        key = [count, len(template[1])]
        for index in range(0, count, max(1, count // 16)):
            p = points[index]
            key.extend((p[0], p[1], p[2]))
        key.append(tuple(pivot) if pivot is not None else None)
        key = tuple(key)
        if key != self._template_key or self._template_cache is None:
            pts = [(p[0], p[1], p[2]) for p in points]
            uvals, vvals = vertex_uv(count, template[1], template[2], template[3], template[4],
                                     template[5], template[6])
            self._template_cache = template_coords(pts, template[1], template[2], uvals, vvals,
                                                   pivot)
            self._template_key = key
        return self._template_cache

    def compute(self, plug, block):
        cls = HairCardNode
        if plug.attribute() != cls.aOutMesh:
            return None
        mesh_data = om.MFnMeshData().create()
        curve = block.inputValue(cls.aInCurve).asNurbsCurve()
        if not curve.isNull():
            params = {}
            for name, (attr, kind) in cls.aParams.items():
                handle = block.inputValue(attr)
                params[name] = handle.asInt() if kind == 'int' else handle.asDouble()
            try:
                self._fill(block, curve, params, mesh_data)
            except RuntimeError:
                mesh_data = om.MFnMeshData().create()
        out = block.outputValue(cls.aOutMesh)
        out.setMObject(mesh_data)
        block.setClean(plug)
        return None

    def _fill(self, block, curve, params, mesh_data):
        fn = om.MFnNurbsCurve(curve)
        # keep: chỉ dựng card trên phần đầu curve
        length = fn.length() * min(1.0, max(0.01, params['keep']))
        if length < 1e-6:
            return
        samples = max(MIN_SAMPLES, fn.numSpans * 6, params['rows'] * SAMPLES_PER_ROW)
        points = []
        for i in range(samples + 1):
            param = fn.findParamFromLength(length * i / float(samples))
            points.append(fn.getPointAtParam(param, om.MSpace.kObject))
        start_side = None
        normals = self._proxy_normals(block, points)
        normal = normals[0] if normals else None
        if normal is not None:
            # Hướng chảy của sợi: dây cung gốc -> ngọn (tiếp tuyến ở gốc thường gần trùng
            # pháp tuyến nên không dùng được). Bề ngang vuông góc với hướng chảy và pháp
            # tuyến, tức nằm trên bề mặt Proxy.
            for chord in (points[-1] - points[0], points[len(points) // 2] - points[0],
                          points[1] - points[0]):
                side = chord ^ normal
                if side.length() > 1e-3 * max(chord.length(), 1e-9):
                    start_side = side.normal()
                    break
        path = _Path(points, start_side, normals)

        mesh = om.MFnMesh()
        template = self._template_data(block)
        if template is not None:
            coords, width = self._template_coords(template, self._template_pivot(block))
            verts = deform_template(path, coords, width, params)
            mesh.create(om.MPointArray(verts), template[1], template[2], parent=mesh_data)
            if template[3]:
                mesh.setUVs(template[3], template[4])
                mesh.assignUVs(template[5], template[6])
        else:
            verts, counts, connects, us, vs = build_plane(path, params)
            mesh.create(om.MPointArray(verts), counts, connects, parent=mesh_data)
            mesh.setUVs(us, vs)
            mesh.assignUVs(counts, connects)
            for edge in range(mesh.numEdges):
                mesh.setEdgeSmoothing(edge, True)
            mesh.cleanupEdgeSmoothing()


def initializePlugin(obj):
    plugin = om.MFnPlugin(obj, 'MT_HairTools', VERSION, 'Any')
    plugin.registerNode(NODE_NAME, om.MTypeId(NODE_ID), HairCardNode.creator,
                        HairCardNode.initialize, om.MPxNode.kDependNode)


def uninitializePlugin(obj):
    om.MFnPlugin(obj).deregisterNode(om.MTypeId(NODE_ID))
