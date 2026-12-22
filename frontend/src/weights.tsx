import { createContext, type ReactNode, useContext, useState } from "react";

/** User-chosen category weights, kept in this browser. Null = the model's own weights. */
export type Weights = Record<string, number> | null;
const KEY = "category-weights";

const Context = createContext<{ weights: Weights; setWeights: (w: Weights) => void; query: string }>(null!);
export const useWeights = () => useContext(Context);

function stored(): Weights {
  try {
    const w = JSON.parse(localStorage.getItem(KEY) ?? "null");
    return w && typeof w === "object" && Object.values(w).every((v) => typeof v === "number") ? w : null;
  } catch { return null; }
}

export function WeightsProvider({ children }: { children: ReactNode }) {
  const [weights, set] = useState<Weights>(stored);
  const setWeights = (w: Weights) => {
    set(w);
    try { w ? localStorage.setItem(KEY, JSON.stringify(w)) : localStorage.removeItem(KEY); } catch { /* private mode */ }
  };
  const query = weights ? Object.entries(weights).map(([k, v]) => `${k}:${v}`).join(",") : "";
  return <Context value={{ weights, setWeights, query }}>{children}</Context>;
}
