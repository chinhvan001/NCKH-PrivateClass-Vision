import { Navigate, Route, Routes } from "react-router-dom";

import Login from "./pages/Login";
import Dashboard from "./pages/DashBoard";
import AccountManagement from "./pages/AccountManagement";
import SessionManagement from "./pages/SessionManagement";
import CameraManagement from "./pages/CameraManagement";
import ClassManagement from "./pages/ClassManagement";
import EvaluationManagement from "./pages/EvaluationManagement";
import StudentManagement from "./pages/StudentManagement";
import ReportManagement from "./pages/ReportManagement";
import ParentManagement from "./pages/ParentManagement";

import { getAdminSession, clearAdminSession } from "./utils/AuthSession";

function ProtectedRoute({ children }) {
  const session = getAdminSession();

  if (!session) {
    clearAdminSession();
    return <Navigate to="/login" replace />;
  }

  return children;
}

function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />

      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <Dashboard />
          </ProtectedRoute>
        }
      />

      <Route
        path="/account-management"
        element={
          <ProtectedRoute>
            <AccountManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/session-management"
        element={
          <ProtectedRoute>
            <SessionManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/session-management/:sessionId"
        element={
          <ProtectedRoute>
            <Navigate to="/session-management" replace />
          </ProtectedRoute>
        }
      />

      <Route
        path="/camera-management"
        element={
          <ProtectedRoute>
            <CameraManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/class-management"
        element={
          <ProtectedRoute>
            <ClassManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/student-management"
        element={
          <ProtectedRoute>
            <StudentManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/parent-management"
        element={
          <ProtectedRoute>
            <ParentManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/evaluation-management"
        element={
          <ProtectedRoute>
            <EvaluationManagement />
          </ProtectedRoute>
        }
      />

      {/* Thêm Route cho Quản lý báo cáo */}
      <Route
        path="/report-management"
        element={
          <ProtectedRoute>
            <ReportManagement />
          </ProtectedRoute>
        }
      />

      <Route path="/" element={<Navigate to="/login" replace />} />

      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}

export default App;