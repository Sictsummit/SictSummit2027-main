import { motion } from "framer-motion";
import { CalendarDays, MapPin, Phone } from "lucide-react";
import { EVENT } from "@/constants/event";

const reveal = {
  hidden: { opacity: 0, y: 24 },
  show: (i) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.08, duration: 0.6, ease: "easeOut" }
  })
};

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

export const Details = () => (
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
        </Card>

        <Card icon={MapPin} label="Venue" index={2}>
          <p className="text-2xl font-bold tracking-tight text-navy-900" data-testid="event-details-venue">
            {EVENT.venue}
          </p>
          <p className="mt-2 text-sm text-slate-500">Exact venue to be announced</p>
        </Card>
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
          <p className="mt-3 text-2xl font-bold leading-tight text-navy-900">{EVENT.organizer}</p>
          <p className="mt-2 text-sm text-slate-500">{EVENT.state}</p>
          <p className="mt-6 text-sm leading-relaxed text-slate-600">
            For registration help, reach the organizing committee directly — every number below is a
            one-tap call.
          </p>
        </motion.div>

        <div className="grid gap-4 sm:grid-cols-2 lg:col-span-3">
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
    </div>
  </section>
);
