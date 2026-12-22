// Lớp gọi API backend, kèm kiểu dữ liệu khớp với Pydantic model.

export type MealType = "breakfast" | "lunch" | "dinner" | "snack";

export interface UserProfile {
  id: number | null;
  raw_text: string;
  age: number | null;
  sex: "male" | "female" | null;
  weight_kg: number | null;
  height_cm: number | null;
  goal: "lose_fat" | "maintain" | "gain_muscle" | null;
  sessions_per_week: number;
  level: "beginner" | "intermediate" | "advanced";
  meals_per_day: number;
  equipment: string[];
  allergens: string[];
  excluded_tags: string[];
  budget_vnd_per_day: number | null;
  status: "ok" | "incomplete" | "refused";
}

export interface NutritionTarget {
  bmr: number;
  tdee: number;
  activity_factor: number;
  kcal: number;
  protein_g: number;
  carb_g: number;
  fat_g: number;
  clamped: boolean;
  notes: string[];
}

/** Biên kcal ngày theo hướng mục tiêu, khớp backend (NutritionTarget.kcal_low / kcal_high):
 *  thâm hụt (giảm mỡ) −10 %…+5 %, dư (tăng cơ) −5 %…+10 %, giữ cân ±10 %. */
export function kcalBand(t: Pick<NutritionTarget, "kcal" | "tdee">): [number, number] {
  return [t.kcal * (t.kcal > t.tdee + 1 ? 0.95 : 0.9), t.kcal * (t.kcal < t.tdee - 1 ? 1.05 : 1.1)];
}

/** Biên đạm ngày: 90 %…130 % mục tiêu (khớp PROTEIN_LOW / PROTEIN_HIGH). */
export function proteinBand(t: Pick<NutritionTarget, "protein_g">): [number, number] {
  return [t.protein_g * 0.9, t.protein_g * 1.3];
}

/** Mô tả ngắn biên kcal, ví dụ "−10%…+5%". */
export function bandLabel(t: Pick<NutritionTarget, "kcal" | "tdee">): string {
  const [lo, hi] = kcalBand(t);
  return `−${Math.round((1 - lo / t.kcal) * 100)}%…+${Math.round((hi / t.kcal - 1) * 100)}%`;
}

export interface ProfileOut {
  profile_id: number;
  status: "ok" | "incomplete" | "refused";
  profile: UserProfile;
  target: NutritionTarget | null;
  refusal: { code: string; reason: string } | null;
  missing_fields: string[];
  question: string | null;
  notes: string[];
  meal_plan_id: string | null;
  workout_plan_id: string | null;
  roadmap?: Roadmap | null;
}

export interface RoadmapPhase { name: string; week_from: number; week_to: number; weight_end_kg: number; focus_nutrition: string; focus_training: string }
export interface Roadmap {
  bmi: number;
  bmi_category: string;
  healthy_weight_min_kg: number;
  healthy_weight_max_kg: number;
  start_weight_kg: number;
  target_weight_kg: number;
  target_from_user: boolean;
  rate_kg_per_week: number;
  weeks: number;
  target_date: string;
  daily_kcal: number;
  daily_protein_g: number;
  sessions_per_week: number;
  water_l: number;
  phases: RoadmapPhase[];
  checkpoints: { week: number; weight_kg: number }[];
  notes: string[];
}

/** Form hồ sơ bắt buộc trước khi hỏi đáp (POST /api/profiles/form, không gọi LLM). */
export interface ProfileForm {
  age: number;
  sex: "male" | "female";
  weight_kg: number;
  height_cm: number;
  goal: "lose_fat" | "maintain" | "gain_muscle";
  target_weight_kg: number | null;
  sessions_per_week: number;
  level: "beginner" | "intermediate" | "advanced";
  meals_per_day: number;
  equipment: string[];
  allergens: string[];
  excluded_tags: string[];
  budget_vnd_per_day: number | null;
  health_conditions: string[];
  pregnant_or_breastfeeding: boolean;
}

