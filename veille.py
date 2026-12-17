"""Publie sur Discord les arrêtés de la préfecture de la Gironde et les articles de presse liés aux manifestations."""
import datetime as dt
import html
import io
import json
import logging
import logging.handlers
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

import pypdf

DOSSIER = Path(__file__).resolve().parent
SITE = "https://www.gironde.gouv.fr"
PAGE = SITE + "/raa-recueils-des-actes-administratifs"
ETAT = DOSSIER / "vus.json"

# Comparés au texte sans accents ni majuscules.
MOTS = re.compile(
    r"manifestations?\b(?! (?:aerienne|nautique|sportive|commerciale|culturelle|taurine))"
    r"|manifester|rassemblement|attroupement|cortege|revendicati|interdi.*\barmes\b"
    r"|drone|aeronef|captation.*images|couvre-feu|forces? de l.ordre|maintien de l.ordre"
    r"|controles? d.identite|fouilles? (?:des? )?(?:bagage|vehicule|sac)|palpation"
)
# Ces mots servent aussi à l'administration courante (écoles, captages d'eau…).
MOTS_AMBIGUS = re.compile(r"regroupement|perimetre")
HORS_SUJET = re.compile(r"pedagogique|syndicat|captage|forage|communaute de communes|\bzac\b")
# Passages chiffrés ou moyens engagés, cherchés dans le texte complet des arrêtés.
MOYENS = re.compile(
    r"(?:prevu|attendu|estime).*participants|participants.*attendus"
    r"|centaure|canons? a eau|lanceurs? d.eau|blindes?\b|helicoptere|escadrons?\b|\bcrs\b"
    r"|forces? mobiles?|gendarmes mobiles|\d+ (?:policiers|gendarmes)(?!.{0,30}bless)"
)
# Flux publics des médias locaux (Sud Ouest refuse l'accès automatique).
PRESSE = {
    "Rue89 Bordeaux": "https://rue89bordeaux.com/feed/",
    "Actu Bordeaux": "https://actu.fr/bordeaux/rss.xml",
    "ICI Gironde": "https://www.ici.fr/rss/gironde/a-la-une.xml",
    "20 Minutes Bordeaux": "https://www.20minutes.fr/feeds/rss-bordeaux.xml",
    "France 3 Bordeaux": "https://france3-regions.franceinfo.fr/nouvelle-aquitaine/gironde/bordeaux/rss",
}
MANIF = re.compile(
    r"manifestation|manifestant|manifester|rassemblement|mobilisation|cortege|emeute|maintien de l.ordre"
    r"|forces de l.ordre|centaure|canons? a eau|\bcrs\b|gendarmes mobiles|dispositif (?:policier|de securite)|drones?\b"
)
ACTE = re.compile(
    r"(33-\d{4}-\d\d-\d\d-\d{5}) - (.*?)\s*\((\d+)\s*pages?\)\s*Page\s*(\d+)", re.S
)
# Le scan donne parfois « AN N EXE ».
ANNEXE = r"^(?:A ?N ?N ?E ?X ?E|Annexe)\b"
MOIS = "janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre"
MOIS_ACCENTS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
                "septembre", "octobre", "novembre", "décembre")


