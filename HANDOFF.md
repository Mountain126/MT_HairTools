# HANDOFF - MT_HairTools

Cập nhật: 2026-12-18

## Mục tiêu

Nâng cấp mục "3. Guides & Generation" của MT_HairTools. Thứ tự:

1. Tạo guide dễ hơn: nút "Create Guide" click cắm guide lên bề mặt Proxy (giống Add Guide của XGen). **Đã chạy được trong Maya (người dùng xác nhận).**
2. Hiển thị và chỉnh guide: rebuild số CV, màu và độ dày đường guide, chấm CV to, soft selection, nút bật tắt chế độ Guide. **Đã viết xong và thử trên Maya có giao diện, chờ người dùng thử lại bản mới nhất.**
3. Generate Curves theo Density Mask tô bằng bút (giống XGen). **Đã viết xong, thử bằng mayapy và Maya có giao diện (gọi thẳng hàm), chờ người dùng thử bằng chuột thật.**
4. Sau đó tạo card. Bản cũ có sẵn `hair_guide_cards.py`, `hairCardCurve.py` và 2 file UI trong `backup_before_restart_20261217_220151/`. Chưa chốt dùng làm nền hay viết lại, phải hỏi người dùng.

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
- **Không có dòng ghi chú dưới hàng nút** (người dùng yêu cầu 2026-12-18): hướng dẫn nằm trong tooltip của nút và bảng Tool Settings. Dòng ghi chú dài từng kéo cửa sổ rộng ra 578 và Maya nhớ lại qua `windowPrefs`, nên `show_ui` đưa chiều rộng đã nhớ về `winWidth` (380) mỗi lần mở, giữ chiều cao và vị trí. Đã đo: cửa sổ mở rộng 388 (vừa đủ nội dung), phần 3 cần 370.

### Grab Guide (người dùng yêu cầu 2026-12-18)

