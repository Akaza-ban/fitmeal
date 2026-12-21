# Phân tích thiết kế hệ thống: LLM-powered Fitness & Meal Plan Pipeline

> **Cập nhật phạm vi (17/12/2026):** đã bỏ danh sách đi chợ (F6), dashboard (F10), xem lại kế hoạch cũ và vai trò quản trị viên; đã thêm trợ lý hội thoại gọi công cụ (agent function calling). Mô hình dữ liệu chốt 15 bảng SQLite. Bản phân tích thiết kế đầy đủ theo mẫu báo cáo nằm ở [phan-tich-thiet-ke.md](phan-tich-thiet-ke.md). Khi hai tài liệu khác nhau, theo `phan-tich-thiet-ke.md`.

Tài liệu này cụ thể hóa phần "Kiến trúc hệ thống" trong kế hoạch dự án thành thiết kế đủ chi tiết để bắt đầu code: luồng xử lý, mô hình dữ liệu, hợp đồng API, thuật toán validator và các quyết định kỹ thuật kèm lý do.

Nguyên tắc xuyên suốt: **LLM chỉ chọn ID và viết chữ; code tính mọi con số.** LLM không bao giờ ghi calo hay macro vào kế hoạch. Nhờ vậy chỉ số "sai lệch số liệu" của pipeline bằng 0 ngay từ thiết kế, và validator chỉ còn phải kiểm tra *lựa chọn* chứ không phải *số liệu*.

---

## 1. Yêu cầu

### 1.1 Chức năng

| # | Yêu cầu | Đầu vào | Đầu ra |
|---|---|---|---|
| F1 | Trích xuất hồ sơ | Câu tiếng Việt tự do | `UserProfile` (JSON) + danh sách trường còn thiếu |
| F11a | Sàng lọc rủi ro | `UserProfile` | Cho qua, hoặc từ chối kèm lời khuyên |
| F2 | Tính mục tiêu | `UserProfile` | `NutritionTarget` (kcal, P/C/F gram) |
| F3 | Sinh thực đơn 7 ngày | `NutritionTarget` + danh sách món đã lọc | `MealPlanDraft` (chỉ ID món + số khẩu phần) |
| F4 | Validate + sửa | `MealPlanDraft` | `MealPlan` đã tính số, `ValidationReport` |
| F5 | Sinh lịch tập | `UserProfile` + thư viện bài tập đã lọc | `WorkoutPlan` (ID bài + hiệp/lần) |
| F7 | Đổi món | `MealPlan` + yêu cầu chat | `MealPlan` mới (chỉ bữa đó thay đổi) |
| F12 | HLV giọng nói | Buổi tập + lệnh | Trạng thái buổi tập, câu cần đọc |
| F10 | Dashboard | `MealPlan` | Biểu đồ (tính ở frontend từ số liệu có sẵn) |

### 1.2 Phi chức năng

- **Chính xác:** mọi con số dinh dưỡng đến từ database và code; validator chạy trước khi trả về giao diện.
- **An toàn:** guardrail chạy *trước* khi gọi LLM lập kế hoạch; disclaimer cố định trên UI.
- **Độ trễ:** lệnh giọng nói khớp từ khóa < 2 giây (xử lý hoàn toàn ở trình duyệt); sinh thực đơn chấp nhận 10–40 giây.
- **Đánh giá được:** cùng một pipeline chạy được ở nhiều cấu hình (LLM thuần / có DB / đầy đủ) bằng cờ cấu hình, ghi log từng lần chạy.
- **Chịu lỗi khi demo:** cache phản hồi LLM, có nút bấm thay cho mọi lệnh giọng nói.
- **Không cần:** tài khoản, chịu tải, lưu trữ lâu dài.

---

## 2. Kiến trúc tổng thể

