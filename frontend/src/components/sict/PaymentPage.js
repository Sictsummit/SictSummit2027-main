import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowLeft,
  CreditCard,
  Landmark,
  Loader2,
  Lock,
  ShieldAlert,
  Smartphone,
  Wallet
} from "lucide-react";
import { getEventConfig, testPay, verifyPayment } from "@/lib/api";
import { EVENT } from "@/constants/event";
import { SICTLogo } from "./brand";

const loadRazorpay = () =>
  new Promise((resolve) => {
    if (window.Razorpay) return resolve(true);
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload = () => resolve(true);
    s.onerror = () => resolve(false);
    document.body.appendChild(s);
  });

const friendly = (e) => {
  const d = e?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg.replace("Value error, ", "");
  return "Something went wrong. Please try again.";
};

const fmt = (amountMinor, currency) =>
  currency === "USD"
    ? `USD ${(amountMinor / 100).toLocaleString("en-US", { maximumFractionDigits: 2 })}`
    : `₹${Math.round(amountMinor / 100).toLocaleString("en-IN")}`;

const METHODS = [
  { id: "upi", label: "UPI", sub: "Google Pay · PhonePe · Paytm & more", icon: Smartphone },
  { id: "card_debit", label: "Debit Card", sub: "Visa · Mastercard · RuPay", icon: CreditCard },
  { id: "card_credit", label: "Credit Card", sub: "Visa · Mastercard · Amex", icon: CreditCard },
  { id: "netbanking", label: "Net Banking", sub: "All major Indian banks", icon: Landmark },
  { id: "other", label: "Other Methods", sub: "Wallets & more, if supported", icon: Wallet }
];

const SummaryRow = ({ label, value, testid }) => (
  <div className="flex items-baseline justify-between gap-4 border-b border-[#E3EAF3] py-2 last:border-0">
    <span className="text-xs font-bold uppercase tracking-[0.14em] text-slate-500">{label}</span>
    <span data-testid={testid} className="text-right text-sm font-semibold text-navy-900">{value}</span>
  </div>
);

