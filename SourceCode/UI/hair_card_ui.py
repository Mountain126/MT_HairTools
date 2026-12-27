# -*- coding: utf-8 -*-
"""Mục Card Layers trên cửa sổ MT_HairTools: tạo card GS CurveTools nhiều lớp bám theo Curve, chỉnh
tiếp bằng cửa sổ GS CurveTools như card thường."""
from __future__ import unicode_literals
import sys

import maya.cmds as cmds
import maya.api.OpenMaya as om2

# hair_card, guide_bind: chỉ để mở card tạo bằng bản cũ (node mtHairCard, mtGuideBind)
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
NOTHING_TEXT = "Vùng chọn không có card. Chọn Curve, Guide, card hoặc group card, hoặc bỏ chọn để tác động mọi card."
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


def _layer_start():
    """GS layer bắt đầu: số người dùng gõ, chưa gõ thì tự chọn."""
    return gs_card_layers.layer_start() if _STATE['layer'] is None else _STATE['layer']


def _layer_names(indices):
    return ", ".join(gs_card_layers.gs_layer_names(indices))


def _layer_text(layers):
    """Ví dụ "GS layer: Base 4, 5 - Breakup A, B" từ {(lớp, tên mẫu): GS layer}."""
    parts = []
    for layer, (name, _, _) in enumerate(gs_card_layers.LAYERS):
        numbers = sorted(set(index for key, index in layers.items() if key[0] == layer))
        if numbers:
            parts.append("{} {}".format(name, _layer_names(numbers)))
    return " GS layer: {}.".format(" - ".join(parts)) if parts else ""


def _warn_layers(result):
    if result['crowded']:
        cmds.warning("Không đủ GS layer trống, các mẫu này phải dùng chung layer: {}. Tăng số layer "
                     "trong Options của GS CurveTools rồi bấm Chia lại GS layer theo mẫu.".format(
                         ", ".join(name for _, name in result['crowded'])))
    if result['hidden_layers']:
        cmds.warning("GS layer {} đang ẩn nên card chưa hiện.".format(
            _layer_names(result['hidden_layers'])))


def refresh_template(*args):
    """Ô tên mẫu của từng lớp và ô GS layer."""
    if not cmds.textField('mt_card_layer_tpl0', exists=True):
        return
    start = _layer_start()
    plan = gs_card_layers.plan_layers(start)[0] if _checked('mt_card_use_gs_layer') else {}
    for layer, cards in enumerate(gs_card_layers.templates()):
        names = [gs_card_layers._card_label(card) for card in cards]
        lines = ["{}: GS layer {}".format(name, _layer_names([plan[(layer, name)]]))
                 if (layer, name) in plan else name for name in names]
        cmds.textField('mt_card_layer_tpl%d' % layer, edit=True, text=", ".join(names) or EMPTY_TEXT,
                       annotation="\n".join(lines) or EMPTY_TEXT)
    cmds.intField('mt_card_gs_layer', edit=True, value=start)


def scene_changed(*args):
    """Mở scene khác: đọc lại mẫu và GS layer theo scene."""
    _STATE['layer'] = None
    refresh_template()


def _layer_typed(value, *args):
    _STATE['layer'] = value
    refresh_template()


def create_layered_cards(*args):
    start = _layer_start() if _checked('mt_card_use_gs_layer') else None
    try:
        result = gs_card_layers.create(live=_checked('mt_card_live'), use_twist=_checked('mt_card_twist'),
                                       layer_start=start)
    except RuntimeError as error:
        return cmds.warning("%s" % error)
    refresh_template()
    text = "Tạo {} cụm card nhiều lớp ({} thẻ).".format(len(result['clusters']), result['cards'])
    if result['skipped']:
        text += " Bỏ qua {} Curve đã có card.".format(result['skipped'])
    _info(text + _layer_text(result['layers']))
    if not result['proxy']:
        cmds.warning("Chưa đặt Proxy Mesh: mặt card chưa được quay ra ngoài.")
    _warn_layers(result)


