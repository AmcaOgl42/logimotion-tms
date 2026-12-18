"""Stammdaten und Touren. Alle Module (Frachtbriefe, Tank, Paletten, ...) bauen auf diesen Tabellen auf."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


class Zeitstempel:
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    geaendert_am: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class Halteplatz(Zeitstempel, Base):
    """Lade- oder Entladestelle aus Datagate (PZ, Kunde, Tauschplatz ...)."""
    __tablename__ = "halteplatz"
    id: Mapped[int] = mapped_column(primary_key=True)
    extern_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    kurzname: Mapped[str | None] = mapped_column(String(40))
    name: Mapped[str | None] = mapped_column(String(120))
    strasse: Mapped[str | None] = mapped_column(String(120))
    hausnummer: Mapped[str | None] = mapped_column(String(20))
    plz: Mapped[str | None] = mapped_column(String(10))
    ort: Mapped[str | None] = mapped_column(String(80))
    lkz: Mapped[str | None] = mapped_column(String(3))
    bemerkung: Mapped[str | None] = mapped_column(Text)

    @property
    def anzeige(self) -> str:
        return " ".join(x for x in (self.kurzname, self.ort) if x) or self.extern_id


class Tour(Zeitstempel, Base):
    __tablename__ = "tour"
    id: Mapped[int] = mapped_column(primary_key=True)
    nummer: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    tourtyp: Mapped[str | None] = mapped_column(String(4))
    tourstatus: Mapped[str | None] = mapped_column(String(4))
    wfms_status: Mapped[str | None] = mapped_column(String(8))
    sl_kurzname: Mapped[str | None] = mapped_column(String(20))
    id_karte: Mapped[str | None] = mapped_column(String(20), index=True)
    flottennummer: Mapped[str | None] = mapped_column(String(30))
    kennzeichen: Mapped[str | None] = mapped_column(String(20), index=True)
    mobilfunk: Mapped[str | None] = mapped_column(String(30))
    fzg_typ: Mapped[str | None] = mapped_column(String(8))
    operations_bemerkung: Mapped[str | None] = mapped_column(Text)
    gefahrgut: Mapped[bool] = mapped_column(Boolean, default=False)
    festpreis: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    tarifpreis: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    mautpreis: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    gesamt_km: Mapped[int | None] = mapped_column(Integer)
    beginn: Mapped[datetime | None] = mapped_column(DateTime, index=True)  # Ladebeginn des ersten Abschnitts
    exportstand: Mapped[datetime | None] = mapped_column(DateTime)  # "aktuelles-datum" des letzten Imports
    # Handeinträge (bleiben bei jedem Import erhalten)
    fahrer_name: Mapped[str | None] = mapped_column(String(80))
    kennzeichen_anhaenger: Mapped[str | None] = mapped_column(String(20))
    notiz: Mapped[str | None] = mapped_column(Text)

    abschnitte: Mapped[list["Abschnitt"]] = relationship(
        back_populates="tour", cascade="all, delete-orphan", order_by="Abschnitt.nr")

    @property
    def preis(self) -> Decimal | None:
        basis = self.festpreis if self.festpreis is not None else self.tarifpreis
        if basis is None and self.mautpreis is None:
            return None
        return (basis or 0) + (self.mautpreis or 0)

    @property
    def ist_vollstaendig(self) -> bool:
        aktiv = [a for a in self.abschnitte if not a.entfallen]
        return bool(aktiv) and all(a.abfahrt_ist and a.ankunft_ist for a in aktiv)


class Abschnitt(Zeitstempel, Base):
    """Eine Tourstrecke von A nach B. Ist-Zeiten gehören hierher (das Fahrzeug fährt einmal pro Abschnitt)."""
    __tablename__ = "abschnitt"
    __table_args__ = (UniqueConstraint("tour_id", "nr"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tour_id: Mapped[int] = mapped_column(ForeignKey("tour.id", ondelete="CASCADE"), index=True)
    nr: Mapped[int] = mapped_column(Integer)
    von_id: Mapped[int | None] = mapped_column(ForeignKey("halteplatz.id"))
    nach_id: Mapped[int | None] = mapped_column(ForeignKey("halteplatz.id"))
    ladebeginn: Mapped[datetime | None] = mapped_column(DateTime)
    abfahrt_soll: Mapped[datetime | None] = mapped_column(DateTime)
    ankunft_soll: Mapped[datetime | None] = mapped_column(DateTime)
    entladeende_soll: Mapped[datetime | None] = mapped_column(DateTime)
    km: Mapped[int | None] = mapped_column(Integer)
    fahrzeit_min: Mapped[int | None] = mapped_column(Integer)
    entfallen: Mapped[bool] = mapped_column(Boolean, default=False)  # nicht mehr im Export, aber Ist-Daten vorhanden
    # Ist-Daten
    abfahrt_ist: Mapped[datetime | None] = mapped_column(DateTime)
    abfahrt_ist_quelle: Mapped[str | None] = mapped_column(String(20))
    ankunft_ist: Mapped[datetime | None] = mapped_column(DateTime)
    ankunft_ist_quelle: Mapped[str | None] = mapped_column(String(20))

    tour: Mapped[Tour] = relationship(back_populates="abschnitte")
    von: Mapped[Halteplatz | None] = relationship(foreign_keys=[von_id], lazy="joined")
    nach: Mapped[Halteplatz | None] = relationship(foreign_keys=[nach_id], lazy="joined")
    auftraege: Mapped[list["Transportauftrag"]] = relationship(
        back_populates="abschnitt", cascade="all, delete-orphan", order_by="Transportauftrag.id")


class Transportauftrag(Zeitstempel, Base):
    __tablename__ = "transportauftrag"
    __table_args__ = (UniqueConstraint("abschnitt_id", "ta_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    abschnitt_id: Mapped[int] = mapped_column(ForeignKey("abschnitt.id", ondelete="CASCADE"), index=True)
    ta_id: Mapped[str] = mapped_column(String(20), index=True)
    nummer: Mapped[str | None] = mapped_column(String(30), index=True)  # z. B. "T 4455-213" (Feld 12 im Frachtbrief)
    frachtbrief: Mapped[str | None] = mapped_column(String(30), index=True)
    kunde: Mapped[str | None] = mapped_column(String(30))
    cont_typ: Mapped[str | None] = mapped_column(String(10))
    soll_gestellung: Mapped[datetime | None] = mapped_column(DateTime)
    soll_abzug: Mapped[datetime | None] = mapped_column(DateTime)
    kdb_nr: Mapped[str | None] = mapped_column(String(40))
    gewicht_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 1))
    entfallen: Mapped[bool] = mapped_column(Boolean, default=False)
    # Handeinträge
    wab: Mapped[str | None] = mapped_column(String(20), index=True)
    ccc: Mapped[str | None] = mapped_column(String(20))
    bemerkung: Mapped[str | None] = mapped_column(Text)

    abschnitt: Mapped[Abschnitt] = relationship(back_populates="auftraege")


class Aenderung(Base):
    """Protokoll: wer hat wann welchen Wert geändert (Hand, Import, Frachtbrief ...)."""
    __tablename__ = "aenderung"
    id: Mapped[int] = mapped_column(primary_key=True)
    zeitpunkt: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    benutzer: Mapped[str | None] = mapped_column(String(60))
    quelle: Mapped[str] = mapped_column(String(20))  # hand | import | frachtbrief | hofzettel
    objekt: Mapped[str] = mapped_column(String(30))  # tour | abschnitt | transportauftrag
    objekt_id: Mapped[int] = mapped_column(Integer, index=True)
    tour_id: Mapped[int | None] = mapped_column(Integer, index=True)
    feld: Mapped[str] = mapped_column(String(40))
    alt: Mapped[str | None] = mapped_column(Text)
    neu: Mapped[str | None] = mapped_column(Text)


class Importlauf(Base):
    __tablename__ = "importlauf"
    id: Mapped[int] = mapped_column(primary_key=True)
    zeitpunkt: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    benutzer: Mapped[str | None] = mapped_column(String(60))
    dateiname: Mapped[str] = mapped_column(String(200))
    exportstand: Mapped[datetime | None] = mapped_column(DateTime)
    neu: Mapped[int] = mapped_column(Integer, default=0)
    aktualisiert: Mapped[int] = mapped_column(Integer, default=0)
    uebersprungen: Mapped[int] = mapped_column(Integer, default=0)
    hinweise: Mapped[str | None] = mapped_column(Text)
