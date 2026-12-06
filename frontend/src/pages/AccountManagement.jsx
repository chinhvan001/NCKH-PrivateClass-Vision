import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import AdminHeader from "../components/admin/AdminHeader";
import AdminSidebar from "../components/admin/AdminSidebar";
import AccountManagementPanel from "../components/admin/AccountManagementPanel";

import { clearAdminSession, logoutAdmin } from "../utils/AuthSession";
import { buildApiUrl } from "../utils/api";

const AccountManagement = () => {
  const navigate = useNavigate();

  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchUsers = async () => {
    try {
      setLoading(true);

      const idToken = localStorage.getItem("idToken");

      if (!idToken) {
        throw new Error("Không tìm thấy phiên đăng nhập");
      }

      const response = await fetch(buildApiUrl("/api/admin/users"), {
        method: "GET",
        headers: {
          Authorization: `Bearer ${idToken}`,
          "Content-Type": "application/json",
        },
      });

      const data = await response.json();

      if (!response.ok || !data.success) {
        throw new Error(data.message || "Không thể lấy danh sách tài khoản");
      }

      setUsers(data.users || []);
    } catch (error) {
      console.error("Fetch admin users error:", error);

      if (
        error.message.includes("phiên đăng nhập") ||
        error.message.includes("authorization")
      ) {
        clearAdminSession();
        navigate("/login", { replace: true });
      }
    } finally {
      setLoading(false);
    }
  };

  const handleUpdateUser = async (updatedUser) => {
    try {
      const idToken = localStorage.getItem("idToken");

      if (!idToken) {
        throw new Error("Không tìm thấy phiên đăng nhập");
      }

      const teacherId = updatedUser.id || updatedUser.uid;

      if (!teacherId) {
        throw new Error("Không xác định được ID giáo viên");
      }

      const response = await fetch(buildApiUrl(`/api/users/${teacherId}`), {
        method: "PUT",
        headers: {
          Authorization: `Bearer ${idToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          name: updatedUser.name,
          birthday: updatedUser.birthday || "",
          phone_number: updatedUser.phone_number,
          subject: updatedUser.subject || [],
          has_child_at_school: updatedUser.has_child_at_school,
          is_active: updatedUser.is_active,
        }),
      });

      const data = await response.json();

      console.log("Update user response:", data);

      if (!response.ok) {
        throw new Error(data.message || "Cập nhật tài khoản thất bại");
      }

      setUsers((prevUsers) =>
        prevUsers.map((user) =>
          user.id === teacherId || user.uid === teacherId
            ? {
                ...user,
                name: updatedUser.name,
                phone_number: updatedUser.phone_number,
                subject: updatedUser.subject || [],
                is_active: updatedUser.is_active,
              }
            : user,
        ),
      );

      return data;
    } catch (error) {
      console.error("Update user error:", error);

      throw error;
    }
  };

  const handleLogout = async () => {
    await logoutAdmin(navigate);
  };

  const handleDeleteTeacher = async (teacher) => {
    try {
      const idToken = localStorage.getItem("idToken");

      if (!idToken) {
        throw new Error("Không tìm thấy phiên đăng nhập");
      }

      const teacherId = teacher.id || teacher.uid;

      if (!teacherId) {
        throw new Error("Không xác định được ID giáo viên");
      }

      const response = await fetch(
        buildApiUrl(`/api/admin/teachers/${teacherId}`),
        {
          method: "DELETE",
          headers: {
            Authorization: `Bearer ${idToken}`,
            "Content-Type": "application/json",
          },
        },
      );

      const data = await response.json();

      console.log("Delete teacher response:", data);

      if (!response.ok || !data.success) {
        throw new Error(data.message || "Xóa giáo viên thất bại");
      }

      await fetchUsers();

      return data;
    } catch (error) {
      console.error("Delete teacher error:", error);

      throw error;
    }
  };

  useEffect(() => {
    fetchUsers();
  }, []);

  return (
    <main className="admin-page">
      <AdminSidebar onLogout={handleLogout} />

      <section className="admin-main-content">
        <AdminHeader />

        <AccountManagementPanel
          users={users}
          loading={loading}
          onRefresh={fetchUsers}
          onUpdateUser={handleUpdateUser}
          onDeleteTeacher={handleDeleteTeacher}
        />
      </section>
    </main>
  );
};

export default AccountManagement;