export interface Totals { kcal: number; protein_g: number; carb_g: number; fat_g: number; price_vnd: number }
export interface PlanItem { dish_id: string; name: string; servings: number; kcal: number; protein_g: number; carb_g: number; fat_g: number; price_vnd: number }
export interface PlanMeal { meal: MealType; items: PlanItem[]; totals: Totals }
export interface PlanDay { day: number; meals: PlanMeal[]; totals: Totals }
export interface Violation { code: string; severity: "error" | "warning"; day: number | null; meal: MealType | null; message: string }
export interface MealPlan {
  id: string;
  profile_id: number;
  parent_plan_id: string | null;
  version: number;
  mode: string;
  status: "valid" | "scaled" | "invalid";
  days: PlanDay[];
  report: { valid: boolean; violations: Violation[]; repair_rounds: number; fallback_scaled: boolean } | null;
  target: NutritionTarget | null;
  distinct_dishes: number;
  created_at: string | null;
}

export interface WorkoutItem {
  exercise_id: string;
  name_vi: string;
  name_en: string;
  primary_muscles: string[];
  equipment: string;
  instructions_vi: string[];
  image_url: string | null;
  image_urls: string[];
  video_url: string | null;
  sets: number;
  reps: number | null;
  duration_s: number | null;
  rest_s: number;
}
export interface WorkoutSession { session_day: number; focus: string; items: WorkoutItem[] }
export interface WorkoutPlan { id: string; profile_id: number; split_type: string; status: string; sessions: WorkoutSession[]; issues: string[] }

export interface ChatAction { tool: string; args: Record<string, unknown>; status: "ok" | "refused" | "error"; message: string }
export interface ChatOut { conversation_id: string; reply: string; actions: ChatAction[]; meal_plan_id: string | null; workout_plan_id: string | null; grounded: boolean }
export interface SourceOut { id: string; kind: "dish" | "exercise"; title: string; score: number; name_en?: string | null; image_urls?: string[]; video_url?: string | null }
export interface AskOut {
  conversation_id: string;
  intent: string;
  reply: string;
  actions: ChatAction[];
  sources: SourceOut[];
  grounded: boolean | null;
  profile: ProfileOut | null;
  meal_plan_id: string | null;
  workout_plan_id: string | null;
  followups?: string[];
  meal?: MealAnalysis | null;
}
export type MealTypeKey = "breakfast" | "lunch" | "dinner" | "snack";
export interface MealItem {
  detected: string; dish_id: string | null; dish_name: string | null; match: "exact" | "rag" | "none";
  portion: number; confidence: number; kcal: number; protein_g: number; carb_g: number; fat_g: number; allergens: string[];
}
export interface MealAnalysis {
  is_food: boolean; note: string; meal_type: MealTypeKey; items: MealItem[];
  total: { kcal?: number; protein_g?: number; carb_g?: number; fat_g?: number };
  budget_kcal: number | null; budget_protein_g: number | null; pct_budget: number | null; pct_day: number | null;
  pct_protein_budget: number | null; verdict: "low" | "ok" | "high" | null; warnings: string[];
  alternatives: { id: string; name: string; kcal: number; protein_g: number; reason: string }[]; unmatched: string[];
}
export interface ChatMessage { id: number; role: "user" | "assistant"; content: string | null; actions: ChatAction[]; grounded: boolean | null; created_at: string }

