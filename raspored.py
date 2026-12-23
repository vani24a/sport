#!/usr/bin/env python3
"""Djedov sportski raspored: skine TV vodič, izdvoji sport i napravi stranicu/index.html.

Pokretanje:  python raspored.py
Ne treba ništa instalirati osim Pythona 3.9 ili novijeg.
"""
import csv, difflib, gzip, html, io, json, re, sys, time, urllib.request, zlib
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

# ---------- POSTAVKE KOJE SMIJEŠ MIJENJATI ----------
IZVORI = {
    "Arena Sport, Eurosport, HRT, Nova i RTL": "https://epgshare01.online/epgshare01/epg_ripper_HR1.xml.gz",
    "Sport Klub": "https://epgshare01.online/epgshare01/epg_ripper_SPORTKLUB1.xml.gz",
}
# Službeni raspored Arena Sporta za Hrvatsku (ima oznaku "Uživo")
ARENA = "https://tvarenaprogram.com/live/v2/hr"
# Sportovi koje djed ne želi vidjeti, npr. {"Golf", "Borilački"}
SAKRIJ_SPORTOVE = {"Golf"}
# ----------------------------------------------------

MAPA = Path(__file__).resolve().parent
IZLAZ = MAPA / "stranica"
NAJVECE = 400_000_000  # zaštita od neispravno velike datoteke

# Redoslijed je važan: prvi pogodak određuje sport.
SPORTOVI = [
    ("Futsal", r"futsal|mali nogomet"),
    ("Američki nogomet", r"američki nogomet|\bnfl\b"),
    ("Vaterpolo", r"vaterpol"),
    ("Rukomet", r"rukomet|\behf\b"),
    ("Košarka", r"košark|kosark|\bnba\b|euroleague|eurocup|\baba liga|\bfiba\b"),
    ("Odbojka", r"odbojk"),
    ("Stolni tenis", r"stolni tenis"),
    ("Skokovi u vodu", r"skokovi u vodu"),
    ("Ragbi", r"\bragbi|\brugby"),
    ("Tenis", r"\btenis|\batp\b|\bwta\b|wimbledon|roland garros"),
    ("Hokej", r"hokej|\bnhl\b"),
    ("Skijanje", r"skija|slalom|veleslalom|\bspust\b|biatlon|snowboard|nordijska kombinacija|skijaški skokovi|skokovi"),
    ("Moto i auto", r"formula ?[123e]|\bf1\b|moto ?gp|moto ?[23]\b|superbike|\brally|\breli\b|nascar|indycar"),
    ("Biciklizam", r"bicikli|ciklo.?kros|giro d|tour de|vuelta"),
    ("Atletika", r"atletik|maraton"),
    ("Borilački", r"\bboks|\bufc\b|\bmma\b|kickbox|\bfnc\b|\bksw\b|hrvanj"),
    ("Snooker i pikado", r"snooker|snuker|pikado|darts"),
    ("Golf", r"\bgolf|\bpga\b"),
    ("Nogomet", r"nogomet|premier league|premijer liga|bundesliga|la ?liga|serie a|ligue 1|"
                r"liga prvaka|europska liga|konferencijska liga|liga nacija|\bs?hnl\b|champions league|"
                r"europa league|conference league|fa cup|fa kup|carabao|championship|eredivisie|"
                r"copa del rey|coppa italia|dfb|\buefa\b|\bfifa\b"),
]
SPORTOVI = [(ime, re.compile(uzorak, re.I)) for ime, uzorak in SPORTOVI]
SUSRET = re.compile(r"\w[\w.'’)]*\s+(?:[-–—:]|vs?\.?)\s+\w", re.I)
UZIVO = re.compile(r"uživo|uzivo|izravn|direktn|prijenos|\blive\b|\(L\)|\[L\]", re.I)
REPRIZA = re.compile(r"\brepriza|\(R\)|\[R\]|\(r\)|\bsnimka|\bodgođen", re.I)
EMISIJA = re.compile(r"sažet|pregled|highlights|magazin|najava|preview|review|dokumentar|vijesti|\bstudio|"
                     r"klasici|legend|najbolj|retro|teleshop|emisija|intervju|golovi (?:kola|tjedna)|moment[is]?\b|confidential|anatomija|festival|\bpriča|"
                     r"\breport\b|cycling show|nba action|\bspecial\b", re.I)


