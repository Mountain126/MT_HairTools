# -*- coding: utf-8 -*-
"""Mục Card Layers trên cửa sổ MT_HairTools: tạo card nhiều lớp bám theo Curve, mỗi thẻ đúng
như mesh mẫu đã gán cho lớp."""
from __future__ import unicode_literals
import sys

import maya.cmds as cmds
import maya.api.OpenMaya as om2

from SourceCode.Logic import hair_card, guide_bind
if sys.version_info[0] < 3:
    reload(hair_card)
    reload(guide_bind)
else:
    __import__('importlib').reload(hair_card)
    __import__('importlib').reload(guide_bind)


BTN_H = 26
EMPTY_TEXT = "Chưa gán mẫu"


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


def refresh_template(*args):
    """Ô tên mẫu của từng lớp."""
    for layer in range(len(hair_card.LAYERS)):
        name = 'mt_card_layer_tpl%d' % layer
        if not cmds.textField(name, exists=True):
            continue
        templates = hair_card.layer_templates(layer)
        text = ", ".join(t.split('|')[-1] for t in templates) if templates else EMPTY_TEXT
        cmds.textField(name, edit=True, text=text, annotation=text)


def create_layered_cards(*args):
    try:
        cards, skipped = hair_card.create_layered_cards()
    except RuntimeError as error:
        return cmds.warning("%s" % error)
    if not cards:
        if skipped:
            return cmds.warning("Các Curve đang chọn đều đã có card.")
        return cmds.warning("Hãy chọn Curve (hoặc group Curve) cần tạo card. Guide không có card.")
    count = sum(layer[3] for i, layer in enumerate(hair_card.LAYERS) if hair_card.layer_templates(i))
    text = "Tạo {} cụm card nhiều lớp ({} thẻ).".format(len(cards), len(cards) * count)
    if skipped:
        text += " Bỏ qua {} Curve đã có card.".format(skipped)
    _info(text)


def bake_cards(*args):
    result = hair_card.bake_cards()
    if not result:
        if cmds.ls(selection=True):
            return cmds.warning("Vùng chọn không có card. Chọn Curve hoặc group card, hoặc bỏ chọn để bake mọi card.")
        return cmds.warning("Scene không có card để bake.")
    total = sum(len(items) for items in result.values())
    _info("Bake {} card, chia vào {} group theo lớp trong {}.".format(
        total, len(result), hair_card.BAKE_ROOT))


def set_layer_template(layer, *args):
    templates = hair_card.selected_template_meshes()
    if not templates:
        return cmds.warning("Hãy chọn một hoặc nhiều mesh thẻ mẫu cho lớp {} (dựng thẳng, pivot ở gốc tóc).".format(
            hair_card.LAYERS[layer][1]))
    count = hair_card.set_layer_templates(layer, templates)
    refresh_template()
    text = "Lớp {}: {} mẫu.".format(hair_card.LAYERS[layer][1], len(templates))
    if count:
        text += " Áp cho {} thẻ.".format(count)
    _info(text)


def clear_layer_template(layer, *args):
    hair_card.set_layer_templates(layer, [])
    refresh_template()
    _info("Lớp {}: bỏ mẫu, card tạo sau không có lớp này.".format(hair_card.LAYERS[layer][1]))


