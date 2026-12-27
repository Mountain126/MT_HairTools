# -*- coding: utf-8 -*-
"""Card nhiều lớp dùng card của GS CurveTools v2 (mục Card Layers của cửa sổ MT_HairTools).

Mỗi lớp (Base, Structural, Breakup, Flyaway) lấy mẫu là card GS có sẵn trong scene. Với mỗi
Curve hoặc Guide đang chọn, card mẫu của từng lớp được nhân bản thành card GS mới:

    GS_CardLayers_GRP > gsCluster# > gsCard# > pathCurve#, geoCard#

- Mỗi card có pathCurve và node GSCT_CurveMeshGeneratorNode riêng, đúng cấu tạo của GS, nên mọi
  thông số (Width, Twist, Orientation, Taper, UV...) chỉnh trên cửa sổ GS CurveTools như thường.
- Bám Curve: curve gốc nối vào pathCurveShape.create (qua transformGeometry) nên kéo Guide, dời
  CV hay dời cả Curve thì card chạy theo.
- Hướng mặt: ghi vào Orientation, Twist của GS sao cho mặt card quay ra ngoài Proxy.
- Xếp tầng: dời các CV của pathCurve (trừ CV gốc) theo pháp tuyến của card Base, mỗi tầng một khe
  nhỏ. Gốc không bị dời nên các card luôn mọc từ cùng một chỗ.
- GS layer: mỗi card mẫu một layer riêng, mọi thẻ nhân từ mẫu đó nằm chung layer (plan_layers).
- Mẫu của từng lớp lưu trong scene (node network MT_GSCardSettings). Lớp chưa bấm Set thì tự tìm
  card mẫu theo tên group.

Chỉ dùng lệnh Maya và attr công khai trên node của GS, không sửa file nào của GS. Card tạo bằng
script thử Tools/GSCardLayersTest dùng chung cấu tạo này nên mọi nút đều nhận.
"""
from __future__ import division

import io
import json
import math
import random
import time
import zlib

import maya.api.OpenMaya as om2
import maya.cmds as cmds

from SourceCode.Logic import hair_card


GEN = 'GSCT_CurveMeshGeneratorNode'
ROOT_GROUP = 'GS_CardLayers_GRP'
CLUSTER_ATTR = 'isMTGSCluster'
LAYER_ATTR = 'mtGSLayer'
SLOT_ATTR = 'mtGSSlot'
# GS layer bắt đầu của nhóm layer mà cụm thuộc về (trên gsCluster#)
START_ATTR = 'mtGSLayerStart'
# Tên card mẫu đã nhân ra card, để chia GS layer theo mẫu
TEMPLATE_ATTR = 'mtGSTemplate'
# Độ dời tầng đã cộng vào từng CV của pathCurve (x y z nối tiếp), để lần căn sau trừ ra
OFFSET_ATTR = 'mtGSOffset'
# Độ dời còn trong tweak của các CV đã mất vì curve gốc giảm số CV (nối tiếp OFFSET_ATTR). Maya
# không cho xoá tweak ở chỉ số vượt quá số CV, tăng CV lại thì chúng hiện ra
REST_ATTR = 'mtGSOffsetRest'
# Node network giữ mẫu của từng lớp: attr message (multi), tên + chỉ số lớp
SETTINGS_NODE = 'MT_GSCardSettings'
TEMPLATE_LINK = 'mtGSTemplates'
# Node đổi curve gốc sang toạ độ thế giới cho các pathCurve
FOLLOW_NODE = 'transformGeometry'
IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]

# (nhãn, số thẻ mỗi cụm, đầu tên group mẫu dùng khi tự tìm mẫu)
LAYERS = (
    (u'Base', 1, 'base'),
    (u'Structural', 1, 'stru'),
    (u'Breakup', 2, 'breakup'),
    (u'Flyaway', 1, 'flyaway'),
)
# Số GS layer tối đa trong một collection
MAX_GS_LAYERS = 80
# Khe hở giữa hai thẻ liền nhau: tỉ lệ so với bề ngang thẻ rộng nhất của cụm
GAP_RATIO = 0.03
# Độ dốc lớn nhất của các tầng khi tách dần khỏi gốc (độ dời / quãng đường từ gốc)
ROOT_SLOPE = 0.5
# Twist tự đặt không vượt quá mức này (độ) và phải áp mặt hơn hẳn mới được dùng
TWIST_LIMIT = 90
TWIST_COST = 0.05
# Thẻ chép góc quay của Base mà lệch hơn Base quá mức này (độ) thì đã được uốn riêng: tự tính hướng
COPY_LIMIT = 10.0


