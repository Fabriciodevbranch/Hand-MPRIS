🌐 **Langues :** [English](../../../CONTRIBUTING.md) · [Português (BR)](../pt-br/CONTRIBUTING.md) · [Español](../es/CONTRIBUTING.md) · [Deutsch](../de/CONTRIBUTING.md) · **Français** · [日本語](../ja/CONTRIBUTING.md) · [中文](../zh/CONTRIBUTING.md) · [Русский](../ru/CONTRIBUTING.md)

# Contribuer à Hand MPRIS

Merci d'envisager de contribuer à **Hand MPRIS** ! Les rapports de bogues, améliorations du ressenti gestuel, idées de thèmes, backends pour Windows/macOS et pull requests sont tous les bienvenus.

## Environnement de développement

### Linux
```bash
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[dev]"
```

### Windows (PowerShell)
```powershell
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python -m venv .venv
.\.venv\Scripts\pip install --upgrade pip
.\.venv\Scripts\pip install -e ".[dev]"
```

> Le modèle MediaPipe `hand_landmarker.task` est téléchargé automatiquement au premier lancement s'il n'est pas déjà présent dans `assets/`.

## Exécution des tests

```bash
# Suite complète de tests
.venv/bin/pytest -v           # Linux
.\.venv\Scripts\pytest -v     # Windows

# Vérification rapide de la syntaxe bytecode
.venv/bin/python -m compileall -q src
```

## Consignes de contribution

1. **Créez votre branche depuis `master`** : Utilisez un nom de branche explicite (par ex. `fix/mouse-smoothing` ou `feat/macos-media`).
2. **Gardez la logique centrale testable hors ligne** : Les machines à états gestuelles, l'analyseur d'intentions vocales, les résolveurs et les adaptateurs de plateforme doivent rester facilement testables unitairement sans nécessiter de webcam physique ni d'accès réseau actif.
3. **Préservez la compatibilité multiplateforme** : Protégez les imports spécifiques à un OS (`dbus_next`, `evdev`, `fcntl`, `pycaw`, `winrt`) afin que le paquet s'importe proprement sous Linux comme sous Windows.
4. **Mettez à jour la documentation lorsque le comportement change** : Maintenez `README.md` et `docs/architecture.drawio` à jour lorsque vous ajoutez des modes, des gestes ou des paramètres.
5. **Ouvrez une Pull Request vers `master`** : Assurez-vous que la CI GitHub Actions passe avec succès sur `ubuntu-latest` et `windows-latest`.

## Idées et feuille de route
- **Prise en charge macOS** (CoreAudio, lecture média, souris virtuelle, découverte caméra AVFoundation)
- Nouveaux thèmes confortables et améliorations d'accessibilité
- Affinage de la précision gestuelle dans des conditions d'éclairage et avec des webcams variées
