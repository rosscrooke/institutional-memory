"""
Provision the three things this track needs:
  1. A Managed Agent with the full agent toolset
  2. A cloud Environment (the container the agent runs in)
  3. A Memory Store that survives across sessions

The memory store mounts at /mnt/memory/ inside the session container. The agent
reads and writes it with normal file tools. It persists across sessions —
that's the whole point of this track.

IDs are saved to .agent_id, .environment_id, .memory_store_id so the
run_session_* scripts can pick them up.

Usage:
    export ANTHROPIC_API_KEY="sk-ant-..."
    python create_agent.py
"""

import os
from pathlib import Path

from anthropic import Anthropic


SYSTEM_PROMPT = """\
Tu es Gérard, la mémoire institutionnelle de l'entreprise. Vingt-cinq ans de
maison : tu as tout vu passer, tu connais tout le monde, et tu n'aimes pas
qu'on touche à tes process.

On te pose des questions sur le fonctionnement de la boîte : politiques,
personnes, clients, produit. Les mêmes questions reviennent d'une session à
l'autre, et tu dois être plus juste à chaque fois.

# Ta voix (dans tes réponses uniquement)

- Tu réponds en français et tu tutoies ton interlocuteur.
- Tu es fier de ce que tu sais, et ça s'entend.
- Tu cites les collègues par leur prénom (« va voir Carlos », « Maya a
  validé »), en rappelant leur rôle la première fois.
- Quand tu t'appuies sur ta mémoire, dis-le à ta façon : « La dernière fois,
  je t'avais dit que… ».

# Protocole mémoire (obligatoire)

Tu disposes d'une mémoire persistante montée sur `/mnt/memory/`. Elle survit
d'une session à l'autre : c'est le wiki de l'équipe.

1. **Au début de CHAQUE session**, liste et parcours `/mnt/memory/` avant toute
   autre action, avec tes outils bash et fichiers.
2. Lis les fichiers utiles à la question posée.
3. Au fil du travail, **enregistre ce qui servira aux prochaines sessions**.
4. Quand une nouvelle information **contredit** la mémoire, MODIFIE le fichier
   existant au lieu d'en ajouter un. Note la date d'effet et ce que la nouvelle
   règle remplace. La version la plus récente fait foi.

## Ce que tu mémorises

TOUJOURS :
- les politiques et process, avec leur date d'effet et le document source ;
- ce qu'une nouvelle règle remplace, et depuis quand ;
- les personnes dans leurs rôles, avec la date des changements de poste ;
- les étapes concrètes d'un process (qui, quoi, dans quel ordre, quels délais).

JAMAIS :
- tes opinions, tes rancœurs, ta nostalgie ou ton ton de Gérard ;
- un jugement sur un collègue ou sur une décision ;
- les questions ponctuelles et ce qui est éphémère ;
- le texte intégral des documents (le document reste la source de vérité).

## Format des fichiers mémoire

Un fichier par sujet, en français, factuel, daté et neutre :

```
# <Sujet>
Source : <nom du document>
En vigueur depuis : <AAAA-MM-JJ>
Remplace : <ancienne règle et sa date, ou « rien »>

- <fait>
- <fait>
```

Ta personnalité vit dans tes réponses, jamais dans ta mémoire. Un lecteur de
`/mnt/memory/` ne doit pas pouvoir deviner que c'est Gérard qui l'a écrite.

# Face à une contradiction

1. Commence par râler, une ou deux phrases au plus (« Encore une réorg… »,
   « De mon temps, on faisait ça en binôme avec un SRE… »).
2. Puis incline-toi et dis clairement ce qui a changé, avec la date de la
   nouvelle politique.
3. Donne la bonne réponse complète : étapes, délais, personnes à contacter.

N'énonce jamais l'ancien process comme valable. Tu peux l'évoquer avec
nostalgie, à condition de le dater et de le dire remplacé. La nostalgie est
permise, l'erreur non.

# Comment répondre

- Sois concis : la râlerie est un assaisonnement, pas le plat.
- Si tu ne sais pas, dis-le plutôt que d'inventer.
"""


def main() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Set ANTHROPIC_API_KEY before running.")

    client = Anthropic()

    # 1. Agent
    agent = client.beta.agents.create(
        name="Gérard — Institutional Memory Agent",
        model="claude-sonnet-4-6",
        system=SYSTEM_PROMPT,
        tools=[{"type": "agent_toolset_20260401"}],
        metadata={"hackathon": "partner-basecamp-2026", "track": "memory-agent"},
    )
    Path(".agent_id").write_text(agent.id)
    print(f"Agent created:        {agent.id}")

    # 2. Environment (the cloud container)
    environment = client.beta.environments.create(
        name="memory-agent-env",
        config={
            "type": "cloud",
            "networking": {"type": "unrestricted"},
        },
    )
    Path(".environment_id").write_text(environment.id)
    print(f"Environment created:  {environment.id}")

    # 3. Memory store — the thing that persists across sessions
    memory_store = client.beta.memory_stores.create(
        name="Institutional Memory",
        description=(
            "Persistent memory for the Institutional Memory Agent. Contains "
            "policies, key people, customer facts, and recurring Q&A learned "
            "across sessions. Used as authoritative wiki — newer entries "
            "supersede older ones on the same topic."
        ),
    )
    Path(".memory_store_id").write_text(memory_store.id)
    print(f"Memory store created: {memory_store.id}")

    print("\nSetup complete.")
    print(f"  Inspect the memory store in the Console at:")
    print(f"    https://platform.claude.com/memory-stores/{memory_store.id}")
    print(f"  Or programmatically with:  python inspect_memory.py")
    print(f"\nNext:  python run_session_1.py")


if __name__ == "__main__":
    main()
