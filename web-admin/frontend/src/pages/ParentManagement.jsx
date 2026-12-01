import { useNavigate } from "react-router-dom";

import AdminHeader from "../components/admin/AdminHeader";
import AdminSidebar from "../components/admin/AdminSidebar";
import ParentManagementPanel from "../components/admin/parent/ParentManagementPanel";

import { logoutAdmin } from "../utils/AuthSession";

const ParentManagement = () => {
    const navigate = useNavigate();

    const handleLogout = async () => {
        await logoutAdmin(navigate);
    };

    return (
        <main className="admin-page">
            <AdminSidebar onLogout={handleLogout} />

            <section className="admin-main-content">
                <AdminHeader />

                <ParentManagementPanel />
            </section>
        </main>
    );
};

export default ParentManagement;