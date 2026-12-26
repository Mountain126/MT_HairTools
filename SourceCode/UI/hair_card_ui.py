# -*- coding: utf-8 -*-
"""Mục Card Layers trên cửa sổ MT_HairTools: tạo card GS CurveTools nhiều lớp bám theo Curve, chỉnh
tiếp bằng cửa sổ GS CurveTools như card thường."""
from __future__ import unicode_literals
import sys

import maya.cmds as cmds
import maya.api.OpenMaya as om2

# hair_card, guide_bind: chỉ để mở và bake card tạo bằng bản cũ (node mtHairCard, mtGuideBind)
from SourceCode.Logic import hair_card, guide_bind, gs_card_layers
from SourceCode.Logic import guide_display
if sys.version_info[0] < 3:
    reload(hair_card)
    reload(guide_bind)
    reload(gs_card_layers)
else:
    __import__('importlib').reload(hair_card)
    __import__('importlib').reload(guide_bind)
    __import__('importlib').reload(gs_card_layers)


BTN_H = 26
EMPTY_TEXT = "Chưa có mẫu"
NOTHING_TEXT = "Vùng chọn không có card. Chọn Curve, card hoặc group card, hoặc bỏ chọn để tác động mọi card."
# GS layer do người dùng gõ, None là tự chọn
_STATE = {'layer': None}


def _bind(func, *bound):
    """Lệnh cho control: gọi func(*bound, giá trị control nếu có). Thay cho lambda có tham số
    mặc định sau *args (cú pháp chỉ có ở Python 3)."""
    def call(*args):
        return func(*(bound + args))
    return call


def _color(r, g, b):
    return (r / 255.0, g / 255.0, b / 255.0)


def _info(text):
    om2.MGlobal.displayInfo(text)
    try:
        cmds.inViewMessage(assistMessage=text, position='midCenter', fade=True, fadeStayTime=1500)
    except (RuntimeError, TypeError):
        pass


def _checked(name):
    return cmds.checkBox(name, query=True, value=True)


def refresh_template(*args):
    """Ô tên mẫu của từng lớp và ô GS layer."""
    if not cmds.textField('mt_card_layer_tpl0', exists=True):
        return
    for layer, cards in enumerate(gs_card_layers.templates()):
        text = ", ".join(gs_card_layers._card_label(card) for card in cards) or EMPTY_TEXT
        cmds.textField('mt_card_layer_tpl%d' % layer, edit=True, text=text, annotation=text)
    if _STATE['layer'] is None:
        cmds.intField('mt_card_gs_layer', edit=True, value=gs_card_layers.layer_start())


def scene_changed(*args):
    """Mở scene khác: đọc lại mẫu và GS layer theo scene."""
    _STATE['layer'] = None
    refresh_template()


def _layer_typed(value, *args):
    _STATE['layer'] = value


def create_layered_cards(*args):
    start = None
    if _checked('mt_card_use_gs_layer'):
        start = gs_card_layers.layer_start() if _STATE['layer'] is None else _STATE['layer']
    try:
        result = gs_card_layers.create(live=_checked('mt_card_live'), use_twist=_checked('mt_card_twist'),
                                       layer_start=start)
    except RuntimeError as error:
        return cmds.warning("%s" % error)
    refresh_template()
    text = "Tạo {} cụm card nhiều lớp ({} thẻ).".format(len(result['clusters']), result['cards'])
    if result['skipped']:
        text += " Bỏ qua {} Curve đã có card.".format(result['skipped'])
    _info(text)
    if not result['proxy']:
        cmds.warning("Chưa đặt Proxy Mesh: mặt card chưa được quay ra ngoài.")
    if result['hidden_layers']:
        cmds.warning("GS layer {} đang ẩn nên card chưa hiện.".format(
            ", ".join(str(i) for i in result['hidden_layers'])))


def bake_cards(*args):
    # Đọc vùng chọn trước: bake xong thì vùng chọn đổi
    cards = gs_card_layers.target_cards()
    cmds.undoInfo(openChunk=True, chunkName='MT_BakeCards')
    try:
        # Card tạo bằng bản cũ còn trong scene thì bake cùng lúc
        result = hair_card.bake_cards()
        for name, meshes in gs_card_layers.bake_cards(cards).items():
            result.setdefault(name, []).extend(meshes)
    finally:
        cmds.undoInfo(closeChunk=True)
    if not result:
        return cmds.warning(NOTHING_TEXT if cmds.ls(selection=True) else "Scene không có card để bake.")
    total = sum(len(items) for items in result.values())
    _info("Bake {} card, chia vào {} group theo lớp trong {}.".format(
        total, len(result), hair_card.BAKE_ROOT))


def arrange_cards(*args):
    count = gs_card_layers.rearrange(_checked('mt_card_twist'))
    if not count:
        return cmds.warning(NOTHING_TEXT if cmds.ls(selection=True) else "Scene chưa có cụm card nào.")
    _info("Căn lại {} cụm.".format(count))


