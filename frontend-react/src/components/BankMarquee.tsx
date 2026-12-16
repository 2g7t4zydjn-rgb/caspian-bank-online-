import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { BankInfo } from "../types";

type BankLite = Pick<BankInfo, "id" | "name">;
const initials = (n: string) => {
  const w = n.replace(/\(.*?\)/g, "").trim().split(/\s+/);
  return (w.length === 1 ? w[0].slice(0, 2) : w.map(x => x[0]).join("").slice(0, 2)).toUpperCase();
};
const COPIES = 4;

/** Shows /logos/<id>.svg when the file exists; otherwise a neutral wordmark (no brand imitation). */
export function BankLogo({ bank }: { bank: BankLite }) {
  const [failed, setFailed] = useState(false);
  if (!failed) return <img className="bank-logo" src={`/logos/${bank.id}.svg`} alt={bank.name} onError={() => setFailed(true)} />;
  return <span className="bank-wm"><i>{initials(bank.name)}</i>{bank.name}</span>;
}

/** JavaScript-driven endless marquee (requestAnimationFrame). Pauses on hover/focus; static if reduced motion. */
export default function BankMarquee({ banks, onPick }: { banks: BankLite[]; onPick: (id: string) => void }) {
  const track = useRef<HTMLDivElement>(null);
  const reduced = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  useEffect(() => {
    const el = track.current;
    if (!el || reduced) return;
    let x = 0, last = performance.now(), raf = 0, paused = false;
    const tick = (t: number) => {
      const dt = Math.min(t - last, 100); last = t;
      if (!paused) {
        const setW = el.scrollWidth / COPIES;
        x -= dt * 0.045;
        if (setW > 0 && -x >= setW) x += setW;
        el.style.transform = `translate3d(${x}px,0,0)`;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    const wrap = el.parentElement!;
    const pause = () => { paused = true; }, resume = () => { paused = false; };
    const evs: [string, () => void][] = [["mouseenter", pause], ["mouseleave", resume], ["focusin", pause], ["focusout", resume]];
    evs.forEach(([e, f]) => wrap.addEventListener(e, f));
    return () => { cancelAnimationFrame(raf); evs.forEach(([e, f]) => wrap.removeEventListener(e, f)); };
  }, [banks, reduced]);

  const items = reduced ? banks : Array.from({ length: COPIES }, () => banks).flat();
  return (
    <div className={`marquee${reduced ? " static" : ""}`} aria-label="Banks that offer consumer loans">
      <div className="marquee-track" ref={track}>
        {items.map((b, i) => (
          <button key={`${b.id}-${i}`} className="bank-chip" tabIndex={i < banks.length || reduced ? 0 : -1} onClick={() => onPick(b.id)}>
            <BankLogo bank={b} />
          </button>
        ))}
      </div>
    </div>
  );
}

/** Loads the bank list (public endpoint on the landing page, authenticated one inside the app) and shows the marquee. */
export function BankStrip({ onPick, isPublic }: { onPick: (id: string) => void; isPublic?: boolean }) {
  const [banks, setBanks] = useState<BankLite[]>([]);
  useEffect(() => {
    const load = isPublic ? api.publicBanks().then(d => d.banks) : api.banks().then(d => d.banks);
    load.then(setBanks).catch(() => setBanks([]));
  }, [isPublic]);
  return banks.length ? <BankMarquee banks={banks} onPick={onPick} /> : null;
}
