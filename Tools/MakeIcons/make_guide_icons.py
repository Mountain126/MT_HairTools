# -*- coding: utf-8 -*-
"""Vẽ icon cho công cụ Create Guide và Grab Guide (hiện ở ô tool trên Toolbox của Maya).

Chạy bằng mayapy (cần PySide2 hoặc PySide6), không cần mở Maya:
    mayapy Tools/MakeIcons/make_guide_icons.py

Kết quả ghi vào thư mục icons/ của tool: cỡ 32 pixel và bản _150, _200 cho màn hình
phóng to giao diện.
"""
from __future__ import print_function

import os
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    from PySide6 import QtCore, QtGui
except ImportError:
    from PySide2 import QtCore, QtGui

TOOL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ICON_DIR = os.path.join(TOOL_DIR, 'icons')

BASE = 32.0
GREY = QtGui.QColor(200, 200, 200)
DARK = QtGui.QColor(120, 120, 120)
ORANGE = QtGui.QColor(238, 137, 38)
BLUE = QtGui.QColor(57, 146, 255)
YELLOW = QtGui.QColor(255, 255, 102)
GREEN = QtGui.QColor(90, 220, 110)


def _pen(color, width, style=QtCore.Qt.SolidLine):
    pen = QtGui.QPen(color, width, style, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin)
    return pen


def _surface(p):
    """Mặt Proxy: cung tròn màu xám ở đáy icon."""
    path = QtGui.QPainterPath()
    path.moveTo(2, 31)
    path.quadTo(16, 20, 30, 31)
    p.setPen(QtCore.Qt.NoPen)
    p.setBrush(DARK)
    p.drawPath(path)
    p.setPen(_pen(GREY, 1.4))
    p.setBrush(QtCore.Qt.NoBrush)
    edge = QtGui.QPainterPath()
    edge.moveTo(2, 31)
    edge.quadTo(16, 20, 30, 31)
    p.drawPath(edge)


def _strand(p, color, points, width=2.4):
    path = QtGui.QPainterPath()
    path.moveTo(*points[0])
    path.cubicTo(QtCore.QPointF(*points[1]), QtCore.QPointF(*points[2]), QtCore.QPointF(*points[3]))
    p.setPen(_pen(color, width))
    p.setBrush(QtCore.Qt.NoBrush)
    p.drawPath(path)


def _dot(p, color, x, y, r):
    p.setPen(QtCore.Qt.NoPen)
    p.setBrush(color)
    p.drawEllipse(QtCore.QPointF(x, y), r, r)


def draw_create(p):
    _surface(p)
    # Guide mọc từ mặt Proxy, chấm gốc nằm trên bề mặt
    _strand(p, ORANGE, [(12, 25), (11, 18), (8, 13), (11, 5)])
    _dot(p, ORANGE, 12, 25, 2.2)
    # Dấu cộng: cắm Guide mới
    p.setPen(_pen(GREEN, 2.6))
    p.drawLine(QtCore.QPointF(23, 4), QtCore.QPointF(23, 14))
    p.drawLine(QtCore.QPointF(18, 9), QtCore.QPointF(28, 9))


def draw_grab(p):
    _surface(p)
    # Dáng Guide cũ (mờ) và dáng mới bị kéo cong
    _strand(p, DARK, [(11, 25), (11, 18), (11, 11), (11, 4)], width=1.4)
    _strand(p, BLUE, [(11, 25), (11, 17), (16, 10), (24, 7)])
    _dot(p, BLUE, 11, 25, 2.2)
    # Vòng brush quanh phần ngọn
    p.setPen(_pen(YELLOW, 1.5))
    p.setBrush(QtCore.Qt.NoBrush)
    p.drawEllipse(QtCore.QPointF(22, 8), 6.5, 6.5)


ICONS = {
    'MT_CreateGuide': draw_create,
    'MT_GrabGuide': draw_grab,
}

SCALES = {'': 1.0, '_150': 1.5, '_200': 2.0}


def render(draw, scale):
    size = int(round(BASE * scale))
    image = QtGui.QImage(size, size, QtGui.QImage.Format_ARGB32)
    image.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.scale(scale, scale)
    draw(painter)
    painter.end()
    return image


def main():
    app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication(sys.argv)
    if not os.path.isdir(ICON_DIR):
        os.makedirs(ICON_DIR)
    for name, draw in sorted(ICONS.items()):
        for suffix, scale in sorted(SCALES.items()):
            path = os.path.join(ICON_DIR, name + suffix + '.png')
            render(draw, scale).save(path)
            print(path)
    return app


if __name__ == '__main__':
    main()