def detach_cards(*args):
    count = gs_card_layers.detach_cards()
    if not count:
        return cmds.warning("Không có card nào đang bám Curve trong vùng cần tách.")
    _info("Tách {} card khỏi Curve.".format(count))


def select_layer(layer, *args):
    if guide_display.locking_curves():
        return cmds.warning("Guide Mode đang bật nên Curve của card bị khoá: tắt Guide Mode ở mục Edit Curves trước.")
    count = gs_card_layers.select_layer(layer)
    name = gs_card_layers.LAYERS[layer][0]
    if not count:
        return cmds.warning("Không có card {} trong vùng chọn.".format(name))
    _info("Chọn {} card {}.".format(count, name))


def set_layer_template(layer, *args):
    cards = gs_card_layers.selected_templates()
    name = gs_card_layers.LAYERS[layer][0]
    if not cards:
        return cmds.warning("Hãy chọn một hoặc nhiều card GS CurveTools (group, curve hay mesh đều được) "
                            "làm mẫu cho lớp {}.".format(name))
    gs_card_layers.set_templates(layer, cards)
    refresh_template()
    _info("Lớp {}: {} mẫu.".format(name, len(cards)))


def clear_layer_template(layer, *args):
    gs_card_layers.set_templates(layer, [])
    refresh_template()
    _info("Lớp {}: bỏ mẫu, card tạo sau không có lớp này.".format(gs_card_layers.LAYERS[layer][0]))


def find_templates(*args):
    gs_card_layers.reset_templates()
    refresh_template()
    count = sum(len(cards) for cards in gs_card_layers.templates())
    if not count:
        return cmds.warning("Không thấy card GS nào có tên group bắt đầu bằng Base, Stru, Breakup, Flyaway.")
    _info("Tìm được {} card mẫu theo tên.".format(count))


