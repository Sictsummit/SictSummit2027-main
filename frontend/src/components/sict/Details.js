import { motion } from "framer-motion";
import {
  Building2,
  CalendarDays,
  GraduationCap,
  Mail,
  MapPin,
  MonitorPlay,
  Navigation,
  Phone,
  Presentation,
  Stethoscope,
  Users,
  Wrench
} from "lucide-react";
import { EVENT, SICT_ORG_LOGO } from "@/constants/event";

const reveal = {
  hidden: { opacity: 0, y: 24 },
  show: (i) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.08, duration: 0.6, ease: "easeOut" }
  })
};

const INSIDE_ITEMS = [
  { icon: MonitorPlay, text: "Live cath-lab demonstrations" },
  { icon: Presentation, text: "Faculty sessions & case discussions" },
  { icon: Wrench, text: "Hands-on technique workshops" },
  { icon: Users, text: "Networking with peers & industry" }
];

const AUDIENCES = [
  {
    key: "student",
    category: "Student-Cardiovascular Technology",
    cta: "Register as Student",
    icon: GraduationCap,
    title: "For Students",
    description:
      "Starting out in cardiovascular technology? Learn directly from senior technologists, watch live demonstrations and build a strong foundation for your cath-lab career."
  },
  {
    key: "cathlab",
    category: "Cardiovascular Technologist",
    cta: "Register as Cardiovascular Technologist",
    icon: Stethoscope,
    title: "For Cath Lab Technologists",
    description:
      "Deepen your practice with sessions on the latest devices, techniques and troubleshooting — and swap notes with technologists from hospitals across India."
  },
  {
    key: "industry",
    category: "Industry Partner",
    cta: "Register as Industry Partner",
    icon: Building2,
    title: "For Industry Partners",
    description:
      "Engage directly with the cath-lab community — present your technology, meet the people who use it every day and support the summit as an industry partner."
  }
];

const Card = ({ icon: Icon, label, index = 0, className = "", children }) => (
  <motion.div
    variants={reveal}
    custom={index}
    initial="hidden"
    whileInView="show"
    viewport={{ once: true, amount: 0.15 }}
    className={`rounded-2xl border border-[#E3EAF3] bg-white p-6 shadow-[0_14px_40px_-24px_rgba(22,51,110,0.25)] ${className}`}
  >
    <span className="grid h-10 w-10 place-items-center rounded-lg border border-skyblue/30 bg-skyblue/10">
      <Icon className="h-5 w-5 text-skyblue-deep" />
    </span>
    <p className="mt-4 text-[11px] font-bold uppercase tracking-[0.22em] text-slate-500">{label}</p>
    <div className="mt-2">{children}</div>
  </motion.div>
);

