# HANDOFF - MT_HairTools

Cập nhật: 2026-12-26 (Fit To Hair Block, Card Layers bằng card GS CurveTools, Smooth % của bút Grab, đã gộp vào `main`)

## Mục tiêu

Nâng cấp phần Guide và Generate của MT_HairTools (Maya 2023, hair card). Thứ tự:

1. Create Guide: click cắm Guide lên bề mặt Proxy (giống Add Guide của XGen). **Người dùng đã xác nhận chạy được.**
2. Hiển thị và chỉnh Guide: rebuild số CV, màu và độ dày, chấm CV to, soft selection, Guide Mode, Grab. **Đã thử trên Maya có giao diện; Grab người dùng đã kéo được bằng chuột thật.**
3. Generate Curves theo Density Mask, Curve bám Guide theo thời gian thực, Rebind, Grab và ô CVs dùng cho mọi curve, Duplicate giữ thuộc tính, mục Display riêng. **Đã viết, thử bằng script trên mayapy và Maya có giao diện, chờ người dùng thử bằng chuột thật. Đã commit.**
3b. Wave & Curl (lượn sóng, xoắn lò xo) cho Curve Generate, vẫn bám Guide (người dùng duyệt 2026-12-19: thông số chung mỗi lần Generate, tự tăng số CV, co trục giữ độ dài). **Đã viết, thử bằng mayapy và Maya có giao diện, chờ người dùng thử. Đã commit.**
3c. Mục 5: bỏ nút Random Flip UV; Align To Guides chỉ uốn hướng chính, giữ sóng, xoắn của Curve. **Đã viết, thử bằng mayapy, chờ người dùng thử. Đã commit.**
3d. Ô Wave & Curl chỉ tác động Curve Generate đang chọn, không chọn thì mọi Curve Generate trong scene (người dùng yêu cầu 2026-12-19). Plugin `MT_HairFollow` 1.3 thêm thông số riêng từng Curve. **Đã viết, thử bằng mayapy, chờ người dùng thử. Đã commit.**
3e. Mọi ô sóng, xoắn mặc định 0, Generate luôn ra Curve thẳng; thêm Clump (chụm thành lọn theo Guide chính, mức chụm, số lọn; người dùng đã bỏ Clump Random) (người dùng yêu cầu 2026-12-19). Plugin 1.4. **Đã viết, thử bằng mayapy và mở cửa sổ trên Maya có giao diện, chờ người dùng thử. Đã commit.**
4. **Card: bản đầu đã viết (2026-12-19), thử bằng mayapy và Maya có giao diện, chờ người dùng thử. Chưa commit.** Người dùng chốt 2026-12-19:
   - Lấy `backup_before_restart_20261217_220151/SourceCode/Logic/hairCardCurve.py` làm nền (node dựng plane theo curve: độ rộng gốc, giữa, ngọn, roll, twist, bend, số cột, hàng, UV), ghép vào luồng mới. `hair_guide_cards.py` chỉ tham khảo phần uốn thẻ mẫu (`CardTemplate.deform`).
   - Hình card: cả hai, mặc định plane tự dựng, chọn được mesh thẻ mẫu (UV atlas, vật liệu) để uốn theo curve, giữ topology.
   - Mỗi Curve một card (Curve Generate hoặc Curve vẽ tay), card bám Curve nên Curve đổi theo Guide thì card chạy theo.
   - Lần 4 (người dùng chốt 2026-12-19 khuya): bỏ tab Cards, chỉ giữ khối Card Layers (dòng mô tả, CREATE LAYERED CARDS, 4 hàng mẫu Set / x / tên), ghép vào cửa sổ chính thành mục "6. Card Layers" (Display thành 7). Thông số: thẻ lấy đúng mesh mẫu đã gán, không thêm thông số nào.
   - Mỗi card nằm chung một group với Curve của nó (như `gsCard1 > pathCurve1, geoCard1` của GS CurveTools) để Duplicate, Delete dễ. Tên riêng để không trùng GS: group `hairCard#`, mesh `hairCardGeo#`, Curve giữ tên.
4b. Bind To Guides: curve có card của tool khác (GS CurveTools) bám theo Guide của ta, giữ dáng và card (người dùng yêu cầu 2026-12-19). **Đã viết, thử bằng mayapy và Maya có giao diện với card giả lập, chờ người dùng thử với card GS thật. Chưa commit.**
4c. Guide Mode: từng tạm bỏ (2026-12-19) để thử Bind; **người dùng yêu cầu bật lại (2026-12-19 khuya), đã bật**: `guide_display.GUIDE_MODE_ENABLED = True`, nút "Guide Mode: ON/OFF" ở mục Edit Curves (bật xanh lam `color01(72, 132, 200)`, tắt xám 93), chuột phải: Clear Guides (có hỏi lại, `confirm_clear_guides`). Thử Maya có giao diện: toggle đổi chữ và màu đúng. Chưa commit.
4d. Snap To Guides (người dùng yêu cầu và chốt 2026-12-19): chọn 1 curve mẫu rồi chọn các Guide, mỗi Guide nhận một bản sao (kèm card), độ dài kéo bằng Guide, gốc trùng gốc Guide, bản sao bám luôn Guide đó. Trước khi viết đã tìm trên GitHub, web theo lời người dùng. **Đã viết, thử bằng mayapy với card GS thật và Maya có giao diện, chờ người dùng thử. Chưa commit.**
4e. Card nhiều lớp theo cụm (người dùng chốt 2026-12-19, bỏ hướng mở rộng Snap). **Đã viết (2026-12-19). Người dùng thử lần 1 với mẫu `extractedGeoMesh_*` (mảnh extract từ card có sẵn, nằm nghiêng, cong): card bung lộn xộn. Lần 2 người dùng lưu `SceneTest/Test.ma` (scene của người dùng, không commit): mẫu thật ra là plane thẳng phẳng, nguyên nhân chính là thông số Card Shape đã lưu (widthRoot 0, widthMid 0, roll -180, lift -1, width 6.4) cộng Layer Gap 1.28. Đã sửa: card theo mẫu giữ bề ngang thật của mẫu, nút Reset Card Shape, card áp da suốt chiều dài, mẫu tự duỗi. Đã chụp viewport trên scene đó: thẻ thành dải bám Curve, xếp lớp gọn. Lần 3 (người dùng gửi ảnh mẫu 2026-12-19): các thẻ song song, gốc thẻ trên lùi một chút so với thẻ Dày, cách nhau khe nhỏ vừa đủ không đâm nhau; đã sửa (mỗi thẻ một tầng, độ cách tự tính, plugin 1.2), thử mayapy không còn cặp thẻ nào cắt nhau. Chờ người dùng thử. Chưa commit.** Chi tiết ở mục "Card nhiều lớp" trong Quyết định đã chốt.
4f. Sắp lại cửa sổ (người dùng yêu cầu 2026-12-19 khuya): Edit Curves lên mục 2 ngay dưới Proxy Mesh, 2 nút Snap chuyển từ mục 1 vào Edit Curves; bỏ nút Duplicate; Grab có phím tắt mặc định Alt + 2 (2026-12-26 người dùng đổi từ Alt + 5 cho dễ bấm; RTC `MT_GrabGuide_RTC` trong bộ cài, như Alt + 3, Alt + 4 của Snap); mọi mục thu gọn sẵn trừ mục 1; Card Layers: lớp không có mẫu dùng được thì không có thẻ, không bao giờ dựng plane thay. **Đã viết, thử mayapy (Card) và mở cửa sổ trên Maya có giao diện, chờ người dùng thử. Đã commit, push (kèm thanh cuộn dọc, Export Mask, menu Mask Tools 2026-12-20).**
4g. Fit To Hair Block (người dùng yêu cầu 2026-12-26): căn chỉnh Curve theo khối tóc mẫu bằng script thuần trong Maya. **Đã viết, thử bằng mayapy 2023, 2024 và mở cửa sổ trên Maya 2023 có giao diện, chờ người dùng thử.** Chi tiết ở mục "Fit To Hair Block" trong Quyết định đã chốt.
4h. Card Layers dùng card GS CurveTools v2 thay cho card riêng `mtHairCard` (người dùng yêu cầu ghép 2026-12-26: "thay cho nhóm 7 Card Layers"). **Đã ghép, thử mayapy 2023, 2024 và bấm từng nút trên Maya 2023, 2024 có giao diện, chờ người dùng thử trong tool. Đã commit, gộp vào `main`.** Chi tiết ở mục "Card Layers bằng card GS CurveTools".
4i. Smooth % cho bút Grab khi giữ Shift (người dùng yêu cầu 2026-12-26). **Đã viết, thử mayapy và Maya 2023, 2024 có giao diện bằng sự kiện chuột giả lập, người dùng thử lần 1 báo rung, đã sửa, chờ thử lại. Đã commit, gộp vào `main`.** Chi tiết ở mục "Grab".

## Quyết định đã chốt

### Chung

- Claude tự viết và sửa code. Chỉ viết mô tả gửi Copilot khi người dùng bảo rõ.
- Cài đặt qua `launcher.py`: nút shelf và hotkey chỉ gọi `import MT_HairTools.launcher` rồi `MT_HairTools.launcher.run('<module>', '<hàm>')`, không có đường dẫn. Tên `MT_HairTools` ghi cố định vì zip GitHub giải nén ra `MT_HairTools-main`.
- Guide: transform có attr `isHairFlowGuide = True`. Guide mới gom vào group `MT_HairGuides_GRP`, tên `hairGuide#`, degree 3, tối thiểu 4 CV.
- Thiết lập người dùng lưu bằng optionVar tiền tố `MT_HairGuide_` (khoá và mặc định ở `guide_display.DEFAULTS`).
- cv[0] của mọi curve (Guide lẫn Curve thường) là gốc, nằm trên Proxy.
- "Curve thường" = mọi curve không phải Guide (Curve Generate, Curve vẽ tay).

### Bố cục cửa sổ (`SourceCode/UI/MT_HairTools.py`, file CRLF)

