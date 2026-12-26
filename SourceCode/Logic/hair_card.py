# -*- coding: utf-8 -*-
"""Hair card bám theo curve, bản cũ của mục Card Layers (node mtHairCard).

Từ 2026-12-26 mục Card Layers dùng card GS CurveTools (gs_card_layers.py). File này còn để mở,
nhân bản và bake card đã tạo trong scene cũ, và cho gs_card_layers dùng chung phần chia group bake.

Mỗi Curve (Curve Generate hoặc Curve vẽ tay, không tính Guide) có một card. Card là mesh do
node mtHairCard (plugin SourceCode/Plugins/MT_HairCard.py) dựng từ curve, nên kéo CV hay
chỉnh Guide làm Curve Generate đổi dáng thì card chạy theo ngay.

- Mỗi card một group riêng (hairCard#, attr isMTCardGroup) chứa đúng Curve và mesh card
  (hairCardGeo#), group đặt ở đúng chỗ Curve đang nằm (ví dụ trong group Generate). Xoá
  group là xoá cả Curve lẫn card; nút Duplicate nhân cả Curve lẫn card.
- Mesh card: transform đơn vị, không kế thừa transform (node dựng ra toạ độ thế giới),
  khoá transform.
- Thông số card (độ rộng, xoay, xoắn, số hàng cột, UV...) là attr trên từng node.
  param_drag, param_change chỉ đổi card của Curve (hoặc card) đang chọn, không chọn gì thì đổi mọi card và
  lưu làm giá trị cho card tạo sau.
- Mesh thẻ mẫu: node network MT_HairCardSettings giữ mesh mẫu mặc định (attr message). Card
  dùng mẫu thì node uốn mesh mẫu theo curve, giữ topology, UV và vật liệu của mẫu.
- Bake: biến card thành mesh thường, không còn phụ thuộc plugin.
- Card nhiều lớp (Create Layered Cards, mục Hair Cards trên cửa sổ chính): mỗi Curve là tâm
  một cụm gồm 1 thẻ Base, 1 Structural, 2 Breakup, 1 Flyaway (chỉ các lớp đã gán mesh mẫu), cùng bám Curve
  đó, nằm chung group hairCard# với Curve. Mỗi thẻ đúng như mesh mẫu của lớp (bề ngang thật,
  không xoay, xoắn, cắt ngắn ngẫu nhiên); lớp có nhiều mẫu thì chọn mẫu có độ dài gần Curve
  nhất, ngẫu nhiên theo seed lưu trên mesh card (tính từ toạ độ gốc Curve). Mỗi thẻ một tầng
  từ da ra ngoài, song song suốt chiều dài (offsetRamp 0), hai tầng liền nhau cách một khe
  nhỏ (AUTO_GAP_RATIO bề ngang thẻ rộng nhất) cộng độ võng giữa hai hàng (cluster_offsets).
  Gốc Curve dựng theo pháp tuyến da nên đẩy ra ngoài làm gốc thẻ trên lùi lại một chút so
  với thẻ Base.
"""
from __future__ import division

import math
import os
import random
import zlib

import maya.api.OpenMaya as om2
import maya.cmds as cmds

from SourceCode.Logic import guide_display


PLUGIN = 'MT_HairCard'
NODE = 'mtHairCard'
NODE_NAME = 'hairCardNode#'
GROUP_NAME = 'hairCard#'
GEO_BASE = 'hairCardGeo'
# Attr đánh dấu group của card (chứa Curve và mesh card) và transform mesh card
GROUP_ATTR = 'isMTCardGroup'
CARD_ATTR = 'isMTHairCard'
# Node network giữ thiết lập của scene: mesh mẫu mặc định (attr message)
SETTINGS_NODE = 'MT_HairCardSettings'
TEMPLATE_LINK = 'mtCardTemplate'
# Group chung của bản đầu (mọi card nằm chung), chỉ còn dùng để chuyển sang group riêng
LEGACY_GROUP = 'MT_HairCards_GRP'
TRANSFORM_ATTRS = [a + b for a in ('translate', 'rotate', 'scale') for b in 'XYZ']
IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]

# Thông số card: (attr trên node, kiểu, mặc định). Trùng PARAMS của plugin.
PARAMS = (
    ('width', 'float', 1.0),
    ('widthRoot', 'float', 0.6),
    ('widthMid', 'float', 1.0),
    ('widthTip', 'float', 0.4),
    ('roll', 'float', 0.0),
    ('twist', 'float', 0.0),
    ('bend', 'float', 0.0),
    ('lift', 'float', 0.0),
    ('columns', 'int', 2),
    ('rows', 'int', 12),
    ('uMin', 'float', 0.0),
    ('uMax', 'float', 1.0),
    ('vMin', 'float', 0.0),
    ('vMax', 'float', 1.0),
)
PARAM_KIND = dict((name, kind) for name, kind, _ in PARAMS)
PARAM_DEFAULTS = dict((name, default) for name, _, default in PARAMS)
# Giá trị cho card tạo sau lưu bằng optionVar (tên = VAR_PREFIX + attr)
VAR_PREFIX = 'MT_HairCard_'
# Thiết lập khác: khoá card (Reference) trong viewport
LOCK_VAR = VAR_PREFIX + 'lockCards'
# Độ rộng card tự đặt lần đầu (chưa lưu giá trị nào): tỉ lệ so với độ dài trung bình Curve
AUTO_WIDTH_RATIO = 0.12

CREATE_CHUNK = 'MT_CreateCards'
LAYER_CREATE_CHUNK = 'MT_CreateLayeredCards'
LAYER_CHUNK = 'MT_CardLayers'
PARAM_CHUNK = 'MT_CardParams'

# ---- Card nhiều lớp ----
# (khoá, nhãn, hậu tố tên mesh, số thẻ mỗi cụm), thứ tự từ sát da ra ngoài
LAYERS = (
    ('base', u'Base', 'Base', 1),
    ('structural', u'Structural', 'Structural', 1),
    ('breakup', u'Breakup', 'Breakup', 2),
    ('flyaway', u'Flyaway', 'Flyaway', 1),
)
# Attr trên transform mesh card nhiều lớp: lớp (0..3), số thứ tự trong lớp, seed ngẫu nhiên
LAYER_ATTR = 'mtCardLayer'
SLOT_ATTR = 'mtCardSlot'
SEED_ATTR = 'mtCardSeed'
# Attr message (multi) trên node thiết lập giữ mesh mẫu của từng lớp: tên + chỉ số lớp
LAYER_LINK = 'mtLayerTemplates'
# Attr của plugin 1.1 dành cho card nhiều lớp (Python tính, không có ô riêng trong Card Shape)
LAYER_NODE_ATTRS = ('widthScale', 'rollJitter', 'keep', 'layerOffset', 'sideOffset', 'offsetRamp')
# Khe hở giữa hai thẻ liền nhau trong cụm: tỉ lệ so với bề ngang thẻ rộng nhất của cụm
AUTO_GAP_RATIO = 0.02
# Thông số Card Shape của card nhiều lớp: luôn giữ mặc định để thẻ đúng như mesh mẫu
LAYER_SHAPE_RESET = ('roll', 'twist', 'lift')

_PLUGIN_STATE = globals().get('_PLUGIN_STATE', {'mtime': None})
# Ô đang kéo: undo chunk đang mở, các node đang đổi
_DRAG = {'chunk': False, 'nodes': None}


# ---------------------------------------------------------------------------
# Plugin
# ---------------------------------------------------------------------------

def _plugin_path():
    logic_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(logic_dir), 'Plugins', PLUGIN + '.py').replace('\\', '/')


def _plugin_loaded():
    try:
        return bool(cmds.pluginInfo(PLUGIN, query=True, loaded=True))
    except RuntimeError:
        return False


