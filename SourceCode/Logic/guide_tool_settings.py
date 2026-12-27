# -*- coding: utf-8 -*-
"""Bảng Tool Settings cho Create Guide và Grab Guide.

Maya mở Tool Settings khi double-click vào ô tool trên Toolbox. Tool tạo bằng
draggerContext thuộc lớp "defaultTool", nên Maya gọi hàm MEL `defaultToolValues`
(mặc định chỉ hiện dòng "No settings defined"). Module này ghi đè hàm đó: đang ở
Create Guide hoặc Grab Guide thì hiện thiết lập của tool, tool khác vẫn chạy y như
bản gốc của Maya.

Thiết lập lưu bằng optionVar (guide_display.get_setting) và đồng bộ với các ô ở
cửa sổ MT_HairTools qua guide_display.sync_controls.
"""
from __future__ import unicode_literals

import maya.cmds as cmds
import maya.mel as mel

from SourceCode.Logic import guide_display
from SourceCode.Logic import guide_tool
from SourceCode.Logic import guide_grab

LAYOUT = 'MT_GuideToolSettings'
LABEL_WIDTH = 95

# Tên hiện trên đầu bảng Tool Settings
TOOL_TITLES = {
    guide_tool.CONTEXT_NAME: 'Create Guide',
    guide_grab.CONTEXT_NAME: 'Grab',
}

# Thiết lập trả về mặc định khi bấm Reset Tool
RESET_KEYS = {
    guide_tool.CONTEXT_NAME: ('guideCVs',),
    guide_grab.CONTEXT_NAME: ('grabRadius', 'grabSelectRadius', 'grabSmooth', 'grabKeepLength',
                               'grabCollide'),
}

_MODULE = 'SourceCode.Logic.guide_tool_settings'

# Bản ghi đè defaultToolValues. Nhánh còn lại chép nguyên logic của file
# defaultToolValues.mel trong Maya để tool khác không bị ảnh hưởng.
_MEL_OVERRIDE = '''
global proc defaultToolValues(string $toolName)
{
    // Chỉ dùng module đã nạp sẵn (không import lại), để Tool Settings của tool khác
    // không bao giờ lỗi vì module này
    string $module = "__import__('sys').modules.get('%(module)s')";
    int $mine = python("int(" + $module + " is not None and " + $module + ".owns('" + $toolName + "'))");
    if ($mine) {
        python($module + ".show('" + $toolName + "')");
        return;
    }

    string $parent = (`toolPropertyWindow -q -location` + "|defaultTool");
    setParent $parent;

    string $xpmName = "";
    string $currentTool = `currentCtx`;
    if (`superCtx -exists $currentTool`) {
        if (`toolCollection -exists toolCluster`) {
            string $currentButton = `toolCollection -query -select toolCluster`;
            if (`toolButton -exists $currentButton`) {
                $xpmName = `toolButton -query -image1 $currentButton`;
            }
        }
    } else if (`contextInfo -q -exists $currentTool`) {
        $xpmName = `contextInfo -q -i1 $currentTool`;
    }

    toolPropertySetCommon $toolName $xpmName "";
    toolPropertySelect "defaultTool";
}
''' % {'module': _MODULE}


def install():
    """Ghi đè defaultToolValues (gọi mỗi lần vào Create Guide hoặc Grab Guide)."""
    try:
        mel.eval(_MEL_OVERRIDE)
    except RuntimeError as error:
        cmds.warning("Không tạo được bảng Tool Settings cho Guide: {0}".format(error))


def owns(ctx):
    return ctx in TOOL_TITLES


def _location():
    try:
        return cmds.toolPropertyWindow(query=True, location=True)
    except RuntimeError:
        return None


# ---------------------------------------------------------------------------
# Dựng bảng
# ---------------------------------------------------------------------------