- Nút "Grab Guide" (xanh dương) nằm giữa Create Guide và Guide Mode, hàng 3 nút rộng 109. Code ở `SourceCode/Logic/guide_grab.py`, context `MT_GrabGuideCtx`.
- Brush giống Grab của Sculpt: kéo chuột trái thì CV trong vòng brush (pixel màn hình) dời theo, falloff smoothstep ngược; cv[0] luôn đứng yên. Mặt phẳng kéo vuông góc hướng nhìn, đi qua CV chịu ảnh hưởng mạnh nhất. Mỗi lần kéo là 1 bước undo (`MT_GrabGuide`).
- Phạm vi tính theo màn hình (vòng tròn pixel, không xét độ sâu), tác động mọi Guide đang hiện (không chỉ Guide đang chọn). Đã giải thích cho người dùng, có thể thêm lựa chọn Screen/World (hình cầu 3D) nếu người dùng muốn, chưa chốt.
- Mức ảnh hưởng của CV = lớn nhất giữa: (a) CV nằm trong vòng; (b) qua đường curve: lấy mẫu `SAMPLES_PER_SPAN = 10` điểm mỗi span, điểm mẫu trong vòng truyền ảnh hưởng về các CV theo hàm cơ sở B-spline (Cox-de Boor, knot Maya thêm 1 knot mỗi đầu), chuẩn hoá theo hàm lớn nhất. Mặt phẳng kéo đi qua điểm trên curve gần tâm brush nhất.
- Lọc che khuất: bắn tia từ camera tới từng điểm (CV hoặc điểm mẫu), Proxy chắn trước (sai số 0.5% đường chéo bbox) thì bỏ điểm đó. Thay cho cách cũ lọc theo pháp tuyến Proxy tại gốc: người dùng báo nhiều Guide nhìn thấy mà không kéo được, do (1) brush nằm trên đoạn curve giữa hai CV cách xa, (2) Guide ở vùng viền (đỉnh đầu khi camera thấp) có gốc hơi quay lưng. Đã tái hiện cả hai rồi sửa.
- Ô tick "Giữ độ dài Guide" (`grabKeepLength`, mặc định bật): kéo từng đoạn về độ dài cũ từ gốc ra ngọn. "Không đâm vào Proxy" (`grabCollide`, mặc định bật): CV nằm trong Proxy (theo pháp tuyến điểm gần nhất) được đẩy ra ngoài cách mặt 0.2% đường chéo bounding box.
- Slider "Grab Radius" (`grabRadius`, mặc định 80 pixel). **Giữ B + kéo chuột trái sang ngang** để đổi cỡ như bút Sculpt của Maya (người dùng yêu cầu); (chuột giữa không còn đổi cỡ, giờ dùng để dời Guide); tâm vòng đứng yên, thả ra thì lưu và cập nhật slider. Khi đổi cỡ phải vẽ lại ngay bằng `M3dView.refresh(False, True)` (`show_brush(..., force=True)`): chỉ `scheduleRefresh` thì trong lúc giữ chuột Maya không vẽ, vòng chỉ đổi khi thả (người dùng báo lỗi này). Trong lúc kéo hiện số bán kính (pixel) phía trên vòng (`label`, plugin vẽ bằng `text2d`), thả ra thì tắt số.
- Phím B: `draggerContext` không biết phím đang giữ nên dùng Qt event filter gắn vào `QApplication` khi vào tool (`_ResizeKeyFilter`, gỡ khi thoát). Nhận `ShortcutOverride` và `KeyPress` của B để hotkey B của Maya (`artisanModifyUpperRadius_press`) không chạy; bỏ qua khi có Ctrl/Shift/Alt hoặc đang gõ trong QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox; `ApplicationDeactivate` thì coi như đã nhả B.
- Vòng brush do plugin vẽ (`circle2d`). Vị trí vòng không ghi vào attr mà để trong module dùng chung `sys.modules['MT_GuideDots_state']`, nên không vào undo, không làm scene modified. Khi chưa bấm chuột, vòng đi theo con trỏ nhờ Qt event filter gắn vào widget của mọi modelPanel (`M3dView.widget()`), đổi toạ độ Qt sang pixel viewport bằng `devicePixelRatioF` và `portHeight`.
- Ở Grab Guide thì node chấm luôn tồn tại dù tắt "Hiện chấm CV"; khi đó attr `drawDots` = False để chỉ vẽ vòng brush. Trong lúc kéo, các Guide đang bị kéo hiện chấm ở mọi CV (`set_preview`).
- Grab Guide tự bật Guide Mode ON; tắt Guide Mode thì thoát Grab Guide.
- **Shift + kéo chuột trái: relax CV** (người dùng yêu cầu 2026-12-18, thay cho ý ban đầu "kéo dài CV": kéo dài thì đã có sẵn bằng cách tắt "Giữ độ dài Guide", relax để dàn lại CV bị giãn lệch). Mỗi lần chuột di chuyển: lấy lại các Guide trong vòng brush (cùng cách tính mức ảnh hưởng và lọc che khuất như Grab), mỗi CV đi `RELAX_STRENGTH = 0.3` x mức ảnh hưởng tới vị trí cách đều trên đường gấp khúc nối các CV (`_relax_targets`), nên giữ dáng; gốc và ngọn đứng yên. Bật "Giữ độ dài" thì co giãn đều các đoạn về độ dài đường gấp khúc trước bước đó (`_restore_length`); "Không đâm vào Proxy" vẫn áp. Cả lần kéo là 1 bước undo `MT_RelaxGuide`, Guide đã relax hiện chấm mọi CV trong lúc kéo.
- **Phạm vi brush** (người dùng yêu cầu 2026-12-18): không chọn Guide nào thì như cũ (mọi Guide đang hiện); đang chọn Guide (`guide_tool.selected_guides()`: transform, shape, CV, group chứa Guide, Guide trong hilite list) thì Grab và Relax chỉ tác động các Guide đó (`_brush_scope`, tham số `only` của `_collect_strands`).
- **Ctrl + kéo: bỏ chọn** Guide brush quét qua; **Ctrl + Shift + kéo: chọn thêm**, không thoát tool. Cả lần quét 1 bước undo `MT_GuideSelect`. Quét chọn tính cả khi chỉ chạm gốc (`touch_root=True`). Bỏ chọn: bỏ transform, shape, CV khỏi vùng chọn và unhilite; group chứa Guide đang chọn thì đổi thành chọn từng Guide còn lại. Chọn thêm: nếu đang có Guide ở chế độ Control Vertex thì `hilite` Guide mới, không thì `select -add`.
- **Bút quét chọn có cỡ riêng** (người dùng yêu cầu 2026-12-18): slider "Select Radius" (`mt_grab_select_radius`, optionVar `grabSelectRadius`, mặc định 30 pixel) ngay dưới Grab Radius. Rê chuột hoặc nhấn Ctrl thì vòng đổi sang cỡ này, nhả Ctrl về cỡ Grab. Đổi cỡ: giữ Ctrl (hoặc Ctrl + Shift) + B rồi kéo chuột trái; không giữ Ctrl thì đổi cỡ Grab như cũ. Phím B giờ được nhận cả khi giữ Ctrl, Shift (chỉ bỏ qua khi có Alt); việc đổi cỡ nào xét bằng `getModifiers` lúc bấm chuột. Code: `get_radius(select)`, `set_radius(value, select)`, `RADIUS_SETTINGS`, `_begin_resize(..., action)`, `set_brush_color(..., radius=)`, `hair_tools_logic.change_grab_select_radius`.
- Phím lúc bấm chuột đọc bằng `cmds.getModifiers()` (Shift = 1, Ctrl = 4) và `_action(shift, ctrl)`: grab, relax, deselect, select. `_press(..., action)`.
- Màu vòng brush: vàng kéo, xanh lơ relax (`RELAX_BRUSH_COLOR`), đỏ bỏ chọn (`DESELECT_BRUSH_COLOR`), xanh lá chọn thêm (`SELECT_BRUSH_COLOR`). Lúc rê chuột theo `event.modifiers()`; lúc nhấn/nhả Shift hoặc Ctrl thì trạng thái của chính phím đó lấy theo loại sự kiện (Qt đảo cờ của phím đó trong `modifiers()`). `guide_display.show_brush(..., color=)`, `set_brush_color`.
- **Kéo chuột giữa: dời Guide trên bề mặt Proxy** (người dùng yêu cầu 2026-12-18, thay cho chuột giữa đổi cỡ). Lúc bấm lấy các Guide chạm vòng brush Grab (`touch_root=True`, trong phạm vi đang chọn, lọc che khuất), chụp vector từ gốc tới từng CV và pháp tuyến Proxy tại gốc. Mỗi lần kéo: điểm trên Proxy dưới con trỏ (`_surface_point`: tia trúng Proxy, hụt thì điểm gần nhất với chỗ tia cắt mặt phẳng nhìn qua điểm trước đó), dời gốc thêm đúng bước đó rồi đưa về điểm gần nhất trên Proxy (đi từng bước nên bám được mặt cong), dáng xoay `MQuaternion(pháp tuyến lúc bấm, pháp tuyến mới)` như Create Guide; "Không đâm vào Proxy" áp cho các CV sau gốc; pivot về gốc. Vòng cam `MOVE_BRUSH_COLOR`, 1 bước undo `MT_MoveGuide`. Code: `_begin_move`, `_drag_move`, `_move_strand`.

