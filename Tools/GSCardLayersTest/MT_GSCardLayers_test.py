# -*- coding: utf-8 -*-
"""Bản thử Card Layers dùng card của GS CurveTools v2 (chưa ghép vào MT_HairTools).

Mỗi lớp (Base, Structural, Breakup, Flyaway) lấy mẫu là card GS có sẵn trong scene. Với mỗi
Curve đang chọn, script nhân bản card mẫu của từng lớp thành card GS mới:

    GS_CardLayers_TEST_GRP > gsCluster# > gsCard# > pathCurve#, geoCard#

- Mỗi card có pathCurve và node GSCT_CurveMeshGeneratorNode riêng, đúng cấu tạo của GS, nên mọi
  thông số (Width, Twist, Orientation, Taper, UV...) chỉnh trên cửa sổ GS CurveTools như thường.
- Bám Curve: curve gốc nối vào pathCurveShape.create nên kéo Guide thì card chạy theo.
- Hướng mặt: ghi vào Orientation, Twist của GS sao cho mặt card quay ra ngoài Proxy.
- Xếp tầng: dời các CV của pathCurve (trừ CV gốc) theo pháp tuyến của card Base, mỗi tầng một khe
  nhỏ. Gốc không bị dời nên các card luôn mọc từ cùng một chỗ.

Script chỉ dùng lệnh Maya và attr công khai trên node của GS, không sửa file nào của GS và
không đụng tới các mục có sẵn của MT_HairTools.

Cách chạy: kéo file này vào viewport, hoặc trong Script Editor (Python):

    import sys, maya.cmds as cmds
    path = cmds.internalVar(userScriptDir=True) + 'MT_HairTools/Tools/GSCardLayersTest'
    if path not in sys.path: sys.path.insert(0, path)
    sys.modules.pop('MT_GSCardLayers_test', None)
    import MT_GSCardLayers_test
    MT_GSCardLayers_test.show()
"""
from __future__ import division

import math
import random
import time
import zlib

import maya.api.OpenMaya as om2
import maya.cmds as cmds


GEN = 'GSCT_CurveMeshGeneratorNode'
ROOT_GROUP = 'GS_CardLayers_TEST_GRP'
CLUSTER_ATTR = 'isMTGSCluster'
LAYER_ATTR = 'mtGSLayer'
SLOT_ATTR = 'mtGSSlot'
# Độ dời tầng đã cộng vào từng CV của pathCurve (x y z nối tiếp), để lần căn sau trừ ra
OFFSET_ATTR = 'mtGSOffset'
IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]

# (nhãn, số thẻ mỗi cụm, đầu tên group mẫu dùng khi tự điền)
LAYERS = (
    (u'Base', 1, 'base'),
    (u'Structural', 1, 'stru'),
    (u'Breakup', 2, 'breakup'),
    (u'Flyaway', 1, 'flyaway'),
)
# Khe hở giữa hai thẻ liền nhau: tỉ lệ so với bề ngang thẻ rộng nhất của cụm
GAP_RATIO = 0.03
# Độ dốc lớn nhất của các tầng khi tách dần khỏi gốc (độ dời / quãng đường từ gốc)
ROOT_SLOPE = 0.5
# Twist tự đặt không vượt quá mức này (độ) và phải áp mặt hơn hẳn mới được dùng
TWIST_LIMIT = 90
TWIST_COST = 0.05
# Thẻ chép góc quay của Base mà lệch hơn Base quá mức này (độ) thì đã được uốn riêng: tự tính hướng
COPY_LIMIT = 10.0

WINDOW = 'MT_GSCardLayersTestWin'
# Mẫu của từng lớp, lưu theo UUID của pathCurve (chỉ trong phiên Maya này, không ghi vào scene)
_TEMPLATES = globals().get('_TEMPLATES') or [[] for _ in LAYERS]


# ---------------------------------------------------------------------------
# Tra cứu
# ---------------------------------------------------------------------------

def _long(node):
    found = cmds.ls(node, long=True) if node else None
    return found[0] if found else None


def _uuid(node):
    return cmds.ls(node, uuid=True)[0]


def _parent(node):
    parents = cmds.listRelatives(node, parent=True, fullPath=True)
    return parents[0] if parents else None


def _dag(node):
    selection = om2.MSelectionList()
    selection.add(node)
    return selection.getDagPath(0)


def _world_length(shape, samples=64):
    """Độ dài curve theo toạ độ thế giới. MFnNurbsCurve.length() tính theo toạ độ riêng của curve
    nên sai khi curve có scale (curve mẫu của GS thường có)."""
    fn = om2.MFnNurbsCurve(_dag(shape))
    first, last = fn.knotDomain
    points = [fn.getPointAtParam(first + (last - first) * i / float(samples), om2.MSpace.kWorld)
              for i in range(samples + 1)]
    return sum((b - a).length() for a, b in zip(points, points[1:]))


def _curve_shapes(items):
    """Mọi curve shape (tên dài) của items, kể cả curve nằm trong group."""
    if not items:
        return []
    found = cmds.ls(items, long=True, type='nurbsCurve', noIntermediate=True) or []
    found += cmds.listRelatives(items, allDescendents=True, type='nurbsCurve', fullPath=True,
                                noIntermediate=True) or []
    out = []
    for shape in found:
        if shape not in out:
            out.append(shape)
    return out


def generator_of(shape):
    """Node generator của GS lấy dữ liệu từ curve shape, không có thì None."""
    nodes = cmds.listConnections(shape + '.worldSpace', source=False, destination=True,
                                 type=GEN) or []
    return nodes[0] if nodes else None


