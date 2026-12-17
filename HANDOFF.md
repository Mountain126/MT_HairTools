# HANDOFF - MT_HairTools

Cập nhật: 2026-12-17

## Mục tiêu

Nâng cấp mục "3. Guides & Generation" của MT_HairTools. Thứ tự:

1. Tạo guide dễ hơn: nút "Create Guide" cho click cắm guide lên bề mặt Proxy, giống Add Guide của XGen. **Đang làm.**
2. Sau đó nâng cấp phần Generation và tạo card. Bản cũ có sẵn code `hair_guide_cards.py`, `hairCardCurve.py` và 2 file UI trong thư mục `backup_before_restart_20261217_220151/`. Chưa chốt dùng làm nền hay viết lại, phải hỏi người dùng.

## Quyết định đã chốt

- Claude tự viết và sửa code. Chỉ viết mô tả gửi Copilot khi người dùng bảo rõ (đã ghi vào `C:\Users\ADMIN\.claude\CLAUDE.md` và `D:\OneDrive\Documents\CLAUDE.md`).
- Cài đặt qua `launcher.py`: nút shelf và hotkey chỉ gọi `import MT_HairTools.launcher` rồi `MT_HairTools.launcher.run('<module>', '<hàm>')`, không có đường dẫn. Bộ cài chép tool vào `userScriptDir/MT_HairTools`, tên `MT_HairTools` ghi cố định vì zip GitHub giải nén ra `MT_HairTools-main`.
- Guide vẫn theo quy ước cũ: transform có attr `isHairFlowGuide = True`, shape tô đỏ. Guide mới gom vào group `MT_HairGuides_GRP`, tên `hairGuide#`.
- Nút "Set Guides" cũ chuyển vào menu chuột phải của nút "Create Guide" (mục "Set Selected Curves as Guides").
- Công cụ cắm guide: click cắm guide mọc theo pháp tuyến, kéo để trượt guide trên bề mặt, click gốc guide có sẵn rồi kéo để dời, Ctrl+Click để xoá, Q để thoát. Mỗi click là một bước undo.

## Git

- `main`: commit `43ca675` (launcher + bộ cài mới), đã push.
- Đang ở branch `dev_guide`, chưa push, **chưa commit** phần Create Guide.
- Thư mục `backup_before_restart_20261217_220151/` là untracked, không commit. Bộ cài đã bỏ qua thư mục này khi chép.

## File đã sửa (chưa commit trên dev_guide)

- `SourceCode/Logic/guide_tool.py` (mới): toàn bộ công cụ cắm guide bằng `cmds.draggerContext` (`space='world'`, `projection='viewPlane'`).
- `SourceCode/Logic/hair_tools_logic.py`: import và reload `guide_tool`; thêm `create_guide()`; `set_guides()` gọi `guide_tool.mark_as_guide`; `get_proxy_mesh()` thêm `noIntermediate=True`.
- `SourceCode/UI/MT_HairTools.py`: slider `mt_guide_len`, `mt_guide_cvs`; nút "Create Guide" thay "Set Guides" kèm popupMenu; dòng hướng dẫn phím.
- `install_MT_HairTools.py`: thêm RunTimeCommand `MT_CreateGuide_RTC` gọi `create_guide`.

## Việc đã xong

- Launcher và bộ cài kéo thả (đã commit, push).
- Code Create Guide đã sửa lỗi bản Copilot viết. Đã chạy thử bằng `maya.standalone` (mayapy 2023): bắn tia trúng và hụt, tạo guide có thẻ và nằm trong group, dời guide xoay theo pháp tuyến giữ dáng, bỏ qua shape `Orig`. Compile qua cả 4 file.

## Việc chưa xong

- **Người dùng chưa thử Create Guide trong Maya có giao diện** sau khi sửa. Phần chưa kiểm chứng: `anchorPoint`/`dragPoint` ở `space='world'`, tia từ camera (`_mouse_ray`), chọn guide gần con trỏ (`_find_guide_near` dùng `M3dView.worldToView`), Ctrl+Click, undo.
- Sau khi người dùng xác nhận chạy được: commit trên `dev_guide`.
- Tiếp theo: nâng cấp Generation và tạo card.

## Cách đã thử nhưng thất bại

- Bản Copilot viết: `x, y = cmds.draggerContext(..., anchorPoint=True)` lỗi vì lệnh luôn trả về 3 số, lỗi bị `try/except` nuốt nên click không có tác dụng. Đã sửa.
- Bản Copilot dùng `space='screen'` và `M3dView.viewToWorld` theo pixel: bỏ, vì dễ lệch khi Windows scale màn hình. Thay bằng điểm world trên view plane và tia từ camera.

## Lỗi còn tồn / rủi ro

- Nếu vẫn không cắm được: xin người dùng dòng `Lỗi Create Guide: ...` trong Script Editor. Nghi vấn tiếp theo: `view.getCamera()` của `active3dView` không phải viewport vừa click, hoặc `anchorPoint` ở `viewPlane` khác mong đợi.
- `cmds.ls('*.isHairFlowGuide')` chỉ tìm ở namespace gốc (quy ước cũ của dự án, chưa đổi).

## Bước tiếp theo

1. Hỏi kết quả người dùng thử Create Guide trong Maya, sửa nếu lỗi.
2. Commit trên `dev_guide` (không thêm dòng Co-Authored-By), push kèm `-u` khi có commit đầu.
3. Hỏi người dùng hướng nâng cấp Generation và tạo card (dùng code backup làm nền hay viết lại).

## Quy ước cần nhớ

- Trả lời tiếng Việt, gọi người dùng "anh yêu", tự xưng "thần thiếp".
- Code Maya tương thích Python 2.7 và 3.x, file có `# -*- coding: utf-8 -*-`, comment tiếng Việt có dấu.
- Kiểm tra bằng `PYTHONIOENCODING=utf-8 "/c/Program Files/Autodesk/Maya2023/bin/mayapy.exe"`.
- Tài liệu không dùng dấu chấm giữa (U+00B7).
