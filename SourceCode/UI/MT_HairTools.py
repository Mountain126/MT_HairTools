# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import os
import sys
import maya.cmds as cmds

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from SourceCode.Logic import hair_tools_logic as logic
if sys.version_info[0] < 3:
    reload(logic)
else:
    __import__('importlib').reload(logic)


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
    """Nút chế độ Guide: hiện trạng thái bật/tắt bằng chữ và màu."""
    if not cmds.button('mt_guide_mode_btn', exists=True):
        return
    if logic.guide_edit_mode():
        cmds.button('mt_guide_mode_btn', edit=True, label="Guide Mode: ON", bgc=color01(70, 160, 90))
    else:
        cmds.button('mt_guide_mode_btn', edit=True, label="Guide Mode: OFF", bgc=color01(93, 93, 93))

def toggle_guide_mode(*args):
    logic.set_guide_edit_mode(not logic.guide_edit_mode())
    update_guide_mode_button()

def refresh_guide_cvs_slider(*args):
    """Đưa slider Guide CVs về số CV của Guide đang chọn."""
    if not cmds.intSliderGrp('mt_guide_cvs', exists=True):
        return
    try:
        count = logic.selected_guide_cv_count()
    except Exception:
        return
    if count:
        cmds.intSliderGrp('mt_guide_cvs', edit=True, value=count)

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

def clear_guides(*args, **kwargs):
    return logic.clear_guides(*args, **kwargs)

def distribute_curves(*args, **kwargs):
    return logic.distribute_curves(*args, **kwargs)

def randomize_curves(*args, **kwargs):
    return logic.randomize_curves(*args, **kwargs)

def random_flip_uv(*args, **kwargs):
    return logic.random_flip_uv(*args, **kwargs)

def generate_curves(*args, **kwargs):
    return logic.generate_curves(*args, **kwargs)

def align_and_deform_curves(*args, **kwargs):
    return logic.align_and_deform_curves(*args, **kwargs)

def color01(r, g, b):
    return (r/255.0, g/255.0, b/255.0)

# Kích thước cố định khít với UI (không dùng scrollLayout)
winWidth = 380 
winHeight = 730 
btn_H = 26
btn_W = 168 # Kích thước chính xác cho 2 nút đứng cạnh nhau trong cửa sổ 380px

