# -*- coding: utf-8 -*-
"""Duplicate Curve giữ nguyên thuộc tính của curve gốc (Ctrl+D của Maya làm mất một phần).

- Guide: bản sao vẫn là Guide (thẻ isHairFlowGuide, màu, độ dày, kiểu chọn theo Guide Mode).
- Curve Generate (bám Guide qua node mtHairFollow): bản sao được thêm thành một Curve mới
  của cùng node (gốc, pháp tuyến, hệ số độ dài, Guide đã gắn và trọng số, số CV riêng),
  nên vẫn bám Guide độc lập với curve gốc. Phần chỉnh tay (tweak) được chép sang.
  Ctrl+D chỉ chép hình dạng hiện tại thành curve tĩnh, không còn bám Guide.
- Curve thường khác: duplicate như Ctrl+D (curve có history khác thì thành curve tĩnh).
- Curve có card bản cũ (node mtHairCard, không tính card GS CurveTools): bản sao cũng có card cùng thông số, mẫu, vật liệu, nằm trong
  group card riêng đặt cạnh group card của curve gốc.

Bản sao nằm đúng chỗ curve gốc, cùng group; dời bằng Grab (kéo chuột giữa) hoặc Move.
Cả lần duplicate là một bước undo.
"""
from __future__ import unicode_literals

import maya.cmds as cmds

from SourceCode.Logic import guide_display
from SourceCode.Logic import guide_tool
from SourceCode.Logic import hair_generate
from SourceCode.Logic import hair_card


UNDO_CHUNK = 'MT_DuplicateCurves'

# Các mảng dữ liệu của node mtHairFollow: (tên attr, số phần tử mỗi Curve, kiểu setAttr)
# bindGuides và bindWeights có bindCount phần tử mỗi Curve, xử lý riêng
_PER_CURVE_ARRAYS = (
    ('rootPoints', 3, 'doubleArray'),
    ('rootNormals', 3, 'doubleArray'),
    ('lengthScales', 1, 'doubleArray'),
)


def _any_curve_transform(node):
    """Transform của Guide hoặc Curve thường (node là transform, shape hoặc CV), không thì None."""
    return guide_display.guide_transform(node) or guide_display.plain_curve_transform(node)


def selected_curves():
    """Mọi Guide và Curve thường đang chọn (transform, shape, CV, group, hilite)."""
    return guide_tool._selected_transforms(_any_curve_transform)


def _follow_link(shape):
    """(node mtHairFollow, chỉ số Curve trong node) nếu shape là Curve Generate, không thì None."""
    plug = guide_tool._history_source(shape)
    if not plug:
        return None
    node, attr = plug.split('.', 1)
    if cmds.nodeType(node) != hair_generate.FOLLOW_NODE or not attr.startswith('outCurves['):
        return None
    try:
        return node, int(attr[len('outCurves['):].split(']')[0])
    except ValueError:
        return None


def _get_array(node, attr):
    return list(cmds.getAttr('{}.{}'.format(node, attr)) or [])


def _add_follow_entries(node, sources):
    """Thêm các Curve mới vào node, mỗi Curve chép dữ liệu của một Curve gốc.

    sources: danh sách chỉ số Curve gốc trong node. Trả về danh sách chỉ số Curve mới.
    Ghi mỗi mảng một lần cho cả nhóm để node chỉ tính lại một lần.
    """
    arrays = {}
    for attr, width, _ in _PER_CURVE_ARRAYS:
        arrays[attr] = _get_array(node, attr)
    count = len(arrays['rootPoints']) // 3
    stride = max(1, cmds.getAttr(node + '.bindCount'))
    bind_ids = _get_array(node, 'bindGuides')
    bind_weights = _get_array(node, 'bindWeights')
    has_samples = cmds.attributeQuery(guide_tool.FOLLOW_SAMPLES_ATTR, node=node, exists=True)
    samples = _get_array(node, guide_tool.FOLLOW_SAMPLES_ATTR) if has_samples else []
    # Thông số sóng, xoắn riêng từng Curve: chỉ chép khi node đang có giá trị riêng
    styles = hair_generate.curve_styles_array(node)
    style_width = hair_generate.STYLE_STRIDE

    # Mảng ngắn hơn số Curve (dữ liệu cũ) thì bù cho đủ trước khi nối thêm
    def pad(values, size, fill):
        if len(values) < size:
            values.extend([fill] * (size - len(values)))
        return values

    pad(arrays['rootNormals'], count * 3, 0.0)
    pad(arrays['lengthScales'], count, 1.0)
    pad(bind_ids, count * stride, -1)
    pad(bind_weights, count * stride, 0.0)
    if has_samples:
        pad(samples, count, 0)
    if styles:
        pad(styles, count * style_width, hair_generate.STYLE_INHERIT)

    new_indices = []
    for source in sources:
        if source >= count:
            new_indices.append(None)
            continue
        for attr, width, _ in _PER_CURVE_ARRAYS:
            values = arrays[attr]
            values.extend(values[source * width:(source + 1) * width])
        bind_ids.extend(bind_ids[source * stride:(source + 1) * stride])
        bind_weights.extend(bind_weights[source * stride:(source + 1) * stride])
        if has_samples:
            samples.append(samples[source])
        if styles:
            styles.extend(styles[source * style_width:(source + 1) * style_width])
        new_indices.append(count)
        count += 1

    for attr, _, kind in _PER_CURVE_ARRAYS:
        cmds.setAttr('{}.{}'.format(node, attr), arrays[attr], type=kind)
    cmds.setAttr(node + '.bindGuides', bind_ids, type='Int32Array')
    cmds.setAttr(node + '.bindWeights', bind_weights, type='doubleArray')
    if has_samples:
        cmds.setAttr('{}.{}'.format(node, guide_tool.FOLLOW_SAMPLES_ATTR), samples,
                     type='Int32Array')
    if styles:
        cmds.setAttr('{}.{}'.format(node, hair_generate.CURVE_STYLE_ATTR), styles,
                     type='doubleArray')
    return new_indices


