# 📑 CAHIER DES CHARGES : REAL UI (Spécification v2)

## 1. Vision & Positionnement

**Real UI** est un framework web **multi-utilisateurs**, **zéro-dépendance frontend** (aucun Node.js, aucun NPM, aucun CDN) et **agnostique du langage backend** par conception. Il permet de bâtir des applications web réactives — ainsi que des applications desktop légères sur **Windows, macOS et Linux** — en décrivant l'interface dans des fichiers déclaratifs `.realui` séparés de la logique serveur.

La **Version 1.0** est livrée avec une implémentation de référence complète en **Python pur** (`realui-python`), adossée à une spécification neutre et un protocole JSON standardisé afin de permettre le portage ultérieur vers d'autres langages (Go, PHP, Node.js, Rust) sans réécrire le moteur client.

## 2. Principes Directeurs

* **Séparation stricte UI / Logique :** L'interface, sa mise en page et ses styles réutilisables vivent dans des fichiers `.realui` ; la logique métier et les données vivent dans le code backend (`.py` en v1).
* **Multi-utilisateurs natif :** Chaque connexion client dispose d'une session strictement isolée côté serveur, tout en permettant la diffusion temps réel (`broadcast`) quand l'application l'exige.
* **Outillage 100 % local-first :** Toutes les ressources (moteur client `realui.js`, feuilles de style de base, police Inter, icônes SVG Lucide) sont embarquées dans le package. Aucune connexion Internet ni chaîne de build JavaScript n'est requise pour développer ou déployer.
* **Sécurité par défaut :** Échappement HTML automatique (protection XSS) sur toutes les données injectées, et exposition stricte des actions serveur uniquement via déclaration explicite (`@ui.action`).
* **Indépendance vis-à-vis des frameworks :** Exécutable en serveur autonome (`realui run`) ou montable dans un backend ASGI existant (FastAPI, Starlette, Django ASGI).
* **Universalité & Portabilité :** Code et syntaxe en anglais, documentation et messages d'erreur bilingues (français / anglais), avec une suite de tests de conformité neutre pour garantir la compatibilité entre futurs langages.



---

## 3. Architecture Globale (3 Couches Découplées)

Pour garantir la compatibilité multi-langages dès le premier jour tout en gardant un développement rapide et maîtrisable en Python, le projet sépare le **contrat** de son **implémentation** :

| Couche | Rôle | Dépendance langage |
| --- | --- | --- |
| **1. Spécification `.realui**` | Grammaire officielle (écrans, composants, styles réutilisables, boucles `for`, conditions `if`) | Neutre |
| **2. Protocole Real UI** | Format JSON standardisé sur WebSocket (événements client → serveur, patchs DOM serveur → client) | Neutre |
| **3. Runtime Client (`realui.js`)** | Script léger unique embarqué : écoute les événements, applique les patchs, gère la reconnexion et le dev overlay | JavaScript pur (invariable) |
| **4. SDK Serveur (`realui-python`)** | Parseur, compilateur HTML/CSS, serveur ASGI multi-sessions, Hot Reload et pont Desktop natif | Python pur (v1) |

---

## 4. Arborescence Standard du Projet

Le dépôt adopte la structure Python standard (`src layout`) enrichie des dossiers de spécification et de tests de conformité neutres :

```text
RealUI/
├── README.md
├── pyproject.toml
├── spec/                        <-- Contrats neutres (indépendants de Python)
│   ├── grammar.md               <-- Spécification de la syntaxe .realui
│   └── protocol.md              <-- Spécification des messages JSON WebSocket
├── tests/
│   ├── unit/                    <-- Tests unitaires Python
│   └── conformance/             <-- Cas de test neutres (.realui -> HTML / JSON)
├── examples/
│   ├── app.realui               <-- Exemple d'interface
│   └── main.py                  <-- Exemple de logique Python
└── src/
    └── realui/                  <-- Cœur du SDK Python
        ├── __init__.py          <-- API publique (ui, Session, action)
        ├── api.py               <-- Enregistrement des écrans, actions et broadcast
        ├── session.py           <-- Isolation d'état et mises à jour par utilisateur
        ├── parser.py            <-- Analyse lexicale et AST des fichiers .realui
        ├── styles.py            <-- Moteur de thèmes et styles réutilisables (@apply)
        ├── compiler.py          <-- Compilation AST -> HTML sécurisé + CSS optimisé
        ├── server.py            <-- Serveur ASGI (HTTP + WebSocket multi-sessions)
        ├── reloader.py          <-- Hot Reload à deux vitesses (watchfiles)
        ├── desktop.py           <-- Fenêtre native OS (Windows / macOS / Linux)
        ├── cli.py               <-- Interface ligne de commande (run, build)
        └── static/              <-- Ressources locales embarquées
            ├── base.css         <-- Design system de base et variables de thème
            ├── realui.js        <-- Moteur client universel + dev overlay
            ├── inter.woff2      <-- Police embarquée
            └── icons.svg        <-- Sprite d'icônes SVG (Lucide)
```[cite: 1]

