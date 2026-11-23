import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/features/shell/AppShell";
import { AuthGate } from "@/features/shell/AuthGate";
import { PendingScreen } from "@/features/shell/PendingScreen";
import { LoginPage } from "@/features/login/LoginPage";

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
        <Route path="bandeja/*" element={<PendingScreen screen="bandeja" />} />
        <Route path="borradores/*" element={<PendingScreen screen="borradores" />} />
        <Route path="simulador" element={<PendingScreen screen="simulador" />} />
        <Route path="pacientes/*" element={<PendingScreen screen="pacientes" />} />
        <Route path="auditoria" element={<PendingScreen screen="auditoria" />} />
        <Route path="trazas/*" element={<PendingScreen screen="trazas" />} />
        <Route path="evaluacion" element={<PendingScreen screen="evaluacion" />} />
        <Route path="ajustes" element={<PendingScreen screen="ajustes" />} />
      </Route>
      <Route path="*" element={<Navigate to="/bandeja" replace />} />
    </Routes>
  );
}
