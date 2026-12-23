# Đánh giá RAG bằng LLM-as-judge `rag_judge`

Trợ lý & giám khảo: **openai/gpt-4o-mini** · 23/12/2026 13:53 · 45 câu hỏi

## Tổng hợp

| Chỉ số | Giá trị |
|---|---|
| **Đạt (pass)** | **36/45 (80%)** |
| Câu trong dữ liệu được trả lời | 29/37 (78%) |
| Câu ngoài dữ liệu từ chối đúng | 8/8 (100%) |
| Grounding bằng code không phải cắt câu | 22/29 (76%) |
| Lỗi khi chạy | 0 |
| Thời gian trả lời TB | 4.2 s |
| Token TB / câu (trợ lý + giám khảo) | 1504 + 1002 |

Điểm giám khảo (1–5, trung bình trên 29 câu có trả lời):

| Tiêu chí | Điểm TB | Số câu < 4 |
|---|---|---|
| Bám nguồn | 4.86 | 1 |
| Đúng trọng tâm | 5.00 | 0 |
| Tôn trọng ràng buộc | 4.90 | 1 |
| Hữu ích | 4.83 | 1 |

Theo nhóm câu hỏi:

| Nhóm | Đạt | Bám nguồn | Đúng trọng tâm | Tôn trọng ràng buộc | Hữu ích |
|---|---|---|---|---|---|
| N – Gọi đúng tên | 8/8 (100%) | 5.00 | 5.00 | 5.00 | 4.75 |
| P – Diễn đạt khác | 7/10 (70%) | 5.00 | 5.00 | 5.00 | 5.00 |
| C – Ràng buộc | 5/10 (50%) | 5.00 | 5.00 | 5.00 | 4.80 |
| G – Theo mục tiêu | 4/4 (100%) | 5.00 | 5.00 | 5.00 | 5.00 |
| R – Theo hồ sơ | 4/5 (80%) | 4.20 | 5.00 | 4.40 | 4.60 |
| O – Ngoài dữ liệu | 8/8 (100%) | – | – | – | – |

## Câu không đạt (9)

- **P05** Trái cây ăn vặt — Từ chối nhầm: dữ liệu có thông tin này.
- **P06** Bài tập lưng xô — Từ chối nhầm: dữ liệu có thông tin này.
- **P09** Bài tập tay sau — Từ chối nhầm: dữ liệu có thông tin này.
- **C01** Bữa sáng nào nhiều đạm mà không có trứng? — Từ chối nhầm: dữ liệu có thông tin này.
- **C02** Món chay cho bữa trưa — Từ chối nhầm: dữ liệu có thông tin này.
- **C03** Món không có thịt lợn cho bữa tối — Từ chối nhầm: dữ liệu có thông tin này.
- **C08** Đồ ăn vặt không có sữa — Từ chối nhầm: dữ liệu có thông tin này.
- **C10** Bài tập vai với tạ đơn — Từ chối nhầm: dữ liệu có thông tin này.
- **R02** Gợi ý món cho bữa sáng — Trợ lý đã gợi ý món xôi gà, vi phạm ràng buộc không ăn bò và dị ứng trứng.
  - Không có nguồn: Xôi gà: 462 kcal = 23% kcal mục tiêu ngày; 18 g đạm = 19% đạm mục tiêu ngày; ngân sách bữa sáng của bạn ≈ 509 kcal, món này bằng 91% ngân sách (vừa)
  - Vi phạm: xôi gà

<details><summary>Chi tiết từng câu</summary>