# Oznake SK kanala u izvoru se mijenjaju (SK.4.HR.(Portals).ba, SK.4.HD.HR.(Portals).ba, SK4.ba...),
# pa ih prepoznajemo po broju kanala.
SK_OZNAKA = re.compile(r"SK\.?(\d+)(?=\.).*\.ba")


def sk_broj(oznaka):
    m = SK_OZNAKA.fullmatch(oznaka or "")
    return int(m.group(1)) if m else None


def ucitaj_kanale():
    kanali = {}
    # utf-8-sig i cp1250: Excel zna spremiti na oba načina
    sirovo = (MAPA / "kanali.csv").read_bytes()
    try:
        tekst = sirovo.decode("utf-8-sig")
    except UnicodeDecodeError:
        tekst = sirovo.decode("cp1250")
    razdjelnik = ";" if ";" in tekst.splitlines()[0] else ","
    for i, red in enumerate(csv.DictReader(io.StringIO(tekst), delimiter=razdjelnik)):
        broj, oznaka = (red["broj"] or "").strip(), (red["oznaka"] or "").strip()
        if oznaka:
            kanali[oznaka] = {"broj": broj, "ime": red["kanal"].strip(),
                              "sportski": (red["vrsta"] or "").strip() != "opci",
                              "skriven": broj.lower() == "x", "red": i}
    return kanali


def skini(url):
    for pokusaj in range(3):
        try:
            zahtjev = urllib.request.Request(url, headers={"User-Agent": "djedov-raspored/1.0"})
            with urllib.request.urlopen(zahtjev, timeout=90) as odgovor:
                podaci = odgovor.read(NAJVECE + 1)
            if podaci[:2] == b"\x1f\x8b":
                podaci = gzip.GzipFile(fileobj=io.BytesIO(podaci)).read(NAJVECE + 1)
            if len(podaci) > NAJVECE:
                raise ValueError("datoteka je prevelika")
            return podaci
        except (OSError, EOFError, ValueError, zlib.error) as greska:
            print(f"  pokušaj {pokusaj + 1}/3 nije uspio: {greska}")
            if pokusaj < 2:
                time.sleep(5 * (pokusaj + 1))
    return None


def vrijeme(tekst):
    tekst = tekst.strip()
    if len(tekst) == 14:
        tekst += " +0000"
    return datetime.strptime(tekst, "%Y%m%d%H%M%S %z")


def procitaj(podaci, kanali):
    """Vrati (sve emisije s naših kanala, oznake koje postoje u izvoru)."""
    emisije, oznake = [], set()
    for _, el in ET.iterparse(io.BytesIO(podaci)):
        if el.tag == "channel":
            oznake.add(el.get("id"))
            el.clear()
        elif el.tag == "programme":
            if el.get("channel") in kanali or sk_broj(el.get("channel")):
                try:
                    p = vrijeme(el.get("start", ""))
                    k = vrijeme(el.get("stop", "")) if el.get("stop") else p + timedelta(hours=2)
                except ValueError:
                    el.clear()
                    continue
                t = lambda ime: " ".join((el.findtext(ime) or "").split())
                emisije.append({"oznaka": el.get("channel"), "p": p, "k": k, "naslov": t("title"),
                                "podnaslov": t("sub-title"), "opis": t("desc"),
                                "vrsta": " ".join(c.text or "" for c in el.findall("category"))})
            el.clear()
    return emisije, oznake