class Card(object):
    """Một card GS: curve (transform), shape, gen (node), geo (transform), mesh (shape)."""

    def __init__(self, shape):
        self.shape = shape
        self.curve = _parent(shape)
        self.gen = generator_of(shape)
        meshes = cmds.listConnections(self.gen + '.outputMesh', source=False, destination=True,
                                      shapes=True, type='mesh') or [] if self.gen else []
        self.mesh = _long(meshes[0]) if meshes else None
        self.geo = _parent(self.mesh) if self.mesh else None

    def valid(self):
        return bool(self.gen and self.mesh)

    def get(self, attr):
        return cmds.getAttr(self.gen + '.' + attr)

    def set(self, attr, value):
        cmds.setAttr(self.gen + '.' + attr, value)

    def is_flat(self):
        """Card phẳng (không phải tube): mới tính được hướng mặt và độ cách tầng."""
        return self.get('shape') == 0


def cards_in(items):
    """Card GS trong items: chọn group, pathCurve hay geoCard đều được."""
    items = cmds.ls(items, long=True) or [] if items else []
    shapes = _curve_shapes(items)
    meshes = cmds.ls(items, long=True, type='mesh') or []
    for item in items:
        meshes += cmds.listRelatives(item, shapes=True, type='mesh', fullPath=True) or []
    for mesh in meshes:
        for gen in cmds.listConnections(mesh + '.inMesh', source=True, destination=False,
                                        type=GEN) or []:
            source = cmds.listConnections(gen + '.inputCurve', source=True, destination=False,
                                          shapes=True) or []
            shapes += [_long(s) for s in source if _long(s) not in shapes]
    cards = [Card(shape) for shape in shapes]
    return [card for card in cards if card.valid()]


def _selected_objects():
    return cmds.ls(selection=True, long=True, objectsOnly=True) or []


def _is_guide(shape):
    return cmds.attributeQuery('isHairFlowGuide', node=_parent(shape), exists=True)


def _source_of(shape):
    """Curve gốc đang điều khiển pathCurve, không có thì None."""
    source = cmds.listConnections(shape + '.create', source=True, destination=False,
                                  shapes=True, type='nurbsCurve') or []
    return _long(source[0]) if source else None


def _has_cards(shape):
    """Curve gốc đã có card do script này tạo và còn bám."""
    for node in cmds.listConnections(shape + '.worldSpace', source=False, destination=True,
                                     type='nurbsCurve') or []:
        if cmds.attributeQuery(OFFSET_ATTR, node=node, exists=True):
            return True
    return False


def target_curves():
    """Curve đang chọn sẽ nhận card: bỏ Guide, bỏ pathCurve của GS."""
    return [s for s in _curve_shapes(_selected_objects())
            if not _is_guide(s) and not generator_of(s)]


def proxy_shape():
    """Shape của Proxy Mesh đặt trong MT_HairTools, None nếu chưa đặt."""
    items = cmds.ls('*.isHairCardProxy', objectsOnly=True) or []
    if not items:
        return None
    shapes = cmds.listRelatives(items[0], allDescendents=True, type='mesh', fullPath=True,
                                noIntermediate=True) or []
    return shapes[0] if shapes else None


def _clusters():
    return cmds.ls('*.' + CLUSTER_ATTR, objectsOnly=True, long=True) or []


def cluster_cards(cluster):
    """Card trong cụm, xếp theo tầng (lớp rồi số thứ tự trong lớp)."""
    out = []
    for group in cmds.listRelatives(cluster, children=True, fullPath=True) or []:
        if not cmds.attributeQuery(LAYER_ATTR, node=group, exists=True):
            continue
        cards = cards_in([group])
        if cards:
            key = (cmds.getAttr(group + '.' + LAYER_ATTR), cmds.getAttr(group + '.' + SLOT_ATTR))
            out.append((key, cards[0]))
    out.sort(key=lambda item: item[0])
    return out


def selected_clusters():
    """Cụm của các node đang chọn (đi ngược lên cha); không chọn cụm nào thì mọi cụm."""
    every = _clusters()
    picked = []
    for item in _selected_objects():
        for cluster in every:
            if (item == cluster or item.startswith(cluster + '|')
                    or cluster.startswith(item + '|')) and cluster not in picked:
                picked.append(cluster)
    return picked or every


# ---------------------------------------------------------------------------
# Mẫu của từng lớp
# ---------------------------------------------------------------------------

def layer_templates(layer):
    """Card mẫu còn trong scene của lớp."""
    out = []
    for uid in _TEMPLATES[layer]:
        paths = cmds.ls(uid, long=True) or []
        out += cards_in(paths[:1])
    return out


def set_templates(layer, cards):
    _TEMPLATES[layer] = [_uuid(card.curve) for card in cards]


def _card_label(card):
    group = _parent(card.curve)
    return (group or card.curve).split('|')[-1]


def auto_fill():
    """Tự điền mẫu theo tên group: BaseLong, Structural_0, BreakupShort... Chỉ lấy card có trong
    danh sách Template của GS; scene chưa có danh sách đó thì xét mọi card GS."""
    curves = []
    for node in cmds.ls(type='network') or []:
        if cmds.attributeQuery('gsCurveToolsTemplateRepository', node=node, exists=True):
            curves += cmds.listConnections(node + '.templates', source=True,
                                           destination=False) or []
    if not curves:
        curves = [s for g in cmds.ls(type=GEN) or []
                  for s in cmds.listConnections(g + '.inputCurve') or []]
    cards = [c for c in cards_in(curves)
             if not cmds.attributeQuery(OFFSET_ATTR, node=c.curve, exists=True)]
    total = 0
    for layer, (_, _, prefix) in enumerate(LAYERS):
        found = [c for c in cards if _card_label(c).lower().startswith(prefix)]
        if found:
            set_templates(layer, found)
            total += len(found)
    return total