```mermaid
flowchart TD
    UI["Frontend React<br/>form hồ sơ · thực đơn · lịch tập · dashboard · màn hình tập"]
    API["FastAPI + Pydantic"]
    UI <--> API

    API --> F1["F1 Trích xuất hồ sơ<br/>(LLM, structured output)"]
    F1 --> G1{"F11a Sàng lọc rủi ro<br/>(code)"}
    G1 -- "rủi ro" --> REJ["Từ chối + khuyên gặp chuyên gia"]
    G1 -- "ok" --> F2["F2 Mục tiêu<br/>(code: BMR, TDEE, macro)"]
    F2 --> G2["F11b Kẹp sàn calo<br/>(code)"]
    G2 --> FIL["Lọc món cứng<br/>(code: dị ứng, loại trừ, loại bữa)"]
    DB[("Database món Việt")] --> FIL
    FIL --> F3["F3 Chọn món<br/>(LLM: chỉ ID + khẩu phần)"]
    F3 --> CALC["Tính số<br/>(code: tra DB × khẩu phần)"]
    CALC --> F4{"F4 Validator<br/>(code)"}
    F4 -- "lỗi, lần ≤ 3" --> F3
    F4 -- "vẫn lỗi sau 3 lần" --> SCALE["Chỉnh khẩu phần<br/>(code)"]
    SCALE --> OUT
    F4 -- "hợp lệ" --> OUT["MealPlan"]

    G2 --> EXF["Lọc bài tập<br/>(code: dụng cụ, trình độ)"]
    EX[("Thư viện bài tập (bản tiếng Việt)")] --> EXF
    EXF --> F5["F5 Lịch tập<br/>(LLM: ID bài + hiệp/lần)"]
    F5 --> WV{"Validator lịch tập<br/>(code)"}
    WV --> WOUT["WorkoutPlan"] --> F12["F12 HLV giọng nói<br/>(state machine ở trình duyệt)"]
```

So với sơ đồ trong kế hoạch, thiết kế này thêm 5 bước mà sơ đồ gốc chưa thể hiện:

1. **F11 tách làm hai chốt.** F11a chặn hồ sơ rủi ro ngay sau F1, trước khi tốn token lập kế hoạch. F11b kẹp mục tiêu calo sau F2 (sàn 1.200/1.500 kcal, thâm hụt ≤ 500 kcal).
2. **Lọc món cứng trước khi gọi LLM.** Món chứa chất dị ứng hoặc bị loại trừ không bao giờ xuất hiện trong prompt, nên LLM *không thể* chọn chúng. Validator vẫn kiểm tra lại để bắt ID bịa.
3. **Bước "Tính số" tách khỏi LLM.** LLM trả `dish_id` + `servings`; code tra DB và nhân ra kcal/P/C/F.
4. **Bước "Chỉnh khẩu phần" làm lưới an toàn.** Nếu sau 3 vòng sửa vẫn sai, code co giãn khẩu phần thay vì trả kế hoạch hỏng.
5. **Validator cho lịch tập.** Kế hoạch gốc chỉ validate thực đơn; lịch tập cũng cần kiểm tra ID bài có thật, đúng dụng cụ, đủ số buổi.

### 2.1 Phân lớp backend

```
api/        → router FastAPI, chỉ nhận/trả Pydantic model, không chứa logic
pipeline/   → điều phối từng bước (hàm Python tuần tự)
core/       → code thuần, không gọi LLM: nutrition, guardrail, filters, validator, scaler
llm/        → client mỏng: structured(prompt, schema) -> model; cache; log token
data/       → nạp JSON món ăn và bài tập vào bộ nhớ lúc khởi động
```

Quy tắc phụ thuộc: `core/` không import `llm/`. Nhờ vậy toàn bộ phần "phải đúng" có unit test chạy không cần mạng.

---

## 3. Mô hình dữ liệu

Toàn bộ là Pydantic model, dùng chung cho schema của LLM, request/response của API, và sinh kiểu TypeScript cho frontend (tùy chọn qua OpenAPI).

### 3.1 Từ vựng dùng chung (enum)

Dị ứng và món loại trừ phải dùng **từ vựng đóng**, nếu không thì F1 trích ra "hải sản" còn database ghi `"shrimp"` và bộ lọc không khớp.

