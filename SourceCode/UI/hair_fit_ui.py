# -*- coding: utf-8 -*-
"""Mục Fit To Hair Block trên cửa sổ MT_HairTools: căn chỉnh Curve theo khối tóc mẫu."""
from __future__ import unicode_literals
import sys

import maya.cmds as cmds
import maya.api.OpenMaya as om2

from SourceCode.Logic import guide_display, hair_fit_core, hair_fit
if sys.version_info[0] < 3:
    reload(hair_fit_core)
    reload(hair_fit)
else:
    __import__('importlib').reload(hair_fit_core)
    __import__('importlib').reload(hair_fit)


BTN_H = 26

# (vai trò, tên hiện trên cửa sổ, chữ khi chưa gán, tooltip của nút Set)
ROLES = (
    ('block', "Hair Block", "Chưa gán khối tóc mẫu",
     "Chọn mesh khối tóc mẫu (một hoặc nhiều mesh, hoặc group) rồi bấm"),
    ('head', "Head Mesh", "Chưa có, hãy Set Proxy ở mục 1",
     "Bỏ trống thì dùng Proxy Mesh\nChỉ cần Set khi Proxy không phải là cả cái đầu (ví dụ chỉ có mảng da đầu)"),
    ('part', "Part Line", "Không bắt buộc",
     "Chỉ dùng cho tóc có rẽ ngôi, giúp chia hai bên đúng hơn. Tóc xoăn, buộc, búi thì bỏ trống\n"
     "Vẽ một Curve dọc đường rẽ ngôi (nhìn từ trên xuống, cao hay thấp đều được), chọn nó rồi bấm\n"
     "Không chọn được Curve vừa vẽ: tắt Guide Mode ở mục Edit Curves"),
    ('flow', "Flow Curves", "Không bắt buộc, tự đoán chiều chảy",
     "Tool tự đoán chiều tóc chảy từ khối tóc. Chỗ nào Curve chạy ngược hoặc sai hướng thì vẽ vài\n"
     "Curve sát mặt khối tóc ở chỗ đó, từ gốc ra ngọn, chọn hết các Curve chỉ hướng rồi bấm\n"
     "Khối tóc trơn không có lọn thì hướng lấy theo các Curve này\n"
     "Curve chỉ hướng không bị căn chỉnh. Set lại là thay cả nhóm"),
    ('curves', "Curves", "Mọi Curve Generate",
     "Nhóm Curve được căn khi không chọn Curve nào: chọn group chứa Curve rồi bấm\n"
     "Bỏ trống thì là mọi Curve Generate trong scene\n"
     "Nhóm lẫn cả Guide thì Guide được bỏ qua, muốn căn Guide thì chọn Guide rồi bấm FIT TO BLOCK"),
)

# (nhóm, tên trong menu) của lần căn chỉnh gần nhất
GROUPS = (
    ('outer', "Lớp ngoài (bám mặt khối tóc)"),
    ('middle', "Chuyển tiếp"),
    ('inner', "Lớp trong (rời da đầu từ từ)"),
    ('missing', "Không tìm được đường phù hợp (chưa căn chỉnh)"),
    ('far', "Gốc quá xa da đầu (chưa căn chỉnh)"),
    ('stuck', "Có deformer ghi đè dáng (chưa căn chỉnh)"),
    ('flipped', "Vẽ ngược chiều (gốc ở CV cuối)"),
    ('followers', "Curve Generate đổi theo Guide vừa căn"),
    ('sunk', "Còn chìm vào đầu, cần sửa tay"),
)


# Nhóm cần báo sau khi căn chỉnh
NOTES = (
    ('missing', "không tìm được đường phù hợp (để nguyên)"),
    ('far', "có gốc quá xa da đầu (để nguyên)"),
    ('stuck', "có deformer ghi đè dáng (để nguyên)"),
    ('sunk', "còn chìm vào đầu"),
    ('flipped', "vẽ ngược chiều, đã lấy CV cuối làm gốc"),
)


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
        cmds.inViewMessage(assistMessage=text, position='midCenter', fade=True, fadeStayTime=2500)
    except (RuntimeError, TypeError):
        pass


