from flask import Flask, jsonify
from flask_cors import CORS

from routes.auth_routes import auth_bp
from routes.admin_routes import admin_bp
from routes.camera_routes import camera_bp
from routes.class_routes import class_bp
from routes.session_routes import session_bp
from routes.classroom_routes import classroom_bp
from routes.evaluation_routes import evaluation_bp
from routes.student_routes import student_bp
from routes.dashboard_routes import dashboard_bp
from routes.report_routes import report_bp
from routes.concentration_routes import concentration_bp
from routes.parent_routes import parent_bp
from routes.import_routes import import_bp

app = Flask(__name__)

CORS(app)

app.register_blueprint(auth_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(camera_bp)
app.register_blueprint(class_bp)
app.register_blueprint(session_bp)
app.register_blueprint(classroom_bp)
app.register_blueprint(evaluation_bp)
app.register_blueprint(student_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(report_bp)
app.register_blueprint(concentration_bp)
app.register_blueprint(parent_bp)
app.register_blueprint(import_bp)

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "success": True,
        "message": "PrivateClass Vision API is running"
    }), 200


@app.errorhandler(404)
def not_found(error):
    return jsonify({
        "success": False,
        "message": "API endpoint không tồn tại."
    }), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({
        "success": False,
        "message": "HTTP method không được hỗ trợ."
    }), 405


@app.errorhandler(500)
def internal_server_error(error):
    return jsonify({
        "success": False,
        "message": "Internal server error."
    }), 500


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
