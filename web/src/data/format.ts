// Dates are shown in India time, the reader's time zone.
const IST = "Asia/Kolkata";

export function shortDate(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: IST }).format(new Date(iso));
}

export function longDate(day: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));
}

export function timeOfDay(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit", timeZone: IST }).format(new Date(iso));
}

export function host(url: string): string {
  return new URL(url).hostname.replace(/^www\./, "");
}

/** When the site was last refreshed, with the date: "Tue, 15 Dec, 11:33 pm IST". */
export function updatedAt(iso: string): string {
  const date = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: IST }).format(new Date(iso));
  return `${date}, ${timeOfDay(iso)} IST`;
}

// .github/workflows/daily.yml runs at 06:00 and 18:00 IST.
const RUN_HOURS_IST = [6, 18];
const IST_OFFSET_MS = 330 * 60_000;

/** The next scheduled refresh after `iso`, e.g. "6:00 am" or "6:00 pm". */
export function nextUpdate(iso: string): string {
  const ist = new Date(Date.parse(iso) + IST_OFFSET_MS); // wall-clock IST read through the UTC getters
  const hour = ist.getUTCHours() + ist.getUTCMinutes() / 60;
  const next = RUN_HOURS_IST.find((h) => h > hour) ?? RUN_HOURS_IST[0]!;
  return `${next % 12 || 12}:00 ${next < 12 ? "am" : "pm"}`;
}