# ---------------------------------------------------------------------------
# Tra cứu
# ---------------------------------------------------------------------------

def _long(node):
    found = cmds.ls(node, long=True) if node else None
    return found[0] if found else None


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
    """Node đang chọn, kể cả curve đang mở ở chế độ Control Vertex."""
    items = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    return items + [n for n in cmds.ls(hilite=True, long=True) or [] if n not in items]


def _prefixes(path):
    """Mọi cấp của đường dẫn DAG: |a|b|c ra |a, |a|b, |a|b|c."""
    parts = path.split('|')
    return ['|'.join(parts[:i]) for i in range(2, len(parts) + 1)]


def gs_loaded():
    """GS CurveTools v2 (plugin có node dựng card) đã được nạp."""
    return GEN in (cmds.allNodeTypes() or [])


def _is_layered(curve):
    """pathCurve (transform) thuộc card do tool tạo."""
    return bool(cmds.attributeQuery(OFFSET_ATTR, node=curve, exists=True)
                or cmds.attributeQuery(LAYER_ATTR, node=_parent(curve) or curve, exists=True))


def _source_of(shape):
    """Curve gốc đang điều khiển pathCurve, không có thì None."""
    nodes = cmds.listConnections(shape + '.create', source=True, destination=False,
                                 shapes=True) or []
    if nodes and cmds.nodeType(nodes[0]) == FOLLOW_NODE:
        nodes = cmds.listConnections(nodes[0] + '.inputGeometry', source=True, destination=False,
                                     shapes=True) or []
    found = cmds.ls(nodes, long=True, type='nurbsCurve') if nodes else []
    return found[0] if found else None


def _followers(shape):
    """pathCurve (shape) của card do tool tạo đang bám curve gốc shape."""
    plugs = [node + '.outputGeometry' for node in cmds.listConnections(
        shape + '.local', source=False, destination=True, type=FOLLOW_NODE) or []]
    out = []
    # Card của script thử nối thẳng worldSpace vào pathCurve
    for plug in plugs + [shape + '.worldSpace']:
        for node in cmds.listConnections(plug, source=False, destination=True, shapes=True,
                                         type='nurbsCurve') or []:
            node = _long(node)
            if node not in out and _is_layered(_parent(node)):
                out.append(node)
    return out


def _has_cards(shape):
    """Curve gốc đã có card nhiều lớp còn bám (card GS, hoặc card mtHairCard của bản cũ)."""
    return bool(_followers(shape) or hair_card.nodes_of_curve(shape))


def target_curves():
    """Curve đang chọn sẽ nhận card, kể cả Guide. Chỉ bỏ pathCurve của GS."""
    return [s for s in _curve_shapes(_selected_objects()) if not generator_of(s)]


def _clusters():
    return cmds.ls('*.' + CLUSTER_ATTR, objectsOnly=True, long=True) or []


def _newest_cluster():
    """Cụm tạo sau cùng, None nếu chưa có. Đọc theo thứ tự trong group chung: cmds.ls không trả về
    theo thứ tự tạo."""
    every = _clusters()
    if len(every) < 2 or not cmds.objExists('|' + ROOT_GROUP):
        return every[0] if every else None
    known = set(every)
    children = cmds.listRelatives('|' + ROOT_GROUP, children=True, fullPath=True) or []
    return ([c for c in children if c in known] or every)[-1]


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


def _picked():
    """Vùng chọn, kèm pathCurve đang bám các Curve gốc trong vùng chọn."""
    items = _selected_objects()
    return items + [f for shape in _curve_shapes(items) for f in _followers(shape)]


def target_clusters():
    """Cụm của vùng chọn (chọn cụm, card, group cha hay Curve gốc đều được), không chọn gì thì mọi
    cụm. Đang chọn thứ không liên quan thì trả về rỗng."""
    items, every = _picked(), _clusters()
    if not items:
        return every
    chosen = set(items)
    above = set(p for item in items for p in _prefixes(item))
    return [c for c in every if c in above or chosen.intersection(_prefixes(c))]