### Icon trên Toolbox và bảng Tool Settings (người dùng yêu cầu 2026-12-18)

- Icon `icons/MT_CreateGuide.png`, `icons/MT_GrabGuide.png` (32 pixel, kèm `_150`, `_200`), vẽ bằng `Tools/MakeIcons/make_guide_icons.py` (chạy bằng mayapy, Qt offscreen). Gán bằng `draggerContext -image1 guide_display.icon_path(...)` (đường dẫn đầy đủ tính từ `__file__`, Maya hiện được). Bộ cài chép cả thư mục `icons/` nên không cần thêm gì.
- `draggerContext` thuộc lớp `defaultTool` (`contextInfo -c`), Tool Settings gọi `defaultToolValues <ctx>`. `SourceCode/Logic/guide_tool_settings.py` ghi đè proc này (`install()`, gọi trong `hair_tools_logic.create_guide`/`grab_guide` trước khi đổi tool): ctx của mình thì `show(ctx)` dựng `columnLayout MT_GuideToolSettings` trong `toolPropertyWindow -q -location`, đặt tên tool, nút Reset Tool trả thiết lập về mặc định (`reset_tool`); ctx khác chạy y logic `defaultToolValues.mel` gốc. Proc chỉ gọi module đã có trong `sys.modules`, không import.
- Create Guide: slider Guide CVs (Guide mới) và hướng dẫn. Grab Guide: Grab Radius, Select Radius, Giữ độ dài, Không đâm vào Proxy và hướng dẫn phím.
- Đồng bộ hai nơi: `guide_display.SETTING_CONTROLS` + `sync_controls(key, value, skip)`; hàm logic nhận `source` để không sửa lại ô đang kéo. Thiết lập mới `guideCVs` (mặc định 5): `guide_tool.get_guide_cvs()` đọc thiết lập này; `set_new_guide_cvs` lưu và cập nhật slider (slider ở cửa sổ tool chỉ cập nhật khi không chọn Guide). Slider Guide CVs ở cửa sổ tool: không chọn Guide thì kéo là đổi `guideCVs`; bỏ chọn hết Guide thì slider về `guideCVs`.

