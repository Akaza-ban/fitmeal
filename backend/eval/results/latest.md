# Kết quả đánh giá `mock_check`

LLM: **mock/mock** · 19/12/2026 23:50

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
| llm_only | 92.9% | 77.6% | 3.4% | 36 | 0 | 2/14 | 33.4 | 0 | 1 | 2435.1 |
| db_no_validator | 93.9% | 73.5% | 3.5% | 0 | 0 | 4/14 | 32.2 | 0 | 1 | 2327.2 |
| full | 100.0% | 100.0% | 3.2% | 0 | 0 | 13/14 | 26.9 | 1.4 | 2.4 | 4852.4 |