def _shape_cv_count(shape):
    return len(cmds.ls(shape + '.cv[*]', flatten=True) or [])


def _copy_tweaks(source_shape, target_shape):
    """Đặt tweak của target giống source (CV không có tweak thì về 0).

    Shape sinh ra bằng duplicate không có history nên controlPoints đang là toạ độ CV;
    sau khi nối create, controlPoints thành tweak, phải ghi lại hết kẻo curve lệch gấp đôi.
    """
    count = _shape_cv_count(source_shape)
    if not count:
        return
    # Ép shape tính lại từ node trước khi ghi (ghi vượt số CV đang có thì rơi nhầm chỗ)
    cmds.getAttr(target_shape + '.spans')
    tweaks = guide_tool._read_tweaks(source_shape, count)
    current = cmds.getAttr(target_shape + '.controlPoints', multiIndices=True) or []
    for index in sorted(current, reverse=True):
        if index >= count:
            cmds.removeMultiInstance('{}.controlPoints[{}]'.format(target_shape, index), b=True)
    for index in range(count):
        value = tweaks.get(index, (0.0, 0.0, 0.0))
        cmds.setAttr('{}.controlPoints[{}]'.format(target_shape, index), value[0], value[1],
                     value[2], type='double3')


def _duplicate_transform(transform):
    """Duplicate transform cùng shape curve (không chép history), trả về (transform, shape)."""
    new = cmds.duplicate(transform, returnRootsOnly=True)[0]
    new = cmds.ls(new, long=True)[0]
    # Duplicate chép cả các shape intermediate thừa (nếu có): chỉ giữ shape đang hiện
    shapes = cmds.listRelatives(new, shapes=True, fullPath=True) or []
    keep = guide_display.curve_shape(new)
    extra = [s for s in shapes if s != keep]
    if extra:
        cmds.delete(extra)
    return new, keep


def duplicate_curves(transforms=None):
    """Duplicate các curve (mặc định: các curve đang chọn), giữ thuộc tính như mô tả ở đầu file.

    Trả về (danh sách bản sao, số Guide, số Curve Generate, số curve thường khác).
    Chọn các bản sao sau khi xong.
    """
    if transforms is None:
        transforms = selected_curves()
    transforms = [t for t in transforms if cmds.objExists(t)]
    if not transforms:
        return [], 0, 0, 0

    results = []
    guide_count = follow_count = plain_count = 0
    cmds.undoInfo(openChunk=True, chunkName=UNDO_CHUNK)
    try:
        follow_jobs = {}
        card_jobs = []
        for transform in transforms:
            shape = guide_display.curve_shape(transform)
            if not shape:
                continue
            link = _follow_link(shape)
            new, new_shape = _duplicate_transform(transform)
            results.append(new)
            if hair_card.node_of_curve(shape):
                card_jobs.append((len(results) - 1, shape, new_shape))
            if guide_display.guide_transform(transform):
                guide_count += 1
                guide_tool.mark_as_guide(new)
            elif link:
                follow_count += 1
                follow_jobs.setdefault(link[0], []).append((link[1], shape, new_shape))
            else:
                plain_count += 1

        for node, jobs in follow_jobs.items():
            new_indices = _add_follow_entries(node, [index for index, _, _ in jobs])
            for (index, source_shape, new_shape), new_index in zip(jobs, new_indices):
                if new_index is None:
                    continue
                cmds.connectAttr('{}.outCurves[{}]'.format(node, new_index),
                                 new_shape + '.create', force=True)
                _copy_tweaks(source_shape, new_shape)

        # Card làm sau cùng: curve bản sao đã có đủ dáng (bám Guide, tweak) rồi mới vào group
        for position, source_shape, new_shape in card_jobs:
            moved = hair_card.duplicate_card(source_shape, new_shape)
            if moved:
                results[position] = moved

        if results:
            cmds.select(results, replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)
    return results, guide_count, follow_count, plain_count