---

## 5. Contrat Technique & Exemples de Référence

### A. Le fichier d'interface `app.realui`
La syntaxe repose sur des composants sémantiques, des blocs `style` réutilisables (inspirés de `@apply`) pour éviter la répétition de CSS brut, ainsi que des directives de rendu dynamique (`@if`, `@for`) :

```realui
theme {
  primary: "#2563EB"
  surface: "#FFFFFF"
  radius: "md"
  mode: "auto"
}

style panel {
  padding: "lg"
  background: "surface"
  border: true
  shadow: "sm"
  rounded: "lg"
}

screen home {
  header padding="md" shadow="sm" align="between" {
    title "Tableau de bord" size="xl" weight="bold"
    icon "user" size=24
  }

  body layout="column" gap=4 padding="lg" {
    card apply="panel" {
      text "Bienvenue" id="welcome_text" size="lg"
      input id="user_name" placeholder="Votre nom..."
      button "Valider" action="handle_valider" variant="primary"
    }

    card apply="panel" {
      title "Activité récente" size="md"
      @for item in notifications {
        row align="between" padding="sm" {
          text "{item.message}"
          badge "{item.status}" variant="{item.level}"
        }
      }
      @if empty(notifications) {
        text "Aucune notification pour le moment." tone="muted"
      }
    }
  }
}

```

### B. Le fichier Python `main.py`

Chaque action est explicitement autorisée via `@ui.action` et reçoit un objet `session` strictement isolé pour l'utilisateur courant :

```python
from realui import ui, Session

ui.load("app.realui")

@ui.action
async def handle_valider(session: Session):
    nom = await session.get_value("user_name")
    if nom:
        await session.update("welcome_text", text=f"Bonjour {nom} !")
    else:
        await session.update("welcome_text", text="Veuillez entrer un nom.")

# Lancement autonome en développement (ou montage dans une app ASGI via ui.asgi_app)
if __name__ == "__main__":
    ui.run(reload=True)

```

### C. Le Protocole WebSocket (JSON neutre)

Le navigateur ne connaît jamais Python ; il échange uniquement des messages normalisés avec le serveur :

* **Client → Serveur (événement utilisateur) :**

```json
{ "type": "event", "event": "click", "action": "handle_valider", "target": "btn_1", "payload": {} }

```

* **Serveur → Client (mise à jour ciblée du DOM) :**

```json
{ "type": "patch", "target": "welcome_text", "op": "set_text", "value": "Bonjour Ulrich !" }

```

---

## 6. Design System & Gestion des Styles

Plutôt que d'enfermer les développeurs dans une liste figée de classes utilitaires, Real UI combine trois mécanismes compilés localement sans Node ni NPM :

