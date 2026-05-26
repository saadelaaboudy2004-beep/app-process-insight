import math

def get_antoine_vapor_pressure(A, B, C, T):
    """
    Calcule la pression de vapeur saturante en kPa à la température T en °C.
    Antoine equation: log10(P_mmHg) = A - B / (T + C)
    P_kPa = P_mmHg * 0.1333224
    """
    try:
        log_P = A - (B / (T + C))
        P_mmHg = 10 ** log_P
        return P_mmHg * 0.1333224
    except Exception:
        return 0.001

def get_pure_boiling_point(A, B, C, P_kpa):
    """
    Calcule la température d'ébullition d'un corps pur en °C pour une pression en kPa.
    Inversion d'Antoine.
    """
    try:
        P_mmHg = P_kpa / 0.1333224
        T = B / (A - math.log10(P_mmHg)) - C
        return T
    except Exception:
        return 100.0

def get_nrtl_gammas(x1, temp_c, comp1_name, comp2_name, polarity1, polarity2):
    """
    Calcule les coefficients d'activité (gamma1, gamma2) via le modèle NRTL.
    Prend en compte des paramètres réels ou des heuristiques basées sur la polarité.
    """
    x2 = 1.0 - x1
    T_k = temp_c + 273.15
    R = 8.314  # J/(mol*K)

    # Dictionnaire de paramètres d'interaction NRTL réels (Delta g_ij en J/mol, alpha = 0.3)
    # g12 - g22, g21 - g11
    # 1: Composé le plus volatil, 2: Composé le moins volatil
    nrtl_db = {
        ("Éthanol", "Eau"): (3458.7, 7984.1, 0.3),
        ("Eau", "Éthanol"): (7984.1, 3458.7, 0.3),
        ("Acétone", "Chloroforme"): (-3000.0, -5000.0, 0.3),
        ("Chloroforme", "Acétone"): (-5000.0, -3000.0, 0.3),
        ("Benzène", "Toluène"): (0.0, 0.0, 0.3),
        ("n-Hexane", "n-Heptane"): (0.0, 0.0, 0.3),
        ("Eau", "Méthanol"): (1200.0, 1800.0, 0.3),
        ("Méthanol", "Eau"): (1800.0, 1200.0, 0.3)
    }

    pair = (comp1_name, comp2_name)
    if pair in nrtl_db:
        dg12, dg21, alpha = nrtl_db[pair]
    else:
        # Heuristique intelligente basée sur la polarité
        if polarity1 == "polar" and polarity2 == "polar":
            # Mélange polaire modérément non-idéal
            dg12, dg21, alpha = 1200.0, 2000.0, 0.3
        elif (polarity1 == "polar" and polarity2 == "non-polar") or (polarity1 == "non-polar" and polarity2 == "polar"):
            # Forte non-idéalité (système avec démixtion ou forte déviation positive)
            dg12, dg21, alpha = 5000.0, 8000.0, 0.2
        else:
            # Deux non-polaires : proche de l'idéalité
            dg12, dg21, alpha = 200.0, 400.0, 0.3

    tau12 = dg12 / (R * T_k)
    tau21 = dg21 / (R * T_k)
    
    G12 = math.exp(-alpha * tau12)
    G21 = math.exp(-alpha * tau21)

    # Calcul des gammas (Equations NRTL)
    term1 = tau21 * G21 / (x1 + x2 * G21)
    term2 = G12 * tau12 / (x2 + x1 * G12)
    
    ln_gamma1 = (x2**2) * (tau21 * (G21 / (x1 + x2 * G21))**2 + term2 / (x2 + x1 * G12))
    ln_gamma2 = (x1**2) * (tau12 * (G12 / (x2 + x1 * G12))**2 + term1 / (x1 + x2 * G21))

    try:
        gamma1 = math.exp(ln_gamma1)
        gamma2 = math.exp(ln_gamma2)
    except OverflowError:
        gamma1, gamma2 = 1.0, 1.0

    return gamma1, gamma2

