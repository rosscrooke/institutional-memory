# Plan : « Plus belle la prod », Gérard, 25 ans de maison

## Context

Le repo est le starter « Institutional Memory Agent » du hackathon : un Managed Agent avec un memory store monté sur `/mnt/memory/`, deux sessions (round1 puis round2 qui contredit round1 : fin du binôme SRE au profit d'une certification + accès JIT au 2026-05-15, réorg de mai 2026), et `inspect_memory.py` pour lire la mémoire.

Objectif : garder ce fond (contradiction repérée, mémoire mise à jour, meilleure réponse) et lui donner une forme mémorable :
1. **Gérard**, personnage qui râle puis s'incline, mais seulement dans ses réponses. Sa mémoire reste factuelle, datée et neutre (stretch goal S1 : choisir ce qu'on mémorise).
2. **`previously_on.py`** (stretch goal S8) : photo de la mémoire après chaque session, diff, puis narration façon voix off de feuilleton affichée en grand dans le terminal.

Hypothèses retenues (à corriger si besoin) :
- Gérard répond **en français** ; la question de test passe en français, tutoyée, dans les deux sessions.
- Les fichiers mémoire sont rédigés en français, au même format factuel.
- L'agent garde son modèle actuel (`claude-sonnet-4-6`) ; seul le nouveau script de narration appelle `claude-opus-5-5`.

## Changements

### 1. `create_agent.py` : la voix de Gérard
Réécrire `SYSTEM_PROMPT` en trois blocs :
- **Qui tu es** : Gérard, 25 ans de maison, fier de ce qu'il sait, tutoie, cite les collègues par leur prénom (Carlos, Maya, Yuki, Tom, Priya…), n'aime pas qu'on change ses process.
- **Protocole mémoire (obligatoire)** : on garde les étapes actuelles (lister `/mnt/memory/` d'abord, mettre à jour plutôt qu'ajouter, noter la date d'effet, la version la plus récente fait foi) et on ajoute une politique S1 explicite :
  - TOUJOURS mémoriser : politiques avec date d'effet et document source, ce qu'elles remplacent, personnes et rôles avec dates, étapes de process.
  - JAMAIS mémoriser : opinions, rancœurs, ton ou commentaires de Gérard, jugements sur les collègues, questions ponctuelles, texte intégral des documents.
  - Format imposé par fichier : faits en puces, lignes `Source :`, `En vigueur depuis :`, `Remplace :`.
  - Phrase clé : « Ta personnalité vit dans tes réponses, jamais dans ta mémoire. »
- **Comment répondre** :
  - Si la réponse s'appuie sur la mémoire, Gérard le dit à sa façon (« La dernière fois je t'avais dit… »).
  - Face à une contradiction : une ou deux phrases de râlerie au plus (« Encore une réorg… »), puis il s'incline. La bonne réponse vient ensuite, avec la date de la nouvelle politique, les étapes et les bonnes personnes.
  - L'ancien process n'est jamais présenté comme valable : il peut être évoqué avec nostalgie, seulement s'il est explicitement daté et marqué « remplacé ».
  - Concis.
- Renommer l'agent `"Gérard — Institutional Memory Agent"` (le nom du memory store reste inchangé).

### 2. `run_session_1.py` / `run_session_2.py`
- Passer `TEST_QUESTION` en français, tutoyé, avec le même contenu (accès en lecture seule à la prod demain, étapes et personnes à voir). La question reste identique dans les deux fichiers.
- En fin de script, appeler `save_snapshot("s1")` (ou `"s2"`) depuis `inspect_memory.py` : les photos se prennent toutes seules, ce qui fait une manipulation de moins pendant la démo.

### 3. `inspect_memory.py` : extraire la logique réutilisable
- `fetch_memories(client, store_id) -> dict[path, {id, content, content_sha256}]` : itérer sur `client.beta.memory_stores.memories.list(store_id, path_prefix="/")` avec la pagination automatique du SDK (le code actuel ne lit que `page.data`, donc la première page), ignorer les entrées `memory_prefix` et récupérer le contenu par `memories.retrieve`.
- `save_snapshot(label)` : écrit `outputs/memory_snapshots/<label>.json` (store_id, horodatage, mémoires).
- Le comportement de la CLI reste le même (`--full`), plus un nouveau `--snapshot LABEL`.