def load_plugin():
    """Nạp plugin mtHairCard và bật autoload. File plugin đã sửa thì nạp lại nếu scene chưa
    có card (scene còn card thì báo phải mở scene mới)."""
    path = _plugin_path()
    if not os.path.isfile(path):
        raise RuntimeError(u"Không tìm thấy plugin: {}".format(path))
    mtime = os.path.getmtime(path)
    if _plugin_loaded():
        loaded = cmds.pluginInfo(PLUGIN, query=True, path=True) or ''
        same = os.path.normcase(os.path.abspath(loaded)) == os.path.normcase(os.path.abspath(path))
        if same and _PLUGIN_STATE.get('mtime') in (None, mtime):
            _PLUGIN_STATE['mtime'] = mtime
            return
        if cmds.ls(type=NODE):
            cmds.warning(u"Plugin {} đã đổi nhưng scene còn card nên vẫn chạy bản cũ. "
                         u"Mở scene mới để nạp bản mới.".format(PLUGIN))
            _PLUGIN_STATE['mtime'] = mtime
            return
        try:
            cmds.unloadPlugin(PLUGIN, force=True)
        except RuntimeError:
            cmds.warning(u"Chưa gỡ được plugin {} cũ, hãy khởi động lại Maya.".format(PLUGIN))
            return
    cmds.loadPlugin(path, quiet=True)
    _PLUGIN_STATE['mtime'] = mtime
    try:
        cmds.pluginInfo(path, edit=True, autoload=True)
    except RuntimeError:
        pass


# ---------------------------------------------------------------------------
# Thiết lập
# ---------------------------------------------------------------------------

def get_default(name):
    """Giá trị của thông số cho card tạo sau (đã lưu, chưa có thì mặc định). None với width
    chưa lưu (sẽ tự tính theo độ dài Curve)."""
    var = VAR_PREFIX + name
    if cmds.optionVar(exists=var):
        return cmds.optionVar(query=var)
    if name == 'width':
        return None
    for key, _, default in PARAMS:
        if key == name:
            return default
    raise KeyError(name)


def set_default(name, value):
    if PARAM_KIND[name] == 'int':
        cmds.optionVar(intValue=(VAR_PREFIX + name, int(round(value))))
    else:
        cmds.optionVar(floatValue=(VAR_PREFIX + name, float(value)))


def defaults():
    """{attr: giá trị} cho card tạo sau (width None nếu chưa lưu)."""
    return dict((name, get_default(name)) for name, _, _ in PARAMS)


def locked():
    return bool(cmds.optionVar(query=LOCK_VAR)) if cmds.optionVar(exists=LOCK_VAR) else True


# ---------------------------------------------------------------------------
# Tra cứu
# ---------------------------------------------------------------------------

def _long(node):
    found = cmds.ls(node, long=True) if node else None
    return found[0] if found else None


def _proxy_shape():
    """Shape của Proxy Mesh (attr isHairCardProxy), None nếu chưa đặt."""
    items = cmds.ls('*.isHairCardProxy', objectsOnly=True) or []
    if not items:
        return None
    shapes = cmds.listRelatives(items[0], allDescendents=True, type='mesh', fullPath=True,
                                noIntermediate=True) or []
    return shapes[0] if shapes else None


def _parent(node):
    parents = cmds.listRelatives(node, parent=True, fullPath=True) if node else None
    return parents[0] if parents else None


def is_card_group(node):
    return bool(node) and cmds.objExists(node) and cmds.attributeQuery(
        GROUP_ATTR, node=node, exists=True)


def _settings_node(create=False):
    if cmds.objExists(SETTINGS_NODE):
        return SETTINGS_NODE
    if not create:
        return None
    node = cmds.createNode('network', name=SETTINGS_NODE, skipSelect=True)
    cmds.addAttr(node, longName=TEMPLATE_LINK, attributeType='message')
    return node


def _layer_link(layer, create=False):
    """Plug multi message giữ mesh mẫu của lớp layer, None nếu chưa có."""
    node = _settings_node(create=create)
    if not node:
        return None
    attr = LAYER_LINK + str(layer)
    if not cmds.attributeQuery(attr, node=node, exists=True):
        if not create:
            return None
        cmds.addAttr(node, longName=attr, attributeType='message', multi=True,
                     indexMatters=False)
    return node + '.' + attr


def layer_templates(layer):
    """Mesh mẫu (transform) của lớp layer, theo thứ tự đã chọn. Rỗng là plane tự dựng."""
    plug = _layer_link(layer)
    if not plug:
        return []
    out = []
    for index in cmds.getAttr(plug, multiIndices=True) or []:
        items = cmds.listConnections('{}[{}]'.format(plug, index), source=True,
                                     destination=False) or []
        if items:
            name = _long(items[0])
            if name and name not in out:
                out.append(name)
    return out


def _set_layer_templates(layer, templates):
    plug = _layer_link(layer, create=bool(templates))
    if not plug:
        return
    for index in cmds.getAttr(plug, multiIndices=True) or []:
        element = '{}[{}]'.format(plug, index)
        for source in cmds.listConnections(element, source=True, destination=False,
                                           plugs=True) or []:
            cmds.disconnectAttr(source, element)
        cmds.removeMultiInstance(element, b=True)
    for index, template in enumerate(templates):
        cmds.connectAttr(template + '.message', '{}[{}]'.format(plug, index))


def _template_holders():
    """Node đang giữ mesh mẫu mặc định: node thiết lập, và group chung của bản đầu."""
    return [n for n in (SETTINGS_NODE, LEGACY_GROUP)
            if cmds.objExists(n) and cmds.attributeQuery(TEMPLATE_LINK, node=n, exists=True)]


def default_template():
    """Mesh mẫu mặc định (transform) cho card tạo sau, None là plane tự dựng."""
    for holder in _template_holders():
        items = cmds.listConnections(holder + '.' + TEMPLATE_LINK, source=True,
                                     destination=False) or []
        if items:
            return _long(items[0])
    return None


def _set_default_template(template):
    for holder in _template_holders():
        plug = holder + '.' + TEMPLATE_LINK
        for source in cmds.listConnections(plug, source=True, destination=False,
                                           plugs=True) or []:
            cmds.disconnectAttr(source, plug)
    if template:
        cmds.connectAttr(template + '.message', _settings_node(create=True) + '.' + TEMPLATE_LINK)


def _mesh_shape(transform):
    shapes = cmds.listRelatives(transform, shapes=True, type='mesh', fullPath=True,
                                noIntermediate=True) or []
    return shapes[0] if shapes else None


def nodes_of_curve(shape):
    """Mọi node mtHairCard đang nối với curve shape (card nhiều lớp có nhiều node), xếp theo
    thứ tự mesh card trong group (Base, Structural, Breakup, Flyaway như lúc tạo)."""
    nodes = cmds.listConnections(shape + '.worldSpace', source=False, destination=True,
                                 type=NODE) or []
    out = []
    for node in nodes:
        if node not in out:
            out.append(node)
    if len(out) > 1:
        order = {}
        for node in out:
            mesh = card_mesh(node)
            group = _parent(mesh) if mesh else None
            children = (cmds.listRelatives(group, children=True, fullPath=True) or []) if group else []
            order[node] = children.index(mesh) if mesh in children else len(children)
        out.sort(key=lambda n: order[n])
    return out


def node_of_curve(shape):
    """Node mtHairCard đầu tiên đang nối với curve shape, không có thì None."""
    nodes = nodes_of_curve(shape)
    return nodes[0] if nodes else None


def card_layer(mesh):
    """(lớp, số thứ tự trong lớp, seed) của mesh card nhiều lớp, None nếu là card một thẻ."""
    if not mesh or not cmds.attributeQuery(LAYER_ATTR, node=mesh, exists=True):
        return None
    return (cmds.getAttr(mesh + '.' + LAYER_ATTR), cmds.getAttr(mesh + '.' + SLOT_ATTR),
            cmds.getAttr(mesh + '.' + SEED_ATTR))


