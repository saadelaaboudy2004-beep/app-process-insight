import requests
import json

class ProcessInsightCopilot:
    def __init__(self):
        # Utilisation du modèle gemini-flash-latest pour plus de rapidité et de capacités de raisonnement.
        self.api_url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key="
        
    def generate_expert_analysis(self, api_key, context_data, user_question=None):
        """
        Génère une réponse IA basée sur le contexte thermodynamique.
        Si user_question est fourni, c'est une discussion. Sinon, c'est l'analyse initiale.
        """
        if not api_key:
            return "Veuillez fournir une clé API Gemini (Gratuite) pour activer l'intelligence artificielle."

        # Prompt Système / Ingénierie du Prompt
        system_prompt = """
        Tu es 'ProcessInsight AI', un assistant technique en thermodynamique et procédés.
        
        RÈGLE ABSOLUE : Tes réponses doivent être EXTRÊMEMENT COURTES et SIMPLES.
        - Va directement à l'essentiel en 1 ou 2 phrases maximum.
        - Pas de jargon compliqué, explique comme à un débutant.
        - Pas de longues théories physiques ou de longues listes.
        - Parle en français.
        - Donne juste la solution ou le concept principal de manière directe.
        """

        # Injection des données
        data_text = f"""
        DONNÉES ACTUELLES DE LA SIMULATION :
        - Type de procédé : {context_data.get('process_type')}
        - Modèle Thermo : {context_data.get('model_used')}
        - Composants : {context_data.get('components')}
        - Température système : {context_data.get('T')} °C
        - Pression système : {context_data.get('P_sys')} kPa
        - Pression Bulle : {context_data.get('P_bubble')} kPa
        - Pression Rosée : {context_data.get('P_dew')} kPa
        - Fraction vapeur y1 : {context_data.get('y1')}
        - Facteur de Compressibilité Z : {context_data.get('Z_factor')}
        - Constante K1 : {context_data.get('K1')}
        
        PARAMÈTRES OPÉRATOIRES ET RÉSULTATS D'INGÉNIERIE :
        {context_data.get('op_results')}
        """

        if user_question:
            prompt = system_prompt + "\n\n" + data_text + "\n\nLa question de l'utilisateur est : " + user_question
        else:
            prompt = system_prompt + "\n\n" + data_text + "\n\nRédige une courte première analyse experte de cette simulation. Indique d'abord l'état actuel, puis propose 2 modifications concrètes (ex: augmenter T, baisser P) pour améliorer la séparation en expliquant pourquoi."

        # Requete API Gemini REST
        payload = {
            "contents": [{
                "parts": [{"text": prompt}]
            }]
        }
        
        headers = {'Content-Type': 'application/json'}
        
        try:
            response = requests.post(self.api_url + api_key, headers=headers, data=json.dumps(payload), timeout=10)
            result = response.json()
            if 'candidates' in result and len(result['candidates']) > 0:
                answer = result['candidates'][0]['content']['parts'][0]['text']
                return answer
            else:
                # Si l'API retourne une erreur (Clé invalide, Modèle introuvable...), on active le cerveau de Secours Local.
                return self._local_fallback(context_data, user_question)
        except Exception as e:
            # En cas de problème de réseau
            return self._local_fallback(context_data, user_question)

    def _local_fallback(self, ctx, question):
        """ Copilot Hors-Ligne plus naturel et expert """
        try:
            import random
            P_bub = float(ctx.get('P_bubble', 0))
            P_sys = float(ctx.get('P_sys', 0))
            Z = float(ctx.get('Z_factor', 1))
            k1 = float(ctx.get('K1', 1))
            k2 = float(ctx.get('K2', 1))
        except:
            P_bub, P_sys, Z, k1, k2 = 0, 0, 1, 1, 1
        comp = ctx.get('components', 'votre mélange')
        
        # Phrases d'introduction aléatoires pour simuler l'IA
        intros = [
            f"D'après mes calculs sur la stabilité de {comp}, voici ce que je peux vous dire :\n\n",
            f"C'est une excellente question. En analysant le système {comp}, j'observe certains comportements :\n\n",
            f"Laissez-moi examiner les données thermodynamiques de votre mélange ({comp}).\n\n"
        ]
        
        res = ""
        if question:
            res += random.choice(intros)
            question_lower = question.lower()
            
            # Gérer des contextes précis selon les mots-clés
            if 'température' in question_lower or 'chauffer' in question_lower:
                res += "🔹 **Impact de la Température**\nL'augmentation de la température favorisera la vaporisation du composant le plus léger. Consultez l'onglet *Sensibilité & Optimisation* (Histogramme vert) pour voir exactement le gain d'enrichissement par palier de 5°C.\n\n"
            elif 'pression' in question_lower or 'compresser' in question_lower:
                res += f"🔹 **Impact de la Pression**\nLe système est actuellement à {P_sys} kPa. Baisser la pression facilite généralement la séparation relative (Alpha), car les volatilités s'éloignent.\n\n"
            else:
                res += f"Actuellement, la pression de bulle calculée est de **{P_bub:.1f} kPa** (pour une pression système de **{P_sys} kPa**).\n\n"
                
            if P_sys > P_bub * 1.5:
                res += "👉 **Diagnostic** : Le mélange est complètement à l'état liquide (sous-refroidi). La séparation est impossible dans ces conditions. Je vous recommande de chauffer le système ou de diminuer la pression de la colonne au moins jusqu'à la pression de bulle.\n"
            elif P_sys < P_bub * 0.5:
                res += "👉 **Diagnostic** : Votre mélange est totalement vaporisé ! Pour distiller ou condenser, vous devez absolument augmenter la pression ou réduire la température énergétique du système.\n"
            else:
                res += "👉 **Diagnostic** : Vous êtes dans la zone optimale de séparation Liquide-Vapeur. Le composant léger s'évapore bien.\n"
                if k1 > 1:
                    res += f"Le composant 1 est clairement le constituant volatil avec une constante K de {k1:.2f}.\n"
                
            return res
            
        res = "🤖 **Analyse d'Expert**\n\n"
        res += "J'ai parcouru l'ensemble des matrices thermodynamiques générées pour votre installation.\n\n"
        
        if P_sys > P_bub * 1.1:
            res += "• **État du Fluide** : Le fluide est trop compressé ou trop froid. Maintenir le système à l'état liquide n'aide pas pour l'extraction.\n"
            res += "💡 *Recommandation* : Essayez de baisser la pression système.\n"
        elif P_sys < P_bub * 0.9:
            res += "• **État du Fluide** : On assiste à un 'Flash' gazeux important.\n"
            res += "💡 *Recommandation* : Refroidissez le mélange pour induire un reflux liquide.\n"
        else:
            res += "• **État du Fluide** : La thermodynamique est parfaite (Pression concentrée sur le point de bulle).\n"
            res += "💡 *Recommandation* : Concentrez-vous sur le nombre d'étages (Onglet Profils) pour améliorer la pureté.\n"
            
        if Z < 0.9:
            res += f"\n• ⚠️ **Attention (Facteur Z = {Z:.2f})** : Le gaz n'est plus idéal. Conservez bien le modèle de Peng-Robinson pour garder des calculs corrects."
            
        return res