def show_ui():
    win_name = "MTHairToolsUI"
    if cmds.window(win_name, exists=True): 
        cmds.deleteUI(win_name)
        
    window = cmds.window(win_name, title="MT Hair Tools", widthHeight=(winWidth, winHeight), sizeable=True)
    
    # Căn lề padding hai bên cực kỳ sạch sẽ
    column_main = cmds.columnLayout(adjustableColumn=True, columnAttach=('both', 8), rowSpacing=6)
    
    cmds.separator(height=5, style='none')
    
    # ----------------------------------------
    # 1. Nhóm Proxy Mesh Tools
    # ----------------------------------------
    proxy_frame = cmds.frameLayout(label=" 1. Proxy Mesh ", collapsable=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=proxy_frame, rowSpacing=6)
    
    cmds.text(label="Đầu tiên hãy chọn 1 Object và Set Proxy Mesh\n(LƯU Ý: Object cần phải được Freeze Transform trước!!!)", align="center", font="boldLabelFont")
    
    # Giải pháp linh hoạt không đè: Nút có width cứng, TextField tự co giãn
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2, columnAlign=(1, 'center'))
    cmds.button(label="Set Proxy Mesh", w=130, h=btn_H,bgc=color01(238, 137, 38), annotation="Chỉ cần chọn Set Proxy 1 lần và Save File\nLần sau mở lại Maya không cần chọn lại nữa",command=lambda _: set_proxy())
    cmds.textField("mt_proxy_textfield", editable=False, text="", h=btn_H)
    cmds.setParent('..')
    cmds.button(label="Clear Proxy Mesh", h=btn_H, annotation="Loại bỏ mesh Proxy",command=lambda _: clear_proxy())
    cmds.setParent('..')

    cmds.separator(h=2, style='in')
    cmds.text(label="Sau khi đã chọn Mesh Proxy\nCó thể thực hiện Snap Curve theo bề mặt Proxy", align="left", font="boldLabelFont") 
    # Hai nút chia đôi chính xác
    cmds.rowColumnLayout(numberOfColumns=2, columnWidth=[(1, btn_W), (2, btn_W)], columnSpacing=[(2, 6)])
    cmds.button(label="Snap Cur2Prx", h=btn_H,annotation="Snap cả đường Curve", command=lambda _: snap_curve())
    cmds.button(label="Snap cv[0]2Prx", h=btn_H, annotation="Chỉ Snap điểm gốc của Curve", command=lambda _: snap_cv0())
    cmds.setParent('..')
    
    cmds.text(label="Phím tắt mặc định (có thể gán lại phím tắt khác trong Hotkeys):\nAlt + 3 (Snap Cur2Prx)\nAlt + 4 (Snap cv[0]2Prx)", align="left", font="obliqueLabelFont")
    cmds.setParent('..')
    
    # ----------------------------------------
    # 2. Nhóm Flip Curves
    # ----------------------------------------
    flip_frame = cmds.frameLayout(label=" 2. Flip Curves Keep Form", collapsable=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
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
    # 3. Nhóm Guides & Generation
    # ----------------------------------------
    guides_frame = cmds.frameLayout(label=" 3. Guides & Generation ", collapsable=True, collapse=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=guides_frame, rowSpacing=6)
    
    cmds.text(label="Sau khi Set Proxy, bấm Create Guide rồi click lên Proxy để cắm Guide", align="left", font="boldLabelFont")

    cmds.intSliderGrp('mt_guide_cvs', label='Guide CVs      ', field=True, minValue=4, maxValue=20, fieldMinValue=4, fieldMaxValue=100, value=5, step=1, columnWidth3=(85, 45, 150),
                      annotation="Không chọn Guide: số CV của Guide sẽ cắm mới\nĐang chọn Guide: kéo để rebuild Guide ngay",
                      dragCommand=lambda v: logic.rebuild_guides_drag(v),
                      changeCommand=lambda v: logic.rebuild_guides_change(v))
    
    cmds.rowColumnLayout(numberOfColumns=3, columnWidth=[(1, 109), (2, 109), (3, 109)], columnSpacing=[(2, 6), (3, 6)])
    create_guide_btn = cmds.button(label="Create Guide", h=btn_H, bgc=color01(238, 137, 38), annotation="Bấm rồi click lên bề mặt Proxy để cắm Guide\nKéo chuột để dời Guide, Ctrl+Click để xoá\nChuột phải: biến Curve đang chọn thành Guide", command=lambda _: create_guide())
    cmds.popupMenu(button=3, parent=create_guide_btn)
    cmds.menuItem(label="Set Selected Curves as Guides", command=lambda _: set_guides())
    cmds.setParent('..', menu=True)
    cmds.button(label="Grab Guide", h=btn_H, bgc=color01(57, 146, 255),
                annotation="Uốn dáng Guide bằng brush (giống Grab của Sculpt)\nKéo chuột trái: CV trong vòng brush đi theo con trỏ, gốc Guide giữ nguyên trên Proxy\nGiữ B + kéo chuột trái sang ngang: đổi cỡ brush\nQ: thoát",
                command=lambda _: grab_guide())
    guide_mode_btn = cmds.button('mt_guide_mode_btn', label="Guide Mode: ON", h=btn_H,
                                 annotation="Bật: chọn và chỉnh được Guide\nTắt: Guide chuyển màu xám, không chọn hay chỉnh được, tránh chọn nhầm\nChuột phải: Clear Guides (bỏ thẻ Guide của mọi Guide)",
                                 command=toggle_guide_mode)
    cmds.popupMenu(button=3, parent=guide_mode_btn)
    cmds.menuItem(label="Clear Guides (bỏ thẻ Guide của mọi Guide)", command=lambda _: clear_guides())
    cmds.setParent('..')
    cmds.text(label="Create Guide: click cắm Guide - kéo: dời Guide - Ctrl+Click: xoá\nGrab Guide: kéo để uốn Guide - giữ B + kéo ngang: cỡ brush\nQ: thoát", align="left", font="obliqueLabelFont")

    # Thiết lập của Grab Guide (lưu bằng optionVar)
    cmds.floatSliderGrp('mt_grab_radius', label='Grab Radius    ', field=True, minValue=10.0, maxValue=300.0, fieldMinValue=5.0, fieldMaxValue=1000.0, precision=0, value=logic.get_guide_display_setting('grabRadius'), columnWidth3=(85, 45, 150),
                        annotation="Bán kính vòng brush của Grab Guide (pixel)\nKhi đang Grab: giữ B rồi kéo chuột trái sang ngang để đổi nhanh",
                        dragCommand=lambda v: logic.change_grab_radius(v),
                        changeCommand=lambda v: logic.change_grab_radius(v))
    cmds.rowColumnLayout(numberOfColumns=2, columnWidth=[(1, btn_W), (2, btn_W)], columnSpacing=[(2, 6)])
    cmds.checkBox('mt_grab_keep_length', label="Giữ độ dài Guide", value=bool(logic.get_guide_display_setting('grabKeepLength')),
                  annotation="Grab Guide chỉ uốn Guide, không làm Guide dài ra hay ngắn lại",
                  changeCommand=lambda v: logic.set_grab_option('grabKeepLength', v))
    cmds.checkBox('mt_grab_collide', label="Không đâm vào Proxy", value=bool(logic.get_guide_display_setting('grabCollide')),
                  annotation="CV bị kéo chìm vào Proxy được đẩy ra ngoài bề mặt",
                  changeCommand=lambda v: logic.set_grab_option('grabCollide', v))
    cmds.setParent('..')

    # Hiển thị Guide: màu, độ đậm đường và chấm CV (lưu bằng optionVar, giữ qua các lần mở Maya)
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
    update_guide_dot_controls()
    update_guide_mode_button()
    
    cmds.separator(h=2, style='in')
    cmds.text(label="Chọn các mặt (Faces) trên Mesh Proxy để tạo Curve\nCác đường Curve sinh ra sẽ định hướng theo Guide", align="left", font="boldLabelFont")
    
    # Đã đổi sang 2 dòng Slider và căn lề (85, 45, 150) cho thẳng hàng với các slider bên dưới
    cmds.intSliderGrp('mt_hair_count', label='Curve Count    ', field=True, minValue=10, maxValue=1000, value=100, step=1, columnWidth3=(85, 45, 150))
    cmds.floatSliderGrp('mt_hair_len', label='Curve Length   ', field=True, minValue=0.1, maxValue=50.0, value=10.0, step=0.1, columnWidth3=(85, 45, 150))

    # Nút bấm đã được cập nhật logic lấy giá trị v=True để phù hợp với SliderGrp
    cmds.button(label="GENERATE CURVES", h=32,annotation="Tạo các đường Curve từ mặt được chọn\nCác đường Curve sẽ đi theo hướng của Guide", bgc=color01(57, 146, 255), command=lambda _: generate_curves(cmds.intSliderGrp('mt_hair_count', q=True, v=True), cmds.floatSliderGrp('mt_hair_len', q=True, v=True), 6))
    cmds.setParent('..')
    
    # ----------------------------------------
    # 4. Nhóm Groom Modifiers
    # ----------------------------------------
    modifiers_frame = cmds.frameLayout(label=" 4. Groom Modifiers ", collapsable=True, collapse=True, parent=column_main, bgc=color01(33, 41, 84), font="boldLabelFont", marginHeight=6, marginWidth=6)
    cmds.columnLayout(adjustableColumn=True, parent=modifiers_frame, rowSpacing=6)
    cmds.text(label="Có thể chọn các đường Curve để phân bố lại cho đồng đều\n(LƯU Ý: Nên chọn từng vùng nhỏ để tốc độ xử lý được trơn tru!!!)", align="left", font="boldLabelFont")
    cmds.button(label="Distribute / Relax Curves", h=btn_H, annotation="Phân bố lại khoảng cách\ncác đường curve đồng đều", command=lambda _: distribute_curves(iterations=15))
    
    cmds.separator(h=2, style='in')
    
    # Khối Randomize - Bọc trong rowLayout tự co giãn
    cmds.text(label="Đảo UV ngẫu nhiên của các thẻ tóc đang có UV giống nhau\nHãy quét chọn Curve, sau đó dùng Random Flip UV", align="left", font="boldLabelFont")
    cmds.button(label="Random Flip UV", h=btn_H,annotation="Đảo UV ngẫu nhiên của các\nthẻ tóc được chọn", command=lambda _: random_flip_uv())
    cmds.text(label="Nếu muốn các đường Curve xoay và xê dịch 1 chút cho ngẫu nhiên\nHãy sử dụng Random Transform", align="left", font="boldLabelFont")
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.button(label="Random Transform\n(Rot and Move)", w=130, h=52,annotation="Ngẫu nhiên xoay và dịch chuyển\ncác đường Curve 1 khoảng nhỏ", command=lambda _: randomize_curves(cmds.floatSliderGrp('mt_hair_rand_rot', q=True, v=True), cmds.floatSliderGrp('mt_hair_rand_move', q=True, v=True)))
    
    cmds.columnLayout(adjustableColumn=True, rowSpacing=2)
    cmds.floatSliderGrp('mt_hair_rand_rot', label='Rotation ', field=True, minValue=0.0, maxValue=2.0, value=0.3, step=0.1, columnWidth3=(80, 45, 70))
    cmds.floatSliderGrp('mt_hair_rand_move', label='Position ', field=True, minValue=0.0, maxValue=2.0, value=0.1, step=0.05, columnWidth3=(80, 45, 70))
    cmds.setParent('..')
    cmds.setParent('..')
    # Khối Align - Bọc trong rowLayout tự co giãn
    cmds.separator(h=2, style='in')
    cmds.text(label="Nếu muốn các đường Curve xoay lại hướng theo Guide\nHãy sử dụng Align To Guide", align="left", font="boldLabelFont")
    cmds.checkBox('mt_hair_match', label="Deform to Guide Shape",annotation="Tuỳ chọn bẻ hình dáng của đường Curve theo Guide", value=True)
    cmds.checkBox('mt_hair_pres_len', label="Preserve Hair Length",annotation="Tuỳ chọn giữ cố định chiều dài của đường Curve", value=False)
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.button(label="Align To Guides", w=130, h=52,annotation="Định hướng lại các đường Curve\ntheo các đường Guide", command=lambda _: align_and_deform_curves(cmds.checkBox('mt_hair_match', q=True, v=True), cmds.checkBox('mt_hair_pres_len', q=True, v=True), cmds.floatSliderGrp('mt_hair_blend', q=True, v=True), cmds.floatSliderGrp('mt_hair_lift', q=True, v=True)))
    cmds.columnLayout(adjustableColumn=True, rowSpacing=2)
    cmds.floatSliderGrp('mt_hair_blend', label='Blend Falloff  ', field=True, minValue=1.0, maxValue=5.0, value=2.0, columnWidth3=(80, 45, 70))
    cmds.floatSliderGrp('mt_hair_lift', label='Min Lift Angle', field=True, minValue=0.0, maxValue=90.0, value=15.0, columnWidth3=(80, 45, 70))
    
    cmds.setParent('..')
    
    # Chọn Guide (hoặc undo/redo) thì slider Guide CVs hiện số CV của Guide đó
    cmds.scriptJob(event=("SelectionChanged", refresh_guide_cvs_slider), parent=window)
    # Undo/redo: chờ guide_display bật lại chế độ Control Vertex xong rồi mới đọc số CV
    for event in ("Undo", "Redo"):
        cmds.scriptJob(event=(event, lambda: cmds.evalDeferred(refresh_guide_cvs_slider)), parent=window)

    cmds.showWindow(window)
    update_proxy_ui_display()
    logic.start_guide_display()