def card_mesh(node):
    """Transform mesh card của node, không có thì None."""
    if not node or not cmds.objExists(node):
        return None
    shapes = cmds.listConnections(node + '.outMesh', source=False, destination=True,
                                  shapes=True, type='mesh') or []
    if not shapes:
        return None
    parents = cmds.listRelatives(shapes[0], parent=True, fullPath=True) or []
    return parents[0] if parents else None


def card_curve(node):
    """Shape curve điều khiển node, không có thì None."""
    if not node or not cmds.objExists(node):
        return None
    shapes = cmds.listConnections(node + '.inCurve', source=True, destination=False,
                                  shapes=True) or []
    return _long(shapes[0]) if shapes else None


def node_of_card(transform):
    """Node mtHairCard dựng mesh card, không có thì None."""
    shape = _mesh_shape(transform)
    if not shape:
        return None
    nodes = cmds.listConnections(shape + '.inMesh', source=True, destination=False,
                                 type=NODE) or []
    return nodes[0] if nodes else None


def _selected_items():
    """Transform và shape đang chọn (kể cả CV, hilite), cùng mọi con cháu của group chọn."""
    items = set(cmds.ls(selection=True, long=True, objectsOnly=True) or [])
    items.update(cmds.ls(hilite=True, long=True) or [])
    if not items:
        return [], []
    items = list(items)
    curves = set(cmds.ls(items, type='nurbsCurve', long=True, noIntermediate=True) or [])
    curves.update(cmds.listRelatives(items, allDescendents=True, type='nurbsCurve',
                                     fullPath=True, noIntermediate=True) or [])
    meshes = set(cmds.ls(items, type='mesh', long=True, noIntermediate=True) or [])
    meshes.update(cmds.listRelatives(items, allDescendents=True, type='mesh',
                                     fullPath=True, noIntermediate=True) or [])
    return sorted(curves), sorted(meshes)


def _is_guide_shape(shape):
    return bool(guide_display.guide_transform(shape))


def selected_curve_shapes():
    """Curve thường đang chọn (bỏ Guide)."""
    curves, _ = _selected_items()
    return [s for s in curves if not _is_guide_shape(s)]


def selected_nodes():
    """Node mtHairCard của Curve hoặc card đang chọn."""
    if not _plugin_loaded():
        return []
    curves, meshes = _selected_items()
    nodes = []
    for shape in curves:
        for node in nodes_of_curve(shape):
            if node not in nodes:
                nodes.append(node)
    for shape in meshes:
        found = cmds.listConnections(shape + '.inMesh', source=True, destination=False,
                                     type=NODE) or []
        for node in found:
            if node not in nodes:
                nodes.append(node)
    # Node có thể vừa bị xoá cùng group trong lúc vòng lặp còn giữ tên
    return [node for node in nodes if cmds.objExists(node)]


def all_nodes():
    if not _plugin_loaded():
        return []
    return cmds.ls(type=NODE) or []


def has_layer_attrs():
    """Plugin đang nạp có attr của card nhiều lớp (bản 1.1 trở lên)."""
    if not _plugin_loaded():
        return False
    try:
        return bool(cmds.attributeQuery('layerOffset', type=NODE, exists=True))
    except RuntimeError:
        return False


# ---------------------------------------------------------------------------
# Tạo, xoá, bake
# ---------------------------------------------------------------------------

def _set_reference(mesh, state):
    for attr, value in (('overrideEnabled', int(state)), ('overrideDisplayType', 2 * int(state))):
        plug = mesh + '.' + attr
        if cmds.getAttr(plug, settable=True):
            cmds.setAttr(plug, value)


def _lock_transform(mesh, state):
    for attr in TRANSFORM_ATTRS:
        cmds.setAttr(mesh + '.' + attr, lock=state)


def _shading_group(transform):
    shape = _mesh_shape(transform) if transform else None
    if not shape:
        return None
    groups = cmds.listConnections(shape, type='shadingEngine') or []
    return groups[0] if groups else None


def _auto_width(shapes):
    """Độ rộng card mặc định khi chưa lưu: AUTO_WIDTH_RATIO x độ dài trung bình Curve."""
    # Đọc bằng API: cmds.arclen tự ghi một bước undo
    lengths = []
    for shape in shapes[:200]:
        try:
            selection = om2.MSelectionList()
            selection.add(shape)
            lengths.append(om2.MFnNurbsCurve(selection.getDagPath(0)).length())
        except RuntimeError:
            continue
    if not lengths:
        return 1.0
    return max(1e-3, sum(lengths) / len(lengths) * AUTO_WIDTH_RATIO)


def _connect_template(node, template):
    """Nối (hoặc gỡ, template None) mesh mẫu vào node. Plugin 1.1: nối cả pivot của mẫu
    (transform.rotatePivot) để gốc thẻ là đầu gần pivot."""
    plug = node + '.inTemplate'
    for source in cmds.listConnections(plug, source=True, destination=False, plugs=True) or []:
        cmds.disconnectAttr(source, plug)
    has_pivot = cmds.attributeQuery('templatePivot', node=node, exists=True)
    if has_pivot:
        pivot_plug = node + '.templatePivot'
        for source in cmds.listConnections(pivot_plug, source=True, destination=False,
                                           plugs=True) or []:
            cmds.disconnectAttr(source, pivot_plug)
    if template:
        shape = _mesh_shape(template)
        if shape:
            cmds.connectAttr(shape + '.outMesh', plug)
            if has_pivot:
                cmds.connectAttr(template + '.rotatePivot', node + '.templatePivot')


def _node_template(node):
    items = cmds.listConnections(node + '.inTemplate', source=True, destination=False) or []
    return _long(items[0]) if items else None


def _assign_material(mesh, template):
    group = _shading_group(template) if template else None
    shape = _mesh_shape(mesh)
    if shape:
        cmds.sets(shape, edit=True, forceElement=group or 'initialShadingGroup')


def _group_name_index(group):
    name = group.split('|')[-1]
    digits = name[len(name.rstrip('0123456789')):]
    return digits or None


def _curve_children(group):
    """Transform curve nằm ngay trong group."""
    return [c for c in cmds.listRelatives(group, children=True, fullPath=True,
                                          type='transform') or []
            if guide_display.curve_shape(c)]


def _make_group(curve):
    """Tạo group card ở đúng chỗ curve đang nằm và đưa curve vào. Curve đang nằm trong group
    card khác (bản sao vừa duplicate) thì group mới đặt cạnh group đó. Trả về (group, curve)."""
    outer = _parent(curve)
    if is_card_group(outer):
        outer = _parent(outer)
    kwargs = {'parent': outer} if outer else {}
    group = _long(cmds.createNode('transform', name=GROUP_NAME, skipSelect=True, **kwargs))
    cmds.addAttr(group, longName=GROUP_ATTR, attributeType='bool', defaultValue=True)
    root = cmds.xform(curve + '.cv[0]', query=True, worldSpace=True, translation=True)
    cmds.xform(group, worldSpace=True, pivots=root)
    curve = _long(cmds.parent(curve, group)[0])
    return group, curve


def _group_for(curve):
    """Group card riêng của curve: dùng group đang chứa nếu group đó chỉ có curve này, không
    thì tạo mới. Trả về (group, curve)."""
    outer = _parent(curve)
    if is_card_group(outer) and _curve_children(outer) == [curve]:
        return outer, curve
    return _make_group(curve)


