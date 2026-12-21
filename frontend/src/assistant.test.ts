import { describe, expect, it } from "vitest";
import { planChanged, toMsg } from "./components/AssistantChat";
import type { AskOut, ChatAction } from "./api";

const base: AskOut = {
  conversation_id: "c1", intent: "knowledge", reply: "Phở bò có 430 kcal [pho_bo].", actions: [], sources: [],
  grounded: true, profile: null, meal_plan_id: null, workout_plan_id: null,
};
const act = (tool: string, status: ChatAction["status"] = "ok"): ChatAction => ({ tool, args: {}, status, message: "" });

describe("toMsg: phản hồi /api/ask → bong bóng chat", () => {
  it("câu trả lời RAG giữ nguồn và nhãn kiểm chứng", () => {
    const m = toMsg({ ...base, sources: [{ id: "pho_bo", kind: "dish", title: "Phở bò", score: 0.9 }] });
    expect(m.sources?.[0].id).toBe("pho_bo");
    expect(m.grounded).toBe(true);
    expect(m.tone).toBeUndefined();
  });
  it("từ chối (y tế, chèn lệnh, lạc đề) → tông cảnh báo", () => {
    for (const intent of ["refuse_medical", "refuse_injection", "off_topic"]) {
      expect(toMsg({ ...base, intent, grounded: null }).tone).toBe("warn");
    }
  });
  it("hồ sơ bị guardrail từ chối → cảnh báo; hồ sơ hợp lệ → xanh", () => {
    const p = (status: "ok" | "refused") => ({ status } as AskOut["profile"]);
    expect(toMsg({ ...base, intent: "profile", profile: p("refused") }).tone).toBe("warn");
    expect(toMsg({ ...base, intent: "profile", profile: p("ok") }).tone).toBe("ok");
  });
  it("lập kế hoạch thành công cả hai phần → xanh", () => {
    const r = { ...base, intent: "plan_create", actions: [act("create_meal_plan"), act("create_workout_plan")] };
    expect(toMsg(r).tone).toBe("ok");
    expect(toMsg({ ...r, actions: [act("create_meal_plan"), act("create_workout_plan", "error")] }).tone).toBeUndefined();
  });
});

describe("planChanged: khi nào bảng kế hoạch phải tải lại", () => {
  it("hỏi kiến thức không làm đổi kế hoạch", () => {
    expect(planChanged({ ...base, actions: [act("search_knowledge")], meal_plan_id: "m1" }, "m1", null)).toBe(false);
  });
  it("có mã kế hoạch mới → tải lại", () => {
    expect(planChanged({ ...base, meal_plan_id: "m2" }, "m1", null)).toBe(true);
  });
  it("công cụ sửa kế hoạch chạy thành công → tải lại", () => {
    expect(planChanged({ ...base, actions: [act("swap_meal")], meal_plan_id: "m1" }, "m1", null)).toBe(true);
  });
});