def target_cards():
    """Card của vùng chọn: chọn một card thì chỉ card đó, chọn cụm hay Curve gốc thì cả cụm, không
    chọn gì thì mọi card."""
    items = _picked()
    if not items:
        return [card for cluster in _clusters() for _, card in cluster_cards(cluster)]
    return [card for card in cards_in(items) if _is_layered(card.curve)]


# ---------------------------------------------------------------------------
# Mẫu của từng lớp
# ---------------------------------------------------------------------------

def _template_plug(layer, create=False):
    """Plug giữ mẫu của lớp, None nếu lớp chưa được gán (đang tự tìm theo tên)."""
    plug = SETTINGS_NODE + '.' + TEMPLATE_LINK + str(layer)
    if cmds.objExists(plug):
        return plug
    if not create:
        return None
    if not cmds.objExists(SETTINGS_NODE):
        cmds.createNode('network', name=SETTINGS_NODE, skipSelect=True)
    cmds.addAttr(SETTINGS_NODE, longName=TEMPLATE_LINK + str(layer), attributeType='message',
                 multi=True)
    return plug


def templates():
    """Card mẫu của từng lớp: [[Card]]. Lớp đã bấm Set (hoặc x) thì theo lựa chọn lưu trong scene,
    lớp khác thì tự tìm theo tên."""
    out, named = [], None
    for layer in range(len(LAYERS)):
        plug = _template_plug(layer)
        if plug:
            out.append(cards_in(cmds.listConnections(plug, source=True, destination=False)))
            continue
        if named is None:
            named = _templates_by_name()
        out.append(named[layer])
    return out


def set_templates(layer, cards):
    """Gán card mẫu cho lớp, lưu trong scene. Danh sách rỗng: lớp này không có thẻ."""
    cmds.undoInfo(openChunk=True, chunkName='MT_GSCardTemplates')
    try:
        plug = _template_plug(layer)
        if plug:
            cmds.deleteAttr(plug)
        plug = _template_plug(layer, create=True)
        for index, card in enumerate(cards):
            cmds.connectAttr(card.curve + '.message', '{}[{}]'.format(plug, index))
    finally:
        cmds.undoInfo(closeChunk=True)


def reset_templates():
    """Bỏ mọi mẫu đã gán, các lớp lại tự tìm mẫu theo tên."""
    if cmds.objExists(SETTINGS_NODE):
        cmds.delete(SETTINGS_NODE)


def selected_templates():
    """Card GS đang chọn dùng làm mẫu được (không lấy card do tool tạo)."""
    return [card for card in cards_in(_selected_objects()) if not _is_layered(card.curve)]


def _card_label(card):
    group = _parent(card.curve)
    return (group or card.curve).split('|')[-1]


def _templates_by_name():
    """Mẫu của từng lớp theo tên group: BaseLong, Structural_0, BreakupShort... Chỉ lấy card có
    trong danh sách Template của GS; scene chưa có danh sách đó thì xét mọi card GS."""
    if not gs_loaded():
        return [[] for _ in LAYERS]
    curves = []
    for node in cmds.ls(type='network') or []:
        if cmds.attributeQuery('gsCurveToolsTemplateRepository', node=node, exists=True):
            curves += cmds.listConnections(node + '.templates', source=True,
                                           destination=False) or []
    if not curves:
        curves = [s for g in cmds.ls(type=GEN) or []
                  for s in cmds.listConnections(g + '.inputCurve') or []]
    # Bỏ card của tool trước khi đọc từng card: scene nhiều cụm thì nhanh hơn hẳn
    made = set(_card_groups())
    curves = [c for c in cmds.ls(curves, long=True) or [] if c.rpartition('|')[0] not in made] \
        if curves else []
    cards = [card for card in cards_in(curves) if not _is_layered(card.curve)]
    return [[card for card in cards if _card_label(card).lower().startswith(prefix)]
            for _, _, prefix in LAYERS]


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


def _gs_option(name, default):
    """Một số trong Options của GS CurveTools, không đọc được thì trả về default."""
    path = cmds.internalVar(userPrefDir=True) + 'gs_curvetools/user_settings_v2.json'
    try:
        with io.open(path, encoding='utf-8') as handle:
            return int(json.load(handle)[name])
    except (IOError, OSError, ValueError, KeyError, TypeError):
        return default