def _make_mesh(group, suffix=''):
    """Transform và shape mesh card trong group, tên hairCardGeo + số của group + hậu tố."""
    index = _group_name_index(group)
    name = GEO_BASE + index + suffix if index else None
    if not name or cmds.objExists(name):
        name = GEO_BASE + '#' + suffix if not suffix else GEO_BASE + suffix + '#'
    mesh = _long(cmds.createNode('transform', name=name, parent=group, skipSelect=True))
    shape = cmds.createNode('mesh', name=mesh.split('|')[-1] + 'Shape', parent=mesh,
                            skipSelect=True)
    cmds.addAttr(mesh, longName=CARD_ATTR, attributeType='bool', defaultValue=True)
    # Node dựng ra toạ độ thế giới: card không được nhận thêm transform của group
    cmds.setAttr(mesh + '.inheritsTransform', 0)
    cmds.xform(mesh, objectSpace=True, matrix=IDENTITY)
    _lock_transform(mesh, True)
    _set_reference(mesh, locked())
    return mesh, _long(shape)


def _add_card(shape, group, values, template=None, proxy=None, material=None, suffix=''):
    """Thêm một card (node mtHairCard và mesh) vào group của curve shape. values: {attr: giá
    trị}, bỏ qua attr node không có. Trả về (node, mesh)."""
    node = cmds.createNode(NODE, name=NODE_NAME, skipSelect=True)
    for name, value in values.items():
        if value is not None and cmds.attributeQuery(name, node=node, exists=True):
            cmds.setAttr(node + '.' + name, value)
    cmds.connectAttr(shape + '.worldSpace[0]', node + '.inCurve')
    if proxy:
        cmds.connectAttr(proxy + '.worldMesh[0]', node + '.inProxy')
    _connect_template(node, template)
    mesh, mesh_shape = _make_mesh(group, suffix)
    cmds.connectAttr(node + '.outMesh', mesh_shape + '.inMesh')
    if material:
        cmds.sets(mesh_shape, edit=True, forceElement=material)
    else:
        _assign_material(mesh, template)
    return node, mesh


def attach_card(shape, values, template=None, proxy=None, material=None):
    """Tạo card cho curve shape: group riêng chứa curve và mesh card, node mtHairCard.
    material: shadingEngine (mặc định theo mẫu, không có mẫu thì initialShadingGroup).
    Trả về (group, mesh)."""
    group, curve = _group_for(_parent(shape))
    shape = guide_display.curve_shape(curve)
    _, mesh = _add_card(shape, group, values, template, proxy, material)
    return group, mesh


def card_group_of(node):
    """Group riêng của card (chứa curve và mesh), None nếu card chưa nằm trong group riêng."""
    mesh = card_mesh(node)
    group = _parent(mesh) if mesh else None
    return group if is_card_group(group) else None


def regroup_cards():
    """Chuyển card của bản đầu (nằm chung MT_HairCards_GRP) sang group riêng với curve.
    Trả về số card đã chuyển."""
    moved = 0
    for node in all_nodes():
        shape, mesh = card_curve(node), card_mesh(node)
        if not shape or not mesh:
            continue
        curve = _parent(shape)
        if is_card_group(_parent(mesh)) and _parent(mesh) == _parent(curve):
            continue
        group, curve = _group_for(curve)
        _lock_transform(mesh, False)
        mesh = _long(cmds.parent(mesh, group, relative=True)[0])
        cmds.xform(mesh, objectSpace=True, matrix=IDENTITY)
        _lock_transform(mesh, True)
        moved += 1
    if cmds.objExists(LEGACY_GROUP) and not cmds.listRelatives(LEGACY_GROUP, children=True):
        template = default_template()
        if template:
            _set_default_template(None)
            _set_default_template(template)
        cmds.delete(LEGACY_GROUP)
    return moved


def _mesh_suffix(mesh, group):
    """Phần tên mesh card sau tên hairCardGeo<số group> (ví dụ _Base), rỗng nếu không có."""
    name = mesh.split('|')[-1]
    prefix = GEO_BASE + (_group_name_index(group) or '')
    return name[len(prefix):] if name.startswith(prefix) and '_' in name else ''


def duplicate_card(source_shape, new_shape):
    """Bản sao curve (vừa duplicate) có card giống mọi card của source_shape: cùng thông số,
    mẫu, vật liệu, lớp và seed (card nhiều lớp). Trả về transform curve sau khi vào group
    mới, None nếu source không có card."""
    nodes = nodes_of_curve(source_shape)
    if not nodes:
        return None
    group = None
    for node in nodes:
        values = dict((name, cmds.getAttr(node + '.' + name)) for name, _, _ in PARAMS)
        for name in LAYER_NODE_ATTRS:
            if cmds.attributeQuery(name, node=node, exists=True):
                values[name] = cmds.getAttr(node + '.' + name)
        proxies = cmds.listConnections(node + '.inProxy', source=True, destination=False,
                                       shapes=True) or []
        mesh = card_mesh(node)
        material = _shading_group(mesh) if mesh else None
        if group is None:
            group, curve = _group_for(_parent(new_shape))
            new_shape = guide_display.curve_shape(curve)
        suffix = _mesh_suffix(mesh, card_group_of(node) or '') if mesh else ''
        _, new_mesh = _add_card(new_shape, group, values, _node_template(node),
                                _long(proxies[0]) if proxies else None, material, suffix)
        layer = card_layer(mesh)
        if layer is not None:
            _tag_layer(new_mesh, *layer)
    return _curve_children(group)[0]