def build(parent, label=" Card Layers "):
    """Dựng mục Card Layers (frameLayout) trong parent (columnLayout của cửa sổ chính).
    Trả về frameLayout."""
    for module in (hair_card, guide_bind):
        try:
            module.load_plugin()
        except RuntimeError as error:
            cmds.warning("%s" % error)
    frame = cmds.frameLayout(label=label, collapsable=True, collapse=True, parent=parent,
                             bgc=_color(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=frame, rowSpacing=6)
    cmds.text(label="Mỗi Curve một cụm: 1 Base, 1 Structural, 2 Breakup, 1 Flyaway\n"
                    "xếp tầng từ da ra ngoài, mọi thẻ bám Curve đó",
              align="left", font="boldLabelFont")
    # CREATE LAYERED CARDS và BAKE chia 62/38 bề rộng (giống GENERATE và APPLY)
    row = cmds.formLayout(height=BTN_H + 8)
    btn_create = cmds.button(label="CREATE LAYERED CARDS", h=BTN_H + 8,
                annotation="Tạo cụm card nhiều lớp cho mọi Curve đang chọn chưa có card\n"
                           "(Guide Mode đang bật thì Curve thường bị khoá: tắt Guide Mode ở mục Edit Curves để chọn Curve)\n"
                           "Mỗi thẻ đúng như mesh mẫu của lớp (bề ngang, UV, vật liệu), uốn theo Curve\n"
                           "Lớp chưa gán mẫu thì không có thẻ\n"
                           "Các thẻ song song, cách nhau một khe nhỏ vừa đủ không đâm vào nhau\n"
                           "Cụm nằm chung group hairCard# với Curve: xoá group là xoá cả cụm",
                command=create_layered_cards)
    btn_bake = cmds.button(label="BAKE", h=BTN_H + 8,
                           annotation="Biến card thành mesh thường (không còn bám Curve, không cần plugin)\n"
                                      "Mesh được chia vào group theo lớp: HairCards_Baked_GRP > Base_GRP, Structural_GRP, Breakup_GRP, Flyaway_GRP\n"
                                      "Lớp có nhiều mẫu thì tách theo mẫu (Structural_1_GRP, Structural_2_GRP), bake nhiều lần thì gom tiếp vào group cũ\n"
                                      "Curve được giữ, đưa về chỗ group card đang nằm\n"
                                      "Đang chọn Curve hoặc group card: chỉ bake các cụm đó, không chọn gì thì mọi card\n"
                                      "Một bước undo",
                           command=bake_cards)
    cmds.formLayout(row, edit=True,
                    attachForm=[(btn_create, "left", 0), (btn_create, "top", 0), (btn_create, "bottom", 0),
                                (btn_bake, "right", 0), (btn_bake, "top", 0), (btn_bake, "bottom", 0)],
                    attachPosition=[(btn_create, "right", 3, 62), (btn_bake, "left", 3, 62)])
    cmds.setParent('..')
    cmds.text(label="Mesh mẫu từng lớp (chọn một hoặc nhiều mesh rồi bấm Set)", align="left")
    for layer, (_, name, _, count) in enumerate(hair_card.LAYERS):
        cmds.rowLayout(numberOfColumns=4, adjustableColumn=4, columnWidth4=(62, 40, 24, 100),
                       columnAttach4=('left', 'both', 'both', 'both'))
        cmds.text(label="{} ({})".format(name, count), align="left")
        cmds.button(label="Set", h=BTN_H - 4,
                    annotation="Chọn một hoặc nhiều mesh thẻ mẫu rồi bấm: lớp {} dùng các mẫu này\n"
                               "Nhiều mẫu: mỗi thẻ chọn mẫu có độ dài gần Curve nhất (ngẫu nhiên giữa các mẫu gần bằng)\n"
                               "Gốc tóc: đầu gần pivot, pivot không nằm ở đầu nào thì đầu có V cao trong UV\n"
                               "Chọn thêm Curve hoặc card: chỉ áp cho cụm đó, không thì mọi cụm".format(name),
                    command=_bind(set_layer_template, layer))
        cmds.button(label="x", h=BTN_H - 4,
                    annotation="Bỏ mẫu của lớp {}: card tạo sau không có lớp này, card đã có giữ nguyên".format(name),
                    command=_bind(clear_layer_template, layer))
        cmds.textField('mt_card_layer_tpl%d' % layer, editable=False, h=BTN_H - 4)
        cmds.setParent('..')
    cmds.setParent(parent)
    refresh_template()
    return frame