- Thứ tự mục (2026-12-19 khuya): 1 Proxy Mesh (chỉ Set, Clear), 2 Edit Curves, 3 Flip Curves, 4 Guides & Generation, 5 Groom Modifiers, 6 Fit To Hair Block (thêm 2026-12-26), 7 Card Layers, 8 Display (các chỗ dưới đây ghi "6. Card Layers", "7. Display" là số cũ). Mở cửa sổ chỉ mục 1 mở, các mục khác thu gọn.
- Thanh cuộn dọc (người dùng yêu cầu 2026-12-20): mọi mục nằm trong `scrollLayout` `mt_hair_tools_scroll`. `fit_window` đo bằng Qt (điểm ảnh Qt, Maya máy này phóng to 125% nên kích thước `cmds` khác điểm ảnh Qt): chiều cao tối thiểu = chiều cao nội dung lúc mới mở (mục 1 và tiêu đề mọi mục), kéo nhỏ không co dưới mức đó; mở, thu gọn mục (`expandCommand`, `collapseCommand`) thì cửa sổ tự nới ngang cho vừa dòng chữ dài, không cắt nút. Không lấy được Qt thì bỏ qua (còn thanh cuộn ngang). Thử Maya có giao diện: kéo cao 150 vẫn giữ 459, mở hết các mục cuộn được, không nút nào bị cắt.
- Mục 5 (sau khi bỏ Random Flip UV): Wave & Curl, Clump, Distribute / Relax Curves, Random Transform, Align To Guides (Deform to Guide Shape, Preserve Hair Length, Blend Falloff, Min Lift Angle).
- Mục 5 đầu tiên là khối Wave & Curl: Wave Amp, Wave Count, Curl Radius, Curl Turns, Random %, Root Fade % (`mt_style_*`, `STYLE_CONTROLS`), ô tick "Giữ độ dài sợi khi có sóng, xoắn"; tiếp theo khối Clump: Clump %, Clump Count (`intSliderGrp` `mt_style_clump_count`, 1..10, gõ tới 50); hướng dẫn nằm trong tooltip. Mọi ô số bắt đầu từ 0 (Wave Count, Curl Turns tối thiểu 0). Chọn Curve Generate thì các ô đọc thông số của Curve chọn đầu tiên (`refresh_style_controls`, scriptJob SelectionChanged, Undo, Redo).
- Mục 4 (Guides & Generation, số mục cũ là 3): hàng 2 nút Paint Mask, Mask Tools (bỏ nút Import Image, người dùng yêu cầu 2026-12-20). Menu Mask Tools (chuột trái lẫn phải): Import Mask, Export Mask, ---, Fill trắng, Fill đen, Invert, Smooth, ---, Delete Mask. Export Mask: `hair_generate.export_mask_image` dùng Attribute Maps > Export của Paint Attributes Tool (`artAttrCtx -exportfilesave`, kiểu `TIFF`/`JPEG`/`IFF` viết hoa; `PNG` báo lỗi ở Maya 2023 nên đuôi .png hoặc lạ đổi thành .tif), hỏi cỡ 1024/2048/4096, tạm bật tool rồi trả tool và vùng chọn cũ; nhập lại bằng Import Image sai lệch 0.004. Paint Mask không tự mở Tool Settings nữa (người dùng tự mở).
- Mục 3 cũ: nút "Create Guide" rộng hết hàng (chuột phải: "Set Selected Curves as Guides"); Paint Mask, Import Image, Mask Tools; Curve Count (`genCount` 200), Length Random (`genLengthRandom` 10); GENERATE CURVES (chuột phải: Rebind) và APPLY (chuột phải: Discard Preview). **Không có ô Curve CVs**: Generate dùng chung `guideCVs`.
- Mục 2 Edit Curves: hàng 2 nút "Snap Cur2Prx", "Snap cv[0]2Prx" (rộng `btn_W`); ô "CVs" (`mt_guide_cvs`, khoá `guideCVs`); hàng 2 nút "Grab", "Guide Mode: ON/OFF" (`mt_guide_mode_btn`, chuột phải: Clear Guides); Grab Radius, Select Radius, Smooth %, ô tick "Giữ độ dài" và "Không đâm vào Proxy"; dòng phím tắt Alt + 2, 3, 4 ở cuối mục. **Không còn nút Duplicate** (người dùng bỏ 2026-12-19, code `curve_duplicate.py` và `logic.duplicate_curves` còn). **Chỉ có một nút Guide Mode**. Đổi Guide Mode thì slider CVs đọc lại.
- Mục 6 Display ở cuối, thu gọn sẵn (người dùng yêu cầu: thiết lập hiển thị chỉ chỉnh một lần, không xen giữa nút thao tác; sau này thêm thiết lập hiển thị khác vào đây). Nhóm "Guide" (Guide Color đỏ, Guide Width 3, chấm CV, CV Dot Size 10, CV Color 1.0 0.45 0.0, Selected CV 0.0 1.0 0.2) và nhóm "Curve thường" (`curveStyle` 1, `curveColor` 0.25 0.6 1.0, `curveWidth` 1, `curveShowDots` 1, `curveDotSize` 8, `curveDotColor` 1.0 0.85 0.1, `curveDotSelColor` 0.0 1.0 0.2). Tắt ô tick thì làm mờ ô liên quan.
- **Không có dòng ghi chú dưới hàng nút**: hướng dẫn nằm trong tooltip và bảng Tool Settings. `show_ui` đưa chiều rộng về `winWidth` (380) mỗi lần mở.

### Guide Mode

- **Đang tạm bỏ (người dùng yêu cầu 2026-12-19, để thử Bind To Guides):** `guide_display.GUIDE_MODE_ENABLED = False`. Guide luôn hiện, Curve thường không bị khoá, chọn được cả hai cùng lúc. Grab: không chọn gì thì uốn Guide, đang chọn thì uốn đúng các curve đang chọn (Guide lẫn Curve thường); ô CVs và Duplicate tác động mọi curve đang chọn. Nút Guide Mode thành nút "Clear Guides" (có hỏi lại). Mở tool thì Guide đang bị ẩn hiện lại, curve đang khoá được mở. Muốn dùng lại: đặt `GUIDE_MODE_ENABLED = True`, phần mô tả dưới đây là khi bật.
- Quyết định đối tượng của Grab, ô CVs và Duplicate: ON là Guide, OFF là Curve thường.
- ON: Curve thường bị khoá (`overrideDisplayType = 2`, bỏ khỏi vùng chọn và hilite; curve mới khoá qua `addNodeAddedCallback` + `evalDeferred`). OFF: Guide bị ẩn hẳn (`overrideVisibility = 0`, `overrideDisplayType` luôn 0; người dùng yêu cầu 2026-12-19, trước đó là Reference), Guide ẩn vẫn điều khiển Curve Generate; Clear Guides trả `overrideVisibility` về 1. Khoá, mở khoá không vào undo, áp lại khi mở scene.
- Create Guide và Set Selected Curves as Guides tự bật ON. Tắt khi đang Create Guide thì về tool Select; Grab thì giữ tool, đổi đối tượng, hiện lại `inViewMessage`.

### Create Guide (`guide_tool.py`, context `MT_CreateGuideCtx`)

- Click cắm Guide theo pháp tuyến, kéo để trượt, click gốc có sẵn rồi kéo để dời, Ctrl+Click xoá, Q thoát. Mỗi click một bước undo. Độ dài Guide mới = Guide gần nhất, chưa có thì 15% đường chéo bbox Proxy.

### Grab (`guide_grab.py`, context `MT_GrabGuideCtx`)

- Brush giống Grab của Sculpt: CV trong vòng (pixel) dời theo, falloff smoothstep ngược, gốc đứng yên, mặt phẳng kéo vuông góc hướng nhìn. 1 bước undo `MT_GrabGuide`. Ảnh hưởng truyền dọc curve (`SAMPLES_PER_SPAN = 10`, hàm cơ sở B-spline).
- Lọc che khuất bằng tia từ camera (Proxy chắn trước thì bỏ). "Giữ độ dài" (`grabKeepLength`), "Không đâm vào Proxy" (`grabCollide`, đẩy ra 0.2% đường chéo).
- Phạm vi: không chọn gì thì mọi đối tượng đang hiện; đang chọn thì chỉ các curve đó (`selected_target_shapes`). Curve Template/Reference do người dùng đặt thì bỏ qua (`_user_locked`).
- Shift + kéo: relax (`MT_RelaxGuide`), kèm smooth theo khoá `grabSmooth` (0..100%, mặc định 0 là y như relax cũ). Shift + kéo chuột giữa lên, xuống: đổi mức (0.5% mỗi pixel, không vào undo), giữ Shift thì cạnh vòng brush hiện `Smooth N%`.
- Smooth (`_smooth_points`): mỗi CV kéo về giữa hai CV bên cạnh, giải hệ ba đường chéo một lần nên không rung; mức kéo tính theo số CV để curve 5 hay 40 CV mượt nhanh như nhau. Độ mạnh chỉnh bằng `SMOOTH_RATE`; mỗi bước chỉ đi `SMOOTH_STEP` 35% quãng đường, nhân falloff, để CV không nhảy khi brush lướt tới.
- Smooth va Proxy (`_keep_outside`): mỗi CV giữ mức sàn riêng là khoảng cách tới Proxy trước bước đó (tối đa offset). Không dùng `_push_out` ở đây.
- Smooth có "Giữ độ dài" (`_keep_curve_length`): so với độ dài thật của curve lúc bắt đầu tô, chỉ co giãn đoạn trong vòng brush, ngọn vươn ra. Không dùng độ dài đường gấp khúc nối CV vì sợi lượn sẽ dài hẳn ra sau khi thẳng. Tắt thì ngọn đứng yên, sợi ngắn lại.
- Ctrl + kéo: bỏ chọn; Ctrl + Shift + kéo: chọn thêm (`MT_GuideSelect`). Chuột giữa: dời curve trượt trên Proxy (`MT_MoveGuide`).
- B + kéo ngang: cỡ Grab (`grabRadius` 80); Ctrl + B: cỡ bút chọn (`grabSelectRadius` 30). Phím B bắt bằng Qt event filter (`_ResizeKeyFilter`). Modifier đọc bằng `cmds.getModifiers()`.
- Vòng brush do plugin vẽ, vị trí trong `sys.modules['MT_GuideDots_state']`. Tăng tốc: `_entries`, `_entry_screen`, `_invalidate`, `_box_near` (2000 Curve: bấm 0.07 giây).
- Curve Generate dời CV bằng `cmds.xform` thì Maya lưu tweak, Curve vẫn bám Guide.

### Ô CVs (`guide_tool.rebuild_drag`, `rebuild_change`)

- Không chọn curve: số CV của Guide mới và Curve Generate (`guideCVs` 5; Tool Settings của Create Guide cũng tên "CVs"). Đang chọn: kéo để đổi ngay, 1 bước undo `MT_RebuildGuide`. Đối tượng: `selected_curves()` theo Guide Mode. Slider hiện số CV của curve chọn sau cùng (`last_selected_curve`, dừng sớm).
- Guide và Curve không history: `curve -replace` từ bản chụp. `curve -replace` làm mất hilite và `selectType -ocm -cv`, phải bật lại cả hai (`capture_hilite_types`, `restore_hilite`), kể cả sau undo/redo.
- Curve Generate: ghi `curveSamples[i] = CVs - 2` trên node (`_rebuild_follow`, mỗi node một lần), Curve vẫn bám Guide. Tweak nội suy theo vị trí dọc curve (`_resample_tweaks`), về số CV cũ thì trả đúng tweak cũ. Phải `getAttr spans` ép shape tính lại trước khi ghi tweak; xoá tweak thừa bằng `removeMultiInstance`. Mảng `controlPoints` có thể còn phần tử "ma" ở chỉ số vượt số CV (đọc ra giá trị CV cuối): `_read_tweaks(shape, count)` bỏ qua.
- Curve có history khác, curve khép kín, node của plugin cũ chưa có `curveSamples`: bỏ qua, `cmds.warning`.

### Duplicate (`SourceCode/Logic/curve_duplicate.py`, nút đã bỏ khỏi cửa sổ 2026-12-19)

- Ctrl+D của Maya: Guide giữ thẻ nhưng mất `lineWidth` (đã sửa: `guide_display._lock_new_curves` gọi `_restyle_guide_shapes`); Curve Generate thành curve tĩnh, mất bám Guide.
- Nút Duplicate (`duplicate_curves`): curve đang chọn, 1 bước undo `MT_DuplicateCurves`, bản sao nằm đúng chỗ, cùng group, được chọn. Guide: `duplicate` + `mark_as_guide`. Curve Generate: `_add_follow_entries` nối thêm mục vào node (rootPoints, rootNormals, lengthScales, bindGuides/bindWeights theo bindCount, curveSamples), nối `outCurves[mới]` vào shape bản sao, rồi `_copy_tweaks` (shape duplicate không history nên controlPoints đang là toạ độ CV, phải ghi lại thành tweak của bản gốc). Curve thường khác: duplicate thường.
- Guide vừa duplicate chưa ảnh hưởng Curve Generate cho tới khi Rebind.

### Generate theo Density Mask (`hair_generate.py`)

- Mask: attr `doubleArray` `mtDensityMask` trên shape Proxy (mỗi đỉnh 0..1, mới tạo đen). Tô bằng Paint Attributes Tool, nhập ảnh greyscale theo UV, menu Fill, Invert, Smooth, Delete.
- Rải gốc: ứng viên `5 x số Curve`, Weighted Sample Elimination (Yuksel 2015). Chọn Face của Proxy thì chỉ sinh trên Face đó.
- Dáng: trộn 4 Guide gần nhất bằng Shepard có bán kính, hệ trục riêng (Y pháp tuyến, X hướng ngọn). Chưa có Guide thì mọc thẳng 15% đường chéo. `fit_outside` giữ cả đoạn giữa ngoài Proxy.
- Xem thử và Apply: Generate sinh vào `GeneratedHair_Preview_GRP` (thay group cũ trong cùng bước undo); APPLY đổi tên `GeneratedHair_GRP#`, xoá Mask, giữ node; Discard Preview xoá cả node. Chưa có Mask thì hộp thoại mời Paint Mask.

### Curve bám Guide (plugin `SourceCode/Plugins/MT_HairFollow.py` 1.4, node `mtHairFollow`, typeId `0x0007F1A2`)

