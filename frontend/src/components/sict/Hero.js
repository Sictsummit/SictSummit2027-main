import { useEffect, useRef, useState } from "react";
import { motion, useScroll, useTransform } from "framer-motion";
import { Calendar, FileText, MapPin, Navigation } from "lucide-react";
import { EVENT } from "@/constants/event";
import { ECGLine, StentGlobe } from "./motifs";

const line = {
  hidden: { y: "112%" },
  show: (i) => ({
    y: "0%",
    transition: { delay: 0.2 + i * 0.16, duration: 0.9, ease: [0.22, 1, 0.36, 1] }
  })
};

const fade = {
  hidden: { opacity: 0, y: 16 },
  show: (i) => ({ opacity: 1, y: 0, transition: { delay: 0.6 + i * 0.12, duration: 0.6, ease: "easeOut" } })
};

const Countdown = () => {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const diff = Math.max(0, new Date(EVENT.countdownTarget).getTime() - now);
  const cells = [
    [Math.floor(diff / 86400000), "days"],
    [Math.floor(diff / 3600000) % 24, "hrs"],
    [Math.floor(diff / 60000) % 60, "min"],
    [Math.floor(diff / 1000) % 60, "sec"]
  ];
  return (
    <div data-testid="hero-countdown" className="flex items-start gap-3 sm:gap-4">
      {cells.map(([v, l], i) => (
        <div key={l} className="flex items-start gap-3 sm:gap-4">
          <div className="flex flex-col items-center">
            <span className="font-mono text-2xl font-bold text-navy-900 sm:text-3xl">
              {String(v).padStart(2, "0")}
            </span>
            <span className="mt-1 text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-500">{l}</span>
          </div>
          {i < cells.length - 1 && <span className="font-mono text-2xl text-slate-300 sm:text-3xl">:</span>}
        </div>
      ))}
    </div>
  );
};

export const PosterFrame = ({ className = "" }) => {
  const ref = useRef(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], [-20, 20]);
  return (
    <motion.figure ref={ref} style={{ y }} data-testid="hero-poster-preview" className={className}>
      <div className="relative rounded-2xl border border-[#E3EAF3] bg-white p-2 shadow-[0_30px_80px_-30px_rgba(22,51,110,0.3)]">
        <img
          src={EVENT.posterUrl}
          alt="Official SICT National Summit 2027 poster"
          className="w-full rounded-xl"
          loading="lazy"
        />
        <div className="pointer-events-none absolute inset-0 rounded-2xl bg-gradient-to-tr from-transparent via-transparent to-skyblue/15" />
      </div>
      <figcaption className="mt-3 text-center text-[11px] font-bold uppercase tracking-[0.25em] text-slate-400">
        Official summit poster
      </figcaption>
    </motion.figure>
  );
};

const Chip = ({ icon: Icon, children, testid }) => (
  <span
    data-testid={testid}
    className="inline-flex items-center gap-2 rounded-full border border-[#E3EAF3] bg-mist px-4 py-2 text-sm font-semibold text-navy-800"
  >
    <Icon className="h-4 w-4 shrink-0 text-skyblue" />
    {children}
  </span>
);

