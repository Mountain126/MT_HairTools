# HANDOFF - MT_HairTools

Cập nhật: 2026-12-18

## Mục tiêu

Nâng cấp mục "3. Guides & Generation" của MT_HairTools. Thứ tự:

1. Tạo guide dễ hơn: nút "Create Guide" click cắm guide lên bề mặt Proxy (giống Add Guide của XGen). **Đã chạy được trong Maya (người dùng xác nhận).**
2. Hiển thị và chỉnh guide: rebuild số CV, màu và độ dày đường guide, chấm CV to, soft selection, nút bật tắt chế độ Guide. **Đã viết xong và thử trên Maya có giao diện, chờ người dùng thử lại bản mới nhất.**
3. Sau đó nâng cấp phần Generation và tạo card. Bản cũ có sẵn `hair_guide_cards.py`, `hairCardCurve.py` và 2 file UI trong `backup_before_restart_20261217_220151/`. Chưa chốt dùng làm nền hay viết lại, phải hỏi người dùng.

## Quyết định đã chốt

### Chung

- Claude tự viết và sửa code. Chỉ viết mô tả gửi Copilot khi người dùng bảo rõ.
- Cài đặt qua `launcher.py`: nút shelf và hotkey chỉ gọi `import MT_HairTools.launcher` rồi `MT_HairTools.launcher.run('<module>', '<hàm>')`, không có đường dẫn. Tên `MT_HairTools` ghi cố định vì zip GitHub giải nén ra `MT_HairTools-main`.
- Guide: transform có attr `isHairFlowGuide = True`. Guide mới gom vào group `MT_HairGuides_GRP`, tên `hairGuide#`, degree 3, tối thiểu 4 CV.
- Thiết lập người dùng lưu bằng optionVar tiền tố `MT_HairGuide_`: `editGuides`, `width`, `guideColor`, `showDots`, `dotSize`, `dotColor`, `dotSelColor`.

### Nút và UI phần 3

- Hàng nút: "Create Guide" (chuột phải: "Set Selected Curves as Guides") và **"Guide Mode: ON/OFF"** thay cho nút Clear Guides cũ (chuột phải: "Clear Guides").
- Create Guide: click cắm guide mọc theo pháp tuyến, kéo để trượt trên bề mặt, click gốc guide có sẵn rồi kéo để dời, Ctrl+Click xoá, Q thoát. Mỗi click một bước undo.
- **Bỏ slider Guide Length.** Độ dài guide mới = độ dài guide có sẵn gần nhất; chưa có guide thì 15% đường chéo bounding box của Proxy.
- Các ô: Guide CVs, Guide Color (mặc định đỏ), Guide Width (mặc định 3), ô tick "Hiện chấm CV to khi chỉnh CV của Guide", CV Dot Size (mặc định 10), CV Color (mặc định cam 1.0, 0.45, 0.0), Selected CV (mặc định xanh lá 0.0, 1.0, 0.2). Tắt ô tick thì làm mờ 3 ô chấm.

### Grab Guide (người dùng yêu cầu 2026-12-18)

