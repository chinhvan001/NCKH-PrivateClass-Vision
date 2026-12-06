from flask import Blueprint, request, jsonify
from services.student_service import StudentService
from routes.test_helpers import require_admin

student_bp = Blueprint('student_bp', __name__)

@student_bp.route('/api/v1/students', methods=['GET'])
def get_students():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        query_params = request.args.to_dict()
        result = StudentService.get_students_overview(query_params)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@student_bp.route('/api/v1/students/<student_id>', methods=['GET'])
def get_student_detail(student_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result = StudentService.get_student_detail(student_id)
        if not result.get("success"):
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@student_bp.route('/api/v1/students', methods=['POST'])
def create_student():
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = request.get_json() or {}
        result = StudentService.create_student(data)
        if not result.get("success"):
            return jsonify(result), 400
        return jsonify(result), 201
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@student_bp.route('/api/v1/students/<student_id>', methods=['PUT'])
def update_student(student_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        data = request.get_json() or {}
        result = StudentService.update_student(student_id, data)
        if not result.get("success"):
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@student_bp.route('/api/v1/students/<student_id>', methods=['DELETE'])
def delete_student(student_id):
    _, auth_error = require_admin()
    if auth_error:
        return auth_error
    try:
        result = StudentService.delete_student(student_id)
        if not result.get("success"):
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500