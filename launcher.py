# -*- coding: utf-8 -*-
"""Điểm khởi chạy chung cho mọi nút shelf và RunTimeCommand của MT_HairTools.

Lệnh shelf chỉ cần:
    import MT_HairTools.launcher
    MT_HairTools.launcher.run('SourceCode.UI.MT_HairTools', 'show_ui')

Không lệnh nào chứa đường dẫn: thư mục tool được tính từ __file__ của chính file
này, nên tool chạy được ở bất kỳ ổ đĩa, phiên bản Maya hay thư mục Documents nào
(kể cả Documents nằm trong OneDrive).
"""
from __future__ import absolute_import

import os
import sys
import importlib


TOOL_DIR = os.path.dirname(os.path.abspath(__file__)).replace('\\', '/')

# Package dùng để import code bên trong tool (import tuyệt đối "from SourceCode...")
PACKAGE = 'SourceCode'


def _norm(path):
    """Chuẩn hoá đường dẫn để so sánh: bỏ khác biệt hoa/thường, dấu gạch, symlink."""
    return os.path.normcase(os.path.realpath(path))


def _purge_package():
    """Xoá package SourceCode và mọi module con khỏi sys.modules."""
    for name in list(sys.modules):
        if name == PACKAGE or name.startswith(PACKAGE + '.'):
            del sys.modules[name]


def ensure_path():
    """Đưa thư mục tool lên đầu sys.path và bỏ SourceCode nạp từ chỗ khác.

    Tool khác cũng có thể có package tên SourceCode; nếu Maya đã nạp bản đó
    thì phải xoá đi, nếu không sẽ chạy nhầm code của tool khác.
    """
    tool_norm = _norm(TOOL_DIR)

    # Xoá mọi bản trùng (kể cả khác dấu gạch hay hoa/thường) rồi chèn lên đầu
    sys.path[:] = [p for p in sys.path if not (p and _norm(p) == tool_norm)]
    sys.path.insert(0, TOOL_DIR)

    loaded = sys.modules.get(PACKAGE)
    if loaded is None:
        return

    loaded_file = getattr(loaded, '__file__', None)
    if not loaded_file:
        # Namespace package hoặc module lạ: không biết nguồn gốc, nạp lại cho chắc
        _purge_package()
        return

    # SourceCode/__init__.py nằm ngay trong thư mục tool, nên thư mục cha của
    # thư mục chứa __init__.py phải trùng TOOL_DIR
    loaded_root = os.path.dirname(os.path.dirname(os.path.abspath(loaded_file)))
    if _norm(loaded_root) != tool_norm:
        _purge_package()


def _reload(module):
    """Reload module, dùng được cả Python 2.7 lẫn 3.x."""
    if sys.version_info[0] < 3:
        import imp
        return imp.reload(module)
    return importlib.reload(module)


def run(module_name, func_name, *args, **kwargs):
    """Nạp (và reload) module của tool rồi gọi hàm func_name trong đó."""
    ensure_path()
    module = importlib.import_module(module_name)
    module = _reload(module)
    return getattr(module, func_name)(*args, **kwargs)
