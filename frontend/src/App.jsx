import { useEffect } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";

import Login from "./pages/Login";
import ChangePassword from "./pages/ChangePassword";
import Dashboard from "./pages/DashBoard";
import AccountManagement from "./pages/AccountManagement";
import SessionManagement from "./pages/SessionManagement";
import CameraManagement from "./pages/CameraManagement";
import ClassManagement from "./pages/ClassManagement";
import EvaluationManagement from "./pages/EvaluationManagement";
import StudentManagement from "./pages/StudentManagement";
import ReportManagement from "./pages/ReportManagement";
import ParentManagement from "./pages/ParentManagement";

import {
  getAdminSession,
  clearAdminSession,
  touchAdminSession,
  getRemainingSessionMs,
  logoutAdmin,
} from "./utils/AuthSession";

const ACTIVITY_EVENTS = [
  "mousedown",
  "keydown",
  "scroll",
  "touchstart",
  "click",
  "pointerdown",
];

function ProtectedRoute({ children }) {
  const navigate = useNavigate();
  const session = getAdminSession();
  const loggedIn = Boolean(session);

  useEffect(() => {
    if (!loggedIn) return undefined;

    let loggingOut = false;

    const handleActivity = () => {
      if (loggingOut) return;
      const alive = touchAdminSession();
      if (!alive) {
        loggingOut = true;
        logoutAdmin(navigate, { expired: true });
      }
    };

    const checkExpiration = () => {
      if (loggingOut) return;
      if (getRemainingSessionMs() <= 0 || !getAdminSession()) {
        loggingOut = true;
        logoutAdmin(navigate, { expired: true });
      }
    };

    const handleStorageChange = (event) => {
      if (event.key === "idToken" && !event.newValue && !loggingOut) {
        loggingOut = true;
        navigate("/login", { replace: true });
      }
    };

    ACTIVITY_EVENTS.forEach((evt) =>
      window.addEventListener(evt, handleActivity, { passive: true })
    );
    window.addEventListener("storage", handleStorageChange);
    document.addEventListener("visibilitychange", checkExpiration);

    const intervalId = window.setInterval(checkExpiration, 10 * 1000);

    return () => {
      ACTIVITY_EVENTS.forEach((evt) =>
        window.removeEventListener(evt, handleActivity)
      );
      window.removeEventListener("storage", handleStorageChange);
      document.removeEventListener("visibilitychange", checkExpiration);
      window.clearInterval(intervalId);
    };
  }, [navigate, loggedIn]);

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
      <Route path="/change-password" element={<ChangePassword />} />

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