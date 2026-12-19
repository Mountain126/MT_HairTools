# HANDOFF - MT_HairTools

Cập nhật: 2026-12-19

## Mục tiêu

Nâng cấp phần Guide và Generate của MT_HairTools (Maya 2023, hair card). Thứ tự:

1. Create Guide: click cắm Guide lên bề mặt Proxy (giống Add Guide của XGen). **Người dùng đã xác nhận chạy được.**
2. Hiển thị và chỉnh Guide: rebuild số CV, màu và độ dày, chấm CV to, soft selection, Guide Mode, Grab. **Đã thử trên Maya có giao diện; Grab người dùng đã kéo được bằng chuột thật.**
3. Generate Curves theo Density Mask, Curve bám Guide theo thời gian thực, Rebind, Grab và ô CVs dùng cho mọi curve, Duplicate giữ thuộc tính, mục Display riêng. **Đã viết, thử bằng script trên mayapy và Maya có giao diện, chờ người dùng thử bằng chuột thật. Đã commit.**
3b. Wave & Curl (lượn sóng, xoắn lò xo) cho Curve Generate, vẫn bám Guide (người dùng duyệt 2026-12-19: thông số chung mỗi lần Generate, tự tăng số CV, co trục giữ độ dài). **Đã viết, thử bằng mayapy và Maya có giao diện, chờ người dùng thử. Đã commit.**
3c. Mục 5: bỏ nút Random Flip UV; Align To Guides chỉ uốn hướng chính, giữ sóng, xoắn của Curve. **Đã viết, thử bằng mayapy, chờ người dùng thử. Đã commit.**
3d. Ô Wave & Curl chỉ tác động Curve Generate đang chọn, không chọn thì mọi Curve Generate trong scene (người dùng yêu cầu 2026-12-19). Plugin `MT_HairFollow` 1.3 thêm thông số riêng từng Curve. **Đã viết, thử bằng mayapy, chờ người dùng thử. Đã commit.**
3e. Mọi ô sóng, xoắn mặc định 0, Generate luôn ra Curve thẳng; thêm Clump (chụm thành lọn theo Guide chính, mức chụm, số lọn; người dùng đã bỏ Clump Random) (người dùng yêu cầu 2026-12-19). Plugin 1.4. **Đã viết, thử bằng mayapy và mở cửa sổ trên Maya có giao diện, chờ người dùng thử. Đã commit.**
4. **Đang làm tiếp:** tạo card. Bản cũ có `hair_guide_cards.py`, `hairCardCurve.py` và 2 file UI trong `backup_before_restart_20261217_220151/`. Chưa chốt dùng làm nền hay viết lại, phải hỏi người dùng.

## Quyết định đã chốt

### Chung

- Claude tự viết và sửa code. Chỉ viết mô tả gửi Copilot khi người dùng bảo rõ.
- Cài đặt qua `launcher.py`: nút shelf và hotkey chỉ gọi `import MT_HairTools.launcher` rồi `MT_HairTools.launcher.run('<module>', '<hàm>')`, không có đường dẫn. Tên `MT_HairTools` ghi cố định vì zip GitHub giải nén ra `MT_HairTools-main`.
- Guide: transform có attr `isHairFlowGuide = True`. Guide mới gom vào group `MT_HairGuides_GRP`, tên `hairGuide#`, degree 3, tối thiểu 4 CV.
- Thiết lập người dùng lưu bằng optionVar tiền tố `MT_HairGuide_` (khoá và mặc định ở `guide_display.DEFAULTS`).
- cv[0] của mọi curve (Guide lẫn Curve thường) là gốc, nằm trên Proxy.
- "Curve thường" = mọi curve không phải Guide (Curve Generate, Curve vẽ tay).

### Bố cục cửa sổ (`SourceCode/UI/MT_HairTools.py`, file CRLF)

