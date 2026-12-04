auditor
=======

``auditor`` audite un dépôt de code sur trois axes — **accessibilité**, **sécurité** et
**Green IT** — et produit un rapport lisible (``AUDIT.md``) et un export machine
(``findings.json``).

- **Analyse statique** : des règles déterministes, exécutées en parallèle sur plusieurs processus.
- **Agents LLM** : un agent par axe, qui analyse le code morceau par morceau via une API
  compatible OpenAI ; chaque constat est vérifié contre le code.
- **Agrégation** : les sources sont fusionnées, les doublons supprimés, les gravités harmonisées.
- **Robustesse** : échéance, rapports partiels périodiques, reprise après crash, bascule
  automatique entre providers (Gemini → proxy VPS → Ollama local).

Démarrage rapide :

.. code-block:: console

   $ python -m pip install -e ".[dev]"
   $ cp .env.example .env                  # puis renseigner les clés
   $ python -m auditor ping                # vérifie les providers LLM
   $ python -m auditor audit <dépôt> --deadline 16:30

.. toctree::
   :maxdepth: 2
   :caption: Architecture

   architecture/00-vue-d-ensemble
   architecture/01-fondations-config-client-llm
   architecture/02-exploration-depot
   architecture/03-analyse-statique
   architecture/04-agents-llm
   architecture/05-agregation-findings
   architecture/06-rapport
   architecture/07-orchestration-pipeline
   architecture/08-interface-web
   architecture/09-journalisation-qualite
   architecture/10-documentation-sphinx

.. toctree::
   :maxdepth: 2
   :caption: Référence

   api

Index
-----

* :ref:`genindex`
* :ref:`modindex`
