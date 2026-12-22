"""Reine Rechenregeln ohne Datenbank (Vorlage Abschnitt 2 und 4)."""
from dataclasses import dataclass, field
from decimal import Decimal

from ...core.geld import CENT, NULL, runde, summe

UST_FAKTOR = Decimal("1.19")
EDATAGATE_PRO_TOUR = Decimal("1.02") + Decimal("6.25")  # Admin + WEB Basic Handling, netto


def brutto(netto: Decimal) -> Decimal:
    return runde(netto * UST_FAKTOR)


def netto_aus_brutto(betrag: Decimal) -> Decimal:
    return runde(betrag / UST_FAKTOR)


@dataclass
class TankPosition:
    """Summen einer Tankkarte auf der Tankpool-Rechnung, netto."""
    karte: str
    diesel: Decimal
    adblue: Decimal = NULL
    brutto: Decimal = NULL  # wird berechnet

    @property
    def netto(self) -> Decimal:
        return self.diesel + self.adblue


@dataclass
class TankAufteilung:
    zeilen: list[TankPosition]
    rundung: Decimal
    fehler: list[str] = field(default_factory=list)

    @property
    def netto(self):
        return summe(z.netto for z in self.zeilen)

    @property
    def brutto(self):
        return summe(z.brutto for z in self.zeilen)

    @property
    def ust(self):
        return self.brutto - self.netto


def tankpool_aufteilen(positionen: list[TankPosition], abbuchung: Decimal, ust: Decimal | None = None) -> TankAufteilung:
    """Lastschrift brutto auf die Karten verteilen. Nur echte Rundungscent werden ausgeglichen,
    größere Abweichungen sind ein Fehler und bleiben sichtbar."""
    zeilen = [TankPosition(p.karte, p.diesel, p.adblue, brutto(p.netto)) for p in positionen]
    if not zeilen:
        return TankAufteilung([], NULL, ["Keine Positionen"])
    differenz = abbuchung - summe(z.brutto for z in zeilen)
    # pro Zeile rundet höchstens ein halber Cent, dazu die Rundung der Rechnung selbst
    if abs(differenz) <= CENT * len(zeilen):
        max(zeilen, key=lambda z: z.brutto).brutto += differenz
        erg = TankAufteilung(zeilen, differenz)
    else:
        erg = TankAufteilung(zeilen, NULL, [f"Summe der Karten weicht um {differenz} von der Abbuchung ab"])
    if ust is not None and erg.ust != ust:
        erg.fehler.append(f"USt der Zeilen weicht um {ust - erg.ust} von der Rechnung ab")
    return erg


def avis_differenz(gutschriften: list[Decimal], abzuege: list[Decimal], geldeingang: Decimal) -> Decimal:
    """0,00, wenn Gutschriften − verrechnete Rechnungen = Geldeingang."""
    return summe(gutschriften) - summe(abzuege) - geldeingang


def nach_km_verteilen(betrag: Decimal, km: dict) -> dict:
    """Dieselklausel nach km verteilen. In `km` gehören nur Touren mit Tarif, keine Festpreistouren.
    Rundungscent gehen an den größten Anteil, damit die Summe stimmt."""
    gesamt = sum(km.values())
    if gesamt <= 0:
        raise ValueError("Keine km zum Verteilen")
    teile = {k: runde(betrag * v / gesamt) for k, v in km.items()}
    teile[max(km, key=km.get)] += betrag - summe(teile.values())
    return teile


def edatagate(touren: int) -> Decimal:
    return EDATAGATE_PRO_TOUR * touren


def firmenergebnis(lkw_ergebnisse, lm_kosten: Decimal) -> Decimal:
    """LKW-Ergebnisse netto (Leistungsmonat) − LM-Kosten brutto (laut Kontoauszug)."""
    return summe(lkw_ergebnisse) - lm_kosten
