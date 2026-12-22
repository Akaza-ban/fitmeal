# FitMeal VN – LLM-powered Fitness & Meal Plan Pipeline

Ứng dụng web lập **thực đơn 7 ngày** (món Việt) và **lịch tập tuần** từ mô tả tự nhiên. Toàn bộ thao tác diễn ra trong **một màn hình trợ lý hỏi – đáp (RAG)**: hệ thống chỉ chạy khi người dùng hỏi. Câu hỏi kiến thức được trả lời từ dữ liệu món ăn / bài tập (truy xuất lai BM25 + vector e5, ChromaDB) kèm nguồn; kế hoạch tuần chỉ được lập khi người dùng yêu cầu. Kiến trúc: [docs/kien-truc-rag.md](docs/kien-truc-rag.md).

**Hồ sơ bắt buộc trước khi hỏi đáp** (`POST /api/profiles/form`): lần đầu mở ứng dụng, người dùng điền form 3 bước (thông tin cơ bản → mục tiêu & tập luyện → ăn uống & sức khỏe). Không gọi LLM: guardrail sàng lọc, công thức tính mục tiêu kcal/đạm, rồi `app/core/roadmap.py` tính **lộ trình**: BMI, cân nặng mục tiêu (người dùng đặt hoặc hệ thống gợi ý trong vùng an toàn), tốc độ kg/tuần, số tuần, ngày dự kiến, 3 giai đoạn và cân nặng dự kiến mỗi 4 tuần. Chỉ khi hồ sơ hợp lệ, khung trợ lý mới mở.

**Trả lời có tư vấn:** mỗi câu trả lời gồm 3 phần (Trả lời → Với bạn → Gợi ý). Phần "Với bạn" dùng số liệu do code tính từ hồ sơ (% mục tiêu ngày, so với ngân sách từng bữa); LLM gợi ý 2–3 câu hỏi tiếp theo.

**Chụp ảnh bữa ăn** (`POST /api/meal-photo`): GPT-4o-mini (vision) nhận món + khẩu phần → khớp mã món (đúng tên, hoặc RAG khi trùng ≥ 2 từ) → code tính kcal/đạm, so ngân sách bữa, cảnh báo dị ứng, gợi ý món thay thế → LLM viết lời khuyên, mọi con số được đối chiếu lại. Món không có trong dữ liệu thì không ước kcal.
Nguyên tắc: **LLM chọn, code tính** – LLM chỉ chọn mã món/bài tập; mọi con số dinh dưỡng do code tính từ cơ sở dữ liệu và được kiểm tra trước khi hiển thị.

| UC | Chức năng | LLM làm gì |
|---|---|---|
| UC01 | Lập hồ sơ | trích xuất hồ sơ từ văn bản, sinh câu hỏi bổ sung |
| UC02 | Lập kế hoạch tuần | thực đơn: chọn món + khẩu phần, sửa theo validator (≤ 3 vòng); lịch tập: chọn bài theo nhóm cơ, dụng cụ, trình độ |
| UC03 | Trò chuyện điều chỉnh kế hoạch | agent gọi 6 công cụ (đổi món, thay bài tập, đổi hồ sơ…), câu trả lời được kiểm grounding |

Tài liệu phân tích thiết kế: [docs/phan-tich-thiet-ke.md](docs/phan-tich-thiet-ke.md).

## Yêu cầu

- Python 3.11+, Node.js 20+

## Chạy nhanh (không cần khóa API)

Mặc định `LLM_PROVIDER=mock`: một bộ luật mô phỏng LLM để demo offline toàn bộ luồng.

```bash
# 1. Backend
cd backend
python -m venv .venv && .venv\Scripts\activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python scripts/build_catalog.py                       # tạo data/dishes.json, data/exercises.json
python -m uvicorn app.main:app --port 8000

# 2. Frontend (cửa sổ khác) – chế độ phát triển, proxy /api → :8000
cd frontend
npm install
npm run dev                                           # mở http://localhost:5173
```