- Thứ tự mục: 1 Proxy Mesh, 2 Flip Curves, 3 Guides & Generation, 4 Edit Curves, 5 Groom Modifiers, 6 Display.
- Mục 5 (sau khi bỏ Random Flip UV): Wave & Curl, Clump, Distribute / Relax Curves, Random Transform, Align To Guides (Deform to Guide Shape, Preserve Hair Length, Blend Falloff, Min Lift Angle).
- Mục 5 đầu tiên là khối Wave & Curl: Wave Amp, Wave Count, Curl Radius, Curl Turns, Random %, Root Fade % (`mt_style_*`, `STYLE_CONTROLS`), ô tick "Giữ độ dài sợi khi có sóng, xoắn"; tiếp theo khối Clump: Clump %, Clump Count (`intSliderGrp` `mt_style_clump_count`, 1..10, gõ tới 50); hướng dẫn nằm trong tooltip. Mọi ô số bắt đầu từ 0 (Wave Count, Curl Turns tối thiểu 0). Chọn Curve Generate thì các ô đọc thông số của Curve chọn đầu tiên (`refresh_style_controls`, scriptJob SelectionChanged, Undo, Redo).
- Mục 3: nút "Create Guide" rộng hết hàng (chuột phải: "Set Selected Curves as Guides"); Paint Mask, Import Image, Mask Tools; Curve Count (`genCount` 200), Length Random (`genLengthRandom` 10); GENERATE CURVES (chuột phải: Rebind) và APPLY (chuột phải: Discard Preview). **Không có ô Curve CVs**: Generate dùng chung `guideCVs`.
- Mục 4 Edit Curves (người dùng yêu cầu: Grab, CVs dùng cho mọi curve nên tách riêng): ô "CVs" (`mt_guide_cvs`, khoá `guideCVs`); hàng 3 nút rộng 109 "Grab", "Duplicate", "Guide Mode: ON/OFF" (`mt_guide_mode_btn`, chuột phải: Clear Guides); Grab Radius, Select Radius, ô tick "Giữ độ dài" và "Không đâm vào Proxy". **Chỉ có một nút Guide Mode** (người dùng yêu cầu bỏ nút ở mục 3). Đổi Guide Mode thì slider CVs đọc lại.
- Mục 6 Display ở cuối, thu gọn sẵn (người dùng yêu cầu: thiết lập hiển thị chỉ chỉnh một lần, không xen giữa nút thao tác; sau này thêm thiết lập hiển thị khác vào đây). Nhóm "Guide" (Guide Color đỏ, Guide Width 3, chấm CV, CV Dot Size 10, CV Color 1.0 0.45 0.0, Selected CV 0.0 1.0 0.2) và nhóm "Curve thường" (`curveStyle` 1, `curveColor` 0.25 0.6 1.0, `curveWidth` 1, `curveShowDots` 1, `curveDotSize` 8, `curveDotColor` 1.0 0.85 0.1, `curveDotSelColor` 0.0 1.0 0.2). Tắt ô tick thì làm mờ ô liên quan.
- **Không có dòng ghi chú dưới hàng nút**: hướng dẫn nằm trong tooltip và bảng Tool Settings. `show_ui` đưa chiều rộng về `winWidth` (380) mỗi lần mở.

### Guide Mode

- Quyết định đối tượng của Grab, ô CVs và Duplicate: ON là Guide, OFF là Curve thường.
- ON: Curve thường bị khoá (`overrideDisplayType = 2`, bỏ khỏi vùng chọn và hilite; curve mới khoá qua `addNodeAddedCallback` + `evalDeferred`). OFF: Guide bị ẩn hẳn (`overrideVisibility = 0`, `overrideDisplayType` luôn 0; người dùng yêu cầu 2026-12-19, trước đó là Reference), Guide ẩn vẫn điều khiển Curve Generate; Clear Guides trả `overrideVisibility` về 1. Khoá, mở khoá không vào undo, áp lại khi mở scene.
- Create Guide và Set Selected Curves as Guides tự bật ON. Tắt khi đang Create Guide thì về tool Select; Grab thì giữ tool, đổi đối tượng, hiện lại `inViewMessage`.

### Create Guide (`guide_tool.py`, context `MT_CreateGuideCtx`)

- Click cắm Guide theo pháp tuyến, kéo để trượt, click gốc có sẵn rồi kéo để dời, Ctrl+Click xoá, Q thoát. Mỗi click một bước undo. Độ dài Guide mới = Guide gần nhất, chưa có thì 15% đường chéo bbox Proxy.

### Grab (`guide_grab.py`, context `MT_GrabGuideCtx`)

