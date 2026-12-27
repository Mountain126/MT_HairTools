# HANDOFF - MT_HairTools

Cập nhật: 2026-12-27, nhánh `claude/project-thread-z3hfbg`.

Bản này đã rút gọn. Bản đầy đủ trước đó (số đo chi tiết, lịch sử card kiểu cũ `mtHairCard`, từng lần thử) xem bằng `git show 279642a:HANDOFF.md`.

## Mục tiêu

Nâng cấp MT_HairTools (hair card cho Maya, máy người dùng chạy 2023, có cả 2024): cắm và chỉnh Guide, sinh Curve theo Mask bám Guide, căn Curve theo khối tóc mẫu, rồi tạo card nhiều lớp bằng card của GS CurveTools v2.

Phiên gần nhất: script đóng gói và bộ cài chỉ chép file cần thiết. Trước đó: bút Grab, Ctrl + chuột giữa chỉ dời điểm gốc. Groom Modifiers cho mọi loại Curve, Card Layers.

## Thay đổi gần nhất (đã commit và push 2026-12-27, chưa gộp vào `main`)

Năm việc người dùng yêu cầu ngày 2026-12-26, đã thử xong. Việc 1 tới 4 ở một commit, việc 5 ở commit riêng ngay sau:

1. CREATE LAYERED CARDS nhận cả Guide (trước đây bỏ qua Guide).
2. Mỗi card mẫu một GS layer riêng (trước đây mỗi lớp một layer), thêm nút "Chia lại GS layer theo mẫu".
3. Bỏ hẳn BAKE, vì GS CurveTools tự xuất mesh bằng Extract.
4. Mọi công cụ trong Groom Modifiers nhận Guide, Curve thường, Curve Generate, Curve và card của GS.
5. Bút Grab: Ctrl + kéo chuột giữa chỉ dời cv[0] trên Proxy (trước đây trùng với chuột giữa thường, dời cả curve).

| File | Thay đổi |
| --- | --- |
| `SourceCode/Logic/gs_card_layers.py` | `target_curves` nhận Guide; `plan_layers`, `layer_start`, `split_layers`, `gs_layer_names`, `_newest_cluster`; `_stored_offset`, `_write_offset` xử lý khi Curve gốc đổi số CV; xoá `bake_cards` |
| `SourceCode/Logic/hair_card.py` | Xoá `bake_cards` và các hàm, hằng số phụ của nó |
| `SourceCode/UI/hair_card_ui.py` | Bỏ nút BAKE, thêm nút Chia lại GS layer, đổi nhãn, tooltip, thông báo |
| `SourceCode/Logic/curve_groom.py` (mới) | Sóng, xoắn, clump cho Curve không phải Curve Generate; `pick()` lấy mọi loại Curve đang chọn |
| `SourceCode/Plugins/__init__.py` (mới, rỗng) | Để `curve_groom` import công thức từ `MT_HairFollow.py` trên Python 2.7 |
| `SourceCode/Logic/hair_tools_logic.py` | Ô Wave, Curl, Clump, nút Distribute, Random, Align dùng `curve_groom.pick()`; Distribute, Random gom một bước undo |
| `SourceCode/Logic/hair_generate.py` | `style_targets(selected)`, `ensure_style_samples(extra=)`, bỏ 2 hàm đọc vùng chọn cũ |
| `SourceCode/Logic/hair_fit.py`, `gs_card_layers.py` | Bỏ dữ liệu groom khi Curve nhận dáng mới; `spread_offsets` chia lại khe tầng khi Curve gốc tăng số CV |
| `SourceCode/UI/MT_HairTools.py` | Nhãn, tooltip mục Groom Modifiers, tooltip Grab và Select Radius |
| `SourceCode/Logic/guide_grab.py` | `_begin_move(root_only=)`, `_roots_in_brush` |
| `SourceCode/Logic/guide_tool_settings.py` | Dòng hướng dẫn, tooltip Select Radius |
| `HANDOFF.md` | Viết lại |

## Đóng gói và bộ cài (đã commit và push 2026-12-27)

- `Tools/MakePackage/make_package.py`: chạy bằng Python thường, tạo `dist/MT_HairTools_<ngày>.zip` (43 file). `dist/` đã có trong `.gitignore`.
- Danh sách mục cần chép chỉ ghi ở `COPY_ITEMS`, `COPY_IGNORE` trong `install_MT_HairTools.py`, script đóng gói đọc lại từ đó. Thêm thư mục mới mà tool cần thì phải thêm vào `COPY_ITEMS`.
- File cài bị tách khỏi thư mục tool thì báo lỗi và dừng, không đụng bản đang có.
- Đã thử trên Maya 2023 và 2024: cài từ zip, từ cả thư mục dự án, từ file cài tách riêng, cài đè bản cũ, kéo từ bản đã cài.

