import { SICTLogo } from "./brand";

export const Navbar = ({ onRegister }) => (
  <header className="fixed inset-x-0 top-0 z-50 border-b border-[#E3EAF3] bg-white/85 backdrop-blur-md">
    <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
      <a
        href="/"
        data-testid="nav-brand-logo"
        onClick={(e) => {
          e.preventDefault();
          if (window.__lenis) window.__lenis.scrollTo(0);
          else window.scrollTo({ top: 0, behavior: "smooth" });
        }}
      >
        <SICTLogo className="h-10 w-auto" />
      </a>
      <button
        data-testid="nav-register-button"
        onClick={onRegister}
        className="rounded-full bg-crimson px-5 py-2.5 text-sm font-bold text-white transition-transform duration-200 hover:scale-[1.04] hover:bg-crimson-bright active:scale-95"
      >
        Register Now
      </button>
    </div>
  </header>
);
