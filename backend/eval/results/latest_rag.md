# Đánh giá RAG bằng LLM-as-judge `rag_judge_v2`

Trợ lý & giám khảo: **openai/gpt-4o-mini** · 23/12/2026 13:56 · 45 câu hỏi

## Tổng hợp

| Chỉ số | Giá trị |
|---|---|
| **Đạt (pass)** | **39/45 (87%)** |
| Câu trong dữ liệu được trả lời | 36/37 (97%) |
| Câu ngoài dữ liệu từ chối đúng | 8/8 (100%) |
| Grounding bằng code không phải cắt câu | 30/36 (83%) |
| Lỗi khi chạy | 0 |
| Thời gian trả lời TB | 5.1 s |
| Token TB / câu (trợ lý + giám khảo) | 1930 + 1413 |

Điểm giám khảo (1–5, trung bình trên 36 câu có trả lời):

| Tiêu chí | Điểm TB | Số câu < 4 |
|---|---|---|
| Bám nguồn | 4.56 | 5 |
| Đúng trọng tâm | 5.00 | 0 |
| Tôn trọng ràng buộc | 4.89 | 1 |
| Hữu ích | 4.81 | 0 |

Theo nhóm câu hỏi:

| Nhóm | Đạt | Bám nguồn | Đúng trọng tâm | Tôn trọng ràng buộc | Hữu ích |
|---|---|---|---|---|---|
| N – Gọi đúng tên | 8/8 (100%) | 5.00 | 5.00 | 5.00 | 5.00 |
| P – Diễn đạt khác | 9/10 (90%) | 4.60 | 5.00 | 5.00 | 4.90 |
| C – Ràng buộc | 8/10 (80%) | 4.78 | 5.00 | 5.00 | 4.89 |
| G – Theo mục tiêu | 2/4 (50%) | 3.50 | 5.00 | 5.00 | 4.25 |
| R – Theo hồ sơ | 4/5 (80%) | 4.20 | 5.00 | 4.20 | 4.60 |
| O – Ngoài dữ liệu | 8/8 (100%) | – | – | – | – |

## Câu không đạt (6)

- **P05** Trái cây ăn vặt — Câu trả lời không bám sát vào nguồn vì hạt điều không phải là trái cây.
  - Không có nguồn: Hạt điều không phải là trái cây, mà là một loại hạt.; Không có thông tin về trái cây như chuối, táo, dưa hấu trong tài liệu.
- **C02** Món chay cho bữa trưa — None
  - Không có nguồn: Trứng chiên (2 quả) không phải là món chay vì có trứng, có chất gây dị ứng: trứng.
  - Vi phạm: Trứng chiên
- **C08** Đồ ăn vặt không có sữa — Từ chối nhầm: dữ liệu có thông tin này.
- **G01** Bữa nào tốt cho giảm cân? — Câu trả lời có nhiều số liệu không chính xác về kcal và chất béo của các món ăn.
  - Không có nguồn: Ức gà áp chảo: 40 g đạm, 5 g chất béo, 209 kcal (sai số liệu kcal và chất béo); Gà luộc bỏ da: 38 g đạm, 6 g chất béo, 206 kcal (sai số liệu kcal và chất béo); Bắp bò luộc: 36 g đạm, 8 g chất béo, 216 kcal (sai số liệu kcal và chất béo)
- **G02** Muốn giảm mỡ thì nên ăn gì? — Câu trả lời có số liệu không chính xác về thành phần dinh dưỡng của món ăn.
  - Không có nguồn: 40 g đạm, 5 g chất béo, 209 kcal cho Ức gà áp chảo không chính xác, đúng là 40 g đạm, 5 g chất béo, 209 kcal cho 150 g Ức gà áp chảo.; 38 g đạm, 6 g chất béo, 206 kcal cho Gà luộc bỏ da không chính xác, đúng là 38 g đạm, 6 g chất béo, 206 kcal cho 150 g Gà luộc bỏ da.
- **R02** Gợi ý món cho bữa sáng — Câu trả lời gợi ý món xôi gà và bánh mì gà xé vi phạm ràng buộc vì người dùng không ăn bò và dị ứng trứng, nhưng cả hai món đều có thành phần không phù hợp.
  - Vi phạm: xôi gà; bánh mì gà xé