- Brush giống Grab của Sculpt: CV trong vòng (pixel) dời theo, falloff smoothstep ngược, gốc đứng yên, mặt phẳng kéo vuông góc hướng nhìn. 1 bước undo `MT_GrabGuide`. Ảnh hưởng truyền dọc curve (`SAMPLES_PER_SPAN = 10`, hàm cơ sở B-spline).
- Lọc che khuất bằng tia từ camera (Proxy chắn trước thì bỏ). "Giữ độ dài" (`grabKeepLength`), "Không đâm vào Proxy" (`grabCollide`, đẩy ra 0.2% đường chéo).
- Phạm vi: không chọn gì thì mọi đối tượng đang hiện; đang chọn thì chỉ các curve đó (`selected_target_shapes`). Curve Template/Reference do người dùng đặt thì bỏ qua (`_user_locked`).
- Shift + kéo: relax (`MT_RelaxGuide`). Ctrl + kéo: bỏ chọn; Ctrl + Shift + kéo: chọn thêm (`MT_GuideSelect`). Chuột giữa: dời curve trượt trên Proxy (`MT_MoveGuide`).
- B + kéo ngang: cỡ Grab (`grabRadius` 80); Ctrl + B: cỡ bút chọn (`grabSelectRadius` 30). Phím B bắt bằng Qt event filter (`_ResizeKeyFilter`). Modifier đọc bằng `cmds.getModifiers()`.
- Vòng brush do plugin vẽ, vị trí trong `sys.modules['MT_GuideDots_state']`. Tăng tốc: `_entries`, `_entry_screen`, `_invalidate`, `_box_near` (2000 Curve: bấm 0.07 giây).
- Curve Generate dời CV bằng `cmds.xform` thì Maya lưu tweak, Curve vẫn bám Guide.

### Ô CVs (`guide_tool.rebuild_drag`, `rebuild_change`)

- Không chọn curve: số CV của Guide mới và Curve Generate (`guideCVs` 5; Tool Settings của Create Guide cũng tên "CVs"). Đang chọn: kéo để đổi ngay, 1 bước undo `MT_RebuildGuide`. Đối tượng: `selected_curves()` theo Guide Mode. Slider hiện số CV của curve chọn sau cùng (`last_selected_curve`, dừng sớm).
- Guide và Curve không history: `curve -replace` từ bản chụp. `curve -replace` làm mất hilite và `selectType -ocm -cv`, phải bật lại cả hai (`capture_hilite_types`, `restore_hilite`), kể cả sau undo/redo.
- Curve Generate: ghi `curveSamples[i] = CVs - 2` trên node (`_rebuild_follow`, mỗi node một lần), Curve vẫn bám Guide. Tweak nội suy theo vị trí dọc curve (`_resample_tweaks`), về số CV cũ thì trả đúng tweak cũ. Phải `getAttr spans` ép shape tính lại trước khi ghi tweak; xoá tweak thừa bằng `removeMultiInstance`. Mảng `controlPoints` có thể còn phần tử "ma" ở chỉ số vượt số CV (đọc ra giá trị CV cuối): `_read_tweaks(shape, count)` bỏ qua.
- Curve có history khác, curve khép kín, node của plugin cũ chưa có `curveSamples`: bỏ qua, `cmds.warning`.

### Duplicate (`SourceCode/Logic/curve_duplicate.py`)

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

## Lưu ý khi commit