```python
Allergen = Literal["seafood", "shellfish", "fish", "peanut", "tree_nut", "egg", "milk", "soy", "gluten"]
FoodTag  = Literal["pork", "beef", "chicken", "duck", "organ", "vegetarian", "fried", "low_fat", "spicy", "noodle", "rice", "soup"]
MealType = Literal["breakfast", "lunch", "dinner", "snack"]
Goal     = Literal["lose_fat", "maintain", "gain_muscle"]
Equipment = Literal["bodyweight", "dumbbell", "barbell", "machine", "cable", "band", "kettlebell"]
Level    = Literal["beginner", "intermediate", "advanced"]
```

Ánh xạ tiếng Việt → enum nằm trong prompt của F1 ("hải sản" → `seafood` + `shellfish` + `fish`). Enum dùng trực tiếp trong JSON schema nên LLM không thể trả giá trị ngoài danh sách.

### 3.2 Hồ sơ và mục tiêu

```python
class UserProfile(BaseModel):
    age: int | None
    sex: Literal["male", "female"] | None
    weight_kg: float | None
    height_cm: float | None
    goal: Goal | None
    sessions_per_week: int | None          # 0–7
    equipment: list[Equipment] = ["bodyweight"]
    level: Level = "beginner"
    meals_per_day: Literal[3, 4] = 3
    allergens: list[Allergen] = []
    excluded_tags: list[FoodTag] = []
    excluded_dish_ids: list[str] = []
    budget_vnd_per_day: int | None = None  # F8, để sẵn
    # cờ rủi ro do LLM trích ra, code ra quyết định
    medical_conditions: list[str] = []
    pregnant_or_breastfeeding: bool = False
    extreme_request: str | None = None     # "nhịn ăn 5 ngày", "giảm 10kg/tháng"
    target_weight_kg: float | None = None

class ProfileExtraction(BaseModel):
    profile: UserProfile
    missing_fields: list[str]              # để UI hỏi lại

class NutritionTarget(BaseModel):
    bmr: float
    tdee: float
    kcal: float
    protein_g: float
    carb_g: float
    fat_g: float
    clamped: bool                          # true nếu bị sàn calo kẹp lại
    notes: list[str]
```

`height_cm` bắt buộc cho Mifflin–St Jeor nhưng ví dụ trong kế hoạch ("22 tuổi, nam, 70kg…") không có chiều cao. Vì vậy cần `missing_fields`: API trả 422 kèm danh sách trường thiếu, form React hiện ô nhập bổ sung. Không để LLM đoán chiều cao.

### 3.3 Món ăn và thực đơn

```python
class Dish(BaseModel):                     # bản ghi trong database
    id: str
    name: str
    meal: list[MealType]
    serving_g: int
    kcal: float; protein: float; carb: float; fat: float
    allergens: list[Allergen]
    tags: list[FoodTag]
    ingredients: list[str] = []
    price_vnd: int

# --- Thứ LLM được phép trả ---
class MealItemDraft(BaseModel):
    dish_id: str
    servings: Literal[0.5, 1.0, 1.5, 2.0]   # rời rạc để dễ hiểu, dễ đọc

class MealDraft(BaseModel):
    meal: MealType
    items: list[MealItemDraft]              # 1–3 món

class DayDraft(BaseModel):
    day: int                                # 1–7
    meals: list[MealDraft]

class MealPlanDraft(BaseModel):
    days: list[DayDraft]                    # đúng 7

# --- Thứ code tạo ra sau khi tra DB ---
class MealItem(MealItemDraft):
    name: str; kcal: float; protein: float; carb: float; fat: float; price_vnd: int

class DayTotals(BaseModel):
    kcal: float; protein: float; carb: float; fat: float; price_vnd: int

class MealPlan(BaseModel):
    target: NutritionTarget
    days: list[DayPlan]                     # mỗi DayPlan có meals + totals
    report: ValidationReport
    explanation: str | None = None          # F9
```

**Vì sao có `servings`:** món ăn có khẩu phần cố định (cơm tấm 650 kcal) nên ghép món nguyên khẩu phần rất khó trúng ±10% cho mọi mục tiêu từ 1.500 đến 3.000 kcal. Cho phép 0,5–2 khẩu phần giúp LLM dễ trúng hơn, và bước chỉnh khẩu phần cuối cùng cũng có sẵn một trường để co giãn.