### Generate Curves theo Density Mask (người dùng yêu cầu 2026-12-18)

- Bỏ cách cũ bắt chọn Face. Giờ giống XGen: tô Density Mask lên Proxy rồi sinh Curve, dáng và độ dài nội suy từ Guide. Người dùng thiên về tô trực tiếp, nhập ảnh greyscale là phụ.
- Code: `SourceCode/Logic/hair_generate.py` (mới). Hàm bọc trong `hair_tools_logic.py`: `paint_density_mask`, `fill_density_mask`, `invert_density_mask`, `smooth_density_mask`, `delete_density_mask`, `import_density_mask`, `generate_curves(count, cvs, length_random)` (bỏ trống thì đọc optionVar), `set_generate_setting`.
- Mask: attr `doubleArray` `mtDensityMask` trên shape của Proxy (mỗi đỉnh một giá trị 0..1, lưu cùng scene), mới tạo là đen 0. Số đỉnh đổi thì cắt hoặc thêm đen và cảnh báo. Tô bằng Paint Attributes Tool của Maya: `makePaintable`, `source "artAttrCreateMenuItems.mel"` rồi `artSetToolAndSelectAttr("artAttrCtx", "mesh.<shape>.mtDensityMask")`, bật `colorfeedback`, kẹp 0..1, mở `toolPropertyWindow`. Độ phân giải Mask = số đỉnh của Proxy.
- Nhập ảnh: `MImage` + `ctypes.string_at(pixels())`, độ sáng 0.299/0.587/0.114, hàng 0 của MImage là đáy ảnh (khớp v = 0, đã thử). Lấy mẫu song tuyến theo UV từng face-vertex, đỉnh trên seam lấy trung bình. Proxy không có UV thì báo lỗi.
- Rải gốc: tam giác có trọng số diện tích x mật độ, lấy `5 x số Curve` điểm ứng viên (loại theo mật độ nội suy tại điểm), rồi Weighted Sample Elimination (Yuksel 2015) còn đúng số Curve; bán kính cặp điểm co giãn theo 1 / căn mật độ (mật độ tối thiểu 0.05). Curve Count là tổng số, Mask chỉ quy định chỗ dày chỗ thưa. Đang chọn Face của Proxy thì chỉ sinh trên Face đó (nhân với Mask nếu có). Không chọn Face mà chưa có Mask hoặc Mask đen hết thì cảnh báo.
- Dáng: mỗi Guide lấy `cvs - 2` điểm cách đều theo độ dài trong hệ trục riêng (Y pháp tuyến Proxy, X hướng ngọn chiếu lên mặt tiếp tuyến). Trộn 4 Guide gần nhất bằng Shepard có bán kính (trọng số về 0 khi Guide rời nhóm gần nhất, để dáng chuyển mượt). Chưa có Guide thì mọc thẳng theo pháp tuyến dài 15% đường chéo Proxy.
- Curve dựng bằng edit point (đi qua các điểm, số CV = `cvs`), gốc trùng cv[0], pivot ở gốc. `fit_outside`: dựng curve tạm trong bộ nhớ (`MFnNurbsCurveData`, phải giữ biến data, không thì curve hỏng), lấy 4 mẫu mỗi đoạn, mẫu chìm thì nâng hai điểm đầu đoạn theo pháp tuyến, tối đa 4 lần; rồi `cmds.curve(point=, knot=)` từ đúng curve đã kiểm tra. `MMeshIntersector` trả điểm theo object space: phải nhân `inclusiveMatrix`, pháp tuyến nhân nghịch đảo chuyển vị.
- **Xem thử và Apply** (người dùng yêu cầu 2026-12-18, vì tô Mask, đổi thông số, chỉnh Guide rồi Generate lại nhiều lần sẽ sinh Curve thừa): Generate sinh vào group xem thử `GeneratedHair_Preview_GRP` (attr `mtGeneratePreview`), Generate lại thì xoá group xem thử cũ trong cùng bước undo `MT_GenerateCurves`. Nút **APPLY** (`apply_preview`, undo `MT_ApplyCurves`): thoát tool tô nếu đang tô, bỏ attr, đổi tên group thành `GeneratedHair_GRP#`, **xoá Density Mask**, hiện `inViewMessage`. Chuột phải APPLY: Discard Preview (`discard_preview`, giữ Mask).
- Generate khi chưa có Mask (và không chọn Face): `hair_generate.MaskMissing`, `hair_tools_logic._warn_mask_missing` hiện `confirmDialog` giải thích mỗi lần Apply là xoá Mask để bắt đầu lần Generate mới, nút "Paint Mask" mở tool tô luôn.
- Curve tên `hairCurve#`, thanh tiến trình chính, Esc dừng giữa chừng. Guide Mode ON thì không chọn Curve mới (`select=False`).
- UI phần 3 (dưới các ô hiển thị Guide): 1 dòng chữ, hàng 3 nút Paint Mask (cam, chuột phải mở menu Mask), Import Image (chuột phải mở menu Mask), Mask Tools (chuột trái hoặc phải mở menu: Fill trắng, Fill đen, Invert, Smooth, Delete Mask); slider Curve Count (`mt_gen_count`, optionVar `genCount` 200), Curve CVs (`mt_gen_cvs`, `genCVs` 6), Length Random % (`mt_gen_length_random`, `genLengthRandom` 10); hàng GENERATE CURVES (xanh dương, 62%) và APPLY (xanh lá). Hotkey `MT_GenerateHair_RTC` gọi `generate_curves()` không tham số vẫn chạy.
- Sau khi sửa Mask bằng nút, nếu đang ở Paint Attributes Tool thì `setToolTo` lại ctx để vẽ lại màu.

