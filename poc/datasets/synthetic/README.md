# Synthetic data

No files are stored here. Synthetic detections are generated at run time by `orbital_edge.ingest.synthetic` from each scenario's seed and workload settings, so the same scenario always produces the same records. Every synthetic record carries `provider: orbital_edge.synthetic` and `data_origin: synthetic`; synthetic attribute distributions are CONTROLLED_ASSUMPTIONs and do not resemble any real fire regime.