def pick_templates(table, length, seed, count):
    """Chọn count mẫu cho một lớp: lấy các mẫu có độ dài gần Curve nhất (theo log tỉ lệ), xáo
    theo seed rồi phát lần lượt, nên hai thẻ Breakup dùng hai mẫu khác nhau nếu có đủ mẫu.
    table: [(card, độ dài)]."""
    scores = [abs(math.log(max(length, 1e-6) / max(size, 1e-6))) for _, size in table]
    best = min(scores)
    good = [card for (card, _), score in zip(table, scores) if score <= best + 0.2]
    random.Random(seed).shuffle(good)
    return [good[i % len(good)] for i in range(count)]


# ---------------------------------------------------------------------------
# GS layer
# ---------------------------------------------------------------------------

def gs_collection():
    """Node network giữ GS layer của collection Main, None nếu scene chưa mở GS CurveTools."""
    found = [n for n in cmds.ls(type='network') or []
             if cmds.attributeQuery('gsCurveLayers', node=n, exists=True)
             and cmds.attributeQuery('gsGeoLayers', node=n, exists=True)]
    for node in found:
        if cmds.attributeQuery('gsIsMainCollection', node=node, exists=True) \
                and cmds.getAttr(node + '.gsIsMainCollection'):
            return node
    return found[0] if found else None


def _layer_node(collection, attr, index):
    nodes = cmds.listConnections('{}.{}[{}]'.format(collection, attr, index), source=True,
                                 destination=False, type='displayLayer') or []
    return nodes[0] if nodes else None


def free_layer_start():
    """GS layer đầu tiên mà nó và các layer kế tiếp (đủ cho mọi lớp) đều chưa dùng."""
    collection = gs_collection()
    if not collection:
        return 0
    for start in range(0, 80 - len(LAYERS)):
        used = False
        for index in range(start, start + len(LAYERS)):
            node = _layer_node(collection, 'gsCurveLayers', index)
            if node and cmds.editDisplayLayerMembers(node, query=True):
                used = True
        if not used:
            return start
    return 0


def ensure_gs_layer(index):
    """(layer của curve, layer của geo) cho GS layer số index, thiếu thì tạo giống cách GS lưu:
    displayLayer nối message vào node collection, geo ở chế độ Reference."""
    collection = gs_collection()
    if not collection:
        return None
    out = []
    for attr, display_type in (('gsCurveLayers', 0), ('gsGeoLayers', 2)):
        node = _layer_node(collection, attr, index)
        if not node:
            node = cmds.createNode('displayLayer', name='gsCurveToolsLayer#', skipSelect=True)
            cmds.setAttr(node + '.isHistoricallyInteresting', 0)
            cmds.setAttr(node + '.displayType', display_type)
            cmds.connectAttr(node + '.message', '{}.{}[{}]'.format(collection, attr, index))
        out.append(node)
    return out


# ---------------------------------------------------------------------------
# Hướng mặt card
# ---------------------------------------------------------------------------

class Proxy(object):
    """Pháp tuyến bề mặt Proxy gần một điểm (toạ độ thế giới)."""

    def __init__(self, shape):
        path = _dag(shape)
        self.matrix = path.inclusiveMatrix()
        self.normal_matrix = self.matrix.inverse().transpose()
        self.finder = om2.MMeshIntersector()
        self.finder.create(path.node(), self.matrix)

    def normal(self, point):
        hit = self.finder.getClosestPoint(om2.MPoint(point))
        return (om2.MVector(hit.normal) * self.normal_matrix).normal()


def _rows(card):
    """Các hàng đỉnh của card từ gốc tới ngọn: [[MVector]]. None nếu lưới không đúng dạng."""
    points = om2.MFnMesh(_dag(card.mesh)).getPoints(om2.MSpace.kWorld)
    size = card.get('widthDivisions') + 1
    if len(points) < 2 * size or len(points) % size:
        return None
    return [[om2.MVector(points[i + k]) for k in range(size)]
            for i in range(0, len(points), size)]