export interface LlmCallsOut {
  total_calls: number;
  input_tokens: number;
  output_tokens: number;
  recent: { id: number; step: string; provider: string; model: string; input_tokens: number; output_tokens: number; latency_ms: number; cache_hit: boolean; success: boolean; error: string | null; created_at: string }[];
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Không kết nối được máy chủ. Hãy kiểm tra backend đã chạy (cổng 8000).");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    const msg = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg).join("; ") : `Lỗi ${res.status}`;
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export const api = {
  health: () => req<{ status: string; llm: { provider: string; model: string }; catalog: { dishes: number; exercises: number }; rag?: { embedder: string; store: string; documents: number } }>("GET", "/health"),
  createProfile: (text: string) => req<ProfileOut>("POST", "/profiles", { text }),
  createProfileForm: (form: ProfileForm) => req<ProfileOut>("POST", "/profiles/form", form),
  answerProfile: (id: number, answer: string) => req<ProfileOut>("POST", `/profiles/${id}/answer`, { answer }),
  getProfile: (id: number) => req<ProfileOut>("GET", `/profiles/${id}`),
  createMealPlan: (profile_id: number, note?: string) => req<MealPlan>("POST", "/meal-plans", { profile_id, note }),
  getMealPlan: (id: string) => req<MealPlan>("GET", `/meal-plans/${id}`),
  createWorkoutPlan: (profile_id: number, note?: string) => req<WorkoutPlan>("POST", "/workout-plans", { profile_id, note }),
  getWorkoutPlan: (id: string) => req<WorkoutPlan>("GET", `/workout-plans/${id}`),
  chat: (profile_id: number, message: string, conversation_id?: string | null) =>
    req<ChatOut>("POST", "/chat", { profile_id, message, conversation_id: conversation_id ?? null }),
  ask: (message: string, profile_id?: number | null, conversation_id?: string | null) =>
    req<AskOut>("POST", "/ask", { message, profile_id: profile_id ?? null, conversation_id: conversation_id ?? null }),
  mealPhoto: (body: { image: string; note: string; meal_type: MealTypeKey; hour: number; profile_id: number | null; conversation_id: string | null }) =>
    req<AskOut>("POST", "/meal-photo", body),
  chatHistory: (conversation_id: string) => req<ChatMessage[]>("GET", `/chat/${conversation_id}`),
  llmCalls: (limit = 30) => req<LlmCallsOut>("GET", `/llm-calls?limit=${limit}`),
};

// ---- nhãn tiếng Việt
export const MEAL_VI: Record<MealType, string> = { breakfast: "Bữa sáng", lunch: "Bữa trưa", snack: "Bữa phụ", dinner: "Bữa tối" };
export const DAY_VI = ["", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"];
export const DAY_SHORT = ["", "T2", "T3", "T4", "T5", "T6", "T7", "CN"];
export const GOAL_VI: Record<string, string> = { lose_fat: "Giảm mỡ", maintain: "Giữ cân", gain_muscle: "Tăng cơ" };
export const LEVEL_VI: Record<string, string> = { beginner: "Người mới", intermediate: "Trung bình", advanced: "Nâng cao" };
export const EQUIP_VI: Record<string, string> = { bodyweight: "Tay không", dumbbell: "Tạ đơn", barbell: "Tạ đòn", machine: "Máy", cable: "Cáp", band: "Dây kháng lực", kettlebell: "Tạ ấm" };
export const ALLERGEN_VI: Record<string, string> = { seafood: "Hải sản", shellfish: "Giáp xác/nhuyễn thể", fish: "Cá", peanut: "Lạc", tree_nut: "Hạt cây", egg: "Trứng", milk: "Sữa", soy: "Đậu nành", gluten: "Gluten" };
export const TAG_VI: Record<string, string> = { pork: "Thịt lợn", beef: "Thịt bò", chicken: "Thịt gà", duck: "Thịt vịt", organ: "Nội tạng", vegetarian: "Món chay", fried: "Đồ chiên", low_fat: "Ít béo", spicy: "Đồ cay", noodle: "Món sợi", rice: "Cơm", soup: "Món nước" };
export const MUSCLE_VI: Record<string, string> = {
  abdominals: "cơ bụng", biceps: "tay trước", calves: "bắp chân", chest: "ngực", glutes: "mông", hamstrings: "đùi sau",
  lats: "xô", "lower back": "lưng dưới", "middle back": "lưng giữa", quadriceps: "đùi trước", shoulders: "vai", triceps: "tay sau",
};
export const FIELD_VI: Record<string, string> = { age: "Tuổi", sex: "Giới tính", weight_kg: "Cân nặng", height_cm: "Chiều cao", goal: "Mục tiêu" };
export const SPLIT_VI: Record<string, string> = { full_body: "Toàn thân", upper_lower: "Thân trên / thân dưới", ppl: "Đẩy / kéo / chân", rest: "Nghỉ" };
export const TOOL_VI: Record<string, string> = {
  get_plan_overview: "Xem kế hoạch",
  update_profile: "Cập nhật hồ sơ",
  regenerate_meal_plan: "Lập lại thực đơn",
  swap_meal: "Đổi món",
  regenerate_workout_plan: "Lập lại lịch tập",
  replace_exercise: "Thay bài tập",
  search_knowledge: "Tìm trong dữ liệu (RAG)",
  create_meal_plan: "Lập thực đơn 7 ngày",
  create_workout_plan: "Lập lịch tập",
  analyze_meal_photo: "Phân tích ảnh bữa ăn",
};

export const MEAL_TYPE_VI: Record<MealTypeKey, string> = { breakfast: "Bữa sáng", lunch: "Bữa trưa", dinner: "Bữa tối", snack: "Bữa phụ" };

export const fmt = (x: number) => Math.round(x).toLocaleString("vi-VN");
