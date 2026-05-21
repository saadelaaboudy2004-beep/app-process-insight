# diagnostic_engine.py

def run_diagnostics(process_type, inputs, results):
    """
    Analyse les paramètres d'entrée et les résultats pour générer des diagnostics intelligents.
    Retourne une liste d'alertes : { "level": "CRITICAL"|"WARNING"|"SAFE", "message": "...", "solutions": [...] }
    """
    diagnostics = []

    if process_type == 'distillation':
        diagnostics.extend(_check_distillation(inputs, results))
    elif process_type == 'extraction':
        diagnostics.extend(_check_extraction(inputs, results))
    elif process_type == 'absorption':
        diagnostics.extend(_check_absorption(inputs, results))
    elif process_type == 'pump':
        diagnostics.extend(_check_pump(inputs, results))
    elif process_type == 'heat_exchanger':
        diagnostics.extend(_check_heat_exchanger(inputs, results))

    # Si aucune alerte majeure n'est trouvée, on ajoute un message SAFE général
    if not any(d['level'] in ['CRITICAL', 'WARNING'] for d in diagnostics):
        diagnostics.insert(0, {
            "level": "SAFE",
            "message": "Configuration optimale.",
            "solutions": ["Les paramètres opérationnels sont dans les normes industrielles."]
        })

    return diagnostics


def _check_distillation(inputs, results):
    diags = []
    reflux = float(inputs.get('reflux_ratio', 0))
    stages = int(inputs.get('stages', 0))
    
    # Check Reflux
    if reflux < 0.5:
        diags.append({
            "level": "WARNING",
            "message": "Taux de reflux extrêmement faible.",
            "solutions": [
                "Risque de pincement (purity inatteignable).",
                "Augmentez le taux de reflux pour faciliter la séparation."
            ]
        })
    elif reflux > 5:
        diags.append({
            "level": "WARNING",
            "message": "Taux de reflux très élevé.",
            "solutions": [
                "Consommation énergétique excessive au bouilleur.",
                "Envisagez d'augmenter le nombre de plateaux au lieu du reflux."
            ]
        })

    # McCabe-Thiele results
    if results and 'op_results' in results and 'mccabe' in results['op_results']:
        n_calc = results['op_results']['mccabe'].get('n_stages', 0)
        if stages > 0 and n_calc > stages:
            diags.append({
                "level": "CRITICAL",
                "message": f"Nombre de plateaux insuffisant (Requis: {n_calc}, Fourni: {stages}).",
                "solutions": [
                    "La pureté cible est mathématiquement impossible avec cette colonne.",
                    "Ajoutez des plateaux ou augmentez fortement le reflux."
                ]
            })

    return diags


def _check_extraction(inputs, results):
    diags = []
    # Les données sont dans results['op_results']['extraction']
    op_res = results.get('op_results', {}).get('extraction', {})
    E = op_res.get('E', 1)
    
    if E < 1.0:
        diags.append({
            "level": "CRITICAL",
            "message": "Facteur d'extraction (E < 1) trop faible.",
            "solutions": [
                "Le solvant n'a pas la capacité d'extraire suffisamment de soluté.",
                "Augmentez le débit de solvant.",
                "Choisissez un solvant avec une meilleure affinité (K plus grand)."
            ]
        })
    elif E > 10:
        diags.append({
            "level": "WARNING",
            "message": "Facteur d'extraction (E) excessif.",
            "solutions": [
                "Dilution inutile de l'extrait.",
                "Le coût de régénération du solvant (distillation en aval) sera exorbitant.",
                "Réduisez le débit de solvant."
            ]
        })
    
    if op_res.get('n_hn', 0) > 15:
        diags.append({
            "level": "WARNING",
            "message": "Nombre d'étages théoriques très élevé.",
            "solutions": [
                "La colonne d'extraction sera très haute et coûteuse.",
                "Envisagez un solvant plus efficace ou un extracteur centrifuge."
            ]
        })

    return diags


def _check_pump(inputs, results):
    diags = []
    eff = float(inputs.get('efficiency', 0.75))
    delta_p = float(inputs.get('delta_p', 0))
    npsha = float(inputs.get('npsha', 0))
    npshr = float(inputs.get('npshr', 0))

    if npsha > 0 and npshr > 0:
        if npsha < npshr:
            diags.append({
                "level": "CRITICAL",
                "message": "Risque majeur de Cavitation (NPSHa < NPSHr).",
                "solutions": [
                    "Augmenter la pression à l'aspiration (élever le bac).",
                    "Réduire la température du fluide (pour baisser la pression de vapeur saturante).",
                    "Réduire les pertes de charge à l'aspiration (tuyau plus large, moins de coudes)."
                ]
            })
        elif (npsha - npshr) < 1.0:
            diags.append({
                "level": "WARNING",
                "message": "Marge NPSH très faible.",
                "solutions": ["Risque de cavitation en cas de fluctuation de débit."]
            })

    if eff < 0.5:
        diags.append({
            "level": "WARNING",
            "message": "Rendement de pompe trop faible.",
            "solutions": [
                "Pompe sous-dimensionnée ou sur-dimensionnée par rapport au point de fonctionnement.",
                "Gaspillage énergétique important."
            ]
        })
    elif eff > 0.95:
         diags.append({
            "level": "CRITICAL",
            "message": "Rendement irréaliste pour une pompe centrifuge.",
            "solutions": ["Vérifiez vos paramètres d'entrée."]
        })

    if delta_p > 30:
        diags.append({
            "level": "WARNING",
            "message": "Pression de refoulement très élevée pour un seul étage.",
            "solutions": [
                "Vibration, usure prématurée.",
                "Utilisez une pompe multi-étagée ou une pompe volumétrique."
            ]
        })

    return diags


