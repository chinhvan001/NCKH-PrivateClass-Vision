import { useNavigate } from "react-router-dom";

import AdminHeader from "../components/admin/AdminHeader";
import AdminSidebar from "../components/admin/AdminSidebar";
import DashboardPanel from "../components/admin/DashboardPanel";

import { logoutAdmin } from "../utils/AuthSession";


const Dashboard = () => {
    const navigate = useNavigate();

    const handleLogout = async () => {
        await logoutAdmin(navigate);
    };

    return (
        <main className="admin-page">

            <AdminSidebar
                onLogout={handleLogout}
            />

            <section className="admin-main-content">

                <AdminHeader />

                {/* DashboardPanel tự tải /api/admin/dashboard-stats */}
                <DashboardPanel />

            </section>

        </main>
    );
};


export default Dashboard;