### Guide Mode

- ON (nút xanh lá): chọn và chỉnh Guide bình thường. **Curve thường (không phải Guide) bị khoá** (người dùng yêu cầu 2026-12-18): `guide_display.apply_curve_lock` đặt `overrideDisplayType = 2` (Reference) cho shape có displayType 0, bỏ qua curve đang Template/Reference sẵn; `update()` bỏ curve thường và CV của chúng khỏi vùng chọn và hilite (`_drop_plain_curves_from_selection`, transform chỉ bị bỏ khi mọi shape là curve thường). Curve mới tạo khi ON: `MDGMessage.addNodeAddedCallback(..., 'nurbsCurve')` gom `MObjectHandle` rồi `evalDeferred(_lock_new_curves)`. OFF thì mở khoá: displayType 2 về 0, các ô override khác đều mặc định thì tắt `overrideEnabled` (curve người dùng tự đặt Reference cũng bị mở, chấp nhận). Mở scene áp lại theo chế độ. Khoá và mở khoá không vào undo.
- `set_guides` đánh dấu Guide trước rồi mới bật ON (bật trước thì curve đang chọn bị khoá và bỏ chọn). Muốn chọn curve thường để Set as Guides thì phải tắt Guide Mode. `clear_guides` tắt cả `overrideRGBColors` và khoá Guide cũ nếu đang ON.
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
- Shift relax (gọi thẳng `_press(..., 'relax')` và `_drag_relax` trên Maya có giao diện): Guide thẳng có đoạn 1, 0.5, 0.5, 5 thành khoảng 1.75 đều, gốc và ngọn yên, undo/redo 1 bước; vòng brush xanh lơ; nhấn/nhả Shift (QKeyEvent giả lập) đổi màu đúng. Guide cong (mayapy): bật giữ độ dài thì độ dài đường gấp khúc giữ nguyên 5.6532, tắt thì ngắn đi chút ít do cắt góc.
- Phạm vi và quét chọn (3 Guide, gọi thẳng hàm trên Maya có giao diện): không chọn thì Grab kéo cả 3; chọn Guide giữa thì chỉ Guide giữa; Relax cũng chỉ Guide đang chọn; Ctrl quét Guide trái bỏ chọn đúng, undo chọn lại; Ctrl + Shift quét từ phải sang trái chọn thêm đủ 3, undo về 1; chọn group rồi Ctrl quét thì còn 2 Guide; chế độ CV: chọn thêm thì Guide mới vào hilite, bỏ chọn thì unhilite; màu vòng đổi đúng khi nhấn/nhả Ctrl, Shift. `undoInfo -q -undoName` trả rỗng sau các chunk này nhưng undo vẫn đúng 1 bước.
- Cỡ bút chọn riêng (Maya có giao diện, mở cửa sổ tool thật): slider Select Radius có; Grab 120, Select 20: vòng quét có bán kính 20, Ctrl quét cạnh Guide trái chỉ bỏ chọn Guide trái (Guide giữa cách 102 pixel); B + Ctrl kéo thì Select 20 -> 45, Grab giữ 120, slider cập nhật; chuột giữa không Ctrl thì Grab 120 -> 100, Select giữ 45; nhấn Ctrl vòng thành 45 màu đỏ, nhả về 100 màu vàng; Ctrl + B nhận, Alt + B không.
- Icon và Tool Settings (Maya có giao diện): ô tool trên Toolbox hiện icon Grab rồi Create (chụp Toolbox); `toolPropertyWindow` chọn tab `MT_GuideToolSettings`, tên "Grab Guide"/"Create Guide", đủ ô; đổi cỡ ở Tool Settings thì slider cửa sổ tool theo và ngược lại; Reset Tool về 80/30/bật; Guide CVs: không chọn Guide thì slider cửa sổ tool theo (8), chọn Guide thì không đổi; draggerContext khác vẫn ra tab `defaultTool` không lỗi.
- Chuột giữa dời Guide (quả cầu, camera chéo, gọi thẳng hàm): gốc từ (0, 5, 0) tới (3.41, 3.64, 0.33) vẫn nằm trên Proxy (khoảng cách 0), độ dài các đoạn giữ nguyên, đoạn đầu trùng pháp tuyến mới, pivot ở gốc, Guide khác không đổi, cỡ bút không đổi, undo 1 bước; kéo ra ngoài viền quả cầu (tia hụt) gốc vẫn bám mặt; đang chọn Guide khác thì bấm lên Guide này không dời gì.
- Generate Curves (mayapy, khối cầu có translate, scale lệch, xoay): chưa có Mask thì báo lỗi; Mask nửa trên trắng, dải xám 0.3, dưới đen: 300 Curve đều nằm trên mặt, không có gốc ở vùng đen; khoảng cách gốc gần nhất nhỏ nhất 0.454 (rải ngẫu nhiên thuần 0.049); Curve theo hướng Guide 177/177; Curve trùng gốc Guide thì khớp dáng Guide (sai số 0); Guide cắm chìm sâu 0.9 vào Proxy mà Curve sinh ra 0/3800 mẫu chìm; chọn 80 Face thì chỉ sinh trên đó; undo 1 bước xoá hết; 1000 Curve 0.56 giây. Nhập ảnh gradient vào polyPlane: đỉnh UV (0, 0) nhận màu đáy ảnh.
- Xem thử, Apply, khoá curve (mayapy và Maya có giao diện): Generate 100 rồi 150 còn đúng 150 trong 1 group xem thử, undo về 100, redo 150; Apply: group thành `GeneratedHair_GRP1`, Mask xoá, undo có lại Mask và group xem thử; Generate khi không có Mask hiện hộp thoại, không sinh; lần Generate mới không đụng group đã Apply; Discard xoá Curve xem thử. ON: curve vẽ mới tự thành Reference sau idle, `select` curve thường bị bỏ ra, Curve Generate ra bị khoá và không được chọn; curve có màu override giữ màu; Template giữ nguyên; Guide Normal. OFF: mở khoá về như cũ, chọn được curve. Hàng GENERATE / APPLY vừa khung, cửa sổ vẫn rộng 388.
- Maya có giao diện: Paint Mask vào `artAttrContext`, attr `mesh.headShape.mtDensityMask`, có `colorfeedback`, Proxy được chọn; Flood Value 1 ghi đủ 572 đỉnh = 1; playblast thấy Mask trắng đen đúng; nút Generate trong cửa sổ tool sinh 200 Curve; cửa sổ vẫn rộng 388.

