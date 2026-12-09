import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, ChevronDown, Lock, MapPin, Mic, ShieldAlert, X, XCircle } from "lucide-react";
import { createCheckout, createRegistration, getEventConfig } from "@/lib/api";
import { COUNTRIES, EVENT, REGISTRATION_EXCLUSIONS, REGISTRATION_INCLUSIONS, STATES } from "@/constants/event";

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

const NOT_AVAILABLE = "Online payment is not available for this selection yet.";

const inputCls =
  "w-full rounded-xl border border-[#E3EAF3] bg-mist/60 px-4 py-3 text-base text-navy-900 placeholder:text-slate-400 outline-none transition focus:border-skyblue focus:ring-2 focus:ring-skyblue/25";

const labelCls = "mb-1.5 block text-sm font-bold text-navy-900";
const errCls = "mt-1.5 text-sm font-semibold text-crimson";

const EMPTY = {
  full_name: "", hospital: "", designation: "", category: "", accommodation: null,
  years_experience: "", area_of_interest: "", area_other: "", city: "", state: "", country: "", email: "", mobile: ""
};

const FALLBACK_DISABLED = ["Industry Partner", "International Delegate"];

export const RegistrationSection = ({ onRegister }) => (
  <section id="register" className="relative bg-white py-20 sm:py-24">
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, amount: 0.15 }}
        transition={{ duration: 0.6, ease: "easeOut" }}
        className="mx-auto max-w-2xl text-center"
      >
        <p className="text-xs font-bold uppercase tracking-[0.25em] text-skyblue-deep">Registration</p>
        <h2 className="mt-3 text-3xl font-extrabold uppercase italic tracking-tight text-navy-900 sm:text-4xl lg:text-5xl">
          Reserve your seat at the <span className="text-crimson">Summit</span>
        </h2>
        <p className="mt-4 text-base text-slate-600 sm:text-lg">
          Fill in your details, proceed to payment, and your delegate pass is generated instantly
          after verification.
        </p>
        <ol className="mx-auto mt-8 max-w-md space-y-3 text-left text-sm text-slate-600">
          {["Fill the registration form", "Choose a payment method", "Pay securely & get your delegate pass"].map((s, i) => (
            <li key={s} className="flex items-center gap-3">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full border border-skyblue/50 font-mono text-xs text-skyblue-deep">{i + 1}</span>
              {s}
            </li>
          ))}
        </ol>
        <button
          data-testid="registration-open-button"
          onClick={onRegister}
          className="mt-10 rounded-full bg-crimson px-10 py-4 text-base font-extrabold text-white shadow-[0_16px_40px_-12px_rgba(218,31,51,0.6)] transition-transform duration-200 hover:scale-[1.04] hover:bg-crimson-bright active:scale-95"
        >
          Register Now
        </button>
      </motion.div>
    </div>
  </section>
);

const Field = ({ label, error, children }) => (
  <div>
    <label className={labelCls}>{label}</label>
    {children}
    {error && <p className={errCls} role="alert">{error.message || error}</p>}
  </div>
);

const SelectWrap = ({ testid, value, children, ...rest }) => (
  <div className="relative">
    <select
      data-testid={testid}
      className={`${inputCls} appearance-none pr-10 ${value ? "" : "text-slate-400"}`}
      {...rest}
    >
      {children}
    </select>
    <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
  </div>
);

