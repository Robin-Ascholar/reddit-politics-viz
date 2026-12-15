import { create } from "zustand";
import type { Dataset } from "../types/data";
export const useDataStore = create<Dataset>(() => ({
  documents: [],
  terms: [],
  communities: [],
  interactions: [],
}));