## Việc chưa xong

- **Người dùng thử lại bản mới nhất**: Guide Mode, soft selection, rebuild ở chế độ CV, chấm tắt ngay khi thả ở chế độ Object (mở lại cửa sổ tool bằng nút shelf là đủ). Chưa kiểm chứng bằng thao tác chuột thật: kéo slider, colorSliderGrp, chấm bám theo CV khi kéo bằng move tool.
- Chưa thử bằng chuột thật: các bản sửa Grab Guide cuối cùng (vòng brush đổi cỡ theo thời gian thực, sửa ValueError, kéo theo đường curve và lọc che khuất), Shift relax, phạm vi theo vùng chọn, Ctrl / Ctrl + Shift quét chọn (`getModifiers` khi bấm thật cần người dùng xác nhận). Double-click ô tool trên Toolbox để mở Tool Settings cũng chưa thử bằng chuột thật. Các phần này (cả icon, Tool Settings) chưa commit.
- Có thể thêm lựa chọn phạm vi bút Screen/World (hình cầu 3D) nếu người dùng muốn.
- Người dùng thử Paint Mask, Import Image, menu Mask Tools (popupMenu chuột trái trên nút chưa bấm thử thật), Generate, Apply, khoá curve khi Guide Mode ON bằng chuột thật (click xuyên curve Reference tới Guide chưa thử bằng chuột). Phần Generate chưa commit.
- Có thể thêm sau: hiện Mask khi không ở tool tô, nhiều Mask, Mask cho độ dài, lấy mẫu ảnh trực tiếp tại gốc Curve (độ phân giải cao hơn số đỉnh).
- Tạo card.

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