- Nút "Grab Guide" (xanh dương) nằm giữa Create Guide và Guide Mode, hàng 3 nút rộng 109. Code ở `SourceCode/Logic/guide_grab.py`, context `MT_GrabGuideCtx`.
- Brush giống Grab của Sculpt: kéo chuột trái thì CV trong vòng brush (pixel màn hình) dời theo, falloff smoothstep ngược; cv[0] luôn đứng yên. Mặt phẳng kéo vuông góc hướng nhìn, đi qua CV chịu ảnh hưởng mạnh nhất. Mỗi lần kéo là 1 bước undo (`MT_GrabGuide`).
- Phạm vi tính theo màn hình (vòng tròn pixel, không xét độ sâu), tác động mọi Guide đang hiện (không chỉ Guide đang chọn). Đã giải thích cho người dùng, có thể thêm lựa chọn Screen/World (hình cầu 3D) nếu người dùng muốn, chưa chốt.
- Mức ảnh hưởng của CV = lớn nhất giữa: (a) CV nằm trong vòng; (b) qua đường curve: lấy mẫu `SAMPLES_PER_SPAN = 10` điểm mỗi span, điểm mẫu trong vòng truyền ảnh hưởng về các CV theo hàm cơ sở B-spline (Cox-de Boor, knot Maya thêm 1 knot mỗi đầu), chuẩn hoá theo hàm lớn nhất. Mặt phẳng kéo đi qua điểm trên curve gần tâm brush nhất.
- Lọc che khuất: bắn tia từ camera tới từng điểm (CV hoặc điểm mẫu), Proxy chắn trước (sai số 0.5% đường chéo bbox) thì bỏ điểm đó. Thay cho cách cũ lọc theo pháp tuyến Proxy tại gốc: người dùng báo nhiều Guide nhìn thấy mà không kéo được, do (1) brush nằm trên đoạn curve giữa hai CV cách xa, (2) Guide ở vùng viền (đỉnh đầu khi camera thấp) có gốc hơi quay lưng. Đã tái hiện cả hai rồi sửa.
- Ô tick "Giữ độ dài Guide" (`grabKeepLength`, mặc định bật): kéo từng đoạn về độ dài cũ từ gốc ra ngọn. "Không đâm vào Proxy" (`grabCollide`, mặc định bật): CV nằm trong Proxy (theo pháp tuyến điểm gần nhất) được đẩy ra ngoài cách mặt 0.2% đường chéo bounding box.
- Slider "Grab Radius" (`grabRadius`, mặc định 80 pixel). **Giữ B + kéo chuột trái sang ngang** để đổi cỡ như bút Sculpt của Maya (người dùng yêu cầu), chuột giữa kéo ngang cũng được; tâm vòng đứng yên, thả ra thì lưu và cập nhật slider. Khi đổi cỡ phải vẽ lại ngay bằng `M3dView.refresh(False, True)` (`show_brush(..., force=True)`): chỉ `scheduleRefresh` thì trong lúc giữ chuột Maya không vẽ, vòng chỉ đổi khi thả (người dùng báo lỗi này). Trong lúc kéo hiện số bán kính (pixel) phía trên vòng (`label`, plugin vẽ bằng `text2d`), thả ra thì tắt số.
- Phím B: `draggerContext` không biết phím đang giữ nên dùng Qt event filter gắn vào `QApplication` khi vào tool (`_ResizeKeyFilter`, gỡ khi thoát). Nhận `ShortcutOverride` và `KeyPress` của B để hotkey B của Maya (`artisanModifyUpperRadius_press`) không chạy; bỏ qua khi có Ctrl/Shift/Alt hoặc đang gõ trong QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox; `ApplicationDeactivate` thì coi như đã nhả B.
- Vòng brush do plugin vẽ (`circle2d`). Vị trí vòng không ghi vào attr mà để trong module dùng chung `sys.modules['MT_GuideDots_state']`, nên không vào undo, không làm scene modified. Khi chưa bấm chuột, vòng đi theo con trỏ nhờ Qt event filter gắn vào widget của mọi modelPanel (`M3dView.widget()`), đổi toạ độ Qt sang pixel viewport bằng `devicePixelRatioF` và `portHeight`.
- Ở Grab Guide thì node chấm luôn tồn tại dù tắt "Hiện chấm CV"; khi đó attr `drawDots` = False để chỉ vẽ vòng brush. Trong lúc kéo, các Guide đang bị kéo hiện chấm ở mọi CV (`set_preview`).
- Grab Guide tự bật Guide Mode ON; tắt Guide Mode thì thoát Grab Guide.

### Guide Mode

