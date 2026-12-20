import { useState } from "react";
import { useLenis } from "@/hooks/useLenis";
import { Navbar } from "@/components/sict/Navbar";
import { Hero } from "@/components/sict/Hero";
import { Marquee } from "@/components/sict/Marquee";
import { Details } from "@/components/sict/Details";
import { RegistrationSection, RegistrationModal } from "@/components/sict/RegistrationForm";
import { PaymentPage } from "@/components/sict/PaymentPage";
import { Confirmation } from "@/components/sict/Confirmation";
import { SiteFooter } from "@/components/sict/SiteFooter";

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
      <SiteFooter />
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
