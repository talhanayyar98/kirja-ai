/** A button styled as a link, for actions that move around the page ("Show in letter"). */
import type { ComponentProps } from "react";

import { FOCUS_STYLE, LINK_STYLE } from "@/components/common/styles";

export function LinkButton(props: Omit<ComponentProps<"button">, "className">) {
  return (
    <button
      // A button inside a form submits it unless told otherwise.
      type="button"
      {...props}
      className={`inline-flex items-center gap-1.5 self-start rounded text-sm ${FOCUS_STYLE} ${LINK_STYLE}`}
    />
  );
}