- ON (nút xanh lá): chọn và chỉnh Guide bình thường.
- OFF (nút xám): mọi Guide `overrideDisplayType = 2` (Reference). Người dùng chọn cách này, chấp nhận đường xám/đen. Viewport bỏ qua Guide khi click hay quét chọn, chọn vật phía sau. Guide đang chọn hoặc hilite bị bỏ ra; chọn qua Outliner cũng bị `update()` bỏ ra; `selected_guides()` trả rỗng nên slider không rebuild.
- Create Guide và Set Selected Curves as Guides tự bật lại ON.
- Chuyển sang OFF khi đang ở Create Guide hoặc Grab Guide thì thoát luôn, về tool Select (`guide_tool.exit_tool`, `guide_grab.exit_tool`, gọi trong `hair_tools_logic.set_guide_edit_mode`). Đang ở tool khác thì giữ nguyên tool đó (người dùng yêu cầu 2026-12-18).
- Mở scene thì áp lại kiểu hiển thị theo chế độ hiện tại (callback `kAfterOpen`). Clear Guides tắt `overrideEnabled` nên Guide bị bỏ thẻ cũng hết Reference.

### Slider Guide CVs

- Không chọn Guide: số CV cho guide mới. Đang chọn Guide: kéo để rebuild ngay (từ bản gốc chụp lúc bắt đầu kéo, giữ gốc và ngọn, cả lần kéo là 1 bước undo `MT_RebuildGuide`). Chọn guide thì slider tự hiện số CV.
- "Đang chọn Guide" gồm cả Guide ở chế độ Control Vertex chưa chọn CV nào (`selected_guides` đọc thêm `ls -hilite`).
- `curve -replace` làm Maya bỏ hilite **và tắt kiểu chọn `selectType -ocm -cv`**. Rebuild xong phải bật lại cả hai (`guide_display.capture_hilite_types`, `restore_hilite`). Undo/redo lần rebuild cũng bật lại (job Undo xem `redoName`, job Redo xem `undoName`). Slider cập nhật số CV sau undo/redo qua `evalDeferred`.
- Khi kéo, Guide đang rebuild hiện chấm ở mọi CV kể cả chế độ Object (attr `previewGuides`). **Thả ra thì tắt ngay** (`PREVIEW_HOLD_MS = 0`, người dùng thấy giữ lại gây cảm giác chậm). **Ở chế độ Control Vertex thì chấm phải còn nguyên sau khi thả** (người dùng nhắc).

### Chấm CV

- Chỉ hiện khi Guide ở chế độ Control Vertex (chuột phải chọn Control Vertex, hoặc F8 với kiểu chọn CV): **mọi CV** có chấm màu CV Color, CV đang chọn màu Selected CV. Chế độ Object, Edit Point, Hull thì không có chấm.
- Soft Selection bật: CV trong vùng ảnh hưởng có màu chuyển dần từ CV Color sang Selected CV theo trọng số (`MGlobal.getRichSelection(False)`, chỉ dùng component có `hasWeights`, gom `SOFT_LEVELS = 16` mức).
- Nhận biết chế độ CV: Guide trong hilite list và `_cv_mode()` (F8 xem `selectType -q -cv`, chuột phải xem `selectType -q -ocm -cv`) ghi vào attr `cvMode`. `MGlobal.componentSelectionMask()` không phản ánh mặt nạ `-ocm` nên không dùng.
- Chấm do plugin `SourceCode/Plugins/MT_GuideDots.py` vẽ (API 2.0, `MPxLocatorNode` + `MPxDrawOverride` luôn dirty, `MUIDrawManager.points`, X-ray, không chọn được). Chỉ có 1 node `MTGuideDot|MTGuideDotShape` (attr `dotSize`, `dotColor`, `dotSelColor`, `cvMode`, `previewGuides`), ẩn khỏi Outliner, `setDoNotWrite`, xoá trước khi lưu, `writeRequires` tắt. `guide_display.py` nạp plugin theo `__file__`; mỗi lần `start()` gỡ plugin ra để nạp code mới.

## Git

- `main`: commit `43ca675` (launcher + bộ cài mới), đã push.
- `dev_guide`: commit `ace1626` (Create Guide + HANDOFF.md), đã push, branch nối `origin/dev_guide`.
- `dev_guide`: commit kế sau `ace1626` (hiển thị Guide, Guide Mode, rebuild, chấm CV, Grab Guide), đã push. Người dùng bảo tạm dừng ở đây (2026-12-18).
- `backup_before_restart_20261217_220151/` là untracked, không commit.

## File thêm/sửa trong commit sau ace1626