def refresh(*args):
    """Ô tên của từng vai trò và số Curve đang giữ nguyên."""
    if not cmds.textField('mt_fit_block', exists=True):
        return
    for role, _, empty, _ in ROLES:
        text = ", ".join(n.split('|')[-1] for n in hair_fit.role_nodes(role))
        if not text and role == 'head':
            text = ", ".join(n.split('|')[-1] + " (Proxy)" for n in hair_fit.proxy_nodes())
        cmds.textField('mt_fit_' + role, edit=True, text=text or empty, annotation=text or empty)
    cmds.text('mt_fit_keep_count', edit=True,
              label="Đang giữ nguyên: {} Curve".format(len(hair_fit.kept_curves())))


def scene_changed(*args):
    """Mở scene khác: bỏ kết quả tính của scene cũ, đọc lại các lựa chọn lưu trong scene."""
    hair_fit.clear_cache()
    refresh()


def set_role(role, *args):
    try:
        hair_fit.set_role(role)
    except RuntimeError as error:
        cmds.warning("{}".format(error))
    refresh()


def clear_role(role, *args):
    hair_fit.clear_role(role)
    refresh()


def set_keep(state, *args):
    count = hair_fit.set_keep(state)
    refresh()
    if not count:
        return cmds.warning("Hãy chọn Curve (hoặc group Curve).")
    _info("{} {} Curve.".format("Giữ nguyên" if state else "Bỏ giữ nguyên", count))


def select_kept(*args):
    nodes = hair_fit.kept_curves()
    if not nodes:
        return cmds.warning("Chưa có Curve nào được giữ nguyên.")
    cmds.select(nodes, replace=True)


def select_group(key, *args):
    count = hair_fit.select_last(key)
    if count is None:
        return cmds.warning("Chưa có kết quả: bấm FIT TO BLOCK trước.")
    _info("Chọn {} Curve.".format(count))


def _ask_hand_edited(nodes):
    """Curve đã chỉnh tay: hỏi giữ hay căn chỉnh lại. Trả về danh sách cần giữ, None là huỷ."""
    if not nodes or cmds.about(batch=True):
        return []
    keep, redo, cancel = "Giữ nguyên các Curve đó", "Căn chỉnh lại hết", "Huỷ"
    names = ", ".join(n.split('|')[-1] for n in nodes[:8]) + (", ..." if len(nodes) > 8 else "")
    answer = cmds.confirmDialog(
        title="Fit To Hair Block",
        message="{} Curve đã được chỉnh tay:\n{}\n\nCăn chỉnh lại thì phần chỉnh tay này bị thay "
                "(Undo lấy lại được).".format(len(nodes), names),
        button=[keep, redo, cancel], defaultButton=keep, cancelButton=cancel, dismissString=cancel)
    if answer == keep:
        return nodes
    return [] if answer == redo else None


def fit(selected=None, *args):
    try:
        hair_fit.check_setup()
        picked = hair_fit.pick(selected)
        # Curve được chọn đích danh thì người dùng đã muốn căn lại, không hỏi nữa
        keep = _ask_hand_edited(hair_fit.hand_edited(
            [n for n in picked['nodes'] if n not in picked['direct']]))
        if keep is None:
            return
        result = hair_fit.fit_curves(selected, keep)
    except hair_fit.Cancelled:
        return cmds.warning("Đã dừng, Curve chưa thay đổi.")
    except RuntimeError as error:
        return cmds.warning("{}".format(error))
    done = sum(len(result[k]) for k in ('outer', 'middle', 'inner'))
    text = "Căn chỉnh {} Curve{}: {} lớp ngoài, {} chuyển tiếp, {} lớp trong.".format(
        done, " đang chọn" if result['selected'] else "", len(result['outer']), len(result['middle']), len(result['inner']))
    if result['kept']:
        text += " Giữ nguyên {}.".format(len(result['kept']))
    if result['followers']:
        text += " {} Curve Generate đổi theo Guide.".format(len(result['followers']))
    if done:
        _info(text)
    notes = ["{} {}".format(len(result[key]), note) for key, note in NOTES if result[key]]
    if result['skipped']:
        notes.append(hair_fit.skipped_text(result['skipped']))
    if notes:
        cmds.warning("{} Curve được căn chỉnh. Cần xem lại: {}. Bấm SELECT để chọn từng nhóm.".format(
            done, ", ".join(notes)))


