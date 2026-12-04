"""The Data Center (lot E1; docs/strategy-platform/13 §3, 15 §1.5 and §6.3, 16 §7): where research data comes from and how it is kept.

* ``connectors`` — ``synthetic``, ``csv``, ``parquet`` (``mt5`` needs an open MetaTrader: a later part of E1). Each yields normalised
  Arrow batches: UTC nanoseconds, sorted as the source gave them (the quality check says whether they are);
* ``quality`` — gaps beyond the market's closures, duplicates, time going backwards, crossed quotes, spread spikes, data while the market
  is closed; ``pass`` / ``warn`` / ``fail``, and a ``fail`` never becomes a dataset;
* ``catalog`` — one Parquet file per UTC day under ``var/catalog/<dataset_id>/``, read-only once written, fingerprinted; a quota on
  disk. Plain Parquet rather than Nautilus' own catalog: this package stays engine-free (ADR 0050), and the engine reads it (lot E2);
* ``service`` — the import (a ``data.import`` job run by a research worker), the reads, the preview (never inside ``FINAL_TEST``),
  the partitions (a person's declaration) and the archive.

A synthetic dataset is always marked ``synthetic`` and is never evidence (``synthetic_data_not_evidence``).
"""
