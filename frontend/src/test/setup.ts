import "@testing-library/jest-dom/vitest";

function createMemoryStorage(): Storage {
  const store = new Map<string, string>();
  return {
    get length() {
      return store.size;
    },
    clear() {
      store.clear();
    },
    getItem(key: string) {
      return store.get(key) ?? null;
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null;
    },
    removeItem(key: string) {
      store.delete(key);
    },
    setItem(key: string, value: string) {
      store.set(key, String(value));
    },
  };
}

function ensureStorage(name: "localStorage" | "sessionStorage") {
  const existing = globalThis[name];
  if (!existing || typeof existing.getItem !== "function" || typeof existing.setItem !== "function") {
    const polyfill = createMemoryStorage();
    Object.defineProperty(globalThis, name, { value: polyfill, configurable: true, writable: true });
    if (typeof window !== "undefined") {
      Object.defineProperty(window, name, { value: polyfill, configurable: true, writable: true });
    }
  }
}

ensureStorage("localStorage");
ensureStorage("sessionStorage");