1. Người dùng thử Shift relax và Grab Guide bằng chuột thật, sửa nếu còn lỗi, rồi commit khi người dùng bảo.
2. Khi xong phần Guide: merge `dev_guide` vào `main` nếu người dùng đồng ý.
3. Người dùng thử Generate Curves theo Mask, chỉnh theo phản hồi, commit khi người dùng bảo.
4. Hỏi hướng tạo card (dùng code backup làm nền hay viết lại).

## Quy ước cần nhớ

- Trả lời tiếng Việt, gọi người dùng "anh yêu", tự xưng "thần thiếp".
- Code Maya tương thích Python 2.7 và 3.x, file có `# -*- coding: utf-8 -*-`, comment tiếng Việt có dấu. File UI `MT_HairTools.py` dùng CRLF, giữ nguyên khi sửa.
- Thử không cần giao diện: `PYTHONIOENCODING=utf-8 "/c/Program Files/Autodesk/Maya2023/bin/mayapy.exe"` với `maya.standalone`.
- Thử có giao diện: `maya.exe -noAutoloadPlugins -command "python(\"exec(open('<script>').read())\")"`. Script thử viết trong scratchpad, **chỉ dùng chữ ASCII** (`open().read()` đọc bằng cp1252, có tiếng Việt là lỗi mà không báo). Nối các bước bằng `evalDeferred` hoặc `QTimer.singleShot`, cuối gọi `cmds.quit(force=True)` (không dùng `os._exit`, process sẽ kẹt). Chụp viewport bằng `cmds.playblast(format='image', offScreen=True, ...)` (playblast tạo 1 bước undo trống, đừng chụp ngay trước khi thử undo). Click chọn giả lập bằng `om.MGlobal.selectFromScreen` với toạ độ từ `M3dView.worldToView`. Chụp cửa sổ tool bằng `QWidget.grab()`. Lệnh chạy `maya.exe` thỉnh thoảng trả 127 hoặc 1, chạy lại là được.
- Lỗi Python trong plugin vẽ (prepareForDraw) chỉ in ra Script Editor, không lọt vào log của script thử; `scriptEditorInfo -historyFilename` cũng không ghi ra ngay. Muốn bắt lỗi thì gọi thẳng hàm của plugin (nạp file bằng `importlib.util.spec_from_file_location` trong mayapy).
- Script thử dùng chung prefs với Maya của người dùng: trả optionVar, softSelect về như cũ. Chỉ tắt process Maya mình mở (người dùng thường đang mở một Maya khác).
- Tài liệu không dùng dấu chấm giữa (U+00B7).
