from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...core.models import Abschnitt, Zeitstempel
from ...db import Base


class Beleg(Zeitstempel, Base):
    """Ein ausgelesener Frachtbrief oder Hof-Zettel."""
    __tablename__ = "beleg"
    id: Mapped[int] = mapped_column(primary_key=True)
    art: Mapped[str] = mapped_column(String(20))  # frachtbrief | hofzettel
    belegnummer: Mapped[str | None] = mapped_column(String(40), index=True)
    foto: Mapped[str | None] = mapped_column(String(200))
    tour_nummer: Mapped[str | None] = mapped_column(String(32), index=True)
    auftraege: Mapped[str | None] = mapped_column(String(200))  # Feld 12, durch ; getrennt
    wabs: Mapped[str | None] = mapped_column(String(200))       # durch ; getrennt
    ort: Mapped[str | None] = mapped_column(String(80))          # Hof-Zettel: Standort
    aktion: Mapped[str | None] = mapped_column(String(10))       # Hof-Zettel: holen | bringen
    fahrer: Mapped[str | None] = mapped_column(String(80))
    kennzeichen: Mapped[str | None] = mapped_column(String(20))
    abfahrt: Mapped[datetime | None] = mapped_column(DateTime)
    ankunft: Mapped[datetime | None] = mapped_column(DateTime)
    unsicher: Mapped[str | None] = mapped_column(Text)            # was beim Lesen unsicher war
    hochgeladen_von: Mapped[str | None] = mapped_column(String(60))
    importdatei: Mapped[str | None] = mapped_column(String(200))
    vorschlaege: Mapped[list["Vorschlag"]] = relationship(back_populates="beleg", cascade="all, delete-orphan")


class Vorschlag(Base):
    """Ein Wert aus einem Beleg, der in ein Ist-Feld eines Abschnitts soll."""
    __tablename__ = "vorschlag"
    id: Mapped[int] = mapped_column(primary_key=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    beleg_id: Mapped[int] = mapped_column(ForeignKey("beleg.id", ondelete="CASCADE"), index=True)
    abschnitt_id: Mapped[int | None] = mapped_column(ForeignKey("abschnitt.id", ondelete="CASCADE"), index=True)
    feld: Mapped[str] = mapped_column(String(20))  # abfahrt_ist | ankunft_ist | wab
    wert: Mapped[str] = mapped_column(String(40))
    # offen | uebernommen | verworfen | ersetzt
    status: Mapped[str] = mapped_column(String(20), default="offen", index=True)
    ampel: Mapped[str] = mapped_column(String(10), default="gruen")  # gruen | gelb | rot
    pruefung: Mapped[str | None] = mapped_column(Text)  # Hinweise der Plausibilitätsprüfung
    bearbeitet_von: Mapped[str | None] = mapped_column(String(60))
    bearbeitet_am: Mapped[datetime | None] = mapped_column(DateTime)

    beleg: Mapped[Beleg] = relationship(back_populates="vorschlaege")
    abschnitt: Mapped[Abschnitt | None] = relationship()