- Mỗi lần Generate một node `hairFollow#`, nối group qua attr message `mtHairFollowNode`. `guideShape.worldSpace[0] -> inGuides[k]`, `proxyShape.worldMesh[0] -> inProxy`, `outCurves[i] -> hairCurveShape.create`.
- Dữ liệu: `rootPoints`, `rootNormals`, `lengthScales`, `bindGuides`, `bindWeights`, `bindCount`, `sampleCount`, `collideOffset`, `defaultLength`, `curveSamples` (số điểm riêng từng Curve, 0 là dùng `sampleCount`). Mẫu Guide lưu theo số điểm `{số điểm: mẫu}`.
- Node chỉ tính lại Curve gắn với Guide vừa đổi hoặc Curve vừa đổi số CV (so dữ liệu trong bộ nhớ, đúng cả khi bật Evaluation Manager). Đổi mảng dữ liệu khác (Rebind, Duplicate) thì tính lại cả node.
- Chỉnh riêng: dời CV thì Maya lưu tweak cộng lên dáng theo Guide. Delete History để tách khỏi Guide. Không dùng `MFnNurbsCurve.setCVPositions` trên curve có history (ghi đè tweak CV khác).
- Nạp plugin: `hair_generate.load_follow_plugin()` (trong `generate` và `start_guide_display`), bật autoload. File plugin đổi mà scene còn node thì báo phải mở scene mới.
- Rebind (chuột phải GENERATE CURVES): `hair_generate.rebind(nodes)` tính lại trọng số theo Guide hiện có, gỡ rồi nối lại `inGuides` từ 0, 1 bước undo `MT_RebindCurves`, node không đổi thì để nguyên. Phạm vi: `selected_follow_nodes()`, không có thì mọi node. Kết quả giống Generate lại với đủ Guide.

### Wave & Curl (plugin `MT_HairFollow` 1.4, `hair_generate` mục "Sóng và xoắn")

- Người dùng yêu cầu 2026-12-19: mặc định mọi ô về 0, Generate luôn ra Curve thẳng, cần xoắn thì kéo ô sau. Ô số không lưu optionVar nữa (`_style_value` chỉ lưu `STYLE_SAVED_KEYS` = ô tick Giữ độ dài); Generate dùng `style_settings()` = `DEFAULTS`. Attr của plugin cũng mặc định 0 (clumpCount 1). Không chọn gì thì ô hiện thông số chung của node mới nhất trong scene. Có sóng cần cả Amp và Count lớn hơn 0 (ghi trong tooltip).

- Attr trên node: `waveAmplitude`, `waveCount`, `curlRadius`, `curlTurns` (biên độ, bán kính theo đơn vị scene; số sóng, số vòng trên cả sợi), `styleRandom`, `rootFade` (0..1), `keepLength`. Thiết lập lưu ở `guide_display.DEFAULTS` khoá `style*` (Random, Root Fade theo phần trăm), bảng đổi `hair_generate.STYLE_ATTRS`.
- Node: đường trộn từ Guide là trục, `styled_points` cộng sóng (mặc định lượn ngang, song song bề mặt) và xoắn theo hệ trục parallel transport (`strand_frames`), rồi mới `fit_outside`. Ngẫu nhiên lấy theo toạ độ gốc (`_hash01`) nên Duplicate, mở lại scene ra đúng dáng. `keepLength`: co trục đều quanh gốc (`_axis_scale`, Newton, tối thiểu 0.2). Đổi thông số style thì tính lại mọi Curve của node, không lấy mẫu lại Guide.
- Số CV: phía Python tăng `curveSamples` từng Curve tới `style_samples` (6 điểm mỗi sóng, 8 mỗi vòng, nhân thêm theo Random, trần 200) qua `guide_tool._rebuild_follow` nên tweak giữ; không tự giảm. Generate mới đặt `sampleCount` = max(CVs - 2, cần thiết).
- Thông số riêng từng Curve: mảng `curveStyles` (doubleArray, 10 phần tử mỗi Curve từ 1.4 (1.3 là 7) theo thứ tự `STYLE_ATTRS`, âm hoặc thiếu là dùng attr chung). Node gộp thông số từng Curve (`_read_styles`) và chỉ tính lại Curve có thông số đổi. Python: `hair_generate.write_style`, `curve_style`, `curve_styles_array`, `style_targets`, `first_selected_follow_curve`, `_follow_link`. Duplicate chép cả phần tử `curveStyles`.
- Ô điều khiển: kéo thì `curve_style_drag` ghi ngay (1 undo chunk `MT_CurveStyle` cho cả lần kéo, mảng `curveStyles` đọc một lần lúc bắt đầu kéo), thả thì `curve_style_change` ghi lần cuối, tăng số CV của đúng các Curve đó (`ensure_style_samples(node, indices)`), đóng chunk. Phạm vi `style_targets()`: chọn Curve Generate thì chỉ ghi giá trị riêng cho các Curve đó (chọn đủ cả node, ví dụ chọn group, thì tính là cả node); không chọn Curve Generate nào thì mọi node trong scene (kể cả đã Apply): ghi attr chung và xoá giá trị riêng của đúng thông số đang kéo, thông số riêng khác giữ. Không có node thì chỉ lưu thiết lập. Ô hiện thông số của Curve chọn đầu tiên (chọn group: thông số chung). Node chưa có attr clump (bản 1.3 trở xuống, `has_style_attrs` kiểm tra `clumpCount`) bị bỏ qua kèm cảnh báo mở lại scene.
- Đo trên mayapy (2000 Curve): kéo trên 10 Curve chọn 0.04 giây mỗi bước, cả 2000 Curve 0.25 giây.
- `fit_outside` tăng tốc: chỉ kiểm tra đoạn có đầu mút cách bề mặt dưới độ dài đoạn, số mẫu mỗi đoạn `min(4, ceil(12 / số đoạn))` (curve 5 CV vẫn 4 mẫu như cũ).

### Clump (plugin 1.4, attr `clumpAmount` 0..1, `clumpCount`; khoá `styleClump`, `styleClumpCount`)

- Người dùng bỏ Clump Random (tỉ lệ Curve không chụm) 2026-12-19: đã gỡ attr, ô và code; `curveStyles` còn 9 phần tử mỗi Curve.

- Guide chính của Curve = bind có trọng số lớn nhất (`_dominant`, nhóm `_groups`). 1 lọn: chụm vào chính Guide (điểm `world` của mẫu Guide). Từ 2 lọn: `clump_groups` chia nhóm thành N lọn, tâm là Curve trong nhóm (bắt đầu từ Curve gần gốc Guide nhất, điểm xa nhất, 4 vòng k-medoids); lần đầu thử để lọn 0 cố định ở Guide thì Guide nằm rìa nhóm nên lọn đó rỗng, đã bỏ.
- `clumped_points`: kéo về đường tâm theo `amount * (2t - t²)`, gốc yên, chụm trên trục trước sóng, xoắn. Tâm là Curve thì dùng trục của Curve đó (`_axis_points`, cache mỗi lần compute).
- Tính tăng dần: bảng chia lọn `_clump_tables[(Guide, N)]` xoá khi Guide đổi hoặc dữ liệu đổi; `_update_clumps` so tâm cũ, mới; Guide đổi thì Curve chụm vào Curve tâm bị ảnh hưởng (`_members`) cũng tính lại. Thông số theo vùng chọn như Wave & Curl (cùng mảng `curveStyles`).
- Đo mayapy 2000 Curve: kéo Clump cả scene 0.21 giây mỗi bước, 10 Curve chọn 0.035 giây, đổi 1 -> 5 lọn 0.21 giây, kéo Guide khi có 5 lọn 0.15 giây.

### Card Layers bằng card GS CurveTools (mục 7; `gs_card_layers.py` tính toán, `hair_card_ui.py` giao diện)

- Người dùng chốt: không tự tạo card nữa mà dùng card GS CurveTools, card tạo ra chỉnh được bằng cửa sổ GS; phần phân tầng chỉ dời các CV không phải gốc.
- Cấu tạo: `GS_CardLayers_GRP > gsCluster# > gsCard# > pathCurve#, geoCard#`. Mỗi card một `GSCT_CurveMeshGeneratorNode`, nhân từ card mẫu bằng `cmds.duplicate(..., upstreamNodes=True)`. Curve gốc giữ nguyên chỗ, không nằm chung group với card.
- Bám Curve: `curveShape.local` và `worldMatrix[0]` vào một `transformGeometry` mỗi Curve, rồi `outputGeometry -> pathCurveShape.create`. Không nối thẳng `worldSpace` vào `create` như script thử: Maya bỏ qua transform nên Curve dời bằng Move thì card nằm lệch đúng quãng đó (Test2.ma có 2 Curve như vậy). Cụm của script thử được nối lại khi bấm căn lại.
- Mẫu: node network `MT_GSCardSettings`, attr `mtGSTemplates<lớp>`. Lớp chưa bấm Set hoặc x thì tự tìm theo tên group (base, stru, breakup, flyaway) trong danh sách Template của GS; mở cửa sổ không ghi gì vào scene.
- Hướng mặt: ghi `initialTangentAxis`, `orientation`, `twist` (tối đa 90 độ) của GS theo Proxy. Các thẻ chép góc của Base; thẻ lệch hơn Base quá `COPY_LIMIT` 10 độ (đã uốn riêng, ví dụ sau FIT TO BLOCK) thì tự tính.
- Xếp tầng: khe `GAP_RATIO` 3% bề ngang thẻ rộng nhất, tách dần từ gốc (`ROOT_SLOPE`), cộng phần nhô của Profile. Độ dời lưu ở attr `mtGSOffset` nên căn lại nhiều lần không trôi, CV kéo tay được giữ. `restore_turn` bù góc xoay vì dời CV cạnh gốc làm GS xoay cả card.
- Vùng chọn: chọn Curve gốc, cụm, card đều được, không chọn gì thì mọi card, chọn thứ không liên quan thì không đụng tới card nào.
- GS layer: mỗi lớp một layer, tiếp layer của cụm mới nhất, chưa có thì nhóm layer trống đầu tiên. Mẫu nằm ở layer 59, không để card ở đó vì GS mặc định bỏ qua layer cuối.
- BAKE: mesh vào `HairCards_Baked_GRP` chia theo lớp và mẫu như bản cũ, xoá pathCurve và group đã trống, bake luôn card `mtHairCard` còn trong scene.
- Guide Mode ON thì pathCurve cũng bị khoá (là Curve thường): nút chọn theo lớp báo tắt Guide Mode.
- Giấy phép GS cấm dịch ngược `.pyc`: chỉ dùng lệnh Maya, attr công khai trên node và cửa sổ GS.
- `hair_card.py`, plugin `MT_HairCard` giữ lại để mở, bake card cũ (`SceneTest/Test.ma` còn 5 card). Các hàm tạo card trong đó không còn nút nào gọi.

### Hair Card, bản cũ (đã thay bằng card GS CurveTools 2026-12-26)