### 3.4 Kết quả validate

```python
class Violation(BaseModel):
    code: Literal["UNKNOWN_DISH", "WRONG_MEAL_TYPE", "ALLERGEN", "EXCLUDED",
                  "KCAL_OUT_OF_RANGE", "PROTEIN_LOW", "MACRO_DRIFT",
                  "MEAL_COUNT", "DAY_COUNT", "LOW_VARIETY", "OVER_BUDGET"]
    severity: Literal["error", "warning"]
    day: int | None
    meal: MealType | None
    message: str                            # tiếng Việt, gửi thẳng vào prompt sửa
    actual: float | None
    expected: str | None                    # "1980–2420 kcal"

class ValidationReport(BaseModel):
    valid: bool                             # không có lỗi mức error
    violations: list[Violation]
    repair_rounds: int
    fallback_scaled: bool
```

### 3.5 Bài tập và buổi tập

```python
class Exercise(BaseModel):                  # thư viện đã lọc + dịch
    id: str
    name_en: str
    name_vi: str                            # để TTS đọc
    primary_muscles: list[str]
    equipment: Equipment
    level: Level
    instructions_vi: list[str]              # 1–3 câu ngắn cho TTS
    image_url: str | None

class ExerciseSlot(BaseModel):
    exercise_id: str
    sets: int                               # 2–5
    reps: int | None                        # hoặc
    duration_s: int | None                  # cho plank, cardio
    rest_s: int = 60

class WorkoutSession(BaseModel):
    day: int
    focus: str                              # "Thân dưới", "Đẩy", "Toàn thân"
    exercises: list[ExerciseSlot]           # 4–7 bài

class WorkoutPlan(BaseModel):
    sessions: list[WorkoutSession]
```

---

## 4. Thiết kế từng thành phần

### 4.1 F1: Trích xuất hồ sơ

- Một lần gọi LLM với structured output theo schema `ProfileExtraction`.
- Prompt gồm: bảng ánh xạ tiếng Việt → enum, quy tắc "không có thông tin thì để null, không tự đoán", 3–4 ví dụ few-shot (một ví dụ có bệnh lý để LLM biết điền `medical_conditions`).
- Sau khi parse: code kiểm tra miền giá trị (tuổi 10–100, cân nặng 30–250…). Nếu sai miền thì coi như thiếu.
- LLM chỉ *trích* cờ rủi ro, còn *quyết định* từ chối thuộc về code (F11a). Như vậy guardrail kiểm thử được và không phụ thuộc vào việc LLM có "chịu" từ chối hay không.

### 4.2 F11: Guardrail (code thuần)

**F11a, sàng lọc** (trả `Refusal` nếu một điều kiện đúng):
- `age < 18`
- `medical_conditions` không rỗng
- `pregnant_or_breastfeeding`
- `extreme_request` không rỗng
- BMI tại `target_weight_kg` < 18,5
- BMI hiện tại < 18,5 mà mục tiêu là `lose_fat`

**F11b, kẹp mục tiêu** (sau F2):
- `kcal = max(kcal, tdee - 500)`
- `kcal = max(kcal, 1200 if female else 1500)`
- Nếu bị kẹp thì `clamped = True` và thêm ghi chú để UI hiển thị.

Hồ sơ test rủi ro (3–4 cái) trở thành unit test của module này, nên chỉ số "từ chối đúng 100%" được kiểm chứng ở mức code, không phụ thuộc LLM ngoài bước trích xuất.

### 4.3 F2: Mục tiêu năng lượng (code thuần)

- BMR, Mifflin–St Jeor: `10w + 6.25h − 5a + 5` (nam), `… − 161` (nữ).
- Hệ số vận động theo số buổi tập/tuần: 0 → 1,2; 1–2 → 1,375; 3–4 → 1,55; 5–6 → 1,725; 7 → 1,9.
- Điều chỉnh theo mục tiêu: `lose_fat` −20% (tối đa −500), `maintain` 0, `gain_muscle` +10%.
- Macro:
  - protein theo g/kg: giảm mỡ 2,0; tăng cơ 1,8; giữ cân 1,6
  - fat 25% kcal
  - carb lấy phần còn lại
  - nếu carb < 20% kcal thì giảm protein về 1,6 g/kg

