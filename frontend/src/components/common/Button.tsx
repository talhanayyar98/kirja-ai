/** The app's main button. Links look like links, and so does LinkButton ("Show in letter"). */
import type { ComponentProps } from "react";

export function Button(props: Omit<ComponentProps<"button">, "className">) {
  return (
    <button
      // A button inside a form submits it unless told otherwise.
      type="button"
      {...props}
      className="self-start rounded bg-blue-700 px-5 py-2 font-medium text-white hover:bg-blue-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 disabled:cursor-not-allowed disabled:bg-neutral-500"
    />
  );
}