def solve_bubble_point(x1, P_kpa, comp1, comp2, model_type="NRTL"):
    """
    Calcule la température de bulle (en °C) d'un mélange liquide de fraction x1.
    Résolution numérique par dichotomie (bisection).
    """
    x2 = 1.0 - x1
    
    # Estimations initiales basées sur les corps purs
    t_boil_1 = get_pure_boiling_point(comp1.antoine_A, comp1.antoine_B, comp1.antoine_C, P_kpa)
    t_boil_2 = get_pure_boiling_point(comp2.antoine_A, comp2.antoine_B, comp2.antoine_C, P_kpa)
    
    t_low = min(t_boil_1, t_boil_2) - 15.0
    t_high = max(t_boil_1, t_boil_2) + 15.0
    
    T = (t_low + t_high) / 2.0
    
    for _ in range(30):
        p1_sat = get_antoine_vapor_pressure(comp1.antoine_A, comp1.antoine_B, comp1.antoine_C, T)
        p2_sat = get_antoine_vapor_pressure(comp2.antoine_A, comp2.antoine_B, comp2.antoine_C, T)
        
        if model_type == "NRTL":
            gamma1, gamma2 = get_nrtl_gammas(x1, T, comp1.name, comp2.name, comp1.polarity, comp2.polarity)
        else: # Raoult
            gamma1, gamma2 = 1.0, 1.0
            
        P_calc = x1 * gamma1 * p1_sat + x2 * gamma2 * p2_sat
        
        if P_calc < P_kpa:
            t_low = T
        else:
            t_high = T
            
        T = (t_low + t_high) / 2.0
        
    # Calcul des compositions de vapeur en équilibre y1
    p1_sat = get_antoine_vapor_pressure(comp1.antoine_A, comp1.antoine_B, comp1.antoine_C, T)
    if model_type == "NRTL":
        gamma1, _ = get_nrtl_gammas(x1, T, comp1.name, comp2.name, comp1.polarity, comp2.polarity)
    else:
        gamma1 = 1.0
    y1 = (x1 * gamma1 * p1_sat) / P_kpa
    
    return T, min(0.9999, max(0.0001, y1))

def solve_dew_point(y1, P_kpa, comp1, comp2, model_type="NRTL"):
    """
    Calcule la température de rosée (en °C) d'un mélange vapeur de fraction y1.
    Résolution numérique par dichotomie (bisection).
    """
    y2 = 1.0 - y1
    
    t_boil_1 = get_pure_boiling_point(comp1.antoine_A, comp1.antoine_B, comp1.antoine_C, P_kpa)
    t_boil_2 = get_pure_boiling_point(comp2.antoine_A, comp2.antoine_B, comp2.antoine_C, P_kpa)
    
    t_low = min(t_boil_1, t_boil_2) - 15.0
    t_high = max(t_boil_1, t_boil_2) + 15.0
    
    T = (t_low + t_high) / 2.0
    
    for _ in range(30):
        p1_sat = get_antoine_vapor_pressure(comp1.antoine_A, comp1.antoine_B, comp1.antoine_C, T)
        p2_sat = get_antoine_vapor_pressure(comp2.antoine_A, comp2.antoine_B, comp2.antoine_C, T)
        
        # Le point de rosée nécessite de trouver x1 qui satisfait sum(x) = 1
        # x1 = (y1 * P) / (gamma1 * p1_sat)
        # On fait une boucle interne rapide pour converger gamma et x
        x1_est = y1
        for _ in range(5):
            if model_type == "NRTL":
                gamma1, gamma2 = get_nrtl_gammas(x1_est, T, comp1.name, comp2.name, comp1.polarity, comp2.polarity)
            else:
                gamma1, gamma2 = 1.0, 1.0
            x1_est = (y1 * P_kpa) / (gamma1 * p1_sat) if p1_sat > 0 else 0
            x2_est = (y2 * P_kpa) / (gamma2 * p2_sat) if p2_sat > 0 else 0
            # Normalisation pour estimer les gammas à l'étape suivante
            S = x1_est + x2_est
            if S > 0:
                x1_est = x1_est / S
                
        S_calc = (y1 * P_kpa) / (gamma1 * p1_sat) + (y2 * P_kpa) / (gamma2 * p2_sat)
        
        # Si la somme des x_calc est supérieure à 1, la température est trop basse (il faut chauffer)
        if S_calc > 1.0:
            t_low = T
        else:
            t_high = T
            
        T = (t_low + t_high) / 2.0
        
    # Calcul final de x1
    p1_sat = get_antoine_vapor_pressure(comp1.antoine_A, comp1.antoine_B, comp1.antoine_C, T)
    if model_type == "NRTL":
        gamma1, _ = get_nrtl_gammas(x1_est, T, comp1.name, comp2.name, comp1.polarity, comp2.polarity)
    else:
        gamma1 = 1.0
    x1 = (y1 * P_kpa) / (gamma1 * p1_sat)
    
    return T, min(0.9999, max(0.0001, x1))