class Frames(object):
    """Hệ trục từng hàng của card đọc từ mesh thật: tâm, tiếp tuyến, pháp tuyến mặt trước, vị
    trí dọc thẻ t (0 ở gốc, 1 ở ngọn)."""

    def __init__(self, card):
        self.rows = _rows(card)
        if not self.rows:
            raise RuntimeError(u"Không đọc được lưới của {}.".format(card.geo))
        self.centers = [(r[0] + r[-1]) * 0.5 for r in self.rows]
        count = len(self.rows)
        self.tangents = [(self.centers[min(count - 1, i + 1)] - self.centers[max(0, i - 1)]).normal()
                         for i in range(count)]
        walked = [0.0]
        for a, b in zip(self.centers, self.centers[1:]):
            walked.append(walked[-1] + (b - a).length())
        self.t = [w / (walked[-1] or 1.0) for w in walked]
        # Mặt trước theo mesh thật nên flipFrame, reverseNormals của mẫu được tính luôn
        normals = [self.tangents[i] ^ (r[0] - r[-1]) for i, r in enumerate(self.rows)]
        front = om2.MFnMesh(_dag(card.mesh)).getPolygonNormal(0, om2.MSpace.kWorld)
        sign = 1.0 if normals[0] * front >= 0.0 else -1.0
        self.normals = [(n * sign).normal() for n in normals]

    def locate(self, t):
        """(chỉ số hàng, tỉ lệ tới hàng sau) ứng với vị trí t."""
        for i in range(len(self.t) - 2):
            if t <= self.t[i + 1]:
                break
        else:
            i = len(self.t) - 2
        span = self.t[i + 1] - self.t[i]
        return i, min(1.0, max(0.0, (t - self.t[i]) / span)) if span > 1e-9 else 0.0

    def normal(self, t):
        i, a = self.locate(t)
        return (self.normals[i] * (1.0 - a) + self.normals[i + 1] * a).normal()

    def section(self, t):
        """Mặt cắt ngang ở hàng gần vị trí t: [(vị trí ngang, độ cao)] so với tâm hàng."""
        i, a = self.locate(t)
        i += a > 0.5
        side = (self.normals[i] ^ self.tangents[i]).normal()
        return sorted(((p - self.centers[i]) * side, (p - self.centers[i]) * self.normals[i])
                      for p in self.rows[i])


def _facing_error(frames, proxy):
    """[(góc cần quay quanh tiếp tuyến để mặt trước hướng ra ngoài Proxy, trọng số, t)]. Trọng số
    nhỏ khi sợi gần vuông góc bề mặt (hướng ra ngoài lúc đó không xác định được góc quay)."""
    out = []
    for center, tangent, normal, t in zip(frames.centers, frames.tangents, frames.normals, frames.t):
        outward = proxy.normal(center)
        flat = outward - tangent * (outward * tangent)
        angle = math.atan2((normal ^ flat) * tangent, normal * flat)
        out.append((angle, max(0.0, flat.length() - 0.15), t))
    return out


def facing_score(card, proxy):
    """Độ lệch trung bình (độ) giữa mặt trước card và hướng ra ngoài Proxy."""
    items = _facing_error(Frames(card), proxy)
    total = sum(w for _, w, _ in items)
    return math.degrees(sum(abs(a) * w for a, w, _ in items) / total) if total > 1e-9 else 0.0


def _best_turn(items, use_twist):
    """(orientation, twist) theo radian để góc lệch còn lại nhỏ nhất. Thử từng mức twist trong
    khoảng cho phép, mỗi mức có orientation tốt nhất tính thẳng ra được. Có trừ điểm nhẹ theo
    twist: chỉ xoắn khi thật sự áp mặt hơn, và không bao giờ xoắn quá TWIST_LIMIT."""
    total = sum(w for _, w, _ in items)
    if total < 1e-9:
        return 0.0, 0.0
    best = None
    steps = range(-TWIST_LIMIT, TWIST_LIMIT + 1, 3) if use_twist else (0,)
    for degrees in steps:
        twist = math.radians(degrees)
        x = sum(w * math.cos(a - twist * t) for a, w, t in items)
        y = sum(w * math.sin(a - twist * t) for a, w, t in items)
        score = math.hypot(x, y) / total - TWIST_COST * abs(degrees) / TWIST_LIMIT
        if best is None or score > best[0]:
            best = (score, math.atan2(y, x), twist)
    return best[1], best[2]


def orient_card(card, proxy, use_twist=True):
    """Ghi Initial Tangent Axis, Orientation (và Twist) của GS để mặt trước card hướng ra ngoài
    Proxy, tốt nhất tính trên cả chiều dài thẻ."""
    cvs = om2.MFnNurbsCurve(_dag(card.shape)).cvPositions(om2.MSpace.kWorld)
    root = om2.MVector(cvs[1] - cvs[0]).normal()
    # Trục vuông góc nhất với gốc sợi: khung của GS không bị suy biến hay lật khi sợi đổi dáng
    card.set('initialTangentAxis', min(range(3), key=lambda k: abs(root[k])))
    card.set('orientation', 0.0)
    if use_twist:
        card.set('twist', 0.0)
    orientation, twist = _best_turn(_facing_error(Frames(card), proxy), use_twist)
    if use_twist:
        card.set('twist', math.degrees(twist))
    card.set('orientation', math.degrees(orientation) % 360.0)


def copy_turn(card, leader, use_twist=True):
    """Cho card quay giống hệt card đầu cụm nên các tầng song song với nhau. Mẫu có mặt trước
    ngược chiều (flipFrame, reverseNormals) thì quay thêm nửa vòng."""
    for attr in ('initialTangentAxis', 'orientation') + (('twist',) if use_twist else ()):
        card.set(attr, leader.get(attr))
    if Frames(card).normals[0] * Frames(leader).normals[0] < 0.0:
        card.set('orientation', (leader.get('orientation') + 180.0) % 360.0)


def restore_turn(card, normals):
    """Chỉnh Orientation để mặt card về lại hướng normals (pháp tuyến từng hàng). Dời CV cạnh gốc
    làm tiếp tuyến ở gốc nghiêng đi, GS dựng khung từ đó nên cả card xoay lệch một góc đều."""
    frames = Frames(card)
    x = y = 0.0
    for target, normal, tangent in zip(normals, frames.normals, frames.tangents):
        flat = target - tangent * (target * tangent)
        x += normal * flat
        y += (normal ^ flat) * tangent
    card.set('orientation', (card.get('orientation') + math.degrees(math.atan2(y, x))) % 360.0)


# ---------------------------------------------------------------------------
# Xếp tầng
# ---------------------------------------------------------------------------

