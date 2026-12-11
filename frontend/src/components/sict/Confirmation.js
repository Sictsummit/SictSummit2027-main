import { useEffect } from "react";
import { motion } from "framer-motion";
import { BadgeCheck, CheckCircle2, Download, Printer, RotateCcw } from "lucide-react";
import { jsPDF } from "jspdf";
import { EVENT } from "@/constants/event";
import { SICTLogo } from "./brand";
import { ECGLine } from "./motifs";

const fmt = (amountMinor, currency) =>
  currency === "USD"
    ? `USD ${(amountMinor / 100).toLocaleString("en-US", { maximumFractionDigits: 2 })}`
    : `₹${Math.round(amountMinor / 100).toLocaleString("en-IN")}`;

const fmtDate = (iso) => {
  try {
    return (
      new Date(iso).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: true
      }) + " IST"
    );
  } catch (e) {
    return iso;
  }
};

const Row = ({ label, value, testid }) => (
  <div className="flex items-baseline justify-between gap-4 border-b border-[#E3EAF3] py-2.5 last:border-0">
    <dt className="text-xs font-bold uppercase tracking-[0.14em] text-slate-500">{label}</dt>
    <dd data-testid={testid} className="text-right text-sm font-semibold text-navy-900">{value}</dd>
  </div>
);