## Việc đã xong

- Đã commit và gộp vào `main` (`279642a`): Create Guide, Guide Mode, Grab kèm Smooth %, ô CVs, Generate theo Mask, Curve bám Guide, Rebind, Wave & Curl, Clump, Align To Guides, Display, Fit To Hair Block, Card Layers bằng card GS.
- Người dùng xác nhận chạy được bằng chuột thật: Create Guide, Grab, bộ cài. Các phần còn lại mới thử bằng script.
- Groom Modifiers cho mọi loại Curve: thử bằng mayapy 2023 và 2024 (plugin GS thật), và kéo ô thật trên cửa sổ Maya 2023. Đủ loại Curve, undo, mở lại scene, lật gương, đổi số CV, Curve có deformer, đơn vị mét. 200 Curve khoảng 0.1 giây mỗi bước kéo.
- Ba việc đầu trong danh sách thay đổi gần nhất: thử bằng mayapy 2023 và 2024 với plugin GS thật; thử Maya 2023 có giao diện cùng cửa sổ GS thật trên bản sao scene `Test2`. Kết quả: 139 Curve ra 65 thẻ `Structural_0` và 74 thẻ `Structural_1`, các nút layer trên GS sáng đúng (4, 7, 8, B, C, F), Extract Selected và Extract All của GS xuất được mesh từ card của tool. Cú pháp Python 2.7 đạt.

## Quyết định đã chốt

### Chung

- Claude tự viết và sửa code, chỉ giao Copilot khi người dùng bảo rõ.
- Nút shelf và hotkey chỉ gọi `MT_HairTools.launcher.run('<module>', '<hàm>')`, không có đường dẫn.
- Guide: transform có attr `isHairFlowGuide = True`, nằm trong `MT_HairGuides_GRP`, tên `hairGuide#`. "Curve thường" là mọi curve không phải Guide.
- cv[0] của mọi curve là gốc, nằm trên Proxy. Proxy: attr `isHairCardProxy`.
- Thiết lập người dùng: optionVar tiền tố `MT_HairGuide_`, khoá và mặc định ở `guide_display.DEFAULTS`.

### Cửa sổ (`SourceCode/UI/MT_HairTools.py`)

- Thứ tự mục: 1 Proxy Mesh, 2 Edit Curves, 3 Flip Curves, 4 Guides & Generation, 5 Groom Modifiers, 6 Fit To Hair Block, 7 Card Layers, 8 Display. Chỉ mục 1 mở sẵn.
- Thiết lập hiển thị chỉ nằm ở mục Display, không xen giữa nút thao tác. Không thêm dòng ghi chú dưới nút, hướng dẫn để trong tooltip.
- Nút thao tác để màu mặc định. Còn màu: tiêu đề mục, Set Proxy Mesh, các nút Flip, nút Guide Mode.
- `fit_window` đo bằng Qt vì Maya máy này phóng to 125%.
- Phím tắt: Alt + 2 Grab, Alt + 3 và Alt + 4 Snap.
- Đã bỏ nút, còn code: Duplicate (`curve_duplicate.py`), Bind To Guides và Snap To Guides (`guide_bind.py`, plugin `MT_GuideBind`), card một thẻ và Card Shape (`hair_card.py`).

### Guide Mode, Grab, ô CVs

- Guide Mode đang dùng (`GUIDE_MODE_ENABLED = True`). ON: Curve thường bị khoá, chỉ chỉnh Guide. OFF: Guide ẩn hẳn, chỉnh Curve thường. Grab và ô CVs theo đúng chế độ này. Khoá, mở khoá không vào undo.
- Grab: không chọn gì thì tác động mọi đối tượng đang hiện, đang chọn thì chỉ các curve đó. Shift + kéo là relax kèm Smooth %, Shift + kéo chuột giữa đổi mức. Độ mạnh ở `SMOOTH_RATE`, `SMOOTH_STEP`, `SMOOTH_PER_PIXEL`.
- Grab, chuột giữa: dời cả curve. Ctrl + chuột giữa: chỉ dời cv[0], các CV khác đứng yên, không áp dụng Giữ độ dài. Dùng cỡ Select Radius vì đó là vòng đang hiện khi giữ Ctrl. Có gốc trong vòng thì chỉ dời các gốc đó, không có thì dời gốc của curve chạm vòng. Ctrl + Shift + chuột giữa vẫn dời cả curve.
- Ô CVs: Guide và Curve không history dùng `curve -replace`; Curve Generate ghi `curveSamples` trên node nên vẫn bám Guide, tweak được nội suy.

