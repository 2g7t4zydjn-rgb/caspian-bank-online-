# Integration guide: SMS, SİMA and myGov

What the code already does, what you must obtain from third parties, and exactly where to plug each piece in.
Facts below come from public web pages checked on 2026-12-11. No public developer documentation was found for SİMA or
myGov, so no endpoint or request format for them is guessed anywhere in this project.

## 1. SMS verification of the phone number (works as soon as you have a provider)

Already built: `backend/app/sms.py`, endpoints `POST /api/me/phone/send-code` and `POST /api/me/phone/verify`,
the "Phone" card on the customer's *My verification* page, and the rule that a bank request needs a verified phone
**when SMS is enabled**.

Protections: 6-digit code, valid 5 minutes, stored only as an HMAC hash, 5 wrong attempts burn the code,
60 s between sends, 5 sends/hour per user, 10 sends/day per phone number, ASCII-only text (one SMS segment).

### Choosing a provider (questions to ask)
- Does it deliver to all Azerbaijani mobile operators, and does it support **alphanumeric sender IDs** there? Does the
  sender ID need to be registered first, and how long does that take?
- REST API with a JSON body and an API key? (Anything else needs a small change in `_send_http`.)
- Price per message, minimum top-up, delivery reports, uptime commitment, data-processing terms (you send phone numbers).
- International gateways with a documented REST API cover Azerbaijan; local operators/aggregators may be cheaper or
  faster for sender-ID registration. Compare at least two.
- SMS reaches mobile numbers only; landline numbers cannot receive it.

### Configuration (`backend/.env` locally, project `.env` on the server)
```
SMS_PROVIDER=http
SMS_API_URL=https://...        # from the provider's docs
SMS_API_KEY=...
SMS_SENDER=CHBank              # sender id approved by the provider
# only if the provider uses different JSON field names / auth header:
# SMS_FIELD_TO=to  SMS_FIELD_TEXT=message  SMS_FIELD_SENDER=sender_id  SMS_AUTH_HEADER=Authorization  SMS_AUTH_PREFIX="Bearer "
```
Development without a provider: `SMS_PROVIDER=console` prints the code in the backend terminal (refused in production).
`SMS_PROVIDER=off` (default) turns the feature off and the requirement away.
Test: register a customer with **your own** number, open *My verification*, press *Send code*.

## 2. SİMA (AzInTelecom): identity verification

What public sources say: SİMA is AzInTelecom's digital identity product. **SİMA KYC** verifies a person remotely with a
face/biometric check and is used by banks, telecom operators and other regulated companies. **SİMA İmza** is a digital
signature that organisations integrate into their own systems; the partners listed publicly include banks, a tax portal,
non-bank credit organisations and an online credit platform. Public pages do not describe the technical integration:
it is a partnership with AzInTelecom (start at sima.az or the SİMA support line).

### What to prepare and ask
1. Your legal entity (a student project is unlikely to qualify as a partner; ask what status is required).
2. Which product fits: **KYC** (prove who the person is at registration) and/or **İmza** (sign the consent form, log in).
3. Ask for: technical documentation, a sandbox/test environment, how the result is returned (redirect, callback/webhook,
   polling), how callbacks are authenticated/signed, which fields come back (FIN, full name, date of birth, photo?),
   retention rules, pricing, SLA, and what the contract requires from you (security review, data protection).
4. Ask whether storing the returned FIN/name is allowed and for how long.

### Where it plugs in (the only code you write)
`backend/app/identity.py` defines `IdentityResult(provider, reference, fin, full_name)` and `apply_result(user_id, result)`.
Write a provider that starts the SİMA flow and, when SİMA confirms, builds an `IdentityResult` **from SİMA's response only**
and calls `apply_result`. That function refuses to verify unless SİMA's FIN equals the account's FIN, and replaces the typed
name with the official one. Rules for the integration: never take the FIN from the browser; verify the signature of every
callback; make callbacks idempotent; keep `reference` (the provider's id) in the audit log. Then set `SIMA_MODE=live`.
Until then identity is confirmed by staff in the admin panel (`SIMA_MODE=mock` is a labelled demo simulation, ignored in production).

## 3. myGov (IDDA): government data and certificates

What public sources say: myGov is the state's citizen-services platform. Its model is **the citizen shares a document with an
institution from inside myGov** (for example a criminal-record certificate shared with the Mortgage and Credit Guarantee Fund),
and institutions are connected through the responsible agencies. It is also named as one way to confirm official income.
No public API for outside companies was found.

### What to do
1. Contact the Innovation and Digital Development Agency (IDDA), which runs myGov, and ask whether and how a private
   credit-comparison platform can become a receiving institution; ask which documents could be shared (income certificate,
   employment record) and in what format (signed PDF, structured data), and what legal status you need.
2. Ask the Azerbaijan Credit Bureau (AKB) separately whether a platform can receive a customer's credit report **with the
   customer's consent** by API, instead of the customer typing the figures. The Central Bank has a consent procedure for
   credit-history access, so consent handling must be part of the answer.
3. Until then credit data stays **self-declared** (labelled) and can be marked *checked* by staff.
Where it plugs in: the `data_status` field already has `mygov_verified`; `identity.mygov_status()` reports "not connected".

## 4. Before using real people's data
FIN and phone numbers are personal data. Ask a lawyer: which personal-data and Central Bank rules apply to a credit
comparison / intermediary service, whether registration or a licence is needed, how long you may keep data, and what the
privacy notice and consent text must say. Also ask the banks you want to forward requests to what they require.

## 5. Message templates (adapt before sending)

**To SİMA / AzInTelecom**
> Subject: Partnership request - SİMA KYC integration for a credit-comparison platform
> We operate (or are building) "Caspian Horizon Bank", an online platform where customers check their eligibility and compare
> consumer-loan offers of banks in Azerbaijan. We need remote identity verification at registration (FIN + biometric check) and
> would like to integrate SİMA KYC (and possibly SİMA İmza for signing consent). Please tell us the requirements to become a
> partner, the technical documentation and test environment, the data returned, pricing, and the contract and security
> requirements. Contact: <name, entity, phone, e-mail>.

**To IDDA (myGov)**
> Subject: Request for information - receiving documents shared by citizens through myGov
> Our platform helps customers compare consumer loans. With the customer's consent we would like to receive an income/employment
> certificate they share from myGov. Can a private organisation become a receiving institution? Please describe the procedure,
> legal requirements, the document formats and any technical integration. Contact: <...>.

**To an SMS provider**
> We need to send one-time verification codes (about <N>/month) to Azerbaijani mobile numbers from an alphanumeric sender ID
> "<ID>". Please send the REST API documentation, the sender-ID registration procedure and timeline, delivery coverage per
> operator, pricing, and data-processing terms.