def gs_layer_count():
    """Số GS layer đang bật trong Options của GS CurveTools. Không đọc được thì lấy mức tối đa."""
    return min(MAX_GS_LAYERS, max(2, _gs_option('numberOfActiveLayers', MAX_GS_LAYERS)))


def gs_layer_names(indices):
    """Tên các GS layer như ghi trên nút của cửa sổ GS: layer 10 tới 19 là A tới J, trừ khi bật
    tuỳ chọn chỉ dùng số."""
    letters = '' if _gs_option('layerNumbersOnly', 0) else 'ABCDEFGHIJ'
    return [letters[i - 10] if 0 <= i - 10 < len(letters) else str(i) for i in indices]


def _card_groups():
    """Mọi group gsCard# của tool trong scene (tên dài)."""
    return cmds.ls('*.' + LAYER_ATTR, objectsOnly=True, long=True) or []


def _card_key(group):
    """(lớp, tên mẫu) của group gsCard#. Card của script thử không lưu tên mẫu thì tên rỗng."""
    name = ''
    if cmds.attributeQuery(TEMPLATE_ATTR, node=group, exists=True):
        name = cmds.getAttr(group + '.' + TEMPLATE_ATTR) or ''
    return cmds.getAttr(group + '.' + LAYER_ATTR), name


def _stored_start(cluster):
    """GS layer bắt đầu đã lưu của cụm, None với cụm chưa chia layer theo mẫu."""
    if cluster and cmds.attributeQuery(START_ATTR, node=cluster, exists=True):
        return cmds.getAttr(cluster + '.' + START_ATTR)
    return None


def _store_start(cluster, start):
    if not cmds.attributeQuery(START_ATTR, node=cluster, exists=True):
        cmds.addAttr(cluster, longName=START_ATTR, attributeType='long')
    cmds.setAttr(cluster + '.' + START_ATTR, start)


def _layer_usage(collection, moving=()):
    """{GS layer: tập chủ} của các layer đang có đồ. Chủ là (layer bắt đầu, lớp, tên mẫu) với card
    của tool, None với thứ khác (card người dùng, card mẫu). Bỏ qua card trong các group moving."""
    starts, owners = {}, {}
    for group in _card_groups():
        cluster = group.rpartition('|')[0]
        if cluster not in starts:
            starts[cluster] = _stored_start(cluster)
        owners[group] = (starts[cluster],) + _card_key(group)
    usage = {}
    for attr in ('gsCurveLayers', 'gsGeoLayers'):
        for index in cmds.getAttr(collection + '.' + attr, multiIndices=True) or []:
            node = _layer_node(collection, attr, index)
            members = cmds.editDisplayLayerMembers(node, query=True, fullNames=True) if node else []
            for member in members or []:
                group = member.rpartition('|')[0]
                if group not in moving:
                    usage.setdefault(index, set()).add(owners.get(group))
    return usage


def _layer_keys(extra=()):
    """Mọi (lớp, tên mẫu) cần GS layer, theo thứ tự lớp rồi thứ tự mẫu đã Set. extra: khoá của
    card có sẵn, mẫu của nó có thể đã bị bỏ khỏi danh sách."""
    keys = []
    for key in [(layer, _card_label(card)) for layer, cards in enumerate(templates())
                for card in cards] + sorted(extra):
        if key not in keys:
            keys.append(key)
    return sorted(keys, key=lambda key: key[0])


def plan_layers(start, extra=(), moving=()):
    """Chia mỗi mẫu một GS layer kể từ start: ({(lớp, tên mẫu): GS layer}, [khoá phải dùng chung]).

    Mẫu đã có layer riêng trong nhóm bắt đầu từ start thì dùng tiếp layer đó, nên thêm mẫu mới các
    mẫu cũ không bị đổi layer. Mẫu còn lại lấy lần lượt các layer trống, không trộn vào layer đang
    có thứ khác. Mẫu chưa có thẻ nào cũng được giữ chỗ. Layer cuối của GS dành cho card mẫu."""
    collection = gs_collection()
    if not collection:
        return {}, []
    usage = _layer_usage(collection, moving)
    plan, crowded = {}, []
    for index in sorted(usage):
        owner = list(usage[index])[0]
        if len(usage[index]) == 1 and owner and owner[0] == start:
            plan.setdefault(owner[1:], index)
    last = gs_layer_count() - 1
    free = [i for i in list(range(start, last)) + list(range(min(start, last))) if i not in usage]
    for key in _layer_keys(extra):
        if key in plan:
            continue
        if free:
            plan[key] = free.pop(0)
        else:
            crowded.append(key)
            plan[key] = min([i for k, i in plan.items() if k[0] == key[0]] or [min(start, last)])
    return plan, crowded