export const RegistrationModal = ({ open, onClose, onConfirmed, onProceed, prefill, onSavePrefill, initialCategory }) => {
  const [phase, setPhase] = useState("idle");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [presentationChoice, setPresentationChoice] = useState((prefill && prefill.presentation_interest) || "");
  const [showPresentationStep, setShowPresentationStep] = useState(true);
  const [cfg, setCfg] = useState(null);
  const defaults = prefill
    ? { ...prefill, ...(initialCategory ? { category: initialCategory } : {}), accommodation: null }
    : { ...EMPTY, category: initialCategory || "" };
  const { register, handleSubmit, watch, setValue, formState: { errors } } = useForm({ defaultValues: defaults, shouldUnregister: true });

  useEffect(() => {
    if (open) {
      setCfg(null);
      getEventConfig()
        .then(setCfg)
        .catch(() => setCfg(null));
    }
  }, [open]);

  const category = watch("category");
  const state = watch("state");
  const country = watch("country");
  const accommodation = watch("accommodation");

  const isStudent = category === "Student-Cardiovascular Technology";
  const catConfig = cfg?.categories?.find((c) => c.name === category);
  const requiresAcc = category ? (catConfig ? catConfig.requires_accommodation : true) : false;

  useEffect(() => {
    if (open) setValue("accommodation", null);
  }, [category, open, setValue]);

  const combo = category
    ? catConfig?.pricing?.find((p) => (p.accommodation || null) === (requiresAcc ? (accommodation || null) : null))
    : null;
  const checkoutUnavailable = category
    ? combo
      ? !combo.enabled
      : catConfig
      ? !catConfig.checkout_enabled
      : FALLBACK_DISABLED.includes(category)
    : false;
  const disabledReason = combo?.reason || (catConfig && !catConfig.checkout_enabled ? catConfig.reason : "") || "";
  const comboTotal = combo && combo.enabled && combo.total != null ? fmt(combo.total, combo.currency) : null;

  const submit = async (values) => {
    setError("");
    setNotice("");
    setPhase("creating");
    onSavePrefill(values);
    try {
      const r = await createRegistration({
        full_name: values.full_name.trim(),
        hospital: values.hospital.trim(),
        designation: values.designation.trim(),
        category: values.category,
        years_experience: isStudent ? 0 : Number(values.years_experience),
        area_of_interest: values.area_of_interest,
        area_other: (values.area_other || "").trim(),
        presentation_interest: presentationChoice,
        accommodation: values.accommodation || null,
        city: values.city.trim(),
        state: values.state,
        country: values.country,
        email: values.email.trim(),
        mobile: values.mobile
      });
      if (r.already_confirmed) {
        if (r.different_selection) {
          const paid = r.fee_amount ? ` — ${fmt(r.fee_amount, r.currency)} paid` : "";
          setNotice(`This email already has a confirmed registration: ${r.pass_id}, ${r.category}${paid}. Each email can register only once. To register another delegate, please use a different email address, or contact the organizing committee to change your registration.`);
          setPhase("idle");
          return;
        }
        onConfirmed(r);
        return;
      }
      const ck = await createCheckout(r.id);
      if (ck.mode === "already") {
        onConfirmed(ck.reg);
        return;
      }
      if (ck.mode === "disabled") {
        setError(ck.reason || NOT_AVAILABLE);
        setPhase("idle");
        return;
      }
      onProceed({ reg: r, checkout: ck });
    } catch (e) {
      setError(friendly(e));
      setPhase("idle");
    }
  };

  const busy = phase === "creating";

  return (
    <div
      data-testid="registration-modal"
      className="fixed inset-0 z-[100] flex items-end bg-navy-900/50 p-0 backdrop-blur-sm sm:items-center sm:p-6"
      onClick={(e) => e.target === e.currentTarget && !busy && onClose()}
    >
      <motion.div
        role="dialog"
        aria-modal="true"
        initial={{ opacity: 0, y: 40, scale: 0.99 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ type: "spring", stiffness: 320, damping: 30 }}
        data-testid="registration-form-panel"
        className="max-h-[94vh] w-full overflow-y-auto rounded-t-3xl border border-[#E3EAF3] bg-white p-6 shadow-2xl sm:mx-auto sm:max-w-lg sm:rounded-3xl sm:p-8"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-skyblue-deep">SICT National Summit 2027</p>
            <h3 className="mt-1 text-2xl font-extrabold tracking-tight text-navy-900">Registration</h3>
            <p data-testid="registration-modal-venue" className="mt-2 flex items-center gap-1.5 text-xs font-bold text-skyblue-deep">
              <MapPin className="h-3.5 w-3.5 shrink-0" /> {EVENT.venue} · {EVENT.dates}
            </p>
          </div>
          <button
            data-testid="registration-modal-close-button"
            onClick={onClose}
            disabled={busy}
            className="rounded-full p-2 text-slate-400 transition hover:bg-mist hover:text-navy-900 disabled:opacity-40"
            aria-label="Close registration form"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <div role="alert" data-testid="payment-failed-alert" className="mt-5 flex items-start gap-3 rounded-xl border border-crimson/30 bg-crimson/5 p-4 text-sm text-navy-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-crimson" />
            <p>{error}</p>
          </div>
        )}

        {notice && (
          <div role="status" data-testid="registration-duplicate-notice" className="mt-5 flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm font-semibold text-amber-700">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <p>{notice}</p>
          </div>
        )}

        {showPresentationStep && (
          <div data-testid="presentation-interest-modal" className="mt-6 rounded-2xl border border-[#E3EAF3] bg-mist/60 p-5">
            <div className="flex items-start gap-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-skyblue-deep/10 text-skyblue-deep">
                <Mic className="h-4.5 w-4.5" />
              </span>
              <div>
                <p className="text-sm font-extrabold text-navy-900">Are you interested in presenting at SICT Summit 2027?</p>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">Please choose one option to continue — this helps the scientific committee plan the sessions.</p>
              </div>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3">
              {[["yes", "Yes", "Interested"], ["no", "No", "Not Interested"]].map(([key, label, value]) => (
                <button
                  key={key}
                  type="button"
                  data-testid={`presentation-option-${key}`}
                  aria-pressed={presentationChoice === value}
                  onClick={() => setPresentationChoice(value)}
                  className={`rounded-xl border px-4 py-3 text-sm font-extrabold transition ${presentationChoice === value ? "border-skyblue bg-skyblue/10 text-navy-900 shadow-[0_8px_20px_-10px_rgba(22,51,110,0.4)]" : "border-[#E3EAF3] bg-white text-slate-500 hover:border-skyblue/50"}`}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              type="button"
              data-testid="presentation-continue-button"
              disabled={!presentationChoice}
              onClick={() => {
                if (!presentationChoice) return;
                onSavePrefill({ ...prefill, presentation_interest: presentationChoice });
                setShowPresentationStep(false);
              }}
              className="mt-4 w-full rounded-full bg-navy-900 py-3 text-sm font-extrabold text-white transition hover:bg-skyblue-deep disabled:cursor-not-allowed disabled:opacity-50"
            >
              Continue to Registration
            </button>
          </div>
        )}

        {!showPresentationStep && (
        <form
          data-testid="registration-form"
          onSubmit={handleSubmit(submit)}
          className="mt-6 space-y-4"
        >
          <Field label="Full Name" error={errors.full_name}>
            <input
              data-testid="registration-input-fullname"
              className={inputCls}
              placeholder="Your full name"
              {...register("full_name", { required: "Full name is required", minLength: { value: 3, message: "Enter your full name" } })}
            />
          </Field>
          <Field label="Hospital / Institute Name" error={errors.hospital}>
            <input
              data-testid="registration-input-hospital"
              className={inputCls}
              placeholder="Hospital or institute name"
              {...register("hospital", { required: "Hospital / institute name is required" })}
            />
          </Field>
          <Field label="Designation" error={errors.designation}>
            <input
              data-testid="registration-input-designation"
              className={inputCls}
              placeholder="Your designation"
              {...register("designation", { required: "Designation is required" })}
            />
          </Field>
          <Field label="Category" error={errors.category}>
            <SelectWrap
              testid="registration-input-category"
              value={category}
              {...register("category", { required: "Please select a category" })}
            >
              <option value="">Select a category</option>
              {EVENT.categories.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </SelectWrap>
          </Field>

          {category && requiresAcc && (
            <Field label="Accommodation" error={errors.accommodation}>
              <div role="radiogroup" aria-label="Accommodation" className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {(catConfig?.pricing?.length
                  ? catConfig.pricing.filter((p) => p.accommodation).map((p) => ({ id: p.accommodation, label: p.label }))
                  : [
                      { id: "with_accommodation", label: "With Accommodation" },
                      { id: "without_accommodation", label: "Without Accommodation" }
                    ]
                ).map(({ id, label }) => (
                  <label
                    key={id}
                    className={`flex min-h-[48px] cursor-pointer items-center gap-2.5 rounded-xl border px-4 py-3 text-sm font-bold transition ${
                      accommodation === id
                        ? "border-skyblue bg-skyblue/10 text-skyblue-deep"
                        : "border-[#E3EAF3] bg-mist/60 text-slate-600 hover:border-slate-300"
                    }`}
                  >
                    <input data-testid={`accommodation-option-${id}`} type="radio" value={id} className="h-4 w-4 accent-[#DA1F33]" {...register("accommodation", { validate: (v) => (requiresAcc ? (v ? true : "Choose an accommodation option") : true) })} />
                    {label}
                  </label>
                ))}
              </div>
            </Field>
          )}

          {isStudent ? (
            <Field label="Area of Interest" error={errors.area_of_interest}>
              <SelectWrap
                testid="registration-input-area"
                value={watch("area_of_interest")}
                {...register("area_of_interest", { required: "Please select an area of interest" })}
              >
                <option value="">Select an area of interest</option>
                {EVENT.areaOptions.map((a) => (
                  <option key={a} value={a}>{a}</option>
                ))}
              </SelectWrap>
            </Field>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Years of Experience" error={errors.years_experience}>
                <input
                  type="number"
                  min="0"
                  step="1"
                  inputMode="numeric"
                  data-testid="registration-input-experience"
                  className={inputCls}
                  placeholder="e.g. 0"
                  {...register("years_experience", {
                    required: "Years of experience is required",
                    validate: (v) =>
                      (v !== "" && Number.isInteger(Number(v)) && Number(v) >= 0 && Number(v) <= 70) ||
                      "Enter a whole number between 0 and 70"
                  })}
                />
              </Field>
              <Field label="Area of Interest" error={errors.area_of_interest}>
                <SelectWrap
                  testid="registration-input-area"
                  value={watch("area_of_interest")}
                  {...register("area_of_interest", { required: "Please select an area of interest" })}
                >
                  <option value="">Select an area of interest</option>
                  {EVENT.areaOptions.map((a) => (
                    <option key={a} value={a}>{a}</option>
                  ))}
                </SelectWrap>
              </Field>
            </div>
          )}

          {watch("area_of_interest") === "Others" && (
            <Field label="Please Specify Your Area of Specialization" error={errors.area_other}>
              <input
                data-testid="registration-input-area-other"
                className={inputCls}
                placeholder="e.g. Cardiac Imaging Research"
                {...register("area_other", {
                  required: "Please specify your area of specialization",
                  maxLength: { value: 255, message: "Maximum 255 characters" }
                })}
              />
            </Field>
          )}

          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="City" error={errors.city}>
              <input data-testid="registration-input-city" className={inputCls} placeholder="City" {...register("city", { required: "City is required" })} />
            </Field>
            <Field label="State" error={errors.state}>
              <SelectWrap
                testid="registration-input-state"
                value={state}
                {...register("state", { required: "Please select a state" })}
              >
                <option value="">Select a state</option>
                {STATES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
                <option value="Other">Other</option>
              </SelectWrap>
            </Field>
            <Field label="Country" error={errors.country}>
              <SelectWrap
                testid="registration-input-country"
                value={country}
                {...register("country", { required: "Please select a country" })}
              >
                <option value="">Select a country</option>
                {COUNTRIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
                <option value="Other">Other</option>
              </SelectWrap>
            </Field>
          </div>

          <Field label="Email" error={errors.email}>
            <input
              type="email"
              data-testid="registration-input-email"
              className={inputCls}
              placeholder="you@example.com"
              {...register("email", {
                required: "Email is required",
                pattern: { value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/, message: "Enter a valid email address" }
              })}
            />
          </Field>
          <Field label="Phone Number" error={errors.mobile}>
            <input
              type="tel"
              data-testid="registration-input-phone"
              className={inputCls}
              placeholder="+91 98765 43210"
              {...register("mobile", {
                required: "Phone number is required",
                validate: (v) => {
                  const compact = String(v).replace(/[\s\-().]/g, "");
                  return (/^\+?\d{8,15}$/.test(compact) || "Enter a valid phone number (8-15 digits, may start with +)");
                }
              })}
            />
          </Field>

          {checkoutUnavailable && (
            <div role="note" data-testid="category-disabled-note" className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm font-semibold text-amber-700">
              {disabledReason || NOT_AVAILABLE}
            </div>
          )}

          <div data-testid="registration-inclusions-exclusions" className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4">
              <p className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.18em] text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5" /> Registration Inclusions
              </p>
              <p className="mt-1 text-xs font-bold text-navy-900">The registration fee includes:</p>
              <ul className="mt-2 space-y-1.5 text-[13px] leading-relaxed text-slate-700">
                {REGISTRATION_INCLUSIONS.map((item) => (
                  <li key={item} className="flex gap-2">
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />{item}.
                  </li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border border-crimson/20 bg-crimson/5 p-4">
              <p className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.18em] text-crimson">
                <XCircle className="h-3.5 w-3.5" /> Registration Exclusions
              </p>
              <p className="mt-1 text-xs font-bold text-navy-900">The registration fee does not include:</p>
              <ul className="mt-2 space-y-1.5 text-[13px] leading-relaxed text-slate-700">
                {REGISTRATION_EXCLUSIONS.map((item) => (
                  <li key={item} className="flex gap-2">
                    <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-crimson" />{item}.
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <button
            type="submit"
            data-testid="registration-submit-button"
            disabled={busy || checkoutUnavailable}
            className="mt-2 w-full rounded-full bg-crimson py-4 text-base font-extrabold text-white shadow-[0_16px_40px_-12px_rgba(218,31,51,0.6)] transition-transform duration-200 hover:scale-[1.02] hover:bg-crimson-bright active:scale-95 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy && "Creating your registration…"}
            {!busy && comboTotal && `Pay Now ${comboTotal}`}
            {!busy && !comboTotal && "Pay Now"}
          </button>

          <p className="flex items-center justify-center gap-2 text-center text-xs text-slate-500">
            {payModeLabel(cfg)}
          </p>
        </form>
        )}
      </motion.div>
    </div>
  );
};

const payModeLabel = (cfg) => {
  const mode = cfg?.payment_mode;
  if (mode === "razorpay")
    return (
      <>
        <Lock className="h-3.5 w-3.5 text-skyblue-deep" /> Secure checkout by Razorpay — cards, UPI & net banking
      </>
    );
  if (mode === "test")
    return (
      <>
        <ShieldAlert className="h-3.5 w-3.5 text-amber-500" /> Preview test mode — no real payment is taken; Razorpay keys pending
      </>
    );
  return "All fields are required";
};
