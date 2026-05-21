from app import app
from models import db, Component

def init_db():
    with app.app_context():
        db.create_all()
        
        # Vider la table des composants pour mettre à jour
        try:
            Component.query.delete()
            db.session.commit()
        except:
            db.session.rollback()

        # Pression de vapeur : log10(P) = A - B / (T + C)
        # Unités: P en mmHg, T en °C
        compounds = [
            { "name": "Benzène", "formula": "C6H6", "antoine": (6.90565, 1211.033, 220.790), "tc": 562.0, "pc": 48.9, "omega": 0.210, "polarity": "non-polar" },
            { "name": "Toluène", "formula": "C7H8", "antoine": (6.95334, 1343.943, 219.377), "tc": 591.8, "pc": 41.0, "omega": 0.264, "polarity": "non-polar" },
            { "name": "n-Hexane", "formula": "C6H14", "antoine": (6.87776, 1171.530, 224.366), "tc": 507.6, "pc": 30.2, "omega": 0.301, "polarity": "non-polar" },
            { "name": "n-Heptane", "formula": "C7H16", "antoine": (6.90240, 1268.115, 216.900), "tc": 540.2, "pc": 27.4, "omega": 0.349, "polarity": "non-polar" },
            { "name": "Eau", "formula": "H2O", "antoine": (8.07131, 1730.630, 233.426), "tc": 647.1, "pc": 220.55, "omega": 0.344, "polarity": "polar" },
            { "name": "Éthanol", "formula": "C2H6O", "antoine": (8.20417, 1642.89, 230.300), "tc": 513.9, "pc": 61.4, "omega": 0.645, "polarity": "polar" },
            { "name": "Méthanol", "formula": "CH4O", "antoine": (8.08097, 1582.27, 239.7), "tc": 512.6, "pc": 80.9, "omega": 0.564, "polarity": "polar" },
            { "name": "Propane", "formula": "C3H8", "antoine": (6.80338, 804.00, 247.04), "tc": 369.8, "pc": 42.48, "omega": 0.152, "polarity": "non-polar" },
            { "name": "n-Butane", "formula": "C4H10", "antoine": (6.80896, 935.86, 238.73), "tc": 425.1, "pc": 37.96, "omega": 0.200, "polarity": "non-polar" },
            { "name": "Acétone", "formula": "C3H6O", "antoine": (7.02447, 1161.0, 224.0), "tc": 508.1, "pc": 47.0, "omega": 0.304, "polarity": "polar" },
            { "name": "Chloroforme", "formula": "CHCl3", "antoine": (6.90328, 1163.03, 227.4), "tc": 536.4, "pc": 54.7, "omega": 0.222, "polarity": "polar" },
            { "name": "Acide Acétique", "formula": "C2H4O2", "antoine": (7.18807, 1416.7, 211.0), "tc": 592.7, "pc": 57.9, "omega": 0.467, "polarity": "polar" },
            { "name": "Cyclohexane", "formula": "C6H12", "antoine": (6.84498, 1203.526, 222.863), "tc": 553.8, "pc": 40.7, "omega": 0.210, "polarity": "non-polar" },
            { "name": "Ammoniac", "formula": "NH3", "antoine": (7.36050, 926.13, 240.17), "tc": 405.4, "pc": 113.5, "omega": 0.252, "polarity": "polar" },
            { "name": "Dioxyde de Soufre", "formula": "SO2", "antoine": (7.116, 995.8, 239.9), "tc": 430.8, "pc": 78.8, "omega": 0.245, "polarity": "polar" },
            { "name": "Dioxyde de Carbone", "formula": "CO2", "antoine": (6.81228, 1301.679, 269.5), "tc": 304.2, "pc": 73.8, "omega": 0.224, "polarity": "non-polar" },
            { "name": "Sulfure d'Hydrogène", "formula": "H2S", "antoine": (7.175, 878.2, 252.0), "tc": 373.1, "pc": 89.6, "omega": 0.094, "polarity": "polar" },
            { "name": "Monoéthanolamine (MEA)", "formula": "C2H7NO", "antoine": (7.8, 1900.0, 200.0), "tc": 678.0, "pc": 71.2, "omega": 0.65, "polarity": "polar" }
        ]

        for c in compounds:
            comp = Component(
                name=c["name"],
                formula=c["formula"],
                antoine_A=c["antoine"][0],
                antoine_B=c["antoine"][1],
                antoine_C=c["antoine"][2],
                tc=c["tc"],
                pc=c["pc"],
                omega=c["omega"],
                polarity=c.get("polarity", "non-polar")
            )
            db.session.add(comp)
            
        db.session.commit()
        print("Database seeded successfully with {} compounds.".format(len(compounds)))

if __name__ == '__main__':
    init_db()
