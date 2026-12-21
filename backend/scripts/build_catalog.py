"""Công cụ phát triển: sinh data/dishes.json và data/exercises.json.

Số liệu món ăn là giá trị ƯỚC TÍNH cho 1 khẩu phần thông dụng (verified=False),
cần đối chiếu với Bảng thành phần thực phẩm Việt Nam trước khi dùng thật.
kcal được tính từ macro (4P + 4C + 9F) để luôn nhất quán.

Chạy:  python scripts/build_catalog.py
"""
from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

B, L, D, S = "breakfast", "lunch", "dinner", "snack"

# id, tên, gram/khẩu phần, P, C, F, bữa, dị ứng, tag, giá (VND)
DISHES = [
    # --- món sáng / món nước
    ("pho_bo", "Phở bò", 500, 25, 60, 10, [B, L], [], ["beef", "noodle", "soup"], 50000),
    ("pho_ga", "Phở gà", 500, 24, 58, 8, [B, L], [], ["chicken", "noodle", "soup"], 45000),
    ("bun_bo_hue", "Bún bò Huế", 550, 26, 62, 14, [B, L], ["shellfish"], ["beef", "pork", "noodle", "soup", "spicy"], 50000),
    ("bun_rieu", "Bún riêu cua", 500, 18, 55, 9, [B, L], ["shellfish"], ["noodle", "soup"], 40000),
    ("hu_tieu_nam_vang", "Hủ tiếu Nam Vang", 500, 22, 60, 10, [B, L], ["seafood", "shellfish"], ["pork", "noodle", "soup"], 45000),
    ("mien_ga", "Miến gà", 450, 22, 55, 7, [B, L, D], [], ["chicken", "noodle", "soup", "low_fat"], 40000),
    ("chao_ga", "Cháo gà", 400, 18, 40, 6, [B, D], [], ["chicken", "soup", "low_fat"], 30000),
    ("chao_yen_mach", "Cháo yến mạch sữa", 300, 12, 45, 7, [B], ["milk", "gluten"], ["vegetarian"], 15000),
    ("banh_mi_trung", "Bánh mì trứng ốp la", 180, 14, 48, 14, [B], ["egg", "gluten"], ["fried"], 20000),
    ("banh_mi_thit", "Bánh mì thịt", 200, 18, 50, 16, [B], ["gluten", "egg"], ["pork"], 25000),
    ("banh_mi_ga", "Bánh mì gà xé", 200, 22, 48, 9, [B], ["gluten"], ["chicken"], 25000),
    ("xoi_ga", "Xôi gà", 250, 18, 75, 10, [B], [], ["chicken"], 30000),
    ("xoi_dau_xanh", "Xôi đậu xanh", 200, 9, 70, 6, [B, S], [], ["vegetarian"], 15000),
    ("banh_cuon", "Bánh cuốn chả", 300, 14, 55, 9, [B], [], ["pork"], 35000),
    ("banh_bao", "Bánh bao nhân thịt", 150, 12, 48, 10, [B, S], ["gluten", "egg"], ["pork"], 15000),
    ("trung_luoc", "Trứng gà luộc (2 quả)", 100, 13, 1, 10, [B, S], ["egg"], ["vegetarian"], 8000),
    ("bo_kho", "Bò kho", 300, 28, 12, 14, [B, L, D], [], ["beef", "soup"], 45000),
    # --- cơm, tinh bột ăn kèm
    ("com_trang", "Cơm trắng (1 bát)", 150, 4, 42, 0.5, [L, D], [], ["rice", "vegetarian"], 5000),
    ("com_gao_lut", "Cơm gạo lứt (1 bát)", 150, 4, 38, 1.5, [L, D], [], ["rice", "vegetarian"], 7000),
    ("khoai_lang_luoc", "Khoai lang luộc", 200, 3, 40, 0.3, [S, B, D], [], ["vegetarian", "low_fat"], 10000),
    # --- suất ăn trọn
    ("com_tam_suon", "Cơm tấm sườn nướng", 400, 30, 80, 20, [L, D], [], ["pork", "rice"], 45000),
    ("com_ga_hai_nam", "Cơm gà Hải Nam", 400, 32, 75, 14, [L, D], [], ["chicken", "rice"], 45000),
    ("bun_cha", "Bún chả Hà Nội", 450, 26, 65, 18, [L], [], ["pork", "noodle"], 45000),
    ("bun_thit_nuong", "Bún thịt nướng", 400, 24, 62, 14, [L], ["peanut"], ["pork", "noodle"], 40000),
    ("mi_xao_bo", "Mì xào bò", 350, 26, 65, 18, [L, D], ["gluten", "soy"], ["beef", "noodle", "fried"], 45000),
    ("com_chien_trung", "Cơm chiên trứng", 350, 14, 75, 16, [L, D], ["egg"], ["rice", "fried"], 30000),
    # --- món mặn
    ("thit_kho_trung", "Thịt kho trứng", 180, 22, 6, 22, [L, D], ["egg"], ["pork"], 30000),
    ("ca_kho_to", "Cá kho tộ", 150, 24, 5, 10, [L, D], ["fish"], [], 35000),
    ("ga_luoc", "Gà luộc bỏ da", 150, 38, 0, 6, [L, D], [], ["chicken", "low_fat"], 35000),
    ("uc_ga_ap_chao", "Ức gà áp chảo", 150, 40, 1, 5, [L, D], [], ["chicken", "low_fat"], 30000),
    ("ga_kho_gung", "Gà kho gừng", 180, 30, 5, 12, [L, D], [], ["chicken"], 35000),
    ("bo_xao_rau_cai", "Bò xào rau cải", 200, 26, 8, 12, [L, D], ["soy"], ["beef"], 45000),
    ("thit_bo_luoc", "Bắp bò luộc", 150, 36, 0, 8, [L, D], [], ["beef", "low_fat"], 50000),
    ("suon_xao_chua_ngot", "Sườn xào chua ngọt", 200, 24, 14, 22, [L, D], [], ["pork", "fried"], 40000),
    ("thit_lon_luoc", "Thịt lợn nạc luộc", 150, 32, 0, 9, [L, D], [], ["pork", "low_fat"], 30000),
    ("nem_ran", "Nem rán (3 chiếc)", 120, 10, 20, 14, [L, D], [], ["pork", "fried"], 25000),
    ("vit_quay", "Vịt quay", 150, 24, 2, 28, [L, D], [], ["duck", "fried"], 50000),
    ("tom_rang", "Tôm rang thịt", 150, 26, 4, 9, [L, D], ["shellfish", "seafood"], ["pork"], 50000),
    ("muc_xao", "Mực xào cần tỏi", 180, 24, 8, 8, [L, D], ["seafood", "shellfish"], [], 55000),
    ("ca_hoi_ap_chao", "Cá hồi áp chảo", 150, 32, 0, 18, [L, D], ["fish", "seafood"], [], 90000),
    ("ca_thu_sot_ca", "Cá thu sốt cà chua", 150, 26, 6, 12, [L, D], ["fish", "seafood"], [], 45000),
    ("dau_phu_sot_ca", "Đậu phụ sốt cà chua", 200, 14, 8, 11, [L, D], ["soy"], ["vegetarian"], 15000),
    ("dau_phu_nhoi_thit", "Đậu phụ nhồi thịt", 200, 20, 6, 14, [L, D], ["soy"], ["pork"], 25000),
    ("dau_hu_kho_nam", "Đậu hũ kho nấm", 200, 13, 9, 9, [L, D], ["soy"], ["vegetarian"], 20000),
    ("trung_chien", "Trứng chiên (2 quả)", 110, 13, 1, 15, [B, L, D], ["egg"], ["vegetarian", "fried"], 10000),
    # --- canh, rau
    ("canh_chua_ca", "Canh chua cá lóc", 350, 18, 10, 4, [L, D], ["fish"], ["soup", "low_fat"], 35000),
    ("canh_bi_do", "Canh bí đỏ thịt băm", 300, 10, 12, 5, [L, D], [], ["pork", "soup", "low_fat"], 15000),
    ("canh_rau_ngot", "Canh rau ngót thịt băm", 300, 9, 5, 4, [L, D], [], ["pork", "soup", "low_fat"], 12000),
    ("canh_dau_phu_ca_chua", "Canh đậu phụ cà chua", 300, 8, 7, 5, [L, D], ["soy"], ["vegetarian", "soup", "low_fat"], 12000),
    ("rau_muong_xao", "Rau muống xào tỏi", 200, 5, 8, 7, [L, D], [], ["vegetarian"], 15000),
    ("rau_cai_luoc", "Rau cải luộc", 200, 3, 6, 0.5, [L, D], [], ["vegetarian", "low_fat"], 8000),
    ("bong_cai_xao", "Súp lơ xanh xào", 200, 6, 12, 6, [L, D], [], ["vegetarian"], 18000),
    ("nom_dua_chuot", "Nộm dưa chuột cà rốt", 150, 2, 10, 3, [L, D], ["peanut"], ["vegetarian"], 15000),
    # --- bữa phụ
    ("chuoi", "Chuối (1 quả)", 120, 1.3, 27, 0.4, [S, B], [], ["vegetarian", "low_fat"], 4000),
    ("tao", "Táo (1 quả)", 180, 0.5, 25, 0.3, [S], [], ["vegetarian", "low_fat"], 10000),
    ("dua_hau", "Dưa hấu (1 đĩa)", 300, 1.8, 23, 0.5, [S], [], ["vegetarian", "low_fat"], 10000),
    ("sua_chua", "Sữa chua không đường", 100, 4, 5, 3, [S], ["milk"], ["vegetarian"], 7000),
    ("sua_tuoi", "Sữa tươi không đường (250ml)", 250, 8, 12, 8, [S, B], ["milk"], ["vegetarian"], 10000),
    ("sua_dau_nanh", "Sữa đậu nành (250ml)", 250, 8, 10, 4, [S, B], ["soy"], ["vegetarian"], 8000),
    ("hat_dieu", "Hạt điều (30g)", 30, 5, 9, 13, [S], ["tree_nut"], ["vegetarian"], 12000),
    ("lac_rang", "Lạc rang (30g)", 30, 7, 5, 14, [S], ["peanut"], ["vegetarian"], 5000),
    ("whey", "Whey protein pha nước (1 muỗng)", 30, 24, 3, 1.5, [S], ["milk"], [], 20000),
    ("ngo_luoc", "Ngô luộc (1 bắp)", 200, 6, 38, 2.5, [S, B], [], ["vegetarian", "low_fat"], 10000),
    ("che_dau_den", "Chè đậu đen", 250, 8, 55, 2, [S], [], ["vegetarian"], 15000),
    ("sinh_to_bo", "Sinh tố bơ ít đường", 300, 4, 30, 15, [S], ["milk"], ["vegetarian"], 25000),
    ("banh_mi_den_trung", "Bánh mì đen + 1 trứng luộc", 120, 11, 28, 7, [S, B], ["gluten", "egg"], ["vegetarian"], 12000),
]