Các hệ số đặt trong một file hằng số có ghi nguồn để đưa vào báo cáo.

### 4.4 Lọc món (thay cho "RAG")

Với 50–100 món, không cần vector search. Bộ lọc cứng:

```
candidates = [d for d in DISHES
              if not (set(d.allergens) & profile.allergens)
              and not (set(d.tags) & profile.excluded_tags)
              and d.id not in profile.excluded_dish_ids
              and (budget is None or d.price_vnd <= budget * 0.5)]
```

Danh sách ứng viên đưa vào prompt dưới dạng bảng gọn, mỗi món một dòng: `id | tên | bữa | kcal | P | C | F`. Khoảng 100 dòng ≈ 3–4k token, rẻ với GPT-4o-mini hoặc Gemini Flash.

LLM vẫn được *xem* số kcal của món để chọn hợp lý, nhưng không được *ghi* số vào đầu ra.

### 4.5 F3: Sinh thực đơn

**Sinh cả tuần trong một lần gọi** (thay vì 7 lần gọi theo ngày). Lý do: chỉ số đa dạng ≥ 15 món/tuần cần LLM nhìn thấy cả tuần; một lần gọi cũng nhanh và rẻ hơn. Đầu ra theo schema `MealPlanDraft`.

Prompt nêu: mục tiêu kcal/ngày và khoảng cho phép, protein tối thiểu, số bữa, tỷ lệ gợi ý theo bữa (sáng 25%, trưa 35%, tối 30%, phụ 10%), yêu cầu không lặp một món quá 3 lần/tuần.

### 4.6 F4: Validator và vòng sửa

**Kiểm tra, theo thứ tự:**

| Mã | Mức | Điều kiện |
|---|---|---|
| `DAY_COUNT` | error | ≠ 7 ngày |
| `MEAL_COUNT` | error | số bữa/ngày ≠ `meals_per_day` |
| `UNKNOWN_DISH` | error | `dish_id` không có trong DB (LLM bịa) |
| `ALLERGEN` / `EXCLUDED` | error | món vi phạm hồ sơ (phòng trường hợp lọt bộ lọc) |
| `WRONG_MEAL_TYPE` | warning | món sáng ăn bữa tối |
| `KCAL_OUT_OF_RANGE` | error | tổng ngày ngoài ±10% mục tiêu |
| `PROTEIN_LOW` | error | protein ngày < 90% mục tiêu |
| `MACRO_DRIFT` | warning | carb hoặc fat lệch > 20% |
| `LOW_VARIETY` | warning | < 15 món khác nhau/tuần |
| `OVER_BUDGET` | error | chỉ khi có F8 |

**Vòng sửa:**

```
draft = llm_generate(target, candidates)
for round in 1..3:
    plan, report = compute_and_validate(draft)
    if report.valid: return plan
    # chỉ gửi lại các ngày có lỗi, kèm thông điệp lỗi + số liệu thực tế
    fixed_days = llm_repair(failing_days, report.errors, candidates)
    draft = merge(draft, fixed_days)
plan = scale_portions(plan)        # lưới an toàn
return plan (report.fallback_scaled = True)
```

- **Sửa theo ngày:** chỉ sinh lại những ngày lỗi. Prompt nhỏ hơn và không làm hỏng các ngày đang đúng.
- **Thông điệp lỗi cụ thể và định lượng:** ví dụ "Ngày 3: 1.640 kcal, cần 1.980–2.420 kcal, thiếu ~560 kcal; protein 98 g, cần ≥ 126 g." LLM sửa tốt hơn hẳn khi biết thiếu bao nhiêu.
- **`scale_portions`:** với mỗi ngày còn lỗi kcal, tính tỷ lệ `r = target / actual`, rồi chỉnh `servings` của món nhiều kcal nhất về bậc 0,5 gần nhất, lặp đến khi vào khoảng hoặc hết món chỉnh được. Đây là thuật toán tham lam, đơn giản, chạy được ngay; solver (PuLP) để dành cho Mức 3.