### Generate và Curve bám Guide (`hair_generate.py`, plugin `MT_HairFollow.py` 1.4)

- Mask là attr `mtDensityMask` trên shape Proxy. Generate sinh vào `GeneratedHair_Preview_GRP`, APPLY đổi thành `GeneratedHair_GRP#`.
- Mỗi lần Generate một node `mtHairFollow`, trộn 4 Guide gần nhất. Chỉnh tay một Curve được lưu thành tweak, vẫn bám Guide.
- Wave & Curl, Clump mặc định 0, Generate luôn ra Curve thẳng. Chọn Curve Generate thì ô chỉ đổi Curve đó, không chọn thì đổi mọi Curve Generate.
- Align To Guides chỉ uốn hướng chính, giữ sóng và xoắn. Nhận cả Curve Generate (lưu như tweak) và Guide (căn theo các Guide không chọn).

### Groom Modifiers cho Curve không phải Curve Generate (`curve_groom.py`)

- Chỉ ghi CV (`controlPoints`), không thêm history. Dáng gốc, thông số, tâm lọn lưu ở attr `mtGroom` (doubleArray) trên transform. Kéo hết về 0 thì attr bị xoá.
- Công thức import từ plugin `MT_HairFollow.py` nên cùng thông số thì cùng dáng với Curve Generate. Khác một chỗ: gốc luôn đứng yên kể cả Root Fade 0.
- Curve bị sửa sau khi có sóng: `_recover()` làm ngược công thức để tìm dáng gốc mới. Trục co lại (giữ độ dài) phải tách riêng với sóng, góc uốn đo bằng sai phân bậc hai.
- Card của Card Layers thì tác động lên Curve gốc. Không chọn gì thì vẫn chỉ đổi mọi Curve Generate, không tự đụng Guide hay Curve khác.
- Chọn chung Guide và Curve Generate đang bám nó thì giữ nguyên Guide, để sóng không cộng hai lần.
- Clump: vào Guide gần nhất. Không có Guide, hoặc đang chọn Guide, thì vào Curve ở giữa vùng chọn. Curve đã có lọn thì giữ lọn cũ, đổi Clump Count mới chia lại.

### Fit To Hair Block (`hair_fit_core.py`, `hair_fit.py`, `hair_fit_ui.py`)

- Hướng Curve lấy từ lọn ngay phía trên gốc, bám đúng lọn đó tới ngọn. Curve lớp trong rời da đầu từ từ, không kéo ra mặt ngoài. Gốc giữ nguyên.
- Không bó vào tóc rẽ ngôi: Part Line và Flow Curves chỉ là gợi ý. Chỉ dùng Python thuần và `maya.api.OpenMaya`.
- Nhận Guide, Curve Generate, Curve vẽ tay, Curve và card của GS. Không chọn gì thì chỉ căn nhóm ở ô Curves hoặc mọi Curve Generate.

### Card Layers (`gs_card_layers.py` tính toán, `hair_card_ui.py` giao diện)

- Dùng card GS CurveTools, không tự dựng card. Cấu tạo: `GS_CardLayers_GRP > gsCluster# > gsCard# > pathCurve#, geoCard#`, nhân từ card mẫu bằng `duplicate(upstreamNodes=True)`.
- Bám Curve qua một node `transformGeometry` nối vào `pathCurveShape.create`. Không nối thẳng `worldSpace`: Curve từng dời bằng Move thì card lệch.
- Nhận mọi curve đang chọn kể cả Guide, bỏ pathCurve của GS và curve đã có card.
- Số thẻ mỗi Curve cố định: 1 Base, 1 Structural, 2 Breakup, 1 Flyaway. Số trong ngoặc trên cửa sổ là số thẻ mỗi Curve, không phải số mẫu. Người dùng không cần ô chỉnh số này.
- Chọn mẫu: ngẫu nhiên giữa các mẫu có độ dài gần Curve nhất (chênh khoảng 20%). Người dùng đồng ý giữ.
- Chia tầng chỉ dời các CV không phải gốc, khe cố định (`GAP_RATIO`), các tầng không được tách xa. Độ dời lưu ở `mtGSOffset` nên căn lại nhiều lần không trôi, CV kéo tay được giữ.
- Curve gốc đổi số CV: CV thêm vào chưa có khe cho tới khi bấm "Căn lại hướng mặt và tầng". Phần độ dời thừa khi giảm CV ghi ở `mtGSOffsetRest`. Không tự căn lại, vì sẽ ghi đè Orientation và Twist chỉnh tay.
- GS layer (`plan_layers`): mỗi mẫu một layer theo thứ tự Base, Structural, Breakup, Flyaway rồi thứ tự đã Set. Layer bắt đầu lưu ở `mtGSLayerStart` trên `gsCluster#`, nên card tạo sau vào đúng layer cũ của mẫu. Bỏ qua layer đang chứa thứ khác. Mẫu chưa có thẻ vẫn được giữ chỗ.
- Cửa sổ GS ghi layer 10 tới 19 là A tới J, thông báo của tool ghi theo tên đó. Số layer đang bật đọc từ `prefs/gs_curvetools/user_settings_v2.json` (chỉ đọc). Layer cuối (59) dành cho card mẫu.
- Mẫu lưu ở node `MT_GSCardSettings`, chưa Set thì tự tìm theo tên group.
- Giấy phép GS cấm dịch ngược `.pyc`: chỉ dùng lệnh Maya, attr công khai trên node và cửa sổ GS. Không sửa file của GS.
- `hair_card.py` và plugin `MT_HairCard` giữ để mở card cũ (`SceneTest/Test.ma` còn 5 card). `gs_card_layers.py` và `guide_bind.py` còn dùng `_proxy_shape`, `nodes_of_curve` trong đó; `curve_duplicate.py` và `guide_bind.py` dùng `duplicate_card`. Muốn xoá file phải chuyển các hàm này đi trước.

