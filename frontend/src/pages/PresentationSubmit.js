import { useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, ChevronDown, FileText, Loader2 } from "lucide-react";
import { useLenis } from "@/hooks/useLenis";
import { Navbar } from "@/components/sict/Navbar";
import { SiteFooter } from "@/components/sict/SiteFooter";
import { initPresentationUpload, submitPresentation, uploadPresentationChunk } from "@/lib/api";
import { EVENT, STATES } from "@/constants/event";

const inputCls =
  "w-full rounded-xl border border-[#E3EAF3] bg-mist/60 px-4 py-3 text-base text-navy-900 placeholder:text-slate-400 outline-none transition focus:border-skyblue focus:ring-2 focus:ring-skyblue/25";
const labelCls = "mb-1.5 block text-sm font-bold text-navy-900";
const errCls = "mt-1.5 text-sm font-semibold text-crimson";

const Field = ({ label, error, required = true, children }) => (
  <div>
    <label className={labelCls}>{label}{required && <span className="text-crimson"> *</span>}</label>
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

const MAX_BYTES = 100 * 1024 * 1024;
const ALLOWED_EXT = ["pdf", "ppt", "pptx"];
const SALUTATIONS = ["Mr.", "Ms.", "Mrs.", "Dr.", "Prof."];
const CONTACT_PHONES = ["+91 7729111222", "+91 9666543885", "+91 9885330605"];

const friendly = (e) => {
  const d = e?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg.replace("Value error, ", "");
  return "Something went wrong. Please try again.";
};

async function uploadFileInChunks(file, email, onProgress) {
  const init = await initPresentationUpload({
    email,
    file_name: file.name,
    content_type: file.type || "application/octet-stream",
    size: file.size,
  });
  const total = Math.max(1, Math.ceil(file.size / init.chunk_size));
  for (let i = 0; i < total; i++) {
    const blob = file.slice(i * init.chunk_size, (i + 1) * init.chunk_size);
    let ok = false, lastErr = null;
    for (let attempt = 0; attempt < 3 && !ok; attempt++) {
      try {
        await uploadPresentationChunk(init.upload_id, i, blob);
        ok = true;
      } catch (err) {
        lastErr = err;
        await new Promise((r) => setTimeout(r, 800 * (attempt + 1)));
      }
    }
    if (!ok) throw lastErr;
    onProgress(Math.round(((i + 1) / total) * 100));
  }
  return init.upload_id;
}

export default function PresentationSubmit() {
  useLenis();
  const [registered, setRegistered] = useState("");
  const [international, setInternational] = useState("");
  const [file, setFile] = useState(null);
  const [fileErr, setFileErr] = useState(null);
  const [progress, setProgress] = useState(0);
  const [phase, setPhase] = useState("idle"); // idle | uploading | submitting | success
  const [duplicate, setDuplicate] = useState(null);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const fileRef = useRef(null);
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    setError: setFieldError,
    formState: { errors },
  } = useForm({ mode: "onBlur" });
  const stateValue = watch("state");
  const salutationValue = watch("salutation");

  const [registeredError, setRegisteredError] = useState(null);
  const [internationalError, setInternationalError] = useState(null);
  const pickFile = (f) => {
    setFileErr(null);
    if (!f) { setFile(null); return; }
    const ext = f.name.split(".").pop().toLowerCase();
    if (!ALLOWED_EXT.includes(ext)) {
      setFileErr("Only PDF, PPT or PPTX files are accepted.");
      return;
    }
    if (f.size > MAX_BYTES) {
      setFileErr("The presentation file is larger than 100 MB. Please upload a smaller file.");
      return;
    }
    setFile(f);
  };

  const onSubmit = async (v) => {
    setError(null);
    setDuplicate(null);
    if (!registered) {
      setRegisteredError("Please choose an option");
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    setRegisteredError(null);
    if (!international) {
      setInternationalError("Please choose an option");
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    setInternationalError(null);
    if (international === "no" && (!(v.place || "").trim() || !(v.state || "").trim())) {
      setFieldError("place", { type: "manual", message: "Place is required" });
      setFieldError("state", { type: "manual", message: "Please select a state" });
      document.querySelector('[data-testid="presentation-input-place"]')?.scrollIntoView({ block: "center", behavior: "smooth" });
      return;
    }
    setFileErr(null);
    setPhase(file ? "uploading" : "submitting");
    setProgress(0);
    try {
      let uploadId = "";
      if (file) {
        uploadId = await uploadFileInChunks(file, v.email.trim().toLowerCase(), setProgress);
        setPhase("submitting");
      }
      const res = await submitPresentation({
        email: v.email.trim().toLowerCase(),
        salutation: v.salutation,
        full_name: v.full_name.trim(),
        designation: v.designation.trim(),
        hospital: v.hospital.trim(),
        place: international === "yes" ? "" : v.place.trim(),
        state: international === "yes" ? "" : v.state,
        mobile: v.mobile,
        whatsapp: v.whatsapp,
        registered,
        registration_number: registered === "yes" ? (v.registration_number || "").trim().toUpperCase() : "",
        international,
        presentation_title: v.presentation_title.trim(),
        remarks: (v.remarks || "").trim(),
        upload_id: uploadId,
      });
      setResult(res);
      setPhase("success");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      setPhase("idle");
      const status = e?.response?.status;
      const msg = friendly(e);
      if (status === 409) {
        setDuplicate(msg);
        window.scrollTo({ top: 0, behavior: "smooth" });
      } else if (msg.includes("registration number")) {
        // server-side number check: show it below the field, keep everything else
        setFieldError("registration_number", { type: "server", message: msg });
        document.querySelector('[data-testid="presentation-input-registration-number"]')?.scrollIntoView({ block: "center", behavior: "smooth" });
      } else {
        setError(msg);
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    }
  };

  const busy = phase === "uploading" || phase === "submitting";

  if (phase === "success" && result) {
    return (
      <div className="min-h-screen bg-white font-sans text-navy-900">
        <Navbar onRegister={() => { window.location.href = "/"; }} />
        <main className="mx-auto max-w-3xl px-4 pb-24 pt-28 sm:px-6">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, ease: "easeOut" }}
            data-testid="presentation-success"
            className="rounded-2xl border-2 border-emerald-200 bg-emerald-50 p-8 text-center"
          >
            <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
            <h1 className="mt-4 text-2xl font-extrabold text-navy-900 sm:text-3xl">
              Your presentation has been submitted successfully
            </h1>
            <p className="mt-3 text-base text-slate-600">
              The Scientific Committee will review your presentation and contact you.
            </p>
            <div className="mx-auto mt-6 max-w-md rounded-xl bg-white p-4 text-left text-sm text-slate-600 shadow-sm">
              <p><strong>Presentation:</strong> {result.presentation_title}</p>
              {result.file_name && (
                <p className="mt-1"><strong>Final file:</strong> {result.file_name} ({(result.file_size / 1024 / 1024).toFixed(2)} MB)</p>
              )}
            </div>
          </motion.div>
        </main>
        <SiteFooter />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-white font-sans text-navy-900">
      <Navbar onRegister={() => { window.location.href = "/"; }} />
      <main className="mx-auto max-w-3xl px-4 pb-20 pt-28 sm:px-6">
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, ease: "easeOut" }}
          data-testid="presentation-page"
        >
          <a
            href="/"
            data-testid="presentation-back-button"
            className="inline-flex items-center gap-2 rounded-full border-2 border-skyblue/50 bg-skyblue/5 px-5 py-2.5 text-sm font-bold text-skyblue-deep transition-transform duration-200 hover:scale-[1.03] hover:bg-skyblue/15"
          >
            ← Back to Summit
          </a>
          <p className="text-xs font-bold uppercase tracking-[0.25em] text-skyblue-deep">Scientific Submissions</p>
          <h1 className="mt-3 text-3xl font-extrabold uppercase italic tracking-tight text-navy-900 sm:text-4xl">
            SICT National Summit 2027 - Call for Scientific Presentations
          </h1>
          <div className="mt-4 space-y-1 text-sm font-semibold text-slate-600">
            <p>{EVENT.organizer}</p>
            <p>29-31 January 2027 · {EVENT.venue}</p>
          </div>
          <p className="mt-5 text-base text-slate-600">
            Welcome to the Official Scientific Submission Form for the SICT National Summit 2027.
            We invite you to submit your presentations.
          </p>
          <p className="mt-3 text-sm text-slate-600">
            Contact the Scientific Committee Secretariat at{" "}
            <a href="mailto:sictsummit@gmail.com" data-testid="presentation-contact-email" className="font-bold text-skyblue-deep underline underline-offset-2">sictsummit@gmail.com</a>
            {" "}or{" "}
            {CONTACT_PHONES.map((p, i) => (
              <span key={p}>
                <a href={`tel:${p.replace(/\s/g, "")}`} data-testid={`presentation-contact-phone-${i}`} className="font-bold text-skyblue-deep underline underline-offset-2">{p}</a>
                {i < CONTACT_PHONES.length - 1 ? " / " : ""}
              </span>
            ))}.
          </p>

          {duplicate && (
            <div data-testid="presentation-duplicate-error" role="alert" className="mt-6 flex items-start gap-3 rounded-xl border-2 border-amber-300 bg-amber-50 p-4 text-sm font-semibold text-amber-900">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
              {duplicate}
            </div>
          )}
          {error && (
            <div data-testid="presentation-error" role="alert" className="mt-6 flex items-start gap-3 rounded-xl border-2 border-crimson/30 bg-crimson/5 p-4 text-sm font-semibold text-crimson">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} noValidate className="mt-8 space-y-5">
            <div className="rounded-2xl border border-[#E3EAF3] bg-white p-6 shadow-[0_20px_60px_-30px_rgba(15,42,89,0.25)] sm:p-8">
              <Field label="Email Address" error={errors.email}>
                <input
                  data-testid="presentation-input-email"
                  type="email"
                  placeholder="you@example.com"
                  className={inputCls}
                  {...register("email", { required: "Email address is required", pattern: { value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/, message: "Enter a valid email address" } })}
                />
              </Field>
              <Field label="Salutation" error={errors.salutation}>
                <SelectWrap testid="presentation-input-salutation" value={salutationValue}
                  {...register("salutation", { required: "Please choose a salutation" })}>
                  <option value="">Choose a salutation</option>
                  {SALUTATIONS.map((s) => <option key={s} value={s}>{s}</option>)}
                </SelectWrap>
              </Field>
              <div className="mt-5 grid gap-5 sm:grid-cols-2">
                <Field label="Full Name" error={errors.full_name}>
                  <input data-testid="presentation-input-full-name" placeholder="Dr. Priya Sharma" className={inputCls}
                    {...register("full_name", { required: "Full name is required", minLength: { value: 3, message: "Enter your full name" } })} />
                </Field>
                <Field label="Designation/Role" error={errors.designation}>
                  <input data-testid="presentation-input-designation" placeholder="Cardiac Technologist" className={inputCls}
                    {...register("designation", { required: "Designation is required", minLength: { value: 2, message: "Enter your designation" } })} />
                </Field>
              </div>
              <div className="mt-5">
                <Field label="Hospital/Institution/Organization Name" error={errors.hospital}>
                  <input data-testid="presentation-input-hospital" placeholder="AIIMS" className={inputCls}
                    {...register("hospital", { required: "Hospital or organization is required", minLength: { value: 2, message: "Enter your institution" } })} />
                </Field>
              </div>
              <div className="mt-5">
                <Field label="Are you an international delegate?" error={errors.international}>
                  <div className="flex flex-wrap gap-3">
                    <button type="button" data-testid="presentation-international-yes" onClick={() => { setInternational("yes"); setInternationalError(null); setValue("place", ""); setValue("state", ""); }}
                      className={`rounded-full border-2 px-5 py-2.5 text-sm font-bold transition ${international === "yes" ? "border-skyblue bg-skyblue/10 text-skyblue-deep" : "border-[#E3EAF3] text-slate-500 hover:border-skyblue"}`}>
                      Yes
                    </button>
                    <button type="button" data-testid="presentation-international-no" onClick={() => { setInternational("no"); setInternationalError(null); }}
                      className={`rounded-full border-2 px-5 py-2.5 text-sm font-bold transition ${international === "no" ? "border-skyblue bg-skyblue/10 text-skyblue-deep" : "border-[#E3EAF3] text-slate-500 hover:border-skyblue"}`}>
                      No
                    </button>
                  </div>
                  {internationalError && <p className={errCls} role="alert">{internationalError}</p>}
                </Field>
              </div>
              <div className="mt-5 grid gap-5 sm:grid-cols-2">
                <Field label="Place" error={errors.place}>
                  <input data-testid="presentation-input-place" placeholder={international === "yes" ? "Not required for international delegates" : "Vijayawada"} disabled={international === "yes"} className={`${inputCls} ${international === "yes" ? "opacity-50 cursor-not-allowed" : ""}`}
                    {...register("place", { required: international !== "yes" ? "Place is required" : false, minLength: { value: 2, message: "Enter your place" } })} />
                </Field>
                <Field label="State" error={errors.state}>
                  {international === "yes" ? (
                    <input data-testid="presentation-input-state" disabled placeholder="Not required for international delegates" className={`${inputCls} opacity-50 cursor-not-allowed`} />
                  ) : (
                    <SelectWrap testid="presentation-input-state" value={stateValue} {...register("state", { required: "Please select a state" })}>
                      <option value="">Select a state</option>
                      {STATES.map((s) => <option key={s} value={s}>{s}</option>)}
                      <option value="Other">Other</option>
                    </SelectWrap>
                  )}
                </Field>
              </div>
              <div className="mt-5 grid gap-5 sm:grid-cols-2">
                <Field label="Mobile Number (10 digits)" error={errors.mobile}>
                  <input data-testid="presentation-input-mobile" inputMode="numeric" maxLength={10} placeholder="9876543210" className={inputCls}
                    {...register("mobile", { required: "Mobile number is required", pattern: { value: /^\d{10}$/, message: "Enter exactly 10 digits" } })} />
                </Field>
                <Field label="WhatsApp Number (10 digits)" error={errors.whatsapp}>
                  <input data-testid="presentation-input-whatsapp" inputMode="numeric" maxLength={10} placeholder="9876543210" className={inputCls}
                    {...register("whatsapp", { required: "WhatsApp number is required", pattern: { value: /^\d{10}$/, message: "Enter exactly 10 digits" } })} />
                </Field>
              </div>
              <div className="mt-5">
                <Field label="Have you registered for SICT National Summit 2027?" error={errors.registered}>
                  <div className="flex flex-wrap gap-3">
                    <button type="button" data-testid="presentation-registered-yes" onClick={() => { setRegistered("yes"); setRegisteredError(null); }}
                      className={`rounded-full border-2 px-5 py-2.5 text-sm font-bold transition ${registered === "yes" ? "border-skyblue bg-skyblue/10 text-skyblue-deep" : "border-[#E3EAF3] text-slate-500 hover:border-skyblue"}`}>
                      Yes, I have
                    </button>
                    <button type="button" data-testid="presentation-registered-not-yet" onClick={() => { setRegistered("not_yet"); setRegisteredError(null); setValue("registration_number", ""); }}
                      className={`rounded-full border-2 px-5 py-2.5 text-sm font-bold transition ${registered === "not_yet" ? "border-skyblue bg-skyblue/10 text-skyblue-deep" : "border-[#E3EAF3] text-slate-500 hover:border-skyblue"}`}>
                      Not yet
                    </button>
                  </div>
                  {registeredError && <p className={errCls} role="alert">{registeredError}</p>}
                </Field>
                {registered === "yes" && (
                  <div className="mt-4">
                    <Field label="SICT Registration Number" error={errors.registration_number}>
                      <div className="flex items-stretch">
                        <span className="flex items-center rounded-l-xl border border-r-0 border-[#E3EAF3] bg-mist px-3 text-sm font-bold text-slate-500 select-none" data-testid="presentation-reg-prefix">SICT27-</span>
                        <input
                          data-testid="presentation-input-registration-number"
                          placeholder="XXXXXX"
                          maxLength={6}
                          inputMode="text"
                          autoCapitalize="characters"
                          autoComplete="off"
                          className={`${inputCls} rounded-l-none font-mono uppercase tracking-widest`}
                          style={{ textTransform: "uppercase" }}
                          {...register("registration_number", {
                            required: "Please enter your SICT Registration Number.",
                            pattern: { value: /^[A-Za-z0-9]{6}$/, message: "Registration number must be exactly 6 letters or numbers." },
                            setValueAs: (x) => (x || "").toString().trim().toUpperCase(),
                          })}
                        />
                      </div>
                      <p className="mt-1.5 text-xs text-slate-400" data-testid="presentation-reg-instruction">
                        Enter only the last 6 characters of your registration number. SICT27- is already included.
                      </p>
                    </Field>
                  </div>
                )}
              </div>
              <div className="mt-5">
                <Field label="Presentation Title" error={errors.presentation_title}>
                  <input data-testid="presentation-input-title" placeholder="Coronary Imaging in the Cath Lab" className={inputCls}
                    {...register("presentation_title", { required: "Presentation title is required", minLength: { value: 5, message: "Enter a descriptive title" }, maxLength: { value: 300, message: "Title is too long" } })} />
                </Field>
              </div>
              <div className="mt-5">
                <Field label="Additional Remarks" required={false} error={errors.remarks}>
                  <textarea data-testid="presentation-input-remarks" rows={3} placeholder="Anything the Scientific Committee should know (optional)" className={`${inputCls} resize-y`}
                    {...register("remarks", { maxLength: { value: 2000, message: "Remarks are too long" } })} />
                </Field>
              </div>
              <div className="mt-5">
                <Field label="Upload your presentation (optional)" required={false} error={fileErr}>
                  <input
                    ref={fileRef}
                    data-testid="presentation-file-input"
                    type="file"
                    accept=".pdf,.ppt,.pptx"
                    onChange={(e) => pickFile(e.target.files?.[0])}
                    className="block w-full cursor-pointer rounded-xl border border-[#E3EAF3] bg-mist/60 px-4 py-3 text-sm text-slate-500 file:mr-4 file:cursor-pointer file:rounded-full file:border-0 file:bg-skyblue/10 file:px-4 file:py-2 file:text-sm file:font-bold file:text-skyblue-deep"
                  />
                  <p className="mt-1.5 text-xs text-slate-400">Optional - one PDF, PPT or PPTX file, up to 100 MB</p>
                  {file && (
                    <div data-testid="presentation-file-chip" className="mt-2 flex flex-wrap items-center gap-2 rounded-xl border border-[#E3EAF3] bg-mist/40 p-3">
                      <FileText className="h-4 w-4 shrink-0 text-skyblue-deep" />
                      <span className="text-sm font-semibold text-navy-900">{file.name} ({(file.size / 1024 / 1024).toFixed(2)} MB)</span>
                      <span className="ml-auto flex gap-2">
                        <button type="button" data-testid="presentation-replace-file" onClick={() => fileRef.current?.click()}
                          className="rounded-full border border-skyblue px-3 py-1 text-xs font-bold text-skyblue-deep transition hover:bg-skyblue/10">
                          Replace file
                        </button>
                        <button type="button" data-testid="presentation-remove-file" onClick={() => { setFile(null); setFileErr(null); if (fileRef.current) fileRef.current.value = ""; }}
                          className="rounded-full border border-crimson/40 px-3 py-1 text-xs font-bold text-crimson transition hover:bg-crimson/10">
                          Remove file
                        </button>
                      </span>
                    </div>
                  )}
                </Field>
              </div>
            </div>

            {(phase === "uploading" || phase === "submitting") && (
              <div data-testid="presentation-upload-progress" className="rounded-xl border border-skyblue/30 bg-skyblue/5 p-4">
                <p className="flex items-center gap-2 text-sm font-bold text-skyblue-deep">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  {phase === "uploading" ? `Uploading your presentation… ${progress}%` : "Saving your submission…"}
                </p>
                {phase === "uploading" && (
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-skyblue/15">
                    <div className="h-full rounded-full bg-skyblue transition-all duration-300" style={{ width: `${progress}%` }} />
                  </div>
                )}
              </div>
            )}

            <button
              type="submit"
              data-testid="presentation-submit-button"
              disabled={busy}
              className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-crimson px-10 py-4 text-base font-extrabold text-white shadow-[0_16px_40px_-12px_rgba(218,31,51,0.6)] transition-transform duration-200 hover:scale-[1.02] hover:bg-crimson-bright active:scale-95 disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
            >
              {busy ? "Submitting…" : "Submit Presentation"}
            </button>
          </form>
        </motion.div>
      </main>
      <SiteFooter />
    </div>
  );
}
