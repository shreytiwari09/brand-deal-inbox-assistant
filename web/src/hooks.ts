import { useEffect, useState, useSyncExternalStore } from "react";

function read(): string {
  const hash = window.location.hash.replace(/^#\/?/, "");
  try {
    return decodeURIComponent(hash);
  } catch {
    return hash; // a mangled address matches nothing, like any unknown one
  }
}

/** The part of the address after "#": a screen, a section of the emails, a deal id, or nothing for the start. */
export function useRoute(): string {
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const update = () => setRoute(read());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return route;
}

export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (changed) => {
      const list = window.matchMedia(query);
      list.addEventListener("change", changed);
      return () => list.removeEventListener("change", changed);
    },
    () => window.matchMedia(query).matches,
  );
}