- Cửa sổ (lần 4): không còn `tabLayout`, `column_main` nằm thẳng trong window như trước. `hair_card_ui.build(column_main, label)` dựng frameLayout "6. Card Layers" (thu gọn sẵn) đặt trước "7. Display", nạp plugin `MT_HairCard` và `MT_GuideBind` (để scene cũ có node bind vẫn mở được). scriptJob SceneOpened, NewSceneOpened gọi `hair_card_ui.refresh_template`. optionVar `MT_HairTools_tab` không dùng nữa.
- `hair_card_ui.py` chỉ còn: `build`, `refresh_template` (ô tên mẫu, trống hiện "Chưa gán mẫu"), `create_layered_cards`, `bake_cards`, `set_layer_template`, `clear_layer_template`. Hàng nút: CREATE LAYERED CARDS và BAKE (formLayout 62/38). Các nút cũ (Create Cards, Delete, Set Template, Bind, Snap, Card Shape, UV, Display, bảng thông số lớp) đã bỏ khỏi giao diện; hàm logic vẫn giữ (Duplicate của tool vẫn nhân card).
- Bake (`hair_card.bake_cards`, undo `MT_BakeCards`, người dùng yêu cầu 2026-12-19 khuya): card của vùng chọn (Curve, group card), không chọn thì mọi card; xoá history và node, bỏ attr card; mesh chuyển vào `HairCards_Baked_GRP > <Lớp>_GRP` (`_bake_label`: Base, Structural, Breakup, Flyaway theo attr lớp trên mesh; lớp có nhiều mẫu thì thêm số thứ tự mẫu trong danh sách lớp, ví dụ `Structural_1_GRP`, nên số ổn định giữa các lần bake nhưng có thể chỉ có `_1` nếu mọi thẻ chọn cùng mẫu; card một thẻ: tên ngắn mẫu hoặc `Plane_GRP`; bake nhiều lần gom tiếp vào group cũ), `parent relative` rồi bật `inheritsTransform`; group card hết card thì Curve về chỗ group đang nằm, group bị xoá; chọn sẵn các group mẫu. Trả về {tên group: [mesh]}. Thử mayapy: mesh không dời (0), hết history, 3 group mẫu mỗi group 50 mesh, hết node `mtHairCard`, dời group bake mesh theo, undo đủ.
- Tên lớp (người dùng yêu cầu 2026-12-19 khuya): `LAYERS` đổi Dày, Vừa, Thưa, Mỏng thành Base, Structural, Breakup, Flyaway (nhãn và hậu tố mesh: `hairCardGeo#_Base`, `_Structural`, `_Breakup1`, `_Breakup2`, `_Flyaway`). Card tạo trước đó giữ tên mesh cũ (`_Thick`...) nhưng bake vẫn vào group theo lớp. Các chỗ khác trong HANDOFF còn ghi Dày, Vừa, Thưa, Mỏng là tên cũ của cùng 4 lớp này.
- Màu nút (người dùng yêu cầu 2026-12-19 khuya): Create Guide, Paint Mask, GENERATE CURVES, APPLY, Grab, Duplicate, CREATE LAYERED CARDS, BAKE để màu mặc định. Còn màu: tiêu đề mục, Set Proxy Mesh (cam), các nút mục 2 Flip Curves (xám, cam, xanh), nút Guide Mode.
- Plugin `SourceCode/Plugins/MT_HairCard.py` 1.0, node `mtHairCard`, typeId `0x0007F1A3`: `curveShape.worldSpace[0] -> inCurve`, `proxy.worldMesh[0] -> inProxy` (không bắt buộc), `template.outMesh -> inTemplate` (không bắt buộc), `outMesh -> cardShape.inMesh`. Dựng toạ độ thế giới. Lấy mẫu curve theo độ dài, rotation-minimizing frame. Có Proxy: bề ngang ở gốc = dây cung gốc->ngọn x pháp tuyến Proxy (nằm trên bề mặt; dùng tiếp tuyến gốc thì suy biến vì sợi mọc theo pháp tuyến). Mẫu: trục bbox dài nhất là chiều dài, đầu gần pivot là gốc (1.1, nối `rotatePivot`), trục dài thứ hai là bề ngang, co giãn theo Width x hệ số gốc/giữa/ngọn, giữ UV. Gỡ kết nối thì datablock giữ giá trị cũ: `_connected_mesh` kiểm tra `MPlug.isConnected`.
- Logic `SourceCode/Logic/hair_card.py`: mỗi card một group `hairCard#` (attr `isMTCardGroup`, pivot ở gốc Curve) chứa Curve và mesh `hairCardGeo#` (attr `isMTHairCard`, inheritsTransform 0, transform đơn vị và khoá, Reference theo optionVar `MT_HairCard_lockCards`, mặc định khoá). Group đặt ở chỗ Curve đang nằm (ví dụ trong `GeneratedHair_Preview_GRP`); Curve đã nằm trong group card khác thì group mới đặt cạnh. Mẫu mặc định nối vào attr message `mtCardTemplate` trên node network `MT_HairCardSettings`; card theo mẫu gán shadingEngine của mẫu. Guide không có card, Curve đã có card bị bỏ qua. Tạo xong chọn các group mới.
- Delete Cards: xoá mesh và node, đưa Curve ra chỗ group đang nằm, xoá group. Xoá cả group thì node card tự mất. Bake: bỏ attr card và group, xoá node, group giữ Curve và mesh thường. Clean Orphan Cards xoá cả group trống. Duplicate (nút và Ctrl+D của tool) trên Curve có card: bản sao có card riêng trong group mới cạnh group gốc (`hair_card.duplicate_card`, gọi từ `curve_duplicate.py`). Scene có card bản đầu (chung `MT_HairCards_GRP`) được `regroup_cards` chuyển sang group riêng khi bấm Create Cards.
- Phạm vi ô thông số giống Wave & Curl: chọn Curve hoặc card (hay group) thì chỉ card đó, không chọn gì thì mọi card và lưu optionVar `MT_HairCard_<attr>` cho card tạo sau; đang chọn thứ khác không có card thì không đổi gì. Kéo: 1 undo chunk `MT_CardParams`. Width lần đầu chưa lưu thì tự đặt 12% độ dài trung bình Curve (đo bằng API, không dùng `cmds.arclen` vì nó ghi undo).
- Set Template / Clear Template: chọn kèm Curve hoặc card thì chỉ đổi card đó, chỉ chọn mesh mẫu (hoặc không chọn) thì mọi card và làm mặc định.
- Đo mayapy (bản group riêng): tạo 1000 card 3.1 giây, kéo Width trên 1000 card 0.03 giây mỗi bước, kéo Guide khi có 1000 card 0.01 giây mỗi bước (đo theo `polyEvaluate`, Maya có giao diện còn tốn thời gian vẽ).

### Bind To Guides (`SourceCode/Logic/guide_bind.py`, plugin `SourceCode/Plugins/MT_GuideBind.py` 1.0; nút đã bỏ khỏi cửa sổ ở lần 4, code giữ)

- Mục đích (người dùng yêu cầu 2026-12-19): curve có card của tool khác như GS CurveTools bám theo Guide của ta, card của tool đó vẫn dùng đủ chỉnh sửa riêng.
- Nút "Bind To Guides": chọn curve, mesh card hay group card (`gsCard1`); curve đã gắn thì gắn lại theo Guide hiện tại, giữ dáng đang thấy (dùng sau khi thêm, dời Guide). 1 undo `MT_BindToGuides`. "Unbind": giữ dáng, không chọn gì thì gỡ hết, 1 undo `MT_UnbindFromGuides`. Bỏ qua Guide và Curve Generate.
- Deformer `mtGuideBind` (typeId `0x0007F1A4`) viết bằng **API 1.0** (`maya.OpenMayaMPx.MPxDeformerNode`) vì Maya 2023 chưa có `MPxDeformerNode` trong API 2.0. Attr: `inGuides[k]` (Guide worldSpace, disconnect kDelete, kiểm tra thêm `isConnected`), `restGuides[k]` (doubleArray: bậc, số CV, CV thế giới, knot của Guide lúc gắn), `bindGuides[i]`, `bindWeights[i]` theo chỉ số geometry. Curve giữ dáng, số CV, history phía sau (mesh card chạy theo).
- Toán: mỗi CV ứng với điểm dọc Guide theo độ dài thật (tham số Greville, độ dài curve đo theo toạ độ thế giới), quá ngọn Guide thì dính theo ngọn, Guide dài ra thì giãn theo tỉ lệ. Hệ trục trượt 32 điểm mẫu; trục lên hiện tại = trục lên nghỉ quay theo phép quay nhỏ nhất của tiếp tuyến gốc. CV ghi bằng toạ độ trong hệ trục nghỉ ở 2 điểm mẫu kề, nội suy kết quả nên Guide chưa đổi thì CV đứng yên tuyệt đối. Trộn Guide theo `hair_generate._guide_weights` (như Curve Generate). Guide mất kết nối thì phần đó đứng yên.
- Bộ nhớ đệm trong node: dáng nghỉ (khoá rút gọn 10 phần tử của mảng), dáng hiện tại theo toạ độ CV Guide, toạ độ cục bộ từng curve, kết quả từng curve.
- Mỗi lần gắn chia curve theo Guide chính, mỗi nhóm một node `guideBind#`: kéo một Guide chỉ tính lại node có nối Guide đó.
- Chọn mesh card thì lấy curve cùng group với mesh, không có thì curve trong history của mesh. `bind()` nhận cả transform lẫn shape.
- Đã đo (người dùng hỏi): gắn curve GS theo curve Generate thay vì Guide (17 Guide, 1000 curve Generate, 500 curve GS 10 CV): kéo 1 Guide 0.34 giây mỗi bước (theo Guide: 0.056), 324 node (theo Guide: 17), dáng gần như nhau; Generate lại hay Discard thì mất nguồn; curve GS ít CV không mang được sóng. Đã khuyên gắn thẳng vào Guide, chưa có code gắn theo curve Generate. Đã đề xuất (chưa trả lời): cho Wave & Curl, Clump tác động thẳng lên curve GS đã gắn.

### Fit To Hair Block (mục 6; `hair_fit_core.py` tính toán, `hair_fit.py` scene, `hair_fit_ui.py` giao diện)

- Nguyên tắc người dùng chốt: hướng Curve lấy từ lọn ngay phía trên gốc của nó, bám đúng lọn đó tới ngọn (không ghép lọn trên toàn đầu); Curve lớp trong (gốc xa chỗ tóc bắt đầu, bị tóc phủ) không kéo ra mặt ngoài mà rời da đầu từ từ.
- Không cần numpy, scipy: chỉ Python thuần và `maya.api.OpenMaya` (`MMeshIntersector`, `anyIntersection`). Viết lại từ skill `maya-hair-curves`, số đo trên cùng bộ 139 Curve ngang bản numpy (lệch hướng rời gốc 37.5 độ còn 13.7, bản numpy 13.1).
- Các bước: gom đỉnh khối tóc vào ô 0.2 cm, bắn tia giữ mặt ngoài, tính phương lọn từ biến thiên pháp tuyến (`Surface`); tìm chiều chảy (`Flow`); lần đường theo lọn cho từng gốc (`flow_paths`); đo quãng tóc phủ (`cover`); hạ lớp trong (`lower`); khớp CV và đẩy khỏi đầu (`fit`).
- Không bó vào tóc rẽ ngôi (người dùng yêu cầu 2026-12-26: gốc giữ nguyên, hướng chạy theo block, dùng được cho đuôi ngựa, xoăn, búi). Chiều chảy lấy từ chính khối tóc trong `Flow`: tóc dày dần từ gốc ra, tóc xoã thì rủ xuống, rồi lan theo các lọn song song cạnh nhau. Part Line và Flow Curves (attr `isHairFitFlow`, vẽ từ gốc ra ngọn) chỉ là gợi ý, không bắt buộc.
- Tóc buộc: chỗ có từ 25% dòng tóc từ nhiều phía đổ về là chỗ buộc (`_find_ties`). Curve gom về đó rồi đi tiếp vào thân đuôi, búi hoặc bím (`_through_tie`, `_tail_lines`); búi quấn hơn một vòng rồi dừng. Đuôi không có trong khối tóc thì Curve dừng ở chỗ buộc.
- Tóc xoăn, tết, khối trơn (`Flow.is_curly`): đi theo trục lọn bằng hướng đã làm mượt, giữ chiều dài Curve trước khi căn (`hairFitLength`). Độ xoăn của Curve Generate tạo sau bằng Wave & Curl; Root Fade lớn hơn 0 thì gốc mới đứng yên khi xoắn.
- Số đo trên 13 khối tóc tự dựng có đáp án, 139 gốc mỗi khối: Curve chạy ngược 0 tới 1 ở các kiểu có lọn, 7 ở khối trơn. Trên khối tóc thật rẽ ngôi (Test2) so với bản trước: Curve ngoài cắt ngang lọn 2.6% (trước 3.0%), hướng rời gốc lệch 14.7 độ (trước 15.0).
- Toạ độ quy về đầu chuẩn (`Frame`): bề ngang sọ là bề hẹp nhất của lát cắt, nên không phụ thuộc cỡ đầu, hướng mặt, Y-up hay Z-up, đơn vị scene.
- Lựa chọn lưu bằng attr trên node: `isHairFitBlock`, `isHairFitHead` (trống thì dùng Proxy), `isHairFitPart`, `isHairFitFlow`, `isHairFitCurves` (nhóm căn khi không chọn gì, trống thì mọi Curve Generate), `isHairFitKeep`. `hairFitShape` lưu `controlPoints` sau lần căn chỉnh để lần sau nhận ra Curve đã sửa tay và hỏi giữ hay làm lại.
- Ghi vào `controlPoints` bằng phần chênh nên Curve vẫn bám Guide. Một bước Undo `MT_FitToBlock`. Esc trong lúc tính thì scene chưa đổi.
- Kết quả tính được giữ trong bộ nhớ: đổi Layer Border, Layer Blend rồi bấm lại chỉ vài giây. Mở lại cửa sổ hoặc mở scene khác thì tính lại từ đầu.
- Khoá thiết lập: `fitBorder` 6.9, `fitBlend` 4.2, `fitCVs` 12.
- Loại Curve (người dùng yêu cầu nới 2026-12-26): Guide, Curve Generate, Curve vẽ tay, Curve và mesh card của tool khác (GS CurveTools), Curve Bezier, Curve có deformer. `pick()` quyết định phạm vi: đang chọn Curve thì chỉ căn Curve đó, không chọn thì nhóm ở ô Curves hoặc mọi Curve Generate; chuột phải nút FIT là căn cả nhóm. Guide và Curve của tool khác không tự bị sửa khi không chọn; nhóm lẫn Guide thì bỏ qua Guide.
- Căn Guide trước rồi tới Curve khác trong cùng một lần. Curve Generate bám Guide đó đổi theo (`_followers`), nên Curve đã căn trước đó cần căn lại.
- Curve vẽ ngược chiều: `_root_end` lấy CV cuối làm gốc, không đảo chiều Curve. Guide và Curve Generate luôn lấy CV đầu.
- Gốc cao hơn da đầu (`Solver.raised`): càng gần mặt ngoài khối tóc thì càng tính là lớp ngoài. Gốc cách da đầu quá 3 cm và cách khối tóc quá 1.5 cm thì để nguyên (nhóm `far`).
- Curve có deformer: `_write` bù phần lệch nhiều lượt, không vào được thì trả CV về cũ (nhóm `stuck`). Không căn được: Curve khép kín, nhiều Curve chung transform, CV bị khoá hoặc đang nối (`REASONS`).
- `Solver` giữ giữa các lần chạy nên căn từng Curve sau lần đầu chỉ khoảng 0.3 giây.
- Đã thử với plugin GS CurveTools thật (mayapy 2023, 2024): 33 card, đổi 8 CV thành 12 CV, card vẫn nối và chạy theo Curve, Undo đúng.
- `MFnMeshData` phải được giữ tham chiếu cùng `MFnMesh`, nếu không Maya văng.

