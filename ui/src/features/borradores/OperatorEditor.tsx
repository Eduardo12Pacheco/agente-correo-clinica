import { useEffect, useRef } from "react";

import { Card } from "@/components/Card";
import { Textarea } from "@/components/Textarea";
import { useT } from "@/i18n/useT";

export interface OperatorEditorProps {
  value: string;
  onChange: (value: string) => void;
}

export function OperatorEditor({ value, onChange }: OperatorEditorProps) {
  const t = useT();
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) {
      return;
    }
    element.style.height = "auto";
    if (element.scrollHeight > 0) {
      element.style.height = `${element.scrollHeight}px`;
    }
  }, [value]);

  return (
    <Card title={t("borradores.operatorCard")}>
      <Textarea
        ref={ref}
        label={t("borradores.operatorCard")}
        helper={t("borradores.operatorHelper")}
        rows={12}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="min-h-[288px] resize-none"
      />
    </Card>
  );
}
