export const fmt = (n: number) => Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 });
export const pct = (n: number) => (n * 100).toFixed(1) + "%";
export const nice = (s: string) => s.replace("_", " ");
