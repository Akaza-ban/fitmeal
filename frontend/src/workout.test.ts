import { describe, expect, it } from "vitest";
import { exerciseSeconds, fmtDuration, prescription, sessionMinutes, videoSearchUrl, youtubeEmbed } from "./workout";

describe("hiển thị lịch tập", () => {
  it("định dạng thời gian nghỉ", () => {
    expect(fmtDuration(90)).toBe("1 phút 30 giây");
    expect(fmtDuration(60)).toBe("1 phút");
    expect(fmtDuration(45)).toBe("45 giây");
  });
  it("số hiệp × số lần / thời gian giữ", () => {
    expect(prescription({ sets: 3, reps: 12, duration_s: null })).toBe("3 hiệp × 12 lần");
    expect(prescription({ sets: 3, reps: null, duration_s: 30 })).toBe("3 hiệp × giữ 30 giây");
  });
  it("thời gian một bài không tính nghỉ sau hiệp cuối", () => {
    // 3 hiệp × 10 lần × 3 giây = 90 giây + 2 lần nghỉ × 60 giây = 210 giây
    expect(exerciseSeconds({ sets: 3, reps: 10, duration_s: null, rest_s: 60 })).toBe(210);
  });
  it("thời lượng buổi = khởi động + các bài + chuyển bài", () => {
    const it2 = { sets: 3, reps: 10, duration_s: null, rest_s: 60 };
    // 5 + (210·2 + 90)/60 = 5 + 8,5 → 14 phút (làm tròn)
    expect(sessionMinutes([it2, it2])).toBe(14);
    expect(sessionMinutes([])).toBe(0);
  });
  it("nhận diện link YouTube để nhúng", () => {
    expect(youtubeEmbed("https://www.youtube.com/watch?v=IODxDxX7oi4")).toBe("https://www.youtube.com/embed/IODxDxX7oi4");
    expect(youtubeEmbed("https://youtu.be/IODxDxX7oi4")).toBe("https://www.youtube.com/embed/IODxDxX7oi4");
    expect(youtubeEmbed("https://example.com/a.mp4")).toBeNull();
    expect(videoSearchUrl("Push Up")).toContain("Push%20Up");
  });
});
