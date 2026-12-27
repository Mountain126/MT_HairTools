# -*- coding: utf-8 -*-
"""Bộ cài MT_HairTools: kéo thả file này vào viewport của Maya.

Bộ cài chép cả thư mục tool vào thư mục scripts của bản Maya đang chạy, rồi tạo
nút shelf và phím tắt gọi qua launcher.py. Các lệnh không chứa đường dẫn nào nên
tool chạy được trên mọi máy, mọi ổ đĩa, kể cả khi Documents nằm trong OneDrive.
"""
from __future__ import unicode_literals

import os
import sys
import time
import shutil
import importlib

import maya.cmds as cmds
import maya.mel as mel

# Tên thư mục đích trong scripts, cũng là tên package dùng trong lệnh shelf.
# Cố định tên này vì thư mục nguồn có thể bị đổi tên khi giải nén từ GitHub
# (ví dụ "MT_HairTools-main"), tên đó không import được.
TOOL = 'MT_HairTools'

try:
    SOURCE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    SOURCE_DIR = os.path.join(cmds.internalVar(userScriptDir=True), TOOL)

HAIR_ANNOTATION = "MT Hair Grooming Tools"
REPLACE_ANNOTATION = "MT Replace Mesh Tool"

HOTKEY_SET_NAME = "MT_HairTools_Hotkeys"

# Những mục tool cần để chạy: bộ cài chỉ chép đúng các mục này, thứ khác trong thư mục
# (scene thử, ghi chú, công cụ cho người viết code...) thì bỏ qua. Tools/MakePackage đọc
# hai danh sách này để đóng gói file zip, nên chỉ ghi chuỗi thường, không ghi biểu thức.
COPY_ITEMS = ('__init__.py', 'launcher.py', 'install_MT_HairTools.py', 'README.md',
              'icons', 'SourceCode')
# File rác nằm bên trong các mục trên
COPY_IGNORE = ('__pycache__', '*.pyc', 'desktop.ini', 'Thumbs.db')
# Thiếu một trong các mục này thì tool không chạy được
REQUIRED_ITEMS = ('__init__.py', 'launcher.py', 'SourceCode')


def onMayaDroppedPythonFile(*args, **kwargs):
    """Maya tự gọi hàm này khi người dùng kéo thả file vào viewport."""
    try:
        install_to_shelf()
    finally:
        # Maya nạp file kéo thả bằng importlib.import_module và không reload, nên
        # module còn trong sys.modules thì lần kéo sau vẫn chạy code cũ. Gỡ ra để
        # lần kéo sau luôn đọc lại file trên đĩa.
        sys.modules.pop(__name__, None)


def get_clean_command(module_name, func_name):
    """Lệnh Python cho nút shelf và RunTimeCommand, không chứa đường dẫn."""
    return (
        "import {0}.launcher\n"
        "{0}.launcher.run('{1}', '{2}')"
    ).format(TOOL, module_name, func_name)


def same_path(a, b):
    """So sánh hai đường dẫn, bỏ qua khác biệt chữ hoa/thường và dấu gạch."""
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def show_error(message):
    cmds.confirmDialog(title=u"Lỗi cài đặt", message=message, button=["OK"])


# ---------------------------------------------------------------------------
# Chép tool vào thư mục scripts
# ---------------------------------------------------------------------------

def ignore_extra(folder, names):
    """Hàm ignore cho shutil.copytree: các mục không thuộc tool và file rác."""
    ignored = set(shutil.ignore_patterns(*COPY_IGNORE)(folder, names))
    if same_path(folder, SOURCE_DIR):
        ignored.update(name for name in names if name not in COPY_ITEMS)
    return ignored


def copy_tool():
    """Chép tool vào thư mục scripts của Maya đang chạy.

    Trả về (thư mục đã cài, đường dẫn bản cũ đã đổi tên hoặc None).
    Trả về (None, None) nếu lỗi.
    """
    script_dir = cmds.internalVar(userScriptDir=True)
    target = os.path.join(script_dir, TOOL)

    # Tool đã nằm đúng chỗ (đang chạy file cài ngay trong scripts): không chép
    if same_path(SOURCE_DIR, target):
        return target, None

    # File cài bị tách khỏi thư mục tool: dừng trước khi đụng tới bản đang có
    missing = [name for name in REQUIRED_ITEMS
               if not os.path.exists(os.path.join(SOURCE_DIR, name))]
    if missing:
        show_error(u"Không tìm thấy {0} trong thư mục:\n{1}\n\n"
                   u"Hãy giải nén cả thư mục tool rồi kéo file cài từ trong thư mục đó."
                   .format(", ".join(missing), SOURCE_DIR))
        return None, None

    if not os.path.isdir(script_dir):
        try:
            os.makedirs(script_dir)
        except OSError as e:
            show_error(u"Không tạo được thư mục scripts:\n{0}\n\n{1}".format(script_dir, e))
            return None, None

    # Có bản cũ thì đổi tên làm backup, không xoá, không ghi đè
    backup_path = None
    if os.path.exists(target):
        backup_path = target + '_backup_' + time.strftime('%Y%m%d_%H%M%S')
        try:
            os.rename(target, backup_path)
        except OSError as e:
            show_error(u"Không đổi tên được thư mục tool cũ:\n{0}\n\n{1}\n\n"
                       u"Hãy đóng các file đang mở trong thư mục này rồi thử lại."
                       .format(target, e))
            return None, None

    try:
        shutil.copytree(SOURCE_DIR, target, ignore=ignore_extra)
    except (OSError, shutil.Error) as e:
        show_error(u"Không chép được tool tới:\n{0}\n\n{1}".format(target, e))
        return None, None

    return target, backup_path