def layer_start():
    """GS layer bắt đầu cho card tạo sau: cùng nhóm với cụm mới nhất nếu cụm đó đã chia theo mẫu,
    không thì chỗ đầu tiên có đủ layer trống liền nhau cho mọi mẫu."""
    start = _stored_start(_newest_cluster())
    if start is not None:
        return start
    collection = gs_collection()
    if not collection:
        return 0
    usage = _layer_usage(collection)
    last, size = gs_layer_count() - 1, max(1, len(_layer_keys()))
    for start in range(0, last - size + 1):
        if not any(index in usage for index in range(start, start + size)):
            return start
    return next((index for index in range(last) if index not in usage), 0)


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


def _assign_layers(cards, plan):
    """Đưa cards ([(khoá, Card)]) vào GS layer theo plan. Trả về ({khoá: GS layer}, [layer đang ẩn])."""
    groups = {}
    for key, card in cards:
        groups.setdefault(key, []).append(card)
    hidden = set()
    for key, items in groups.items():
        nodes = ensure_gs_layer(plan[key])
        for node, members in zip(nodes, ([c.curve for c in items], [c.geo for c in items])):
            cmds.editDisplayLayerMembers(node, members, noRecurse=True)
            if not cmds.getAttr(node + '.visibility'):
                hidden.add(plan[key])
    return dict((key, plan[key]) for key in groups), sorted(hidden)


def _lowest_layer(cards):
    """GS layer nhỏ nhất đang chứa cards, None nếu chưa card nào nằm trong GS layer."""
    collection = gs_collection()
    index_of = {}
    for index in cmds.getAttr(collection + '.gsCurveLayers', multiIndices=True) or []:
        index_of[_layer_node(collection, 'gsCurveLayers', index)] = index
    found = []
    for card in cards:
        nodes = cmds.listConnections(card.curve + '.drawOverride', source=True, destination=False,
                                     type='displayLayer') or []
        found += [index_of[node] for node in nodes if node in index_of]
    # Layer cuối là chỗ của card mẫu, không tính
    found = [index for index in found if index < gs_layer_count() - 1]
    return min(found) if found else None


def split_layers(start=None):
    """Chia lại GS layer theo mẫu cho card đã có trong cụm đang chọn (không chọn gì: mọi cụm).
    start: GS layer bắt đầu, None thì vào chung nhóm với cụm mới nhất, chưa có nhóm nào thì giữ
    layer thấp nhất các card đang nằm. Một bước undo. Trả về dict kết quả, None nếu không có card."""
    if not gs_collection():
        raise RuntimeError(u"Scene chưa có GS layer: mở cửa sổ GS CurveTools rồi thử lại.")
    clusters = target_clusters()
    cards = [(_card_key(_parent(card.curve)), card)
             for cluster in clusters for _, card in cluster_cards(cluster)]
    if not cards:
        return None
    if start is None:
        start = _stored_start(_newest_cluster())
    if start is None:
        start = _lowest_layer([card for _, card in cards])
    if start is None:
        start = layer_start()
    plan, crowded = plan_layers(start, extra=set(key for key, _ in cards),
                                moving=set(_parent(card.curve) for _, card in cards))
    cmds.undoInfo(openChunk=True, chunkName='MT_GSCardLayersSplit')
    try:
        layers, hidden = _assign_layers(cards, plan)
        for cluster in clusters:
            _store_start(cluster, start)
    finally:
        cmds.undoInfo(closeChunk=True)
    return {'cards': len(cards), 'layers': layers, 'hidden_layers': hidden, 'crowded': crowded}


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


def _proxy():
    """Proxy của Proxy Mesh đang đặt trong tool, None nếu chưa đặt."""
    shape = hair_card._proxy_shape()
    return Proxy(shape) if shape else None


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


