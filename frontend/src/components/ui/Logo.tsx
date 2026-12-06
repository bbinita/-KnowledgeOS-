import { cn } from "@/lib/utils";

export function Logo({ className, wordmark = true }: { className?: string; wordmark?: boolean }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <svg viewBox="0 0 64 64" className="h-8 w-8 shrink-0" aria-hidden>
        <defs>
          <linearGradient id="knowledgeos-mark" x1="8" y1="8" x2="56" y2="56" gradientUnits="userSpaceOnUse">
            <stop stopColor="#6366F1" />
            <stop offset="1" stopColor="#8B5CF6" />
          </linearGradient>
        </defs>
        <rect width="64" height="64" rx="16" fill="url(#knowledgeos-mark)" />
        <path d="M20 20h13a7 7 0 0 1 7 7v21H27a7 7 0 0 1-7-7V20Z" fill="white" fillOpacity="0.92" />
        <path d="M44 24v24H31a5 5 0 0 1-5-5V24h18Z" fill="white" fillOpacity="0.5" />
        <path d="M45 13l1.6 4.4L51 19l-4.4 1.6L45 25l-1.6-4.4L39 19l4.4-1.6L45 13Z" fill="white" />
      </svg>
      {wordmark ? (
        <span className="text-[15px] font-semibold tracking-tight">
          Knowledge<span className="text-primary">OS</span>
        </span>
      ) : null}
    </div>
  );
}