def split_layers(*args):
    try:
        result = gs_card_layers.split_layers(_STATE['layer'])
    except RuntimeError as error:
        return cmds.warning("%s" % error)
    if not result:
        return cmds.warning(NOTHING_TEXT if cmds.ls(selection=True) else "Scene chưa có cụm card nào.")
    refresh_template()
    _info("Chia {} card theo mẫu.{}".format(result['cards'], _layer_text(result['layers'])))
    _warn_layers(result)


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
    cmds.text(label="Mỗi Curve hoặc Guide một cụm card GS CurveTools:\n"
                    "1 Base, 1 Structural, 2 Breakup, 1 Flyaway, xếp tầng từ da ra ngoài",
              align="left", font="boldLabelFont")
    cmds.button(label="CREATE LAYERED CARDS", h=BTN_H + 8,
                annotation="Tạo cụm card GS CurveTools cho mọi Curve, Guide đang chọn chưa có card\n"
                           "(Guide Mode ở mục Edit Curves: bật thì chọn được Guide, tắt thì chọn được Curve thường)\n"
                           "Mỗi thẻ nhân từ card mẫu của lớp, mặt quay ra ngoài Proxy, chỉnh tiếp bằng cửa sổ GS CurveTools\n"
                           "Lớp chưa có mẫu thì không có thẻ\n"
                           "Card nằm trong group GS_CardLayers_GRP, Curve giữ nguyên chỗ\n"
                           "Xoá Curve thì card còn lại và đứng yên: xoá thêm group gsCluster# của nó\n"
                           "Cả lần bấm là một bước Undo",
                command=create_layered_cards)
    cmds.checkBox('mt_card_live', value=True, label="Bám Curve",
                  annotation="Bật: kéo Guide, dời CV hay dời cả Curve thì card chạy theo\n"
                             "Tắt: card tạo ra là card GS thường, không còn liên quan tới Curve")
    cmds.checkBox('mt_card_twist', value=True, label="Dùng cả Twist để ngọn card áp theo đầu",
                  annotation="Áp dụng cho CREATE LAYERED CARDS và Căn lại hướng mặt và tầng\n"
                             "Tắt: chỉ dùng Orientation, thẻ không bị xoắn")
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=1, columnWidth2=(270, 50),
                   columnAttach2=('left', 'both'))
    cmds.checkBox('mt_card_use_gs_layer', value=True, label="Mỗi mẫu một GS layer, bắt đầu từ layer",
                  changeCommand=refresh_template,
                  annotation="Bật: thẻ nhân từ cùng một mẫu nằm chung một GS layer, mỗi mẫu một layer riêng\n"
                             "để ẩn, hiện, chọn, chỉnh theo từng mẫu trên cửa sổ GS CurveTools\n"
                             "Thứ tự: các mẫu Base, rồi Structural, Breakup, Flyaway. Để chuột lên ô tên mẫu để xem layer của từng mẫu\n"
                             "Card tạo sau vào đúng layer của mẫu đó, layer đang chứa thứ khác thì được bỏ qua\n"
                             "Tắt (hoặc scene chưa mở GS CurveTools): card nằm cùng GS layer với card mẫu")
    cmds.intField('mt_card_gs_layer', minValue=0, maxValue=gs_card_layers.MAX_GS_LAYERS - 1, h=BTN_H - 4,
                  annotation="GS layer của mẫu đầu tiên, các mẫu sau lấy lần lượt các layer trống kế tiếp\n"
                             "Nút A tới J trên cửa sổ GS CurveTools là layer 10 tới 19\n"
                             "Gõ số khác để nhóm card tạo sau nằm ở các layer riêng", changeCommand=_layer_typed)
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
                annotation="Dùng sau khi đổi Width, Profile, L-Div, đổi số CV của Curve, Guide hoặc kéo Guide nhiều\n"
                           "Gốc thẻ đứng yên, chỉ các CV sau gốc được dời thành tầng, CV kéo tay vẫn giữ\n"
                           "Orientation và Twist được tính lại, thông số GS khác giữ nguyên\n"
                           "Đang chọn Curve hoặc card: chỉ căn các cụm đó, không chọn gì thì mọi cụm",
                command=arrange_cards)
    cmds.button(label="Chia lại GS layer theo mẫu", h=BTN_H,
                annotation="Dùng cho card đã tạo từ trước còn nằm chung layer: mỗi mẫu một GS layer riêng, kể từ số layer ở trên\n"
                           "Card giữ nguyên dáng và thông số, một bước undo\n"
                           "Đang chọn Curve hoặc card: chỉ chia các cụm đó, không chọn gì thì mọi cụm",
                command=split_layers)
    cmds.button(label="Tách khỏi Curve (thành card GS thường)", h=BTN_H,
                annotation="Card giữ dáng, không chạy theo Curve và Guide nữa\n"
                           "Đang chọn Curve hoặc card: chỉ tách các card đó, không chọn gì thì mọi card",
                command=detach_cards)
    cmds.setParent(parent)
    refresh_template()
    return frame