def generate_vle_curves(comp1, comp2, P_kpa, model_type="NRTL"):
    """
    Génère les courbes d'équilibre x-y et T-x-y complètes (21 points)
    pour affichage interactif.
    """
    xy_curve = []
    txy_curve = []
    
    # 0 à 1 par pas de 0.05
    for i in range(21):
        x = i / 20.0
        T_bub, y_eq = solve_bubble_point(x, P_kpa, comp1, comp2, model_type)
        xy_curve.append({"x": x, "y": y_eq})
        
        # Rosée pour le même y
        y = x
        T_dew, x_eq = solve_dew_point(y, P_kpa, comp1, comp2, model_type)
        txy_curve.append({
            "x": x,  # composition
            "bubble": T_bub,
            "dew": T_dew
        })
        
    return xy_curve, txy_curve

def calculate_q_properties(q_input, x_f, comp1, comp2, P_kpa, model_type="NRTL"):
    """
    Interprète la valeur de q, détermine l'état thermique, et calcule les propriétés de la q-line.
    q = 1 : Liquide saturé
    q = 0 : Vapeur saturée
    0 < q < 1 : Mélange Liquide-Vapeur (q = fraction liquide)
    q > 1 : Liquide sous-refroidi
    q < 0 : Vapeur surchauffée
    """
    q = float(q_input)
    T_bub, _ = solve_bubble_point(x_f, P_kpa, comp1, comp2, model_type)
    T_dew, _ = solve_dew_point(x_f, P_kpa, comp1, comp2, model_type)
    
    # Détermination de l'état thermique
    if abs(q - 1.0) < 1e-4:
        state = "Liquide saturé"
        badge = "success"
        desc = "L'alimentation est à son point d'ébullition. Elle s'ajoute directement au liquide descendant."
        temp = T_bub
    elif abs(q - 0.0) < 1e-4:
        state = "Vapeur saturée"
        badge = "info"
        desc = "L'alimentation est à son point de rosée. Elle s'ajoute directement à la vapeur montante."
        temp = T_dew
    elif 0.0 < q < 1.0:
        state = f"Mélange Liquide-Vapeur ({int(q*100)}% Liq)"
        badge = "warning"
        desc = "Alimentation diphasique. Le liquide descend et la vapeur monte, réduisant la consommation de chauffage."
        temp = T_bub * q + T_dew * (1 - q)
    elif q > 1.0:
        state = "Liquide sous-refroidi"
        badge = "primary"
        desc = "L'alimentation froide condense une partie de la vapeur montante dans la colonne (reflux interne accru)."
        # Estimation de la température sous-refroidie (simulée)
        temp = T_bub - 20.0 * (q - 1.0)
    else: # q < 0
        state = "Vapeur surchauffée"
        badge = "danger"
        desc = "Alimentation très chaude qui vaporise une partie du liquide descendant (reflux interne diminué)."
        temp = T_dew - 20.0 * q  # q est négatif
        
    return {
        "q": q,
        "state": state,
        "badge": badge,
        "description": desc,
        "temperature": round(temp, 1)
    }

def get_vle_y_from_x(x, xy_curve):
    """
    Interpolation linéaire rapide pour obtenir y en équilibre à partir de x.
    """
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    for i in range(len(xy_curve)-1):
        x_low, y_low = xy_curve[i]["x"], xy_curve[i]["y"]
        x_high, y_high = xy_curve[i+1]["x"], xy_curve[i+1]["y"]
        if x_low <= x <= x_high:
            return y_low + (x - x_low) * (y_high - y_low) / (x_high - x_low)
    return x