def _read_values(node, attr):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        return []
    return list(cmds.getAttr(node + '.' + attr) or [])


def _save_values(node, attr, values):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType='doubleArray')
    cmds.setAttr(node + '.' + attr, values, type='doubleArray')


def _stored_offset(card, count):
    """Độ dời tầng đang có trên pathCurve cho count CV, để lần căn sau không dời chồng lên lần
    trước. Số CV đã đổi thì tuỳ cách đổi: curve gốc đổi số CV (ô CVs) thì độ dời là tweak, vẫn nằm
    ở đúng chỉ số CV cũ, CV thêm vào chưa có; nút Rebuild của GS dựng lại cả curve đã dời nên nội
    suy theo thứ tự CV."""
    values = _read_values(card.curve, OFFSET_ATTR)
    size = len(values) // 3
    if size < 2 or count < 2:
        return [0.0] * (3 * count)
    if size == count:
        return values
    if _source_of(card.shape):
        values += _read_values(card.curve, REST_ATTR) + [0.0] * (3 * count)
        return values[:3 * count]
    return _spread(values, count)


def _spread(values, count):
    """Độ dời từng CV (x y z nối tiếp) nội suy theo thứ tự CV sang count CV."""
    size = len(values) // 3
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
    rest = []
    if _source_of(card.shape):
        rest = (_read_values(card.curve, OFFSET_ATTR)
                + _read_values(card.curve, REST_ATTR))[3 * count:]
    if rest or cmds.attributeQuery(REST_ATTR, node=card.curve, exists=True):
        _save_values(card.curve, REST_ATTR, rest)
    _save_values(card.curve, OFFSET_ATTR, values)


def spread_offsets(shape):
    """Curve gốc shape vừa tăng số CV mà giữ nguyên dáng: chia lại khe tầng của các card đang bám cho
    số CV mới. Khác với căn lại, Orientation và Twist chỉnh tay được giữ."""
    for follower in _followers(shape):
        card = Card(follower)
        count = cmds.getAttr(follower + '.spans') + cmds.getAttr(follower + '.degree')
        old = _read_values(card.curve, OFFSET_ATTR)
        if len(old) >= 6 and len(old) != 3 * count:
            _write_offset(card, _spread(old, count))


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
    cmds.addAttr(group, longName=TEMPLATE_ATTR, dataType='string')
    cmds.setAttr(group + '.' + TEMPLATE_ATTR, _card_label(template), type='string')
    cmds.parent(copies, group, relative=True)
    card = cards_in([group])
    if len(card) != 1 or card[0].gen == template.gen:
        raise RuntimeError(u"Không nhân bản được card mẫu {}.".format(_card_label(template)))
    # Dữ liệu sóng, xoắn của card mẫu không đúng với dáng mới. curve_groom dùng file này nên chỉ
    # import khi chạy
    from SourceCode.Logic import curve_groom
    curve_groom.forget(card[0].curve)
    return card[0]


def _world_plug(source):
    """Đầu ra toạ độ thế giới của curve gốc. Nối thẳng worldSpace vào create thì Maya bỏ qua
    transform của curve: Curve từng được dời bằng Move thì card nằm lệch đúng quãng đó."""
    node = cmds.createNode(FOLLOW_NODE, name='gsFollow#', skipSelect=True)
    cmds.setAttr(node + '.isHistoricallyInteresting', 0)
    cmds.connectAttr(source + '.local', node + '.inputGeometry')
    cmds.connectAttr(source + '.worldMatrix[0]', node + '.transform')
    return node + '.outputGeometry'


def _relink(cards):
    """Card của script thử còn nối thẳng curve gốc: nối lại qua _world_plug."""
    plugs = {}
    for card in cards:
        direct = cmds.listConnections(card.shape + '.create', source=True, destination=False,
                                      shapes=True, type='nurbsCurve') or []
        for source in direct:
            if source not in plugs:
                plugs[source] = _world_plug(source)
            cmds.connectAttr(plugs[source], card.shape + '.create', force=True)


