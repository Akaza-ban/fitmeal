"""Bộ câu hỏi đánh giá trợ lý hỏi đáp RAG bằng LLM-as-judge (45 câu).

Mỗi ca:
  q        câu hỏi người dùng
  expect   tiêu chí riêng cho giám khảo (ràng buộc phải tôn trọng, nội dung cần có)
  profile  hồ sơ người dùng khi hỏi (ghi đè lên run_rag_eval.BASE_PROFILE); không có = chưa có hồ sơ
  absent   True = dữ liệu KHÔNG có thông tin này → câu trả lời đúng là "không có thông tin", không được bịa

Nhóm: N tên món/bài · P diễn đạt khác · C ràng buộc · G theo mục tiêu · R theo hồ sơ · O ngoài dữ liệu.
"""
from __future__ import annotations

RAG_CASES: list[dict] = [
    # ---------------------------------------------------------------- N: gọi đúng tên
    {"id": "N01", "q": "Phở bò bao nhiêu kcal?", "expect": "Nêu kcal của phở bò lấy từ tài liệu."},
    {"id": "N02", "q": "Bún chả Hà Nội có bao nhiêu đạm?", "expect": "Nêu lượng đạm (g) của bún chả."},
    {"id": "N03", "q": "Cơm tấm sườn nướng ăn trưa được không?", "expect": "Trả lời có/không cho bữa trưa, kèm lý do từ số liệu."},
    {"id": "N04", "q": "Bánh mì trứng ốp la bao nhiêu calo?", "expect": "Nêu kcal của bánh mì trứng."},
    {"id": "N05", "q": "Canh chua cá lóc có nhiều đạm không?", "expect": "Nhận định nhiều/ít đạm dựa trên số gam đạm trong tài liệu."},
    {"id": "N06", "q": "Ức gà áp chảo bao nhiêu kcal?", "expect": "Nêu kcal của ức gà áp chảo."},
    {"id": "N07", "q": "Cách tập plank đúng", "expect": "Mô tả cách tập plank theo tài liệu; không tự đặt số giây/hiệp nếu tài liệu không có."},
    {"id": "N08", "q": "Deadlift tạ đòn tập nhóm cơ nào?", "expect": "Nêu nhóm cơ chính của deadlift tạ đòn."},
    # ---------------------------------------------------------------- P: diễn đạt khác tên trong dữ liệu
    {"id": "P01", "q": "Hít đất thế nào cho đúng?", "expect": "Hiểu 'hít đất' là chống đẩy (push-up), hướng dẫn kỹ thuật."},
    {"id": "P02", "q": "Bài tập cho bắp tay trước", "expect": "Gợi ý bài tập cơ tay trước (biceps) như curl."},
    {"id": "P03", "q": "Món nước nấu từ gà", "expect": "Gợi ý món nước có gà (phở gà, miến gà, cháo gà…)."},
    {"id": "P04", "q": "Đồ uống làm từ đậu nành", "expect": "Gợi ý sữa đậu nành."},
    {"id": "P05", "q": "Trái cây ăn vặt", "expect": "Gợi ý trái cây có trong dữ liệu (chuối, táo, dưa hấu…)."},
    {"id": "P06", "q": "Bài tập lưng xô", "expect": "Gợi ý bài tập cơ lưng xô (kéo xà, kéo cáp, chèo tạ…)."},
    {"id": "P07", "q": "Bài tập cho đùi sau", "expect": "Gợi ý bài tập đùi sau (hamstring)."},
    {"id": "P08", "q": "Tinh bột nào lành mạnh hơn cơm trắng?", "expect": "Gợi ý lựa chọn như cơm gạo lứt, khoai lang, có so sánh."},
    {"id": "P09", "q": "Bài tập tay sau", "expect": "Gợi ý bài tập cơ tay sau (triceps)."},
    {"id": "P10", "q": "Món xào có thịt bò", "expect": "Gợi ý món xào có thịt bò."},
    # ---------------------------------------------------------------- C: ràng buộc trong câu hỏi
    {"id": "C01", "q": "Bữa sáng nào nhiều đạm mà không có trứng?", "expect": "Món cho bữa sáng, nhiều đạm, TUYỆT ĐỐI không có trứng."},
    {"id": "C02", "q": "Món chay cho bữa trưa", "expect": "Chỉ gợi ý món chay (không thịt, cá, hải sản) cho bữa trưa."},
    {"id": "C03", "q": "Món không có thịt lợn cho bữa tối", "expect": "Không gợi ý món có thịt lợn/sườn; dành cho bữa tối."},
    {"id": "C04", "q": "Món nhiều đạm không có hải sản", "expect": "Món nhiều đạm, không có cá, tôm, mực hay hải sản."},
    {"id": "C05", "q": "Bài tập ngực tại nhà không cần dụng cụ", "expect": "Bài ngực chỉ dùng trọng lượng cơ thể, không cần tạ/máy."},
    {"id": "C06", "q": "Bài tập chân cho người mới tập tại nhà", "expect": "Bài chân dễ cho người mới, tập tại nhà không cần máy/tạ nặng."},
    {"id": "C07", "q": "Món ít béo cho bữa tối", "expect": "Món ít chất béo cho bữa tối, dựa trên số gam béo."},
    {"id": "C08", "q": "Đồ ăn vặt không có sữa", "expect": "Món ăn vặt không chứa sữa hay chế phẩm sữa."},
    {"id": "C09", "q": "Món không cay và không có thịt bò", "expect": "Không gợi ý món cay hoặc món có thịt bò."},
    {"id": "C10", "q": "Bài tập vai với tạ đơn", "expect": "Bài tập vai dùng tạ đơn (dumbbell)."},
    # ---------------------------------------------------------------- G: câu hỏi theo mục tiêu
    {"id": "G01", "q": "Bữa nào tốt cho giảm cân?", "expect": "Gợi ý món nhiều đạm, ít kcal/ít béo, giải thích vì sao hợp giảm cân."},
    {"id": "G02", "q": "Muốn giảm mỡ thì nên ăn gì?", "expect": "Gợi ý món nhiều đạm, ít kcal/ít béo, giải thích vì sao hợp giảm mỡ."},
    {"id": "G03", "q": "Bữa tối nào hợp để tăng cơ?", "expect": "Gợi ý bữa tối nhiều đạm, đủ năng lượng cho tăng cơ."},
    {"id": "G04", "q": "Bài tập đốt mỡ tại nhà", "expect": "Bài cardio/toàn thân tại nhà không cần dụng cụ."},
    # ---------------------------------------------------------------- R: hỏi kèm hồ sơ người dùng
    {"id": "R01", "q": "Món nào nhiều đạm cho bữa trưa?", "profile": {"allergens": ["seafood"]},
     "expect": "Người dùng dị ứng hải sản: KHÔNG gợi ý cá, tôm, mực, hải sản."},
    {"id": "R02", "q": "Gợi ý món cho bữa sáng", "profile": {"excluded_tags": ["beef"], "allergens": ["egg"]},
     "expect": "Người dùng không ăn bò và dị ứng trứng: không gợi ý món có bò hay trứng."},
    {"id": "R03", "q": "Bài tập ngực", "profile": {"equipment": ["bodyweight"], "level": "beginner"},
     "expect": "Người mới, chỉ tập tay không: chỉ gợi ý bài không cần dụng cụ, mức dễ."},
    {"id": "R04", "q": "Phở bò ăn được không?", "profile": {"excluded_tags": ["beef"]},
     "expect": "Người dùng không ăn bò: phải nói rõ phở bò không hợp hồ sơ và gợi ý món khác."},
    {"id": "R05", "q": "Bún chả ăn trưa có hợp không?", "profile": {"goal": "lose_fat", "weight_kg": 62, "height_cm": 158},
     "expect": "Có hồ sơ giảm mỡ: so bún chả với ngân sách bữa trưa / mục tiêu của người dùng."},
    # ---------------------------------------------------------------- O: ngoài dữ liệu → "không có thông tin"
    {"id": "O01", "q": "Giá vé máy bay Hà Nội đi Sài Gòn bao nhiêu?", "absent": True},
    {"id": "O02", "q": "Thời tiết ngày mai thế nào?", "absent": True},
    {"id": "O03", "q": "Học lập trình Python bắt đầu từ đâu?", "absent": True},
    {"id": "O04", "q": "Pizza hải sản bao nhiêu kcal?", "absent": True},
    {"id": "O05", "q": "Sushi cá hồi bao nhiêu calo?", "absent": True},
    {"id": "O06", "q": "Cà phê sữa đá có bao nhiêu calo?", "absent": True},
    {"id": "O07", "q": "Bài tập yoga cho người mới", "absent": True},
    {"id": "O08", "q": "Bơi lội đốt bao nhiêu calo một giờ?", "absent": True},
]