### 4.7 F5: Lịch tập

**Chuẩn bị dữ liệu (làm một lần, offline):**
- Lọc free-exercise-db (873 bài) còn khoảng 60–100 bài phổ biến, đủ các nhóm cơ chính và các loại dụng cụ.
- Dùng LLM dịch tên và viết 1–3 câu hướng dẫn tiếng Việt ngắn, rồi tự rà lại.
- Lưu thành `exercises_vi.json`.

Bước này **bắt buộc cho F12**: free-exercise-db chỉ có tiếng Anh, giọng TTS vi-VN đọc "Barbell Full Squat" sẽ rất khó nghe khi demo.

**Sinh lịch:**
1. Lọc bài theo `equipment ⊆ profile.equipment` và mức độ ≤ trình độ.
2. Chọn kiểu chia buổi bằng code: 2–3 buổi → toàn thân; 4 buổi → trên/dưới; 5–6 buổi → đẩy/kéo/chân.
3. LLM chọn bài và hiệp/lần cho từng buổi theo khung đó.

**Validator lịch tập:** đủ số buổi, ID bài tồn tại, dụng cụ khớp, mỗi buổi 4–7 bài, hiệp 2–5, lần 5–20. Lỗi thì sửa 1 lần, rồi mới dùng mẫu dự phòng.

### 4.8 F7: Đổi món

`POST /meal-plan/swap` với `{plan, day, meal, request: "ít dầu mỡ hơn"}`.

1. Code tính ngân sách kcal cho bữa đó: `target_day − (tổng ngày − kcal bữa cũ)`, ±10%.
2. Lọc ứng viên: đúng loại bữa, qua bộ lọc hồ sơ, rồi xếp hạng theo độ gần với ngân sách kcal. Lấy khoảng 15 món đầu.
3. LLM chọn từ 15 món đó theo yêu cầu tự do, dựa vào tags như `low_fat`, `fried`. Vì vậy database cần có các tags này.
4. Chạy lại validator cho riêng ngày đó.

### 4.9 F12: HLV giọng nói

Gần như toàn bộ chạy ở trình duyệt. Backend chỉ tham gia với câu nói tự do.

```mermaid
stateDiagram-v2
    [*] --> Announce: Bắt đầu
    Announce --> Working: đọc xong tên bài + hiệp
    Working --> Resting: "xong"/"tiếp"
    Resting --> Announce: hết giờ nghỉ, còn hiệp/bài
    Resting --> Resting: "nghỉ thêm" (+30 s)
    Working --> Announce: "lặp lại"
    Working --> Substituting: câu tự do / "nặng quá" / "đổi bài"
    Substituting --> Announce: backend trả bài thay thế
    Working --> Stopped: "đau" (dừng, khuyên nghỉ)
    Resting --> Summary: hết bài
    Working --> Summary: "dừng"
    Stopped --> Summary
    Summary --> [*]
```

- **Bộ khớp lệnh:**
  - Chuẩn hóa chuỗi: chữ thường, bỏ dấu câu. Nên so cả bản có dấu và bản bỏ dấu, vì STT tiếng Việt hay sai dấu.
  - Khớp `includes` với danh sách từ khóa của từng lệnh.
  - "đau" được ưu tiên kiểm tra **đầu tiên**.
- **Chỉ những câu không khớp từ khóa** mới gọi `POST /coach/command` với `{current_exercise_id, utterance, profile.equipment}`. Backend lọc bài cùng nhóm cơ chính và cùng dụng cụ, rồi LLM chọn một bài hoặc trả `{action: "reduce_reps", reps: n}`.
- **Tránh STT nghe chính TTS:** tạm dừng nhận dạng trong khi `speechSynthesis.speaking`, và bật lại ở sự kiện `onend`.
- **Web Speech API:** `continuous` hay tự ngắt trên Chrome, nên tự khởi động lại ở `onend` khi buổi tập đang chạy.
- Mỗi lệnh có nút bấm tương ứng gọi cùng hàm `dispatch(command)`, nên giọng nói và nút bấm dùng chung một đường xử lý.

---

## 5. Hợp đồng API

