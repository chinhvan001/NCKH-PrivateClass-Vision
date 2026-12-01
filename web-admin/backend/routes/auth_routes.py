from flask import Blueprint, jsonify, request
from utils.auth import get_json_body
from services.auth_service import AuthService

auth_bp = Blueprint("auth_bp", __name__)

@auth_bp.route("/api/auth/google", methods=["POST"])
def google_login():
    data = get_json_body()
    id_token = data.get("idToken")
    result, status_code = AuthService.google_login(id_token)
    return jsonify(result), status_code

@auth_bp.route("/api/auth/email-password", methods=["POST"])
def email_password_login():
    data = get_json_body()
    email = data.get("email")
    password = data.get("password")
    result, status_code = AuthService.email_password_login(email, password)
    return jsonify(result), status_code

@auth_bp.route("/api/auth/verify-reset-token", methods=["GET"])
def verify_reset_token():
    token = request.args.get("token", "")
    role = request.args.get("role", "teacher")
    result, status_code = AuthService.verify_reset_token(token, role)
    return jsonify(result), status_code

@auth_bp.route("/api/auth/change-password", methods=["POST"])
def change_password():
    data = get_json_body()
    result, status_code = AuthService.change_password_with_token(data)
    return jsonify(result), status_code