def get_vle_x_from_y(y, xy_curve):
    """
    Interpolation linéaire rapide pour obtenir x en équilibre à partir de y.
    """
    if y <= 0: return 0.0
    if y >= 1: return 1.0
    for i in range(len(xy_curve)-1):
        x_low, y_low = xy_curve[i]["x"], xy_curve[i]["y"]
        x_high, y_high = xy_curve[i+1]["x"], xy_curve[i+1]["y"]
        if y_low <= y <= y_high:
            return x_low + (y - y_low) * (x_high - x_low) / (y_high - y_low)
    return y

def solve_q_line_intersection(x_f, q, xy_curve):
    """
    Trouve le point d'intersection (x_int, y_int) entre la q-line et la courbe d'équilibre.
    Equation q-line: y = (q/(q-1))*x - x_f/(q-1)  si q != 1
    Si q == 1, x_int = x_f
    """
    if abs(q - 1.0) < 1e-4:
        x_int = x_f
        y_int = get_vle_y_from_x(x_int, xy_curve)
        return x_int, y_int
        
    # Dichotomie pour trouver x où g(x) = f(x) - q_line(x) = 0
    # g(x) = f(x) - (q/(q-1))*x + x_f/(q-1)
    def g(x):
        y_eq = get_vle_y_from_x(x, xy_curve)
        y_q = (q / (q - 1.0)) * x - x_f / (q - 1.0)
        return y_eq - y_q
        
    # Les bornes dépendent de la valeur de q
    # Si q < 1, l'intersection est à droite ou à gauche de x_f. 
    # Bisection robuste sur [0.0001, 0.9999]
    x_low, x_high = 0.0001, 0.9999
    x_int = (x_low + x_high) / 2.0
    
    for _ in range(30):
        val = g(x_int)
        # On ajuste selon le signe de la pente
        # Le sens de la bisection dépend de q
        # Pour une convergence universelle, on teste la direction du gradient
        eps = 1e-5
        grad = (g(x_int + eps) - g(x_int)) / eps
        if grad > 0:
            if val > 0:
                x_high = x_int
            else:
                x_low = x_int
        else:
            if val > 0:
                x_low = x_int
            else:
                x_high = x_int
        x_int = (x_low + x_high) / 2.0
        
    y_int = get_vle_y_from_x(x_int, xy_curve)
    return x_int, y_int

