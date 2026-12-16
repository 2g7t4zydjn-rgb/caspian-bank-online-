import { useEffect, useState } from "react";

export type Lang = "az" | "en";
const DICT = {
  az: {
    nav_login: "Giriş", nav_register: "Qeydiyyat", lang_label: "Dil",
    hero_kicker: "Süni intellektlə dəstəklənən kredit platforması",
    hero_title: "Kredit qərarı: şəffaf, izah olunan, sürətli",
    hero_sub: "Müraciətiniz bankın siyasət qaydaları və ML modeli ilə yoxlanılır, süni intellekt isə nəticəni sadə dildə izah edir. Azərbaycanda kredit verən bankların təkliflərini bir yerdə müqayisə edin.",
    cta_login: "Giriş", cta_register: "Qeydiyyatdan keç",
    card_title: "Nümunə müraciət", card_rules: "Qaydalar yoxlanılır", card_ml: "Risk modeli hesablayır", card_ai: "AI izah yazır",
    how_title: "Necə işləyir",
    s1_t: "Qeydiyyat", s1_d: "FIN, telefon və ad-soyadla hesab yaradırsınız. Şəxsiyyətiniz təsdiqlənənədək bank sorğusu göndərmək olmur.",
    s2_t: "Kredit məlumatınız", s2_d: "Kredit Bürosu çıxarışındakı məlumatları bəyan edirsiniz: aktiv kreditlər, aylıq öhdəlik, gecikmələr.",
    s3_t: "Qaydalar + ML", s3_d: "Siyasət qaydaları və risk modeli uyğunluğu yoxlayır. Hər hansı qayda pozulsa, nəticə rəddir.",
    s4_t: "AI izahı", s4_d: "Generativ AI nəticəni və əsas amilləri sadə dildə izah edir. Qərarı o vermir.",
    s5_t: "Bank təklifləri", s5_d: "Elan olunmuş təklifləri müqayisə edin və seçdiyiniz banklar üçün sorğu qeyd edin.",
    f_rules: "siyasət qaydası", f_banks: "bank təklifi", f_layers: "qat: qayda, ML, AI",
    banks_title: "Kredit təklifi olan banklar", banks_sub: "Loqoya klikləyin. Qeydiyyatdan sonra təklifləri müqayisə edə bilərsiniz.",
    honest_title: "Açıq olaq",
    honest_text: "Bu, demo platformadır. Sorğular banklara göndərilmir, yalnız qeyd olunur. Model sintetik məlumatla öyrədilib və real kredit qərarı vermir. Bank şərtləri elan olunmuş rəqəmlərdir, hər bank öz qərarını verir. Şəxsiyyət təsdiqi hələlik bank əməkdaşı ilə aparılır, SİMA inteqrasiyası qoşulmayıb.",
    footer: "Caspian Horizon Bank, demo layihə",
    login_title: "Hesaba giriş", fin_label: "FIN kod", fin_ph: "7 simvol", pw_label: "Parol", login_btn: "Daxil ol", signing: "Daxil olunur…",
    no_account: "Hesabınız yoxdur?", to_register: "Qeydiyyat", back: "← Ana səhifə",
    reg_title: "Qeydiyyat", name_label: "Ad və soyad", phone_label: "Mobil nömrə", pw2_label: "Parolu təkrar edin",
    adult: "18 yaşdan yuxarıyam", consent: "Ad, FIN və telefon nömrəmin bu demo platformada emalına razıyam",
    reg_btn: "Hesab yarat", creating: "Yaradılır…", have_account: "Artıq hesabınız var?", to_login: "Giriş",
    reg_note: "Qeydiyyatdan sonra şəxsiyyətiniz bank əməkdaşı tərəfindən təsdiqlənməlidir (SİMA inteqrasiyası hələ qoşulmayıb). Parol ən azı 10 simvol olmalıdır.",
    pw_mismatch: "Parollar eyni deyil", pw_hint: "Ən azı 10 simvol",
  },
  en: {
    nav_login: "Log in", nav_register: "Sign up", lang_label: "Language",
    hero_kicker: "AI-assisted credit platform",
    hero_title: "Credit decisions: transparent, explained, fast",
    hero_sub: "Your application is checked against policy rules and an ML model, and AI explains the result in plain language. Compare offers of banks that lend in Azerbaijan in one place.",
    cta_login: "Log in", cta_register: "Create an account",
    card_title: "Sample application", card_rules: "Checking policy rules", card_ml: "Risk model scoring", card_ai: "AI writing the explanation",
    how_title: "How it works",
    s1_t: "Sign up", s1_d: "Create an account with your FIN, phone and full name. You cannot send bank requests until your identity is verified.",
    s2_t: "Your credit data", s2_d: "Declare the figures from your Credit Bureau extract: active loans, monthly obligations, overdue payments.",
    s3_t: "Rules + ML", s3_d: "Policy rules and a risk model check eligibility. If any rule fails, the result is a decline.",
    s4_t: "AI explanation", s4_d: "Generative AI explains the result and the main factors in plain language. It does not make the decision.",
    s5_t: "Bank offers", s5_d: "Compare advertised offers and record a request for the banks you choose.",
    f_rules: "policy rules", f_banks: "bank offers", f_layers: "layers: rules, ML, AI",
    banks_title: "Banks with loan offers", banks_sub: "Click a logo. After signing up you can compare their offers.",
    honest_title: "Let's be open",
    honest_text: "This is a demo platform. Requests are not sent to banks, only recorded. The model is trained on synthetic data and makes no real credit decisions. Bank terms are advertised figures and each bank makes its own decision. Identity is confirmed by bank staff for now; the SİMA integration is not connected.",
    footer: "Caspian Horizon Bank, demo project",
    login_title: "Log in", fin_label: "FIN code", fin_ph: "7 characters", pw_label: "Password", login_btn: "Log in", signing: "Signing in…",
    no_account: "No account yet?", to_register: "Sign up", back: "← Home",
    reg_title: "Create an account", name_label: "Full name", phone_label: "Mobile number", pw2_label: "Repeat password",
    adult: "I am 18 or older", consent: "I agree to the processing of my name, FIN and phone number on this demo platform",
    reg_btn: "Create account", creating: "Creating…", have_account: "Already have an account?", to_login: "Log in",
    reg_note: "After signing up, your identity must be confirmed by bank staff (the SİMA integration is not connected yet). The password needs at least 10 characters.",
    pw_mismatch: "Passwords do not match", pw_hint: "At least 10 characters",
  },
} as const;
export type Key = keyof typeof DICT.az;

let current: Lang = "az";
try { const s = localStorage.getItem("lang"); if (s === "az" || s === "en") current = s; } catch { /* storage unavailable */ }
const subs = new Set<(l: Lang) => void>();

export function useLang() {
  const [lang, setL] = useState<Lang>(current);
  useEffect(() => { subs.add(setL); document.documentElement.lang = current; return () => { subs.delete(setL); }; }, []);
  const set = (l: Lang) => {
    current = l;
    try { localStorage.setItem("lang", l); } catch { /* ignore */ }
    document.documentElement.lang = l;
    subs.forEach(f => f(l));
  };
  return { lang, set, T: DICT[lang] as Record<Key, string> };
}
