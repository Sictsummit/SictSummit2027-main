import { HeartPulse } from "lucide-react";

const ITEMS = [
  "SICT National Summit 2027",
  "Jan 29 – 31 · Fortune Murali Park, Vijayawada",
  "Society of Invasive Cardiovascular Technologists"
];

const Row = ({ hidden = false }) => (
  <div className="flex shrink-0 items-center" aria-hidden={hidden}>
    {ITEMS.map((t, i) => (
      <span key={i} className="flex items-center gap-6 pr-6 sm:gap-10 sm:pr-10">
        <HeartPulse className="h-4 w-4 shrink-0 text-white/80" />
        <span className="whitespace-nowrap text-lg font-bold uppercase italic tracking-wide text-white sm:text-xl">
          {t}
        </span>
      </span>
    ))}
  </div>
);

export const Marquee = () => (
  <div data-testid="summit-marquee" className="relative z-10 overflow-hidden border-y border-[#E3EAF3] bg-crimson py-3">
    <div className="flex w-max animate-marquee">
      <Row />
      <Row hidden />
    </div>
  </div>
);
