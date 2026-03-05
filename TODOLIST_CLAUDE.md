# TODOLIST CLAUDE - Projet Visible Rice VR

## Date: 31 janvier 2026

---

## 🔴 PROBLÈME EN COURS

### Visualisation PyVista - Composantes déconnectées

**Symptôme:** 
À la visualisation PyVista, l'objet généré est constitué de plein de composantes déconnectées qui semblent former une grille régulière.

**Hypothèses possibles:**
1. **Facteur d'échelle** - Mauvaise interprétation du spacing VTK
2. **Mauvaise interprétation des dimensions** - Ordre des axes (X,Y,Z) incorrect entre NumPy et VTK
3. **Indexation du volume** - Problème de transposition ou d'ordre des données
4. **Isosurface sur du bruit** - Le bruit ajouté crée des îlots isolés

**À investiguer:**
- [ ] Vérifier l'ordre des axes dans `create_synthetic_saturn_volume()`
- [ ] Vérifier la conversion NumPy → VTK (flatten order, transpose)
- [ ] Vérifier le spacing appliqué au volume
- [ ] Réduire ou supprimer le bruit pour voir si ça aide
- [ ] Visualiser le volume directement (pas le mesh) pour diagnostiquer

---

## ✅ COMPLÉTÉ

### Structure du projet (30 jan 2026)
- [x] Dossiers mesh_pipeline/, unity_viewer/, data/
- [x] README.md, .gitignore
- [x] pyproject.toml, Makefile

### Pipeline Python (30 jan 2026)
- [x] config.py - Loader YAML avec validation
- [x] volume_loader.py - Lecture MHA, NIfTI, TIFF
- [x] mesh_processing.py - Isosurface, décimation, lissage
- [x] mesh_export.py - Export OBJ/PLY
- [x] export_meshes.py - Script CLI principal
- [x] qc_mesh.py - Contrôle qualité
- [x] convert_to_glb.py - Script Blender

### Tests (30 jan 2026)
- [x] Test avec données synthétiques "riz" - OK
- [x] Test avec données synthétiques "Double Saturne" - PROBLÈME DÉTECTÉ

---

## 📋 À FAIRE (après résolution du bug)

### Pipeline
- [ ] Ajouter option `largest_component_only` pour nettoyer
- [ ] Multi-LOD export
- [ ] Batch processing

### Unity
- [ ] Scripts C# viewer Quest
- [ ] Import GLB
- [ ] Interactions VR

---

## 📝 NOTES

Le QC avait déjà signalé "Many components" (1742 pour spheroids, etc.) 
ce qui confirme le problème de fragmentation.