def simplifie(texte):
    texte = unicodedata.normalize("NFD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return " ".join(texte.lower().split())


def concerne(texte):
    texte = simplifie(texte)
    return bool(MOTS.search(texte) or MOTS_AMBIGUS.search(texte) and not HORS_SUJET.search(texte))


def titre_vague(titre):
    """Vrai pour « arrêté du 04 décembre 2026 » : il faut ouvrir l'arrêté pour connaître son sujet."""
    reste = re.sub(rf"\b(arrete|prefectoral|portant|du|en date|n|1er|{MOIS})\b|[\W\d_]", "", simplifie(titre))
    return not reste


def telecharge(url, donnees=None, type_donnees=None):
    entetes = {"User-Agent": "veille-arretes/1.0"}
    if donnees is not None:
        entetes["Content-Type"] = type_donnees
    requete = urllib.request.Request(url, donnees, entetes)
    with urllib.request.urlopen(requete, timeout=60) as reponse:
        return reponse.read()


def lit_liste(page):
    """Renvoie [(lien, nom, date de publication)] dans l'ordre de la page."""
    recueils = []
    for lien, texte in re.findall(r'<a href="(/[^"]+\.pdf)"[^>]*>(.*?)</a>', page, re.S | re.I):
        texte = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", texte)).split())
        date = re.search(r"Publié le (\d\d)/(\d\d)/(\d{4})", texte)
        nom = re.sub(r"^Télécharger le document | Format PDF.*", "", texte)
        jour = dt.date(*map(int, reversed(date.groups()))) if date else dt.date.today()
        recueils.append((html.unescape(lien), nom, jour))
    return recueils


def liste_recueils():
    aujourdhui = dt.date.today()
    # Le mois précédent aussi, sinon un recueil du 31 au soir serait manqué.
    precedent = aujourdhui.replace(day=1) - dt.timedelta(days=1)
    recueils = []
    for jour in (aujourdhui, precedent):
        recueils += lit_liste(telecharge(f"{PAGE}?month={jour.month}&year={jour.year}").decode("utf-8"))
    if not recueils:
        raise RuntimeError("aucun recueil trouvé : la page de la préfecture a peut-être changé")
    return sorted(recueils, key=lambda r: r[2])


def lit_sommaire(pdf):
    """Renvoie [(numéro, titre, nombre de pages, page de garde)]."""
    pages = pypdf.PdfReader(io.BytesIO(pdf)).pages
    texte = "\n".join(page.extract_text() for page in pages[:10])
    return [(n, " ".join(t.split()), int(nb), int(p)) for n, t, nb, p in ACTE.findall(texte)]


def extrait_objet(texte):
    """Garde l'intitulé officiel, entre « Arrêté du… » et « La Préfète »."""
    objet = re.search(r"^(Arr[êe]t[ée].*?)^L[ae] Pr[ée]f[èe]te?\b", texte, re.S | re.M | re.I)
    if not objet:
        return ""
    # Confusions constatées dans les dates : « IO décembre » pour 10, « OS décembre » pour 05.
    return " ".join(objet[1].split()).replace(" IO ", " 10 ").replace(" OS ", " 05 ")


def decoupe(texte):
    """Sépare la décision (articles utiles) des annexes, sans les pieds de page."""
    lignes = [l.strip() for l in texte.splitlines()
              if not re.match(r"PR[ÉE]FECTURE DE LA GIRONDE - |\W*$|\d+(?:/\d+)?$", l)]
    texte = "\n".join(lignes)
    debut = re.search(r"^Article (?:1|Y|l)(?:er)?\b", texte, re.M)
    if not debut:
        return "", []
    corps, *annexes = re.split(ANNEXE, texte[debut.start():], flags=re.M)
    decision = ""
    for article in re.split(r"^(?=Article \d)", corps, flags=re.M | re.I):
        # Les articles suivants sont de la procédure : sanctions, registre, recours.
        if re.search(r"s.expose|sanction|poursuivi|\bregistre\b|recours devant|charges?, chacun", simplifie(article)):
            break
        decision += article
    return decision, annexes


VOIE = (r"(?:rue|quai|cours|place|boulevard|bd|avenue|av\.|all[ée]es?|parc|esplanade|pont|impasse|chemin"
        r"|square|route|rond-point|jardin)")


def liste_voies(texte):
    """Extrait toutes les voies d'une liste, qu'elle soit en lignes, à tirets ou à points-virgules."""
    lignes = []
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        # Un nom de voie peut être coupé en fin de ligne.
        suite = lignes and (re.search(rf"(?:\b{VOIE}|\bde|\bla|\bdu|\bdes|l')$", lignes[-1], re.I)
                            or re.match(r"(?:de|du|des|la) |d'|l'", ligne))
        if suite:
            lignes[-1] += " " + ligne
        else:
            lignes.append(ligne)
    voies = []
    for morceau in re.split(r"\n|;|[—–•]|\s-\s|^- ?", "\n".join(lignes), flags=re.M):
        nom = re.match(rf"\W*({VOIE})\s+(\S.*)", " ".join(morceau.split()), re.I)
        if not nom:
            continue
        genre = {"bd": "boulevard", "av.": "avenue"}.get(nom[1].lower(), nom[1].lower())
        voie = f"{genre} {nom[2].strip(' .,')}".replace("l' ", "l'")
        # L'exposant de « Ier » est toujours mal lu.
        voie = re.sub(r"^(boulevard Albert)\b.*", r"\1 Ier", voie)
        if voie not in voies:
            voies.append(voie)
    return voies


def trouve_lieux(texte, decision, annexes):
    """Renvoie une ligne par commune ou périmètre. « annexes » ne doit pas contenir de plan seul."""
    liste = re.search(r"suivantes\b.*?:\s*\n(.*?)(?=^Les voies|^Article|\Z)", decision, re.S | re.M)
    if liste and len(voies := liste_voies(liste[1])) >= 3:
        exclues = " (certaines voies sont exclues de l'interdiction, voir le PDF)"
        return ["Bordeaux, zone délimitée par : " + ", ".join(voies)
                + (exclues if re.search(r"\bexclue?s\b", simplifie(texte)) else "")]
    lieux = []
    for annexe in annexes:
        commune = re.search(r"sur la commune de ([A-ZÉ][\w'-]+)", annexe)
        nom = commune[1] if commune else "Bordeaux"
        rayon = re.search(r"rayon\s+d.(\S+) km de (l'esplanade de \S+|[^\n]+)", annexe)
        # Certaines annexes décrivent le périmètre en une phrase, lieux et rues mêlés.
        phrase = re.search(r"^périmètre\s*:\s*(.+?)(?=^Vue|\Z)", annexe, re.S | re.M | re.I)
        if rayon or phrase:
            parties = []
            if rayon:
                parties.append(f"rayon de {rayon[1].replace('I', '1')} km autour de {rayon[2]}")
            if phrase:
                parties.append(" ".join(phrase[1].split()).replace(" I ", ", "))
            lieux.append(f"{nom} : " + ", ".join(parties))
        elif len(voies := liste_voies(annexe)) >= 3:
            lieux.append(f"{nom}, périmètre : " + ", ".join(voies))
    if lieux:
        return lieux
    texte = " ".join(decision.split())
    if "périmètre" not in texte:
        if commune := re.search(r"espaces publics de la commune de ([A-ZÉ][\w'-]+)", texte):
            return [f"Toute la commune de {commune[1]}"]
        if "SNCF" in texte and "département de la Gironde" in texte:
            return ["Gares et trains SNCF de toute la Gironde"]
    return ["Lieu à lire dans le PDF"]


JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def trouve_date(objet, decision):
    """Ne renvoie une date que si elle est sans ambiguïté."""
    sujet = re.sub(r"^Arr[êe]t[ée] du .*?(?=\b(?:portant|autorisant|interdisant|r[ée]glementant)\b)", "", objet)
    motif = rf"((?:\d\d?|1er)(?: (?:et|au)(?: le)? \d\d?)*) ({MOIS}) (\d{{4}})"
    for texte in (simplifie(sujet), simplifie(decision)):
        dates = list(dict.fromkeys(re.findall(motif, texte)))
        if len(dates) == 1:
            jour, mois, annee = dates[0]
            if not jour.replace("1er", "1").isdigit():
                return f"{jour} {mois} {annee}"
            try:
                date = dt.date(int(annee), MOIS.split("|").index(mois) + 1, int(jour.replace("1er", "1")))
            except ValueError:
                break
            return f"{JOURS[date.weekday()]} {jour} {MOIS_ACCENTS[date.month - 1]} {annee}"
        if len(dates) == 2 and re.search(rf"\b(?:du|partir du)\b.{{0,15}}{' '.join(dates[0])}.{{0,30}}\bau\b", texte):
            return "du {} {} {} au {} {} {}".format(*dates[0], *dates[1])
        if dates:
            break
    return "date à lire dans le PDF"


def trouve_horaires(decision):
    heure = r"(\d\d?)\s*h(?:eures?)?\s*(\d\d)?"
    plages = {tuple(int(x or 0) for x in plage)
              for plage in re.findall(rf"\b(?:de|entre)\s+{heure}\s+(?:a|et)\s+{heure}", simplifie(decision))}
    if len(plages) != 1:
        return "horaires à lire dans le PDF"
    h1, m1, h2, m2 = plages.pop()
    return f"{h1} h{f' {m1:02}' if m1 else ''} à {h2} h{f' {m2:02}' if m2 else ''}"


def trouve_quand(objet, decision):
    # « Du samedi 5 décembre 2026 à 8 heures au dimanche 6 décembre 2026 à 8 heures »
    moment = rf"((?:{'|'.join(JOURS)}) \d\d? (?:{MOIS}) \d{{4}}) a (\d\d?) ?h(?:eures?)?"
    continu = re.search(rf"\bdu {moment} au {moment}", simplifie(decision))
    if continu:
        texte = "du {}, {} h, au {}, {} h".format(*continu.groups())
        for mois in MOIS_ACCENTS:
            texte = texte.replace(simplifie(mois), mois)
        return texte
    return f"{trouve_date(objet, decision)}, {trouve_horaires(decision)}"


NOMBRES = ("zero", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze")


def trouve_cameras(decision):
    texte = simplifie(decision)
    nombre = re.search(r"nombre maximal de cameras.*?fixe a (\w+)", texte)
    if not nombre:
        return "Nombre de caméras à lire dans le PDF"
    n = NOMBRES.index(nombre[1]) if nombre[1] in NOMBRES else nombre[1]
    service = "gendarmerie" if "gendarmerie" in texte else "police nationale" if "police nationale" in texte else ""
    appareils = "drone et hélicoptère" if "helicoptere" in texte else f"donc {n} drones au plus"
    return f"{n} caméras maximum en même temps, {appareils}" + (f" ({service})" if service else "")


def resume(titre, texte):
    """Renvoie (titre de l'alerte, lignes) : quoi, quand, où, et rien d'autre."""
    objet = extrait_objet(texte) or titre
    decision, annexes = decoupe(texte)
    sujet = simplifie(objet)
    lignes = []
    drones = re.search(r"aeronef|drone", sujet)
    if drones:
        quoi = "🚁 Drones autorisés"
        if "helicoptere" in simplifie(decision):
            quoi = "🚁 Drones et hélicoptère autorisés"
        lignes.append("🎥 " + trouve_cameras(decision))
    elif "interdi" in sujet and re.search(r"\barmes\b", sujet):
        quoi = "🚫 Armes, artifices, carburants et équipements de protection interdits"
    elif "interdi" in sujet and "regroupement" in sujet:
        quoi = "⛔ Regroupements interdits"
    elif "interdi" in sujet and re.search(r"revendicati|manifest", sujet):
        quoi = "⛔ Manifestations interdites"
    elif "palpation" in sujet:
        quoi = "🔎 Palpations de sécurité autorisées"
    else:
        quoi = "📄 " + objet[:150]
    lignes[:0] = ["📍 " + lieu for lieu in
                  # Hors drones, l'annexe est un plan : les rues qu'on y lit seraient fausses.
                  trouve_lieux(texte, decision, annexes if drones else [])]
    moyens = re.findall(r"centaures?|canons? a eau|lanceurs? d.eau|blindes?\b", simplifie(texte))
    if moyens:
        lignes.append("🚨 Moyens cités : " + ", ".join(dict.fromkeys(moyens)))
    return f"{quoi} : {trouve_quand(objet, decision)}", lignes


def lit_scan(pdf, debut, fin):
    """Renvoie (texte, images des pages d'annexe) ; texte vide si la lecture échoue."""
    with tempfile.TemporaryDirectory() as temp:
        fichier = Path(temp) / "recueil.pdf"
        fichier.write_bytes(pdf)
        try:
            sortie = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                 str(DOSSIER / "ocr.ps1"), str(fichier), str(debut), str(fin)],
                capture_output=True, timeout=300, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.SubprocessError) as erreur:
            logging.warning("lecture du scan impossible : %s", erreur)
            return "", []
        # ocr.ps1 sépare les pages par un saut de page.
        pages = sortie.stdout.decode("utf-8", "replace").split("\f")[1:]
        plans = []
        for i, page in enumerate(pages):
            # À partir de la première annexe, tout est plan ou liste de rues.
            if plans or re.search(ANNEXE, page, re.M):
                plans.append((Path(temp) / f"{debut + i}.png").read_bytes())
    return "\n".join(pages), plans


