Experiment optimization, 2026-12-07

Read optimization-report.json for the conclusions and next-round-protocol.json for the prepared confirmation design. This round is DEVELOPMENT-ONLY: 198 defects, 4828 generated candidates, 18 known-repairable defects. 165 newly trained scoring heads, 15 scoring/calibration variants. Physical GPU 5 was used for new training.

The 5-prefix hard-negative model's known-correct-return curve is 1,10,13,15 at 60,120,240,480 seconds; generation order gives 2,7,8,11. Its beta=0 control gives 1,8,13,15. The selected gamma=0 does not establish a cost-denominator contribution. These are historical measured-duration replays, not new end-to-end Java timing results. Labels unknown remain unknown.

publication/development-data.zip contains exact numeric candidate scores, candidate labels, first-return charged-feature policy outcomes, model configuration/calibration/fold metadata, full aggregate curves, all selection trials, and diagnostics. Extract NPZ files with numpy.load(..., allow_pickle=False); enum/index decoding is documented in publication/artifact-inventory.json. Candidate prediction values have shape (models,candidates,columns). Values from absent optional CSV fields are zero, and original columns are listed in the inventory. Decision fields p,u,feature_seconds are present for every model.

selected-outcomes-first-charged.npz stores index and values arrays. Index columns model, policy, defect, returned_id, interrupted_id refer to their named enum arrays; -1 means no returned/interrupted candidate. budget_seconds is a literal number. Rows omit attempted-candidate order; full order traces for both return rules and both charging regimes, model weights, and feature caches remain at /home/keyan/TYY/thesis-experiments/optimization-20261207 with SHA-256 inventory. All aggregate curves, including best-return and uncharged-feature variants, are in the data ZIP.

Verified 72420 score rows exactly against source CSVs and 95040 outcomes against 480 original aggregate groups. Archive CRC and SHA-256 are recorded. Root matched-factorial.json and repeated-shuffle-control.json contain the later fixed-beta 2x2 comparison and 100 repeated shuffle diagnostics. These are post-selection diagnostics, not confirmatory significance tests.

Code dependencies: the existing /home/keyan/TYY/.venv and frozen redesign-20261207 pool-v2/manifest.jsonl, features-batched.npz, scores/settings.json, plus /home/keyan/TYY/thesis-experiments/full-analysis-code for reference ingestion helpers. All pretrained model files are under /home/keyan/TYY/models. Read runtime-environment.json and the preserved run scripts before rerunning. Do not overwrite completed output directories when changing settings.

Run CPU diagnostics from code with:
python optimization_evaluate.py PREVIOUS NEW_OUTPUT SCORE_DIRECTORY [OTHER_SCORE_DIRECTORY]
python optimization_diagnostics.py PREVIOUS OPTIMIZATION_ROOT MODELS_ROOT
python optimization_factorial.py OPTIMIZATION_ROOT PREVIOUS

The independent_deadline.py synthetic supervisor regression passed; it has NOT yet been integrated and validated in a full live repair benchmark. Real setup/cleanup tails must be measured separately. Header-free distinct code-prefix sampling is a proposed next representation change and was NOT re-encoded in this round.