- `MT_HairTools.py` là CRLF (blob trong git LF, `core.autocrlf=true`): `git diff` báo đổi cả file, xem bằng `git diff --ignore-cr-at-eol`. Kiểm tra `git diff --cached --stat` khi commit.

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
- Clump và mặc định 0 (mayapy, 60 Curve): Generate bỏ qua giá trị cũ còn trong optionVar (sóng 0, Curve 5 CV); Clump 100% 1 lọn ngọn trùng ngọn Guide, gốc yên; 3 lọn ra đúng 3 ngọn mỗi Guide; dời Guide khớp với tính lại sau khi mở scene; chọn 1 Curve chỉ Curve đó đổi, undo đúng; Duplicate Curve chụm + sóng trùng khít. Maya có giao diện: đủ ô Clump, mọi ô bắt đầu 0, Clump Count 1.
- Wave & Curl theo vùng chọn (mayapy, 60 Curve): chọn 1 Curve thì chỉ Curve đó đổi và tăng CV, attr chung giữ nguyên; ô hiện đúng thông số Curve chọn; undo, redo đúng; kéo trên 2 Curve một undo; Duplicate giữ xoắn riêng; không chọn thì mọi Curve đổi, thông số riêng khác vẫn giữ; lưu mở lại khớp.
- Wave & Curl (mayapy): 200 Curve bật sóng thì 5 -> 24 CV, xoắn 39 CV, gốc đứng yên, tweak giữ, Duplicate trùng khít, kéo Guide sóng chạy theo, lưu mở lại khớp; giữ độ dài: sợi 8.16 so với 8.03 không sóng (tắt: 9.63). Hàm `styled_points`: xoắn đúng bán kính kể cả trục cong, sóng nằm trong một mặt phẳng, giữ độ dài đúng 10.0. 2000 Curve dày CV: kéo ô 0.86 giây mỗi bước, kéo Guide 0.39 giây, thả ô và tăng CV 1.07 giây. Maya có giao diện: có đủ ô, chọn Curve thì ô đọc từ node, undo trả `curlRadius` về 0.
- Align To Guides (mayapy): lò xo 41 CV giữ xoắn (độ lệch quanh trục 0.19..0.34 trước, 0.19..0.40 sau), trục quay theo Guide, curve 5 CV vẫn uốn theo Guide, Curve Generate không đổi, undo một bước, Preserve Hair Length 9.256 so với 9.266. Maya có giao diện: không còn nút Random Flip UV.
- Bố cục: Maya có giao diện thấy 6 mục đúng thứ tự, một nút Guide Mode có menu Clear Guides, nút Duplicate, không còn ô Curve CVs.

## Việc chưa xong

- Người dùng thử Wave & Curl bằng chuột thật (giá trị mặc định, cỡ slider có hợp với cỡ đầu thật không).
- Người dùng thử bằng chuột thật: Duplicate, mục 4 Edit Curves (ô CVs trên Curve thường và Curve Generate có chỉnh tay), mục Display, Rebind, Grab trên Curve thường, Curve bám Guide, Generate, Apply, Mask Tools.
- Commit lên `dev_guide` khi người dùng bảo.
- Có thể thêm cho Wave & Curl: thông số theo từng Guide (trộn theo trọng số), Mask độ xoăn, nút giảm số CV về mức cần thiết.
- Có thể thêm: nút tách Curve khỏi Guide, Curve bám khi Proxy biến dạng, tweak xoay theo dáng Guide, scrollLayout cho cửa sổ, hiện Mask ngoài tool tô, nhiều Mask, Mask độ dài, tự Rebind sau khi dời Guide duplicate.
- Tạo card.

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
- Script Python sửa file bằng `t.index(chuỗi)`: chuỗi xuất hiện sớm hơn ở chỗ khác (ví dụ trong hàm phụ) thì cắt nhầm đoạn. Luôn kiểm tra `t.count(chuỗi) == 1` trước khi cắt.

## Lỗi còn tồn / rủi ro

- Wave & Curl: biên độ, bán kính theo đơn vị scene và số sóng tính trên cả sợi (sợi ngắn sóng dày hơn). Kéo ô trên 2000 Curve dày CV khoảng 0.9 giây mỗi bước (không chọn gì). Số CV đã tăng không tự giảm khi tắt sóng. Scene đang mở có node bản cũ thì phải mở lại scene (1.1: chưa có sóng; 1.2: chưa đổi riêng từng Curve). Không chọn gì thì ô tác động cả các group đã Apply.