def formulaire(message, images):
    """Corps multipart attendu par Discord pour joindre des images."""
    limite = uuid.uuid4().hex
    parties = [b'Content-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n'
               + json.dumps(message).encode()]
    for i, image in enumerate(images):
        parties.append(f'Content-Disposition: form-data; name="files[{i}]"; filename="plan{i}.png"\r\n'
                       "Content-Type: image/png\r\n\r\n".encode() + image)
    corps = b"".join(f"--{limite}\r\n".encode() + p + b"\r\n" for p in parties) + f"--{limite}--\r\n".encode()
    return corps, f"multipart/form-data; boundary={limite}"


def publie(webhook, titre, description, lien=None, couleur=0x2B6CB0, images=()):
    encart = {"title": titre[:256], "description": description[:4000], "color": couleur}
    if lien:
        encart["url"] = lien
    message = {"username": "Veille arrêtés 33", "embeds": [encart], "allowed_mentions": {"parse": []}}
    # Discord refuse les envois de plus de 10 Mo.
    images = images[:4] if sum(map(len, images[:4])) < 9_000_000 else images[:1]
    envoye = False
    if images:
        encarts = [{**encart, "image": {"url": "attachment://plan0.png"}}]
        encarts += [{"color": couleur, "image": {"url": f"attachment://plan{i}.png"}} for i in range(1, len(images))]
        try:
            telecharge(webhook, *formulaire({**message, "embeds": encarts}, images))
            envoye = True
        except urllib.error.HTTPError as erreur:
            logging.warning("plan refusé par Discord (%s), envoi sans image", erreur.code)
    if not envoye:
        telecharge(webhook, json.dumps(message).encode(), "application/json")
    time.sleep(1)