def _check_heat_exchanger(inputs, results):
    diags = []
    t_in_h = float(inputs.get('t_in_hot', 0))
    t_out_h = float(inputs.get('t_out_hot', 0))
    t_in_c = float(inputs.get('t_in_cold', 0))
    t_out_c = float(inputs.get('t_out_cold', 0))
    flow_type = inputs.get('flow_type', 'counter') # 'counter' or 'co'

    # Validité de base
    if t_out_h > t_in_h:
        diags.append({
            "level": "CRITICAL",
            "message": "Violation thermodynamique : Le fluide chaud se réchauffe.",
            "solutions": ["Vérifiez les températures saisies."]
        })
    if t_out_c < t_in_c:
        diags.append({
            "level": "CRITICAL",
            "message": "Violation thermodynamique : Le fluide froid se refroidit.",
            "solutions": ["Vérifiez les températures saisies."]
        })

    # Pincement thermique
    if flow_type == 'counter':
        dt1 = t_in_h - t_out_c
        dt2 = t_out_h - t_in_c
    else: # co-current
        dt1 = t_in_h - t_in_c
        dt2 = t_out_h - t_out_c

    if dt1 < 0 or dt2 < 0:
        diags.append({
            "level": "CRITICAL",
            "message": "Croisement de température impossible (Pincement thermique négatif).",
            "solutions": [
                "2ème Principe de la thermodynamique violé.",
                "La chaleur ne peut pas passer du fluide froid vers le fluide chaud."
            ]
        })
    elif dt1 < 5 or dt2 < 5:
        diags.append({
            "level": "WARNING",
            "message": "Pincement thermique très faible (Approche < 5°C).",
            "solutions": [
                "Nécessitera une surface d'échange (et un coût) infiniment grande.",
                "Modifiez les débits ou les températures cibles."
            ]
        })

    return diags


def _check_absorption(inputs, results):
    diags = []
    
    y_in = float(inputs.get('abs_y_in', 0))
    y_out = float(inputs.get('abs_y_out', 0))
    x_in = float(inputs.get('abs_x_in', 0))
    L = float(inputs.get('abs_flow_l', 1))
    G = float(inputs.get('abs_flow_g', 1))
    
    op_res = results.get('op_results', {}).get('absorption', {})
    A = op_res.get('A', 1)
    L_min = op_res.get('L_min', 0)
    
    # Validation Thermodynamique
    # Il est impossible de nettoyer le gaz en dessous de la concentration d'équilibre du solvant entrant.
    # Pour un K donné, la limite est y_out_min = K * x_in
    data = results.get('data', {})
    K = data.get('K1', 1.5)
    
    if y_out <= K * x_in:
        diags.append({
            "level": "CRITICAL",
            "message": "Pureté cible thermodynamiquement impossible.",
            "solutions": [
                f"Le solvant entrant (x_in={x_in}) est trop pollué. La limite d'équilibre est y_out = {K*x_in:.4f}.",
                "Utilisez un solvant plus pur ou relâchez la contrainte sur y_out."
            ]
        })
        
    if L < L_min and L_min > 0:
        diags.append({
            "level": "CRITICAL",
            "message": "Débit de liquide inférieur au minimum théorique.",
            "solutions": [
                f"Le débit L_min requis est de {L_min:.1f} mol/h pour effectuer cette séparation avec un nombre infini d'étages.",
                "Augmentez significativement le débit de liquide L."
            ]
        })
        
    if A < 1.0:
        diags.append({
            "level": "CRITICAL",
            "message": "Facteur d'absorption (A < 1) trop faible.",
            "solutions": [
                "La droite opératoire va croiser la droite d'équilibre.",
                "Augmentez le débit de liquide L ou changez de solvant (meilleur K)."
            ]
        })
    elif A < 1.25:
        diags.append({
            "level": "WARNING",
            "message": "Facteur d'absorption (A) sous-optimal (A < 1.25).",
            "solutions": [
                "La colonne nécessitera un très grand nombre d'étages théoriques (colonne très haute).",
                "Augmentez légèrement le débit de liquide pour un optimum économique."
            ]
        })
    elif A > 2.0:
        diags.append({
            "level": "WARNING",
            "message": "Facteur d'absorption (A) très élevé (A > 2.0).",
            "solutions": [
                "Gaspillage de solvant. Le coût de pompage et de régénération sera prohibitif.",
                "Réduisez le débit de solvant pour vous rapprocher de A = 1.4."
            ]
        })

    return diags
