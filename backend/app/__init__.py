from flask import Flask, jsonify, request
from flask_cors import CORS
from app.config import config
from app.extensions import db, login_manager, bcrypt, migrate, compress

def create_app(config_name='development'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    
    # Log CORS configuration
    print(f"[CORS CONFIG] Allowed origins: {app.config['CORS_ORIGINS']}")
    
    # Simplified CORS configuration
    CORS(app,
         origins=app.config['CORS_ORIGINS'],
         methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
         allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
         expose_headers=["Content-Type", "Authorization"],
         supports_credentials=True,
         max_age=3600)

    # Solo gzip: evita depender de brotli en el cliente y comprime el JSON del POS (plano, catálogo).
    app.config.setdefault('COMPRESS_ALGORITHM', 'gzip')
    compress.init_app(app)
    
    # Middleware para loguear las requests (solo en modo debug; nunca el header Authorization)
    @app.before_request
    def log_request_info():
        if app.debug:
            print(f"\n[REQUEST] {request.method} {request.path}")
            print(f"[REQUEST] Origin: {request.headers.get('Origin', 'No Origin header')}")
            print(f"[REQUEST] Authorization: {'presente' if request.headers.get('Authorization') else 'No Auth header'}")
            print(f"[REQUEST] Content-Type: {request.headers.get('Content-Type', 'No Content-Type')}")

        # Manejar preflight OPTIONS requests explícitamente
        if request.method == 'OPTIONS':
            response = app.make_default_options_response()
            return response

        # Los endpoints públicos (carta, cafecitos, cena) solo reciben JSON chico: cortar antes de leer el cuerpo.
        if request.path.startswith('/api/public/'):
            limit = app.config.get('PUBLIC_MAX_CONTENT_LENGTH')
            if limit and request.content_length is not None and request.content_length > limit:
                return jsonify({'error': 'El pedido es demasiado grande'}), 413

    @app.errorhandler(413)
    def too_large(_exc):
        return jsonify({'error': 'El pedido es demasiado grande'}), 413

    @app.after_request
    def log_response_info(response):
        if app.debug:
            print(f"[RESPONSE] Status: {response.status}")
            print(f"[RESPONSE] CORS headers: {response.headers.get('Access-Control-Allow-Origin', 'Not set')}")
        return response
    
    db.init_app(app)
    login_manager.init_app(app)
    bcrypt.init_app(app)
    migrate.init_app(app, db)
    
    from app.routes import auth, schedules, sales, expenses, reports, employees, shifts, schedule_summary, notifications, coverage, ml_predictions, ml_dashboard, employee_schedule, job_positions, time_tracking, payroll, csv_import, holidays, store_hours, vacation_periods, absence_requests, social_security, employee_documents, fudo_sync, menu, public_menu, permissions, suppliers, product_categories, products, supplies, pos_config, pos_floor, pos_sales, pos_cash, pos_print, fiscal, mercadopago as mercadopago_routes, cutover as cutover_routes, config as config_routes, loyalty_pos, loyalty_public, loyalty_admin, recipes as recipes_routes, fudo_payment_maps
    app.register_blueprint(auth.bp)
    app.register_blueprint(schedules.bp)
    app.register_blueprint(shifts.bp)
    app.register_blueprint(schedule_summary.bp)
    app.register_blueprint(notifications.bp)
    app.register_blueprint(coverage.bp)
    app.register_blueprint(ml_predictions.bp)
    app.register_blueprint(ml_dashboard.bp)
    app.register_blueprint(sales.bp)
    app.register_blueprint(expenses.bp)
    app.register_blueprint(reports.bp)
    app.register_blueprint(employees.bp)
    app.register_blueprint(employee_schedule.bp)
    app.register_blueprint(job_positions.bp)
    app.register_blueprint(time_tracking.bp)
    app.register_blueprint(payroll.payroll_bp)
    app.register_blueprint(csv_import.csv_import_bp)
    app.register_blueprint(holidays.holidays_bp)
    app.register_blueprint(store_hours.bp)
    app.register_blueprint(vacation_periods.bp)
    app.register_blueprint(absence_requests.absence_bp)
    app.register_blueprint(social_security.social_security_bp)
    app.register_blueprint(employee_documents.employee_documents_bp)
    app.register_blueprint(fudo_sync.bp)
    app.register_blueprint(menu.bp)
    app.register_blueprint(public_menu.bp)
    app.register_blueprint(permissions.permissions_bp)
    app.register_blueprint(suppliers.bp)
    app.register_blueprint(product_categories.bp)
    app.register_blueprint(products.bp)
    app.register_blueprint(supplies.bp)
    app.register_blueprint(config_routes.config_bp)
    app.register_blueprint(pos_config.bp)
    app.register_blueprint(pos_floor.bp)
    app.register_blueprint(pos_sales.bp)
    app.register_blueprint(pos_cash.bp)
    app.register_blueprint(fudo_payment_maps.bp)
    app.register_blueprint(pos_print.bp)
    app.register_blueprint(fiscal.bp)
    app.register_blueprint(mercadopago_routes.bp)
    app.register_blueprint(cutover_routes.bp)
    app.register_blueprint(loyalty_pos.bp)
    app.register_blueprint(loyalty_public.bp)
    app.register_blueprint(loyalty_admin.bp)
    app.register_blueprint(recipes_routes.bp)
    from app.routes import vouchers as vouchers_routes
    app.register_blueprint(vouchers_routes.bp)
    from app.routes import dinner_public
    app.register_blueprint(dinner_public.bp)
    from app.routes import dinner_admin
    app.register_blueprint(dinner_admin.bp)
    from app.routes import dinner_pos
    app.register_blueprint(dinner_pos.bp)
    
    @app.route('/health')
    def health():
        return {'status': 'ok'}, 200
    
    return app
