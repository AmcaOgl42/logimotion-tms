from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...core.geld import Geld
from ...core.models import Zeitstempel
from ...core.stammdaten import Kostenstelle
from ...db import Base


class Kontovorgang(Zeitstempel, Base):
    """Eine Kontobewegung, die im Kassenbuch auf mehrere Zeilen aufgeteilt ist (Tankpool, Avis, Handaufteilung)."""
    __tablename__ = "kontovorgang"
    id: Mapped[int] = mapped_column(primary_key=True)
    art: Mapped[str] = mapped_column(String(20))  # tankpool | avis | aufteilung
    datum: Mapped[date] = mapped_column(Date)
    gegenpartei: Mapped[str | None] = mapped_column(String(120))
    beleg_nr: Mapped[str | None] = mapped_column(String(40), index=True)
    betrag: Mapped[Decimal] = mapped_column(Geld)  # laut Kontoauszug, Eingang +, Ausgang −
    ust: Mapped[Decimal | None] = mapped_column(Geld)  # laut Rechnung, für die Gegenprobe
    rundung: Mapped[Decimal | None] = mapped_column(Geld)  # bei der größten Zeile ausgeglichen
    zeilen: Mapped[list["Buchung"]] = relationship(back_populates="vorgang", order_by="Buchung.id")


class Buchung(Zeitstempel, Base):
    """Eine Zeile im Kassenbuch, brutto. Genau eins von einnahme/ausgabe ist größer als 0."""
    __tablename__ = "buchung"
    id: Mapped[int] = mapped_column(primary_key=True)
    datum: Mapped[date] = mapped_column(Date, index=True)
    datum_ca: Mapped[bool] = mapped_column(Boolean, default=False)
    vermerk: Mapped[str | None] = mapped_column(String(20))  # z. B. BAR
    kostenstelle_id: Mapped[int | None] = mapped_column(ForeignKey("kostenstelle.id"), index=True)  # leer = „*“
    text: Mapped[str] = mapped_column(String(200))
    gegenpartei: Mapped[str | None] = mapped_column(String(120))
    einnahme: Mapped[Decimal] = mapped_column(Geld, default=Decimal("0.00"))
    ausgabe: Mapped[Decimal] = mapped_column(Geld, default=Decimal("0.00"))
    netto: Mapped[Decimal | None] = mapped_column(Geld)  # nur bei aufgeteilten Rechnungen mit Netto-Beträgen
    beleg_nr: Mapped[str | None] = mapped_column(String(40), index=True)
    bemerkung: Mapped[str | None] = mapped_column(Text)
    vorgang_id: Mapped[int | None] = mapped_column(ForeignKey("kontovorgang.id"), index=True)

    kostenstelle: Mapped[Kostenstelle | None] = relationship(lazy="joined")
    vorgang: Mapped[Kontovorgang | None] = relationship(back_populates="zeilen", lazy="joined")

    @property
    def betrag(self) -> Decimal:
        """Mit Vorzeichen: Einnahme +, Ausgabe −."""
        return self.einnahme - self.ausgabe


class Monatsabschluss(Zeitstempel, Base):
    """Abgeschlossener Monat. Er ist gesperrt, sein Kassenbestand ist der Übertrag des nächsten Monats."""
    __tablename__ = "monatsabschluss"
    monat: Mapped[str] = mapped_column(String(7), primary_key=True)  # JJJJ-MM
    kassenbestand: Mapped[Decimal] = mapped_column(Geld)
    einnahmen: Mapped[Decimal | None] = mapped_column(Geld)
    ausgaben: Mapped[Decimal | None] = mapped_column(Geld)
    lm_ausgaben: Mapped[Decimal | None] = mapped_column(Geld)
    posten: Mapped[int | None] = mapped_column(Integer)
    uebernommen: Mapped[bool] = mapped_column(Boolean, default=False)  # Summen aus der Zeit vor dem TMS, ohne Zeilen
    abgeschlossen_von: Mapped[str | None] = mapped_column(String(60))
    abgeschlossen_am: Mapped[datetime | None] = mapped_column(DateTime)


class Leistungsposten(Zeitstempel, Base):
    """Ein Betrag der LKW-Auswertung: netto, im Monat der Leistung. LM kommt hier nie vor."""
    __tablename__ = "leistungsposten"
    id: Mapped[int] = mapped_column(primary_key=True)
    monat: Mapped[str] = mapped_column(String(7), index=True)
    kostenstelle_id: Mapped[int] = mapped_column(ForeignKey("kostenstelle.id"), index=True)
    art: Mapped[str] = mapped_column(String(10))  # einnahme | kosten
    kategorie: Mapped[str] = mapped_column(String(30))
    netto: Mapped[Decimal] = mapped_column(Geld)
    beleg_nr: Mapped[str | None] = mapped_column(String(40))
    bemerkung: Mapped[str | None] = mapped_column(Text)
    vorgang_id: Mapped[int | None] = mapped_column(ForeignKey("kontovorgang.id"))
    kostenstelle: Mapped[Kostenstelle] = relationship(lazy="joined")


class Zuordnungsregel(Zeitstempel, Base):
    """Kommt das Suchwort in Gegenpartei oder Text vor, wird dieses Feld vorgeschlagen."""
    __tablename__ = "zuordnungsregel"
    id: Mapped[int] = mapped_column(primary_key=True)
    suchwort: Mapped[str] = mapped_column(String(120), unique=True)
    kostenstelle_id: Mapped[int] = mapped_column(ForeignKey("kostenstelle.id"))
    herkunft: Mapped[str] = mapped_column(String(10), default="hand")  # start | hand | gelernt
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    kostenstelle: Mapped[Kostenstelle] = relationship(lazy="joined")
