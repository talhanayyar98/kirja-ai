/**
 * Backend requests that are cancelled when the component that started them unmounts.
 *
 * Without this, leaving a page mid-request would let the answer arrive later anyway: on
 * the upload page it would still send the user to /letter.
 */
import { useCallback, useEffect, useRef } from "react";

/** A function that starts a request: pass the controller's signal to the api-client call. */
export function useCancelOnUnmount(): () => AbortController {
  const requestRef = useRef<AbortController | null>(null);

  useEffect(() => () => requestRef.current?.abort(), []);

  return useCallback(() => {
    const controller = new AbortController();
    requestRef.current = controller;
    return controller;
  }, []);
}
