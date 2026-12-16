import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../api";
import { useLang } from "../i18n";
import { BankStrip } from "./BankMarquee";

const reducedMotion = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Adds the "in" class when the element scrolls into view (CSS does the animation). */
function Reveal({ children, className = "", delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [on, setOn] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion() || !("IntersectionObserver" in window)) { setOn(true); return; }
    const io = new IntersectionObserver(es => { if (es[0].isIntersecting) { setOn(true); io.disconnect(); } }, { threshold: 0.2 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return <div ref={ref} className={`reveal ${on ? "in" : ""} ${className}`} style={{ transitionDelay: `${delay}ms` }}>{children}</div>;
}

function CountUp({ to }: { to: number }) {
  const [v, setV] = useState(reducedMotion() ? to : 0);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion() || to === 0) { setV(to); return; }
    let raf = 0;
    const run = () => {
      const t0 = performance.now();
      const step = (t: number) => { const p = Math.min((t - t0) / 900, 1); setV(Math.round(to * p)); if (p < 1) raf = requestAnimationFrame(step); };
      raf = requestAnimationFrame(step);
    };
    const io = new IntersectionObserver(es => { if (es[0].isIntersecting) { run(); io.disconnect(); } }, { threshold: 0.5 });
    io.observe(el);
    return () => { io.disconnect(); cancelAnimationFrame(raf); };
  }, [to]);
  return <span ref={ref}>{v}</span>;
}

export default function Landing({ onLogin, onRegister }: { onLogin: () => void; onRegister: () => void }) {
  const { lang, set, T } = useLang();
  const [counts, setCounts] = useState({ banks: 0, rules: 0 });
  useEffect(() => { api.publicBanks().then(d => setCounts({ banks: d.banks.length, rules: d.rules })).catch(() => undefined); }, []);
  const steps: [string, string][] = [[T.s1_t, T.s1_d], [T.s2_t, T.s2_d], [T.s3_t, T.s3_d], [T.s4_t, T.s4_d], [T.s5_t, T.s5_d]];

  return (
    <div className="lp">
      <header className="lp-nav">
        <div className="brand"><div className="logo">CH</div><div>Caspian Horizon Bank<small>Credit Risk Intelligence</small></div></div>
        <div className="lp-nav-r">
          <div className="lang" role="group" aria-label={T.lang_label}>
            <button className={lang === "az" ? "on" : ""} onClick={() => set("az")}>AZ</button>
            <button className={lang === "en" ? "on" : ""} onClick={() => set("en")}>EN</button>
          </div>
          <button className="btn ghost lp-btn" onClick={onRegister}>{T.nav_register}</button>
          <button className="btn lp-btn" onClick={onLogin}>{T.nav_login}</button>
        </div>
      </header>

      <section className="lp-hero">
        <div className="orb o1" /><div className="orb o2" /><div className="orb o3" />
        <div className="lp-hero-txt">
          <span className="ai-badge">✦ {T.hero_kicker}</span>
          <h1 className="lp-h1">{T.hero_title}</h1>
          <p className="lp-sub">{T.hero_sub}</p>
          <div className="lp-cta">
            <button className="btn lp-big" onClick={onLogin}>{T.cta_login}</button>
            <button className="btn ghost lp-big" onClick={onRegister}>{T.cta_register}</button>
          </div>
        </div>
        <div className="lp-demo" aria-hidden="true">
          <div className="demo-card">
            <b>{T.card_title}</b>
            <div className="demo-row d1"><span className="tick">✓</span>{T.card_rules}</div>
            <div className="demo-row d2"><span className="tick">✓</span>{T.card_ml}</div>
            <div className="demo-row d3 ai"><span className="ai-badge">✦ AI</span>{T.card_ai}</div>
            <div className="demo-meter"><i /></div>
          </div>
        </div>
      </section>

      <section className="lp-sec">
        <Reveal><h2 className="lp-h2">{T.how_title}</h2></Reveal>
        <div className="lp-flow">
          {steps.map(([t, d], i) => (
            <Reveal key={t} className={`lp-step${i === 3 ? " ai" : ""}`} delay={i * 120}>
              <div className="lp-num">{i + 1}</div><b>{t}</b><p>{d}</p>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="lp-sec">
        <div className="lp-facts">
          <Reveal className="fact"><b><CountUp to={counts.rules} /></b><span>{T.f_rules}</span></Reveal>
          <Reveal className="fact" delay={120}><b><CountUp to={counts.banks} /></b><span>{T.f_banks}</span></Reveal>
          <Reveal className="fact" delay={240}><b><CountUp to={3} /></b><span>{T.f_layers}</span></Reveal>
        </div>
      </section>

      <section className="lp-sec">
        <Reveal><h2 className="lp-h2">{T.banks_title}</h2><p className="lp-sub2">{T.banks_sub}</p></Reveal>
        <BankStrip isPublic onPick={onRegister} />
      </section>

      <section className="lp-sec">
        <Reveal className="lp-honest"><h2 className="lp-h2" style={{ fontSize: 20 }}>{T.honest_title}</h2><p>{T.honest_text}</p></Reveal>
      </section>
      <footer className="lp-foot">{T.footer}</footer>
    </div>
  );
}
