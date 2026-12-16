"""Écrire à la carte : file d'envoi, sorties SIOC, afficheurs, voyants du MCP."""

from ...hw import mastercard
from ...langues import tr


class Sorties:
    # ------------------------------------------------------------------ sorties
    def _allow_outputs(self, on):
        for c in self.out_cells + [self.all_on, self.all_off] + self.disp_btns:
            c.setEnabled(on)

    def _write(self, *trames):
        """Trames à écrire, dans l'ordre et espacées de WRITE_GAP (sans figer l'interface) ;
        une écriture ratée est signalée par _erreur."""
        self.envoi.envoyer(*trames)

    def _send_mcp_displays(self):
        try:
            for name, field in self.mcp_fields.items():
                text = field.text().strip()
                value = int(text) if text.lstrip("-").isdigit() else (text or None)
                self.mcp_out.set_display(name, value)
        except ValueError as e:
            self._log(tr("afficheur : {erreur}").format(erreur=e))
            return
        self._write(*self.mcp_out.display_frames())
        self._log(tr("MCP afficheurs : {valeurs}").format(valeurs="  ".join(
            f"{n}={f.text() or '-'}" for n, f in self.mcp_fields.items())))

    def _toggle_mcp_led(self, name, on):
        self.mcp_out.set_led(name, on)
        self._write(self.mcp_out.led_frame())
        self._log(tr("MCP voyant {nom} -> {etat}").format(
            nom=name, etat=tr("allumé") if on else tr("éteint")))

    def _all_mcp_leds(self, on):
        for name, b in self.mcp_leds.items():
            b.blockSignals(True)
            b.setChecked(on)
            b.blockSignals(False)
            self.mcp_out.set_led(name, on)
        self._write(self.mcp_out.led_frame())
        self._log(tr("MCP : toutes les LED allumées") if on
                  else tr("MCP : toutes les LED éteintes"))

    def _send_digits(self, digits, what):
        self._write(*mastercard.display_reports(digits, ndisplays=self.detected.type.displays))
        self._log(tr("afficheurs : {quoi}").format(quoi=what))

    def _set_all(self, on, quiet=False):
        """Met toutes les sorties de la carte à 1 (on) ou à 0, un rapport par segment."""
        for c in self.out_cells:
            c.on = on
            c.refresh()
        rapports = self.sorties.tout([c.number for c in self.out_cells], on)
        self._write(*(rapport for _seg, rapport in rapports))
        if not quiet:
            self._log(tr("toutes les sorties -> {etat}  (segments {segments})").format(
                etat=int(on), segments=[s for s, _ in rapports]))

    def _toggle_output(self, cell):
        turn_on = not cell.on
        if self.single.isChecked():
            self._set_all(False, quiet=True)   # repart de tout éteint
        cell.on = turn_on
        seg, bits, rapport = self.sorties.changer(cell.number, cell.on)
        self._write(rapport)
        cell.refresh()
        self._log(tr("sortie {n} -> {etat}  (segment {seg} = {bits:08b})").format(
            n=cell.number, etat=int(cell.on), seg=seg, bits=bits))
