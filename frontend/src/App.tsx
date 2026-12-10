import { Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/layout/AppShell";
import { ProtectedRoute, PublicOnlyRoute } from "@/components/layout/ProtectedRoute";
import { DashboardPage } from "@/pages/DashboardPage";
import { LoginPage } from "@/pages/LoginPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { QualityPage } from "@/pages/QualityPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { ReportPage } from "@/pages/ReportPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { StudyPackPage } from "@/pages/StudyPackPage";
import { WorkspaceAgentPage } from "@/pages/WorkspaceAgentPage";
import { WorkspaceAnalyticsPage } from "@/pages/WorkspaceAnalyticsPage";
import { WorkspaceAskPage } from "@/pages/WorkspaceAskPage";
import { WorkspaceAuditPage } from "@/pages/WorkspaceAuditPage";
import { WorkspaceChatPage } from "@/pages/WorkspaceChatPage";
import { WorkspaceDetailPage } from "@/pages/WorkspaceDetailPage";
import { WorkspaceResearchPage } from "@/pages/WorkspaceResearchPage";
import { WorkspacesPage } from "@/pages/WorkspacesPage";

export function App() {
  return (
    <Routes>
      <Route element={<PublicOnlyRoute />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route index element={<DashboardPage />} />
          <Route path="/workspaces" element={<WorkspacesPage />} />
          <Route path="/workspaces/:workspaceId" element={<WorkspaceDetailPage />} />
          <Route path="/workspaces/:workspaceId/ask" element={<WorkspaceAskPage />} />
          <Route path="/workspaces/:workspaceId/chat" element={<WorkspaceChatPage />} />
          <Route path="/workspaces/:workspaceId/agent" element={<WorkspaceAgentPage />} />
          <Route path="/workspaces/:workspaceId/analytics" element={<WorkspaceAnalyticsPage />} />
          <Route path="/workspaces/:workspaceId/audit" element={<WorkspaceAuditPage />} />
          <Route path="/workspaces/:workspaceId/research" element={<WorkspaceResearchPage />} />
          <Route
            path="/workspaces/:workspaceId/research/study/:documentId"
            element={<StudyPackPage />}
          />
          <Route
            path="/workspaces/:workspaceId/research/reports/:reportId"
            element={<ReportPage />}
          />
          <Route path="/quality" element={<QualityPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
