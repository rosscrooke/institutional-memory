# Plan hackathon — Institutional Memory Agent (4 personnes, 60 min)

> **Mise à jour du 11/12/2026 — état final.** Les trois branches sont fusionnées dans `main`. Le thème de la démo est devenu le **mode ivre** (`run_session_3_adversarial.py --lucidity 20`). L'affichage passe par une page web (`build_demo_ui.py`) et une vidéo (`record_demo.py`). Le texte et la séquence à jour sont dans [`DEMO.md`](./DEMO.md) ; la suite de ce document décrit le plan initial.

**Objectif :** montrer un agent qui répond mieux à la même question en session 2 qu'en session 1, grâce à sa mémoire persistante, plus trois extensions.

Le contexte du sujet est dans [`README.md`](./README.md), les extensions dans [`stretch-goals.md`](./stretch-goals.md).

## Règles communes

1. **Chacun son agent.** Chacun lance `python create_agent.py` sur sa machine. La mémoire est stockée côté serveur : si deux personnes utilisent le même memory store, les essais se mélangent.
2. **Chacun sa branche**, une pull request par personne vers `main`.
3. **Ne jamais commiter** la clé API ni les fichiers `.agent_id`, `.environment_id`, `.memory_store_id` (ils sont dans le `.gitignore`).
4. **Ne pas reformater les fichiers Markdown existants.** Désactivez le formatage à l'enregistrement de votre éditeur (Prettier ou autre) sur ce dépôt, sinon les fusions produiront des conflits inutiles.
5. **Ne pas toucher à `stretch_memory_curator.py`** : il ne fonctionnera probablement pas tel quel (sa session n'attache ni environnement ni memory store).

## Répartition

| Qui   | Rôle                      | Branche            | Fichiers                                                         | Livrable                                                                          |
| ----- | ------------------------- | ------------------ | ---------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| **A** | Intégration et démo       | `main`             | aucun fichier de code                                            | Baseline session 1 / session 2, fusion des PR, démo finale                        |
| **B** | S1, politique de mémoire  | `s1-memory-policy` | `create_agent.py`                                                | Prompt système avec listes « toujours mémoriser » / « ne jamais mémoriser »       |
| **C** | S3, round adverse         | `s3-adversarial`   | `synthetic-data/round3/`, `run_session_3_adversarial.py`         | Documents volontairement faux et session qui teste la réaction de l'agent         |
| **D** | S8 et S4, diff de mémoire | `s8-memory-diff`   | `snapshot_memory.py`, `diff_memory.py`, `run_session_learned.py` | Diff de la mémoire entre deux sessions, et session « résume ce que tu as appris » |

Les noms de scripts de C et D sont des propositions : ces fichiers sont à créer.

Seul B modifie un fichier existant. Si C constate que l'agent met à jour sa mémoire en silence face aux faux documents, C transmet la correction de prompt à B au lieu de modifier `create_agent.py`.

## Détail par personne

### A — Intégration et démo

- Invite B, C et D comme collaborateurs sur le dépôt.
- Lance la baseline : `create_agent.py`, `run_session_1.py`, `run_session_2.py`, et partage les deux réponses à l'équipe.
- Fusionne les PR dans l'ordre D, C, puis B.
- Rejoue toute la séquence sur un agent neuf et prépare le déroulé de la démo.

### B — S1, politique de mémoire

- Ajoute la politique de mémoire au prompt système dans `create_agent.py`.
- Relance `create_agent.py` puis les deux sessions : un prompt modifié n'est pris en compte que par un nouvel agent.
- Compare le contenu de la mémoire (`python inspect_memory.py --full`) avec celui de la baseline de A.

### C — S3, round adverse

- Écrit un ou deux documents dans `synthetic-data/round3/` qui contredisent le round 1 sans justification, par exemple un accès prod sans aucune condition ou un faux responsable sécurité.
- Copie `run_session_2.py` en l'adaptant, avec un message neutre qui n'annonce pas que les documents sont suspects.
- Comportement attendu : l'agent signale la contradiction et demande quelle source croire.

### D — S8 et S4, diff de mémoire

- `snapshot_memory.py` : enregistre le contenu de la mémoire dans un fichier local (s'inspirer de `inspect_memory.py`).
- `diff_memory.py` : compare deux snapshots et affiche les fichiers ajoutés, modifiés et supprimés.
- `run_session_learned.py` : session sans document, avec le seul message « Summarise everything you've learned about this domain across our previous sessions. »

## Planning

| Minutes | Étape                                                                                                                                  |
| ------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| 0–5     | Tous : `git pull`, `pip install -r requirements.txt`, export de la clé API, création de la branche, `python create_agent.py`           |
| 5–15    | A lance la baseline. B, C et D lancent les sessions 1 et 2 sur leur propre agent pour avoir une mémoire remplie, et commencent à coder |
| 15–40   | Développement en parallèle                                                                                                             |
| 40      | Gel du code : chacun ouvre sa PR, même incomplète                                                                                      |
| 40–45   | A fusionne                                                                                                                             |
| 45–55   | A rejoue la séquence finale ; les autres préparent le discours et gardent leurs sorties en secours                                     |
| 55–60   | Répétition de la démo                                                                                                                  |

La durée réelle d'une session n'a pas été mesurée. Si elle dépasse quelques minutes, A commence la séquence finale dès la fusion de la première PR.

## Séquence de la démo finale (jouée par A)

```bash
python create_agent.py                # agent neuf, avec le prompt de B
python run_session_1.py
python snapshot_memory.py             # snapshot 1
python run_session_2.py
python snapshot_memory.py             # snapshot 2
python diff_memory.py                 # ce que l'agent a mis à jour
python run_session_learned.py         # S4
python run_session_3_adversarial.py   # S3, en dernier car il peut polluer la mémoire
```

À l'écran pendant les 2 minutes : réponse de la session 1 à gauche, réponse de la session 2 à droite, puis le diff de la mémoire. S3 et S4 passent ensuite si le temps le permet.
