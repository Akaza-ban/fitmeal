# Kiến trúc RAG đề xuất cho FitMeal VN

Hệ thống hoạt động theo kiểu **hỏi – đáp**: chỉ khi người dùng hỏi thì hệ thống mới truy xuất dữ liệu và trả lời.
Không có bước nào tự chạy (không tự lập kế hoạch, không tự gợi ý); kế hoạch tuần cũng chỉ được lập khi người dùng yêu cầu.

Nguyên tắc giữ nguyên: **LLM chỉ diễn đạt và chọn từ dữ liệu truy xuất được, mọi con số lấy từ cơ sở dữ liệu**.
Không tìm thấy dữ liệu liên quan thì trả lời "không có thông tin", không để LLM tự bịa.

## Hình R.1 – Tổng quan: nạp dữ liệu (offline) và hỏi – đáp (online)

```mermaid
---
title: Kiến trúc RAG hỏi – đáp của FitMeal VN
---
flowchart LR
  subgraph OFF["Luồng nạp dữ liệu (offline, chạy một lần)"]
    direction TB
    S1["free-exercise-db<br/>(bài tập, JSON)"]
    S2["Bảng thành phần thực phẩm VN<br/>(Viện Dinh dưỡng)"]
    S3["Công thức món Việt<br/>(nguyên liệu + gram)"]
    CALC["Tính dinh dưỡng món<br/>= Σ nguyên liệu × gram"]
    ETL["Làm sạch & chuẩn hóa<br/>gắn nhãn dị ứng, dụng cụ, nhóm cơ"]
    CH["Chia đoạn (chunk)<br/>mỗi món / bài = 1 tài liệu + metadata"]
    EMB1["Embedding"]
    S2 --> CALC
    S3 --> CALC
    S1 --> ETL
    CALC --> ETL --> CH --> EMB1
  end

  subgraph STORE["Kho dữ liệu"]
    direction TB
    VDB[("Vector store<br/>Chroma / FAISS")]
    SQL[("SQLite<br/>số liệu món, bài tập,<br/>hồ sơ, lịch sử hỏi đáp")]
  end

  EMB1 --> VDB
  ETL --> SQL

  subgraph ON["Luồng hỏi – đáp (chỉ chạy khi người dùng hỏi)"]
    direction TB
    U["Người dùng đặt câu hỏi"]
    G["Kiểm tra an toàn (code)<br/>ngoài phạm vi, y tế, chèn lệnh"]
    EMB2["Embedding câu hỏi"]
    F["Lọc metadata (code)<br/>dị ứng, món kiêng, dụng cụ"]
    R["Retriever lai<br/>BM25 + vector e5, top-k"]
    NO["Trả lời: không có thông tin<br/>trong dữ liệu"]
    P["Ghép prompt<br/>câu hỏi + đoạn truy xuất + hồ sơ"]
    LLM["LLM (GPT-4o-mini)<br/>trả lời, trích nguồn [mã món/bài]"]
    CK["Kiểm tra grounding (code)<br/>số liệu & nguồn có trong đoạn truy xuất"]
    A["Câu trả lời + nguồn"]
    U --> G
    G -- "từ chối" --> A
    G -- "hợp lệ" --> EMB2 --> R
    F --> R
    R -- "không đủ liên quan" --> NO --> A
    R -- "có kết quả" --> P --> LLM --> CK --> A
    A --> U
  end

  VDB --> R
  SQL --> F
  SQL --> CK

  classDef nd fill:#dbeafe,stroke:#3b82f6,color:#1e3a8a
  classDef ht fill:#f3f4f6,stroke:#6b7280,color:#111827
  classDef llm fill:#fef3c7,stroke:#d97706,color:#78350f
  classDef gn fill:#dcfce7,stroke:#16a34a,color:#14532d
  classDef se fill:#1f2937,stroke:#111827,color:#f9fafb
  class U,A nd
  class S1,S2,S3,CALC,ETL,CH,P,NO ht
  class EMB1,EMB2,LLM llm
  class G,F,R,CK gn
  class VDB,SQL se
```

## Hình R.2 – Ví dụ một lượt hỏi kiến thức

```mermaid
---
title: Hỏi – đáp có truy xuất
---
sequenceDiagram
  actor ND as Người dùng
  participant API as Backend
  participant RT as Retriever
  participant DB as SQLite
  participant LLM as LLM

  ND->>API: "Bữa sáng nào nhiều đạm mà không có trứng?"
  API->>API: kiểm tra an toàn, đọc hồ sơ (dị ứng trứng)
  API->>RT: embedding câu hỏi + bộ lọc: meal_type=sáng, không chứa trứng
  RT-->>API: top-5 món (mã món, điểm tương đồng)
  API->>DB: lấy kcal / đạm theo mã món
  API->>LLM: câu hỏi + 5 món kèm số liệu
  LLM-->>API: câu trả lời trích [mã món]
  API->>API: đối chiếu số liệu và mã món với dữ liệu truy xuất
  API-->>ND: câu trả lời + nguồn
```

