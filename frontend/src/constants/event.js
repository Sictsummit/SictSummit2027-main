export const EVENT = {
  name: "SICT National Summit 2027",
  organizer: "Society of Invasive Cardiovascular Technologists (SICT)",
  state: "Andhra Pradesh, India",
  dates: "Jan 29 – 31, 2027",
  year: "2027",
  venue: "Fortune Murali Park, Vijayawada",
  venueAddress: "Sidhartha Nagar, Labbipet, Vijayawada, Andhra Pradesh 520010",
  directionsUrl:
    "https://www.google.com/maps/dir//Fortune+Murali+Park,+Revenue+Colony+Park,+Sidhartha+Nagar,+Labbipet,+Vijayawada,+Andhra+Pradesh+520010/data=!4m6!4m5!1m1!4e2!1m2!1m1!1s0x3a35faba9c07dfa7:0xf4b334e5749f57d1?sa=X&ved=1t:707&ictx=111",
  venuePhotoUrl:
    "https://customer-assets-m6fa6gv7.emergentagent.net/job_event-poster-rsvp--2r99in6r/artifacts/6a98462d0b3d9e57_image.png",
  venueLogoUrl:
    "https://customer-assets-m6fa6gv7.emergentagent.net/job_event-poster-rsvp--2r99in6r/artifacts/da2787a256fd0bfd_image.png",
  countdownTarget: "2027-01-29T09:00:00+05:30",
  categories: [
    "Cardiovascular Technologist",
    "Student-Cardiovascular Technology",
    "Industry Partner",
    "Spouse",
    "International Delegate",
    "Doctor",
    "Nurse",
    "Allied Healthcare Professionals",
    "Others"
  ],
  areaOptions: [
    "Coronary Interventions",
    "Cardiac Electrophysiology",
    "Imaging",
    "Structural Heart Interventions",
    "Peripheral and Neurovascular Interventions",
    "Calcium Modifications",
    "Others"
  ],
  contacts: [
    { name: "Mr Bala A R V", phone: "+91 90595 00445", tel: "+919059500445" },
    { name: "Mr Trivendra", phone: "+91 98856 46585", tel: "+919885646585" },
    { name: "Mr Pavan", phone: "+91 77299 11222", tel: "+917729911222" },
    { name: "Mr Samuel", phone: "+91 78290 09413", tel: "+917829009413" }
  ],
  posterUrl:
    "https://customer-assets-jai6qajn.emergentagent.net/job_c9ac2097-94c0-4cca-a959-b1dc5a66c7db/artifacts/9377dbd4ab48aa80_1000171744.jpg"
};

export const STATES = [
  "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat",
  "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh",
  "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan",
  "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
  "Delhi", "Jammu & Kashmir", "Ladakh", "Puducherry", "Chandigarh", "Andaman & Nicobar Islands",
  "Dadra & Nagar Haveli and Daman & Diu", "Lakshadweep"
];

export const COUNTRIES = [
  "India", "United States", "United Kingdom", "United Arab Emirates", "Saudi Arabia", "Qatar",
  "Kuwait", "Oman", "Singapore", "Malaysia", "Thailand", "Australia", "Canada", "Germany",
  "France", "Bangladesh", "Sri Lanka", "Nepal", "Kenya", "Nigeria", "South Africa"
];

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// SICT organization logo — the professional society (distinct from the
// SICT National Summit 2027 event logo). Original uploaded asset, unmodified.
export const SICT_ORG_LOGO = "https://customer-assets-m6fa6gv7.emergentagent.net/job_event-poster-rsvp--2r99in6r/artifacts/240421d29de5e2b2_WhatsApp%20Image%202026-12-11%20at%207.16.55%20AM.jpeg";

// Case-presentation single-select options (stored as presentation_interest).
// Legacy records may hold "Interested" / "Not Interested" from the earlier
// yes/no popup — those are kept on the record but are no longer selectable.
export const CASE_PRESENTATION_OPTIONS = [
  "Willing to Present",
  "Need more details",
  "Not at present"
];

// Registration Inclusions & Exclusions — MUST stay identical to the backend
// copies in /app/backend/emailer.py (rendered on the registration page and in
// the delegate confirmation + admin notification emails).
export const REGISTRATION_INCLUSIONS = [
  "Conference access for all three days (January 29–31, 2027)",
  "Conference kit and delegate materials",
  "Friday Dinner – January 29, 2027",
  "Saturday Breakfast – January 30, 2027",
  "Saturday Lunch – January 30, 2027",
  "Saturday Gala Dinner – January 30, 2027",
  "Sunday Breakfast – January 31, 2027",
  "Participation in scientific sessions and scheduled conference activities",
  "Access to exhibitions, technology demonstrations, and academic workshops, wherever applicable and covered under the registration"
];

export const REGISTRATION_EXCLUSIONS = [
  "Local transportation and transfers",
  "Pickup or drop facilities from the airport, railway station, or bus station",
  "Travel expenses to and from Vijayawada",
  "Accommodation, unless specifically included in the selected registration category",
  "Personal expenses or additional services beyond the stated inclusions"
];
