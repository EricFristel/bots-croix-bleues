"""Lancer avec : py -3 test_veille.py"""
import veille

for titre in (
    "2026-11-22 Arrêté Drones",
    "Arrêté autorisant la captation, l'enregistrement et la transmission d'images",
    "2026 12 03 arrêté périmètre interdiction manifestation Bordeaux 05 décembre 2026",
    "Arrêté portant interdiction de regroupement à Bordeaux le 5 décembre 2026",
    "2026-12-11-arrêté anti-regroupement",
    "2026-12-11-arrêté interdiction armes-artifices-carburants-epi",
    "arrêté interdiction manifester 1erdec2026",
    "Interdiction de manifestation à l'appel du syndicat X",
):
    assert veille.concerne(titre), titre
for titre in (
    "modification des statuts du Syndicat Intercommunal de Regroupement Pédagogique de Queyrac",
    "périmètre de protection du captage de Talence",
    "autorisation d'une manifestation nautique",
    "terrains situés à l'intérieur du périmètre de la ZAC Bordeaux Saint Jean Belcier",
    "Arrêté portant réglementation de la circulation sur l'autoroute A10",
    "Arrêté WSL ACADEMY taxi",
):
    assert not veille.concerne(titre), titre

assert veille.titre_vague("arrêté du 4 décembre 2026 (1)")
assert veille.titre_vague("arrêté du 1er décembre 2026")
assert not veille.titre_vague("2026-12-11-arrêté anti-regroupement")

assert veille.ACTE.findall("33-2026-12-10-00002 - arrêté\nanti-regroupement (7\npages) Page 7") == [
    ("33-2026-12-10-00002", "arrêté\nanti-regroupement", "7", "7")]
assert veille.extrait_objet("Cabinet\nArrêté du IO décembre\nportant interdiction\nLa Préfète de la Gironde\nVU") == (
    "Arrêté du 10 décembre portant interdiction")
assert veille.lit_liste('<a href="/system/files/a.pdf" download> Télécharger le document RAA 1 '
                        '<span>Format PDF - 2 Mo | Publié le 10/12/2026</span></a>') == [
    ("/system/files/a.pdf", "RAA 1", veille.dt.date(2026, 12, 10))]
PIED = "PREFECTURE DE LA GIRONDE - 33-2026 - pied de page\n9\n"
alerte, lignes = veille.resume("arrêté du 11 12 2026", f"""Arrêté du 11 décembre 2026
autorisant la captation d'images au moyen de caméras installées sur des aéronefs, le samedi 12 décembre 2026
La Préfète de la Gironde
ARRÊTE
Article 1 : La captation et l'enregistrement par la police nationale sont autorisés le samedi 12 décembre 2026
entre 11H00 et 21H30, sur la commune de Bordeaux
{PIED}Article 2 : Le nombre maximal de caméras est fixé à six
Article 3 : Le registre est transmis
Annexe 1
sur la commune de Bordeaux
Quai Richelieu - Rue de Bazas - Rue
Amédée Saint-Germain - Bd Georges V - Place Martyrs
de la résistance - Rue Latour
{PIED}""")
assert alerte == "🚁 Drones autorisés : samedi 12 décembre 2026, 11 h à 21 h 30", alerte
assert lignes == [
    "📍 Bordeaux, périmètre : quai Richelieu, rue de Bazas, rue Amédée Saint-Germain, boulevard Georges V, "
    "place Martyrs de la résistance, rue Latour",
    "🎥 6 caméras maximum en même temps, donc 6 drones au plus (police nationale)"], lignes

alerte, lignes = veille.resume("", f"""Arrêté du 10 décembre 2026
portant interdiction de rassemblements à caractère revendicatif à Bordeaux le 12 décembre 2026
La Préfète de la Gironde
Article 1er : sont interdits de 9 heures à 21 heures, dans le périmètre délimité par les voies suivantes, sur la
commune de Bordeaux :
place de la Bourse ;
{PIED}quai de la Douane ;
•
rue Belleville ;
quai Louis XVIII.
Les voies constituant les limites
Article 2 : s'expose aux sanctions
ANNEXE
Carte : rue Cotred
rue Fleuve
rue Caf""")
assert alerte == "⛔ Manifestations interdites : samedi 12 décembre 2026, 9 h à 21 h", alerte
assert lignes == ["📍 Bordeaux, zone délimitée par : place de la Bourse, quai de la Douane, rue Belleville, "
                  "quai Louis XVIII"], lignes

assert veille.trouve_quand("", "Du samedi 5 décembre 2026 à 8 heures au dimanche 6 décembre 2026 à 8 heures") == (
    "du samedi 5 décembre 2026, 8 h, au dimanche 6 décembre 2026, 8 h")

assert veille.re.search(veille.ANNEXE, "7/7\nAN N EXE - Cartographie", veille.re.M)

# Envoi avec plan, puis repli sans image si Discord refuse.
envois = []


def faux_discord(url, donnees, type_donnees):
    envois.append((type_donnees, donnees))
    if type_donnees.startswith("multipart"):
        raise veille.urllib.error.HTTPError(url, 413, "", None, None)


vrai, veille.telecharge = veille.telecharge, faux_discord
veille.publie("x", "titre", "texte", images=[b"PNG"])
veille.telecharge = vrai
assert [t.split(";")[0] for t, _ in envois] == ["multipart/form-data", "application/json"]
assert b"attachment://plan0.png" in envois[0][1] and b"PNG" in envois[0][1]
assert b"attachment" not in envois[1][1]

# Scan illisible : on ne devine rien.
alerte, lignes = veille.resume("arrêté interdiction manifestation", "")
assert alerte == "⛔ Manifestations interdites : date à lire dans le PDF, horaires à lire dans le PDF", alerte
assert lignes == ["📍 Lieu à lire dans le PDF"], lignes

assert veille.article_utile("Manifestations du samedi 19 décembre : appels", "")
assert veille.article_utile("Ce qui vous attend samedi", "Un Centaure et des canons à eau seront déployés")
assert not veille.article_utile("Le marché de Noël ouvre", "Les commerçants sont prêts")
assert not veille.article_utile("Écoles en grève", "Quelque 300 agents des écoles")
print("tests OK")