def _height(section, x):
    """Độ cao của mặt cắt ngang tại vị trí ngang x."""
    for (x0, h0), (x1, h1) in zip(section, section[1:]):
        if x0 <= x <= x1:
            return h0 + (h1 - h0) * (x - x0) / (x1 - x0) if x1 > x0 else max(h0, h1)
    return None


def _bulge(lower, upper):
    """Phần mặt cong (Profile) của thẻ lower nhô qua thẻ upper khi đặt hai mặt cắt ngang chung tâm,
    thẻ phẳng thì bằng 0. Cố ý không so vị trí thật của hai thẻ: thẻ đã được uốn riêng nằm chéo
    nhau là chủ ý, đẩy cả thẻ ra cho hết chéo thì các tầng văng xa khỏi đầu."""
    need = 0.0
    for t in (0.25, 0.5, 0.75):
        low, high = lower.section(t), upper.section(t)
        for x in [x for x, _ in low + high]:
            a, b = _height(low, x), _height(high, x)
            if a is not None and b is not None:
                need = max(need, a - b)
    return need


def _cv_fractions(shape):
    """Vị trí dọc curve (0..1 theo độ dài) của từng CV."""
    fn = om2.MFnNurbsCurve(_dag(shape))
    total = fn.length() or 1.0
    out = []
    for point in fn.cvPositions(om2.MSpace.kWorld):
        _, param = fn.closestPoint(point, space=om2.MSpace.kWorld)
        out.append(fn.findLengthFromParam(param) / total)
    return out


def _stored_offset(card, count):
    """Độ dời tầng đang có trên pathCurve cho count CV. Số CV đã đổi (nút Rebuild của GS) thì nội
    suy theo thứ tự CV, để lần căn sau không dời chồng lên lần trước."""
    values = []
    if cmds.attributeQuery(OFFSET_ATTR, node=card.curve, exists=True):
        values = cmds.getAttr(card.curve + '.' + OFFSET_ATTR) or []
    size = len(values) // 3
    if size < 2 or count < 2:
        return [0.0] * (3 * count)
    if size == count:
        return list(values)
    out = []
    for k in range(count):
        place = k * (size - 1) / float(count - 1)
        i = min(size - 2, int(place))
        a = place - i
        out += [values[3 * i + n] * (1.0 - a) + values[3 * i + 3 + n] * a for n in range(3)]
    return out


