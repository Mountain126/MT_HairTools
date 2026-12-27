# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import os
import sys
import maya.cmds as cmds

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from SourceCode.Logic import hair_tools_logic as logic
from SourceCode.UI import hair_card_ui
from SourceCode.UI import hair_fit_ui
if sys.version_info[0] < 3:
    reload(logic)
    reload(hair_card_ui)
    reload(hair_fit_ui)
else:
    __import__('importlib').reload(logic)
    __import__('importlib').reload(hair_card_ui)
    __import__('importlib').reload(hair_fit_ui)



def update_proxy_ui_display():
    if cmds.textField("mt_proxy_textfield", exists=True):
        proxies = cmds.ls('*.isHairCardProxy', objectsOnly=True)
        if proxies:
            cmds.textField("mt_proxy_textfield", edit=True, text=proxies[0])
        else:
            # Sửa chuỗi rỗng "" thành dòng thông báo của bạn
            cmds.textField("mt_proxy_textfield", edit=True, text="Chưa Set/ Đã gỡ bỏ Proxy")


def set_proxy(*args):
    return logic.set_proxy(update_proxy_ui_display)


def clear_proxy(*args):
    return logic.clear_proxy(update_proxy_ui_display)

def snap_curve(*args, **kwargs):
    return logic.snap_curve(*args, **kwargs)

def snap_cv0(*args, **kwargs):
    return logic.snap_cv0(*args, **kwargs)

def set_guides(*args, **kwargs):
    result = logic.set_guides(*args, **kwargs)
    update_guide_mode_button()
    return result

def create_guide(*args, **kwargs):
    result = logic.create_guide()
    update_guide_mode_button()
    return result

def grab_guide(*args, **kwargs):
    result = logic.grab_guide()
    update_guide_mode_button()
    return result

def update_guide_mode_button():
    """Nút chế độ Guide (mục Edit Curves): hiện trạng thái bật/tắt bằng chữ và màu."""
    if not cmds.button('mt_guide_mode_btn', exists=True):
        return
    if not logic.guide_mode_enabled():
        # Tạm bỏ Guide Mode: nút này là Clear Guides
        return
    if logic.guide_edit_mode():
        cmds.button('mt_guide_mode_btn', edit=True, label="Guide Mode: ON", bgc=color01(72, 132, 200))
    else:
        cmds.button('mt_guide_mode_btn', edit=True, label="Guide Mode: OFF", bgc=color01(93, 93, 93))

def confirm_clear_guides(*args):
    """Clear Guides bỏ thẻ Guide của mọi Guide: hỏi lại trước khi làm."""
    answer = cmds.confirmDialog(title="Clear Guides", message="Bỏ thẻ Guide của mọi Guide trong scene?\nCác Guide thành curve thường.",
                                button=["Clear Guides", "Huỷ"], defaultButton="Huỷ", cancelButton="Huỷ", dismissString="Huỷ")
    if answer == "Clear Guides":
        clear_guides()

def toggle_guide_mode(*args):
    logic.set_guide_edit_mode(not logic.guide_edit_mode())
    update_guide_mode_button()
    refresh_guide_cvs_slider()

def refresh_guide_cvs_slider(*args):
    """Đưa slider CVs về số CV của curve đang chọn (Guide hoặc Curve thường theo Guide Mode)."""
    if not cmds.intSliderGrp('mt_guide_cvs', exists=True):
        return
    try:
        count = logic.selected_curve_cv_count()
    except Exception:
        return
    if count:
        cmds.intSliderGrp('mt_guide_cvs', edit=True, value=count)
    elif not logic.is_rebuilding_guides():
        # Không chọn curve: slider hiện số CV của Guide cắm mới và Curve Generate
        cmds.intSliderGrp('mt_guide_cvs', edit=True, value=logic.get_guide_display_setting('guideCVs'))

# Ô sóng, xoắn, clump: (khoá thiết lập, tên ô, kiểu ô)
STYLE_CONTROLS = (('styleWaveAmp', 'mt_style_wave_amp', 'float'),
                  ('styleWaveCount', 'mt_style_wave_count', 'float'),
                  ('styleCurlRadius', 'mt_style_curl_radius', 'float'),
                  ('styleCurlTurns', 'mt_style_curl_turns', 'float'),
                  ('styleRandom', 'mt_style_random', 'float'),
                  ('styleRootFade', 'mt_style_root_fade', 'float'),
                  ('styleKeepLength', 'mt_style_keep_length', 'check'),
                  ('styleClump', 'mt_style_clump', 'float'),
                  ('styleClumpCount', 'mt_style_clump_count', 'int'))

def refresh_style_controls(*args):
    """Ô sóng, xoắn, clump hiện thông số của Curve chọn đầu tiên, loại nào cũng được (chọn group
    Curve Generate thì thông số chung), không chọn thì thông số của lần Generate mới nhất."""
    if not cmds.floatSliderGrp('mt_style_wave_amp', exists=True):
        return
    try:
        values = logic.curve_style_values()
    except Exception:
        return
    for key, name, kind in STYLE_CONTROLS:
        if key not in values:
            continue
        if not cmds.control(name, exists=True):
            continue
        if kind == 'check':
            cmds.checkBox(name, edit=True, value=bool(values[key]))
        elif kind == 'int':
            cmds.intSliderGrp(name, edit=True, value=int(round(values[key])))
        else:
            cmds.floatSliderGrp(name, edit=True, value=values[key])

def style_default(key):
    """Giá trị ban đầu của ô sóng, xoắn, clump (mặc định 0: Curve thẳng)."""
    return logic.hair_generate.style_settings()[key]

def style_slider(name, key, label, min_value, max_value, field_max, precision, annotation):
    """Một ô sóng, xoắn, clump: kéo thì Curve đổi dáng ngay, thả ra thì tăng số CV nếu cần."""
    return cmds.floatSliderGrp(name, label=label, field=True, minValue=min_value, maxValue=max_value,
                               fieldMinValue=0.0, fieldMaxValue=field_max, precision=precision,
                               value=style_default(key), columnWidth3=(85, 45, 150),
                               annotation=annotation,
                               dragCommand=lambda v: logic.curve_style_drag(key, v),
                               changeCommand=lambda v: logic.curve_style_change(key, v))

def style_int_slider(name, key, label, min_value, max_value, field_max, annotation):
    """Ô số nguyên (số lọn clump), cách dùng như style_slider."""
    return cmds.intSliderGrp(name, label=label, field=True, minValue=min_value, maxValue=max_value,
                             fieldMinValue=min_value, fieldMaxValue=field_max,
                             value=int(style_default(key)), columnWidth3=(85, 45, 150),
                             annotation=annotation,
                             dragCommand=lambda v: logic.curve_style_drag(key, v),
                             changeCommand=lambda v: logic.curve_style_change(key, v))