- `SourceCode/Plugins/MT_GuideDots.py` (mới): plugin vẽ chấm CV và vòng brush Grab, node `mtGuideDots`, typeId `0x0007F1A1` (dải dùng nội bộ), attr `drawDots`, `brush_state()`.
- `SourceCode/Logic/guide_grab.py` (mới): Grab Guide (`start_tool`, `exit_tool`, `get_radius`, `set_radius`, Qt hover filter).
- `SourceCode/Logic/guide_display.py` (mới): optionVar (`get_setting`, `set_setting`), `style_guide_shape` (màu, độ dày, kiểu hiển thị theo Guide Mode), `change_width`, `change_guide_color`, `editing_guides`, `set_edit_guides`; nạp plugin, tạo/xoá node chấm (`update`, `clear`, `change_dot_size`, `change_dot_color`, `change_dot_sel_color`, `set_show_dots`, `pause`); xem trước khi rebuild (`set_preview`, `end_preview`); hilite (`capture_hilite_types`, `restore_hilite`, `remember_rebuild_hilite`, `REBUILD_CHUNK`); theo dõi (`start`, `stop`, `ensure_started`: scriptJob SelectionChanged, SelectModeChanged, SelectTypeChanged, Undo, Redo + callback BeforeSave, AfterSave, AfterOpen).
- `SourceCode/Logic/guide_tool.py`: `mark_as_guide` chỉ gọi `style_guide_shape`; `get_guide_cvs`, `get_new_guide_length`; Rebuild (`selected_guides`, `curve_data`, `cv_count`, `rebuild_guide`, `rebuild_guides`, `is_rebuilding`, `rebuild_drag`, `rebuild_change`); `start_tool` gọi `guide_display.ensure_started()`.
- `SourceCode/Logic/hair_tools_logic.py`: import/reload `guide_display`, `guide_tool`, `guide_grab` theo thứ tự; `grab_guide`, `change_grab_radius`, `set_grab_option`; hàm bọc cho UI (rebuild, màu, độ dày, chấm, `set_guide_edit_mode`, `guide_edit_mode`, `_ensure_guide_edit_mode`...); `clear_guides` trả `lineWidth` về -1.
- `SourceCode/UI/MT_HairTools.py`: bỏ `mt_guide_len`; thêm `mt_guide_mode_btn`, `mt_guide_color`, `mt_guide_width`, `mt_guide_show_dots`, `mt_guide_dot`, `mt_guide_dot_color`, `mt_guide_dot_sel_color`; `mt_guide_cvs` min 4 có drag/change rebuild; scriptJob SelectionChanged/Undo/Redo gắn cửa sổ; cuối `show_ui` gọi `logic.start_guide_display()`.

## Việc đã xong (đã thử trên Maya 2023 có giao diện, trừ khi ghi khác)

