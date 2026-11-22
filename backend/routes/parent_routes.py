from flask import Blueprint, request, jsonify
from services.parent_service import ParentService

parent_bp = Blueprint('parent_bp', __name__)

@parent_bp.route('/api/v1/parents', methods=['GET'])
def get_parents():
    try:
        result = ParentService.get_parents_overview()
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@parent_bp.route('/api/v1/parents/<parent_id>', methods=['GET'])
def get_parent_detail(parent_id):
    try:
        result = ParentService.get_parent_detail(parent_id)
        if not result.get("success"):
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@parent_bp.route('/api/v1/parents', methods=['POST'])
def create_parent():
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
    try:
        result = ParentService.delete_parent(parent_id)
        if not result.get("success"):
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500