def update_guide_dot_controls():
    """Tắt hiển thị chấm thì làm mờ ô cỡ chấm và 2 ô màu chấm."""
    if not cmds.checkBox('mt_guide_show_dots', exists=True):
        return
    on = cmds.checkBox('mt_guide_show_dots', query=True, value=True)
    if cmds.floatSliderGrp('mt_guide_dot', exists=True):
        cmds.floatSliderGrp('mt_guide_dot', edit=True, enable=on)
    for name in ('mt_guide_dot_color', 'mt_guide_dot_sel_color'):
        if cmds.colorSliderGrp(name, exists=True):
            cmds.colorSliderGrp(name, edit=True, enable=on)

def toggle_guide_dots(state, *args):
    logic.set_guide_show_dots(state)
    update_guide_dot_controls()

def apply_guide_dot_color(*args):
    logic.change_guide_dot_color(cmds.colorSliderGrp('mt_guide_dot_color', query=True, rgb=True))

def apply_guide_dot_sel_color(*args):
    logic.change_guide_dot_sel_color(cmds.colorSliderGrp('mt_guide_dot_sel_color', query=True, rgb=True))

def apply_guide_color(*args):
    logic.change_guide_color(cmds.colorSliderGrp('mt_guide_color', query=True, rgb=True))

def update_curve_display_controls():
    """Tắt áp màu Curve thì làm mờ ô màu, độ dày; tắt chấm thì làm mờ 3 ô chấm."""
    if not cmds.checkBox('mt_curve_style', exists=True):
        return
    style = cmds.checkBox('mt_curve_style', query=True, value=True)
    dots = cmds.checkBox('mt_curve_show_dots', query=True, value=True)
    for kind, name, on in (('colorSliderGrp', 'mt_curve_color', style),
                           ('floatSliderGrp', 'mt_curve_width', style),
                           ('floatSliderGrp', 'mt_curve_dot', dots),
                           ('colorSliderGrp', 'mt_curve_dot_color', dots),
                           ('colorSliderGrp', 'mt_curve_dot_sel_color', dots)):
        command = getattr(cmds, kind)
        if command(name, exists=True):
            command(name, edit=True, enable=on)

def toggle_curve_style(state, *args):
    logic.set_curve_style(state)
    update_curve_display_controls()

def toggle_curve_dots(state, *args):
    logic.set_curve_show_dots(state)
    update_curve_display_controls()

def apply_curve_color(*args):
    logic.change_curve_color(cmds.colorSliderGrp('mt_curve_color', query=True, rgb=True))

def apply_curve_dot_color(key, control):
    logic.change_curve_dot_setting(key, cmds.colorSliderGrp(control, query=True, rgb=True))

def clear_guides(*args, **kwargs):
    return logic.clear_guides(*args, **kwargs)

def distribute_curves(*args, **kwargs):
    return logic.distribute_curves(*args, **kwargs)

def randomize_curves(*args, **kwargs):
    return logic.randomize_curves(*args, **kwargs)

def generate_curves(*args, **kwargs):
    """Đọc các ô thiết lập (nếu cửa sổ đang mở), lưu lại rồi sinh Curve."""
    controls = (('genCount', cmds.intSliderGrp, 'mt_gen_count'),
                ('genLengthRandom', cmds.floatSliderGrp, 'mt_gen_length_random'))
    for key, command, name in controls:
        if command(name, exists=True):
            logic.set_generate_setting(key, command(name, query=True, value=True))
    return logic.generate_curves()

def apply_generated_curves(*args):
    return logic.apply_generated_curves()

def discard_generated_curves(*args):
    return logic.discard_generated_curves()

def rebind_generated_curves(*args):
    return logic.rebind_generated_curves()

def paint_density_mask(*args):
    return logic.paint_density_mask()

def import_density_mask(*args):
    return logic.import_density_mask()

def export_density_mask(*args):
    return logic.export_density_mask()

def fill_density_mask(value):
    return logic.fill_density_mask(value)

def invert_density_mask(*args):
    return logic.invert_density_mask()

def smooth_density_mask(*args):
    return logic.smooth_density_mask()

def delete_density_mask(*args):
    return logic.delete_density_mask()

def build_mask_menu(parent, button):
    """Menu thao tác trên Density Mask (nút Mask Tools), mở bằng chuột trái hoặc chuột phải:
    nhập, xuất ảnh Mask rồi tới các thao tác sửa nhanh."""
    cmds.popupMenu(button=button, parent=parent)
    cmds.menuItem(label="Import Mask (nhập ảnh greyscale theo UV)",
                  annotation="Nhập ảnh greyscale vào Density Mask theo UV của Proxy (trắng sinh nhiều, đen không sinh)\nNhập xong có thể Paint Mask để tô thêm",
                  command=import_density_mask)
    cmds.menuItem(label="Export Mask (lưu ra ảnh greyscale theo UV)",
                  annotation="Lưu Density Mask ra ảnh TIFF, JPEG hoặc IFF theo UV của Proxy\nNhập lại bằng Import Mask ra đúng Mask",
                  command=export_density_mask)
    cmds.menuItem(divider=True)
    cmds.menuItem(label="Fill trắng (sinh Curve ở mọi chỗ)", command=lambda _: fill_density_mask(1.0))
    cmds.menuItem(label="Fill đen (xoá vùng đã tô)", command=lambda _: fill_density_mask(0.0))
    cmds.menuItem(label="Invert (đảo trắng đen)", command=invert_density_mask)
    cmds.menuItem(label="Smooth (làm mềm mép vùng tô)", command=smooth_density_mask)
    cmds.menuItem(divider=True)
    cmds.menuItem(label="Delete Mask", command=delete_density_mask)
    cmds.setParent('..', menu=True)

def align_and_deform_curves(*args, **kwargs):
    return logic.align_and_deform_curves(*args, **kwargs)

def color01(r, g, b):
    return (r/255.0, g/255.0, b/255.0)

# Nội dung rộng khoảng 380px (2 nút btn_W đứng cạnh nhau), cộng thêm chỗ cho thanh cuộn dọc
SCROLLBAR_W = 16
winWidth = 380 + SCROLLBAR_W
winHeight = 730
btn_H = 26
btn_W = 168 # Kích thước chính xác cho 2 nút đứng cạnh nhau trong nội dung rộng 380px

WIN_NAME = "MTHairToolsUI"
SCROLL_NAME = "mt_hair_tools_scroll"


def _qt_widgets():
    """(QtWidgets, wrapInstance): thử PySide6 (Maya 2025+) rồi lùi về PySide2 (Maya 2017-2024)."""
    try:
        from shiboken6 import wrapInstance
        from PySide6 import QtWidgets
    except ImportError:
        from shiboken2 import wrapInstance
        from PySide2 import QtWidgets
    return QtWidgets, wrapInstance