class ArenaStranica(HTMLParser):
    """Čita raspored s Arenine stranice: kanal > dani > emisije."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.kanal, self.dani, self.dan, self.e, self.emisije = None, [], -1, None, []
        self.dio, self.polje, self.dubina = "", None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        klase = (a.get("class") or "").split()
        if tag == "img":
            m = re.search(r"chanel-([a-z0-9]+)\.png", a.get("src") or "")
            if m:
                self.zavrsi()
                self.kanal, self.dani, self.dan = m.group(1), [], -1
        elif "tv-scheme-days" in klase:
            self.dio = "dani"
        elif "tv-scheme-new-slider-item" in klase:
            self.zavrsi()
            self.dan += 1
        elif "slider-content" in klase:
            self.zavrsi()
            self.e = {"sat": "", "sport": "", "naslov": "", "liga": "", "uzivo": False, "dan": self.dan}
        elif "slider-content-top" in klase:
            self.dio = "sat"
        elif "slider-content-middle" in klase:
            self.dio = "sport"
        elif "slider-content-bottom" in klase:
            self.dio = "opis"
        if "live-title" in klase and self.e:
            self.e["uzivo"] = True
            self.dio = ""  # ostatak je samo natpis "Uživo"
        if tag in ("span", "p"):
            self.polje = tag

    def handle_endtag(self, tag):
        if tag in ("span", "p"):
            self.polje = None

    def handle_data(self, tekst):
        tekst = " ".join(tekst.split())
        if not tekst or not self.polje:
            return
        if self.dio == "dani":
            m = re.fullmatch(r"(\d\d?)\.(\d\d?)\.?", tekst)
            if m:
                self.dani.append((int(m.group(1)), int(m.group(2))))
        elif self.e and self.dio in ("sat", "sport"):
            self.e[self.dio] += tekst
        elif self.e and self.dio == "opis":
            ime = "naslov" if self.polje == "p" else "liga"
            self.e[ime] = f"{self.e[ime]} {tekst}".strip()

    def zavrsi(self):
        if self.e and self.kanal and 0 <= self.e["dan"] < len(self.dani):
            self.emisije.append(dict(self.e, kanal=self.kanal, datum=self.dani[self.e["dan"]]))
        self.e = None


def iz_zagreba(t):
    """Zagrebačko vrijeme u UTC."""
    t = t.replace(tzinfo=timezone.utc)
    return next((u for u in (t - timedelta(hours=2), t - timedelta(hours=1)) if zagreb(u) == t), t - timedelta(hours=1))


def procitaj_arenu(podaci, kanali, sada):
    stranica = ArenaStranica()
    stranica.feed(podaci.decode("utf-8", "replace"))
    stranica.zavrsi()
    po_kanalu = {}
    for x in stranica.emisije:
        m = re.fullmatch(r"0*(\d+)", x["kanal"])
        oznaka = f"Arena.Sport.{m.group(1)}.HD.hr" if m else ""
        sat = re.fullmatch(r"(\d\d?):(\d\d)", x["sat"])
        if oznaka not in kanali or not sat:
            continue
        d, mj = x["datum"]
        try:  # stranica ne piše godinu, pa uzmi najbližu
            t = min((datetime(g, mj, d, int(sat.group(1)), int(sat.group(2))) for g in (sada.year - 1, sada.year, sada.year + 1)),
                    key=lambda t: abs(t.replace(tzinfo=timezone.utc) - sada))
        except ValueError:
            continue
        naslov, liga = x["naslov"] or x["liga"], x["liga"] if x["naslov"] else ""
        po_kanalu.setdefault(oznaka, []).append({"oznaka": oznaka, "p": iz_zagreba(t), "naslov": naslov, "podnaslov": liga,
                                                 "opis": "", "vrsta": x["sport"], "oznaceno": x["uzivo"]})
    emisije = []
    for lista in po_kanalu.values():
        lista.sort(key=lambda e: e["p"])
        for i, e in enumerate(lista):
            kraj = lista[i + 1]["p"] if i + 1 < len(lista) else e["p"] + timedelta(hours=2)
            e["k"] = min(kraj, e["p"] + timedelta(hours=6))
        emisije += lista
    # Ako nigdje nema oznake "Uživo", stranica se promijenila i oznaci ne vjerujemo.
    if not any(e["oznaceno"] for e in emisije):
        for e in emisije:
            del e["oznaceno"]
    return emisije


def odredi_sport(tekst):
    return next((ime for ime, uzorak in SPORTOVI if uzorak.search(tekst)), None)


# Izvor za SK i Eurosport ne kaže što ide uživo, pa to procjenjujemo po terminu.
EKIPNI = {"Nogomet", "Futsal", "Košarka", "Rukomet", "Odbojka", "Vaterpolo", "Ragbi"}
DALEKO = re.compile(r"\bnba\b|\bnfl\b|\bnhl\b|\bmls\b|austral|argentin|brazil|libertadores|južnoamer|(?<!stolni )\btenis|\batp\b|"
                    r"\bwta\b|formula|moto ?gp|\bf1\b", re.I)


def nije_termin(e, sport, kanal):
    """Razlog zbog kojeg emisija gotovo sigurno nije prijenos uživo, ili ''."""
    lok = zagreb(e["p"])
    tekst = f"{e['naslov']} {e['podnaslov']}"
    if "Fight" in kanal["ime"]:
        return "borilački kanal bez oznake uživo"
    if not DALEKO.search(tekst) and not (9, 30) <= (lok.hour, lok.minute) <= (22, 30):
        return "noćni ili jutarnji termin, vjerojatno snimka"
    if sport in EKIPNI and lok.minute % 15:
        return "neobična minuta početka, vjerojatno snimka"
    return ""


def slicno(a, b):
    """Isti događaj, malo drukčije napisan (brojevi i m/ž moraju biti isti)."""
    bitno = lambda t: re.findall(r"\d+|\b[mž]\b|žene|muškarci", t)
    return a == b or (bitno(a) == bitno(b) and difflib.SequenceMatcher(None, a, b).ratio() > 0.9)


def vrti_se(emisije):
    """Kanali koji iste snimke vrte u krug: isti naslov barem 4 puta u jednakim razmacima."""
    termini, petlje = {}, set()
    for e in emisije:
        termini.setdefault((e["oznaka"], kljuc(e)), []).append(e["p"])
    for k, t in termini.items():
        t = sorted(set(t))
        razmaci = [b - a for a, b in zip(t, t[1:])]
        if any(len(set(razmaci[i:i + 3])) == 1 for i in range(len(razmaci) - 2)):
            petlje.add(k)
    return petlje


def kljuc(e):
    t = UZIVO.sub(" ", f"{e['naslov']} {e['podnaslov']}".lower())
    return re.sub(r"\W+", " ", t).strip()


def odluci(e, kanal, vidjeno, petlje):
    """Vrati (prikazati?, razlog, sport)."""
    glavno = f"{e['naslov']} {e['podnaslov']}"
    # Na općim kanalima opis zna spomenuti sport i u filmu, pa ga tamo ne gledamo.
    sport = odredi_sport(e["vrsta"]) or odredi_sport(glavno) or (odredi_sport(e["opis"]) if kanal["sportski"] else None)
    susret = bool(SUSRET.search(glavno)) or (kanal["sportski"] and len(e["opis"]) < 90 and bool(SUSRET.search(e["opis"])))
    uzivo = e.get("oznaceno", bool(UZIVO.search(glavno)))
    e["uzivo"] = uzivo
    k = kljuc(e)
    prije = [p for t, svi in vidjeno.items() if slicno(k, t) for p in svi if p < e["p"] - timedelta(minutes=30)]
    if sport in ("Tenis", "Snooker i pikado") and "finale" not in k:
        # turniri svaki dan imaju isti naslov, pa jučerašnji ne znači reprizu
        prije = [p for p in prije if p > e["p"] - timedelta(hours=10)]
    vidjeno.setdefault(k, []).append(e["p"])
    if kanal["skriven"]:
        return False, "kanal je označen s x", sport
    if sport in SAKRIJ_SPORTOVE:
        return False, "sport je sakriven", sport
    if "oznaceno" in e:  # službeni raspored točno kaže što ide uživo
        if not uzivo:
            return False, "nije uživo", sport or e["vrsta"]
        if EMISIJA.search(glavno) and not susret:
            return False, "emisija, nije prijenos", sport
        return True, "", sport or e["vrsta"]
    if not sport:
        return False, "nije prepoznat sport", sport
    if REPRIZA.search(glavno):
        return False, "repriza", sport
    if EMISIJA.search(glavno) and not uzivo:
        return False, "emisija, nije prijenos", sport
    if not uzivo and not susret and e["k"] - e["p"] < timedelta(minutes=60):
        return False, "prekratko za prijenos", sport
    if kanal["sportski"] and not uzivo:
        if (e["oznaka"], k) in petlje:
            return False, "snimka koja se vrti u krug", sport
        if prije:
            return False, "već je bilo, vjerojatno repriza", sport
        razlog = nije_termin(e, sport, kanal)
        if razlog:
            return False, razlog, sport
    return True, "", sport


def zagreb(t):
    """Lokalno vrijeme bez dodatnih paketa (EU pravilo za ljetno vrijeme)."""
    t = t.astimezone(timezone.utc)
    def zadnja_nedjelja(mjesec):
        d = datetime(t.year, mjesec, 31, 1, tzinfo=timezone.utc)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return t + timedelta(hours=2 if zadnja_nedjelja(3) <= t < zadnja_nedjelja(10) else 1)


POVIJEST = MAPA / "vidjeno.json"


def ucitaj_povijest(sada):
    """Što je već bilo zadnjih 10 dana, da prepoznamo reprize."""
    try:
        zapis = json.loads(POVIJEST.read_text("utf-8"))
        return {k: [datetime.fromtimestamp(t, timezone.utc)] for k, t in zapis.items()
                if t > (sada - timedelta(days=10)).timestamp()}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def spremi_povijest(vidjeno, sada):
    zapis = {k: int(min(t).timestamp()) for k, t in vidjeno.items() if min(t) < sada}
    POVIJEST.write_text(json.dumps(zapis, ensure_ascii=False, indent=0, sort_keys=True), "utf-8")


def napravi(emisije, kanali, upozorenja, sada):
    od, do = sada - timedelta(hours=12), sada + timedelta(days=3)
    prikaz, provjera, vidjeno, petlje = [], [], ucitaj_povijest(sada), vrti_se(emisije)
    for e in sorted(emisije, key=lambda e: (e["p"], kanali[e["oznaka"]]["red"])):
        kanal = kanali[e["oznaka"]]
        da, razlog, sport = odluci(e, kanal, vidjeno, petlje)
        if e["k"] < od or e["p"] > do:
            continue
        lok = zagreb(e["p"])
        naslov, dodatak = e["naslov"], e["podnaslov"]
        if not dodatak and 0 < len(e["opis"]) < 90 and e["opis"] != naslov:
            dodatak = e["opis"]
        if kanal["sportski"] or da:
            provjera.append((lok, kanal["ime"], naslov, dodatak, "PRIKAZANO" if da else razlog))
        if da:
            prikaz.append({"p": int(e["p"].timestamp()), "k": int(e["k"].timestamp()),
                           # noćni prijenosi (do 4 h) pripadaju prethodnoj večeri
                           "dan": (lok - timedelta(hours=4)).strftime("%Y-%m-%d"), "sat": lok.strftime("%H:%M"),
                           "naslov": naslov, "dodatak": dodatak, "sport": sport or "Sport",
                           "kanal": kanal["ime"], "broj": kanal["broj"], "uzivo": e["uzivo"]})
    spremi_povijest(vidjeno, sada)
    paket = {"napravljeno": int(sada.timestamp()), "upozorenja": upozorenja, "stavke": prikaz}
    ugradi = json.dumps(paket, ensure_ascii=False).replace("<", "\\u003c")
    IZLAZ.mkdir(exist_ok=True)
    predlozak = (MAPA / "predlozak.html").read_text("utf-8")
    (IZLAZ / "index.html").write_text(predlozak.replace("/*PODACI*/null", ugradi), "utf-8")

    h = html.escape
    napravi_papir(prikaz, upozorenja, sada)
    redovi = "".join(f"<tr class='{'da' if r == 'PRIKAZANO' else ''}'><td>{l:%d.%m. %H:%M}<td>{h(k)}<td>{h(n)}<td>{h(d)}<td>{h(r)}"
                     for l, k, n, d, r in provjera)
    (IZLAZ / "provjera.html").write_text(
        "<!doctype html><html lang=hr><meta charset=utf-8><title>Provjera rasporeda</title>"
        "<style>body{font:16px sans-serif;margin:16px}td,th{padding:4px 8px;border-bottom:1px solid #ccc;text-align:left}"
        ".da{background:#dff3e4}</style><h1>Provjera rasporeda</h1>"
        f"<p>Napravljeno {zagreb(sada):%d.%m.%Y. %H:%M}. Zeleno se prikazuje djedu.</p>"
        + "".join(f"<p><b>{h(u)}</b></p>" for u in upozorenja)
        + f"<table><tr><th>Vrijeme<th>Kanal<th>Naslov<th>Dodatak<th>Odluka{redovi}</table></html>", "utf-8")
    return prikaz, provjera


DANI = ["Ponedjeljak", "Utorak", "Srijeda", "Četvrtak", "Petak", "Subota", "Nedjelja"]


def napravi_papir(prikaz, upozorenja, sada):
    """papir.html: danas i iduća dva dana, svaki dan na svom A4 listu."""
    h, listovi = html.escape, ""
    prvi = zagreb(sada) - timedelta(hours=4)
    for i in range(3):
        d = prvi + timedelta(days=i)
        redovi = ""
        for s in prikaz:
            if s["dan"] != d.strftime("%Y-%m-%d") or s["k"] < sada.timestamp():
                continue
            dodatak = f"<small>{h(s['dodatak'])}</small>" if s["dodatak"] else ""
            broj = f"<b>{h(s['broj'])}</b>" if s["broj"] else ""
            redovi += (f"<tr><td class=sat>{s['sat']}<td><small>{h(s['sport'])}</small>"
                       f"<strong>{h(s['naslov'])}</strong>{dodatak}<td class=kan>{broj}{h(s['kanal'])}")
        tablica = (f"<table><thead><tr><th>Sat<th>Što se igra<th>Kanal</thead><tbody>{redovi}</table>"
                   if redovi else "<p>Nema prijenosa.</p>")
        listovi += f"<section><h1>{DANI[d.weekday()]}, {d.day}. {d.month}.</h1>{tablica}</section>"
    (IZLAZ / "papir.html").write_text(
        "<!doctype html><html lang=hr><meta charset=utf-8><meta name=robots content=noindex>"
        "<meta name=viewport content='width=device-width'><title>Sport na TV-u za ispis</title><style>"
        "@page{size:A4;margin:12mm}body{font:16pt/1.25 'Segoe UI',Arial,sans-serif;color:#000;background:#fff;"
        "max-width:186mm;margin:auto}h1{font-size:28pt;margin:0 0 4mm}section+section{break-before:page;margin-top:10mm}"
        "table{width:100%;border-collapse:collapse}th{text-align:left;font-size:14pt}th:last-child{text-align:center}"
        "td{border-top:1.5pt solid #000;padding:2.5mm 2mm;vertical-align:middle;overflow-wrap:anywhere}tr{break-inside:avoid}"
        ".sat{font-size:22pt;font-weight:700;width:26mm}.kan{text-align:center;width:42mm;font-weight:700}"
        ".kan b{display:block;font-size:30pt;line-height:1.1}strong{display:block;font-size:18pt}small{display:block;font-size:14pt}"
        "button{font:inherit;padding:3mm 8mm;margin:4mm 0}@media print{button{display:none}section+section{margin-top:0}}"
        "</style><button onclick='print()'>Isprintaj</button>"
        + "".join(f"<p><b>{h(u)}</b></p>" for u in upozorenja) + listovi + "</html>", "utf-8")


def main():
    kanali, emisije, oznake, upozorenja = ucitaj_kanale(), [], set(), []
    for ime, url in IZVORI.items():
        print(f"Skidam: {ime}")
        podaci = skini(url)
        try:
            if podaci is None:
                raise ValueError("izvor nije dostupan")
            nove, nadjene = procitaj(podaci, kanali)
        except (ET.ParseError, ValueError) as greska:
            print(f"  GREŠKA: {greska}")
            upozorenja.append(f"Danas nema podataka za: {ime}")
            continue
        emisije += nove
        oznake |= nadjene
        print(f"  {len(nove)} emisija")
    s_rasporedom = {e["oznaka"] for e in emisije}
    for o, k in kanali.items():
        m = re.fullmatch(r"SK (\d+)", k["ime"])
        if not m or o in s_rasporedom:
            continue
        # hrvatska verzija ima prednost pred ostalima
        druge = sorted((d for d in s_rasporedom if d not in kanali and sk_broj(d) == int(m.group(1))),
                       key=lambda d: (not re.search(r"\bHR\b", d), d))
        if druge:
            napomena = "" if re.search(r"\bHR\b", druge[0]) else " (nije hrvatska verzija, provjeri na TV-u!)"
            print(f"  {k['ime']}: nađen kao {druge[0]}{napomena}")
            emisije += [dict(e, oznaka=o) for e in emisije if e["oznaka"] == druge[0]]
            oznake.add(o)
    emisije = [e for e in emisije if e["oznaka"] in kanali]
    sk_oznake = sorted(o for o in oznake if o and o.startswith("SK") and o not in kanali)
    print("Skidam: službeni raspored Arena Sporta")
    podaci = skini(ARENA)
    arena = procitaj_arenu(podaci, kanali, datetime.now(timezone.utc)) if podaci else []
    print(f"  {len(arena)} emisija")
    if arena:
        zamijenjeni = {e["oznaka"] for e in arena}
        emisije = [e for e in emisije if e["oznaka"] not in zamijenjeni] + arena
        oznake |= zamijenjeni
    sad = datetime.now(timezone.utc)
    svjezi = {e["oznaka"] for e in emisije if sad - timedelta(hours=12) < e["p"] < sad + timedelta(days=1)
              and "najava programa" not in e["naslov"].lower()}
    for skupina in ("Arena Sport", "SK", "Eurosport"):
        trazeni = [o for o, k in kanali.items() if k["ime"].startswith(skupina + " ") and not k["skriven"]]
        if trazeni and not svjezi.intersection(trazeni):
            upozorenja.append(f"Danas nema podataka za: {'Sport Klub' if skupina == 'SK' else skupina}")
    upozorenja = list(dict.fromkeys(upozorenja))
    if not emisije:
        sys.exit("Nema nikakvih podataka, stara stranica ostaje kakva je bila.")
    imaju = {e["oznaka"] for e in emisije}
    nemaju = [k["ime"] for o, k in kanali.items() if o not in imaju]
    if nemaju:
        print("Bez rasporeda: " + ", ".join(nemaju))
        if any(n.startswith("SK") for n in nemaju):
            print("Ostale SK oznake u izvoru: " + (", ".join(sk_oznake) or "nema ih"))
    prikaz, _ = napravi(emisije, kanali, upozorenja, datetime.now(timezone.utc))
    print(f"Gotovo: {len(prikaz)} prijenosa. Otvori stranica/index.html")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
