import { useEffect } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ShieldAlert } from "lucide-react";
import { EVENT } from "@/constants/event";

// Structured legal pages for gateway review (Razorpay) and site footer.
// The policy content itself must come from the organizer — every section
// carries an explicit placeholder instead of invented terms.

const ORGANIZER_NOTE =
  "To be confirmed by the organizer. The organizing committee must supply the final wording before this page is used in official communications.";

const CONTENT = {
  terms: {
    title: "Terms and Conditions",
    intro: "Terms governing registration for and participation in the SICT National Summit 2027.",
    sections: [
      { h: "About the event", b: [`The SICT National Summit 2027 is organized by the ${EVENT.organizer}, ${EVENT.state}. The summit runs ${EVENT.dates} at ${EVENT.venue}, ${EVENT.venueAddress}.`] },
      { h: "Registration", b: ["Each registration is personal to one delegate and is tied to the email address used at registration. Delegate passes are issued after successful payment verification.", ORGANIZER_NOTE] },
      { h: "Fees and taxes", b: ["Registration fees are shown on the registration form and include applicable GST. The amount shown on the Pay Now button is the full amount payable."] },
      { h: "Use of the site", b: ["The site may be used to view summit details and to register as a delegate. Misuse, automated bulk registration, or interference with the payment flow is not permitted.", ORGANIZER_NOTE] },
      { h: "Programme changes", b: [ORGANIZER_NOTE] },
      { h: "Governing terms", b: [ORGANIZER_NOTE] },
    ],
  },
  privacy: {
    title: "Privacy Policy",
    intro: "How registration data is collected, used and protected for the SICT National Summit 2027.",
    sections: [
      { h: "What we collect", b: ["When you register we collect your name, hospital/institute, designation, category, years of experience, areas of interest, case-presentation preference, city, state, country, email address and phone number, plus the payment status of your registration."] },
      { h: "Why we collect it", b: ["Data is used to issue delegate passes, communicate registration and payment confirmations, plan summit sessions and meals, and contact delegates about the event.", ORGANIZER_NOTE] },
      { h: "Payments", b: ["Payments are processed by our payment gateway (Razorpay). Card and UPI credentials are entered directly into the gateway's secure checkout and are never stored on our servers."] },
      { h: "Emails", b: ["A confirmation email is sent to the delegate's own address after successful payment, and a notification is sent to the organizing committee."] },
      { h: "Data storage and retention", b: [ORGANIZER_NOTE] },
      { h: "Your rights and contact", b: [ORGANIZER_NOTE] },
    ],
  },
  refund: {
    title: "Cancellation / Refund Policy",
    intro: "Cancellation, substitution and refund terms for SICT National Summit 2027 registrations.",
    sections: [
      { h: "Cancellation by a delegate", b: [ORGANIZER_NOTE] },
      { h: "Refund window and method", b: [ORGANIZER_NOTE] },
      { h: "Substitutions", b: [ORGANIZER_NOTE] },
      { h: "Accommodation cancellations", b: ["Accommodation is offered with selected registration categories. Hotel check-in is at 2:00 PM and check-out is at 12:00 PM (noon). For early check-out, please contact the event administrators.", ORGANIZER_NOTE] },
      { h: "Cancellation of the event", b: [ORGANIZER_NOTE] },
      { h: "How to request a cancellation or refund", b: [`Contact the organizing committee using the numbers on the site contact section, quoting the delegate's Registration ID (SICT27-…).`, ORGANIZER_NOTE] },
    ],
  },
};

export default function LegalPage({ kind }) {
  const page = CONTENT[kind] || CONTENT.terms;
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [kind]);
  return (
    <div className="min-h-screen bg-white font-sans text-navy-900">
      <header className="border-b border-[#E3EAF3] bg-mist/50">
        <div className="mx-auto flex max-w-3xl flex-col gap-3 px-4 py-10 sm:px-6 sm:py-14">
          <Link
            to="/"
            data-testid="legal-back-link"
            className="inline-flex w-fit items-center gap-1.5 text-sm font-bold text-skyblue-deep transition hover:underline"
          >
            <ArrowLeft className="h-4 w-4" /> Back to the summit
          </Link>
          <h1 data-testid="legal-title" className="text-3xl font-extrabold tracking-tight sm:text-4xl">{page.title}</h1>
          <p className="text-sm text-slate-500">{EVENT.dates} · {EVENT.venue}, {EVENT.venueAddress}</p>
          <p className="max-w-2xl text-base text-slate-600">{page.intro}</p>
          <p className="text-xs text-slate-400">Last updated: December 10, 2026</p>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
        <div className="mb-8 flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm font-semibold text-amber-700" data-testid="legal-organizer-note">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
          <p>Draft for gateway review — sections marked “To be confirmed by the organizer” need the organizing committee’s final wording before publishing.</p>
        </div>
        <div className="space-y-8">
          {page.sections.map((s) => (
            <section key={s.h}>
              <h2 className="text-lg font-extrabold text-navy-900 sm:text-xl">{s.h}</h2>
              <div className="mt-2 space-y-2">
                {s.b.map((p, i) => (
                  <p key={i} className="text-sm leading-relaxed text-slate-600 sm:text-base">{p}</p>
                ))}
              </div>
            </section>
          ))}
        </div>
        <div className="mt-12 border-t border-[#E3EAF3] pt-6 text-sm text-slate-500">
          <p className="font-bold text-navy-900">{EVENT.organizer}</p>
          <p className="mt-1">{EVENT.venueAddress}</p>
          <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs font-semibold text-skyblue-deep">
            <Link to="/terms" className="hover:underline">Terms &amp; Conditions</Link>
            <Link to="/privacy" className="hover:underline">Privacy Policy</Link>
            <Link to="/cancellation-refund" className="hover:underline">Cancellation / Refund Policy</Link>
          </div>
        </div>
      </main>
    </div>
  );
}