def _window_parts():
    """(cửa sổ, QScrollArea) dạng widget Qt của cửa sổ tool, None nếu không lấy được."""
    try:
        import maya.OpenMayaUI as omui
        QtWidgets, wrapInstance = _qt_widgets()
        win_ptr = omui.MQtUtil.findWindow(WIN_NAME)
        scroll_ptr = omui.MQtUtil.findLayout(SCROLL_NAME)
        if win_ptr is None or scroll_ptr is None:
            return None
        window = wrapInstance(int(win_ptr), QtWidgets.QWidget)
        scroll = wrapInstance(int(scroll_ptr), QtWidgets.QWidget)
        if not isinstance(scroll, QtWidgets.QScrollArea):
            scroll = scroll.findChild(QtWidgets.QScrollArea)
        if scroll is None or scroll.widget() is None:
            return None
        return window, scroll
    except Exception:
        return None


def _needed_size(window, scroll):
    """(rộng, cao) cửa sổ cần để hiện trọn nội dung đang mở, luôn chừa chỗ cho thanh cuộn dọc.
    Đo bằng điểm ảnh Qt nên đúng cả khi Maya đang phóng to giao diện (125%, 150%...)."""
    content = scroll.widget().minimumSizeHint()
    bar = scroll.verticalScrollBar().sizeHint().width()
    frame = 2 * scroll.frameWidth()
    width = (window.width() - scroll.width()) + frame + bar + content.width()
    height = (window.height() - scroll.height()) + frame + content.height()
    return width, height


def fit_window(fix_min_height=False):
    """Cửa sổ tự nới ngang cho vừa nội dung (mở mục có dòng chữ dài), không bao giờ cắt nút.
    fix_min_height: đặt chiều cao tối thiểu bằng chiều cao nội dung lúc này (lúc mới mở cửa sổ:
    mục 1 mở, các mục khác thu gọn), kéo nhỏ cửa sổ không co dưới mức đó; nội dung dài hơn
    cửa sổ thì cuộn dọc. Không có Qt thì bỏ qua (thanh cuộn ngang của scrollLayout thay thế)."""
    parts = _window_parts()
    if parts is None:
        return
    window, scroll = parts
    try:
        width, height = _needed_size(window, scroll)
        min_height = height if fix_min_height else window.minimumHeight()
        window.setMinimumSize(width, min_height)
        if window.width() < width or window.height() < min_height:
            window.resize(max(window.width(), width), max(window.height(), min_height))
    except Exception:
        pass


def _fit_window_later(*args):
    """Mở hoặc thu gọn một mục: chờ Maya dàn lại layout xong rồi mới đo."""
    cmds.evalDeferred(lambda: fit_window(), lowestPriority=True)