def enregistre(etat):
    temporaire = ETAT.with_suffix(".tmp")
    temporaire.write_text(json.dumps(etat, indent=1), encoding="utf-8")
    temporaire.replace(ETAT)


def traite(webhook, etat, lien, nom, jour):
    url = SITE + lien
    pdf = telecharge(url)
    try:
        actes = lit_sommaire(pdf)
    except Exception:
        logging.exception("PDF illisible : %s", nom)
        actes = []
    if not actes:
        publie(webhook, "Recueil à vérifier à la main", f"{nom}, publié le {jour:%d/%m/%Y} : sommaire illisible."
               f"\n🏛️ Site : gironde.gouv.fr, préfecture de la Gironde (officiel)\n📄 Source : {url}", url)
    for numero, titre, nb_pages, garde in actes:
        # La préfecture republie parfois le même recueil sous un autre nom.
        if numero in etat["actes"]:
            continue
        vague = titre_vague(titre)
        if concerne(titre) or vague:
            texte, plans = lit_scan(pdf, garde + 1, garde + nb_pages)
            objet = extrait_objet(texte)
            if not vague or not objet or concerne(objet):
                alerte, lignes = resume(titre, texte)
                # La source passe toujours : c'est la liste des rues qu'on coupe si Discord la refuse.
                publie(webhook, alerte, "\n".join(lignes)[:3500]
                       + "\n🏛️ Site : gironde.gouv.fr, préfecture de la Gironde (officiel)"
                       + f"\n📄 Source : {url}#page={garde + 1}", f"{url}#page={garde + 1}",
                       images=plans)
                logging.info("publié : %s %s", numero, objet or titre)
        etat["actes"].append(numero)
        enregistre(etat)


