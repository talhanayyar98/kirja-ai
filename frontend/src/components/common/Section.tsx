/** A titled card. Every part of the results page is one, so headings and landmarks match. */
import { useId, type ReactNode } from "react";

import { IconTile, type Tone } from "@/components/common/IconTile";
import { SURFACE_STYLE } from "@/components/common/styles";

type SectionProps = {
  title: string;
  icon: ReactNode;
  tone: Tone;
  children: ReactNode;
};

export function Section({ title, icon, tone, children }: SectionProps) {
  const headingId = useId();
  return (
    <section
      aria-labelledby={headingId}
      // Fades in when the page opens; inside a .stagger parent, one card after another.
      className={`flex flex-col gap-4 p-5 sm:p-6 motion-safe:animate-fade-up ${SURFACE_STYLE}`}
    >
      <div className="flex items-center gap-3">
        <IconTile tone={tone}>{icon}</IconTile>
        <h2 id={headingId} className="text-lg font-semibold tracking-tight">
          {title}
        </h2>
      </div>
      {children}
    </section>
  );
}
