/** "31 January 2027". Read as UTC so the day never shifts. */
export function longDate(value: string): string {
  const date = new Date(value.slice(0, 10) + "T00:00:00Z");
  return Number.isNaN(date.getTime()) ? value
    : date.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

export const rupees = (amount: number) => `₹${amount.toLocaleString("en-IN")}`;

const RATE_NAMES: Record<string, string> = {
  instagram_reel: "Reel",
  instagram_story: "Story",
  youtube_integration: "YouTube integration",
  youtube_dedicated_video: "YouTube video",
};
export const rateName = (key: string) => RATE_NAMES[key] ?? key.replaceAll("_", " ");
