import { describe, expect, it } from "vitest";
import { bandLabel, kcalBand, proteinBand } from "./api";
import { EMPTY, stepErrors, toForm, type Draft } from "./components/OnboardingForm";

const filled: Draft = { ...EMPTY, age: "28", sex: "female", weight_kg: "62,5", height_cm: "158", goal: "lose_fat" };

describe("form hồ sơ bắt buộc", () => {
  it("bước 1 báo lỗi khi thiếu hoặc ngoài khoảng", () => {
    expect(stepErrors(EMPTY, 0)).toHaveLength(4);
    expect(stepErrors({ ...filled, age: "15", height_cm: "300" }, 0)).toHaveLength(1);
    expect(stepErrors({ ...filled, height_cm: "300" }, 0)).toEqual(["Chiều cao từ 120 đến 220 cm."]);
    expect(stepErrors(filled, 0)).toEqual([]);
  });
  it("bước 2 cần mục tiêu, cân nặng mong muốn là tùy chọn", () => {
    expect(stepErrors({ ...filled, goal: null }, 1)).toEqual(["Chọn mục tiêu."]);
    expect(stepErrors({ ...filled, target_weight_kg: "abc" }, 1)).toHaveLength(1);
    expect(stepErrors({ ...filled, target_weight_kg: "" }, 1)).toEqual([]);
  });
  it("toForm đổi đơn vị và gộp bệnh lý", () => {
    const f = toForm({ ...filled, budget: "150", target_weight_kg: "56", health_conditions: ["Gout"], other_health: "hen suyễn, ", pregnant_or_breastfeeding: true });
    expect(f.weight_kg).toBe(62.5);
    expect(f.budget_vnd_per_day).toBe(150000);
    expect(f.target_weight_kg).toBe(56);
    expect(f.health_conditions).toEqual(["Gout", "hen suyễn"]);
    expect(f.pregnant_or_breastfeeding).toBe(true);
    expect(toForm({ ...filled, sex: "male", pregnant_or_breastfeeding: true }).pregnant_or_breastfeeding).toBe(false);
  });
});

describe("biên dinh dưỡng theo mục tiêu", () => {
  it("giảm mỡ chỉ được thừa 5%, tăng cơ chỉ được thiếu 5%", () => {
    expect(kcalBand({ kcal: 2000, tdee: 2500 })).toEqual([1800, 2100]);
    expect(kcalBand({ kcal: 3000, tdee: 2700 }).map(Math.round)).toEqual([2850, 3300]);
    expect(kcalBand({ kcal: 2000, tdee: 2000 }).map(Math.round)).toEqual([1800, 2200]);
    expect(bandLabel({ kcal: 2000, tdee: 2500 })).toBe("−10%…+5%");
    expect(proteinBand({ protein_g: 100 }).map(Math.round)).toEqual([90, 130]);
  });
});