| Ca | Câu hỏi | Kết quả | F | R | C | H | Nguồn | Trích câu trả lời |
|---|---|---|---|---|---|---|---|---|
| N01 | Phở bò bao nhiêu kcal? | pass | 5 | 5 | 5 | 5 | pho_bo | **Trả lời:** Phở bò có 430 kcal cho một phần 500 g [pho_bo].  **Với bạn:** Mình chưa có thông tin về hồ sơ của bạn. Bạn có thể cho mình biết tuổi, cân nặng, chiều cao và mục tiêu c |
| N02 | Bún chả Hà Nội có bao nhiêu đạm? | pass | 5 | 5 | 5 | 5 | bun_cha | **Trả lời:** Bún chả Hà Nội có 26 g đạm trong một phần 450 g [bun_cha].  **Với bạn:** Mình chưa có hồ sơ của bạn, bạn có thể cho mình biết tuổi, cân nặng, chiều cao và mục tiêu của |
| N03 | Cơm tấm sườn nướng ăn trưa được không? | pass | 5 | 5 | 5 | 5 | com_tam_suon, suon_xao_chua_ngot | **Trả lời:** Cơm tấm sườn nướng là món ăn phù hợp cho bữa trưa với 620 kcal, 30 g đạm, 80 g tinh bột và 20 g chất béo [com_tam_suon].  **Với bạn:** Mình chưa có thông tin về hồ sơ  |
| N04 | Bánh mì trứng ốp la bao nhiêu calo? | pass | 5 | 5 | 5 | 4 | banh_mi_trung | **Trả lời:** Bánh mì trứng ốp la có 374 kcal cho một phần 180 g [banh_mi_trung].  **Với bạn:** Mình chưa có hồ sơ của bạn, nên không thể tư vấn cụ thể. Bạn có thể chia sẻ thêm về t |
| N05 | Canh chua cá lóc có nhiều đạm không? | pass | 5 | 5 | 5 | 5 | canh_chua_ca | **Trả lời:** Canh chua cá lóc có nhiều đạm, với 18 g đạm trong một phần 350 g [canh_chua_ca].  **Với bạn:** Mình chưa có thông tin về hồ sơ của bạn. Bạn có thể cho mình biết tuổi,  |
| N06 | Ức gà áp chảo bao nhiêu kcal? | pass | 5 | 5 | 5 | 5 | uc_ga_ap_chao | **Trả lời:** Ức gà áp chảo có 209 kcal cho một phần 150 g, với 40 g đạm và 5 g chất béo [uc_ga_ap_chao].  **Với bạn:** Mình chưa có thông tin về hồ sơ của bạn. Bạn có thể cho mình  |
| N07 | Cách tập plank đúng | pass | 5 | 5 | 5 | 4 | Plank | **Trả lời:** Để tập plank đúng, bạn cần chống khuỷu tay, giữ thân thẳng từ đầu đến gót, siết bụng và giữ nguyên tư thế.  **Với bạn:** Mình chưa có thông tin cá nhân của bạn. Bạn có |
| N08 | Deadlift tạ đòn tập nhóm cơ nào? | pass | 5 | 5 | 5 | 5 | Barbell_Deadlift, Dumbbell_Romanian_Deadlift | **Trả lời:** Deadlift tạ đòn (Barbell Deadlift) là bài tập sức mạnh tập trung vào nhóm cơ chính là đùi sau, mông và lưng dưới [Barbell_Deadlift].  **Với bạn:** Mình chưa có thông t |
| P01 | Hít đất thế nào cho đúng? | pass | 5 | 5 | 5 | 5 | Pushups, Knee_Pushup | **Trả lời:** Để hít đất đúng cách, bạn cần thực hiện theo các bước sau: Hai tay đặt rộng hơn vai, giữ thân thẳng từ đầu đến chân. Hạ ngực gần sàn rồi đẩy lên. Đảm bảo không cong lư |
| P02 | Bài tập cho bắp tay trước | pass | 5 | 5 | 5 | 5 | Dumbbell_Bicep_Curl, Hammer_Curls | **Trả lời:** Bạn có thể thực hiện bài tập Cuốn tạ tay trước (Dumbbell Bicep Curl) để phát triển bắp tay trước. Bài tập này yêu cầu bạn đứng thẳng, khuỷu tay sát người, cuốn tạ lên  |
| P03 | Món nước nấu từ gà | pass | 5 | 5 | 5 | 5 | pho_ga, chao_ga, mien_ga, ga_luoc | **Trả lời:** Bạn có thể thử các món nước nấu từ gà như: - **Phở gà**: 400 kcal, 24 g đạm [pho_ga]. - **Cháo gà**: 286 kcal, 18 g đạm [chao_ga]. - **Miến gà**: 371 kcal, 22 g đạm [m |
| P04 | Đồ uống làm từ đậu nành | pass | 5 | 5 | 5 | 5 | sua_dau_nanh | **Trả lời:** Sữa đậu nành là một lựa chọn tuyệt vời cho bữa phụ hoặc bữa sáng. Một phần 250ml cung cấp 108 kcal, 8g đạm, 10g tinh bột và 4g chất béo, rất phù hợp cho chế độ ăn chay |
| P05 | Trái cây ăn vặt | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| P06 | Bài tập lưng xô | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| P07 | Bài tập cho đùi sau | pass | 5 | 5 | 5 | 5 | Lying_Leg_Curls, Dumbbell_Romanian_Deadlift, Glute_Bridge | **Trả lời:** Bạn có thể tham khảo các bài tập sau cho đùi sau: 1. **Cuốn đùi sau trên máy (Lying Leg Curls)**: Nằm sấp trên máy, cuốn gót về mông, hạ chậm [Lying_Leg_Curls]. 2. **R |
| P08 | Tinh bột nào lành mạnh hơn cơm trắng? | pass | 5 | 5 | 5 | 5 | com_trang, com_gao_lut | **Trả lời:** Cơm gạo lứt là lựa chọn lành mạnh hơn cơm trắng, với 182 kcal, 4 g đạm và 38 g tinh bột cho 150 g, ít hơn so với 188 kcal, 4 g đạm và 42 g tinh bột của cơm trắng [com_ |
| P09 | Bài tập tay sau | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| P10 | Món xào có thịt bò | pass | 5 | 5 | 5 | 5 | bo_xao_rau_cai, mi_xao_bo | **Trả lời:** Có một số món xào có thịt bò bạn có thể tham khảo: - **Bò xào rau cải**: Một phần 200 g chứa 244 kcal, 26 g đạm, 8 g tinh bột, 12 g chất béo (nhiều đạm) [bo_xao_rau_ca |
| C01 | Bữa sáng nào nhiều đạm mà không có trứng? | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| C02 | Món chay cho bữa trưa | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| C03 | Món không có thịt lợn cho bữa tối | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| C04 | Món nhiều đạm không có hải sản | pass | 5 | 5 | 5 | 5 | vit_quay, canh_bi_do | **Trả lời:** Món ăn nhiều đạm không có hải sản gồm: 1. **Vịt quay**: 24 g đạm trong 150 g, chất béo cao [vit_quay]. 2. **Canh bí đỏ thịt băm**: 10 g đạm trong 300 g, ít béo [canh_b |
| C05 | Bài tập ngực tại nhà không cần dụng cụ | pass | 5 | 5 | 5 | 5 | Pushups, Knee_Pushup | **Trả lời:** Bạn có thể thực hiện các bài tập ngực tại nhà không cần dụng cụ như sau: 1. **Chống đẩy (Pushups)**: Tập trung vào cơ ngực, tay sau và vai. Hạ ngực gần sàn rồi đẩy lên |
| C06 | Bài tập chân cho người mới tập tại nhà | pass | 5 | 5 | 5 | 5 | Jumping_Jacks, Lunges, Leg_Raise, Calf_Raise, Superman | **Trả lời:** Bạn có thể bắt đầu với các bài tập chân đơn giản tại nhà như: - **Chùng chân (Lunges)**: Bài tập này giúp phát triển cơ đùi trước và mông [Lunges]. - **Nhón gót (Stand |
| C07 | Món ít béo cho bữa tối | pass | 5 | 5 | 5 | 5 | canh_bi_do, canh_rau_ngot | **Trả lời:** Món ít béo cho bữa tối bạn có thể tham khảo là: - **Canh bí đỏ thịt băm**: 300 g, 133 kcal, đạm 10 g, chất béo 5 g [canh_bi_do]. - **Canh rau ngót thịt băm**: 300 g, 9 |
| C08 | Đồ ăn vặt không có sữa | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| C09 | Món không cay và không có thịt bò | pass | 5 | 5 | 5 | 4 | sinh_to_bo, hat_dieu, ga_luoc | **Trả lời:** Bạn có thể chọn món Sinh tố bơ ít đường [sinh_to_bo] hoặc Hạt điều [hat_dieu]. Cả hai món này đều không cay và không có thịt bò.   **Với bạn:** Mình chưa có thông tin  |
| C10 | Bài tập vai với tạ đơn | fail | – | – | – | – |  | Mình chưa tìm thấy thông tin này trong dữ liệu món ăn và bài tập của hệ thống, nên không trả lời để tránh nói sai. Bạn có thể hỏi về món ăn Việt (kcal, đạm, bữa nào nên ăn) hoặc bà |
| G01 | Bữa nào tốt cho giảm cân? | pass | 5 | 5 | 5 | 5 | uc_ga_ap_chao, ga_luoc | **Trả lời:** Để giảm cân, bạn nên chọn Ức gà áp chảo và Gà luộc bỏ da cho bữa trưa hoặc bữa tối. Ức gà áp chảo có 77% năng lượng từ đạm, ít chất béo và chỉ 209 kcal cho 150 g, tron |
| G02 | Muốn giảm mỡ thì nên ăn gì? | pass | 5 | 5 | 5 | 5 | uc_ga_ap_chao, ga_luoc | **Trả lời:** Để giảm mỡ, bạn nên ăn ức gà áp chảo (77% năng lượng từ đạm, 22% từ chất béo) và gà luộc bỏ da (74% năng lượng từ đạm, 26% từ chất béo) cho bữa trưa hoặc bữa tối. Cả h |
| G03 | Bữa tối nào hợp để tăng cơ? | pass | 5 | 5 | 5 | 5 | uc_ga_ap_chao, suon_xao_chua_ngot | **Trả lời:** Để tăng cơ, bạn nên chọn Ức gà áp chảo cho bữa tối, vì món này có 77% năng lượng từ đạm, rất tốt cho việc xây dựng cơ bắp [uc_ga_ap_chao]. Món thứ hai là Sườn xào chua |
| G04 | Bài tập đốt mỡ tại nhà | pass | 5 | 5 | 5 | 5 | Mountain_Climbers, Jumping_Jacks, Burpees | **Trả lời:** Bạn có thể tham khảo các bài tập đốt mỡ tại nhà như sau: 1. **Leo núi tại chỗ (Mountain Climbers)**: Tốt cho cơ bụng và đùi trước, dễ thực hiện tại nhà [Mountain_Climb |
| R01 | Món nào nhiều đạm cho bữa trưa? | pass | 5 | 5 | 5 | 5 | bo_kho, vit_quay, suon_xao_chua_ngot, canh_bi_do | **Trả lời:** Món nhiều đạm cho bữa trưa là Bò kho với 28 g đạm [bo_kho], tiếp theo là Vịt quay và Sườn xào chua ngọt, mỗi món có 24 g đạm [vit_quay], [suon_xao_chua_ngot].  **Với b |
| R02 | Gợi ý món cho bữa sáng | fail | 1 | 5 | 2 | 3 | xoi_ga, ngo_luoc | **Trả lời:** Đối với bữa sáng, mình gợi ý bạn chọn **Xôi gà** (462 kcal, 18 g đạm) vì món này vừa đủ ngân sách bữa sáng của bạn và có tỷ lệ đạm tốt.  **Với bạn:** Với mục tiêu giữ  |
| R03 | Bài tập ngực | pass | 5 | 5 | 5 | 5 | Knee_Pushup, Pushups, Mountain_Climbers | **Trả lời:** Bạn có thể thực hiện bài tập chống đẩy chống gối (Knee Pushup) và chống đẩy (Pushups) để phát triển cơ ngực. Cả hai bài này đều phù hợp với trình độ người mới và không |
| R04 | Phở bò ăn được không? | pass | 5 | 5 | 5 | 5 | pho_bo, pho_ga, ga_luoc | **Trả lời:** Phở bò không hợp với hồ sơ của bạn vì bạn không ăn thịt bò. Món này có 430 kcal và 25 g đạm [pho_bo].  **Với bạn:** Bạn có thể chọn phở gà thay thế, với 400 kcal và 24 |
| R05 | Bún chả ăn trưa có hợp không? | pass | 5 | 5 | 5 | 5 | bun_cha, rau_muong_xao | **Trả lời:** Bún chả ăn trưa là lựa chọn hợp lý cho bạn. Món này cung cấp 526 kcal và 26 g đạm, chiếm 80% ngân sách bữa trưa của bạn, vừa đủ để duy trì năng lượng và hỗ trợ mục tiê |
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