### Card nhiều lớp theo cụm, bản cũ (mục 4e, đã thay bằng card GS CurveTools 2026-12-26)

Người dùng chốt: 4 lớp Dày, Vừa, Thưa, Mỏng; mỗi Curve là tâm một cụm; số thẻ cố định 1 Dày, 1 Vừa, 2 Thưa, 1 Mỏng (`hair_card.LAYERS`); xếp tầng trong từng cụm, Dày sát da, Mỏng ngoài cùng; group cụm giữ tên `hairCard#` (dùng chung kiểu group card một thẻ); gốc thẻ mẫu lấy theo pivot (áp cho cả card một thẻ).

- **Lần 4 (đang dùng):** mỗi thẻ đúng như mesh mẫu: `layer_values(offset)` đặt `widthScale` 1, `rollJitter` 0, `keep` 1, `sideOffset` 0, `offsetRamp` 0 và `roll`, `twist`, `lift` về mặc định (`LAYER_SHAPE_RESET`); Card Shape khi tạo lấy `PARAM_DEFAULTS`, bỏ qua optionVar `MT_HairCard_*` đã lưu (width chỉ dùng khi mẫu bị xoá, tự đặt 12% độ dài). Lớp chưa gán mẫu thì không sinh thẻ; chưa gán lớp nào thì báo lỗi. Lớp nhiều mẫu: `pick_template(…, độ dài Curve, layer_pick(seed))`. Khe giữa hai thẻ liền nhau = `AUTO_GAP_RATIO` (2%) x bề ngang thẻ rộng nhất cụm, cộng độ võng giữa hai hàng (`cluster_offsets(shape, table)`). Đã bỏ: `LAYER_SETTINGS`, `LAYER_GLOBALS`, optionVar `L<lớp>_*`, `layerGap2`, `change_layer_setting`, `change_layer_global`. Nút x (`set_layer_templates(layer, [])`): chỉ bỏ mẫu của lớp, card đã có giữ nguyên, 1 undo. Lớp Thưa có 1 mẫu thì 2 thẻ Thưa trùng dáng (chỉ khác tầng); gán 2 mẫu thì mỗi thẻ có thể chọn mẫu khác. Các gạch đầu dòng bên dưới nói về thông số lớp là lịch sử lần 1 đến 3.

- Nút CREATE LAYERED CARDS (`hair_card.create_layered_cards`, undo `MT_CreateLayeredCards`): Curve chưa có card nào, Guide bỏ qua. Group `hairCard#` chứa Curve và `hairCardGeo#_Thick`, `_Mid`, `_Sparse1`, `_Sparse2`, `_Thin` (thứ tự này để Bake, Duplicate giữ thứ tự lớp). Mesh có attr `mtCardLayer` (0..3), `mtCardSlot`, `mtCardSeed`; mỗi thẻ một node `mtHairCard` cùng `inCurve`.
- Seed = crc32 của toạ độ gốc Curve (4 số lẻ), lớp, số thứ tự (`card_seed`). `layer_values` lấy 6 số ngẫu nhiên từ seed: `widthScale` = Width x của lớp x (1 ± Width Var), `rollJitter` = ± Roll của lớp, `keep` = Keep x (1 - Length Var x ngẫu nhiên), `layerOffset` theo `cluster_offsets` (xem dưới), `sideOffset` (lớp 2 thẻ: -1 và +1 nhân Side Spread, ± 20%), chọn mẫu.
- Thiết lập lớp lưu optionVar `MT_HairCard_L<lớp>_widthMul|roll|keep` (mặc định 1.2/1.0/0.8/0.6, 2/3/4/5 độ, 0.90/0.97/1.0/1.0; Roll lưu ở `..._roll2`) và chung `MT_HairCard_layerGap2` (lần tạo đầu tự đặt 2% Width; tên optionVar mới để bỏ giá trị cũ, `LAYER_VAR_NAMES`), `widthVar` 0.15, `lengthVar` 0.12, `sideSpread` 0.35. Đổi ô thì lưu rồi tính lại card nhiều lớp của vùng chọn, không chọn gì thì mọi cụm (`apply_layers`, undo `MT_CardLayers`).
- Mẫu từng lớp: attr message multi `mtLayerTemplates<lớp>` trên `MT_HairCardSettings`. Nút Set nhận một hoặc nhiều mesh, x về plane. Mỗi thẻ chọn mẫu có chiều dài (cạnh dài nhất bbox) gần độ dài Curve x keep nhất theo log tỉ lệ, ngẫu nhiên giữa mẫu chênh dưới 0.2 (`pick_template`). Áp cho cụm đang chọn, không chọn card nào thì mọi cụm. Card theo mẫu gán shadingEngine của mẫu.
- Mục Card Shape vẫn áp cho mọi thẻ: `width` là độ rộng chung, lớp chỉ nhân thêm `widthScale`; Roll cộng với `rollJitter`. Set Template của mục 1 khi không chọn gì bỏ qua card nhiều lớp.
- `hair_card.py` đổi sang nhiều card mỗi Curve: `nodes_of_curve` (xếp theo thứ tự mesh trong group), `node_of_curve` = node đầu; `_group_for` dùng lại group nếu group chỉ có Curve đó; Delete một thẻ giữ group, hết thẻ mới đưa Curve ra (`_group_cards`); Bake bỏ attr lớp, chỉ bỏ `isMTCardGroup` khi group hết card sống; Duplicate (`duplicate_card`) nhân mọi thẻ kèm lớp, seed, mẫu, vật liệu.
- Mẫu tự duỗi (`template_coords` trong plugin, cache theo khoá mẫu + pivot): hướng dài theo PCA; trục UV chạy dọc thẻ (U hoặc V tương quan trên 0.9 với hướng dài) cho vị trí dọc thẻ t, sống thẻ là tâm từng hàng đỉnh cùng t; không có UV thì cắt lát vuông góc hướng dài (hàng gốc có thể hơi xiên khi mẫu cong, xoắn). Hệ trục mỗi hàng: tiếp tuyến sống thẻ, mặt trước theo pháp tuyến Newell các mặt cùng hàng. Gốc: pivot nằm trong 35% chiều dài từ một đầu thì đầu đó, không thì đầu V cao, không có UV thì đầu gần gốc toạ độ. Thử mayapy với dải cong R=9, xoắn 25 độ, xoay nghiêng, freeze (pivot gốc thế giới) và bản lật UV + pivot ở gốc: hàng gốc trùng gốc Curve (lệch 0), mọi đỉnh cách Curve dưới 0.5 width, mặt trước ra ngoài 24/24.
- Card theo mẫu (từ lần sửa 2): bề ngang = bề ngang thật của mẫu x `widthScale` (Width x của lớp); `width`, `widthRoot/Mid/Tip` chỉ áp cho plane. `sideOffset` theo bề ngang mẫu. Card một thẻ theo mẫu cũng vậy (Card Shape Width không còn tác động).
- Card áp da suốt chiều dài: `build_frames(..., surface_normals)`, mỗi điểm mẫu lấy pháp tuyến Proxy gần nhất (`_proxy_normals`), kéo bề ngang về tiếp tuyến x pháp tuyến theo trọng số smoothstep((|t x N| - 0.2) / 0.4), bỏ qua khi ngược hướng. Thử Curve xoắn vòng quanh cầu: mặt thẻ so với pháp tuyến da nhỏ nhất 0.949. Tính mesh 1000 thẻ 3.8 giây (trước 1.5).
- Nút Reset Card Shape (đầu mục 4, `hair_card.reset_params`): card đang chọn, không chọn thì mọi card và xoá optionVar Card Shape, Width về 12% độ dài Curve, 1 undo.
- Xếp tầng (lần 3, theo ảnh mẫu của người dùng): mỗi thẻ một tầng riêng (`card_level`: Dày 0, Vừa 1, Thưa 2 và 3, Mỏng 4), `offsetRamp` 0 nên các thẻ song song suốt chiều dài; gốc Curve Generate dựng theo pháp tuyến da nên đẩy ra ngoài làm gốc thẻ trên lùi dọc da một chút so với thẻ Dày (đúng ý người dùng). `cluster_offsets(shape)` tính cho cả cụm theo giá trị thật từng thẻ: hai thẻ liền nhau cách Layer Gap + nửa bề ngang x sin(rollJitter) của cả hai + độ khum mép plane do bend + độ võng giữa hai hàng (`_chord_sag` = bước hàng² x độ cong lớn nhất của Curve / 8; bước hàng của mẫu đo từ cạnh dài nhất dọc chiều dài, `_template_size` trả thêm số này). Thẻ bị xoá thì tầng trên dồn xuống khi tính lại.
- Áp lại độ cách: đổi Width x, Roll của một lớp thì tính lại mọi lớp (Keep chỉ lớp đó); Set mẫu lớp tính lại cả cụm; ô Width, Bend, Rows của Card Shape tính lại lúc thả ô (đang kéo chỉ khi tối đa 100 card, `DRAG_OFFSET_LIMIT`); Reset Card Shape cũng tính lại.
- Plugin `MT_HairCard` 1.2 (attr không đổi): `card_offset` đi theo hệ trục đã xoay roll (đưa về -90..90 độ, `_wrap_half`) và twist chung, không gồm rollJitter, nên cả chồng thẻ xoay, xoắn cùng nhau; twist tính theo độ dài cả curve (`twist_angle` = twist x t x keep) để thẻ dài ngắn khác nhau xoắn khớp. Card một thẻ (keep 1, không offset) như cũ.
- Plugin `MT_HairCard` 1.1: attr mới `widthScale`, `rollJitter`, `keep` (chỉ dựng phần đầu curve), `layerOffset` (đẩy ra ngoài da, tăng dần `smoothstep(t / offsetRamp)`, `offsetRamp` mặc định 0.18, card nhiều lớp từ lần 3 đặt 0), `sideOffset` (tỉ lệ theo width x widthScale), `templatePivot` (nối từ `mẫu.rotatePivot`: có nối thì gốc là đầu bbox gần pivot, không nối thì đầu gần gốc toạ độ như 1.0). Ở 1.1 hai độ dời đi theo hệ trục chưa xoay roll (1.2 đã đổi, xem trên).
- Đổi chung cho mọi card (1.1): pháp tuyến hệ trục card hướng vào da đầu (side = dây cung x pháp tuyến Proxy), nên mặt trước được đặt quay ra ngoài: plane đảo bề ngang (u tăng ngược side), mẫu dùng phép biến đổi giữ chiều (hướng ngọn -> tiếp tuyến, mặt trước theo tổng pháp tuyến Newell -> ra ngoài, ngang = ngọn x trước), độ dày mẫu tính từ tâm bbox. `lift` dương giờ là ra ngoài da (1.0 là vào trong).
- Chưa làm (có thể thêm): độ rộng theo bề ngang thật của mẫu (nên hỏi người dùng, mẫu extract từ card thật có bề ngang có nghĩa) (hiện mẫu bị co giãn về Width x hệ số lớp như card một thẻ), sway ngọn như file cũ, cảnh báo mẫu ít hàng đỉnh, nút chọn thẻ theo lớp, gán lại lớp, Bake gộp mesh theo lớp, số thẻ mỗi lớp chỉnh được.