- Launcher, bộ cài kéo thả (commit, push). Create Guide (người dùng xác nhận).
- Độ dài guide mới, rebuild 5 -> 9 -> 12 -> 7 giữ gốc, undo đúng (thử bằng `maya.standalone`).
- Chấm CV: Object không chấm; chuột phải Control Vertex thì mọi CV chấm cam; chọn CV thì xanh; Edit Point hết chấm; F8 + CV có chấm; curve thường không có; đổi màu, cỡ áp ngay; dời CV chấm theo; lưu `.ma` không có node chấm và không có `requires`.
- Soft Selection: chọn cv[4] bán kính 4 thì chấm chuyển dần xanh lá, vàng, cam; tắt thì chỉ cv[4] xanh.
- Rebuild: Object kéo tới 8 có 8 chấm, thả ra hết chấm; chế độ CV không chọn CV kéo tới 6 thì rebuild, thả ra vẫn chế độ CV và đủ 6 chấm; undo về 8, redo về 6, vẫn chế độ CV, slider khớp.
- Guide Mode: OFF thì Reference, thoát chế độ CV, click lên chỗ Guide đè lên card thì chọn card, chọn bằng lệnh bị bỏ ra, rebuild không đổi; ON thì click chọn được Guide; Create Guide khi OFF tự bật ON.
- Guide Color áp đúng; cửa sổ tool hiện đủ ô mới.
- Tắt Guide Mode khi đang Create Guide thì về `selectSuperContext`; đang ở Move tool thì không đổi tool; bật lại ON không đổi tool.
- Grab Guide (gọi thẳng hàm bên trong, chưa thử bằng chuột thật): gốc đứng yên, giữ độ dài, Guide mặt sau không bị kéo, undo/redo 1 bước; kéo ngọn chìm vào khối cầu: tắt va chạm thì chìm 2.43, bật thì nằm ngoài mặt 0.035; đổi cỡ bằng chuột giữa cập nhật slider; MouseMove giả lập đặt vòng đúng toạ độ; playblast thấy vòng brush; tắt Guide Mode thì thoát tool, gỡ event filter; tắt chấm CV thì node chỉ còn khi đang Grab.
- Người dùng xác nhận Grab Guide kéo được bằng chuột thật. Phím B (sự kiện Qt giả lập): B + chuột trái đổi cỡ 80 -> 130, Guide không đổi; nhả B thì về kéo Guide; autorepeat không làm mất trạng thái; Shift+B, gõ trong QLineEdit không bị bắt; thoát tool gỡ filter.
- Sửa lỗi `ValueError: not enough values to unpack (expected 3, got 2)` khi kéo bằng Grab (người dùng báo): `_add_preview` của plugin tạo mục 2 phần trong khi `_collect_points` đọc 3 phần (từ lúc thêm Soft Selection). Lỗi cũng làm hỏng chấm xem trước khi kéo slider Guide CVs. Giờ dùng `_entry`. Đã tái hiện lỗi với bản cũ và kiểm tra bản mới bằng mayapy gọi thẳng `guide_cv_points`; ảnh chụp giữa lúc Grab thấy đủ 5 chấm.
- Grab theo đường curve và che khuất: brush 15 pixel đặt giữa hai CV giờ kéo được (trước 0.01, nay 0.29, 1.0, 0.93); Guide đỉnh đầu với camera thấp kéo được, gốc yên, độ dài giữ; Guide khuất sau khối cầu trùng vị trí màn hình với Guide trước không bị kéo theo.
- Người dùng xác nhận B + chuột trái đổi được cỡ. Sửa vòng không cập nhật lúc kéo: gọi đổi cỡ liên tiếp không qua idle rồi đọc `readColorBuffer`, thấy vòng 140 rồi 330 kèm số, thả ra mất số.
- Maya tự đánh dấu scene modified khi chọn CV trên giao diện, kể cả không có tool: không phải lỗi của tool.

## Việc chưa xong

- **Người dùng thử lại bản mới nhất**: Guide Mode, soft selection, rebuild ở chế độ CV, chấm tắt ngay khi thả ở chế độ Object (mở lại cửa sổ tool bằng nút shelf là đủ). Chưa kiểm chứng bằng thao tác chuột thật: kéo slider, colorSliderGrp, chấm bám theo CV khi kéo bằng move tool.
- Chưa thử bằng chuột thật: các bản sửa Grab Guide cuối cùng (vòng brush đổi cỡ theo thời gian thực, sửa ValueError, kéo theo đường curve và lọc che khuất).
- Có thể thêm lựa chọn phạm vi bút Screen/World (hình cầu 3D) nếu người dùng muốn.
- Nâng cấp Generation và tạo card.

## Cách đã thử nhưng thất bại

- Copilot viết Create Guide: `x, y = cmds.draggerContext(..., anchorPoint=True)` lỗi vì lệnh trả về 3 số, `try/except` nuốt lỗi. Đã sửa.
- Copilot dùng `space='screen'` và `M3dView.viewToWorld` theo pixel: lệch khi Windows scale màn hình. Thay bằng `space='world'`, `projection='viewPlane'` và tia từ camera (`_mouse_ray`).
- Ý người dùng về chấm CV đã hiểu sai 2 lần: (1) chấm ở mọi CV khi chọn cả curve ở chế độ Object; (2) chỉ chấm ở CV đang chọn. Ý đúng: chấm ở mọi CV khi ở chế độ Control Vertex, CV chọn đổi màu.
- Chấm bằng cube nhỏ bật `displayVertices`: VP2 vẽ vertex bằng màu chung trong Preferences, không theo `overrideColorRGB`, gán `initialShadingGroup` cũng không đổi. Đã chuyển sang plugin.
- Chỉ bật lại hilite sau rebuild: Guide vẫn mất chế độ CV vì `selectType -ocm -cv` bị tắt. Phải bật lại cả kiểu chọn.
- Kiểu Reference và Template đều làm Guide mất màu (xám). Người dùng chấp nhận Reference cho Guide Mode OFF.

