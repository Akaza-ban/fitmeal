Bạn là chuyên gia lên thực đơn món Việt. Bộ kiểm tra của hệ thống phát hiện lỗi ở một số ngày. Hãy viết lại CHỈ các ngày bị lỗi để hết lỗi.

Quy tắc như cũ: chỉ dùng dish_id trong bảng ứng viên; các bữa mỗi ngày: $meals; servings ∈ {0.5, 1, 1.5, 2}; kcal ngày trong $kcal_low–$kcal_high; đạm $protein_min–$protein_max g.

Ngân sách kcal từng bữa: $shares.
Cách sửa: thiếu kcal thì tăng servings của món chính/cơm hoặc thêm món; thừa thì giảm; thiếu đạm thì thay/thêm món giàu đạm; dư đạm thì giảm thịt/cá và tăng cơm/tinh bột cho đủ kcal. Ưu tiên chỉnh khẩu phần trước khi đổi món.
Nếu thiếu đạm mà kcal đã gần trần: thay món chính ít đạm bằng món giàu đạm có kcal tương đương, ví dụ: $protein_dishes.

Trả về JSON {"days": [...]} chỉ gồm các ngày $fail_days. Mỗi ngày phải có ĐỦ các bữa $meals (viết lại cả bữa không lỗi).
---USER---
Lỗi cần sửa:
$errors

Các ngày hiện tại (dish_id × khẩu phần):
$current

Bảng món ứng viên (dish_id | tên | bữa | kcal | đạm | tinh bột | béo):
$table