### Snap To Guides (nút đã bỏ khỏi cửa sổ ở lần 4, code giữ; `guide_bind.snap_selected`, plugin `MT_GuideBind` 1.1)

- Kết quả tìm (2026-12-19): Curve Warp của Maya, Curve modifier của Blender (GPL), GS Bind cho geometry đều là "path deform", vật mẫu phải nằm dọc trục X/Y/Z thế giới. Không có repo nào chuyển curve xoắn sang Guide. Ta tự tìm trục riêng của curve nên không cần xếp trục.
- Vùng chọn: Guide (chọn group Guide là lấy mọi Guide bên trong) + đúng 1 curve mẫu (curve, mesh card, group card; không nhận Curve Generate, curve mẫu đang gắn thì báo Unbind trước). 1 undo `MT_SnapToGuides`, chọn sẵn các bản sao, curve mẫu giữ nguyên.
- Nhân bản (`_source_kind`, `_duplicate_source`): card tab Cards dùng `hair_card.duplicate_card`; card tool khác (group cha của curve có mesh mà history có curve, như GS: `gsCard1 > pathCurve1, geoCard1`, mesh lấy từ `GSCT_CurveMeshGeneratorNode`) thì `duplicate(group, upstreamNodes=True)`, báo lỗi nếu mesh lấy dữ liệu từ node DAG ngoài group; curve trơn thì duplicate thường.
- Toán (`transfer_points`): trục chính `_Axis` = đa thức bậc tối đa 3 (có hằng số) khớp bình phương tối thiểu với CV theo tỉ lệ độ dài, đoạn gốc 15% (`ROOT_BLEND`) nắn dần về CV gốc (smoothstep) nên gốc trùng gốc Guide và độ xoắn tăng dần từ gốc. Độ lệch CV tính trong hệ trục parallel transport dọc trục (200 mẫu), hướng lệch chính (PCA trên mặt U, S) đặt theo trục ngang S của Guide; `_guide_up`: S = (gốc -> ngọn Guide) x pháp tuyến Proxy, nên sóng phẳng nằm song song bề mặt. Vị trí dọc Guide = tỉ lệ độ dài dọc trục x độ dài Guide.
- Plugin 1.1 thêm `bindLengths[i]` (khoảng cách dọc trục chính từ gốc tới từng CV, toạ độ thế giới), có thì dùng thay độ dài dọc curve: lò xo uốn theo Guide cả chiều dài (trước đây đoạn quá độ dài Guide dính cứng vào ngọn). Bind thường cũng ghi `bindLengths` (`axis_lengths`). Node 1.0 trong scene đang mở: Bind bỏ qua mảng này, Snap báo mở scene mới (`_has_lengths_attr`).

### Mục 5 Groom Modifiers: Align To Guides, bỏ Random Flip UV (người dùng yêu cầu 2026-12-19)

- Bỏ hẳn nút Random Flip UV (cả hàm `random_flip_uv` ở UI và logic).
- `align_and_deform_curves`: Deform to Guide Shape chỉ uốn hướng chính, giữ sóng, xoắn của Curve (`_deform_keep_detail`): trục chính là đa thức bậc 3 qua gốc khớp bình phương tối thiểu với CV theo tỉ lệ độ dài (`_fit_main_axis`), độ lệch CV so với trục tính trong hệ trục parallel transport (`_transport_frames`) rồi gắn lại lên trục mới trộn từ Guide. Curve ít CV hạ bậc nên vẫn uốn theo dáng Guide như cũ. Tắt Deform: chỉ xoay quanh gốc (`_rotate_to_direction`, code cũ). Bỏ qua Curve Generate (`_driven_by_follow_node`). Cả lần bấm 1 undo `MT_AlignToGuides`.

### Chấm CV (plugin `SourceCode/Plugins/MT_GuideDots.py`, node `mtGuideDots`, typeId `0x0007F1A1`)

- Chỉ hiện ở chế độ Control Vertex: mọi CV có chấm, CV chọn đổi màu, Soft Selection chuyển màu dần. Guide và Curve thường có cỡ, màu riêng (attr `dot*` và `curveDot*`).
- Một node `MTGuideDot|MTGuideDotShape`, ẩn Outliner, `setDoNotWrite`, xoá trước khi lưu. `guide_display.start()` gỡ rồi nạp lại plugin.

### Hiển thị Curve thường

- `guide_display.apply_curve_style` / `_style_plain`: ghi plug bằng API, không vào undo, bỏ qua plug bị nối hoặc khoá. Tắt thì trả về mặc định Maya (người dùng đã được báo).

### Icon và Tool Settings

- Icon `icons/MT_CreateGuide.png`, `icons/MT_GrabGuide.png` (vẽ bằng `Tools/MakeIcons/make_guide_icons.py`).
- `guide_tool_settings.py` ghi đè `defaultToolValues`: ctx của tool thì dựng bảng riêng, có Reset Tool. Đồng bộ ô hai nơi bằng `guide_display.SETTING_CONTROLS` + `sync_controls`.

## Đã commit `dd08681` trên `dev_guide`, merge fast-forward vào `main`, push cả hai nhánh (2026-12-19). Mọi chỗ ghi "Chưa commit" ở trên đều đã nằm trong commit này.

### File trong commit `dd08681` (sau `dd33256`)

- Thêm: `SourceCode/Plugins/MT_HairCard.py` (1.2), `SourceCode/Logic/hair_card.py`, `SourceCode/UI/hair_card_ui.py` (mục 6. Card Layers); `SourceCode/Plugins/MT_GuideBind.py`, `SourceCode/Logic/guide_bind.py` (Bind, Snap To Guides, chưa có nút).
- Sửa: `SourceCode/UI/hair_card_ui.py`, `SourceCode/Logic/guide_bind.py`, `SourceCode/Plugins/MT_GuideBind.py` (Snap To Guides); `SourceCode/UI/MT_HairTools.py` (mục 6. Card Layers, Display thành 7, nút Guide Mode tạm thành Clear Guides, tooltip Grab, CVs, Duplicate); `SourceCode/Logic/curve_duplicate.py` (Duplicate nhân cả card); `SourceCode/Logic/guide_display.py` (`GUIDE_MODE_ENABLED`, `guide_mode_enabled`, `locking_curves`, mở tool gọi `_apply_edit_mode`); `SourceCode/Logic/guide_tool.py` (`_target_transform`, `_any_curve_transform`); `SourceCode/Logic/guide_grab.py` (lọc đối tượng, thông báo khi tạm bỏ Guide Mode); `SourceCode/Logic/hair_tools_logic.py` (`guide_mode_enabled`); `HANDOFF.md`.
- Không commit: `SceneTest/`, `backup_before_restart_20261217_220151/`.

## Lưu ý khi commit

- `MT_HairTools.py` là CRLF, blob trong git cũng CRLF (`core.autocrlf=true`): `git diff` và `--stat` báo đổi gần cả file, xem bằng `git diff --ignore-cr-at-eol`. Kiểm tra `git diff --cached --stat` khi commit.

## Việc đã xong (thử trên Maya 2023)