- Scene lưu bằng plugin 1.3 có `curveStyles` (7 phần tử mỗi Curve) mở bằng 1.4 sẽ đọc lệch thông số riêng (chỉ có ở scene thử của Claude, người dùng chưa dùng 1.3). Curve làm tâm lọn thì không đổi khi bật Clump (đúng thiết kế). Lọn chia theo khoảng cách gốc, chưa có thanh seed để đổi cách chia.
- `cmds.ls('*.isHairFlowGuide')` chỉ tìm ở namespace gốc.
- Undo Rebind trả đúng dáng nhưng `inGuides` có thể còn phần tử rỗng ở chỉ số cuối (vô hại).
- Kéo ô CVs trên rất nhiều Curve Generate hơi chậm (2000 Curve khoảng 0.4 giây mỗi bước).
- Cửa sổ không có scrollLayout: mở hết các mục thì mục Display có thể bị khuất.
- Máy chưa từng nạp `MT_HairFollow` mà mở scene có Curve Generate thì node thành unknown, Curve rỗng cho tới khi mở tool rồi mở lại scene. Scene đang mở có node của bản 1.0 thì ô CVs và Duplicate trên Curve Generate bị bỏ qua cho tới khi mở scene mới.
- Bỏ tick "Áp màu..." trả cả curve người dùng tự đặt màu về mặc định; bật thì áp cả curve không phải tóc.
- Undo/redo nhiều lần rebuild liên tiếp chỉ nhớ hilite của lần gần nhất. Chấm là locator: tắt Show > Locators hoặc Isolate Select thì không hiện.
- Bản Maya cũ không có `lineWidth`, `hiddenInOutliner`, `MPlug.isDestination`: code có kiểm tra hoặc dự phòng. Plugin cần `MPxDrawOverride` (Maya 2016+). Chưa chạy thử bằng Python 2.7.

## Bước tiếp theo

1. Làm card: hỏi người dùng hướng làm (dùng `hair_guide_cards.py`, `hairCardCurve.py` trong backup làm nền hay viết lại), card dựng từ Curve thường hay Curve Generate, có bám Guide không, UV, độ rộng, số đoạn.
2. Người dùng vẫn cần thử bằng chuột thật (khởi động lại Maya để nạp `MT_HairFollow` 1.4): Clump, Wave & Curl theo vùng chọn, Align To Guides, Duplicate, ô CVs, Rebind, mục Display; sửa theo phản hồi.
3. Hỏi merge `dev_guide` vào `main` khi người dùng muốn (commit không thêm dòng Co-Authored-By).

## Git

- `main`: `43ca675` (launcher + bộ cài), đã push.
- `dev_guide` (nối `origin/dev_guide`): `ace1626` Create Guide; `59e8d34` hiển thị Guide, Guide Mode, rebuild, Grab; `eb7935e` Generate theo Mask, Apply, khoá curve thường. Đã push. Phiên 2026-12-18/19 (Generate bám Guide, Rebind, Duplicate, ô CVs, Display, Wave & Curl, Clump, Align To Guides) đã commit và push lên `dev_guide` ngày 2026-12-19.
- `backup_before_restart_20261217_220151/` và `SceneTest/` là untracked, không commit.

## Quy ước cần nhớ

- Trả lời tiếng Việt, gọi người dùng "anh yêu", tự xưng "thần thiếp".
- Code Maya tương thích Python 2.7 và 3.x, file có `# -*- coding: utf-8 -*-`, comment tiếng Việt có dấu. `MT_HairTools.py` dùng CRLF: sửa bằng Python đọc `newline=''`, chuẩn hoá về `\n` rồi ghi lại `\r\n` (sed của Git Bash có thể bỏ `\r`).
- Thử không giao diện: `PYTHONIOENCODING=utf-8 "/c/Program Files/Autodesk/Maya2023/bin/mayapy.exe"` với `maya.standalone`.
- Thử có giao diện: `maya.exe -noAutoloadPlugins -command "python(\"exec(open('<script>').read())\")"`, script trong scratchpad chỉ dùng chữ ASCII, ghi kết quả bằng `io.open(..., encoding='utf-8')`. Nối bước bằng `evalDeferred`, cuối `cmds.file(new=True, force=True)` rồi `cmds.quit(force=True)`. Bọc lệnh bằng `timeout`; `maya.exe` thỉnh thoảng trả 127, chạy lại là được.
- Script thử dùng chung prefs với Maya của người dùng: lưu và trả lại mọi optionVar đã đổi (chưa có thì xoá). Chỉ tắt process Maya mình mở.
- Lỗi Python trong plugin vẽ chỉ in ra Script Editor; muốn bắt thì gọi thẳng hàm plugin trong mayapy.
- Tài liệu không dùng dấu chấm giữa (U+00B7).