export const Details = ({ onRegister }) => (
  <section id="details" className="relative bg-mist py-20 sm:py-24">
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <motion.div variants={reveal} custom={0} initial="hidden" whileInView="show" viewport={{ once: true, amount: 0.15 }}>
        <p className="text-xs font-bold uppercase tracking-[0.25em] text-skyblue-deep">At a glance</p>
        <h2 className="mt-3 text-3xl font-extrabold uppercase italic tracking-tight text-navy-900 sm:text-4xl lg:text-5xl">
          Event <span className="text-crimson">Details</span>
        </h2>
      </motion.div>

      <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Card icon={CalendarDays} label="Dates" index={1} className="sm:col-span-2">
          <p className="text-2xl font-bold tracking-tight text-navy-900 sm:text-3xl" data-testid="event-details-dates">
            {EVENT.dates}
          </p>
          <p className="mt-2 text-sm text-slate-500">Three days · sessions across the full summit</p>
          <p className="mt-6 text-[11px] font-bold uppercase tracking-[0.22em] text-slate-500">
            What's inside the summit
          </p>
          <ul className="mt-3 grid gap-2.5 sm:grid-cols-2">
            {INSIDE_ITEMS.map(({ icon: Icon, text }) => (
              <li key={text} data-testid="whats-inside-item" className="flex items-center gap-2.5 rounded-xl border border-[#E3EAF3] bg-mist/70 px-3.5 py-2.5 text-sm font-semibold text-navy-900">
                <Icon className="h-4 w-4 shrink-0 text-crimson" />
                {text}
              </li>
            ))}
          </ul>
        </Card>

        <motion.div
          variants={reveal}
          custom={2}
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.15 }}
          className="overflow-hidden rounded-2xl border border-[#E3EAF3] bg-white shadow-[0_14px_40px_-24px_rgba(22,51,110,0.25)]"
        >
          <div className="relative h-48 w-full overflow-hidden" data-testid="venue-photo">
            <img
              src={EVENT.venuePhotoUrl}
              alt="Fortune Murali Park hotel, Vijayawada"
              className="h-full w-full object-cover"
              loading="lazy"
            />
          </div>
          <div className="p-6">
            <img
              src={EVENT.venueLogoUrl}
              alt="Fortune Murali Park — Member ITC Hotels' Group"
              className="h-14 w-auto"
              data-testid="venue-logo"
              loading="lazy"
            />
            <p className="mt-4 text-[11px] font-bold uppercase tracking-[0.22em] text-slate-500">Venue</p>
            <p className="mt-2 text-2xl font-bold tracking-tight text-navy-900" data-testid="event-details-venue">
              {EVENT.venue}
            </p>
            <p className="mt-2 text-sm text-slate-500">{EVENT.venueAddress}</p>
            <a
              data-testid="get-directions-details"
              href={EVENT.directionsUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-5 flex min-h-[48px] items-center justify-center gap-2 rounded-full border-2 border-skyblue bg-skyblue/10 px-5 py-3 text-sm font-extrabold text-skyblue-deep transition hover:bg-skyblue hover:text-white"
            >
              <Navigation className="h-4 w-4 shrink-0" /> Get Directions
            </a>
          </div>
        </motion.div>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-5">
        <motion.div
          variants={reveal}
          custom={1}
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.15 }}
          className="rounded-2xl border border-[#E3EAF3] bg-white p-6 shadow-[0_14px_40px_-24px_rgba(22,51,110,0.25)] lg:col-span-2"
        >
          <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-slate-500">Organized by</p>
          <div className="mt-3 flex items-center gap-4">
            <img
              src={SICT_ORG_LOGO}
              alt="SICT — Society of Invasive Cardiovascular Technologists"
              data-testid="sict-org-logo-organizer"
              className="h-16 w-16 shrink-0 rounded-xl border border-[#E3EAF3] bg-white object-contain sm:h-20 sm:w-20"
            />
            <div className="min-w-0">
              <p className="text-2xl font-bold leading-tight text-navy-900">{EVENT.organizer}</p>
              <p className="mt-2 text-sm text-slate-500">{EVENT.state}</p>
            </div>
          </div>
          <p className="mt-6 text-sm leading-relaxed text-slate-600">
            For registration help, reach the organizing committee directly — every number below is a
            one-tap call.
          </p>
        </motion.div>

        <div id="contact" className="grid gap-4 sm:grid-cols-2 lg:col-span-3">
          <motion.a
            variants={reveal}
            custom={1}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.15 }}
            href="mailto:sictsummit@gmail.com"
            data-testid="contact-official-email"
            className="flex items-center gap-3 rounded-2xl border-2 border-skyblue/50 bg-skyblue/10 p-5 shadow-[0_14px_40px_-20px_rgba(22,110,180,0.5)] transition-transform duration-200 hover:scale-[1.02] sm:col-span-2 lg:col-span-3"
          >
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-skyblue/20">
              <Mail className="h-4 w-4 text-skyblue-deep" />
            </span>
            <div className="min-w-0">
              <p className="text-xs font-bold uppercase tracking-[0.14em] text-skyblue-deep">Official Summit Email</p>
              <p className="truncate text-base font-extrabold text-navy-900 underline underline-offset-2">sictsummit@gmail.com</p>
            </div>
          </motion.a>
          {EVENT.contacts.map((c, i) => (
            <motion.div
              key={c.tel}
              variants={reveal}
              custom={i + 2}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, amount: 0.15 }}
              data-testid={`contact-card-${i}`}
              className="flex items-center gap-3 rounded-2xl border border-[#E3EAF3] bg-white p-5 shadow-[0_14px_40px_-24px_rgba(22,51,110,0.25)]"
            >
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-crimson/10">
                <Phone className="h-4 w-4 text-crimson" />
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm font-bold text-navy-900">{c.name}</p>
                <a
                  data-testid={`contact-call-btn-${i}`}
                  href={`tel:${c.tel}`}
                  className="block truncate text-sm font-semibold text-skyblue-deep transition hover:underline"
                >
                  {c.phone}
                </a>
              </div>
            </motion.div>
          ))}
        </div>
      </div>

      <motion.div variants={reveal} custom={0} initial="hidden" whileInView="show" viewport={{ once: true, amount: 0.15 }} className="mt-16">
        <p className="text-xs font-bold uppercase tracking-[0.25em] text-skyblue-deep">Who should attend</p>
        <h2 className="mt-3 text-3xl font-extrabold uppercase italic tracking-tight text-navy-900 sm:text-4xl">
          One summit, <span className="text-crimson">three communities</span>
        </h2>
      </motion.div>

      <div className="mt-8 grid gap-4 lg:grid-cols-3">
        {AUDIENCES.map((a, i) => (
          <motion.div
            key={a.key}
            variants={reveal}
            custom={i + 1}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.15 }}
            data-testid={`audience-card-${a.key}`}
            className="flex flex-col rounded-2xl border border-[#E3EAF3] bg-white p-6 shadow-[0_14px_40px_-24px_rgba(22,51,110,0.25)]"
          >
            <span className="grid h-11 w-11 place-items-center rounded-lg bg-crimson/10">
              <a.icon className="h-5 w-5 text-crimson" />
            </span>
            <p className="mt-4 text-xl font-extrabold tracking-tight text-navy-900">{a.title}</p>
            <p className="mt-2 flex-1 text-sm leading-relaxed text-slate-600">{a.description}</p>
            <button
              data-testid={`audience-register-button-${a.key}`}
              onClick={() => onRegister(a.category)}
              className="mt-5 min-h-[44px] w-full rounded-full border-2 border-crimson/70 bg-crimson/5 px-5 py-2.5 text-sm font-extrabold text-crimson transition hover:bg-crimson hover:text-white"
            >
              {a.cta}
            </button>
          </motion.div>
        ))}
      </div>
    </div>
  </section>
);