- Launcher, bộ cài, Create Guide, Grab kéo và đổi cỡ: người dùng xác nhận.
- Chấm CV, soft selection, Guide Mode, icon, Tool Settings, relax, phạm vi, quét chọn, chuột giữa: gọi thẳng hàm trên Maya có giao diện.
- Generate (mayapy): rải đúng vùng, không chìm, chọn Face, undo; 1000 Curve 0.34 giây. Paint Mask, Flood, nút Generate trên Maya có giao diện.
- Curve bám Guide: kéo 1 Guide (17 Guide, 1000 Curve) tính lại 215 Curve trong 0.04 giây; tweak giữ; undo, lưu, mở lại, Apply, Discard, EM parallel đúng.
- Grab trên Curve thường (2000 Curve): kéo, relax, quét chọn, phạm vi, chuột giữa, đổi mode đúng.
- Hiển thị Curve: màu, độ dày, chấm CV đúng; đổi màu 2000 Curve 0.07 giây.
- Rebind: nối lại `inGuides`, giữ tweak, undo/redo khớp, chạy lần 2 không đổi gì, xoá Guide rồi Rebind đúng, phạm vi theo vùng chọn. Thêm 1 Guide vào 16 Guide đổi 587/2000 Curve quanh Guide mới, 0.05 giây.
- Ô CVs: Curve thường 5 -> 9 và undo, Guide 5 -> 9, Guide Mode ON chọn Curve thường thì không tác động, không chọn gì thì đổi `guideCVs`; Curve Generate 7 -> 10 -> 7 tweak và ngọn trở lại đúng, 12 CV vẫn bám Guide, Curve khác không đổi, undo đúng, Rebind giữ số CV, curve có history khác bị bỏ qua. 2000 Curve Generate: bắt đầu kéo 0.36 giây, mỗi bước kèm vẽ lại 0.41 giây.
- Duplicate: bản sao Curve Generate trùng khít bản gốc kể cả tweak, giữ số CV riêng, cùng đổi theo Guide, chỉnh bản sao không ảnh hưởng bản gốc; bản sao Guide giữ màu, độ dày, nằm trong `MT_HairGuides_GRP`; undo đúng; Ctrl+D Guide được áp lại độ dày.
- Hair Card (mayapy, 50 Curve Generate): tạo cho group, hàng đầu nằm giữa gốc, bề ngang nằm trên bề mặt Proxy, tạo lại bỏ qua Curve có card và Guide, kéo Guide card chạy theo và hàng cuối ở ngọn, ô theo vùng chọn và undo một bước, không chọn đổi mọi card và lưu, mẫu 10 đỉnh giữ UV, Clear Template trên một Curve, lưu mở lại khớp, xoá, bake, dọn card mất Curve. Bản group riêng: group chứa đúng Curve và mesh, nằm trong group Generate, Delete trả Curve về group Generate, Duplicate ra group riêng và undo đúng, xoá group thì node mất, bake, dọn group trống, Discard Preview không sót node, chuyển card bản đầu sang group riêng. Bind To Guides (card giả lập bằng `extrude`, group ngoài bị dời, xoay, scale): vừa gắn dáng không đổi (1e-15), quay Guide 40 độ thì curve trùng Guide quay theo (lệch 0.0002), mesh chạy theo, gốc đứng yên, undo, lưu mở lại, gắn lại giữ dáng, Unbind giữ dáng, xoá Guide curve đứng yên, bỏ qua Guide và Curve Generate; 500 curve 10 CV: gắn 0.46 giây (17 node), kéo 1 Guide 0.09 giây mỗi bước, kéo cả 17 Guide 0.29 giây. Maya có giao diện: 2 tab Curves và Cards, bấm Create Cards ra `hairCard1 > curve1, hairCardGeo1`, ô đọc đúng width.
- Clump và mặc định 0 (mayapy, 60 Curve): Generate bỏ qua giá trị cũ còn trong optionVar (sóng 0, Curve 5 CV); Clump 100% 1 lọn ngọn trùng ngọn Guide, gốc yên; 3 lọn ra đúng 3 ngọn mỗi Guide; dời Guide khớp với tính lại sau khi mở scene; chọn 1 Curve chỉ Curve đó đổi, undo đúng; Duplicate Curve chụm + sóng trùng khít. Maya có giao diện: đủ ô Clump, mọi ô bắt đầu 0, Clump Count 1.
- Wave & Curl theo vùng chọn (mayapy, 60 Curve): chọn 1 Curve thì chỉ Curve đó đổi và tăng CV, attr chung giữ nguyên; ô hiện đúng thông số Curve chọn; undo, redo đúng; kéo trên 2 Curve một undo; Duplicate giữ xoắn riêng; không chọn thì mọi Curve đổi, thông số riêng khác vẫn giữ; lưu mở lại khớp.
- Wave & Curl (mayapy): 200 Curve bật sóng thì 5 -> 24 CV, xoắn 39 CV, gốc đứng yên, tweak giữ, Duplicate trùng khít, kéo Guide sóng chạy theo, lưu mở lại khớp; giữ độ dài: sợi 8.16 so với 8.03 không sóng (tắt: 9.63). Hàm `styled_points`: xoắn đúng bán kính kể cả trục cong, sóng nằm trong một mặt phẳng, giữ độ dài đúng 10.0. 2000 Curve dày CV: kéo ô 0.86 giây mỗi bước, kéo Guide 0.39 giây, thả ô và tăng CV 1.07 giây. Maya có giao diện: có đủ ô, chọn Curve thì ô đọc từ node, undo trả `curlRadius` về 0.
- Align To Guides (mayapy): lò xo 41 CV giữ xoắn (độ lệch quanh trục 0.19..0.34 trước, 0.19..0.40 sau), trục quay theo Guide, curve 5 CV vẫn uốn theo Guide, Curve Generate không đổi, undo một bước, Preserve Hair Length 9.256 so với 9.266. Maya có giao diện: không còn nút Random Flip UV.
- Bind To Guides trên Maya có giao diện: tab Cards có 5 mục đúng thứ tự, plugin `MT_GuideBind` được nạp, bấm Bind trên group `gsCard1` giả lập tạo `guideBind1`, kéo Guide thì ngọn curve dời (0.2 -> 1.2), Unbind xoá node và giữ dáng.
- Tạm bỏ Guide Mode trên Maya có giao diện: Guide đang ẩn hiện lại và curve đang khoá được mở khi mở tool, chọn cùng lúc Guide và curve không bị bỏ ra, ô CVs và Grab (đang chọn) nhận cả hai, Grab không chọn gì chỉ nhận Guide, curve vẽ mới không bị khoá, nút thứ ba là "Clear Guides". Bài thử Bind và Card trên mayapy chạy lại không lỗi.
- Snap To Guides (mayapy, card GS 2.0.5 thật tạo bằng `gsct_createNewCard`, lò xo 60 CV 6 vòng bán kính 1): 3 Guide ra `gsCard2..4`, gốc lệch 0, CV cách Guide trung bình 0.99, mesh lấy từ curve bản sao, curve mẫu không dời; uốn ngọn Guide thì cả lò xo đi theo (vẫn cách 0.99); undo, redo, lưu mở lại khớp; mặt card GS giữ kiểu quay quanh trục (khoảng cách đỉnh tới trục 0.46..1.42 bản gốc, 0.64..1.47 bản sao); curve sóng phẳng nằm song song bề mặt (lệch theo pháp tuyến 0.001 so với 1.08); card tab Cards làm mẫu ra group `hairCard#` có card và bám Guide; báo lỗi đúng khi thiếu Guide, thiếu curve, 2 curve, curve mẫu đã gắn; Bind thường vẫn giữ dáng (3e-15); 50 Guide 0.24 giây. Maya có giao diện: có nút, bấm ra bản sao gắn Guide, undo sạch.
- Card nhiều lớp (mayapy, Proxy cầu bán kính 5, Curve dài khoảng 7.5): 5 thẻ mỗi cụm đúng tên; khoảng cách giữa thẻ tới tâm cầu 5.35 (Dày), 5.55 (Vừa), 5.65 và 5.77 (Thưa), 5.93 (Mỏng), gốc mọi thẻ lệch da dưới 0.015; mặt trước quay ra ngoài (pháp tuyến . hướng ra 0.95..1.0); 2 thẻ Thưa lệch hai bên; lift dương đẩy card một thẻ ra ngoài; mẫu lớp Dày chỉ áp cho cụm đang chọn, tâm hàng đỉnh gần pivot trùng gốc Curve (lệch 0), dời pivot sang đầu kia thì gốc đổi đầu, mặt trước mẫu ra ngoài; đổi Roll lớp Mỏng áp 3 thẻ, undo đúng; Duplicate ra group mới 5 thẻ cùng lớp, seed, mẫu, trùng khít (lệch dưới 1e-4); xoá 1 thẻ group còn 4, xoá qua Curve thì group mất; Bake 5 thẻ; undo tạo sạch node. 200 cụm (1000 thẻ): tạo 3.4 giây, tính mesh 1.5 giây, đổi Layer Gap 1.4 giây. Maya có giao diện: tab Cards có 6 mục (2. Card Layers), đủ ô, nút tạo, Set, x, ô lớp, ô chung chạy đúng, vừa chiều rộng 380.
- Xếp tầng lần 3 (mayapy, đo bằng tia theo từng cạnh cắt mặt thẻ khác): scene `SceneTest/Test.ma` sau Reset Card Shape (mẫu 10 hàng, Curve cong gắt ở gốc): 0 cặp cắt nhau ở Layer Gap tự đặt, Layer Gap 0, twist 60, roll 30, roll -180, Roll Mỏng 25, undo đúng; độ đẩy tầng Mỏng 0.56 với thẻ rộng khoảng 3. Bản chỉ cộng góc xoay (chưa bù độ võng giữa hai hàng) còn chạm ở đoạn cong; giữ nguyên twist -720 của scene thì mẫu 10 hàng méo, đo không có ý nghĩa. Scene tự dựng (cầu, 200 cụm plane 12 hàng, Curve dựng ở gốc rồi chảy xuống): 0/300 cặp cắt nhau ở mặc định, Roll 25 mọi lớp, Bend 60 và -60, twist 90, Layer Gap 0.05, Width x lớp Dày 2 trên một cụm, undo; gốc thẻ Vừa cách gốc Curve 0.08, Mỏng 0.30 (Width 0.91). Tạo 200 cụm 4.6 giây, kéo Width 1000 thẻ 0.08 giây mỗi bước, đổi Layer Gap 1.7 giây.
- Lần 4 (mayapy, cầu, 50 Curve, mẫu plane 12 hàng cho Dày, Vừa (2 mẫu dài 8 và 5), Mỏng, optionVar cũ roll -180, twist -720, lift -1): chưa gán mẫu thì báo lỗi; cụm có đúng Thick, Mid, Thin (bỏ Thưa); bề ngang gốc 1.2, 0.9, 0.4 đúng mẫu; roll, twist, lift 0; Mid chọn mẫu dài 8 (Curve khoảng 8.6); 0/150 cặp cắt nhau; tạo 50 cụm 0.31 giây; gán mẫu Thưa sau thì cụm mới có 5 thẻ; x bỏ mẫu Mỏng giữ thẻ cũ, undo trả mẫu. Maya có giao diện: không còn tab, 7 mục đúng thứ tự (6. Card Layers, 7. Display), 4 ô tên mẫu, Set và CREATE LAYERED CARDS qua hàm của nút ra `hairCardGeo1_Thick`, mở scene mới ô tên về "Chưa gán mẫu".
- Bố cục: Maya có giao diện thấy 6 mục đúng thứ tự, nút Duplicate, không còn ô Curve CVs (nút Guide Mode hiện đang tạm thành Clear Guides).

## Việc chưa xong

- Người dùng thử Wave & Curl bằng chuột thật (giá trị mặc định, cỡ slider có hợp với cỡ đầu thật không).
- Người dùng thử bằng chuột thật: Duplicate, mục 4 Edit Curves (ô CVs trên Curve thường và Curve Generate có chỉnh tay), mục Display, Rebind, Grab trên Curve thường, Curve bám Guide, Generate, Apply, Mask Tools.
- Commit lên `dev_guide` khi người dùng bảo.
- Có thể thêm cho Wave & Curl: thông số theo từng Guide (trộn theo trọng số), Mask độ xoăn, nút giảm số CV về mức cần thiết.
- Có thể thêm: nút tách Curve khỏi Guide, Curve bám khi Proxy biến dạng, tweak xoay theo dáng Guide, scrollLayout cho cửa sổ, hiện Mask ngoài tool tô, nhiều Mask, Mask độ dài, tự Rebind sau khi dời Guide duplicate.

## Cách đã thử nhưng thất bại

- Copilot viết Create Guide: `x, y = cmds.draggerContext(..., anchorPoint=True)` lỗi vì trả 3 số; `space='screen'` và `viewToWorld` theo pixel lệch khi Windows scale. Đã thay bằng `space='world'`, `projection='viewPlane'` và tia từ camera.
- Hiểu sai ý chấm CV 2 lần. Ý đúng: chấm ở mọi CV khi ở chế độ Control Vertex, CV chọn đổi màu.
- Chấm bằng cube nhỏ bật `displayVertices`: VP2 không theo màu override, đã chuyển sang plugin.
- Chỉ bật lại hilite sau rebuild không đủ, phải bật lại cả `selectType -ocm -cv`.
- `MFnTypedAttribute.indexMatters = True` trên attr mảng typed lỗi `kInvalidParameter`: bỏ đi.
- `MFnNurbsCurve.setCVPositions` trên curve có history làm mất tweak các CV khác.
- Ghi tweak trước khi shape tính lại số CV mới: ghi rơi nhầm vào CV cuối. Phải `getAttr spans` trước.
- Script thử có chữ tiếng Việt chạy qua `exec(open().read())` trong maya.exe lỗi im lặng; ghi file kết quả tiếng Việt bằng `open(..., 'w')` lỗi cp1252, phải dùng `io.open(..., encoding='utf-8')`.
- Script thử: `cmds.arclen` tự ghi một bước undo không tên, gọi giữa thao tác và `cmds.undo()` làm tưởng undo hỏng. Trong Maya có giao diện, mỗi hàm gọi qua `evalDeferred` là một bước undo (`__main__.stepX`) bọc mọi chunk bên trong, và `select` cũng vào undo.
- Bind To Guides: lấy mẫu dáng nghỉ của Guide ở Python (API 2.0) còn dáng hiện tại ở plugin (API 1.0) thì lệch khoảng 0.001 ngay lúc gắn; đã chuyển sang lưu nguyên Guide (CV, knot) để plugin lấy mẫu cả hai cùng một cách.
- Bind To Guides bản đầu dùng một node cho mọi curve và đọc lại cả mảng dáng nghỉ ở mỗi curve: kéo 1 Guide với 500 curve mất 0.15 giây; đã dùng khoá rút gọn và chia node theo Guide chính (còn khoảng 0.06 giây).
- Script đo truyền tên transform vào `guide_bind.bind()` thì dữ liệu gắn không được ghi (so tên shape với tên transform), số đo nhanh giả; đã sửa `bind()` tự đổi sang shape. Khi đo luôn kiểm tra curve có thật sự dời.
- Card nhiều lớp lần 1: đoán sai nguyên nhân lộn xộn là mẫu nghiêng, cong (chỉ nhìn ảnh). Mở scene người dùng mới thấy mẫu thẳng phẳng, lỗi do thông số Card Shape đã lưu (widthRoot, widthMid 0, roll -180, lift -1, width 6.4) và Layer Gap lớn. Khi người dùng báo card lạ: mở scene đọc attr node trước khi sửa.
- Duỗi mẫu bằng cắt lát vuông góc hướng dài (PCA): mẫu cong, xoắn thì hàng gốc bị cắt xiên (t 0..0.04), gốc lệch 16% bề ngang. Đã chuyển sang lấy t theo UV chạy dọc thẻ.
- Script thử dùng `lambda *a, i=layer:` (chỉ Python 3): thay bằng hàm `_bind`.
- `git stash push` trên file chưa track không làm gì (đừng dùng để so bản cũ).
- Script Python sửa file bằng `t.index(chuỗi)`: chuỗi xuất hiện sớm hơn ở chỗ khác (ví dụ trong hàm phụ) thì cắt nhầm đoạn. Luôn kiểm tra `t.count(chuỗi) == 1` trước khi cắt.
- Smooth bản đầu dùng `_push_out` (CV chìm vào Proxy thì bật ra đúng offset): CV lún dần rồi bật ra liên tục, người dùng thấy curve rung. Thử brush phải đo chuyển động từng bước (quãng CV đi ngược lại bước trước), không chỉ đo dáng cuối.
- Card GS, đo chỗ thẻ đâm nhau rồi đẩy cả thẻ ra: thẻ đã uốn riêng không còn chung dáng nên bị đẩy tới 5.60, các tầng văng khỏi đầu. Đã đổi sang khe cố định, chỉ dời CV sau gốc.
- Card GS, mỗi lớp luôn tự tính hướng: các tầng không song song. Đo độ dài mẫu bằng `MFnNurbsCurve.length()`: sai khi curve có scale.