def _write_offset(card, values):
    """Đổi độ dời tầng của pathCurve thành values (x y z từng CV). Chỉ cộng phần chênh so với
    lần trước nên CV người dùng đã kéo tay vẫn giữ. Curve đang bám: controlPoints là tweak cộng
    lên dáng curve gốc; curve đã tách: controlPoints là toạ độ CV."""
    # Ép shape tính xong trước khi ghi tweak, nếu không số CV còn là của card mẫu
    count = cmds.getAttr(card.shape + '.spans') + cmds.getAttr(card.shape + '.degree')
    plug = '{}.controlPoints[0:{}]'.format(card.shape, count - 1)
    current = [v for point in cmds.getAttr(plug) for v in point]
    old = _stored_offset(card, count)
    if len(current) != len(values):
        raise RuntimeError(u"{}: số CV không khớp ({} và {}).".format(
            card.curve, len(current) // 3, len(values) // 3))
    cmds.setAttr(plug, *[c - o + v for c, o, v in zip(current, old, values)])
    if not cmds.attributeQuery(OFFSET_ATTR, node=card.curve, exists=True):
        cmds.addAttr(card.curve, longName=OFFSET_ATTR, dataType='doubleArray')
    cmds.setAttr(card.curve + '.' + OFFSET_ATTR, values, type='doubleArray')


def _clear_offset(card):
    count = cmds.getAttr(card.shape + '.spans') + cmds.getAttr(card.shape + '.degree')
    _write_offset(card, [0.0] * (3 * count))


def arrange_cluster(cards, proxy, use_twist=True):
    """Quay mặt mọi card của cụm ra ngoài rồi xếp tầng: thẻ đầu nằm đúng trên curve, mỗi thẻ sau
    cách thẻ trước một khe nhỏ. Chỉ dời các CV không phải gốc. Thẻ chung dáng thì quay giống Base
    để các tầng song song, thẻ đã uốn riêng thì tự tính hướng. Trả về danh sách độ dời."""
    flat = [card for card in cards if card.is_flat()]
    if not flat:
        return []
    # Không có Proxy thì giữ hướng mặt đang thấy, lấy trước khi bỏ độ dời cũ
    normals = [Frames(card).normals for card in flat] if not proxy else None
    for card in flat:
        _clear_offset(card)
    if proxy:
        orient_card(flat[0], proxy, use_twist)
        limit = facing_score(flat[0], proxy) + COPY_LIMIT
        for card in flat[1:]:
            copy_turn(card, flat[0], use_twist)
            if facing_score(card, proxy) > limit:
                orient_card(card, proxy, use_twist)
    frames = [Frames(card) for card in flat]
    normals = normals or [frame.normals for frame in frames]
    gap = GAP_RATIO * max(card.get('width') * card.get('scaleFactor') for card in flat)
    offsets = [0.0]
    for lower, upper in zip(frames, frames[1:]):
        offsets.append(offsets[-1] + gap + _bulge(lower, upper))
    for card, offset, target in zip(flat, offsets, normals):
        # Tính theo CV của từng card: nút Rebuild của GS có thể đã đổi số CV riêng một card
        length = _world_length(card.shape)
        values = []
        for k, t in enumerate(_cv_fractions(card.shape)):
            # Các tầng tách dần từ gốc theo cùng một tỉ lệ, CV sát gốc không bị bẻ gập
            ramp = min(1.0, ROOT_SLOPE * t * length / offsets[-1]) if k and offsets[-1] else 0.0
            normal = frames[0].normal(t) * (offset * ramp)
            values += [normal.x, normal.y, normal.z]
        _write_offset(card, values)
        if offset:
            restore_turn(card, target)
    return offsets


# ---------------------------------------------------------------------------
# Tạo, tách, xoá
# ---------------------------------------------------------------------------

def _clone(template, parent, layer, slot):
    """Bản sao độc lập của card mẫu (curve, mesh, node generator) trong group gsCard# mới."""
    originals = [template.curve, template.geo]
    names = cmds.duplicate(originals, upstreamNodes=True)
    # Bản sao nằm cạnh bản gốc: ghép tên với group cha để có đường dẫn đầy đủ, không nhầm với
    # node trùng tên ở chỗ khác trong scene
    copies = [(_parent(node) or '') + '|' + name.split('|')[-1]
              for node, name in zip(originals, names)]
    if not all(cmds.objExists(c) for c in copies) or set(copies) & set(originals):
        raise RuntimeError(u"Không nhân bản được card mẫu {}.".format(_card_label(template)))
    group = _long(cmds.createNode('transform', name='gsCard#', parent=parent, skipSelect=True))
    for attr, value in ((LAYER_ATTR, layer), (SLOT_ATTR, slot)):
        cmds.addAttr(group, longName=attr, attributeType='long')
        cmds.setAttr(group + '.' + attr, value)
    cmds.parent(copies, group, relative=True)
    card = cards_in([group])
    if len(card) != 1 or card[0].gen == template.gen:
        raise RuntimeError(u"Không nhân bản được card mẫu {}.".format(_card_label(template)))
    return card[0]


def _follow(card, source):
    """Nối curve gốc vào pathCurve. pathCurve lấy toạ độ thế giới của curve gốc nên không nhận
    thêm transform của group."""
    cmds.xform(card.curve, objectSpace=True, matrix=IDENTITY)
    cmds.setAttr(card.curve + '.inheritsTransform', 0)
    cmds.connectAttr(source + '.worldSpace[0]', card.shape + '.create', force=True)
    count = cmds.getAttr(card.shape + '.spans') + cmds.getAttr(card.shape + '.degree')
    # CV của card mẫu còn trong controlPoints sẽ bị hiểu là tweak: xoá hết
    for index in cmds.getAttr(card.shape + '.controlPoints', multiIndices=True) or []:
        if index >= count:
            cmds.removeMultiInstance('{}.controlPoints[{}]'.format(card.shape, index), b=True)
    cmds.setAttr('{}.controlPoints[0:{}]'.format(card.shape, count - 1), *([0.0] * (3 * count)))
    root = om2.MFnNurbsCurve(_dag(card.shape)).cvPosition(0, om2.MSpace.kWorld)
    cmds.xform(card.curve, objectSpace=True, pivots=(root.x, root.y, root.z))


def detach(card):
    """Tách pathCurve khỏi curve gốc, giữ dáng đang thấy: thành curve GS thường, không history."""
    if not _source_of(card.shape):
        return False
    fn = om2.MFnNurbsCurve(_dag(card.shape))
    points = [(p.x, p.y, p.z) for p in fn.cvPositions(om2.MSpace.kWorld)]
    knots, degree = list(fn.knots()), fn.degree
    plug = card.shape + '.create'
    source = cmds.connectionInfo(plug, sourceFromDestination=True)
    cmds.disconnectAttr(source, plug)
    cmds.curve(card.curve, replace=True, degree=degree, point=points, knot=knots)
    cmds.setAttr(card.curve + '.inheritsTransform', 1)
    parent = _parent(card.curve)
    if parent:
        # Group cha có thể đã bị dời: giữ curve đúng chỗ đang thấy
        cmds.xform(card.curve, worldSpace=True, matrix=IDENTITY)
    return True


def _curve_seed(shape, layer):
    root = om2.MFnNurbsCurve(_dag(shape)).cvPosition(0, om2.MSpace.kWorld)
    key = '{:.4f},{:.4f},{:.4f},{}'.format(root.x, root.y, root.z, layer)
    return zlib.crc32(key.encode('utf-8')) & 0x7fffffff


def _root_group():
    found = [n for n in cmds.ls(ROOT_GROUP, long=True, type='transform') or [] if n.count('|') == 1]
    return found[0] if found else _long(cmds.group(empty=True, world=True, name=ROOT_GROUP))


def create(shapes=None, live=True, use_twist=True, layer_start=None):
    """Tạo cụm card GS cho các curve (mặc định: đang chọn). Một bước undo.
    live: card bám curve gốc. layer_start: GS layer của lớp Base, các lớp sau kế tiếp; None thì
    card nằm cùng GS layer với mẫu. Trả về dict kết quả."""
    shapes = target_curves() if shapes is None else shapes
    todo = [s for s in shapes if not _has_cards(s)]
    table = []
    for layer in range(len(LAYERS)):
        table.append([(card, _world_length(card.shape))
                      for card in layer_templates(layer)])
    if not any(table):
        raise RuntimeError(u"Chưa có card GS mẫu cho lớp nào: chọn card GS rồi bấm Set.")
    if not shapes:
        raise RuntimeError(u"Hãy chọn Curve (hoặc group Curve) cần tạo card. Guide và pathCurve "
                           u"của GS bị bỏ qua. Guide Mode đang bật thì Curve bị khoá, tắt nó trước.")
    if not todo:
        raise RuntimeError(u"Các Curve đang chọn đều đã có card thử.")
    proxy = proxy_shape()
    proxy = Proxy(proxy) if proxy else None
    started = time.time()
    clusters, total, hidden = [], 0, []
    cmds.undoInfo(openChunk=True, chunkName='MT_GSCardLayersTest')
    try:
        parent = _root_group()
        display = {}
        if layer_start is not None:
            for layer in range(len(LAYERS)):
                nodes = ensure_gs_layer(layer_start + layer) if table[layer] else None
                if nodes:
                    display[layer] = nodes
                    if not all(cmds.getAttr(n + '.visibility') for n in nodes):
                        hidden.append(layer_start + layer)
        members = dict((layer, ([], [])) for layer in display)
        for shape in todo:
            cluster = _long(cmds.createNode('transform', name='gsCluster#', parent=parent,
                                            skipSelect=True))
            cmds.addAttr(cluster, longName=CLUSTER_ATTR, attributeType='bool', defaultValue=True)
            clusters.append(cluster)
            length = _world_length(shape)
            cards = []
            for layer, (_, count, _) in enumerate(LAYERS):
                if not table[layer]:
                    continue
                picked = pick_templates(table[layer], length, _curve_seed(shape, layer), count)
                for slot, template in enumerate(picked):
                    card = _clone(template, cluster, layer, slot)
                    _follow(card, shape)
                    cards.append(card)
                    if layer in display:
                        members[layer][0].append(card.curve)
                        members[layer][1].append(card.geo)
            arrange_cluster(cards, proxy, use_twist)
            if not live:
                for card in cards:
                    detach(card)
            total += len(cards)
        for layer, groups in members.items():
            for node, items in zip(display[layer], groups):
                cmds.editDisplayLayerMembers(node, items, noRecurse=True)
        cmds.select(clusters, replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    return {'clusters': clusters, 'cards': total, 'skipped': len(shapes) - len(todo),
            'proxy': bool(proxy), 'hidden_layers': hidden, 'seconds': time.time() - started}


def rearrange(use_twist=True):
    """Căn lại hướng mặt và tầng cho cụm đang chọn (không chọn: mọi cụm). Orientation và Twist
    chỉnh tay bị tính lại, các thông số GS khác giữ nguyên. Một bước undo."""
    proxy = proxy_shape()
    proxy = Proxy(proxy) if proxy else None
    clusters = selected_clusters()
    cmds.undoInfo(openChunk=True, chunkName='MT_GSCardLayersArrange')
    try:
        for cluster in clusters:
            arrange_cluster([card for _, card in cluster_cards(cluster)], proxy, use_twist)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(clusters)


def detach_selected():
    """Tách card đang chọn (không chọn card nào: mọi cụm) khỏi curve gốc. Một bước undo."""
    cards = [c for c in cards_in(_selected_objects())
             if cmds.attributeQuery(OFFSET_ATTR, node=c.curve, exists=True)]
    if not cards:
        cards = [card for cluster in _clusters() for _, card in cluster_cards(cluster)]
    cmds.undoInfo(openChunk=True, chunkName='MT_GSCardLayersDetach')
    try:
        return sum(1 for card in cards if detach(card))
    finally:
        cmds.undoInfo(closeChunk=True)


def select_layer(layer):
    """Chọn pathCurve của một lớp trong cụm đang chọn (không chọn: mọi cụm)."""
    curves = [card.curve for cluster in selected_clusters()
              for key, card in cluster_cards(cluster) if key[0] == layer]
    if curves:
        cmds.select(curves, replace=True)
    return len(curves)


# ---------------------------------------------------------------------------
# Cửa sổ
# ---------------------------------------------------------------------------

def _bind(func, *bound):
    def call(*_):
        return func(*bound)
    return call


def _message(text):
    om2.MGlobal.displayInfo(text)
    if cmds.text('mt_gst_status', exists=True):
        cmds.text('mt_gst_status', edit=True, label=text)


def _refresh():
    for layer in range(len(LAYERS)):
        names = u', '.join(_card_label(c) for c in layer_templates(layer))
        cmds.textField('mt_gst_tpl%d' % layer, edit=True, text=names or u'Chưa có mẫu',
                       annotation=names)


def _ui_set(layer):
    cards = [c for c in cards_in(_selected_objects())
             if not cmds.attributeQuery(OFFSET_ATTR, node=c.curve, exists=True)]
    if not cards:
        return cmds.warning(u"Hãy chọn một hoặc nhiều card GS (group, curve hay mesh đều được).")
    set_templates(layer, cards)
    _refresh()
    _message(u"{}: {} mẫu.".format(LAYERS[layer][0], len(cards)))


def _ui_clear(layer):
    _TEMPLATES[layer] = []
    _refresh()


def _ui_auto():
    count = auto_fill()
    _refresh()
    _message(u"Tự điền {} card mẫu theo tên.".format(count) if count
             else u"Không thấy card GS nào tên bắt đầu bằng Base, Stru, Breakup, Flyaway.")


def _checked(name):
    return cmds.checkBox(name, query=True, value=True)


def _ui_create():
    start = cmds.intField('mt_gst_layer', query=True, value=True) if _checked('mt_gst_use_layer') else None
    try:
        result = create(live=_checked('mt_gst_live'), use_twist=_checked('mt_gst_twist'),
                        layer_start=start)
    except RuntimeError as error:
        return cmds.warning(u"%s" % error)
    text = u"{} cụm, {} card GS, {:.1f} giây.".format(len(result['clusters']), result['cards'],
                                                     result['seconds'])
    if result['skipped']:
        text += u" Bỏ qua {} Curve đã có card.".format(result['skipped'])
    _message(text)
    if not result['proxy']:
        cmds.warning(u"Chưa đặt Proxy Mesh trong MT_HairTools: mặt card chưa được quay ra ngoài.")
    if result['hidden_layers']:
        cmds.warning(u"GS layer {} đang ẩn nên card chưa hiện.".format(
            u', '.join(str(i) for i in result['hidden_layers'])))


def _ui_arrange():
    _message(u"Đã căn lại {} cụm.".format(rearrange(_checked('mt_gst_twist'))))


def _ui_detach():
    _message(u"Đã tách {} card khỏi Curve.".format(detach_selected()))


def _ui_select(layer):
    _message(u"Chọn {} card {}.".format(select_layer(layer), LAYERS[layer][0]))


def _ui_delete():
    roots = cmds.ls(ROOT_GROUP, long=True, type='transform') or []
    if not roots:
        return _message(u"Không có card thử.")
    answer = cmds.confirmDialog(title=u"Xoá card thử", button=[u"Xoá", u"Không"],
                                message=u"Xoá {} và mọi thứ bên trong?".format(ROOT_GROUP),
                                defaultButton=u"Không", cancelButton=u"Không",
                                dismissString=u"Không")
    if answer == u"Xoá":
        cmds.delete(roots)
        _message(u"Đã xoá card thử (Ctrl+Z để lấy lại).")


def show():
    """Mở cửa sổ thử."""
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    if cmds.windowPref(WINDOW, exists=True):
        cmds.windowPref(WINDOW, remove=True)
    cmds.window(WINDOW, title=u"Thử Card Layers bằng card GS CurveTools", widthHeight=(430, 590))
    cmds.scrollLayout(childResizable=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=6, columnAttach=('both', 8))
    cmds.separator(style='none', height=2)
    cmds.text(label=u"1. Card GS mẫu của từng lớp (chọn card GS rồi bấm Set)", align='left',
              font='boldLabelFont')
    for layer, (name, count, _) in enumerate(LAYERS):
        cmds.rowLayout(numberOfColumns=4, adjustableColumn=4, columnWidth4=(90, 40, 24, 100),
                       columnAttach4=('left', 'both', 'both', 'both'))
        cmds.text(label=u"{} ({})".format(name, count), align='left')
        cmds.button(label=u"Set", command=_bind(_ui_set, layer))
        cmds.button(label=u"x", command=_bind(_ui_clear, layer))
        cmds.textField('mt_gst_tpl%d' % layer, editable=False)
        cmds.setParent('..')
    cmds.button(label=u"Tự điền theo tên (Base, Stru, Breakup, Flyaway)", command=_bind(_ui_auto))
    cmds.separator(height=8)
    cmds.text(label=u"2. Chọn Curve rồi tạo", align='left', font='boldLabelFont')
    cmds.checkBox('mt_gst_live', value=True, label=u"Bám Curve (kéo Guide thì card chạy theo)")
    cmds.checkBox('mt_gst_twist', value=True,
                  label=u"Dùng cả Twist để ngọn card áp theo đầu (tắt: chỉ Orientation)")
    cmds.rowLayout(numberOfColumns=2, columnWidth2=(310, 50))
    cmds.checkBox('mt_gst_use_layer', value=bool(gs_collection()),
                  label=u"Mỗi lớp một GS layer, Base bắt đầu từ layer số")
    cmds.intField('mt_gst_layer', value=free_layer_start(), minValue=0, maxValue=80 - len(LAYERS))
    cmds.setParent('..')
    cmds.button(label=u"TẠO CARD GS", height=34, command=_bind(_ui_create))
    cmds.separator(height=8)
    cmds.text(label=u"3. Chọn theo lớp rồi chỉnh trên cửa sổ GS CurveTools", align='left',
              font='boldLabelFont')
    cmds.rowLayout(numberOfColumns=len(LAYERS), columnWidth4=(92, 92, 92, 92))
    for layer, (name, _, _) in enumerate(LAYERS):
        cmds.button(label=name, width=90, command=_bind(_ui_select, layer))
    cmds.setParent('..')
    cmds.button(label=u"Căn lại hướng mặt và tầng", command=_bind(_ui_arrange),
                annotation=u"Dùng sau khi đổi Width, Profile, L-Div hoặc kéo Guide nhiều.\n"
                           u"Gốc thẻ đứng yên, chỉ các CV sau gốc được dời thành tầng.\n"
                           u"Orientation và Twist được tính lại, thông số GS khác giữ nguyên.")
    cmds.button(label=u"Tách khỏi Curve (thành card GS thường)", command=_bind(_ui_detach),
                annotation=u"Card giữ dáng, không chạy theo Guide nữa.")
    cmds.button(label=u"Xoá toàn bộ card thử", command=_bind(_ui_delete))
    cmds.text('mt_gst_status', label=u"", align='left')
    if not any(_TEMPLATES):
        auto_fill()
    _refresh()
    cmds.showWindow(WINDOW)


def onMayaDroppedPythonFile(*_):
    """Maya gọi hàm này khi kéo file vào viewport."""
    cmds.evalDeferred(show)


if __name__ == '__main__':
    show()
