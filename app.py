from flask import Flask, jsonify, request, render_template, redirect, url_for, flash, session, abort
from flask_cors import CORS
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os
import datetime
import requests
from functools import wraps

from models import db, Component, User, UsageStat, SavedSimulation
import thermo_engine
import optimization_engine
import diagnostic_engine
import distillation_engine

app = Flask(__name__)
app.config['SECRET_KEY'] = 'processinsight_super_secret_key'
app.config['GEMINI_API_KEY'] = 'AIzaSyCbP2MShGCkj8pR8Z0v-3wAWeC0CAiXdGc'
CORS(app)

basedir = os.path.abspath(os.path.dirname(__name__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'thermo.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

ADMIN_USERNAME = "ProcessInsight"
ADMIN_PASSWORD = "admin123"

def is_platform_admin(user):
    return (
        user.is_authenticated
        and user.username == ADMIN_USERNAME
        and bool(user.is_admin)
    )

def resolve_distillation_q(form):
    """Convertit les paramètres d'état thermique d'alimentation en facteur q."""
    q_mode = form.get('dist_q_mode', 'direct')
    if q_mode == 'state':
        state = form.get('dist_q_state', 'liquid_sat')
        if state == 'liquid_sub':
            return 1.3
        if state == 'liquid_sat':
            return 1.0
        if state == 'liq_vap':
            return form.get('dist_q_liq_frac', 0.5, type=float)
        if state == 'vap_sat':
            return 0.0
        if state == 'vap_super':
            return -0.4
    return form.get('dist_feed_q', form.get('feed_q', 1.0, type=float), type=float)


def distillation_thermo_model(form, default_model):
    model = form.get('dist_thermo_model', default_model)
    if model in ('NRTL', 'Raoult'):
        return model
    return 'NRTL' if default_model != 'Ideal' else 'Raoult'


def ensure_platform_admin():
    admin = User.query.filter_by(username=ADMIN_USERNAME).first()
    if not admin:
        admin = User(
            username=ADMIN_USERNAME,
            first_name="Admin",
            last_name="ProcessInsight",
            email="appthermoadmin@gmail.com",
            city_country="Maroc",
            age=35,
            profession="Administrateur",
            is_verified=True
        )
        db.session.add(admin)

    admin.password_hash = generate_password_hash(ADMIN_PASSWORD, method='pbkdf2:sha256')
    admin.is_admin = True
    admin.is_verified = True
    admin.verification_token = None

    User.query.filter(User.username != ADMIN_USERNAME).update(
        {User.is_admin: False},
        synchronize_session=False
    )
    db.session.commit()

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_platform_admin(current_user):
            flash("AccÃ¨s refusÃ©.")
            return redirect(url_for('config_page'))
        return f(*args, **kwargs)
    return decorated_function

# --- INTERNATIONALISATION ---
translations = {
    "fr": {
        "title": "Nouvelle Simulation", "history": "Mon Historique", "admin_panel": "Panel Admin", "logout": "Quitter",
        "lang": "fr", "config": "Configuration du ProcÃ©dÃ©", "sim": "Simuler le ProcÃ©dÃ©",
        "results": "RÃ©sultats IntÃ©graux", "profile": "Mon Profil"
    }
}

@app.context_processor
def inject_translations():
    lang = 'fr'
    session['lang'] = lang
    return dict(
        lang=lang,
        _t=lambda key: translations[lang].get(key, key),
        is_platform_admin=is_platform_admin
    )

with app.app_context():
    db.create_all()
    from db_migrate import sync_component_catalog
    sync_component_catalog()
    ensure_platform_admin()


def resolve_extraction_solvent(comp1, comp2, form, temperature):
    """
    Résout le solvant pour l'extraction L-L : mode manuel (comp3) ou auto (moteur Hansen).
    Retourne (comp3, selection_info dict).
    """
    from db_migrate import get_solvent_components
    import solvent_engine

    mode = form.get("ext_solvent_mode", "manual")
    selection = {"mode": mode}

    if mode == "auto":
        candidates = get_solvent_components()
        best = solvent_engine.select_best_solvent(comp1, comp2, candidates, temperature)
        if not best:
            selection["error"] = "Aucun solvant candidat dans la base."
            return None, selection
        comp3 = Component.query.get(best["id"])
        selection.update(best)
        selection["auto_selected"] = True
        return comp3, selection

    comp3_id = form.get("comp3_id") or form.get("ext_solvent_id")
    if not comp3_id:
        return None, selection
    comp3 = Component.query.get(int(comp3_id))
    if comp3:
        ev = solvent_engine.evaluate_solvent(comp1, comp2, comp3, temperature)
        selection.update(ev)
        selection["auto_selected"] = False
    return comp3, selection

# --- ROUTES ---

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username')).first()
        if user and check_password_hash(user.password_hash, request.form.get('password')):
            if not user.is_verified:
                flash("Veuillez vÃ©rifier votre adresse email avant de vous connecter.")
                return redirect(url_for('login'))
                
            login_user(user)
            
            # Tracking IP & Pays
            ip = request.remote_addr
            country = "Local/Unknown"
            try:
                # Appel API externe pour gÃ©olocalisation (ip-api.com est gratuit et sans clÃ©)
                geo_resp = requests.get(f"http://ip-api.com/json/{ip}", timeout=2).json()
                if geo_resp.get('status') == 'success':
                    country = geo_resp.get('country', 'Unknown')
            except: pass
            
            db.session.add(UsageStat(user_id=user.id, ip_address=ip, country=country))
            db.session.commit()
            
            return redirect(url_for('select_page'))
        flash("Identifiants incorrects")
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        
        if User.query.filter_by(username=username).first():
            flash("Ce nom d'utilisateur existe dÃ©jÃ .")
            return redirect(url_for('register'))
            
        import re
        email_pattern = r'^[\w\.-]+@[\w\.-]+\.\w+$'
        if not re.match(email_pattern, email):
            flash("Format d'adresse email invalide.")
            return redirect(url_for('register'))
            
        if User.query.filter_by(email=email).first():
            flash("Cette adresse email est dÃ©jÃ  utilisÃ©e.")
            return redirect(url_for('register'))
            
        hashed_pw = generate_password_hash(request.form.get('password'), method='pbkdf2:sha256')
        import secrets
        v_token = secrets.token_hex(16)
        
        new_user = User(
            username=username, 
            password_hash=hashed_pw, 
            is_admin=False,
            is_verified=True,
            verification_token=v_token,
            first_name=request.form.get('first_name'),
            last_name=request.form.get('last_name'),
            email=email,
            city_country=request.form.get('city_country'),
            age=request.form.get('age', type=int),
            profession=request.form.get('profession')
        )
        db.session.add(new_user)
        db.session.commit()
        
        from mail_helper import send_verification_email
        try:
            send_verification_email(email, v_token)
        except Exception as e:
            print(f"SMTP Email Send Failed: {e}")
            
        print(f"LOCAL VERIFICATION LINK FOR {username}: http://127.0.0.1:5000/verify/{v_token}")
        
        flash("Inscription rÃ©ussie ! Votre compte a Ã©tÃ© automatiquement activÃ© (environnement local).")
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/')
def index():
    return render_template('index.html', user=current_user)

@app.route('/contact', methods=['POST'])
def contact():
    name = (request.form.get('name') or '').strip()
    email = (request.form.get('email') or '').strip()
    subject = (request.form.get('subject') or '').strip()
    message = (request.form.get('message') or '').strip()

    if not all([name, email, subject, message]):
        flash("Veuillez remplir tous les champs du formulaire de contact.")
        return redirect(url_for('index') + '#contact-section')

    import re
    email_pattern = r'^[\w\.-]+@[\w\.-]+\.\w+$'
    if not re.match(email_pattern, email):
        flash("Veuillez saisir une adresse e-mail valide.")
        return redirect(url_for('index') + '#contact-section')

    from mail_helper import send_contact_email
    if send_contact_email(name, email, subject, message):
        flash("Message envoyÃ© avec succÃ¨s ! Notre Ã©quipe vous contactera sous 24h.")
    else:
        flash("Erreur lors de l'envoi du message. Veuillez rÃ©essayer.")

    return redirect(url_for('index') + '#contact-section')

@app.route('/select')
@login_required
def select_page():
    return render_template('select.html', user=current_user)

@app.route('/config', methods=['GET', 'POST'])
@login_required
def config_page():
    selected = request.args.getlist('process')
    if not selected and request.method == 'POST':
        selected = request.form.getlist('process')
        
    if not selected:
        return redirect(url_for('select_page'))
        
    from db_migrate import get_solvent_components
    return render_template('config.html', 
                           components=Component.query.all(),
                           solvents=get_solvent_components(),
                           user=current_user, 
                           selected_processes=selected)

@app.route('/load_sim/<int:sim_id>')
@login_required
def load_sim(sim_id):
    from models import SavedSimulation
    sim = SavedSimulation.query.get_or_404(sim_id)
    if sim.user_id != current_user.id:
        flash("AccÃ¨s refusÃ©.")
        return redirect(url_for('history_page'))
    from db_migrate import get_solvent_components
    return render_template('config.html', components=Component.query.all(),
                           solvents=get_solvent_components(), user=current_user, sim=sim)

@app.route('/simulate', methods=['GET', 'POST'])
@login_required
def simulate_page():
    if request.method == 'GET': return redirect(url_for('config_page'))
    
    comp1 = Component.query.get(request.form.get('comp1_id', type=int))
    comp2 = Component.query.get(request.form.get('comp2_id', type=int))
    T = request.form.get('temperature', 80.0, type=float)
    process_types_preview = request.form.getlist('process_types')
    solvent_selection = None
    comp3_id = request.form.get('comp3_id')
    comp3 = Component.query.get(int(comp3_id)) if comp3_id else None

    if 'extraction' in process_types_preview:
        comp3, solvent_selection = resolve_extraction_solvent(comp1, comp2, request.form, T)
        if not comp3:
            flash("Extraction L-L : choisissez un solvant ou activez la sélection automatique.")
            return redirect(url_for('config_page'))
    
    P_sys = request.form.get('pressure', 101.325, type=float)
    x1 = request.form.get('x1', 0.5, type=float)
    x2 = request.form.get('x2', None, type=float)
    process_types = request.form.getlist('process_types')
    if not process_types:
        p_single = request.form.get('process_type')
        if p_single:
            process_types = [p_single]
        else:
            return redirect(url_for('config_page'))
            
    mode_compare = request.form.get('mode_compare')

    model_data = thermo_engine.auto_select_model(T, P_sys, comp1, comp2, comp3, mode=mode_compare)
    model_used = model_data["model"]
    model_explanation = model_data["explanation"]
    
    # Nouveau moteur scientifique intÃ©gral
    data = thermo_engine.calculate_science_matrices(model_used, x1, T, P_sys, comp1, comp2, comp3, x2=x2)
    insights = optimization_engine.get_insights(data["y1"], x1, T, P_sys, comp1, data["P_bubble"])
    
    import process_io

    op_results = {}
    for p_type in process_types:
        if p_type == 'distillation':
            feed_q = resolve_distillation_q(request.form)
            thermo_model = distillation_thermo_model(request.form, model_used)
            dist_in = process_io.parse_distillation_inputs(
                request.form, comp1, comp2, T, P_sys, x1, feed_q, thermo_model
            )
            dist_result = distillation_engine.calculate_distillation_advanced(
                dist_in["F_kmol_h"], dist_in["x_feed"], dist_in["xD"], dist_in["xB"],
                dist_in["R"], dist_in["q"], P_sys,
                comp1, comp2, model_type=thermo_model, tray_eff=dist_in["tray_efficiency"]
            )
            if dist_result.get('success'):
                dist_result['q_info'] = distillation_engine.calculate_q_properties(
                    feed_q, x1, comp1, comp2, P_sys, thermo_model
                )
            else:
                insights.append({
                    'type': 'warning',
                    'message': dist_result.get('error', 'Simulation distillation impossible.')
                })
                dist_result = thermo_engine.calculate_mccabe_thiele(
                    x1, dist_in["xD"], dist_in["xB"], dist_in["R"], feed_q,
                    data['diagrams']['xy'], F_flow=dist_in["F_kmol_h"]
                )
            op_results['distillation'] = process_io.attach_process_result(
                dist_result, dist_in, process_io.distillation_outputs(dist_result)
            )
        elif p_type == 'pump':
            pump_in = process_io.parse_pump_inputs(request.form, P_sys, comp1)
            raw = thermo_engine.calculate_pump(
                pump_in["flow_m3_h"], pump_in["P_in_kPa"],
                pump_in["P_out_kPa"], pump_in["efficiency"]
            )
            op_results["pump"] = process_io.attach_process_result(
                raw, pump_in, process_io.pump_outputs(raw)
            )
        elif p_type == 'compressor':
            comp_in = process_io.parse_compressor_inputs(request.form, P_sys, comp1, T)
            raw = thermo_engine.calculate_compressor(
                comp_in["flow_m3_h"], comp_in["T_in_C"],
                comp_in["P_in_kPa"], comp_in["P_out_kPa"], comp_in["efficiency"]
            )
            op_results["compressor"] = process_io.attach_process_result(
                raw, comp_in, process_io.compressor_outputs(raw)
            )
        elif p_type == 'heat_exchanger':
            hex_in = process_io.parse_hex_inputs(request.form)
            raw = process_io.run_hex(hex_in)
            op_results["heat_exchanger"] = process_io.attach_process_result(
                raw, hex_in, process_io.hex_outputs(raw)
            )
        elif p_type == 'extraction':
            import extraction_engine
            import solvent_engine
            ext_inputs = {
                "F": request.form.get('ext_flow_l', 100.0, type=float),
                "S": request.form.get('ext_flow_v', 150.0, type=float),
                "xF": request.form.get('ext_xf', 0.15, type=float),
                "xR": request.form.get('ext_xn', 0.02, type=float),
                "yS": request.form.get('ext_ys', 0.0, type=float),
                "K_manual": request.form.get('ext_K', 0.0, type=float),
                "process_type": request.form.get('ext_process_type', 'counter_current'),
                "solute": comp1.name if comp1 else "",
                "diluant": comp2.name if comp2 else "",
                "solvant": comp3.name if comp3 else "",
            }
            L = ext_inputs["F"]
            V = ext_inputs["S"]
            xn = ext_inputs["xR"]
            ys = ext_inputs["yS"]
            xf = ext_inputs["xF"]
            K = ext_inputs["K_manual"]
            process_type = ext_inputs["process_type"]
            if K < 0.1 and solvent_selection and solvent_selection.get("k_estimated"):
                K = solvent_selection["k_estimated"]
            elif K < 0.1 and comp3:
                K = solvent_engine.estimate_partition_coefficient(comp1, comp2, comp3, T)
            ext_raw = extraction_engine.calculate_ll_extraction(
                xf, xn, ys, L, V, K,
                process_type=process_type,
                thermo_K=None,
            )
            ext_out = {
                "n_stages": ext_raw.get("n_stages"),
                "n_kremser": ext_raw.get("n_kremser"),
                "yield_pct": ext_raw.get("yield_pct"),
                "K": ext_raw.get("K"),
                "flows": ext_raw.get("flows"),
                "success": ext_raw.get("success"),
            }
            op_results["extraction"] = process_io.attach_process_result(
                ext_raw, ext_inputs, ext_out
            )
            op_results["extraction"]["K_source"] = (
                "manuel" if ext_inputs["K_manual"] >= 0.1 else "solvant/Hansen"
            )
            if solvent_selection:
                op_results["extraction"]["solvent_selection"] = solvent_selection
        elif p_type == 'absorption':
            import absorption_engine
            abs_T_gas = request.form.get('abs_T_gas', T, type=float)
            abs_T_liq = request.form.get('abs_T_liq', T - 5, type=float)
            abs_inputs = {
                "G": request.form.get('abs_flow_g', 1000.0, type=float),
                "L": request.form.get('abs_flow_l', 1500.0, type=float),
                "y_in": request.form.get('abs_y_in', 0.05, type=float),
                "y_out": request.form.get('abs_y_out', 0.005, type=float),
                "x_in": request.form.get('abs_x_in', 0.0, type=float),
                "m_manual": request.form.get('abs_m', 0.0, type=float),
                "column_type": request.form.get('abs_column_type', 'tray'),
                "absorption_type": request.form.get('abs_type', 'physical'),
                "flow_direction": request.form.get('abs_flow_direction', 'counter_current'),
                "T_gas_C": abs_T_gas,
                "T_liq_C": abs_T_liq,
                "hetp": request.form.get('abs_hetp', 0.5, type=float),
                "tray_eff": request.form.get('abs_tray_eff', 0.65, type=float),
                "solute_gaz": comp1.name if comp1 else "",
                "absorbant_liquide": comp2.name if comp2 else "",
            }
            m = abs_inputs["m_manual"]
            if m < 0.1:
                m = absorption_engine.estimate_m_from_components(
                    comp1, comp2, T_c=0.5 * (abs_T_gas + abs_T_liq)
                )
            abs_raw = absorption_engine.calculate_gas_absorption(
                abs_inputs["y_in"],
                abs_inputs["y_out"],
                abs_inputs["x_in"],
                abs_inputs["G"],
                abs_inputs["L"],
                m,
                column_type=abs_inputs["column_type"],
                absorption_type=abs_inputs["absorption_type"],
                flow_direction=abs_inputs["flow_direction"],
                T_gas_C=abs_inputs["T_gas_C"],
                T_liq_C=abs_inputs["T_liq_C"],
                P_kpa=P_sys,
                hetp=abs_inputs["hetp"],
                tray_efficiency=abs_inputs["tray_eff"],
                rho_l=request.form.get('abs_rho_l', 1000.0, type=float),
                mu_l=request.form.get('abs_mu_l', 0.001, type=float),
                MW_l=request.form.get('abs_MW_l', 18.0, type=float),
                column_d=request.form.get('abs_column_d', 0.6, type=float),
                thermo_m=None,
            )
            abs_out = {
                "n_stages": abs_raw.get("n_stages"),
                "yield_pct": abs_raw.get("yield_pct"),
                "Z_m": abs_raw.get("Z"),
                "A": abs_raw.get("A"),
                "x_out": abs_raw.get("x_out"),
                "m": abs_raw.get("m"),
                "success": abs_raw.get("success"),
            }
            op_results["absorption"] = process_io.attach_process_result(
                abs_raw, abs_inputs, abs_out
            )
            op_results["absorption"]["m_source"] = (
                "manuel" if abs_inputs["m_manual"] >= 0.1 else "Henry estimé (soluté/absorbant)"
            )
        elif p_type == 'flash':
            flash_in = process_io.parse_flash_inputs(request.form, T, P_sys, x1, comp1, comp2)
            flash_raw = process_io.run_flash(flash_in)
            op_results["flash"] = process_io.attach_process_result(
                flash_raw, flash_in, {
                    "psi": flash_raw["psi"],
                    "flow_v_pct": flash_raw["flow_v_pct"],
                    "flow_l_pct": flash_raw["flow_l_pct"],
                    "P_flash_kPa": flash_raw["p_flash"],
                    "T_flash_C": flash_raw["t_flash"],
                }
            )

    data["equilibrium"] = {"P_sys": P_sys}
    
    # --- DIAGNOSTIC IA ---
    # On structure les inputs et rÃ©sultats pour le moteur
    diag_inputs = dict(request.form)
    # L'objet results principal
    results = {
        "process_types": process_types,
        "mode_compare": mode_compare,
        "is_ternary": bool(comp3),
        "components": [comp1.name, comp2.name] + ([comp3.name] if comp3 else []),
        "model_used": model_used,
        "model_explanation": model_explanation,
        "data": data,
        "op_results": op_results,
        "insights": insights,
        "equilibrium": {"T": T, "P_sys": P_sys},
        "solvent_selection": solvent_selection,
    }
    
    # On appelle le moteur
    all_diagnostics = []
    for p_type in process_types:
        try:
            diag = diagnostic_engine.run_diagnostics(p_type, diag_inputs, results)
            if diag:
                all_diagnostics.extend(diag)
        except Exception as e:
            print(f"Erreur diag {p_type}: {e}")
            
    results["diagnostics"] = all_diagnostics

    # --- SAUVEGARDE AUTOMATIQUE ---
    try:
        from models import SavedSimulation
        new_sim = SavedSimulation(
            user_id=current_user.id,
            process_type=",".join(process_types),
            comp1_name=comp1.name,
            comp2_name=comp2.name,
            comp3_name=comp3.name if comp3 else None,
            temperature=T,
            pressure=P_sys,
            x1=x1,
            model_used=model_used,
            p_bubble=data["P_bubble"],
            y1=data["y1"]
        )
        db.session.add(new_sim)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"Erreur lors de la sauvegarde automatique : {e}")

    return render_template('simulation.html', results=results, user=current_user)

@app.route('/save_simulation', methods=['POST'])
@login_required
def save_simulation():
    sim = SavedSimulation(
        user_id=current_user.id,
        process_type=request.form.get('process_type'),
        comp1_name=request.form.get('comp1_name'),
        comp2_name=request.form.get('comp2_name'),
        model_used=request.form.get('model_used')
    )
    db.session.add(sim)
    db.session.commit()
    flash("Simulation enregistrÃ©e !")
    return redirect(url_for('history_page'))

@app.route('/history')
@login_required
def history_page():
    sims = SavedSimulation.query.filter_by(user_id=current_user.id).order_by(SavedSimulation.saved_at.desc()).limit(20).all()
    return render_template('history.html', sims=sims)

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile_page():
    if request.method == 'POST':
        current_user.first_name = request.form.get('first_name')
        current_user.last_name = request.form.get('last_name')
        current_user.email = request.form.get('email')
        current_user.city_country = request.form.get('city_country')
        current_user.age = request.form.get('age', type=int)
        current_user.profession = request.form.get('profession')
        
        new_password = request.form.get('password')
        if new_password:
            current_user.password_hash = generate_password_hash(new_password, method='pbkdf2:sha256')
            
        db.session.commit()
        flash("Profil mis Ã  jour avec succÃ¨s !")
        return redirect(url_for('profile_page'))
        
    return render_template('profile.html', user=current_user)

@app.route('/verify/<token>')
def verify_email(token):
    user = User.query.filter_by(verification_token=token).first()
    if user:
        user.is_verified = True
        user.verification_token = None
        db.session.commit()
        flash("Votre compte a Ã©tÃ© vÃ©rifiÃ© avec succÃ¨s ! Vous pouvez maintenant vous connecter.")
    else:
        flash("Lien de vÃ©rification invalide ou expirÃ©.")
    return redirect(url_for('login'))

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email')
        user = User.query.filter_by(email=email).first()
        if user:
            import secrets
            from mail_helper import send_reset_email
            token = secrets.token_hex(16)
            user.reset_token = token
            db.session.commit()
            
            if send_reset_email(email, token):
                flash("Un email de rÃ©initialisation de mot de passe a Ã©tÃ© envoyÃ©.")
            else:
                flash("Erreur lors de l'envoi de l'email. Veuillez rÃ©essayer.")
        else:
            flash("Cette adresse email n'est pas enregistrÃ©e.")
        return redirect(url_for('forgot_password'))
    return render_template('forgot_password.html')

@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    user = User.query.filter_by(reset_token=token).first()
    if not user:
        flash("Lien de rÃ©initialisation invalide ou expirÃ©.")
        return redirect(url_for('login'))
        
    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            flash("Les mots de passe ne correspondent pas.")
            return render_template('reset_password.html', token=token)
            
        user.password_hash = generate_password_hash(password, method='pbkdf2:sha256')
        user.reset_token = None
        db.session.commit()
        flash("Votre mot de passe a Ã©tÃ© rÃ©initialisÃ©. Vous pouvez maintenant vous connecter.")
        return redirect(url_for('login'))
        
    return render_template('reset_password.html', token=token)


# --- SOLVENT SUGGESTION API (Hansen + sélectivité L-L) ---
@app.route('/api/suggest_solvent', methods=['POST'])
@login_required
def suggest_solvent():
    import solvent_engine
    from db_migrate import get_solvent_components

    data = request.json or {}
    comp1_id = data.get('comp1_id')
    comp2_id = data.get('comp2_id')
    temperature = float(data.get('temperature', 25))

    if not comp1_id or not comp2_id:
        return jsonify({"error": "Composants manquants"}), 400

    comp1 = Component.query.get(comp1_id)
    comp2 = Component.query.get(comp2_id)
    if not comp1 or not comp2:
        return jsonify({"error": "Composants non trouvés"}), 404

    candidates = get_solvent_components()
    suggestions = solvent_engine.rank_solvents(comp1, comp2, candidates, temperature, top_n=5)
    best = suggestions[0] if suggestions else None

    return jsonify({
        "suggestions": suggestions,
        "best": best,
        "solute": comp1.name,
        "diluent": comp2.name,
    })

# --- ROUTE IA COPILOT ---
from agent_ai import ProcessInsightCopilot

@app.route('/api/ask_ai', methods=['POST'])
@login_required
def ask_ai():
    data = request.json
    api_key = data.get('api_key') or app.config.get('GEMINI_API_KEY')
    context_data = data.get('context_data', {})
    user_question = data.get('question', None)
    
    # Save the key in session for future requests if provided in request
    if data.get('api_key'):
        session['gemini_api_key'] = api_key
    elif not api_key:
        api_key = session.get('gemini_api_key')
        
    copilot = ProcessInsightCopilot()
    answer = copilot.generate_expert_analysis(api_key, context_data, user_question)
    
    return jsonify({"answer": answer})

@app.route('/admin')
@admin_required
def admin_dashboard():
    all_users = User.query.all()
    all_stats = UsageStat.query.order_by(UsageStat.login_time.desc()).all()
    all_sims = SavedSimulation.query.order_by(SavedSimulation.saved_at.desc()).all()
    
    # Calcul des statistiques simplifiÃ©es
    stats_summary = {
        "total_users": len(all_users),
        "total_sims": len(all_sims),
        "total_logins": len(all_stats),
        "student_count": len([u for u in all_users if u.profession == "Ã‰tudiant"]),
        "engineer_count": len([u for u in all_users if u.profession == "IngÃ©nieur"])
    }
    
    return render_template('admin_dashboard.html', 
        users=all_users, 
        stats=all_stats, 
        sims=all_sims,
        summary=stats_summary
    )

if __name__ == '__main__':
    app.run(debug=True, port=5000)