export const PaymentPage = ({ data, onConfirmed, onCancel }) => {
  const { reg, checkout } = data;
  const [method, setMethod] = useState("upi");
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState("");
  const [cfg, setCfg] = useState(null);

  useEffect(() => {
    getEventConfig()
      .then(setCfg)
      .catch(() => setCfg(null));
    if (window.__lenis) window.__lenis.scrollTo(0, { immediate: true });
    else window.scrollTo(0, 0);
  }, []);

  const payMode = cfg?.payment_mode || "test";

  const proceed = async () => {
    setError("");
    if (checkout.mode === "razorpay") {
      setStatus("pending");
      const ok = await loadRazorpay();
      if (!ok) {
        setStatus("failed");
        setError("Could not reach the payment gateway. Check your connection and retry.");
        return;
      }
      const rzp = new window.Razorpay({
        key: checkout.key_id,
        amount: checkout.amount,
        currency: checkout.currency,
        name: "SICT National Summit 2027",
        description: "Event Registration",
        order_id: checkout.order_id,
        prefill: { name: checkout.name, email: checkout.email, contact: checkout.contact },
        theme: { color: "#DA1F33" },
        handler: async (res) => {
          setStatus("pending");
          try {
            const r = await verifyPayment(reg.id, {
              razorpay_order_id: res.razorpay_order_id,
              razorpay_payment_id: res.razorpay_payment_id,
              razorpay_signature: res.razorpay_signature
            });
            onConfirmed(r);
          } catch (e) {
            const msg = friendly(e);
            // a real payment that is still processing (not yet captured) keeps
            // the registration unconfirmed and the Event Registration ID hidden
            if (msg.includes("verifying your payment")) setStatus("verifying");
            else setStatus("failed");
            setError(msg);
          }
        },
        modal: { ondismiss: () => setStatus("dismissed") }
      });
      rzp.on("payment.failed", () => {
        setStatus("failed");
        setError("Payment wasn't completed. Please try again. Your registration is saved — you can retry with the same registration.");
      });
      rzp.open();
    } else {
      setStatus("pending");
      try {
        const r = await testPay(reg.id, "success", method);
        if (r.status === "confirmed") onConfirmed(r);
        else {
          setStatus("failed");
          setError(r.last_error || "Payment wasn't completed. Please try again. Your registration is saved — you can retry with the same registration.");
        }
      } catch (e) {
        setStatus("failed");
        setError(friendly(e));
      }
    }
  };

  const simulateFailure = async () => {
    setStatus("pending");
    try {
      const r = await testPay(reg.id, "failure", method);
      setStatus("failed");
      setError(r.last_error || "Payment wasn't completed. Please try again. Your registration is saved — you can retry with the same registration.");
    } catch (e) {
      setStatus("failed");
      setError(friendly(e));
    }
  };

  const busy = status === "pending";
  const b = checkout.breakdown || {};

  return (
    <div className="print-shell relative min-h-screen overflow-x-clip bg-mist px-4 pb-20 pt-6 font-sans text-navy-900 sm:px-6" data-testid="payment-page">
      <div className="mx-auto max-w-5xl">
        <div className="flex items-center justify-between">
          <SICTLogo className="h-11 w-auto" />
          <button
            data-testid="payment-back-button"
            onClick={onCancel}
            disabled={busy}
            className="flex items-center gap-2 rounded-full border border-[#E3EAF3] bg-white px-4 py-2 text-sm font-bold text-navy-900 transition hover:border-skyblue hover:text-skyblue-deep disabled:opacity-40"
          >
            <ArrowLeft className="h-4 w-4" /> Back
          </button>
        </div>

        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: "easeOut" }} className="mt-8">
          <p className="text-xs font-bold uppercase tracking-[0.25em] text-skyblue-deep">Secure checkout</p>
          <h1 className="mt-2 text-3xl font-extrabold uppercase italic tracking-tight sm:text-4xl">Payment</h1>
          <p className="mt-2 text-sm text-slate-600">Select your preferred payment method and proceed to complete your registration.</p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.05, ease: "easeOut" }}
          data-testid="payment-pending-banner"
          role="status"
          className="mt-4 flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
          <div className="text-sm">
            <p className="font-bold text-amber-700">Payment pending</p>
            <p className="mt-0.5 text-slate-600">
              Please complete your payment to confirm your registration. Your unique Event Registration ID will be
              issued once your payment is verified.
            </p>
          </div>
        </motion.div>

        <div className="mt-8 grid gap-4 lg:grid-cols-12">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.08, ease: "easeOut" }}
            className="h-fit rounded-2xl border border-[#E3EAF3] bg-white p-6 shadow-[0_14px_40px_-24px_rgba(22,51,110,0.25)] lg:col-span-5"
            data-testid="payment-summary-card"
          >
            <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-slate-500">Registration summary</p>
            <div className="mt-3">
              <SummaryRow label="Delegate" value={reg.full_name} testid="payment-summary-name" />
              <SummaryRow label="Category" value={reg.category} testid="payment-summary-category" />
              {reg.accommodation && (
                <SummaryRow
                  label="Accommodation"
                  value={{ with_accommodation: "With Accommodation", without_accommodation: "Without Accommodation" }[reg.accommodation] || reg.accommodation}
                  testid="payment-summary-accommodation"
                />
              )}
              <SummaryRow label="Event" value={`${EVENT.dates} · ${EVENT.venue}`} testid="payment-summary-event" />
            </div>

            <div className="mt-5 rounded-xl border border-[#E3EAF3] bg-mist p-4">
              <div className="flex items-center justify-between text-sm text-slate-600">
                <span>Subtotal</span>
                <span className="font-bold text-navy-900">{fmt(b.base, checkout.currency)}</span>
              </div>
              {b.tax_rate != null && (
                <div className="mt-1 flex items-center justify-between text-sm text-slate-600">
                  <span>{b.tax_label} ({b.tax_rate}%)</span>
                  <span className="font-bold text-navy-900">{fmt(b.tax_amount, checkout.currency)}</span>
                </div>
              )}
              <div className="mt-2 flex items-center justify-between border-t border-[#E3EAF3] pt-2">
                <span className="text-sm font-bold text-navy-900">Amount payable</span>
                <span data-testid="payment-amount-total" className="text-3xl font-black italic text-navy-900">{fmt(b.total, checkout.currency)}</span>
              </div>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.16, ease: "easeOut" }}
            className="rounded-2xl border border-[#E3EAF3] bg-white p-6 shadow-[0_14px_40px_-24px_rgba(22,51,110,0.25)] lg:col-span-7"
            data-testid="payment-methods-card"
          >
            <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-slate-500">Choose a payment method</p>

            <div className="mt-3 grid gap-2">
              {METHODS.map(({ id, label, sub, icon: Icon }) => (
                <label
                  key={id}
                  data-testid={`payment-method-option-${id}`}
                  className={`flex min-h-[56px] cursor-pointer items-center gap-3 rounded-xl border px-4 py-3 transition ${
                    method === id
                      ? "border-skyblue bg-skyblue/10"
                      : "border-[#E3EAF3] bg-white hover:border-slate-300"
                  }`}
                >
                  <input
                    type="radio"
                    name="payment-method"
                    value={id}
                    checked={method === id}
                    onChange={() => setMethod(id)}
                    className="h-4 w-4 accent-[#DA1F33]"
                  />
                  <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${method === id ? "bg-skyblue/15" : "bg-mist"}`}>
                    <Icon className="h-4 w-4 text-skyblue-deep" />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-sm font-bold text-navy-900">{label}</span>
                    <span className="block truncate text-xs text-slate-500">{sub}</span>
                  </span>
                </label>
              ))}
            </div>

            {status === "pending" && (
              <div role="status" data-testid="payment-status-pending" className="mt-5 flex items-center gap-3 rounded-xl border border-skyblue/40 bg-skyblue/10 p-4 text-sm font-bold text-skyblue-deep">
                <Loader2 className="h-4 w-4 shrink-0 animate-spin" /> We're verifying your payment — do not close or refresh this window.
              </div>
            )}

            {error && (
              <div role="alert" data-testid="payment-failed-alert" className="mt-5 flex items-start gap-3 rounded-xl border border-crimson/30 bg-crimson/5 p-4 text-sm text-navy-900">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-crimson" />
                <p>{error}</p>
              </div>
            )}

            {status === "dismissed" && !error && (
              <div role="status" data-testid="payment-dismissed-note" className="mt-5 flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm font-semibold text-amber-700">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" /> Payment wasn't completed. Please try again. Your registration is saved — resume whenever you are ready.
              </div>
            )}

            <button
              data-testid="payment-proceed-button"
              onClick={proceed}
              disabled={busy}
              className="mt-6 flex min-h-[52px] w-full items-center justify-center gap-2 rounded-full bg-crimson py-4 text-base font-extrabold text-white shadow-[0_16px_40px_-12px_rgba(218,31,51,0.6)] transition-transform duration-200 hover:scale-[1.02] hover:bg-crimson-bright active:scale-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? (
                <><Loader2 className="h-5 w-5 animate-spin" /> We're verifying your payment…</>
              ) : (
                <><Lock className="h-4 w-4" /> Proceed to Pay {fmt(b.total, checkout.currency)}</>
              )}
            </button>

            {payMode === "test" ? (
              <div className="mt-4">
                <p className="flex items-center justify-center gap-2 text-center text-xs text-slate-500" data-testid="payment-mode-note">
                  <ShieldAlert className="h-3.5 w-3.5 text-amber-500" /> Preview test mode — no real payment is taken; Razorpay keys pending
                </p>
                <button
                  type="button"
                  data-testid="payment-simulate-failure-button"
                  onClick={simulateFailure}
                  disabled={busy}
                  className="mx-auto mt-2 block text-center text-xs font-semibold text-slate-400 underline transition hover:text-slate-600"
                >
                  Simulate a failed payment (to preview the failure & retry flow)
                </button>
              </div>
            ) : (
              <p className="mt-4 flex items-center justify-center gap-2 text-center text-xs text-slate-500">
                <Lock className="h-3.5 w-3.5 text-skyblue-deep" /> Payments secured by Razorpay — your selected method opens in the secure gateway
              </p>
            )}

            {status === "failed" && (
              <button
                type="button"
                data-testid="payment-retry-button"
                onClick={proceed}
                disabled={busy}
                className="mt-3 flex min-h-[48px] w-full items-center justify-center rounded-full border border-skyblue/60 bg-skyblue/10 py-3 text-sm font-extrabold text-skyblue-deep transition hover:bg-skyblue/20"
              >
                Retry payment — same registration
              </button>
            )}
          </motion.div>
        </div>
      </div>
    </div>
  );
};