## Lỗi còn tồn / rủi ro

- `cmds.ls('*.isHairFlowGuide')` chỉ tìm ở namespace gốc (quy ước cũ).
- `get_new_guide_length` duyệt mọi guide mỗi lần click; Guide Mode OFF thì mỗi lần đổi vùng chọn duyệt mọi guide: vài trăm guide vẫn ổn.
- Undo/redo nhiều lần rebuild liên tiếp chỉ nhớ hilite của lần rebuild gần nhất.
- Chấm là locator: Show > Locators tắt hoặc đang Isolate Select thì chấm không hiện.
- Bản Maya cũ không có `lineWidth`, `hiddenInOutliner`: code kiểm tra trước khi dùng. Plugin cần API 2.0 có `MPxDrawOverride` (Maya 2016+); `beginDrawable(kNonSelectable)`, `beginDrawInXray` có dự phòng.

## Bước tiếp theo

1. Người dùng đã bảo tạm dừng và commit, push (2026-12-18). Lần sau hỏi kết quả dùng thử Grab Guide bằng chuột thật, sửa nếu còn lỗi.
2. Khi xong phần Guide: merge `dev_guide` vào `main` nếu người dùng đồng ý.
3. Hỏi hướng nâng cấp Generation và tạo card (dùng code backup làm nền hay viết lại).

## Quy ước cần nhớ

- Trả lời tiếng Việt, gọi người dùng "anh yêu", tự xưng "thần thiếp".
- Code Maya tương thích Python 2.7 và 3.x, file có `# -*- coding: utf-8 -*-`, comment tiếng Việt có dấu. File UI `MT_HairTools.py` dùng CRLF, giữ nguyên khi sửa.
- Thử không cần giao diện: `PYTHONIOENCODING=utf-8 "/c/Program Files/Autodesk/Maya2023/bin/mayapy.exe"` với `maya.standalone`.
- Thử có giao diện: `maya.exe -noAutoloadPlugins -command "python(\"exec(open('<script>').read())\")"`. Script thử viết trong scratchpad, **chỉ dùng chữ ASCII** (`open().read()` đọc bằng cp1252, có tiếng Việt là lỗi mà không báo). Nối các bước bằng `evalDeferred` hoặc `QTimer.singleShot`, cuối gọi `cmds.quit(force=True)` (không dùng `os._exit`, process sẽ kẹt). Chụp viewport bằng `cmds.playblast(format='image', offScreen=True, ...)` (playblast tạo 1 bước undo trống, đừng chụp ngay trước khi thử undo). Click chọn giả lập bằng `om.MGlobal.selectFromScreen` với toạ độ từ `M3dView.worldToView`. Chụp cửa sổ tool bằng `QWidget.grab()`. Lệnh chạy `maya.exe` thỉnh thoảng trả 127 hoặc 1, chạy lại là được.
- Lỗi Python trong plugin vẽ (prepareForDraw) chỉ in ra Script Editor, không lọt vào log của script thử; `scriptEditorInfo -historyFilename` cũng không ghi ra ngay. Muốn bắt lỗi thì gọi thẳng hàm của plugin (nạp file bằng `importlib.util.spec_from_file_location` trong mayapy).
- Script thử dùng chung prefs với Maya của người dùng: trả optionVar, softSelect về như cũ. Chỉ tắt process Maya mình mở (người dùng thường đang mở một Maya khác).
- Tài liệu không dùng dấu chấm giữa (U+00B7).
