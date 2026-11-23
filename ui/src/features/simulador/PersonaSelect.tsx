import { useState } from "react";

import type { PatientSummary } from "@/api/types";
import { Input } from "@/components/Input";
import { Select } from "@/components/Select";
import { useT } from "@/i18n/useT";

const EXTERNAL = "__external__";

export interface PersonaSelectProps {
  patients: PatientSummary[];
  value: string;
  onChange: (address: string) => void;
}

export function PersonaSelect({ patients, value, onChange }: PersonaSelectProps) {
  const t = useT();
  const [forceExternal, setForceExternal] = useState(false);
  const known = patients.some((patient) => patient.email === value);
  const external = forceExternal || (value.length > 0 && !known);

  const items = [
    ...patients.map((patient) => ({
      value: patient.email,
      label: `${patient.full_name} · ${patient.id}`,
    })),
    { value: EXTERNAL, label: t("simulador.externalSender") },
  ];

  return (
    <div className="flex flex-col gap-2">
      <Select
        label={t("simulador.mailboxOf")}
        value={external ? EXTERNAL : value}
        onValueChange={(selected) => {
          if (selected === EXTERNAL) {
            setForceExternal(true);
            onChange("");
            return;
          }
          setForceExternal(false);
          onChange(selected);
        }}
        items={items}
        placeholder={t("simulador.externalSender")}
      />
      {external ? (
        <Input
          label={t("simulador.externalAddress")}
          value={value}
          placeholder="nombre@correo-ejemplo.example"
          onChange={(event) => onChange(event.target.value)}
        />
      ) : null}
    </div>
  );
}