def _slider(name, key, label, low, high, field_high, annotation):
    cmds.floatSliderGrp(name, label=label, field=True, minValue=low, maxValue=high, fieldMinValue=low,
                        fieldMaxValue=field_high, precision=1, value=guide_display.get_setting(key),
                        columnWidth3=(85, 45, 150), annotation=annotation,
                        changeCommand=lambda v: guide_display.set_setting(key, v))


def build(parent, label=" Fit To Hair Block "):
    """Dựng mục Fit To Hair Block (frameLayout) trong parent (columnLayout của cửa sổ chính).
    Trả về frameLayout."""
    frame = cmds.frameLayout(label=label, collapsable=True, collapse=True, parent=parent,
                             bgc=_color(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=frame, rowSpacing=6)
    cmds.text(label="Uốn Curve theo khối tóc mẫu\n"
                    "Đang chọn Curve nào thì chỉ căn Curve đó",
              align="left", font="boldLabelFont")
    for role, name, _, note in ROLES:
        cmds.rowLayout(numberOfColumns=4, adjustableColumn=4, columnWidth4=(62, 40, 24, 100),
                       columnAttach4=('left', 'both', 'both', 'both'))
        cmds.text(label=name, align="left", annotation=note)
        cmds.button(label="Set", h=BTN_H - 4, annotation=note, command=_bind(set_role, role))
        cmds.button(label="x", h=BTN_H - 4, annotation="Bỏ gán {}".format(name),
                    command=_bind(clear_role, role))
        cmds.textField('mt_fit_' + role, editable=False, h=BTN_H - 4)
        cmds.setParent('..')

    cmds.separator(h=2, style='in')
    cmds.text('mt_fit_keep_count', label="Đang giữ nguyên: 0 Curve", align="left")
    cmds.rowColumnLayout(numberOfColumns=2, columnWidth=[(1, 168), (2, 168)], columnSpacing=[(2, 6)])
    keep_btn = cmds.button(label="Keep Selected", h=BTN_H,
                           annotation="Giữ nguyên các Curve đang chọn, FIT TO BLOCK sẽ không đụng tới\n"
                                      "Dùng cho Curve đã sửa tay vừa ý (dấu này lưu theo scene)\n"
                                      "Không chọn được Curve: tắt Guide Mode ở mục Edit Curves\n"
                                      "Chuột phải: chọn các Curve đang giữ nguyên",
                           command=_bind(set_keep, True))
    cmds.popupMenu(button=3, parent=keep_btn)
    cmds.menuItem(label="Chọn các Curve đang giữ nguyên", command=select_kept)
    cmds.setParent('..', menu=True)
    cmds.button(label="Release Selected", h=BTN_H,
                annotation="Bỏ dấu giữ nguyên của các Curve đang chọn", command=_bind(set_keep, False))
    cmds.setParent('..')

    cmds.separator(h=2, style='in')
    _slider('mt_fit_border', 'fitBorder', 'Layer Border   ', 0.0, 20.0, 100.0,
            "Ranh giới lớp ngoài và lớp trong: quãng tóc phủ từ chỗ tóc bắt đầu (đường rẽ, xoáy, chân tóc)\n"
            "tới gốc của Curve (cm, theo đầu cỡ người thật)\n"
            "Gốc bị phủ ít hơn mức này là lớp ngoài, nhiều hơn là lớp trong\n"
            "Tăng lên: nhiều Curve bám mặt ngoài hơn - Giảm xuống: nhiều Curve nằm sát da đầu hơn\n"
            "Kéo xong bấm lại FIT TO BLOCK, lần này chỉ mất vài giây")
    _slider('mt_fit_blend', 'fitBlend', 'Layer Blend    ', 0.0, 10.0, 50.0,
            "Bề rộng vùng chuyển tiếp giữa hai lớp (cm), 0 là tách hẳn hai lớp")
    cmds.intSliderGrp('mt_fit_cvs', label='Min CVs        ', field=True, minValue=4, maxValue=20,
                      fieldMinValue=4, fieldMaxValue=100, value=guide_display.get_setting('fitCVs'),
                      columnWidth3=(85, 45, 150),
                      annotation="Curve ít CV hơn mức này được tăng lên cho đủ uốn theo lọn, Curve nhiều hơn giữ nguyên\n"
                                 "Tóc xoăn sóng dài cần khoảng 12 - Số CV này áp dụng cả cho Guide và Curve của card",
                      changeCommand=lambda v: guide_display.set_setting('fitCVs', v))

    # FIT TO BLOCK và SELECT chia 62/38 bề rộng (giống GENERATE và APPLY)
    row = cmds.formLayout(height=BTN_H + 8)
    btn_fit = cmds.button(label="FIT TO BLOCK", h=BTN_H + 8,
                          annotation="Căn chỉnh Curve theo khối tóc mẫu, gốc giữ nguyên\n"
                                     "Tóc rẽ ngôi, buộc, búi, tết, xoăn đều được, không cần vẽ đường rẽ ngôi\n"
                                     "Tóc xoăn: Curve đi theo trục lọn, giữ chiều dài đang có, tạo xoăn sau bằng Wave & Curl\n"
                                     "Đang chọn Curve: chỉ căn các Curve đó - Nhận Guide, Curve Generate, Curve vẽ tay,\n"
                                     "Curve hoặc card của tool khác như GS CurveTools\n"
                                     "Không chọn Curve nào: căn nhóm ở ô Curves\n"
                                     "Căn Guide thì Curve Generate bám Guide đó đổi theo, nên căn Guide trước\n"
                                     "Lần đầu mất khoảng một phút tuỳ khối tóc và số Curve, các lần sau nhanh hơn - Esc để dừng\n"
                                     "Curve Generate vẫn bám Guide - Cả lần bấm là một bước Undo\n"
                                     "Generate lại sẽ tạo Curve mới, nên chốt Guide và số Curve trước\n"
                                     "Chuột phải: căn cả nhóm ở ô Curves dù đang chọn gì",
                          command=_bind(fit, None))
    cmds.popupMenu(button=3, parent=btn_fit)
    cmds.menuItem(label="Căn cả nhóm ở ô Curves (bỏ qua vùng chọn)", command=_bind(fit, False))
    cmds.setParent('..', menu=True)
    btn_select = cmds.button(label="SELECT", h=BTN_H + 8,
                             annotation="Bấm để mở menu: chọn Curve theo lớp của lần căn chỉnh gần nhất")
    for button in (1, 3):
        cmds.popupMenu(button=button, parent=btn_select)
        for key, name in GROUPS:
            cmds.menuItem(label=name, command=_bind(select_group, key))
        cmds.setParent('..', menu=True)
    cmds.formLayout(row, edit=True,
                    attachForm=[(btn_fit, "left", 0), (btn_fit, "top", 0), (btn_fit, "bottom", 0),
                                (btn_select, "right", 0), (btn_select, "top", 0), (btn_select, "bottom", 0)],
                    attachPosition=[(btn_fit, "right", 3, 62), (btn_select, "left", 3, 62)])
    cmds.setParent('..')
    cmds.setParent(parent)
    refresh()
    return frame