export const Confirmation = ({ reg, onBack }) => {
  useEffect(() => {
    if (window.__lenis) window.__lenis.scrollTo(0, { immediate: true });
    else window.scrollTo(0, 0);
  }, []);

  const delegateType = reg.accommodation
    ? { with_accommodation: "With Accommodation", without_accommodation: "Without Accommodation" }[reg.accommodation] || reg.accommodation
    : "Standard";

  const details = [
    ["Delegate Full Name", reg.full_name],
    ["Email Address", reg.email],
    ["Mobile Number", reg.mobile],
    ["Organization / Hospital Name", reg.hospital || "—"],
    ["Designation", reg.designation || "—"],
    ["City and State", reg.city && reg.state ? `${reg.city}, ${reg.state}` : reg.city || reg.state || "—"],
    ["Registration Category", reg.category || "—"],
    ["Delegate Type", delegateType],
    ["Registration Fee", reg.fee_amount ? fmt(reg.fee_amount, reg.currency) : "—"],
    ["Payment Method", reg.payment_method || "—"],
    ["Transaction ID / Payment Reference ID", reg.payment_id || "—"],
    ["Event Registration ID", reg.pass_id],
    ["Registration Date", fmtDate(reg.created_at)]
  ];

  const downloadPdf = () => {
    const doc = new jsPDF({ unit: "pt", format: "a4" });
    const W = doc.internal.pageSize.getWidth();

    doc.setFillColor(218, 31, 51);
    doc.rect(0, 0, W, 92, "F");
    doc.setTextColor(255, 255, 255);
    doc.setFont("helvetica", "bolditalic");
    doc.setFontSize(24);
    doc.text("SICT NATIONAL SUMMIT 2027", W / 2, 44, { align: "center" });
    doc.setFont("helvetica", "normal");
    doc.setFontSize(11);
    doc.text("Society of Invasive Cardiovascular Technologists · Fortune Murali Park, Vijayawada", W / 2, 66, { align: "center" });

    doc.setTextColor(15, 35, 80);
    doc.setFont("helvetica", "bold");
    doc.setFontSize(16);
    doc.text("Registration Successful!", 48, 132);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(10);
    doc.setTextColor(100, 116, 139);
    doc.text(`${EVENT.dates} · ${EVENT.venue}`, 48, 150);

    let y = 182;
    details.forEach(([label, value]) => {
      doc.setTextColor(100, 116, 139);
      doc.setFont("helvetica", "bold");
      doc.setFontSize(8);
      doc.text(label.toUpperCase(), 48, y);
      doc.setTextColor(15, 35, 80);
      doc.setFont("helvetica", "normal");
      doc.setFontSize(11);
      doc.text(String(value), 260, y);
      doc.setDrawColor(227, 234, 243);
      doc.line(48, y + 7, W - 48, y + 7);
      y += 30;
    });

    doc.setTextColor(100, 116, 139);
    doc.setFontSize(8);
    doc.text(
      "Organized by the Society of Invasive Cardiovascular Technologists (SICT), Andhra Pradesh, India · Registration help: +91 90595 00445",
      W / 2,
      doc.internal.pageSize.getHeight() - 36,
      { align: "center" }
    );
    doc.save(`SICT-Registration-${reg.pass_id}.pdf`);
  };

  return (
    <div className="print-shell relative min-h-screen overflow-hidden bg-mist px-4 py-14 font-sans text-navy-900 sm:py-20">
      <div className="pointer-events-none absolute left-1/2 top-0 h-[320px] w-[640px] -translate-x-1/2 rounded-full bg-skyblue/10 blur-[130px]" />
      <div className="relative mx-auto flex w-full max-w-xl flex-col items-center">
        <motion.div
          initial={{ opacity: 0, y: 28, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
          data-testid="registration-confirmation-container"
          className="print-pass w-full rounded-3xl border border-[#E3EAF3] bg-white p-8 text-center shadow-[0_30px_90px_-30px_rgba(22,51,110,0.35)] sm:p-10"
        >
          <SICTLogo className="mx-auto h-16 w-auto" />
          <p data-testid="registration-status-chip" className="mt-5 inline-flex items-center gap-2 rounded-full border border-emerald-300 bg-emerald-50 px-4 py-1.5 text-xs font-bold uppercase tracking-[0.2em] text-emerald-600">
            <CheckCircle2 className="h-4 w-4" /> Payment Successful
          </p>
          <h1 className="mt-4 text-4xl font-black uppercase italic tracking-tight text-navy-900 sm:text-5xl">
            Registration Successful!
          </h1>
          <ECGLine className="mx-auto mt-4 h-7 w-56" />
          <div data-testid="confirmation-success-box" className="mt-5 rounded-2xl border border-emerald-300 bg-emerald-50 p-4 text-left">
            <p className="flex items-center gap-2 text-sm font-bold text-emerald-700">
              <CheckCircle2 className="h-4 w-4 shrink-0" /> Payment successful. Your registration is confirmed.
            </p>
            <p className="mt-2 text-sm text-slate-600">
              Event Registration ID:{" "}
              <span data-testid="registration-pass-id" className="font-mono text-base font-bold tracking-[0.08em] text-crimson">
                {reg.pass_id}
              </span>
            </p>
          </div>

          <dl className="mt-8 text-left">
            {details.map(([label, value, testid]) => {
              const tid = {
                "Delegate Full Name": "confirmation-delegate-name",
                "Email Address": "confirmation-delegate-email",
                "Mobile Number": "confirmation-delegate-mobile",
                "Organization / Hospital Name": "confirmation-delegate-hospital",
                Designation: "confirmation-delegate-designation",
                "City and State": "confirmation-delegate-city-state",
                "Registration Category": "confirmation-category",
                "Delegate Type": "confirmation-delegate-type",
                "Registration Fee": "confirmation-fee",
                "Payment Method": "confirmation-payment-method",
                "Transaction ID / Payment Reference ID": "confirmation-transaction-id",
                "Event Registration ID": "confirmation-registration-id",
                "Registration Date": "confirmation-registration-date"
              }[label];
              return <Row key={label} label={label} value={value} testid={tid} />;
            })}
          </dl>

          <p className="mt-6 flex items-center justify-center gap-2 text-xs font-bold uppercase tracking-[0.18em] text-emerald-600" data-testid="confirmation-payment-status-text">
            <BadgeCheck className="h-4 w-4" /> Payment verified — your seat is confirmed
          </p>

          {reg.email_status === "sent" && (
            <p className="mt-3 text-sm leading-relaxed text-slate-600" data-testid="confirmation-email-note">
              A confirmation email containing your registration details has been sent to{" "}
              <span className="font-semibold text-navy-900">{reg.email}</span>.
            </p>
          )}
        </motion.div>

        <div className="no-print mt-6 flex w-full flex-col gap-3 sm:flex-row">
          <button
            data-testid="confirmation-download-pdf-button"
            onClick={downloadPdf}
            className="flex flex-1 items-center justify-center gap-2 rounded-full bg-crimson py-3.5 text-sm font-extrabold text-white transition hover:bg-crimson-bright"
          >
            <Download className="h-4 w-4" /> Download Confirmation
          </button>
          <button
            data-testid="confirmation-print-button"
            onClick={() => window.print()}
            className="flex flex-1 items-center justify-center gap-2 rounded-full border-2 border-skyblue bg-skyblue/10 py-3.5 text-sm font-extrabold text-skyblue-deep transition hover:bg-skyblue hover:text-white"
          >
            <Printer className="h-4 w-4" /> Print Confirmation
          </button>
          <button
            data-testid="registration-close-button"
            onClick={onBack}
            className="flex flex-1 items-center justify-center gap-2 rounded-full border border-navy-800/25 py-3.5 text-sm font-bold text-navy-800 transition hover:border-skyblue hover:text-skyblue-deep"
          >
            <RotateCcw className="h-4 w-4" /> Back
          </button>
        </div>
        <p className="no-print mt-5 text-center text-sm text-slate-500">
          Keep your Event Registration ID <span className="font-mono font-semibold text-navy-900">{reg.pass_id}</span> for any
          queries. For changes, contact the organizing committee on the numbers above.
        </p>
      </div>
    </div>
  );
};
