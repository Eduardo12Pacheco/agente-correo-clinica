const MOMENT = new Intl.DateTimeFormat("es-EC", {
  dateStyle: "short",
  timeStyle: "medium",
  timeZone: "America/Guayaquil",
});

export function formatTraceMoment(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : MOMENT.format(date);
}

export function formatDuration(value: number | null): string {
  if (value === null) {
    return "—";
  }
  if (value >= 1000) {
    return `${(value / 1000).toFixed(1)} s`;
  }
  return `${value} ms`;
}
