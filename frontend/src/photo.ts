// Tiện ích ảnh bữa ăn: thu nhỏ trước khi gửi (ít token, ít dung lượng), đoán bữa theo giờ, tách chữ in đậm.
import type { MealTypeKey } from "./api";

export const MAX_SIDE = 1024; // ảnh gửi cho LLM thị giác
export const THUMB_SIDE = 320; // ảnh nhỏ lưu trong lịch sử chat (localStorage)

/** Kích thước mới giữ tỉ lệ, cạnh dài nhất không quá max. */
export function fitSize(w: number, h: number, max: number): { w: number; h: number } {
  const k = Math.min(1, max / Math.max(w, h));
  return { w: Math.max(1, Math.round(w * k)), h: Math.max(1, Math.round(h * k)) };
}

/** Cùng mốc giờ với backend (guess_meal). */
export function guessMeal(hour: number): MealTypeKey {
  if (hour >= 4 && hour < 10) return "breakfast";
  if (hour >= 10 && hour < 14) return "lunch";
  if (hour >= 17 && hour < 22) return "dinner";
  return "snack";
}

/** "**Trả lời:** abc" → các đoạn có cờ đậm, để hiển thị nhãn của câu trả lời. */
export function splitBold(text: string): { text: string; bold: boolean }[] {
  // LLM đôi khi viết các nhãn liền một dòng: đưa mỗi nhãn "**Gợi ý:**" về đầu dòng mới
  text = text.replace(/[ \t]+(\*\*[^*\n]{2,30}:\*\*)/g, "\n$1");
  return text.split(/(\*\*[^*]+\*\*)/g).filter(Boolean).map((t) =>
    t.startsWith("**") && t.endsWith("**") && t.length > 4 ? { text: t.slice(2, -2), bold: true } : { text: t, bold: false });
}

async function loadImage(file: File): Promise<HTMLImageElement> {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } finally {
    URL.revokeObjectURL(url);
  }
}

function draw(img: HTMLImageElement, max: number, quality: number): string {
  const { w, h } = fitSize(img.naturalWidth, img.naturalHeight, max);
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  if (!ctx) throw new Error("Trình duyệt không hỗ trợ xử lý ảnh");
  ctx.fillStyle = "#fff"; // ảnh PNG trong suốt → nền trắng khi đổi sang JPEG
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(img, 0, 0, w, h);
  return c.toDataURL("image/jpeg", quality);
}

/** Ảnh người dùng chọn → JPEG để gửi (≤1024 px) và ảnh nhỏ để hiện trong chat. */
export async function prepareImage(file: File): Promise<{ image: string; thumb: string }> {
  if (!file.type.startsWith("image/")) throw new Error("Hãy chọn một tệp ảnh");
  const img = await loadImage(file);
  return { image: draw(img, MAX_SIDE, 0.85), thumb: draw(img, THUMB_SIDE, 0.7) };
}
