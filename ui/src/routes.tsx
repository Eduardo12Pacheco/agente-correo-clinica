import { Navigate, Route, Routes } from "react-router-dom";

import { BandejaPage } from "@/features/bandeja/BandejaPage";
import { BorradoresPage } from "@/features/borradores/BorradoresPage";
import { PacientesPage } from "@/features/pacientes/PacientesPage";
import { DraftEditorPage } from "@/features/borradores/DraftEditorPage";
import { SimuladorPage } from "@/features/simulador/SimuladorPage";
import { AppShell } from "@/features/shell/AppShell";
import { AuthGate } from "@/features/shell/AuthGate";
import { LoginPage } from "@/features/login/LoginPage";
import { AuditoriaPage } from "@/features/auditoria/AuditoriaPage";
import { TrazasPage } from "@/features/trazas/TrazasPage";
import { EvaluacionPage } from "@/features/evaluacion/EvaluacionPage";
import { AjustesPage } from "@/features/ajustes/AjustesPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <AuthGate>
            <AppShell />
          </AuthGate>
        }
      >
        <Route index element={<Navigate to="/bandeja" replace />} />
        <Route path="bandeja" element={<BandejaPage />} />
        <Route path="bandeja/:threadId" element={<BandejaPage />} />
        <Route path="borradores" element={<BorradoresPage />} />
        <Route path="borradores/:draftId" element={<DraftEditorPage />} />
        <Route path="simulador" element={<SimuladorPage />} />
        <Route path="pacientes" element={<PacientesPage />} />
        <Route path="pacientes/:patientId" element={<PacientesPage />} />
        <Route path="auditoria" element={<AuditoriaPage />} />
        <Route path="trazas" element={<TrazasPage />} />
        <Route path="trazas/:traceId" element={<TrazasPage />} />
        <Route path="evaluacion" element={<EvaluacionPage />} />
        <Route path="ajustes" element={<AjustesPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/bandeja" replace />} />
    </Routes>
  );
}