### 4. Nouveau `previously_on.py`
- Usage :
  - `python previously_on.py` : compare `s1` à `s2`.
  - `--before s1 --after s2` : choisir les photos à comparer.
  - `--dry-run` : affiche le diff sans appeler Claude, pour répéter.
  - `--replay` : réaffiche la dernière narration enregistrée, sans appel API (filet de sécurité en démo live).
  - `--no-pause` : saute l'attente avant l'affichage.
- `diff_snapshots(before, after)` : renvoie les souvenirs ajoutés, supprimés, modifiés (sha différent, avec un diff unifié `difflib`) et renommés (même `id` sous un autre chemin).
- `narrate(diff)` : appel `client.beta.messages.create` avec :
  - `model="claude-opus-5-5"` et `max_tokens≈2000` ;
  - `betas=["server-side-fallback-2026-07-01"]` et `fallbacks="default"` ;
  - vérification de `stop_reason == "refusal"`.
  
  Le prompt système fixe la voix off de feuilleton :
  - français, 3 ou 4 phrases dramatiques ;
  - commencer par « Précédemment dans Plus belle la prod… » ;
  - finir sur une question cliffhanger sur Gérard ;
  - utiliser uniquement les faits du diff, citer les dates, ne rien inventer.
  
  Le diff est envoyé en JSON structuré, sans troncature (les fichiers mémoire sont courts). Si le diff est vide, pas d'appel API : on affiche une réplique fixe (« Rien n'a bougé… le calme avant la tempête ? »).
- Affichage :
  - titre « PLUS BELLE LA PROD » en ASCII art (`pyfiglet`) ;
  - texte dans un `rich.Panel`, révélé phrase par phrase avec effet machine à écrire ;
  - avant la révélation, « 🎵 Lance le générique… [Entrée] » pour laisser le temps de lancer la musique à la main ;
  - narration sauvegardée dans `outputs/previously_on.txt`.

### 5. `requirements.txt` et `README.md`
- Ajouter `rich` et `pyfiglet`.
- README : courte section « Plus belle la prod ». Elle donne l'ordre de démo (`create_agent` → session 1 → session 2 → `previously_on`). Elle explique le point de conception pour le jury : la personnalité est dans les réponses, la mémoire reste neutre, et `inspect_memory.py --full` permet de le prouver.

## Fichiers touchés
`create_agent.py`, `run_session_1.py`, `run_session_2.py`, `inspect_memory.py`, `previously_on.py` (nouveau), `requirements.txt`, `README.md`.

## Vérification
1. **Hors ligne** :
   - `python -m py_compile` sur tous les scripts.
   - Écrire deux faux snapshots dans `outputs/memory_snapshots/` (un ajout, une modification de politique, une suppression, un renommage), puis lancer `python previously_on.py --dry-run` et vérifier le classement du diff.
2. **Narration seule** : `python previously_on.py --no-pause` sur ces faux snapshots, puis `--replay`. On vérifie l'accroche, les 3 ou 4 phrases et l'absence de faits inventés.
3. **Bout en bout** (appels API réels, payants) : `create_agent.py` (nouveau memory store vide ; supprimer les anciens snapshots), `run_session_1.py`, `run_session_2.py`, `previously_on.py`. Contrôles :
   - `outputs/session2.txt` : Gérard râle brièvement, puis donne certification + IAM + accès JIT de 4 h, daté du 2026-05-15, avec 3 jours d'ancienneté, la migration au 2026-06-30 et les bons prénoms (Carlos, Maya, Priya). Le binôme SRE n'apparaît jamais comme une option valable.
   - `python inspect_memory.py --full` : fichiers datés, neutres, sans commentaire de Gérard. C'est la preuve S1 à montrer au jury.