## Việc chưa xong

- Chưa gộp nhánh vào `main`, chờ người dùng bảo.
- Người dùng chưa thử bằng chuột thật: Ctrl + chuột giữa của Grab, Groom Modifiers cho mọi loại Curve, Card Layers bản mới, Smooth % của Grab (lần trước báo rung, đã sửa), Fit To Hair Block, Wave & Curl, Clump, Align To Guides, Rebind, ô CVs, Display.
- Chưa thử: Ctrl + click nút layer và Shift + click Extract All trên cửa sổ GS; giao diện Card Layers bản mới trên Maya 2024; chạy thật trên Python 2.7 và Maya 2025 trở lên (mới kiểm tra cú pháp 2.7).

## Cách đã thử nhưng thất bại

- Card GS, đo chỗ thẻ đâm nhau rồi đẩy cả thẻ ra: tầng văng xa tới 5.6 đơn vị. Đã đổi sang khe cố định.
- Card GS, mỗi lớp tự tính hướng: các tầng không song song. Giờ chép góc của Base, chỉ tự tính khi lệch quá 10 độ.
- Xoá tweak thừa bằng `removeMultiInstance` sau khi Curve gốc giảm số CV: Maya chuyển lệnh ghi hoặc xoá ở chỉ số thừa sang CV cuối, làm hỏng CV cuối. Vì vậy mới có `mtGSOffsetRest`.
- Lấy phần tử cuối của `cmds.ls('*.attr')` làm cụm mới nhất: sai, `ls` không theo thứ tự tạo. Dùng thứ tự con của group.
- Đo độ dài bằng `MFnNurbsCurve.length()`: sai khi curve có scale, dùng `_world_length`.
- `MFnNurbsCurve.setCVPositions` trên curve có history làm mất tweak CV khác. Phải `getAttr spans` trước khi ghi tweak sau khi đổi số CV.
- Smooth bản đầu đẩy CV chìm ra đúng offset nên curve rung. Thử brush phải đo chuyển động từng bước, không chỉ dáng cuối.
- Đoán lỗi card lạ chỉ từ ảnh: sai nguyên nhân. Mở scene đọc attr node trước khi sửa.
- `MFnMeshData` không giữ tham chiếu cùng `MFnMesh` thì Maya văng.

## Lỗi còn tồn