def show(ctx):
    """Dựng lại bảng thiết lập của ctx trong Tool Settings rồi chọn tab của nó."""
    parent = _location()
    if not parent:
        return
    cmds.setParent(parent)
    full = parent + '|' + LAYOUT
    if cmds.layout(full, exists=True):
        cmds.deleteUI(full)
    cmds.columnLayout(LAYOUT, adjustableColumn=True, rowSpacing=4, parent=parent)
    if ctx == guide_tool.CONTEXT_NAME:
        _build_create()
    else:
        _build_grab()
    cmds.setParent(parent)

    icon = guide_display.icon_path(guide_tool.ICON_NAME if ctx == guide_tool.CONTEXT_NAME
                                   else guide_grab.ICON_NAME)
    mel.eval('toolPropertySetCommon "{0}" "{1}" ""'.format(ctx, icon))
    _set_header(ctx)
    mel.eval('toolPropertySelect "{0}"'.format(LAYOUT))


def _set_header(ctx):
    """Tên tool trên đầu bảng và nút Reset Tool trả thiết lập về mặc định."""
    try:
        field = cmds.toolPropertyWindow(query=True, field=True)
        if field and cmds.text(field, exists=True):
            cmds.text(field, edit=True, label=TOOL_TITLES.get(ctx, ctx))
    except RuntimeError:
        pass
    try:
        reset = cmds.toolPropertyWindow(query=True, resetButton=True)
        if reset and cmds.button(reset, exists=True):
            cmds.button(reset, edit=True, enable=True, command=lambda *_: reset_tool(ctx))
    except RuntimeError:
        pass


def _section(label):
    cmds.separator(style='none', height=2)
    cmds.text(label=label, align='left', font='boldLabelFont')


def _help(lines):
    cmds.separator(style='in', height=10)
    cmds.text(label='\n'.join(lines), align='left', font='obliqueLabelFont')


def _build_create():
    _section('Guide mới')
    cmds.intSliderGrp('mt_ts_guide_cvs', label='CVs', field=True,
                      minValue=4, maxValue=20, fieldMinValue=4, fieldMaxValue=100, step=1,
                      value=guide_tool.get_guide_cvs(),
                      columnWidth3=(LABEL_WIDTH, 45, 150), columnAlign3=('right', 'left', 'left'),
                      annotation="Số CV của Guide cắm mới",
                      changeCommand=lambda v: guide_tool.set_new_guide_cvs(v, skip=('mt_ts_guide_cvs',)))
    _help([
        "Click lên Proxy: cắm Guide mọc theo pháp tuyến",
        "Kéo chuột: trượt Guide trên bề mặt",
        "Click gốc Guide có sẵn rồi kéo: dời Guide",
        "Ctrl + Click: xoá Guide",
        "Độ dài Guide mới theo Guide gần nhất",
        "Q: thoát",
    ])


