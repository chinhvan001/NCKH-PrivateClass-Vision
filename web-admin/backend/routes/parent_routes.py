from flask import Blueprint, jsonify

from routes.test_helpers import admin_only, get_json_body
from services.parent_service import ParentService

# Họ tên, email, số điện thoại phụ huynh: chỉ admin (trang Quản lý phụ huynh gửi token như các trang khác)
parent_bp = admin_only(Blueprint('parent_bp', __name__))


def _respond(result, ok_status=200):
    status = result.pop("status", ok_status if result.get("success") else 400)
    return jsonify(result), status


def _server_error(action, error):
    print(f"Parent {action} error:", repr(error))
    return jsonify({"success": False, "error": "Lỗi máy chủ, hãy thử lại."}), 500


@parent_bp.route('/api/v1/parents', methods=['GET'])
def get_parents():
    try:
        return _respond(ParentService.get_parents_overview())
    except Exception as e:
        return _server_error("list", e)


@parent_bp.route('/api/v1/parents/<parent_id>', methods=['GET'])
def get_parent_detail(parent_id):
    try:
        return _respond(ParentService.get_parent_detail(parent_id))
    except Exception as e:
        return _server_error("detail", e)


@parent_bp.route('/api/v1/parents', methods=['POST'])
def create_parent():
    try:
        return _respond(ParentService.create_parent(get_json_body()), 201)
    except Exception as e:
        return _server_error("create", e)


@parent_bp.route('/api/v1/parents/<parent_id>', methods=['PUT'])
def update_parent(parent_id):
    try:
        return _respond(ParentService.update_parent(parent_id, get_json_body()))
    except Exception as e:
        return _server_error("update", e)


@parent_bp.route('/api/v1/parents/<parent_id>', methods=['DELETE'])
def delete_parent(parent_id):
    try:
        return _respond(ParentService.delete_parent(parent_id))
    except Exception as e:
        return _server_error("delete", e)
