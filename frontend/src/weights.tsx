import { createContext, type ReactNode, useContext, useState } from "react";
import type { MarketList } from "./api";
import { Segments } from "./ui";

/** User-chosen category weights, kept in this browser. Null = the model's own weights. */
export type Weights = Record<string, number> | null;
const KEY = "category-weights", LIST = "market-list";

const Context = createContext<{
  weights: Weights; setWeights: (w: Weights) => void;
  /** Whose list of emerging markets is averaged and ranked. Null = the default in classifications.yaml. */
  list: string | null; setList: (id: string | null) => void;
  /** Both choices as URL parameters, or an empty string. */
  query: string;
}>(null!);
export const useWeights = () => useContext(Context);

const read = (key: string) => { try { return localStorage.getItem(key); } catch { return null; } };
const write = (key: string, value: string | null) => {
  try { value == null ? localStorage.removeItem(key) : localStorage.setItem(key, value); } catch { /* private mode */ }
};

function stored(): Weights {
  try {
    const w = JSON.parse(read(KEY) ?? "null");
    return w && typeof w === "object" && Object.values(w).every((v) => typeof v === "number") ? w : null;
  } catch { return null; }
}

export function WeightsProvider({ children }: { children: ReactNode }) {
  const [weights, setW] = useState<Weights>(stored);
  const [list, setL] = useState(() => read(LIST));
  const setWeights = (w: Weights) => { setW(w); write(KEY, w && JSON.stringify(w)); };
  const setList = (id: string | null) => { setL(id); write(LIST, id); };
  const query = [weights && `weights=${Object.entries(weights).map(([k, v]) => `${k}:${v}`).join(",")}`,
    list && `classification=${encodeURIComponent(list)}`].filter(Boolean).join("&");
  return <Context value={{ weights, setWeights, list, setList, query }}>{children}</Context>;
}

/** Whose list of emerging markets to use. The first option is the default, which needs no entry in the browser. */
export function ListSwitch({ value, options }: { value: string; options: MarketList[] }) {
  const { setList } = useWeights();
  return <Segments label="Whose list of emerging markets to use" value={value} change={(id) => setList(id === options[0].id ? null : id)}
    options={options.map((o) => [o.id, `${o.short} list`])} />;
}