def prepare_import(tool_dir, backup_path):
    """Cho phép import MT_HairTools.launcher ngay trong phiên Maya hiện tại.

    Thư mục scripts có thể vừa được tạo nên chưa có trong sys.path. Module cũ
    của tool (nạp từ bản trước) cũng phải xoá khỏi sys.modules để nút shelf vừa
    tạo dùng code mới. Trả về True nếu import được launcher.
    """
    parent = os.path.dirname(os.path.abspath(tool_dir)).replace("\\", "/")
    parent_norm = os.path.normcase(os.path.realpath(parent))
    if not any(p and os.path.normcase(os.path.realpath(p)) == parent_norm for p in sys.path):
        sys.path.insert(0, parent)

    for name in list(sys.modules):
        if name == TOOL or name.startswith(TOOL + '.'):
            del sys.modules[name]

    # Bản cũ vừa bị đổi tên thành backup: bỏ cả cây SourceCode đã nạp từ bản đó
    if backup_path is not None:
        for name in list(sys.modules):
            if name == 'SourceCode' or name.startswith('SourceCode.'):
                del sys.modules[name]

    try:
        launcher = importlib.import_module(TOOL + '.launcher')
    except Exception as e:
        cmds.warning(u"Không nạp được {0}.launcher từ {1}: {2}".format(TOOL, parent, e))
        return False

    # Kiểm tra launcher được nạp đúng từ bản vừa cài, không phải bản nằm chỗ khác
    if not same_path(launcher.TOOL_DIR, tool_dir):
        cmds.warning(u"Maya đang nạp {0} từ {1}, không phải bản vừa cài ({2}). "
                     u"Hãy xoá hoặc đổi tên bản kia rồi khởi động lại Maya."
                     .format(TOOL, launcher.TOOL_DIR, tool_dir))
        return False

    launcher.ensure_path()
    return True


def install_icon(tool_dir, file_name):
    """Chép icon vào thư mục bitmaps của Maya, trả về tên file (không kèm đường dẫn)."""
    source_path = os.path.join(tool_dir, "icons", file_name)
    if not os.path.isfile(source_path):
        return None

    bitmap_dir = cmds.internalVar(userBitmapsDir=True)
    if not os.path.isdir(bitmap_dir):
        try:
            os.makedirs(bitmap_dir)
        except OSError:
            return None

    try:
        shutil.copy2(source_path, os.path.join(bitmap_dir, file_name))
    except (OSError, shutil.Error):
        return None
    return file_name


# ---------------------------------------------------------------------------
# Phím tắt
# ---------------------------------------------------------------------------

def ensure_editable_hotkey_set():
    """Đảm bảo hotkey set hiện tại cho phép sửa.

    Từ Maya 2016, bộ "Maya_Default" bị khóa nên cmds.hotkey sẽ báo lỗi.
    Khi đó tạo (hoặc dùng lại) một bộ hotkey riêng sao chép từ Maya_Default
    rồi đặt nó làm bộ hiện tại.
    """
    try:
        current_set = cmds.hotkeySet(query=True, current=True)
    except Exception:
        # Maya quá cũ, chưa có hotkeySet: cứ gán thẳng
        return True

    if current_set != "Maya_Default":
        return True

    try:
        if not cmds.hotkeySet(HOTKEY_SET_NAME, exists=True):
            cmds.hotkeySet(HOTKEY_SET_NAME, source="Maya_Default", current=True)
        else:
            cmds.hotkeySet(HOTKEY_SET_NAME, edit=True, current=True)
        return True
    except Exception as e:
        cmds.warning(u"Không tạo được hotkey set riêng: {0}".format(e))
        return False