def verifie(webhook, etat):
    premier_passage = not etat["vus"]
    for lien, nom, jour in liste_recueils():
        if lien in etat["vus"]:
            continue
        # Premier passage : seulement la dernière semaine, pour ne pas inonder le salon.
        if not premier_passage or (dt.date.today() - jour).days <= 7:
            traite(webhook, etat, lien, nom, jour)
        etat["vus"].append(lien)
        enregistre(etat)


def article_utile(titre, resume):
    return bool(MANIF.search(simplifie(titre)) or MOYENS.search(simplifie(resume)))


def verifie_presse(webhook, etat):
    for media, flux in PRESSE.items():
        try:
            articles = list(ET.fromstring(telecharge(flux)).iter("item"))
        except Exception as erreur:
            logging.warning("flux %s illisible : %s", media, erreur)
            continue
        for article in articles:
            titre = html.unescape(article.findtext("title", "")).strip()
            date = parsedate_to_datetime(article.findtext("pubDate"))
            if date.tzinfo is None:
                date = date.replace(tzinfo=dt.timezone.utc)
            recent = dt.datetime.now(dt.timezone.utc) - date < dt.timedelta(days=2)
            if not recent or titre in etat.setdefault("articles", []):
                continue
            if article_utile(titre, article.findtext("description", "")):
                lien = article.findtext("link")
                publie(webhook, f"📰 {titre}",
                       f"🗞️ Site : {media}, {date.astimezone():%d/%m/%Y} (presse, non officiel)\n📄 Source : {lien}",
                       lien, 0x718096)
                logging.info("publié : %s, %s", media, titre)
                etat["articles"] = (etat["articles"] + [titre])[-500:]
                enregistre(etat)