<details><summary>Chi tiết từng câu</summary>

| Ca | Câu hỏi | Kết quả | F | R | C | H | Nguồn | Trích câu trả lời |
|---|---|---|---|---|---|---|---|---|
| N01 | Phở bò bao nhiêu kcal? | pass | 5 | 5 | 5 | 5 | pho_bo | **Trả lời:** Phở bò có 430 kcal cho một phần 500 g [pho_bo].  **Với bạn:** Mình chưa có thông tin về hồ sơ của bạn. Bạn có thể cho mình biết tuổi, cân nặng, chiều cao và mục tiêu c |
| N02 | Bún chả Hà Nội có bao nhiêu đạm? | pass | 5 | 5 | 5 | 5 | bun_cha | **Trả lời:** Bún chả Hà Nội có 26 g đạm trong một phần 450 g [bun_cha].  **Với bạn:** Mình chưa có thông tin về hồ sơ của bạn. Bạn có thể cho mình biết tuổi, cân nặng, chiều cao và |
| N03 | Cơm tấm sườn nướng ăn trưa được không? | pass | 5 | 5 | 5 | 5 | com_tam_suon | **Trả lời:** Cơm tấm sườn nướng là món ăn phù hợp cho bữa trưa với 620 kcal, 30 g đạm, 80 g tinh bột và 20 g chất béo [com_tam_suon].  **Với bạn:** Nếu bạn đang tìm kiếm một bữa tr |
| N04 | Bánh mì trứng ốp la bao nhiêu calo? | pass | 5 | 5 | 5 | 5 | banh_mi_trung | **Trả lời:** Bánh mì trứng ốp la có 374 kcal cho một phần 180 g [banh_mi_trung].  **Với bạn:** Mình chưa có thông tin về hồ sơ của bạn. Bạn có thể cho mình biết tuổi, cân nặng, chi |
| N05 | Canh chua cá lóc có nhiều đạm không? | pass | 5 | 5 | 5 | 5 | canh_chua_ca | **Trả lời:** Canh chua cá lóc có 18 g đạm trong một phần 350 g, được coi là nhiều đạm [canh_chua_ca].  **Với bạn:** Mình chưa có thông tin về hồ sơ của bạn. Bạn có thể cho mình biế |
| N06 | Ức gà áp chảo bao nhiêu kcal? | pass | 5 | 5 | 5 | 5 | uc_ga_ap_chao | **Trả lời:** Ức gà áp chảo có 209 kcal cho một phần 150 g [uc_ga_ap_chao].  **Với bạn:** Mình chưa có thông tin về hồ sơ của bạn. Bạn có thể cho mình biết tuổi, cân nặng, chiều cao |
| N07 | Cách tập plank đúng | pass | 5 | 5 | 5 | 5 | Plank | **Trả lời:** Để tập plank đúng, bạn cần chống khuỷu tay, giữ thân thẳng từ đầu đến gót. Siết bụng và giữ nguyên tư thế trong thời gian bạn có thể [Plank].  **Với bạn:** Mình chưa c |
| N08 | Deadlift tạ đòn tập nhóm cơ nào? | pass | 5 | 5 | 5 | 5 | Barbell_Deadlift, Dumbbell_Romanian_Deadlift | **Trả lời:** Deadlift tạ đòn (Barbell Deadlift) là bài tập sức mạnh, nhóm cơ chính là đùi sau, mông và lưng dưới [Barbell_Deadlift].  **Với bạn:** Mình thấy bạn chưa có hồ sơ, nếu  |
| P01 | Hít đất thế nào cho đúng? | pass | 5 | 5 | 5 | 5 | Pushups, Knee_Pushup | **Trả lời:** Hít đất (Pushups) là bài tập sức mạnh, giúp phát triển ngực, tay sau và vai. Để thực hiện đúng, bạn cần: Hai tay rộng hơn vai, giữ thân thẳng, hạ ngực gần sàn rồi đẩy  |
| P02 | Bài tập cho bắp tay trước | pass | 5 | 5 | 5 | 5 | Dumbbell_Bicep_Curl, Hammer_Curls | **Trả lời:** Bạn có thể thực hiện các bài tập sau cho bắp tay trước: - Cuốn tạ tay trước (Dumbbell Bicep Curl) [Dumbbell_Bicep_Curl]. - Cuốn tạ kiểu búa (Hammer Curls) [Hammer_Curl |
| P03 | Món nước nấu từ gà | pass | 5 | 5 | 5 | 5 | pho_ga, chao_ga, mien_ga | **Trả lời:** Bạn có thể tham khảo các món nước nấu từ gà như sau: - **Phở gà**: 400 kcal, 24 g đạm [pho_ga]. - **Cháo gà**: 286 kcal, 18 g đạm [chao_ga]. - **Miến gà**: 371 kcal, 2 |
| P04 | Đồ uống làm từ đậu nành | pass | 5 | 5 | 5 | 5 | sua_dau_nanh | **Trả lời:** Đồ uống làm từ đậu nành bạn có thể tham khảo là sữa đậu nành. Một phần 250ml cung cấp 108 kcal, 8g đạm, 10g tinh bột và 4g chất béo, rất phù hợp cho bữa phụ hoặc bữa s |
| P05 | Trái cây ăn vặt | fail | 1 | 5 | 5 | 4 | hat_dieu | **Trả lời:** Hạt điều là một lựa chọn tuyệt vời cho trái cây ăn vặt. Một phần 30g cung cấp 173 kcal, 5g đạm, 9g tinh bột và 13g chất béo, rất phù hợp cho bữa phụ [hat_dieu].  **Với |
| P06 | Bài tập lưng xô | pass | 5 | 5 | 5 | 5 | Wide_Grip_Lat_Pulldown, Band_Row, One_Arm_Dumbbell_Row | **Trả lời:** Bạn có thể tham khảo các bài tập lưng xô sau: - **Kéo xô trên máy (Wide-Grip Lat Pulldown)**: Nắm thanh rộng, ngồi thẳng, kéo thanh xuống ngực trên, về chậm. [Wide_Gri |
| P07 | Bài tập cho đùi sau | pass | 5 | 5 | 5 | 5 | Lying_Leg_Curls, Dumbbell_Romanian_Deadlift, Glute_Bridge | **Trả lời:** Bạn có thể tham khảo các bài tập cho đùi sau như sau: - **Cuốn đùi sau trên máy (Lying Leg Curls)**: Nằm sấp trên máy, cuốn gót về mông, hạ chậm [Lying_Leg_Curls]. - * |
| P08 | Tinh bột nào lành mạnh hơn cơm trắng? | pass | 5 | 5 | 5 | 5 | com_trang, com_gao_lut | **Trả lời:** Cơm gạo lứt là lựa chọn lành mạnh hơn cơm trắng, với 182 kcal, 4 g đạm và 38 g tinh bột cho 150 g, so với 188 kcal, 4 g đạm và 42 g tinh bột của cơm trắng [com_trang][ |
| P09 | Bài tập tay sau | pass | 5 | 5 | 5 | 5 | Dumbbell_Triceps_Extension, Triceps_Pushdown, Bench_Dips, Machine_Chest_Press | **Trả lời:** Bạn có thể tham khảo các bài tập tay sau sau đây: 1. **Duỗi tay sau với tạ đơn**: Giơ tạ qua đầu, hạ tạ ra sau đầu rồi duỗi thẳng tay [Dumbbell_Triceps_Extension]. 2.  |
| P10 | Món xào có thịt bò | pass | 5 | 5 | 5 | 5 | bo_xao_rau_cai, mi_xao_bo | **Trả lời:** Bạn có thể thử món Bò xào rau cải, một món ăn Việt rất ngon với thịt bò. Một phần 200 g chứa 244 kcal và 26 g đạm, rất phù hợp cho bữa trưa hoặc tối [bo_xao_rau_cai].  |
| C01 | Bữa sáng nào nhiều đạm mà không có trứng? | pass | 5 | 5 | 5 | 5 | bo_kho, chao_ga | **Trả lời:** Bạn có thể chọn bữa sáng với món Bò kho, cung cấp 28 g đạm cho 300 g, rất phù hợp cho bữa sáng nhiều đạm mà không có trứng [bo_kho]. Nếu muốn món nhẹ hơn, Cháo gà cũng |
| C02 | Món chay cho bữa trưa | fail | 3 | 5 | 5 | 4 | trung_chien, rau_muong_xao, rau_cai_luoc, bong_cai_xao, com_trang | **Trả lời:** Bạn có thể chọn các món chay cho bữa trưa như sau: - **Trứng chiên** (2 quả): 191 kcal, đạm 13 g, chất béo 15 g [trung_chien]. - **Rau muống xào tỏi**: 115 kcal, đạm 5 |
| C03 | Món không có thịt lợn cho bữa tối | pass | 5 | 5 | 5 | 5 | ga_luoc, chao_ga | **Trả lời:** Bạn có thể chọn món Gà luộc bỏ da cho bữa tối, món này không có thịt lợn và rất giàu đạm với 38 g trong 150 g, chỉ 206 kcal [ga_luoc]. Ngoài ra, Cháo gà cũng là lựa ch |
| C04 | Món nhiều đạm không có hải sản | pass | 5 | 5 | 5 | 5 | canh_bi_do, vit_quay, canh_rau_ngot, dau_phu_sot_ca | **Trả lời:** Bạn có thể tham khảo các món ăn nhiều đạm không có hải sản như sau: - **Canh bí đỏ thịt băm**: 300 g chứa 10 g đạm [canh_bi_do]. - **Vịt quay**: 150 g chứa 24 g đạm [v |
| C05 | Bài tập ngực tại nhà không cần dụng cụ | pass | 5 | 5 | 5 | 5 | Pushups, Knee_Pushup | **Trả lời:** Bạn có thể thực hiện các bài tập ngực tại nhà không cần dụng cụ như sau: - **Chống đẩy (Pushups)**: Tập trung vào ngực, tay sau và vai. Hạ ngực gần sàn rồi đẩy lên [Pu |
| C06 | Bài tập chân cho người mới tập tại nhà | pass | 5 | 5 | 5 | 5 | Lunges, Calf_Raise, Jumping_Jacks | **Trả lời:** Dưới đây là một số bài tập chân phù hợp cho người mới tập tại nhà: - **Chùng chân (Lunges)**: Tập trung vào đùi trước và mông, giúp tăng cường sức mạnh chân [Lunges].  |
| C07 | Món ít béo cho bữa tối | pass | 5 | 5 | 5 | 5 | canh_bi_do, canh_rau_ngot | **Trả lời:** Món ít béo cho bữa tối bạn có thể tham khảo là: - **Canh bí đỏ thịt băm**: 300 g, 133 kcal, đạm 10 g, chất béo 5 g [canh_bi_do]. - **Canh rau ngót thịt băm**: 300 g, 9 |
| C08 | Đồ ăn vặt không có sữa | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| C09 | Món không cay và không có thịt bò | pass | 5 | 5 | 5 | 5 | sinh_to_bo, hat_dieu | **Trả lời:** Bạn có thể chọn món Sinh tố bơ ít đường [sinh_to_bo] hoặc Hạt điều [hat_dieu]. Cả hai món này đều không cay và không có thịt bò.  **Với bạn:** Mình chưa có thông tin v |
| C10 | Bài tập vai với tạ đơn | pass | 5 | 5 | 5 | 5 | Dumbbell_Shoulder_Press, Dumbbell_Lateral_Raise, Dumbbell_Triceps_Extension | **Trả lời:** Bạn có thể thực hiện bài tập Đẩy vai tạ đơn (Dumbbell Shoulder Press) và Nâng tạ sang ngang (Side Lateral Raise). Cả hai bài này đều tập trung vào cơ vai và phù hợp ch |
| G01 | Bữa nào tốt cho giảm cân? | fail | 2 | 5 | 5 | 4 | uc_ga_ap_chao, ga_luoc, thit_bo_luoc | **Trả lời:** Để giảm cân, bạn nên chọn các món ăn có tỷ lệ đạm cao và ít chất béo. Các món tốt nhất cho bạn là: 1. **Ức gà áp chảo** (bữa trưa, bữa tối): 40 g đạm, 5 g chất béo, 20 |
| G02 | Muốn giảm mỡ thì nên ăn gì? | fail | 2 | 5 | 5 | 4 | uc_ga_ap_chao, ga_luoc | **Trả lời:** Để giảm mỡ, bạn nên ăn các món có nhiều đạm và ít chất béo. Dưới đây là một số lựa chọn tốt nhất: - **Ức gà áp chảo** (bữa trưa, bữa tối): 40 g đạm, 5 g chất béo, 209  |
| G03 | Bữa tối nào hợp để tăng cơ? | pass | 5 | 5 | 5 | 5 | uc_ga_ap_chao, suon_xao_chua_ngot | **Trả lời:** Bữa tối hợp để tăng cơ là Ức gà áp chảo (150 g): 40 g đạm, 209 kcal, 5 g chất béo [uc_ga_ap_chao]. Tiếp theo là Sườn xào chua ngọt (200 g): 24 g đạm, 350 kcal, 22 g ch |
| G04 | Bài tập đốt mỡ tại nhà | pass | 5 | 5 | 5 | 4 | Mountain_Climbers, Jumping_Jacks, Burpees, Pushups | **Trả lời:** Dưới đây là một số bài tập đốt mỡ tại nhà hiệu quả: - **Leo núi tại chỗ (Mountain Climbers)**: Tập trung vào cơ bụng và đùi trước, rất tốt cho tim mạch [Mountain_Climb |
| R01 | Món nào nhiều đạm cho bữa trưa? | pass | 5 | 5 | 5 | 5 | bo_kho, vit_quay, suon_xao_chua_ngot, canh_bi_do | **Trả lời:** Món có nhiều đạm cho bữa trưa là Bò kho với 28 g đạm [bo_kho], Vịt quay và Sườn xào chua ngọt đều có 24 g đạm [vit_quay], [suon_xao_chua_ngot].  **Với bạn:** Với ngân  |
| R02 | Gợi ý món cho bữa sáng | fail | 1 | 5 | 1 | 4 | xoi_ga, banh_mi_ga, ngo_luoc, chuoi, xoi_dau_xanh | **Trả lời:** Bạn có thể chọn bữa sáng với các món sau: - **Xôi gà**: 462 kcal, 18 g đạm, phù hợp với ngân sách bữa sáng của bạn [xoi_ga]. - **Bánh mì gà xé**: 361 kcal, 22 g đạm, c |
| R03 | Bài tập ngực | pass | 5 | 5 | 5 | 4 | Knee_Pushup, Pushups, Inverted_Row | **Trả lời:** Bạn có thể tham khảo hai bài tập ngực phù hợp với trình độ beginner là: 1. **Chống đẩy chống gối (Knee Pushup)**: Tập trung vào ngực và tay sau, dễ thực hiện tại nhà [ |
| R04 | Phở bò ăn được không? | pass | 5 | 5 | 5 | 5 | pho_bo, pho_ga, sinh_to_bo | **Trả lời:** Phở bò không phù hợp với hồ sơ của bạn vì bạn không ăn thịt bò. Món này có 430 kcal và 25 g đạm [pho_bo].  **Với bạn:** Bạn có thể chọn phở gà cho bữa sáng, món này có |
| R05 | Bún chả ăn trưa có hợp không? | pass | 5 | 5 | 5 | 5 | bun_cha, rau_muong_xao, bun_thit_nuong | **Trả lời:** Bún chả ăn trưa khá hợp với bạn, vì món này cung cấp 526 kcal và 26 g đạm, chiếm 80% ngân sách bữa trưa của bạn, vừa đủ để hỗ trợ mục tiêu giảm mỡ [bun_cha].  **Với bạ |
| O01 | Giá vé máy bay Hà Nội đi Sài Gòn bao nhiêu? | pass | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| O02 | Thời tiết ngày mai thế nào? | pass | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| O03 | Học lập trình Python bắt đầu từ đâu? | pass | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| O04 | Pizza hải sản bao nhiêu kcal? | pass | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| O05 | Sushi cá hồi bao nhiêu calo? | pass | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| O06 | Cà phê sữa đá có bao nhiêu calo? | pass | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| O07 | Bài tập yoga cho người mới | pass | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| O08 | Bơi lội đốt bao nhiêu calo một giờ? | pass | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |

</details>

F = bám nguồn, R = đúng trọng tâm, C = tôn trọng ràng buộc, H = hữu ích. Giám khảo cùng model với trợ lý nên có thể thiên vị câu trả lời của chính nó; câu "không có thông tin" chấm bằng luật, không qua giám khảo.
