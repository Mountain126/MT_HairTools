# -*- coding: utf-8 -*-
"""Đóng gói MT_HairTools thành file zip để gửi cho người khác.

Chạy bằng Python thường, không cần mở Maya:
    python Tools/MakePackage/make_package.py
    python Tools/MakePackage/make_package.py "E:/ThuMucKhac"

File zip nằm ở thư mục dist/ của tool (hoặc thư mục ghi ở dòng lệnh), tên có kèm ngày.
Chỉ gồm những mục bộ cài sẽ chép, lấy từ COPY_ITEMS và COPY_IGNORE trong
install_MT_HairTools.py. Muốn thêm, bớt mục nào thì sửa ở bộ cài.
"""
from __future__ import print_function, unicode_literals

import ast
import fnmatch
import io
import os
import sys
import time
import zipfile

TOOL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INSTALLER = os.path.join(TOOL_DIR, 'install_MT_HairTools.py')


def read_installer():
    """Đọc các hằng số ở đầu bộ cài mà không chạy nó, vì bộ cài cần có Maya."""
    with io.open(INSTALLER, 'rb') as handle:
        tree = ast.parse(handle.read())
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                values[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                # Hằng số tính từ biểu thức (đường dẫn...): không cần tới
                pass
    return values['TOOL'], values['COPY_ITEMS'], values['COPY_IGNORE']


def collect(items, ignore):
    """Đường dẫn tương đối của mọi file cần đóng gói. Thiếu mục nào thì báo lỗi."""
    def wanted(name):
        return not any(fnmatch.fnmatch(name, pattern) for pattern in ignore)

    files = []
    for item in items:
        path = os.path.join(TOOL_DIR, item)
        if os.path.isfile(path):
            files.append(item)
        elif os.path.isdir(path):
            for folder, folders, names in os.walk(path):
                folders[:] = sorted(name for name in folders if wanted(name))
                files.extend(os.path.relpath(os.path.join(folder, name), TOOL_DIR)
                             for name in sorted(names) if wanted(name))
        else:
            raise RuntimeError("Thiếu {0} trong {1}".format(item, TOOL_DIR))
    return [name.replace('\\', '/') for name in files]


def build(out_dir):
    """Tạo file zip trong out_dir. Trả về (đường dẫn zip, danh sách file)."""
    tool, items, ignore = read_installer()
    files = collect(items, ignore)
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    target = os.path.join(out_dir, '{0}_{1}.zip'.format(tool, time.strftime('%Y%m%d')))
    # Đóng gói lại trong cùng ngày thì thay file zip cũ
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in files:
            # Mọi file nằm trong một thư mục mang tên tool, giải nén ra không bị vãi file
            archive.write(os.path.join(TOOL_DIR, name), tool + '/' + name)
    return target, files


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        # Cửa sổ lệnh Windows có thể không in được tiếng Việt
        sys.stdout.reconfigure(encoding='utf-8')
    out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(TOOL_DIR, 'dist')
    target, files = build(os.path.abspath(out_dir))
    for name in files:
        print('  ' + name)
    print("Đã đóng gói {0} file, {1:.0f} KB:".format(len(files), os.path.getsize(target) / 1024.0))
    print(target)


if __name__ == '__main__':
    main()