def _build_grab():
    from SourceCode.Logic import hair_tools_logic as logic

    _section('Brush')
    cmds.floatSliderGrp('mt_ts_grab_radius', label='Grab Radius', field=True,
                        minValue=10.0, maxValue=300.0, fieldMinValue=5.0, fieldMaxValue=1000.0,
                        precision=0, value=guide_grab.get_radius(),
                        columnWidth3=(LABEL_WIDTH, 45, 150), columnAlign3=('right', 'left', 'left'),
                        annotation="Bán kính bút kéo và relax (pixel)\nGiữ B + kéo chuột trái sang ngang để đổi nhanh",
                        dragCommand=lambda v: logic.change_grab_radius(v, 'mt_ts_grab_radius'),
                        changeCommand=lambda v: logic.change_grab_radius(v, 'mt_ts_grab_radius'))
    cmds.floatSliderGrp('mt_ts_select_radius', label='Select Radius', field=True,
                        minValue=5.0, maxValue=200.0, fieldMinValue=5.0, fieldMaxValue=1000.0,
                        precision=0, value=guide_grab.get_radius(select=True),
                        columnWidth3=(LABEL_WIDTH, 45, 150), columnAlign3=('right', 'left', 'left'),
                        annotation="Bán kính bút quét chọn khi giữ Ctrl / Ctrl + Shift (pixel)\nCtrl + kéo chuột giữa (chỉ dời gốc) cũng dùng cỡ này\nGiữ Ctrl + B + kéo chuột trái sang ngang để đổi nhanh",
                        dragCommand=lambda v: logic.change_grab_select_radius(v, 'mt_ts_select_radius'),
                        changeCommand=lambda v: logic.change_grab_select_radius(v, 'mt_ts_select_radius'))

    cmds.floatSliderGrp('mt_ts_grab_smooth', label='Smooth %', field=True,
                        minValue=0.0, maxValue=100.0, precision=0, value=guide_grab.get_smooth(),
                        columnWidth3=(LABEL_WIDTH, 45, 150), columnAlign3=('right', 'left', 'left'),
                        annotation="Mức làm mượt dáng khi giữ Shift + kéo chuột trái\n0: chỉ dàn CV cách đều, giữ dáng\nGiữ Shift + kéo chuột giữa lên, xuống để đổi nhanh",
                        dragCommand=lambda v: logic.change_grab_smooth(v, 'mt_ts_grab_smooth'),
                        changeCommand=lambda v: logic.change_grab_smooth(v, 'mt_ts_grab_smooth'))

    _section('Tuỳ chọn')
    cmds.checkBox('mt_ts_keep_length', label="Giữ độ dài",
                  value=bool(guide_display.get_setting('grabKeepLength')),
                  annotation="Bật: chỉ uốn Guide (Curve), không dài ra hay ngắn lại\nTắt: kéo được dài ra, gốc vẫn giữ trên Proxy",
                  changeCommand=lambda v: logic.set_grab_option('grabKeepLength', v, 'mt_ts_keep_length'))
    cmds.checkBox('mt_ts_collide', label="Không đâm vào Proxy",
                  value=bool(guide_display.get_setting('grabCollide')),
                  annotation="CV bị kéo chìm vào Proxy được đẩy ra ngoài bề mặt",
                  changeCommand=lambda v: logic.set_grab_option('grabCollide', v, 'mt_ts_collide'))
    _help([
        "Guide Mode ON: uốn Guide - Guide Mode OFF: uốn Curve thường",
        "(mọi dòng dưới áp dụng cho Guide hoặc Curve theo chế độ)",
        "Kéo chuột trái: uốn Guide, gốc giữ nguyên trên Proxy",
        "Đang chọn Guide thì chỉ tác động các Guide đó",
        "Shift + kéo: dàn CV cách đều, Smooth % lớn hơn 0 thì làm mượt dáng",
        "Shift + kéo chuột giữa lên, xuống: tăng, giảm Smooth %",
        "Ctrl + kéo: bỏ chọn Guide quét qua",
        "Ctrl + Shift + kéo: chọn thêm Guide quét qua",
        "Kéo chuột giữa: dời Guide trên bề mặt Proxy, gốc luôn bám bề mặt",
        "Ctrl + kéo chuột giữa: chỉ dời gốc trên Proxy, phần còn lại đứng yên",
        "B + kéo ngang: cỡ bút kéo - Ctrl + B + kéo ngang: cỡ bút chọn",
        "Q: thoát",
    ])


def reset_tool(ctx):
    """Nút Reset Tool: trả các thiết lập của tool về mặc định."""
    for key in RESET_KEYS.get(ctx, ()):
        value = guide_display.DEFAULTS[key]
        if key == 'guideCVs':
            guide_tool.set_new_guide_cvs(value)
            continue
        guide_display.set_setting(key, value)
        guide_display.sync_controls(key, bool(value) if isinstance(value, int) else value)
    if cmds.currentCtx() == ctx:
        show(ctx)