* **Props sémantiques natives :** Mise en page et apparence lisibles directement sur les composants (`layout`, `gap`, `padding`, `align`, `variant`, `size`, `tone`).
* **Blocs `style` + attribut `apply` :** Définition centralisée de styles composés et réutilisables (façon `@apply`), traduits en classes CSS propres et dédupliquées à la compilation.
* **Thématisation embarquée :** Variables CSS générées depuis le bloc `theme` (couleurs de marque, rayon d'arrondi, typographie Inter, bascule clair/sombre automatique ou pilotée par session) et jeu d'icônes Lucide en sprite SVG local.



---

## 7. Expérience Développeur (DX), Hot Reload & CLI

### Rechargement automatique à deux vitesses

La surveillance des fichiers via `watchfiles` distingue la nature de chaque modification pour maximiser la vitesse d'itération :

* **Modification d'un fichier `.realui` :** Recompilation à la volée et envoi d'un patch WebSocket instantané vers tous les onglets ouverts. L'interface se met à jour en quelques millisecondes **sans redémarrer Python ni perdre l'état de la session**.
* **Modification d'un fichier `.py` :** Redémarrage propre du worker Python. Le runtime `realui.js` détecte la coupure, se reconnecte automatiquement dès que le serveur répond et rafraîchit la vue.
* **Indicateur visuel & Overlay d'erreurs (Mode Dev) :** Un badge discret affiche l'état de connexion (*Connecté / Rechargement…*). En cas d'erreur de syntaxe `.realui` ou d'exception Python, un panneau lisible indique le fichier, le numéro de ligne et la cause directement dans la page, puis disparaît automatiquement dès la correction sauvegardée.

### Interface Ligne de Commande (CLI)

| Commande | Rôle | Hot Reload |
| --- | --- | --- |
| `realui run` | Lance l'application web en mode développement et ouvre le navigateur | Activé par défaut |
| `realui run --desktop` | Lance l'application dans une fenêtre native (Windows, macOS, Linux) | Activé en mode dev |
| `realui run --prod` | Démarre le serveur multi-utilisateurs optimisé pour la production | Désactivé |
| `realui build` | Pré-compile les fichiers `.realui`, purge et minifie le CSS/JS dans `dist/` | Non applicable |

---

## 8. Mode Desktop Multiplateforme (Windows, macOS, Linux)

Pour offrir une expérience desktop légère sans reproduire la lourdeur d'Electron (qui embarque un navigateur Chromium complet), Real UI s'appuie sur le moteur WebView déjà présent sur chaque système d'exploitation :

* **Architecture :** Le serveur Real UI démarre localement sur un port éphémère (`127.0.0.1`) avec un jeton de sécurité unique, puis s'affiche dans une fenêtre native pilotée par un pont Python léger (type `pywebview`).
* **Compatibilité native ciblée :**
* **Windows :** Microsoft Edge WebView2
* **macOS :** Apple WKWebView
* **Linux :** WebKitGTK


* **Paramètres de fenêtre configurables :** Titre, largeur/hauteur initiales, taille minimale, icône d'application, plein écran et fermeture propre du serveur Python à la fermeture de la fenêtre.
* **Même code source :** Aucune modification du fichier `.realui` ni de la logique métier n'est nécessaire pour passer du mode web multi-utilisateurs au mode fenêtre desktop.

---

## 9. Roadmap Officielle

La progression s'organise en jalons internes menant directement à la publication stable de la **Version 1.0**, suivie des évolutions majeures en **Version 2.0**.

### Phase 0 : Fondations (Acquis / À aligner)

* Réservation du package sur PyPI (`realui` ou `realui-framework`)
* Initialisation du dépôt Git/GitHub, du `README.md` et du `pyproject.toml`
* Finalisation de la présente spécification v2 et des contrats `spec/grammar.md` + `spec/protocol.md`



### Phase 1 : Parseur, Design System & Compilateur HTML

* Implémenter `parser.py` : lecture de la syntaxe `.realui` en arbre syntaxique (AST) avec localisation précise des erreurs (fichier, ligne, colonne)
* Implémenter `styles.py` : gestion du bloc `theme`, des props sémantiques et des styles réutilisables (`style` / `apply`)
* Implémenter `compiler.py` : génération HTML sécurisée (échappement XSS automatique) et CSS embarqué
* *Validation :* `realui run` affiche une interface complète stylée à partir de `app.realui`



### Phase 2 : Protocole WebSocket, Multi-Utilisateurs & Hot Reload

* Mettre en place `server.py` (ASGI / Starlette + Uvicorn) et `session.py` (isolation stricte par connexion)
* Implémenter `@ui.action`, `session.update()`, `session.show()`, `session.hide()` et `ui.broadcast()`
* Écrire le runtime client universel `realui.js` (écouteurs, application des patchs JSON, reconnexion automatique)
* Activer `reloader.py` (Hot Reload à deux vitesses + indicateur de statut et overlay d'erreurs)
* *Validation :* Deux navigateurs connectés simultanément interagissent de manière indépendante et voient les changements `.realui` sans perte de session



### Phase 3 : Rendu Dynamique, Formulaires & Navigation

* Ajouter le support des directives `@for`, `@if` et des composants réutilisables dans le parseur et le compilateur
* Implémenter `session.get_value()`, la validation des formulaires et les composants interactifs (`input`, `select`, `textarea`, `checkbox`, `table`, `modal`)
* Ajouter la navigation multi-écrans (`session.navigate("ecran")`) avec synchronisation de l'historique URL
* *Validation :* Une application métier CRUD complète fonctionne sans écrire de HTML, CSS ou JS



### Phase 4 : Mode Production, Montage ASGI & CLI

* Finaliser `cli.py` avec `realui run`, `realui run --prod` et `realui build` (pré-compilation des `.realui`, purge et minification des assets)
* Exposer `ui.asgi_app` pour permettre l'intégration de Real UI dans un projet FastAPI, Starlette ou Django ASGI existant
* Ajouter la gestion de la résilience réseau, des timeouts de session et de la charge concurrente

### Phase 5 : Fenêtre Desktop Multiplateforme (macOS, Linux, Windows)

* Implémenter `desktop.py` avec détection du WebView natif sur Windows (WebView2), macOS (WKWebView) et Linux (WebKitGTK)
* Ajouter le drapeau `realui run --desktop` ainsi que la configuration de fenêtre (`ui.window(title=..., width=..., height=...)`)
* Sécuriser la liaison locale (port aléatoire + jeton de session) et gérer l'arrêt propre du processus à la fermeture de la fenêtre
* *Validation :* Une même application s'exécute sans modification dans le navigateur et dans une fenêtre native sur les trois OS

### Phase 6 : Conformité, Documentation & Sortie **Version 1.0**

* Rédiger la suite de tests unitaires Python et la suite de tests de conformité neutre (`tests/conformance/`)
* Publier la documentation bilingue (FR/EN) et les guides de démarrage rapide
* Publier officiellement **Real UI v1.0** sur PyPI



### Horizon **Version 2.0** (Écosystème Multi-Langages & Distribution)

* Commande de packaging en exécutable autonome pour les applications desktop (`realui package`)
* Ouverture des SDKs officiels pour d'autres langages backend (Node.js/TypeScript, Go, PHP, Rust) validés contre la suite de conformité v1.0

---
