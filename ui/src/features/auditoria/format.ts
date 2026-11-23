const MOMENT = new Intl.DateTimeFormat("es-EC", {
  dateStyle: "medium",
  timeStyle: "medium",
  timeZone: "America/Guayaquil",
});

export function formatAuditMoment(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : MOMENT.format(date);
}

export function shortHash(value: string): string {
  return value.length > 12 ? value.slice(0, 12) : value;
}
