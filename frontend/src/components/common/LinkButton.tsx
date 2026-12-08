/** A button styled as a link, for actions that move around the page ("Show in letter"). */
import type { ComponentProps } from "react";

export function LinkButton(props: Omit<ComponentProps<"button">, "className">) {
  return (
    <button
      // A button inside a form submits it unless told otherwise.
      type="button"
      {...props}
      className="self-start text-sm text-blue-700 underline dark:text-blue-400"
    />
  );
}