export const Hero = ({ onRegister }) => (
  <section className="grain relative overflow-hidden bg-white pb-20 pt-24 sm:pt-28 lg:pb-24">
    <div
      className="absolute inset-0"
      style={{
        backgroundImage:
          "linear-gradient(rgba(22,51,110,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(22,51,110,0.05) 1px, transparent 1px)",
        backgroundSize: "56px 56px"
      }}
    />
    <div className="pointer-events-none absolute -right-24 top-10 h-[420px] w-[420px] rounded-full bg-skyblue/10 blur-[120px]" />
    <div className="pointer-events-none absolute -left-24 bottom-0 h-[360px] w-[360px] rounded-full bg-crimson/5 blur-[110px]" />
    <StentGlobe className="pointer-events-none absolute -right-16 top-24 hidden h-72 w-72 opacity-50 lg:block" />

    <div className="relative mx-auto grid max-w-6xl gap-12 px-4 sm:px-6 lg:grid-cols-12 lg:gap-10">
      <div className="lg:col-span-7">
        <motion.p
          variants={fade}
          custom={0}
          initial="hidden"
          animate="show"
          className="text-xs font-bold uppercase tracking-[0.22em] text-skyblue-deep sm:text-sm"
        >
          Society of Invasive Cardiovascular Technologists · Andhra Pradesh, India
        </motion.p>

        <h1 className="mt-5 font-sans text-5xl font-black uppercase italic leading-[0.95] tracking-tight sm:text-6xl lg:text-7xl">
          <span className="block overflow-hidden">
            <motion.span variants={line} custom={0} initial="hidden" animate="show" className="block text-navy-900">
              SICT
            </motion.span>
          </span>
          <span className="block overflow-hidden">
            <motion.span variants={line} custom={1} initial="hidden" animate="show" className="block text-navy-800">
              National Summit
            </motion.span>
          </span>
          <span className="block overflow-hidden pb-1">
            <motion.span variants={line} custom={2} initial="hidden" animate="show" className="block text-crimson">
              2027
            </motion.span>
          </span>
        </h1>

        <motion.div variants={fade} custom={1} initial="hidden" animate="show" className="mt-2">
          <ECGLine className="h-8 w-56 sm:w-72" />
        </motion.div>

        <motion.p variants={fade} custom={2} initial="hidden" animate="show" className="mt-6 max-w-xl text-base text-slate-600 sm:text-lg">
          The national summit of the Society of Invasive Cardiovascular Technologists - three days of
          learning, live demonstrations and peer exchange.
        </motion.p>

        <motion.div variants={fade} custom={3} initial="hidden" animate="show" className="mt-7 flex flex-wrap items-center gap-2.5">
          <Chip icon={Calendar} testid="event-details-dates">{EVENT.dates}</Chip>
          <span
            data-testid="event-details-venue"
            className="inline-flex items-center gap-2 rounded-full border-2 border-skyblue/60 bg-skyblue/10 px-4 py-2 text-sm font-bold text-navy-900"
          >
            <MapPin className="h-4 w-4 shrink-0 text-skyblue-deep" />
            {EVENT.venue}
          </span>
          <a
            data-testid="get-directions-hero"
            href={EVENT.directionsUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-skyblue bg-white px-5 py-2.5 text-sm font-extrabold text-skyblue-deep shadow-[0_10px_24px_-12px_rgba(30,155,233,0.6)] transition hover:bg-skyblue hover:text-white"
          >
            <Navigation className="h-4 w-4 shrink-0" /> Get Directions
          </a>
        </motion.div>

        <motion.div variants={fade} custom={4} initial="hidden" animate="show" className="mt-8 flex flex-wrap items-center gap-4">
          <button
            data-testid="hero-register-button"
            onClick={onRegister}
            className="rounded-full bg-crimson px-8 py-4 text-base font-extrabold text-white shadow-[0_16px_40px_-12px_rgba(218,31,51,0.6)] transition-transform duration-200 hover:scale-[1.04] hover:bg-crimson-bright active:scale-95"
          >
            Register Now
          </button>
          <a
            data-testid="submit-presentation-button"
            href="/submit-presentation"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-full bg-skyblue px-6 py-4 text-sm font-extrabold text-white shadow-[0_16px_40px_-12px_rgba(30,155,233,0.6)] transition-transform duration-200 hover:scale-[1.04] hover:bg-skyblue-deep active:scale-95"
          >
            <FileText className="h-4 w-4 shrink-0" /> Submit Presentation
          </a>
          <button
            onClick={() => (window.__lenis ? window.__lenis.scrollTo("#details", { offset: -72 }) : document.getElementById("details")?.scrollIntoView({ behavior: "smooth" }))}
            className="rounded-full border border-navy-800/25 px-6 py-4 text-sm font-bold text-navy-800 transition hover:border-skyblue hover:text-skyblue-deep"
          >
            Event details
          </button>
        </motion.div>

        <motion.div variants={fade} custom={5} initial="hidden" animate="show" className="mt-10">
          <p className="mb-3 text-[11px] font-bold uppercase tracking-[0.25em] text-slate-500">
            Summit begins in
          </p>
          <Countdown />
        </motion.div>
      </div>

      <div className="hidden lg:col-span-5 lg:block">
        <PosterFrame className="rotate-1" />
      </div>
      <div className="lg:hidden">
        <PosterFrame />
      </div>
    </div>
  </section>
);
