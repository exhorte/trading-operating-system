# Essai NautilusTrader sur l'or (2026-11-26)

Ces scripts sont la preuve de l'ADR 0050. Ce n'est pas du code de production.

- **`spike.py`** est écrit pour l'API **v1.231.0**. Il ne tourne plus dans le venv de la plateforme, qui est passé en v2.
- **`spike_v2.py`** est le même essai, porté sur l'API **v2.0.0rc9**. Pour le lancer depuis `python/` :
  `.venv\Scripts\python.exe -W ignore spikes\nautilus_xauusd\spike_v2.py`.
  `SPIKE_DAILY_LOSS=0.5` resserre la limite de perte journalière.
- **Données synthétiques** : une marche aléatoire à graine fixe. Aucun chiffre n'en dit quoi que ce soit sur une stratégie.

Les résultats mesurés sont dans `docs/opensource/OPEN_SOURCE_ECOSYSTEM_RESEARCH.md`, §1.3.

L'essai est devenu un test de contrat : `tests/integration/platform/test_engine_contract.py`.
