import { useState } from "react";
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
import { EVENT } from "@/constants/event";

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
            <p className="max-w-md text-sm text-slate-500">
              Organized by the {EVENT.organizer}, {EVENT.state}
            </p>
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
            <p className="text-xs text-slate-400">{EVENT.dates} · {EVENT.venue}</p>
            <p className="text-xs text-slate-400">{EVENT.venueAddress}</p>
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