def build(parent, label=" Card Layers "):
    """Dựng mục Card Layers (frameLayout) trong parent (columnLayout của cửa sổ chính).
    Trả về frameLayout."""
    for module in (hair_card, guide_bind):
        try:
            module.load_plugin()
        except RuntimeError as error:
            cmds.warning("%s" % error)
    _STATE['layer'] = None
    frame = cmds.frameLayout(label=label, collapsable=True, collapse=True, parent=parent,
                             bgc=_color(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=frame, rowSpacing=6)
    cmds.text(label="Mỗi Curve một cụm card GS CurveTools bám Curve đó:\n"
                    "1 Base, 1 Structural, 2 Breakup, 1 Flyaway, xếp tầng từ da ra ngoài",
              align="left", font="boldLabelFont")
    # CREATE LAYERED CARDS và BAKE chia 62/38 bề rộng (giống GENERATE và APPLY)
    row = cmds.formLayout(height=BTN_H + 8)
    btn_create = cmds.button(label="CREATE LAYERED CARDS", h=BTN_H + 8,
                annotation="Tạo cụm card GS CurveTools cho mọi Curve đang chọn chưa có card\n"
                           "(Guide Mode đang bật thì Curve thường bị khoá: tắt Guide Mode ở mục Edit Curves để chọn Curve)\n"
                           "Mỗi thẻ nhân từ card mẫu của lớp, mặt quay ra ngoài Proxy, chỉnh tiếp bằng cửa sổ GS CurveTools\n"
                           "Lớp chưa có mẫu thì không có thẻ\n"
                           "Card nằm trong group GS_CardLayers_GRP, Curve giữ nguyên chỗ\n"
                           "Xoá Curve thì card còn lại và đứng yên: xoá thêm group gsCluster# của nó\n"
                           "Cả lần bấm là một bước Undo",
                command=create_layered_cards)
    btn_bake = cmds.button(label="BAKE", h=BTN_H + 8,
                           annotation="Biến card thành mesh thường (không còn bám Curve, không cần GS CurveTools)\n"
                                      "Mesh được chia vào group theo lớp: HairCards_Baked_GRP > Base_GRP, Structural_GRP, Breakup_GRP, Flyaway_GRP\n"
                                      "Lớp có nhiều mẫu thì tách theo mẫu (Structural_1_GRP, Structural_2_GRP), bake nhiều lần thì gom tiếp vào group cũ\n"
                                      "Curve gốc được giữ, pathCurve của card bị xoá nên không chỉnh bằng GS CurveTools được nữa\n"
                                      "Đang chọn Curve hoặc card: chỉ bake các card đó, không chọn gì thì mọi card\n"
                                      "Một bước undo",
                           command=bake_cards)
    cmds.formLayout(row, edit=True,
                    attachForm=[(btn_create, "left", 0), (btn_create, "top", 0), (btn_create, "bottom", 0),
                                (btn_bake, "right", 0), (btn_bake, "top", 0), (btn_bake, "bottom", 0)],
                    attachPosition=[(btn_create, "right", 3, 62), (btn_bake, "left", 3, 62)])
    cmds.setParent('..')
    cmds.checkBox('mt_card_live', value=True, label="Bám Curve",
                  annotation="Bật: kéo Guide, dời CV hay dời cả Curve thì card chạy theo\n"
                             "Tắt: card tạo ra là card GS thường, không còn liên quan tới Curve")
    cmds.checkBox('mt_card_twist', value=True, label="Dùng cả Twist để ngọn card áp theo đầu",
                  annotation="Áp dụng cho CREATE LAYERED CARDS và Căn lại hướng mặt và tầng\n"
                             "Tắt: chỉ dùng Orientation, thẻ không bị xoắn")
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=1, columnWidth2=(270, 50),
                   columnAttach2=('left', 'both'))
    cmds.checkBox('mt_card_use_gs_layer', value=True, label="Mỗi lớp một GS layer, Base ở layer số",
                  annotation="Bật: 4 lớp nằm ở 4 GS layer liền nhau để ẩn, hiện, chọn theo lớp trên cửa sổ GS CurveTools\n"
                             "Số layer tự chọn: tiếp các layer của cụm đã có, chưa có thì nhóm layer trống đầu tiên\n"
                             "Tắt (hoặc scene chưa mở GS CurveTools): card nằm cùng GS layer với card mẫu")
    cmds.intField('mt_card_gs_layer', minValue=0, maxValue=80 - len(gs_card_layers.LAYERS), h=BTN_H - 4,
                  annotation="GS layer của lớp Base, các lớp sau kế tiếp", changeCommand=_layer_typed)
    cmds.setParent('..')

    cmds.separator(h=2, style='in')
    cmds.text(label="Card GS mẫu từng lớp (chọn một hoặc nhiều card rồi bấm Set)", align="left")
    for layer, (name, count, _) in enumerate(gs_card_layers.LAYERS):
        cmds.rowLayout(numberOfColumns=4, adjustableColumn=4, columnWidth4=(72, 40, 24, 100),
                       columnAttach4=('left', 'both', 'both', 'both'))
        cmds.text(label="{} ({})".format(name, count), align="left")
        cmds.button(label="Set", h=BTN_H - 4,
                    annotation="Chọn một hoặc nhiều card GS CurveTools rồi bấm: lớp {} dùng các mẫu này (lưu theo scene)\n"
                               "Nhiều mẫu: mỗi thẻ chọn mẫu có độ dài gần Curve nhất (ngẫu nhiên giữa các mẫu gần bằng)\n"
                               "Card đã tạo giữ nguyên".format(name),
                    command=_bind(set_layer_template, layer))
        cmds.button(label="x", h=BTN_H - 4,
                    annotation="Bỏ mẫu của lớp {}: card tạo sau không có lớp này, card đã có giữ nguyên".format(name),
                    command=_bind(clear_layer_template, layer))
        cmds.textField('mt_card_layer_tpl%d' % layer, editable=False, h=BTN_H - 4)
        cmds.setParent('..')
    cmds.button(label="Tự tìm mẫu theo tên", h=BTN_H,
                annotation="Bỏ các mẫu đã Set, lấy lại mẫu theo tên group: Base..., Stru..., Breakup..., Flyaway...\n"
                           "Chỉ tìm trong danh sách Template của GS CurveTools, scene chưa có danh sách đó thì tìm mọi card GS",
                command=find_templates)

    cmds.separator(h=2, style='in')
    cmds.text(label="Chọn card theo lớp để chỉnh trên cửa sổ GS CurveTools", align="left")
    cmds.rowColumnLayout(numberOfColumns=4, columnWidth=[(i + 1, 82) for i in range(4)],
                         columnSpacing=[(i + 2, 4) for i in range(3)])
    for layer, (name, _, _) in enumerate(gs_card_layers.LAYERS):
        cmds.button(label=name, h=BTN_H,
                    annotation="Chọn mọi card {} trong cụm đang chọn, không chọn gì thì mọi cụm\n"
                               "Cần tắt Guide Mode (mục Edit Curves) vì Curve của card là Curve thường".format(name),
                    command=_bind(select_layer, layer))
    cmds.setParent('..')
    cmds.button(label="Căn lại hướng mặt và tầng", h=BTN_H,
                annotation="Dùng sau khi đổi Width, Profile, L-Div hoặc kéo Guide nhiều\n"
                           "Gốc thẻ đứng yên, chỉ các CV sau gốc được dời thành tầng, CV kéo tay vẫn giữ\n"
                           "Orientation và Twist được tính lại, thông số GS khác giữ nguyên\n"
                           "Đang chọn Curve hoặc card: chỉ căn các cụm đó, không chọn gì thì mọi cụm",
                command=arrange_cards)
    cmds.button(label="Tách khỏi Curve (thành card GS thường)", h=BTN_H,
                annotation="Card giữ dáng, không chạy theo Curve và Guide nữa\n"
                           "Đang chọn Curve hoặc card: chỉ tách các card đó, không chọn gì thì mọi card",
                command=detach_cards)
    cmds.setParent(parent)
    refresh_template()
    return frame