## Lỗi còn tồn / rủi ro

- Wave & Curl: biên độ, bán kính theo đơn vị scene và số sóng tính trên cả sợi (sợi ngắn sóng dày hơn). Kéo ô trên 2000 Curve dày CV khoảng 0.9 giây mỗi bước (không chọn gì). Số CV đã tăng không tự giảm khi tắt sóng. Scene đang mở có node bản cũ thì phải mở lại scene (1.1: chưa có sóng; 1.2: chưa đổi riêng từng Curve). Không chọn gì thì ô tác động cả các group đã Apply.

- Snap To Guides: mặt card GS do GS tự tính lại (`initialTangentAxis`, `orientation` của generator) nên có thể khác chút so với bản gốc; lò xo dưới khoảng một vòng thì khó tách khỏi trục; chưa có Roll, ngẫu nhiên độ dài, gốc rải quanh Guide; Guide thêm sau không tự nhận bản sao.
- Bind To Guides: chưa thử với card GS thật (máy chỉ có bản .pyc của GS, đã thử bằng card giả lập). Tool khác liệt kê shape mà không lọc intermediate có thể vấp shape `...Orig` do deformer tạo. Lệnh Delete History trên curve sẽ xoá deformer (curve giữ dáng hiện tại). Guide không mang thông tin xoắn nên Guide xoay quanh chính nó thì curve không xoay theo. Thêm Guide mới thì phải bấm Bind lại. Nút Duplicate của tool trên curve đã gắn chưa được xử lý riêng.
- Tạm bỏ Guide Mode: Generate không chọn sẵn Curve mới (như khi Guide Mode bật); Grab không chọn gì chỉ uốn Guide, muốn uốn curve thì chọn curve trước; ô CVs bỏ qua curve đã Bind (có history deformer).
- Card nhiều lớp: mesh card so với lần tính lại sau `dgdirty` lệch khoảng 1e-5 (pháp tuyến Proxy từ `MMeshIntersector`), mắt thường không thấy. Seed theo toạ độ gốc lúc tạo: Curve vẽ tay dời gốc rồi bấm đổi thiết lập lớp vẫn giữ seed cũ (lưu trên mesh). Plugin 1.0 còn trong scene thì Create Layered Cards báo phải mở scene mới. Lift, hướng mặt card một thẻ đã đổi ở 1.1 (xem mục Card nhiều lớp).
- Card: Ctrl+D của Maya (không qua tool) chỉ nhân Curve, không nhân card; xoá riêng Curve thì node và mesh card còn (Clean Orphan Cards); Wave & Curl chỉ đổi Curve khi cả Amp và Count (Radius và Turns) khác 0, người dùng từng tưởng card chặn Wave & Curl; máy chưa nạp `MT_HairCard` mà mở scene có card thì node unknown (mở tab Cards rồi mở lại scene). Card Layers: lớp đã bỏ mẫu (nút x) thì thẻ cũ giữ mẫu đang dùng; mẫu bị xoá khỏi scene thì thẻ tạm về plane cho tới lần Set mẫu kế tiếp (lúc đó thẻ không còn mẫu bị xoá, `_drop_empty_cards`). Phím Alt + 2 chỉ có sau khi kéo lại file cài. Bộ cài ghi đè phím đang gán sẵn ở Alt + 2 (hotkey set `Maya_2023_GS` của người dùng có Alt + 2 là Smooth của GS CurveTools).
- Scene lưu bằng plugin 1.3 có `curveStyles` (7 phần tử mỗi Curve) mở bằng 1.4 sẽ đọc lệch thông số riêng (chỉ có ở scene thử của Claude, người dùng chưa dùng 1.3). Curve làm tâm lọn thì không đổi khi bật Clump (đúng thiết kế). Lọn chia theo khoảng cách gốc, chưa có thanh seed để đổi cách chia.
- `cmds.ls('*.isHairFlowGuide')` chỉ tìm ở namespace gốc.
- Undo Rebind trả đúng dáng nhưng `inGuides` có thể còn phần tử rỗng ở chỉ số cuối (vô hại).
- Kéo ô CVs trên rất nhiều Curve Generate hơi chậm (2000 Curve khoảng 0.4 giây mỗi bước).
- Máy chưa từng nạp `MT_HairFollow` mà mở scene có Curve Generate thì node thành unknown, Curve rỗng cho tới khi mở tool rồi mở lại scene. Scene đang mở có node của bản 1.0 thì ô CVs và Duplicate trên Curve Generate bị bỏ qua cho tới khi mở scene mới.
- Bỏ tick "Áp màu..." trả cả curve người dùng tự đặt màu về mặc định; bật thì áp cả curve không phải tóc.
- Undo/redo nhiều lần rebuild liên tiếp chỉ nhớ hilite của lần gần nhất. Chấm là locator: tắt Show > Locators hoặc Isolate Select thì không hiện.
- Bản Maya cũ không có `lineWidth`, `hiddenInOutliner`, `MPlug.isDestination`: code có kiểm tra hoặc dự phòng. Plugin cần `MPxDrawOverride` (Maya 2016+). Chưa chạy thử bằng Python 2.7.
- Fit To Hair Block: khối tóc thật mới thử một kiểu (ngang vai, uốn sóng, rẽ lệch). Đuôi ngựa, búi, tết, xoăn, vuốt ngược mới thử trên khối tự dựng đơn giản; chưa thử tóc rất dài, dựng đứng, nhiều chỗ buộc. Gốc ngay mép khối tóc có thể không tìm được đường. Bím dài: một phần Curve dừng ở giữa thân bím. Khối tóc ít mặt thì Curve ngắn và kém chính xác hơn. Curve nào không tìm được đường thì giữ nguyên, chọn lại bằng menu SELECT. Chưa chạy bằng Python 2.7 và Maya 2025 trở lên (mới kiểm tra cú pháp Python 2.7).
- Card Layers GS: thẻ uốn chéo nhau vẫn cắt nhau, các thẻ có thể chạm nhau sát gốc vì chung gốc. Nút Rebuild của GS cắt liên kết với Curve. Căn lại ghi đè Orientation, Twist chỉnh tay. Kéo Guide nhiều thì độ dời tầng không tự xoay theo, phải bấm căn lại. Xoá Curve (hoặc Generate lại khi chưa Apply) thì card còn lại và đứng yên. Duplicate của `curve_duplicate.py` (không có nút) chưa nhân card GS. Chưa thử Python 2.7.

## Bước tiếp theo

0e. **Người dùng thử Smooth %** của bút Grab bằng chuột thật: mạnh yếu có vừa tay không (`SMOOTH_RATE`, `SMOOTH_PER_PIXEL`).

0d. **Người dùng thử mục "7. Card Layers"** với card GS trong scene thật. Sau đó hỏi: có bỏ hẳn code card cũ (`hair_card.py`, plugin `MT_HairCard`) và script thử `Tools/GSCardLayersTest/` không.

0c. **Người dùng thử mục "6. Fit To Hair Block"**, chỉnh Layer Border theo phản hồi, thử khối tóc thật của kiểu đuôi ngựa, búi, xoăn (chỗ chạy sai chiều thì gán Flow Curves).

0a. **Người dùng thử bố cục mới** (4f): kéo lại `install_MT_HairTools.py` vào viewport để có phím Alt + 2 (tool đã nằm đúng chỗ nên bộ cài không chép lại), mở lại cửa sổ.
0b. Snap To Guides, Bind To Guides, Create Cards một thẻ, Card Shape đã bỏ khỏi giao diện (lần 4), code còn: hỏi người dùng có cần lại phần nào. Hỏi có bỏ màu cả Set Proxy Mesh và các nút Flip không.
2. Còn chờ người dùng trả lời: có tự đặt Wave Count = 3, Curl Turns = 4 khi kéo Amp, Radius lúc Count đang 0 không; đề xuất cho Wave & Curl, Clump tác động lên curve GS đã gắn.
3. Người dùng vẫn cần thử bằng chuột thật (khởi động lại Maya để nạp `MT_HairFollow` 1.4): Clump, Wave & Curl theo vùng chọn, Align To Guides, Duplicate, ô CVs, Rebind, mục Display; sửa theo phản hồi.
5. Commit sau: không thêm dòng Co-Authored-By; không commit `SceneTest/`, `backup_before_restart_*/`.

## Git

- `main`: `43ca675` (launcher + bộ cài), đã push.
- `dev_guide` (nối `origin/dev_guide`): `ace1626` Create Guide; `59e8d34` hiển thị Guide, Guide Mode, rebuild, Grab; `eb7935e` Generate theo Mask, Apply, khoá curve thường. Đã push. Phiên 2026-12-18/19 (Generate bám Guide, Rebind, Duplicate, ô CVs, Display, Wave & Curl, Clump, Align To Guides) đã commit `dd33256` và push lên `dev_guide` ngày 2026-12-19.
- 2026-12-20: commit sắp lại cửa sổ, Alt + 5 cho Grab, Card Layers không dựng plane, thanh cuộn dọc, Export Mask, Import/Export vào Mask Tools; đã push `dev_guide`.
- 2026-12-26: `dev_guide` trên máy và GitHub trùng nhau ở `c0cbb20` (mốc trước khi thêm Fit To Hair Block).
- 2026-12-26: commit Card Layers bằng card GS, Smooth % của Grab và phím Alt + 2 trên `claude/project-thread-z3hfbg`, gộp fast-forward vào `main` (gồm cả Fit To Hair Block). `dev_guide` vẫn ở `c0cbb20`, làm mốc quay lại.
- `stash@{0}` "On dev_guide: HANDOFF dev_guide": bản `HANDOFF.md` rút gọn viết trên `dev_guide`. Phần card GS đã chép sang file này; `git stash pop` sẽ xung đột với file này.
- `backup_before_restart_20261217_220151/` và `SceneTest/` là untracked, không commit.

## Quy ước cần nhớ

- Trả lời tiếng Việt, gọi người dùng "anh yêu", tự xưng "thần thiếp".
- Code Maya tương thích Python 2.7 và 3.x, file có `# -*- coding: utf-8 -*-`, comment tiếng Việt có dấu. `MT_HairTools.py` dùng CRLF: sửa bằng Python đọc `newline=''`, chuẩn hoá về `\n` rồi ghi lại `\r\n` (sed của Git Bash có thể bỏ `\r`).
- Thử không giao diện: `PYTHONIOENCODING=utf-8 "/c/Program Files/Autodesk/Maya2023/bin/mayapy.exe"` với `maya.standalone`.
- Thử có giao diện: `maya.exe -noAutoloadPlugins -command "python(\"exec(open('<script>').read())\")"`, script trong scratchpad chỉ dùng chữ ASCII, ghi kết quả bằng `io.open(..., encoding='utf-8')`. Nối bước bằng `evalDeferred`, cuối `cmds.file(new=True, force=True)` rồi `cmds.quit(force=True)`. Bọc lệnh bằng `timeout`; `maya.exe` thỉnh thoảng trả 127, chạy lại là được.
- Script thử dùng chung prefs với Maya của người dùng: lưu và trả lại mọi optionVar đã đổi (chưa có thì xoá). Chỉ tắt process Maya mình mở.
- Lỗi Python trong plugin vẽ chỉ in ra Script Editor; muốn bắt thì gọi thẳng hàm plugin trong mayapy.
- Tài liệu không dùng dấu chấm giữa (U+00B7).
