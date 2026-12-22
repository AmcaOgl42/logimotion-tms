"""Stammdaten, die mehrere Module brauchen: Kostenstellen („Felder“), Fahrzeuge, Tankkarten, Fahrer."""
from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base
from .models import Zeitstempel


class Kostenstelle(Zeitstempel, Base):
    """In der Oberfläche „Feld“: LKW 1, LKW 2, ... oder LM (Firma)."""
    __tablename__ = "kostenstelle"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(20), unique=True)
    kuerzel: Mapped[str] = mapped_column(String(3), unique=True)  # Taste bei der Erfassung: 1, 2, 3, L
    art: Mapped[str] = mapped_column(String(10), default="lkw")  # lkw | firma
    sortierung: Mapped[int] = mapped_column(Integer, default=0)
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)


class Fahrzeug(Zeitstempel, Base):
    __tablename__ = "fahrzeug"
    id: Mapped[int] = mapped_column(primary_key=True)
    kennzeichen: Mapped[str] = mapped_column(String(20), unique=True)
    art: Mapped[str] = mapped_column(String(20), default="LKW")  # LKW | Lafette | Firmenwagen
    id_karte: Mapped[str | None] = mapped_column(String(20), index=True)  # DHL ID-Karte, Blattname im Tourenplan
    kostenstelle_id: Mapped[int] = mapped_column(ForeignKey("kostenstelle.id"))
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    kostenstelle: Mapped[Kostenstelle] = relationship(lazy="joined")


class Tankkarte(Zeitstempel, Base):
    __tablename__ = "tankkarte"
    id: Mapped[int] = mapped_column(primary_key=True)
    nummer: Mapped[str] = mapped_column(String(30), unique=True)
    fahrzeug_id: Mapped[int] = mapped_column(ForeignKey("fahrzeug.id"))
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    fahrzeug: Mapped[Fahrzeug] = relationship(lazy="joined")


class Fahrer(Zeitstempel, Base):
    __tablename__ = "fahrer"
    id: Mapped[int] = mapped_column(primary_key=True)
    personalnr: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    kostenstelle_id: Mapped[int] = mapped_column(ForeignKey("kostenstelle.id"))
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    kostenstelle: Mapped[Kostenstelle] = relationship(lazy="joined")