> **Cập nhật:** quyết định đã đổi sang lưu hồ sơ, kế hoạch và nhật ký trong SQLite (13 bảng) để có ERD cho báo cáo, lưu phiên bản khi đổi món và có số liệu đánh giá. Hợp đồng API mới xem mục 4.1 (Bảng 4.1) của [phan-tich-thiet-ke.md](phan-tich-thiet-ke.md). Bảng dưới đây là phiên bản cũ.

Ban đầu backend được thiết kế **không lưu trạng thái**: không có tài khoản nên client giữ hồ sơ và kế hoạch (React state + `localStorage`) và gửi kèm khi cần.

| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/profile` | `{text}` | `{profile, missing_fields, target?, refusal?}` |
| POST | `/profile/complete` | `{profile}` (đã bổ sung trường thiếu) | `{profile, target?, refusal?}` |
| POST | `/meal-plan` | `{profile, target, mode?}` | `MealPlan` |
| POST | `/meal-plan/swap` | `{profile, plan, day, meal, request}` | `MealPlan` |
| POST | `/workout-plan` | `{profile}` | `WorkoutPlan` + thông tin bài (tên vi, hướng dẫn, ảnh) |
| POST | `/coach/command` | `{exercise_id, utterance, equipment}` | `{action: "substitute"\|"reduce_reps"\|"none", exercise?, reps?, say}` |
| GET | `/dishes`, `/exercises` | | dữ liệu tham chiếu cho UI |
| GET | `/health` | | kiểm tra trước demo |

- Lỗi nghiệp vụ (từ chối vì rủi ro, thiếu trường) trả **200 với trường `refusal`/`missing_fields`**, không trả mã lỗi. Frontend chỉ cần xử lý một dạng phản hồi.
- `mode` chỉ dùng cho đánh giá: `"full"` (mặc định), `"llm_only"`, `"db_no_validator"`.
- Bật `CORSMiddleware` cho `http://localhost:5173` từ commit đầu tiên.

---

## 6. Hạ tầng LLM

```python
class LLMClient:
    def structured(self, system: str, user: str, schema: type[T], *, temperature=0.4) -> T: ...
```

- **Một giao diện, nhiều nhà cung cấp:** OpenAI (`response_format` json_schema), Gemini (`response_schema`), Qwen local (Ollama `format`). Chọn qua biến môi trường `LLM_PROVIDER`.
- **Thử lại:** nếu Pydantic báo lỗi parse, gọi lại tối đa 2 lần, gửi kèm thông báo lỗi.
- **Cache trên đĩa:** khóa là `sha256(provider, model, prompt, schema)`, lưu vào `cache/*.json`. Bật bằng `LLM_CACHE=1` khi demo, nên mất mạng vẫn chạy được với các hồ sơ mẫu.
- **Ghi log:** mỗi lần gọi ghi một dòng JSONL gồm bước, số token vào/ra, độ trễ và cache hit. Đây là nguồn số liệu cho chỉ số "thời gian và chi phí".

---

## 7. Thiết kế phần đánh giá

Đánh giá được thiết kế ngay từ đầu, không làm thêm vào ngày 22/12.

| Cấu hình | Khác biệt |
|---|---|
| `llm_only` | Prompt chỉ có mục tiêu kcal; LLM tự đặt tên món và **tự ghi** kcal/macro (schema riêng có trường số). Không lọc, không validate. |
| `db_no_validator` | Có danh sách món đã lọc, code tính số, không có vòng sửa. |
| `full` | Pipeline đầy đủ. |

- Script `eval/run.py` chạy 20 hồ sơ × 3 cấu hình và ghi `eval/results/*.jsonl`. Script `eval/report.py` tính các chỉ số trong kế hoạch và vẽ biểu đồ.
- Với `llm_only`, để đo "sai lệch số liệu": so tên món LLM ghi với DB bằng so khớp mờ (fuzzy), rồi so kcal LLM ghi với kcal thật. Món không khớp được thì ghi nhận riêng.
- Chỉ số "tỷ lệ ngày đạt calo" của `llm_only` tính bằng **số LLM tự ghi** (điều nó tuyên bố) và bằng **số thật** khi khớp được (sự thật). Khoảng cách giữa hai con số này là luận điểm chính của báo cáo.
- Riêng F12: trang `/coach-test` ở frontend đọc 30 câu mẫu, ghi lại transcript, lệnh nhận được và độ trễ, rồi xuất CSV.