def create_cards(shapes=None):
    """Tạo card cho các Curve đang chọn (hoặc shapes) chưa có card. Guide bị bỏ qua.
    Mỗi card một group riêng chứa curve và mesh. Cả lần tạo là một bước undo.
    Trả về (danh sách group card mới, số Curve đã có card)."""
    load_plugin()
    if shapes is None:
        shapes = selected_curve_shapes()
    todo = [s for s in shapes if not node_of_curve(s)]
    skipped = len(shapes) - len(todo)
    values = defaults()
    if todo and values['width'] is None:
        values['width'] = _auto_width(todo)
        set_default('width', values['width'])
    template = default_template()
    proxy = _proxy_shape()
    groups = []
    cmds.undoInfo(openChunk=True, chunkName=CREATE_CHUNK)
    try:
        regroup_cards()
        for shape in todo:
            groups.append(attach_card(shape, values, template, proxy)[0])
        if groups:
            cmds.select(groups, replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    return groups, skipped


# ---------------------------------------------------------------------------
# Card nhiều lớp
# ---------------------------------------------------------------------------

def _curve_length(shape):
    """Độ dài curve theo toạ độ thế giới (đọc bằng API, không ghi undo)."""
    try:
        selection = om2.MSelectionList()
        selection.add(shape)
        return om2.MFnNurbsCurve(selection.getDagPath(0)).length()
    except RuntimeError:
        return 0.0


def card_seed(root, layer, slot):
    """Seed ngẫu nhiên của một thẻ, tính từ toạ độ gốc curve, lớp và số thứ tự trong lớp."""
    key = '{:.4f},{:.4f},{:.4f},{},{}'.format(root[0], root[1], root[2], layer, slot)
    return zlib.crc32(key.encode('utf-8')) & 0x7fffffff


def _tag_layer(mesh, layer, slot, seed):
    for attr, value in ((LAYER_ATTR, layer), (SLOT_ATTR, slot), (SEED_ATTR, seed)):
        if not cmds.attributeQuery(attr, node=mesh, exists=True):
            cmds.addAttr(mesh, longName=attr, attributeType='long')
        cmds.setAttr(mesh + '.' + attr, int(value))


def _template_size(template):
    """(chiều dài, bề ngang, khoảng cách hàng) của thẻ mẫu. Chiều dài, bề ngang: cạnh dài nhất
    và dài thứ hai của bounding box (hệ toạ độ của mẫu); mẫu cong nhiều thì bề ngang đo được
    lớn hơn thật (an toàn khi tính tầng). Khoảng cách hàng: cạnh dài nhất của mẫu đo dọc
    chiều dài, chia cho chiều dài (tỉ lệ 0..1)."""
    shape = _mesh_shape(template)
    if not shape:
        return 0.0, 0.0, 1.0
    try:
        selection = om2.MSelectionList()
        selection.add(shape)
        path = selection.getDagPath(0)
        box = om2.MFnDagNode(path).boundingBox
        dims = (box.width, box.height, box.depth)
        order = sorted(range(3), key=lambda i: -dims[i])
        length, axis = dims[order[0]], order[0]
        fn = om2.MFnMesh(path)
        points = fn.getPoints(om2.MSpace.kObject)
        step = 0.0
        for edge in range(fn.numEdges):
            i, j = fn.getEdgeVertices(edge)
            step = max(step, abs(points[i][axis] - points[j][axis]))
        return length, dims[order[1]], (step / length) if length > 1e-9 else 1.0
    except RuntimeError:
        return 0.0, 0.0, 1.0


def _template_length(template):
    """Chiều dài thẻ mẫu: cạnh dài nhất của bounding box (hệ toạ độ của mẫu)."""
    return _template_size(template)[0]


def pick_template(templates, length, pick):
    """Chọn mẫu có chiều dài gần độ dài sợi nhất (theo log tỉ lệ, để texture ít co giãn),
    ngẫu nhiên (pick trong 0..1) giữa các mẫu gần bằng nhau. templates: [(tên, chiều dài, ...)]."""
    if not templates:
        return None
    scored = []
    for item in templates:
        name, size = item[0], item[1]
        if size > 1e-9 and length > 1e-9:
            scored.append((abs(math.log(length / size)), name))
        else:
            scored.append((0.0, name))
    best = min(score for score, _ in scored)
    good = [name for score, name in scored if score <= best + 0.2]
    return good[min(len(good) - 1, int(pick * len(good)))]


def card_level(layer, slot):
    """Tầng của thẻ trong cụm, đếm từ sát da ra ngoài: mỗi thẻ một tầng riêng (Base 0, Structural 1,
    Breakup 2 và 3, Flyaway 4) để hai thẻ không bao giờ nằm cùng độ cao mà cắt nhau."""
    return sum(LAYERS[i][3] for i in range(layer)) + slot


def _edge_sag(half, bend):
    """Độ mép plane khum lệch khỏi đường giữa (theo pháp tuyến card) khi bend (độ)."""
    angle = math.radians(abs(bend))
    if angle < 1e-6 or half < 1e-12:
        return 0.0
    return (2.0 * half / angle) * (1.0 - math.cos(angle * 0.5))


def _max_curvature(shape, samples=64):
    """Độ cong lớn nhất (1 / bán kính) của curve, lấy mẫu đều theo độ dài."""
    try:
        selection = om2.MSelectionList()
        selection.add(shape)
        fn = om2.MFnNurbsCurve(selection.getDagPath(0))
        total = fn.length()
        if total < 1e-9:
            return 0.0
        points = [fn.getPointAtParam(fn.findParamFromLength(total * i / float(samples)),
                                     om2.MSpace.kWorld) for i in range(samples + 1)]
    except RuntimeError:
        return 0.0
    best = 0.0
    for i in range(1, samples):
        a, b = points[i] - points[i - 1], points[i + 1] - points[i]
        la, lb = a.length(), b.length()
        if la < 1e-12 or lb < 1e-12:
            continue
        angle = math.acos(max(-1.0, min(1.0, (a * b) / (la * lb))))
        best = max(best, 2.0 * angle / (la + lb))
    return best


def _chord_sag(step, curvature):
    """Độ võng của đoạn thẳng nối hai hàng card (dài step) so với curve cong curvature: thẻ có
    ít hàng uốn trên đoạn cong gắt thì phần giữa hai hàng cắt vào phía trong cung."""
    if step <= 0.0 or curvature <= 0.0:
        return 0.0
    return min(step * step * curvature / 8.0, step * 0.5)


def stack_offsets(cards, gap, bend=0.0):
    """Độ đẩy ra ngoài da (layerOffset) của các thẻ trong một cụm, xếp từ sát da ra ngoài.

    cards: [(nửa bề ngang, góc rollJitter (độ), có phải plane không, độ võng giữa hai hàng)]
    theo thứ tự tầng.
    Các thẻ song song với nhau suốt chiều dài (không dồn về gốc). Hai thẻ liền nhau cách
    nhau đúng khe hở gap cộng phần mép thẻ chúc xuống hoặc vểnh lên do góc xoay riêng của
    từng thẻ (nửa bề ngang x sin góc, của cả hai thẻ), cộng độ khum mép (bend) của plane,
    cộng độ võng giữa hai hàng lớn hơn của hai thẻ (_chord_sag).
    Nên thẻ trên không đâm xuống thẻ dưới, mà vẫn sát nhau nhất có thể. Trả về danh sách
    cùng thứ tự cards."""
    offsets = []
    for i, (half, roll, plane, sag) in enumerate(cards):
        if i == 0:
            offsets.append(0.0)
            continue
        lo_half, lo_roll, lo_plane, lo_sag = cards[i - 1]
        dip = lo_half * abs(math.sin(math.radians(min(90.0, abs(lo_roll))))) + \
            half * abs(math.sin(math.radians(min(90.0, abs(roll)))))
        # Mẫu đã có dáng riêng, bend chỉ áp cho plane. bend dương: mép vểnh ra ngoài, mép thẻ
        # dưới tiến lên; bend âm: mép thẻ trên chúc xuống
        if bend > 0.0 and lo_plane:
            dip += _edge_sag(lo_half, bend)
        elif bend < 0.0 and plane:
            dip += _edge_sag(half, bend)
        dip += max(sag, lo_sag)
        offsets.append(offsets[-1] + max(0.0, gap) + dip)
    return offsets


def cluster_offsets(shape, table, length=None):
    """{node: layerOffset} cho mọi card nhiều lớp của curve shape, xếp theo tầng (card_level).
    Thẻ dùng đúng mesh mẫu (chọn theo seed) nên bề ngang lấy theo mẫu. Thẻ đã bị xoá thì các
    tầng trên dồn xuống khi tính lại."""
    if length is None:
        length = _curve_length(shape)
    curvature = None
    items = []
    for node in nodes_of_curve(shape):
        info = card_layer(card_mesh(node))
        if info is None or not 0 <= info[0] < len(LAYERS):
            continue
        layer, slot, seed = info
        template = _card_template(node, table, layer, length, seed)
        base, step = None, None
        for item in table[layer]:
            if item[0] == template and len(item) > 3 and item[2] > 1e-9:
                base, step = item[2], item[3]
        if base is None and template and _mesh_shape(template):
            # Lớp đã bỏ mẫu nhưng thẻ còn giữ mẫu cũ: đo trực tiếp mẫu đó
            size = _template_size(template)
            if size[1] > 1e-9:
                base, step = size[1], size[2]
        plane = base is None
        if plane:
            # Thẻ không còn mẫu (chưa kịp xoá): node dựng plane theo Width
            base = max(0.0, cmds.getAttr(node + '.width'))
            step = 1.0 / max(1, cmds.getAttr(node + '.rows'))
        if curvature is None:
            curvature = _max_curvature(shape)
        items.append((card_level(layer, slot), node, 0.5 * base, plane,
                      _chord_sag(step * length, curvature), cmds.getAttr(node + '.bend')))
    if not items:
        return {}
    items.sort(key=lambda x: x[0])
    gap = AUTO_GAP_RATIO * 2.0 * max(x[2] for x in items)
    offsets = stack_offsets([(x[2], 0.0, x[3], x[4]) for x in items], gap, items[0][5])
    return dict((x[1], off) for x, off in zip(items, offsets))


def layer_pick(seed):
    """Số ngẫu nhiên 0..1 theo seed để chọn mẫu khi lớp có nhiều mẫu (giữ cách rút số của
    bản trước: số thứ sáu)."""
    rng = random.Random(seed)
    return [rng.random() for _ in range(6)][5]


def layer_values(offset=0.0):
    """Giá trị attr của node cho một thẻ nhiều lớp: đúng kích thước mẫu, không xoay, xoắn,
    không cắt ngắn, không dời ngang; chỉ đẩy ra ngoài da offset (cluster_offsets)."""
    values = {
        'widthScale': 1.0,
        'rollJitter': 0.0,
        'keep': 1.0,
        'layerOffset': offset,
        # Độ cách không tăng dần từ gốc: các thẻ song song, gốc thẻ trên lùi lại một chút so
        # với thẻ Base (gốc Curve dựng theo pháp tuyến da nên đẩy ra ngoài là lùi dọc da)
        'offsetRamp': 0.0,
        'sideOffset': 0.0,
    }
    for name in LAYER_SHAPE_RESET:
        values[name] = PARAM_DEFAULTS[name]
    return values


def _template_table():
    """[[(mẫu, chiều dài, bề ngang, khoảng cách hàng)] x 4 lớp]. Chỉ tính mẫu còn shape mesh:
    lớp không có mẫu nào dùng được thì không có thẻ (không dựng plane thay thế)."""
    return [[(t,) + tuple(_template_size(t)) for t in layer_templates(i) if _mesh_shape(t)]
            for i in range(len(LAYERS))]


def _card_template(node, table, layer, length, seed):
    """Mẫu của một thẻ nhiều lớp: chọn trong các mẫu của lớp theo seed. Lớp đã bỏ mẫu (nút x)
    thì thẻ giữ mẫu đang dùng, không bị gỡ mẫu thành plane. None: thẻ không còn mẫu nào."""
    template = pick_template(table[layer], length, layer_pick(seed))
    if template is None:
        template = _node_template(node)
    return template


def _delete_card(node):
    """Xoá một card (mesh và node). Group card không còn card nào thì đưa Curve ra khỏi group."""
    group = card_group_of(node)
    mesh = card_mesh(node)
    if mesh:
        _lock_transform(mesh, False)
        cmds.delete(mesh)
    if cmds.objExists(node):
        cmds.delete(node)
    if group and cmds.objExists(group) and not _group_cards(group):
        _ungroup(group)


def _drop_empty_cards(pairs, table):
    """Xoá thẻ nhiều lớp không còn mẫu (lớp chưa gán mẫu và thẻ cũng không nối mẫu nào, ví dụ
    mẫu đã bị xoá khỏi scene) thay vì để node dựng plane. Trả về các cặp (node, mesh) còn lại."""
    out = []
    for node, mesh in pairs:
        info = card_layer(mesh)
        if info is not None and 0 <= info[0] < len(LAYERS) and not table[info[0]] \
                and not _node_template(node):
            _delete_card(node)
        else:
            out.append((node, mesh))
    return out


def _node_offset(node, table, cache=None, length=None):
    """layerOffset của một thẻ nhiều lớp (cluster_offsets của Curve của nó). cache: dict dùng
    chung trong một lần áp để mỗi cụm chỉ tính một lần (chỉ dùng khi cụm không đổi giữa chừng)."""
    shape = card_curve(node)
    if not shape:
        return 0.0
    if cache is not None and shape in cache:
        return cache[shape].get(node, 0.0)
    offsets = cluster_offsets(shape, table, length)
    if cache is not None:
        cache[shape] = offsets
    return offsets.get(node, 0.0)


def _set_values(node, values):
    for name, value in values.items():
        plug = node + '.' + name
        if cmds.attributeQuery(name, node=node, exists=True) and \
                abs(cmds.getAttr(plug) - value) > 1e-9 and cmds.getAttr(plug, settable=True):
            cmds.setAttr(plug, value)


def _apply_layer(node, mesh, table, length=None, cache=None, offset=None):
    """Ghi thông số lớp và mẫu của lớp (chọn theo seed trên mesh) vào node. offset: độ đẩy
    tầng đã biết, None thì tính theo cụm. Trả về True nếu là card nhiều lớp."""
    info = card_layer(mesh)
    if info is None:
        return False
    layer, slot, seed = info
    if layer < 0 or layer >= len(LAYERS):
        return False
    if length is None:
        shape = card_curve(node)
        length = _curve_length(shape) if shape else 0.0
    if offset is None:
        offset = _node_offset(node, table, cache, length)
    _set_values(node, layer_values(offset))
    template = _card_template(node, table, layer, length, seed)
    if template != _node_template(node):
        _connect_template(node, template)
        _assign_material(mesh, template)
    return True


def attach_layered(shape, values, table, proxy=None):
    """Tạo cụm card nhiều lớp cho curve shape: 1 Base, 1 Structural, 2 Breakup, 1 Flyaway (chỉ các lớp đã
    gán mesh mẫu), chung group với curve. Trả về group."""
    group, curve = _group_for(_parent(shape))
    shape = guide_display.curve_shape(curve)
    root = cmds.xform(curve + '.cv[0]', query=True, worldSpace=True, translation=True)
    length = _curve_length(shape)
    for layer, (_, _, suffix, count) in enumerate(LAYERS):
        if not table[layer]:
            continue
        for slot in range(count):
            name = '_' + suffix + (str(slot + 1) if count > 1 else '')
            node, mesh = _add_card(shape, group, values, None, proxy, None, name)
            _tag_layer(mesh, layer, slot, card_seed(root, layer, slot))
            _apply_layer(node, mesh, table, length, offset=0.0)
    # Tạo đủ các thẻ rồi mới tính độ cách tầng cho cả cụm
    for node, offset in cluster_offsets(shape, table, length).items():
        _set_values(node, {'layerOffset': offset})
    return group


def create_layered_cards(shapes=None):
    """Tạo cụm card nhiều lớp cho các Curve đang chọn (hoặc shapes) chưa có card, mỗi thẻ
    đúng như mesh mẫu đã gán cho lớp. Guide bị bỏ qua. Cả lần tạo là một bước undo.
    Trả về (danh sách group, số Curve đã có card)."""
    load_plugin()
    if not has_layer_attrs():
        raise RuntimeError(u"Plugin {} đang chạy bản cũ vì scene còn card. Lưu scene, mở scene "
                           u"mới rồi mở lại để nạp bản mới.".format(PLUGIN))
    table = _template_table()
    if not any(table):
        raise RuntimeError(u"Chưa gán mesh mẫu cho lớp nào: chọn mesh mẫu rồi bấm Set ở lớp cần dùng.")
    if shapes is None:
        shapes = selected_curve_shapes()
    todo = [s for s in shapes if not node_of_curve(s)]
    skipped = len(shapes) - len(todo)
    # Thông số Card Shape giữ mặc định (không lấy giá trị đã lưu) để thẻ đúng như mẫu
    values = dict(PARAM_DEFAULTS)
    if todo:
        values['width'] = _auto_width(todo)
    proxy = _proxy_shape()
    groups = []
    cmds.undoInfo(openChunk=True, chunkName=LAYER_CREATE_CHUNK)
    try:
        regroup_cards()
        for shape in todo:
            groups.append(attach_layered(shape, values, table, proxy))
        if groups:
            cmds.select(groups, replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    return groups, skipped


def _layered_nodes(nodes, layer=None):
    """[(node, mesh)] của card nhiều lớp trong nodes (lọc theo lớp nếu có)."""
    out = []
    for node in nodes:
        mesh = card_mesh(node)
        info = card_layer(mesh)
        if info is not None and (layer is None or info[0] == layer):
            out.append((node, mesh))
    return out


def apply_layers(pairs=None):
    """Tính lại thông số và mẫu của card nhiều lớp (vùng chọn, không chọn gì thì mọi card),
    một bước undo. Trả về số card đã áp."""
    if pairs is None:
        pairs = _layered_nodes(_targets()[0])
    if not pairs:
        return 0
    table = _template_table()
    cache = {}
    cmds.undoInfo(openChunk=True, chunkName=LAYER_CHUNK)
    try:
        pairs = _drop_empty_cards(pairs, table)
        for node, mesh in pairs:
            _apply_layer(node, mesh, table, cache=cache)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(pairs)


def set_layer_templates(layer, templates):
    """Đặt mesh mẫu cho lớp layer rồi áp cho card lớp đó của vùng chọn (không chọn card nào:
    mọi card). Bề ngang mẫu làm đổi độ cách các tầng nên các thẻ khác trong cùng cụm cũng
    được tính lại. Danh sách rỗng: chỉ bỏ mẫu của lớp (card tạo sau không có lớp này), card
    đã có giữ nguyên. Một bước undo. Trả về số card đã áp."""
    if not templates:
        cmds.undoInfo(openChunk=True, chunkName=LAYER_CHUNK)
        try:
            _set_layer_templates(layer, [])
        finally:
            cmds.undoInfo(closeChunk=True)
        return 0
    pairs = _layered_nodes(selected_nodes(), layer) or (
        [] if selected_nodes() else _layered_nodes(all_nodes(), layer))
    groups = set(card_group_of(node) for node, _ in pairs)
    groups.discard(None)
    known = set(node for node, _ in pairs)
    others = [(n, m) for n, m in _layered_nodes(all_nodes())
              if n not in known and card_group_of(n) in groups]
    cmds.undoInfo(openChunk=True, chunkName=LAYER_CHUNK)
    try:
        _set_layer_templates(layer, templates)
        table = _template_table()
        cache = {}
        for node, mesh in _drop_empty_cards(pairs + others, table):
            _apply_layer(node, mesh, table, cache=cache)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(pairs)


def selected_template_meshes():
    """Mọi mesh đang chọn có thể làm mẫu (không phải card, không phải Proxy)."""
    out = []
    for item in cmds.ls(selection=True, long=True, objectsOnly=True) or []:
        transform = item
        if cmds.objectType(item, isAType='shape'):
            transform = (cmds.listRelatives(item, parent=True, fullPath=True) or [None])[0]
        if not transform or transform in out or not _mesh_shape(transform):
            continue
        if cmds.attributeQuery(CARD_ATTR, node=transform, exists=True):
            continue
        if cmds.attributeQuery('isHairCardProxy', node=transform, exists=True):
            continue
        out.append(transform)
    return out


def _targets():
    """Node cần đổi: của Curve hoặc card đang chọn, không chọn gì thì mọi card."""
    nodes = selected_nodes()
    if nodes:
        return nodes, True
    if cmds.ls(selection=True):
        # Đang chọn thứ khác (Proxy, Guide...) nhưng không có card: không đổi gì
        return [], True
    return all_nodes(), False


def _group_cards(group):
    """Transform mesh card (còn là card) nằm ngay trong group."""
    return [c for c in cmds.listRelatives(group, children=True, fullPath=True,
                                          type='transform') or []
            if cmds.attributeQuery(CARD_ATTR, node=c, exists=True)]


def _ungroup(group):
    """Đưa curve ra khỏi group card (về chỗ group đang nằm) rồi xoá group nếu đã trống."""
    if not is_card_group(group):
        return
    outer = _parent(group)
    for child in cmds.listRelatives(group, children=True, fullPath=True) or []:
        if outer:
            cmds.parent(child, outer)
        else:
            cmds.parent(child, world=True)
    if not cmds.listRelatives(group, children=True):
        cmds.delete(group)


def delete_cards():
    """Xoá card (mesh và node) của Curve hoặc card đang chọn, curve ra khỏi group card.
    Trả về số card đã xoá."""
    nodes = selected_nodes()
    if not nodes:
        return 0
    cmds.undoInfo(openChunk=True, chunkName='MT_DeleteCards')
    try:
        groups = []
        for node in nodes:
            group = card_group_of(node)
            if group and group not in groups:
                groups.append(group)
            mesh = card_mesh(node)
            if mesh:
                _lock_transform(mesh, False)
                cmds.delete(mesh)
            if cmds.objExists(node):
                cmds.delete(node)
        # Group còn card khác (xoá một thẻ của cụm nhiều lớp) thì giữ nguyên
        for group in groups:
            if cmds.objExists(group) and not _group_cards(group):
                _ungroup(group)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(nodes)


# Group chứa mesh đã bake, chia theo mesh mẫu sinh ra chúng
BAKE_ROOT = 'HairCards_Baked_GRP'
BAKE_PLANE = 'Plane'


def _bake_label(layer, template, layer_lists):
    """Tên group bake (chưa có hậu tố _GRP) của một card.
    Card nhiều lớp: tên lớp (Base, Structural, Breakup, Flyaway); lớp có nhiều mẫu thì thêm số
    thứ tự của mẫu trong lớp (Structural_1, Structural_2) để vẫn tách theo mesh mẫu.
    Card một thẻ: tên ngắn của mẫu, không có mẫu thì Plane.
    layer_lists: [layer_templates(i) cho từng lớp]."""
    if layer is not None and 0 <= layer < len(LAYERS):
        label = LAYERS[layer][2]
        templates = layer_lists[layer]
        if len(templates) > 1 and template in templates:
            label += '_{}'.format(templates.index(template) + 1)
        return label
    return template.split('|')[-1].split(':')[-1] if template else BAKE_PLANE


def _bake_group(label):
    """Group label_GRP dưới BAKE_ROOT (ở gốc scene), tạo nếu chưa có."""
    roots = [r for r in (cmds.ls(BAKE_ROOT, long=True, type='transform') or []) if r.count('|') == 1]
    root = roots[0] if roots else _long(cmds.group(empty=True, world=True, name=BAKE_ROOT))
    name = label + '_GRP'
    for child in cmds.listRelatives(root, children=True, fullPath=True, type='transform') or []:
        if child.split('|')[-1] == name:
            return child
    return _long(cmds.group(empty=True, parent=root, name=name))


def bake_cards():
    """Biến card của Curve hoặc card đang chọn (không chọn gì: mọi card) thành mesh thường,
    xoá node. Mesh đã bake được chia vào group theo lớp và mesh mẫu sinh ra nó
    (HairCards_Baked_GRP > Base_GRP, Structural_GRP..., xem _bake_label), group card chỉ còn
    Curve thì Curve về chỗ group đang nằm và group bị xoá. Một bước undo.
    Trả về {tên group: [mesh đã bake]}."""
    nodes, _ = _targets()
    layer_lists = [layer_templates(i) for i in range(len(LAYERS))]
    result = {}
    groups = []
    cmds.undoInfo(openChunk=True, chunkName='MT_BakeCards')
    try:
        for node in nodes:
            mesh = card_mesh(node)
            if not mesh:
                continue
            # Lấy group và mẫu trước: xoá history làm node card mất theo
            group = card_group_of(node)
            if group and group not in groups:
                groups.append(group)
            template = _node_template(node)
            info = card_layer(mesh)
            label = _bake_label(info[0] if info else None, template, layer_lists)
            cmds.delete(mesh, constructionHistory=True)
            _lock_transform(mesh, False)
            _set_reference(mesh, False)
            for attr in (CARD_ATTR, LAYER_ATTR, SLOT_ATTR, SEED_ATTR):
                if cmds.attributeQuery(attr, node=mesh, exists=True):
                    cmds.deleteAttr(mesh + '.' + attr)
            if cmds.objExists(node):
                cmds.delete(node)
            # Mesh card dựng theo toạ độ thế giới, transform đơn vị: group bake cũng đơn vị
            # nên đặt relative không làm dời mesh; bật lại kế thừa để dời group thì mesh theo
            target = _bake_group(label)
            moved = cmds.parent(mesh, target, relative=True)
            moved = _long(moved[0]) if moved else mesh
            cmds.setAttr(moved + '.inheritsTransform', 1)
            result.setdefault(label + '_GRP', []).append(moved)
        # Group card không còn card nào: đưa Curve ra rồi xoá group
        for group in groups:
            if not cmds.objExists(group) or _group_cards(group):
                continue
            outer = _parent(group)
            for child in cmds.listRelatives(group, children=True, fullPath=True) or []:
                if outer:
                    cmds.parent(child, outer)
                else:
                    cmds.parent(child, world=True)
            if not cmds.listRelatives(group, children=True):
                cmds.delete(group)
            elif cmds.attributeQuery(GROUP_ATTR, node=group, exists=True):
                cmds.deleteAttr(group + '.' + GROUP_ATTR)
        if result:
            cmds.select(sorted(set(_parent(m) for items in result.values() for m in items)),
                        replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    return result


def clean_orphans():
    """Xoá card mất curve (curve đã bị xoá): node, mesh, và group card nếu đã trống.
    Trả về số card đã xoá."""
    removed = 0
    for node in all_nodes():
        if card_curve(node):
            continue
        group = card_group_of(node)
        mesh = card_mesh(node)
        if mesh:
            _lock_transform(mesh, False)
            cmds.delete(mesh)
        if cmds.objExists(node):
            cmds.delete(node)
        if group and cmds.objExists(group) and not cmds.listRelatives(group, children=True):
            cmds.delete(group)
        removed += 1
    return removed


def set_locked(state):
    """Khoá (Reference, không chọn được trong viewport) hoặc mở khoá mọi card."""
    cmds.optionVar(intValue=(LOCK_VAR, int(bool(state))))
    for node in all_nodes():
        mesh = card_mesh(node)
        if mesh:
            _set_reference(mesh, state)


# ---------------------------------------------------------------------------
# Mesh mẫu
# ---------------------------------------------------------------------------

def set_template(template):
    """Dùng mesh mẫu cho card. Đang chọn Curve hoặc card thì chỉ đổi card đó, không thì đổi
    mọi card một thẻ (card nhiều lớp giữ mẫu theo lớp) và lưu làm mẫu cho card tạo sau.
    template None: về plane tự dựng. Trả về (số card đã đổi, có lưu làm mặc định không)."""
    nodes = selected_nodes()
    as_default = not nodes
    if as_default:
        nodes = [n for n in all_nodes() if card_layer(card_mesh(n)) is None]
    cmds.undoInfo(openChunk=True, chunkName='MT_CardTemplate')
    try:
        if as_default:
            _set_default_template(template)
        for node in nodes:
            _connect_template(node, template)
            mesh = card_mesh(node)
            if mesh:
                _assign_material(mesh, template)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(nodes), as_default


def selected_template_mesh():
    """Mesh đang chọn có thể làm mẫu (mesh không phải card, không phải Proxy)."""
    for item in cmds.ls(selection=True, long=True, objectsOnly=True) or []:
        transform = item
        if cmds.objectType(item, isAType='shape'):
            transform = (cmds.listRelatives(item, parent=True, fullPath=True) or [None])[0]
        if not transform or not _mesh_shape(transform):
            continue
        if cmds.attributeQuery(CARD_ATTR, node=transform, exists=True):
            continue
        if cmds.attributeQuery('isHairCardProxy', node=transform, exists=True):
            continue
        return transform
    return None


# ---------------------------------------------------------------------------
# Ô thông số
# ---------------------------------------------------------------------------

def _value(name, value):
    return int(round(value)) if PARAM_KIND[name] == 'int' else float(value)


def _write(nodes, name, value):
    for node in nodes:
        if not cmds.objExists(node):
            continue
        plug = node + '.' + name
        if cmds.getAttr(plug) != value and cmds.getAttr(plug, settable=True):
            cmds.setAttr(plug, value)


# Thông số Card Shape làm đổi độ cách tầng của card nhiều lớp (cluster_offsets)
OFFSET_PARAMS = ('width', 'bend', 'rows')
# Đang kéo ô: chỉ tính lại độ cách tầng khi số card ít, nhiều card thì đợi lúc thả ô
DRAG_OFFSET_LIMIT = 100


def _refresh_offsets(nodes):
    """Tính lại layerOffset của các card nhiều lớp trong nodes theo width, bend hiện tại."""
    pairs = _layered_nodes([n for n in nodes if cmds.objExists(n)])
    if not pairs:
        return
    table = _template_table()
    cache = {}
    for node, _ in pairs:
        _set_values(node, {'layerOffset': _node_offset(node, table, cache)})


def param_drag(name, value):
    """Đang kéo ô thông số card: đổi ngay, gom cả lần kéo vào một undo."""
    value = _value(name, value)
    if _DRAG['nodes'] is None:
        nodes, selected = _targets()
        _DRAG['nodes'] = nodes
        if not selected:
            set_default(name, value)
    nodes = _DRAG['nodes']
    if not nodes:
        return
    if not _DRAG['chunk']:
        cmds.undoInfo(openChunk=True, chunkName=PARAM_CHUNK)
        _DRAG['chunk'] = True
    _write(nodes, name, value)
    if name in OFFSET_PARAMS and len(nodes) <= DRAG_OFFSET_LIMIT:
        _refresh_offsets(nodes)


def param_change(name, value):
    """Thả ô (hoặc gõ số): ghi lần cuối, đóng undo. Không chọn gì thì đổi mọi card và lưu
    cho card tạo sau."""
    value = _value(name, value)
    nodes = _DRAG['nodes']
    _DRAG['nodes'] = None
    if nodes is None:
        nodes, selected = _targets()
    else:
        selected = bool(selected_nodes())
    if not selected:
        set_default(name, value)
    try:
        if nodes:
            if not _DRAG['chunk']:
                cmds.undoInfo(openChunk=True, chunkName=PARAM_CHUNK)
                _DRAG['chunk'] = True
            _write(nodes, name, value)
            if name in OFFSET_PARAMS:
                _refresh_offsets(nodes)
    finally:
        if _DRAG['chunk']:
            _DRAG['chunk'] = False
            cmds.undoInfo(closeChunk=True)


def reset_params():
    """Trả các thông số Card Shape, UV về mặc định: card đang chọn (không chọn gì thì mọi card
    và xoá giá trị đã lưu cho card tạo sau). Width về 12% độ dài trung bình Curve.
    Một bước undo. Trả về số card đã đổi."""
    nodes, selected = _targets()
    if not selected:
        for name, _, _ in PARAMS:
            if cmds.optionVar(exists=VAR_PREFIX + name):
                cmds.optionVar(remove=VAR_PREFIX + name)
    if not nodes:
        return 0
    shapes = [s for s in (card_curve(n) for n in nodes) if s]
    width = _auto_width(shapes) if shapes else 1.0
    if not selected:
        set_default('width', width)
    cmds.undoInfo(openChunk=True, chunkName=PARAM_CHUNK)
    try:
        for name, _, default in PARAMS:
            _write(nodes, name, _value(name, width if name == 'width' else default))
        _refresh_offsets(nodes)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(nodes)


def display_values():
    """{attr: giá trị} để hiện lên các ô: của card chọn đầu tiên, không chọn thì giá trị cho
    card tạo sau (width chưa lưu thì 1.0)."""
    nodes = selected_nodes()
    if nodes:
        return dict((name, cmds.getAttr(nodes[0] + '.' + name)) for name, _, _ in PARAMS)
    values = defaults()
    if values['width'] is None:
        values['width'] = 1.0
    return values
