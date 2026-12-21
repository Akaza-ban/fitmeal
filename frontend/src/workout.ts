// Tiện ích hiển thị lịch tập: số lần, thời gian nghỉ, thời lượng buổi tập, video.
import type { WorkoutItem } from "./api";

export const SECONDS_PER_REP = 3; // nhịp ~3 giây mỗi lần (2 giây hạ, 1 giây lên)
export const BETWEEN_EXERCISES_S = 90; // nghỉ khi chuyển sang bài kế tiếp
export const WARMUP_MIN = 5;

/** 90 → "1 phút 30 giây", 60 → "1 phút", 45 → "45 giây". */
export function fmtDuration(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  if (m === 0) return `${s} giây`;
  return s === 0 ? `${m} phút` : `${m} phút ${s} giây`;
}

/** "3 hiệp × 12 lần" hoặc "3 hiệp × giữ 30 giây". */
export function prescription(it: Pick<WorkoutItem, "sets" | "reps" | "duration_s">): string {
  const per = it.duration_s ? `giữ ${fmtDuration(it.duration_s)}` : `${it.reps ?? 10} lần`;
  return `${it.sets} hiệp × ${per}`;
}

/** Thời gian của một bài: các hiệp + nghỉ giữa các hiệp (không tính nghỉ sau hiệp cuối). */
export function exerciseSeconds(it: Pick<WorkoutItem, "sets" | "reps" | "duration_s" | "rest_s">): number {
  const work = it.duration_s ?? (it.reps ?? 10) * SECONDS_PER_REP;
  return it.sets * work + Math.max(0, it.sets - 1) * it.rest_s;
}

/** Thời lượng ước tính của cả buổi (phút), gồm khởi động và thời gian chuyển bài. */
export function sessionMinutes(items: Pick<WorkoutItem, "sets" | "reps" | "duration_s" | "rest_s">[]): number {
  if (items.length === 0) return 0;
  const sec = items.reduce((t, it) => t + exerciseSeconds(it), 0) + (items.length - 1) * BETWEEN_EXERCISES_S;
  return WARMUP_MIN + Math.round(sec / 60);
}

/** Đường dẫn nhúng YouTube nếu video_url là link YouTube, ngược lại null. */
export function youtubeEmbed(url: string | null | undefined): string | null {
  if (!url) return null;
  const m = url.match(/(?:youtube\.com\/(?:watch\?v=|shorts\/|embed\/)|youtu\.be\/)([\w-]{11})/);
  return m ? `https://www.youtube.com/embed/${m[1]}` : null;
}

/** Khi chưa có video trong dữ liệu: mở trang tìm kiếm YouTube theo tên bài. */
export function videoSearchUrl(nameEn: string): string {
  return `https://www.youtube.com/results?search_query=${encodeURIComponent(`${nameEn} exercise proper form`)}`;
}
