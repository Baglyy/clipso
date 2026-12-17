"""Fenêtre d'aide : comment s'organise Clipso et les raccourcis clavier."""

from PyQt6.QtWidgets import QMessageBox, QWidget

HELP_TEXT = """
<h3>Clipso en bref</h3>
<p><b>Médias</b> : importez vos vidéos, sons et images, puis glissez-les sur la timeline (ou double-cliquez).</p>
<p><b>Filtres et Flou</b> (à droite) retouchent <b>un clip</b>.<br>
<b>Effets</b> (bibliothèque à gauche) s'appliquent à <b>tout le montage</b> pendant un moment.</p>
<p><b>Images et textes</b> : cliquez dessus dans l'aperçu, tirez le cadre pour les déplacer
et un coin pour changer leur taille.</p>
<p><b>Fondu enchaîné</b> : posez le deuxième clip sur la piste du dessus, par-dessus la fin du premier,
puis réglez son fondu d'entrée dans l'onglet Filtres.</p>
<p><b>Keyframes</b> : les losanges verts sur les vidéos montrent les changements de plan.
Cliquez dessus pour y amener la tête de lecture, puis coupez.</p>
<h3>Raccourcis</h3>
<table cellspacing="6">
<tr><td><b>Espace</b></td><td>Lecture / pause</td></tr>
<tr><td><b>C</b></td><td>Couper le clip à la tête de lecture</td></tr>
<tr><td><b>Suppr</b></td><td>Supprimer le clip ou la piste sélectionnés</td></tr>
<tr><td><b>Ctrl+Z</b></td><td>Annuler</td></tr>
<tr><td><b>Ctrl+Y</b> ou <b>Ctrl+Maj+Z</b></td><td>Rétablir</td></tr>
<tr><td><b>Ctrl+N</b> / <b>Ctrl+O</b></td><td>Nouveau projet / ouvrir</td></tr>
<tr><td><b>Ctrl+S</b> / <b>Ctrl+Maj+S</b></td><td>Enregistrer / enregistrer sous</td></tr>
<tr><td><b>Ctrl+E</b></td><td>Exporter</td></tr>
<tr><td><b>Ctrl++</b> / <b>Ctrl+-</b> / <b>Maj+Z</b></td><td>Zoom avant / arrière / ajuster la timeline</td></tr>
<tr><td><b>Échap</b></td><td>Quitter le plein écran</td></tr>
</table>
"""


def show_help(parent: QWidget):
    box = QMessageBox(parent)
    box.setWindowTitle("Aide de Clipso")
    box.setText(HELP_TEXT)
    box.exec()
