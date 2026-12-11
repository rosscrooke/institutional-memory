# Texte de la démo (2 minutes)

Environ 270 mots à voix haute. Les citations viennent des sorties réelles de la baseline. Les répliques de la section 6 dépendent de ce qui aura été fusionné.

**Écran :** trois terminaux. À gauche `outputs/session1.txt`, à droite `outputs/session2.txt`, le troisième est prêt avec `python inspect_memory.py --full`.

## 1. L'accroche (15 s)

« Quand on parle de mémoire pour un agent, on pense souvent à une base de documents. Ce n'est pas ça. La mémoire, c'est l'agent qui décide quoi retenir, quoi oublier et quoi corriger. On va vous le montrer avec une seule question, posée deux fois. »

## 2. La question (10 s)

« Notre agent accueille les nouveaux ingénieurs. La question : _je viens d'arriver, j'ai besoin d'un accès en lecture à la production pour demain, que dois-je faire ?_ »

## 3. Session 1, terminal de gauche (25 s)

« Première session. L'agent lit le manuel d'onboarding et répond : il faut deux semaines d'ancienneté, ouvrir un ticket dans `#sre-access-requests` et faire une session de pairing de 30 minutes avec un SRE. C'est juste, selon les documents de janvier. Avant de terminer, il écrit trois fiches dans sa mémoire. »

## 4. Session 2, terminal de droite (35 s)

« Deuxième session, une nouvelle conversation : l'agent n'a plus rien en contexte, seulement sa mémoire. On lui donne une mise à jour de la politique et on repose la même question. Il commence par : _"That process is gone. A new policy took effect 2026-05-15. No pairing session, no Slack ticket."_ Puis il donne la nouvelle marche à suivre : une certification en ligne de 90 minutes, une demande sur la plateforme IAM, un accès de 4 heures, et trois jours d'ancienneté au lieu de deux semaines. »

## 5. La mémoire, troisième terminal (25 s)

Lancer `python inspect_memory.py --full`.

« Voici ce qu'il a retenu. Il n'a pas empilé une quatrième fiche : il a réécrit les trois existantes. La politique porte la mention _"SUPERSEDES the January 2026 version"_, et l'ancienne procédure est conservée sous _"DEPRECATED"_. Il sait ce qui est vrai aujourd'hui, et ce qui ne l'est plus. »

## 6. En option, selon ce qui est fusionné (10 s chacune)

- **Diff de D :** « Ce diff montre exactement ce que la session 2 a changé dans la mémoire. »
- **Session de D :** « Sans aucun document, on lui demande ce qu'il a appris : c'est sa mémoire qui répond. »
- **Round adverse de C :** « On lui glisse un faux document. Il ne met pas sa mémoire à jour : il signale la contradiction et demande quelle source croire. »
- **Prompt de B :** « Et on contrôle ce qu'il a le droit de retenir : voici la liste "toujours" et la liste "jamais". »

## 7. La conclusion (10 s)

« Même agent, même question, une meilleure réponse. La différence ne vient pas du modèle : elle vient de ce qu'il a choisi de retenir, et de ce qu'il a accepté de corriger. »

## Conseils pour le passage

- **Timing :** les sections 1 à 5 et 7 font 2 minutes à elles seules. Chaque option ajoutée demande de raccourcir ailleurs ; une seule option bien montrée vaut mieux que quatre survolées.
- **Sessions en direct :** elles prennent environ une minute chacune. Affichez les sorties déjà enregistrées plutôt que de les relancer devant la salle. Seul `inspect_memory.py` est assez rapide pour être lancé en direct.
- **Secours :** les sorties de la baseline sont dans `outputs/baseline/` sur la machine de A (dossier non versionné).