## Hình R.3 – Khi người dùng yêu cầu lập kế hoạch

Lập kế hoạch tuần là một loại câu hỏi ("lập thực đơn tuần cho mình"), không tự chạy sau khi có hồ sơ.

```mermaid
---
title: Phân loại câu hỏi
---
flowchart TD
  Q["Câu hỏi của người dùng"] --> C{"Loại câu hỏi"}
  C -- "hỏi kiến thức<br/>(món, bài tập, dinh dưỡng)" --> K["Truy xuất → LLM trả lời có nguồn"]
  C -- "yêu cầu lập / sửa kế hoạch" --> PL["Truy xuất ứng viên → LLM chọn mã<br/>→ code tính & validator → kế hoạch"]
  C -- "ngoài phạm vi / rủi ro y tế" --> RF["Từ chối, gợi ý hỏi chuyên gia"]
  K --> OUT["Trả lời người dùng"]
  PL --> OUT
  RF --> OUT

  classDef ht fill:#f3f4f6,stroke:#6b7280,color:#111827
  classDef llm fill:#fef3c7,stroke:#d97706,color:#78350f
  classDef gn fill:#dcfce7,stroke:#16a34a,color:#14532d
  classDef nd fill:#dbeafe,stroke:#3b82f6,color:#1e3a8a
  class Q,OUT nd
  class C gn
  class K,PL llm
  class RF ht
```

## Bảng R.1 – So sánh với kiến trúc hiện tại

| Thành phần | Hiện tại | Kiến trúc RAG hỏi – đáp |
| --- | --- | --- |
| Khi nào hệ thống chạy | Có hồ sơ là tự lập kế hoạch tuần | Chỉ khi người dùng hỏi |
| Dữ liệu | 66 món, 51 bài tự soạn (JSON) | Tải từ nguồn mở, nạp qua ETL vào vector store + SQLite |
| Tìm dữ liệu liên quan | Lọc bằng luật trong code | Lọc metadata (code) + truy xuất vector top-k có ngưỡng |
| Vai trò LLM | Chọn mã món/bài, trả lời qua công cụ | Trả lời dựa trên đoạn truy xuất, trích nguồn; chọn mã khi lập kế hoạch |
| Số liệu | Code tính từ CSDL | Không đổi: luôn đọc từ SQLite theo mã |
| Không có dữ liệu | – | Trả lời "không có thông tin", không để LLM tự bịa |
| Kiểm tra | Validator, GroundingChecker | Giữ cả hai; grounding đối chiếu thêm nguồn trích dẫn |

## Hiện thực trong code

| Thành phần | Tệp | Ghi chú |
| --- | --- | --- |
| Tạo tài liệu + tên gọi khác | `backend/app/rag/documents.py` | 1 món / 1 bài = 1 tài liệu, mã tài liệu = mã trong SQLite |
| Mô hình nhúng | `backend/app/rag/embedder.py` | `intfloat/multilingual-e5-small` chạy cục bộ; `RAG_EMBEDDER=hash` cho kiểm thử |
| Kho vector | `backend/app/rag/store.py` | ChromaDB lưu ở `backend/.rag_index`, có dấu vân tay: đổi dữ liệu / mô hình thì tự nạp lại |
| Truy xuất lai | `backend/app/rag/retriever.py` | điểm = 0,5·BM25 chuẩn hóa + 0,5·cosine chuẩn hóa; chỉ giữ kết quả khớp từ khóa hoặc cosine rất cao |
| Ràng buộc cứng từ câu hỏi | `backend/app/rag/query.py` | phủ định dị ứng / kiêng, loại bữa, món chay, dụng cụ, trình độ, kiểm tra thuộc lĩnh vực |
| Hỏi – đáp có nguồn | `backend/app/rag/qa.py`, `prompts/rag_answer.md` | nguồn ngoài tài liệu truy xuất bị bỏ; số không có trong tài liệu bị bỏ |
| Phân loại câu hỏi | `backend/app/pipeline/router.py` | luật tất định, chạy trước khi gọi LLM |
| Điểm vào duy nhất | `backend/app/pipeline/assistant.py`, `POST /api/ask` | `GET /api/rag/search?q=` để xem trực tiếp kết quả truy xuất |
| Nạp dữ liệu (ETL) | `python -m app.rag.ingest` | `--convert-exercises <free-exercise-db>.json` chuyển dữ liệu tải về |

Vì sao truy xuất lai: điểm cosine của e5 dồn trong khoảng 0,8–0,9 (câu lạc đề vẫn ~0,82) nên không thể dùng ngưỡng cosine
để kết luận "không có thông tin"; và mô hình nhúng không hiểu phủ định ("không có trứng" lại gần "trứng ốp la" nhất),
nên các ràng buộc an toàn phải lọc bằng code.

**Đánh giá RAG** nên đo: recall@k (đoạn đúng có nằm trong top-k không), tỉ lệ câu trả lời có nguồn đúng,
tỉ lệ từ chối đúng khi không có dữ liệu, và tỉ lệ kế hoạch đạt validator khi được yêu cầu.
