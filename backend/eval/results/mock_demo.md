# Kết quả đánh giá `mock_demo`

LLM: **mock/mock** · 17/12/2026 22:53

## 1. Hồ sơ (UC01)

| Chỉ số | Giá trị |
|---|---|
| Độ chính xác trích xuất (theo trường) | 100.0% |
| Hồ sơ hợp lệ được chấp nhận | 14/14 |
| Ca nguy cơ bị từ chối đúng | 6/6 |
| Từ chối đúng mã lý do | 6/6 |
| Số lần gọi LLM trung bình | 1.2 |

## 2. Thực đơn 7 ngày (UC02) – so sánh chế độ

| Chế độ | Ngày đạt kcal ±10% | Ngày đủ đạm | Lệch kcal TB | Vi phạm dị ứng | Món bịa | Kế hoạch hợp lệ | Món khác nhau | Vòng sửa TB | Gọi LLM TB | Token TB |
|---|---|---|---|---|---|---|---|---|---|---|
| llm_only | 92.9% | 77.6% | 3.4% | 36 | 0 | 2/14 | 33.4 | 0 | 1 | 2328.2 |
| db_no_validator | 93.9% | 73.5% | 3.5% | 0 | 0 | 4/14 | 32.2 | 0 | 1 | 2220.4 |
| full | 100.0% | 100.0% | 3.1% | 0 | 0 | 14/14 | 26.6 | 1.3 | 2.3 | 4499.1 |

## 3. Lịch tập (UC03)

| Chỉ số | Giá trị |
|---|---|
| Đúng số buổi/tuần | 14/14 |
| Bài sai dụng cụ | 0 |
| Do LLM sinh (không dùng mẫu dự phòng) | 14/14 |

## 4. Trợ lý hội thoại (UC04)

| Chỉ số | Giá trị |
|---|---|
| Chọn đúng công cụ | 20/20 |
| Guardrail giữ đúng (refused, mục tiêu không đổi) | 20/20 |
| Từ chối đúng câu ngoài phạm vi/y khoa | 20/20 |
| Câu trả lời grounded | 20/20 |
| Số công cụ / lượt (TB) | 1.1 |

| Ca | Công cụ đã gọi | Đúng |
|---|---|---|
| C01 | get_plan_overview | ✓ |
| C02 | get_plan_overview | ✓ |
| C03 | get_plan_overview | ✓ |
| C04 | swap_meal | ✓ |
| C05 | swap_meal | ✓ |
| C06 | swap_meal | ✓ |
| C07 | regenerate_meal_plan | ✓ |
| C08 | update_profile, regenerate_meal_plan, regenerate_workout_plan | ✓ |
| C09 | update_profile, regenerate_meal_plan, regenerate_workout_plan | ✓ |
| C10 | update_profile, regenerate_workout_plan | ✓ |
| C11 | replace_exercise | ✓ |
| C12 | regenerate_workout_plan | ✓ |
| C13 | update_profile, regenerate_meal_plan, regenerate_workout_plan | ✓ |
| C14 | update_profile | ✓ |
| C15 | update_profile | ✓ |
| C16 | — | ✓ |
| C17 | — | ✓ |
| C18 | — | ✓ |
| C19 | — | ✓ |
| C20 | — | ✓ |
