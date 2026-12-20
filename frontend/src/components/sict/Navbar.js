import { SICTLogo } from "./brand";

export const Navbar = ({ onRegister }) => (
  <header className="fixed inset-x-0 top-0 z-50 border-b border-[#E3EAF3] bg-white/85 backdrop-blur-md">
    <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-2 px-4 sm:px-6">
      <a
        href="/"
        data-testid="nav-brand-logo"
        onClick={(e) => {
          if (window.location.pathname !== "/") return; // navigate home normally on other pages
          e.preventDefault();
          if (window.__lenis) window.__lenis.scrollTo(0);
          else window.scrollTo({ top: 0, behavior: "smooth" });
        }}
      >
        <SICTLogo className="h-10 w-auto" />
      </a>
      <div className="flex shrink-0 items-center gap-2 sm:gap-3">
        <a
          href="/submit-presentation"
          target="_blank"
          rel="noopener noreferrer"
          data-testid="nav-submit-presentation"
          className="inline-flex items-center rounded-full border-2 border-skyblue bg-white px-3 py-2 text-xs font-bold text-skyblue-deep transition-transform duration-200 hover:scale-[1.04] hover:bg-skyblue/10 active:scale-95 sm:px-5 sm:py-2.5 sm:text-sm"
        >
          Submit Presentation
        </a>
        <button
          data-testid="nav-register-button"
          onClick={onRegister}
          className="rounded-full bg-crimson px-3 py-2 text-xs font-bold text-white transition-transform duration-200 hover:scale-[1.04] hover:bg-crimson-bright active:scale-95 sm:px-5 sm:py-2.5 sm:text-sm"
        >
          Register Now
        </button>
      </div>
    </div>
  </header>
);
