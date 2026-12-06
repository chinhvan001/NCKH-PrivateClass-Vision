from flask import Blueprint, request, jsonify
from services.parent_service import ParentService
from routes.test_helpers import require_admin

parent_bp = Blueprint('parent_bp', __name__)

@parent_bp.route('/api/v1/parents', methods=['GET'])
def get_parents():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result = ParentService.get_parents_overview()
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@parent_bp.route('/api/v1/parents/<parent_id>', methods=['GET'])
def get_parent_detail(parent_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result = ParentService.get_parent_detail(parent_id)
        if not result.get("success"):
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@parent_bp.route('/api/v1/parents', methods=['POST'])
def create_parent():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = request.get_json() or {}
        result = ParentService.create_parent(data)
        if not result.get("success"):
            return jsonify(result), 400
        return jsonify(result), 201
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@parent_bp.route('/api/v1/parents/<parent_id>', methods=['PUT'])
def update_parent(parent_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = request.get_json() or {}
        result = ParentService.update_parent(parent_id, data)
        if not result.get("success"):
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@parent_bp.route('/api/v1/parents/<parent_id>', methods=['DELETE'])
def delete_parent(parent_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result = ParentService.delete_parent(parent_id)
        if not result.get("success"):
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500