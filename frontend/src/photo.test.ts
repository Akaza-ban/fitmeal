import { describe, expect, it } from "vitest";
import { fitSize, guessMeal, splitBold } from "./photo";

describe("photo", () => {
  it("thu nhỏ giữ tỉ lệ, không phóng to", () => {
    expect(fitSize(4000, 3000, 1024)).toEqual({ w: 1024, h: 768 });
    expect(fitSize(600, 800, 1024)).toEqual({ w: 600, h: 800 });
  });
  it("đoán bữa theo giờ giống backend", () => {
    expect([7, 12, 15, 19, 23].map(guessMeal)).toEqual(["breakfast", "lunch", "snack", "dinner", "snack"]);
  });
  it("tách nhãn in đậm", () => {
    expect(splitBold("**Trả lời:** Phở 430 kcal")).toEqual([{ text: "Trả lời:", bold: true }, { text: " Phở 430 kcal", bold: false }]);
    expect(splitBold("a. **Gợi ý:** b").map((x) => x.text)).toEqual(["a.\n", "Gợi ý:", " b"]);
  });
});