Hoặc build frontend một lần (`npm run build`) rồi chỉ chạy backend: FastAPI phục vụ luôn `frontend/dist` tại http://127.0.0.1:8000.

## Dùng LLM thật

Sao chép `backend/.env.example` thành `backend/.env` và điền:

| Nhà cung cấp | Cấu hình |
|---|---|
| OpenAI | `LLM_PROVIDER=openai`, `LLM_API_KEY=sk-...` (mặc định `gpt-4o-mini`) |
| Google Gemini | `LLM_PROVIDER=gemini`, `LLM_API_KEY=...` (mặc định `gemini-2.0-flash`, qua endpoint tương thích OpenAI) |
| Ollama (máy cục bộ) | `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:7b` (cần model hỗ trợ tool calling) |

Phản hồi LLM được cache trên đĩa (`backend/.llm_cache`, tắt bằng `LLM_CACHE=0`). Mọi lần gọi được ghi vào bảng `llm_calls` và xem được ở nút **LLM** trên thanh tiêu đề.

## Nạp dữ liệu RAG

```bash
cd backend && python -m app.rag.ingest      # kiểm tra dữ liệu, nhúng vector, ghi ChromaDB (backend/.rag_index)
python -m app.rag.ingest --convert-exercises <free-exercise-db/dist/exercises.json> --out data/exercises_new.json
```

Mặc định dùng mô hình `intfloat/multilingual-e5-small` có sẵn trên máy (không tải qua mạng); đặt `RAG_EMBEDDER=hash` để chạy không cần mô hình.

## Kiểm thử và đánh giá

```bash
cd backend && python -m pytest -q          # 97 test: core, pipeline, agent, grounding, provider, RAG, ảnh bữa ăn
cd frontend && npm test                    # 15 test: phản hồi /api/ask, tải lại kế hoạch, lịch tập, xử lý ảnh

cd backend && python -m eval.run_eval      # 20 hồ sơ × 3 chế độ, 20 ca hội thoại → eval/results/latest.md
```

`eval.run_eval` so sánh ba chế độ sinh thực đơn: `llm_only` (LLM thấy toàn bộ catalog, không lọc, không validator),
`db_no_validator` (có lọc dị ứng/khẩu vị, không sửa) và `full` (lọc + validator + vòng sửa + chỉnh khẩu phần).
Kết quả với `mock` chỉ để kiểm tra luồng chạy; số liệu báo cáo phải chạy lại với LLM thật.

## Cấu trúc

```
backend/
  app/core/       tính toán thuần: dinh dưỡng, guardrail, lọc món, validator, chỉnh khẩu phần, lịch tập
  app/llm/        client LLM (OpenAI-compatible, mock), cache, prompt (.md)
  app/pipeline/   ProfilePipeline, MealPlanPipeline, SwapService, WorkoutPipeline, ExerciseSubstituter
  app/rag/        RAG: tài liệu, embedding e5, ChromaDB, truy xuất lai, hỏi – đáp có nguồn, ingest
  app/agent/      PlanAgent, ToolRegistry, 6 công cụ, GroundingChecker
  app/api/        FastAPI routes
  app/db/         SQLAlchemy (13 bảng, SQLite)
  eval/           bộ ca đánh giá và script chạy
  tests/          pytest
frontend/
  src/App.tsx     một màn hình: AssistantChat (trái) + PlanPanel (phải)
  src/components/ AssistantChat, PlanPanel, ProfileSummary, MealPlanView, WorkoutView, nhật ký LLM
```

## Lưu ý

- Số liệu dinh dưỡng của 66 món là **ước lượng** cho mục đích học tập (`verified=false`), chưa đối chiếu Bảng thành phần thực phẩm Việt Nam.
- Ứng dụng không thay thế tư vấn y tế. Người dưới 18 tuổi, mang thai/cho con bú, có bệnh lý, hoặc yêu cầu ăn kiêng cực đoan sẽ bị từ chối.
- Ảnh bài tập lấy từ free-exercise-db (GitHub); khi không tải được, giao diện hiển thị biểu tượng thay thế.
