/** The app's main button. Links look like links, and so does LinkButton ("Show in letter"). */
import type { ComponentProps } from "react";

export function Button(props: Omit<ComponentProps<"button">, "className">) {
  return (
    <button
      // A button inside a form submits it unless told otherwise.
      type="button"
      {...props}
      // The transparent border gives the button the same height as a text field beside it.
      // enabled: keeps a disabled button from lifting under the pointer.
      className="inline-flex items-center justify-center gap-2 self-start rounded-xl border border-transparent bg-brand-600 bg-linear-to-b from-brand-600 to-brand-700 px-5 py-2.5 font-semibold text-white shadow-md shadow-brand-600/25 transition duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 enabled:hover:from-brand-700 enabled:hover:to-brand-800 enabled:hover:shadow-lg enabled:hover:shadow-brand-600/30 enabled:active:translate-y-0 disabled:cursor-not-allowed disabled:bg-none disabled:bg-slate-400 disabled:shadow-none motion-safe:enabled:hover:-translate-y-px dark:disabled:bg-slate-600"
    />
  );
}
