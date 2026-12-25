/** Three dots while the answer is on its way. Hidden from screen readers: the button says it. */
import { LogoMark } from "@/components/common/Logo";

export function TypingIndicator() {
  return (
    <div aria-hidden="true" className="flex items-center gap-3">
      <LogoMark className="size-8" />
      <span className="flex gap-1.5 rounded-2xl rounded-tl-md bg-slate-100 px-4 py-3.5 dark:bg-slate-800">
        <span className="size-1.5 rounded-full bg-slate-500 motion-safe:animate-typing" />
        <span className="size-1.5 rounded-full bg-slate-500 motion-safe:animate-typing motion-safe:[animation-delay:150ms]" />
        <span className="size-1.5 rounded-full bg-slate-500 motion-safe:animate-typing motion-safe:[animation-delay:300ms]" />
      </span>
    </div>
  );
}
