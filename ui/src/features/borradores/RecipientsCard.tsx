import { Card } from "@/components/Card";
import { Input } from "@/components/Input";
import { KeyValue } from "@/components/KeyValue";
import { useT } from "@/i18n/useT";

export interface RecipientsCardProps {
  recipients: string[];
  subject: string;
  onSubjectChange: (value: string) => void;
  inReplyTo: string | null;
}

export function RecipientsCard({
  recipients,
  subject,
  onSubjectChange,
  inReplyTo,
}: RecipientsCardProps) {
  const t = useT();
  return (
    <Card title={t("borradores.recipientsTitle")}>
      <div className="flex flex-col gap-4">
        <KeyValue
          items={[
            {
              key: "to",
              label: t("borradores.to"),
              value: recipients.length > 0 ? recipients.join(", ") : "—",
            },
            {
              key: "in-reply-to",
              label: t("borradores.inReplyTo"),
              value: inReplyTo ?? "—",
              mono: true,
            },
          ]}
        />
        <Input
          label={t("borradores.subject")}
          value={subject}
          onChange={(event) => onSubjectChange(event.target.value)}
        />
      </div>
    </Card>
  );
}