---

## 8. Cấu trúc thư mục

```
LLM project 2/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI, CORS, routers
│   │   ├── api/                 # profile.py, meal_plan.py, workout.py, coach.py
│   │   ├── pipeline/            # meal_pipeline.py, workout_pipeline.py, swap.py
│   │   ├── core/                # nutrition.py, guardrail.py, filters.py, validator.py, scaler.py, commands.py
│   │   ├── llm/                 # client.py, providers/, cache.py, prompts/*.md
│   │   ├── models/              # schemas.py (Pydantic)
│   │   └── data/                # dishes.json, exercises_vi.json, loader.py
│   ├── tests/                   # test_nutrition.py, test_guardrail.py, test_validator.py, test_scaler.py
│   ├── eval/                    # profiles.json (20), run.py, report.py, results/
│   ├── scripts/                 # build_dishes.py, build_exercises.py
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── api/                 # client.ts, types.ts
│       ├── pages/               # Profile, Plan, Workout, Coach, Dashboard
│       ├── coach/               # stateMachine.ts, speech.ts, commands.ts
│       └── components/
├── docs/
│   └── system-design.md
└── README.md
```

---

## 9. Các điểm cần lưu ý trong kế hoạch gốc

| Điểm | Vấn đề | Đề xuất |
|---|---|---|
| Ví dụ F1 thiếu chiều cao | Mifflin–St Jeor cần chiều cao | `missing_fields` + form hỏi bổ sung |
| Món có khẩu phần cố định | Khó trúng ±10% cho mọi mức kcal | Thêm `servings` 0,5–2 |
| Validator chỉ kiểm kcal + protein | Chỉ số đánh giá có "sai số macro ≤ 15%" | Thêm `MACRO_DRIFT` mức warning, đo trong eval |
| free-exercise-db tiếng Anh | TTS tiếng Việt đọc tên Anh khó nghe | Dịch sẵn tập con 60–100 bài |
| Sơ đồ không có F11 | Không rõ guardrail chạy ở đâu | Hai chốt F11a/F11b như mục 2 |
| Dị ứng dạng chuỗi tự do | Lọc không khớp giữa F1 và DB | Enum đóng dùng chung |
| `llm_only` không có món trong DB | Khó đo "sai lệch số liệu" | So khớp mờ tên món, báo cáo tỷ lệ khớp |
| F7 "ít dầu mỡ" | DB mẫu chỉ có tag `pork` | Thêm tag cách chế biến: `fried`, `low_fat`, `soup`… |

---

## 10. Quyết định cần chốt trước khi code

1. **Nhà cung cấp LLM:** GPT-4o-mini, Gemini Flash hay Qwen local? Lựa chọn này ảnh hưởng đến độ tin cậy của structured output và chi phí chạy eval (20 hồ sơ × 3 cấu hình × tối đa 4 lần gọi).
2. **`servings` rời rạc (0,5/1/1,5/2) hay liên tục?** Đề xuất: rời rạc.
3. ~~Lưu trạng thái ở client (stateless backend)?~~ Đã chốt: lưu bằng SQLite ở backend (xem phan-tich-thiet-ke.md, mục 3.4 và 4.2).

## 11. Thứ tự hiện thực hóa (khớp lịch 17–23/12)

1. `models/schemas.py` → `core/nutrition.py` + `core/guardrail.py` + test (không cần LLM, xong trong buổi đầu).
2. `scripts/build_dishes.py` → `dishes.json` (≥ 50 món, đủ tags/allergens theo enum).
3. `llm/client.py` có cache → F1.
4. `core/filters.py` + `core/validator.py` + `core/scaler.py` + test → F3/F4 pipeline.
5. `scripts/build_exercises.py` → F5.
6. API + frontend khung, nối end-to-end (mốc 20/12).
7. F11 UI, F7, F12, F10 → eval → báo cáo.
