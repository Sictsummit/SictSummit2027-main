import { useEffect } from "react";
import { motion } from "framer-motion";
import { BadgeCheck, Printer, RotateCcw } from "lucide-react";
import { EVENT } from "@/constants/event";
import { SICTLogo } from "./brand";
import { ECGLine } from "./motifs";

const Row = ({ label, value, testid }) => (
  <div className="flex items-baseline justify-between gap-4 border-b border-[#E3EAF3] py-2.5 last:border-0">
    <dt className="text-xs font-bold uppercase tracking-[0.18em] text-slate-500">{label}</dt>
    <dd data-testid={testid} className="text-right text-sm font-semibold text-navy-900">{value}</dd>
  </div>
);

export const Confirmation = ({ reg, onBack }) => {
  useEffect(() => {
    if (window.__lenis) window.__lenis.scrollTo(0, { immediate: true });
    else window.scrollTo(0, 0);
  }, []);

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
          <p data-testid="registration-status-chip" className="mt-5 inline-flex items-center gap-2 rounded-full border border-skyblue/40 bg-skyblue/10 px-4 py-1.5 text-xs font-bold uppercase tracking-[0.2em] text-skyblue-deep">
            <BadgeCheck className="h-4 w-4" /> Registration confirmed
          </p>
          <h1 className="mt-4 text-4xl font-black uppercase italic tracking-tight text-navy-900 sm:text-5xl">
            Delegate Pass
          </h1>
          <ECGLine className="mx-auto mt-4 h-7 w-56" />
          <p data-testid="registration-pass-id" className="mt-5 font-mono text-2xl font-bold tracking-[0.12em] text-crimson sm:text-3xl">
            {reg.pass_id}
          </p>

          <dl className="mt-8 text-left">
            <Row label="Delegate" value={reg.full_name} testid="confirmation-delegate-name" />
            <Row label="Hospital / Institute" value={reg.hospital || "—"} testid="confirmation-delegate-hospital" />
            <Row label="Category" value={reg.category || "—"} testid="confirmation-category" />
            {reg.accommodation && (
              <Row
                label="Accommodation"
                value={{ with_accommodation: "With Accommodation", without_accommodation: "Without Accommodation" }[reg.accommodation] || reg.accommodation}
                testid="confirmation-accommodation"
              />
            )}
            <Row label="Email" value={reg.email} testid="confirmation-delegate-email" />
            <Row label="Phone" value={reg.mobile} testid="confirmation-delegate-mobile" />
            <Row label="Event" value={EVENT.name} testid="confirmation-event-name" />
            <Row label="Dates" value={EVENT.dates} testid="confirmation-event-dates" />
            <Row label="Venue" value={EVENT.venue} testid="confirmation-event-venue" />
          </dl>
        </motion.div>

        <div className="no-print mt-6 flex w-full flex-col gap-3 sm:flex-row">
          <button
            data-testid="registration-print-button"
            onClick={() => window.print()}
            className="flex flex-1 items-center justify-center gap-2 rounded-full bg-crimson py-3.5 text-sm font-extrabold text-white transition hover:bg-crimson-bright"
          >
            <Printer className="h-4 w-4" /> Print pass
          </button>
          <button
            data-testid="registration-close-button"
            onClick={onBack}
            className="flex flex-1 items-center justify-center gap-2 rounded-full border border-navy-800/25 py-3.5 text-sm font-bold text-navy-800 transition hover:border-skyblue hover:text-skyblue-deep"
          >
            <RotateCcw className="h-4 w-4" /> Back to the summit page
          </button>
        </div>
        <p className="no-print mt-5 text-center text-sm text-slate-500">
          Keep reference <span className="font-mono font-semibold text-navy-900">{reg.pass_id}</span> for any
          queries. For changes, contact the organizing committee on the numbers above.
        </p>
      </div>
    </div>
  );
};