def show_ui():
    win_name = WIN_NAME
    if cmds.window(win_name, exists=True): 
        cmds.deleteUI(win_name)
    # Maya nhớ kích thước cửa sổ lần trước: giữ chiều cao và vị trí, chỉ đưa chiều rộng
    # về winWidth để cửa sổ không bị rộng mãi sau một lần có nội dung dài kéo giãn
    if cmds.windowPref(win_name, exists=True):
        cmds.windowPref(win_name, edit=True, width=winWidth)
        
    window = cmds.window(win_name, title="MT Hair Tools", widthHeight=(winWidth, winHeight), sizeable=True)

    # Cuộn dọc khi các mục mở ra dài hơn cửa sổ
    cmds.scrollLayout(SCROLL_NAME, childResizable=True, verticalScrollBarThickness=SCROLLBAR_W)
    # Căn lề padding hai bên cực kỳ sạch sẽ
    column_main = cmds.columnLayout(adjustableColumn=True, columnAttach=('both', 8), rowSpacing=6)
    
    cmds.separator(height=5, style='none')
    
    # ----------------------------------------
    # 1. Nhóm Proxy Mesh Tools
    # ----------------------------------------
    # Mặc định chỉ mở nhóm 1, các nhóm khác thu gọn sẵn
    proxy_frame = cmds.frameLayout(label=" 1. Proxy Mesh ", collapsable=True, collapse=False, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=proxy_frame, rowSpacing=6)

    cmds.text(label="Đầu tiên hãy chọn 1 Object và Set Proxy Mesh\n(LƯU Ý: Object cần phải được Freeze Transform trước!!!)", align="center", font="boldLabelFont")

    # Giải pháp linh hoạt không đè: Nút có width cứng, TextField tự co giãn
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2, columnAlign=(1, 'center'))
    cmds.button(label="Set Proxy Mesh", w=130, h=btn_H,bgc=color01(238, 137, 38), annotation="Chỉ cần chọn Set Proxy 1 lần và Save File\nLần sau mở lại Maya không cần chọn lại nữa",command=lambda _: set_proxy())
    cmds.textField("mt_proxy_textfield", editable=False, text="", h=btn_H)
    cmds.setParent('..')
    cmds.button(label="Clear Proxy Mesh", h=btn_H, annotation="Loại bỏ mesh Proxy",command=lambda _: clear_proxy())
    cmds.setParent('..')

    # ----------------------------------------
    # 2. Nhóm Edit Curves: Snap, đổi số CV, Grab, dùng cho Guide lẫn Curve thường
    # (Guide Mode ON: Grab và ô CVs tác động Guide, OFF: tác động Curve thường)
    # ----------------------------------------
    edit_frame = cmds.frameLayout(label=" 2. Edit Curves ", collapsable=True, collapse=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=edit_frame, rowSpacing=6)
    cmds.text(label="Sau khi đã Set Proxy Mesh\nCó thể Snap Curve theo bề mặt Proxy", align="left", font="boldLabelFont")
    # Hai nút chia đôi chính xác
    cmds.rowColumnLayout(numberOfColumns=2, columnWidth=[(1, btn_W), (2, btn_W)], columnSpacing=[(2, 6)])
    cmds.button(label="Snap Cur2Prx", h=btn_H, annotation="Snap cả đường Curve\nPhím tắt mặc định: Alt + 3", command=lambda _: snap_curve())
    cmds.button(label="Snap cv[0]2Prx", h=btn_H, annotation="Chỉ Snap điểm gốc của Curve\nPhím tắt mặc định: Alt + 4", command=lambda _: snap_cv0())
    cmds.setParent('..')

    cmds.separator(h=2, style='in')
    cmds.intSliderGrp('mt_guide_cvs', label='CVs            ', field=True, minValue=4, maxValue=20, fieldMinValue=4, fieldMaxValue=100, value=logic.get_guide_display_setting('guideCVs'), step=1, columnWidth3=(85, 45, 150),
                      annotation="Không chọn curve: số CV của Guide cắm mới và Curve Generate\nĐang chọn curve: kéo để đổi số CV ngay, giữ gốc và ngọn\n" + ("Đổi mọi curve đang chọn (Guide lẫn Curve thường)" if not logic.guide_mode_enabled() else "Guide Mode ON: đổi Guide đang chọn - Guide Mode OFF: đổi Curve thường đang chọn") + "\nCurve Generate vẫn bám Guide, phần chỉnh tay được giữ",
                      dragCommand=lambda v: logic.rebuild_guides_drag(v),
                      changeCommand=lambda v: logic.rebuild_guides_change(v))
    cmds.rowColumnLayout(numberOfColumns=2, columnWidth=[(1, btn_W), (2, btn_W)], columnSpacing=[(2, 6)])
    cmds.button(label="Grab", h=btn_H,
                annotation="Uốn dáng Guide hoặc Curve bằng brush (giống Grab của Sculpt)\nPhím tắt mặc định: Alt + 2\n" + ("Không chọn gì: uốn Guide - Đang chọn: chỉ uốn các curve đang chọn (Guide lẫn Curve thường)\n" if not logic.guide_mode_enabled() else "Guide Mode ON: uốn Guide - Guide Mode OFF: uốn Curve thường (Curve Generate, Curve vẽ tay)\nĐổi Guide Mode ngay trong lúc đang Grab, không cần thoát tool\n") + "Kéo chuột trái: CV trong vòng brush đi theo con trỏ, gốc giữ nguyên trên Proxy\nShift + kéo chuột trái: dàn CV cách đều, Smooth % lớn hơn 0 thì làm mượt dáng\nShift + kéo chuột giữa lên, xuống: tăng, giảm Smooth %\nĐang chọn Guide (Curve) thì chỉ tác động các curve đó\nCtrl + kéo: bỏ chọn curve quét qua - Ctrl + Shift + kéo: chọn thêm\nKéo chuột giữa: dời curve trên bề mặt Proxy, gốc luôn bám bề mặt\nCtrl + kéo chuột giữa: chỉ dời gốc trên Proxy, phần còn lại đứng yên\nGiữ B + kéo chuột trái sang ngang: đổi cỡ brush\nQ: thoát",
                command=lambda _: grab_guide())
    if logic.guide_mode_enabled():
        guide_mode_btn = cmds.button('mt_guide_mode_btn', label="Guide Mode: ON", h=btn_H,
                                     annotation="Chọn đối tượng cho Grab và ô CVs\nBật: chọn và chỉnh được Guide, Curve thường chuyển màu xám, không chọn được\nTắt: ẩn mọi Guide, chỉ còn thấy và chỉnh Curve thường (Guide ẩn vẫn điều khiển Curve Generate)\nCreate Guide tự bật Guide Mode\nChuột phải: Clear Guides (bỏ thẻ Guide của mọi Guide)",
                                     command=toggle_guide_mode)
        cmds.popupMenu(button=3, parent=guide_mode_btn)
        cmds.menuItem(label="Clear Guides (bỏ thẻ Guide của mọi Guide)", command=confirm_clear_guides)
        cmds.setParent('..', menu=True)
    else:
        # Tạm bỏ Guide Mode: Guide và Curve cùng chọn được, chỗ nút cũ dành cho Clear Guides
        cmds.button('mt_guide_mode_btn', label="Clear Guides", h=btn_H, bgc=color01(93, 93, 93),
                    annotation="Bỏ thẻ Guide của mọi Guide (thành curve thường), có hỏi lại trước khi làm\nGuide Mode đang tạm bỏ: Guide và Curve cùng hiện, cùng chọn được",
                    command=confirm_clear_guides)
    cmds.setParent('..')

    # Thiết lập của Grab (lưu bằng optionVar)
    cmds.floatSliderGrp('mt_grab_radius', label='Grab Radius    ', field=True, minValue=10.0, maxValue=300.0, fieldMinValue=5.0, fieldMaxValue=1000.0, precision=0, value=logic.get_guide_display_setting('grabRadius'), columnWidth3=(85, 45, 150),
                        annotation="Bán kính vòng brush của Grab Guide (pixel)\nKhi đang Grab: giữ B rồi kéo chuột trái sang ngang để đổi nhanh",
                        dragCommand=lambda v: logic.change_grab_radius(v),
                        changeCommand=lambda v: logic.change_grab_radius(v))
    cmds.floatSliderGrp('mt_grab_select_radius', label='Select Radius  ', field=True, minValue=5.0, maxValue=200.0, fieldMinValue=5.0, fieldMaxValue=1000.0, precision=0, value=logic.get_guide_display_setting('grabSelectRadius'), columnWidth3=(85, 45, 150),
                        annotation="Bán kính vòng brush khi giữ Ctrl (bỏ chọn Guide) hoặc Ctrl + Shift (chọn thêm Guide), tính bằng pixel\nCtrl + kéo chuột giữa (chỉ dời gốc) cũng dùng cỡ này\nKhi đang Grab: giữ Ctrl + B rồi kéo chuột trái sang ngang để đổi nhanh",
                        dragCommand=lambda v: logic.change_grab_select_radius(v),
                        changeCommand=lambda v: logic.change_grab_select_radius(v))
    cmds.floatSliderGrp('mt_grab_smooth', label='Smooth %       ', field=True, minValue=0.0, maxValue=100.0, precision=0, value=logic.get_guide_display_setting('grabSmooth'), columnWidth3=(85, 45, 150),
                        annotation="Mức làm mượt dáng khi đang Grab và giữ Shift + kéo chuột trái\n0: chỉ dàn CV cách đều, giữ dáng\nCàng cao càng mượt nhanh, tô lâu thì curve thẳng dần\nKhi đang Grab: giữ Shift rồi kéo chuột giữa lên, xuống để đổi nhanh",
                        dragCommand=lambda v: logic.change_grab_smooth(v),
                        changeCommand=lambda v: logic.change_grab_smooth(v))
    cmds.rowColumnLayout(numberOfColumns=2, columnWidth=[(1, btn_W), (2, btn_W)], columnSpacing=[(2, 6)])
    cmds.checkBox('mt_grab_keep_length', label="Giữ độ dài", value=bool(logic.get_guide_display_setting('grabKeepLength')),
                  annotation="Grab chỉ uốn Guide (Curve), không làm dài ra hay ngắn lại\nTắt: kéo được dài ra, gốc vẫn giữ trên Proxy (Shift + kéo để relax lại CV)",
                  changeCommand=lambda v: logic.set_grab_option('grabKeepLength', v))
    cmds.checkBox('mt_grab_collide', label="Không đâm vào Proxy", value=bool(logic.get_guide_display_setting('grabCollide')),
                  annotation="CV bị kéo chìm vào Proxy được đẩy ra ngoài bề mặt",
                  changeCommand=lambda v: logic.set_grab_option('grabCollide', v))
    cmds.setParent('..')
    cmds.text(label="Phím tắt mặc định (có thể gán lại phím tắt khác trong Hotkeys):\nAlt + 2 (Grab)\nAlt + 3 (Snap Cur2Prx)\nAlt + 4 (Snap cv[0]2Prx)", align="left", font="obliqueLabelFont")
    update_guide_mode_button()
    cmds.setParent('..')

    # ----------------------------------------
    # 3. Nhóm Flip Curves
    # ----------------------------------------
    flip_frame = cmds.frameLayout(label=" 3. Flip Curves Keep Form", collapsable=True, collapse=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=flip_frame, rowSpacing=6)
    cmds.text(
        label="Chọn Curve, bật các trục cần lật rồi nhấn Flip Keep Form.",
        align="left",
        font="boldLabelFont"
    )

    flip_axes = {"X": False, "Y": False, "Z": False}
    flip_axis_buttons = {}

    def toggle_flip_axis(axis):
        flip_axes[axis] = not flip_axes[axis]
        color = color01(118, 180, 255) if flip_axes[axis] else color01(128, 128, 128)
        cmds.button(flip_axis_buttons[axis], edit=True, bgc=color)

    def make_toggle_command(axis):
        # Dùng hàm tạo closure thay cho "lambda *args, axis=axis" vì Python 2.7 không hỗ trợ cú pháp đó.
        return lambda *args: toggle_flip_axis(axis)

    def run_flip_keep_form(*args):
        axes = [axis for axis in ("X", "Y", "Z") if flip_axes[axis]]
        logic.flip_keep_form(axes)

    def run_mirror(*args):
        axes = [axis for axis in ("X", "Y", "Z") if flip_axes[axis]]
        logic.mirror_curves(axes)

    cmds.rowColumnLayout(numberOfColumns=3, columnWidth=[(1, 109), (2, 109), (3, 109)], columnSpacing=[(2, 6), (3, 6)])
    for axis in ("X", "Y", "Z"):
        flip_axis_buttons[axis] = cmds.button(
            label=axis,
            h=btn_H,
            bgc=color01(128, 128, 128),
            command=make_toggle_command(axis)
        )
    cmds.setParent('..')
    # Hai nút Mirror (trái) và Flip Keep Form (phải) chia đôi bề rộng, dùng chung 3 nút trục X/Y/Z ở trên.
    flip_button_row = cmds.formLayout(height=btn_H)
    btn_flip = cmds.button(
        label="Flip Keep Form",
        h=btn_H,
        bgc=color01(238, 137, 38),
        command=run_flip_keep_form
    )
    btn_mirror = cmds.button(
        label="Mirror",
        h=btn_H,
        bgc=color01(57, 146, 255),
        annotation="Đẩy các CV của Curve sang vị trí đối xứng qua các trục đang bật",
        command=run_mirror
    )
    cmds.formLayout(
        flip_button_row,
        edit=True,
        attachForm=[(btn_mirror, "left", 0), (btn_mirror, "top", 0), (btn_mirror, "bottom", 0),
                    (btn_flip, "right", 0), (btn_flip, "top", 0), (btn_flip, "bottom", 0)],
        attachPosition=[(btn_mirror, "right", 3, 50), (btn_flip, "left", 3, 50)],
    )
    cmds.setParent('..')
    cmds.text(label=u"LƯU Ý:\nNút này được thiết kế để có thể lật một đường Curve theo trục nhưng\nvẫn cố gắng giữ lại hình dạng của đường Curve.\nNếu đã Set Proxy Mesh, đường Curve sau khi lật sẽ được điều chỉnh để\nkhông đâm vào Proxy Mesh.", align="left", font="obliqueLabelFont")
    cmds.setParent('..')

    # ----------------------------------------
    # 4. Nhóm Guides & Generation
    # ----------------------------------------
    guides_frame = cmds.frameLayout(label=" 4. Guides & Generation ", collapsable=True, collapse=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=guides_frame, rowSpacing=6)
    
    cmds.text(label="Sau khi Set Proxy, bấm Create Guide rồi click lên Proxy để cắm Guide", align="left", font="boldLabelFont")

    create_guide_btn = cmds.button(label="Create Guide", h=btn_H, annotation="Bấm rồi click lên bề mặt Proxy để cắm Guide\nKéo chuột để dời Guide, Ctrl+Click để xoá\nChuột phải: biến Curve đang chọn thành Guide (tắt Guide Mode ở mục Edit Curves để chọn được Curve thường)", command=lambda _: create_guide())
    cmds.popupMenu(button=3, parent=create_guide_btn)
    cmds.menuItem(label="Set Selected Curves as Guides", command=lambda _: set_guides())
    cmds.setParent('..', menu=True)

    cmds.separator(h=2, style='in')
    cmds.text(label="Tô Density Mask lên Proxy: trắng sinh nhiều, đen không sinh\nCurve sinh ra lấy dáng và độ dài theo các Guide gần nhất", align="left", font="boldLabelFont")

    cmds.rowColumnLayout(numberOfColumns=2, columnWidth=[(1, btn_W), (2, btn_W)], columnSpacing=[(2, 6)])
    cmds.button(label="Paint Mask", h=btn_H,
                annotation="Chọn Proxy và bật Paint Attributes Tool để tô Density Mask\nValue 1 (trắng): sinh nhiều Curve - Value 0 (đen): không sinh - giá trị giữa: sinh thưa\nCần đổi Value, Radius, Opacity, Flood thì mở Tool Settings (nhấp đúp icon tool trên Toolbox) - giữ B + kéo chuột để đổi cỡ bút",
                command=paint_density_mask)
    mask_btn = cmds.button(label="Mask Tools", h=btn_H,
                           annotation="Bấm để mở menu: Import Mask, Export Mask (ảnh greyscale theo UV), Fill trắng, Fill đen, Invert, Smooth, Delete Mask")
    build_mask_menu(mask_btn, 1)
    build_mask_menu(mask_btn, 3)
    cmds.setParent('..')

    cmds.intSliderGrp('mt_gen_count', label='Curve Count    ', field=True, minValue=10, maxValue=2000, fieldMinValue=1, fieldMaxValue=100000, value=logic.get_guide_display_setting('genCount'), step=1, columnWidth3=(85, 45, 150),
                      annotation="Tổng số Curve sinh ra mỗi lần bấm\nMask chỉ quy định chỗ dày chỗ thưa, không đổi tổng số",
                      changeCommand=lambda v: logic.set_generate_setting('genCount', v))
    cmds.floatSliderGrp('mt_gen_length_random', label='Length Random', field=True, minValue=0.0, maxValue=50.0, fieldMinValue=0.0, fieldMaxValue=90.0, precision=0, value=logic.get_guide_display_setting('genLengthRandom'), columnWidth3=(85, 45, 150),
                        annotation="Độ dài Curve thay đổi ngẫu nhiên +- bao nhiêu phần trăm so với độ dài nội suy từ Guide",
                        changeCommand=lambda v: logic.set_generate_setting('genLengthRandom', v))

    # GENERATE (xem thử, bấm lại thì thay) và APPLY (giữ hẳn, xoá Mask) chia 60/40 bề rộng
    generate_row = cmds.formLayout(height=32)
    btn_generate = cmds.button(label="GENERATE CURVES", h=32,
                               annotation="Sinh Curve xem thử trên Proxy theo Density Mask, dáng và độ dài nội suy từ các Guide gần nhất\nGốc Curve rải đều, chỗ Mask trắng dày, chỗ xám thưa, chỗ đen không có\nBấm lại (sau khi tô Mask hay đổi thông số) thì Curve xem thử cũ được thay, không sinh chồng\nChỉnh Guide thì Curve đổi theo ngay, không cần Generate lại\nĐang chọn Face trên Proxy thì chỉ sinh trên các Face đó\nSố CV mỗi Curve theo ô CVs ở mục Edit Curves\nLượn sóng, xoắn lò xo theo các ô Wave & Curl ở mục Groom Modifiers\nBấm Esc để dừng giữa chừng\nChuột phải: Rebind, gắn Curve đã sinh với các Guide hiện có (sau khi thêm, dời gốc hoặc xoá Guide)",
                               command=generate_curves)
    cmds.popupMenu(button=3, parent=btn_generate)
    cmds.menuItem(label="Rebind Curves to Guides (gắn lại với Guide hiện có)",
                  annotation="Guide thêm sau khi Generate chưa ảnh hưởng tới Curve: bấm để gắn lại\nĐang chọn Curve Generate thì chỉ gắn lại các Curve đó, không chọn thì mọi Curve Generate\nCurve ở xa Guide mới giữ nguyên dáng, phần chỉnh tay được giữ",
                  command=rebind_generated_curves)
    cmds.setParent('..', menu=True)
    btn_apply = cmds.button(label="APPLY", h=32,
                            annotation="Giữ hẳn các Curve đang xem thử (group GeneratedHair_GRP) và xoá Density Mask\nLần Generate sau là lần mới, cần tô Mask lại\nCurve đã Apply vẫn đổi theo Guide; dời CV của từng Curve (tắt Guide Mode) thì phần chỉnh tay được giữ\nDelete History trên Curve để tách hẳn Curve khỏi Guide\nChuột phải: xoá Curve đang xem thử",
                            command=apply_generated_curves)
    cmds.popupMenu(button=3, parent=btn_apply)
    cmds.menuItem(label="Discard Preview (xoá Curve đang xem thử, giữ Mask)", command=discard_generated_curves)
    cmds.setParent('..', menu=True)
    cmds.formLayout(
        generate_row,
        edit=True,
        attachForm=[(btn_generate, "left", 0), (btn_generate, "top", 0), (btn_generate, "bottom", 0),
                    (btn_apply, "right", 0), (btn_apply, "top", 0), (btn_apply, "bottom", 0)],
        attachPosition=[(btn_generate, "right", 3, 62), (btn_apply, "left", 3, 62)],
    )
    cmds.setParent('..')
    cmds.setParent('..')

    # ----------------------------------------
    # 5. Nhóm Groom Modifiers
    # ----------------------------------------
    modifiers_frame = cmds.frameLayout(label=" 5. Groom Modifiers ", collapsable=True, collapse=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=modifiers_frame, rowSpacing=6)
    cmds.text(label="Wave & Curl: lượn sóng, xoắn lò xo cho Curve đang chọn\n(Guide, Curve thường, Curve Generate, Curve của GS)", align="left", font="boldLabelFont")
    style_note = "\nĐổi mọi Curve đang chọn: Guide, Curve thường, Curve Generate, Curve hoặc card của GS CurveTools\nCard của mục Card Layers thì đổi Curve gốc, mọi lớp card chạy theo\nKhông chọn: đổi mọi Curve Generate trong scene\nCurve mới Generate luôn thẳng (các ô về 0), cần thì kéo ô sau\nKéo ô về 0 thì Curve về lại dáng cũ\nBật sóng, xoắn thì số CV mỗi Curve tự tăng cho đủ mịn khi thả chuột (không tự giảm lại)"
    style_slider('mt_style_wave_amp', 'styleWaveAmp', 'Wave Amp       ', 0.0, 2.0, 1000.0, 2,
                 "Biên độ lượn sóng (đơn vị scene), 0 là tắt\nSóng lượn sang ngang, song song bề mặt Proxy" + style_note)
    style_slider('mt_style_wave_count', 'styleWaveCount', 'Wave Count     ', 0.0, 10.0, 100.0, 1,
                 "Số sóng trên cả sợi, từ gốc tới ngọn\nCần cả Wave Amp và Wave Count lớn hơn 0 mới có sóng" + style_note)
    style_slider('mt_style_curl_radius', 'styleCurlRadius', 'Curl Radius    ', 0.0, 2.0, 1000.0, 2,
                 "Bán kính xoắn lò xo quanh đường flow của Curve (đơn vị scene), 0 là tắt\nDùng chung được với sóng" + style_note)
    style_slider('mt_style_curl_turns', 'styleCurlTurns', 'Curl Turns     ', 0.0, 15.0, 100.0, 1,
                 "Số vòng xoắn trên cả sợi, từ gốc tới ngọn\nCần cả Curl Radius và Curl Turns lớn hơn 0 mới có xoắn" + style_note)
    style_slider('mt_style_random', 'styleRandom', 'Random %       ', 0.0, 100.0, 100.0, 0,
                 "Mỗi Curve lệch pha, biên độ, tần số và hướng sóng khác nhau một chút cho tự nhiên\n0: mọi Curve lượn giống hệt nhau" + style_note)
    style_slider('mt_style_root_fade', 'styleRootFade', 'Root Fade %    ', 0.0, 50.0, 100.0, 0,
                 "Đoạn gốc (phần trăm độ dài sợi) sóng tăng dần từ 0, để chân tóc không bị lệch khỏi gốc" + style_note)
    cmds.checkBox('mt_style_keep_length', label="Giữ độ dài sợi khi có sóng, xoắn", value=bool(logic.get_guide_display_setting('styleKeepLength')),
                  annotation="Bật: sợi co lại theo trục để giữ độ dài thật (xoăn nhiều thì ngắn lại, giống tóc thật)\nTắt: trục giữ nguyên độ dài, sợi thật dài hơn" + style_note,
                  changeCommand=lambda v: logic.curve_style_change('styleKeepLength', int(bool(v))))

    cmds.separator(h=2, style='in')
    cmds.text(label="Clump: chụm Curve đang chọn thành lọn theo Guide gần nhất\n(không có Guide thì chụm vào Curve ở giữa)", align="left", font="boldLabelFont")
    style_slider('mt_style_clump', 'styleClump', 'Clump %        ', 0.0, 100.0, 100.0, 0,
                 "Mức chụm: 0 là tắt, 100 là ngọn các Curve chụm sát vào đường tâm lọn\nGốc đứng yên, càng gần ngọn càng sát\nChụm trước rồi mới cộng sóng, xoắn\nCurve đã có lọn thì kéo lại vẫn ở lọn cũ, muốn chia lọn lại thì đổi Clump Count" + style_note)
    style_int_slider('mt_style_clump_count', 'styleClumpCount', 'Clump Count    ', 1, 10, 50,
                     "Số lọn của mỗi nhóm Curve (các Curve cùng Guide gần nhất)\n1: cả nhóm chụm vào Guide (không có Guide thì vào Curve ở giữa nhóm)\n2, 3...: nhóm chia thành từng ấy lọn đều nhau, mỗi lọn chụm vào một Curve ở giữa lọn\nĐang chọn Guide: các Guide chụm với nhau" + style_note)

    cmds.separator(h=2, style='in')
    cmds.text(label="Có thể chọn các đường Curve để phân bố lại cho đồng đều\n(LƯU Ý: Nên chọn từng vùng nhỏ để tốc độ xử lý được trơn tru!!!)", align="left", font="boldLabelFont")
    cmds.button(label="Distribute / Relax Curves", h=btn_H, annotation="Phân bố lại khoảng cách các đường Curve cho đồng đều\nNhận Guide, Curve thường, Curve Generate, Curve hoặc card của GS CurveTools", command=lambda _: distribute_curves(iterations=15))
    
    cmds.separator(h=2, style='in')
    
    # Khối Randomize - Bọc trong rowLayout tự co giãn
    cmds.text(label="Nếu muốn các đường Curve xoay và xê dịch 1 chút cho ngẫu nhiên\nHãy sử dụng Random Transform", align="left", font="boldLabelFont")
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.button(label="Random Transform\n(Rot and Move)", w=130, h=52,annotation="Ngẫu nhiên xoay và dịch chuyển các đường Curve 1 khoảng nhỏ\nNhận Guide, Curve thường, Curve Generate, Curve hoặc card của GS CurveTools", command=lambda _: randomize_curves(cmds.floatSliderGrp('mt_hair_rand_rot', q=True, v=True), cmds.floatSliderGrp('mt_hair_rand_move', q=True, v=True)))
    
    cmds.columnLayout(adjustableColumn=True, rowSpacing=2)
    cmds.floatSliderGrp('mt_hair_rand_rot', label='Rotation ', field=True, minValue=0.0, maxValue=2.0, value=0.3, step=0.1, columnWidth3=(80, 45, 70))
    cmds.floatSliderGrp('mt_hair_rand_move', label='Position ', field=True, minValue=0.0, maxValue=2.0, value=0.1, step=0.05, columnWidth3=(80, 45, 70))
    cmds.setParent('..')
    cmds.setParent('..')
    # Khối Align - Bọc trong rowLayout tự co giãn
    cmds.separator(h=2, style='in')
    cmds.text(label="Nếu muốn các đường Curve xoay lại hướng theo Guide\nHãy sử dụng Align To Guide", align="left", font="boldLabelFont")
    cmds.checkBox('mt_hair_match', label="Deform to Guide Shape",annotation="Bật: uốn hướng chính (trục) của Curve theo dáng Guide, giữ nguyên sóng, xoắn của Curve\nTắt: chỉ xoay cả Curve quanh gốc cho cùng hướng Guide, giữ nguyên dáng", value=True)
    cmds.checkBox('mt_hair_pres_len', label="Preserve Hair Length",annotation="Tuỳ chọn giữ cố định chiều dài của đường Curve", value=False)
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.button(label="Align To Guides", w=130, h=52,annotation="Định hướng lại các Curve đang chọn theo các Guide gần nhất\nChỉ đổi hướng chính của Curve, sóng và xoắn lò xo được giữ\nNhận Curve thường, Curve Generate, Curve hoặc card của GS CurveTools\nĐang chọn Guide thì Guide đó căn theo các Guide không chọn\nCả lần bấm là một bước undo", command=lambda _: align_and_deform_curves(cmds.checkBox('mt_hair_match', q=True, v=True), cmds.checkBox('mt_hair_pres_len', q=True, v=True), cmds.floatSliderGrp('mt_hair_blend', q=True, v=True), cmds.floatSliderGrp('mt_hair_lift', q=True, v=True)))
    cmds.columnLayout(adjustableColumn=True, rowSpacing=2)
    cmds.floatSliderGrp('mt_hair_blend', label='Blend Falloff  ', field=True, minValue=1.0, maxValue=5.0, value=2.0, columnWidth3=(80, 45, 70))
    cmds.floatSliderGrp('mt_hair_lift', label='Min Lift Angle', field=True, minValue=0.0, maxValue=90.0, value=15.0, columnWidth3=(80, 45, 70))
    
    cmds.setParent('..')
    
    # ----------------------------------------
    # 6. Nhóm Fit To Hair Block: căn chỉnh Curve theo khối tóc mẫu
    # ----------------------------------------
    hair_fit_ui.build(column_main, label=" 6. Fit To Hair Block ")

    # ----------------------------------------
    # 7. Nhóm Card Layers: card GS CurveTools nhiều lớp bám Curve
    # ----------------------------------------
    hair_card_ui.build(column_main, label=" 7. Card Layers ")

    # ----------------------------------------
    # 8. Nhóm Display: màu, độ dày, chấm CV của Guide và Curve thường
    # Chỉ cần chỉnh một lần nên đặt cuối cửa sổ, thu gọn sẵn, sau này thêm thiết lập hiển thị khác vào đây
    # ----------------------------------------
    display_frame = cmds.frameLayout(label=" 8. Display ", collapsable=True, collapse=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=display_frame, rowSpacing=6)

    # Hiển thị Guide (lưu bằng optionVar, giữ qua các lần mở Maya)
    cmds.text(label="Guide", align="left", font="boldLabelFont")
    cmds.colorSliderGrp('mt_guide_color', label='Guide Color    ', rgb=logic.get_guide_display_setting('guideColor'), columnWidth3=(85, 45, 150),
                        annotation="Màu đường Guide, áp lên mọi Guide trong scene",
                        dragCommand=apply_guide_color,
                        changeCommand=apply_guide_color)
    cmds.floatSliderGrp('mt_guide_width', label='Guide Width    ', field=True, minValue=1.0, maxValue=10.0, fieldMaxValue=50.0, precision=1, value=logic.get_guide_display_setting('width'), columnWidth3=(85, 45, 150),
                        annotation="Độ dày đường Guide, áp lên mọi Guide trong scene",
                        dragCommand=lambda v: logic.change_guide_width(v),
                        changeCommand=lambda v: logic.change_guide_width(v))
    cmds.checkBox('mt_guide_show_dots', label="Hiện chấm CV to khi chỉnh CV của Guide", value=bool(logic.get_guide_display_setting('showDots')),
                  annotation="Chuyển Guide sang Control Vertex (chuột phải hoặc F8) thì mọi CV hiện chấm to\nCV đang chọn đổi sang màu Selected CV\nChọn cả đường Guide ở chế độ Object thì không hiện",
                  changeCommand=toggle_guide_dots)
    cmds.floatSliderGrp('mt_guide_dot', label='CV Dot Size    ', field=True, minValue=2.0, maxValue=30.0, fieldMaxValue=100.0, precision=0, value=logic.get_guide_display_setting('dotSize'), columnWidth3=(85, 45, 150),
                        annotation="Cỡ chấm CV, tính bằng pixel",
                        dragCommand=lambda v: logic.change_guide_dot_size(v),
                        changeCommand=lambda v: logic.change_guide_dot_size(v))
    cmds.colorSliderGrp('mt_guide_dot_color', label='CV Color       ', rgb=logic.get_guide_display_setting('dotColor'), columnWidth3=(85, 45, 150),
                        annotation="Màu chấm của CV chưa chọn",
                        dragCommand=apply_guide_dot_color,
                        changeCommand=apply_guide_dot_color)
    cmds.colorSliderGrp('mt_guide_dot_sel_color', label='Selected CV    ', rgb=logic.get_guide_display_setting('dotSelColor'), columnWidth3=(85, 45, 150),
                        annotation="Màu chấm của CV đang chọn",
                        dragCommand=apply_guide_dot_sel_color,
                        changeCommand=apply_guide_dot_sel_color)

    # Hiển thị Curve thường (không phải Guide), lưu bằng optionVar
    cmds.separator(h=2, style='in')
    cmds.text(label="Curve thường (Curve Generate, Curve vẽ tay)", align="left", font="boldLabelFont")
    cmds.checkBox('mt_curve_style', label="Áp màu và độ dày cho Curve thường", value=bool(logic.get_guide_display_setting('curveStyle')),
                  annotation="Bật: mọi Curve thường trong scene dùng Curve Color và Curve Width bên dưới\nTắt: trả Curve về màu và độ dày mặc định của Maya",
                  changeCommand=toggle_curve_style)
    cmds.colorSliderGrp('mt_curve_color', label='Curve Color    ', rgb=logic.get_guide_display_setting('curveColor'), columnWidth3=(85, 45, 150),
                        annotation="Màu đường Curve thường, áp lên mọi Curve thường trong scene\n(Guide Mode ON thì Curve thường bị khoá, hiện màu xám)",
                        changeCommand=apply_curve_color)
    cmds.floatSliderGrp('mt_curve_width', label='Curve Width    ', field=True, minValue=1.0, maxValue=10.0, fieldMaxValue=50.0, precision=1, value=logic.get_guide_display_setting('curveWidth'), columnWidth3=(85, 45, 150),
                        annotation="Độ dày đường Curve thường, áp lên mọi Curve thường trong scene",
                        changeCommand=lambda v: logic.change_curve_width(v))
    cmds.checkBox('mt_curve_show_dots', label="Hiện chấm CV to khi chỉnh CV của Curve", value=bool(logic.get_guide_display_setting('curveShowDots')),
                  annotation="Chuyển Curve sang Control Vertex (chuột phải hoặc F8) thì mọi CV hiện chấm to\nCV đang chọn đổi sang màu Selected CV\nChọn cả đường Curve ở chế độ Object thì không hiện",
                  changeCommand=toggle_curve_dots)
    cmds.floatSliderGrp('mt_curve_dot', label='CV Dot Size    ', field=True, minValue=2.0, maxValue=30.0, fieldMaxValue=100.0, precision=0, value=logic.get_guide_display_setting('curveDotSize'), columnWidth3=(85, 45, 150),
                        annotation="Cỡ chấm CV của Curve thường, tính bằng pixel",
                        dragCommand=lambda v: logic.change_curve_dot_setting('curveDotSize', v),
                        changeCommand=lambda v: logic.change_curve_dot_setting('curveDotSize', v))
    cmds.colorSliderGrp('mt_curve_dot_color', label='CV Color       ', rgb=logic.get_guide_display_setting('curveDotColor'), columnWidth3=(85, 45, 150),
                        annotation="Màu chấm của CV chưa chọn (Curve thường)",
                        dragCommand=lambda *_: apply_curve_dot_color('curveDotColor', 'mt_curve_dot_color'),
                        changeCommand=lambda *_: apply_curve_dot_color('curveDotColor', 'mt_curve_dot_color'))
    cmds.colorSliderGrp('mt_curve_dot_sel_color', label='Selected CV    ', rgb=logic.get_guide_display_setting('curveDotSelColor'), columnWidth3=(85, 45, 150),
                        annotation="Màu chấm của CV đang chọn (Curve thường)",
                        dragCommand=lambda *_: apply_curve_dot_color('curveDotSelColor', 'mt_curve_dot_sel_color'),
                        changeCommand=lambda *_: apply_curve_dot_color('curveDotSelColor', 'mt_curve_dot_sel_color'))
    update_guide_dot_controls()
    update_curve_display_controls()
    cmds.setParent('..')

    # Chọn curve (hoặc undo/redo) thì slider CVs hiện số CV của curve đó
    cmds.scriptJob(event=("SelectionChanged", refresh_guide_cvs_slider), parent=window)
    # Chọn Curve thì ô sóng, xoắn hiện thông số của Curve đó
    cmds.scriptJob(event=("SelectionChanged", refresh_style_controls), parent=window)
    # Undo/redo: chờ guide_display bật lại chế độ Control Vertex xong rồi mới đọc số CV
    for event in ("Undo", "Redo"):
        cmds.scriptJob(event=(event, lambda: cmds.evalDeferred(refresh_guide_cvs_slider)), parent=window)
        cmds.scriptJob(event=(event, lambda: cmds.evalDeferred(refresh_style_controls)), parent=window)
        cmds.scriptJob(event=(event, lambda: cmds.evalDeferred(hair_fit_ui.refresh)), parent=window)

    # Mở scene khác thì ô tên mẫu của Card Layers, các ô của Fit To Hair Block đọc lại theo scene
    for event in ("SceneOpened", "NewSceneOpened"):
        cmds.scriptJob(event=(event, hair_card_ui.scene_changed), parent=window)
        cmds.scriptJob(event=(event, hair_fit_ui.scene_changed), parent=window)

    # Mở, thu gọn mục nào thì cửa sổ đo lại bề ngang
    for frame in cmds.lsUI(type='frameLayout', long=True) or []:
        if frame.startswith(win_name + '|'):
            cmds.frameLayout(frame, edit=True, expandCommand=_fit_window_later, collapseCommand=_fit_window_later)

    cmds.showWindow(window)
    fit_window(fix_min_height=True)
    update_proxy_ui_display()
    logic.start_guide_display()