def _follow(card, plug):
    """Nối curve gốc (plug từ _world_plug) vào pathCurve. pathCurve nhận toạ độ thế giới nên không
    nhận thêm transform của group."""
    cmds.xform(card.curve, objectSpace=True, matrix=IDENTITY)
    cmds.setAttr(card.curve + '.inheritsTransform', 0)
    cmds.connectAttr(plug, card.shape + '.create', force=True)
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
    node = source.split('.')[0]
    if cmds.nodeType(node) == FOLLOW_NODE and not cmds.listConnections(node + '.outputGeometry'):
        cmds.delete(node)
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
    live: card bám curve gốc. layer_start: mỗi mẫu một GS layer kể từ layer này; None thì card nằm
    cùng GS layer với mẫu. Trả về dict kết quả."""
    shapes = target_curves() if shapes is None else shapes
    todo = [s for s in shapes if not _has_cards(s)]
    if not gs_loaded():
        raise RuntimeError(u"Chưa nạp GS CurveTools v2: mở GS CurveTools rồi thử lại.")
    table = [[(card, _world_length(card.shape)) for card in cards] for cards in templates()]
    if not any(table):
        raise RuntimeError(u"Chưa có card GS mẫu cho lớp nào: chọn card GS rồi bấm Set.")
    if not shapes:
        raise RuntimeError(u"Hãy chọn Curve hoặc Guide (hoặc group chứa chúng) cần tạo card, "
                           u"pathCurve của GS bị bỏ qua. Guide Mode bật thì chọn được Guide, tắt "
                           u"thì chọn được Curve thường.")
    if not todo:
        raise RuntimeError(u"Các Curve đang chọn đều đã có card.")
    proxy = _proxy()
    started = time.time()
    clusters, made = [], []
    layers, hidden, crowded = {}, [], []
    cmds.undoInfo(openChunk=True, chunkName='MT_GSCardLayers')
    try:
        parent = _root_group()
        plan = {}
        if layer_start is not None:
            plan, crowded = plan_layers(layer_start)
        for shape in todo:
            cluster = _long(cmds.createNode('transform', name='gsCluster#', parent=parent,
                                            skipSelect=True))
            cmds.addAttr(cluster, longName=CLUSTER_ATTR, attributeType='bool', defaultValue=True)
            clusters.append(cluster)
            if plan:
                _store_start(cluster, layer_start)
            length = _world_length(shape)
            plug = _world_plug(shape)
            cards = []
            for layer, (_, count, _) in enumerate(LAYERS):
                if not table[layer]:
                    continue
                picked = pick_templates(table[layer], length, _curve_seed(shape, layer), count)
                for slot, template in enumerate(picked):
                    card = _clone(template, cluster, layer, slot)
                    _follow(card, plug)
                    cards.append(card)
                    made.append(((layer, _card_label(template)), card))
            arrange_cluster(cards, proxy, use_twist)
            if not live:
                for card in cards:
                    detach(card)
        if plan:
            layers, hidden = _assign_layers(made, plan)
        cmds.select(clusters, replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    return {'clusters': clusters, 'cards': len(made), 'skipped': len(shapes) - len(todo),
            'proxy': bool(proxy), 'layers': layers, 'hidden_layers': hidden, 'crowded': crowded,
            'seconds': time.time() - started}


def rearrange(use_twist=True):
    """Căn lại hướng mặt và tầng cho cụm đang chọn (không chọn gì: mọi cụm). Orientation và Twist
    chỉnh tay bị tính lại, các thông số GS khác giữ nguyên. Một bước undo. Trả về số cụm."""
    proxy = _proxy()
    clusters = target_clusters()
    cmds.undoInfo(openChunk=True, chunkName='MT_GSCardLayersArrange')
    try:
        for cluster in clusters:
            cards = [card for _, card in cluster_cards(cluster)]
            _relink(cards)
            arrange_cluster(cards, proxy, use_twist)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(clusters)


def detach_cards():
    """Tách card đang chọn (không chọn gì: mọi card) khỏi curve gốc. Một bước undo."""
    cards = target_cards()
    cmds.undoInfo(openChunk=True, chunkName='MT_GSCardLayersDetach')
    try:
        return sum(1 for card in cards if detach(card))
    finally:
        cmds.undoInfo(closeChunk=True)


def select_layer(layer):
    """Chọn pathCurve của một lớp trong cụm đang chọn (không chọn gì: mọi cụm)."""
    curves = [card.curve for cluster in target_clusters()
              for key, card in cluster_cards(cluster) if key[0] == layer]
    if curves:
        cmds.select(curves, replace=True)
    return len(curves)
