from flask import Blueprint, jsonify
from services.dashboard_service import DashboardService
from routes.test_helpers import require_admin

dashboard_bp = Blueprint("dashboard_bp", __name__)

@dashboard_bp.route("/api/admin/dashboard-stats", methods=["GET"])
def get_dashboard_stats():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = DashboardService.get_dashboard_summary()
        return jsonify(data), 200
    except Exception as e:
        print("Dashboard API error:", e)
        return jsonify({"success": False, "message": "Không thể tải dữ liệu dashboard."}), 500