BW, DB, BB, MC, CB, BD, KB = "bodyweight", "dumbbell", "barbell", "machine", "cable", "band", "kettlebell"
BEG, INT = "beginner", "intermediate"

# id, tên tiếng Anh, tên tiếng Việt, nhóm cơ, dụng cụ, trình độ, loại, hướng dẫn
EXERCISES = [
    ("Bodyweight_Squat", "Bodyweight Squat", "Squat tay không", ["quadriceps", "glutes"], BW, BEG, "strength",
     ["Đứng rộng bằng vai, hạ hông như ngồi ghế.", "Giữ lưng thẳng, gót chân bám sàn, đứng lên."]),
    ("Lunges", "Lunges", "Chùng chân", ["quadriceps", "glutes"], BW, BEG, "strength",
     ["Bước một chân lên trước, hạ gối sau gần chạm sàn.", "Đẩy chân trước để về tư thế đứng, đổi chân."]),
    ("Glute_Bridge", "Glute Bridge", "Cầu mông", ["glutes", "hamstrings"], BW, BEG, "strength",
     ["Nằm ngửa, co gối, bàn chân đặt sàn.", "Đẩy hông lên cao, siết mông, hạ chậm."]),
    ("Wall_Sit", "Wall Sit", "Ngồi tựa tường", ["quadriceps"], BW, BEG, "strength",
     ["Tựa lưng vào tường, hạ người đến khi đùi song song sàn.", "Giữ nguyên tư thế."]),
    ("Calf_Raise", "Standing Calf Raises", "Nhón gót", ["calves"], BW, BEG, "strength",
     ["Đứng thẳng, nhón gót lên cao nhất.", "Hạ chậm gót xuống."]),
    ("Bulgarian_Split_Squat", "Bulgarian Split Squat", "Squat Bulgaria", ["quadriceps", "glutes"], BW, INT, "strength",
     ["Gác mu bàn chân sau lên ghế.", "Hạ người bằng chân trước, giữ thân thẳng."]),
    ("Pushups", "Pushups", "Chống đẩy", ["chest", "triceps", "shoulders"], BW, BEG, "strength",
     ["Hai tay rộng hơn vai, thân thẳng.", "Hạ ngực gần sàn rồi đẩy lên."]),
    ("Knee_Pushup", "Knee Pushup", "Chống đẩy chống gối", ["chest", "triceps"], BW, BEG, "strength",
     ["Chống gối xuống sàn, thân thẳng từ gối tới vai.", "Hạ ngực rồi đẩy lên."]),
    ("Pike_Pushup", "Pike Pushup", "Chống đẩy chữ V ngược", ["shoulders", "triceps"], BW, INT, "strength",
     ["Đẩy hông cao thành chữ V ngược.", "Gập khuỷu tay, hạ đầu về phía sàn rồi đẩy lên."]),
    ("Bench_Dips", "Bench Dips", "Dips trên ghế", ["triceps"], BW, BEG, "strength",
     ["Chống hai tay ra sau lên mép ghế.", "Hạ người bằng cách gập khuỷu, đẩy lên."]),
    ("Pullups", "Pullups", "Kéo xà đơn", ["lats", "biceps"], BW, INT, "strength",
     ["Treo người trên xà, tay rộng hơn vai.", "Kéo cằm qua xà, hạ chậm."]),
    ("Inverted_Row", "Inverted Row", "Kéo người dưới bàn", ["middle back", "lats", "biceps"], BW, BEG, "strength",
     ["Nằm dưới mép bàn chắc chắn, nắm mép bàn.", "Kéo ngực lên sát mép bàn, hạ chậm."]),
    ("Superman", "Superman", "Siêu nhân", ["lower back"], BW, BEG, "strength",
     ["Nằm sấp, duỗi thẳng tay chân.", "Nâng tay và chân khỏi sàn, giữ 2 giây, hạ xuống."]),
    ("Plank", "Plank", "Plank", ["abdominals"], BW, BEG, "strength",
     ["Chống khuỷu tay, thân thẳng từ đầu đến gót.", "Siết bụng, giữ nguyên."]),
    ("Side_Plank", "Side Plank", "Plank nghiêng", ["abdominals"], BW, BEG, "strength",
     ["Nằm nghiêng, chống một khuỷu tay.", "Nâng hông thành đường thẳng, giữ nguyên."]),
    ("Crunches", "Crunches", "Gập bụng", ["abdominals"], BW, BEG, "strength",
     ["Nằm ngửa, co gối.", "Cuộn vai lên khỏi sàn, siết bụng, hạ chậm."]),
    ("Leg_Raise", "Flat Bench Lying Leg Raise", "Nâng chân nằm", ["abdominals"], BW, BEG, "strength",
     ["Nằm ngửa, hai chân duỗi thẳng.", "Nâng chân lên vuông góc rồi hạ chậm, không chạm sàn."]),
    ("Mountain_Climbers", "Mountain Climbers", "Leo núi tại chỗ", ["abdominals", "quadriceps"], BW, BEG, "cardio",
     ["Ở tư thế chống đẩy.", "Lần lượt kéo gối về phía ngực thật nhanh."]),
    ("Jumping_Jacks", "Jumping Jacks", "Bật nhảy dang tay chân", ["quadriceps", "calves"], BW, BEG, "cardio",
     ["Bật nhảy dang chân, vỗ tay trên đầu.", "Bật về tư thế đầu, lặp lại nhịp nhàng."]),
    ("Burpees", "Burpees", "Burpee", ["quadriceps", "chest"], BW, INT, "cardio",
     ["Ngồi xuống, bật chân ra sau thành tư thế chống đẩy.", "Thu chân về, bật nhảy lên."]),
    ("Goblet_Squat", "Goblet Squat", "Squat ôm tạ đơn", ["quadriceps", "glutes"], DB, BEG, "strength",
     ["Ôm một tạ đơn trước ngực.", "Squat sâu, giữ lưng thẳng, đứng lên."]),
    ("Dumbbell_Lunges", "Dumbbell Lunges", "Chùng chân cầm tạ đơn", ["quadriceps", "glutes"], DB, BEG, "strength",
     ["Hai tay cầm tạ đơn thả dọc người.", "Bước lên, hạ gối sau, đẩy về."]),
    ("Dumbbell_Romanian_Deadlift", "Romanian Deadlift With Dumbbells", "Romanian deadlift tạ đơn",
     ["hamstrings", "glutes", "lower back"], DB, BEG, "strength",
     ["Cầm tạ trước đùi, gối hơi chùng.", "Đẩy hông ra sau, hạ tạ dọc chân, giữ lưng thẳng, đứng lên."]),
    ("Dumbbell_Bench_Press", "Dumbbell Bench Press", "Đẩy ngực tạ đơn", ["chest", "triceps"], DB, BEG, "strength",
     ["Nằm trên ghế, tạ ngang ngực.", "Đẩy tạ thẳng lên, hạ chậm."]),
    ("Dumbbell_Floor_Press", "Dumbbell Floor Press", "Đẩy ngực tạ đơn trên sàn", ["chest", "triceps"], DB, BEG, "strength",
     ["Nằm trên sàn, khuỷu tay chạm sàn.", "Đẩy tạ thẳng lên, hạ chậm."]),
    ("Dumbbell_Shoulder_Press", "Dumbbell Shoulder Press", "Đẩy vai tạ đơn", ["shoulders", "triceps"], DB, BEG, "strength",
     ["Ngồi thẳng, tạ ngang vai.", "Đẩy tạ qua đầu, hạ chậm về ngang vai."]),
    ("Dumbbell_Lateral_Raise", "Side Lateral Raise", "Nâng tạ sang ngang", ["shoulders"], DB, BEG, "strength",
     ["Đứng thẳng, tạ hai bên.", "Nâng tạ sang ngang tới vai, hạ chậm."]),
    ("One_Arm_Dumbbell_Row", "One-Arm Dumbbell Row", "Kéo tạ đơn một tay", ["lats", "middle back", "biceps"], DB, BEG, "strength",
     ["Chống một tay và gối lên ghế.", "Kéo tạ về hông, siết lưng, hạ chậm."]),
    ("Dumbbell_Bicep_Curl", "Dumbbell Bicep Curl", "Cuốn tạ tay trước", ["biceps"], DB, BEG, "strength",
     ["Đứng thẳng, khuỷu tay sát người.", "Cuốn tạ lên vai, hạ chậm."]),
    ("Hammer_Curls", "Hammer Curls", "Cuốn tạ kiểu búa", ["biceps"], DB, BEG, "strength",
     ["Cầm tạ lòng bàn tay hướng vào nhau.", "Cuốn tạ lên, hạ chậm."]),
    ("Dumbbell_Triceps_Extension", "Dumbbell One-Arm Triceps Extension", "Duỗi tay sau với tạ đơn", ["triceps"], DB, BEG, "strength",
     ["Giơ tạ qua đầu, khuỷu tay hướng lên.", "Hạ tạ ra sau đầu rồi duỗi thẳng tay."]),
    ("Dumbbell_Calf_Raise", "Dumbbell Calf Raise", "Nhón gót cầm tạ", ["calves"], DB, BEG, "strength",
     ["Cầm tạ hai bên.", "Nhón gót lên cao, hạ chậm."]),
    ("Dumbbell_Flyes", "Dumbbell Flyes", "Ép ngực tạ đơn", ["chest"], DB, INT, "strength",
     ["Nằm trên ghế, tay mở rộng, khuỷu hơi cong.", "Khép tạ lên trên ngực, mở ra chậm."]),
    ("Barbell_Squat", "Barbell Squat", "Squat tạ đòn", ["quadriceps", "glutes"], BB, INT, "strength",
     ["Đặt tạ trên vai sau.", "Squat tới đùi song song sàn, đứng lên."]),
    ("Barbell_Deadlift", "Barbell Deadlift", "Deadlift tạ đòn", ["hamstrings", "glutes", "lower back"], BB, INT, "strength",
     ["Đứng sát tạ, nắm tạ, lưng thẳng.", "Đẩy chân đứng lên, hạ tạ có kiểm soát."]),
    ("Barbell_Bench_Press", "Barbell Bench Press", "Đẩy ngực tạ đòn", ["chest", "triceps"], BB, INT, "strength",
     ["Nằm trên ghế, nắm tạ rộng hơn vai.", "Hạ tạ chạm ngực, đẩy lên."]),
    ("Bent_Over_Barbell_Row", "Bent Over Barbell Row", "Kéo tạ đòn gập người", ["middle back", "lats"], BB, INT, "strength",
     ["Gập người khoảng 45 độ, lưng thẳng.", "Kéo tạ về bụng, hạ chậm."]),
    ("Overhead_Press", "Standing Military Press", "Đẩy tạ đòn qua đầu", ["shoulders", "triceps"], BB, INT, "strength",
     ["Đứng thẳng, tạ ngang ngực trên.", "Đẩy tạ qua đầu, hạ về ngực."]),
    ("Barbell_Curl", "Barbell Curl", "Cuốn tạ đòn", ["biceps"], BB, BEG, "strength",
     ["Cầm tạ đòn, khuỷu sát người.", "Cuốn tạ lên ngực, hạ chậm."]),
    ("Leg_Press", "Leg Press", "Đạp đùi trên máy", ["quadriceps", "glutes"], MC, BEG, "strength",
     ["Ngồi máy, bàn chân rộng bằng vai.", "Hạ bàn đạp tới gối 90 độ, đạp lên."]),
    ("Lying_Leg_Curls", "Lying Leg Curls", "Cuốn đùi sau trên máy", ["hamstrings"], MC, BEG, "strength",
     ["Nằm sấp trên máy.", "Cuốn gót về mông, hạ chậm."]),
    ("Leg_Extensions", "Leg Extensions", "Duỗi đùi trước trên máy", ["quadriceps"], MC, BEG, "strength",
     ["Ngồi máy, cổ chân dưới đệm.", "Duỗi thẳng chân, hạ chậm."]),
    ("Machine_Chest_Press", "Machine Bench Press", "Đẩy ngực trên máy", ["chest", "triceps"], MC, BEG, "strength",
     ["Ngồi thẳng, tay cầm ngang ngực.", "Đẩy ra trước, về chậm."]),
    ("Wide_Grip_Lat_Pulldown", "Wide-Grip Lat Pulldown", "Kéo xô trên máy", ["lats", "biceps"], CB, BEG, "strength",
     ["Nắm thanh rộng, ngồi thẳng.", "Kéo thanh xuống ngực trên, về chậm."]),
    ("Seated_Cable_Rows", "Seated Cable Rows", "Kéo cáp ngồi", ["middle back", "lats"], CB, BEG, "strength",
     ["Ngồi thẳng, nắm tay cầm.", "Kéo về bụng, siết lưng, về chậm."]),
    ("Triceps_Pushdown", "Triceps Pushdown", "Ép cáp tay sau", ["triceps"], CB, BEG, "strength",
     ["Đứng trước máy cáp, khuỷu sát người.", "Ép thanh xuống tới duỗi thẳng tay, về chậm."]),
    ("Band_Pull_Apart", "Band Pull Apart", "Kéo dây kháng lực sang ngang", ["shoulders", "middle back"], BD, BEG, "strength",
     ["Cầm dây trước ngực, tay thẳng.", "Kéo dây sang hai bên, về chậm."]),
    ("Band_Row", "Band Seated Row", "Kéo dây kháng lực", ["middle back", "lats"], BD, BEG, "strength",
     ["Ngồi, quấn dây qua bàn chân.", "Kéo dây về bụng, siết lưng."]),
    ("Band_Squat", "Band Squat", "Squat với dây kháng lực", ["quadriceps", "glutes"], BD, BEG, "strength",
     ["Đứng lên dây, cầm hai đầu dây ngang vai.", "Squat xuống rồi đứng lên."]),
    ("Kettlebell_Swing", "One-Arm Kettlebell Swings", "Swing tạ ấm", ["glutes", "hamstrings"], KB, INT, "strength",
     ["Đứng rộng hơn vai, hai tay cầm tạ ấm.", "Bật hông đưa tạ lên ngang ngực, để tạ rơi về giữa hai chân."]),
    ("Kettlebell_Goblet_Squat", "Kettlebell Goblet Squat", "Squat ôm tạ ấm", ["quadriceps", "glutes"], KB, BEG, "strength",
     ["Ôm tạ ấm trước ngực.", "Squat sâu, giữ lưng thẳng, đứng lên."]),
]


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    dishes = []
    seen = set()
    for did, name, g, p, c, f, meals, allergens, tags, price in DISHES:
        assert did not in seen, did
        seen.add(did)
        dishes.append({
            "id": did, "name": name, "serving_g": g,
            "kcal": round(4 * p + 4 * c + 9 * f),
            "protein_g": p, "carb_g": c, "fat_g": f,
            "meal_types": meals, "allergens": allergens, "tags": tags,
            "price_vnd": price, "source": "uoc_tinh", "verified": False,
        })
    exercises = []
    for eid, en, vi, muscles, eq, lvl, cat, instr in EXERCISES:
        assert eid not in seen, eid
        seen.add(eid)
        exercises.append({
            "id": eid, "name_en": en, "name_vi": vi, "primary_muscles": muscles,
            "equipment": eq, "level": lvl, "category": cat, "instructions_vi": instr,
            "image_url": f"https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/exercises/{eid}/0.jpg",
        })
    (DATA / "dishes.json").write_text(json.dumps(dishes, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "exercises.json").write_text(json.dumps(exercises, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(dishes)} món, {len(exercises)} bài tập")


if __name__ == "__main__":
    main()