- Card Layers: thẻ uốn chéo nhau vẫn cắt nhau, các thẻ có thể chạm nhau sát gốc. Nút Rebuild của GS cắt liên kết với Curve. Kéo Guide nhiều phải bấm căn lại. Xoá Curve gốc thì card còn lại và đứng yên. Guide Mode ON khoá luôn pathCurve của card.
- Card cũ `mtHairCard` không dùng được Extract của GS, muốn thành mesh thường thì xoá history.
- Fit To Hair Block: khối tóc thật mới thử một kiểu (ngang vai, uốn sóng). Đuôi ngựa, búi, tết, xoăn mới thử trên khối tự dựng.
- Groom trên Curve có history (deformer) không tự tăng số CV, có báo. Card GS ít Length Divisions thì mặt card gãy khúc dù Curve mượt, tool không tự đổi thông số GS.
- Curve có sóng từ `curve_groom` (không phải Curve Generate): dời riêng gốc rồi kéo ô Wave tiếp thì sóng dọc thân xê dịch (đo được tới 1.7 khi gốc dời 0.5). Dời gốc trước rồi mới tạo sóng thì không bị.
- Curve có sóng quá dày (trục co hết mức 0.2) mà uốn tay rồi kéo ô tiếp thì dáng lệch 1 tới 2 đơn vị.
- Wave & Curl: số CV đã tăng không tự giảm khi tắt sóng. Kéo ô trên 2000 Curve khoảng 0.9 giây mỗi bước.
- Máy chưa nạp `MT_HairFollow` mà mở scene có Curve Generate thì node thành unknown: mở tool rồi mở lại scene.
- `cmds.ls('*.<attr>')` chỉ tìm ở namespace gốc.
- Bộ cài ghi đè phím đang gán sẵn ở Alt + 2 (hotkey set của người dùng có Alt + 2 là Smooth của GS).

## Bước tiếp theo

1. Hỏi người dùng đã thử Groom Modifiers, Card Layers và Ctrl + chuột giữa của Grab chưa, có gộp vào `main` không.
2. Nhắc người dùng: scene đã có card tạo kiểu cũ thì bấm "Chia lại GS layer theo mẫu" trước khi tạo thêm.
3. Khi Card Layers đã ổn, hỏi có bỏ hẳn code card cũ (`hair_card.py`, plugin `MT_HairCard`) và script thử `Tools/GSCardLayersTest/` không.
4. Sửa Grab Smooth %, Fit To Hair Block theo phản hồi khi người dùng thử.
5. Còn chờ trả lời: có cần lại Bind, Snap To Guides không; có tự đặt Wave Count 3, Curl Turns 4 khi kéo Amp, Radius lúc Count đang 0 không; có bỏ màu Set Proxy Mesh và các nút Flip không.

## Git

- `main` ở `279642a`. `claude/project-thread-z3hfbg` đi trước `main` 3 commit, đã push. `dev_guide` ở `c0cbb20`, là mốc quay lại trước Fit To Hair Block.
- `stash@{0}` là bản HANDOFF rút gọn của `dev_guide`, pop ra sẽ xung đột với file này.
- Commit không thêm dòng Co-Authored-By. Không commit `SceneTest/` và `backup_before_restart_20261217_220151/`.
- File code dùng CRLF: xem thay đổi bằng `git diff --ignore-cr-at-eol`. Sửa bằng script thì đọc `newline=''`, đổi về `\n`, ghi lại `\r\n`, và kiểm tra `count(chuỗi) == 1` trước khi thay.

## Cách thử

- Không giao diện: `PYTHONIOENCODING=utf-8 "/c/Program Files/Autodesk/Maya2023/bin/mayapy.exe" script.py`, đặt `MAYA_APP_DIR` sang thư mục tạm để không đụng prefs của người dùng. Nạp plugin GS thật từ `maya/2023/modules/gs_curvetools/scripts/gs_curvetools/plugins/<phiên bản>/` (`gsct_mesh_nodes`, `gsct_commands`).
- Có giao diện: `maya.exe -noAutoloadPlugins -command "python(...)"`, thêm `MAYA_MODULE_PATH` trỏ tới `maya/2023/modules`, nối bước bằng `evalDeferred`, cuối cùng `cmds.quit(force=True)`. Khoảng 10 giây. Thỉnh thoảng trả mã 127, chạy lại là được.
- Chạy các bài thử và các bản Maya song song trong một lệnh, mỗi script khoảng một phút trở lại.
- Script thử của phiên này ở `%LOCALAPPDATA%\Temp\claude\s\520149275505\scratchpad` (`base.py`, `l0.py` dựng scene; `ta`, `tb`, `l1` tới `l5`, `gui.py`), có thể đã bị dọn. Mục "tách, rebuild 9 CV" trong `tb.py` báo LOI là do ngưỡng quá chặt, kết quả giống code cũ.
- Script thử Groom Modifiers ở `%LOCALAPPDATA%\Temp\claude\s\380489772570\scratchpad`: `t1.py` dựng scene, `ta` tới `td`, `gui.py`, chạy bằng `run.sh <tên> <bản Maya>`.
- Script thử bút Grab ở `%LOCALAPPDATA%\Temp\claude\s\523658090092\scratchpad`: `gui.py`, chạy bằng `run.sh <thư mục đó>`, mở 4 Maya song song khoảng 15 giây. Phải import `MT_HairTools` trước khi thay `guide_grab.cmds`, vì import nạp lại module.
- Chỉ tắt process Maya mình mở, người dùng thường đang mở Maya.
