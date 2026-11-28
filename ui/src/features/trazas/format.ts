const MOMENT = new Intl.DateTimeFormat("es-EC", {
  dateStyle: "short",
  timeStyle: "medium",
  timeZone: "America/Guayaquil",
});

export function formatTraceMoment(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : MOMENT.format(date);
}

const ONE_DECIMAL = new Intl.NumberFormat("es-EC", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

export function formatDuration(value: number | null): string {
  if (value === null) {
    return "—";
  }
  if (value >= 1000) {
    return `${ONE_DECIMAL.format(value / 1000)} s`;
  }
  return `${value} ms`;
}
