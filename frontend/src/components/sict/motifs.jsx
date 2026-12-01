const ECG_PATH = "M0 24h150l14-14 18 30 16-38 14 22h64l12-12 16 22 12-10h284";

export const ECGLine = ({ className = "", stroke = "#DA1F33" }) => (
  <svg viewBox="0 0 600 48" fill="none" className={className} aria-hidden="true" preserveAspectRatio="none">
    <path d={ECG_PATH} stroke={stroke} strokeOpacity="0.3" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
    <path
      d={ECG_PATH}
      stroke={stroke}
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeDasharray="70 890"
      className="animate-ecg-travel ecg-glow"
    />
  </svg>
);

export const StentGlobe = ({ className = "" }) => (
  <svg viewBox="0 0 200 200" fill="none" className={className} aria-hidden="true">
    <g className="origin-center animate-spin-slow">
      <circle cx="100" cy="100" r="88" stroke="#1E9BE9" strokeOpacity="0.35" />
      {[0, 30, 60, 90, 120, 150].map((a) => (
        <ellipse
          key={a}
          cx="100"
          cy="100"
          rx="88"
          ry="32"
          transform={`rotate(${a} 100 100)`}
          stroke="#1E9BE9"
          strokeOpacity="0.2"
        />
      ))}
    </g>
  </svg>
);

export const SwooshTop = () => (
  <svg
    viewBox="0 0 1440 190"
    preserveAspectRatio="none"
    className="pointer-events-none absolute inset-x-0 top-0 z-0 h-[90px] w-full sm:h-[130px]"
    aria-hidden="true"
  >
    <path d="M0 0h1440v40C1100 130 720 40 380 96 220 122 90 108 0 60Z" fill="#16336E" opacity="0.95" />
    <path d="M0 0h1440v22C1120 96 760 18 400 66 230 88 100 76 0 34Z" fill="#DA1F33" opacity="0.9" />
    <path d="M0 0h1440v10C1080 62 740 4 420 40 240 60 96 52 0 18Z" fill="#1E9BE9" opacity="0.85" />
  </svg>
);

export const SwooshBottom = ({ className = "h-[110px] sm:h-[160px]" }) => (
  <svg
    viewBox="0 0 1440 220"
    preserveAspectRatio="none"
    className={`pointer-events-none absolute inset-x-0 bottom-0 z-0 w-full ${className}`}
    aria-hidden="true"
  >
    <path d="M0 220V120c260 70 620 60 900-10 240-60 420-40 540 10v100Z" fill="#16336E" opacity="0.95" />
    <path d="M0 220v-70c280 60 640 44 920-24 220-54 400-38 520 6v88Z" fill="#DA1F33" opacity="0.9" />
    <path d="M0 220v-40c300 46 660 26 940-38 200-46 380-30 500 4v74Z" fill="#1E9BE9" opacity="0.8" />
  </svg>
);
