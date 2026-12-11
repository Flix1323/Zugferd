"""Zeilenbeträge, Steuer pro Satz, Summen (Decimal, ROUND_HALF_UP)."""
from decimal import Decimal, ROUND_HALF_UP
from zugferd.modell import Position, Kunde, Rechnung, Summen, RechnungsFehler, SteuerZeile


def zeilenbetrag(position: Position) -> Decimal:
    betrag = position.menge * position.preis
    betrag = betrag.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return betrag

def berechne(rechnung: Rechnung, kunde: Kunde) -> Summen:
    basis_pro_satz = {}
    for position in rechnung.positionen:
        satz = position.ust_satz
        basis_pro_satz[satz] = basis_pro_satz.get(satz, Decimal("0")) + zeilenbetrag(position)
        if kunde.steuerfall == "inland" and position.ust_satz == 0:
            raise RechnungsFehler(
                f"„{position.bezeichnung}“ hat 0 % USt. Das ist nur bei Kunden mit Steuerfall "
                f"„Ausland, nicht steuerbar“ erlaubt – {kunde.name} ist als Inland eingestellt. "
                f"Bitte Steuersatz in der Excel oder Steuerfall beim Kunden prüfen."
            )
        if kunde.steuerfall == "ausland_nicht_steuerbar" and position.ust_satz != 0:
            raise RechnungsFehler(
                f"„{position.bezeichnung}“ hat {position.ust_satz} % USt, aber {kunde.name} ist als "
                f"„Ausland, nicht steuerbar“ eingestellt – dort muss 0 % stehen. "
                f"Bitte Steuersatz in der Excel oder Steuerfall beim Kunden prüfen."
            )
    netto = sum(basis_pro_satz.values(), Decimal("0"))
    if netto < 0:
        raise RechnungsFehler("Die Rechnungssumme ist negativ – Gutschriften werden nicht unterstützt.")
    if kunde.steuerfall == "ausland_nicht_steuerbar":
        steuerzeilen = [SteuerZeile("O", None, netto, Decimal("0.00"))]
    else:
        steuerzeilen = []
        for satz, basis in sorted(basis_pro_satz.items()):
            steuer = (basis * satz / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            steuerzeilen.append(SteuerZeile("S", satz, basis, steuer))
    steuer_gesamt = sum((z.steuer for z in steuerzeilen), Decimal("0"))
    brutto = netto + steuer_gesamt
    return Summen(netto, steuer_gesamt, brutto, steuerzeilen)