def initialise(etat):
    """Nouveau PC : marque comme vu tout ce qui est déjà en ligne, sans rien publier."""
    etat["vus"] = list(dict.fromkeys(etat["vus"] + [lien for lien, _, _ in liste_recueils()]))
    for media, flux in PRESSE.items():
        try:
            titres = [html.unescape(a.findtext("title", "")).strip() for a in ET.fromstring(telecharge(flux)).iter("item")]
        except Exception as erreur:
            logging.warning("flux %s illisible : %s", media, erreur)
            continue
        etat["articles"] = list(dict.fromkeys(etat.setdefault("articles", []) + titres))
    enregistre(etat)
    logging.info("initialisation : %d recueils et %d articles marqués comme vus",
                 len(etat["vus"]), len(etat.get("articles", [])))


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.handlers.RotatingFileHandler(
            DOSSIER / "veille.log", maxBytes=500_000, backupCount=1, encoding="utf-8")])
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    if "--init" in sys.argv:
        etat = json.loads(ETAT.read_text(encoding="utf-8")) if ETAT.exists() else {"vus": [], "actes": [], "echecs": 0}
        initialise(etat)
        return
    webhook = (DOSSIER / "webhook.txt").read_text(encoding="utf-8-sig").strip()
    if not re.match(r"https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/", webhook):
        logging.error("colle l'URL du webhook dans webhook.txt")
        return
    etat = {"vus": [], "actes": [], "echecs": 0}
    if ETAT.exists():
        etat = json.loads(ETAT.read_text(encoding="utf-8"))
    try:
        verifie(webhook, etat)
        etat["echecs"] = 0
        logging.info("vérification terminée")
    except Exception:
        logging.exception("vérification échouée, nouvel essai au prochain passage")
        etat["echecs"] += 1
        if etat["echecs"] == 6:
            try:
                publie(webhook, "Veille en panne", "Six vérifications de suite ont échoué. "
                       "En attendant, consultez directement la page de la préfecture.", PAGE)
            except Exception:
                logging.exception("alerte de panne non envoyée")
    try:
        verifie_presse(webhook, etat)
    except Exception:
        logging.exception("recherche de presse échouée")
    enregistre(etat)


if __name__ == "__main__":
    main()