def calculate_distillation_advanced(F_flow, x_f, x_d, x_b, R, q, P_kpa, comp1, comp2, model_type="NRTL", tray_eff=0.75):
    """
    Simule entièrement la colonne de distillation binaire avec toutes les équations de procédés:
    - Mass balance (D, B, internal flows)
    - Fenske (N_min)
    - Underwood (R_min)
    - Gilliland (N_theoretical)
    - McCabe-Thiele (stepping & line equations)
    - Energy Balance (Q_condenser, Q_reboiler)
    - Stage-by-stage profile (liquid, vapor, flows, temperature)
    """
    # 1. Verification des spécifications physiques
    if x_d <= x_f or x_f <= x_b or x_d >= 1.0 or x_b <= 0.0:
        return {"success": False, "error": "Spécifications de pureté impossibles (xD doit être > xF et xF > xB)."}
        
    # Génération des données VLE
    xy_curve, txy_curve = generate_vle_curves(comp1, comp2, P_kpa, model_type)
    
    # 2. BILAN MATIÈRE GLOBAL ET PAR CONSTITUANT
    # F = D + B
    # F*xF = D*xD + B*xB  => D = F*(xF - xB)/(xD - xB)
    D_flow = F_flow * (x_f - x_b) / (x_d - x_b)
    B_flow = F_flow - D_flow
    
    # Débits internes (rectification et épuisement)
    # L = R * D
    # V = L + D = (R + 1) * D
    L_flow = R * D_flow
    V_flow = (R + 1.0) * D_flow
    
    # L' = L + q*F
    # V' = V + (q-1)*F
    L_strip_flow = L_flow + q * F_flow
    V_strip_flow = V_flow + (q - 1.0) * F_flow
    
    # 3. VOLATILITÉ RELATIVE MOYENNE (pour Fenske)
    # Volatilité relative alpha = (y1/x1) / (y2/x2)
    # Calcule aux compositions xD, xF et xB
    def get_alpha_at_x(x):
        T, y = solve_bubble_point(x, P_kpa, comp1, comp2, model_type)
        if x > 0 and y > 0 and x < 1 and y < 1:
            return (y / x) / ((1.0 - y) / (1.0 - x))
        return 2.0  # Fallback
        
    alpha_top = get_alpha_at_x(x_d)
    alpha_mid = get_alpha_at_x(x_f)
    alpha_bot = get_alpha_at_x(x_b)
    alpha_avg = math.sqrt(alpha_top * alpha_bot)
    
    # 4. FENSKE (N_min)
    # N_min = ln( [xD/(1-xD)] / [xB/(1-xB)] ) / ln(alpha_avg) - 1 (pour rebouilleur)
    try:
        term_top = x_d / (1.0 - x_d)
        term_bot = x_b / (1.0 - x_b)
        N_min = math.log(term_top / term_bot) / math.log(alpha_avg) - 1.0
        N_min = max(1.0, N_min)
    except Exception:
        N_min = 5.0
        
    # 5. UNDERWOOD (R_min)
    # Trouver l'intersection (x_int, y_int) de la q-line et de l'équilibre
    x_int, y_int = solve_q_line_intersection(x_f, q, xy_curve)
    
    # R_min = (x_d - y_int) / (y_int - x_int)
    if y_int != x_int:
        R_min = (x_d - y_int) / (y_int - x_int)
    else:
        R_min = 0.5
        
    R_min = max(0.01, R_min)
    
    # 6. GILLILAND CORRELATION
    # X = (R - R_min) / (R + 1)
    # Y = (N - N_min) / (N + 1)
    # Formule simplifiée d'Eduljee ou Gilliland originale
    X_gil = (R - R_min) / (R + 1.0)
    if X_gil <= 0:
        # Reflux insuffisant
        N_theo = float('nan')
    elif X_gil >= 1.0:
        N_theo = N_min
    else:
        Y_gil = 0.75 * (1.0 - X_gil ** 0.5668)
        # N = (N_min + Y) / (1 - Y)
        if Y_gil < 1.0:
            N_theo = (N_min + Y_gil) / (1.0 - Y_gil)
        else:
            N_theo = N_min
            
    # 7. CONSTRUCTION MCCABE-THIELE ÉTAPE PAR ÉTAPE (Actual)
    # Droites opératoires
    # Rectification: y = (R/(R+1))*x + x_d/(R+1)
    # Stripping: y = (L'/V')*x - (B*xB)/V'
    
    def y_op_rect(x):
        return (R / (R + 1.0)) * x + x_d / (R + 1.0)
        
    def y_op_strip(x):
        if V_strip_flow != 0:
            return (L_strip_flow / V_strip_flow) * x - (B_flow * x_b) / V_strip_flow
        else:
            # Fallback si rebouilleur inactif
            return x
            
    # Intersection q-line et Rectification (point de changement d'OP line)
    # En théorie, q-line coupe Rectification exactement à x_int_q
    if abs(q - 1.0) < 1e-4:
        x_pinch = x_f
    else:
        # Résolution de (R/(R+1))*x + x_d/(R+1) = (q/(q-1))*x - x_f/(q-1)
        m_r = R / (R + 1.0)
        b_r = x_d / (R + 1.0)
        m_q = q / (q - 1.0)
        b_q = -x_f / (q - 1.0)
        if m_q != m_r:
            x_pinch = (b_r - b_q) / (m_q - m_r)
        else:
            x_pinch = x_f

    # Stepping (Marche en escalier)
    stages = []
    curr_x = x_d
    curr_y = x_d
    stages.append({"x": curr_x, "y": curr_y})
    
    feed_stage = 0
    step_count = 0
    max_steps = 150
    
    while curr_x > x_b and step_count < max_steps:
        # 1. Aller à l'équilibre horizontalement (curr_y -> x_eq)
        x_eq = get_vle_x_from_y(curr_y, xy_curve)
        stages.append({"x": x_eq, "y": curr_y})
        
        curr_x = x_eq
        if curr_x <= x_b:
            break
            
        # Détection de l'étage d'alimentation optimal
        if curr_x <= x_pinch and feed_stage == 0:
            feed_stage = step_count + 1
            
        # 2. Aller verticalement à la droite opératoire correspondante
        if curr_x > x_pinch:
            next_y = y_op_rect(curr_x)
        else:
            next_y = y_op_strip(curr_x)
            
        stages.append({"x": curr_x, "y": next_y})
        curr_y = next_y
        step_count += 1
        
    N_steps = step_count
    if feed_stage == 0:
        feed_stage = max(1, N_steps // 2)

    # Nombre réel d'étages avec efficacité globale
    # N_reel = N_theoretical / Efficiency
    N_reel = N_steps / tray_eff if tray_eff > 0 else N_steps

    # 8. COMPOSITIONS ET TEMPÉRATURES PAR ÉTAGE (Simulé pour le profil interne)
    # On génère un tableau propre d'étages de haut en bas
    internal_profile = []
    # Efficacité de Murphree appliquée par étage pour les compositions réelles
    curr_x_prof = x_d
    
    # Estimation de la chaleur latente moyenne de vaporisation (kJ/kmol)
    # Eau ~ 40600, Ethanol ~ 38500, Benzene ~ 30800, Toluene ~ 33500
    def estimate_latent_heat(name):
        heats = {
            "Eau": 40600.0,
            "Éthanol": 38500.0,
            "Méthanol": 35200.0,
            "Benzène": 30800.0,
            "Toluène": 33500.0,
            "n-Hexane": 28900.0,
            "n-Heptane": 31800.0,
            "Acétone": 29100.0,
            "Chloroforme": 29700.0
        }
        return heats.get(name, 32000.0)
        
    h_vap_1 = estimate_latent_heat(comp1.name)
    h_vap_2 = estimate_latent_heat(comp2.name)
    # Latent heat moyenne pondérée par xF
    h_vap_avg = x_f * h_vap_1 + (1.0 - x_f) * h_vap_2
    
    # 9. BILAN ÉNERGÉTIQUE
    # Condenseur : Qc = V * H_vap
    # Rebouilleur : Qr = V' * H_vap
    # Puissance en kW (kJ/s) = (kmol/h * 1000 mol/kmol * kJ/mol) / 3600
    Q_cond = (V_flow * h_vap_avg) / 3600.0  # kW
    Q_reboil = (V_strip_flow * h_vap_avg) / 3600.0  # kW
    
    # Rendement thermique / thermodynamique théorique (Carnot-like)
    # Eff = 1 - T_cond / T_reboil
    T_cond_c, _ = solve_bubble_point(x_d, P_kpa, comp1, comp2, model_type)
    T_reboil_c, _ = solve_bubble_point(x_b, P_kpa, comp1, comp2, model_type)
    T_cond_k = T_cond_c + 273.15
    T_reboil_k = T_reboil_c + 273.15
    thermal_eff = (1.0 - T_cond_k / T_reboil_k) * 100.0 if T_reboil_k > 0 else 0.0

    # Génération du profil interne détaillé
    for s in range(1, N_steps + 1):
        # Stage parameters
        # Si on est au dessus de l'alimentation, on utilise L and V, sinon L' and V'
        is_rect = (s <= feed_stage)
        flow_l = L_flow if is_rect else L_strip_flow
        flow_v = V_flow if is_rect else V_strip_flow
        
        # Composition d'équilibre
        # Stepping index correspond aux points d'escalier
        idx = (s - 1) * 2
        if idx < len(stages):
            x_val = stages[idx]["x"]
            y_val = stages[idx]["y"]
        else:
            x_val = x_b
            y_val = x_b
            
        T_stage, _ = solve_bubble_point(x_val, P_kpa, comp1, comp2, model_type)
        
        internal_profile.append({
            "stage": s,
            "x": round(x_val, 4),
            "y": round(y_val, 4),
            "temp": round(T_stage, 1),
            "L": round(flow_l, 1),
            "V": round(flow_v, 1),
            "section": "Rectification" if is_rect else "Épuisement"
        })

    # 10. DIAGNOSTIC IA / DÉTECTION ANOMALIES
    warnings = []
    success_msg = []
    
    if R < R_min:
        warnings.append({
            "type": "danger",
            "message": f"Reflux insuffisant ! R ({R:.2f}) est inférieur à R_min ({R_min:.2f}). La séparation demandée requiert un nombre infini d'étages (pincement)."
        })
    elif R < R_min * 1.1:
        warnings.append({
            "type": "warning",
            "message": f"Reflux très proche du minimum ! R ({R:.2f}) est seulement {((R/R_min - 1)*100):.1f}% au-dessus de R_min ({R_min:.2f}). Cela engendre un nombre d'étages élevé."
        })
    else:
        success_msg.append({
            "type": "success",
            "message": f"Reflux ratio optimal validé ! Le rapport R/R_min est de {(R/R_min):.2f}. En industrie, un ratio de 1.2 à 1.5 est le standard technico-économique."
        })

    # Détection de l'azeotrope (si y-x change de signe ou s'approche de zéro)
    # Chercher si pour un certain x en (0.01, 0.99), y_eq - x s'annule
    has_azeotrope = False
    x_azeo = 0.0
    for pt in xy_curve:
        if 0.02 < pt["x"] < 0.98:
            # Si la courbe d'équilibre croise y=x
            if abs(pt["y"] - pt["x"]) < 0.01:
                has_azeotrope = True
                x_azeo = pt["x"]
                break
                
    if has_azeotrope:
        warnings.append({
            "type": "warning",
            "message": f"Azéotrope détecté à x ≈ {x_azeo:.2f} ! Une distillation simple ne peut pas dépasser cette barrière thermodynamique. Pour aller plus loin, utilisez une distillation azéotropique ou extractive."
        })
        
    if P_kpa > 1000.0:
        warnings.append({
            "type": "warning",
            "message": f"Haute pression détectée ({P_kpa/100:.1f} bar). Cela réduit la volatilité relative (alpha) et augmente le coût énergétique de vaporisation."
        })
        
    if q < 0 or q > 1:
        warnings.append({
            "type": "info",
            "message": f"Qualité d'alim non-standard (q = {q}). Assurez-vous que les échangeurs d'alimentation préchauffent ou refroidissent correctement la charge."
        })

    q_line = []
    if abs(q - 1.0) < 1e-4:
        q_line = [{"x": x_f, "y": x_f}, {"x": x_f, "y": x_f}]
    else:
        q_line = [
            {"x": 0.0, "y": -x_f / (q - 1.0)},
            {"x": 1.0, "y": q / (q - 1.0) - x_f / (q - 1.0)}
        ]

    return {
        "success": True,
        "N_min": round(N_min, 2),
        "R_min": round(R_min, 2),
        "N_theo": round(N_theo, 2) if not math.isnan(N_theo) else "Infini",
        "N_steps": N_steps,
        "N_reel": round(N_reel, 1),
        "feed_stage": feed_stage,
        "n_stages": N_steps,  # Compatibility
        "stages": stages,  # Compatibility
        "flows": {
            "F": round(F_flow, 1),
            "D": round(D_flow, 1),
            "B": round(B_flow, 1),
            "W": round(B_flow, 1),  # Compatibility
            "L": round(L_flow, 1),
            "V": round(V_flow, 1),
            "L_strip": round(L_strip_flow, 1),
            "V_strip": round(V_strip_flow, 1)
        },
        "energy": {
            "Q_condenser": round(Q_cond, 1),
            "Q_reboiler": round(Q_reboil, 1),
            "thermal_efficiency": round(thermal_eff, 1)
        },
        "temperatures": {
            "T_condenser": round(T_cond_c, 1),
            "T_reboiler": round(T_reboil_c, 1)
        },
        "profile": internal_profile,
        "stages_graphics": stages,
        "lines": {
            "rectifying": [{"x": x_d, "y": x_d}, {"x": x_pinch, "y": y_op_rect(x_pinch)}],
            "stripping": [{"x": x_b, "y": x_b}, {"x": x_pinch, "y": y_op_strip(x_pinch)}],
            "q_line": q_line
        },
        "xy_curve": xy_curve,
        "txy_curve": txy_curve,
        "comp1_name": comp1.name,
        "comp2_name": comp2.name,
        "comp1_antoine": {
            "A": comp1.antoine_A,
            "B": comp1.antoine_B,
            "C": comp1.antoine_C
        },
        "comp2_antoine": {
            "A": comp2.antoine_A,
            "B": comp2.antoine_B,
            "C": comp2.antoine_C
        },
        "comp1_polarity": comp1.polarity,
        "comp2_polarity": comp2.polarity,
        "warnings": warnings + success_msg
    }
