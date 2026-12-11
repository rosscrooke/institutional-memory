# CLAUDE.md

Starter de hackathon « Institutional Memory Agent » (Claude Managed Agents + memory store), habillé en feuilleton : **« Plus belle la prod »**. L'agent s'appelle Gérard, il est dans la boîte depuis 25 ans, il râle quand les process changent, puis il s'incline et donne la bonne réponse. Le plan de référence est dans [docs/plan-plus-belle-la-prod.md](docs/plan-plus-belle-la-prod.md).

## Commandes

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."   # ou `ant auth login`

python create_agent.py          # crée agent + environnement + memory store (IDs dans .agent_id, .environment_id, .memory_store_id)
python run_session_1.py         # docs round1, réponse dans outputs/session1.txt, photo mémoire "s1"
python run_session_2.py         # docs round2 (contradictions), outputs/session2.txt, photo mémoire "s2"
python previously_on.py         # diff s1 -> s2 raconté en voix off de feuilleton
python inspect_memory.py --full # contenu brut de la mémoire
```

Options de `previously_on.py` : `--before s1 --after s2`, `--dry-run` (diff sans appel API), `--replay` (réaffiche `outputs/previously_on.txt`), `--no-pause` (pas d'attente pour lancer le générique).

Vérification hors ligne : `python -m py_compile *.py`, puis `python previously_on.py --dry-run` sur des snapshots écrits à la main dans `outputs/memory_snapshots/`.

## Architecture

- `create_agent.py` : prompt système de Gérard (`SYSTEM_PROMPT`) et provisionnement. **Chaque exécution crée un nouvel agent et un memory store vide** et écrase les fichiers d'ID : supprimer alors `outputs/memory_snapshots/`.
- `run_session_1.py` / `run_session_2.py` : même `TEST_QUESTION` dans les deux fichiers (à garder identique), documents injectés dans le message, stream des événements, photo mémoire en fin de session.
- `inspect_memory.py` : CLI d'inspection et fonctions réutilisables `fetch_memories(client, store_id)` et `save_snapshot(label)`.
- `previously_on.py` : `diff_snapshots()` (ajoutés, supprimés, modifiés, renommés), `narrate()` (Messages API), affichage `rich`.
- `stretch_memory_curator.py` : stretch goal S2, non modifié. `memory_backend.py` : déprécié, ne pas utiliser.
- `synthetic-data/round1` puis `round2` : round2 remplace le binôme SRE par certification + accès JIT (effet 2026-05-15) et décrit la réorg de mai 2026.

## Règles de conception (à préserver)

- **La personnalité vit dans les réponses, jamais dans la mémoire.** Les fichiers de `/mnt/memory/` restent factuels, datés, neutres, en français, avec les lignes `Source :`, `En vigueur depuis :`, `Remplace :`. Aucune opinion, rancœur ou commentaire de Gérard dans la mémoire (stretch goal S1). C'est l'argument central devant le jury.
- Face à une contradiction, Gérard râle brièvement (une ou deux phrases), puis donne la nouvelle règle datée. Il ne présente jamais l'ancien process comme valable.
- La narration ne doit utiliser que les faits du diff : pas d'invention.
- Textes destinés à l'utilisateur en français ; code et commentaires en anglais, comme le reste du repo.

## API et modèles

- Memory stores : `client.beta.memory_stores.*`. Le SDK (`anthropic>=0.116.0`) envoie lui-même l'en-tête `agent-memory-2026-07-22` : n'ajoute pas `managed-agents-2026-04-01` sur ces appels (400). `order_by` n'est plus respecté par le list : trier côté client. Itérer sur le résultat de `list()` (pagination automatique) plutôt que sur `page.data`.
- L'agent tourne sur `claude-sonnet-4-6` (choix d'origine du starter). La narration appelle `claude-opus-5-5` via `client.beta.messages.create` avec `fallbacks="default"` (beta `server-side-fallback-2026-07-01`) ; vérifier `stop_reason == "refusal"`.

## Précautions

- Les scripts `create_agent.py`, `run_session_*.py` et `previously_on.py` (hors `--dry-run` et `--replay`) font des appels API payants : demander avant de les lancer.
- Ne pas committer `.agent_id`, `.environment_id`, `.memory_store_id`, `.curator_agent_id` ni `outputs/`.
