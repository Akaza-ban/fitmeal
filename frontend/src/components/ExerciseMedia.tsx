// Ảnh minh họa bài tập: tư thế bắt đầu → kết thúc, chạy luân phiên như ảnh động.
import { useEffect, useState } from "react";
import { Dumbbell, PlayCircle } from "lucide-react";
import { videoSearchUrl } from "../workout";
import { cx } from "./ui";

export function ExerciseMedia({ frames, alt, big }: { frames: string[]; alt: string; big?: boolean }) {
  const [frame, setFrame] = useState(0);
  const [broken, setBroken] = useState(false);
  useEffect(() => {
    if (frames.length < 2) return;
    const t = setInterval(() => setFrame((f) => (f + 1) % frames.length), 900);
    return () => clearInterval(t);
  }, [frames.length]);
  if (!frames.length || broken) {
    return (
      <div className="grid h-full w-full place-items-center text-slate-400">
        <div className="flex flex-col items-center gap-1">
          <Dumbbell className={big ? "h-10 w-10" : "h-6 w-6"} />
          {big && <span className="text-xs">Chưa có ảnh minh họa</span>}
        </div>
      </div>
    );
  }
  return (
    <div className="relative h-full w-full">
      {frames.map((src, i) => (
        <img key={src} src={src} alt={`${alt} – tư thế ${i + 1}`} loading="lazy" onError={() => setBroken(true)}
          className={cx("absolute inset-0 h-full w-full object-cover transition-opacity duration-300", i === frame ? "opacity-100" : "opacity-0")} />
      ))}
      {frames.length > 1 && (
        <span className="absolute bottom-1 right-1 rounded bg-slate-900/60 px-1 text-[10px] text-white">{frame === 0 ? "bắt đầu" : "kết thúc"}</span>
      )}
    </div>
  );
}

/** Link video: video riêng của bài nếu có, ngược lại tìm trên YouTube theo tên tiếng Anh. */
export function VideoLink({ videoUrl, nameEn, className }: { videoUrl: string | null | undefined; nameEn: string; className?: string }) {
  return (
    <a href={videoUrl || videoSearchUrl(nameEn)} target="_blank" rel="noreferrer"
      className={cx("inline-flex items-center gap-1 text-rose-600 hover:underline", className)}>
      <PlayCircle className="h-3.5 w-3.5" /> {videoUrl ? "Xem video" : "Tìm video trên YouTube"}
    </a>
  );
}
