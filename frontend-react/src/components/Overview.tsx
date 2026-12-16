import type { BatchResponse, Role } from "../types";
import Summary from "./Summary";
import { BankStrip } from "./BankMarquee";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { MeStatus } from "../types";

interface Props { batch: BatchResponse | null; role: Role; goBatch: () => void; goBanks: () => void; goAssess: () => void; goVerify: () => void }

export default function Overview({ batch, role, goBatch, goBanks, goAssess, goVerify }: Props) {
  const staff = role !== "customer";
  const [st, setSt] = useState<MeStatus | null>(null);
  useEffect(() => { if (!staff) api.meStatus().then(setSt).catch(() => setSt(null)); }, [staff]);
  return (
    <section>
      <h1>{staff ? "Portfolio overview" : "Welcome"}</h1>
      <p className="sub">{staff ? "Banks that offer consumer loans, and the results of your latest batch run."
        : "Check your eligibility, compare bank offers and record a request."}</p>
      <BankStrip onPick={goBanks} />
      {!staff && st && !st.can_request && (
        <div className="card" style={{ borderColor: "var(--warn)" }}>
          <b>Before you can send requests:</b> {st.missing.join(", ")}. <button className="btn ghost" onClick={goVerify}>Open my verification</button>
        </div>
      )}
      {!staff && (
        <div className="card">
          <h2>How it works</h2>
          <p>1. Check your eligibility with the same rules and AI-assisted analysis the bank staff use.<br />
            2. Compare advertised offers of banks in Azerbaijan.<br />3. Record a request for the banks you choose (demo: nothing is sent to a bank).</p>
          <button className="btn" onClick={goAssess}>Check my eligibility</button>{" "}
          <button className="btn ghost" onClick={goBanks}>Compare bank offers</button>
        </div>
      )}
      {staff && (batch ? <Summary b={batch} /> : (
        <div className="card">No batch has been run yet. <button className="btn" onClick={goBatch}>Run a batch assessment</button></div>
      ))}
    </section>
  );
}
