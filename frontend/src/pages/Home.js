import { useState } from "react";
import { Link } from "react-router-dom";
import { Mail } from "lucide-react";
import { useLenis } from "@/hooks/useLenis";
import { Navbar } from "@/components/sict/Navbar";
import { Hero } from "@/components/sict/Hero";
import { Marquee } from "@/components/sict/Marquee";
import { Details } from "@/components/sict/Details";
import { RegistrationSection, RegistrationModal } from "@/components/sict/RegistrationForm";
import { PaymentPage } from "@/components/sict/PaymentPage";
import { Confirmation } from "@/components/sict/Confirmation";
import { SICTLogo } from "@/components/sict/brand";
import { SwooshBottom } from "@/components/sict/motifs";
import { EVENT, SICT_ORG_LOGO } from "@/constants/event";

export default function Home() {
  useLenis();
  const [confirmed, setConfirmed] = useState(null);
  const [payment, setPayment] = useState(null);
  const [modal, setModal] = useState({ open: false, category: null });
  const [prefill, setPrefill] = useState(null);

  const openModal = (category = null) => setModal({ open: true, category: category || null });
  const closeModal = () => setModal({ open: false, category: null });

  if (confirmed) return <Confirmation reg={confirmed} onBack={() => setConfirmed(null)} />;

  if (payment) {
    return (
      <PaymentPage
        data={payment}
        onConfirmed={setConfirmed}
        onCancel={() => setPayment(null)}
      />
    );
  }

  return (
    <div className="relative min-h-screen overflow-x-clip bg-white font-sans text-navy-900">
      <Navbar onRegister={() => openModal()} />
      <main>
        <Hero onRegister={() => openModal()} />
        <Marquee />
        <Details onRegister={openModal} />
        <RegistrationSection onRegister={() => openModal()} />
      </main>
      <div className="relative">
        <footer className="relative z-10 border-t border-[#E3EAF3] pb-44 pt-10 sm:pb-52">
          <div className="mx-auto flex max-w-6xl flex-col items-center gap-4 px-4 text-center sm:px-6">
            <SICTLogo className="h-12 w-auto" />
            <div className="flex flex-wrap items-center justify-center gap-3" data-testid="footer-organizer-identity">
              <img
                src={SICT_ORG_LOGO}
                alt="SICT — Society of Invasive Cardiovascular Technologists"
                data-testid="sict-org-logo-footer"
                className="h-12 w-12 shrink-0 rounded-lg border border-[#E3EAF3] bg-white object-contain"
              />
              <p className="max-w-md text-left text-sm text-slate-500">
                Organized by the {EVENT.organizer}, {EVENT.state}
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-sm">
              {EVENT.contacts.map((c) => (
                <a
                  key={c.tel}
                  href={`tel:${c.tel}`}
                  className="font-semibold text-slate-600 transition hover:text-skyblue-deep"
                >
                  {c.name.replace("Mr ", "")}: {c.phone}
                </a>
              ))}
            </div>
            <a
              data-testid="footer-official-email"
              href="mailto:sictsummit@gmail.com"
              className="inline-flex items-center gap-2 rounded-full border border-skyblue/40 bg-skyblue/10 px-5 py-2.5 text-sm font-extrabold text-skyblue-deep shadow-[0_10px_30px_-14px_rgba(22,110,180,0.45)] transition-transform duration-200 hover:scale-[1.03] hover:bg-skyblue/20"
            >
              <Mail className="h-4 w-4" />
              Official Summit Email:&nbsp;<span className="underline underline-offset-2">sictsummit@gmail.com</span>
            </a>
            <p className="text-xs text-slate-400">{EVENT.dates} · {EVENT.venue}</p>
            <p className="text-xs text-slate-400">{EVENT.venueAddress}</p>
            <div className="mt-2 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-xs font-semibold text-slate-500">
              <Link to="/terms" data-testid="footer-terms-link" className="transition hover:text-skyblue-deep">Terms &amp; Conditions</Link>
              <Link to="/privacy" data-testid="footer-privacy-link" className="transition hover:text-skyblue-deep">Privacy Policy</Link>
              <Link to="/cancellation-refund" data-testid="footer-refund-link" className="transition hover:text-skyblue-deep">Cancellation &amp; Refund Policy</Link>
            </div>
            <p className="mt-4 text-xs text-slate-400" data-testid="footer-credit">
              Crafted by:{' '}
              <a
                data-testid="footer-credit-link"
                href="https://www.digitalnyne.com"
                target="_blank"
                rel="noopener noreferrer"
                className="font-semibold text-slate-500 underline underline-offset-2 transition hover:text-skyblue-deep"
              >
                Digitalnyne Growth Studio
              </a>
            </p>
          </div>
        </footer>
        <SwooshBottom />
      </div>
      {modal.open && (
        <RegistrationModal
          open={modal.open}
          initialCategory={modal.category}
          onClose={closeModal}
          onConfirmed={setConfirmed}
          onProceed={(data) => {
            closeModal();
            setPayment(data);
          }}
          prefill={prefill}
          onSavePrefill={setPrefill}
        />
      )}
    </div>
  );
}