def setup_hotkeys():
    """Gán phím tắt cho MT_HairTools, mỗi phím gán riêng để một phím lỗi không kéo theo phím khác."""
    ensure_editable_hotkey_set()

    # Bản trước gán Grab vào Alt+5: trả phím đó về lệnh mặc định của Maya (bật, tắt
    # Wireframe on Shaded), nhưng chỉ khi phím đó vẫn đang là Grab
    try:
        if cmds.hotkey("5", query=True, altModifier=True, name=True) == "MT_GrabGuide_RTC_NameCmd":
            cmds.hotkey(keyShortcut="5", altModifier=True, name="NameComToggle_WireframeOnShaded")
    except Exception as e:
        cmds.warning(u"Không gỡ được phím tắt cũ Alt+5 của Grab: {0}".format(e))

    hotkeys = [
        ("2", True, "MT_GrabGuide_RTC_NameCmd"),
        ("3", True, "MT_SnapCurve_RTC_NameCmd"),
        ("4", True, "MT_SnapCV0_RTC_NameCmd"),
        ("0", False, "MT_SelectionCounterUI_RTC_NameCmd"),
    ]
    for key, use_alt, name_cmd in hotkeys:
        try:
            cmds.hotkey(keyShortcut=key, altModifier=use_alt, name=name_cmd)
        except Exception as e:
            cmds.warning(u"Không gán được phím tắt {0}{1} cho {2}: {3}".format(
                "Alt+" if use_alt else "", key, name_cmd, e))

    # Lưu hotkey để lần mở Maya sau vẫn còn
    try:
        cmds.savePrefs(hotkeys=True)
    except Exception:
        pass


def setup_runtime_commands():
    """Đăng ký RunTimeCommand và nameCommand cho các phím tắt."""
    commands = {
        "MT_SetProxy_RTC": "set_proxy",
        "MT_SnapCurve_RTC": "snap_curve",
        "MT_SnapCV0_RTC": "snap_cv0",
        "MT_GrabGuide_RTC": "grab_guide",
        "MT_SetGuides_RTC": "set_guides",
        "MT_CreateGuide_RTC": "create_guide",
        "MT_GenerateHair_RTC": "generate_curves",
        "MT_Distribute_RTC": "distribute_curves",
        "MT_Randomize_RTC": "randomize_curves",
        "MT_AlignHair_RTC": "align_and_deform_curves",
        "MT_SelectionCounterUI_RTC": "show_counter",
    }

    category = "CustomHairTools"
    for rtc_name, func_name in commands.items():
        if cmds.runTimeCommand(rtc_name, exists=True):
            cmds.runTimeCommand(rtc_name, edit=True, delete=True)

        module_name = (
            "SourceCode.Logic.MT_SelectionCounter"
            if rtc_name == "MT_SelectionCounterUI_RTC"
            else "SourceCode.UI.MT_HairTools"
        )
        cmds.runTimeCommand(rtc_name,
                            annotation="Custom Hair Tool command",
                            command=get_clean_command(module_name, func_name),
                            commandLanguage="python",
                            category=category)

        cmds.nameCommand(rtc_name + "_NameCmd", annotation=rtc_name, command=rtc_name)


# ---------------------------------------------------------------------------
# Shelf
# ---------------------------------------------------------------------------

def setup_shelf(tool_dir):
    """Tạo nút MT_HairTools và MT_ReplaceMesh trên shelf đang mở. Trả về False nếu lỗi."""
    hair_icon = install_icon(tool_dir, "MT_HairTools_icon.png") or "pythonFamily.png"
    replace_icon = install_icon(tool_dir, "MT_ReplaceMesh_icon.png") or "pythonFamily.png"

    gShelfTopLevel = mel.eval('$tmpVar=$gShelfTopLevel')
    if not cmds.tabLayout(gShelfTopLevel, exists=True):
        cmds.warning(u"Không tìm thấy giao diện Shelf của Maya.")
        return False

    current_shelf = cmds.tabLayout(gShelfTopLevel, query=True, selectTab=True)
    shelf_path = gShelfTopLevel + '|' + current_shelf

    # Xoá nút cũ cùng annotation để không bị nhân đôi khi cài lại
    for child in cmds.shelfLayout(shelf_path, query=True, childArray=True) or []:
        if cmds.objectTypeUI(child) != 'shelfButton':
            continue
        ann = cmds.shelfButton(child, query=True, annotation=True)
        if ann in (HAIR_ANNOTATION, REPLACE_ANNOTATION):
            cmds.deleteUI(child)

    cmds.setParent(shelf_path)

    cmds.shelfButton(
        annotation=HAIR_ANNOTATION,
        image1=hair_icon,
        command=get_clean_command("SourceCode.UI.MT_HairTools", "show_ui"),
        sourceType="python",
    )

    cmds.shelfButton(
        annotation=REPLACE_ANNOTATION,
        image1=replace_icon,
        command=get_clean_command("SourceCode.UI.MT_ReplaceMesh", "MT_ReplaceMesh"),
        sourceType="python",
    )
    return True


def install_to_shelf():
    tool_dir, backup_path = copy_tool()
    if tool_dir is None:
        return

    import_ok = prepare_import(tool_dir, backup_path)

    setup_runtime_commands()
    setup_hotkeys()
    setup_shelf(tool_dir)

    message = u"Cài đặt thành công MT_HairTools và MT_ReplaceMesh vào:\n{0}".format(
        tool_dir.replace("\\", "/"))
    if backup_path is not None:
        message += u"\n\nBản cũ đã được đổi tên thành:\n{0}".format(
            backup_path.replace("\\", "/"))
    if backup_path is not None or not import_ok:
        message += u"\n\nKhởi động lại Maya để nạp code mới."
    cmds.confirmDialog(title="Installation", message=message, button=["OK"])


if __name__ == "__main__":
    install_to_shelf()
